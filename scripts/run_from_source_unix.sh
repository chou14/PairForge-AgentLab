#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
PYTHONPATH=src python -m pairforge_lab "$@"
