#!/usr/bin/env bash
# Full-run analysis pipeline.
# Runs enrichment, category tracking, McNemar + consistency vs campaign-1 baselines.
#
# Usage: bash scripts/analyze_full_run.sh <run_name> [out_dir]
#   e.g. bash scripts/analyze_full_run.sh full_run_campaign2            (campaign-2 default dir)
#        bash scripts/analyze_full_run.sh full_run_48max output/campaign3

set -euo pipefail
cd "$(dirname "$0")/.."

RUN_NAME="${1:?usage: analyze_full_run.sh <run_name> [out_dir]}"
OUT_DIR="${2:-output/campaign2}"
RESULTS="${OUT_DIR}/${RUN_NAME}.jsonl"
TRACES="output/logs/${RUN_NAME}_traces"
ENRICHED="${OUT_DIR}/${RUN_NAME}_enriched.json"

echo "=== 1. Enrichment (multi-tolerance scores, cost, tool stats, transitions) ==="
python3 enrich_results.py \
  --results "${RESULTS}" \
  --trace-dir "${TRACES}" \
  --output "${ENRICHED}" \
  --compare output/validation_run2.jsonl \
  --compare-baseline output/fresh_run_results.jsonl

echo
echo "=== 2. Category tracking (target/control flips vs campaign-1) ==="
python3 scripts/summarize_iteration.py --enriched "${ENRICHED}" || true

echo
echo "=== 3. Consistency on previously-unstable questions (vs campaign-1 validation runs) ==="
for runlist in output/runlist_A_extraction_variance.json output/runlist_B_vintage_selection_variance.json \
               output/runlist_C_assembly_counting_variance.json output/runlist_D_stable_near_misses.json; do
  echo "--- ${runlist}"
  python3 scripts/consistency_analysis.py \
    --new-runs "${RESULTS}" \
    --baseline-runs output/validation_run1.jsonl output/validation_run2.jsonl \
    --runlist "${runlist}" 2>/dev/null | tail -8
done

echo
echo "=== 4. Headline comparison ==="
python3 - << EOF
import json, sys
sys.path.insert(0, '.')
sys.path.insert(0, '..')
from reward import score_answer

def load(p):
    return {json.loads(l)['uid']: json.loads(l) for l in open(p) if l.strip()}

new = load("${RESULTS}")
v1, v2 = load('output/validation_run1.jsonl'), load('output/validation_run2.jsonl')
fresh = load('output/fresh_run_results.jsonl')

def acc(d):
    n = len(d)
    c = sum(1 for r in d.values() if r.get('score') == 1.0 or
            (r.get('score') is None and False))
    return c, n

for name, d in [('pre-campaign-1 (fresh_run)', fresh), ('campaign-1 v1 (iter2 rules)', v1),
                ('campaign-1 v2 (shipped rules)', v2), ('CAMPAIGN 2 (PTC+rules+gates)', new)]:
    c, n = acc(d)
    print(f"  {name:35s}: {c}/{n} = {c/n*100:.2f}%")

# McNemar vs campaign-1 v2
import math
new_uids = set(new) & set(v2)
improved = [u for u in new_uids if new[u]['score'] == 1.0 and v2[u]['score'] != 1.0]
regressed = [u for u in new_uids if new[u]['score'] != 1.0 and v2[u]['score'] == 1.0]
n_disc = len(improved) + len(regressed)
if n_disc:
    k = len(improved)
    p_obs = math.comb(n_disc, k) * 0.5 ** n_disc
    p = sum(math.comb(n_disc, i) * 0.5 ** n_disc for i in range(n_disc + 1)
            if math.comb(n_disc, i) * 0.5 ** n_disc <= p_obs + 1e-12)
    print(f"\n  McNemar vs campaign-1 v2: +{len(improved)} improved, -{len(regressed)} regressed, p={min(1,p):.4f}")
    print(f"    improved:  {sorted(improved)}")
    print(f"    regressed: {sorted(regressed)}")
EOF

echo
echo "=== 5. parsing_success and at-risk watch list check ==="
python3 - << EOF
import json
new = {json.loads(l)['uid']: json.loads(l) for l in open("${RESULTS}") if l.strip()}
ps = [r.get('parsing_success') for r in new.values() if r.get('parsing_success') is not None]
print(f"  parsing_success: {sum(ps)}/{len(ps)}")
watch = ['UID0246', 'UID0244', 'UID0051', 'UID0140', 'UID0150', 'UID0130']
print("  At-risk watch list:")
for u in watch:
    r = new.get(u)
    if r:
        print(f"    {u}: {'CORRECT' if r['score']==1.0 else 'wrong':8s} pred={r['predicted'][:30]!r}")
EOF
