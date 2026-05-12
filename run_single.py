"""
Run the agent on a single question from the command line.
Usage: python officeqa-agent/run_single.py UID0030
"""
import sys, os, csv, re, json

EXPLORE_DIR = "/net/projects2/SigmaLab/OfficeQA/officeqa-agent"
REPO_ROOT   = "/net/projects2/SigmaLab/OfficeQA"
OUTPUT_DIR  = os.path.join(EXPLORE_DIR, "output")

sys.path.insert(0, EXPLORE_DIR)
sys.path.insert(0, REPO_ROOT)

# Load env
with open(os.path.join(EXPLORE_DIR, ".env")) as f:
    for line in f:
        line = line.strip()
        if line.startswith("export "): line = line[7:]
        if "=" in line and not line.startswith("#"):
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

# Add nvm node to PATH
NVM_NODE_BIN = os.path.expanduser("~/.nvm/versions/node/v24.15.0/bin")
if NVM_NODE_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = NVM_NODE_BIN + ":" + os.environ["PATH"]

from agent.tools import TMP_DIR
print(f"pdf tools: find_pdf_page (text search) + read_pdf_pages (visual fallback, last resort)")
print(f"tmp_dir  : {TMP_DIR}  (exists={TMP_DIR.exists()})")

from agent.agent import Agent
from reward import score_answer

TARGET_UID = sys.argv[1] if len(sys.argv) > 1 else "UID0030"

with open(os.path.join(REPO_ROOT, "officeqa_pro.csv"), newline="", encoding="utf-8") as f:
    uid_map = {row["uid"]: row for row in csv.DictReader(f)}

row = uid_map[TARGET_UID]
print(f"\nUID      : {row['uid']}")
print(f"Question : {row['question']}")
print(f"Answer   : {row['answer']}\n")

trace_path = os.path.join(OUTPUT_DIR, f"script_{TARGET_UID}_trace.jsonl")

agent = Agent(
    model="claude-opus-4-7",
    max_turns=50,
    trace_path=trace_path,
    uid=TARGET_UID,
)
print("Running agent...")
raw = agent.run(row["question"])

def extract(text):
    m = re.search(r"<FINAL_ANSWER>\s*(.*?)\s*</FINAL_ANSWER>", text, re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else text.strip()

pred = extract(raw)
score = score_answer(row["answer"], pred)

print(f"\nPredicted : {pred!r}")
print(f"Expected  : {row['answer']!r}")
print(f"Score     : {'✓' if score else '✗'}")
print(f"Trace     : {trace_path}")
