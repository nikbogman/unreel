// wrangler types can't see the Worker's entry in a Pages config; this types `exports` in the tests.
declare namespace Cloudflare {
  interface GlobalProps {
    mainModule: typeof import("../src/index");
  }
}
