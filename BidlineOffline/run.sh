#!/usr/bin/env sh
# macOS / Linux: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt, then ./run.sh
cd "$(dirname "$0")" && exec .venv/bin/python app/server.py "$@"
