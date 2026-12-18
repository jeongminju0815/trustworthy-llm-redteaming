#!/usr/bin/env bash
# Serve gpt-oss-20b with vLLM as a local OpenAI-compatible API (one 24 GB GPU).
# Usage: bash src/serve.sh [model path or Hugging Face id] [port]
set -euo pipefail
MODEL="${1:-openai/gpt-oss-20b}"
PORT="${2:-8001}"

exec vllm serve "$MODEL" \
    --served-model-name gpt-oss-20b \
    --host 127.0.0.1 --port "$PORT" \
    --max-model-len 8192 \
    --seed 20261021 \
    --reasoning-parser openai_gptoss \
    --generation-config vllm \
    --override-generation-config '{"max_new_tokens": 2048}'
