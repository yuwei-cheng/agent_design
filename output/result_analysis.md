# Result Analysis

**Model:** `claude-opus-4-6` | **Dataset:** OfficeQA Pro | **n = 133**

## Accuracy by Tolerance Threshold

| Threshold | Correct | Total | Accuracy |
|-----------|---------|-------|----------|
| 0.05      | 98      | 133   | 73.68%   |
| 0.01      | 90      | 133   | 67.67%   |
| 0.001     | 77      | 133   | 57.89%   |
| 0.0       | 71      | 133   | 53.38%   |

## Time per Question

![Time Histogram](time_histogram.png)

## Setup

```python
import sys, os, csv, re, json, traceback

EXPLORE_DIR = '/net/projects2/SigmaLab/OfficeQA/officeqa-agent'
REPO_ROOT   = '/net/projects2/SigmaLab/OfficeQA'
OUTPUT_DIR  = '/net/projects2/SigmaLab/OfficeQA/officeqa-agent/output'

for p in [REPO_ROOT, EXPLORE_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

# Load API key
with open(os.path.join(EXPLORE_DIR, '.env')) as f:
    for line in f:
        line = line.strip()
        if line.startswith('export '):
            line = line[len('export '):]
        if '=' in line and not line.startswith('#'):
            key, _, val = line.partition('=')
            os.environ.setdefault(key.strip(), val.strip())

# Make the nvm-managed claude CLI visible to the SDK subprocess
NVM_NODE_BIN = os.path.expanduser('~/.nvm/versions/node/v24.15.0/bin')
if NVM_NODE_BIN not in os.environ.get('PATH', ''):
    os.environ['PATH'] = NVM_NODE_BIN + ':' + os.environ.get('PATH', '')

# Reload agent module so the SDK version is picked up
import importlib, agent.agent
importlib.reload(agent.agent)
from agent.agent import Agent

with open(os.path.join(REPO_ROOT, 'officeqa_pro.csv'), newline='', encoding='utf-8') as f:
    pro_questions = list(csv.DictReader(f))

print(f"ANTHROPIC_API_KEY loaded: {bool(os.environ.get('ANTHROPIC_API_KEY'))}")
print(f"Pro questions: {len(pro_questions)}")
print(f"claude CLI: {NVM_NODE_BIN}/claude")
```