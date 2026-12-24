from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol

DiagnosisStatus = Literal["PASS", "PARTIAL", "FAIL", "NEEDS_SECRET"]


@dataclass
class CommandResult:
    command: str
    exit_code: int
    stdout: str
    stderr: str
    duration_sec: float
    timed_out: bool = False
    background: bool = False
    port_open: bool | None = None


@dataclass
class StepRecord:
    index: int
    action: str
    command: str | None
    exit_code: int | None
    duration_sec: float
    output_snippet: str
    note: str = ""


@dataclass
class DiagnosisReport:
    target: str
    sandbox_mode: str
    image: str | None
    model: str
    status: DiagnosisStatus
    ttfv_sec: float
    summary: str
    root_cause: str | None = None
    missing_prereqs: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    updated_readme: str | None = None
    original_readme: str = ""
    steps: list[StepRecord] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Sandbox(Protocol):
    mode: str
    image: str | None

    def start(self, source_dir: str) -> None: ...
    def run_command(self, command: str, timeout_sec: int = 120) -> CommandResult: ...
    def start_background_and_check(
        self, command: str, port: int | None = None, wait_sec: int = 5
    ) -> CommandResult: ...
    def read_file(self, rel_path: str) -> str: ...
    def cleanup(self) -> None: ...
    def __enter__(self) -> Sandbox: ...
    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None: ...
