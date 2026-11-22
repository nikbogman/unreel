import asyncio
import contextlib
import os
from pathlib import Path

import httpx
import uvicorn

from .browser import SharedBrowser
from .extract import create_extractor
from .service import create_app, open_db


async def main():
    missing = [n for n in ('GEMINI_API_KEY',) if not os.environ.get(n)]
    if missing:
        raise SystemExit(f'Set {", ".join(missing)} in the environment or .env')
    data = Path(os.environ.get('DATA_DIR', 'data'))
    (data / 'media').mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient() as client:
        browser = SharedBrowser(
            Path(os.environ.get('INSTAGRAM_SESSION_FILE', 'session.json')), data / 'media', float(os.environ.get('BROWSER_IDLE_MINUTES', 5))
        )
        extract = create_extractor(os.environ['GEMINI_API_KEY'], client)
        app = create_app(open_db(str(data / 'jobs.db')), browser.scrape, extract, client)
        try:
            await uvicorn.Server(uvicorn.Config(app, host='0.0.0.0', port=int(os.environ.get('PORT', 3000)))).serve()
        finally:
            with contextlib.suppress(Exception):
                await browser.aclose()


asyncio.run(main())
