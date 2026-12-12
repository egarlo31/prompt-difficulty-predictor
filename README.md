# Prompt Difficulty Predictor

A FastAPI application and frontend for classifying programming problems using a
neural network trained on TACO difficulty labels. The model does **not** predict
or validate Llama's success rate.

## Install the `predictor` command

Requirements: macOS or Linux, Git, Docker with Docker Compose, `curl`, several
GB of free RAM and disk, and Internet access for installation and the first
Jina encoder download. Start Docker Desktop or the Docker daemon first.

Review the repository and installer, then install without administrator rights:

```bash
git clone https://github.com/egarlo31/prompt-difficulty-predictor.git
cd prompt-difficulty-predictor
cat install.sh
cat bin/predictor
./install.sh
```

If the installer reports that `~/.local/bin` is missing from `PATH`, follow the
printed instructions and restart the shell. Then, from any directory:

```bash
predictor
```

The command manages a separate checkout at
`~/.local/share/prompt-difficulty-predictor`, fetches updates using a
fast-forward-only merge, starts Docker Compose, and verifies real neural
inference before opening `http://localhost:8001/`. The first launch may take
several minutes to build the image and download Jina. Docker stores the encoder
in a persistent named volume; stopping or restarting retains it.

```bash
predictor start     # update, start, check readiness, and open the browser
predictor update    # update, build if needed, start, and check readiness
predictor stop      # stop only this launcher's application
predictor restart   # stop and start again
predictor status
predictor logs
predictor --help
```

The launcher refuses to update a checkout with local changes, a different
origin, no upstream, or a non-fast-forward branch. Resolve the Git state yourself;
it never resets your files. Git uses your existing authentication settings.
It checks for updates on each start, so startup requires Git remote access even
when the model is cached. The launcher uses an isolated Compose project name;
it does not stop services from another project.
To update the installed launcher itself after a repository update, review and
rerun `~/.local/share/prompt-difficulty-predictor/install.sh` (or use your
custom `PDP_REPO_DIR`). The launcher does not overwrite itself automatically.

If port 8001 is in use, use a different localhost-only port consistently across
commands, for example:

```bash
PDP_PORT=8002 predictor
PDP_PORT=8002 predictor status
```

Other settings: `PDP_REPO_DIR` selects the managed checkout, `PDP_REPO_URL`
selects a compatible Git source, `PDP_READY_TIMEOUT` sets the readiness timeout
in seconds (default 900), and `PDP_BIN_DIR` changes the installer destination.
The neural predictor is mandatory in Compose. Set `PDP_DECISION_POLICY=threshold`
to opt into the tuned rule; the default `argmax` is retained because the tuned
rule did not show a conclusive evaluation improvement. Confidence is the selected
class's original uncalibrated softmax value. Ollama and a GPU are not required.

The launcher verifies `/api/v1/ready`, which runs a real neural prediction;
`/api/v1/health` only checks that the API is responding. In headless Linux,
the launcher prints the URL without trying to open a browser. See
[backend/README.md](backend/README.md) for local Python usage and
[the threshold report](modeling/results/threshold_tuning/report.md) for its limits.
