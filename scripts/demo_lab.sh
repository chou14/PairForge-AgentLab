#!/usr/bin/env sh
set -eu
WORKSPACE="${1:-./pairforge-lab-demo-workspace}"
PYTHONPATH=src python -m pairforge_lab --workspace "$WORKSPACE" demo
echo "Open $WORKSPACE/.pairforge-lab/initiatives/*/COCKPIT.md"
