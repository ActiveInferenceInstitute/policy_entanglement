const {cases, schema} = JSON.parse(byId("data").textContent);
// An exponential rendering of a large integer can denote a different
// integer to the exact CLI parser. Emit the represented value in full.
function commandNumber(value) {
  return Math.abs(value) >= 2 ** 53 ? BigInt(value).toString() : String(value);
}
function replayCommand(key, grid, calibration) {
  // Keep a negative exponent-form target in the same token as its option.
  const target = calibration ? " --target-score="+commandNumber(calibration.target) : "";
  return `uv run python scripts/explore.py --spec ${key}.json --steps ${grid.steps} --stop ${commandNumber(grid.stop)}${target} --output-dir output/replay`;
}
const first = Object.keys(cases)[0];
const fields = {
  total_correlation: ["Total correlation","nats","Dependence across all streams. This is the KL divergence from the joint law to the product of its current marginals."],
  kl_to_base: ["KL to baseline","nats","Distance in relative entropy from the independent law at λ = 0. This reference stays fixed when a comparison is pinned."],
  expected_score: ["Mean score","score","The posterior average of S = Σ(J − γ Kc). Larger λ favors higher scores. The derivative of this curve is the score variance."],
  score_variance: ["Score variance","score²","Sensitivity of the mean score to λ. When variance is small, even a precise mean can be hard to invert numerically."],
  entropy: ["Joint entropy","nats","Uncertainty in the complete joint policy. A concentrated joint law has less entropy."],
  free_energy: ["Free energy","log units","Log prior partition minus log posterior partition. These can cancel exactly even when the streams become dependent."],
  free_energy_slope: ["Energy slope","per λ","Prior mean of J minus posterior mean of S. Its sign depends on both tilts."],
  free_energy_curvature: ["Energy curvature","per λ²","Prior variance of J minus posterior variance of S. A difference of two nonnegative quantities can have either sign."]
};
const stories = {
  pair: ["Two streams favor matching choices. Move λ to see their joint policy change.", "Agreement without bias", "Both streams keep equal odds for either policy. The joint table reveals the change that their separate marginals conceal. At λ = 0 all four choices are equally likely."],
  bias: ["One matching outcome carries an extra cost. Follow the rise and fall of dependence.", "Dependence can peak", "Favoring one matching pair leaves less uncertainty to share. After every positive λ, some larger λ has less total correlation even as the mean score and KL to baseline grow."],
  triangle: ["Each pair prefers different choices. Three binary streams cannot all disagree.", "A frustrated loop", "Every best joint policy leaves one edge unsatisfied. Inspect each pair and compare the limiting probability of disagreement with the two-stream case."],
  chain: ["Neighboring streams prefer to agree along a chain of 64 binary choices.", "A large space, small tables", "Eliminating one endpoint at a time only requires a pair table. In this symmetric chain each of the 63 edges contributes the same information as the aligned pair."],
  custom: ["Inspect your model at each computed coupling strength.", "Read the pair in context", "A pair table sums over every other stream. Total correlation includes dependence across the entire model, which can differ from what any one pair shows."]
};
let key, model, selected, pin, edge, field, cell, gap, pointerLambda;
const sweep = byId("sweep"), metric = byId("metric"), edges = byId("edge");
const closest = lam => model.rows.reduce((best,row,i,rows) =>
  Math.abs(row.lambda - lam) < Math.abs(rows[best].lambda - lam) ? i : best, 0);
const valid = (value, length, fallback = 0) => {
  const index = Number(value);
  return value !== null && Number.isInteger(index) && index >= 0 && index < length ? index : fallback;
};
function remember() {
  const query = new URLSearchParams({case:key, point:selected, pin, field, edge, cell, gap:gap?1:0});
  try { history.replaceState(null, "", "#" + query); } catch { /* Some file viewers disallow navigation. */ }
}
function plot() {
  pointerLambda = drawCurve(model.rows,field,selected,pin,fields[field][0]);
}
function redraw() {
  const row = model.rows[selected], reference = model.rows[pin];
  const [,units,definition] = fields[field];
  const value = lambdaText(row.lambda);
  sweep.value = selected;
  sweep.setAttribute("aria-valuetext", "λ = " + value);
  caption("lambda",value);
  caption("current", number(row[field]));
  caption("units", units);
  caption("change", "Δ " + signed(row[field]-reference[field]));
  caption("selected","λ = " + value);
  caption("baseline","Pinned " + lambdaText(reference.lambda));
  caption("definition",definition);
  press(byId("gap"), gap);
  press(byId("joint"), !gap);
  metric.value = field;
  edges.value = edge;
  drawPair(row.pairs[edge],model.spec.factors[edge].scope,cell,gap,i => { cell=i; remember(); });
  for (const btn of byId("readings").children) {
    const id = btn.dataset.field;
    press(btn,id === field);
    btn.querySelector("strong").textContent = number(row[id]);
  }
  plot();
  remember();
}
function loadCase(id, state = new URLSearchParams()) {
  key = Object.hasOwn(cases,id) ? id : first;
  model = cases[key];
  const {spec, rows, plan, calibration, grid} = model;
  for (const btn of byId("cases").children) press(btn,btn.dataset.case === key);
  const [story, finding, reading] = stories[key];
  caption("story", story);
  caption("finding",finding);
  caption("reading",reading);
  if (key === "bias") {
    const peak = rows.reduce((a,b) => a.total_correlation > b.total_correlation ? a : b);
    caption("reading",reading + " The largest value on this grid is " + number(peak.total_correlation) + " nats at λ = " + lambdaText(peak.lambda) + ".");
  }
  caption("hash",model.sha256);
  caption("plan",`${spec.priors.length} streams · ${spec.factors.length} factors · γ = ${spec.gamma}. ${BigInt(plan.joint_states).toLocaleString("en-US")} possible joint policies. The largest elimination table has ${plan.peak_table_entries} entries. Induced width ${plan.induced_width}.`);
  caption("command",replayCommand(key, grid, calibration));
  caption("fit",calibration ? `Fitted λ = ${calibration.lambda} for a mean of ${calibration.target}. Residual ${calibration.residual} after ${calibration.iterations} iterations.` : "");
  caption("stop",lambdaText(grid.stop));
  sweep.max = rows.length - 1;
  field = Object.hasOwn(fields,state.get("field")) ? state.get("field") : "total_correlation";
  selected = valid(state.get("point"),rows.length,closest(calibration?.lambda ?? Math.min(1,grid.stop/2)));
  pin = valid(state.get("pin"),rows.length);
  edge = valid(state.get("edge"),spec.factors.length);
  cell = valid(state.get("cell"),rows[0].pairs[edge].flat().length);
  gap = state.get("gap") === "1";
  edges.replaceChildren();
  spec.factors.forEach(({scope},i) => {
    const label = scope.map(stream).join(" × ");
    edges.add(new Option((spec.factors.length > 1 ? (i+1) + " · " : "") + label,i));
  });
  edges.disabled = spec.factors.length === 1;
  redraw();
}

for (const [id,{spec}] of Object.entries(cases)) {
  const btn = document.createElement("button");
  btn.dataset.case = id;
  btn.innerHTML = motif(id);
  btn.append(document.createTextNode(spec.title));
  btn.onclick = () => loadCase(id,new URLSearchParams({field,point:selected,pin,gap:gap?1:0}));
  byId("cases").append(btn);
}
for (const [id,[name]] of Object.entries(fields)) metric.add(new Option(name,id));
for (const id of ["total_correlation","kl_to_base","expected_score","score_variance"]) {
  const btn = document.createElement("button");
  btn.dataset.field = id;
  btn.append(fields[id][0],document.createElement("strong"));
  btn.onclick = () => { field = id; redraw(); };
  byId("readings").append(btn);
}

function inspect(event) {
  const i = closest(pointerLambda(event.clientX));
  if (i !== selected) { selected = i; redraw(); }
}
const curve = byId("curve");
curve.onpointerdown = event => { curve.setPointerCapture(event.pointerId); inspect(event); };
curve.onpointermove = event => { if (curve.hasPointerCapture(event.pointerId)) inspect(event); };
metric.onchange = () => { field = metric.value; redraw(); };
edges.onchange = () => { edge = Number(edges.value); cell = 0; redraw(); };
sweep.oninput = () => { selected = Number(sweep.value); redraw(); };
byId("joint").onclick = () => { gap = false; redraw(); };
byId("gap").onclick = () => { gap = true; redraw(); };
byId("reset").onclick = () => loadCase(first);
byId("pin").onclick = () => { pin = selected; redraw(); };
byId("print").onclick = () => window.print();

function save(filename, content, type) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], {type}));
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href),5000);
}
byId("download").onclick = () => byId("exports").showModal();
byId("csv").onclick = () => {
  const columns = Object.keys(model.rows[0]).filter(k => k !== "pairs");
  const rows = model.rows.map(row => columns.map(k => row[k]).join(","));
  save(key + ".csv", [columns.join(","),...rows,""].join("\r\n"),"text/csv");
};
byId("json").onclick = () => save(key + "-sweep.json", JSON.stringify({schema,cases:{[key]:model}}),"application/json");
byId("input").onclick = () => save(key + ".json", model.input_json,"application/json");
byId("svg").onclick = () => {
  const w = Math.max(curve.clientWidth,360), h = curve.clientHeight;
  const title = `${fields[field][0]} (${fields[field][1]}) · ${key}`;
  const label = `λ = ${lambdaText(model.rows[selected].lambda)} · reference λ = ${lambdaText(model.rows[pin].lambda)}`;
  const copy = curve.cloneNode(true);
  copy.setAttribute("y",40);
  copy.setAttribute("height",h);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h+80}">
    <rect width="100%" height="100%" fill="white"/>
    <g font-family="Arial" fill="#152e2c"><text x="12" y="25">${title}</text>
    <text x="12" y="${h+65}" font-size="13">${label}</text></g>${copy.outerHTML}</svg>`;
  save(key + "-" + field + ".svg",svg,"image/svg+xml");
};
function restore() {
  const state = new URLSearchParams(location.hash.slice(1));
  loadCase(state.get("case"),state);
}
restore();
window.onhashchange = restore;
new ResizeObserver(plot).observe(byId("chart"));
