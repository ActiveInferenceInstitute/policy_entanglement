"""Standalone fallbacks when template ``infrastructure.reporting`` is unavailable."""

from __future__ import annotations

import html as _html
import math
import subprocess
import urllib.error
import urllib.request
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PLOTLY_CDN = "https://cdn.plot.ly/plotly-2.35.2.min.js"

# Generous but finite bounds for the best-effort Plotly vendoring fetch
# (RedTeam C7, 2026-08-01).  If the pinned JS cannot be fetched the renderer
# falls back to the CDN <script src> tag with a documented note.
_PLOTLY_FETCH_TIMEOUT_SECONDS = 30.0
_PLOTLY_FETCH_RETRIES = 2
_PLOTLY_MAX_BYTES = 16 * 1024 * 1024  # upstream min.js is ~1–3 MB; cap defensively

_DASHBOARD_CSS = """
:root{
  --bg:#0f172a; --panel:#111827; --fg:#e5e7eb; --muted:#94a3b8;
  --accent:#38bdf8; --pass:#22c55e; --fail:#ef4444; --border:#1f2937;
}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--fg);
  font-family:ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
body{padding:24px;max-width:1480px;margin:0 auto}
h1{margin:0 0 4px 0;font-size:24px}
h2{margin:24px 0 8px 0;font-size:16px;color:var(--muted);
  text-transform:uppercase;letter-spacing:.08em}
.subtitle{color:var(--muted);margin:0 0 16px 0}
.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));
  gap:16px}
.panel{background:var(--panel);border:1px solid var(--border);
  border-radius:8px;padding:12px}
.panel h3{margin:0 0 8px 0;font-size:14px;color:var(--fg)}
.panel .desc{color:var(--muted);font-size:12px;margin:0 0 8px 0}
.controls{background:var(--panel);border:1px solid var(--border);
  border-radius:8px;padding:12px;margin-bottom:16px;
  display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));
  gap:12px}
.ctrl label{display:block;font-size:12px;color:var(--muted);
  margin-bottom:4px;text-transform:uppercase;letter-spacing:.05em}
.ctrl input[type=range]{width:100%}
.ctrl .value{color:var(--accent);font-variant-numeric:tabular-nums}
.invariants{margin-top:24px}
.invariants table{width:100%;border-collapse:collapse;font-size:13px;
  background:var(--panel);border:1px solid var(--border);border-radius:8px;
  overflow:hidden}
.invariants th,.invariants td{padding:8px 10px;text-align:left;
  border-bottom:1px solid var(--border)}
.invariants th{background:#0b1220;color:var(--muted);font-weight:600}
.pass{color:var(--pass);font-weight:700}
.fail{color:var(--fail);font-weight:700}
.tabs{display:flex;gap:4px;margin:16px 0 8px 0}
.tabs button{background:var(--panel);color:var(--muted);border:1px solid var(--border);
  padding:6px 12px;border-radius:6px;cursor:pointer;font-size:13px}
.tabs button.active{background:var(--accent);color:#0b1220;
  border-color:var(--accent)}
.tab-content{display:none}
.tab-content.active{display:block}
pre{background:#0b1220;border:1px solid var(--border);
  border-radius:6px;padding:12px;overflow:auto;max-height:520px;font-size:12px}
.meta{color:var(--muted);font-size:12px;margin-top:24px;padding-top:12px;
  border-top:1px solid var(--border)}
.summary-bar{display:flex;gap:12px;align-items:center;margin-top:8px}
.summary-bar .pill{background:var(--panel);border:1px solid var(--border);
  border-radius:999px;padding:4px 10px;font-size:12px;color:var(--muted)}
.summary-bar .pill.ok{color:var(--pass);border-color:#14532d}
.summary-bar .pill.bad{color:var(--fail);border-color:#7f1d1d}
"""

_DASHBOARD_JS_TEMPLATE = """
const BUNDLE = __BUNDLE__;
const CONTROL_VALUES = {};
BUNDLE.controls.forEach(c => CONTROL_VALUES[c.control_id] = c.default);

function fmtNum(v){
  if (typeof v !== 'number' || !isFinite(v)) return String(v);
  return Math.abs(v) >= 1e4 || (Math.abs(v) < 1e-3 && v !== 0)
    ? v.toExponential(4) : v.toFixed(6);
}

function renderControls(){
  const root = document.getElementById('controls-root');
  root.innerHTML = '';
  BUNDLE.controls.forEach(c => {
    const wrap = document.createElement('div');
    wrap.className = 'ctrl';
    const label = document.createElement('label');
    label.htmlFor = 'ctrl-' + c.control_id;
    label.textContent = c.label + (c.description ? ' (' + c.description + ')' : '');
    wrap.appendChild(label);
    if (c.kind === 'slider' || c.kind === 'number'){
      const row = document.createElement('div');
      row.style.display='flex'; row.style.gap='10px'; row.style.alignItems='center';
      const inp = document.createElement('input');
      inp.type = c.kind === 'slider' ? 'range' : 'number';
      inp.id = 'ctrl-' + c.control_id;
      inp.min = c.min; inp.max = c.max; inp.step = c.step;
      inp.value = c.default;
      const val = document.createElement('span');
      val.className = 'value';
      val.id = 'ctrl-' + c.control_id + '-value';
      val.textContent = fmtNum(c.default);
      inp.addEventListener('input', () => {
        const v = parseFloat(inp.value);
        CONTROL_VALUES[c.control_id] = v;
        val.textContent = fmtNum(v);
        updatePanels(c.control_id);
      });
      row.appendChild(inp);
      row.appendChild(val);
      wrap.appendChild(row);
    } else if (c.kind === 'dropdown'){
      const sel = document.createElement('select');
      sel.id = 'ctrl-' + c.control_id;
      c.options.forEach((opt, i) => {
        const o = document.createElement('option');
        o.value = String(opt);
        o.textContent = c.option_labels && c.option_labels[i] ? c.option_labels[i] : String(opt);
        if (opt === c.default) o.selected = true;
        sel.appendChild(o);
      });
      sel.addEventListener('change', () => {
        const raw = sel.value;
        const num = Number(raw);
        CONTROL_VALUES[c.control_id] = (raw !== '' && !Number.isNaN(num)) ? num : raw;
        updatePanels(c.control_id);
      });
      wrap.appendChild(sel);
    } else if (c.kind === 'toggle'){
      const inp = document.createElement('input');
      inp.type = 'checkbox';
      inp.id = 'ctrl-' + c.control_id;
      inp.checked = !!c.default;
      inp.addEventListener('change', () => {
        CONTROL_VALUES[c.control_id] = inp.checked;
        updatePanels(c.control_id);
      });
      wrap.appendChild(inp);
    }
    root.appendChild(wrap);
  });
}

function renderPanels(){
  const root = document.getElementById('panels-root');
  root.innerHTML = '';
  BUNDLE.panels.forEach(p => {
    const div = document.createElement('div');
    div.className = 'panel';
    div.innerHTML = '<h3>' + p.title + '</h3>' +
      (p.description ? '<div class="desc">' + p.description + '</div>' : '') +
      '<div id="plot-' + p.panel_id + '" style="height:340px"></div>';
    root.appendChild(div);
    const layout = Object.assign({
      paper_bgcolor:'#111827', plot_bgcolor:'#0b1220',
      font:{color:'#e5e7eb'},
      margin:{l:48,r:24,t:32,b:48},
    }, p.layout || {});
    Plotly.newPlot('plot-' + p.panel_id, p.traces, layout,
                   {displaylogo:false, responsive:true});
  });
}

function updatePanels(changedControlId){
  BUNDLE.panels.forEach(p => {
    if (changedControlId !== null && p.driven_by && p.driven_by.length &&
        !p.driven_by.includes(changedControlId)) return;
    if (!p.update_fn) return;
    try{
      const fn = new Function('payload','controls','Plotly','panelId', p.update_fn);
      fn(BUNDLE.payload, CONTROL_VALUES, Plotly, 'plot-' + p.panel_id);
    } catch(e){
      console.error('panel ' + p.panel_id + ' update_fn error:', e);
    }
  });
}

function renderInvariants(){
  const root = document.getElementById('invariants-root');
  if (!BUNDLE.invariants || !BUNDLE.invariants.length){
    root.innerHTML = '<p style="color:#94a3b8">(no invariants)</p>';
    return;
  }
  const total = BUNDLE.invariants.length;
  const passed = BUNDLE.invariants.filter(i => i.passed).length;
  const failed = total - passed;
  let html = '<div class="summary-bar">' +
    '<span class="pill ok">PASS: ' + passed + '</span>' +
    '<span class="pill ' + (failed?'bad':'') + '">FAIL: ' + failed + '</span>' +
    '<span class="pill">total: ' + total + '</span>' +
    '</div>';
  html += '<table><thead><tr><th>status</th><th>name</th><th>kind</th><th>tolerance</th><th>witness</th></tr></thead><tbody>';
  BUNDLE.invariants.forEach(i => {
    html += '<tr>' +
      '<td class="' + (i.passed?'pass':'fail') + '">' + (i.passed?'PASS':'FAIL') + '</td>' +
      '<td>' + i.name + '</td>' +
      '<td>' + i.kind + '</td>' +
      '<td>' + i.tolerance + '</td>' +
      '<td>' + i.witness + '</td>' +
      '</tr>';
  });
  html += '</tbody></table>';
  root.innerHTML = html;
}

function renderRawTab(){
  document.getElementById('payload-pre').textContent =
    JSON.stringify(BUNDLE.payload, null, 2);
  document.getElementById('hp-pre').textContent =
    JSON.stringify(BUNDLE.hyperparameters, null, 2);
  document.getElementById('meta-pre').textContent =
    JSON.stringify({git_rev:BUNDLE.git_rev, git_dirty:BUNDLE.git_dirty,
                    generated_utc:BUNDLE.generated_utc, project:BUNDLE.project,
                    meta:BUNDLE.meta, notes:BUNDLE.notes}, null, 2);
}

function setupTabs(){
  document.querySelectorAll('.tabs button').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.tabs button').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById('tab-' + btn.dataset.tab).classList.add('active');
    });
  });
}

document.addEventListener('DOMContentLoaded', () => {
  renderControls();
  renderPanels();
  renderInvariants();
  renderRawTab();
  setupTabs();
  updatePanels(null);
});
"""


def _git_rev(repo_root: Path | None = None) -> str:
    cwd = str(repo_root) if repo_root else None
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        return out.decode().strip()
    except Exception:
        return "unknown"


def _git_dirty(repo_root: Path | None = None) -> bool:
    cwd = str(repo_root) if repo_root else None
    try:
        out = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        return bool(out.strip())
    except Exception:
        return False


def _utc_now() -> str:
    return datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _to_jsonable(obj: Any) -> Any:
    """Recursively convert arrays, paths, and dataclasses to JSON-safe values."""
    if obj is None or isinstance(obj, (bool, int, float, str)):
        if isinstance(obj, float) and not math.isfinite(obj):
            return None
        return obj
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, dict):
        return {str(k): _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_to_jsonable(v) for v in obj]
    cls = obj.__class__
    if cls.__module__.startswith("numpy"):
        if hasattr(obj, "tolist"):
            return _to_jsonable(obj.tolist())
        if hasattr(obj, "item"):
            return _to_jsonable(obj.item())
    if hasattr(obj, "__dataclass_fields__"):
        return _to_jsonable(asdict(obj))
    return repr(obj)


_PLOTLY_CACHE: bytes | None = None
_PLOTLY_CACHE_SET = False


def _plotly_fetch() -> bytes | None:
    """Best-effort download of the pinned Plotly JS (with retry + timeout),
    cached once per process.

    Returns the raw JS bytes, or ``None`` if every attempt fails / is
    malformed (so the caller falls back to the CDN tag).  Never raises.
    """
    global _PLOTLY_CACHE, _PLOTLY_CACHE_SET
    if _PLOTLY_CACHE_SET:
        return _PLOTLY_CACHE
    import time as _time

    payload: bytes | None = None
    for attempt in range(_PLOTLY_FETCH_RETRIES):
        try:
            with urllib.request.urlopen(  # noqa: S310 - pinned https CDN
                PLOTLY_CDN, timeout=_PLOTLY_FETCH_TIMEOUT_SECONDS
            ) as resp:
                data = resp.read(_PLOTLY_MAX_BYTES + 1)
            payload = None if len(data) > _PLOTLY_MAX_BYTES or data[:1] == b"<" else data
            if payload is not None:
                break
        except (OSError, ValueError, urllib.error.URLError):
            if attempt + 1 >= _PLOTLY_FETCH_RETRIES:
                payload = None
            else:
                _time.sleep(1.0)
                continue
        break
    _PLOTLY_CACHE = payload
    _PLOTLY_CACHE_SET = True
    return payload


def vendored_plotly_js() -> bytes | None:
    """Return the pinned Plotly payload for an offline-capable dashboard.

    Opt-in: fetching happens only when ``REPORTING_VENDOR_PLOTLY`` is set (a
    truthy value), so default builds and tests stay deterministic and
    network-free.  When disabled (or the fetch fails) this returns ``None``
    and the page renders the documented CDN fallback instead.  Exposed so the
    dashboard writer can fetch once and pass the result into
    ``render_interactive_dashboard_html``.
    """
    import os as _os

    if not _os.environ.get("REPORTING_VENDOR_PLOTLY"):
        return None
    return _plotly_fetch()


def _plotly_script_tag(payload: bytes | None) -> str:
    """Build a Plotly <script> tag from an already-fetched payload.

    A non-None payload is inlined for a self-contained, offline-capable
    dashboard; ``None`` (fetch failed / not attempted) falls back to a CDN
    ``<script src>`` tag with a documented note.  This is **pure** — the
    renderer never performs network I/O, so tests stay deterministic and the
    build-time fetch is the single caller's responsibility (RedTeam C7,
    2026-08-01).
    """
    if payload is None:
        return (
            f"<!-- NOTE: plotly JS not vendored; this dashboard needs network "
            f"access to {PLOTLY_CDN} -->\n"
            f'<script src="{PLOTLY_CDN}"></script>'
        )
    try:
        js_text = payload.decode("utf-8")
    except UnicodeDecodeError:
        return f'<script src="{PLOTLY_CDN}"></script>'
    return f"<script>{js_text}</script>"


def render_interactive_dashboard_html(
    *,
    title: str,
    subtitle: str,
    project_name: str,
    repo_root: Path | None,
    panel_count: int,
    control_count: int,
    invariant_count: int,
    bundle_json: str,
    plotly_js: bytes | None = None,
    _snapshot: tuple[str, str, bool] | None = None,
) -> str:
    """Render the self-contained interactive dashboard HTML page (standalone).

    ``plotly_js`` may carry a pre-fetched vendored Plotly payload; when None
    the page inlines nothing and falls back to the CDN tag (with a note).
    The renderer itself never performs network I/O — the caller fetches.
    """
    title_esc = _html.escape(title)
    subtitle_esc = _html.escape(subtitle)
    project = _html.escape(project_name) or "(unknown)"
    gen, revision, changed = _snapshot or (_utc_now(), _git_rev(repo_root), _git_dirty(repo_root))
    rev = _html.escape(revision)
    dirty = " (dirty)" if changed else ""
    js = _DASHBOARD_JS_TEMPLATE.replace("__BUNDLE__", bundle_json)
    plotly_tag = _plotly_script_tag(plotly_js)
    return f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1.0" />
<title>{title_esc}</title>
<style>{_DASHBOARD_CSS}</style>
{plotly_tag}
</head><body>
<h1>{title_esc}</h1>
{f'<p class="subtitle">{subtitle_esc}</p>' if subtitle else ""}

<div class="tabs">
  <button class="active" data-tab="dashboard">Dashboard</button>
  <button data-tab="invariants">Invariants</button>
  <button data-tab="raw">Raw payload</button>
</div>

<div id="tab-dashboard" class="tab-content active">
  <h2>Controls</h2>
  <div class="controls" id="controls-root"></div>
  <h2>Panels</h2>
  <div class="row" id="panels-root"></div>
</div>

<div id="tab-invariants" class="tab-content">
  <h2>Invariants</h2>
  <div class="invariants" id="invariants-root"></div>
</div>

<div id="tab-raw" class="tab-content">
  <h2>Hyperparameters</h2>
  <pre id="hp-pre"></pre>
  <h2>Provenance</h2>
  <pre id="meta-pre"></pre>
  <h2>Payload</h2>
  <pre id="payload-pre"></pre>
</div>

<div class="meta">
  project: <code>{project}</code> &middot;
  generated: <code>{gen}</code> &middot;
  git: <code>{rev}{dirty}</code> &middot;
  panels: {panel_count} &middot;
  controls: {control_count} &middot;
  invariants: {invariant_count}
</div>

<script>{js}</script>
</body></html>
"""
