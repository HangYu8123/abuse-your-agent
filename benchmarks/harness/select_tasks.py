"""Pick the random task subsets (seed 0). TB4: CPU-only tasks with at most 8 CPUs whose prompt the plugin hook
processes (3 of 66 open with an HTML comment, which the hook skips). SWE-bench Pro: any of the 731 tasks."""
import glob, json, random, re, tomllib, sys
from pathlib import Path
from harbor.models.task.task import Task
AUTO = re.compile(r"^\s*<|<task-notification>|<system-reminder>|\[SYSTEM NOTIFICATION", re.I)
n = int(sys.argv[1]) if len(sys.argv) > 1 else 12
tb = []
for d in sorted(glob.glob("data/tb4/terminal-bench/*")):
    c = tomllib.load(open(d + "/task.toml", "rb")); e = c["environment"]
    if (e.get("gpus") or 0) == 0 and e.get("cpus", 1) <= 8 and not AUTO.search(Task(Path(d)).instruction):
        tb.append(Path(d).name)
swe = sorted(Path(d).name for d in glob.glob("data/swepro/swe-bench-pro/*"))
rng = random.Random(0)
sel = {"tb4": rng.sample(tb, n), "swepro": random.Random(0).sample(swe, n), "tb4_eligible": len(tb)}
json.dump(sel, open("tasks.json", "w"), indent=2)
print(json.dumps(sel, indent=1))
