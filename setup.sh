#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m lexvera setup
.venv/bin/python -m lexvera demo
.venv/bin/python -m lexvera ingest-official
echo 'Open http://127.0.0.1:8765'
exec .venv/bin/python -m lexvera serve
