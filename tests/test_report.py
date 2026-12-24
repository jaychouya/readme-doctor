from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from readme_doctor.core.report import (
    build_badge_markdown,
    build_readme_patch,
    render_github_summary,
    render_leaderboard_markdown,
    render_terminal_summary,
    write_report_bundle,
)
from readme_doctor.core.types import DiagnosisReport, StepRecord


class ReportTests(unittest.TestCase):
    def _sample_report(self) -> DiagnosisReport:
        return DiagnosisReport(
            target="owner/demo",
            sandbox_mode="local",
            image=None,
            model="gpt-4o-mini",
            status="FAIL",
            ttfv_sec=12.4,
            summary="Fails on step 1 because foo CLI is missing.",
            root_cause="Command `foo init` returned exit 127.",
            missing_prereqs=["foo >= 2.0"],
            suggestions=["Document installing foo before running `foo init`."],
            original_readme="# Demo\n\nRun `foo init`.\n",
            updated_readme="# Demo\n\nInstall `foo` first, then run `foo init`.\n",
            steps=[
                StepRecord(
                    index=1,
                    action="run_command",
                    command="foo init <script>alert(1)</script>",
                    exit_code=127,
                    duration_sec=0.2,
                    output_snippet="foo: command not found",
                    note="Step 1",
                )
            ],
            created_at="2026-12-24T00:00:00+00:00",
        )

    def test_badge_markdown(self) -> None:
        report = self._sample_report()
        badge = build_badge_markdown(report)
        self.assertIn("img.shields.io/badge/README%20Doctor-FAIL", badge)
        self.assertIn("-red)", badge)

    def test_patch_generation(self) -> None:
        report = self._sample_report()
        patch = build_readme_patch(report.original_readme, report.updated_readme)
        self.assertIsNotNone(patch)
        assert patch is not None
        self.assertIn("--- a/README.md", patch)
        self.assertIn("+++ b/README.md", patch)
        self.assertIn("+Install `foo` first", patch)
        self.assertIsNone(build_readme_patch(report.original_readme, report.original_readme))

    def test_write_report_bundle_and_xss_escape(self) -> None:
        report = self._sample_report()
        out_dir = Path(tempfile.mkdtemp(prefix="rd-report-test-"))
        try:
            written = write_report_bundle(report, out_dir)
            self.assertTrue(written["json"].is_file())
            self.assertTrue(written["html"].is_file())
            self.assertTrue(written["patch"].is_file())

            data = json.loads(written["json"].read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "FAIL")

            html_text = written["html"].read_text(encoding="utf-8")
            self.assertNotIn("<script>alert(1)</script>", html_text)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_text)

            summary = render_terminal_summary(report, patch_path=written["patch"])
            self.assertIn("Status: FAIL", summary)
            self.assertIn("readme-fix.patch", summary)
        finally:
            shutil.rmtree(out_dir, ignore_errors=True)

    def test_leaderboard_markdown(self) -> None:
        r1 = self._sample_report()
        md = render_leaderboard_markdown([r1])
        self.assertIn("# README Health Leaderboard", md)
        self.assertIn("`owner/demo`", md)
        self.assertIn("**FAIL**", md)

    def test_github_summary_markdown(self) -> None:
        r1 = self._sample_report()
        patch = build_readme_patch(r1.original_readme, r1.updated_readme)
        md = render_github_summary(r1, patch=patch)
        self.assertIn("README Doctor: `FAIL`", md)
        self.assertIn("readme-fix.patch", md)
        self.assertIn("```diff", md)


if __name__ == "__main__":
    unittest.main()
