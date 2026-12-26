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
