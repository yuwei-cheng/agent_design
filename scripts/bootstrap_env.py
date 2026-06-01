"""Verify (and where possible repair) everything an OfficeQA eval run needs.

Run this at the start of any session before touching agent/run.py:

    python3 scripts/bootstrap_env.py            # check + repair
    python3 scripts/bootstrap_env.py --check    # check only, no changes

Checks, in order:
  1. Python deps: claude-agent-sdk>=0.2, pymupdf, requests, pyyaml
  2. claude_code_sdk shim installed in site-packages (agent imports this name)
  3. claude CLI present and supports --effort
  4. Corpus: ../treasury_bulletins_parsed/transformed/*.txt and ../treasury_bulletin_pdfs/
  5. Benchmark files at repo parent: officeqa_pro.csv, reward.py
  6. Full agent import chain
"""

import argparse
import importlib
import shutil
import site
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]          # .../agent_design
PARENT = REPO.parent                                  # corpus + CSV live here
SHIM_SOURCE = REPO / "scripts" / "claude_code_sdk_shim.py"

OK, FAIL, FIXED = "\033[92mOK\033[0m", "\033[91mFAIL\033[0m", "\033[93mFIXED\033[0m"
failures = []


def report(name: str, ok: bool, detail: str = "", fixed: bool = False) -> None:
    status = FIXED if fixed else (OK if ok else FAIL)
    print(f"  [{status}] {name}" + (f" — {detail}" if detail else ""))
    if not ok and not fixed:
        failures.append(name)


def check_deps(repair: bool) -> None:
    print("\n1. Python dependencies")
    for pkg, mod, minver in [("claude-agent-sdk", "claude_agent_sdk", "0.2"),
                             ("pymupdf", "fitz", None),
                             ("requests", "requests", None),
                             ("pyyaml", "yaml", None)]:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", None)
            if minver and ver and tuple(map(int, ver.split(".")[:2])) < tuple(map(int, minver.split("."))):
                raise ImportError(f"{pkg} {ver} < required {minver}")
            report(pkg, True, ver or "")
        except ImportError as e:
            if repair:
                spec = f"{pkg}>={minver}" if minver else pkg
                subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", spec], check=True)
                report(pkg, True, "installed", fixed=True)
            else:
                report(pkg, False, str(e))


def check_shim(repair: bool) -> None:
    print("\n2. claude_code_sdk shim")
    try:
        import claude_code_sdk  # noqa: F401
        from claude_code_sdk import ClaudeCodeOptions
        # Verify it is the shim (factory), not a stale real package
        opts = ClaudeCodeOptions(permission_mode="bypassPermissions", allowed_tools=["Read"])
        translated = opts.permission_mode is None and "ToolSearch" in (opts.allowed_tools or [])
        report("shim installed and translating", translated,
               "" if translated else "claude_code_sdk exists but is not the compat shim")
        if not translated and repair:
            _install_shim()
            report("shim reinstalled", True, fixed=True)
    except ImportError:
        if repair:
            _install_shim()
            report("shim installed", True, str(_shim_dest()), fixed=True)
        else:
            report("shim", False, "claude_code_sdk not importable; run without --check to install")


def _shim_dest() -> Path:
    return Path(site.getsitepackages()[0]) / "claude_code_sdk.py"


def _install_shim() -> None:
    shutil.copy(SHIM_SOURCE, _shim_dest())
    importlib.invalidate_caches()


def check_cli() -> None:
    print("\n3. claude CLI")
    cli = shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    if not Path(cli).exists():
        report("claude CLI", False, "not found on PATH or ~/.local/bin")
        return
    ver = subprocess.run([cli, "--version"], capture_output=True, text=True).stdout.strip()
    helptext = subprocess.run([cli, "--help"], capture_output=True, text=True).stdout
    report("claude CLI", True, ver)
    report("--effort flag support", "--effort" in helptext,
           "agent passes --effort via extra_args; CLI must support it")


def check_corpus() -> None:
    print("\n4. Corpus")
    txt = list((PARENT / "treasury_bulletins_parsed" / "transformed").glob("treasury_bulletin_*.txt"))
    pdf = list((PARENT / "treasury_bulletin_pdfs").glob("*.pdf"))
    report("transformed text corpus", len(txt) >= 696, f"{len(txt)} files (need 697)")
    report("PDF corpus", len(pdf) >= 696, f"{len(pdf)} files (need 697)")
    if len(txt) < 696 or len(pdf) < 696:
        print("       To download (needs HF token with access to gated databricks/officeqa):")
        print("         huggingface-cli login --token <hf_token>")
        print(f"         python3 {REPO}/scripts/download_corpus.py --pdfs")


def check_benchmark_files() -> None:
    print("\n5. Benchmark files at repo parent")
    for name in ["officeqa_pro.csv", "reward.py"]:
        dest = PARENT / name
        src = REPO / name
        if not dest.exists() and src.exists():
            shutil.copy(src, dest)
            report(name, True, f"copied to {dest}", fixed=True)
        else:
            report(name, dest.exists(), str(dest))


def check_imports() -> None:
    print("\n6. Agent import chain")
    sys.path.insert(0, str(PARENT))
    sys.path.insert(0, str(REPO))
    try:
        from reward import score_answer  # noqa: F401
        from agent.agent import Agent
        Agent(uid="bootstrap-preflight")
        report("agent imports + construction", True)
    except Exception as e:
        report("agent imports", False, f"{type(e).__name__}: {e}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check only; do not install or copy anything")
    args = parser.parse_args()
    repair = not args.check

    print(f"OfficeQA environment bootstrap (repo: {REPO})")
    check_deps(repair)
    check_shim(repair)
    check_cli()
    check_corpus()
    check_benchmark_files()
    check_imports()

    print()
    if failures:
        print(f"NOT READY — {len(failures)} failure(s): {failures}")
        return 1
    print("READY — environment can run agent/run.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
