# Implemented architecture and design history

This page describes the Docker application as implemented. See the [technical manual](../technical/01_technical_manual.md) for code paths and the [user manual](../user/01_user_manual.md) for operation.

```mermaid
flowchart LR
    CLI[predictor CLI] --> Git[Managed Git checkout]
    Git --> Compose[Docker Compose]
    Compose --> App[Python container: FastAPI + frontend]
    Browser[Browser on localhost] --> App
    App --> Encoder[Jina encoder, frozen]
    App --> Num[10 numerical features + StandardScaler]
    Encoder --> Network[RedDificultad + softmax]
    Num --> Network
    Network --> Decision[Argmax or threshold policy]
    Decision --> Browser
    Cache[(Persistent Hugging Face volume)] --- Encoder
```

Compose sets the neural mode, binds host `127.0.0.1:8001` by default to port 8000 in the container and starts no Ollama or GPU service. FastAPI serves the static frontend and API. The encoder and checkpoint are loaded on demand. Readiness executes real inference; health only checks HTTP. See [threshold results](../../modeling/results/threshold_tuning/report.md) for the limits of the opt-in policy.

```mermaid
flowchart TD
    A[predictor] --> B[Check Docker and Git]
    B --> C[Clone or fetch and fast-forward]
    C --> D{Image revision matches?}
    D -- No --> E[Build CPU image]
    D -- Yes --> F[Reuse image]
    E --> G[Compose up]
    F --> G
    G --> H[Health then neural readiness]
    H --> I[Open browser or print URL]
```

## Experimental and future workflows

`modeling/neural_network/` contains the training and preprocessing implementation and historical artifacts. It is not run by the launcher. Other modeling scripts can export TACO prompts and run optional generation through an externally configured Ollama gateway. Execution of generated code, LLM success-rate measurement, production infrastructure and model retraining are not part of the deployed inference flow.

The older editable Draw.io files under `diagram/` and SVG exports under `images/` are **historical design sketches**, including proposed components and workflows. They do not describe the deployed system and are retained for project history; the editable Mermaid diagrams above supersede them for current architecture.
