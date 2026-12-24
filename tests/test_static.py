from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from readme_doctor.core.report import render_html_report
from readme_doctor.core.static_analyzer import analyze_readme_static


class StaticAnalyzerTests(unittest.TestCase):
    def _make_repo(self, readme_content: str | None) -> Path:
        root = Path(tempfile.mkdtemp(prefix="rd-static-test-"))
        if readme_content is not None:
            (root / "README.md").write_text(readme_content, encoding="utf-8")
        return root

    def test_clean_readme_passes_and_extracts_steps(self) -> None:
        repo = self._make_repo(
            "# Clean Tool\n\nRequires Python 3.12+.\n\n## Quickstart\n\n```bash\npip install -e .\npython -m app\n```\n"
        )
        try:
            report = analyze_readme_static("owner/clean", repo)
            self.assertEqual(report.status, "PASS")
            self.assertEqual(report.sandbox_mode, "static")
            self.assertEqual(len(report.steps), 2)
            html = render_html_report(report)
            self.assertIn("copyCmd(this)", html)
            self.assertIn("updateProgress()", html)
        finally:
            shutil.rmtree(repo, ignore_errors=True)

    def test_detects_missing_prereq_and_hardcoded_path(self) -> None:
        repo = self._make_repo(
            "# Leaky Repo\n\n```bash\npnpm install\ncd /Users/alice/myproject\n```\n"
        )
        try:
            report = analyze_readme_static("owner/leaky", repo)
            self.assertIn("pnpm", report.missing_prereqs)
            self.assertIn("Hardcoded local user path", report.root_cause or "")
            self.assertIn(report.status, ("PARTIAL", "FAIL"))
        finally:
            shutil.rmtree(repo, ignore_errors=True)

    def test_detects_mixed_package_managers(self) -> None:
        repo = self._make_repo(
            "# Mixed JS\nRequires Node and pnpm and npm.\n```bash\nnpm install\npnpm dev\n```\n"
        )
        try:
            report = analyze_readme_static("owner/mixed", repo)
            self.assertIn("Mixed JS package managers", report.root_cause or "")
            self.assertEqual(report.status, "PARTIAL")
        finally:
            shutil.rmtree(repo, ignore_errors=True)

    def test_diff_block_with_nested_fence_does_not_corrupt_parsing(self) -> None:
        repo = self._make_repo(
            "# Demo\nRequires Python.\n```diff\n+ ```bash\n+ echo hi\n```\n\nProse line.\n\n```bash\npython -m app\n```\n"
        )
        try:
            report = analyze_readme_static("owner/diff", repo)
            self.assertEqual([s.command for s in report.steps], ["python -m app"])
        finally:
            shutil.rmtree(repo, ignore_errors=True)

    def test_detects_prompt_prefix_and_missing_git_clone(self) -> None:
        repo = self._make_repo(
            "# Prompt Trap\nRequires Python.\n```bash\n$ cd my-app\n$ python app.py\n```\n"
        )
        try:
            report = analyze_readme_static("owner/prompt", repo)
            self.assertIn("'$ ' prefix", report.root_cause or "")
            self.assertIn("git clone", report.root_cause or "")
            self.assertEqual(report.status, "PARTIAL")
        finally:
            shutil.rmtree(repo, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
