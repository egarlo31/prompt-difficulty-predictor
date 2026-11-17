"""Unit and integration tests for test_specs, docker_runner, and label_difficulty."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from modeling.src.data.label_difficulty import (
    LABEL_TO_ID,
    assign_difficulty_label,
    build_labeled_dataset,
)
from modeling.src.data.prompt_io import prompt_id, read_jsonl
from modeling.src.sandbox.contracts import SandboxLimits, SandboxResult
from modeling.src.sandbox.docker_runner import (
    DockerRunner,
    SubprocessRunner,
    execute_sandbox_tasks,
)
from modeling.src.sandbox.test_specs import (
    attach_test_specs,
    compare_outputs,
    index_taco_test_specs,
    parse_test_spec,
)


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


class TestSpecsTests(unittest.TestCase):
    def test_parse_stdin_and_function_specs(self):
        stdin_spec, err = parse_test_spec(
            json.dumps({"inputs": ["1 2\n"], "outputs": ["3\n"]}),
            split="train",
            idx=0,
        )
        self.assertIsNone(err)
        self.assertEqual(stdin_spec["mode"], "stdin")
        self.assertIsNone(stdin_spec["fn_name"])

        fn_spec, err = parse_test_spec(
            json.dumps({"fn_name": "add", "inputs": [[1, 2]], "outputs": [3]}),
            split="test",
            idx=4,
        )
        self.assertIsNone(err)
        self.assertEqual(fn_spec["mode"], "function")
        self.assertEqual(fn_spec["fn_name"], "add")

        bad_spec, reason = parse_test_spec(json.dumps({"inputs": ["1"], "outputs": []}), split="train", idx=1)
        self.assertIsNone(bad_spec)
        self.assertEqual(reason, "missing_tests")

    def test_index_detects_ambiguous_prompts_and_attaches_specs(self):
        p1 = "Sum two numbers"
        p2 = "Duplicate problem"
        p3 = "Interactive problem: guess the number"
        rows = [
            ("train", 0, p1, json.dumps({"inputs": ["2 3\n"], "outputs": ["5\n"]})),
            ("train", 1, p2, json.dumps({"inputs": ["1\n"], "outputs": ["1\n"]})),
            ("test", 0, f"  {p2}  ", json.dumps({"inputs": ["2\n"], "outputs": ["2\n"]})),
        ]
        index = index_taco_test_specs(rows)
        self.assertEqual(index[prompt_id(p1)]["status"], "ready")
        self.assertEqual(index[prompt_id(p2)]["status"], "ambiguous_test_spec")
        self.assertEqual(len(index[prompt_id(p2)]["matches"]), 2)

        with tempfile.TemporaryDirectory() as tmp:
            tasks_path = Path(tmp) / "sandbox_tasks.jsonl"
            _write_jsonl(
                tasks_path,
                [
                    {
                        "schema_version": 1,
                        "task_id": "t1",
                        "prompt_id": prompt_id(p1),
                        "response_id": "t1",
                        "language": "python",
                        "code": "a, b = map(int, input().split())\nprint(a + b)",
                        "test_spec": None,
                        "limits": SandboxLimits().to_dict(),
                        "status": "pending_test_spec",
                    },
                    {
                        "schema_version": 1,
                        "task_id": "t2",
                        "prompt_id": prompt_id(p2),
                        "response_id": "t2",
                        "language": "python",
                        "code": "print(input())",
                        "test_spec": None,
                        "limits": SandboxLimits().to_dict(),
                        "status": "pending_test_spec",
                    },
                    {
                        "schema_version": 1,
                        "task_id": "t3",
                        "prompt_id": prompt_id(p3),
                        "response_id": "t3",
                        "language": "python",
                        "code": "print(1)",
                        "test_spec": None,
                        "limits": SandboxLimits().to_dict(),
                        "status": "requires_interactive_judge",
                    },
                    {
                        "schema_version": 1,
                        "task_id": "t4",
                        "prompt_id": prompt_id("Unseen prompt"),
                        "response_id": "t4",
                        "language": "python",
                        "code": "print(0)",
                        "test_spec": None,
                        "limits": SandboxLimits().to_dict(),
                        "status": "pending_test_spec",
                    },
                ],
            )
            summary = attach_test_specs(tasks_path, rows)
            self.assertEqual(summary["ready"], 1)
            self.assertEqual(summary["ambiguous_test_spec"], 1)
            self.assertEqual(summary["requires_interactive_judge"], 1)
            self.assertEqual(summary["missing_test_spec"], 1)

            tasks = list(read_jsonl(tasks_path))
            self.assertEqual(tasks[0]["status"], "ready")
            self.assertEqual(tasks[0]["test_spec"]["split"], "train")
            self.assertEqual(tasks[0]["test_spec"]["idx"], 0)
            self.assertIsNone(tasks[1]["test_spec"])

    def test_compare_outputs(self):
        self.assertTrue(compare_outputs("3  \r\n4 \n\n", "3\n4", mode="stdin"))
        self.assertTrue(compare_outputs("1.0000001\n", "1.0\n", mode="stdin"))
        self.assertFalse(compare_outputs("1.5\n", "1.0\n", mode="stdin"))
        self.assertTrue(compare_outputs((1, 2.0), [1, 2.0000001], mode="function"))
        self.assertFalse(compare_outputs(True, 1, mode="function"))

    @unittest.skipIf(importlib.util.find_spec("pyarrow") is None, "pyarrow not installed")
    def test_index_from_arrow_shards(self):
        import pyarrow as pa

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "train").mkdir()
            table = pa.table(
                {
                    "question": ["Add ints"],
                    "input_output": [json.dumps({"inputs": ["1 2\n"], "outputs": ["3\n"]})],
                }
            )
            with pa.OSFile(str(root / "train" / "0.arrow"), "wb") as stream:
                with pa.ipc.new_stream(stream, table.schema) as writer:
                    writer.write_table(table)
            index = index_taco_test_specs(root, splits=("train",))
            self.assertEqual(index[prompt_id("Add ints")]["status"], "ready")


class RunnerTests(unittest.TestCase):
    def _ready_task(self, task_id: str, code: str, spec: dict, wall_time: int = 2) -> dict:
        return {
            "schema_version": 1,
            "task_id": task_id,
            "prompt_id": prompt_id(task_id),
            "response_id": task_id,
            "language": "python",
            "code": code,
            "test_spec": spec,
            "limits": SandboxLimits(wall_time_seconds=wall_time).to_dict(),
            "status": "ready",
        }

    def test_docker_runner_security_flags_timeout_and_infra_errors(self):
        calls = []

        def fake_pass(cmd, **kwargs):
            calls.append((cmd, kwargs))
            payload = {"status": "passed", "passed_tests": 1, "total_tests": 1, "stdout": "3\n", "stderr": ""}
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="__SANDBOX_RESULT__:" + json.dumps(payload) + "\n",
                stderr="",
            )

        task = self._ready_task(
            "d1",
            "print(3)",
            {"mode": "stdin", "fn_name": None, "inputs": [""], "outputs": ["3\n"]},
        )
        runner = DockerRunner(image="python:3.12-slim", run_cmd=fake_pass)
        result = runner.run(task)
        self.assertEqual(result.status, "passed")
        self.assertEqual(result.passed_tests, 1)

        cmd = calls[0][0]
        self.assertEqual(cmd[:4], ["docker", "run", "--rm", "-i"])
        self.assertIn("--network", cmd)
        self.assertEqual(cmd[cmd.index("--network") + 1], "none")
        self.assertIn("--read-only", cmd)
        self.assertEqual(cmd[cmd.index("--cap-drop") + 1], "ALL")
        self.assertEqual(cmd[cmd.index("--security-opt") + 1], "no-new-privileges")
        self.assertIn("--pids-limit", cmd)
        self.assertEqual(cmd[cmd.index("--user") + 1], "65534:65534")

        timeout_calls = []

        def fake_timeout(cmd, **kwargs):
            timeout_calls.append(cmd)
            if cmd[:2] == ["docker", "run"]:
                raise subprocess.TimeoutExpired(cmd=cmd, timeout=2)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        timeout_runner = DockerRunner(run_cmd=fake_timeout)
        timeout_res = timeout_runner.run(task)
        self.assertEqual(timeout_res.status, "timeout")
        self.assertEqual(len(timeout_calls), 2)
        self.assertEqual(timeout_calls[1][:3], ["docker", "rm", "-f"])

        def fake_infra(cmd, **kwargs):
            return subprocess.CompletedProcess(cmd, 125, stdout="", stderr="Cannot connect to Docker daemon")

        infra_res = DockerRunner(run_cmd=fake_infra).run(task)
        self.assertEqual(infra_res.status, "infrastructure_error")

    def test_subprocess_runner_stdin_and_function_modes(self):
        runner = SubprocessRunner()
        stdin_spec = {"mode": "stdin", "fn_name": None, "inputs": ["2 3\n", "10 5\n"], "outputs": ["5\n", "15\n"]}

        passed_res = runner.run(self._ready_task("s_pass", "a, b = map(int, input().split())\nprint(a + b)", stdin_spec))
        self.assertEqual(passed_res.status, "passed")
        self.assertEqual((passed_res.passed_tests, passed_res.total_tests), (2, 2))

        partial_res = runner.run(self._ready_task("s_wrong", "a, b = map(int, input().split())\nprint(5)", stdin_spec))
        self.assertEqual(partial_res.status, "wrong_answer")
        self.assertEqual((partial_res.passed_tests, partial_res.total_tests), (1, 2))

        err_res = runner.run(self._ready_task("s_err", "raise ZeroDivisionError('boom')", stdin_spec))
        self.assertEqual(err_res.status, "runtime_error")
        self.assertIn("ZeroDivisionError", err_res.stderr)

        timeout_res = runner.run(
            self._ready_task("s_to", "import time\ntime.sleep(5)", stdin_spec, wall_time=1)
        )
        self.assertEqual(timeout_res.status, "timeout")

        fn_spec = {"mode": "function", "fn_name": "twoSum", "inputs": [[[2, 7, 11], 9]], "outputs": [[0, 1]]}
        fn_code = (
            "class Solution:\n"
            "    def twoSum(self, nums, target):\n"
            "        for i in range(len(nums)):\n"
            "            for j in range(i + 1, len(nums)):\n"
            "                if nums[i] + nums[j] == target:\n"
            "                    return [i, j]\n"
        )
        fn_res = runner.run(self._ready_task("f_pass", fn_code, fn_spec))
        self.assertEqual(fn_res.status, "passed")
        self.assertEqual(fn_res.passed_tests, 1)

    def test_execute_sandbox_tasks_resumes_and_retries_infra_errors(self):
        spec = {"mode": "stdin", "fn_name": None, "inputs": ["1\n"], "outputs": ["1\n"]}
        with tempfile.TemporaryDirectory() as tmp:
            tasks_path = Path(tmp) / "sandbox_tasks.jsonl"
            results_path = Path(tmp) / "sandbox_results.jsonl"
            _write_jsonl(
                tasks_path,
                [
                    self._ready_task("t_done", "print(input())", spec),
                    self._ready_task("t_infra", "print(input())", spec),
                    {
                        "schema_version": 1,
                        "task_id": "t_interactive",
                        "prompt_id": "p_int",
                        "response_id": "t_interactive",
                        "language": "python",
                        "code": "print(1)",
                        "test_spec": None,
                        "limits": SandboxLimits().to_dict(),
                        "status": "requires_interactive_judge",
                    },
                ],
            )
            _write_jsonl(
                results_path,
                [
                    {"schema_version": 1, "task_id": "t_done", "status": "passed", "passed_tests": 1, "total_tests": 1},
                    {"schema_version": 1, "task_id": "t_infra", "status": "infrastructure_error"},
                ],
            )

            summary = execute_sandbox_tasks(tasks_path, results_path, runner=SubprocessRunner())
            self.assertEqual(summary["skipped_completed"], 1)
            self.assertEqual(summary["skipped_not_ready"], 1)
            self.assertEqual(summary["passed"], 1)

            records = list(read_jsonl(results_path))
            self.assertEqual([r["task_id"] for r in records], ["t_done", "t_infra", "t_infra"])
            self.assertEqual(records[-1]["status"], "passed")


class LabelingTests(unittest.TestCase):
    def test_assign_difficulty_label_thresholds(self):
        self.assertEqual(assign_difficulty_label(status="passed", wall_time_seconds=0.5, wall_time_limit=5.0), "Easy")
        self.assertEqual(assign_difficulty_label(status="passed", wall_time_seconds=2.5, wall_time_limit=5.0), "Medium")
        self.assertEqual(assign_difficulty_label(status="passed", wall_time_seconds=4.5, wall_time_limit=5.0), "Hard")
        self.assertEqual(
            assign_difficulty_label(status="wrong_answer", passed_tests=3, total_tests=5),
            "Hard",
        )
        self.assertEqual(
            assign_difficulty_label(status="wrong_answer", passed_tests=1, total_tests=5),
            "Cannot Solve",
        )
        self.assertEqual(assign_difficulty_label(status="incomplete_generation"), "Cannot Solve")
        self.assertEqual(
            assign_difficulty_label(status="passed", pass_rate=0.5, wall_time_seconds=0.5, wall_time_limit=5.0),
            "Medium",
        )

    def test_build_labeled_dataset_excludes_unevaluated_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "pilot-run"
            run_dir.mkdir()
            p_easy = "Easy prompt"
            p_hard = "Hard partial prompt"
            p_inc = "Truncated prompt"
            p_int = "Interactive problem"
            p_pend = "Pending prompt"
            p_infra = "Infra error prompt"

            prompts = [p_easy, p_hard, p_inc, p_int, p_pend, p_infra]
            _write_jsonl(
                run_dir / "responses.jsonl",
                [
                    {
                        "schema_version": 1,
                        "prompt_id": prompt_id(p),
                        "prompt": p,
                        "response_id": f"r_{i}",
                        "model": "qwen3:8b",
                        "status": "generated",
                    }
                    for i, p in enumerate(prompts)
                ],
            )
            limits = SandboxLimits(wall_time_seconds=5).to_dict()
            _write_jsonl(
                run_dir / "sandbox_tasks.jsonl",
                [
                    {"task_id": "r_0", "prompt_id": prompt_id(p_easy), "response_id": "r_0", "limits": limits, "status": "ready"},
                    {"task_id": "r_1", "prompt_id": prompt_id(p_hard), "response_id": "r_1", "limits": limits, "status": "ready"},
                    {"task_id": "r_2", "prompt_id": prompt_id(p_inc), "response_id": "r_2", "limits": limits, "status": "incomplete_generation"},
                    {"task_id": "r_3", "prompt_id": prompt_id(p_int), "response_id": "r_3", "limits": limits, "status": "requires_interactive_judge"},
                    {"task_id": "r_4", "prompt_id": prompt_id(p_pend), "response_id": "r_4", "limits": limits, "status": "pending_test_spec"},
                    {"task_id": "r_5", "prompt_id": prompt_id(p_infra), "response_id": "r_5", "limits": limits, "status": "ready"},
                ],
            )
            _write_jsonl(
                run_dir / "sandbox_results.jsonl",
                [
                    {"task_id": "r_0", "status": "passed", "passed_tests": 4, "total_tests": 4, "wall_time_seconds": 0.4},
                    {"task_id": "r_1", "status": "wrong_answer", "passed_tests": 2, "total_tests": 4, "wall_time_seconds": 1.0},
                    {"task_id": "r_5", "status": "infrastructure_error", "passed_tests": 0, "total_tests": 0, "wall_time_seconds": 0.1},
                ],
            )

            out_path = Path(tmp) / "labeled_prompts.jsonl"
            summary_path = Path(tmp) / "summary.json"
            summary = build_labeled_dataset(run_dir, out_path, summary_path=summary_path)

            self.assertEqual(summary["exported"], 3)
            self.assertEqual(summary["excluded_unevaluated"], 3)
            self.assertEqual(summary["class_distribution"]["Easy"], 1)
            self.assertEqual(summary["class_distribution"]["Hard"], 1)
            self.assertEqual(summary["class_distribution"]["Cannot Solve"], 1)

            rows = list(read_jsonl(out_path))
            labels = {row["prompt"]: (row["difficulty"], row["label_id"]) for row in rows}
            self.assertEqual(labels[p_easy], ("Easy", LABEL_TO_ID["Easy"]))
            self.assertEqual(labels[p_hard], ("Hard", LABEL_TO_ID["Hard"]))
            self.assertEqual(labels[p_inc], ("Cannot Solve", LABEL_TO_ID["Cannot Solve"]))
            self.assertTrue(summary_path.exists())


if __name__ == "__main__":
    unittest.main()

