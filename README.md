# Prompt Difficulty Predictor

A research prototype that classifies programming-problem statements using TACO difficulty labels. Its objective is to explore prompt difficulty; the current neural checkpoint does **not** estimate or validate Llama success rates.

The application provides a Spanish web interface, a FastAPI API, Jina embeddings, ten numerical features, a trained hybrid PyTorch network, and optional post-training decision thresholds. Docker Compose runs inference on CPU. The `predictor` command manages installation, updates, readiness and removal.

```mermaid
flowchart LR
    CLI[predictor] --> Compose[Docker Compose]
    Browser --> API[FastAPI + frontend]
    Compose --> API
    API --> Jina[Jina encoder]
    API --> Features[Numerical features + scaler]
    Jina --> Model[Neural network + decision policy]
    Features --> Model
    Model --> Browser
```

## Requirements

macOS or Linux; Git; Docker with the Compose plugin; `curl`; Internet for clone, image build and first Jina download; and several GB of RAM and disk. These are practical estimates, not measured minimums. No host Python, PyTorch, Ollama, NVIDIA driver or GPU is required. macOS/Docker Desktop has been tested; Linux remains to be verified.

## Quick installation

On a clean computer, start Docker, then review the repository and installer before executing it:

```bash
git clone https://github.com/egarlo31/prompt-difficulty-predictor.git
cd prompt-difficulty-predictor
cat install.sh
cat bin/predictor
./install.sh
predictor --help
```

The installer prefers writable directories already on `PATH`, including user-local and standard Homebrew or `/usr/local/bin` locations where available. It requests administrator access only when the chosen destination needs it. Set `PDP_BIN_DIR` to choose a directory. It never changes shell configuration. If no suitable directory is on `PATH`, follow its printed temporary PATH instruction or invoke the command by full path.

## Quick start

```bash
predictor
```

The command clones or fast-forwards a separate managed checkout, builds as needed, starts the service, performs an actual neural readiness check and opens <http://localhost:8001/>. First startup can take several minutes while Jina downloads. The Hugging Face cache is retained in a project-specific Docker volume.

| Command | Effect |
|---|---|
| `predictor` or `predictor start` | Update, start, verify and open the interface. |
| `predictor stop` | Stop the managed service and preserve data. |
| `predictor restart` | Stop, update and start. |
| `predictor update` | Update and start, without opening the browser. |
| `predictor status` / `predictor logs` | Show containers / follow logs. |
| `predictor uninstall` | Remove managed containers and the installed command; preserve checkout, image and cache. |
| `predictor uninstall --purge` | After confirmation, also remove the clean managed checkout and its cache; remove its image only if unused. |
| `predictor --help` | Show options. |

For a port conflict use `PDP_PORT=8002 predictor`. Compose binds localhost only. `PDP_DECISION_POLICY=threshold predictor` opts into the experimental threshold policy; `argmax` is the default. Keep custom environment settings when invoking lifecycle commands. See the [user manual](docs/user/01_user_manual.md) for other configuration and troubleshooting.

## Updates and removal

Each start fetches the Git remote and allows only fast-forward updates; local changes are never reset. Updating the application does not update the installed launcher automatically: review and rerun the managed checkout's `install.sh` to update it. Standard uninstallation retains model files and cache. Purge requires typing `yes`, refuses dirty or unowned checkouts and volumes used by unrelated containers, and never intentionally removes the original development checkout. Older managed checkouts created before ownership markers must be reviewed manually; they are not automatically purged.

If the managed checkout does not exist, either uninstall command can remove the
installed launcher without Docker; `--purge` still asks for confirmation. No
Docker resources are inspected or removed in this case. If a checkout was
previously deleted independently, any remaining containers, images or volumes
must be reviewed separately.

## Direct Docker alternative

From this repository checkout:

```bash
docker compose up --build
# another terminal:
docker compose logs -f
# stop and remove containers, preserving cache:
docker compose down
```

The frontend is at <http://localhost:8001/>, API docs at <http://localhost:8001/docs>, health at `/api/v1/health` and neural readiness at `/api/v1/ready`. The direct Compose project is separate from the launcher-managed project; they cannot use the same host port simultaneously.

## Documentation and results

- [Manual de usuario en español](docs/user/01_user_manual.md)
- [Technical manual](docs/technical/01_technical_manual.md) and [architecture](docs/architecture/01_architecture_overview.md)
- [Neural audit](modeling/results/diagnostics/report.md) and [threshold tuning results](modeling/results/threshold_tuning/report.md)
- [Changelog](CHANGELOG.md) and [release description](docs/technical/release_description.md)

## Known limitations

The original model's exact training partition and Jina training revision are unavailable. Short prompts differ markedly from full TACO statements; the classifier often labeled short probes Easy. Threshold tuning showed an inconclusive evaluation gain, so it is opt-in. Softmax values are not calibrated correctness probabilities, and `Cannot Solve` maps to TACO VERY_HARD, not LLM incapacity. The launcher fetches Git on every start, so cached model files alone do not make the launcher offline. See the manuals for safeguards and limitations.
