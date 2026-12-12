# Changelog

## Unreleased

- Fixed uninstall before the first startup: the installed launcher can be
  removed without Docker when its managed checkout is absent; purge still
  requires confirmation and leaves any Docker resources untouched.
- Added a CPU Docker Compose deployment, localhost frontend and neural readiness endpoint.
- Added an installable `predictor` launcher with fast-forward updates, isolated Compose lifecycle, cache preservation and guarded uninstall/purge.
- Added a reusable opt-in post-training threshold policy; original argmax remains the default.
- Added a Spanish user manual, technical manual, current architecture and recorded diagnostic reports.

### Known limitations

- The original training partition and exact Jina training revision are unavailable; independence from original model training cannot be verified for threshold evaluation.
- Short prompts exhibit a distribution shift. The tuned policy showed inconclusive evaluation improvement; confidence is not calibrated or a Llama success probability.
- Linux, administrator-assisted installation, and automated screenshot capture remain unverified in this validation environment.

No release tag or repository version convention was found; the API reports version 0.1.0. This changelog intentionally uses an Unreleased heading rather than inventing a release version or date.
