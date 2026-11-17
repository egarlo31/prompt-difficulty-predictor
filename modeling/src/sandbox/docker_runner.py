"""Isolated sandbox execution workers (Docker and local subprocess) for TACO tasks."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import uuid

from modeling.src.data.prompt_io import read_jsonl
from modeling.src.sandbox.contracts import SandboxLimits, SandboxResult, SandboxRunner
from modeling.src.sandbox.test_specs import attach_test_specs

_RESULT_MARKER = "__SANDBOX_RESULT__:"

_HARNESS_CODE = r'''
import inspect
import io
import json
import math
import sys
import traceback

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

MARKER = "__SANDBOX_RESULT__:"

def _norm_stdin(val):
    if isinstance(val, list):
        txt = "\n".join(str(x) for x in val)
    elif val is None:
        txt = ""
    else:
        txt = str(val)
    lines = [ln.rstrip() for ln in txt.replace("\r\n", "\n").split("\n")]
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)

def _deep_eq(a, b, tol=1e-6):
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if math.isnan(a) and math.isnan(b):
            return True
        return math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_deep_eq(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_deep_eq(a[k], b[k], tol) for k in a)
    return a == b

def _cmp(actual, expected, mode):
    if mode == "function":
        return _deep_eq(actual, expected)
    na = _norm_stdin(actual)
    ne = _norm_stdin(expected)
    if na == ne:
        return True
    ta, te = na.split(), ne.split()
    if not ta or len(ta) != len(te):
        return False
    try:
        fa = [float(x) for x in ta]
        fe = [float(x) for x in te]
    except ValueError:
        return False
    return all(math.isfinite(x) and math.isfinite(y) and math.isclose(x, y, rel_tol=1e-6, abs_tol=1e-6) for x, y in zip(fa, fe))

def _invoke_fn(fn, inp):
    sig = inspect.signature(fn)
    params = list(sig.parameters.values())
    if isinstance(inp, list):
        try:
            sig.bind(*inp)
            return fn(*inp)
        except TypeError:
            if len(params) == 1:
                return fn(inp)
            raise
    if isinstance(inp, dict):
        try:
            sig.bind(**inp)
            return fn(**inp)
        except TypeError:
            return fn(inp)
    return fn(inp)

def _run():
    raw = sys.stdin.read()
    payload = json.loads(raw)
    code = payload["code"]
    spec = payload["test_spec"]
    output_limit = int(payload.get("output_bytes", 65536))
    mode = spec["mode"]
    inputs = spec["inputs"]
    outputs = spec["outputs"]
    total = len(inputs)
    passed = 0
    wrong = 0
    runtime_err = 0
    last_stdout = ""
    last_stderr = ""

    real_stdin = sys.stdin
    real_stdout = sys.stdout
    real_stderr = sys.stderr

    try:
        compiled = compile(code, "<solution>", "exec")
    except Exception:
        out = {
            "status": "runtime_error",
            "passed_tests": 0,
            "total_tests": total,
            "stdout": "",
            "stderr": traceback.format_exc()[:output_limit],
        }
        real_stdout.write(MARKER + json.dumps(out) + "\n")
        return

    if mode == "function":
        fn_name = spec["fn_name"]
        ns = {"__name__": "solution_mod"}
        buf_out = io.StringIO()
        buf_err = io.StringIO()
        try:
            sys.stdout = buf_out
            sys.stderr = buf_err
            exec(compiled, ns)
        except Exception:
            last_stderr = traceback.format_exc()
            out = {
                "status": "runtime_error",
                "passed_tests": 0,
                "total_tests": total,
                "stdout": buf_out.getvalue()[:output_limit],
                "stderr": last_stderr[:output_limit],
            }
            sys.stdout = real_stdout
            sys.stderr = real_stderr
            real_stdout.write(MARKER + json.dumps(out) + "\n")
            return
        finally:
            sys.stdout = real_stdout
            sys.stderr = real_stderr

        target_fn = ns.get(fn_name)
        if target_fn is None and isinstance(ns.get("Solution"), type):
            try:
                inst = ns["Solution"]()
                target_fn = getattr(inst, fn_name, None)
            except Exception:
                target_fn = None

        if not callable(target_fn):
            out = {
                "status": "runtime_error",
                "passed_tests": 0,
                "total_tests": total,
                "stdout": "",
                "stderr": f"Callable '{fn_name}' not found in solution"[:output_limit],
            }
            real_stdout.write(MARKER + json.dumps(out) + "\n")
            return

        for inp, exp in zip(inputs, outputs):
            t_out = io.StringIO()
            t_err = io.StringIO()
            try:
                sys.stdout = t_out
                sys.stderr = t_err
                result = _invoke_fn(target_fn, inp)
                if _cmp(result, exp, "function"):
                    passed += 1
                else:
                    wrong += 1
                    if not last_stdout:
                        last_stdout = repr(result)
            except Exception:
                runtime_err += 1
                if not last_stderr:
                    last_stderr = traceback.format_exc()
            finally:
                sys.stdout = real_stdout
                sys.stderr = real_stderr
                if t_err.getvalue() and not last_stderr:
                    last_stderr = t_err.getvalue()
    else:
        for inp, exp in zip(inputs, outputs):
            inp_str = "\n".join(str(x) for x in inp) if isinstance(inp, list) else str(inp)
            fake_in = io.TextIOWrapper(io.BytesIO(inp_str.encode("utf-8")), encoding="utf-8")
            t_out = io.StringIO()
            t_err = io.StringIO()
            ns = {"__name__": "__main__"}
            try:
                sys.stdin = fake_in
                sys.stdout = t_out
                sys.stderr = t_err
                exec(compiled, ns)
            except SystemExit as exc:
                if exc.code not in (None, 0):
                    runtime_err += 1
                    if not last_stderr:
                        last_stderr = f"Exited with code {exc.code}"
                    continue
            except Exception:
                runtime_err += 1
                if not last_stderr:
                    last_stderr = traceback.format_exc()
                continue
            finally:
                sys.stdin = real_stdin
                sys.stdout = real_stdout
                sys.stderr = real_stderr
                if t_err.getvalue() and not last_stderr:
                    last_stderr = t_err.getvalue()

            actual_text = t_out.getvalue()
            if _cmp(actual_text, exp, "stdin"):
                passed += 1
            else:
                wrong += 1
            if not last_stdout:
                last_stdout = actual_text

    if passed == total:
        status = "passed"
    elif runtime_err > 0:
        status = "runtime_error"
    else:
        status = "wrong_answer"

    out = {
        "status": status,
        "passed_tests": passed,
        "total_tests": total,
        "stdout": last_stdout[:output_limit],
        "stderr": last_stderr[:output_limit],
    }
    real_stdout.write(MARKER + json.dumps(out) + "\n")

_run()
'''


def validate_runnable_task(task: dict) -> SandboxLimits:
    """Validate that a sandbox task is ready for execution and return its limits."""
    if not isinstance(task, dict):
        raise ValueError("Task must be a dict")
    if task.get("status") != "ready":
        raise ValueError(f"Task {task.get('task_id')} is not ready (status={task.get('status')})")
    if task.get("language") != "python":
        raise ValueError(f"Unsupported language: {task.get('language')}")
    code = task.get("code")
    if not isinstance(code, str) or not code.strip():
        raise ValueError(f"Task {task.get('task_id')} has empty code")
    spec = task.get("test_spec")
    if not isinstance(spec, dict):
        raise ValueError(f"Task {task.get('task_id')} has no test_spec")
    inputs = spec.get("inputs")
    outputs = spec.get("outputs")
    if not isinstance(inputs, list) or not isinstance(outputs, list) or not inputs or len(inputs) != len(outputs):
        raise ValueError(f"Task {task.get('task_id')} has invalid test_spec inputs/outputs")
    limits_data = task.get("limits")
    if not isinstance(limits_data, dict):
        raise ValueError(f"Task {task.get('task_id')} is missing limits")
    return SandboxLimits(**limits_data)


def _parse_harness_output(
    task_id: str,
    stdout: str,
    stderr: str,
    returncode: int,
    elapsed: float,
    output_bytes: int,
    *,
    infra_exit_codes: set[int] | None = None,
) -> SandboxResult:
    for line in reversed(stdout.splitlines()):
        if line.startswith(_RESULT_MARKER):
            try:
                data = json.loads(line[len(_RESULT_MARKER):])
                return SandboxResult(
                    task_id=task_id,
                    status=data["status"],
                    exit_code=returncode,
                    stdout=str(data.get("stdout", ""))[:output_bytes],
                    stderr=str(data.get("stderr", "") or stderr)[:output_bytes],
                    wall_time_seconds=elapsed,
                    passed_tests=int(data.get("passed_tests", 0)),
                    total_tests=int(data.get("total_tests", 0)),
                )
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                break

    if infra_exit_codes and returncode in infra_exit_codes:
        status = "infrastructure_error"
    else:
        status = "runtime_error"
    return SandboxResult(
        task_id=task_id,
        status=status,
        exit_code=returncode,
        stdout=stdout[:output_bytes],
        stderr=stderr[:output_bytes],
        wall_time_seconds=elapsed,
    )


class DockerRunner:
    """Execute validated Python tasks inside ephemeral, locked-down Docker containers."""

    def __init__(self, image: str = "python:3.12-slim", docker_bin: str = "docker", run_cmd=None):
        self.image = image
        self.docker_bin = docker_bin
        self.run_cmd = run_cmd or subprocess.run

    def build_command(self, container_name: str, limits: SandboxLimits) -> list[str]:
        return [
            self.docker_bin,
            "run",
            "--rm",
            "-i",
            "--name",
            container_name,
            "--network",
            "none",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=32m",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            "65534:65534",
            "--memory",
            f"{limits.memory_mb}m",
            "--memory-swap",
            f"{limits.memory_mb}m",
            "--cpus",
            str(limits.cpu_count),
            "--pids-limit",
            str(limits.process_count),
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "PYTHONUNBUFFERED=1",
            self.image,
            "python3",
            "-I",
            "-B",
            "-c",
            _HARNESS_CODE,
        ]

    def run(self, task: dict) -> SandboxResult:
        limits = validate_runnable_task(task)
        task_id = str(task["task_id"])
        container_name = f"pdp-sbx-{uuid.uuid4().hex[:12]}"
        cmd = self.build_command(container_name, limits)
        payload = json.dumps(
            {
                "code": task["code"],
                "test_spec": task["test_spec"],
                "output_bytes": limits.output_bytes,
            }
        )
        start = time.perf_counter()
        needs_cleanup = False
        try:
            completed = self.run_cmd(
                cmd,
                input=payload,
                text=True,
                capture_output=True,
                timeout=limits.wall_time_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            needs_cleanup = True
            elapsed = time.perf_counter() - start
            return SandboxResult(
                task_id=task_id,
                status="timeout",
                exit_code=None,
                stdout=(exc.stdout or "")[: limits.output_bytes] if isinstance(exc.stdout, str) else "",
                stderr=(exc.stderr or "Execution timed out")[: limits.output_bytes]
                if isinstance(exc.stderr, str)
                else "Execution timed out",
                wall_time_seconds=elapsed,
                total_tests=len(task["test_spec"]["inputs"]),
            )
        except OSError as exc:
            elapsed = time.perf_counter() - start
            return SandboxResult(
                task_id=task_id,
                status="infrastructure_error",
                stderr=str(exc)[: limits.output_bytes],
                wall_time_seconds=elapsed,
            )
        finally:
            if needs_cleanup:
                try:
                    self.run_cmd(
                        [self.docker_bin, "rm", "-f", container_name],
                        capture_output=True,
                        text=True,
                        timeout=5,
                    )
                except Exception:
                    pass

        elapsed = time.perf_counter() - start
        return _parse_harness_output(
            task_id,
            completed.stdout or "",
            completed.stderr or "",
            completed.returncode,
            elapsed,
            limits.output_bytes,
            infra_exit_codes={125, 126, 127},
        )


class SubprocessRunner:
    """Local fallback worker executing tasks in an isolated subprocess with resource limits."""

    def __init__(self, python_bin: str | None = None):
        self.python_bin = python_bin or sys.executable

    def run(self, task: dict) -> SandboxResult:
        limits = validate_runnable_task(task)
        task_id = str(task["task_id"])
        payload = json.dumps(
            {
                "code": task["code"],
                "test_spec": task["test_spec"],
                "output_bytes": limits.output_bytes,
            }
        )
        env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
        }

        def _apply_limits():
            try:
                import resource

                cpu_limit = int(limits.wall_time_seconds) + 1
                resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit))
                fsize = max(limits.output_bytes, 1024 * 1024)
                resource.setrlimit(resource.RLIMIT_FSIZE, (fsize, fsize))
            except Exception:
                pass

        start = time.perf_counter()
        with tempfile.TemporaryDirectory() as workdir:
            try:
                proc = subprocess.Popen(
                    [self.python_bin, "-I", "-B", "-c", _HARNESS_CODE],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    cwd=workdir,
                    env=env,
                    start_new_session=True,
                    preexec_fn=_apply_limits if os.name == "posix" else None,
                )
            except OSError as exc:
                return SandboxResult(
                    task_id=task_id,
                    status="infrastructure_error",
                    stderr=str(exc)[: limits.output_bytes],
                    wall_time_seconds=time.perf_counter() - start,
                )

            try:
                stdout, stderr = proc.communicate(input=payload, timeout=limits.wall_time_seconds)
            except subprocess.TimeoutExpired:
                try:
                    if os.name == "posix":
                        os.killpg(proc.pid, signal.SIGKILL)
                    else:
                        proc.kill()
                except OSError:
                    pass
                out_after, err_after = proc.communicate()
                elapsed = time.perf_counter() - start
                return SandboxResult(
                    task_id=task_id,
                    status="timeout",
                    exit_code=None,
                    stdout=(out_after or "")[: limits.output_bytes],
                    stderr=(err_after or "Execution timed out")[: limits.output_bytes],
                    wall_time_seconds=elapsed,
                    total_tests=len(task["test_spec"]["inputs"]),
                )

        elapsed = time.perf_counter() - start
        return _parse_harness_output(
            task_id,
            stdout or "",
            stderr or "",
            proc.returncode,
            elapsed,
            limits.output_bytes,
        )


def create_runner(backend: str = "auto", **kwargs) -> SandboxRunner:
    """Instantiate a sandbox runner (`docker`, `subprocess`, or `auto`)."""
    if backend == "docker":
        return DockerRunner(**kwargs)
    if backend == "subprocess":
        return SubprocessRunner()
    if backend != "auto":
        raise ValueError(f"Unknown sandbox backend: {backend}")

    docker_bin = kwargs.get("docker_bin", "docker")
    try:
        probe = subprocess.run(
            [docker_bin, "info"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if probe.returncode == 0:
            return DockerRunner(**kwargs)
    except Exception:
        pass
    return SubprocessRunner()


def execute_sandbox_tasks(
    tasks_path: Path | str,
    results_path: Path | str,
    *,
    runner: SandboxRunner | None = None,
) -> dict:
    """Execute ready tasks incrementally and persist auditable JSONL results."""
    tasks_path = Path(tasks_path)
    results_path = Path(results_path)
    results_path.parent.mkdir(parents=True, exist_ok=True)

    completed_ids: set[str] = set()
    if results_path.exists():
        for record in read_jsonl(results_path):
            if record.get("status") != "infrastructure_error" and "task_id" in record:
                completed_ids.add(record["task_id"])

    active_runner = runner
    counts = Counter()
    with results_path.open("a", encoding="utf-8") as stream:
        for task in read_jsonl(tasks_path):
            task_id = task.get("task_id")
            if task_id in completed_ids:
                counts["skipped_completed"] += 1
                continue
            if task.get("status") != "ready":
                counts["skipped_not_ready"] += 1
                continue

            if active_runner is None:
                active_runner = create_runner("auto")

            result = active_runner.run(task)
            record = {
                "schema_version": 1,
                "task_id": result.task_id,
                "prompt_id": task.get("prompt_id"),
                "response_id": task.get("response_id"),
                "status": result.status,
                "exit_code": result.exit_code,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "wall_time_seconds": result.wall_time_seconds,
                "passed_tests": result.passed_tests,
                "total_tests": result.total_tests,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            counts[result.status] += 1
            if result.status != "infrastructure_error":
                completed_ids.add(result.task_id)

    return {**counts, "results_path": str(results_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Attach test specs and run sandbox tasks")
    parser.add_argument("--tasks", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--raw-dir", type=Path, default=None, help="Optional TACO raw Arrow dir to attach test specs first")
    parser.add_argument("--backend", choices=["auto", "docker", "subprocess"], default="auto")
    parser.add_argument("--image", default="python:3.12-slim")
    args = parser.parse_args()

    if args.raw_dir is not None:
        attach_summary = attach_test_specs(args.tasks, args.raw_dir)
        print(json.dumps({"attach_test_specs": attach_summary}, ensure_ascii=False))

    runner = create_runner(args.backend, image=args.image)
    exec_summary = execute_sandbox_tasks(args.tasks, args.results, runner=runner)
    print(json.dumps(exec_summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

