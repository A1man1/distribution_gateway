#!/bin/bash

set -e

# Harbor runs this script from the test environment.
# All runtime dependencies must already be installed in the task image.
# Do NOT install packages or access the internet here.
echo "[tests] Starting Release Publisher verifier..."

echo "[tests] Python version:"
python3 --version

echo "[tests] Node version:"
node --version

echo "[tests] Running task-specific pytest grader..."

mkdir -p /logs/verifier

if python3 -m pytest \
    --ctrf /logs/verifier/ctrf.json \
    /tests/test_outputs.py \
    -rA
then
    echo "[tests] All tests passed."
    echo 1 > /logs/verifier/reward.txt
else
    echo "[tests] Tests failed."
    echo 0 > /logs/verifier/reward.txt
fi

echo "[tests] Reward: $(cat /logs/verifier/reward.txt)"