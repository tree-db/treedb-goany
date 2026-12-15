#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export GOWORK=off PYTHONDONTWRITEBYTECODE=1
for tool in python3 git tar make go g++ rustc node; do
  command -v "$tool" >/dev/null || { echo "Missing required tool $tool" >&2; exit 1; }
done
python3 -m unittest discover -s scripts
exec python3 scripts/qualify.py "$@"
