#!/usr/bin/env sh
set -eu

cd "$(dirname "$0")/.."

PYTHON_BIN="${PYTHON_BIN:-python3}"
if [ -x ".venv/bin/python" ]; then
	PYTHON_BIN=".venv/bin/python"
fi

NAME="${NAME:-Alexandre Casin}" \
SUBJECT_TYPE="${SUBJECT_TYPE:-person}" \
COMPANY_NAME="${COMPANY_NAME:-}" \
PERSON_TYPE="${PERSON_TYPE:-employee}" \
MEETING_PURPOSE="${MEETING_PURPOSE:-Build a confidence-scored profile for ADGM meeting preparation}" \
OUTPUT_DIR="${OUTPUT_DIR:-output}" \
"$PYTHON_BIN" scripts/run_example.py