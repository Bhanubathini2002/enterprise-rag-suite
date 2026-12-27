#!/usr/bin/env bash
# Deploy the public demo to a Hugging Face Docker Space.
# NOTE (2026-12-27): HF returns 402 for new Docker Spaces on free cpu-basic
# (PRO required). This script works unchanged once the account has PRO or
# HF policy changes. Demo mode: synthetic data, no API keys.
set -euo pipefail
SPACE="${1:-bhanubathini2002/enterprise-rag-suite}"
STAGE="$(mktemp -d)"
git archive HEAD | tar -x -C "$STAGE"
rm -rf "$STAGE/.github"
python3 - "$STAGE" <<'PY'
import pathlib, sys
stage = pathlib.Path(sys.argv[1])
front = """---
title: Enterprise RAG Suite
emoji: "\\U0001F50D"
colorFrom: blue
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: 10 enterprise RAG projects on one production platform
---

"""
readme = stage / "README.md"
readme.write_text(front + readme.read_text())
d = stage / "Dockerfile"
s = d.read_text().replace("EXPOSE 8000", "ENV DEMO_MODE=1 PORT=7860\nEXPOSE 7860")
d.write_text(s.replace("http://localhost:8000/health", "http://localhost:7860/health"))
PY
hf repos create "$SPACE" --type space --sdk docker --public --exist-ok
hf upload "$SPACE" "$STAGE" . --type space
echo "Space: https://huggingface.co/spaces/$SPACE"
