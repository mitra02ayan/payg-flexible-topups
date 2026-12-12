#!/usr/bin/env bash
# Build the simulated PAYG warehouse from the companion project, pinned to an exact commit so results never drift.
set -euo pipefail

REPO="https://github.com/mitra02ayan/payg-experimentation-platform.git"
REF="${COMPANION_REF:-92a9d46675a4f6d6c556837e03a011c82db65d3f}"
DIR="vendor/payg-experimentation-platform"

if [ ! -d "$DIR/.git" ]; then
  git clone --quiet "$REPO" "$DIR"
fi
git -C "$DIR" fetch --quiet origin
git -C "$DIR" checkout --quiet "$REF"
echo "companion project at $(git -C "$DIR" rev-parse --short HEAD)"

# Simulate, build and test the dbt warehouse, then run the experiment analysis (EXP-02 is the starting point here).
make -C "$DIR" simulate dbt analyze
echo "warehouse ready: $DIR/data/warehouse.duckdb"
