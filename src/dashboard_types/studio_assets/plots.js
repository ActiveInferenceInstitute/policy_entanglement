// Plot exact stored evaluations. Line segments interpolate for display only.
const $ = (id) => document.getElementById(id);
const put = (id, value) => {
  $(id).textContent = value;
};
const fmt = (v, places = 3) => {
  if (v === 0) return "0";
  if (Math.abs(v) >= 1e5 || Math.abs(v) < 10 ** -places) return v.toExponential(2);
  return String(Number(v.toFixed(places)));
};
// A numerical enclosure can touch a rejected endpoint. Use the stored decision.
function acceptedPoint(fit, index) {
  if (index === 0) return fit.endpoint_accepted[0];
  if (index === fit.profile.length - 1) return fit.endpoint_accepted[1];
  return fit.profile[index].relative >= fit.relative_log_threshold;
}
function containsValue(fit, value) {
  const index = fit.profile.findIndex((point) => point.lam === value);
  if (index !== -1) return acceptedPoint(fit, index);
  const [low, high] = fit.confidence_interval;
  return low <= value && value <= high;
}
function boundsLabel(fit) {
  const [low, high] = fit.confidence_interval;
  const [left, right] = fit.endpoint_accepted;
  const lower = !left && low === 0 ? "> 0" : fmt(low);
  const upper = !right && fmt(high) === fmt(fit.profile.at(-1).lam)
    ? "< " + String(fit.profile.at(-1).lam)
    : fmt(high);
  return lower + " – " + upper;
}
const pct = (v) => fmt(100 * v, 2) + "%";
const signed = (v) => (v > 0 ? "+" : "") + fmt(v);
function element(name, text = "", style = "") {
  const e = document.createElement(name);
  e.textContent = text;
  e.className = style;
  return e;
}
function svgNode(parent, tag, attributes, label) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (label !== undefined) node.textContent = label;
  parent.append(node);
  return node;
}
function axes(svg, lo, hi, xmax, ticks) {
  svg.replaceChildren();
  const W = Math.max(svg.clientWidth, 230),
    H = svg.clientHeight;
  const L = W < 480 ? 48 : 60,
    R = W - 18,
    T = 15,
    B = H - 32;
  const x = (v) => L + (R - L) * (v / xmax);
  const y = (v) => B - (B - T) * ((v - lo) / (hi - lo));
  const line = (x1, y1, x2, y2, stroke, more = {}) =>
    svgNode(svg, "line", { x1, y1, x2, y2, stroke, ...more });
  const label = (x, y, text, anchor = "middle") =>
    svgNode(svg, "text", { x, y, "text-anchor": anchor }, text);
  const clip = svgNode(svg, "clipPath", { id: svg.id + "Box" });
  svgNode(clip, "rect", { x: L, y: T - 2, width: R - L, height: B - T + 4 });
  for (let k = 0; k <= 4; k++) {
    const v = lo + (hi - lo) * (k / 4);
    line(L, y(v), R, y(v), "#dce4df");
    label(L - 9, y(v) + 4, fmt(v, 2), "end");
  }
  for (const v of ticks) {
    line(x(v), T, x(v), B, "#e3e8e4");
    label(x(v), B + 20, fmt(v, 3));
  }
  function draw(data) {
    const d = data.map(([a, b], i) => (i ? "L" : "M") + x(a) + " " + y(b)).join(" ");
    svgNode(svg, "path", {
      d,
      fill: "none",
      stroke: "#056d64",
      "stroke-linejoin": "round",
      "clip-path": "url(#" + svg.id + "Box)",
      "stroke-width": 2.6,
    });
  }
  function pick(callback) {
    const set = (event) =>
      callback(Math.min(1, Math.max(0, (event.clientX - svg.getBoundingClientRect().left - L) / (R - L))));
    svg.onpointerdown = (event) => {
      svg.setPointerCapture(event.pointerId);
      set(event);
    };
    svg.onpointermove = (event) => {
      if (event.buttons === 1) set(event);
    };
  }
  return { x, y, L, R, T, B, line, label, draw, pick };
}
function plotLikelihood(fit, grid, truth, index, score, select) {
  const svg = $("chart"),
    max = grid.max_lambda,
    points = fit.profile;
  const cutoff = fit.relative_log_threshold;
  const [low, high] = fit.confidence_interval;
  const series = points.map((p) => [p.lam, score ? p.score : p.relative]);
  const flat = fit.status === "flat";
  const hat = fit.fitted_lambda;
  if (!flat && !points.some((p) => p.lam === hat)) {
    series.push([hat, score ? fit.score : 0]);
    series.sort((a, b) => a[0] - b[0]);
  }
  const extent = Math.max(1, ...series.map((row) => Math.abs(row[1])));
  const lo = score ? -extent : -Math.max(1, Math.ceil(-cutoff / 2) * 4);
  const hi = score ? extent : 0;
  const count = svg.clientWidth < 490 ? 4 : 8;
  const ticks = Array.from({ length: count + 1 }, (_, i) => max * (i / count));
  const { x, y, L, R, T, B, line, label, draw, pick } = axes(svg, lo, hi, max, ticks);
  svgNode(svg, "rect", {
    x: x(low),
    y: T,
    width: x(high) - x(low),
    height: B - T,
    fill: "#9cdec9",
    opacity: 0.4,
  });
  if (truth !== null && truth <= max)
    line(x(truth), T, x(truth), B, "#345b90", { "stroke-dasharray": "4 3", "stroke-width": 1.8 });
  const ref = y(score ? 0 : cutoff);
  line(L, ref, R, ref, "#61737a", { "stroke-dasharray": "4 4" });
  if (!score) label(R - 3, ref - 6, "cutoff " + fmt(cutoff, 2), "end");
  draw(series);
  if (!flat)
    svgNode(svg, "circle", {
      cx: x(hat),
      cy: y(score ? fit.score : 0),
      r: 5.5,
      fill: "#056d64",
      stroke: "white",
      "stroke-width": 1.5,
    });
  const p = points[index],
    v = score ? p.score : p.relative;
  line(x(p.lam), T, x(p.lam), B, "#b04321", { "stroke-width": 1.25 });
  if (v >= lo)
    svgNode(svg, "circle", {
      cx: x(p.lam),
      cy: y(v),
      r: 5,
      fill: "white",
      stroke: "#b04321",
      "stroke-width": 2.5,
    });
  else svgNode(svg, "path", { d: "M" + (x(p.lam) - 5) + " " + (B - 7) + "l5 8l5 -8z", fill: "#b04321" });

  pick((fraction) => select(Math.round((points.length - 1) * fraction)));
  put("measure", score ? "Likelihood score" : "Log likelihood");
  put(
    "meaning",
    score
      ? "Derivative at each λ. A change from positive to negative marks the peak."
      : "Nats relative to the best fit. Values below " + fmt(lo, 1) + " are clipped.",
  );
  put("lambda", fmt(p.lam, 5));
  const accepted = acceptedPoint(fit, index);
  put(
    "probeInfo",
    (accepted ? "Inside" : "Outside") +
      " the set · Δ log likelihood " +
      signed(p.relative) +
      " · Score " +
      signed(p.score) +
      " · Information " +
      fmt(p.information),
  );
  svg.setAttribute("aria-label", $("meaning").textContent + " " + $("probeInfo").textContent);
}
function forest(study, grid, active, select) {
  const node = $("forest"),
    max = grid.max_lambda,
    truth = study.true_lambda;
  const header = element("div", "", "frow"),
    axis = element("div", "", "axis");
  for (const v of [0, max / 2, max]) axis.append(element("span", fmt(v)));
  header.append(element("span", "n"), axis, element("span", "Fit λ"));
  node.replaceChildren(header);
  study.checkpoints.forEach((fit, i) => {
    const [low, high] = fit.confidence_interval,
      flat = fit.status === "flat";
    const row = element("button", "", "frow"),
      track = element("span", "", "track");
    const band = element("i");
    band.style.left = (low / max) * 100 + "%";
    band.style.width = ((high - low) / max) * 100 + "%";
    track.append(band);
    if (truth !== null && truth <= max) {
      const mark = element("em");
      mark.style.left = (truth / max) * 100 + "%";
      track.append(mark);
    }
    if (!flat) {
      const dot = element("b");
      dot.style.left = (fit.fitted_lambda / max) * 100 + "%";
      track.append(dot);
    }
    const status = flat ? "Flat" : fmt(fit.fitted_lambda);
    row.title =
      fit.horizon + " observations, fit " + status + ", set " + boundsLabel(fit);
    row.setAttribute("aria-label", row.title);
    row.setAttribute("aria-pressed", i === active);
    row.append(element("span", fit.horizon), track, element("span", status));
    row.onclick = () => {
      select(i);
      node.children[i + 1].focus({ preventScroll: true });
    };
    node.append(row);
  });
}
