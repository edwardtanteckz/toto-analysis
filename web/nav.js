/* Shared navigation for every page: header links, the game switch (on pages that have one) and the theme button.
 * The game lives in the URL hash (#toto / #4d) and is carried along when following a header link.
 * Pages subscribe with NAV.onChange(fn) and may append page state to the hash with NAV.set(game, extra). */
(function () {
  "use strict";
  const GAME_HASH = { toto: "toto", fourd: "4d" }, HASH_GAME = { toto: "toto", "4d": "fourd" };
  const tabs = [...document.querySelectorAll(".seg .tab[data-game]")];
  const links = [...document.querySelectorAll(".site-head [data-href]")];
  const parts = location.hash.slice(1).toLowerCase().split("/");
  const listeners = [];

  // links from before the site was split into pages (e.g. index.html#4d/eda/year) go to the right page
  const OLD = { picks: "picks.html", luck: "luck.html", eda: "eda.html" };
  if (PAGE === "home" && OLD[parts[1]]) {
    location.replace(OLD[parts[1]] + "#" + [parts[0], ...parts.slice(2)].join("/"));
    return;
  }

  const MARK_OK = '<svg viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="7" fill="var(--good-mark)"/><path d="M3.8 7.2 6 9.4l4.2-4.6" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const MARK_FLAG = '<svg viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="6.2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M7 3.8v3.7M7 9.8v.4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>';

  const NAV = {
    // a test's result, worded the same on every page
    result: (ok) => `<span class="verdict ${ok ? "ok" : "flag"}">${ok ? MARK_OK + "Not unusual" : MARK_FLAG + "Unusual"}</span>`,
    game: HASH_GAME[parts[0]] || null,   // null: the page picks its default
    hashExtra: parts.slice(1),            // page state after the game, e.g. ["year"] on the EDA page
    extra: "",
    onChange(fn) { listeners.push(fn); },
    set(game, extra) {
      const changed = game && game !== NAV.game;
      if (game) NAV.game = game;
      if (extra !== undefined) NAV.extra = extra;
      sync();
      if (changed) listeners.forEach((fn) => fn(NAV.game));
    },
  };

  function sync() {
    tabs.forEach((b) => {
      const on = b.dataset.game === NAV.game;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    const h = "#" + GAME_HASH[NAV.game];
    links.forEach((a) => { a.href = a.dataset.href + h; });
    const full = h + (NAV.extra ? "/" + NAV.extra : "");
    if (location.hash !== full) history.replaceState(null, "", full);
  }

  tabs.forEach((b, i) => {
    b.addEventListener("click", () => { if (!b.disabled) NAV.set(b.dataset.game); });
    b.addEventListener("keydown", (e) => {
      const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!d) return;
      e.preventDefault();
      const nb = tabs[(i + d + tabs.length) % tabs.length];
      if (!nb.disabled) { nb.click(); nb.focus(); }
    });
  });

  // theme: follows the system until toggled (not remembered, so a reload follows the system again)
  const redraw = () => window.WGLCharts && window.WGLCharts.renderAll();
  document.getElementById("theme").addEventListener("click", () => {
    const root = document.documentElement;
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    redraw();
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", redraw);

  // Next draw per game: the picks' draw date if it is still ahead (6.30pm SGT), else the next regular
  // draw day (TOTO Mon/Thu, 4D Wed/Sat/Sun), in case the page is opened after a draw but before a rebuild.
  // Pages built without the picks (deep tests, RL agent) show no date: holiday draws move, so a guess could be wrong.
  const PK = (typeof DATA !== "undefined" && DATA.picks) || {};
  const DRAW_DAYS = { toto: [1, 4], fourd: [0, 3, 6] };
  const drawAt = (iso) => Date.parse(iso + "T18:30:00+08:00");
  const sgDate = (iso, opts) => new Date(iso + "T12:00:00+08:00").toLocaleDateString("en-SG",
    { timeZone: "Asia/Singapore", day: "numeric", month: "short", ...opts });
  function nextDraw(game) {
    if (!PK[game]) return null;
    const iso = PK[game].next && PK[game].next.date;
    if (iso && drawAt(iso) > Date.now()) return iso;
    for (let i = 0; i < 8; i++) {
      const d = new Date(Date.now() + 8 * 3600e3 + i * 86400e3);  // Singapore wall-clock date
      const day = d.toISOString().slice(0, 10);
      if (DRAW_DAYS[game].includes(d.getUTCDay()) && drawAt(day) > Date.now()) return day;
    }
    return null;
  }
  NAV.next = { toto: nextDraw("toto"), fourd: nextDraw("fourd") };
  NAV.upcoming = !NAV.next.fourd || (NAV.next.toto && NAV.next.toto <= NAV.next.fourd) ? "toto" : "fourd";
  ["toto", "fourd"].forEach((g) => {
    const n = NAV.next[g], tab = document.getElementById("next-" + g);
    if (tab) tab.textContent = n ? sgDate(n, { weekday: "short" }).replace(",", "") : "";
    document.querySelectorAll(`[data-next="${g}"]`).forEach((el) => {
      if (n) el.textContent = sgDate(n, { weekday: "short", year: "numeric" }).replace(",", "") + ", 6.30pm";
    });
  });

  window.NAV = NAV;
})();
