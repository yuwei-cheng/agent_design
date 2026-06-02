#!/usr/bin/env bash
# Campaign 2: convention-rules validation — fix-targets + controls.
#
# Three parallel measurement arms (each its own process, prompts frozen at its start):
#   1. easy-fix:   the 11 failed easy-mining questions x 2 runs  (did the rules fix them?)
#   2. flippers:   the 4 still-flipping runlist-A questions x 3 runs (did W1-W3 stabilize them?)
#   3. controls:   25 currently-correct Pro questions x 1 run  (did the rules break anything?)
#
# Usage: bash scripts/run_rule_validation.sh [arm]   # arm = easy|flippers|controls|all (default all)

set -euo pipefail
cd "$(dirname "$0")/.."

ARM="${1:-all}"

EASY_UIDS="UID0020 UID0006 UID0051 UID0106 UID0092 UID0146 UID0242 UID0202 UID0198 UID0185 UID0023"
FLIPPER_UIDS="UID0244 UID0245 UID0201 UID0177"
CONTROL_UIDS=$(python3 -c "
import json
print(' '.join(json.load(open('output/campaign2/runlist_rule_controls.json'))['all_uids']))
")

run_easy() {
  for i in 1 2; do
    OUT="output/campaign2/rules_easyfix_r${i}.jsonl"
    echo "--- easy-fix run ${i}/2 -> ${OUT}"
    # shellcheck disable=SC2086
    python3 agent/run.py \
      --csv officeqa_full.csv \
      --output "${OUT}" \
      --trace-dir "output/logs/rules_easyfix_r${i}_traces" \
      --uids ${EASY_UIDS} \
      --concurrency 11 --resume
  done
}

run_flippers() {
  for i in 1 2 3; do
    OUT="output/campaign2/rules_flippers_r${i}.jsonl"
    echo "--- flippers run ${i}/3 -> ${OUT}"
    # shellcheck disable=SC2086
    python3 agent/run.py \
      --output "${OUT}" \
      --trace-dir "output/logs/rules_flippers_r${i}_traces" \
      --uids ${FLIPPER_UIDS} \
      --concurrency 4 --resume
  done
}

run_controls() {
  OUT="output/campaign2/rules_controls_r1.jsonl"
  echo "--- controls run -> ${OUT}"
  # shellcheck disable=SC2086
  python3 agent/run.py \
    --output "${OUT}" \
    --trace-dir "output/logs/rules_controls_r1_traces" \
    --uids ${CONTROL_UIDS} \
    --concurrency 13 --resume
}

case "${ARM}" in
  easy)     run_easy ;;
  flippers) run_flippers ;;
  controls) run_controls ;;
  all)
    # Sequential within arms, but this script itself can be run 3x in parallel with different arms
    run_easy
    run_flippers
    run_controls
    ;;
  *) echo "unknown arm: ${ARM}"; exit 1 ;;
esac
