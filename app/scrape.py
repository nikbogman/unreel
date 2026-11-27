import asyncio
import contextlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from playwright.async_api import BrowserContext, Response

from .reel import Comment, Media, Reel, iso

LOGIN_HINT = 'run `uv run python -m app.login`'

REEL_URL = re.compile(r'^https://(www\.)?instagram\.com/([\w.]+/)?(reels?|p)/(?P<shortcode>[\w-]+)')

# The one scrollable box inside the page: the comments panel.
PANEL_CENTER = """() => {
  const el = [...document.querySelectorAll('body *')].find(
    (e) => e.scrollHeight > e.clientHeight + 5 && /auto|scroll/.test(getComputedStyle(e).overflowY),
  )
  const r = el?.getBoundingClientRect()
  return r && { x: r.x + r.width / 2, y: r.y + r.height / 2 }
}"""


def shortcode_of(url: str):
    """The reel's shortcode, or None when the URL isn't an Instagram reel or post."""
    m = REEL_URL.match(url)
    return m['shortcode'] if m else None


def media_urls(node: dict) -> list[str]:
    """The post's videos and images, best quality first; a carousel gives one per slide."""
    urls = []
    for item in node.get('carousel_media') or [node]:
        if videos := item.get('video_versions'):
            urls.append(videos[0]['url'])
        elif images := (item.get('image_versions2') or {}).get('candidates'):
            urls.append(images[0]['url'])
    return urls


def cover_url(node: dict) -> str | None:
    """The smallest cover image at least 240 px wide (the first slide's, for a carousel): a thumbnail, not a download."""
    item = (node.get('carousel_media') or [node])[0]
    candidates = sorted((item.get('image_versions2') or {}).get('candidates') or [], key=lambda c: c.get('width') or 0)
    wide = [c for c in candidates if (c.get('width') or 0) >= 240]
    return (wide or candidates or [{}])[0].get('url')


async def scrape_reel(context: BrowserContext, url: str, media_dir: Path, max_comments=50) -> Reel:
    """Scrapes the caption, top comments and media (downloaded into media_dir). The context must hold a logged-in Instagram session."""
    shortcode = shortcode_of(url)
    if not shortcode:
        raise ValueError(f'{url} is not an Instagram reel or post URL')

    page = await context.new_page()
    try:
        comments: dict[str, Comment] = {}
        # Once seen in a payload, None means the reel has no caption.
        caption_seen = False
        description: str | None = None
        urls: list[str] = []
        cover: str | None = None
        duration: float | None = None
        has_next_page = True

        # Instagram embeds the first page in the HTML document and fetches later pages as GraphQL JSON.
        async def collect(res: Response):
            nonlocal caption_seen, description, has_next_page, urls, cover, duration
            if not re.search(r'instagram\.com/(graphql|api|p/|reels?/)', res.url):
                return
            try:
                body = await res.text()
            except Exception:
                return
            for payload in _json_payloads(body):
                for node in _walk(payload):
                    if node.get('code') == shortcode:
                        if 'caption' in node and not caption_seen:
                            caption_seen = True
                            description = (node['caption'] or {}).get('text')
                        urls = urls or media_urls(node)
                        cover = cover or cover_url(node)
                        duration = duration or node.get('video_duration')
                    connection = node.get('xdt_api__v1__media__media_id__comments__connection')
                    if not connection:
                        continue
                    has_next_page = (connection.get('page_info') or {}).get('has_next_page', has_next_page)
                    for edge in connection.get('edges') or []:
                        c = edge['node']
                        if c.get('parent_comment_id'):
                            continue
                        comments[c['pk']] = Comment(
                            author=c['user']['username'],
                            text=c['text'],
                            likes=c.get('comment_like_count') or 0,
                            created_at=iso(datetime.fromtimestamp(c['created_at'], UTC)),
                        )

        pending: list[asyncio.Task] = []
        page.on('response', lambda res: pending.append(asyncio.create_task(collect(res))))

        async def settle():
            # Waits for every response seen so far, including ones that arrive while waiting.
            while pending:
                batch = pending[:]
                pending.clear()
                await asyncio.gather(*batch)

        # A bare /reel/ link opens the full-screen viewer, which hides comments; /p/ opens the post view with them.
        await page.goto(f'https://www.instagram.com/p/{shortcode}/', wait_until='networkidle')
        if '/accounts/login' in page.url:
            raise RuntimeError(f'Instagram session expired, {LOGIN_HINT}')
        await settle()

        # Wheel over the comments panel until the cap or the last page.
        # Setting scrollTop doesn't trigger Instagram's pagination; real wheel events do.
        center = await page.evaluate(PANEL_CENTER)
        if center:
            await page.mouse.move(center['x'], center['y'])
        # Stops after 10s with no new comments in case Instagram stalls without saying it's on the last page.
        idle = 0
        while center and has_next_page and len(comments) < max_comments and idle < 20:
            before = len(comments)
            await page.mouse.wheel(0, 2000)
            await page.wait_for_timeout(500)
            await settle()
            idle = 0 if len(comments) > before else idle + 1

        if not caption_seen:
            with contextlib.suppress(Exception):
                description = await page.locator('meta[property="og:description"]').get_attribute('content', timeout=1000)
        if not urls:
            raise RuntimeError('No video or image found on the post')

        # The CDN links are signed and expire, so the media is fetched now, with the session's cookies.
        async def download(media_url: str, name: str) -> Media:
            res = await context.request.get(media_url)
            if not res.ok:
                raise RuntimeError(f'Downloading media failed with {res.status}')
            mime = res.headers.get('content-type', '').split(';')[0] or 'video/mp4'
            path = media_dir / f'{shortcode}-{name}.{mime.split("/")[-1]}'
            await asyncio.to_thread(path.write_bytes, await res.body())
            return Media(url=media_url, path=str(path), mime=mime)

        media = [await download(u, str(i)) for i, u in enumerate(urls)]
        return Reel(
            url=url,
            description=description,
            comments=list(comments.values())[:max_comments],
            media=media,
            cover=cover and await download(cover, 'cover'),
            duration=duration,
        )
    finally:
        await page.close()


def _json_payloads(body: str):
    """JSON bodies are parsed whole; HTML documents yield their embedded `application/json` scripts."""
    if body.lstrip().startswith('<'):
        sources = re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', body, re.S)
    else:
        sources = body.split('\n')  # GraphQL can stream several JSON objects, one per line
    for s in sources:
        with contextlib.suppress(ValueError):
            yield json.loads(s)


def _walk(value):
    """Every dict nested anywhere in value, value included."""
    if isinstance(value, dict):
        yield value
        children = value.values()
    elif isinstance(value, list):
        children = value
    else:
        return
    for child in children:
        yield from _walk(child)
