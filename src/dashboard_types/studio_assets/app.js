const dataText = $("data").textContent;
const { cases, grid } = JSON.parse(dataText);
const keys = Object.keys(cases),
  max = grid.max_lambda;
let key, study, model, rows, look, probe, scoreMode;
const last = () => study.checkpoints.length - 1;
const fit = () => study.checkpoints[look];
const nearest = () => Math.round((fit().fitted_lambda / max) * (grid.profile_points - 1));
function route() {
  const hash = [key, look, probe, scoreMode ? "score" : "profile", $("pair").value || 0].join("/");
  if (location.hash !== "#" + hash) history.replaceState(null, "", "#" + hash);
}
function setProbe(index) {
  probe = index;
  $("trial").value = probe;
  $("trial").setAttribute("aria-valuetext", "λ " + fmt(fit().profile[probe].lam, 6));
  plotLikelihood(fit(), grid, study.true_lambda, probe, scoreMode, setProbe);
  route();
}
function detail() {
  if (study.kind === "trajectory")
    actionPath(study, model, fit(), Number($("step")?.value || fit().horizon));
  else pairTable(model, fit(), rows);
}
function update(next, trial = null) {
  look = next;
  const f = fit(),
    [low, high] = f.confidence_interval,
    flat = f.status === "flat";
  const truth = study.true_lambda,
    inside = study.truth_accepted[look];
  $("look").value = look;
  $("look").setAttribute("aria-valuetext", f.horizon + " observations");
  $("back").disabled = !look;
  $("next").disabled = look === last();
  put("count", f.horizon + " / " + study.checkpoints[last()].horizon);
  put("estimate", flat ? "Any λ" : fmt(f.fitted_lambda));
  put(
    "status",
    {
      interior: "Interior maximum",
      lower: "Lower boundary",
      upper: "Upper boundary",
      flat: "No identifying variation",
    }[f.status],
  );
  put("level", (grid.alpha < 0.0001 ? "α = " + grid.alpha : pct(1 - grid.alpha)) + " confidence set");
  put("bounds", boundsLabel(f));
  put("span", "Width " + fmt(high - low) + " · within [0, " + fmt(max) + "]");
  put("info", fmt(f.information));
  put("gain", signed(f.mixture_log_gain));
  put(
    "insight",
    flat
      ? "All values in the bracket have the same likelihood. The observations cannot identify a unique coupling."
      : (truth !== null
          ? "The generating λ = " +
            fmt(truth) +
            (truth > max
              ? " is outside the search bracket."
              : inside
                ? " lies inside this set."
                : " is outside this set.") +
            " "
          : "") +
          (acceptedPoint(f, 0)
            ? "The set still includes λ = 0 for this model."
            : "The set excludes λ = 0 for this model.") +
          (f.status === "upper" ? " The peak reaches the upper search limit." : ""),
  );
  document.querySelectorAll(".truth").forEach((e) => (e.hidden = truth === null || truth > max));
  $("nearest").disabled = flat;
  $("profile").setAttribute("aria-pressed", !scoreMode);
  $("score").setAttribute("aria-pressed", scoreMode);
  forest(study, grid, look, update);
  setProbe(trial ?? nearest());
  detail();
}
function init(hash) {
  const [id, n, p, mode, pair] = hash.split("/");
  key = keys.includes(id) ? id : keys[0];
  study = cases[key];
  const path = study.kind === "trajectory";
  model = JSON.parse(study.input_json);
  rows = path
    ? []
    : study.csv
        .trim()
        .split("\n")
        .slice(1)
        .map((s) => s.split(",").map(Number));
  scoreMode = mode === "score";
  $("look").max = last();
  $("look").disabled = last() === 0;
  $("trial").max = grid.profile_points - 1;
  $("pair").parentElement.hidden = path;
  $("pair").replaceChildren();
  if (!path)
    model.factors.forEach(({ scope: [a, b] }, i) =>
      $("pair").add(new Option("S" + (a + 1) + " × S" + (b + 1), i)),
    );
  const valid = (value, end) => /^\d+$/.test(value) && Number(value) <= end;
  if (!path && valid(pair, model.factors.length - 1)) $("pair").value = pair;
  for (const button of $("cases").children)
    button.setAttribute("aria-pressed", button.dataset.case === key);
  const trust = path && study.replay.mode === "regenerated_agent"
    ? "Strict replay · " + study.replay.verified_agent
    : "Ordinary replay · supplied base probabilities";
  put("kind", path ? "Conditional choices · " + trust : "Independent draws · fixed policy model");
  put(
    "source",
    (study.seed === null
      ? "Imported CSV"
      : "Seed " + study.seed_text + " · Generating λ = " + fmt(study.true_lambda)) +
      " · " +
      grid.profile_points +
      " fixed alternatives",
  );
  put(
    "assumptions",
    path
      ? "Each observed action is scored given its recorded history. The base policies can change after every decision. Transitions and emissions are fixed across candidate values of λ."
      : "Each row is one complete policy tuple from the same model. Rows must be independent. The coupling λ scales the effective statistic J − γKc. Priors, costs and γ are fixed.",
  );
  put(
    "limitations",
    path
      ? (study.agent_verified
          ? "The policy agent was independently replayed."
          : "The fit takes recorded base policy probabilities as given. Dynamics and random draws were replayed.") +
          " Latent states appear here for diagnosis only."
      : "Information is the negative second derivative of log likelihood. A boundary maximum may reflect the bracket. Pairwise differences are descriptive checks on these same data.",
  );
  put(
    "interval",
    "Keep λ when its log likelihood reaches the log of the mean likelihood of the " +
      grid.profile_points +
      " alternatives plus log(" +
      grid.alpha +
      "). Endpoints are solved numerically within [0, " +
      max +
      "]. The probe selects a stored point. It never changes the mixture.",
  );
  put(
    "replay",
    "Export the " +
      (path ? "trajectory" : "model and observations") +
      " and reuse the same grid. SHA-256 for the compact " +
      (path ? "trace" : "model and normalized CSV") +
      " follows.",
  );
  put("digest", study.sha256 + (study.csv_sha256 ? "\n\n" + study.csv_sha256 : ""));
  $("rows").hidden = path;
  $("detail").replaceChildren();
  update(valid(n, last()) ? Number(n) : last(), valid(p, grid.profile_points - 1) ? Number(p) : null);
}
for (const id of keys) {
  const button = element("button", cases[id].title);
  button.dataset.case = id;
  button.onclick = () => init(id);
  $("cases").append(button);
}
$("look").oninput = (e) => update(Number(e.target.value));
$("back").onclick = () => update(look - 1);
$("next").onclick = () => update(look + 1);
$("pair").onchange = () => {
  detail();
  route();
};
$("trial").oninput = (e) => setProbe(Number(e.target.value));
$("nearest").onclick = () => setProbe(nearest());
$("score").onclick = () => {
  scoreMode = true;
  update(look, probe);
};
$("profile").onclick = () => {
  scoreMode = false;
  update(look, probe);
};
$("reset").onclick = () => init("");
$("print").onclick = () => window.print();
$("export").onclick = () => $("save").showModal();
$("close").onclick = () => $("save").close();
function download(name, content) {
  const link = element("a");
  link.download = key + "-" + name;
  link.href = URL.createObjectURL(
    new Blob([content], { type: name.endsWith("csv") ? "text/csv" : "application/json" }),
  );
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  $("save").close();
}
const csv = (rows) => rows.map((row) => row.join(",")).join("\n") + "\n";
$("csv").onclick = () =>
  download(
    "profile-" + fit().horizon + ".csv",
    csv([
      [
        "n",
        "lambda",
        "log_likelihood",
        "score",
        "information",
        "relative",
        "relative_log_threshold",
        "accepted",
      ],
      ...fit().profile.map((p, index) => [
        fit().horizon,
        p.lam,
        p.log_likelihood,
        p.score,
        p.information,
        p.relative,
        fit().relative_log_threshold,
        acceptedPoint(fit(), index),
      ]),
    ]),
  );
$("history").onclick = () =>
  download(
    "checkpoints.csv",
    csv([
      [
        "n",
        "status",
        "lambda_representative",
        "lower",
        "upper",
        "alpha",
        "score",
        "information",
        "log_likelihood",
        "log_mixture",
        "log_null",
        "zero_accepted",
        "max_lambda_accepted",
      ],
      ...study.checkpoints.map((f) => [
        f.horizon,
        f.status,
        f.fitted_lambda,
        ...f.confidence_interval,
        grid.alpha,
        f.score,
        f.information,
        f.fitted_log_likelihood,
        f.log_mixture,
        f.null_log_likelihood,
        ...f.endpoint_accepted,
      ]),
    ]),
  );
$("input").onclick = () =>
  download(study.kind === "trajectory" ? "trace.json" : "model.json", study.input_json);
$("rows").onclick = () => download("observations.csv", study.csv);
$("all").onclick = () => download("study.json", dataText);
window.onhashchange = () => init(location.hash.slice(1));
init(location.hash.slice(1));
let width;
new ResizeObserver(() => {
  const w = $("chart").clientWidth;
  if (width !== w) {
    width = w;
    setProbe(probe);
    if (study.kind === "trajectory") detail();
  }
}).observe($("chart"));
