"""Bar plot of pass rate per benchmark and model, without vs with the abuse-your-agent skill.

Both conditions are our own runs (Claude Code 2.1.340, high effort, Harbor) on the seed-0 task subset. Each model's
pair of bars is scored on the same tasks: those with a valid result in both conditions. Error bars are 95% Wilson
intervals; the line under each pair gives the exact McNemar p-value on the discordant tasks.
"""
import sys
from collections import defaultdict
from math import comb
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from summarize import load, wilson

B = Path(__file__).resolve().parent.parent
TITLES = {"tb4": "Terminal-Bench 4.0", "swepro": "SWE-bench Pro"}
MODELS = [("haiku", "Haiku 5.5"), ("sonnet", "Sonnet 5.5"), ("opus", "Opus 5.5")]
CONDS = [("base", "Without skill", "#2a78d6"), ("skill", "With skill", "#eb6834")]
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p-value for b and c discordant pairs."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def paired():
    """{(bench, model): {"n", "base", "skill", "only_base", "only_skill"}} over tasks run in both conditions."""
    res = defaultdict(dict)
    for r in load():
        if r["status"] not in ("error", "verifier_timeout"):
            res[(r["bench"], r["model"])].setdefault(r["task"], {})[r["cond"]] = (r["reward"] or 0) >= 1
    out = {}
    for key, tasks in res.items():
        both = [t for t in tasks.values() if "base" in t and "skill" in t]
        if both:
            out[key] = dict(n=len(both), base=sum(t["base"] for t in both), skill=sum(t["skill"] for t in both),
                            only_base=sum(t["base"] and not t["skill"] for t in both),
                            only_skill=sum(t["skill"] and not t["base"] for t in both))
    return out


def main():
    p = paired()
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK2, "xtick.color": INK2,
                         "ytick.color": INK2, "text.color": INK})
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), sharey=True, facecolor=SURFACE)
    w = 0.36
    for ax, bench in zip(axes, ["tb4", "swepro"]):
        ax.set_facecolor(SURFACE)
        labels = []
        for i, (model, name) in enumerate(MODELS):
            v = p.get((bench, model))
            if not v:
                labels.append(name)
                continue
            for j, (cond, _, color) in enumerate(CONDS):
                k, n = v[cond], v["n"]
                score, (lo, hi) = 100 * k / n, wilson(k, n)
                x = i + (j - 0.5) * (w + 0.02)
                ax.bar(x, score, w, color=color, linewidth=0, zorder=2)
                ax.errorbar(x, score, yerr=[[score - 100 * lo], [100 * hi - score]], fmt="none", ecolor=INK2,
                            elinewidth=1, capsize=3, zorder=3)
                ax.text(x, 100 * hi + 1.5, "%.0f\n%d/%d" % (score, k, n), ha="center", va="bottom", fontsize=8,
                        color=INK2)
            labels.append("%s\np = %.2f" % (name, mcnemar_exact(v["only_base"], v["only_skill"])))
        ax.set_xticks(range(len(MODELS)), labels, color=INK)
        ax.set_title(TITLES[bench], color=INK, fontsize=11, loc="left")
        ax.set_ylim(0, 115)
        ax.set_yticks(range(0, 101, 20))
        ax.yaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_ylabel("Tasks solved (%)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in CONDS]
    fig.legend(handles, [l for _, l, _ in CONDS], loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.0))
    b, c = sum(v["only_base"] for v in p.values()), sum(v["only_skill"] for v in p.values())
    fig.text(0.01, 0.005, "Claude Code 2.1.340, high effort, Harbor; random task subset, one run per task, same tasks in "
                          "both conditions. 95%% Wilson CI; p: exact McNemar test.\nAll six pooled: tasks solved only "
                          "with the skill %d, only without it %d (p = %.3f)." % (c, b, mcnemar_exact(b, c)),
             fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.06, 1, 0.93))
    out = B / "results.png"
    fig.savefig(out, dpi=160, facecolor=SURFACE)
    print(out)


if __name__ == "__main__":
    main()
