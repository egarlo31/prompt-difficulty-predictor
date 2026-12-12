# Current project scope

The application serves an HTML/CSS/JavaScript frontend and a FastAPI neural prediction service. Docker Compose runs the CPU model with a persistent Jina cache; the `predictor` launcher manages a separate checkout and service. The API also retains a heuristic mode for local experiments, but Compose uses neural mode. The frontend shows an error if the API fails; it does not perform local fallback inference.

Data preparation, neural training scripts and optional external Ollama generation experiments are separate workflows. The application does not run a sandbox, test generated code, or provide validated LLM success rates. Training membership, historical partition indices and exact Jina training revision are unavailable. See [architecture](../architecture/01_architecture_overview.md) and [technical documentation](../technical/01_technical_manual.md).
