#!/usr/bin/env python3
"""Parallel repeat-run launcher: N independent runs of one runlist, then consistency analysis.

Campaign-3 replacement for run_ptc_stage1.sh. Repeat runs launch as PARALLEL processes
(campaign-2 ran them sequentially); this is safe since agent/tools.py renders PDF pages
atomically (temp file + rename), so concurrent runs of the same UID can no longer race
on the shared agent/tmp/*.jpg cache.

Usage:
    # Runlist A x 3 at the code-default model/effort
    python3 scripts/run_repeats.py --label A48max --runlist output/runlist_A_extraction_variance.json \
        --n-runs 3 --out-dir output/campaign3

    # Effort sweep run (extra args pass through to run.py)
    python3 scripts/run_repeats.py --label A48high --runlist output/runlist_A_extraction_variance.json \
        --n-runs 1 --out-dir output/campaign3 --extra-args --effort high

    # Explicit UIDs instead of a runlist
    python3 scripts/run_repeats.py --label smokepair_high --uids UID0001 UID0003 \
        --n-runs 1 --out-dir output/campaign3 --extra-args --effort high
"""
import argparse
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DEFAULT_CSV = str(HERE.parent / "officeqa_pro.csv")
LOG_DIR = HERE / "output" / "logs"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", required=True, help="Run label; outputs land in <out-dir>/<label>_r{i}.jsonl")
    ap.add_argument("--runlist", default=None, help="Runlist JSON with all_uids")
    ap.add_argument("--uids", nargs="*", default=None, help="Explicit UIDs (alternative to --runlist)")
    ap.add_argument("--n-runs", type=int, default=3)
    ap.add_argument("--out-dir", default=str(HERE / "output" / "campaign3"))
    ap.add_argument("--csv", default=DEFAULT_CSV)
    ap.add_argument("--concurrency", type=int, default=None,
                    help="Per-run concurrency (default: number of UIDs, so each run does all its questions at once)")
    ap.add_argument("--baseline-runs", nargs="*", default=[],
                    help="Baseline JSONLs for consistency_analysis.py comparison")
    ap.add_argument("--extra-args", default="",
                    help="Extra args passed through to run.py, as ONE quoted string (e.g. --extra-args '--effort high')")
    ap.add_argument("--skip-analysis", action="store_true", help="Skip consistency analysis (run it manually later)")
    args = ap.parse_args()
    extra_args = shlex.split(args.extra_args)

    if args.runlist:
        uids = json.load(open(args.runlist))["all_uids"]
    elif args.uids:
        uids = list(args.uids)
    else:
        sys.exit("need --runlist or --uids")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    conc = args.concurrency or len(uids)

    print(f"=== Repeat runs: {args.label} x{args.n_runs} ({len(uids)} UIDs, concurrency {conc}/run, "
          f"{conc * args.n_runs} total concurrent questions) ===")
    print(f"UIDs: {' '.join(uids)}")
    print(f"Extra args: {extra_args}")

    procs = []
    result_files = []
    t0 = time.time()
    for i in range(1, args.n_runs + 1):
        out = out_dir / f"{args.label}_r{i}.jsonl"
        traces = LOG_DIR / f"{args.label}_r{i}_traces"
        log_path = out_dir / f"{args.label}_r{i}.log"
        result_files.append(out)
        if out.exists() and sum(1 for ln in open(out) if ln.strip()) >= len(uids):
            print(f"  run {i}/{args.n_runs} already complete ({out}), skipping")
            procs.append((i, None, None))
            continue
        cmd = [
            sys.executable, str(HERE / "agent" / "run.py"),
            "--csv", args.csv,
            "--output", str(out),
            "--trace-dir", str(traces),
            "--uids", *uids,
            "--concurrency", str(conc),
            "--resume",
            *extra_args,
        ]
        log_f = open(log_path, "w", encoding="utf-8")
        p = subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT, cwd=str(HERE))
        procs.append((i, p, log_f))
        print(f"  launched run {i}/{args.n_runs} (pid {p.pid}) -> {out}")

    # Wait for all runs
    print("\nWaiting for runs (progress every 60s)...")
    while True:
        alive = [(i, p) for i, p, _ in procs if p is not None and p.poll() is None]
        counts = []
        for i, p, _ in procs:
            f = result_files[i - 1]
            try:
                n = sum(1 for ln in open(f, encoding="utf-8") if ln.strip())
            except FileNotFoundError:
                n = 0
            counts.append(f"r{i}:{n}/{len(uids)}")
        print(f"  [{(time.time() - t0) / 60:5.1f} min] {' '.join(counts)}  ({len(alive)} runs still going)", flush=True)
        if not alive:
            break
        time.sleep(60)

    failures = [(i, p.returncode) for i, p, _ in procs if p is not None and p.returncode != 0]
    for _, p, log_f in procs:
        if log_f is not None:
            log_f.close()
    if failures:
        print(f"WARNING: runs with non-zero exit: {failures} — re-run the same command; --resume fills gaps")

    # Per-run scores
    print(f"\n=== DONE in {(time.time() - t0) / 60:.1f} min ===")
    for i, f in enumerate(result_files, 1):
        if not f.exists():
            print(f"  run {i}: MISSING")
            continue
        rows = [json.loads(ln) for ln in open(f, encoding="utf-8") if ln.strip()]
        n_correct = sum(1 for r in rows if r.get("score") == 1.0)
        print(f"  run {i}: {n_correct}/{len(rows)} correct")

    # Consistency analysis
    if not args.skip_analysis and args.runlist and args.n_runs > 1:
        print("\n=== Consistency analysis ===")
        cmd = [
            sys.executable, str(HERE / "scripts" / "consistency_analysis.py"),
            "--new-runs", *[str(f) for f in result_files],
            "--runlist", args.runlist,
            "--json-out", str(out_dir / f"{args.label}_consistency.json"),
        ]
        if args.baseline_runs:
            cmd += ["--baseline-runs", *args.baseline_runs]
        subprocess.run(cmd, cwd=str(HERE), check=False)


if __name__ == "__main__":
    main()
