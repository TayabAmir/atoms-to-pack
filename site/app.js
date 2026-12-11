// Renders every figure and table on the page from data/*.json (written by the pipeline).
const INK = "#18181b", ACCENT = "#2563eb", GREY = "#71717a", RED = "#b91c1c";
// Series are told apart by dash pattern as well as colour.
const SERIES = [
  { color: INK, dash: "solid" }, { color: ACCENT, dash: "dash" },
  { color: GREY, dash: "dot" }, { color: RED, dash: "dashdot" },
];
const line = (i, width = 2) => ({ color: SERIES[i].color, dash: SERIES[i].dash, width });
const FONT = "IBM Plex Sans, system-ui, sans-serif";
const MONO = "IBM Plex Mono, ui-monospace, monospace";

const layoutBase = (x, y, extra = {}) => ({
  margin: { l: 58, r: 16, t: 12, b: 70 }, paper_bgcolor: "#fff", plot_bgcolor: "#fff",
  font: { family: FONT, size: 12, color: "#3f3f46" },
  xaxis: { title: { text: x, standoff: 8 }, gridcolor: "#f0f0f2", linecolor: "#a1a1aa", zeroline: false, ticks: "outside", tickcolor: "#a1a1aa" },
  yaxis: { title: { text: y, standoff: 8 }, gridcolor: "#f0f0f2", linecolor: "#a1a1aa", zeroline: false, ticks: "outside", tickcolor: "#a1a1aa" },
  legend: { orientation: "h", y: -0.28, x: 0, font: { size: 12 } },
  hoverlabel: { font: { family: MONO, size: 12 } },
  ...extra,
});
const cfg = { displayModeBar: false, responsive: true };
const plot = (id, data, layout) => Plotly.newPlot(id, data, layout, cfg);
const BUILD = document.querySelector('meta[name="build"]')?.content ?? "";
const get = (p) => fetch(`data/${p}?v=${BUILD}`).then((r) => { if (!r.ok) throw new Error(p); return r.json(); });
const row = (val, label, cls = "") => `<tr class="${cls}"><th scope="row">${label}</th><td>${val}</td></tr>`;
const fmt = (x, d = 1) => Number(x).toFixed(d);
const setRows = (id, html) => { document.getElementById(id).innerHTML = `<tbody>${html}</tbody>`; };

// ---------------------------------------------------------------- 1 materials
function stage1(m) {
  const c = m.cathode;
  plot("xrd", [{ type: "bar", x: c.xrd.two_theta, y: c.xrd.intensity, width: 0.18,
    marker: { color: INK }, hovertemplate: "2θ %{x:.2f}°, I %{y:.1f}<extra></extra>" }],
    layoutBase("2θ (degrees)", "Relative intensity", {
      annotations: c.top_peaks.slice(0, 5).map((p) => ({ x: p.two_theta, y: p.intensity,
        text: `(${p.hkl.join("")})`, showarrow: false, yshift: 10, font: { size: 11, family: MONO, color: GREY } })) }));
  plot("eos", m.collectors.map((e, i) => {
    const e0 = Math.min(...e.energies_eV);
    return { x: e.volumes_A3, y: e.energies_eV.map((v) => (v - e0) * 1000), mode: "lines+markers",
      name: `${e.symbol}: a₀ ${e.lattice_constant_A} Å, B ${e.bulk_modulus_GPa} GPa`,
      line: line(i), marker: { size: 5, symbol: ["circle", "square"][i] } };
  }), layoutBase("Volume per atom (Å³)", "E − E₀ (meV per atom)"));
  setRows("facts1",
    row(`${c.theoretical_capacity_mAh_g} mAh/g`, "LiFePO₄ theoretical capacity") +
    row(`${m.anode.theoretical_capacity_mAh_g} mAh/g`, "Graphite (LiC₆) theoretical capacity") +
    row(`${c.density_g_cm3} g/cm³`, `LiFePO₄ density (${c.space_group}, ${c.atoms_in_cell} atoms per cell)`) +
    row(`${m.collectors[0].bulk_modulus_GPa} GPa`, "Al bulk modulus, EMT (measured: about 76 GPa)"));
}

// ---------------------------------------------------------------- 2 cell
function stage2(c) {
  plot("vcurve", c.discharge.map((d, i) => ({ x: d.capacity_Ah, y: d.voltage_V, mode: "lines",
    name: `${d.c_rate}C (${d.current_A} A)`, line: line(i) })),
    layoutBase("Capacity discharged (Ah)", "Terminal voltage (V)"));
  plot("heat", c.discharge.map((d, i) => ({ x: d.time_s.map((t) => t / 60), y: d.heat_W, mode: "lines",
    name: `${d.c_rate}C`, line: line(i) })),
    layoutBase("Time (min)", "Heat (W)"));
  const d2 = c.discharge.find((d) => d.c_rate === 2);
  setRows("facts2",
    row(`${d2.delivered_Ah} Ah`, `Capacity delivered at 2C (rated ${c.cell.nominal_capacity_Ah} Ah)`) +
    row(`${fmt(d2.mean_heat_W, 2)} W`, "Average heat per cell at 2C") +
    row(`${fmt(c.ecm.R0_ohm * 1000, 1)} mΩ`, "Fitted series resistance R0") +
    row(`${fmt(c.ecm.R1_ohm * 1000, 1)} mΩ, ${fmt(c.ecm.tau_s, 1)} s`, "Fitted R1 and time constant τ") +
    row(`${c.ecm.fit_rmse_mV} mV`, "RMS error of the circuit fit"));
}

// ---------------------------------------------------------------- 4/5 field rendering
// viridis, sampled at nine points
const VIRIDIS = [[68,1,84],[71,44,122],[59,81,139],[44,113,142],[33,144,141],[39,173,129],[92,200,99],[170,220,50],[253,231,37]];
function cmap(t) {
  t = Math.max(0, Math.min(1, t)) * (VIRIDIS.length - 1);
  const i = Math.min(Math.floor(t), VIRIDIS.length - 2), f = t - i, a = VIRIDIS[i], b = VIRIDIS[i + 1];
  return `rgb(${a.map((v, k) => Math.round(v + f * (b[k] - v))).join(",")})`;
}
function drawField(canvas, field, opts = {}) {
  const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const ctx = canvas.getContext("2d"); ctx.scale(dpr, dpr); ctx.clearRect(0, 0, w, h);
  const xs = field.xy_mm.map((p) => p[0]), ys = field.xy_mm.map((p) => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const s = Math.min((w - 24) / (x1 - x0), (h - 24) / (y1 - y0));
  const ox = (w - s * (x1 - x0)) / 2, oy = (h - s * (y1 - y0)) / 2;
  const P = (i) => [ox + (field.xy_mm[i][0] - x0) * s, h - (oy + (field.xy_mm[i][1] - y0) * s)];
  const T = field.T_C, lo = Math.min(...T), hi = Math.max(...T);
  for (const tri of field.triangles) {
    const [a, b, c] = tri.map(P);
    ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.lineTo(...c); ctx.closePath();
    if (opts.wire) {
      ctx.fillStyle = opts.colorOf(tri); ctx.fill();
      ctx.strokeStyle = "rgba(9,9,11,.35)"; ctx.lineWidth = 0.4; ctx.stroke();
    } else {
      const t = (T[tri[0]] + T[tri[1]] + T[tri[2]]) / 3;
      ctx.fillStyle = cmap((t - lo) / (hi - lo || 1)); ctx.fill();
      ctx.strokeStyle = ctx.fillStyle; ctx.lineWidth = 0.5; ctx.stroke();
    }
  }
  return [lo, hi];
}

function stage4(mesh, field, cad) {
  const R = 13, cells = cad.cell_centres_mm;
  const colorOf = (tri) => {
    const cx = tri.reduce((a, i) => a + field.xy_mm[i][0], 0) / 3;
    const cy = tri.reduce((a, i) => a + field.xy_mm[i][1], 0) / 3;
    return cells.some(([x, y]) => (cx - x) ** 2 + (cy - y) ** 2 < R * R) ? "#dbeafe" : "#ffffff";
  };
  const cv = document.getElementById("meshcanvas");
  const draw = () => drawField(cv, field, { wire: true, colorOf });
  draw(); window.addEventListener("resize", draw);
  setRows("facts4",
    row(mesh.triangles.toLocaleString(), "Triangles") + row(mesh.nodes.toLocaleString(), "Nodes") +
    row(mesh.gamma_min, "Worst element quality γ (1 = equilateral)") + row(mesh.gamma_mean, "Mean element quality γ") +
    row(`${mesh.h_min_mm}–${mesh.h_max_mm} mm`, "Element size range") + row("12 + 1", "Tagged regions (cells + block)"));
}

function stage5(th, fields) {
  const names = { liquid: "Liquid cooled", air: "No coolant flow", hot_cell: "One aged cell" };
  const cbar = document.getElementById("cbar");
  cbar.style.background = `linear-gradient(90deg, ${Array.from({ length: 9 }, (_, i) => cmap(i / 8)).join(",")})`;
  const cv = document.getElementById("fieldcanvas");
  let current = "liquid";
  const draw = () => {
    const [lo, hi] = drawField(cv, fields[current]);
    cbar.innerHTML = `<span style="left:0">${fmt(lo)} °C</span><span style="right:0">${fmt(hi)} °C</span>`;
  };
  plot("thist", Object.entries(th.scenarios).map(([k, s], i) => ({
    x: s.history.time_s.map((t) => t / 60), y: s.history.max_C, name: names[k], mode: "lines", line: line(i) })),
    layoutBase("Time (min)", "Highest temperature (°C)"));
  const table = () => {
    const s = th.scenarios[current];
    setRows("facts5",
      row(`${fmt(s.steady.peak_C)} °C`, `${names[current]}: peak, continuous 2C cycling`, s.steady.peak_C > 45 ? "warn" : "") +
      row(`${fmt(s.steady.cell_spread_C, 2)} °C`, "Spread between hottest and coolest cell, continuous") +
      row(`${fmt(s.peak_C)} °C`, `Peak during one ${fmt(th.duration_s / 60, 0)}-minute 2C discharge`) +
      row(`${s.h_channel} W/m²·K`, "Heat-transfer coefficient in the channels"));
  };
  const buttons = document.querySelectorAll("#scen-tabs button");
  buttons.forEach((b) => b.addEventListener("click", () => {
    buttons.forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    current = b.dataset.s; draw(); table();
  }));
  draw(); table(); window.addEventListener("resize", draw);
}

// ---------------------------------------------------------------- 6 circuit
function stage6(ci) {
  const e = ci.ecm_validation;
  plot("ecm", [
    { x: e.time_s, y: e.pybamm_V, name: "Electrochemical model (PyBaMM)", mode: "lines", line: { color: "#a1a1aa", width: 5 } },
    { x: e.time_s, y: e.ngspice_V, name: "Equivalent circuit (ngspice)", mode: "lines", line: { color: ACCENT, width: 1.8, dash: "dash" } }],
    layoutBase("Time (s)", "Terminal voltage (V)"));
  const b = ci.balancing;
  plot("bal", b.soc.map((s, i) => ({ x: b.time_s.map((t) => t / 60), y: s.map((v) => v * 100), mode: "lines",
    name: `Group ${i + 1}`, line: line(i) })),
    layoutBase("Time (min)", "State of charge (%)"));
  setRows("facts6",
    row(`${e.rmse_mV} mV`, "RMS difference, circuit against electrochemical model") +
    row(`${b.r_bal_ohm} Ω`, "Bleed resistor per group") +
    row(`${fmt(b.spread_initial_pct, 1)} % → ${fmt(b.spread_final_pct, 2)} %`, "State-of-charge spread over two hours"));
}

// ---------------------------------------------------------------- 7 BMS logic
function stage7(bms) {
  const n = bms.samples, x = [...Array(n).keys()], r = bms.response, st = bms.stimulus;
  const stateNames = ["IDLE", "PRECHARGE", "RUN", "FAULT"];
  const rows = [
    ["contactor", r.contactor], ["precharge", r.precharge],
    ...[0, 1, 2, 3].map((i) => [`bal_en[${i}]`, r.bal_en.map((v) => (v >> i) & 1)]),
    ["uv_fault", r.uv_fault], ["ot_fault", r.ot_fault], ["ov_fault", r.ov_fault]];
  const digital = (y, name, k) => ({ x, y: y.map((v) => v * 0.7 + k), name, mode: "lines",
    line: { shape: "hv", width: 1.6, color: name.includes("fault") ? RED : INK }, yaxis: "y3", showlegend: false,
    hovertemplate: `${name} = %{customdata}<extra></extra>`, customdata: y });
  const traces = [
    ...st.v_mV.map((v, i) => ({ x, y: v.map((m) => m / 1000), name: `Cell ${i + 1}`, mode: "lines",
      line: line(i, 1.4), yaxis: "y" })),
    { x, y: st.temp_C, name: "Temperature", mode: "lines", line: { color: RED, width: 1.6, dash: "dot" }, yaxis: "y2" },
    ...rows.map(([nme, y], k) => digital(y, nme, rows.length - 1 - k)),
  ];
  const shapes = [], ann = [];
  let start = 0;
  for (let i = 1; i <= n; i++) {
    if (i === n || bms.phase[i][0] !== bms.phase[start][0]) {
      shapes.push({ type: "rect", xref: "x", yref: "paper", x0: start - 0.5, x1: i - 0.5, y0: 0, y1: 1,
        fillcolor: shapes.length % 2 ? "#f4f4f5" : "#ffffff", line: { width: 0 }, layer: "below" });
      ann.push({ x: (start + i - 1) / 2, y: 1.0, xref: "x", yref: "paper", yanchor: "bottom", showarrow: false,
        text: bms.phase[start][0], font: { size: 12, family: MONO, color: INK } });
      start = i;
    }
  }
  let s0 = 0;
  const fills = ["#f4f4f5", "#dbeafe", "#e4e4e7", "#fecaca"];
  for (let i = 1; i <= n; i++) {
    if (i === n || r.state[i] !== r.state[s0]) {
      shapes.push({ type: "rect", xref: "x", yref: "y3", x0: s0 - 0.5, x1: i - 0.5, y0: rows.length, y1: rows.length + 0.7,
        fillcolor: fills[r.state[s0]], line: { width: 1, color: "#fff" } });
      if (i - s0 > 6) ann.push({ x: (s0 + i - 1) / 2, y: rows.length + 0.35, xref: "x", yref: "y3", showarrow: false,
        text: stateNames[r.state[s0]], font: { size: 10.5, family: MONO, color: INK } });
      s0 = i;
    }
  }
  plot("wave", traces, {
    ...layoutBase("", ""), shapes, annotations: ann, margin: { l: 92, r: 52, t: 28, b: 96 },
    xaxis: { anchor: "y3", title: { text: "ADC sample" }, gridcolor: "#f0f0f2", zeroline: false, linecolor: "#a1a1aa" },
    yaxis: { domain: [0.66, 1], title: { text: "Cell (V)" }, gridcolor: "#f0f0f2", zeroline: false },
    yaxis2: { overlaying: "y", side: "right", title: { text: "T (°C)" }, showgrid: false, range: [20, 70] },
    yaxis3: { domain: [0, 0.6], showgrid: false, zeroline: false, range: [-0.3, rows.length + 0.9],
      tickvals: rows.map((_, k) => rows.length - 1 - k + 0.35).concat([rows.length + 0.35]),
      ticktext: rows.map(([nme]) => nme).concat(["state"]), tickfont: { family: MONO, size: 11 } },
    legend: { orientation: "h", y: -0.16, x: 0 },
  });
  const syn = bms.synthesis;
  setRows("facts7",
    row(`${bms.mismatches} of ${n}`, "Samples where the RTL differs from the reference model", bms.mismatches ? "warn" : "") +
    row(`${syn.ice40_lut4} LUT4, ${syn.ice40_dff} flip-flops`, "Lattice iCE40 resources (Yosys)") +
    row(syn.generic_cells, "Generic gate-level cells (Yosys)") +
    row(`${bms.params.DEB} samples`, "Fault debounce window"));
}

// ---------------------------------------------------------------- start
(async () => {
  await new Promise((r) => (window.Plotly ? r() : window.addEventListener("load", r)));
  const [m, c, cad, mesh, th, ci, bms, meta] = await Promise.all(
    ["materials.json", "cell.json", "cad.json", "mesh.json", "thermal.json", "circuit.json", "bms.json", "meta.json"].map(get));
  const fields = Object.fromEntries(await Promise.all(
    ["liquid", "air", "hot_cell"].map(async (k) => [k, await get(`field_${k}.json`)])));
  const liq = th.scenarios.liquid, air = th.scenarios.air;
  setRows("summary",
    row(`${cad.layout}, 12 cells`, "Configuration (26650 LiFePO₄, 13.2 V nominal)") +
    row(`${fmt(liq.steady.peak_C)} °C`, "Peak temperature, continuous 2C, liquid cooled") +
    row(`${fmt(air.steady.peak_C)} °C`, "Same, with no coolant flow", air.steady.peak_C > 45 ? "warn" : "") +
    row(`${ci.ecm_validation.rmse_mV} mV`, "Circuit model against electrochemical model, RMS") +
    row(`${bms.mismatches} of ${bms.samples}`, "BMS outputs differing from the reference model"));
  stage1(m); stage2(c); stage4(mesh, fields.liquid, cad); stage5(th, fields); stage6(ci); stage7(bms);
  setRows("facts3",
    row(`${cad.block_mm.join(" × ")} mm`, "Block envelope") + row(`${cad.block_mass_g} g`, "Block mass (Al 6061)") +
    row(`${cad.pitch_mm} mm`, "Cell pitch") + row(`6 × Ø${cad.channel_d_mm} mm`, "Coolant channels"));
  document.getElementById("buildmeta").textContent = `Results generated ${meta.generated}.`;
})().catch((e) => {
  console.error(e);
  document.body.insertAdjacentHTML("afterbegin",
    `<p role="alert" style="background:#fef2f2;color:#991b1b;padding:10px 24px;margin:0">Results could not be loaded (${e.message}).</p>`);
});
