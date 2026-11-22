import os
from pathlib import Path

import pytest

from app.browser import SharedBrowser
from app.scrape import scrape_reel

URL = 'https://www.instagram.com/reel/DNBbfSkMPuy/'


async def test_says_how_to_log_in_when_no_instagram_session_is_saved(tmp_path):
    with pytest.raises(RuntimeError, match=r'No Instagram session saved, run `uv run python -m app.login`'):
        await SharedBrowser(tmp_path / 'missing.json', tmp_path).scrape(URL)


async def test_the_shared_browser_closes_when_idle_and_relaunches_for_the_next_job(tmp_path):
    browser = SharedBrowser(tmp_path / 'session.json', tmp_path, idle_minutes=0)
    first = await browser._acquire()
    browser._release()
    closing = browser._idle_close
    assert closing
    await closing
    assert not first.is_connected()

    second = await browser._acquire()
    browser.idle_seconds = 60
    browser._release()
    assert await browser._acquire() is second, 'a scrape within the idle time reuses the browser'
    await browser.aclose()
    assert not second.is_connected()


async def test_the_idle_close_still_starts_when_a_context_fails_to_open(tmp_path):
    class Broken:
        async def new_context(self, **_):
            raise RuntimeError('context failed')

    class BrokenBrowser(SharedBrowser):
        async def _acquire(self):
            return Broken()

    session = tmp_path / 'session.json'
    session.write_text('{"cookies": [], "origins": []}')
    browser = BrokenBrowser(session, tmp_path, idle_minutes=1)
    with pytest.raises(RuntimeError, match='context failed'):
        await browser.scrape(URL)
    closing = browser._idle_close
    assert closing, 'the browser would stay up until the next scrape'
    closing.cancel()


# Live: scrapes Instagram with the session `uv run python -m app.login` saves.
# Set INSTAGRAM_SESSION_FILE to run. Replace the reel if it disappears.
SESSION = os.environ.get('INSTAGRAM_SESSION_FILE')
LIVE_REEL = 'https://www.instagram.com/p/DNBbfSkMPuy/'
live = pytest.mark.skipif(not SESSION or not Path(SESSION).exists(), reason='set INSTAGRAM_SESSION_FILE to scrape Instagram')


@pytest.fixture
async def scrape(tmp_path):
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        chromium = await p.chromium.launch()

        async def run(url: str, max_comments=50, storage_state=SESSION):
            context = await chromium.new_context(storage_state=storage_state)
            try:
                return await scrape_reel(context, url, tmp_path, max_comments)
            finally:
                await context.close()

        yield run
        await chromium.close()


@live
async def test_scrapes_the_caption_comments_and_video_of_a_live_reel(scrape):
    reel = await scrape(LIVE_REEL)
    assert reel.url == LIVE_REEL
    assert 'Son of the White Mare' in reel.description
    assert reel.comments
    assert all(c.author and c.likes >= 0 and c.created_at > '2010' for c in reel.comments)
    [video] = reel.media
    assert video.mime == 'video/mp4'
    assert Path(video.path).stat().st_size > 100_000  # noqa: ASYNC240 - a test


@live
async def test_gets_comments_from_a_reel_link_which_opens_the_comment_less_viewer(scrape):
    assert len((await scrape(URL, 5)).comments) == 5


@live
async def test_pages_through_comments_up_to_the_cap(scrape):
    # The reel has 1000+ comments and the page embeds only the first ~15, so 40 needs scrolling.
    reel = await scrape(LIVE_REEL, 40)
    assert len({(c.author, c.text) for c in reel.comments}) == len(reel.comments) == 40


@live
async def test_says_how_to_log_in_again_when_logged_out(scrape):
    with pytest.raises(RuntimeError, match=r'run `uv run python -m app.login`'):
        await scrape(LIVE_REEL, storage_state=None)
