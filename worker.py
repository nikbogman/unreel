"""
The scraper as a bee worker: bee claims Jobs from hive-jobs and hands each over as one JSON line on stdin,
{"id", "type", "payload"}, and reads one line back on stdout, {"id", "result"} or {"id", "error"}.
One Job type, scrape: payload {"url"}, result the extraction plus a thumbnail and the duration.
stdout carries only replies; logs go to stderr. A Job can run twice, which only costs a second scrape.
"""

import asyncio
import base64
import contextlib
import io
import json
import logging
import os
import sys
import tempfile

from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
from PIL import Image

from app.browser import SharedBrowser
from app.extract import Extract, create_extractor
from app.reel import Reel

Scrape = Callable[[str, Path], Awaitable[Reel]]

# hive-jobs refuses results over 64 KB; the thumbnail is dropped first to stay under.
MAX_RESULT = 60 * 1024
MAX_THUMB = 24 * 1024

log = logging.getLogger('worker')


class Worker:
    """Runs scrape Jobs one at a time, with one browser (inside scrape) kept across them."""

    def __init__(self, scrape: Scrape, extract: Extract):
        self.scrape = scrape
        self.extract = extract

    async def run(self, readline: Callable[[], Awaitable[str]], write: Callable[[str], None]):
        """Answers every line until stdin closes. One bad Job is an error reply, never the end of the loop."""
        while line := await readline():
            if not line.strip():
                continue
            try:
                job = json.loads(line)
            except ValueError:
                log.error('Not a Job: %r', line[:200])
                continue
            write(json.dumps(await self.handle(job)) + '\n')

    async def handle(self, job: dict) -> dict:
        id = job.get('id')
        try:
            if job.get('type') != 'scrape':
                raise ValueError(f'Unknown Job type {job.get("type")!r}')
            log.info('Job %s: %s', id, job['payload']['url'])
            return {'id': id, 'result': await self.scrape_job(job['payload']['url'])}
        except Exception as e:
            log.exception('Job %s failed', id)
            return {'id': id, 'error': str(e) or type(e).__name__}

    async def scrape_job(self, url: str) -> dict:
        # The media is only needed until Gemini has seen it.
        with tempfile.TemporaryDirectory() as media_dir:
            reel = await self.scrape(url, Path(media_dir))
            extraction = await self.extract(reel)
            result = {**extraction.model_dump(by_alias=True), 'thumb': _data_uri(reel), 'duration': reel.duration}
        if len(json.dumps(result)) > MAX_RESULT:
            result['thumb'] = None
        return result


def _data_uri(reel: Reel) -> str | None:
    if not reel.cover:
        return None
    data = shrink(Path(reel.cover.path).read_bytes())
    return data and f'data:image/jpeg;base64,{base64.b64encode(data).decode()}'


def shrink(image: bytes, width: int = 360) -> bytes | None:
    """The cover as a JPEG at most `width` px wide and MAX_THUMB bytes, lowering quality until it fits."""
    try:
        with Image.open(io.BytesIO(image)) as im:
            im = im.convert('RGB')
            if im.width > width:
                im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
            for quality in (80, 70, 60, 50, 40):
                out = io.BytesIO()
                im.save(out, 'JPEG', quality=quality, optimize=True, progressive=True)
                if out.tell() <= MAX_THUMB:
                    return out.getvalue()
    except Exception:
        log.exception('cover could not be read')
    return None


async def main():
    # Replies get their own copy of stdout; anything else writing to stdout (a stray print, a child process) lands on stderr.
    replies = os.fdopen(os.dup(1), 'w', buffering=1, encoding='utf-8')
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format='%(asctime)s %(levelname)s %(name)s: %(message)s')

    if not os.environ.get('GEMINI_API_KEY'):
        raise SystemExit('Set GEMINI_API_KEY')
    session = Path(os.environ.get('INSTAGRAM_SESSION_FILE', 'session.json'))
    browser = SharedBrowser(session, float(os.environ.get('BROWSER_IDLE_MINUTES', 5)))
    async with httpx.AsyncClient() as client:
        worker = Worker(browser.scrape, create_extractor(os.environ['GEMINI_API_KEY'], client))
        try:
            await worker.run(lambda: asyncio.to_thread(sys.stdin.readline), replies.write)
        finally:
            with contextlib.suppress(Exception):
                await browser.aclose()


if __name__ == '__main__':
    asyncio.run(main())
