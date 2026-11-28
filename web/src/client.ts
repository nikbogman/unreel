// The page: one index.html with three views, picked by the query string.
//   /                 the grid
//   /?r=<id>          one reel
//   /?received=<id>   where a share lands
import type { Category, Entity, Reel } from "./types";

const $ = <T extends HTMLElement>(sel: string) => document.querySelector(sel) as T;
const params = new URLSearchParams(location.search);

const LABEL: Record<Category, string> = {
  recipe: "Recipe",
  movie: "Movies",
  tech: "Tech",
  music: "Music",
  product: "Product",
  place: "Place",
  other: "Other",
};
const FILTERS: [string, Category | null][] = [
  ["All", null],
  ["Recipes", "recipe"],
  ["Movies", "movie"],
  ["Tech", "tech"],
];
const SOURCES: Record<string, string> = {
  caption: "caption",
  comments: "comments",
  audio: "audio",
  onscreen_text: "on screen",
  visual: "the video",
};

// Reloads the open view; each view sets it.
let refresh: () => void = () => {};

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (res.status === 401) {
    location.href = `/login?next=${encodeURIComponent(location.pathname + location.search)}`;
    throw new Error("signed out");
  }
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<T>;
}

function esc(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

const pending = (r: Reel) => r.status === "queued" || r.status === "running";
const dur = (s: number | null) => (s ? `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}` : "");
const cat = (r: Reel) => r.category ?? "other";

function pill(r: Reel, raised = false): string {
  const n = r.category === "movie" && r.count ? ` · ${r.count}` : "";
  return `<span class="pill c-${cat(r)}${raised ? " raised" : ""}"><span class="dot"></span>${LABEL[cat(r)]}${n}</span>`;
}

function ago(ms: number): string {
  const m = Math.round((Date.now() - ms) / 60_000);
  if (m < 1) return "now";
  if (m < 60) return `${m}m`;
  if (m < 24 * 60) return `${Math.round(m / 60)}h`;
  if (m < 48 * 60) return "yesterday";
  if (m < 7 * 24 * 60) return `${Math.round(m / 1440)}d`;
  return new Date(ms).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

// Short reasons for the failed banner; the full error is in the tooltip.
function reason(error: string | null): string {
  if (!error) return "something went wrong";
  if (/Gemini failed with (429|5\d\d)/.test(error)) return "Gemini was busy";
  if (/session/i.test(error)) return "Instagram needs a new login";
  if (/No video or image/.test(error)) return "no video found";
  return error.length > 48 ? error.slice(0, 48) + "…" : error;
}

const thumbStyle = (r: Reel) => (r.thumb ? ` style="background-image:url('/api/reels/${r.id}/thumb')"` : "");

// Grid

let reels: Reel[] = [];
let filter: Category | null = null;
let query = "";

function tile(r: Reel): string {
  if (pending(r)) {
    return `<div class="tile">
      <div class="th waiting"><span class="ring${r.status === "running" ? " on" : ""}" role="img" aria-label="${r.status}"></span>
        <span class="mono mut">${r.status === "running" ? "reading" : "in line"}</span></div>
      <p class="t mut">${r.status === "running" ? "Watching a new reel…" : "Waiting for the scraper…"}</p></div>`;
  }
  return `<a class="tile" href="/?r=${r.id}">
    <div class="th c-${cat(r)}"${thumbStyle(r)}>${pill(r)}${r.duration ? `<span class="dur">${dur(r.duration)}</span>` : ""}</div>
    <p class="t">${esc(r.title ?? "")}</p></a>`;
}

function renderGrid() {
  const q = query.toLowerCase();
  const shown = reels.filter(
    (r) =>
      r.status !== "failed" &&
      (!filter || (r.status === "done" && r.category === filter)) &&
      (!q || `${r.title} ${r.summary}`.toLowerCase().includes(q)),
  );
  $("#grid").innerHTML = shown.length
    ? shown.map(tile).join("")
    : `<p class="empty mut">${reels.length ? "Nothing here yet." : "Share a reel from Instagram to unreel, or add one by link."}</p>`;
  $("#chips").innerHTML = FILTERS.map(
    ([name, c]) => `<button class="chip${c === filter ? " on" : ""}" data-c="${c ?? ""}" aria-pressed="${c === filter}">${name}</button>`,
  ).join("");
  const failed = reels.filter((r) => r.status === "failed");
  $("#failed").hidden = !failed.length;
  if (failed.length) {
    $("#failed-text").innerHTML = `<b>${failed.length} failed</b> <span class="mut">· ${esc(reason(failed[0].error))}</span>`;
    $("#failed-text").title = failed.map((r) => `${r.url}: ${r.error}`).join("\n");
  }
}

async function grid() {
  $("#grid-view").hidden = false;
  if (params.has("bad")) alert("That share had no Instagram reel or post link in it.");
  $("#chips").addEventListener("click", (e) => {
    const b = (e.target as HTMLElement).closest<HTMLButtonElement>("button");
    if (!b) return;
    filter = (b.dataset.c as Category) || null;
    renderGrid();
  });
  $("#search").addEventListener("click", () => {
    const q = $<HTMLInputElement>("#q");
    q.hidden = !q.hidden;
    if (!q.hidden) q.focus();
    else {
      q.value = query = "";
      renderGrid();
    }
  });
  $("#q").addEventListener("input", (e) => {
    query = (e.target as HTMLInputElement).value;
    renderGrid();
  });
  $("#retry").addEventListener("click", async () => {
    await Promise.all(reels.filter((r) => r.status === "failed").map((r) => api(`/api/reels/${r.id}/retry`, { method: "POST" })));
    load();
  });
  const dialog = $<HTMLDialogElement>("#add-dialog");
  $("#add").addEventListener("click", () => dialog.showModal());
  $("#add-cancel").addEventListener("click", () => dialog.close());
  $("#add-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = $<HTMLInputElement>("#add-url");
    try {
      await api("/api/reels", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: input.value }) });
      input.value = "";
      $("#add-error").hidden = true;
      dialog.close();
      load();
    } catch {
      $("#add-error").hidden = false;
    }
  });

  let timer = 0;
  async function load() {
    clearTimeout(timer);
    try {
      reels = await api<Reel[]>("/api/reels");
      renderGrid();
    } catch (e) {
      console.error(e);
    }
    if (reels.some(pending)) timer = setTimeout(load, 4000);
  }
  refresh = load;
  await load();
}

// Received: where the share target lands.

async function received(id: string) {
  $("#received-view").hidden = false;
  const step = (label: string, state: string, now = false) =>
    `<div class="li${state === "next" ? " mut" : ""}"><span${now ? ' class="b"' : ""}>${label}</span><span class="mono${state === "now" ? "" : " mut"}">${state}</span></div>`;
  let timer = 0;
  const tick = async () => {
    clearTimeout(timer);
    let r: Reel;
    try {
      r = await api<Reel>(`/api/reels/${id}`);
    } catch (e) {
      console.error(e);
      timer = setTimeout(tick, 3000);
      return;
    }
    const s = r.status;
    $<HTMLAnchorElement>("#back-ig").href = r.url;
    $("#recv-thumb").className = `recv-thumb c-${s === "done" ? cat(r) : "other"}`;
    if (r.thumb) $("#recv-thumb").style.backgroundImage = `url('/api/reels/${r.id}/thumb')`;
    $("#recv-dur").textContent = dur(r.duration);
    $("#recv-dur").hidden = !r.duration;
    $("#recv-label").textContent = s === "done" ? "Done" : s === "failed" ? "Failed" : "Received";
    $("#recv-title").textContent = s === "done" ? (r.title ?? "") : s === "failed" ? "Couldn’t read this one." : "Got it. Reading it now.";
    $("#recv-text").textContent =
      s === "done"
        ? (r.summary ?? "")
        : s === "failed"
          ? reason(r.error)
          : "It’ll be in your grid in a minute or two. You can go back to Instagram.";
    $("#steps").innerHTML = [
      step("Link saved", "done"),
      step("Waking the scraper", s === "queued" ? "now" : "done", s === "queued"),
      step(
        "Watching, listening and writing it up",
        s === "running" ? "now" : s === "done" ? "done" : s === "failed" ? "failed" : "next",
        s === "running",
      ),
    ].join("");
    $<HTMLElement>("#bar").style.width = { queued: "30%", running: "65%", done: "100%", failed: "100%" }[s];
    const open = $<HTMLAnchorElement>("#open");
    open.textContent = s === "done" ? "Open it" : "Open grid";
    open.href = s === "done" ? `/?r=${r.id}` : "/";
    $("#recv-retry").hidden = s !== "failed";
    if (pending(r)) timer = setTimeout(tick, 3000);
  };
  refresh = tick;
  $("#recv-retry").addEventListener("click", async () => {
    await api(`/api/reels/${id}/retry`, { method: "POST" });
    tick();
  });
  await tick();
}

// One reel

async function detail(id: string) {
  $("#detail-view").hidden = false;
  let timer = 0;
  const load = async () => {
    clearTimeout(timer);
    try {
      const r = await api<Reel>(`/api/reels/${id}`);
      showDetail(r);
      if (pending(r)) timer = setTimeout(load, 4000);
    } catch (e) {
      console.error(e);
      timer = setTimeout(load, 4000);
    }
  };
  refresh = load;
  await load();
}

function showDetail(r: Reel) {
  document.title = `${r.title ?? "Reel"} · unreel`;
  const hero = $("#hero");
  hero.className = `hero c-${cat(r)}`;
  if (r.thumb) hero.style.backgroundImage = `url('/api/reels/${r.id}/thumb')`;
  $("#meta").textContent = `${r.mine ? "you" : r.sharedBy} · ${ago(r.createdAt)}`;
  const watch = $<HTMLAnchorElement>("#watch");
  watch.href = r.url;
  $("#watch-text").textContent = r.duration ? `Watch original · ${dur(r.duration)}` : "Watch original";

  if (r.status !== "done") {
    $("#body").innerHTML = `<p class="lead">${r.status === "failed" ? esc(reason(r.error)) : "Still reading this one."}</p>`;
    return;
  }
  const from = (r.sources ?? []).map((s) => SOURCES[s] ?? s);
  const titles = (r.entities ?? []).filter((e) => e.type === "movie" || e.type === "tv");
  const others = (r.entities ?? []).filter((e) => !titles.includes(e) || r.category !== "movie");
  const md = markdown((r.markdown ?? "").replace(/^#\s+.+\n?/m, ""));
  $("#body").innerHTML = `
    <div class="head">${pill(r, true)}<h2>${esc(r.title ?? "")}</h2><p class="lead">${esc(r.summary ?? "")}</p>
      ${from.length ? `<p class="lbl">From ${esc(from.join(", "))}</p>` : ""}</div>
    ${r.category === "movie" && titles.length ? picks(titles) : ""}
    <div class="md">${md}</div>
    ${md.includes('class="est"') ? '<p class="mono est">~ estimated from the video</p>' : ""}
    ${others.length && r.category !== "movie" ? `<p class="lbl">Mentioned</p>${others.map(mention).join("")}` : ""}`;
}

// Films and shows open in couch potato: straight on the title once it's matched,
// otherwise through /remote/find, which finds it by name and year.
const COUCH_POTATO = "https://couch-potato.nicola-manoilov.workers.dev";

function couchUrl(e: Entity): string | null {
  if (e.type !== "movie" && e.type !== "tv") return null;
  if (e.match) return `${COUCH_POTATO}/remote/${e.match.mediaType}/${e.match.id}`;
  const q = new URLSearchParams({ title: e.name, type: e.type });
  if (e.year) q.set("year", String(e.year));
  return `${COUCH_POTATO}/remote/find?${q}`;
}

// The model sometimes writes "none" or "unknown" where it has nothing.
const meta = (e: Entity) =>
  [e.year, e.creator].filter((v) => v && !/^(none|unknown|n\/a)$/i.test(String(v).trim())).join(" · ");

// TMDB poster paths look like "/abc123.jpg"; anything else is left out rather than put in a style.
const poster = (e: Entity) =>
  e.match?.poster && /^\/[\w.-]+$/.test(e.match.poster) ? ` style="background-image:url(https://image.tmdb.org/t/p/w342${e.match.poster})"` : "";

function picks(titles: Entity[]): string {
  return `<div class="picks">${titles
    .map(
      (e, i) => `<a class="pick" href="${esc(couchUrl(e) ?? "#")}" target="_blank" rel="noopener" aria-label="Open ${esc(e.name)} in couch potato">
        <span class="poster s${i % 3}"${poster(e)}><span class="n">${i + 1}</span></span>
        <span class="t">${esc(e.name)}</span><span class="mono mut">${esc(meta(e))}</span></a>`,
    )
    .join("")}</div>`;
}

function mention(e: Entity): string {
  const url = couchUrl(e);
  const row = `<span>${esc(e.name)}</span><span class="mono mut">${esc(meta(e))}${url ? " ›" : ""}</span>`;
  return url
    ? `<a class="li" href="${esc(url)}" target="_blank" rel="noopener" aria-label="Open ${esc(e.name)} in couch potato">${row}</a>`
    : `<div class="li">${row}</div>`;
}

// Markdown: the subset the extraction prompt asks Gemini for. Escaped first, so it can't inject HTML.
function markdown(src: string): string {
  const out: string[] = [];
  let list: "ul" | "ol" | null = null;
  let para: string[] = [];
  let code: string[] | null = null;
  const flush = () => {
    if (para.length) out.push(`<p>${inline(para.join(" "))}</p>`);
    para = [];
  };
  const close = () => {
    if (list) out.push(`</${list}>`);
    list = null;
  };
  for (const line of src.split("\n")) {
    if (code) {
      if (line.trim().startsWith("```")) {
        out.push(`<pre><code>${esc(code.join("\n"))}</code></pre>`);
        code = null;
      } else code.push(line);
      continue;
    }
    let m: RegExpMatchArray | null;
    if (line.trim().startsWith("```")) {
      flush();
      close();
      code = [];
    } else if ((m = line.match(/^(#{1,6})\s+(.*)$/))) {
      flush();
      close();
      const level = Math.min(m[1].length + 1, 4);
      out.push(`<h${level}>${inline(m[2])}</h${level}>`);
    } else if ((m = line.match(/^\s*(?:([-*+])|(\d+)[.)])\s+(.*)$/))) {
      flush();
      const kind = m[1] ? "ul" : "ol";
      if (list !== kind) {
        close();
        out.push(`<${kind}>`);
        list = kind;
      }
      out.push(`<li>${inline(m[3])}</li>`);
    } else if (!line.trim()) {
      flush();
      close();
    } else {
      close();
      para.push(line.trim());
    }
  }
  if (code) out.push(`<pre><code>${esc(code.join("\n"))}</code></pre>`);
  flush();
  close();
  return out.join("");
}

function inline(s: string): string {
  return esc(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" rel="noopener" target="_blank">$1</a>')
    .replace(/~\s?[\d¼½¾⅓⅔⅛.,/–-]+(?:\s?[a-zA-Z]+\.?)?|\(estimated\)/g, '<span class="est">$&</span>');
}

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");
// Coming back from Instagram resumes the old page: reload whatever view is open.
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});
window.addEventListener("pageshow", (e) => {
  if (e.persisted) refresh();
});
const r = params.get("r");
const recv = params.get("received");
(r ? detail(r) : recv ? received(recv) : grid()).catch((e) => console.error(e));
