# The scraper as a hive Job stack: bee claims scrape Jobs from hive-jobs and pipes them through worker.py.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.10.0 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH"

# Dependencies first, so code changes don't redo the install or the browser download.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
# Full Chromium (it runs headed) with its system libraries, and xvfb for it to draw on.
# Playwright's bundled node needs libatomic before it can install anything.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 xvfb xauth \
 && playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*
ADD --chmod=755 https://github.com/nikbogman/hive/releases/download/v0.5.0/bee-linux-amd64 /usr/local/bin/bee

COPY app app
COPY worker.py ./
# The Instagram session lives on the /data volume; worker.py saves refreshed cookies back to it.
ENV INSTAGRAM_SESSION_FILE=/data/session.json
ENTRYPOINT ["bee", "--", "xvfb-run", "-a", "python", "worker.py"]
