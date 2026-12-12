# Draft GitHub release description

**Status: unreleased; no version or publication date assigned.**

Prompt Difficulty Predictor packages the existing TACO difficulty classifier as a CPU Docker application with a web frontend, FastAPI service and an installable `predictor` launcher. The launcher supports updates, readiness checks and guarded uninstall; the default prediction policy remains argmax, with experimental relative thresholds available as an option.

Start with the [repository README](../../README.md) and [Spanish user manual](../user/01_user_manual.md). Read the [technical manual](01_technical_manual.md) and [threshold results](../../modeling/results/threshold_tuning/report.md) before interpreting results.

The model classifies TACO difficulty labels, not Llama success. Its original training partition is unavailable, short prompts exhibit distribution shift, and threshold tuning did not show a conclusive improvement. Softmax confidence is not calibrated. Linux and administrator-assisted installation need further validation.
