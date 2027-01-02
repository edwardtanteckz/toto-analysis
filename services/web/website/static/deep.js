/* Deep tests page: bit tests, lottery-exact tests, ML distinguisher, betting agents, generator forensics,
 * Chinese calendar. Data: DEEP[game] from website/deep.py. */
(function () {
  "use strict";
  const W = window.WGLCharts;
  const $ = (id) => document.getElementById(id);
  const fmt = (v, d = 0) => Number(v).toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: d });
  const fmtP = (p) => (p == null || isNaN(p) ? "–" : p < 0.001 ? "<0.001" : p.toFixed(3));
  const fmtStat = (v) => (v == null ? "–" : fmt(v, Math.abs(v) < 10 ? 3 : Math.abs(v) < 1000 ? 1 : 0));
  const money = (v) => (v >= 1e6 ? "$" + v.toExponential(1) : v >= 100 ? "$" + fmt(v) : v >= 0.005 ? "$" + fmt(v, 2) : "<$0.01");
  const moneyTick = (e) => (e >= 0 ? "$" + fmt(Math.pow(10, e)) : e >= -2 ? "$" + Math.pow(10, e).toFixed(-e) : "$1e" + e);   // axis label for 10^e
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const GAME_NAME = { toto: "TOTO", fourd: "4D" };
  const COLORS = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)", "var(--series-5)", "var(--text-3)"];
  const DIVERGING_LEGEND = [{ label: "fewer than expected", color: "var(--div-neg)", kind: "swatch" },
    { label: "as expected", color: "var(--div-mid)", kind: "swatch" }, { label: "more than expected", color: "var(--div-pos)", kind: "swatch" }];

  if (!W.supported()) $("nogl").hidden = false;

  const view = { game: DEEP[NAV.game] ? NAV.game : NAV.upcoming, feature: null };
  const G = () => DEEP[view.game];
  const verdict = (ok) => (ok == null ? '<span class="muted">not run</span>'
    : NAV.result(ok));

  function testsTable(el, tests) {
    el.innerHTML = `<thead><tr><th>Test</th><th class="num">Statistic</th><th class="num">p</th><th class="num">q (BH)</th><th>Verdict</th></tr></thead><tbody>` +
      tests.map((t) => `<tr><td>${esc(t.name)}<span class="muted">${esc(t.question)}${t.note ? " · " + esc(t.note) : ""}</span></td>
        <td class="num">${fmtStat(t.stat)}</td><td class="num">${fmtP(t.p)}</td><td class="num">${fmtP(t.q_bh)}</td><td>${verdict(t.ok)}</td></tr>`).join("") + "</tbody>";
  }

  // ---------------------------------------------------------------- text and tables
  function fill() {
    const g = G(), S = g.summary, name = GAME_NAME[view.game];
    $("v-title").textContent = `${name}: verdict from ${fmt(S.n_tests)} deep tests on ${fmt(g.n_draws)} draws`;
    $("v-text").innerHTML = S.flagged === 0
      ? `<b>Nothing found.</b> ${fmt(S.raw_005)} of ${fmt(S.n_tests)} tests had p below 0.05 before correction; about ${fmt(S.expected_false_alarms, 1)} are expected by chance alone when every test is fair. After correcting for the number of tests, none stands out. The bit tests, the distinguisher, the betting agents and the forensics each caught a deliberately planted flaw (see the green notes), so they were able to see one.`
      : `<b>${fmt(S.flagged)} of ${fmt(S.n_tests)} tests stand out</b> after correcting for the number of tests (${fmt(S.raw_005)} had p below 0.05 before correction; about ${fmt(S.expected_false_alarms, 1)} expected by chance). Look at the flagged sections below, and check whether the result holds as new draws arrive before reading anything into it.`;
    $("v-table").innerHTML = `<thead><tr><th>Section</th><th class="num">Tests</th><th class="num">p &lt; 0.05 (raw)</th><th class="num">Smallest q</th><th>Verdict</th></tr></thead><tbody>` +
      S.sections.map((r, i) => r.skipped
        ? `<tr><td>${i + 1}. ${esc(r.title)}<span class="muted">${esc(r.question)}</span></td><td colspan="4" class="muted">not run (install lunar_python)</td></tr>`
        : `<tr><td><a class="jump" href="#s-${r.key}" data-jump="s-${r.key}">${i + 1}. ${esc(r.title)}</a><span class="muted">${esc(r.question)}</span></td>
          <td class="num">${fmt(r.tests)}</td><td class="num">${fmt(r.raw_005)}</td><td class="num">${fmtP(r.min_q)}</td><td>${verdict(r.flagged === 0)}</td></tr>`).join("") + "</tbody>";
    $("v-table").querySelectorAll("[data-jump]").forEach((a) => a.addEventListener("click", (e) => {
      e.preventDefault();   // the hash carries the game, so scroll instead of navigating
      $(a.dataset.jump).scrollIntoView({ behavior: "smooth", block: "start" });
    }));
    $("v-note").textContent = `Data: ${g.first_date} to ${g.last_date}. q is the Benjamini–Hochberg adjusted p-value across all ${fmt(S.n_tests)} tests on this page; a test is flagged when q < 0.05.` +
      (DEEP.quick ? " Quick build: fewer simulations than the full run." : "");

    // 1 bits
    const B = g.bits;
    $("b-intro").innerHTML = view.game === "toto"
      ? `Each draw is one of 13,983,816 equally likely sets, so its rank is a uniform number; ranks below 2²³ give 23 fair bits, and the additional number gives 5 more. That yields <b>${fmt(B.n_bits)} bits</b> (${fmt(B.ones * 100, 2)}% ones).`
      : `The 1st, 2nd and 3rd prize are uniform on 0000–9999; numbers below 8192 give 13 fair bits each. That yields <b>${fmt(B.n_bits)} bits</b> (${fmt(B.ones * 100, 2)}% ones). Starter and consolation numbers are published in ascending order, so they are left out.`;
    testsTable($("b-tests"), B.tests);
    $("b-control").innerHTML = `<b>Positive control.</b> The same battery on a flawed stream of the same length (${esc(B.control.what)}) flagged ${B.control.flagged} of ${B.control.ran} tests` +
      (B.control.caught_by.length ? `: ${B.control.caught_by.map(esc).join(", ")}.` : ".");

    // 2 exact
    const E = g.exact;
    $("e-sub").textContent = `Empirical p-values come from ${fmt(E.sims)} simulated fair histories; the rest use the exact distribution.`;
    testsTable($("e-tests"), E.tests);
    if (view.game === "toto") {
      $("e-chart-title").textContent = "Numbers repeated from the previous draw";
      $("e-chart-sub").textContent = "How many of a draw's six numbers were also in the draw before, against the exact hypergeometric expectation.";
    } else {
      $("e-chart-title").textContent = "Top 3 prizes across 0000–9999";
      $("e-chart-sub").textContent = "1st, 2nd and 3rd prizes counted in 100 blocks of 100 numbers. Line: the even share.";
    }

    // 3 ml
    const M = g.ml;
    const mOk = M.p >= 0.05;
    $("m-text").innerHTML = mOk
      ? `<b>No.</b> On draws it had not seen, the network scored AUC ${fmt(M.auc, 3)} (accuracy ${fmt(M.accuracy * 100, 1)}%). Fair histories put through the same training score ${fmt(M.null_mean, 3)} on average and up to ${fmt(M.null_hi, 3)} in 95% of runs, so the real history looks no more learnable than a fair one (p = ${fmtP(M.p)}).`
      : `<b>Possibly.</b> On draws it had not seen, the network scored AUC ${fmt(M.auc, 3)} (accuracy ${fmt(M.accuracy * 100, 1)}%), above what fair histories reach in 95% of runs (${fmt(M.null_hi, 3)}); p = ${fmtP(M.p)}. Re-run after more draws before reading anything into it.`;
    $("m-table").innerHTML = [
      ["Features per draw", fmt(M.n_features)], ["Training draws (first 70%)", fmt(M.n_train)], ["Held-out draws (last 30%)", fmt(M.n_test)],
      ["Held-out AUC, real history", fmt(M.auc, 3)], ["Held-out AUC, fair histories (mean)", fmt(M.null_mean, 3)],
      ["Fair histories used for the null", fmt(M.reps)], ["p-value", fmtP(M.p)],
    ].map(([k, v]) => `<tr><td>${k}</td><td class="num">${v}</td></tr>`).join("");
    $("m-control").innerHTML = `<b>Positive control.</b> A flawed history (${esc(M.control.what)}) scored AUC ${fmt(M.control.auc, 3)}, p = ${fmtP(M.control.p)}: ` +
      (M.control.p < 0.05 ? "the network does find a flaw of this size." : "a flaw of this size is too small for this much data to reveal.");

    // 4 betting
    const T = g.betting;
    $("t-intro").innerHTML = `Reinforcement learning as a test. Each agent starts with $1 and, before every draw, spreads its money using only earlier draws. Bets are paid at <b>fair odds</b> (${esc(T.odds)}), with no house cut, so on fair draws no strategy can grow its money on average. The chance that any agent's wealth ever reaches $20 is at most 5%.`;
    $("t-sub").innerHTML = `After ${fmt(T.draws)} draws. Combined = the average of all agents, itself a valid test (p = ${fmtP(T.p)}).`;
    const rows = [...T.agents.map((a, i) => ({ ...a, color: COLORS[i] })),
      { name: "Combined", about: "average of all agents' wealth", final: T.combined.final, max: T.combined.max, color: "var(--text-1)" }];
    $("t-agents").innerHTML = `<thead><tr><th>Agent</th><th class="num">Final</th><th class="num">Peak</th></tr></thead><tbody>` +
      rows.map((a) => `<tr><td><span class="lg"><i class="lg-line" style="--c:${a.color}"></i>${esc(a.name)}</span><span class="muted">${esc(a.about)}</span></td>
        <td class="num">${money(a.final)}</td><td class="num">${money(a.max)}</td></tr>`).join("") + "</tbody>";
    const C = T.control;
    $("t-control").innerHTML = `<b>Positive control.</b> On a flawed history (${esc(C.what)}) the combined wealth ` +
      (C.crossed_at != null ? `passed $20 after ${fmt(C.crossed_at)} draws and peaked at ${money(C.max)} (best agent: ${esc(C.best_agent)}).` : `peaked at ${money(C.max)} and did not reach $20.`);

    // 5 prng
    const P = g.prng;
    $("p-seq").textContent = P.sequence;
    testsTable($("p-tests"), P.tests);
    $("p-control").innerHTML = `<b>Positive control.</b> ${esc(P.control.what)}: the fit recovered multiplier ${P.control.lcg_found}, explaining ${fmt(P.control.lcg_explained)} of ${fmt(P.control.steps)} steps. ` +
      `The same sequence passes the autocorrelation test (p = ${fmtP(P.control.ljung_p)}), which is why forensics is a separate step from frequency testing.`;

    // 6 calendar
    const K = g.calendar;
    ["k-card-tests", "k-card-oos", "k-card-heat", "k-card-folk"].forEach((id) => { $(id).hidden = !K; });
    $("k-missing").textContent = K ? "" : "This section was skipped because the lunar_python package is not installed.";
    if (K) {
      $("k-sub").innerHTML = `${fmt(K.n_tests)} tests (${fmt(K.features.length)} features × 2 outcomes), p-values from ${fmt(K.perms)} shuffles of the labels. <b>${fmt(K.n_raw_005)}</b> had p < 0.05 before correction (about ${fmt(K.n_tests * 0.05, 1)} expected by chance); <b>${fmt(K.n_flagged)}</b> remain after correction.`;
      $("k-tests").innerHTML = `<thead><tr><th>Feature</th><th class="num">Groups</th><th class="num">p (numbers)</th><th class="num">q</th><th class="num">p (${esc(K.summary_name)})</th><th class="num">q</th><th>Verdict</th></tr></thead><tbody>` +
        K.features.map((f) => `<tr><td>${esc(f.name)}<span class="muted">${esc(f.about)}${f.dropped.length ? ` · left out (too few draws): ${f.dropped.map(esc).join(", ")}` : ""}</span></td>
          <td class="num">${f.groups.length}</td><td class="num">${fmtP(f.p_num)}</td><td class="num">${fmtP(f.q_num)}</td>
          <td class="num">${fmtP(f.p_sum)}</td><td class="num">${fmtP(f.q_sum)}</td><td>${verdict(f.q_num >= 0.05 && f.q_sum >= 0.05)}</td></tr>`).join("") + "</tbody>";
      $("k-oos-sub").textContent = `For each feature, learn every group's lucky numbers on the first ${fmt(K.train_draws)} draws, then play them on the last ${fmt(K.test_draws)}. Unit: ${K.hit_unit}.`;
      const sel = $("k-sel");
      sel.innerHTML = K.features.map((f) => `<option value="${f.key}">${esc(f.name)}</option>`).join("");
      if (!K.features.some((f) => f.key === view.feature)) view.feature = K.features[0].key;
      sel.value = view.feature;
      $("k-folk").innerHTML = `<thead><tr><th>Belief</th><th class="num">Observed</th><th class="num">Expected</th><th class="num">z</th><th class="num">p</th><th>Verdict</th></tr></thead><tbody>` +
        K.folk.map((f) => `<tr><td>${esc(f.what)}<span class="muted">${esc(f.why)}</span></td><td class="num">${fmt(f.observed)}</td><td class="num">${fmt(f.expected, 1)}</td>
          <td class="num">${fmt(f.z, 2)}</td><td class="num">${fmtP(f.p)}</td><td>${verdict(f.p >= 0.05)}</td></tr>`).join("") + "</tbody>";
    }
  }
  $("k-sel").addEventListener("change", (e) => { view.feature = e.target.value; heatChart.render(); });

  // ---------------------------------------------------------------- charts
  function range(vals, pad = 0.08) {
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (lo === hi) { lo -= 1; hi += 1; }
    const p = (hi - lo) * pad;
    return [lo - p, hi + p];
  }

  // 1: running balance of bits with the 95% band
  W.chart($("c-walk"), () => {
    const w = G().bits.walk;
    if (!w.x.length) return null;
    const [lo, hi] = range([...w.y, ...w.band, ...w.band.map((v) => -v)]);
    const xmax = w.x[w.x.length - 1];
    return {
      x: [0, xmax], y: [lo, hi], height: 260,
      xTicks: W.niceTicks(0, xmax, 4, (v) => (v >= 1000 ? fmt(v / 1000) + "k" : fmt(v))), yTicks: W.niceTicks(lo, hi, 5),
      xTitle: "bits", yTitle: "ones minus zeros",
      marks: [
        { type: "line", color: "var(--band)", alpha: 0.6, width: 1.5, points: w.x.map((x, i) => [x, w.band[i]]) },
        { type: "line", color: "var(--band)", alpha: 0.6, width: 1.5, points: w.x.map((x, i) => [x, -w.band[i]]) },
        { type: "hline", y: 0, color: "var(--text-3)", width: 1 },
        { type: "line", color: "var(--series-2)", width: 2, points: w.x.map((x, i) => [x, w.y[i]]),
          tips: w.x.map((x, i) => `<b>After ${fmt(x + 1)} bits</b><br>balance ${w.y[i] > 0 ? "+" : ""}${fmt(w.y[i])}<br>95% band ±${fmt(w.band[i])}`) },
      ],
      legend: [{ label: "running balance", color: "var(--series-2)", kind: "line" }, { label: "95% band for fair bits", color: "var(--band)", kind: "line" }],
      aria: "Running balance of ones and zeros in the bitstream",
    };
  });

  // 2: TOTO carry-over counts / 4D top-3 blocks
  W.chart($("c-exact"), () => {
    const E = G().exact;
    if (view.game === "toto") {
      const o = E.overlap, hi = Math.max(...o.observed, ...o.expected) * 1.12;
      return {
        x: [-0.6, o.labels.length - 0.4], y: [0, hi], height: 260,
        xTicks: o.labels.map((l, i) => ({ v: i, label: l })), yTicks: W.niceTicks(0, hi, 4), xTitle: "numbers repeated", yTitle: "draws",
        marks: [
          { type: "rect", round: 3, items: o.observed.map((c, i) => ({ x0: i - 0.36, x1: i - 0.02, y0: 0, y1: c, color: "var(--series-1)",
            tip: `<b>${o.labels[i]} repeated</b><br>observed ${fmt(c)} draws<br>expected ${fmt(o.expected[i], 1)}` })) },
          { type: "rect", round: 3, items: o.expected.map((c, i) => ({ x0: i + 0.02, x1: i + 0.36, y0: 0, y1: c, color: "var(--text-3)", alpha: 0.55,
            tip: `<b>${o.labels[i]} repeated</b><br>observed ${fmt(o.observed[i])} draws<br>expected ${fmt(c, 1)}` })) },
        ],
        legend: [{ label: "observed", color: "var(--series-1)", kind: "swatch" }, { label: "expected (hypergeometric)", color: "var(--text-3)", kind: "swatch" }],
        aria: "Numbers repeated from the previous draw, observed vs expected",
      };
    }
    const b = E.blocks, hi = Math.max(...b.observed) * 1.12;
    return {
      x: [-1, 100], y: [0, hi], height: 260,
      xTicks: [0, 20, 40, 60, 80].map((v) => ({ v, label: String(v * 100).padStart(4, "0") })), yTicks: W.niceTicks(0, hi, 4),
      xTitle: "number block", yTitle: "top-3 prizes",
      marks: [
        { type: "rect", round: 1, items: b.observed.map((c, i) => ({ x0: i - 0.42, x1: i + 0.42, y0: 0, y1: c, color: "var(--series-1)",
          tip: `<b>${String(i * 100).padStart(4, "0")}–${String(i * 100 + 99).padStart(4, "0")}</b><br>${fmt(c)} top-3 prizes (expected ${fmt(b.expected, 1)})` })) },
        { type: "hline", y: b.expected, color: "var(--text-1)", width: 1.5, dash: true },
      ],
      legend: [{ label: "observed", color: "var(--series-1)", kind: "swatch" }, { label: "even share", color: "var(--text-1)", kind: "dash" }],
      aria: "Top three prizes by block of 100 numbers",
    };
  });

  // 3: null histogram of AUC with the real and control values
  W.chart($("c-ml"), () => {
    const M = G().ml, { counts, edges } = M.null;
    const max = Math.max(...counts) * 1.15, bw = edges[1] - edges[0];
    const lo = Math.min(edges[0], M.auc) - bw, hi = Math.max(edges[edges.length - 1], M.auc, M.control.auc) + bw;
    return {
      x: [lo, hi], y: [0, max], height: 300,
      xTicks: W.niceTicks(lo, hi, 6, (v) => fmt(v, 2)), yTicks: W.niceTicks(0, max, 4), xTitle: "held-out AUC", yTitle: "fair histories",
      marks: [
        { type: "rect", round: 2, items: counts.map((c, i) => ({ x0: edges[i], x1: edges[i + 1] - bw * 0.12, y0: 0, y1: c, color: "var(--band)", alpha: 0.55,
          tip: `<b>AUC ${fmt(edges[i], 3)} – ${fmt(edges[i + 1], 3)}</b><br>${fmt(c)} of ${fmt(M.reps)} fair histories` })).filter((it) => it.y1 > 0) },
        { type: "vline", x: M.control.auc, color: "var(--series-3)", width: 2 },
        { type: "vline", x: M.auc, color: "var(--series-2)", width: 2.5 },
      ],
      legend: [{ label: "fair histories", color: "var(--band)", kind: "swatch" }, { label: `real history = ${fmt(M.auc, 3)}`, color: "var(--series-2)", kind: "line" },
        { label: `flawed control = ${fmt(M.control.auc, 3)}`, color: "var(--series-3)", kind: "line" }],
      aria: "Held-out AUC of the distinguisher against its null distribution",
    };
  });

  // 4: log-wealth paths
  W.chart($("c-bet"), () => {
    const T = G().betting, x = T.x, xmax = x[x.length - 1];
    const FLOOR = -6;                                     // below $0.000001 the path is clipped
    const clip = (v) => Math.max(FLOOR, v);
    const all = [...T.agents.flatMap((a) => a.path.map(clip)), ...T.combined.path.map(clip), Math.log10(T.threshold)];
    const [lo, hi] = range(all, 0.06);
    const line = (path, color, name, width, alpha) => ({ type: "line", color, width, alpha, points: path.map((v, i) => [x[i], clip(v)]),
      tips: path.map((v, i) => `<b>${esc(name)}</b> · after ${fmt(x[i])} draws<br>${money(Math.pow(10, v))}`) });
    return {
      x: [0, xmax], y: [lo, hi], height: 340,
      xTicks: W.niceTicks(0, xmax, 6), yTicks: W.niceTicks(lo, hi, 6, (v) => (Number.isInteger(v) ? moneyTick(v) : "")).filter((t) => t.label),
      xTitle: "draws", yTitle: "wealth (log scale)",
      marks: [
        { type: "hline", y: 0, color: "var(--text-3)", width: 1 },
        { type: "hline", y: Math.log10(T.threshold), color: "var(--text-1)", width: 1.5, dash: true },
        ...T.agents.map((a, i) => line(a.path, COLORS[i], a.name, 1.5, 0.75)),
        line(T.combined.path, "var(--text-1)", "Combined", 2.5, 1),
      ],
      legend: [...T.agents.map((a, i) => ({ label: a.name, color: COLORS[i], kind: "line" })), { label: "Combined", color: "var(--text-1)", kind: "line" },
        { label: "$20: reject fairness", color: "var(--text-1)", kind: "dash" }],
      aria: "Wealth of each betting agent over time",
    };
  });

  // 5: autocorrelation bars
  W.chart($("c-acf"), () => {
    const A = G().prng.acf, m = Math.max(A.band * 1.6, ...A.r.map(Math.abs)) * 1.15;
    return {
      x: [0.3, A.r.length + 0.7], y: [-m, m], height: 260,
      xTicks: [1, 5, 10, 15, 20].map((v) => ({ v, label: String(v) })), yTicks: W.niceTicks(-m, m, 4, (v) => fmt(v, 2)), xTitle: "lag (draws)", yTitle: "correlation",
      marks: [
        { type: "hband", y0: -A.band, y1: A.band, color: "var(--band)", alpha: 0.18 },
        { type: "hline", y: 0, color: "var(--text-3)", width: 1 },
        { type: "rect", round: 2, items: A.r.map((r, i) => ({ x0: i + 0.68, x1: i + 1.32, y0: 0, y1: r,
          color: Math.abs(r) > A.band ? "var(--series-2)" : "var(--series-1)", tip: `<b>Lag ${i + 1}</b><br>correlation ${fmt(r, 3)}<br>95% band ±${fmt(A.band, 3)}` })) },
      ],
      legend: [{ label: "95% band for no correlation", color: "var(--band)", kind: "band" }],
      aria: "Autocorrelation of the draw sequence at lags 1 to 20",
    };
  });

  // 6a: in-sample vs out-of-sample hit rate per feature
  W.chart($("c-oos"), () => {
    const K = G().calendar;
    if (!K) return null;
    const F = K.features, pct = view.game === "fourd";
    const f = (v) => (pct ? fmt(v * 100, 1) + "%" : fmt(v, 2));
    const [lo, hi] = range([...F.map((x) => x.in_sample), ...F.map((x) => x.out_sample), K.expected_hit], 0.15);
    const tip = (x) => `<b>${esc(x.name)}</b><br>in-sample ${f(x.in_sample)}<br>out-of-sample ${f(x.out_sample)}<br>pure chance ${f(K.expected_hit)}`;
    return {
      x: [-0.6, F.length - 0.4], y: [lo, hi], height: 300,
      xTicks: F.map((x, i) => ({ v: i, label: x.name.split(" (")[0].replace("Auspicious or inauspicious day", "Lucky day").replace("Western zodiac sign", "W. zodiac").replace("Flying star of the day", "Flying star") })),
      yTicks: W.niceTicks(lo, hi, 5, f), yTitle: pct ? "digits matched" : "numbers matched per draw",
      marks: [
        { type: "rect", round: 3, items: F.map((x, i) => ({ x0: i - 0.36, x1: i - 0.02, y0: lo, y1: x.in_sample, color: "var(--series-5)", tip: tip(x) })) },
        { type: "rect", round: 3, items: F.map((x, i) => ({ x0: i + 0.02, x1: i + 0.36, y0: lo, y1: x.out_sample, color: "var(--series-1)", tip: tip(x) })) },
        { type: "hline", y: K.expected_hit, color: "var(--text-1)", width: 1.5, dash: true },
      ],
      legend: [{ label: "in-sample (the draws it learned from)", color: "var(--series-5)", kind: "swatch" },
        { label: "out-of-sample (later draws)", color: "var(--series-1)", kind: "swatch" }, { label: "pure chance", color: "var(--text-1)", kind: "dash" }],
      aria: "Lucky numbers by calendar feature: in-sample versus out-of-sample hit rate",
    };
  });

  // 6b: group x number z-score heatmap for the selected feature
  const heatChart = W.chart($("c-heat"), () => {
    const K = G().calendar;
    if (!K) return null;
    const F = K.features.find((x) => x.key === view.feature) || K.features[0], cols = K.cols, items = [];
    F.z.forEach((row, r) => row.forEach((z, c) => items.push({ x0: c - 0.46, x1: c + 0.46, y0: r - 0.44, y1: r + 0.44, color: W.diverging(z / 3), round: 2,
      tip: `<b>${esc(F.groups[r])}</b> (${fmt(F.n[r])} draws) · ${view.game === "toto" ? "number " + cols[c] : "position " + cols[c][1] + ", digit " + cols[c].slice(3)}<br>z = ${fmt(z, 2)}` })));
    const xTicks = view.game === "toto" ? [1, 10, 20, 30, 40, 49].map((v) => ({ v: v - 1, label: String(v) }))
      : [0, 1, 2, 3].map((p) => ({ v: p * 10 + 4.5, label: `position ${p + 1} (0–9)` }));
    const longest = Math.max(...F.groups.map((s) => s.length));
    return {
      x: [-0.6, cols.length - 0.4], y: [F.groups.length - 0.5, -0.5], height: Math.max(170, F.groups.length * 20 + 48),
      pad: { l: Math.min(190, 14 + longest * 7) }, xTicks, yLeftLabels: F.groups.map((s, r) => ({ v: r, label: s })),
      marks: [{ type: "rect", items }], legend: DIVERGING_LEGEND, aria: `Heatmap of ${F.name} against the numbers drawn`,
    };
  });

  // ================================================================ winner counts (TOTO only): tickets, not the draw
  const NEEDS = { 3: "5 numbers", 4: "4 + additional", 5: "4 numbers", 6: "3 + additional", 7: "3 numbers", all: "Groups 5 to 7 against sales" };
  const groupName = (g) => (g === "all" ? "All together" : "Group " + g);
  const pct = (v, d = 0) => (v > 0 ? "+" : v < 0 ? "−" : "") + fmt(Math.abs(v) * 100, d) + "%";
  const drawDate = (iso) => new Date(iso + "T12:00:00+08:00").toLocaleDateString("en-SG", { timeZone: "Asia/Singapore", day: "numeric", month: "short", year: "numeric" });

  function fillWinners() {
    const w = G().winners;
    ["now", "chart", "odd"].forEach((k) => { $("w-card-" + k).hidden = !w; });
    if (view.game === "fourd") {
      $("w-intro").textContent = "TOTO only. Singapore Pools does not publish how many 4D tickets won, so there is nothing to compare.";
      return;
    }
    if (!w) { $("w-intro").textContent = "Not enough draws with prize data yet."; return; }
    const out = w.groups.filter((g) => !g.ok), drift = w.groups.filter((g) => !g.recent_ok), one = w.groups.filter((g) => g.group !== "all");
    $("w-intro").innerHTML = `Everything above asks whether the draw is fair. This asks something else: did each prize group have a plausible number of winners for the tickets sold?
      A wrong count would point at ticketing, not at the balls. It is not one of the tests above and it never changes the <a href="verdict.html#toto">verdict</a>.`;
    $("w-title").textContent = out.length === 0 ? `Draw ${w.last.no}: every group had a normal number of winners`
      : `Draw ${w.last.no}: ${out.map((g) => groupName(g.group)).join(", ")} outside the normal range`;
    $("w-sub").textContent = `${drawDate(w.last.date)}, about ${fmt(w.sold / 1e6, 1)} million sets of six numbers sold, worked out from the prize pool. The expected count allows for how popular ` +
      `the drawn numbers are and for the other groups in the same draw. The normal range holds the middle ${fmt(w.middle * 100)}% of ${fmt(w.n)} past draws.`;
    $("w-table").innerHTML = `<thead><tr><th>Prize group</th><th>Result</th><th class="num">Winners</th><th class="num">Expected</th><th class="num">Normal range</th>
        <th class="num">Shortfall caught, one draw</th><th class="num">Shortfall caught, ${w.recent_n} draws</th></tr></thead><tbody>` +
      w.groups.map((g) => `<tr><td>${groupName(g.group)}<span class="muted">${NEEDS[g.group]}</span></td><td>${verdict(g.ok)}</td><td class="num">${fmt(g.actual)}</td><td class="num">${fmt(g.expected)}</td>
        <td class="num">${fmt(g.from)} to ${fmt(g.to)}</td><td class="num">${g.caught == null ? "–" : fmt(g.caught * 100) + "%"}</td>
        <td class="num">${fmt(g.recent_caught * 100, 1)}%</td></tr>`).join("") + "</tbody>";
    const small = one.reduce((a, b) => (a.caught < b.caught ? a : b)), big = one.reduce((a, b) => (a.caught > b.caught ? a : b)), held = w.groups.map((g) => g.held_out);
    $("w-control").innerHTML = `<b>Planted fault.</b> Some winners were removed from one group in every past draw. The check notices 9 times in 10 when ${groupName(small.group)} loses
      ${fmt(small.caught * 100)}% of its winners in a single draw, but ${groupName(big.group)} has to lose ${fmt(big.caught * 100)}%. A loss that lasts ${w.recent_n} draws is caught when it is smaller, as the last column shows.
      ${drift.length ? `The last ${w.recent_n} draws are outside their range for ${drift.map((g) => groupName(g.group)).join(", ")}.` : `The last ${w.recent_n} draws are normal for every group.`}
      <br><b>Does the range hold?</b> Set on the first half of the draws, it held ${fmt(Math.min(...held) * 100, 1)}% to ${fmt(Math.max(...held) * 100, 1)}% of the second half, depending on the group.
      ${fmt(w.any_outside * 100, 1)}% of draws have at least one of the six checks outside.
      <br><b>What it cannot see.</b> A fault that was there from the first draw, or one that makes a number rarer on tickets, looks the same as an unpopular number.`;
    $("w-odd").innerHTML = `<thead><tr><th>Draw</th><th>Group</th><th class="num">Winners</th><th class="num">Against expected</th></tr></thead><tbody>` +
      w.odd.map((o) => `<tr><td>${o.no}<span class="muted">${o.nums.join(" ")} + ${o.add}</span></td><td>${o.group === "all" ? "All" : o.group}</td><td class="num">${fmt(o.actual)}</td>
        <td class="num">${pct(o.gap)}</td></tr>`).join("") + "</tbody>";
    const T1 = w.totals.find((t) => t.group === 1), T2 = w.totals.find((t) => t.group === 2);
    $("w-totals").textContent = `Groups 1 and 2 have too few winners per draw to check. Over all ${fmt(w.n)} draws, Group 1 had ${fmt(T1.actual)} winning shares against about ${fmt(T1.expected)} expected, ` +
      `and Group 2 had ${fmt(T2.actual)} against about ${fmt(T2.expected)}.`;
    const sel = $("w-sel");
    if (!sel.options.length) {
      sel.innerHTML = w.groups.map((g) => `<option value="${g.group}">${groupName(g.group)}</option>`).join("");
      sel.value = "7";
      sel.addEventListener("change", () => { fillWinnerNote(); winnersChart.render(); });
    }
    fillWinnerNote();
  }
  function fillWinnerNote() {
    const w = G().winners, g = w.groups.find((x) => String(x.group) === $("w-sel").value);
    $("w-chart-sub").textContent = `${groupName(g.group)}: how far each draw's count was from expected. Inside ${pct(g.low)} to ${pct(g.high)} is normal.`;
  }

  const winnersChart = W.chart($("c-winners"), () => {
    const w = G().winners;
    if (!w) return null;
    const g = w.groups.find((x) => String(x.group) === ($("w-sel").value || "7")), v = w.series.gap[g.group], n = v.length;
    const top = Math.min(Math.max(...v), g.high * 3.2) * 1.08, bottom = Math.max(Math.min(...v), g.low * 2.6) * 1.12;   // a few far draws are drawn at the edge
    const years = [];
    w.series.date.forEach((d, i) => { if (i && d.slice(0, 4) !== w.series.date[i - 1].slice(0, 4) && +d.slice(0, 4) % 2 === 0) years.push({ v: i, label: d.slice(0, 4) }); });
    const dx = n / 420, dy = (top - bottom) / 130;
    return {
      x: [-n * 0.01, n * 1.01], y: [bottom, top], height: 470, xTicks: years, yTicks: W.niceTicks(bottom, top, 6, (t) => pct(t)),
      marks: [
        { type: "hband", y0: g.low, y1: g.high, color: "var(--band)", alpha: 0.18 },
        { type: "hline", y: 0, color: "var(--text-3)", width: 1 },
        { type: "rect", round: 3, items: v.map((e, i) => {
          const y = Math.max(bottom + dy, Math.min(top - dy, e)), out = e < g.low || e > g.high;
          return { x0: i - dx, x1: i + dx, y0: y - dy, y1: y + dy, color: out ? "var(--series-2)" : "var(--mark)",
            tip: `<b>Draw ${w.series.no[i]}</b> · ${drawDate(w.series.date[i])}<br>${groupName(g.group)}: ${pct(e, 1)} against expected${out ? "<br>outside the normal range" : ""}` };
        }) },
      ],
      legend: [{ label: "Inside the normal range", color: "var(--mark)", kind: "swatch" }, { label: "Outside", color: "var(--series-2)", kind: "swatch" },
        { label: `Middle ${fmt(w.middle * 100)}% of draws`, color: "var(--band)", kind: "band" }],
      aria: `${groupName(g.group)} winner counts against expected, ${fmt(n)} draws`,
    };
  });

  // ---------------------------------------------------------------- navigation
  function show() {
    NAV.set(view.game);
    fill();
    fillWinners();
    W.renderAll();
  }
  NAV.onChange((g) => { if (DEEP[g]) { view.game = g; show(); } });
  show();
})();
