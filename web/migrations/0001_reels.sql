-- One row per shared reel. Results are copied here from hive-jobs, which keeps them only 7 days.
CREATE TABLE reels (
  id TEXT PRIMARY KEY,           -- Instagram shortcode
  url TEXT NOT NULL,             -- https://www.instagram.com/p/<id>/
  shared_by TEXT NOT NULL,       -- name from USERS
  job_id TEXT NOT NULL,          -- the current hive-jobs Job
  status TEXT NOT NULL,          -- queued | running | done | failed
  result TEXT,                   -- the worker's JSON result, once done
  error TEXT,
  created_at INTEGER NOT NULL,   -- ms
  updated_at INTEGER NOT NULL
);
CREATE INDEX reels_created ON reels (created_at DESC);
