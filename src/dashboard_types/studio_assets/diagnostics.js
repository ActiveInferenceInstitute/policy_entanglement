// The calibration table compares observed frequencies with the exact
// fitted pair marginals. A path has a different base at each decision.
function pairTable(model, fit, rows) {
  const index = Number($("pair").value);
  const [a, b] = model.factors[index].scope;
  const fitted = fit.pairs[index];
  const empirical = fitted.map((row) => row.map(() => 0));
  for (const row of rows.slice(0, fit.horizon)) empirical[row[a]][row[b]]++;
  const table = element("table"),
    head = table.createTHead().insertRow();
  for (const title of ["Policy IDs", "Count", "Observed", "Fitted", "Observed / fitted", "Difference"])
    head.append(element("th", title));
  head.children[4].className = "bars";
  const body = table.createTBody();
  let tv = 0;
  fitted.forEach((row, i) =>
    row.forEach((p, j) => {
      const count = empirical[i][j],
        q = count / fit.horizon;
      tv += Math.abs(q - p) / 2;
      const tr = body.insertRow(),
        bars = element("td", "", "bars");
      for (const [value, color] of [
        [q, "#345b90"],
        [p, "#056d64"],
      ]) {
        const bar = element("div");
        bar.style.width = value * 100 + "%";
        bar.style.background = color;
        bars.append(bar);
      }
      tr.append(
        element("td", i + " / " + j),
        element("td", count),
        element("td", pct(q)),
        element("td", pct(p)),
        bars,
        element("td", Math.abs(q - p) < 1e-10 ? "≈ 0 pp" : signed((q - p) * 100) + " pp"),
      );
    }),
  );
  const scroll = element("div", "", "tableScroll");
  scroll.append(table);
  put("detailTitle", "Observed and fitted choices");
  const description = element("p", "Pairwise total variation " + fmt(tv, 4) + ". ");
  description.append(
    element(
      "span",
      "Blue bars show observed frequencies, green bars show the fitted probabilities. ",
      "barHint",
    ),
    "Differences are in percentage points.",
  );
  $("detail").replaceChildren(description, scroll);
}
function actionPath(study, trace, fit, start) {
  const n = fit.horizon,
    steps = study.evidence.slice(0, n);
  put("detailTitle", "Predictive gain by decision");
  const svg = svgNode(document.createDocumentFragment(), "svg", {
    id: "pathPlot",
    role: "img",
    "aria-label": "Cumulative predictive log gain in nats, measured against zero coupling",
  });
  const control = element("label", "Decision "),
    out = element("output");
  const slider = element("input"),
    box = element("div");
  box.id = "decision";
  slider.type = "range";
  slider.id = "step";
  slider.min = 1;
  slider.max = n;
  slider.step = 1;
  slider.value = Math.min(n, start);
  control.append(out, slider);
  $("detail").replaceChildren(
    element(
      "p",
      "Each prediction uses the current base probabilities and mixture weights learned from earlier actions. Select a point to compare the latent states, observations and decisions.",
    ),
    svg,
    control,
    box,
  );
  const series = [[0, 0], ...steps.map((s, i) => [i + 1, s.cumulative_mixture_log_gain])];
  const values = series.map((s) => s[1]);
  const lo = Math.min(-1, Math.floor(Math.min(...values))),
    hi = Math.max(1, Math.ceil(Math.max(...values)));
  const ticks = [...new Set([0, Math.floor(n / 4), Math.floor(n / 2), Math.floor((3 * n) / 4), n])];
  const { x, y, L, R, T, B, line, draw, pick } = axes(svg, lo, hi, n, ticks);
  line(L, y(0), R, y(0), "#61737a", { "stroke-dasharray": "3 3" });
  draw(series);
  const hair = line(0, T, 0, B, "#b04321");
  const dot = svgNode(svg, "circle", { r: 5, stroke: "white", fill: "#b04321" });
  function inspect() {
    const t = Number(slider.value),
      evidence = steps[t - 1],
      step = trace.rollout.steps[t - 1];
    out.textContent = t + " / " + n;
    hair.setAttribute("x1", x(t));
    hair.setAttribute("x2", x(t));
    dot.setAttribute("cx", x(t));
    dot.setAttribute("cy", y(series[t][1]));
    box.replaceChildren();
    const add = (key, value) => {
      const cell = element("span", key + " ");
      cell.append(element("b", value));
      box.append(cell);
    };
    add("Latent", step.latent_states.join(" / "));
    add("Observed", step.observations.join(" / "));
    add("Belief P(state 1)", step.filtered_state_distributions.map((p) => pct(p[1])).join(" / "));
    add("Action", evidence.actions.join(" / "));
    add("Gain", signed(evidence.mixture_log_gain));
    add("Cumulative", signed(evidence.cumulative_mixture_log_gain) + " nats");
  }
  pick((fraction) => {
    slider.value = Math.max(1, Math.round(fraction * n));
    inspect();
  });
  slider.oninput = inspect;
  inspect();
}
