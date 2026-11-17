"""Join prepared sandbox tasks to TACO ground-truth tests and compare outputs."""
from collections import Counter
import json
import math
from pathlib import Path
import sys
import tempfile

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

from modeling.src.data.prompt_io import prompt_id, read_jsonl


def iter_taco_rows(raw_dir: Path | str, splits=("train", "test")):
    """Yield (split, idx, question, input_output) from local TACO Arrow shards."""
    import pyarrow as pa

    root = Path(raw_dir)
    for split in splits:
        files = sorted((root / split).glob("*.arrow"))
        if not files:
            raise FileNotFoundError(f"No Arrow shards in {root / split}")
        idx = 0
        for path in files:
            with pa.memory_map(str(path), "r") as source:
                reader = pa.ipc.open_stream(source)
                for col in ("question", "input_output"):
                    if col not in reader.schema.names:
                        raise ValueError(f"Missing {col} column: {path}")
                q_col = reader.schema.get_field_index("question")
                io_col = reader.schema.get_field_index("input_output")
                for batch in reader:
                    questions = batch.column(q_col).to_pylist()
                    ios = batch.column(io_col).to_pylist()
                    for question, raw_io in zip(questions, ios):
                        yield (split, idx, question, raw_io)
                        idx += 1


def parse_test_spec(
    raw_io: str | dict | None,
    *,
    split: str,
    idx: int,
    dataset: str = "TACO",
) -> tuple[dict | None, str | None]:
    """Parse a TACO input_output entry into a structured test specification."""
    if raw_io is None or (isinstance(raw_io, str) and not raw_io.strip()):
        return None, "missing_tests"

    if isinstance(raw_io, str):
        try:
            io = json.loads(raw_io)
        except (json.JSONDecodeError, TypeError, ValueError):
            return None, "malformed_tests"
    elif isinstance(raw_io, dict):
        io = raw_io
    else:
        return None, "malformed_tests"

    if not isinstance(io, dict):
        return None, "malformed_tests"

    ins = io.get("inputs")
    outs = io.get("outputs")
    if not ins or not outs:
        return None, "missing_tests"
    if not isinstance(ins, list) or not isinstance(outs, list) or len(ins) != len(outs):
        return None, "malformed_tests"

    raw_fn = io.get("fn_name")
    mode = "function" if isinstance(raw_fn, str) and raw_fn.strip() else "stdin"
    spec = {
        "dataset": dataset,
        "split": split,
        "idx": idx,
        "mode": mode,
        "fn_name": raw_fn.strip() if mode == "function" else None,
        "inputs": ins,
        "outputs": outs,
    }
    return spec, None


def _unpack_row(row):
    if isinstance(row, dict):
        return row["split"], row["idx"], row.get("question"), row.get("input_output")
    return row


def index_taco_test_specs(source, splits=("train", "test")) -> dict[str, dict]:
    """Index TACO test specs by prompt_id, flagging duplicate prompts as ambiguous."""
    rows = iter_taco_rows(source, splits=splits) if isinstance(source, (str, Path)) else source
    index: dict[str, dict] = {}
    for row in rows:
        split, idx, question, raw_io = _unpack_row(row)
        if not isinstance(question, str) or not question.strip():
            continue
        pid = prompt_id(question)
        match = {"split": split, "idx": idx}

        if pid in index:
            entry = index[pid]
            if entry["status"] == "ambiguous_test_spec":
                entry["matches"].append(match)
            else:
                index[pid] = {
                    "status": "ambiguous_test_spec",
                    "spec": None,
                    "matches": [entry["match"], match],
                }
            continue

        spec, reason = parse_test_spec(raw_io, split=split, idx=idx)
        if spec is not None:
            index[pid] = {"status": "ready", "spec": spec, "match": match}
        else:
            index[pid] = {
                "status": "invalid_test_spec",
                "spec": None,
                "reason": reason,
                "match": match,
            }

    for entry in index.values():
        entry.pop("match", None)
    return index


def attach_test_specs(
    tasks_path: Path | str,
    source,
    *,
    output_path: Path | str | None = None,
    splits=("train", "test"),
) -> dict:
    """Attach TACO test specifications to pending_test_spec tasks atomically."""
    tasks_path = Path(tasks_path)
    dest = Path(output_path) if output_path is not None else tasks_path
    dest.parent.mkdir(parents=True, exist_ok=True)

    index = index_taco_test_specs(source, splits=splits)
    counts = Counter()
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dest.parent,
            delete=False,
            suffix=".tmp",
        ) as stream:
            temporary = Path(stream.name)
            for task in read_jsonl(tasks_path):
                updated = dict(task)
                if updated.get("status") == "pending_test_spec":
                    entry = index.get(updated.get("prompt_id"))
                    if entry is None:
                        updated["status"] = "missing_test_spec"
                    elif entry["status"] == "ready":
                        updated["test_spec"] = entry["spec"]
                        updated["status"] = "ready"
                    else:
                        updated["status"] = entry["status"]
                        updated["test_spec"] = None
                counts[updated.get("status", "unknown")] += 1
                stream.write(json.dumps(updated, ensure_ascii=False) + "\n")
        temporary.replace(dest)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {**counts, "tasks_path": str(dest)}


def _normalize_stdin(value) -> str:
    if isinstance(value, list):
        text = "\n".join(str(item) for item in value)
    elif value is None:
        text = ""
    else:
        text = str(value)
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def _deep_equal(actual, expected, *, float_tol: float) -> bool:
    if isinstance(actual, bool) or isinstance(expected, bool):
        return isinstance(actual, bool) and isinstance(expected, bool) and actual == expected
    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        if math.isnan(actual) and math.isnan(expected):
            return True
        return math.isclose(float(actual), float(expected), rel_tol=float_tol, abs_tol=float_tol)
    if isinstance(actual, (list, tuple)) and isinstance(expected, (list, tuple)):
        return len(actual) == len(expected) and all(
            _deep_equal(a, b, float_tol=float_tol) for a, b in zip(actual, expected)
        )
    if isinstance(actual, dict) and isinstance(expected, dict):
        if actual.keys() != expected.keys():
            return False
        return all(_deep_equal(actual[k], expected[k], float_tol=float_tol) for k in actual)
    return actual == expected


def compare_outputs(actual, expected, *, mode: str = "stdin", float_tol: float = 1e-6) -> bool:
    """Compare execution output against expected TACO test output."""
    if mode == "function":
        return _deep_equal(actual, expected, float_tol=float_tol)

    norm_actual = _normalize_stdin(actual)
    norm_expected = _normalize_stdin(expected)
    if norm_actual == norm_expected:
        return True

    tokens_a = norm_actual.split()
    tokens_e = norm_expected.split()
    if not tokens_a or len(tokens_a) != len(tokens_e):
        return False
    try:
        nums_a = [float(tok) for tok in tokens_a]
        nums_e = [float(tok) for tok in tokens_e]
    except ValueError:
        return False
    return all(
        math.isfinite(a) and math.isfinite(e) and math.isclose(a, e, rel_tol=float_tol, abs_tol=float_tol)
        for a, e in zip(nums_a, nums_e)
    )

