from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

from readme_doctor.core.llm import LLMClient
from readme_doctor.core.sandbox import truncate_output
from readme_doctor.core.types import DiagnosisReport, DiagnosisStatus, Sandbox, StepRecord

_README_CANDIDATES = ("README.md", "readme.md", "Readme.md", "README.rst", "README.txt")
_VALID_STATUSES: set[str] = {"PASS", "PARTIAL", "FAIL", "NEEDS_SECRET"}

SYSTEM_PROMPT = """You are readme-doctor, an AI newcomer simulator testing whether a first-time developer can follow a repository's README from scratch.

Rules:
1. Follow the installation, setup, and quickstart/usage steps described in README.md in order.
2. Do NOT silently work around broken or undocumented steps just to make it pass. If a command fails because a prerequisite is missing or a command is outdated, diagnose it honestly.
3. For long-running servers (e.g. `npm run dev`, `uvicorn`, `python -m http.server`), ALWAYS use `start_background_and_check` instead of `run_command` so execution does not hang.
4. If the README requires a real external API key/secret placeholder (e.g. `YOUR_API_KEY`, `sk-...`), verify everything up to that point, then call `finish_diagnosis` with status `NEEDS_SECRET`.
5. Keep steps minimal and focused on verifying Time-to-First-Value (TTFV). Once you have verified the README works or confirmed the root failure, immediately call `finish_diagnosis`.
6. When recommending README fixes, provide `updated_readme` with minimal, surgical edits to the original README (or omit if no changes are needed)."""

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Execute a shell command inside the sandbox workspace and return exit code + stdout/stderr.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run in workspace root."},
                    "reason": {"type": "string", "description": "Short explanation of which README step this tests."},
                },
                "required": ["command", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "start_background_and_check",
            "description": "Start a long-running server/daemon command in the background, wait a few seconds, optionally check a TCP port, capture logs, and stop it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Server/daemon command to launch."},
                    "port": {"type": "integer", "description": "Optional localhost TCP port to probe."},
                    "wait_sec": {"type": "integer", "description": "Seconds to wait before checking (default 5)."},
                    "reason": {"type": "string", "description": "Short explanation of which README step this tests."},
                },
                "required": ["command", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file inside the repository workspace (e.g. package.json, pyproject.toml, .env.example).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path from workspace root."},
                    "reason": {"type": "string", "description": "Why you need to inspect this file."},
                },
                "required": ["path", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish_diagnosis",
            "description": "Complete the README diagnosis and emit the structured health report.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "enum": ["PASS", "PARTIAL", "FAIL", "NEEDS_SECRET"],
                    },
                    "summary": {"type": "string", "description": "1-2 sentence plain-English verdict."},
                    "root_cause": {
                        "type": "string",
                        "description": "Exact failing step or documentation gap (null/empty if PASS).",
                    },
                    "missing_prereqs": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Undocumented tools, runtimes, or env vars required.",
                    },
                    "suggestions": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Concrete improvements for the README.",
                    },
                    "updated_readme": {
                        "type": "string",
                        "description": "Optional full corrected README.md content when documentation fixes are needed.",
                    },
                },
                "required": ["status", "summary"],
            },
        },
    },
]


def _load_readme(sandbox: Sandbox) -> tuple[str | None, str]:
    for name in _README_CANDIDATES:
        try:
            return name, sandbox.read_file(name)
        except FileNotFoundError:
            continue
    return None, ""


def _parse_tool_args(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def diagnose_repository(
    target: str,
    sandbox: Sandbox,
    llm: LLMClient,
    max_steps: int = 15,
    command_timeout_sec: int = 120,
) -> DiagnosisReport:
    """Run the newcomer-simulator agent loop against an already-started sandbox."""
    t_start = time.monotonic()
    created_at = datetime.now(timezone.utc).isoformat()
    readme_name, readme_text = _load_readme(sandbox)
    if not readme_name:
        return DiagnosisReport(
            target=target,
            sandbox_mode=sandbox.mode,
            image=sandbox.image,
            model=llm.model,
            status="FAIL",
            ttfv_sec=round(time.monotonic() - t_start, 2),
            summary="No README file found in repository root.",
            root_cause="Missing README.md in workspace root.",
            suggestions=["Add a README.md with installation and quickstart instructions."],
            original_readme="",
            steps=[],
            created_at=created_at,
        )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Target repository: {target}\n"
                f"Sandbox mode: {sandbox.mode}"
                + (f" (image: {sandbox.image})" if sandbox.image else "")
                + f"\n\nHere is `{readme_name}`:\n\n```markdown\n{truncate_output(readme_text, 12000)}\n```\n\n"
                "Begin testing the quickstart/installation instructions now."
            ),
        },
    ]
    steps: list[StepRecord] = []

    for step_idx in range(1, max_steps + 1):
        assistant_msg = llm.chat(messages, TOOLS)
        messages.append(assistant_msg)
        tool_calls = assistant_msg.get("tool_calls") or []

        if not tool_calls:
            # Prompt the model once to finalize with the structured tool if it replied in plain text.
            messages.append(
                {
                    "role": "user",
                    "content": "Please call one of the provided tools, or call `finish_diagnosis` to conclude.",
                }
            )
            continue

        for call in tool_calls:
            fn = call.get("function") or {}
            name = fn.get("name", "")
            args = _parse_tool_args(fn.get("arguments"))
            call_id = call.get("id", f"call_{step_idx}")

            if name == "finish_diagnosis":
                raw_status = str(args.get("status", "PARTIAL")).upper()
                status: DiagnosisStatus = raw_status if raw_status in _VALID_STATUSES else "PARTIAL"  # type: ignore[assignment]
                summary = str(args.get("summary") or "Diagnosis completed.")
                root_cause = args.get("root_cause") or None

                # Deterministic guardrail: LLM cannot claim PASS if no command succeeded.
                exec_steps = [s for s in steps if s.action in ("run_command", "start_background_and_check")]
                if status == "PASS":
                    if not exec_steps:
                        status = "PARTIAL"
                        root_cause = root_cause or "Guardrail: LLM claimed PASS without executing any command."
                    elif exec_steps[-1].exit_code != 0:
                        status = "PARTIAL"
                        root_cause = (
                            root_cause
                            or f"Guardrail: LLM claimed PASS, but the last executed command exited with {exec_steps[-1].exit_code}."
                        )

                return DiagnosisReport(
                    target=target,
                    sandbox_mode=sandbox.mode,
                    image=sandbox.image,
                    model=llm.model,
                    status=status,
                    ttfv_sec=round(time.monotonic() - t_start, 2),
                    summary=summary,
                    root_cause=root_cause,
                    missing_prereqs=[str(x) for x in (args.get("missing_prereqs") or [])],
                    suggestions=[str(x) for x in (args.get("suggestions") or [])],
                    updated_readme=args.get("updated_readme") or None,
                    original_readme=readme_text,
                    steps=steps,
                    created_at=created_at,
                )

            if name == "run_command":
                cmd = str(args.get("command", "")).strip()
                reason = str(args.get("reason", ""))
                res = sandbox.run_command(cmd, timeout_sec=command_timeout_sec)
                combined = f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}".strip()
                snippet = truncate_output(combined, 4000)
                steps.append(
                    StepRecord(
                        index=len(steps) + 1,
                        action="run_command",
                        command=cmd,
                        exit_code=res.exit_code,
                        duration_sec=res.duration_sec,
                        output_snippet=snippet,
                        note=reason + (" [TIMED OUT]" if res.timed_out else ""),
                    )
                )
                tool_content = json.dumps(
                    {
                        "exit_code": res.exit_code,
                        "timed_out": res.timed_out,
                        "duration_sec": res.duration_sec,
                        "output": snippet,
                    }
                )
            elif name == "start_background_and_check":
                cmd = str(args.get("command", "")).strip()
                reason = str(args.get("reason", ""))
                try:
                    raw_port = args.get("port")
                    port_val = int(raw_port) if raw_port is not None and raw_port != "" else None
                    wait_sec = max(1, min(30, int(args.get("wait_sec") or 5)))
                except (TypeError, ValueError) as exc:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call_id,
                            "content": json.dumps({"error": f"Invalid numeric argument: {exc}"}),
                        }
                    )
                    continue
                res = sandbox.start_background_and_check(cmd, port=port_val, wait_sec=wait_sec)
                snippet = truncate_output(res.stdout or res.stderr, 4000)
                steps.append(
                    StepRecord(
                        index=len(steps) + 1,
                        action="start_background_and_check",
                        command=cmd,
                        exit_code=res.exit_code,
                        duration_sec=res.duration_sec,
                        output_snippet=snippet,
                        note=f"{reason} (port_open={res.port_open})" if port_val is not None else reason,
                    )
                )
                tool_content = json.dumps(
                    {
                        "alive_after_wait": res.exit_code == 0,
                        "port_open": res.port_open,
                        "duration_sec": res.duration_sec,
                        "logs": snippet,
                    }
                )
            elif name == "read_file":
                rel_path = str(args.get("path", ""))
                reason = str(args.get("reason", ""))
                t0 = time.monotonic()
                try:
                    content = truncate_output(sandbox.read_file(rel_path), 4000)
                    exit_code = 0
                except Exception as exc:
                    content = f"Error reading {rel_path}: {exc}"
                    exit_code = 1
                steps.append(
                    StepRecord(
                        index=len(steps) + 1,
                        action="read_file",
                        command=rel_path,
                        exit_code=exit_code,
                        duration_sec=round(time.monotonic() - t0, 2),
                        output_snippet=content,
                        note=reason,
                    )
                )
                tool_content = content
            else:
                tool_content = json.dumps({"error": f"Unknown tool: {name}"})

            messages.append({"role": "tool", "tool_call_id": call_id, "content": tool_content})

    return DiagnosisReport(
        target=target,
        sandbox_mode=sandbox.mode,
        image=sandbox.image,
        model=llm.model,
        status="PARTIAL",
        ttfv_sec=round(time.monotonic() - t_start, 2),
        summary=f"Reached max steps ({max_steps}) before diagnosis completed.",
        root_cause="Agent step budget exhausted.",
        suggestions=["Re-run with a higher --max-steps value or inspect the recorded step logs."],
        original_readme=readme_text,
        steps=steps,
        created_at=created_at,
    )
