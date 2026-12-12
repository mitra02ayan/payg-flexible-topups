#!/usr/bin/env bash
# Build the simulated PAYG warehouse from the companion project, pinned to an exact commit so results never drift.
set -euo pipefail

REPO="https://github.com/mitra02ayan/payg-experimentation-platform.git"
REF="${COMPANION_REF:-9ab2e601502bc947ee816f14a609ede47b719a5d}"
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
