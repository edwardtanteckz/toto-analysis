/* Page logic: builds every chart spec from DATA and wires up controls. */
(function () {
  "use strict";
  const W = window.WGLCharts;
  const $ = (id) => document.getElementById(id);
  const T = DATA.toto, F = DATA.fourd;
  const fmt = (v, d = 0) => Number(v).toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: d });
  const fmtP = (p) => (p == null || isNaN(p) ? "–" : p < 0.001 ? "<0.001" : p.toFixed(3));
  const money = (v) => (v == null ? "–" : "$" + fmt(v));
  const intTicks = (lo, hi, step) => { const o = []; for (let v = lo; v <= hi; v += step) o.push({ v, label: String(v) }); return o; };
  const BAR_R = 4;

  const sgDate = (iso, opts) => new Date(iso + "T12:00:00+08:00").toLocaleDateString("en-SG",
    { timeZone: "Asia/Singapore", day: "numeric", month: "short", ...opts });

  // ---------------- theme: follows the system until toggled (not remembered, so a reload follows the system again)
  $("theme").addEventListener("click", () => {
    const root = document.documentElement;
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    W.renderAll();
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => W.renderAll());

  // ---------------- game tabs: open on whichever draw comes next
  const tabs = [...document.querySelectorAll(".seg .tab")];
  function selectTab(name, focus) {
    tabs.forEach((b) => {
      const on = b.dataset.tab === name;
      b.setAttribute("aria-selected", on);
      b.tabIndex = on ? 0 : -1;
      if (on && focus) b.focus();
    });
    $("tab-toto").hidden = name !== "toto";
    $("tab-fourd").hidden = name !== "fourd";
    W.renderAll();
  }
  tabs.forEach((b, i) => {
    b.addEventListener("click", () => selectTab(b.dataset.tab));
    b.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      selectTab(tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length].dataset.tab, true);
    });
  });

  // Next draw per game: the picks' draw date if it is still ahead (6.30pm SGT), else the next regular
  // draw day (TOTO Mon/Thu, 4D Wed/Sat/Sun), in case the page is opened after a draw but before a rebuild.
  const DRAW_DAYS = { toto: [1, 4], fourd: [0, 3, 6] };
  const drawAt = (iso) => Date.parse(iso + "T18:30:00+08:00");
  function nextDraw(game) {
    const iso = DATA.picks[game] && DATA.picks[game].next && DATA.picks[game].next.date;
    if (iso && drawAt(iso) > Date.now()) return iso;
    for (let i = 0; i < 8; i++) {
      const d = new Date(Date.now() + 8 * 3600e3 + i * 86400e3);  // Singapore wall-clock date
      const day = d.toISOString().slice(0, 10);
      if (DRAW_DAYS[game].includes(d.getUTCDay()) && drawAt(day) > Date.now()) return day;
    }
    return null;
  }
  const next = { toto: nextDraw("toto"), fourd: nextDraw("fourd") };
  const upcoming = !next.fourd || (next.toto && next.toto <= next.fourd) ? "toto" : "fourd";
  ["toto", "fourd"].forEach((g) => {
    const el = $("next-" + g), btn = $("nav-" + g);
    el.textContent = next[g] ? sgDate(next[g], { weekday: "short" }).replace(",", "") : "";
    btn.classList.toggle("is-next", g === upcoming);
    btn.title = next[g] ? `${g === upcoming ? "Next draw" : "Following draw"}: ${sgDate(next[g], { weekday: "long", year: "numeric" })}, 6.30pm` : "";
  });

  if (!W.supported()) $("nogl").hidden = false;
  const fromHash = { "#4d": "fourd", "#toto": "toto" }[location.hash.toLowerCase()];
  selectTab(fromHash || upcoming);

  // ---------------- shared builders
  function histSpec(hist, observed, title) {
    const { counts, edges } = hist;
    const max = Math.max(...counts);
    const xs = [Math.min(edges[0], observed), Math.max(edges[edges.length - 1], observed)];
    const span = xs[1] - xs[0] || 1;
    xs[0] -= span * 0.03; xs[1] += span * 0.03;
    const dec = span < 2 ? 3 : span < 20 ? 1 : 0;
    return {
      x: xs, y: [0, max * 1.1], height: 220,
      xTicks: W.niceTicks(xs[0], xs[1], 5, (v) => fmt(v, dec)), yTicks: W.niceTicks(0, max * 1.1, 4),
      xTitle: title, yTitle: "simulations",
      marks: [
        { type: "rect", round: 2, items: counts.map((c, i) => ({
          x0: edges[i], x1: edges[i + 1] - (edges[1] - edges[0]) * 0.12, y0: 0, y1: c, color: "var(--band)", alpha: 0.55,
          tip: `<b>${fmt(edges[i], dec)} – ${fmt(edges[i + 1], dec)}</b><br>${fmt(c)} of ${fmt(DATA.mc_sims)} fair simulations`,
        })) },
        { type: "vline", x: observed, color: "var(--series-2)", width: 2 },
      ],
      legend: [{ label: "fair simulations", color: "var(--band)", kind: "swatch" }, { label: `observed = ${fmt(observed, dec)}`, color: "var(--series-2)", kind: "line" }],
    };
  }

  function testsTable(el, tests, nullHists, onSelect) {
    const rows = tests.map((t) => {
      const ok = t.q_bh >= 0.05;
      const has = !!nullHists[t.id];
      return `<tr data-id="${t.id}" class="${has ? "clickable" : ""}" title="${t.question}">
        <td>${t.name}<div class="muted">${t.question}</div></td>
        <td class="num">${fmt(t.stat, Math.abs(t.stat) < 10 ? 3 : 1)}</td>
        <td class="num">${fmtP(t.p)}${t.p_mc != null ? "" : "<span class='muted'>*</span>"}</td>
        <td class="num">${fmtP(t.q_bh)}</td>
        <td><span class="verdict ${ok ? "ok" : "flag"}">${ok ? "✓ Fair" : "⚠ Unusual"}</span></td></tr>`;
    }).join("");
    el.innerHTML = `<thead><tr><th>Test</th><th class="num">Statistic</th><th class="num">p</th><th class="num">q (BH)</th><th>Verdict</th></tr></thead><tbody>${rows}</tbody>
      <tfoot><tr><td colspan="5" class="muted">* classical (analytic) p-value; others are empirical from ${fmt(DATA.mc_sims)} simulations.</td></tr></tfoot>`;
    el.querySelectorAll("tr.clickable").forEach((tr) => tr.addEventListener("click", () => {
      el.querySelectorAll("tr").forEach((x) => x.classList.toggle("sel", x === tr));
      onSelect(tests.find((t) => t.id === tr.dataset.id));
    }));
    const first = el.querySelector("tr.clickable");
    if (first) first.classList.add("sel");
    return tests.find((t) => nullHists[t.id]);
  }

  function observedVsExpected(labels, observed, expected, opts = {}) {
    const max = Math.max(...observed, ...expected) * 1.12;
    const n = labels.length;
    return {
      x: [-0.6, n - 0.4], y: [0, max], height: opts.height || 240, pad: { b: opts.padB || 30 },
      xTicks: labels.map((l, i) => ({ v: i, label: String(l) })), yTicks: W.niceTicks(0, max, 4),
      xTitle: opts.xTitle, yTitle: opts.yTitle || "count",
      marks: [
        { type: "rect", round: BAR_R, items: observed.map((o, i) => ({
          x0: i - 0.32, x1: i + 0.32, y0: 0, y1: o, color: "var(--series-1)",
          tip: `<b>${labels[i]}</b><br>Observed: ${fmt(o)}<br>Expected: ${fmt(expected[i], 1)}<br>Ratio: ${expected[i] ? fmt(o / expected[i], 2) : "–"}×`,
        })) },
        { type: "rect", round: 0, items: expected.map((e, i) => ({ x0: i - 0.42, x1: i + 0.42, y0: e - max * 0.004, y1: e + max * 0.004, color: "var(--text-1)" })) },
      ],
      legend: [{ label: "observed", color: "var(--series-1)" }, { label: "expected if fair", color: "var(--text-1)", kind: "line" }],
    };
  }

  function lineOverBars(labelsX, observed, expected, opts) {
    const max = Math.max(...observed, ...expected) * 1.12;
    const step = opts.tickStep || 1;
    return {
      x: [opts.x0 - 0.6, opts.x0 + observed.length - 0.4], y: [0, max], height: opts.height || 240,
      xTicks: labelsX.map((l, i) => ({ v: opts.x0 + i, label: l })).filter((_, i) => i % step === 0),
      yTicks: W.niceTicks(0, max, 4), xTitle: opts.xTitle, yTitle: opts.yTitle || "count",
      marks: [
        { type: "rect", round: 2, hitBand: true, items: observed.map((o, i) => ({
          x0: opts.x0 + i - 0.38, x1: opts.x0 + i + 0.38, y0: 0, y1: o, color: "var(--series-1)",
          tip: `<b>${opts.tipLabel(i)}</b><br>Observed: ${fmt(o)}<br>Expected: ${fmt(expected[i], 1)}`,
        })) },
        { type: "line", points: expected.map((e, i) => [opts.x0 + i, e]), color: "var(--series-2)", width: 2 },
      ],
      legend: [{ label: "observed", color: "var(--series-1)" }, { label: opts.expLabel || "expected if fair", color: "var(--series-2)", kind: "line" }],
    };
  }

  // ---------------- time slices (this year / same month across years / top 3 per year)
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  function monthSelect(el, lastIso) {
    el.innerHTML = MONTHS.map((m, i) => `<option value="${i + 1}">${m}</option>`).join("");
    el.value = String(Number(lastIso.slice(5, 7)));
  }
  // top-k of a {key: count} map, ties broken by key; tied_more = others sharing the k-th count
  function topCounts(counts, k) {
    const ranked = Object.entries(counts).sort((a, b) => b[1] - a[1] || Number(a[0]) - Number(b[0]));
    const top = ranked.slice(0, k), cut = top.length ? top[top.length - 1][1] : 0;
    return { top: top.map(([number, count]) => ({ number, count })), tied_more: ranked.slice(k).filter((r) => r[1] === cut).length };
  }
  function yearTopTable(el, rows, cell) {
    el.innerHTML = `<thead><tr><th>Year</th><th class="num">Draws</th><th>#1</th><th>#2</th><th>#3</th></tr></thead><tbody>` +
      rows.slice().reverse().map((r) => `<tr><td>${r.year}</td><td class="num">${fmt(r.draws)}</td>` +
        [0, 1, 2].map((i) => `<td>${r.top[i] ? cell(r.top[i].number) + `<span class="x">×${r.top[i].count}</span>` : "–"}` +
          (i === 2 && r.tied_more ? `<div class="tied">+${r.tied_more} tied</div>` : "") + "</td>").join("") + "</tr>").join("") + "</tbody>";
  }
  // rows = years, cells coloured by z-score vs fair expectation
  function yearHeat(years, cols, cellFn, xTicks, opts) {
    const items = [];
    years.forEach((y, r) => cols.forEach((x) => {
      const c = cellFn(y, x);
      if (!c || !c.draws) return;
      const z = (c.count - c.exp) / Math.sqrt(c.exp * (opts.varFactor || 1));
      items.push({ x0: x - 0.46, x1: x + 0.46, y0: r - 0.44, y1: r + 0.44, color: W.diverging(z / 3), round: 2,
        tip: `<b>${opts.tipLabel(y, x)}</b><br>${fmt(c.count)}× in ${c.draws} draw${c.draws === 1 ? "" : "s"} (expected ${fmt(c.exp, 1)})<br>z = ${fmt(z, 2)}` });
    }));
    return {
      x: [cols[0] - 0.6, cols[cols.length - 1] + 0.6], y: [years.length - 0.5, -0.5],
      height: Math.max(160, years.length * (opts.rowH || 22) + 44), pad: { l: 44 },
      xTicks, yLeftLabels: years.map((y, r) => ({ v: r, label: String(y) })), xTitle: opts.xTitle,
      marks: [{ type: "rect", items }], aria: opts.aria,
      legend: [{ label: "fewer than fair", color: "var(--div-neg)" }, { label: "as expected", color: "var(--div-mid)" }, { label: "more than fair", color: "var(--div-pos)" }],
    };
  }

  // ================================================================ TOTO
  $("t-bf-note").innerHTML = "Bayes factor (fair : biased) by prior concentration α — smaller α = prior expects stronger bias: " +
    T.bayes.bayes_factors.map((b) => `α=${b.alpha}: 10<sup>${fmt(b.log10_bf_fair, 1)}</sup>`).join(" · ") +
    `. Above 1 favours a fair machine. Treats each ball as an independent categorical draw (standard approximation; real draws are without replacement within a draw).`;

  // frequency window select
  const sel = $("t-window");
  sel.innerHTML = T.windows.map((w) => `<option value="${w}">${T.freq[w].label} (${T.freq[w].draws} draws)</option>`).join("");
  sel.value = T.windows[T.windows.length - 1];
  const freqChart = W.chart($("c-freq"), () => {
    const f = T.freq[sel.value];
    const max = Math.max(...f.observed, f.fw_hi) * 1.1;
    return {
      x: [0.4, 49.6], y: [0, max], height: 300, aria: "Bar chart of draw frequency per TOTO number",
      xTicks: intTicks(1, 49, 1).filter((t) => t.v === 1 || t.v % 4 === 0 || t.v === 49), yTicks: W.niceTicks(0, max, 5),
      xTitle: "number", yTitle: "times drawn",
      marks: [
        { type: "hband", y0: f.band_lo, y1: f.band_hi, color: "var(--band)", alpha: 0.13 },
        { type: "hline", y: f.fw_hi, color: "var(--text-3)", dash: true },
        { type: "hline", y: f.fw_lo, color: "var(--text-3)", dash: true },
        { type: "hline", y: f.expected, color: "var(--text-2)", width: 1 },
        { type: "rect", round: BAR_R, hitBand: true, items: f.observed.map((c, i) => ({
          x0: i + 1 - 0.36, x1: i + 1 + 0.36, y0: 0, y1: c,
          color: c > f.band_hi || c < f.band_lo ? "var(--series-2)" : "var(--series-1)",
          tip: `<b>Number ${i + 1}</b><br>Drawn ${c}× (expected ${fmt(f.expected, 1)})<br>As additional: ${f.additional[i]}×<br>` +
            `Fair 90% range: ${fmt(f.band_lo)}–${fmt(f.band_hi)}`,
        })) },
      ],
      legend: [
        { label: "inside 90% fair band", color: "var(--series-1)" }, { label: "outside (≈5 of 49 expected by chance)", color: "var(--series-2)" },
        { label: "90% fair band", color: "var(--band)", kind: "band" }, { label: "hottest/coldest range", color: "var(--text-3)", kind: "dash" },
      ],
    };
  });
  sel.addEventListener("change", () => freqChart.render());

  // TOTO by year / month, from the full draw list
  const tYear = {}, tMonth = {};  // year -> {draws, counts}, "y-m" -> {draws, counts}
  T.draws.forEach((d) => {
    const y = Number(d.date.slice(0, 4)), m = Number(d.date.slice(5, 7));
    for (const [map, key] of [[tYear, y], [tMonth, y + "-" + m]]) {
      const c = map[key] || (map[key] = { draws: 0, counts: new Array(50).fill(0) });
      c.draws++;
      d.nums.forEach((n) => c.counts[n]++);
    }
  });
  const totoCounts = (c) => Object.fromEntries(c.counts.map((v, n) => [n, v]).slice(1));
  const tYears = Object.keys(tYear).map(Number).sort((a, b) => a - b);
  const thisYear = tYears[tYears.length - 1], tNow = tYear[thisYear];
  const tNowTop = topCounts(totoCounts(tNow), 3);
  const tExpNow = tNow.draws * 6 / 49;
  $("t-yr-title").textContent = `This year (${thisYear}): how often each number was drawn`;
  $("t-yr-note").innerHTML = `${fmt(tNow.draws)} draws so far; a fair draw gives each number ${fmt(tExpNow, 1)} on average. ` +
    `Most drawn: ${tNowTop.top.map((t) => `<b>${t.number}</b> (${t.count}×)`).join(", ")}${tNowTop.tied_more ? `, with ${tNowTop.tied_more} more tied` : ""}.`;
  W.chart($("c-tyr"), () => {
    const topSet = new Set(tNowTop.top.map((t) => Number(t.number)));
    const obs = tNow.counts.slice(1), max = Math.max(...obs, tExpNow) * 1.12;
    return {
      x: [0.4, 49.6], y: [0, max], height: 260, aria: `Bar chart of TOTO number frequency in ${thisYear}`,
      xTicks: intTicks(1, 49, 1).filter((t) => t.v === 1 || t.v % 4 === 0 || t.v === 49), yTicks: W.niceTicks(0, max, 4),
      xTitle: "number", yTitle: "times drawn",
      marks: [
        { type: "hline", y: tExpNow, color: "var(--text-2)", dash: true, width: 1.5 },
        { type: "rect", round: BAR_R, hitBand: true, items: obs.map((c, i) => ({
          x0: i + 1 - 0.36, x1: i + 1 + 0.36, y0: 0, y1: c, color: topSet.has(i + 1) ? "var(--series-2)" : "var(--series-1)",
          tip: `<b>Number ${i + 1}</b><br>Drawn ${c}× in ${thisYear} (fair average ${fmt(tExpNow, 1)})`,
        })) },
      ],
      legend: [{ label: "top 3 this year", color: "var(--series-2)" }, { label: "other numbers", color: "var(--series-1)" },
        { label: "fair average", color: "var(--text-2)", kind: "dash" }],
    };
  });

  const tMonthSel = $("t-month");
  monthSelect(tMonthSel, T.last_date);
  const tMonthChart = W.chart($("c-tmonth"), () => {
    const m = Number(tMonthSel.value);
    const years = tYears.filter((y) => tMonth[y + "-" + m]);
    return yearHeat(years, intTicks(1, 49, 1).map((t) => t.v), (y, n) => {
      const c = tMonth[y + "-" + m];
      return c && { draws: c.draws, count: c.counts[n], exp: c.draws * 6 / 49 };
    }, intTicks(1, 49, 1).filter((t) => t.v === 1 || t.v % 4 === 0 || t.v === 49), {
      xTitle: "number", rowH: 22, aria: `Heatmap of TOTO numbers drawn in ${MONTHS[m - 1]} of each year`,
      tipLabel: (y, n) => `Number ${n} · ${MONTHS[m - 1].slice(0, 3)} ${y}`,
    });
  });
  tMonthSel.addEventListener("change", () => tMonthChart.render());

  yearTopTable($("t-yeartop"), tYears.map((y) => ({ year: y, draws: tYear[y].draws, ...topCounts(totoCounts(tYear[y]), 3) })),
    (n) => `<span class="ball">${n}</span>`);

  // bayes
  W.chart($("c-bayes"), () => {
    const b = T.bayes;
    const lo = Math.min(...b.per.map((p) => p.lo)) * 0.95, hi = Math.max(...b.per.map((p) => p.hi)) * 1.03;
    return {
      x: [0.4, 49.6], y: [lo, hi], height: 260, aria: "Posterior credible intervals per number",
      xTicks: intTicks(1, 49, 1).filter((t) => t.v === 1 || t.v % 4 === 0 || t.v === 49),
      yTicks: W.niceTicks(lo, hi, 5, (v) => fmt(v * 100, 2) + "%"), xTitle: "number", yTitle: "P(ball = number)",
      marks: [
        { type: "rect", round: 3, hitBand: true, items: b.per.map((p) => ({
          x0: p.label - 0.22, x1: p.label + 0.22, y0: p.lo, y1: p.hi, color: "var(--series-1)", alpha: 0.4,
          tip: `<b>Number ${p.label}</b><br>Posterior mean ${fmt(p.mean * 100, 3)}% (fair ${fmt(b.fair * 100, 3)}%)<br>` +
            `95% CI ${fmt(p.lo * 100, 2)}–${fmt(p.hi * 100, 2)}%<br>P(≥10% over fair) = ${fmt(p.p_over * 100, 1)}%<br>P(≥10% under) = ${fmt(p.p_under * 100, 1)}%`,
        })) },
        { type: "rect", round: 0, items: b.per.map((p) => ({ x0: p.label - 0.3, x1: p.label + 0.3, y0: p.mean - (hi - lo) * 0.004, y1: p.mean + (hi - lo) * 0.004, color: "var(--series-1)" })) },
        { type: "hline", y: b.fair, color: "var(--series-2)", dash: true, width: 1.5 },
      ],
      legend: [{ label: "95% credible interval", color: "var(--series-1)", kind: "band" }, { label: "posterior mean", color: "var(--series-1)", kind: "line" }, { label: "fair = 1/49", color: "var(--series-2)", kind: "dash" }],
    };
  });

  // tests + null
  let tSel;
  const tNull = W.chart($("c-null"), () => { $("t-null-title").textContent = tSel.name; return histSpec(T.null[tSel.id], tSel.stat, "statistic"); });
  tSel = testsTable($("t-tests"), T.tests, T.null, (t) => { tSel = t; tNull.render(); });

  // sums
  $("t-sum-note").textContent = `Observed mean ${fmt(T.sums.mean, 1)} vs fair ${fmt(T.sums.fair_mean, 1)}. Line = exact fair distribution (from simulations).`;
  W.chart($("c-sum"), () => {
    const e = T.sums.observed.edges, c = T.sums.observed.counts;
    return lineOverBars(c.map((_, i) => String(e[i])), c, T.sums.fair, {
      x0: 0, tickStep: 3, xTitle: "sum", yTitle: "draws", tipLabel: (i) => `Sum ${e[i]}–${e[i + 1] - 1}` });
  });

  // balance
  const balSel = $("t-balance");
  const balChart = W.chart($("c-balance"), () => {
    const b = T[balSel.value];
    return observedVsExpected([0, 1, 2, 3, 4, 5, 6], b.observed, b.expected, { xTitle: b.label, yTitle: "draws" });
  });
  balSel.addEventListener("change", () => balChart.render());

  // pairs heatmap
  W.chart($("c-pairs"), () => {
    const size = Math.min($("c-pairs").clientWidth, 620);
    const items = [];
    T.pairs.z.forEach((row, i) => row.forEach((z, j) => {
      if (i === j) return;
      items.push({ x0: j + 0.5, x1: j + 1.5, y0: i + 0.5, y1: i + 1.5, color: W.diverging(z / 3.5),
        tip: `<b>${i + 1} & ${j + 1}</b><br>Together ${fmt(z * Math.sqrt(T.pairs.expected) + T.pairs.expected, 0)}× (expected ${fmt(T.pairs.expected, 1)})<br>z = ${fmt(z, 2)}` });
    }));
    const ticks = intTicks(1, 49, 1).filter((t) => t.v === 1 || t.v % 6 === 0);
    return {
      x: [0.5, 49.5], y: [49.5, 0.5], height: size - 20, pad: { l: 30, r: Math.max(14, $("c-pairs").clientWidth - size + 14), t: 4, b: 24 },
      xTicks: ticks, yLeftLabels: ticks, marks: [{ type: "rect", round: 0, items }],
      legend: [{ label: "fewer than expected", color: "var(--div-neg)" }, { label: "as expected", color: "var(--div-mid)" }, { label: "more than expected", color: "var(--div-pos)" }],
      aria: "Heatmap of pair co-occurrence z-scores",
    };
  });
  $("t-pairs-note").textContent = `Expected per pair: ${fmt(T.pairs.expected, 1)} times. See the “Most frequent pair” test for whether the top pair is surprising.`;
  $("t-pairs").innerHTML = `<thead><tr><th>Pair</th><th class="num">Times together</th></tr></thead><tbody>` +
    T.pairs.top.map((p) => `<tr><td><span class="balls"><span class="ball">${p.a}</span><span class="ball">${p.b}</span></span></td><td class="num">${p.count}</td></tr>`).join("") + "</tbody>";

  // gaps
  W.chart($("c-gaps"), () => lineOverBars(T.gaps.labels, T.gaps.observed, T.gaps.expected, {
    x0: 1, tickStep: 2, xTitle: "draws until it appears again", yTitle: "gaps", expLabel: "geometric (memoryless)", tipLabel: (i) => `Gap ${T.gaps.labels[i]}` }));

  // prize line
  W.chart($("c-prize"), () => {
    const d = T.draws.filter((x) => x.g1 != null);
    const max = Math.max(...d.map((x) => x.g1)) * 1.08;
    const months = [];
    d.forEach((x, i) => { const m = x.date.slice(0, 7); if (!months.length || months[months.length - 1].m !== m) months.push({ m, i }); });
    return {
      x: [0, d.length - 1], y: [0, max], height: 240, aria: "Line chart of Group 1 prize per draw",
      xTicks: months.filter((_, k) => k % 3 === 0).map((m) => ({ v: m.i, label: new Date(m.m + "-01").toLocaleDateString(undefined, { month: "short", year: "2-digit" }) })),
      yTicks: W.niceTicks(0, max, 4, (v) => "$" + fmt(v / 1e6, 0) + "M"), yTitle: "Group 1 prize",
      marks: [{ type: "line", points: d.map((x, i) => [i, x.g1]), color: "var(--series-1)", width: 2,
        tips: d.map((x) => `<b>${x.date}</b> · Draw ${x.no}<br>Group 1 prize: ${money(x.g1)}`) }],
    };
  });

  // recent
  $("t-recent").innerHTML = `<thead><tr><th>Draw</th><th>Date</th><th>Winning numbers</th><th>Additional</th><th class="num">Group 1 prize</th></tr></thead><tbody>` +
    T.draws.slice(-15).reverse().map((d) => `<tr><td>${d.no}</td><td>${d.date}</td><td><span class="balls">${d.nums.map((n) => `<span class="ball">${n}</span>`).join("")}</span></td>
      <td><span class="ball add">${d.add}</span></td><td class="num">${money(d.g1)}</td></tr>`).join("") + "</tbody>";

  // ================================================================ 4D
  const posHeat = (posCounts, expected) => {
    const items = [];
    posCounts.forEach((row, p) => row.forEach((c, d) => {
      const z = (c - expected) / Math.sqrt(expected * 0.9);
      items.push({ x0: d - 0.48, x1: d + 0.48, y0: p - 0.46, y1: p + 0.46, color: W.diverging(z / 3), round: 3,
        tip: `<b>Position ${p + 1}, digit ${d}</b><br>${fmt(c)} times (expected ${fmt(expected, 1)})<br>z = ${fmt(z, 2)}` });
    }));
    return {
      x: [-0.5, 9.5], y: [3.5, -0.5], height: 220, pad: { l: 52 },
      xTicks: intTicks(0, 9, 1), yLeftLabels: [0, 1, 2, 3].map((p) => ({ v: p, label: `Pos ${p + 1}` })), xTitle: "digit",
      marks: [{ type: "rect", items }],
      legend: [{ label: "fewer", color: "var(--div-neg)" }, { label: "as expected", color: "var(--div-mid)" }, { label: "more", color: "var(--div-pos)" }],
    };
  };
  W.chart($("c-heat"), () => posHeat(F.pos_counts, F.expected));

  // 4D this year / same month / top 3 per year
  const fYear = F.this_year.year;
  const fNowCells = F.by_month.filter((c) => c.y === fYear);
  const fNowPos = [0, 1, 2, 3].map((p) => new Array(10).fill(0).map((_, d) => fNowCells.reduce((a, c) => a + c.pos[p][d], 0)));
  const fNowNums = fNowPos[0].reduce((a, v) => a + v, 0);
  $("f-yr-title").textContent = `This year (${fYear}): digit frequency by position`;
  $("f-yr-note").textContent = `${fmt(F.this_year.draws)} draws, ${fmt(fNowNums)} winning numbers so far. Deviation from the expected ${fmt(fNowNums / 10, 1)} per cell. Blue = fewer, red = more.`;
  W.chart($("c-fyr"), () => posHeat(fNowPos, fNowNums / 10));
  $("f-yrtop-title").textContent = `Most repeated numbers this year (${fYear})`;
  $("f-yrtop-note").textContent = `Across all 23 winning numbers of ${fmt(F.this_year.draws)} draws.` +
    (F.this_year.tied_more ? ` ${fmt(F.this_year.tied_more)} more numbers tie with the last one listed.` : "");
  $("f-yrtop").innerHTML = `<thead><tr><th>Number</th><th class="num">Times won this year</th></tr></thead><tbody>` +
    F.this_year.top.map((r) => `<tr><td><span class="digits">${r.number}</span></td><td class="num">${r.count}</td></tr>`).join("") + "</tbody>";

  const fMonthSel = $("f-month");
  monthSelect(fMonthSel, F.last_date);
  const fCell = {};
  F.by_month.forEach((c) => { fCell[c.y + "-" + c.m] = c; });
  const fYears = [...new Set(F.by_month.map((c) => c.y))].sort((a, b) => a - b);
  const fCols = [];
  for (let p = 0; p < 4; p++) for (let d = 0; d < 10; d++) fCols.push(p * 11 + d);
  const fMonthChart = W.chart($("c-fmonth"), () => {
    const m = Number(fMonthSel.value);
    const years = fYears.filter((y) => fCell[y + "-" + m]);
    return yearHeat(years, fCols, (y, x) => {
      const c = fCell[y + "-" + m], p = Math.floor(x / 11), d = x % 11;
      return c && { draws: c.draws, count: c.pos[p][d], exp: c.pos[p].reduce((a, v) => a + v, 0) / 10 };
    }, [0, 1, 2, 3].map((p) => ({ v: p * 11 + 4.5, label: `Position ${p + 1} (0–9)` })), {
      rowH: 16, varFactor: 0.9, aria: `Heatmap of 4D digits by position in ${MONTHS[m - 1]} of each year`,
      tipLabel: (y, x) => `Position ${Math.floor(x / 11) + 1}, digit ${x % 11} · ${MONTHS[m - 1].slice(0, 3)} ${y}`,
    });
  });
  fMonthSel.addEventListener("change", () => fMonthChart.render());

  yearTopTable($("f-yeartop"), F.by_year, (n) => `<span class="digits">${n}</span>`);

  W.chart($("c-fbayes"), () => {
    const all = F.bayes.flatMap((b) => b.per);
    const lo = Math.min(...all.map((p) => p.lo)) * 0.97, hi = Math.max(...all.map((p) => p.hi)) * 1.02;
    const items = [], means = [];
    F.bayes.forEach((b, p) => b.per.forEach((d) => {
      const x = p * 11 + d.label;
      items.push({ x0: x - 0.3, x1: x + 0.3, y0: d.lo, y1: d.hi, color: "var(--series-1)", alpha: 0.4,
        tip: `<b>Position ${p + 1}, digit ${d.label}</b><br>Posterior mean ${fmt(d.mean * 100, 2)}%<br>95% CI ${fmt(d.lo * 100, 2)}–${fmt(d.hi * 100, 2)}%<br>P(≥10% over fair) = ${fmt(d.p_over * 100, 1)}%` });
      means.push({ x0: x - 0.38, x1: x + 0.38, y0: d.mean - (hi - lo) * 0.005, y1: d.mean + (hi - lo) * 0.005, color: "var(--series-1)" });
    }));
    return {
      x: [-0.8, 42.8], y: [lo, hi], height: 240,
      xTicks: [0, 1, 2, 3].map((p) => ({ v: p * 11 + 4.5, label: `Position ${p + 1} (0–9)` })),
      yTicks: W.niceTicks(lo, hi, 4, (v) => fmt(v * 100, 1) + "%"),
      marks: [{ type: "rect", round: 3, hitBand: true, items }, { type: "rect", items: means }, { type: "hline", y: 0.1, color: "var(--series-2)", dash: true }],
      legend: [{ label: "95% credible interval", color: "var(--series-1)", kind: "band" }, { label: "fair = 10%", color: "var(--series-2)", kind: "dash" }],
    };
  });

  let fSel;
  const fNull = W.chart($("c-fnull"), () => { $("f-null-title").textContent = fSel.name; return histSpec(F.null[fSel.id], fSel.stat, "statistic"); });
  fSel = testsTable($("f-tests"), F.tests, F.null, (t) => { fSel = t; fNull.render(); });

  $("f-pal-note").textContent = `Share of numbers by repeated-digit pattern vs exact fair rates. Palindromes (e.g. 1221): ${F.palindromes.observed} observed vs ${fmt(F.palindromes.expected, 1)} expected.`;
  W.chart($("c-patterns"), () => observedVsExpected(F.patterns.labels, F.patterns.observed, F.patterns.expected, { xTitle: "pattern", yTitle: "numbers" }));

  W.chart($("c-dsum"), () => lineOverBars(F.digit_sum.observed.map((_, i) => String(i)), F.digit_sum.observed, F.digit_sum.expected, {
    x0: 0, tickStep: 4, xTitle: "digit sum", yTitle: "numbers", tipLabel: (i) => `Digit sum ${i}` }));

  $("f-rep-note").textContent = `${fmt(F.repeats.distinct_repeated)} distinct numbers won more than once across ${fmt(F.n_draws)} draws. With 23 winners a draw out of 10,000, repeats are expected.`;
  $("f-repeats").innerHTML = `<thead><tr><th>Number</th><th class="num">Times won (any prize)</th></tr></thead><tbody>` +
    F.repeats.top.map((r) => `<tr><td>${r.number}</td><td class="num">${r.count}</td></tr>`).join("") + "</tbody>";
  $("f-recent").innerHTML = `<thead><tr><th>Draw</th><th>Date</th><th>1st</th><th>2nd</th><th>3rd</th></tr></thead><tbody>` +
    F.draws.slice(-12).reverse().map((d) => `<tr><td>${d.no}</td><td>${d.date}</td>` +
      ["first", "second", "third"].map((k) => `<td><span class="digits">${d[k] || "–"}</span></td>`).join("") + "</tr>").join("") + "</tbody>";

  // ================================================================ PICKS (top of each tab)
  const PK = DATA.picks;
  const longDate = (iso) => new Date(iso + "T00:00:00").toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  const totoBalls = (nums, big, win, add) => `<span class="balls">${nums.map((n) => {
    const cls = win ? (win.includes(n) ? " hit" : n === add ? " hit-add" : "") : "";
    return `<span class="ball${big ? " big" : ""}${cls}">${n}</span>`;
  }).join("")}</span>`;

  function renderPicks(game, P, prefix) {
    const isToto = game === "toto";
    if (!P.next) {
      $(prefix + "p-sets").innerHTML = `<p class="muted">No picks yet. Run <code>python make_picks.py --show</code>.</p>`;
    } else {
      $(prefix + "p-title").textContent = `Picks for next draw · ${longDate(P.next.date)}`;
      $(prefix + "p-sets").innerHTML = P.next.sets.map((s, i) => `<div class="pick"><div class="no">${i + 1}</div>
        <div><span class="lens">${s.lens}</span>${isToto ? totoBalls(s.numbers, true) : `<span class="digits">${s.numbers}</span>`}</div>
        <div class="why">${s.rationale}</div></div>`).join("");
    }

    const L = P.last;
    let body;
    if (!L) body = `<p>No picked draw has a result yet. After ${P.next ? longDate(P.next.date) : "the next draw"} you'll see how the picks did here.</p>`;
    else if (!L.draw) body = `<p>${longDate(L.date)}: no draw took place.</p>`;
    else if (isToto) {
      body = `<p><b>${longDate(L.date)}</b> result:</p>${totoBalls(L.draw.nums, false)} <span class="ball add">${L.draw.add}</span>` +
        L.sets.map((s) => `<div style="margin-top:8px">${totoBalls(s.numbers, false, L.draw.nums, L.draw.add)}
          <span class="prize-tag${s.prize ? " won" : ""}">${s.result.matched} matched${s.result.additional ? " + add" : ""}${s.prize ? " · " + s.prize + (s.result.amount ? " " + money(s.result.amount) : "") : ""}</span></div>`).join("");
    } else {
      body = `<p><b>${longDate(L.date)}</b></p>` + L.sets.map((s) =>
        `<div style="margin-top:6px"><span class="digits" style="font-size:18px">${s.numbers}</span>
          <span class="prize-tag${s.prize ? " won" : ""}">${s.prize ? "won: " + s.prize : "no prize"}</span></div>`).join("");
    }
    if (L && L.draw && L.sets[0] && L.sets[0].result && L.sets[0].result.draw_no) {
      // Singapore Pools result page for one draw: query string is base64("DrawNumber=<n>")
      const page = isToto ? "sr/Pages/toto_results.aspx" : "Pages/4d_results.aspx";
      const url = `https://www.singaporepools.com.sg/en/product/${page}?sppl=` + btoa("DrawNumber=" + L.sets[0].result.draw_no);
      body += `<p class="result-link"><a href="${url}" target="_blank" rel="noopener">Result</a></p>`;
    }
    $(prefix + "l-body").innerHTML = body;
  }
  renderPicks("toto", PK.toto, "t");
  renderPicks("fourd", PK.fourd, "f");

  // popularity chart
  const POP = PK.popularity;
  $("t-pop-note").textContent = (POP.source === "prior"
    ? "Based on published lotto-player studies (birthdays 1–31 and lucky numbers are over-played)."
    : `Estimated from ${POP.n} draws of Singapore Pools winning-share counts: when popular numbers are drawn, more people share the 3- and 4-number prizes. ` +
      `The model explains ${fmt(POP.cv_gain * 100, 0)}% more variation than draw size alone (cross-validated), blended 70/30 with a birthday/lucky-number prior.`) +
    " Taller = more players pick it. The Anti-popular set favours the short bars.";
  W.chart($("c-pop"), () => {
    const c = POP.coef.map((v) => (Math.exp(v) - 1) * 100);
    const lo = Math.min(...c, 0) * 1.15, hi = Math.max(...c, 0) * 1.15;
    return {
      x: [0.4, 49.6], y: [lo, hi], height: 220, aria: "Estimated popularity of each TOTO number with players",
      xTicks: intTicks(1, 49, 1).filter((t) => t.v === 1 || t.v % 4 === 0 || t.v === 49),
      yTicks: W.niceTicks(lo, hi, 4, (v) => (v > 0 ? "+" : "") + fmt(v, 0) + "%"), xTitle: "number", yTitle: "relative popularity",
      marks: [
        { type: "rect", round: BAR_R, hitBand: true, items: c.map((v, i) => ({
          x0: i + 1 - 0.36, x1: i + 1 + 0.36, y0: 0, y1: v, color: v >= 0 ? "var(--div-pos)" : "var(--div-neg)",
          tip: `<b>Number ${i + 1}</b><br>${v >= 0 ? "More" : "Less"} popular than average: ${v >= 0 ? "+" : ""}${fmt(v, 1)}%` +
            `${i < 31 ? "<br>Within 1–31 (birthday range)" : ""}`,
        })) },
        { type: "hline", y: 0, color: "var(--text-3)", width: 1 },
      ],
      legend: [{ label: "picked more often", color: "var(--div-pos)" }, { label: "picked less often", color: "var(--div-neg)" }],
    };
  });

  // ================================================================ LUCK: stored picks vs actual draws
  const LENS_COLORS = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)", "var(--series-5)"];
  function binomCdf(k, n, p) { // P(X <= k)
    if (k < 0) return 0;
    let pmf = Math.pow(1 - p, n), cdf = pmf;
    for (let i = 1; i <= Math.min(k, n); i++) { pmf *= ((n - i + 1) / i) * (p / (1 - p)); cdf += pmf; }
    return Math.min(1, cdf);
  }

  function luckSection(game, prefix) {
    const isToto = game === "toto";
    const G = PK[game], H = G.history;
    const pAny = isToto ? PK.p_toto_any : PK.p_4d_any;
    const card = $(prefix + "k-tiles").closest(".card");
    if (!H.length) {
      $(prefix + "k-tiles").innerHTML = `<p class="muted" style="grid-column:1/-1">Your record starts after ${G.next ? longDate(G.next.date) : "the next draw"}. ` +
        `Each morning after a draw, the picks are scored against the actual result and this section fills in.</p>`;
      card.querySelector(".luck-grid").hidden = true;
      $(prefix + "k-lens").parentElement.hidden = true;
      card.querySelector(".lens-perf-title").hidden = true;
      const wrap = $(prefix + "k-table").parentElement;  // .table-scroll
      wrap.hidden = true;
      if (wrap.previousElementSibling) wrap.previousElementSibling.hidden = true;
      return;
    }
    const lensNames = H[H.length - 1].sets.map((s) => s.lens);
    const sets = H.flatMap((h) => h.sets);
    const n = sets.length, prizes = sets.filter((s) => s.amount > 0).length;
    const won = sets.reduce((a, s) => a + s.amount, 0), exp = n * pAny;
    const pct = binomCdf(prizes - 1, n, pAny) * 100;
    const pAtLeast = 1 - binomCdf(prizes - 1, n, pAny);
    $(prefix + "k-tiles").innerHTML = `
      <div><div class="v">${fmt(n)}</div><div class="l">${isToto ? "sets" : "numbers"} over ${fmt(H.length)} draw${H.length === 1 ? "" : "s"}</div></div>
      <div><div class="v">${fmt(prizes)} <span class="muted" style="font-size:14px">vs ${fmt(exp, 2)}</span></div><div class="l">prizes won vs expected for random tickets</div></div>
      <div><div class="v">${fmt(pct, 0)}%</div><div class="l">luck percentile: random players who'd have won fewer prizes (P(≥${prizes}) = ${fmtP(pAtLeast)})</div></div>
      <div><div class="v">${won - n >= 0 ? "+" : "−"}$${fmt(Math.abs(won - n))}</div><div class="l">net: won $${fmt(won)} on $${fmt(n)} spent</div></div>`;

    // Per-method scorecard: how close each lens's picks came to the actual draws vs a random ticket.
    const pmfMean = (pmf) => pmf.reduce((a, p, k) => a + k * p, 0);
    const expMatch = pmfMean(isToto ? PK.toto_match_pmf : PK.fourd_best_pmf);
    const lensRows = lensNames.map((lens, i) => {
      const ls = sets.filter((s) => s.lens === lens);
      const k = ls.map((s) => (isToto ? s.matched : s.best_match));
      const avg = k.reduce((a, v) => a + v, 0) / Math.max(ls.length, 1);
      const lwon = ls.reduce((a, s) => a + s.amount, 0);
      const lprizes = ls.filter((s) => s.amount > 0).length;
      const net = lwon - ls.length;
      const dist = isToto
        ? [0, 1, 2].map((m) => k.filter((v) => v === m).length).concat([k.filter((v) => v >= 3).length])
        : [k.filter((v) => v <= 1).length, k.filter((v) => v === 2).length, k.filter((v) => v === 3).length, k.filter((v) => v === 4).length];
      return `<tr><td><span class="lg"><i style="--c:${LENS_COLORS[i]}"></i>${lens}</span></td><td>${fmt(ls.length)}</td>` +
        `<td><b>${fmt(avg, 2)}</b> <span class="muted">vs ${fmt(expMatch, 2)}</span></td>` +
        dist.map((v) => `<td>${fmt(v)}</td>`).join("") +
        `<td>${fmt(lprizes)}</td><td>${money(lwon)}</td><td>${net >= 0 ? "+" : "−"}$${fmt(Math.abs(net))}</td></tr>`;
    }).join("");
    $(prefix + "k-lens").innerHTML = `<thead><tr><th>Method</th><th>${isToto ? "Sets" : "Numbers"}</th>` +
      (isToto
        ? `<th>Avg numbers matched <span class="muted">vs random</span></th><th>0 hit</th><th>1 hit</th><th>2 hits</th><th>3+ hits</th>`
        : `<th>Avg digits in place, closest winner <span class="muted">vs random</span></th><th>≤1 digit</th><th>2 digits</th><th>3 digits</th><th>Exact (prize)</th>`) +
      `<th>Prizes</th><th>Won</th><th>Net at $1/${isToto ? "set" : "number"}</th></tr></thead><tbody>${lensRows}</tbody>`;

    $(prefix + "k-dist-title").textContent = isToto
      ? "Winning numbers matched per set vs expected (3+ wins a prize)"
      : "Closest near-miss: most digits in the right position vs any of the 23 winning numbers";
    W.chart($("c-" + prefix + "k-dist"), () => {
      const pmf = isToto ? PK.toto_match_pmf : PK.fourd_best_pmf;
      const obs = pmf.map((_, k) => sets.filter((s) => (isToto ? s.matched : s.best_match) === k).length);
      return observedVsExpected(pmf.map((_, k) => String(k)), obs, pmf.map((p) => p * n),
        { xTitle: isToto ? "numbers matched" : "digits in the right position (4 = exact hit)", yTitle: isToto ? "sets" : "numbers" });
    });

    W.chart($("c-" + prefix + "k-pnl"), () => {
      const cum = lensNames.map(() => [0]);
      H.forEach((h) => h.sets.forEach((s, i) => { const c = cum[i]; if (c) c.push(c[c.length - 1] + s.amount - 1); }));
      const vals = cum.flat();
      const lo = Math.min(...vals, 0), hi = Math.max(...vals, 0);
      const pad = Math.max((hi - lo) * 0.08, 1);
      const step = Math.max(1, Math.ceil(H.length / 6));
      return {
        x: [0, Math.max(H.length, 1)], y: [lo - pad, hi + pad], height: 260, aria: "Running profit and loss per lens",
        xTicks: H.map((h, i) => ({ v: i + 1, label: h.date.slice(5) })).filter((_, i) => i % step === 0),
        yTicks: W.niceTicks(lo - pad, hi + pad, 5, (v) => {
          const a = Math.abs(v), sgn = v < 0 ? "−$" : "$";
          return sgn + (a >= 1e6 ? fmt(a / 1e6, 1) + "M" : a >= 1e4 ? fmt(a / 1e3, 0) + "k" : fmt(a));
        }), yTitle: "net $",
        marks: [
          { type: "hline", y: 0, color: "var(--text-3)", width: 1 },
          ...cum.map((c, i) => ({ type: "line", points: c.map((v, k) => [k, v]), color: LENS_COLORS[i], width: 2, dots: H.length <= 30,
            tips: i === 0 ? c.map((_, k) => `<b>${k ? H[k - 1].date : "Start"}</b><br>` +
              lensNames.map((l, j) => `${l}: ${cum[j][k] < 0 ? "−$" : "$"}${fmt(Math.abs(cum[j][k]))}`).join("<br>")) : null })),
        ],
        legend: lensNames.map((l, i) => ({ label: l, color: LENS_COLORS[i], kind: "line" })),
      };
    });

    const rows = H.slice().reverse().map((h) => {
      const actual = isToto
        ? `${totoBalls(h.nums, false)} <span class="ball add">${h.add}</span>`
        : `<span class="digits" style="font-size:16px">${h.first || "–"}</span> <span class="muted">1st</span><br>` +
          `<span class="digits" style="font-size:14px">${h.second || "–"}</span> <span class="muted">2nd</span> ` +
          `<span class="digits" style="font-size:14px">${h.third || "–"}</span> <span class="muted">3rd</span>` +
          `<div class="muted">picks checked against all 23 winners</div>`;
      const cells = h.sets.map((s) => {
        const tag = s.amount > 0
          ? `<span class="prize-tag won">${isToto ? "Group " + s.group : s.category} · ${money(s.amount)}</span>`
          : `<span class="prize-tag">${isToto ? s.matched + (s.add ? " + add" : "") + " matched" : s.best_match + "/4 vs " + s.closest + " (" + s.closest_cat + ")"}</span>`;
        const nums = isToto ? totoBalls(s.numbers, false, h.nums, h.add)
          : `<span class="digits" style="font-size:16px">${[...s.numbers].map((ch, i) => s.closest && s.closest[i] === ch ? `<span class="digit-hit">${ch}</span>` : ch).join("")}</span>`;
        return `<td>${nums}<div>${tag}</div></td>`;
      }).join("");
      return `<tr><td>${h.date}<div class="muted">Draw ${h.no}</div></td><td>${actual}</td>${cells}</tr>`;
    }).join("");
    $(prefix + "k-table").innerHTML = `<thead><tr><th>Draw</th><th>Actual result</th>` +
      lensNames.map((l, i) => `<th><span class="lg"><i style="--c:${LENS_COLORS[i]}"></i>${l}</span></th>`).join("") + `</tr></thead><tbody>${rows}</tbody>`;
  }
  luckSection("toto", "t");
  luckSection("fourd", "f");

  W.renderAll();
})();
