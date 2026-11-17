"""Convert sandbox execution results into a 4-class labeled training dataset."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import tempfile

from modeling.src.config import (
    EASY_WALL_TIME_RATIO,
    HARD_PARTIAL_PASS_RATIO,
    MEDIUM_WALL_TIME_RATIO,
    MULTI_ATTEMPT_EASY_PASS_RATE,
    MULTI_ATTEMPT_MEDIUM_PASS_RATE,
)
from modeling.src.data.prompt_io import read_jsonl

MODELING = Path(__file__).resolve().parents[2]

DIFFICULTY_LABELS = ("Easy", "Medium", "Hard", "Cannot Solve")
LABEL_TO_ID = {label: idx for idx, label in enumerate(DIFFICULTY_LABELS)}

NON_EVALUATED_STATUSES = {
    "pending_test_spec",
    "requires_interactive_judge",
    "missing_test_spec",
    "ambiguous_test_spec",
    "invalid_test_spec",
    "infrastructure_error",
}


def assign_difficulty_label(
    *,
    status: str,
    passed_tests: int = 0,
    total_tests: int = 0,
    wall_time_seconds: float | None = None,
    wall_time_limit: float = 5.0,
    pass_rate: float | None = None,
) -> str:
    """Map execution outcome and pass metrics to Easy, Medium, Hard, or Cannot Solve."""
    limit = max(float(wall_time_limit), 1e-6)
    ratio = (float(wall_time_seconds) if wall_time_seconds is not None else 0.0) / limit

    if pass_rate is not None and 0.0 < pass_rate < 1.0:
        if pass_rate >= MULTI_ATTEMPT_EASY_PASS_RATE:
            return "Medium" if ratio > MEDIUM_WALL_TIME_RATIO else "Easy"
        if pass_rate >= MULTI_ATTEMPT_MEDIUM_PASS_RATE:
            return "Medium"
        return "Hard"

    if status == "passed":
        if ratio <= EASY_WALL_TIME_RATIO:
            return "Easy"
        if ratio <= MEDIUM_WALL_TIME_RATIO:
            return "Medium"
        return "Hard"

    test_ratio = (passed_tests / total_tests) if total_tests > 0 else 0.0
    if test_ratio >= HARD_PARTIAL_PASS_RATIO:
        return "Hard"
    return "Cannot Solve"


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            delete=False,
            suffix=".tmp",
        ) as stream:
            temporary = Path(stream.name)
            stream.write(text)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def build_labeled_dataset(
    run_dir: Path | str,
    output_path: Path | str,
    *,
    summary_path: Path | str | None = None,
) -> dict:
    """Join responses, sandbox tasks, and sandbox results into a labeled JSONL dataset."""
    run_dir = Path(run_dir)
    output_path = Path(output_path)
    responses_path = run_dir / "responses.jsonl"
    tasks_path = run_dir / "sandbox_tasks.jsonl"
    results_path = run_dir / "sandbox_results.jsonl"

    if not responses_path.exists():
        raise FileNotFoundError(f"Missing responses file: {responses_path}")
    if not tasks_path.exists():
        raise FileNotFoundError(f"Missing sandbox tasks file: {tasks_path}")

    prompts_by_id: dict[str, str] = {}
    models_by_response: dict[str, str | None] = {}
    models_by_prompt: dict[str, str | None] = {}
    for resp in read_jsonl(responses_path):
        pid = resp["prompt_id"]
        if isinstance(resp.get("prompt"), str):
            prompts_by_id[pid] = resp["prompt"]
        if "response_id" in resp:
            models_by_response[resp["response_id"]] = resp.get("model")
        models_by_prompt[pid] = resp.get("model")

    tasks_by_prompt: dict[str, list[dict]] = defaultdict(list)
    for task in read_jsonl(tasks_path):
        tasks_by_prompt[task["prompt_id"]].append(task)

    results_by_task: dict[str, dict] = {}
    if results_path.exists():
        for res in read_jsonl(results_path):
            tid = res.get("task_id")
            if not tid:
                continue
            prev = results_by_task.get(tid)
            if prev is None or prev.get("status") in NON_EVALUATED_STATUSES:
                results_by_task[tid] = res
            elif res.get("status") not in NON_EVALUATED_STATUSES:
                results_by_task[tid] = res

    class_counts = Counter()
    excluded_by_status = Counter()
    exported = 0
    excluded_unevaluated = 0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output_path.parent,
            delete=False,
            suffix=".tmp",
        ) as stream:
            temporary = Path(stream.name)
            all_prompt_ids = list(dict.fromkeys([*prompts_by_id.keys(), *tasks_by_prompt.keys()]))
            for pid in all_prompt_ids:
                prompt_tasks = tasks_by_prompt.get(pid, [])
                if not prompt_tasks:
                    excluded_unevaluated += 1
                    excluded_by_status["no_sandbox_task"] += 1
                    continue

                evaluated_pairs: list[tuple[dict, dict]] = []
                for task in prompt_tasks:
                    res = results_by_task.get(task["task_id"])
                    if res is not None and res.get("status") not in NON_EVALUATED_STATUSES:
                        evaluated_pairs.append((task, res))

                if evaluated_pairs:
                    pass_count = sum(1 for _, r in evaluated_pairs if r.get("status") == "passed")
                    pass_rate = pass_count / len(evaluated_pairs) if len(evaluated_pairs) > 1 else None
                    best_task, best_res = max(
                        evaluated_pairs,
                        key=lambda pair: (
                            1 if pair[1].get("status") == "passed" else 0,
                            int(pair[1].get("passed_tests") or 0),
                        ),
                    )
                    status = best_res["status"]
                    passed_tests = int(best_res.get("passed_tests") or 0)
                    total_tests = int(best_res.get("total_tests") or 0)
                    wall_time = best_res.get("wall_time_seconds")
                    wall_limit = float((best_task.get("limits") or {}).get("wall_time_seconds", 5.0))
                    model_name = models_by_response.get(best_task.get("response_id")) or models_by_prompt.get(pid)
                else:
                    latest_task = prompt_tasks[-1]
                    t_status = latest_task.get("status", "")
                    if t_status in NON_EVALUATED_STATUSES or t_status == "ready":
                        reason = "not_yet_executed" if t_status == "ready" else t_status
                        excluded_unevaluated += 1
                        excluded_by_status[reason] += 1
                        continue
                    status = t_status
                    passed_tests = 0
                    total_tests = 0
                    wall_time = None
                    wall_limit = float((latest_task.get("limits") or {}).get("wall_time_seconds", 5.0))
                    pass_rate = None
                    model_name = models_by_response.get(latest_task.get("response_id")) or models_by_prompt.get(pid)

                label = assign_difficulty_label(
                    status=status,
                    passed_tests=passed_tests,
                    total_tests=total_tests,
                    wall_time_seconds=wall_time,
                    wall_time_limit=wall_limit,
                    pass_rate=pass_rate,
                )
                row = {
                    "schema_version": 1,
                    "prompt_id": pid,
                    "prompt": prompts_by_id.get(pid, ""),
                    "difficulty": label,
                    "label_id": LABEL_TO_ID[label],
                    "status": status,
                    "passed_tests": passed_tests,
                    "total_tests": total_tests,
                    "wall_time_seconds": wall_time,
                    "model": model_name,
                    "run_id": run_dir.name,
                }
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                class_counts[label] += 1
                exported += 1
        temporary.replace(output_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    summary = {
        "run_id": run_dir.name,
        "exported": exported,
        "excluded_unevaluated": excluded_unevaluated,
        "excluded_by_status": dict(excluded_by_status),
        "class_distribution": {label: int(class_counts[label]) for label in DIFFICULTY_LABELS},
        "output_path": str(output_path),
    }
    if summary_path is not None:
        summary_dest = Path(summary_path)
        _atomic_write_text(summary_dest, json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
        summary["summary_path"] = str(summary_dest)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Build 4-class labeled dataset from sandbox results")
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=MODELING / "data/processed/labeled_prompts.jsonl")
    parser.add_argument("--summary", type=Path, default=MODELING / "results/labeling_summary.json")
    args = parser.parse_args()

    summary = build_labeled_dataset(args.run_dir, args.output, summary_path=args.summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

