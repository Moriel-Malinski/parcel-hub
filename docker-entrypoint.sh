#!/bin/sh
set -e
cd /app
pip install -q --disable-pip-version-check --root-user-action=ignore -r requirements.txt || true
exec python run.py --host 0.0.0.0 --port 8787 --no-browser "$@"
