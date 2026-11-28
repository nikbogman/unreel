import { env } from "cloudflare:test";
import { exports } from "cloudflare:workers";
import { expect, it } from "vitest";
import type { Reel } from "../src/types";

interface FakeHiveJobs {
  all(): Promise<{ id: string; stack: string; type: string; payload: unknown }[]>;
  finish(id: string, status: string, result?: unknown, error?: string): Promise<void>;
}
const hive = env.HIVE_JOBS as unknown as FakeHiveJobs;

async function signIn(code: string): Promise<string> {
  const res = await exports.default.fetch("https://unreel/api/login", {
    method: "POST",
    body: new URLSearchParams({ code, next: "/" }),
    redirect: "manual",
  });
  expect(res.status).toBe(303);
  return res.headers.get("Set-Cookie")!.split(";")[0];
}

const get = (path: string, cookie = "") =>
  exports.default.fetch(`https://unreel${path}`, { headers: { Cookie: cookie }, redirect: "manual" });

it("turns a share into a scrape Job and shows its status, then its result", async () => {
  // Signed out: the API is closed and a share goes to the login page, keeping the link.
  expect((await get("/api/reels")).status).toBe(401);
  const share = "/share?text=" + encodeURIComponent("Look https://www.instagram.com/reel/DNBbfSkMPuy/?igsh=abc");
  expect((await get(share)).headers.get("Location")).toBe(`/login?next=${encodeURIComponent(share)}`);
  expect((await exports.default.fetch("https://unreel/api/login", { method: "POST", body: new URLSearchParams({ code: "nope" }), redirect: "manual" })).headers.get("Location")).toMatch(/error=1/);

  const nik = await signIn("code-nik");
  const res = await get(share, nik);
  expect(res.status).toBe(303);
  expect(res.headers.get("Location")).toBe("/?received=DNBbfSkMPuy");

  const [job] = await hive.all();
  expect(job).toMatchObject({ stack: "unreel", type: "scrape", payload: { url: "https://www.instagram.com/p/DNBbfSkMPuy/" } });
  expect(((await (await get("/api/reels/DNBbfSkMPuy", nik)).json()) as Reel).status).toBe("queued");

  await hive.finish(job.id, "running");
  expect(((await (await get("/api/reels", nik)).json()) as Reel[]).map((r) => r.status)).toEqual(["running"]);

  await hive.finish(job.id, "done", {
    category: "recipe",
    summary: "Sticky carrots.",
    markdown: "# Maple miso glazed carrots\n\n## Ingredients\n- ~3 tbsp butter (estimated)",
    entities: [],
    sources: ["audio"],
    thumb: "data:image/jpeg;base64,/9j/",
    duration: 49,
  });
  const ana = await signIn("code-ana");
  const reel = (await (await get("/api/reels/DNBbfSkMPuy", ana)).json()) as Reel;
  expect(reel).toMatchObject({ status: "done", title: "Maple miso glazed carrots", category: "recipe", sharedBy: "nik", mine: false, thumb: true, duration: 49 });
  expect(reel.markdown).toContain("## Ingredients");
  const thumb = await get("/api/reels/DNBbfSkMPuy/thumb", ana);
  expect(thumb.headers.get("Content-Type")).toBe("image/jpeg");
  expect([...new Uint8Array(await thumb.arrayBuffer())]).toEqual([0xff, 0xd8, 0xff]);

  // Sharing it again opens the saved one instead of scraping twice.
  await get(share, ana);
  expect(await hive.all()).toHaveLength(1);
});

it("marks a dead Job failed and retries it as a new Job", async () => {
  const nik = await signIn("code-nik");
  const res = await exports.default.fetch("https://unreel/api/reels", {
    method: "POST",
    headers: { Cookie: nik },
    body: JSON.stringify({ url: "https://www.instagram.com/p/Abc-123/" }),
  });
  expect(res.status).toBe(202);
  const mine = async () => (await hive.all()).filter((j) => (j.payload as { url: string }).url.includes("Abc-123"));
  const [job] = await mine();
  await hive.finish(job.id, "dead", undefined, "Gemini failed with 503");
  expect(await (await get("/api/reels/Abc-123", nik)).json()).toMatchObject({ status: "failed", error: "Gemini failed with 503" });

  const retried = await exports.default.fetch("https://unreel/api/reels/Abc-123/retry", { method: "POST", headers: { Cookie: nik } });
  expect(await retried.json()).toMatchObject({ status: "queued", error: null });
  expect(await mine()).toHaveLength(2);

  expect((await exports.default.fetch("https://unreel/api/reels", { method: "POST", headers: { Cookie: nik }, body: '{"url":"https://example.com"}' })).status).toBe(400);
});

it("matches a movie reel's films in couch potato once and keeps the answer", async () => {
  const nik = await signIn("code-nik");
  await get("/share?text=" + encodeURIComponent("https://www.instagram.com/reel/Film-1/"), nik);
  const job = (await hive.all()).find((j) => (j.payload as { url: string }).url.includes("Film-1"))!;
  await hive.finish(job.id, "done", {
    category: "movie",
    summary: "Two films.",
    markdown: "# Films",
    entities: [
      { type: "movie", name: "Spirited Away", year: 2001, creator: null },
      { type: "person", name: "Miyazaki", year: null, creator: null },
      { type: "tv", name: "Nowhere", year: null, creator: null },
    ],
    sources: [],
    thumb: null,
    duration: null,
  });
  const reel = (await (await get("/api/reels/Film-1", nik)).json()) as Reel;
  expect(reel.entities!.map((e) => e.match)).toEqual([{ id: 100, mediaType: "movie", poster: "/p0.jpg" }, undefined, null]);
  const { matches } = (await env.DB.prepare("SELECT matches FROM reels WHERE id = 'Film-1'").first<{ matches: string }>())!;
  expect(JSON.parse(matches)).toHaveLength(2);
});
