# unreel

Turns any Instagram reel or post into text: a recipe, movie or music picks, a tech concept, a product.
Scrapes the caption, top comments and the video/images, sends them to Gemini in one call (it hears the audio, reads on-screen text and sees the visuals).

```sh
uv sync
uv run playwright install chromium
cp .env.example .env                      # fill in the keys
uv run python -m app.login                # log in to Instagram once, writes session.json
uv run --env-file .env python -m app      # listens on :3000
```

```sh
curl -XPOST localhost:3000/jobs -H 'content-type: application/json' \
  -d '{"url":"https://www.instagram.com/reel/DNBbfSkMPuy/","callbackUrl":"https://example.com/hook"}'
# 202 {"id":"…"}
curl localhost:3000/jobs/<id>
# {"status":"queued|running|done|failed", "reel":{caption, comments, media}, "result":{category, summary, markdown, entities, sources}, "error":…}
curl -XPOST localhost:3000/jobs/<id>/retry   # failed jobs only; reuses the scrape if it got that far
```

`callbackUrl` (optional) is POSTed the job once it is done or failed. Jobs and media live in `DATA_DIR` (SQLite + files).

Docker: mount `session.json` and a volume for `DATA_DIR`.
