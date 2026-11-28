import { cloudflareTest, readD1Migrations } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

// A stand-in for hive-jobs: the two RPC methods the app calls, plus finish()
// for the test to play bee.
const fakeHiveJobs = `
import { WorkerEntrypoint } from "cloudflare:workers";
const jobs = new Map();
export default class extends WorkerEntrypoint {
  enqueue(stack, type, payload) {
    const id = crypto.randomUUID();
    jobs.set(id, { id, stack, type, payload, status: "queued", attempts: 0, created_at: Date.now() });
    return { id };
  }
  get(id) { return jobs.get(id) ?? null; }
  all() { return [...jobs.values()]; }
  finish(id, status, result, error) { Object.assign(jobs.get(id), { status, result, error }); }
}`;

// A stand-in for couch potato's Lookup: "Nowhere" has no match.
const fakeCouchPotato = `
import { WorkerEntrypoint } from "cloudflare:workers";
export class Lookup extends WorkerEntrypoint {
  titles(wanted) { return wanted.map((w, i) => w.title === "Nowhere" ? null : { id: 100 + i, mediaType: w.type, posterPath: "/p" + i + ".jpg" }); }
}
export default { fetch: () => new Response("") };`;

export default defineConfig(async () => ({
  plugins: [
    cloudflareTest({
      // wrangler.jsonc is a Pages config with no main, so the Worker is spelled out here.
      main: "./src/index.ts",
      miniflare: {
        compatibilityDate: "2026-11-01",
        d1Databases: ["DB"],
        serviceBindings: { HIVE_JOBS: "hive-jobs", COUCH_POTATO: { name: "couch-potato", entrypoint: "Lookup" } },
        bindings: { USERS: '{"nik":"code-nik","ana":"code-ana"}', TEST_MIGRATIONS: await readD1Migrations("./migrations") },
        workers: [
          { name: "hive-jobs", modules: true, script: fakeHiveJobs, compatibilityDate: "2026-11-01" },
          { name: "couch-potato", modules: true, script: fakeCouchPotato, compatibilityDate: "2026-11-01" },
        ],
      },
    }),
  ],
  test: { setupFiles: ["./test/setup.ts"] },
}));
