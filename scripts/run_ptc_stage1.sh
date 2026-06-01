#!/usr/bin/env bash
# Campaign 2, Stage-1 PTC validation: N repeat runs of a runlist, then consistency analysis.
#
# Usage:
#   bash scripts/run_ptc_stage1.sh A output/runlist_A_extraction_variance.json 3 [concurrency]
#   bash scripts/run_ptc_stage1.sh C output/runlist_C_assembly_counting_variance.json 3 [concurrency]
#
# Runs are SEQUENTIAL (r1 → r2 → r3) to keep API load bounded; each run gets its
# own output file and trace dir so the runs are independent samples.

set -euo pipefail
cd "$(dirname "$0")/.."

LABEL="${1:?usage: run_ptc_stage1.sh <label> <runlist.json> <n_runs> [concurrency]}"
RUNLIST="${2:?runlist required}"
N_RUNS="${3:-3}"
CONCURRENCY="${4:-8}"

UIDS=$(python3 -c "
import json
print(' '.join(json.load(open('${RUNLIST}'))['all_uids']))
")

echo "=== Stage-1 PTC validation: runlist ${LABEL}, ${N_RUNS} runs, concurrency ${CONCURRENCY} ==="
echo "UIDs: ${UIDS}"

RESULT_FILES=()
for i in $(seq 1 "${N_RUNS}"); do
  OUT="output/campaign2/ptc_${LABEL}_r${i}.jsonl"
  TRACES="output/logs/ptc_${LABEL}_r${i}_traces"
  RESULT_FILES+=("${OUT}")
  if [ -f "${OUT}" ] && [ "$(wc -l < "${OUT}")" -ge "$(echo ${UIDS} | wc -w)" ]; then
    echo "--- Run ${i}/${N_RUNS} already complete (${OUT}), skipping"
    continue
  fi
  echo
  echo "--- Run ${i}/${N_RUNS} -> ${OUT}"
  # shellcheck disable=SC2086
  python3 agent/run.py \
    --output "${OUT}" \
    --trace-dir "${TRACES}" \
    --uids ${UIDS} \
    --concurrency "${CONCURRENCY}" \
    --resume
  echo "--- Run ${i} PTC trace verification:"
  python3 scripts/verify_ptc_trace.py --trace-dir "${TRACES}" || true
done

echo
echo "=== Consistency analysis: ${N_RUNS} new runs vs validation_run1/2 baseline ==="
python3 scripts/consistency_analysis.py \
  --new-runs "${RESULT_FILES[@]}" \
  --baseline-runs output/validation_run1.jsonl output/validation_run2.jsonl \
  --runlist "${RUNLIST}" \
  --json-out "output/campaign2/ptc_${LABEL}_consistency.json"
