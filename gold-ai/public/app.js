"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const usd = n => (n < 0 ? "-$" : "$") + Math.abs(Math.round(n)).toLocaleString("en-US");
const pct = (n, d = 1) => (n > 0 ? "+" : "") + n.toFixed(d) + "%";
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const dmy = s => { const [y, m, d] = s.split('-'); return d ? +d + ' ' + MON[+m - 1] + ' ' + y : MON[+m - 1] + ' ' + y; };
const ym = s => { const [y, m] = s.split("-"); return MON[+m - 1] + " " + y; };
const UNITS = { g: { lbl: "g", g: 1, per: "gram" }, tola: { lbl: "tola", g: 11.6638038, per: "tola" }, oz: { lbl: "oz t", g: 31.1034768, per: "troy oz" } };
const BULLION = ["bar", "coin"];
const S = {
  meta: null, mk: null, fc: null, unit: "g", tab: "appraise",
  spec: { weight_g: 10, karat: 22, form: "ring", craft: "Machine-made", condition: "New", hallmarked: true, asking: null, spot: null },
  hor: 12, scen: "base", drift: 0, vol: 1, kind: "item", range: 60, vScen: "base", vHor: 12, vault: []
};
const U = () => UNITS[S.unit];
const wTxt = g => +(g / U().g).toFixed(3) + " " + U().lbl;
const debounce = (f, t = 220) => { let h; return () => { clearTimeout(h); h = setTimeout(f, t); }; };

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  if (!r.ok) { const e = await r.json().catch(() => ({})); throw new Error(Array.isArray(e.detail) ? e.detail[0].msg : `${path} returned HTTP ${r.status}`); }
  return r.json();
}
const item = () => ({ weight_g: S.spec.weight_g, karat: S.spec.karat, form: S.spec.form, craft: S.spec.craft, condition: S.spec.condition, hallmarked: S.spec.hallmarked, asking_price: S.spec.asking || null, spot: S.spec.spot || null });
const valid = () => S.spec.weight_g > 0.1;

/* ---------- small UI helpers ---------- */
function chips(el, items, sel, pick) {
  el.innerHTML = items.map(i => `<button type="button" class="chip" data-v="${i.v}" aria-pressed="${String(sel) === String(i.v)}"${i.off ? " disabled" : ""}>${i.t}${i.s ? `<small>${i.s}</small>` : ""}</button>`).join("");
  el.onclick = e => { const b = e.target.closest(".chip"); if (b && !b.disabled) pick(b.dataset.v); };
}
function seg(el, attr, pick) {
  el.onclick = e => { const b = e.target.closest("button"); if (!b) return; $$("button", el).forEach(x => x.setAttribute("aria-pressed", x === b)); pick(b.dataset[attr]); };
}
const stats = (el, rows) => { el.innerHTML = rows.map(([t, v, s, c]) => `<div><dt>${t}</dt><dd class="${c || ""}">${v}${s ? `<small>${s}</small>` : ""}</dd></div>`).join(""); };

/* ---------- generic SVG line chart with hover readout ---------- */
function niceStep(r) { const p = 10 ** Math.floor(Math.log10(r)), f = r / p; return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p; }
function chart(el, o) {
  const W = 760, H = o.h || 290, m = { l: 58, r: 14, t: 28, b: 26 }, n = o.x.length, fy = o.yfmt || usd;
  const L = o.lines || [], B = o.bands || [], HL = o.hlines || [];
  const vals = [...L.flatMap(l => l.y.filter(v => v != null)), ...B.flatMap(b => [...b.lo, ...b.hi]), ...HL.map(h => h.y)];
  let lo = o.min ?? Math.min(...vals), hi = o.max ?? Math.max(...vals);
  const pad = (hi - lo || 1) * 0.08; if (o.min == null) lo -= pad; if (o.max == null) hi += pad;
  const X = i => m.l + (W - m.l - m.r) * (n < 2 ? 0 : i / (n - 1)), Y = v => m.t + (H - m.t - m.b) * (1 - (v - lo) / (hi - lo));
  const step = niceStep((hi - lo) / 4), ticks = [];
  for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) ticks.push(t);
  const path = y => { let d = "", on = false; y.forEach((v, i) => { if (v == null) { on = false; return; } d += (on ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1); on = true; }); return d; };
  const band = b => "M" + b.hi.map((v, i) => X(i).toFixed(1) + " " + Y(v).toFixed(1)).join("L") + "L" + b.lo.map((v, i) => X(i).toFixed(1) + " " + Y(v).toFixed(1)).reverse().join("L") + "Z";
  const xi = [...new Set([0, 1, 2, 3, 4].map(k => Math.round(k * (n - 1) / 4)))];
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${o.label || "Chart"}">`;
  s += ticks.map(t => `<line class="grid" x1="${m.l}" x2="${W - m.r}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${m.l - 8}" y="${Y(t) + 4}" text-anchor="end">${fy(t)}</text>`).join("");
  s += xi.map((i, k) => `<text x="${X(i)}" y="${H - 6}" text-anchor="${k === 0 ? "start" : i === n - 1 ? "end" : "middle"}">${o.x[i]}</text>`).join("");
  s += B.map(b => `<path d="${band(b)}" fill="${b.color}" opacity="${b.op}"/>`).join("");
  s += L.map(l => l.fill != null ? `<path d="${path(l.y)}L${X(n - 1)} ${Y(l.fill)}L${X(0)} ${Y(l.fill)}Z" fill="${l.color}" opacity=".16"/>` : "").join("");
  s += HL.map(h => `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(h.y)}" y2="${Y(h.y)}" stroke="${h.color}" stroke-dasharray="5 4"/><text x="${W - m.r}" y="${Y(h.y) - 5}" text-anchor="end" fill="${h.color}">${h.label}</text>`).join("");
  s += L.map(l => `<path d="${path(l.y)}" fill="none" stroke="${l.color}" stroke-width="${l.w || 2.2}" ${l.dash ? 'stroke-dasharray="5 4"' : ""} stroke-linejoin="round"/>`).join("");
  s += `<g class="hv" style="display:none"><line y1="${m.t}" y2="${H - m.b}" stroke="#f0e6cc" stroke-opacity=".4"/>${L.map(l => `<circle r="4" fill="${l.color}" stroke="#0d2420" stroke-width="2"/>`).join("")}</g>`;
  s += `<text class="ro" x="${m.l}" y="15"></text><rect class="hit" x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="transparent"/></svg>`;
  el.innerHTML = s;
  const svg = $("svg", el), g = $(".hv", svg), ro = $(".ro", svg), vline = $("line", g), dots = $$("circle", g);
  const show = i => {
    ro.textContent = o.readout(i);
    vline.setAttribute("x1", X(i)); vline.setAttribute("x2", X(i));
    dots.forEach((d, k) => { const v = L[k].y[i]; d.style.display = v == null ? "none" : ""; if (v != null) { d.setAttribute("cx", X(i)); d.setAttribute("cy", Y(v)); } });
  };
  show(n - 1);
  $(".hit", svg).addEventListener("pointermove", e => {
    const r = svg.getBoundingClientRect(), px = (e.clientX - r.left) / r.width * W;
    g.style.display = ""; show(Math.max(0, Math.min(n - 1, Math.round((px - m.l) / (W - m.l - m.r) * (n - 1)))));
  });
  $(".hit", svg).addEventListener("pointerleave", () => { g.style.display = "none"; show(n - 1); });
}

/* ---------- spec panel ---------- */
function renderSpec() {
  const sp = S.spec, bull = BULLION.includes(sp.form), M = S.meta;
  chips($("#karats"), M.karats.map(k => ({ v: k.karat, t: k.karat + "K", s: "." + String(Math.round(k.fineness * 1000)).padStart(3, "0"), off: bull && k.karat < 21 })), sp.karat, v => { sp.karat = +v; renderSpec(); go(); });
  chips($("#forms"), M.forms.map(f => ({ v: f, t: f[0].toUpperCase() + f.slice(1) })), sp.form, v => {
    sp.form = v; if (BULLION.includes(v) && sp.karat < 21) sp.karat = 24; renderSpec(); go();
  });
  chips($("#crafts"), M.crafts.map(c => ({ v: c, t: c.replace("-made", "") })), sp.craft, v => { sp.craft = v; renderSpec(); go(); });
  chips($("#conds"), M.conditions.map(c => ({ v: c, t: c })), sp.condition, v => { sp.condition = v; renderSpec(); go(); });
  $("#craftF").hidden = bull;
  $("#wUnit").textContent = U().lbl;
}
function setWeightField() { $("#weight").value = +(S.spec.weight_g / U().g).toFixed(3); }

/* ---------- appraise ---------- */
async function appraise() {
  if (!valid()) { $("#verdict").textContent = "Enter a weight above 0.1 g."; return; }
  try { const r = await api("/predict", item()); S.last = r; drawAppraise(r); } catch (e) { $("#verdict").textContent = e.message; }
}
function drawAppraise(r) {
  const val = usd(r.estimate), w = r.weight_g / U().g;
  ["#ingotVal", "#ingotVal0"].forEach(q => { const t = $(q); t.textContent = val; t.setAttribute("font-size", val.length > 9 ? 40 : val.length > 7 ? 50 : 58); });
  $("#ingotStamp").textContent = Math.round(r.fineness * 1000);
  $("#ingotSub").textContent = `${r.karat}K, ${wTxt(r.weight_g)}`;
  const v = $("#verdict"), a = r.asking_price, d = r.diff_pct == null ? 0 : Math.abs(r.diff_pct);
  v.className = "verdict" + (r.verdict === "good_deal" ? " good" : r.verdict === "overpriced" ? " bad" : "");
  v.innerHTML = !r.verdict ? `Likely fair value is <b>${usd(r.low)} to ${usd(r.high)}</b>. Add an asking price to check a deal.`
    : r.verdict === "good_deal" ? `<b>${usd(a)}</b> is ${d}% under fair value and below the likely range of ${usd(r.low)} to ${usd(r.high)}.`
    : r.verdict === "fair" ? `<b>${usd(a)}</b> is inside the likely range of ${usd(r.low)} to ${usd(r.high)}, ${d}% ${r.diff_pct < 0 ? "under" : "over"} the estimate.`
    : `<b>${usd(a)}</b> is ${d}% above fair value. Aim nearer ${usd(r.estimate)}, or at most ${usd(r.high)}.`;
  drawRange(r);
  stats($("#stats"), [
    ["Melt value", usd(r.melt), `${usd(r.melt / w)} per ${U().per}`],
    ["Premium over melt", pct(r.premium_pct), `${usd(r.estimate - r.melt)} for form and finish`],
    ["Dealer buy-back", usd(r.buyback), "likely offer if you sell"],
    [`Per ${U().per}`, usd(r.estimate / w), `at ${usd(r.spot)} per oz gold`]
  ]);
  const mx = Math.max(1, ...r.attributions.map(x => Math.abs(x.delta_usd)));
  $("#attrib").innerHTML = r.attributions.map(x => {
    const wd = Math.abs(x.delta_usd) / mx * 50, pos = x.delta_usd >= 0;
    return `<div class="arow"><span>${x.factor}<small>${x.value}</small></span><div class="atrack"><i style="left:${pos ? 50 : 50 - wd}%;width:${wd}%;background:${pos ? "var(--gold)" : "var(--bad)"}"></i></div><b>${x.delta_usd > 0 ? "+" : ""}${usd(x.delta_usd)}</b></div>`;
  }).join("");
  const se = r.sensitivity, kc = se.karats.indexOf(r.karat);
  $("#sens").innerHTML = `<tr><th>Weight</th>${se.karats.map(k => `<th>${k}K</th>`).join("")}</tr>` + se.weights.map((wt, i) =>
    `<tr class="${i === 2 ? "cur" : ""}"><td>${+(wt / U().g).toFixed(2)} ${U().lbl}</td>${se.prices[i].map((p, j) => `<td class="${i === 2 && j === kc ? "cur" : ""}">${usd(p)}</td>`).join("")}</tr>`).join("");
}
function drawRange(r) {
  const pts = [["Buy-back", r.buyback], ["Melt", r.melt], ["Estimate", r.estimate]]; if (r.asking_price) pts.push(["Asking", r.asking_price]);
  const all = [...pts.map(p => p[1]), r.low, r.high], lo = Math.min(...all) * 0.94, hi = Math.max(...all) * 1.04;
  const X = v => 20 + 660 * (v - lo) / (hi - lo), col = r.verdict === "good_deal" ? "#8fd0a6" : r.verdict === "overpriced" ? "#ec7a58" : "#f0e6cc";
  let s = `<line x1="20" x2="680" y1="42" y2="42" stroke="#f0e6cc" stroke-opacity=".2"/><rect x="${X(r.low)}" y="34" width="${X(r.high) - X(r.low)}" height="16" rx="3" fill="#e0ae4a"/>`;
  s += `<text x="${X(r.low)}" y="29" text-anchor="middle">${usd(r.low)}</text><text x="${X(r.high)}" y="29" text-anchor="middle">${usd(r.high)}</text>`;
  s += `<circle cx="${X(r.estimate)}" cy="42" r="6" fill="#2b1a02" stroke="#f6d98c" stroke-width="2"/>`;
  if (r.asking_price) s += `<path d="M${X(r.asking_price) - 7} 2h14l-7 12z" fill="${col}"/>`;
  const last = [-999, -999];
  pts.sort((a, b) => a[1] - b[1]).forEach(([k, v]) => {
    const x = X(v), row = x - last[0] >= 92 ? 0 : x - last[1] >= 92 ? 1 : (last[0] <= last[1] ? 0 : 1);
    last[row] = x;
    const y = 70 + row * 16, anc = x < 50 ? "start" : x > 650 ? "end" : "middle";
    if (k !== "Estimate" && k !== "Asking") s += `<line x1="${x}" x2="${x}" y1="42" y2="${y - 12}" stroke="#9fb5aa" stroke-opacity=".6"/>`;
    s += `<text x="${x}" y="${y}" text-anchor="${anc}">${k} <tspan class="v">${usd(v)}</tspan></text>`;
  });
  $("#rangeSvg").innerHTML = s;
}

/* ---------- outlook ---------- */
async function outlook() {
  if (!valid()) return;
  try { S.fc = await api("/forecast", { ...item(), horizon_months: S.hor, scenario: S.scen, drift_delta: S.drift, vol_mult: S.vol }); drawOutlook(); } catch (e) { $("#olNote").textContent = e.message; }
}
function drawOutlook() {
  const r = S.fc, k = S.kind, base = k === "item" ? r.valuation.estimate : r.valuation.spot, F = r[k], x = ["Now", ...r.months.map(ym)];
  const ser = p => [base, ...F["p" + p]];
  const a = r.valuation.asking_price;
  $("#olTitle").textContent = k === "item" ? "Your piece: likely value" : "Gold spot, USD per troy oz";
  chart($("#olChart"), {
    x, label: "Forecast fan",
    bands: [{ lo: ser(10), hi: ser(90), color: "#e0ae4a", op: 0.16 }, { lo: ser(25), hi: ser(75), color: "#e0ae4a", op: 0.3 }],
    lines: [{ y: ser(50), color: "#f6d98c" }],
    hlines: k === "item" && a ? [{ y: a, color: "#ec7a58", label: "Asking " + usd(a) }] : [],
    readout: i => `${x[i]}  median ${usd(ser(50)[i])}, 10-90% range ${usd(ser(10)[i])} to ${usd(ser(90)[i])}`
  });
  const st = r.stats, last = F.p50.length - 1, sc = S.meta.scenarios[S.scen];
  stats($("#olStats"), [
    [`Median in ${S.hor} months`, usd(F.p50[last]), pct(st.end_change_pct) + " from now", st.end_change_pct >= 0 ? "up" : "down"],
    ["Likely range", `${usd(F.p10[last])} to ${usd(F.p90[last])}`, "10th to 90th percentile"],
    ["Chance of being higher", Math.round(st.prob_up * 100) + "%", "than today"],
    ["Model lean", st.signal, "net of the scenario you picked"],
    ["Yearly volatility", st.vol_ann_pct + "%", "swing assumed in the fan"]
  ]);
  $("#olNote").textContent = (S.scen === "custom" ? `Custom: ${pct(S.drift, 0)} yearly drift, ${S.vol.toFixed(1)}x volatility.` : `${sc.label}: ${sc.note} (${pct(sc.drift, 0)} yearly drift, ${sc.vol}x volatility).`) + " Gold is hard to time, so read the fan as a spread of outcomes, not a forecast to bet on.";
  const bt = r.backtest, dates = S.mk.series.dates.slice(-bt.origins).map(ym);
  $("#btNote").textContent = `Predicting ${bt.horizon} months ahead over the last ${bt.origins} months, the method missed by ${bt.mape_pct}% on average. Assuming no change missed by ${bt.naive_mape_pct}%. It called the direction right ${bt.directional_pct}% of the time.`;
  chart($("#btChart"), { x: dates, h: 230, label: "Backtest", lines: [{ y: bt.actual, color: "#f0e6cc" }, { y: bt.predicted, color: "#e0ae4a", dash: true }], readout: i => `${dates[i]}  actual ${usd(bt.actual[i])}, predicted ${usd(bt.predicted[i])}` });
}

/* ---------- predict: last 3 days + future table ---------- */
async function predictor() {
  if (!valid()) return;
  try { S.pr = await api("/predictor", { ...item(), horizon_months: 12, scenario: S.scen === "custom" ? "base" : S.scen }); drawPredict(); } catch (e) { $("#pNote").textContent = e.message; }
}
function drawPredict() {
  const r = S.pr, L = r.last3, sm = L.summary, sg = n => (n > 0 ? "+" : n < 0 ? "-" : "") + usd(Math.abs(n)).replace("-", "");
  const cls = n => n == null ? "" : n >= 0 ? "up" : "down";
  $("#l3Note").textContent = `Gold moved ${sg(sm.change)} per ounce (${pct(sm.change_pct, 2)}) from ${dmy(L.days[0].date)} to ${dmy(L.days[2].date)}, trading between ${usd(sm.low)} and ${usd(sm.high)}. Your piece changed by ${sg(sm.piece_change)} over the same days.`;
  const wk = g => usd(g) + (S.unit === "tola" ? "" : "");
  $("#l3").innerHTML = `<tr><th>Day</th><th>Gold per oz</th><th>Change</th><th>Your piece</th><th>24K per gram</th><th>22K per gram</th><th>18K per gram</th></tr>` +
    L.days.map(d => `<tr><td>${dmy(d.date)}</td><td>${usd(d.spot)}</td><td class="${cls(d.change)}">${d.change == null ? "-" : sg(d.change) + `<small>${pct(d.change_pct, 2)}</small>`}</td><td>${usd(d.piece_value)}</td><td>${wk(d.g24)}</td><td>${wk(d.g22)}</td><td>${wk(d.g18)}</td></tr>`).join("");
  const sc = S.meta.scenarios[r.scenario];
  $("#pNote").textContent = `From ${usd(r.base)} per ounce on ${dmy(r.as_of)}. Scenario: ${sc.label}. Short-term moves are mostly noise, so the range matters more than the middle figure.`;
  $("#pTable").innerHTML = `<tr><th>When</th><th>Date</th><th>Gold per oz</th><th>Your piece</th><th>Change</th></tr>` + r.rows.map(x =>
    `<tr><td>${x.label}</td><td>${dmy(x.date)}</td><td>${usd(x.spot.p50)}<small>${usd(x.spot.p10)} to ${usd(x.spot.p90)}</small></td><td>${usd(x.item.p50)}<small>${usd(x.item.p10)} to ${usd(x.item.p90)}</small></td><td class="${cls(x.change_pct)}">${pct(x.change_pct)}</td></tr>`).join("");
}

/* ---------- market ---------- */
function drawMarket() {
  const M = S.mk, sn = M.snapshot, se = M.series, c = v => (v >= 0 ? "up" : "down");
  stats($("#mkStats"), [
    ["Gold per oz", usd(sn.spot), "monthly average, " + ym(sn.as_of)],
    ["Past month", pct(sn.chg_1m), "", c(sn.chg_1m)], ["Past 12 months", pct(sn.chg_12m), "", c(sn.chg_12m)],
    ["From the high", pct(sn.from_ath_pct), `high ${usd(sn.ath)} in ${ym(sn.ath_date)}`, c(sn.from_ath_pct)],
    ["Yearly volatility", sn.vol_12m_pct + "%", "last 12 months"]
  ]);
  const n = S.range ? S.range : se.dates.length, cut = a => a.slice(-n), x = cut(se.dates).map(ym);
  chart($("#mkChart"), { x, label: "Gold price history", lines: [{ y: cut(se.price), color: "#f6d98c" }], readout: i => `${x[i]}  ${usd(cut(se.price)[i])} per oz` });
  const dd = cut(se.drawdown), xd = se.dates.map(ym);
  chart($("#ddChart"), { x: se.dates.map(ym), h: 220, max: 0, yfmt: v => v.toFixed(0) + "%", label: "Drawdown", lines: [{ y: se.drawdown, color: "#ec7a58", fill: 0 }], readout: i => `${xd[i]}  ${se.drawdown[i].toFixed(1)}% from the previous high` });
  chart($("#volChart"), { x: xd, h: 220, min: 0, yfmt: v => v.toFixed(0) + "%", label: "Volatility", lines: [{ y: se.vol, color: "#8fd0a6" }], readout: i => `${xd[i]}  ${se.vol[i] == null ? "n/a" : se.vol[i] + "% a year"}` });
  $("#karatTable").innerHTML = `<tr><th>Purity</th><th>Fineness</th><th>Per gram</th><th>Per tola</th><th>Per troy oz</th></tr>` + M.karats.map(k => `<tr><td>${k.karat}K</td><td>${k.fineness}</td><td>${usd(k.gram)}</td><td>${usd(k.tola)}</td><td>${usd(k.oz)}</td></tr>`).join("");
}

/* ---------- vault ---------- */
function saveVault() { try { localStorage.setItem("aurum.vault", JSON.stringify(S.vault)); } catch (e) { /* storage unavailable */ } $("#vaultCount").textContent = S.vault.length; }
async function drawVault() {
  const box = $("#vaultBody");
  if (!S.vault.length) { box.innerHTML = `<div class="empty"><b>Nothing in the vault yet.</b> Appraise a piece, then choose Add to vault to follow its value and outlook here.</div>`; return; }
  try {
    const r = await api("/portfolio/batch", { items: S.vault.map(({ id, ...i }) => i), horizon_months: S.vHor, scenario: S.vScen });
    const T = r.totals, pill = v => `<span class="verdict-pill pill-${v || "none"}">${{ good_deal: "Good deal", fair: "Fair", overpriced: "High" }[v] || "No ask"}</span>`;
    box.innerHTML = `<table class="vtable"><thead><tr><th>Piece</th><th>Melt</th><th>Fair value</th><th>Asking</th><th>Check</th><th>In ${r.horizon_months} mo</th><th></th></tr></thead><tbody>` +
      r.items.map((it, i) => `<tr><td>${it.form[0].toUpperCase() + it.form.slice(1)}, ${it.karat}K, ${wTxt(it.weight_g)}</td><td>${usd(it.melt)}</td><td>${usd(it.estimate)}</td><td>${it.asking_price ? usd(it.asking_price) : "-"}</td><td>${pill(it.verdict)}</td><td>${usd(it.projected)}</td><td><button data-rm="${i}" aria-label="Remove piece ${i + 1}">Remove</button></td></tr>`).join("") +
      `</tbody><tfoot><tr><td>Total</td><td>${usd(T.melt)}</td><td>${usd(T.fair)}</td><td>${T.asking_n ? usd(T.asking) : "-"}</td><td></td><td>${usd(T.projected)}</td><td></td></tr></tfoot></table>` +
      `<p class="note wide">Median outlook ${pct(r.end_change_pct)} over ${r.horizon_months} months, with a ${Math.round(r.prob_up * 100)}% chance of finishing higher. Likely range for the whole vault: ${usd(T.low)} to ${usd(T.high)}.</p>`;
  } catch (e) { box.textContent = e.message; }
}

/* ---------- wiring ---------- */
function go() { if (S.tab === "appraise") appraise(); else if (S.tab === "outlook") outlook(); else if (S.tab === "predict") predictor(); }
const goSoon = debounce(go);
function showTab(t) {
  S.tab = t;
  $$(".tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === t));
  $$(".view").forEach(v => v.hidden = v.id !== "v-" + t);
  if (t === "appraise") appraise(); else if (t === "outlook") outlook(); else if (t === "predict") predictor(); else if (t === "market") drawMarket(); else drawVault();
}
function bind() {
  $$(".tabs button").forEach(b => b.onclick = () => showTab(b.dataset.tab));
  seg($("#unitSeg"), "unit", u => { S.unit = u; setWeightField(); renderSpec(); if (S.tab === "vault") drawVault(); else if (S.tab === "predict") { if (S.pr) drawPredict(); } else if (S.last) { if (S.tab === "appraise") drawAppraise(S.last); else if (S.fc) drawOutlook(); } });
  $("#weight").oninput = e => { S.spec.weight_g = parseFloat(e.target.value) * U().g; goSoon(); };
  $("#asking").oninput = e => { S.spec.asking = parseFloat(e.target.value) || null; goSoon(); };
  $("#spotIn").oninput = e => { S.spec.spot = parseFloat(e.target.value) || null; goSoon(); };
  $("#hall").onchange = e => { S.spec.hallmarked = e.target.checked; go(); };
  $("#addVault").onclick = e => {
    if (!valid()) return; const { spot, ...it } = item(); S.vault.push({ ...it, id: Date.now() }); saveVault();
    e.target.textContent = "Added to vault"; setTimeout(() => e.target.textContent = "Add to vault", 1300);
  };
  const sc = Object.entries(S.meta.scenarios).map(([k, v]) => ({ v: k, t: v.label }));
  const drawScen = () => { chips($("#scen"), [...sc, { v: "custom", t: "Custom" }], S.scen, v => { S.scen = v; $("#customBox").hidden = v !== "custom"; drawScen(); outlook(); }); };
  drawScen();
  chips($("#pScen"), sc, S.scen === "custom" ? "base" : S.scen, function pick(v) { S.scen = v; chips($("#pScen"), sc, v, pick); drawScen(); predictor(); });
  chips($("#vScen"), sc, S.vScen, function pick(v) { S.vScen = v; chips($("#vScen"), sc, v, pick); drawVault(); });
  const outSoon = debounce(outlook, 260), vSoon = debounce(drawVault, 260);
  $("#hor").oninput = e => { S.hor = +e.target.value; $("#horVal").textContent = S.hor + " months"; outSoon(); };
  $("#drift").oninput = e => { S.drift = +e.target.value; $("#driftVal").textContent = pct(S.drift, 0); outSoon(); };
  $("#volm").oninput = e => { S.vol = +e.target.value / 100; $("#volVal").textContent = S.vol.toFixed(1) + "x"; outSoon(); };
  $("#vHor").oninput = e => { S.vHor = +e.target.value; $("#vHorVal").textContent = S.vHor + " months"; vSoon(); };
  seg($("#olSeg"), "k", k => { S.kind = k; if (S.fc) drawOutlook(); });
  seg($("#rangeSeg"), "r", r => { S.range = +r; drawMarket(); });
  $("#vaultBody").onclick = e => { const b = e.target.closest("[data-rm]"); if (b) { S.vault.splice(+b.dataset.rm, 1); saveVault(); drawVault(); } };
}

(async function init() {
  try {
    [S.meta, S.mk] = await Promise.all([api("/metadata"), api("/market/overview")]);
    try { S.vault = JSON.parse(localStorage.getItem("aurum.vault") || "[]"); } catch (e) { S.vault = []; }
    S.spec.spot = S.meta.spot; $("#spotIn").value = S.meta.spot; $("#spotTop").textContent = usd(S.meta.spot); $("#spotTop").title = "Latest reading, " + dmy(S.meta.as_of);
    const m = S.meta.model;
    $("#foot").textContent = `Gold is priced at ${usd(S.meta.spot)} per ounce (latest reading, ${dmy(S.meta.as_of)}); type a live price to override it. The premium model learned from ${m.n_listings.toLocaleString("en-US")} generated dealer-style listings, so treat figures as estimates, not an appraisal or financial advice.`;
    saveVault(); bind(); renderSpec(); setWeightField(); appraise();
  } catch (e) { $("#verdict").textContent = "Could not reach the Aurum API: " + e.message; }
})();
