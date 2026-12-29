#!/usr/bin/env bash
# Run only deterministic tests with synthetic inputs, without live API calls.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
for test in hexagon handoff images live progress control workers recovery distributed node_lab buttons recovery_web; do
    echo ">>> $test"
    python "tests/test_${test}.py"
done
docker compose -f deploy/recovery/compose.yaml config -q
python reports/build.py
git diff --exit-code HEAD -- reports/index.html reports/snapshot.js
