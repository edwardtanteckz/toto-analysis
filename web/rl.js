/* RL agent page: training (fine-tuning) results and the model explanation, from RL (data/rl/<game>.json, compacted). */
(function () {
  "use strict";
  const W = window.WGLCharts;
  const $ = (id) => document.getElementById(id);
  const fmt = (v, d = 0) => Number(v).toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: d });
  const pct = (v, d = 1) => (v == null ? "–" : (v >= 0 ? "+" : "−") + fmt(Math.abs(v) * 100, d) + "%");
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const WORKER_COLORS = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)", "var(--series-5)",
    "var(--div-pos)", "var(--warn)", "var(--text-3)"];
  const GAME_NAME = { toto: "TOTO", fourd: "4D" }, GAME_HASH = { toto: "toto", fourd: "4d" };
  const HP_LABEL = { learning_rate: "Learning rate", entropy_coef: "Entropy coefficient", clip_eps: "PPO clip ε", value_coef: "Value-loss coefficient",
    max_grad_norm: "Max gradient norm", weight_decay: "Weight decay", reward_clip: "Reward clip ($)", batch_draws: "Batch size (draws)",
    tickets_per_draw: "Tickets per draw", ppo_epochs: "PPO epochs", hidden: "Hidden width", layers: "Hidden layers" };
  const METRIC_LABEL = { val_return: "Validation return", train_return: "Training return (sampled tickets)", entropy: "Policy entropy",
    policy_loss: "Policy loss", value_loss: "Value loss", approx_kl: "Approx. KL per update", clip_frac: "Clipped fraction",
    grad_norm: "Gradient norm", train_matches: "Avg numbers matched (training)", val_matches: "Avg numbers matched (validation)" };
  const fmtHp = (k, v) => (typeof v !== "number" ? String(v) : Number.isInteger(v) ? fmt(v) : Math.abs(v) < 0.01 ? v.toExponential(2) : fmt(v, k === "reward_clip" ? 0 : 3));

  // ---------------- theme (same behaviour as the analyzer)
  $("theme").addEventListener("click", () => {
    const root = document.documentElement;
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    W.renderAll();
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => W.renderAll());
  if (!W.supported()) $("nogl").hidden = false;

  // ---------------- navigation: game (top) x section (left), in the hash: #toto/results, #4d/model
  const games = Object.keys(RL);
  const view = { game: games[0], sec: "results" };
  const m = location.hash.slice(1).split("/");
  if (m[0] === "4d" && RL.fourd) view.game = "fourd"; else if (m[0] === "toto" && RL.toto) view.game = "toto";
  if (m[1] === "model") view.sec = "model";
  const gameTabs = [...document.querySelectorAll(".seg .tab")], secTabs = [...document.querySelectorAll(".side .stab")];
  gameTabs.forEach((b) => { if (!RL[b.dataset.game]) { b.disabled = true; b.querySelector(".tab-next").textContent = "not trained yet"; } });
  const G = () => RL[view.game];

  function show() {
    const mark = (list, key) => list.forEach((b) => { const on = b.dataset[key] === view[key]; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; });
    mark(gameTabs, "game"); mark(secTabs, "sec");
    document.querySelectorAll("[data-panel]").forEach((p) => { p.hidden = p.dataset.panel !== view.sec; });
    const hash = `#${GAME_HASH[view.game]}/${view.sec}`;
    if (location.hash !== hash) history.replaceState(null, "", hash);
    $("back-link").href = $("brand-link").href = `./#${GAME_HASH[view.game]}/picks`;
    fillText();
    W.renderAll();
  }
  for (const [list, key] of [[gameTabs, "game"], [secTabs, "sec"]]) {
    list.forEach((b, i) => {
      b.addEventListener("click", () => { if (!b.disabled) { view[key] = b.dataset[key]; show(); } });
      b.addEventListener("keydown", (e) => {
        const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
        if (!d) return;
        e.preventDefault();
        const n = list[(i + d + list.length) % list.length];
        if (!n.disabled) { n.focus(); n.click(); }
      });
    });
  }

  // ---------------- chart helpers
  const hoursTicks = (hi) => W.niceTicks(0, hi, 6, (v) => fmt(v, hi < 0.1 ? 3 : hi < 1 ? 2 : hi < 5 ? 1 : 0) + "h");
  const pctDec = (lo, hi) => (hi - lo < 0.02 ? 2 : hi - lo < 0.2 ? 1 : 0);  // enough decimals that tick labels differ
  function range(arrs, padFrac = 0.08) {
    let lo = Infinity, hi = -Infinity;
    for (const a of arrs) for (const v of a) if (v != null && isFinite(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
    if (!isFinite(lo)) return [0, 1];
    if (lo === hi) { lo -= Math.abs(lo) * 0.1 + 1e-6; hi += Math.abs(hi) * 0.1 + 1e-6; }
    const p = (hi - lo) * padFrac;
    return [lo - p, hi + p];
  }
  // one line per worker of S.m[metric] (or S.hp[key]) against elapsed hours
  function workerLines(rows, { tf = (v) => v, label, fmtV }) {
    const S = G().series, t = S.t;
    return S.workers.map((wid, j) => ({
      type: "line", color: WORKER_COLORS[j % WORKER_COLORS.length], alpha: 0.55, width: 1.5,
      points: rows.map((r, i) => [t[i], tf(r[j])]),
      tips: rows.map((r, i) => `<b>Agent ${wid}</b> · round ${S.round[i]} · ${fmt(t[i], 2)}h<br>${label}: ${fmtV(r[j])}`),
    }));
  }
  const workerLegend = () => G().series.workers.map((w, j) => ({ label: "agent " + w, color: WORKER_COLORS[j % WORKER_COLORS.length], kind: "line" }));

  // validation return per agent, best so far, random baseline
  W.chart($("c-val"), () => {
    const g = G(), S = g.series;
    if (!S.t.length) return null;
    const base = g.baseline.val_return;
    const [lo, hi] = range([S.m.val_return.flat(), S.best, [base]]);
    const tmax = Math.max(S.t[S.t.length - 1], 1e-3);
    return {
      x: [0, tmax], y: [lo, hi], xTicks: hoursTicks(tmax), yTicks: W.niceTicks(lo, hi, 5, (v) => pct(v, pctDec(lo, hi))),
      xTitle: "training time", yTitle: "expected return per $1 ticket (validation 2023–24)",
      marks: [
        ...workerLines(S.m.val_return, { label: "validation return", fmtV: (v) => pct(v, 2) }),
        { type: "hline", y: base, color: "var(--text-1)", width: 1.5, dash: true },
        { type: "line", color: "var(--text-1)", width: 2.5, points: S.best.map((b, i) => [S.t[i], b]),
          tips: S.best.map((b, i) => `<b>Best so far</b> · round ${S.round[i]}<br>${pct(b, 2)} vs random ${pct(base, 2)}`) },
      ],
      legend: [{ label: "best so far", color: "var(--text-1)", kind: "line" }, { label: "random ticket (exact)", color: "var(--text-1)", kind: "band" }, ...workerLegend()],
    };
  });

  // hyperparameter trajectories
  const hpSel = $("hp-sel");
  W.chart($("c-hp"), () => {
    const g = G(), S = g.series, k = hpSel.value, sp = g.space[k];
    if (!S.t.length || !sp) return null;
    const isLog = sp.kind === "log" || ["batch_draws", "tickets_per_draw", "hidden"].includes(k);
    const tf = isLog ? Math.log10 : (v) => v;
    const lo0 = sp.lo ?? Math.min(...sp.values), hi0 = sp.hi ?? Math.max(...sp.values);
    const [lo, hi] = [tf(lo0), tf(hi0)].map((v, i) => v + (i ? 1 : -1) * (tf(hi0) - tf(lo0)) * 0.05);
    const ticks = sp.values ? sp.values.map((v) => ({ v: tf(v), label: String(v) }))
      : isLog ? W.niceTicks(lo, hi, 5, (v) => fmtHp(k, 10 ** v)) : W.niceTicks(lo, hi, 5, (v) => fmtHp(k, v));
    const tmax = Math.max(S.t[S.t.length - 1], 1e-3);
    return {
      x: [0, tmax], y: [lo, hi], xTicks: hoursTicks(tmax), yTicks: ticks, xTitle: "training time",
      yTitle: (HP_LABEL[k] || k) + (isLog ? " (log scale)" : ""),
      marks: workerLines(S.hp[k], { tf, label: HP_LABEL[k] || k, fmtV: (v) => fmtHp(k, v) }),
      legend: workerLegend(),
    };
  });
  hpSel.addEventListener("change", () => { $("hp-desc").textContent = G().space[hpSel.value]?.desc || ""; W.renderAll(); });

  // diagnostics
  const diagSel = $("diag-sel");
  diagSel.innerHTML = ["entropy", "train_return", "val_matches", "policy_loss", "value_loss", "approx_kl", "clip_frac", "grad_norm"]
    .map((k) => `<option value="${k}">${METRIC_LABEL[k]}</option>`).join("");
  W.chart($("c-diag"), () => {
    const S = G().series, k = diagSel.value;
    if (!S.t.length) return null;
    const rows = S.m[k];
    const [lo, hi] = range([rows.flat()]);
    const isRet = k.endsWith("_return"), d = Math.abs(hi - lo) < 0.05 ? 4 : 2;
    const fv = (v) => (isRet ? pct(v, 2) : fmt(v, d));
    const tmax = Math.max(S.t[S.t.length - 1], 1e-3);
    const marks = workerLines(rows, { label: METRIC_LABEL[k], fmtV: fv });
    if (k === "entropy") marks.push({ type: "hline", y: view.game === "toto" ? Math.log(49) : 4 * Math.log(10), color: "var(--text-1)", dash: true });
    if (k === "val_matches" && G().baseline.matches) marks.push({ type: "hline", y: G().baseline.matches, color: "var(--text-1)", dash: true });
    return { x: [0, tmax], y: [lo, hi], xTicks: hoursTicks(tmax), yTicks: W.niceTicks(lo, hi, 5, (v) => (isRet ? pct(v, pctDec(lo, hi)) : fmt(v, d))),
      xTitle: "training time", yTitle: METRIC_LABEL[k], marks,
      legend: ["entropy", "val_matches"].includes(k) ? [{ label: k === "entropy" ? "uniform (max)" : "random ticket", color: "var(--text-1)", kind: "band" }] : [] };
  });
  diagSel.addEventListener("change", () => W.renderAll());

  // cumulative profit on the held-out test draws
  W.chart($("c-test"), () => {
    const f = G().final?.test;
    if (!f) return null;
    const a = f.cumulative_agent, r = f.cumulative_random, n = a.length;
    const [lo, hi] = range([a, r, [0]]);
    const yearTicks = [];
    f.dates.forEach((d, i) => { if (i === 0 || d.slice(0, 4) !== f.dates[i - 1].slice(0, 4)) yearTicks.push({ v: i, label: d.slice(0, 4) }); });
    return {
      x: [0, n - 1], y: [lo, hi], xTicks: yearTicks, yTicks: W.niceTicks(lo, hi, 5, (v) => (v < 0 ? "−$" : "$") + fmt(Math.abs(v))),
      xTitle: "test draw", yTitle: "cumulative profit, $1 per draw",
      marks: [
        { type: "hline", y: 0, color: "var(--text-3)" },
        { type: "line", color: "var(--text-3)", width: 2, points: r.map((v, i) => [i, v]) },
        { type: "line", color: "var(--series-1)", width: 2.5, points: a.map((v, i) => [i, v]),
          tips: a.map((v, i) => `<b>${f.dates[i]}</b><br>Agent: ${v < 0 ? "−" : ""}$${fmt(Math.abs(v), 2)}<br>Random: ${r[i] < 0 ? "−" : ""}$${fmt(Math.abs(r[i]), 2)}`) },
      ],
      legend: [{ label: "RL agent (expected)", color: "var(--series-1)", kind: "line" }, { label: "random ticket (expected)", color: "var(--text-3)", kind: "line" }],
    };
  });

  // learned policy
  W.chart($("c-policy"), () => {
    const f = G().final;
    if (!f) return null;
    if (view.game === "toto") {
      const p = f.item_probs, u = 1 / 49, hi = Math.max(...p, u) * 1.15;
      return {
        x: [0.5, 49.5], y: [0, hi], xTicks: [1, 5, 10, 15, 20, 25, 30, 35, 40, 45, 49].map((v) => ({ v, label: String(v) })),
        yTicks: W.niceTicks(0, hi, 4, (v) => fmt(v * 100, 1) + "%"), xTitle: "number", yTitle: "chance of being the first pick",
        marks: [{ type: "rect", items: p.map((v, i) => ({ x0: i + 0.58, x1: i + 1.42, y0: 0, y1: v, round: 2,
          color: f.next_pick.includes(i + 1) ? "var(--series-2)" : "var(--series-1)", tip: `<b>${i + 1}</b>: ${fmt(v * 100, 2)}% (uniform ${fmt(u * 100, 2)}%)` })) },
        { type: "hline", y: u, color: "var(--text-1)", dash: true }],
        legend: [{ label: "agent's top 6", color: "var(--series-2)" }, { label: "other numbers", color: "var(--series-1)" }, { label: "uniform 1/49", color: "var(--text-1)", kind: "band" }],
      };
    }
    const p = f.item_probs, hi = Math.max(...p.flat(), 0.1) * 1.15, items = [];
    const POS = ["1st digit", "2nd digit", "3rd digit", "4th digit"];
    p.forEach((row, pi) => row.forEach((v, d) => {
      const x = pi * 11 + d;
      items.push({ x0: x + 0.1, x1: x + 0.9, y0: 0, y1: v, round: 2, color: String(f.next_pick)[pi] === String(d) ? "var(--series-2)" : "var(--series-1)",
        tip: `<b>${POS[pi]} = ${d}</b>: ${fmt(v * 100, 2)}% (uniform 10%)` });
    }));
    return {
      x: [0, 43], y: [0, hi], xTicks: POS.map((l, i) => ({ v: i * 11 + 5, label: l })), yTicks: W.niceTicks(0, hi, 4, (v) => fmt(v * 100, 0) + "%"),
      xTitle: "digits 0–9 in each position", yTitle: "probability",
      marks: [{ type: "rect", items }, { type: "hline", y: 0.1, color: "var(--text-1)", dash: true }],
      legend: [{ label: "top digit", color: "var(--series-2)" }, { label: "other digits", color: "var(--series-1)" }, { label: "uniform 10%", color: "var(--text-1)", kind: "band" }],
    };
  });

  // validation vs test, final population
  W.chart($("c-pop"), () => {
    const f = G().final;
    if (!f) return null;
    const pts = f.population_test, base = { v: G().baseline.val_return, t: f.test.random_return };
    const [xl, xh] = range([pts.map((p) => p.val_return), [base.v]], 0.15), [yl, yh] = range([pts.map((p) => p.test_return), [base.t]], 0.15);
    const sx = (xh - xl) * 0.012, sy = (yh - yl) * 0.02;
    return {
      x: [xl, xh], y: [yl, yh], xTicks: W.niceTicks(xl, xh, 5, (v) => pct(v, pctDec(xl, xh))), yTicks: W.niceTicks(yl, yh, 5, (v) => pct(v, pctDec(yl, yh))),
      xTitle: "validation return (2023–24)", yTitle: "test return (2025+)",
      marks: [
        { type: "hline", y: base.t, color: "var(--text-3)", dash: true },
        { type: "vline", x: base.v, color: "var(--text-3)", width: 1 },
        { type: "rect", items: pts.map((p, j) => ({ x0: p.val_return - sx, x1: p.val_return + sx, y0: p.test_return - sy, y1: p.test_return + sy, round: 8,
          color: WORKER_COLORS[j % WORKER_COLORS.length], tip: `<b>Agent ${p.w}</b><br>Validation ${pct(p.val_return, 2)}<br>Test ${pct(p.test_return, 2)}` })) },
      ],
      legend: [{ label: "random ticket (lines)", color: "var(--text-3)", kind: "band" }],
    };
  });

  // ---------------- text and tables
  function verdict(g) {
    const f = g.final, name = GAME_NAME[g.game];
    if (!f) {
      const best = g.best ? pct(g.best.val_return, 2) : "–";
      return `Training is still running (${fmt(g.elapsed_h || 0, 2)} of ${fmt(g.budget_hours || 0, 0)} hours, ${fmt(g.n_rounds)} rounds). Best validation return so far is <b>${best}</b> per $1 against <b>${pct(g.baseline.val_return, 2)}</b> for a random ticket. That best score is chosen from many noisy evaluations, so it is optimistic. The test verdict appears when training ends.`;
    }
    const t = f.test, [dl, dh] = t.diff_ci;
    const call = dl > 0 ? `<b>beat</b> a random ticket on the test draws (95% CI of the difference ${pct(dl, 1)} to ${pct(dh, 1)}). With independent, uniform draws this is almost certainly luck plus payout-share effects, not prediction.`
      : dh < 0 ? `did <b>worse</b> than a random ticket on the test draws (95% CI of the difference ${pct(dl, 1)} to ${pct(dh, 1)}). What it learned from training and validation draws was noise that does not carry forward.`
      : `is <b>no different</b> from a random ticket on the test draws: the 95% CI of the difference (${pct(dl, 1)} to ${pct(dh, 1)}) includes zero.`;
    return `After ${fmt(g.elapsed_h, g.elapsed_h < 1 ? 2 : 1)} hours and ${fmt(g.n_rounds)} rounds of training and fine-tuning, the best ${name} agent returns <b>${pct(t.agent_return, 1)}</b> per $1 on ${fmt(t.draws)} unseen draws, against <b>${pct(t.random_return, 1)}</b> for a random ticket. It ${call}`;
  }

  function fillText() {
    const g = G(), f = g.final, name = GAME_NAME[g.game];
    $("r-title").textContent = `${name} agent: verdict`;
    $("r-status").textContent = g.status === "finished" ? "Finished" : "Training";
    $("r-status").className = "status " + (g.status === "finished" ? "finished" : "running");
    $("r-verdict").innerHTML = verdict(g);
    const rows = [
      ["Training time", `${fmt(g.elapsed_h || 0, 2)} h${g.budget_hours ? ` of ${fmt(g.budget_hours, 0)} h` : ""} on ${esc(g.device)}`],
      ["PBT rounds / agents", `${fmt(g.n_rounds)} rounds × ${g.pbt.population} agents × ${g.pbt.updates_per_round} PPO updates`],
      ["Fine-tuning events", `${fmt(g.n_events)} exploit + explore steps`],
      ["Data", Object.entries(g.data).map(([k, d]) => `${k} ${fmt(d.draws)} draws (${d.from} → ${d.to})`).join(" · ")],
      ["Best validation", g.best ? `${pct(g.best.val_return, 2)} (agent ${g.best.worker}, round ${g.best.round}) vs random ${pct(g.baseline.val_return, 2)}` : "–"],
    ];
    if (f) {
      rows.push(["Test return (2025+)", `agent ${pct(f.test.agent_return, 2)} [95% CI ${pct(f.test.agent_ci[0], 1)} to ${pct(f.test.agent_ci[1], 1)}] · random ${pct(f.test.random_return, 2)}`]);
      rows.push(["Avg numbers matched (test)", `agent ${fmt(f.test.agent_matches, 3)} · random ${fmt(f.test.random_matches, 3)}`]);
    }
    $("r-summary").innerHTML = rows.map(([k, v]) => `<tr><td>${k}</td><td class="mono">${v}</td></tr>`).join("");
    $("r-val-note").textContent = `Each thin line is one of the ${g.pbt.population} agents, scored on the ${fmt(g.data.val.draws)} validation draws after every round. ` +
      `The thick line is the best score so far; the dashed line is the exact expected return of a random ticket. Higher is better; 0% would be break-even.`;
    $("r-events-note").textContent = `${fmt(g.n_events)} times so far, a bottom-${Math.round(g.pbt.truncation * 100)}% agent copied a top agent and perturbed its hyperparameters. Latest first.`;
    const ev = (g.events || []).slice().reverse();
    $("r-events").innerHTML = "<thead><tr><th>Round</th><th>Agent</th><th>Copied</th><th>Val before → parent</th></tr></thead><tbody>" +
      (ev.length ? ev.map((e) => `<tr><td>${e.round}</td><td>${e.worker}</td><td>agent ${e.from}</td><td class="mono">${pct(e.loser_val, 1)} → ${pct(e.winner_val, 1)}</td></tr>`).join("")
        : `<tr><td colspan="4" class="muted">None yet: exploitation starts at round ${g.pbt.min_rounds_before_exploit}.</td></tr>`) + "</tbody>";
    $("r-test-note").textContent = f ? `Expected cumulative profit from one $1 ticket per draw, ${fmt(f.test.draws)} draws the agent never saw during training or tuning. Both lines fall: the house edge.`
      : "Appears when training ends: the test draws are only used once, at the very end.";
    $("r-policy-note").textContent = view.game === "toto"
      ? "Probability of each number being the agent's first pick for the next draw. A flat profile at the dashed line would be a random ticket."
      : "Probability of each digit in each position for the next draw. A flat profile at 10% would be a random ticket.";
    for (const id of ["c-test", "c-policy", "c-pop"]) $(id).hidden = !f;
    $("r-next").innerHTML = f ? `Agent's single most likely ticket for the draw after ${f.next_draw_after}: <b>${Array.isArray(f.next_pick) ? f.next_pick.join(" · ") : f.next_pick}</b>. It is no more likely to win than any other ticket.` : "";
    // hyperparameter selector + best table
    const keys = Object.keys(g.space);
    if (hpSel.dataset.game !== g.game) {
      const keep = hpSel.value;
      hpSel.innerHTML = keys.map((k) => `<option value="${k}">${HP_LABEL[k] || k}</option>`).join("");
      hpSel.value = keys.includes(keep) ? keep : "learning_rate";
      hpSel.dataset.game = g.game;
    }
    $("hp-desc").textContent = g.space[hpSel.value]?.desc || "";
    $("r-best-note").textContent = g.best ? `Agent ${g.best.worker} at round ${g.best.round}; copied ${fmt(g.best.lineage.length - 1)} times along its lineage; most recent: ${(g.best.lineage.length > 10 ? "… → " : "") + g.best.lineage.slice(-10).join(" → ")}.` : "";
    $("r-best").innerHTML = "<thead><tr><th>Hyperparameter</th><th>Best value</th><th>Search range</th><th>Tuning</th></tr></thead><tbody>" +
      (g.best ? keys.map((k) => { const s = g.space[k]; return `<tr><td>${HP_LABEL[k] || k}</td><td class="mono"><b>${fmtHp(k, g.best.hp[k])}</b></td>` +
        `<td class="mono">${s.values ? s.values.join(", ") : fmtHp(k, s.lo) + " – " + fmtHp(k, s.hi)}</td><td>${tuning(s.kind)}</td></tr>`; }).join("") : "") + "</tbody>";
    // model tab
    $("m-features").innerHTML = g.features.map((x) => `<li><code>${esc(x)}</code></li>`).join("");
    $("m-splits").textContent = Object.entries(g.data).map(([k, d]) => `${k} ${d.from} → ${d.to} (${fmt(d.draws)} draws)`).join("; ") + ".";
    const bestOf = (G2, k) => (G2 && G2.best ? fmtHp(k, G2.best.hp[k]) : "–");
    $("m-hp").innerHTML = "<thead><tr><th>Hyperparameter</th><th>Meaning</th><th>Range</th><th>Tuning</th><th>Best TOTO</th><th>Best 4D</th></tr></thead><tbody>" +
      keys.map((k) => { const s = g.space[k]; return `<tr><td>${HP_LABEL[k] || k}</td><td>${esc(s.desc)}</td><td class="mono">${s.values ? s.values.join(", ") : fmtHp(k, s.lo) + " – " + fmtHp(k, s.hi)}</td>` +
        `<td>${tuning(s.kind)}</td><td class="mono">${bestOf(RL.toto, k)}</td><td class="mono">${bestOf(RL.fourd, k)}</td></tr>`; }).join("") +
      Object.entries(g.fixed).map(([k, v]) => `<tr><td>${esc(k.replace(/_/g, " "))}</td><td>Fixed setting</td><td class="mono">${esc(Array.isArray(v) ? v.join(", ") : v)}</td><td>fixed</td><td></td><td></td></tr>`).join("") +
      Object.entries(g.pbt).map(([k, v]) => `<tr><td>PBT ${esc(k.replace(/_/g, " "))}</td><td>Population Based Training setting</td><td class="mono">${esc(Array.isArray(v) ? v.join(", ") : v)}</td><td>fixed</td><td></td><td></td></tr>`).join("") +
      "</tbody>";
  }
  const tuning = (kind) => ({ log: "PBT: ×0.8 / ×1.25 (log scale)", lin: "PBT: ×0.8 / ×1.25", choice: "PBT: resampled", arch: "inherited" }[kind] || kind);

  show();
})();
