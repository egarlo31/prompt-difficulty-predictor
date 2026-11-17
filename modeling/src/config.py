"""Centralized tunable configuration for LLM generation, sandbox limits, and difficulty labeling."""

# --- LLM Generation (Ollama) ---
DEFAULT_MODEL = "llama3.1:8b"
DEFAULT_HOST = "http://localhost:11434"
DEFAULT_LIMIT = 50
DEFAULT_OLLAMA_OPTIONS = {
    "temperature": 0.0,
    "top_p": 1.0,
    "seed": 42,
    "num_ctx": 4096,
    "num_predict": 1024,
}

# --- Sandbox Execution ---
DOCKER_IMAGE = "python:3.12-slim"
SANDBOX_WALL_TIME_SECONDS = 5
SANDBOX_MEMORY_MB = 256
SANDBOX_CPU_COUNT = 1
SANDBOX_PROCESS_COUNT = 32
SANDBOX_OUTPUT_BYTES = 65536

# --- Difficulty Labeling Thresholds ---
EASY_WALL_TIME_RATIO = 0.35
MEDIUM_WALL_TIME_RATIO = 0.75
HARD_PARTIAL_PASS_RATIO = 0.50
MULTI_ATTEMPT_EASY_PASS_RATE = 0.75
MULTI_ATTEMPT_MEDIUM_PASS_RATE = 0.40

