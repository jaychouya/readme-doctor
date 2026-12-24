from __future__ import annotations

import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from readme_doctor.core.types import CommandResult, Sandbox

_SENSITIVE_ENV_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH", "OPENAI", "ANTHROPIC", "GEMINI")


def truncate_output(text: str, max_chars: int = 4000) -> str:
    if len(text) <= max_chars:
        return text
    head = max_chars // 3
    tail = max_chars - head
    omitted = len(text) - max_chars
    return f"{text[:head]}\n... [truncated {omitted} chars] ...\n{text[-tail:]}"


def _clean_local_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for k, v in os.environ.items():
        upper = k.upper()
        if any(marker in upper for marker in _SENSITIVE_ENV_MARKERS):
            continue
        env[k] = v
    env["CI"] = "true"
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return env


def _validate_rel_path(rel_path: str) -> str:
    cleaned = rel_path.replace("\\", "/").lstrip("/")
    parts = [p for p in cleaned.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise ValueError(f"Invalid relative path: {rel_path}")
    return "/".join(parts)


def is_docker_available() -> bool:
    if not shutil.which("docker"):
        return False
    try:
        proc = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return proc.returncode == 0
    except Exception:
        return False


class DockerSandbox:
    """Runs commands inside a disposable, resource-limited Linux Docker container."""

    mode = "docker"

    def __init__(self, image: str = "ubuntu:24.04") -> None:
        self.image = image
        self._container_id: str | None = None

    def __enter__(self) -> DockerSandbox:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.cleanup()

    def start(self, source_dir: str) -> None:
        if not is_docker_available():
            raise RuntimeError(
                "Docker is not available or the daemon is not running. "
                "Start Docker Desktop or pass '--sandbox local' to use local temp-dir fallback."
            )

        proc = subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--memory=2g",
                "--cpus=2",
                "--pids-limit=256",
                "-w",
                "/workspace",
                self.image,
                "sh",
                "-c",
                "mkdir -p /workspace && tail -f /dev/null",
            ],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Failed to start Docker container ({self.image}): {proc.stderr.strip()}")
        self._container_id = proc.stdout.strip()

        cp_proc = subprocess.run(
            ["docker", "cp", f"{source_dir}{os.sep}.", f"{self._container_id}:/workspace"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if cp_proc.returncode != 0:
            self.cleanup()
            raise RuntimeError(f"Failed to copy repo into container: {cp_proc.stderr.strip()}")

    def _require_container(self) -> str:
        if not self._container_id:
            raise RuntimeError("DockerSandbox has not been started.")
        return self._container_id

    def run_command(self, command: str, timeout_sec: int = 120) -> CommandResult:
        cid = self._require_container()
        t0 = time.monotonic()
        try:
            proc = subprocess.run(
                ["docker", "exec", "-e", "CI=true", "-w", "/workspace", cid, "sh", "-lc", command],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
            )
            return CommandResult(
                command=command,
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                duration_sec=round(time.monotonic() - t0, 2),
            )
        except subprocess.TimeoutExpired as exc:
            return CommandResult(
                command=command,
                exit_code=124,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr=((exc.stderr or "") if isinstance(exc.stderr, str) else "") + "\n[command timed out]",
                duration_sec=round(time.monotonic() - t0, 2),
                timed_out=True,
            )

    def start_background_and_check(
        self, command: str, port: int | None = None, wait_sec: int = 5
    ) -> CommandResult:
        cid = self._require_container()
        t0 = time.monotonic()
        port_check = ""
        if port is not None:
            port_check = (
                f"if (exec 3<>/dev/tcp/127.0.0.1/{int(port)}) 2>/dev/null; then "
                "echo '__PORT_OPEN__'; exec 3>&-; else echo '__PORT_CLOSED__'; fi;"
            )
        script = (
            f"sh -lc {shlex.quote(command)} >/tmp/rd_bg.log 2>&1 </dev/null & "
            f"PID=$!; sleep {max(1, int(wait_sec))}; "
            "if kill -0 $PID 2>/dev/null; then ALIVE=1; else ALIVE=0; fi; "
            f"{port_check} "
            "echo '__LOG_START__'; tail -n 80 /tmp/rd_bg.log 2>/dev/null || true; "
            "kill -TERM $PID 2>/dev/null || true; sleep 0.5; kill -KILL $PID 2>/dev/null || true; "
            "if [ $ALIVE -eq 1 ]; then exit 0; else exit 1; fi"
        )
        # Use bash when available for /dev/tcp; fall back to sh.
        shell_cmd = f"if command -v bash >/dev/null 2>&1; then bash -c {shlex.quote(script)}; else sh -c {shlex.quote(script)}; fi"
        res = self.run_command(shell_cmd, timeout_sec=max(30, wait_sec + 15))
        port_open: bool | None = None
        if "__PORT_OPEN__" in res.stdout:
            port_open = True
        elif "__PORT_CLOSED__" in res.stdout:
            port_open = False
        log_text = res.stdout.split("__LOG_START__", 1)[-1].strip()
        return CommandResult(
            command=command,
            exit_code=res.exit_code,
            stdout=log_text,
            stderr=res.stderr,
            duration_sec=round(time.monotonic() - t0, 2),
            timed_out=res.timed_out,
            background=True,
            port_open=port_open,
        )

    def read_file(self, rel_path: str) -> str:
        safe = _validate_rel_path(rel_path)
        res = self.run_command(f"cat {shlex.quote('/workspace/' + safe)}", timeout_sec=15)
        if res.exit_code != 0:
            raise FileNotFoundError(f"Could not read {safe}: {res.stderr.strip()}")
        return res.stdout

    def cleanup(self) -> None:
        if self._container_id:
            cid = self._container_id
            self._container_id = None
            try:
                subprocess.run(["docker", "rm", "-f", cid], capture_output=True, timeout=15)
            except Exception:
                pass


class LocalTempSandbox:
    """Fallback sandbox running inside an isolated temp directory with stripped secrets.

    shortcut: does not isolate OS-level installed packages like Docker does; upgrade by
    installing Docker Desktop and running with '--sandbox docker'.
    """

    mode = "local"
    image = None

    def __init__(self) -> None:
        self._workspace: Path | None = None
        self._env = _clean_local_env()

    def __enter__(self) -> LocalTempSandbox:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.cleanup()

    def start(self, source_dir: str) -> None:
        self._workspace = Path(source_dir).resolve()
        if not self._workspace.is_dir():
            raise ValueError(f"Source directory does not exist: {source_dir}")

    def _require_workspace(self) -> Path:
        if not self._workspace:
            raise RuntimeError("LocalTempSandbox has not been started.")
        return self._workspace

    def run_command(self, command: str, timeout_sec: int = 120) -> CommandResult:
        ws = self._require_workspace()
        t0 = time.monotonic()
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(ws),
                env=self._env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
            )
            return CommandResult(
                command=command,
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                duration_sec=round(time.monotonic() - t0, 2),
            )
        except subprocess.TimeoutExpired as exc:
            return CommandResult(
                command=command,
                exit_code=124,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr=((exc.stderr or "") if isinstance(exc.stderr, str) else "") + "\n[command timed out]",
                duration_sec=round(time.monotonic() - t0, 2),
                timed_out=True,
            )

    def start_background_and_check(
        self, command: str, port: int | None = None, wait_sec: int = 5
    ) -> CommandResult:
        ws = self._require_workspace()
        t0 = time.monotonic()
        with tempfile.NamedTemporaryFile(mode="w+", encoding="utf-8", delete=False) as log_file:
            log_path = Path(log_file.name)
        proc: subprocess.Popen[str] | None = None
        popen_kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            popen_kwargs["start_new_session"] = True

        def _kill_tree(p: subprocess.Popen[str]) -> None:
            if p.poll() is not None:
                return
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(p.pid)],
                    capture_output=True,
                    timeout=10,
                )
            else:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

        try:
            with log_path.open("w", encoding="utf-8", errors="replace") as lf:
                proc = subprocess.Popen(
                    command,
                    shell=True,
                    cwd=str(ws),
                    env=self._env,
                    stdin=subprocess.DEVNULL,
                    stdout=lf,
                    stderr=subprocess.STDOUT,
                    text=True,
                    **popen_kwargs,
                )
                time.sleep(max(1, int(wait_sec)))
                alive = proc.poll() is None
                port_open: bool | None = None
                if port is not None:
                    try:
                        with socket.create_connection(("127.0.0.1", int(port)), timeout=1.5):
                            port_open = True
                    except OSError:
                        port_open = False
                if alive:
                    _kill_tree(proc)
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
            output = log_path.read_text(encoding="utf-8", errors="replace")
            return CommandResult(
                command=command,
                exit_code=0 if alive else (proc.returncode or 1),
                stdout=output,
                stderr="",
                duration_sec=round(time.monotonic() - t0, 2),
                background=True,
                port_open=port_open,
            )
        finally:
            if proc:
                _kill_tree(proc)
            log_path.unlink(missing_ok=True)

    def read_file(self, rel_path: str) -> str:
        ws = self._require_workspace()
        safe = _validate_rel_path(rel_path)
        target = (ws / safe).resolve()
        if not target.is_relative_to(ws):
            raise ValueError(f"Path escapes workspace: {rel_path}")
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {safe}")
        return target.read_text(encoding="utf-8", errors="replace")

    def cleanup(self) -> None:
        self._workspace = None


def create_sandbox(mode: str = "auto", image: str = "ubuntu:24.04") -> Sandbox:
    if mode == "docker":
        return DockerSandbox(image=image)
    if mode == "local":
        return LocalTempSandbox()
    if mode == "auto":
        return DockerSandbox(image=image) if is_docker_available() else LocalTempSandbox()
    raise ValueError(f"Unsupported sandbox mode: {mode}")
