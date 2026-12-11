"""Run the plugin hook once on every selected task's prompt (as Harbor will render it) and cache the output, so every
model gets the same emphasized copy and no two jobs race to compute it."""
import hashlib
import json
import sys
from pathlib import Path

from harbor.models.task.task import Task
from harbor.utils.templating import render_prompt_template

from aya_agent import CACHE, hook_output

B = Path(__file__).resolve().parent.parent
DATA = {"tb4": B / "data/tb4/terminal-bench", "swepro": B / "data/swepro/swe-bench-pro"}
TEMPLATE = {"swepro": B / "harness/swepro_prompt.j2"}

tasks = json.loads((B / "tasks.json").read_text())
for bench, names in tasks.items():
    if not isinstance(names, list):
        continue
    for name in names[: int(sys.argv[1]) if len(sys.argv) > 1 else None]:
        instruction = Task(DATA[bench] / name).instruction
        if bench in TEMPLATE:
            instruction = render_prompt_template(TEMPLATE[bench], instruction)
        key = hashlib.sha256(instruction.encode("utf-8")).hexdigest()[:16]
        cached = (CACHE / ("%s.json" % key)).exists()
        out = hook_output(instruction)
        meta = json.loads((CACHE / ("%s.json" % key)).read_text())
        print("%-6s %-45s %s planner=%-6s ctx=%5d %s" % (bench, name[:45], "cached" if cached else "new   ",
              meta.get("planner"), len(out["hookSpecificOutput"]["additionalContext"]) if out else 0,
              "" if out else "NO HOOK OUTPUT"), flush=True)
