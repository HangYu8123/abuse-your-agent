"""Print the trials still needed to fill a design, one line per (bench, cond, model): "bench cond model task ...".

Usage: missing.py <bench> <first> <last> [models] [conds]
A cell is filled when its last trial ended without an infrastructure error (see summarize.py).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from summarize import B, load

bench, first, last = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
models = sys.argv[4].split(",") if len(sys.argv) > 4 else ["haiku", "sonnet", "opus"]
conds = sys.argv[5].split(",") if len(sys.argv) > 5 else ["base", "skill"]
done = {(r["bench"], r["cond"], r["model"], r["task"].split("/")[-1]) for r in load() if r["status"] != "error"}
tasks = json.loads((B / "tasks.json").read_text())[bench][first:last]
for model in models:
    for cond in conds:
        todo = [t for t in tasks if (bench, cond, model, t) not in done]
        if todo:
            print(bench, cond, model, " ".join(todo))
