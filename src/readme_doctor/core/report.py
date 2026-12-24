from __future__ import annotations

import difflib
import html
import json
import urllib.parse
from pathlib import Path

from readme_doctor.core.types import DiagnosisReport

_STATUS_COLOR = {
    "PASS": "brightgreen",
    "PARTIAL": "yellow",
    "NEEDS_SECRET": "blue",
    "FAIL": "red",
}


def _display_status(report: DiagnosisReport) -> str:
    if report.sandbox_mode == "static" and report.status == "PASS":
        return "LINT OK (static)"
    return report.status


def build_badge_markdown(report: DiagnosisReport) -> str:
    color = _STATUS_COLOR.get(report.status, "lightgrey")
    label = urllib.parse.quote("README Doctor")
    status_text = "LINT OK" if (report.sandbox_mode == "static" and report.status == "PASS") else report.status
    msg = urllib.parse.quote(f"{status_text} | {report.ttfv_sec:.0f}s")
    url = f"https://img.shields.io/badge/{label}-{msg}-{color}"
    return f"![README Doctor]({url})"


def build_readme_patch(original: str, updated: str | None) -> str | None:
    if not updated or updated.strip() == original.strip():
        return None
    diff_lines = list(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile="a/README.md",
            tofile="b/README.md",
        )
    )
    return "".join(diff_lines) if diff_lines else None


def render_terminal_summary(report: DiagnosisReport, patch_path: Path | None = None) -> str:
    if report.sandbox_mode == "static":
        mode_desc = "static (zero-config interactive lint)"
    elif report.image:
        mode_desc = f"{report.sandbox_mode} ({report.image})"
    else:
        mode_desc = f"{report.sandbox_mode} (fallback: not OS-isolated)"
    lines = [
        "=" * 60,
        f"README Doctor Report  |  Status: {_display_status(report)}  |  TTFV: {report.ttfv_sec:.1f}s",
        "=" * 60,
        f"Target  : {report.target}",
        f"Mode    : {mode_desc}",
        f"Engine  : {report.model}",
        f"Summary : {report.summary}",
    ]
    if report.root_cause:
        lines.append(f"Cause   : {report.root_cause}")
    if report.missing_prereqs:
        lines.append("Missing : " + ", ".join(report.missing_prereqs))
    if report.suggestions:
        lines.append("\nSuggestions:")
        for item in report.suggestions:
            lines.append(f"  - {item}")
    if report.steps:
        lines.append(f"\nExecuted Steps ({len(report.steps)}):")
        for s in report.steps:
            code = "-" if s.exit_code is None else str(s.exit_code)
            lines.append(f"  {s.index}. [{s.action}] exit={code} ({s.duration_sec:.1f}s) {s.command or ''}")
    lines.append("\nBadge Markdown:")
    lines.append(f"  {build_badge_markdown(report)}")
    if patch_path:
        lines.append(f"\nFix Patch: {patch_path}")
    return "\n".join(lines)


def render_html_report(report: DiagnosisReport, patch: str | None = None) -> str:
    esc = html.escape
    badge_colors = {
        "PASS": "#34d399",
        "PARTIAL": "#fbbf24",
        "NEEDS_SECRET": "#60a5fa",
        "FAIL": "#fb7185",
    }
    accent = badge_colors.get(report.status, "#a1a1aa")

    steps_html = []
    for s in report.steps:
        status_cls = "ok" if s.exit_code == 0 else "err"
        cmd_raw = s.command or ""
        steps_html.append(
            f"<div class='step {status_cls}' data-status='{status_cls}'>"
            f"<div class='step-head'>"
            f"<label class='step-check'><input type='checkbox' class='cb' onchange='updateProgress()'>"
            f"<strong>Step {s.index:02d} · {esc(s.action)}</strong></label>"
            f"<span>exit={esc(str(s.exit_code))} · {s.duration_sec:.1f}s</span></div>"
            f"<div class='cmd-row'><code class='cmd-text'><span class='prompt'>$</span>{esc(cmd_raw)}</code>"
            + (
                "<button type='button' class='copy-btn' onclick='copyCmd(this)'>Copy</button>"
                if cmd_raw
                else ""
            )
            + "</div>"
            + (f"<div class='note'>{esc(s.note)}</div>" if s.note else "")
            + (f"<pre>{esc(s.output_snippet)}</pre>" if s.output_snippet else "")
            + "</div>"
        )

    prereqs_html = (
        "<ul>" + "".join(f"<li>{esc(p)}</li>" for p in report.missing_prereqs) + "</ul>"
        if report.missing_prereqs
        else "<p style='color:#71717a'>None detected.</p>"
    )
    suggestions_html = (
        "<ul>" + "".join(f"<li>{esc(s)}</li>" for s in report.suggestions) + "</ul>"
        if report.suggestions
        else "<p style='color:#71717a'>None.</p>"
    )
    patch_html = (
        f"<h2>Suggested README Fix Patch</h2><pre class='patch'>{esc(patch)}</pre>"
        if patch
        else ""
    )
    sandbox_note = ""
    if report.sandbox_mode == "local":
        sandbox_note = "<div class='warn'>Ran in local temp-dir fallback mode (not a clean Docker container).</div>"
    elif report.sandbox_mode == "static":
        sandbox_note = "<div class='info'>Static analysis mode (zero Docker / zero API key). Set OPENAI_API_KEY + Docker for live execution verification.</div>"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>readme-doctor — {esc(report.target)}</title>
<style>
  :root {{ --bg:#09090b; --surface:#111113; --line:rgba(255,255,255,0.09); --text:#fafafa; --muted:#a1a1aa; --dim:#71717a; --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Inter, system-ui, -apple-system, sans-serif; background: radial-gradient(900px 380px at 50% -10%, rgba(255,255,255,0.06), transparent 65%), var(--bg); color: var(--text); margin: 0; padding: 40px 20px 72px; line-height: 1.55; -webkit-font-smoothing: antialiased; }}
  .wrap {{ max-width: 880px; margin: 0 auto; }}
  .card {{ background: var(--surface); border-radius: 14px; padding: 22px; margin-bottom: 18px; border: 1px solid var(--line); }}
  .badge {{ display: inline-flex; align-items: center; padding: 3px 11px; border-radius: 999px; font-weight: 600; font-family: var(--mono); color: {accent}; background: rgba(255,255,255,0.04); border: 1px solid {accent}; font-size: 12px; }}
  .meta {{ color: var(--dim); font-size: 12px; font-family: var(--mono); margin-top: 10px; }}
  .warn {{ background: rgba(251,191,36,0.08); border: 1px solid rgba(251,191,36,0.3); color: #fde68a; padding: 10px 14px; border-radius: 10px; margin-top: 12px; font-size: 13px; }}
  .info {{ background: rgba(96,165,250,0.08); border: 1px solid rgba(96,165,250,0.3); color: #bfdbfe; padding: 10px 14px; border-radius: 10px; margin-top: 12px; font-size: 13px; }}
  .toolbar {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 14px; flex-wrap: wrap; }}
  .filters button {{ background: var(--bg); color: var(--muted); border: 1px solid var(--line); border-radius: 7px; padding: 5px 10px; cursor: pointer; font-size: 12px; font-family: var(--mono); }}
  .filters button.active {{ background: var(--text); border-color: var(--text); color: var(--bg); font-weight: 600; }}
  .progress {{ font-size: 12px; color: var(--muted); font-family: var(--mono); }}
  .step {{ border: 1px solid var(--line); padding: 12px 14px; background: var(--bg); border-radius: 10px; margin-bottom: 10px; }}
  .step.err {{ border-left: 3px solid #fb7185; }}
  .step.hidden {{ display: none; }}
  .step-head {{ display: flex; justify-content: space-between; font-size: 12px; color: var(--dim); font-family: var(--mono); margin-bottom: 6px; align-items: center; }}
  .step-check {{ display: flex; align-items: center; gap: 8px; cursor: pointer; color: var(--muted); }}
  .step-check input {{ accent-color: #34d399; width: 15px; height: 15px; }}
  .cmd-row {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; margin: 4px 0; }}
  .cmd-text {{ color: var(--text); font-family: var(--mono); word-break: break-all; font-size: 13px; }}
  .prompt {{ color: var(--dim); user-select: none; margin-right: 6px; }}
  .copy-btn {{ background: var(--surface); color: var(--muted); border: 1px solid var(--line); border-radius: 7px; padding: 4px 10px; cursor: pointer; font-size: 12px; font-family: var(--mono); flex-shrink: 0; }}
  .copy-btn:hover {{ color: var(--text); border-color: rgba(255,255,255,0.2); }}
  .note {{ font-size: 12px; color: var(--dim); margin-top: 4px; }}
  pre {{ background: var(--bg); border: 1px solid var(--line); padding: 12px; border-radius: 8px; overflow-x: auto; font-size: 12px; font-family: var(--mono); color: var(--muted); white-space: pre-wrap; }}
  h1 {{ margin: 10px 0 6px 0; font-size: 24px; font-family: var(--mono); letter-spacing: -0.02em; }}
  h2 {{ margin: 0 0 12px 0; font-size: 15px; font-weight: 600; color: var(--text); }}
  p {{ color: var(--muted); font-size: 14px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <span class="badge">{esc(_display_status(report))} · {report.ttfv_sec:.1f}s</span>
    <h1>{esc(report.target)}</h1>
    <p>{esc(report.summary)}</p>
    {f"<p><strong style='color:#fafafa'>Root Cause:</strong> {esc(report.root_cause)}</p>" if report.root_cause else ""}
    <div class="meta">Mode: {esc(report.sandbox_mode)} {esc(f"({report.image})" if report.image else "")} · Engine: {esc(report.model)} · {esc(report.created_at)}</div>
    {sandbox_note}
  </div>
  <div class="card">
    <h2>Missing Prerequisites</h2>
    {prereqs_html}
    <h2>Suggestions</h2>
    {suggestions_html}
    <h2>Badge Markdown</h2>
    <pre>{esc(build_badge_markdown(report))}</pre>
  </div>
  {f"<div class='card'>{patch_html}</div>" if patch_html else ""}
  <div class="card">
    <div class="toolbar">
      <h2 style="margin:0">Interactive Steps ({len(report.steps)})</h2>
      <div class="filters">
        <button type="button" class="active" onclick="filterSteps('all', this)">All</button>
        <button type="button" onclick="filterSteps('err', this)">Warnings</button>
      </div>
      <div class="progress" id="prog">0 / {len(report.steps)} completed</div>
    </div>
    {"".join(steps_html) if steps_html else "<p>No steps found.</p>"}
  </div>
</div>
<script>
function copyCmd(btn) {{
  const el = btn.parentElement.querySelector('.cmd-text');
  const text = el.textContent.replace(/^\\$/, '');
  navigator.clipboard.writeText(text).then(() => {{
    const old = btn.textContent;
    btn.textContent = 'Copied';
    setTimeout(() => btn.textContent = old, 1200);
  }});
}}
function updateProgress() {{
  const boxes = document.querySelectorAll('.cb');
  const done = Array.from(boxes).filter(b => b.checked).length;
  document.getElementById('prog').textContent = done + ' / ' + boxes.length + ' completed';
}}
function filterSteps(kind, btn) {{
  document.querySelectorAll('.filters button').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  document.querySelectorAll('.step').forEach(el => {{
    el.classList.toggle('hidden', kind === 'err' && el.dataset.status !== 'err');
  }});
}}
</script>
</body>
</html>
"""


def write_report_bundle(report: DiagnosisReport, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    json_path = out_dir / "readme-doctor-report.json"
    json_path.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    written["json"] = json_path

    patch = build_readme_patch(report.original_readme, report.updated_readme)
    if patch:
        patch_path = out_dir / "readme-fix.patch"
        patch_path.write_text(patch, encoding="utf-8")
        written["patch"] = patch_path

    html_path = out_dir / "readme-doctor-report.html"
    html_path.write_text(render_html_report(report, patch=patch), encoding="utf-8")
    written["html"] = html_path

    return written


def render_github_summary(report: DiagnosisReport, patch: str | None = None) -> str:
    """Render concise GitHub-flavored Markdown for $GITHUB_STEP_SUMMARY and PR comments."""
    icon = {"PASS": "✅", "PARTIAL": "⚠️", "NEEDS_SECRET": "🔑", "FAIL": "❌"}.get(report.status, "ℹ️")
    lines = [
        f"### {icon} README Doctor: `{_display_status(report)}` ({report.ttfv_sec:.1f}s)",
        "",
        report.summary,
    ]
    if report.root_cause:
        lines.extend(["", f"**Root cause:** {report.root_cause}"])
    if report.missing_prereqs:
        lines.extend(["", "**Missing prerequisites:** " + ", ".join(f"`{p}`" for p in report.missing_prereqs)])
    if report.steps:
        lines.extend(["", "| # | Action | Exit | Time | Command |", "| :---: | :--- | :---: | :---: | :--- |"])
        for s in report.steps:
            cmd = (s.command or "").replace("|", "\\|").replace("\n", " ")[:90]
            lines.append(f"| {s.index} | `{s.action}` | `{s.exit_code}` | {s.duration_sec:.1f}s | `{cmd}` |")
    if patch:
        lines.extend(
            [
                "",
                "<details><summary>Suggested <code>readme-fix.patch</code></summary>",
                "",
                "```diff",
                patch.strip(),
                "```",
                "",
                "</details>",
            ]
        )
    return "\n".join(lines) + "\n"


def render_leaderboard_markdown(reports: list[DiagnosisReport]) -> str:
    """Render a publish-ready Markdown table from a batch of diagnosis reports."""
    total = len(reports)
    passed = sum(1 for r in reports if r.status == "PASS")
    failed = sum(1 for r in reports if r.status == "FAIL")
    pass_rate = (passed / total * 100) if total else 0.0

    lines = [
        "# README Health Leaderboard",
        "",
        f"Tested **{total}** repositories — **{passed} PASS ({pass_rate:.0f}%)**, **{failed} FAIL**.",
        "",
        "| Repository | Status | TTFV | Sandbox | Top Finding |",
        "| :--- | :---: | :---: | :---: | :--- |",
    ]
    for r in reports:
        finding = (r.root_cause or r.summary).replace("\n", " ").replace("|", "\\|")[:100]
        lines.append(f"| `{r.target}` | **{r.status}** | {r.ttfv_sec:.1f}s | {r.sandbox_mode} | {finding} |")
    return "\n".join(lines) + "\n"
