"""Download the OfficeQA Treasury Bulletin corpus from Hugging Face.

The dataset (databricks/officeqa) is gated with auto-approval. Requires an HF
token with access — set HF_TOKEN env var or log in via `huggingface-cli login`.

Files land at the agent_design repo's parent directory, where agent/tools.py
expects them:
  <parent>/treasury_bulletins_parsed/transformed/*.txt
  <parent>/treasury_bulletin_pdfs/*.pdf

Usage:
  python3 scripts/download_corpus.py            # transformed text only (~460MB, required)
  python3 scripts/download_corpus.py --pdfs     # also download PDFs (~4GB, used by visual tools)
"""

import argparse
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

REPO_ID = "databricks/officeqa"
# agent_design/scripts/download_corpus.py -> parents[2] = the repo's parent dir
DEST = str(Path(__file__).resolve().parents[2])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdfs", action="store_true", help="also download PDFs (~4GB)")
    parser.add_argument("--pdfs-only", action="store_true", help="download only the PDFs")
    args = parser.parse_args()

    if not args.pdfs_only:
        print("Downloading transformed text corpus (~460MB)...", flush=True)
        snapshot_download(
            repo_id=REPO_ID,
            repo_type="dataset",
            allow_patterns=["treasury_bulletins_parsed/transformed/*.txt"],
            local_dir=DEST,
        )
        n = len(list(Path(DEST, "treasury_bulletins_parsed/transformed").glob("*.txt")))
        print(f"Done: {n} transformed .txt files", flush=True)

    if args.pdfs or args.pdfs_only:
        print("Downloading PDF corpus (~4GB)...", flush=True)
        snapshot_download(
            repo_id=REPO_ID,
            repo_type="dataset",
            allow_patterns=["treasury_bulletin_pdfs/*"],
            local_dir=DEST,
        )
        n = len(list(Path(DEST, "treasury_bulletin_pdfs").glob("*.pdf")))
        print(f"Done: {n} PDF files", flush=True)


if __name__ == "__main__":
    sys.exit(main())
