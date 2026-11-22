import asyncio
import contextlib
import json
import logging
import sqlite3
import uuid
from collections.abc import Awaitable, Callable
from typing import Literal

import httpx
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import HttpUrl

from .extract import Extract
from .reel import Api, Extraction, Reel
from .scrape import shortcode_of

Scrape = Callable[[str], Awaitable[Reel]]

SCHEMA = """create table if not exists jobs (
  id text primary key,
  url text not null,
  callback_url text,
  status text not null default 'queued',
  reel text,
  result text,
  error text,
  created_at text not null default (strftime('%Y-%m-%dT%H:%M:%fZ'))
)"""


class Job(Api):
    """reel is the raw scrape, kept so a retry skips scraping; result is the extraction once done."""

    id: uuid.UUID
    url: str
    callback_url: str | None
    status: Literal['queued', 'running', 'done', 'failed']
    reel: Reel | None
    result: Extraction | None
    error: str | None
    created_at: str


class NewJob(Api):
    url: str
    callback_url: HttpUrl | None = None


class Queued(Api):
    id: uuid.UUID


def open_db(path: str):
    # ponytail: one connection, sync calls on the event loop; each is a single-row query, fine for one worker.
    db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute(SCHEMA)
    return db


def create_app(db: sqlite3.Connection, scrape: Scrape, extract: Extract, client: httpx.AsyncClient):
    """POST /jobs with a reel URL (and optionally a callbackUrl to be POSTed the job when it ends), then poll GET /jobs/{id}."""
    queue: asyncio.Queue[str] = asyncio.Queue()

    def load(id: str):
        row = db.execute('select * from jobs where id = ?', (id,)).fetchone()
        if not row:
            return None
        job = dict(row)
        for column in ('reel', 'result'):
            job[column] = job[column] and json.loads(job[column])
        return Job.model_validate(job)

    def update(id: str, **fields):
        db.execute(f'update jobs set {", ".join(f"{k} = ?" for k in fields)} where id = ?', (*fields.values(), id))

    async def run(id: str):
        update(id, status='running')
        job = load(id)
        assert job
        try:
            reel = job.reel
            if not reel:
                reel = await scrape(job.url)
                update(id, reel=reel.model_dump_json(by_alias=True))
            result = await extract(reel)
            update(id, status='done', result=result.model_dump_json(by_alias=True))
        except Exception as e:
            logging.exception('Job %s', id)
            update(id, status='failed', error=str(e))
        job = load(id)
        assert job
        if job.callback_url:
            # ponytail: one attempt, no retries; the job is still there to poll.
            try:
                await client.post(
                    job.callback_url, content=job.model_dump_json(by_alias=True), headers={'content-type': 'application/json'}
                )
            except httpx.HTTPError:
                logging.exception('Callback for job %s', id)

    async def work():
        # One at a time: a single Chromium does the scraping.
        while True:
            await run(await queue.get())

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        # Anything still running was cut off by a restart.
        db.execute("update jobs set status = 'queued' where status = 'running'")
        for row in db.execute("select id from jobs where status = 'queued' order by created_at"):
            queue.put_nowait(row['id'])
        worker = asyncio.create_task(work())
        yield
        worker.cancel()

    app = FastAPI(lifespan=lifespan)

    @app.get('/', include_in_schema=False)
    async def demo():
        return FileResponse(Path(__file__).with_name('demo.html'))

    @app.post('/jobs', status_code=202)
    async def create(body: NewJob) -> Queued:
        shortcode = shortcode_of(body.url)
        if not shortcode:
            raise HTTPException(400, 'url must be an Instagram reel or post URL')
        id = uuid.uuid4()
        # The /p/ link is the one the scraper opens.
        db.execute(
            'insert into jobs (id, url, callback_url) values (?, ?, ?)',
            (str(id), f'https://www.instagram.com/p/{shortcode}/', body.callback_url and str(body.callback_url)),
        )
        queue.put_nowait(str(id))
        return Queued(id=id)

    @app.get('/jobs/{id}')
    async def get(id: uuid.UUID) -> Job:
        job = load(str(id))
        if not job:
            raise HTTPException(404, 'Job not found')
        return job

    @app.post('/jobs/{id}/retry', status_code=202)
    async def retry(id: uuid.UUID) -> None:
        """Runs a failed job again, reusing its scrape when it got that far."""
        job = load(str(id))
        if not job or job.status != 'failed':
            raise HTTPException(404, 'No failed job with that id')
        update(str(id), status='queued', error=None)
        queue.put_nowait(str(id))

    return app
