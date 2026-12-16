#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
export PYTHONPATH="$PWD"
exec python3 -u examples/postgres/demo.py "${MODEL_PATH:-.scratch/qwen.gguf}" "$@"
