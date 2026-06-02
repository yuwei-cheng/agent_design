#!/usr/bin/env bash
# Run one hill-climbing iteration: subset eval + enrich + category summary.
#
# Usage:
#   scripts/run_iteration.sh <run_name> [runlist.json] [extra run.py args...]
#
# Runs the UIDs from the given runlist JSON (key: all_uids), or falls back to
# dev-wrong + control UIDs from output/splits.json. Enriches against the fresh
# run and prints a per-category transition summary.
#
# Example:
#   scripts/run_iteration.sh iter1 output/iteration1_runlist.json --concurrency 25

set -euo pipefail
cd "$(dirname "$0")/.."

RUN_NAME="${1:?usage: run_iteration.sh <run_name> [runlist.json] [extra args]}"
shift || true

RUNLIST=""
if [[ $# -gt 0 && "$1" == *.json ]]; then
  RUNLIST="$1"
  shift
fi

OUT="output/${RUN_NAME}.jsonl"
TRACES="output/logs/${RUN_NAME}_traces"
ENRICHED="output/${RUN_NAME}_enriched.json"

if [[ -n "${RUNLIST}" ]]; then
  UIDS=$(python3 -c "
import json
rl = json.load(open('${RUNLIST}'))
print(' '.join(rl['all_uids']))
")
else
  # Collect dev-wrong + control UIDs from splits.json
  UIDS=$(python3 -c "
import json
s = json.load(open('output/splits.json'))
uids = []
for cat_uids in s['dev_wrong'].values():
    uids.extend(cat_uids)
uids.extend(s['controls']['all'])
print(' '.join(sorted(set(uids))))
")
fi

echo "=== Iteration: ${RUN_NAME} ==="
echo "UIDs ($(echo $UIDS | wc -w)): ${UIDS}"
echo "Output: ${OUT}"
echo

# shellcheck disable=SC2086
python3 agent/run.py \
  --output "${OUT}" \
  --trace-dir "${TRACES}" \
  --uids ${UIDS} \
  --resume \
  "$@"

echo
echo "=== Enriching ==="
python3 enrich_results.py \
  --results "${OUT}" \
  --trace-dir "${TRACES}" \
  --output "${ENRICHED}" \
  --compare output/fresh_run_results.jsonl \
  --compare-baseline output/eval_proall_results.jsonl

echo
echo "=== Category summary ==="
python3 scripts/summarize_iteration.py --enriched "${ENRICHED}"
