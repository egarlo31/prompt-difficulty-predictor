"""Select a class using original probabilities and optional relative thresholds."""

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=8)
def _load_thresholds(config_path, checkpoint_path, classes):
    with open(config_path, encoding="utf-8") as stream:
        config = json.load(stream)
    checkpoint_hash = hashlib.sha256(Path(checkpoint_path).read_bytes()).hexdigest()
    if config.get("checkpoint_sha256") != checkpoint_hash:
        raise ValueError("Threshold configuration does not match the model checkpoint")
    values = config["thresholds"]
    if set(values) != set(classes):
        raise ValueError("Threshold configuration classes do not match the model")
    thresholds = tuple(float(values[name]) for name in classes)
    if any(not math.isfinite(value) or value <= 0 for value in thresholds):
        raise ValueError("Class thresholds must be finite and strictly positive")
    return thresholds


def select_class(probabilities, classes, policy, *, checkpoint_path, config_path):
    """Return the selected index; probabilities themselves are never modified."""
    if len(probabilities) != len(classes) or not classes:
        raise ValueError("Probability and class counts differ")
    if policy == "argmax":
        thresholds = (1.0,) * len(classes)
    elif policy == "threshold":
        thresholds = _load_thresholds(str(config_path), str(checkpoint_path), tuple(classes))
    else:
        raise ValueError(f"Unknown PDP_DECISION_POLICY: {policy}")
    return max(range(len(classes)), key=lambda i: float(probabilities[i]) / thresholds[i])
