from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

from readme_doctor.core.doctor import diagnose_repository
from readme_doctor.core.fetcher import _safe_extract_zip, parse_github_target, prepare_target_source
from readme_doctor.core.sandbox import LocalTempSandbox, truncate_output
from readme_doctor.core.types import CommandResult


class FakeSandbox:
    mode = "docker"
    image = "ubuntu:24.04"

    def __init__(self, files: dict[str, str], cmd_results: list[CommandResult] | None = None) -> None:
        self.files = files
        self.cmd_results = list(cmd_results or [])
        self.ran_commands: list[str] = []

    def __enter__(self) -> FakeSandbox:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.cleanup()

    def start(self, source_dir: str) -> None:
        pass

    def run_command(self, command: str, timeout_sec: int = 120) -> CommandResult:
        self.ran_commands.append(command)
        if self.cmd_results:
            return self.cmd_results.pop(0)
        return CommandResult(command=command, exit_code=0, stdout="ok", stderr="", duration_sec=0.1)

    def start_background_and_check(
        self, command: str, port: int | None = None, wait_sec: int = 5
    ) -> CommandResult:
        self.ran_commands.append(f"bg:{command}")
        return CommandResult(
            command=command,
            exit_code=0,
            stdout="listening on 8000",
            stderr="",
            duration_sec=1.0,
            background=True,
            port_open=True,
        )

    def read_file(self, rel_path: str) -> str:
        if rel_path not in self.files:
            raise FileNotFoundError(rel_path)
        return self.files[rel_path]

    def cleanup(self) -> None:
        pass


class ScriptedLLM:
    model = "mock-model"

    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = list(responses)
        self.calls = 0

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        self.calls += 1
        return self.responses.pop(0)


class DoctorTests(unittest.TestCase):
    def test_missing_readme_fails_without_calling_llm(self) -> None:
        sb = FakeSandbox(files={})
        llm = ScriptedLLM([])
        report = diagnose_repository("owner/empty", sb, llm)
        self.assertEqual(report.status, "FAIL")
        self.assertEqual(llm.calls, 0)
        self.assertIn("Missing README", report.root_cause or "")

    def test_pass_flow_with_background_check(self) -> None:
        sb = FakeSandbox(
            files={"README.md": "# Demo\nRun `python app.py`."},
            cmd_results=[CommandResult("python --version", 0, "Python 3.12", "", 0.05)],
        )
        llm = ScriptedLLM(
            [
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {
                                "name": "run_command",
                                "arguments": json.dumps({"command": "python --version", "reason": "check python"}),
                            },
                        },
                        {
                            "id": "c2",
                            "type": "function",
                            "function": {
                                "name": "start_background_and_check",
                                "arguments": json.dumps(
                                    {"command": "python -m http.server 8000", "port": 8000, "wait_sec": 1, "reason": "start server"}
                                ),
                            },
                        },
                    ],
                },
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "c3",
                            "type": "function",
                            "function": {
                                "name": "finish_diagnosis",
                                "arguments": json.dumps(
                                    {"status": "PASS", "summary": "Quickstart succeeded cleanly."}
                                ),
                            },
                        }
                    ],
                },
            ]
        )
        report = diagnose_repository("owner/demo", sb, llm)
        self.assertEqual(report.status, "PASS")
        self.assertEqual(len(report.steps), 2)
        self.assertEqual(report.steps[1].action, "start_background_and_check")

    def test_guardrail_blocks_hallucinated_pass_on_failed_command(self) -> None:
        sb = FakeSandbox(
            files={"README.md": "# Broken\nRun `broken-cmd`."},
            cmd_results=[CommandResult("broken-cmd", 127, "", "not found", 0.05)],
        )
        llm = ScriptedLLM(
            [
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {
                                "name": "run_command",
                                "arguments": json.dumps({"command": "broken-cmd", "reason": "run quickstart"}),
                            },
                        }
                    ],
                },
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "c2",
                            "type": "function",
                            "function": {
                                "name": "finish_diagnosis",
                                "arguments": json.dumps({"status": "PASS", "summary": "Looks great!"}),
                            },
                        }
                    ],
                },
            ]
        )
        report = diagnose_repository("owner/broken", sb, llm)
        self.assertEqual(report.status, "PARTIAL")
        self.assertIn("Guardrail", report.root_cause or "")

    def test_malformed_llm_port_arg_does_not_crash_loop(self) -> None:
        sb = FakeSandbox(files={"README.md": "# Server\nRun `python -m http.server`."})
        llm = ScriptedLLM(
            [
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {
                                "name": "start_background_and_check",
                                "arguments": json.dumps(
                                    {"command": "python -m http.server", "port": "not-an-int", "reason": "bad port"}
                                ),
                            },
                        }
                    ],
                },
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "c2",
                            "type": "function",
                            "function": {
                                "name": "finish_diagnosis",
                                "arguments": json.dumps({"status": "FAIL", "summary": "Stopped cleanly."}),
                            },
                        }
                    ],
                },
            ]
        )
        report = diagnose_repository("owner/srv", sb, llm)
        self.assertEqual(report.status, "FAIL")

    def test_zip_extract_blocks_sibling_prefix_traversal(self) -> None:
        import io
        import zipfile

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../extracted_evil/pwned.txt", "boom")
        buf.seek(0)
        parent = Path(tempfile.mkdtemp(prefix="rd-zip-test-"))
        dest = parent / "extracted"
        dest.mkdir()
        try:
            with zipfile.ZipFile(buf) as zf:
                with self.assertRaises(ValueError):
                    _safe_extract_zip(zf, dest)
        finally:
            shutil.rmtree(parent, ignore_errors=True)

    def test_max_steps_exhaustion_returns_partial(self) -> None:
        sb = FakeSandbox(files={"README.md": "# Demo"})
        llm = ScriptedLLM(
            [
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": f"c{i}",
                            "type": "function",
                            "function": {
                                "name": "run_command",
                                "arguments": json.dumps({"command": "echo hi", "reason": "loop"}),
                            },
                        }
                    ],
                }
                for i in range(3)
            ]
        )
        report = diagnose_repository("owner/loop", sb, llm, max_steps=2)
        self.assertEqual(report.status, "PARTIAL")
        self.assertEqual(len(report.steps), 2)

    def test_parse_github_target(self) -> None:
        self.assertEqual(parse_github_target("octocat/hello-world"), ("octocat", "hello-world", None))
        self.assertEqual(
            parse_github_target("https://github.com/octocat/hello-world.git"),
            ("octocat", "hello-world", None),
        )
        self.assertEqual(
            parse_github_target("https://github.com/octocat/hello-world/tree/dev"),
            ("octocat", "hello-world", "dev"),
        )
        self.assertIsNone(parse_github_target("not a valid repo"))

    def test_truncate_output(self) -> None:
        long_text = "A" * 2000 + "B" * 3000
        truncated = truncate_output(long_text, max_chars=1000)
        self.assertIn("truncated", truncated)
        self.assertLess(len(truncated), 1100)

    def test_local_sandbox_strips_secrets_and_blocks_traversal(self) -> None:
        src = Path(tempfile.mkdtemp(prefix="rd-test-src-"))
        temp_root: Path | None = None
        old_key = os.environ.get("OPENAI_API_KEY")
        os.environ["OPENAI_API_KEY"] = "sk-should-never-leak"
        try:
            (src / "README.md").write_text("# Local Test\n", encoding="utf-8")
            copied_dir, temp_root = prepare_target_source(str(src))
            with LocalTempSandbox() as sb:
                sb.start(str(copied_dir))
                res = sb.run_command('python -c "import os; print(os.environ.get(\'OPENAI_API_KEY\', \'MISSING\'))"')
                self.assertEqual(res.exit_code, 0)
                self.assertEqual(res.stdout.strip(), "MISSING")
                self.assertEqual(sb.read_file("README.md"), "# Local Test\n")
                with self.assertRaises(ValueError):
                    sb.read_file("../outside.txt")
        finally:
            if old_key is None:
                os.environ.pop("OPENAI_API_KEY", None)
            else:
                os.environ["OPENAI_API_KEY"] = old_key
            shutil.rmtree(src, ignore_errors=True)
            if temp_root:
                shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
