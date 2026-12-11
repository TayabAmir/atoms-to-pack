// Renders every figure on the page from data/*.json (written by the pipeline).
const C = { teal: "#0f766e", amber: "#b45309", red: "#b91c1c", blue: "#1d4ed8",
            slate: "#475569", violet: "#7c3aed" };
const SERIES = [C.teal, C.amber, C.blue, C.violet];
const layoutBase = (title, x, y, extra = {}) => ({
  title: { text: title, font: { size: 14 }, x: 0.02 },
  margin: { l: 56, r: 14, t: 38, b: 46 }, paper_bgcolor: "#fff", plot_bgcolor: "#fff",
  font: { family: "Inter, system-ui, sans-serif", size: 12, color: "#1d232a" },
  xaxis: { title: x, gridcolor: "#eee", zeroline: false },
  yaxis: { title: y, gridcolor: "#eee", zeroline: false },
  legend: { orientation: "h", y: -0.22 }, ...extra,
});
const cfg = { displayModeBar: false, responsive: true };
const plot = (id, data, layout) => Plotly.newPlot(id, data, layout, cfg);
const get = (p) => fetch(`data/${p}`).then((r) => { if (!r.ok) throw new Error(p); return r.json(); });
const fact = (val, label, cls = "") => `<div class="fact ${cls}"><b>${val}</b><span>${label}</span></div>`;
const fmt = (x, d = 1) => Number(x).toFixed(d);

// ---------------------------------------------------------------- stage 1
function stage1(m) {
  const c = m.cathode;
  plot("xrd", [{ type: "bar", x: c.xrd.two_theta, y: c.xrd.intensity, width: 0.18,
    marker: { color: C.teal }, hovertemplate: "2θ %{x:.2f}°<br>I %{y:.1f}<extra></extra>" }],
    layoutBase("Simulated XRD of LiFePO₄ (Cu-Kα)", "2θ (°)", "Relative intensity",
      { annotations: c.top_peaks.slice(0, 5).map((p) => ({ x: p.two_theta, y: p.intensity,
        text: `(${p.hkl.join("")})`, showarrow: false, yshift: 10, font: { size: 10, color: C.slate } })) }));
  const eosTraces = m.collectors.map((e, i) => {
    const e0 = Math.min(...e.energies_eV);
    return { x: e.volumes_A3, y: e.energies_eV.map((v) => (v - e0) * 1000), mode: "lines+markers",
      name: `${e.symbol}: a₀ = ${e.lattice_constant_A} Å, B = ${e.bulk_modulus_GPa} GPa`,
      line: { color: [C.slate, C.amber][i] } };
  });
  plot("eos", eosTraces, layoutBase("Equation of state of the current-collector foils (ASE + EMT)",
    "Volume per atom (Å³)", "E − E₀ (meV/atom)"));
  document.getElementById("facts1").innerHTML =
    fact(`${c.theoretical_capacity_mAh_g} mAh/g`, "LiFePO₄ theoretical capacity") +
    fact(`${m.anode.theoretical_capacity_mAh_g} mAh/g`, "Graphite (LiC₆) theoretical capacity") +
    fact(`${c.density_g_cm3} g/cm³`, `crystal density, ${c.space_group}, ${c.atoms_in_cell} atoms per cell`) +
    fact(`${m.collectors[0].bulk_modulus_GPa} GPa`, "Al bulk modulus (EMT; experiment ≈ 76)");
}

// ---------------------------------------------------------------- stage 2
function stage2(c) {
  plot("vcurve", c.discharge.map((d, i) => ({ x: d.capacity_Ah, y: d.voltage_V, mode: "lines",
    name: `${d.c_rate}C (${d.current_A} A)`, line: { color: SERIES[i], width: 2.2 } })),
    layoutBase("Discharge curves (DFN model)", "Capacity discharged (Ah)", "Terminal voltage (V)"));
  plot("heat", c.discharge.map((d, i) => ({ x: d.time_s.map((t) => t / 60), y: d.heat_W, mode: "lines",
    name: `${d.c_rate}C`, line: { color: SERIES[i], width: 2.2 } })),
    layoutBase("Heat generated in one cell", "Time (min)", "Heat (W)"));
  const d2 = c.discharge.find((d) => d.c_rate === 2);
  document.getElementById("facts2").innerHTML =
    fact(`${d2.delivered_Ah} Ah`, `delivered at 2C (rated ${c.cell.nominal_capacity_Ah} Ah)`) +
    fact(`${fmt(d2.mean_heat_W, 2)} W`, "average heat per cell at 2C → stage 5") +
    fact(`R0 ${fmt(c.ecm.R0_ohm * 1000, 1)} mΩ`, `R1 ${fmt(c.ecm.R1_ohm * 1000, 1)} mΩ, τ ${fmt(c.ecm.tau_s, 1)} s (fitted circuit)`) +
    fact(`${c.ecm.fit_rmse_mV} mV`, "RMS error of the circuit fit");
}

// ---------------------------------------------------------------- stages 4/5 field rendering
const TURBO = [[48,18,59],[70,107,227],[40,187,236],[49,241,152],[164,252,60],[237,208,58],[251,128,34],[210,49,5],[122,4,3]];
function turbo(t) {
  t = Math.max(0, Math.min(1, t)) * (TURBO.length - 1);
  const i = Math.min(Math.floor(t), TURBO.length - 2), f = t - i, a = TURBO[i], b = TURBO[i + 1];
  return `rgb(${a.map((v, k) => Math.round(v + f * (b[k] - v))).join(",")})`;
}
function drawField(canvas, field, opts = {}) {
  const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const ctx = canvas.getContext("2d"); ctx.scale(dpr, dpr); ctx.clearRect(0, 0, w, h);
  const xs = field.xy_mm.map((p) => p[0]), ys = field.xy_mm.map((p) => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const s = Math.min((w - 20) / (x1 - x0), (h - 20) / (y1 - y0));
  const ox = (w - s * (x1 - x0)) / 2, oy = (h - s * (y1 - y0)) / 2;
  const P = (i) => [ox + (field.xy_mm[i][0] - x0) * s, h - (oy + (field.xy_mm[i][1] - y0) * s)];
  const T = field.T_C, lo = opts.lo ?? Math.min(...T), hi = opts.hi ?? Math.max(...T);
  for (const tri of field.triangles) {
    const [a, b, c] = tri.map(P);
    ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.lineTo(...c); ctx.closePath();
    if (opts.wire) {
      ctx.fillStyle = opts.colorOf ? opts.colorOf(tri) : "#f3f4f6"; ctx.fill();
      ctx.strokeStyle = "rgba(29,35,42,.45)"; ctx.lineWidth = 0.4; ctx.stroke();
    } else {
      const t = (T[tri[0]] + T[tri[1]] + T[tri[2]]) / 3;
      ctx.fillStyle = turbo((t - lo) / (hi - lo || 1)); ctx.fill();
      ctx.strokeStyle = ctx.fillStyle; ctx.lineWidth = 0.5; ctx.stroke();
    }
  }
  return [lo, hi];
}

function stage4(mesh, field, cad) {
  // colour triangles by region: cell if centroid inside a cell circle, else holder
  const R = 13, cells = cad.cell_centres_mm;
  const colorOf = (tri) => {
    const cx = tri.reduce((a, i) => a + field.xy_mm[i][0], 0) / 3;
    const cy = tri.reduce((a, i) => a + field.xy_mm[i][1], 0) / 3;
    return cells.some(([x, y]) => (cx - x) ** 2 + (cy - y) ** 2 < R * R) ? "#cfe9df" : "#e5e7eb";
  };
  const cv = document.getElementById("meshcanvas");
  const draw = () => drawField(cv, field, { wire: true, colorOf });
  draw(); window.addEventListener("resize", draw);
  document.getElementById("facts4").innerHTML =
    fact(mesh.triangles.toLocaleString(), "triangles") + fact(mesh.nodes.toLocaleString(), "nodes") +
    fact(mesh.gamma_min, "minimum element quality γ (1 = equilateral)") + fact(mesh.gamma_mean, "mean element quality γ") +
    fact(`${mesh.h_min_mm}–${mesh.h_max_mm} mm`, "element size range") + fact("13", "physical groups (12 cells + holder)");
}

function stage5(th, fields) {
  const names = { liquid: "Liquid cooled", air: "No coolant flow", hot_cell: "Aged cell" };
  const cbar = document.getElementById("cbar");
  cbar.style.background = `linear-gradient(90deg, ${Array.from({ length: 9 }, (_, i) => turbo(i / 8)).join(",")})`;
  const cv = document.getElementById("fieldcanvas");
  let current = "liquid";
  const draw = () => {  // colour scale per scenario, limits printed under the bar
    const [lo, hi] = drawField(cv, fields[current]);
    cbar.innerHTML = `<span style="left:0">${fmt(lo)} °C</span><span style="right:0">${fmt(hi)} °C</span>`;
  };
  const traces = Object.entries(th.scenarios).map(([k, s], i) => ({
    x: s.history.time_s.map((t) => t / 60), y: s.history.max_C, name: names[k], mode: "lines",
    line: { color: [C.teal, C.red, C.amber][i], width: 2.4 } }));
  plot("thist", traces, layoutBase(`Single 2C discharge: peak temperature over time`, "Time (min)", "T max (°C)"));
  const facts = () => {
    const s = th.scenarios[current];
    document.getElementById("facts5").innerHTML =
      fact(`${fmt(s.steady.peak_C)} °C`, `peak, continuous 2C cycling: ${names[current]}`, s.steady.peak_C > 45 ? "warn" : "") +
      fact(`${fmt(s.steady.cell_spread_C, 2)} °C`, "difference between the hottest and coolest cell (continuous duty)") +
      fact(`${fmt(s.peak_C)} °C`, `peak during a single ${fmt(th.duration_s / 60, 0)}-minute 2C discharge`) +
      fact(`${s.h_channel} W/m²K`, "channel heat-transfer coefficient");
  };
  document.querySelectorAll("#scen-tabs button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll("#scen-tabs button").forEach((x) => x.classList.toggle("on", x === b));
    current = b.dataset.s; draw(); facts();
  }));
  draw(); facts(); window.addEventListener("resize", draw);
}

// ---------------------------------------------------------------- stage 6
function stage6(ci) {
  const e = ci.ecm_validation;
  plot("ecm", [
    { x: e.time_s, y: e.pybamm_V, name: "PyBaMM DFN", mode: "lines", line: { color: C.slate, width: 4 } },
    { x: e.time_s, y: e.ngspice_V, name: "ngspice circuit", mode: "lines", line: { color: C.amber, width: 2, dash: "dash" } }],
    layoutBase(`2C pulse: equivalent circuit vs DFN (RMS error ${e.rmse_mV} mV)`, "Time (s)", "Voltage (V)"));
  const b = ci.balancing;
  plot("bal", b.soc.map((s, i) => ({ x: b.time_s.map((t) => t / 60), y: s.map((v) => v * 100), mode: "lines",
    name: `group ${i + 1}`, line: { color: SERIES[i], width: 2.2 } })),
    layoutBase(`Passive balancing: SOC spread ${fmt(b.spread_initial_pct, 1)}% → ${fmt(b.spread_final_pct, 2)}%`,
      "Time (min)", "State of charge (%)"));
  document.getElementById("facts6").innerHTML =
    fact(`${e.rmse_mV} mV`, "RMS error, ngspice circuit vs PyBaMM") +
    fact(`${b.r_bal_ohm} Ω`, "bleed resistor per group") +
    fact(`${fmt(b.spread_initial_pct, 1)}% → ${fmt(b.spread_final_pct, 2)}%`, "SOC spread over 2 hours");
}

// ---------------------------------------------------------------- stage 7
function stage7(bms) {
  const n = bms.samples, x = [...Array(n).keys()], r = bms.response, st = bms.stimulus;
  const stateNames = ["IDLE", "PRECHARGE", "RUN", "FAULT"];
  const PHASES = { A: "A · rest, balancing", B: "B · start", C: "C · 2C discharge (PyBaMM + FEniCSx)",
                   D: "D · fault, clear", E: "E · injected over-temp" };
  const digital = (y, name, k) => ({ x, y: y.map((v) => v * 0.7 + k), name, mode: "lines",
    line: { shape: "hv", width: 1.8, color: C.teal }, yaxis: "y3", showlegend: false,
    hovertemplate: `${name}: %{customdata}<extra></extra>`, customdata: y });
  const rows = [
    ["contactor", r.contactor], ["precharge", r.precharge],
    ...[0, 1, 2, 3].map((i) => [`bal_en[${i}]`, r.bal_en.map((v) => (v >> i) & 1)]),
    ["uv_fault", r.uv_fault], ["ot_fault", r.ot_fault], ["ov_fault", r.ov_fault]];
  const traces = [
    ...st.v_mV.map((v, i) => ({ x, y: v.map((m) => m / 1000), name: `cell ${i + 1}`, mode: "lines",
      line: { width: 1.5, color: SERIES[i] }, yaxis: "y" })),
    { x, y: st.temp_C, name: "temperature", mode: "lines", line: { color: C.red, width: 1.8, dash: "dot" }, yaxis: "y2" },
    ...rows.map(([nme, y], k) => digital(y, nme, rows.length - 1 - k)),
  ];
  // phase bands
  const shapes = [], ann = [];
  let start = 0;
  for (let i = 1; i <= n; i++) {
    if (i === n || bms.phase[i].split(" ")[0] !== bms.phase[start].split(" ")[0]) {
      shapes.push({ type: "rect", xref: "x", yref: "paper", x0: start - 0.5, x1: i - 0.5, y0: 0, y1: 1,
        fillcolor: shapes.length % 2 ? "#f4f3ee" : "#fff", line: { width: 0 }, layer: "below" });
      ann.push({ x: (start + i) / 2, y: 1.04, xref: "x", yref: "paper", showarrow: false,
        text: PHASES[bms.phase[start][0]], font: { size: 10.5, color: C.slate } });
      start = i;
    }
  }
  // state ribbon
  let s0 = 0;
  for (let i = 1; i <= n; i++) {
    if (i === n || r.state[i] !== r.state[s0]) {
      shapes.push({ type: "rect", xref: "x", yref: "y3", x0: s0 - 0.5, x1: i - 0.5, y0: rows.length, y1: rows.length + 0.7,
        fillcolor: ["#cbd5e1", "#fde68a", "#99f6e4", "#fecaca"][r.state[s0]], line: { width: 0.5, color: "#fff" } });
      if (i - s0 > 4) ann.push({ x: (s0 + i - 1) / 2, y: rows.length + 0.35, xref: "x", yref: "y3", showarrow: false,
        text: stateNames[r.state[s0]], font: { size: 10, family: "ui-monospace, Menlo, monospace" } });
      s0 = i;
    }
  }
  plot("wave", traces, {
    ...layoutBase("", "", ""), shapes, annotations: ann, margin: { l: 88, r: 56, t: 34, b: 46 },
    xaxis: { anchor: "y3", title: "ADC sample", gridcolor: "#eee", zeroline: false },
    yaxis: { domain: [0.66, 1], title: "Cell (V)", gridcolor: "#eee" },
    yaxis2: { overlaying: "y", side: "right", title: "T (°C)", showgrid: false, range: [20, 70] },
    yaxis3: { domain: [0, 0.6], tickvals: rows.map((_, k) => rows.length - 1 - k + 0.35).concat([rows.length + 0.35]),
      ticktext: rows.map(([nme]) => nme).concat(["state"]), showgrid: false, zeroline: false,
      range: [-0.3, rows.length + 0.9], tickfont: { family: "ui-monospace, Menlo, monospace", size: 11 } },
    legend: { orientation: "h", y: -0.1 },
  });
  const syn = bms.synthesis;
  document.getElementById("facts7").innerHTML =
    fact(`${bms.mismatches} / ${n}`, "samples where the RTL differs from the reference model", bms.mismatches ? "warn" : "") +
    fact(`${syn.ice40_lut4} LUT4 + ${syn.ice40_dff} FF`, "Lattice iCE40 resources (Yosys synth_ice40)") +
    fact(syn.generic_cells, "generic gate-level cells (Yosys synth)") +
    fact(`${bms.params.DEB} samples`, "fault debounce window");
}

// ---------------------------------------------------------------- boot
(async () => {
  await new Promise((r) => (window.Plotly ? r() : window.addEventListener("load", r)));
  const [m, c, cad, mesh, th, ci, bms, meta] = await Promise.all(
    ["materials.json", "cell.json", "cad.json", "mesh.json", "thermal.json", "circuit.json", "bms.json", "meta.json"].map(get));
  const fields = Object.fromEntries(await Promise.all(
    ["liquid", "air", "hot_cell"].map(async (k) => [k, await get(`field_${k}.json`)])));
  const liq = th.scenarios.liquid, air = th.scenarios.air;
  document.getElementById("kpis").innerHTML = [
    [`${cad.layout}`, "12 × 26650 LFP cells, 13.2 V nominal"],
    [`${fmt(liq.steady.peak_C)} °C`, `continuous 2C with liquid cooling (${fmt(air.steady.peak_C)} °C without)`],
    [`${ci.ecm_validation.rmse_mV} mV`, "circuit vs DFN RMS error"],
    [`${bms.mismatches} mismatches`, `RTL vs reference model over ${bms.samples} samples`],
    ["9 tools", "in one continuous pipeline"],
  ].map(([b, s]) => `<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join("");
  stage1(m); stage2(c); stage4(mesh, fields.liquid, cad); stage5(th, fields); stage6(ci); stage7(bms);
  document.getElementById("facts3").innerHTML =
    fact(`${cad.block_mm.join(" × ")} mm`, "Al block envelope") + fact(`${cad.block_mass_g} g`, "block mass (Al 6061)") +
    fact(`${cad.pitch_mm} mm`, "cell pitch") + fact(`Ø${cad.channel_d_mm} mm × 6`, "coolant channels");
  document.getElementById("buildmeta").textContent = `Results generated ${meta.generated} · commit ${meta.commit}`;
})().catch((e) => { console.error(e); document.body.insertAdjacentHTML("afterbegin",
  `<p style="background:#fee;padding:8px 24px;margin:0">Could not load results (${e.message}). Run <code>make site</code> first.</p>`); });
