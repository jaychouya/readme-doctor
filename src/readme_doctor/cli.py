from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import sys
from pathlib import Path
from typing import Sequence

from readme_doctor.core.doctor import diagnose_repository
from readme_doctor.core.fetcher import fetch_github_readme_raw, prepare_target_source
from readme_doctor.core.llm import OpenAICompatClient
from readme_doctor.core.report import (
    build_readme_patch,
    render_github_summary,
    render_leaderboard_markdown,
    render_terminal_summary,
    write_report_bundle,
)
from readme_doctor.core.sandbox import create_sandbox
from readme_doctor.core.static_analyzer import analyze_readme_static, analyze_readme_text_static
from readme_doctor.core.types import DiagnosisReport


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="readme-doctor",
        description="Turn any repository's README into an interactive health report (static, local, or Docker+AI).",
    )
    parser.add_argument(
        "target",
        nargs="?",
        help="GitHub repo (owner/repo or https://github.com/owner/repo) or local directory path.",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "static", "ai"),
        default="auto",
        help="Analysis mode: auto (AI if OPENAI_API_KEY is set, else zero-config static), static, or ai.",
    )
    parser.add_argument(
        "--batch",
        default=None,
        help="Path to a text file with one repo/path per line; generates leaderboard.md + per-repo reports.",
    )
    parser.add_argument(
        "--sandbox",
        choices=("auto", "docker", "local"),
        default="auto",
        help="Sandbox backend: auto (Docker if available else local temp dir), docker, or local.",
    )
    parser.add_argument(
        "--image",
        default="ubuntu:24.04",
        help="Docker base image when using Docker sandbox (default: ubuntu:24.04).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="LLM model name (overrides README_DOCTOR_MODEL; default: gpt-4o-mini).",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="OpenAI-compatible API base URL (overrides OPENAI_BASE_URL).",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=15,
        help="Maximum agent tool steps (default: 15).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
        help="Per-command timeout in seconds (default: 120).",
    )
    parser.add_argument(
        "--out",
        default="readme-doctor-output",
        help="Directory to write HTML/JSON reports and fix patch (default: ./readme-doctor-output).",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Skip interactive safety confirmation when running AI commands in --sandbox local mode.",
    )
    return parser


def _slugify(target: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", target.strip()).strip("_")[:60] or "repo"


def _resolve_mode(requested: str) -> str:
    if requested in ("static", "ai"):
        return requested
    return "ai" if os.environ.get("OPENAI_API_KEY") else "static"


def _confirm_local_ai_execution(args: argparse.Namespace) -> None:
    """Require explicit confirmation before executing untrusted README commands on host OS."""
    if args.yes:
        return
    if not sys.stdin.isatty():
        raise RuntimeError(
            "Refusing to run AI commands directly on host OS (--sandbox local) in non-interactive mode. "
            "Use '--sandbox docker' for isolation or pass '--yes' to acknowledge the risk."
        )
    print(
        "\n[WARNING] Running AI execution in '--sandbox local' executes README commands on your host OS "
        "(outside Docker). Only proceed for trusted repositories.",
        file=sys.stderr,
    )
    answer = input("Continue? [y/N]: ").strip().lower()
    if answer not in ("y", "yes"):
        raise RuntimeError("Aborted by user.")


def _run_single(
    target: str,
    args: argparse.Namespace,
    mode: str,
    llm: OpenAICompatClient | None,
    out_dir: Path,
) -> tuple[DiagnosisReport, dict[str, Path]]:
    temp_root: Path | None = None
    sandbox = create_sandbox(mode=args.sandbox, image=args.image) if mode == "ai" else None
    try:
        if mode == "static" and not Path(target).expanduser().exists():
            raw_md = fetch_github_readme_raw(target)
            if raw_md is not None:
                report = analyze_readme_text_static(target=target, readme_text=raw_md)
                written = write_report_bundle(report, out_dir)
                return report, written

        source_dir, temp_root = prepare_target_source(target)
        if mode == "static":
            report = analyze_readme_static(target=target, source_dir=source_dir)
        else:
            assert sandbox is not None and llm is not None
            if sandbox.mode == "local":
                _confirm_local_ai_execution(args)
            with sandbox:
                sandbox.start(str(source_dir))
                report = diagnose_repository(
                    target=target,
                    sandbox=sandbox,
                    llm=llm,
                    max_steps=args.max_steps,
                    command_timeout_sec=args.timeout,
                )
        written = write_report_bundle(report, out_dir)
        patch_text = build_readme_patch(report.original_readme, report.updated_readme)
        md_summary = render_github_summary(report, patch=patch_text)
        summary_md_path = out_dir / "summary.md"
        summary_md_path.write_text(md_summary, encoding="utf-8")
        written["summary_md"] = summary_md_path
        gh_summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if gh_summary:
            with Path(gh_summary).open("a", encoding="utf-8") as fh:
                fh.write(md_summary + "\n")
        return report, written
    finally:
        if sandbox is not None:
            sandbox.cleanup()
        if temp_root:
            shutil.rmtree(temp_root, ignore_errors=True)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.target and not args.batch:
        print("readme-doctor error: provide a target repository or --batch <file>.", file=sys.stderr)
        return 2

    def _handle_signal(_signum: int, _frame: object) -> None:
        sys.exit(130)

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    try:
        mode = _resolve_mode(args.mode)
        llm = OpenAICompatClient(base_url=args.base_url, model=args.model) if mode == "ai" else None
        out_root = Path(args.out)

        if args.batch:
            raw_lines = Path(args.batch).read_text(encoding="utf-8").splitlines()
            targets = [ln.strip() for ln in raw_lines if ln.strip() and not ln.strip().startswith("#")]
            if not targets:
                raise ValueError(f"Batch file contains no targets: {args.batch}")
            reports: list[DiagnosisReport] = []
            for idx, tgt in enumerate(targets, 1):
                print(f"[{idx}/{len(targets)}] Diagnosing {tgt} ({mode})...")
                try:
                    rep, _ = _run_single(tgt, args, mode, llm, out_root / _slugify(tgt))
                    reports.append(rep)
                    print(f"  -> {rep.status} ({rep.ttfv_sec:.1f}s): {rep.summary}")
                except Exception as exc:
                    print(f"  -> ERROR: {exc}", file=sys.stderr)

            out_root.mkdir(parents=True, exist_ok=True)
            lb_md = out_root / "leaderboard.md"
            lb_md.write_text(render_leaderboard_markdown(reports), encoding="utf-8")
            lb_json = out_root / "leaderboard.json"
            lb_json.write_text(
                json.dumps([r.to_dict() for r in reports], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            print(f"\nLeaderboard Markdown : {lb_md}")
            print(f"Leaderboard JSON     : {lb_json}")
            return 0

        report, written = _run_single(args.target, args, mode, llm, out_root)
        print(render_terminal_summary(report, patch_path=written.get("patch")))
        print(f"\nHTML Report : {written['html']}")
        print(f"JSON Report : {written['json']}")
        if mode == "static" and args.mode == "auto":
            print("\nTip: Ran in zero-config static mode. Set OPENAI_API_KEY (and optionally Docker) for live AI sandbox execution.")

        if report.status in ("PASS", "NEEDS_SECRET"):
            return 0
        if report.status == "PARTIAL":
            return 2
        return 1
    except Exception as exc:
        print(f"readme-doctor error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
