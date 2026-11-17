"""Data contracts for an execution worker; no execution implementation here."""
from dataclasses import asdict, dataclass
from typing import Literal, Protocol

from modeling.src.config import (
    SANDBOX_CPU_COUNT,
    SANDBOX_MEMORY_MB,
    SANDBOX_OUTPUT_BYTES,
    SANDBOX_PROCESS_COUNT,
    SANDBOX_WALL_TIME_SECONDS,
)


@dataclass(frozen=True)
class SandboxLimits:
    wall_time_seconds: int = SANDBOX_WALL_TIME_SECONDS
    memory_mb: int = SANDBOX_MEMORY_MB
    cpu_count: int = SANDBOX_CPU_COUNT
    process_count: int = SANDBOX_PROCESS_COUNT
    output_bytes: int = SANDBOX_OUTPUT_BYTES
    network_enabled: bool = False

    def __post_init__(self):
        for key in ("wall_time_seconds", "memory_mb", "cpu_count", "process_count", "output_bytes"):
            if getattr(self, key) <= 0:
                raise ValueError(f"{key} must be positive")
        if self.network_enabled:
            raise ValueError("Network must remain disabled for generated-code tasks")

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class SandboxResult:
    task_id: str
    status: Literal["passed", "wrong_answer", "timeout", "runtime_error", "infrastructure_error"]
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    wall_time_seconds: float | None = None
    passed_tests: int = 0
    total_tests: int = 0


class SandboxRunner(Protocol):
    def run(self, task: dict) -> SandboxResult:
        """Execute a validated task in an isolated worker, never in the notebook."""
        ...
