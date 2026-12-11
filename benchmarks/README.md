# Benchmarks

This folder tests the abuse-your-agent plugin on two public coding-agent benchmarks, Terminal-Bench 4.0 and
SWE-bench Pro. It runs Claude Haiku 5.5, Sonnet 5.5 and Opus 5.5 under two conditions, without the plugin and with
it. Both conditions run on the same tasks with the same setup. The baseline was run here rather than taken from
published scores, since those come from other task sets and settings.

![Tasks solved with and without the plugin](results.png)

## Results

Only tasks with a valid result in both conditions are counted. The p column is an exact McNemar test on the tasks
where the two conditions disagree.

| Benchmark | Model | Without plugin | With plugin | p |
| --- | --- | --- | --- | --- |
| Terminal-Bench 4.0 | Haiku 5.5 | 0/12 | 2/12 | 0.50 |
| | Sonnet 5.5 | 4/12 | 6/12 | 0.50 |
| | Opus 5.5 | 6/12 | 8/12 | 0.62 |
| SWE-bench Pro | Haiku 5.5 | 17/31 | 20/31 | 0.38 |
| | Sonnet 5.5 | 22/31 | 23/31 | 1.00 |
| | Opus 5.5 | 27/31 | 28/31 | 1.00 |

- **Per comparison.** With the plugin, each model solved as many tasks or more in all six comparisons. No single
  comparison is significant.
- **Pooled.** Across all six comparisons, 14 tasks were solved only with the plugin and 3 only without it (sign test,
  p = 0.013). The pooling was chosen after the results were in, so treat this as a lead to replicate, not a finding.
  - Terminal-Bench alone: 7 against 1 (p = 0.070).
  - SWE-bench Pro alone: 7 against 2 (p = 0.18).
- **Baseline against published scores.** Without the plugin, the Terminal-Bench baseline here is lower than
  Anthropic's published scores:

  | Model | Here | Published |
  | --- | --- | --- |
  | Haiku | 0% | 24.8% |
  | Sonnet | 33% | 43.0% |
  | Opus | 50% | 64.2% |

  The published scores come from the full task set under another setup, so the plugin is compared only against the
  baseline run here.

The runs used 264 trials and cost $200.05 at API prices. They were paid from a Claude subscription.

## Setup

- **Agent.** Claude Code 2.1.340 at high effort, run by [Harbor](https://github.com/laude-institute/harbor) 0.28.0
  in Docker, with web search turned off.
- **Budget cap per trial.** $15 for Opus, $10 for Sonnet and $5 for Haiku.
- **Tasks.** A random subset of each benchmark, picked with seed 0 by `harness/select_tasks.py` (see `tasks.json`):
  - Terminal-Bench 4.0: the first 12 tasks of the subset. Tasks that need a GPU or more than 8 CPUs are left out, and
    so are the 3 tasks whose prompts open with an HTML comment, which the plugin's hook skips.
  - SWE-bench Pro: the first 32 tasks of the subset.
- **Without the plugin.** `ClaudeCodePlain` runs Harbor's stock Claude Code agent.
- **With the plugin.** `ClaudeCodeAYA` adds the plugin:
  - Before each trial, it runs the plugin's own `UserPromptSubmit` hook, unmodified, on the host. The hook uses its
    default settings: rude style, auto planner, strong level.
  - A `UserPromptSubmit` hook in the container's Claude Code settings hands the model that output. The model
    therefore gets exactly the additional context the installed plugin would give.
  - The plugin's skill is installed in the container too.
  - The hook output is cached per prompt, so all three models get the same emphasized copy.
- **SWE-bench Pro prompt.** SWE-bench Pro prompts open with `<`, which the hook skips. Both conditions therefore get
  the lead-in sentence "Resolve the issue described below in the code repository at /app." (`harness/swepro_prompt.j2`).
- **Scoring.** `harness/summarize.py` sorts trials as follows:
  - An agent that times out or crashes counts as a failure.
  - Trials stopped by infrastructure problems, such as API rate limits or failed container setup, are left out and
    were rerun.
  - One SWE-bench Pro task, `gravitational/teleport-32bcd71`, is left out (4 trials). Its own tests ran past the
    verifier's time limit on this machine, which says nothing about the agent. So SWE-bench Pro counts 31 tasks.

## Caveats

- Each task ran once per condition, so the differences per model are 1 to 3 tasks. Repeated runs per task would
  separate the plugin's effect from run-to-run variance.
- The task subsets are small: 12 Terminal-Bench tasks and 31 SWE-bench Pro tasks.
- The plugin was tested only with its default settings. The neutral style was not tested.

## Reproduce

You need:

- Docker, with your user in the `docker` group (`run.sh` uses `sg docker`).
- Python 3.12 and [uv](https://docs.astral.sh/uv/).
- Claude Code logged in on the host. Each trial reads the access token from `~/.claude/.credentials.json`.

```sh
cd benchmarks
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python harbor==0.28.0 matplotlib
.venv/bin/harbor dataset download terminal-bench/terminal-bench@4.0.0 -o data/tb4
.venv/bin/harbor dataset download scale-ai/swe-bench-pro -o data/swepro

# Optional: precompute the hook's output for the first 32 tasks of each benchmark.
PYTHONPATH=harness .venv/bin/python harness/precompute_hooks.py 32

# run.sh <tb4|swepro> <skill|base> <haiku|sonnet|opus> <first> <last> [concurrency]
./run.sh tb4 base opus 0 12
./run.sh tb4 skill opus 0 12
./run.sh swepro base opus 0 32 3

# Rerun cells that are missing or stopped by infrastructure errors, while total spend is under $200.
harness/fill.sh 3 200 swepro 0 32

.venv/bin/python harness/summarize.py   # writes results.csv and prints scores and cost
.venv/bin/python harness/plot.py        # writes results.png and results.pdf from results.csv
```

`tasks.json` is committed. `harness/select_tasks.py` writes it again from the downloaded datasets.

## Files

| Path | What it holds |
| --- | --- |
| `results.png`, `results.pdf` | The plot above, drawn from `results.csv` by `harness/plot.py`; the PDF is the paper's Figure 2 |
| `results.csv` | One row per trial: reward, status, cost and token counts. `trial` names the Harbor trial folder under `jobs/`, which is not committed (2.8 GB of logs). |
| `run.sh` | Runs one Harbor job for a benchmark, condition, model and task range |
| `tasks.json` | The seed-0 task subsets |
| `harness/aya_agent.py` | The two Harbor agents |
| `harness/aya_settings.json` | The container's Claude Code settings with the hook |
| `harness/swepro_prompt.j2` | The SWE-bench Pro prompt template, used in both conditions |
| `harness/summarize.py`, `harness/plot.py` | Scoring, `results.csv`, and the plot |
| `harness/missing.py`, `harness/fill.sh` | Find and rerun missing trials |
| `harness/select_tasks.py`, `harness/precompute_hooks.py` | Task selection and hook caching |
| `harness/cleanup.sh`, `harness/watch.sh` | Disk cleanup, and a monitor that stops all runs past a spend limit |
