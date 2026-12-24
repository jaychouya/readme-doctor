from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from pathlib import Path

from readme_doctor.core.types import DiagnosisReport, DiagnosisStatus, StepRecord

_README_CANDIDATES = ("README.md", "readme.md", "Readme.md", "README.rst", "README.txt")
_SHELL_LANGS = {"", "sh", "bash", "zsh", "shell", "console", "powershell", "ps1", "cmd", "bat"}
_FENCE_OPEN_RE = re.compile(r"^(`{3,})([A-Za-z0-9_+-]*)\s*$")
_FENCE_CLOSE_RE = re.compile(r"^(`{3,})\s*$")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$")

# Tool binary -> human-readable prereq name & keywords that count as documenting it.
_TOOL_PREREQS: dict[str, tuple[str, tuple[str, ...]]] = {
    "docker": ("Docker", ("docker",)),
    "pnpm": ("pnpm", ("pnpm", "corepack")),
    "yarn": ("Yarn", ("yarn", "corepack")),
    "uv": ("uv", ("uv",)),
    "poetry": ("Poetry", ("poetry",)),
    "cargo": ("Rust / Cargo", ("rust", "cargo")),
    "go": ("Go", ("golang", "go 1.", "go >=")),
    "npm": ("Node.js / npm", ("node", "npm")),
    "npx": ("Node.js / npx", ("node", "npm", "npx")),
    "python": ("Python", ("python",)),
    "python3": ("Python 3", ("python",)),
    "pip": ("Python / pip", ("python", "pip")),
    "make": ("Make", ("make",)),
}

_SERVER_HINTS = ("npm run dev", "pnpm dev", "yarn dev", "uvicorn", "flask run", "http.server", "docker compose up", "next dev", "vite")
_SECRET_RE = re.compile(r"(YOUR_[A-Z0-9_]+|your[-_](?:api[-_])?key|<your[^>]+>|sk-[a-zA-Z0-9*._-]{3,})", re.IGNORECASE)
_HARDCODED_PATH_RE = re.compile(r"(?:/Users/[A-Za-z0-9_.-]+/|/home/[A-Za-z0-9_.-]+/|[A-Z]:\\Users\\[A-Za-z0-9_.-]+\\)")


def _find_readme(source_dir: Path) -> tuple[str | None, str]:
    for name in _README_CANDIDATES:
        candidate = source_dir / name
        if candidate.is_file():
            return name, candidate.read_text(encoding="utf-8", errors="replace")
    return None, ""


def _extract_shell_commands(readme_text: str) -> tuple[list[tuple[str, str]], list[str], int]:
    """Return ([(section_heading, command_line), ...], prose_lines, prompt_prefix_count)."""
    commands: list[tuple[str, str]] = []
    prose: list[str] = []
    prompt_prefix_count = 0
    current_heading = "Top"
    in_fence = False
    fence_len = 0
    fence_lang = ""
    fence_lines: list[str] = []

    def _flush_fence() -> None:
        nonlocal prompt_prefix_count
        if fence_lang not in _SHELL_LANGS or not fence_lines:
            return
        has_prompts = any(re.match(r"^\$\s+", ln) for ln in fence_lines)
        for ln in fence_lines:
            if not ln or ln.startswith("#"):
                continue
            if has_prompts:
                if not re.match(r"^\$\s+", ln):
                    # Lines without '$ ' inside a prompt block are terminal output, not commands.
                    continue
                prompt_prefix_count += 1
                cleaned = re.sub(r"^\$\s+", "", ln)
            else:
                if ln.startswith(("=", "-", "|", "*", "╭", "│", "╰", "INFO:", "WARNING:", "usage:")):
                    continue
                cleaned = ln
            commands.append((current_heading, cleaned))

    for raw_line in readme_text.splitlines():
        stripped = raw_line.strip()
        if not in_fence:
            open_match = _FENCE_OPEN_RE.match(stripped)
            if open_match:
                in_fence = True
                fence_len = len(open_match.group(1))
                fence_lang = open_match.group(2).lower()
                fence_lines = []
                continue
            h_match = _HEADING_RE.match(stripped)
            if h_match:
                current_heading = h_match.group(1).strip()
            prose.append(raw_line)
            continue

        close_match = _FENCE_CLOSE_RE.match(stripped)
        if close_match and len(close_match.group(1)) >= fence_len:
            _flush_fence()
            in_fence = False
            fence_len = 0
            fence_lang = ""
            fence_lines = []
            continue

        fence_lines.append(stripped)

    return commands, prose, prompt_prefix_count


def analyze_readme_static(target: str, source_dir: Path) -> DiagnosisReport:
    """Zero-Docker, zero-LLM deterministic README health & visualization analyzer."""
    readme_name, readme_text = _find_readme(source_dir)
    if not readme_name:
        return DiagnosisReport(
            target=target,
            sandbox_mode="static",
            image=None,
            model="static-analyzer",
            status="FAIL",
            ttfv_sec=0.0,
            summary="Score 0/100: No README file found in repository root.",
            root_cause="Missing README.md in repository root.",
            suggestions=["Add a README.md with prerequisites and copy-pasteable quickstart commands."],
            original_readme="",
            steps=[],
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    return analyze_readme_text_static(target=target, readme_text=readme_text)


def analyze_readme_text_static(target: str, readme_text: str) -> DiagnosisReport:
    """Analyze raw README markdown text directly (no disk/zipball required)."""
    t0 = time.monotonic()
    created_at = datetime.now(timezone.utc).isoformat()

    commands, prose_lines, prompt_prefix_count = _extract_shell_commands(readme_text)
    prose_lower = "\n".join(prose_lines).lower()

    score = 100
    missing_prereqs: list[str] = []
    suggestions: list[str] = []
    issues: list[str] = []
    steps: list[StepRecord] = []

    used_tools: set[str] = set()
    used_js_pms: set[str] = set()
    needs_secret = False
    has_hardcoded_path = False

    for idx, (heading, cmd) in enumerate(commands, 1):
        notes: list[str] = [f"Section: {heading}"]
        first_token = cmd.split()[0].lstrip("$") if cmd.split() else ""
        if first_token in _TOOL_PREREQS:
            used_tools.add(first_token)
        if first_token in ("npm", "pnpm", "yarn"):
            used_js_pms.add(first_token)

        cmd_exit: int | None = 0
        if _SECRET_RE.search(cmd):
            needs_secret = True
            notes.append("Contains API key / secret placeholder")
        if any(h in cmd.lower() for h in _SERVER_HINTS):
            notes.append("Long-running server command")
        if _HARDCODED_PATH_RE.search(cmd):
            has_hardcoded_path = True
            cmd_exit = 1
            notes.append("Warning: hardcoded local user path")

        steps.append(
            StepRecord(
                index=idx,
                action="static_step",
                command=cmd,
                exit_code=cmd_exit,
                duration_sec=0.0,
                output_snippet="",
                note=" · ".join(notes),
            )
        )

    if not commands:
        score -= 45
        issues.append("No executable shell commands found in README.")
        suggestions.append("Add a fenced ```bash quickstart block with copy-pasteable install & run steps.")

    for tool in sorted(used_tools):
        label, keywords = _TOOL_PREREQS[tool]
        if not any(kw in prose_lower for kw in keywords):
            missing_prereqs.append(label)

    if missing_prereqs:
        score -= min(30, 10 * len(missing_prereqs))
        issues.append("Undocumented prerequisites: " + ", ".join(missing_prereqs))
        suggestions.append(
            f"Add a 'Requirements' section explicitly listing: {', '.join(missing_prereqs)}."
        )

    if len(used_js_pms) > 1:
        score -= 10
        pm_list = ", ".join(sorted(used_js_pms))
        issues.append(f"Mixed JS package managers ({pm_list}) in commands.")
        suggestions.append(f"Standardize on a single package manager instead of mixing {pm_list}.")

    if has_hardcoded_path:
        score -= 20
        issues.append("Hardcoded local user path detected in commands.")
        suggestions.append("Replace hardcoded absolute user paths with relative paths or environment variables.")

    if prompt_prefix_count >= 2:
        score -= 10
        issues.append(f"Shell prompt '$ ' prefix found on {prompt_prefix_count} command lines (breaks GitHub copy-paste).")
        suggestions.append("Remove leading '$ ' prompts from fenced shell blocks so GitHub's Copy button produces runnable commands.")

    has_cd_cmd = any(re.match(r"^cd\s+\S+", cmd) for _, cmd in commands)
    has_clone_cmd = any("git clone" in cmd or "gh repo clone" in cmd for _, cmd in commands)
    if has_cd_cmd and not has_clone_cmd:
        score -= 5
        issues.append("Uses `cd <dir>` without showing a `git clone` command first.")
        suggestions.append("Add a `git clone <repo-url>` step before `cd` so newcomers know where to get the source.")

    if needs_secret and ".env" not in prose_lower and "api key" not in prose_lower and "token" not in prose_lower:
        score -= 10
        suggestions.append("Document where newcomers can obtain the required API key / secret.")

    score = max(0, score)
    if not commands or score < 55:
        status: DiagnosisStatus = "FAIL"
    elif needs_secret and score >= 80:
        status = "NEEDS_SECRET"
    elif issues:
        status = "PARTIAL"
    else:
        status = "PASS"

    summary = (
        f"Score {score}/100 ({len(commands)} steps extracted). "
        + (issues[0] if issues else "README structure, prerequisites, and quickstart commands look clean.")
    )

    return DiagnosisReport(
        target=target,
        sandbox_mode="static",
        image=None,
        model="static-analyzer",
        status=status,
        ttfv_sec=round(time.monotonic() - t0, 2),
        summary=summary,
        root_cause="; ".join(issues) if issues else None,
        missing_prereqs=missing_prereqs,
        suggestions=suggestions,
        original_readme=readme_text,
        steps=steps,
        created_at=created_at,
    )
