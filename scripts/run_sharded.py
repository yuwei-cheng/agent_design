#!/usr/bin/env python3
"""Sharded eval runner: split a question list across N parallel run.py processes.

Why sharding beats one big --concurrency value:
  - spreads CLI-subprocess stream parsing across CPU cores (one asyncio loop per shard)
  - fault isolation: a crashed shard loses only its own questions; --resume refills it
  - per-shard JSONL outputs merge into one file at the end (no concurrent-append corruption)

Wall-clock model: total_question_minutes / total_concurrency + slowest_single_question.
The machine (64 cores / 247GB) supports ~60-65 concurrent questions (~2.75 claude
processes x ~1GB each per question). Default total concurrency: 56.

Usage:
    # Full 133-question run in 8 shards (~45-55 min instead of ~2h)
    python3 scripts/run_sharded.py --name full_run_v2 --shards 8 --total-concurrency 56

    # Specific UIDs
    python3 scripts/run_sharded.py --name my_test --uids UID0001 UID0003 --shards 2

    # Easy questions from officeqa_full.csv
    python3 scripts/run_sharded.py --name easy_rerun --csv officeqa_full.csv \
        --uids UID0020 UID0006 ... --shards 4

    # Dry run (print shard assignment, launch nothing)
    python3 scripts/run_sharded.py --name full_run_v2 --shards 8 --dry-run
"""
import argparse
import csv
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DEFAULT_CSV = str(HERE.parent / "officeqa_pro.csv")
DEFAULT_OUT_DIR = HERE / "output" / "campaign3"
LOG_DIR = HERE / "output" / "logs"


def load_historical_durations() -> dict[str, float]:
    """Mean elapsed seconds per UID from prior enriched runs (for shard balancing)."""
    durations: dict[str, list[float]] = {}
    for enr_path in [
        HERE / "output" / "validation_run1_enriched.json",
        HERE / "output" / "validation_run2_enriched.json",
        HERE / "output" / "campaign2" / "easy_mining_run1_enriched.json",
    ]:
        if not enr_path.exists():
            continue
        try:
            enr = json.loads(enr_path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        for q in enr.get("questions", []):
            el = (q.get("trace_metrics") or {}).get("elapsed_s")
            if el:
                durations.setdefault(q["uid"], []).append(el)
    return {u: sum(v) / len(v) for u, v in durations.items()}


def make_shards(uids: list[str], n_shards: int) -> list[list[str]]:
    """Longest-processing-time-first assignment: sort by historical duration (desc),
    then place each question into the currently-lightest shard. Unknown durations get
    the median. This balances both count and expected runtime across shards."""
    hist = load_historical_durations()
    known = [hist[u] for u in uids if u in hist]
    median = sorted(known)[len(known) // 2] if known else 300.0
    weighted = sorted(((hist.get(u, median), u) for u in uids), reverse=True)

    shards: list[list[str]] = [[] for _ in range(n_shards)]
    loads = [0.0] * n_shards
    for w, u in weighted:
        i = loads.index(min(loads))
        shards[i].append(u)
        loads[i] += w
    return [s for s in shards if s]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="Run name (outputs land in <out-dir>/<name>.jsonl)")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR),
                    help=f"Output directory for merged + per-shard results (default: {DEFAULT_OUT_DIR})")
    ap.add_argument("--shards", type=int, default=8)
    ap.add_argument("--total-concurrency", type=int, default=56,
                    help="Total concurrent questions across all shards (RAM-bounded; default 56)")
    ap.add_argument("--csv", default=DEFAULT_CSV, help="Dataset CSV (default: officeqa_pro.csv)")
    ap.add_argument("--uids", nargs="*", default=None,
                    help="UIDs to run (default: every UID in the CSV)")
    ap.add_argument("--exclude-uids", nargs="*", default=[])
    ap.add_argument("--dry-run", action="store_true", help="Print shard plan, launch nothing")
    ap.add_argument("--extra-args", default="",
                    help="Extra args passed through to run.py, as ONE quoted string (e.g. --extra-args '--effort high')")
    args = ap.parse_args()
    extra_args = shlex.split(args.extra_args)

    # Resolve UID list
    with open(args.csv, newline="", encoding="utf-8") as f:
        all_rows = {r["uid"]: r for r in csv.DictReader(f)}
    if args.uids:
        missing = [u for u in args.uids if u not in all_rows]
        if missing:
            sys.exit(f"UIDs not in {args.csv}: {missing}")
        uids = list(args.uids)
    else:
        uids = list(all_rows)
    uids = [u for u in uids if u not in set(args.exclude_uids)]

    n_shards = min(args.shards, len(uids))
    shards = make_shards(uids, n_shards)
    per_shard_conc = max(1, args.total_concurrency // n_shards)

    hist = load_historical_durations()
    print(f"=== Sharded run: {args.name} ===")
    print(f"{len(uids)} questions -> {len(shards)} shards, "
          f"concurrency {per_shard_conc}/shard ({per_shard_conc * len(shards)} total)")
    for i, s in enumerate(shards):
        est = sum(hist.get(u, 300) for u in s) / 60
        print(f"  shard {i}: {len(s)} questions, est. {est:.0f} question-minutes "
              f"-> ~{est / per_shard_conc + max((hist.get(u, 300) for u in s), default=0) / 60:.0f} min wall")
    if args.dry_run:
        print("\n[dry run] shard assignments:")
        for i, s in enumerate(shards):
            print(f"  shard {i}: {' '.join(s)}")
        return

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    trace_dir = LOG_DIR / f"{args.name}_traces"
    trace_dir.mkdir(parents=True, exist_ok=True)

    # Launch shards
    procs = []
    shard_outputs = []
    t0 = time.time()
    for i, shard_uids in enumerate(shards):
        shard_out = out_dir / f"{args.name}_shard{i}.jsonl"
        shard_outputs.append(shard_out)
        log_path = out_dir / f"{args.name}_shard{i}.log"
        cmd = [
            sys.executable, str(HERE / "agent" / "run.py"),
            "--csv", args.csv,
            "--output", str(shard_out),
            "--trace-dir", str(trace_dir),     # shared trace dir: per-UID filenames never collide
            "--uids", *shard_uids,
            "--concurrency", str(per_shard_conc),
            "--resume",
            *extra_args,
        ]
        log_f = open(log_path, "w", encoding="utf-8")
        p = subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT, cwd=str(HERE))
        procs.append((i, p, log_f, shard_uids))
        print(f"  launched shard {i} (pid {p.pid}, {len(shard_uids)} questions) -> {shard_out}")

    # Wait for all shards; report progress periodically
    print("\nWaiting for shards (progress every 60s)...")
    while True:
        alive = [(i, p) for i, p, _, _ in procs if p.poll() is None]
        done_counts = []
        for i, _, _, shard_uids in procs:
            try:
                n = sum(1 for line in open(shard_outputs[i], encoding="utf-8") if line.strip())
            except FileNotFoundError:
                n = 0
            done_counts.append(f"s{i}:{n}/{len(shard_uids)}")
        elapsed = (time.time() - t0) / 60
        print(f"  [{elapsed:5.1f} min] {' '.join(done_counts)}  ({len(alive)} shards still running)", flush=True)
        if not alive:
            break
        time.sleep(60)

    # Check exit codes
    failures = [(i, p.returncode) for i, p, _, _ in procs if p.returncode != 0]
    for _, _, log_f, _ in procs:
        log_f.close()
    if failures:
        print(f"\nWARNING: shards with non-zero exit: {failures} (their questions may be incomplete; "
              f"re-run the same command — --resume will fill gaps)")

    # Merge shard outputs
    final_out = out_dir / f"{args.name}.jsonl"
    seen: set[str] = set()
    n_total, n_correct = 0, 0
    with open(final_out, "w", encoding="utf-8") as out_f:
        for shard_out in shard_outputs:
            if not shard_out.exists():
                continue
            for line in open(shard_out, encoding="utf-8"):
                if not line.strip():
                    continue
                r = json.loads(line)
                if r["uid"] in seen:
                    continue
                seen.add(r["uid"])
                out_f.write(line if line.endswith("\n") else line + "\n")
                n_total += 1
                n_correct += r.get("score") == 1.0

    wall = (time.time() - t0) / 60
    print(f"\n=== DONE in {wall:.1f} min ===")
    print(f"Merged {n_total} results -> {final_out}")
    print(f"Score: {n_correct}/{n_total} = {n_correct / n_total * 100:.1f}%" if n_total else "No results")
    missing = set(uids) - seen
    if missing:
        print(f"MISSING ({len(missing)}): {sorted(missing)} — re-run the same command to fill (--resume)")


if __name__ == "__main__":
    main()
