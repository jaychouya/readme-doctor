from __future__ import annotations

import argparse
import unittest
from unittest.mock import patch

from readme_doctor.cli import _confirm_local_ai_execution, build_parser
from readme_doctor.core.report import build_badge_markdown, render_terminal_summary
from readme_doctor.core.types import DiagnosisReport


class CliSafetyTests(unittest.TestCase):
    def test_local_ai_refuses_non_interactive_without_yes(self) -> None:
        args = build_parser().parse_args([".", "--mode", "ai", "--sandbox", "local"])
        with patch("sys.stdin.isatty", return_value=False):
            with self.assertRaises(RuntimeError) as ctx:
                _confirm_local_ai_execution(args)
        self.assertIn("--yes", str(ctx.exception))

    def test_local_ai_allows_with_yes_flag(self) -> None:
        args = build_parser().parse_args([".", "--mode", "ai", "--sandbox", "local", "--yes"])
        with patch("sys.stdin.isatty", return_value=False):
            _confirm_local_ai_execution(args)

    def test_static_pass_displays_honest_lint_ok_label(self) -> None:
        rep = DiagnosisReport(
            target=".",
            sandbox_mode="static",
            image=None,
            model="static-analyzer",
            status="PASS",
            ttfv_sec=0.0,
            summary="Score 100/100.",
        )
        self.assertIn("LINT OK (static)", render_terminal_summary(rep))
        self.assertIn("LINT%20OK", build_badge_markdown(rep))


if __name__ == "__main__":
    unittest.main()
