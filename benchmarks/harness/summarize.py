"""Collect every trial under jobs/ into results.csv and print reward and cost per (benchmark, condition, model).

Job names are <bench>-<cond>-<model>-<first>-<last> (see run.sh). If a task was run more than once in the same
condition, the last finished trial counts. Agent timeouts and budget stops count as failures (reward 0); a trial whose
error happened before the agent ran (environment or auth trouble) is listed as an error and left out of the score.
"""
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

B = Path(__file__).resolve().parent.parent
AGENT_FAILURES = ("AgentTimeoutError", "NonZeroAgentExitCodeError", "VerifierTimeoutError")


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


INFRA_WORDS = ("usage limit", "rate limit", "rate_limit", "oauth", "authentication", "401", "overloaded",
               "credit balance", "invalid api key")


def infra_error(trial_dir):
    """The reason, if Claude Code stopped on an auth, usage-limit or API-overload error rather than on the task."""
    log = trial_dir / "agent" / "claude-code.txt"
    if not log.exists():
        return None
    last = None
    for line in log.read_text(errors="replace").splitlines():
        if line.startswith("{") and '"type":"result"' in line:
            try:
                last = json.loads(line)
            except ValueError:
                pass
    if not last or not last.get("is_error"):
        return None
    status = last.get("api_error_status")
    text = str(last.get("result", "")).lower()
    if status in (401, 403, 429, 500, 502, 503, 529) or any(w in text for w in INFRA_WORDS):
        return "api_%s: %s" % (status, text[:120])
    return None


def load():
    rows = {}
    for result in sorted(B.glob("jobs/*/*/result.json")):
        job = result.parent.parent.name
        parts = job.split("-")
        if len(parts) < 5 or parts[0] not in ("tb4", "swepro"):
            continue
        bench, cond, model = parts[0], parts[1], parts[2]
        r = json.loads(result.read_text())
        if "task_name" not in r:
            continue
        ar = r.get("agent_result") or {}
        vr = r.get("verifier_result") or {}
        ex = r.get("exception_info") or {}
        reward = (vr.get("rewards") or {}).get("reward")
        status = "ok"
        if ex:
            ran = (result.parent / "agent" / "claude-code.txt").exists() or ar.get("n_output_tokens")
            status = "agent_fail" if ran and (ex.get("exception_type") in AGENT_FAILURES or ar.get("n_output_tokens")) \
                else "error"
        infra = infra_error(result.parent)
        if infra:
            status, ex = "error", dict(ex, exception_type="ClaudeAPI " + infra)
        if ex.get("exception_type") == "VerifierTimeoutError":
            # The task's own tests ran past their time limit on this machine: says nothing about the agent, so the
            # trial is not scored (and not retried, since it would time out again).
            status, reward = "verifier_timeout", None
        if reward is None and status not in ("error", "verifier_timeout"):
            reward = 0.0
        row = dict(bench=bench, cond=cond, model=model, task=r["task_name"], reward=reward, status=status,
                   exception=ex.get("exception_type", ""), cost_usd=ar.get("cost_usd") or 0.0,
                   n_input=ar.get("n_input_tokens"), n_cache=ar.get("n_cache_tokens"),
                   n_output=ar.get("n_output_tokens"), finished_at=r.get("finished_at") or "",
                   trial=str(result.parent.relative_to(B)))
        key = (bench, cond, model, r["task_name"])
        if key not in rows or row["finished_at"] >= rows[key]["finished_at"]:
            rows[key] = row
    return list(rows.values())


def main():
    rows = load()
    with open(B / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["bench"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["bench"], r["model"], r["cond"], r["task"])))
    groups = defaultdict(list)
    for r in rows:
        groups[(r["bench"], r["cond"], r["model"])].append(r)
    total = sum(r["cost_usd"] for r in rows)
    print("%-7s %-6s %-7s %4s %4s %7s %15s %9s %9s %4s" % ("bench", "cond", "model", "n", "pass", "score", "95% CI",
                                                         "cost", "$/trial", "err"))
    for (bench, cond, model), g in sorted(groups.items()):
        scored = [r for r in g if r["status"] not in ("error", "verifier_timeout")]
        k = sum(1 for r in scored if (r["reward"] or 0) >= 1)
        n = len(scored)
        lo, hi = wilson(k, n)
        cost = sum(r["cost_usd"] for r in g)
        print("%-7s %-6s %-7s %4d %4d %6.1f%% %6.1f-%5.1f%% %8.2f$ %8.2f$ %4d" % (
            bench, cond, model, n, k, 100 * k / n if n else 0, 100 * lo, 100 * hi, cost, cost / max(len(g), 1),
            len(g) - n))
    print("total API-equivalent cost: $%.2f over %d trials" % (total, len(rows)))
    if "--errors" in sys.argv:
        for r in rows:
            if r["status"] != "ok":
                print(r["status"], r["exception"], r["trial"])


if __name__ == "__main__":
    main()
