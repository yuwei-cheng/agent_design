# Convention Consistency Matters: Reliable Answer Selection in Financial Document Question Answering

**Yuwei Cheng and Qiyuan Liu** · University of Chicago · Equal contribution

A financial question can have two defensible numerical answers even when the arithmetic is exact. A later edition may revise a total, a dash may stand for zero or missing data, and a percentage may be scored on a different scale. This repository contains the **OfficeQA development harness** we used to study how agents choose among these answers.

## Start with one decision

Question 48 asks what share of FY2001–2009 outlays, converted to pounds, had been spent by the end of FY2005. Divide each year's dollar outlays by that year's dollars-per-pound rate, then divide the first five years' sum by the full nine-year sum. Round only the final percentage.

| Source of annual outlays | Share | Decision in the original live evaluation |
| --- | ---: | --- |
| Each year's own volume | 49.63% | Alternative considered |
| Revised values in the next volume | **49.64%** | Submitted and accepted |

The question named no edition, so the agent preferred the later printing. The same default led to a mismatch on Question 32. A trace is most useful when it preserves the alternatives, their sources, and the reason for choosing one.

## How the harness works

| Stage | Implementation | What to inspect |
| --- | --- | --- |
| Interpret and plan | [Orchestrator](agent/agent.py) and [terminology lookup](agent/finance_terminology.py) | Identify the quantity, periods, scope, and units before retrieval. |
| Gather evidence | [Document protocol](agent/skills/search_protocol.md) and [web protocol](agent/skills/web_protocol.md) | Search documents in parallel and resolve external references. |
| Compute and check | [Tools](agent/tools.py) | Re-extract values from parsed text, inspect PDF regions, and calculate candidates in Python. |
| Choose an answer | [System prompt](agent/skills/system_prompt.md) and [dictionary](agent/finance_terminology_dictionary.yaml) | Compare editions, time periods, included rows, missing entries, formulas, and output scale. |
| Evaluate | [Runner](agent/run.py), [scorer](reward.py), and [trace analysis](enrich_results.py) | Record predictions and examine how retrieval and calculation led to each answer. |

The convention rules guide the model through prompts. They cannot guarantee that every competing interpretation appears in a trace. During development we challenged proposed changes with previously correct cases, checked the source pages, narrowed the rule, and reran affected and unseen questions. The review roles in Appendix C operated offline.

## What the paper measured

| Setting | Documents and protocol | Correct |
| --- | --- | ---: |
| Development, best single pass | 133 hard OfficeQA questions on Treasury Bulletins, Fable 5 at high effort | 103/133 (77.4%) |
| Live OfficeQA Pro v2 | 90 held-out Federal Accounts questions, Claude Opus 4.8, six 15-minute rounds | 46/90 (51.1%) |
| Post-competition rerun | Same 90 questions with three times the time budget | 52/90 (57.8%) |

The live run produced 28 wrong and 16 unanswered questions. In 11 of the 28 mistakes, the agent had the evidence and arithmetic right but chose a different convention. In four it explicitly rejected the reference-matching candidate. The rerun increased submission coverage from 74/90 to 89/90. These figures use the original v2 evaluation, before the v2.1 revisions.

This checkout runs the **Treasury Bulletin** experiments. The competition used a different corpus, a shared deadline, process-level cancellation, answer recovery, and a live grader with limited retries. The commands below do not recreate that event. Model settings and run-to-run variation can change the scores.

## Run a development question

Run commands from the repository root in an isolated environment. The model can execute generated Python and use web tools. Use an account with only the files and permissions needed for the experiment. Model calls can incur charges.

1. Obtain the public 133-question `officeqa_pro.csv` from [Databricks OfficeQA](https://github.com/databricks/officeqa). Put it one directory above this checkout. Required fields are `uid`, `question`, `answer`, and `difficulty`. Keep `source_files` for analysis.
2. Use an authenticated Claude CLI that supports `--effort`. Obtain access to the [OfficeQA corpus](https://huggingface.co/datasets/databricks/officeqa) and authenticate the Hugging Face client if required.
3. Create the environment, fetch the corpus, and check the installation. Skip the download if the files are already present.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/download_corpus.py --pdfs
python scripts/bootstrap_env.py
python scripts/bootstrap_env.py --check
```

The downloader writes `../treasury_bulletins_parsed/transformed/` and `../treasury_bulletin_pdfs/`. The bootstrap installs the SDK compatibility module in the active environment and may copy `reward.py` to the parent if absent. The question CSV must be supplied separately. The `--csv` option changes the question file only.

```bash
mkdir -p output/smoke
python agent/run.py --csv ../officeqa_pro.csv --limit 1 --concurrency 1 \
  --tolerance 0 --output output/smoke/results.jsonl --trace-dir output/smoke/traces
```

The runner defaults to `claude-opus-4-8` and `max` effort. Use `--model` and `--effort` to select an available configuration. Increase coverage by removing `--limit`. Use a fresh output directory for independent runs or `--resume` to skip UIDs already recorded in the same results file.

## Inspect a run

```bash
python enrich_results.py --questions-csv ../officeqa_pro.csv \
  --results output/smoke/results.jsonl --trace-dir output/smoke/traces \
  --output output/smoke/enriched.json
python scripts/verify_ptc_trace.py --trace-dir output/smoke/traces
```

For a disagreement, open the corresponding `<uid>_trace.jsonl`. Check the cited edition and rows first, recompute each candidate, and compare the submitted scale with the question. The trace checker tests tool-use patterns. Source verification still requires reviewing the evidence.

- [Sharded runs](scripts/run_sharded.py) support `--dry-run` to inspect assignments before launching workers. Set concurrency to fit your allocation.
- [Repeated runs](scripts/run_repeats.py) and [consistency analysis](scripts/consistency_analysis.py) compare answers by UID. [Contrast groups](scripts/organize_contrast_groups.py) pair successful and unsuccessful attempts for review.
- The optional split, scoring, and iteration utilities use development-specific inputs such as `output/fresh_run_enriched.json`. Generate these from your own runs. `make_never_seen_test.py` also needs `../officeqa_full.csv`.

## Data and attribution

The benchmark and original scoring code come from [Databricks OfficeQA](https://github.com/databricks/officeqa). The upstream project identifies its datasets as CC BY-SA 4.0 and its code and scripts as Apache 2.0. Consult the upstream terms for those materials. Keep benchmark files, run logs, raw answers, and traces outside version control.
