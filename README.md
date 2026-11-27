<div align="center">

<img src="docs/icon.svg" width="88" alt="">

# unreel

Turns any Instagram reel or post into text you can use: a recipe, a list of movie picks, an explained tech concept.

**Live at [unreel-6ks.pages.dev](https://unreel-6ks.pages.dev), invite only.** An installable PWA on Cloudflare; the scraping runs on a home machine that wakes on demand.

![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Cloudflare Workers](https://img.shields.io/badge/Cloudflare_Workers-F38020?logo=cloudflare&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-2EAD33?logo=playwright&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?logo=googlegemini&logoColor=white)
![uv](https://img.shields.io/badge/uv-DE5FE9?logo=uv&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)

</div>

## What it does

- **Reads the whole reel.** Not just the caption: the audio, the text on screen, what's shown, and the top comments, all in one Gemini call. Reels whose substance is only spoken or shown still come out as text.
- **Returns something usable.** A category, a one-line summary, the content itself as Markdown (ingredients and steps, the explained concept, the full list of picks) and every movie, show, song, book, product, place or person named in it.
- **Shows its sources.** Each result says where it came from (caption, comments, audio, on-screen text, visual), and quantities judged from the video are marked as estimated.
- **Never makes you wait.** Share a reel to unreel from Android's share sheet: it's saved at once and shows up in your grid as queued, then reading, then done, seconds to a few minutes later.
- **Invite-only.** A few people, each with an invite code; everyone sees the shared grid and who added what.

## How it works

![Architecture: the phone shares a reel to the unreel PWA on Cloudflare Pages, which saves it in D1 and enqueues a Job in hive-jobs. In hive, gateway on scout holds a WebSocket to hive-jobs and wakes comb with Wake-on-LAN; on comb the unreel bee worker claims the Job, bee passes it to worker.py as JSON lines, Chromium fetches the reel from Instagram and Gemini extracts it.](docs/architecture.svg)

The scraping runs on <img src="https://raw.githubusercontent.com/nikbogman/hive/main/ui/icons/hive.svg" height="16" alt=""> [hive](https://github.com/nikbogman/hive), my self-hosting platform.

1. **Share.** The PWA ([web/](web/)) is a Cloudflare Pages project: plain HTML, CSS and TypeScript, with the API in an advanced-mode `_worker.js`. A share lands on `/share`, which saves the reel in D1 and enqueues a `scrape` Job in [hive-jobs](https://github.com/nikbogman/hive/tree/main/deployments/hive-jobs).
2. **Wake.** <img src="https://raw.githubusercontent.com/nikbogman/hive/main/ui/icons/hive.svg" height="16" alt=""> [hive](https://github.com/nikbogman/hive)'s gateway wakes the home machine (comb) while Jobs are pending. There, [bee](https://github.com/nikbogman/hive/tree/main/cmd/bee) claims each Job and hands it to [worker.py](worker.py), one JSON line in and one out.
3. **Scrape.** A headed Chromium (on xvfb) with a logged-in Instagram session opens the post and collects the caption, the top comments, the video or images and a small cover. The browser stays up between Jobs.
4. **Extract.** The media goes to Gemini inline with the caption and comments, and comes back as structured JSON: category, summary, Markdown, entities, sources. The worker returns it with the cover as a small inline image.
5. **Read.** The app polls the Job while you look at the grid or the reel, and copies the result into D1, so history outlives hive-jobs' 7-day retention.

## Run it

The scraper, on its own:

```sh
uv sync
uv run playwright install chromium
cp .env.example .env                      # fill in GEMINI_API_KEY
uv run python -m app.login                # log in to Instagram once, writes session.json
echo '{"id":"1","type":"scrape","payload":{"url":"https://www.instagram.com/reel/DNBbfSkMPuy/"}}' \
  | uv run --env-file .env python worker.py
uv run pytest                             # live Instagram tests run when INSTAGRAM_SESSION_FILE is set
```

The app:

```sh
cd web
npm install
echo 'USERS={"you":"dev-code"}' > .dev.vars        # name -> invite code
npx wrangler d1 migrations apply unreel --local
npm run dev                                       # builds, then wrangler pages dev on :8788; sign in with dev-code
npm test && npm run check
```

`wrangler pages dev` reaches hive-jobs through its service binding when hive-jobs also runs locally (`npx wrangler dev` in hive's `deployments/hive-jobs`); play bee against it by hand, or run `bee -- python worker.py` with `HIVE_JOBS_URL` pointing at it.

## Deploy

- **App:** `wrangler d1 create unreel` (put the id in `web/wrangler.jsonc`), `wrangler d1 migrations apply unreel --remote`, `wrangler pages secret put USERS --project-name unreel` (`{"name": "long random code", …}`), then `npm run deploy` from `web/` (builds `public/app.js` and `public/_worker.js`, then `wrangler pages deploy`). Install it on Android from Chrome (Add to Home screen) to get it in the share sheet.
- **Scraper:** it runs on <img src="https://raw.githubusercontent.com/nikbogman/hive/main/ui/icons/hive.svg" height="16" alt=""> [hive](https://github.com/nikbogman/hive) as the `unreel` bee worker stack in the deploys repo. comb builds the image straight from this repo at the commit pinned in `unreel/compose.yml`; to ship a change, push here, then bump that commit and the image tag there. `session.json` lives in `/srv/stacks/unreel/` on comb.

## Design

The brand and app screens are in [design/](design/): a rounded-square wordmark and **u** icon, drawn in one line with a white core and orange and blue edges, over a dark Reel Grid library of vertical thumbnails.
