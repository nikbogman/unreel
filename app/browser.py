import asyncio
from pathlib import Path

from playwright.async_api import Browser, Playwright, async_playwright

from .reel import Reel
from .scrape import LOGIN_HINT, scrape_reel


class SharedBrowser:
    """
    One Chromium for every scrape, each in a fresh context holding the saved Instagram session.
    It launches on first use and closes, with its Playwright driver, after idle_minutes without a scrape (it takes 200-300 MB).
    After each good scrape the session is saved back, so cookies Instagram refreshes are kept.
    """

    def __init__(self, session_file: Path, idle_minutes: float = 5):
        self.session_file = session_file
        self.idle_seconds = idle_minutes * 60
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        # Launching and closing take turns; the idle close must not race the next scrape's launch.
        self._lock = asyncio.Lock()
        self._idle_close: asyncio.Task | None = None

    async def scrape(self, url: str, media_dir: Path) -> Reel:
        if not self.session_file.exists():
            raise RuntimeError(f'No Instagram session saved, {LOGIN_HINT}')
        browser = await self._acquire()
        try:
            context = await browser.new_context(storage_state=self.session_file)
            try:
                reel = await scrape_reel(context, url, media_dir)
                await context.storage_state(path=self.session_file)
                return reel
            finally:
                await context.close()
        finally:
            self._release()

    async def aclose(self):
        if self._idle_close:
            self._idle_close.cancel()
        await self._close()

    async def _acquire(self) -> Browser:
        """The browser, launched if it isn't running or died, with any pending idle close called off."""
        if self._idle_close:
            self._idle_close.cancel()
            self._idle_close = None
        async with self._lock:
            if not (self._browser and self._browser.is_connected()):
                self._playwright = self._playwright or await async_playwright().start()
                # Headed, since headless Chromium is easier for Instagram to spot. In the container it draws on xvfb (xvfb-run).
                # Containers give /dev/shm only 64 MB, which crashes Chromium's pages; /tmp has room.
                self._browser = await self._playwright.chromium.launch(headless=False, args=['--disable-dev-shm-usage'])
            return self._browser

    def _release(self):
        """Closes the browser unless it is acquired again within idle_seconds."""

        async def close_later():
            await asyncio.sleep(self.idle_seconds)
            # Past the sleep, a new scrape waits on the lock instead of cancelling a half-done close.
            self._idle_close = None
            await self._close()

        self._idle_close = asyncio.create_task(close_later())

    async def _close(self):
        async with self._lock:
            if self._browser:
                await self._browser.close()
            if self._playwright:
                await self._playwright.stop()
            self._playwright = self._browser = None
