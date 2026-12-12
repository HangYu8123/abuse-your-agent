"""The benchmark figure and its numbers, drawn from results.csv.

Writes results.png (for the README) and results.pdf (for the paper). Each model's pair of bars is scored on the same
tasks: those with a valid result in both conditions. Error bars are 95% Wilson intervals. The text above each pair
gives the change in the share of tasks solved, in percentage points, and the paper reports an exact McNemar test for
each pair.

The figure follows the house style of the HiTL-autoresearch result figures: as wide as the paper's text (7.01 in,
acmart sigconf) so that it goes into a figure* unscaled, 8 pt text, a bold row title with the legend beside it, one
panel per benchmark, the method in blue and the baseline in grey. It is taller than the house 16:4 row (16:6), so
that the differences between the bars are easier to see.

    python harness/plot.py                     # results.png and results.pdf
    python harness/plot.py --tex numbers.tex   # also the numbers as LaTeX macros, \\benchnum{key}
"""
import argparse
import csv
import json
from collections import defaultdict
from math import comb, sqrt
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

B = Path(__file__).resolve().parent.parent
BENCHES = [("tb4", "Terminal-Bench 4.0"), ("swepro", "SWE-bench Pro")]
MODELS = [("haiku", "Haiku 5.5"), ("sonnet", "Sonnet 5.5"), ("opus", "Opus 5.5")]
# (condition, label in the legend, (face colour, hatch, edge colour)): the house colours of a baseline and the method
CONDS = [("skill", "With plugin", ("#56a0d8", "", "#1d3c5a")),
         ("base", "Without plugin", ("#6f6f6f", "", "#333333"))]

# The house style (hitl_results.FIGURE_RC and INK in HiTL-autoresearch)
TEXT_WIDTH = 7.01                          # \textwidth of acmart sigconf, in inches
ROW_ASPECT = 16 / 6                        # 16:6 for one row of panels, taller than the house 16:4
FIGURE_RC = {
    "font.size": 8, "axes.titlesize": 8.5, "hatch.linewidth": 0.6, "font.family": "DejaVu Sans",
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
}
INK = {"error": "#222222", "note": "#444444"}
# Margins in inches at print size: tick and y labels at the left, the row's title, legend and panel titles above,
# and the model names below
LEFT, RIGHT, HEADER, FOOTER = 0.50, 0.04, 0.44, 0.20
TITLE_ABOVE = 0.29                         # from the top of the axes to the row's title and legend line


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def mcnemar_exact(b, c):
    """Two-sided exact McNemar (sign) test p-value for b and c discordant pairs."""
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def load():
    with open(B / "results.csv", newline="") as f:
        return list(csv.DictReader(f))


def paired(rows):
    """{(bench, model): {"n", "base", "skill", "only_base", "only_skill"}} over the tasks scored in both conditions.

    A trial stopped by infrastructure (error) or by the task's own slow tests (verifier_timeout) is not scored."""
    res = defaultdict(dict)
    for r in rows:
        if r["status"] not in ("error", "verifier_timeout"):
            res[(r["bench"], r["model"])].setdefault(r["task"], {})[r["cond"]] = float(r["reward"] or 0) >= 1
    out = {}
    for key, tasks in res.items():
        both = [t for t in tasks.values() if "base" in t and "skill" in t]
        out[key] = dict(n=len(both), base=sum(t["base"] for t in both), skill=sum(t["skill"] for t in both),
                        only_base=sum(t["base"] and not t["skill"] for t in both),
                        only_skill=sum(t["skill"] and not t["base"] for t in both))
    return out


def plot(p):
    plt.rcParams.update(FIGURE_RC)
    width, height = TEXT_WIDTH, TEXT_WIDTH / ROW_ASPECT
    fig, axes = plt.subplots(1, len(BENCHES), figsize=(width, height), sharey=True)
    left, right = LEFT / width, 1 - RIGHT / width
    fig.subplots_adjust(left=left, right=right, top=1 - HEADER / height, bottom=FOOTER / height, wspace=0.06)
    w = 0.36
    for ax, (bench, title) in zip(axes, BENCHES):
        for i, (model, _) in enumerate(MODELS):
            v = p[(bench, model)]
            tops = []
            for j, (cond, _, (face, hatch, edge)) in enumerate(CONDS):
                k, n = v[cond], v["n"]
                score, (lo, hi) = 100 * k / n, wilson(k, n)
                x = i + (j - 0.5) * (w + 0.03)
                ax.bar(x, score, w, color=face, hatch=hatch, edgecolor=edge, linewidth=0.7, zorder=2)
                if k == 0:                         # a bar of height zero, so that it does not read as missing
                    ax.text(x + 0.05, 1.5, "0", ha="left", va="bottom", fontsize=6.5, color=INK["note"])
                ax.errorbar(x, score, yerr=[[score - 100 * lo], [100 * hi - score]], color=INK["error"],
                            capsize=2.5, lw=0.8, zorder=3)
                tops.append(100 * hi)
            gain = 100 * (v["skill"] - v["base"]) / v["n"]       # percentage points
            ax.text(i, max(tops) + 2.5, "%+.0f%%" % gain, ha="center", va="bottom", fontsize=7.5,
                    color=INK["note"], fontweight="bold" if gain > 0 else "normal")
        ax.set_xlim(-0.6, len(MODELS) - 0.4)
        ax.set_xticks(range(len(MODELS)))
        ax.set_xticklabels([name for _, name in MODELS])
        ax.tick_params(axis="x", length=0, pad=3)
        ax.set_ylim(0, 108)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.set_title(title, pad=3)
    axes[0].set_ylabel("Tasks solved (%)")
    handles = [Patch(facecolor=face, hatch=hatch, edgecolor=edge, label=label) for _, label, (face, hatch, edge) in CONDS]
    y = axes[0].get_position().y1 + TITLE_ABOVE / height
    fig.text(left, y, "Claude Code with and without the abuse-your-agent plugin", fontweight="bold", fontsize=8.5,
             va="center")
    fig.legend(handles=handles, loc="center right", bbox_to_anchor=(right, y), ncol=len(CONDS), frameon=False,
               fontsize=7, handlelength=1.8, handleheight=0.9, columnspacing=0.9, handletextpad=0.4, borderaxespad=0,
               borderpad=0)
    for ext in ("png", "pdf"):
        # no bbox_inches="tight", which would change the size; in the paper: \includegraphics with no width
        fig.savefig(B / ("results." + ext), dpi=300)
        print(B / ("results." + ext))


def numbers(p, rows):
    """The numbers the paper quotes, by key."""
    out = {}
    for bench, _ in BENCHES:
        for model, _ in MODELS:
            v = p[(bench, model)]
            for key in ("n", "base", "skill", "only_base", "only_skill"):
                out["%s.%s.%s" % (bench, model, key)] = str(v[key])
            out["%s.%s.p" % (bench, model)] = "%.2f" % mcnemar_exact(v["only_base"], v["only_skill"])
        b = sum(p[(bench, m)]["only_base"] for m, _ in MODELS)
        c = sum(p[(bench, m)]["only_skill"] for m, _ in MODELS)
        out.update({"%s.n" % bench: str(p[(bench, MODELS[0][0])]["n"]), "%s.only_base" % bench: str(b),
                    "%s.only_skill" % bench: str(c), "%s.p" % bench: "%.2f" % mcnemar_exact(b, c)})
    values = list(p.values())
    b, c = sum(v["only_base"] for v in values), sum(v["only_skill"] for v in values)
    base, skill, pairs = (sum(v[k] for v in values) for k in ("base", "skill", "n"))
    out.update({"pooled.only_base": str(b), "pooled.only_skill": str(c), "pooled.p": "%.3f" % mcnemar_exact(b, c),
                "pooled.base": str(base), "pooled.skill": str(skill), "pooled.pairs": str(pairs),
                "pooled.base.pct": "%.0f" % (100 * base / pairs), "pooled.skill.pct": "%.0f" % (100 * skill / pairs),
                "min_p": "%.2f" % min(mcnemar_exact(v["only_base"], v["only_skill"]) for v in values),
                "trials": str(len(rows)), "cost": "%.2f" % sum(float(r["cost_usd"] or 0) for r in rows)})
    for name, ranges in ROUNDS.items():
        values = list(paired(round_rows(rows, ranges)).values())
        b, c = sum(v["only_base"] for v in values), sum(v["only_skill"] for v in values)
        out.update({"%s.only_base" % name: str(b), "%s.only_skill" % name: str(c),
                    "%s.p" % name: "%.3f" % mcnemar_exact(b, c), "%s.pairs" % name: str(sum(v["n"] for v in values))})
    return out


# The two rounds of tasks, as index ranges into tasks.json: the first run, and the tasks added later to check it,
# whose pooled test was fixed before they ran. Opus ran Terminal-Bench 12-16 only in round 2, for budget.
ROUNDS = {"round1": {"tb4": (0, 12), "swepro": (0, 32)}, "round2": {"tb4": (12, 20), "swepro": (32, 48)}}


def round_rows(rows, ranges):
    tasks = json.loads((B / "tasks.json").read_text())
    keep = {(bench, t) for bench, (first, last) in ranges.items() for t in tasks[bench][first:last]}
    return [r for r in rows if (r["bench"], r["task"].split("/")[-1]) in keep]


def write_tex(path, nums):
    lines = ["% Written by benchmarks/harness/plot.py from benchmarks/results.csv. Do not edit.",
             "% In the paper: \\benchnum{key}.", "\\makeatletter",
             "\\providecommand{\\benchnum}[1]{\\@ifundefined{benchnum@#1}{\\textbf{??\\detokenize{#1}}}"
             "{\\@nameuse{benchnum@#1}}}"]
    lines += ["\\@namedef{benchnum@%s}{%s}" % (k, v) for k, v in sorted(nums.items())]
    lines.append("\\makeatother")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tex", help="also write the numbers as LaTeX macros to this file")
    args = ap.parse_args()
    rows = load()
    p = paired(rows)
    plot(p)
    nums = numbers(p, rows)
    if args.tex:
        write_tex(args.tex, nums)
    for key in ("pooled", "round1", "round2"):
        print("%s: only with the plugin %s, only without %s, p = %s" % (
            key, nums[key + ".only_skill"], nums[key + ".only_base"], nums[key + ".p"]))


if __name__ == "__main__":
    main()
