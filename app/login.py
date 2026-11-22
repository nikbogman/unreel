"""Saves the Instagram session the scraper uses: log in by hand in the browser window that opens."""

import asyncio
import os
from pathlib import Path

from playwright.async_api import async_playwright


async def main():
    session_file = Path(os.environ.get('INSTAGRAM_SESSION_FILE', 'session.json'))
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        await page.goto('https://www.instagram.com/accounts/login/')
        print('Log in to Instagram in the browser window…')
        # Saved as soon as Instagram sets its session cookie.
        while not any(c['name'] == 'sessionid' for c in await context.cookies()):
            await page.wait_for_timeout(1000)
        await context.storage_state(path=session_file)
        await browser.close()
    print(f'Instagram session saved to {session_file}')


if __name__ == '__main__':
    asyncio.run(main())
