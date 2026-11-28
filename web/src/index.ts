// unreel's API, built to public/_worker.js (Pages advanced mode). It handles
// /api/* and /share (the PWA's share target) and hands everything else to the
// static files. A shared reel becomes a
// scrape Job in hive-jobs, run by worker.py on comb; its status and result
// are copied into D1 whenever the reel is listed or opened.
import { createJobs, defineJob, type HiveJobsBinding, type Job } from "./hive-jobs";
import type { Entity, Match, Reel, Result, Status } from "./types";

const scrape = defineJob<{ url: string }, Result>("unreel", "scrape");

// The same shortcode match as app/scrape.py, found anywhere in shared text.
const REEL_URL = /https:\/\/(?:www\.)?instagram\.com\/(?:[\w.]+\/)?(?:reels?|p)\/([\w-]+)/;
const COOKIE = "unreel";
const YEAR_S = 365 * 24 * 3600;

interface Row {
  id: string;
  url: string;
  shared_by: string;
  job_id: string;
  status: Status;
  result: string | null;
  error: string | null;
  created_at: number;
  updated_at: number;
  matches: string | null;
}

type Wanted = { title: string; year: number | null; type: "movie" | "tv" };
type Found = { id: number; mediaType: "movie" | "tv"; posterPath: string | null } | null;

// Pages gives advanced mode its static files as ASSETS. COUCH_POTATO is couch
// potato's Lookup entrypoint (RPC over a service binding).
type PagesEnv = Env & { ASSETS: Fetcher; COUCH_POTATO?: { titles(w: Wanted[]): Promise<Found[]> } };

const isTitle = (e: Entity): e is Entity & { type: "movie" | "tv" } => e.type === "movie" || e.type === "tv";

const jobs = (env: Env) => createJobs(env.HIVE_JOBS as unknown as HiveJobsBinding);

export default {
  async fetch(req: Request, env: PagesEnv): Promise<Response> {
    const url = new URL(req.url);
    const path = url.pathname;
    // The page shell holds no data: the API behind it is what needs a sign-in.
    if (!path.startsWith("/api/") && path !== "/share") return env.ASSETS.fetch(req);
    if (path === "/api/login" && req.method === "POST") return login(req, env);

    const me = await user(req, env);
    if (!me) {
      if (path.startsWith("/api/")) return new Response("unauthorized", { status: 401 });
      return redirect(`/login?next=${encodeURIComponent(path + url.search)}`);
    }

    // Instagram shares "text" with the link in it; other apps may use "url".
    if (path === "/share") {
      const reel = await add(env, me, [...url.searchParams.values()].join(" "));
      return redirect(reel ? `/?received=${reel.id}` : "/?bad=1");
    }
    if (path === "/api/reels") {
      if (req.method === "GET") {
        const { results } = await env.DB.prepare("SELECT * FROM reels ORDER BY created_at DESC").all<Row>();
        const rows = await Promise.all(results.map((r) => refresh(env, r)));
        return Response.json(rows.map((r) => view(r, me, false)));
      }
      if (req.method === "POST") {
        const body = (await req.json().catch(() => ({}))) as { url?: string };
        const row = await add(env, me, String(body.url ?? ""));
        if (!row) return new Response("not an Instagram reel or post link", { status: 400 });
        return Response.json(view(row, me, true), { status: 202 });
      }
    }
    const m = path.match(/^\/api\/reels\/([\w-]+)(?:\/(retry|thumb))?$/);
    if (m) {
      let row = await env.DB.prepare("SELECT * FROM reels WHERE id = ?").bind(m[1]).first<Row>();
      if (!row) return new Response("not found", { status: 404 });
      if (m[2] === "thumb" && req.method === "GET") return thumb(row);
      if (m[2] === "retry" && req.method === "POST") row = await retry(env, row);
      else if (m[2] || req.method !== "GET") return new Response("not found", { status: 404 });
      return Response.json(view(await match(env, await refresh(env, row)), me, true));
    }
    return new Response("not found", { status: 404 });
  },
} satisfies ExportedHandler<PagesEnv>;

// A shared link: a new reel, or the one already saved (retried if it failed).
async function add(env: Env, me: string, text: string): Promise<Row | null> {
  const id = text.match(REEL_URL)?.[1];
  if (!id) return null;
  const existing = await env.DB.prepare("SELECT * FROM reels WHERE id = ?").bind(id).first<Row>();
  if (existing) return existing.status === "failed" ? retry(env, existing) : existing;
  // The /p/ link is the one the scraper opens.
  const url = `https://www.instagram.com/p/${id}/`;
  const { id: job_id } = await jobs(env).enqueue(scrape, { url });
  const now = Date.now();
  const row: Row = { id, url, shared_by: me, job_id, status: "queued", result: null, error: null, created_at: now, updated_at: now, matches: null };
  // A share racing another for the same reel keeps the first; its spare Job is harmless.
  await env.DB.prepare(
    "INSERT INTO reels (id, url, shared_by, job_id, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'queued', ?, ?) ON CONFLICT (id) DO NOTHING",
  )
    .bind(id, url, me, job_id, now, now)
    .run();
  return row;
}

async function retry(env: Env, row: Row): Promise<Row> {
  const { id: job_id } = await jobs(env).enqueue(scrape, { url: row.url });
  const now = Date.now();
  await env.DB.prepare("UPDATE reels SET job_id = ?, status = 'queued', error = NULL, updated_at = ? WHERE id = ?")
    .bind(job_id, now, row.id)
    .run();
  return { ...row, job_id, status: "queued", error: null, updated_at: now };
}

// Copies the Job's state into D1 while it isn't finished.
async function refresh(env: Env, row: Row): Promise<Row> {
  if (row.status === "done" || row.status === "failed") return row;
  let job: Job<unknown, Result> | null;
  try {
    job = await jobs(env).get(scrape, row.job_id);
  } catch (e) {
    console.error("hive-jobs get", row.job_id, e); // unreachable: show the last known state
    return row;
  }
  const next = state(job);
  if (next.status === row.status) return row;
  const updated = { ...row, ...next, updated_at: Date.now() };
  await env.DB.prepare("UPDATE reels SET status = ?, result = ?, error = ?, updated_at = ? WHERE id = ? AND job_id = ?")
    .bind(updated.status, updated.result, updated.error, updated.updated_at, row.id, row.job_id)
    .run();
  return updated;
}

// Looks a done reel's films and shows up in couch potato, once: the answer is
// kept in D1. A failed lookup is tried again the next time the reel is opened.
async function match(env: PagesEnv, row: Row): Promise<Row> {
  if (row.status !== "done" || row.matches !== null || !env.COUCH_POTATO) return row;
  const titles = (JSON.parse(row.result!) as Result).entities.filter(isTitle);
  let found: Found[] = [];
  try {
    if (titles.length) found = await env.COUCH_POTATO.titles(titles.map((e) => ({ title: e.name, year: e.year, type: e.type })));
  } catch (e) {
    console.error("couch potato lookup", row.id, e);
    return row;
  }
  const matches = JSON.stringify(titles.map((_, i): Match | null => (found[i] ? { id: found[i].id, mediaType: found[i].mediaType, poster: found[i].posterPath } : null)));
  await env.DB.prepare("UPDATE reels SET matches = ? WHERE id = ?").bind(matches, row.id).run();
  return { ...row, matches };
}

function state(job: Job<unknown, Result> | null): Pick<Row, "status" | "result" | "error"> {
  if (!job) return { status: "failed", result: null, error: "hive-jobs lost the Job" };
  if (job.status === "done") return { status: "done", result: JSON.stringify(job.result), error: null };
  if (job.status === "dead") return { status: "failed", result: null, error: job.error ?? "failed" };
  // A queued Job with an error is waiting for another attempt.
  return { status: job.status, result: null, error: null };
}

function view(row: Row, me: string, full: boolean): Reel {
  const r = row.result ? (JSON.parse(row.result) as Result) : null;
  const reel: Reel = {
    id: row.id,
    url: row.url,
    sharedBy: row.shared_by,
    mine: row.shared_by === me,
    status: row.status,
    error: row.error,
    createdAt: row.created_at,
    title: r && title(r),
    category: r?.category ?? null,
    summary: r?.summary ?? null,
    duration: r?.duration ?? null,
    count: r?.entities.filter((e) => e.type === "movie" || e.type === "tv").length ?? 0,
    thumb: !!r?.thumb,
  };
  if (full && r) {
    const matches = row.matches ? (JSON.parse(row.matches) as (Match | null)[]) : [];
    let i = 0;
    const entities = r.entities.map((e) => (isTitle(e) && matches.length ? { ...e, match: matches[i++] ?? null } : e));
    Object.assign(reel, { markdown: r.markdown, entities, sources: r.sources });
  }
  return reel;
}

// The markdown's "# Title", or the summary when it has none.
function title(r: Result): string {
  const h = r.markdown.match(/^#\s+(.+)$/m)?.[1];
  return (h ?? r.summary).replace(/\*\*/g, "").trim();
}

function thumb(row: Row): Response {
  const uri = row.result && (JSON.parse(row.result) as Result).thumb;
  const m = uri?.match(/^data:(image\/[\w+.-]+);base64,(.+)$/);
  if (!m) return new Response("not found", { status: 404 });
  const bytes = Uint8Array.from(atob(m[2]), (c) => c.charCodeAt(0));
  return new Response(bytes, { headers: { "Content-Type": m[1], "Cache-Control": "private, max-age=31536000, immutable" } });
}

// Auth: invite-only. USERS is {name: invite code}. Signing in with a code
// sets a cookie "name.expiry.hmac", keyed by that user's own code, so
// changing or removing a code signs that person out.

async function login(req: Request, env: Env): Promise<Response> {
  const form = await req.formData();
  const code = String(form.get("code") ?? "").trim();
  const next = String(form.get("next") ?? "/");
  const safeNext = next.startsWith("/") && !next.startsWith("//") ? next : "/";
  const name = whose(env, code);
  if (!name) return redirect(`/login?error=1&next=${encodeURIComponent(safeNext)}`);
  const body = `${name}.${Date.now() + YEAR_S * 1000}`;
  const res = redirect(safeNext);
  res.headers.set("Set-Cookie", `${COOKIE}=${body}.${await mac(code, body)}; Max-Age=${YEAR_S}; Path=/; HttpOnly; Secure; SameSite=Lax`);
  return res;
}

async function user(req: Request, env: Env): Promise<string | null> {
  const value = req.headers.get("Cookie")?.match(new RegExp(`(?:^|;\\s*)${COOKIE}=([^;]+)`))?.[1];
  const [name, exp, sig] = value?.split(".") ?? [];
  const code = name && users(env)[name];
  if (!code || !sig || !(Number(exp) > Date.now())) return null;
  return equal(await mac(code, `${name}.${exp}`), sig) ? name : null;
}

// The name whose invite code this is, compared in constant time.
function whose(env: Env, code: string): string | null {
  let found: string | null = null;
  for (const [name, want] of Object.entries(users(env))) if (code && equal(want, code)) found = name;
  return found;
}

const users = (env: Env) => JSON.parse(env.USERS || "{}") as Record<string, string>;

function equal(a: string, b: string): boolean {
  const x = new TextEncoder().encode(a);
  const y = new TextEncoder().encode(b);
  return x.length === y.length && crypto.subtle.timingSafeEqual(x, y);
}

async function mac(key: string, data: string): Promise<string> {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(data)));
  return btoa(String.fromCharCode(...sig)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

const redirect = (to: string) => new Response(null, { status: 303, headers: { Location: to } });
