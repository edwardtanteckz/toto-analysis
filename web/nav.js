/* Shared navigation for every report page: game switch (top), page links (left rail), theme toggle.
 * The game lives in the URL hash (#toto / #4d) and is carried along when following a rail link.
 * Pages subscribe with NAV.onChange(fn) and may append page state to the hash with NAV.set(game, extra). */
(function () {
  "use strict";
  const GAME_HASH = { toto: "toto", fourd: "4d" }, HASH_GAME = { toto: "toto", "4d": "fourd" };
  const tabs = [...document.querySelectorAll(".seg .tab")];
  const links = [...document.querySelectorAll(".side [data-href]")];
  const parts = location.hash.slice(1).toLowerCase().split("/");
  const listeners = [];

  // links from before the report was split into pages (e.g. #4d/eda/year) go to the right page
  const OLD = { luck: "luck.html", eda: "eda.html" };
  if (PAGE === "picks" && OLD[parts[1]]) {
    location.replace(OLD[parts[1]] + "#" + [parts[0], ...parts.slice(2)].join("/"));
    return;
  }

  const NAV = {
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
    document.querySelectorAll("[data-game-link]").forEach((a) => { a.href = a.dataset.gameLink + h; });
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
  const PK = (typeof DATA !== "undefined" && DATA.picks) || {};
  const DRAW_DAYS = { toto: [1, 4], fourd: [0, 3, 6] };
  const drawAt = (iso) => Date.parse(iso + "T18:30:00+08:00");
  const sgDate = (iso, opts) => new Date(iso + "T12:00:00+08:00").toLocaleDateString("en-SG",
    { timeZone: "Asia/Singapore", day: "numeric", month: "short", ...opts });
  function nextDraw(game) {
    const iso = PK[game] && PK[game].next && PK[game].next.date;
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
    const btn = document.getElementById("nav-" + g), n = NAV.next[g];
    document.getElementById("next-" + g).textContent = n ? sgDate(n, { weekday: "short" }).replace(",", "") : "";
    btn.classList.toggle("is-next", g === NAV.upcoming);
    btn.title = n ? `${g === NAV.upcoming ? "Next draw" : "Following draw"}: ${sgDate(n, { weekday: "long", year: "numeric" })}, 6.30pm` : "";
  });

  window.NAV = NAV;
})();
