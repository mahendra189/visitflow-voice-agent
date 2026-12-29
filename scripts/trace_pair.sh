#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${LANGSMITH_API_KEY:?Set a LangSmith API key privately in your shell}"
uv run python -m src.main --case success_hindi --model qwen3.5:2b --trace --output artifacts/trace-success-local.json
uv run python -m src.main --case 03_contradiction --model shramii-intentionally-missing-model --trace --output artifacts/trace-failed-local.json
