"""The look of the site: Tanny's and Temporal Typing's theme, for wide tables."""

from __future__ import annotations

import html

NAME = "TLA⁺ Arena"
TAGLINE = "An in-depth analysis of TLA⁺ model checkers: conformance first, then performance, on the same inputs."
REPO = "https://github.com/soasme/tlaplus-arena"
DOMAIN = "tlaplus-arena.julin.ai"
SITE_URL = f"https://{DOMAIN}"
ECOSYSTEM = [
    ("FuzzTLA", "https://tlaplus.github.io/fuzztla/"),
    ("TLA⁺ Examples", "https://github.com/tlaplus/Examples"),
]

# A podium: three bars, the middle one highest.
LOGO_SVG = """<svg class="brand-mark" viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true">
  <path d="M3 20h18" stroke="currentColor" stroke-width="2"/>
  <path d="M6 20v-7M12 20V5M18 20v-10" stroke="var(--accent)" stroke-width="3"/>
</svg>"""
LOGO_FILE = (
    LOGO_SVG.replace('class="brand-mark" ', 'xmlns="http://www.w3.org/2000/svg" ')
    .replace("currentColor", "#1c1917")
    .replace("var(--accent)", "#0e7490")
)

GITHUB_SVG = """<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
  <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.57.1.78-.25.78-.55v-1.94c-3.2.7-3.87-1.54-3.87-1.54-.52-1.33-1.28-1.68-1.28-1.68-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.76 2.7 1.25 3.36.96.1-.75.4-1.25.73-1.54-2.55-.29-5.23-1.28-5.23-5.68 0-1.25.45-2.28 1.18-3.08-.12-.29-.51-1.46.11-3.04 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.78 0c2.2-1.49 3.17-1.18 3.17-1.18.62 1.58.23 2.75.11 3.04.74.8 1.18 1.83 1.18 3.08 0 4.41-2.69 5.38-5.25 5.67.41.36.78 1.06.78 2.14v3.17c0 .31.21.66.79.55A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z"/>
</svg>"""

CSS = r"""
:root {
  --bg: #ffffff;
  --surface: #f5f5f4;
  --fg: #1c1917;
  --text: #292524;
  --muted: #57534e;
  --line: #d6d3d1;
  --line-soft: #e7e5e4;
  --accent: #0e7490;
  --accent-hover: #155e75;
  --series-1: #257de0;
  --series-2: #f47230;
  --series-3: #00b894;
  --series-4: #f2a600;
  --series-5: #ec4647;
  --series-6: #6a4ce2;
  --series-7: #008a17;
  --series-8: #ee7fac;
  --ok: #16a34a;
  --muted-bar: #9ca3af;
  --warn-red: #ef4444;
  --deep-red: #991b1b;
  --ramp-s: 68%;
  --ramp-l: 44%;
  --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}
[data-theme="dark"] {
  --bg: #141413;
  --surface: #1c1b1a;
  --fg: #f5f5f4;
  --text: #d6d3d1;
  --muted: #a8a29e;
  --line: #2e2c2a;
  --line-soft: #242321;
  --accent: #38b2c4;
  --accent-hover: #67d3e3;
  --series-1: #338ced;
  --series-2: #e76624;
  --series-3: #00a888;
  --series-4: #d28e05;
  --series-5: #eb6263;
  --series-6: #9887ef;
  --series-7: #0aac23;
  --series-8: #e24d8b;
  --ok: #22c55e;
  --muted-bar: #78716c;
  --warn-red: #f87171;
  --deep-red: #b91c1c;
  --ramp-s: 72%;
  --ramp-l: 56%;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font-family: var(--font-sans); font-size: 15px; line-height: 1.65; }
a { color: var(--accent); text-decoration: none; }
a:hover { color: var(--accent-hover); text-decoration: underline; }

.site-header { position: sticky; top: 0; z-index: 40; height: 52px; background: var(--bg); border-bottom: 1px solid var(--line); }
.header-inner { max-width: 1480px; height: 100%; margin: 0 auto; padding: 0 20px; display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.header-left { display: flex; align-items: center; gap: 22px; min-width: 0; }
.menu-toggle { display: none; background: none; border: 1px solid var(--line); border-radius: 3px; color: var(--fg); padding: 4px 8px; cursor: pointer; font-size: 15px; line-height: 1; }
.brand { display: inline-flex; align-items: center; gap: 8px; color: var(--fg); font-weight: 700; font-size: 15px; letter-spacing: -0.01em; white-space: nowrap; }
.brand:hover { color: var(--fg); text-decoration: none; }
.top-nav { display: flex; align-items: center; gap: 16px; }
.top-nav a { font-size: 14px; color: var(--muted); white-space: nowrap; }
.top-nav a:hover { color: var(--fg); text-decoration: none; }
.top-nav a.active { color: var(--fg); font-weight: 600; }
.header-right { display: flex; align-items: center; gap: 8px; }
.icon-btn { display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 30px; border-radius: 3px; border: 1px solid transparent; background: transparent; color: var(--muted); cursor: pointer; }
.icon-btn:hover { color: var(--fg); border-color: var(--line); text-decoration: none; }

.layout { max-width: 1480px; margin: 0 auto; display: grid; grid-template-columns: 236px minmax(0, 1fr); min-height: calc(100vh - 52px); }
.sidebar { position: sticky; top: 52px; height: calc(100vh - 52px); overflow-y: auto; padding: 20px 14px 40px 20px; border-right: 1px solid var(--line-soft); }
.nav-group { margin-bottom: 18px; }
.nav-group-title { font-size: 12px; font-weight: 700; color: var(--fg); margin: 0 0 6px; }
.nav-list { list-style: none; margin: 0; padding: 0; }
.nav-list a { display: block; padding: 3px 0 3px 10px; font-size: 13.5px; color: var(--muted); border-left: 2px solid transparent; }
.nav-list a:hover { color: var(--fg); text-decoration: none; }
.nav-list a.active { color: var(--fg); border-left-color: var(--accent); font-weight: 600; }

.content-col { min-width: 0; padding: 28px 40px 64px; }
.content-inner { max-width: 1040px; margin: 0 auto; min-width: 0; }
.breadcrumbs { font-size: 12.5px; color: var(--muted); margin-bottom: 4px; }
.content-inner h1 { margin: 0 0 16px; font-size: 28px; line-height: 1.22; letter-spacing: -0.02em; color: var(--fg); }
.content-inner h2 { margin: 34px 0 10px; padding-bottom: 5px; border-bottom: 1px solid var(--line-soft); font-size: 20px; line-height: 1.3; color: var(--fg); }
.content-inner h3 { margin: 22px 0 8px; font-size: 16px; color: var(--fg); }
.content-inner p { margin: 0 0 14px; max-width: 760px; }
.content-inner p.lead { font-size: 16px; color: var(--fg); }
.content-inner ul, .content-inner ol { margin: 0 0 14px; padding-left: 22px; max-width: 760px; }
.content-inner li { margin-bottom: 5px; }
.content-inner code { font-family: var(--font-mono); font-size: 0.87em; background: var(--surface); color: var(--fg); padding: 1px 4px; border-radius: 3px; }
.content-inner pre { margin: 8px 0 16px; padding: 12px 14px; overflow-x: auto; background: var(--surface); border: 1px solid var(--line-soft); border-radius: 3px; font-size: 12.5px; line-height: 1.5; }
.content-inner pre code { background: transparent; padding: 0; }
.table-wrap { overflow-x: auto; max-width: 100%; margin: 12px 0 18px; }
.content-inner table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
.content-inner th, .content-inner td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line-soft); vertical-align: top; white-space: nowrap; }
.content-inner th { white-space: normal; vertical-align: bottom; line-height: 1.3; }
.content-inner th { font-weight: 600; color: var(--fg); border-bottom: 1px solid var(--line); background: var(--surface); }
.content-inner th.num, .content-inner td.num { text-align: right; font-variant-numeric: tabular-nums; }
.content-inner td.wrap { white-space: normal; min-width: 200px; }
[role="tablist"] { display: flex; gap: 4px; border-bottom: 1px solid var(--line-soft); margin: 12px 0 8px; }
[role="tab"] { font: inherit; font-size: 14px; color: var(--muted); background: none; border: 0; border-bottom: 2px solid transparent; margin-bottom: -1px; padding: 6px 12px; cursor: pointer; }
[role="tab"]:hover { color: var(--text); }
[role="tab"][aria-selected="true"] { color: var(--fg); font-weight: 600; border-bottom-color: var(--accent); }
th[data-sort] { cursor: pointer; user-select: none; }
th[data-sort]:hover { color: var(--accent); }
th[data-sort][aria-sort="ascending"]::after { content: " ▲"; font-size: 9px; }
th[data-sort][aria-sort="descending"]::after { content: " ▼"; font-size: 9px; }
.muted { color: var(--muted); }
.agree { color: color-mix(in srgb, var(--ok) 70%, var(--fg)); }
.non-agree { color: color-mix(in srgb, var(--warn-red) 70%, var(--fg)); font-weight: 700; }
.bad { color: var(--fg); font-weight: 700; }
details { margin: 6px 0 12px; }
.provenance { margin-top: 48px; padding-top: 10px; border-top: 1px solid var(--line-soft); font-size: 12.5px; color: var(--muted); }
summary { cursor: pointer; color: var(--fg); }

.admonition { margin: 16px 0; padding: 10px 14px; background: var(--surface); border-left: 3px solid var(--accent); font-size: 14px; max-width: 760px; }
.admonition.warning { border-left-color: #b45309; }
.admonition-title { font-weight: 600; color: var(--fg); margin-bottom: 4px; }
.admonition-body p:last-child { margin-bottom: 0; }

/* Charts: inline SVG, colored by class so they follow the theme */
.chart { margin: 20px 0 24px; max-width: 640px; }
.chart-title { font-size: 14px; font-weight: 600; color: var(--fg); margin-bottom: 4px; }
.chart svg { display: block; overflow: visible; }
.chart figcaption { font-size: 12.5px; margin-top: 6px; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 4px 0 8px; font-size: 12.5px; color: var(--muted); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; }
.t-label { fill: var(--text); font-size: 12px; }
.t-value { fill: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.mark { cursor: default; outline: none; }
.mark:hover, .mark:focus { opacity: 0.72; }
.s-1 { fill: var(--series-1); background: var(--series-1); }
.s-2 { fill: var(--series-2); background: var(--series-2); }
.s-3 { fill: var(--series-3); background: var(--series-3); }
.s-4 { fill: var(--series-4); background: var(--series-4); }
.g-agree, .f-closed { fill: var(--ok); background: var(--ok); }
.g-unsupported { fill: var(--muted-bar); background: var(--muted-bar); }
.g-failed { fill: var(--deep-red); background: var(--deep-red); }
.g-disputed, .f-open { fill: var(--warn-red); background: var(--warn-red); }
.j-0 { fill: var(--series-5); background: var(--series-5); }
.j-1 { fill: var(--series-6); background: var(--series-6); }
.j-2 { fill: var(--series-7); background: var(--series-7); }
.j-3 { fill: var(--series-8); background: var(--series-8); }
.tip { position: fixed; z-index: 100; display: none; pointer-events: none; max-width: 360px; padding: 5px 9px; border-radius: 3px; background: var(--fg); color: var(--bg); font-size: 12px; line-height: 1.4; }

.sidebar-backdrop { display: none; }
@media (max-width: 820px) {
  .layout { grid-template-columns: minmax(0, 1fr); }
  .header-inner { padding: 0 12px; gap: 8px; }
  .menu-toggle { display: inline-flex; }
  .top-nav { display: none; }
  .sidebar { position: fixed; top: 52px; left: 0; bottom: 0; width: 260px; z-index: 60; background: var(--bg); transform: translateX(-100%); transition: transform 0.14s ease-out; }
  .sidebar.open { transform: translateX(0); }
  .sidebar-backdrop.open { display: block; position: fixed; inset: 52px 0 0 0; background: rgba(20, 20, 19, 0.35); z-index: 50; }
  .content-col { padding: 20px 16px 48px; }
}
"""

JS = r"""
(function() {
  const root = document.documentElement;
  const themeBtn = document.getElementById("theme-toggle");
  function setTheme(t) {
    root.setAttribute("data-theme", t);
    try { localStorage.setItem("docs-theme", t); } catch (_) {}
    themeBtn.textContent = t === "dark" ? "☀" : "☾";
  }
  let saved = null;
  try { saved = localStorage.getItem("docs-theme"); } catch (_) {}
  setTheme(saved || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  themeBtn.addEventListener("click", () => setTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark"));

  const menuBtn = document.getElementById("menu-toggle");
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  function toggle(open) { sidebar.classList.toggle("open", open); backdrop.classList.toggle("open", open); }
  menuBtn.addEventListener("click", () => toggle(!sidebar.classList.contains("open")));
  backdrop.addEventListener("click", () => toggle(false));

  // A link to a closed <details> opens it.
  function openTarget() {
    const el = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (el && el.tagName === "DETAILS") el.open = true;
  }
  openTarget();
  window.addEventListener("hashchange", openTarget);

  // Tooltips: a mark's data-tip, on hover and on keyboard focus.
  const tip = document.createElement("div");
  tip.className = "tip";
  document.body.appendChild(tip);
  function show(text, x, y) {
    tip.textContent = text;
    tip.style.display = "block";
    tip.style.left = Math.min(x + 14, window.innerWidth - tip.offsetWidth - 8) + "px";
    tip.style.top = (y + 14) + "px";
  }
  document.querySelectorAll("[data-tip]").forEach((el) => {
    el.addEventListener("pointermove", (ev) => show(el.dataset.tip, ev.clientX, ev.clientY));
    el.addEventListener("pointerleave", () => { tip.style.display = "none"; });
    el.addEventListener("focus", () => { const r = el.getBoundingClientRect(); show(el.dataset.tip, r.left, r.bottom); });
    el.addEventListener("blur", () => { tip.style.display = "none"; });
  });

  // Tabs: a click or an arrow key shows a tab's panel and hides its siblings'.
  document.querySelectorAll('[role="tablist"]').forEach((list) => {
    const tabs = [...list.querySelectorAll('[role="tab"]')];
    function select(tab) {
      tabs.forEach((t) => {
        const on = t === tab;
        t.setAttribute("aria-selected", on);
        t.tabIndex = on ? 0 : -1;
        document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
      });
      tab.focus();
    }
    tabs.forEach((tab, i) => {
      tab.addEventListener("click", () => select(tab));
      tab.addEventListener("keydown", (ev) => {
        const step = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
        if (step) select(tabs[(i + step + tabs.length) % tabs.length]);
      });
    });
  });

  // Sortable columns: a header with data-sort sorts its table's body by the
  // cells' data-v (a number, empty last) or their text.
  document.querySelectorAll("th[data-sort]").forEach((th) => {
    th.addEventListener("click", () => {
      const table = th.closest("table");
      const body = table.tBodies[0];
      const col = Number(th.dataset.sort);
      const asc = th.getAttribute("aria-sort") !== "ascending";
      table.querySelectorAll("th[data-sort]").forEach((h) => h.removeAttribute("aria-sort"));
      th.setAttribute("aria-sort", asc ? "ascending" : "descending");
      const key = (row) => {
        const cell = row.cells[col];
        const v = cell.dataset.v;
        return v === undefined ? cell.textContent.trim().toLowerCase() : v === "" ? null : Number(v);
      };
      const rows = [...body.rows].sort((a, b) => {
        const x = key(a), y = key(b);
        if (x === null || y === null) return (x === null) - (y === null);
        return (x < y ? -1 : x > y ? 1 : 0) * (asc ? 1 : -1);
      });
      rows.forEach((r) => body.appendChild(r));
    });
  });
})();
"""


def page_href(slug: str) -> str:
    return f"{slug}/index.html" if slug else "index.html"


def rel_root(slug: str) -> str:
    return "../" * len(slug.split("/")) if slug else ""


def sidebar(pages: list[dict], current: str, root: str) -> str:
    sections: dict[str, list[str]] = {}
    for p in pages:
        active = ' class="active"' if p["slug"] == current else ""
        sections.setdefault(p["section"], []).append(
            f'<li><a href="{root}{page_href(p["slug"])}"{active}>{html.escape(p["title"])}</a></li>'
        )
    sections["Sources"] = [f'<li><a href="{url}">{html.escape(name)} &nearr;</a></li>' for name, url in ECOSYSTEM]
    return "\n".join(
        f'<div class="nav-group"><div class="nav-group-title">{html.escape(s)}</div>'
        f'<ul class="nav-list">{"".join(links)}</ul></div>'
        for s, links in sections.items()
    )


def render(pages: list[dict], index: int, tabs: list[tuple[str, str]], footer: str) -> str:
    p = pages[index]
    slug, root = p["slug"], rel_root(p["slug"])
    title = NAME if not slug else f"{p['title']} — {NAME}"
    url = f"{SITE_URL}/{slug + '/' if slug else ''}"
    nav = "".join(f'<a href="{root}{page_href(s)}"{' class="active"' if s == slug else ""}>{html.escape(t)}</a>' for s, t in tabs)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(p["description"])}">
<link rel="canonical" href="{url}">
<link rel="icon" type="image/svg+xml" href="{root}assets/logo.svg">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{NAME}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(p["description"])}">
<meta property="og:url" content="{url}">
<script>(function(){{try{{var t=localStorage.getItem("docs-theme");if(t)document.documentElement.setAttribute("data-theme",t);}}catch(_){{}}}})();</script>
<link rel="stylesheet" href="{root}assets/site.css">
</head>
<body>
<header class="site-header">
  <div class="header-inner">
    <div class="header-left">
      <button class="menu-toggle" id="menu-toggle" type="button" aria-label="Menu">&#9776;</button>
      <a class="brand" href="{root}index.html">{LOGO_SVG}<span>{NAME}</span></a>
      <nav class="top-nav" aria-label="Primary navigation">{nav}</nav>
    </div>
    <div class="header-right">
      <button class="icon-btn" id="theme-toggle" type="button" title="Toggle theme" aria-label="Toggle theme">&#9790;</button>
      <a class="icon-btn" href="{REPO}" title="GitHub" aria-label="GitHub">{GITHUB_SVG}</a>
    </div>
  </div>
</header>
<div class="sidebar-backdrop" id="sidebar-backdrop"></div>
<div class="layout">
  <nav class="sidebar" id="sidebar" aria-label="Pages">{sidebar(pages, slug, root)}</nav>
  <main class="content-col">
    <article class="content-inner">
      <div class="breadcrumbs">{html.escape(p["section"])}</div>
      <h1>{html.escape(p["title"])}</h1>
      {p["body"].replace("{ROOT}", root)}
      <footer class="provenance">{footer}</footer>
    </article>
  </main>
</div>
<script src="{root}assets/site.js"></script>
</body>
</html>
"""
