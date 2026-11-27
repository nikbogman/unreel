# Generates docs/architecture.svg. Usage: python docs/architecture.py docs/architecture-icons.json docs/architecture.svg
# Same style as hive's docs/architecture.py.
import json, sys

I = json.load(open(sys.argv[1]))
W, H = 1240, 640
BG, CARD, LINE, MUTED, TEXT, HONEY, FRAME = "#15120D", "#221C15", "#3E3527", "#A89B84", "#EFE7D8", "#EBA53A", "#6E6352"
CHIP, CHIPLINE, CHIPTEXT = "#2C251B", "#4A3E2C", "#CFC3AE"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
out = []
add = out.append


def icon(name, x, y, color, size=24):
    add(f'<g transform="translate({x} {y}) scale({size / 24})"><path fill="{color}" d="{I[name]}"/></g>')


def hive_icon(x, y, size=24):
    add(f'<g transform="translate({x} {y}) scale({size / 64})"><polygon points="32,9 51.9,20.5 51.9,43.5 32,55 12.1,43.5 12.1,20.5" fill="none" stroke="{TEXT}" stroke-width="5" stroke-linejoin="round"/>'
        f'<polygon points="32,19.5 42.8,25.75 42.8,38.25 32,44.5 21.2,38.25 21.2,25.75" fill="{HONEY}"/></g>')


def unreel_icon(x, y, size=24):
    # The u in a rounded square, from docs/icon.svg's palette.
    k = size / 24
    add(f'<g transform="translate({x} {y}) scale({k})"><rect x="1" y="1" width="22" height="22" rx="6" fill="none" stroke="#FF7A3D" stroke-width="2"/>'
        f'<path d="M8 7v6a4 4 0 0 0 8 0V7" fill="none" stroke="#FFFFFF" stroke-width="2.4" stroke-linecap="round"/></g>')


def chip_w(t):
    return len(t) * 7.2 + 18


def chip(x, y, t, accent=None):
    w = chip_w(t)
    add(f'<rect x="{x}" y="{y}" width="{w:.0f}" height="24" rx="6" fill="{CHIP}" stroke="{accent or CHIPLINE}" stroke-width="1"/>')
    add(f'<text x="{x + 9}" y="{y + 16}" fill="{CHIPTEXT}" font-size="12" font-family="{MONO}">{t}</text>')
    return w


def chips(x, y, w, items, gap=8):
    cx, cy = x, y
    for t in items:
        cw = chip_w(t)
        if cx > x and cx + cw > x + w:
            cx, cy = x, cy + 32
        chip(cx, cy, t)
        cx += cw + gap


def card(x, y, w, h, title, sub=None, stroke=LINE, ic=None, mods=()):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{CARD}" stroke="{stroke}" stroke-width="1.5"/>')
    tx = x + 16
    if ic:
        ic(x + 16, y + 16)
        tx = x + 50
    add(f'<text x="{tx}" y="{y + 33}" fill="{TEXT}" font-size="16" font-weight="600">{title}</text>')
    cy = y + 50
    if sub:
        add(f'<text x="{x + 16}" y="{y + 60}" fill="{MUTED}" font-size="13">{sub}</text>')
        cy = y + 72
    if mods:
        chips(x + 16, cy, w - 32, mods)


def frame(x, y, w, h, title, sub, stroke=FRAME, dash=True, ic=None, icw=32):
    d = ' stroke-dasharray="8 6"' if dash else ""
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="none" stroke="{stroke}" stroke-width="1.5"{d}/>')
    tx = x + 18
    if ic:
        ic(x + 18, y + 14)
        tx = x + 18 + icw
    add(f'<text x="{tx}" y="{y + 31}" fill="{TEXT}" font-size="15" font-weight="600">{title}</text>')
    add(f'<text x="{tx + len(title) * 9 + 14}" y="{y + 31}" fill="{MUTED}" font-size="13">{sub}</text>')


def edge(d, label=None, lx=0, ly=0, color=MUTED, dashed=False, anchor="start"):
    m = "e" if color == HONEY else "a"
    da = ' stroke-dasharray="6 6"' if dashed else ""
    add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.5"{da} marker-end="url(#{m})"/>')
    if label:
        add(f'<text x="{lx}" y="{ly}" fill="{color}" font-size="12" text-anchor="{anchor}">{label}</text>')


add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Inter, -apple-system, Segoe UI, Roboto, sans-serif">')
add('<defs>' + ''.join(
    f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" fill="{c}"/></marker>'
    for i, c in (("a", MUTED), ("e", HONEY))) + '</defs>')
add(f'<rect width="{W}" height="{H}" rx="24" fill="{BG}"/>')

phone = lambda x, y: add(f'<g transform="translate({x} {y})" fill="none" stroke="#FF7A3D" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="3"/><path d="M10.5 18h3"/></g>')
go = lambda x, y: icon("go", x - 2, y - 6, "#00ADD8", 28)

# You
card(30, 200, 200, 90, "Phone", "Android share sheet", ic=phone)

# The app, on Cloudflare Pages
frame(260, 30, 280, 430, "Cloudflare Pages", "", stroke="#F3802066")
card(280, 80, 240, 200, "unreel", "the PWA and its API", stroke="#FF7A3D99", ic=unreel_icon,
     mods=["/share", "/api/reels", "_worker.js", "app.js", "sw.js"])
card(280, 340, 240, 96, "D1", "reels: url, status, result",
     ic=lambda x, y: icon("cfw", x, y, "#F38020"))

# hive, my self-hosting platform
frame(570, 30, 420, 580, "hive", "my self-hosting platform", stroke=HONEY + "99", ic=hive_icon)
card(590, 80, 380, 96, "hive-jobs", "the Jobs queue, on Cloudflare", stroke="#F3802088",
     ic=lambda x, y: icon("cfw", x, y, "#F38020"))
card(590, 210, 310, 80, "gateway", "on scout · wakes comb for Jobs", stroke="#00ADD899", ic=go)
frame(590, 330, 380, 260, "comb", "sleeps until needed", stroke=HONEY, dash=False,
      ic=lambda x, y: icon("amd", x - 4, y - 6, "#ED1C24", 30), icw=48)
bx, by = 610, 372
add(f'<rect x="{bx}" y="{by}" width="310" height="198" rx="12" fill="{CARD}" stroke="{HONEY}99" stroke-width="1.5"/>')
go(bx + 16, by + 16)
add(f'<text x="{bx + 50}" y="{by + 33}" fill="{TEXT}" font-size="16" font-weight="600">unreel bee worker</text>')
chip(bx + 16, by + 52, "bee", HONEY + "99")
add(f'<text x="{bx + 62}" y="{by + 68}" fill="{MUTED}" font-size="11" font-family="{MONO}">claims Jobs</text>')
edge(f"M{bx + 30} {by + 78} V {by + 106}", "JSON lines", bx + 40, by + 98)
chip(bx + 16, by + 108, "worker.py")
chips(bx + 16, by + 140, 280, ["Chromium on xvfb", "session.json"])

# Outside
card(1030, 380, 190, 80, "Instagram", "the reel or post", ic=lambda x, y: icon("instagram", x, y, "#FF0069"))
card(1030, 490, 190, 80, "Gemini", "reads it, writes JSON", ic=lambda x, y: icon("gemini", x, y, "#8E75B2"))

# Edges
edge("M230 245 H 278", "share", 238, 237)
edge("M400 280 V 338", "save, refresh", 408, 314)
edge("M520 130 H 588", "enqueue, get", 528, 122)
edge("M780 210 V 178", "WebSocket", 788, 198)
edge("M780 290 V 328", "Wake-on-LAN", 788, 314, color=HONEY, dashed=True)
edge("M920 400 H 945 V 178", "claim, done", 937, 312, anchor="end")
edge("M920 420 H 1028", "fetch", 976, 412)
edge("M920 530 H 1028", "extract", 970, 522)
add('</svg>')
open(sys.argv[2], "w", encoding="utf-8").write("".join(out))
