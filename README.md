<div align="center">

<img src="docs/icon.svg" width="88" alt="">

# unreel

Turns any Instagram reel or post into text you can use: a recipe, a list of movie picks, an explained tech concept.

**Status: building.** The backend works end to end; the app is still being designed.

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-2EAD33?logo=playwright&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?logo=googlegemini&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![uv](https://img.shields.io/badge/uv-DE5FE9?logo=uv&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)

</div>

## What it does

- **Reads the whole reel.** Not just the caption: the audio, the text on screen, what's shown, and the top comments, all in one Gemini call. Reels whose substance is only spoken or shown still come out as text.
- **Returns something usable.** A category, a one-line summary, the content itself as Markdown (ingredients and steps, the explained concept, the full list of picks) and every movie, show, song, book, product, place or person named in it.
- **Shows its sources.** Each result says where it came from (caption, comments, audio, on-screen text, visual), and quantities judged from the video are marked as estimated.
- **Never makes you wait.** Sharing a reel queues a job and returns at once; the result arrives seconds to a minute later, by polling or a webhook.

## How it works

1. **Scrape.** A headless Chromium with a logged-in Instagram session opens the post and collects the caption, the top comments and the video or images. Media is downloaded right away, since Instagram's CDN links expire.
2. **Extract.** The media goes to Gemini inline with the caption and comments, and comes back as structured JSON.
3. **Store.** Jobs and their results live in SQLite, media on disk. A failed job can be retried, and reuses the scrape if it got that far.

Jobs run one at a time, because a single Chromium does the scraping.

## Run it

```sh
uv sync
uv run playwright install chromium
cp .env.example .env                      # fill in the keys
uv run python -m app.login                # log in to Instagram once, writes session.json
uv run --env-file .env python -m app      # listens on :3000
```

Open http://localhost:3000 for a small demo page, or use the API:

```sh
curl -XPOST localhost:3000/jobs -H 'content-type: application/json' \
  -d '{"url":"https://www.instagram.com/reel/DNBbfSkMPuy/","callbackUrl":"https://example.com/hook"}'
# 202 {"id":"…"}
curl localhost:3000/jobs/<id>
# {"status":"queued|running|done|failed", "reel":{caption, comments, media}, "result":{category, summary, markdown, entities, sources}, "error":…}
curl -XPOST localhost:3000/jobs/<id>/retry   # failed jobs only; reuses the scrape if it got that far
```

`callbackUrl` (optional) is POSTed the job once it is done or failed. Jobs and media live in `DATA_DIR`.

Docker: mount `session.json` and a volume for `DATA_DIR`.

## Design

The brand and app screens are in [design/](design/): a rounded-square wordmark and **u** icon, drawn in one line with a white core and orange and blue edges, over a dark Reel Grid library of vertical thumbnails.

## Next

- The app: an installable PWA you share reels into from Android.
- Accounts for a few invited friends, and a list of everything you've saved.
