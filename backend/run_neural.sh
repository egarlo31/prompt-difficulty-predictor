#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export HF_HOME="${HF_HOME:-$PWD/modeling/.cache/huggingface}"
export PDP_PREDICTOR=neural
exec modeling/.venv/bin/python -m uvicorn backend.main:app "$@"
