# Benchmarks

This folder tests the abuse-your-agent plugin on two public coding-agent benchmarks, Terminal-Bench 4.0 and
SWE-bench Pro. It runs Claude Haiku 5.5, Sonnet 5.5 and Opus 5.5 under two conditions, without the plugin and with
it. Both conditions run on the same tasks with the same setup. The baseline was run here rather than taken from
published scores, since those come from other task sets and settings.

![Tasks solved with and without the plugin](results.png)

## Results

No significant effect of the plugin was found.

Only tasks with a valid result in both conditions are counted. The p column is an exact McNemar test on the tasks
where the two conditions disagree.

| Benchmark | Model | Without plugin | With plugin | p |
| --- | --- | --- | --- | --- |
| Terminal-Bench 4.0 | Haiku 5.5 | 3/20 | 5/20 | 0.69 |
| | Sonnet 5.5 | 7/20 | 11/20 | 0.22 |
| | Opus 5.5 | 9/16 | 10/16 | 1.00 |
| SWE-bench Pro | Haiku 5.5 | 29/47 | 30/47 | 1.00 |
| | Sonnet 5.5 | 35/47 | 36/47 | 1.00 |
| | Opus 5.5 | 42/47 | 42/47 | 1.00 |

- **Per comparison.** With the plugin, each model solved as many tasks or more in all six comparisons. No single
  comparison is significant.
- **Pooled.** Across all six comparisons, 19 tasks were solved only with the plugin and 10 only without it (sign
  test, p = 0.14).
  - Terminal-Bench alone: 12 against 5 (p = 0.14).
  - SWE-bench Pro alone: 7 against 5 (p = 0.77).
- **The early result did not replicate.** The tasks ran in two rounds:

  | Round | Tasks | Only with plugin | Only without | p |
  | --- | --- | --- | --- | --- |
  | 1 | Terminal-Bench 0–12, SWE-bench Pro 0–32 | 14 | 3 | 0.013 |
  | 2 | Terminal-Bench 12–20, SWE-bench Pro 32–48 | 5 | 7 | 0.77 |

  - In round 1, the choice to pool the six comparisons was made after the results were in.
  - Round 2 used new tasks, and the same pooled test was fixed before they ran, so it is an independent check. It
    shows no effect.
  - The round-1 result is best read as chance, made to look stronger by choosing the pooling afterward.
- **Baseline against published scores.** Without the plugin, the Terminal-Bench baseline here is lower than
  Anthropic's published scores:

  | Model | Here | Published |
  | --- | --- | --- |
  | Haiku | 15% | 24.8% |
  | Sonnet | 35% | 43.0% |
  | Opus | 56% | 64.2% |

  The published scores come from the full task set under another setup, so the plugin is compared only against the
  baseline run here.

The runs used 400 trials and cost $332.19 at API prices. They were paid from a Claude subscription.

## Setup

- **Agent.** Claude Code 2.1.340 at high effort, run by [Harbor](https://github.com/laude-institute/harbor) 0.28.0
  in Docker, with web search turned off.
- **Budget cap per trial.** $15 for Opus, $10 for Sonnet and $5 for Haiku.
- **Tasks.** A random subset of each benchmark, picked with seed 0 by `harness/select_tasks.py` (see `tasks.json`):
  - Terminal-Bench 4.0: the first 20 tasks of the subset for Haiku and Sonnet, and the first 16 for Opus. Opus costs
    about $4 a trial here, so its last 4 tasks were cut to stay within the budget. Tasks that need a GPU or more than
    8 CPUs are left out, and so are the 3 tasks whose prompts open with an HTML comment, which the plugin's hook
    skips.
  - SWE-bench Pro: the first 48 tasks of the subset.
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
  - Trials stopped by infrastructure problems, such as API rate limits, the account's spend limit, or failed
    container setup, are left out and were rerun.
  - One SWE-bench Pro task, `gravitational/teleport-32bcd71`, is left out (4 trials). Its own tests ran past the
    verifier's time limit on this machine, which says nothing about the agent. So SWE-bench Pro counts 47 tasks.

## Caveats

- Each task ran once per condition, so differences of a few tasks are within run-to-run variance. Repeated runs per
  task would measure that variance directly.
- The task subsets are small: 16 to 20 Terminal-Bench tasks and 47 SWE-bench Pro tasks.
- The plugin was tested only with its default settings. The neutral style was not tested.
- The two conditions did not run at the same time. In round 1 the runs with the plugin came first, and in round 2
  the runs without it came first.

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

# Optional: precompute the hook's output for the first 48 tasks of each benchmark.
PYTHONPATH=harness .venv/bin/python harness/precompute_hooks.py 48

# run.sh <tb4|swepro> <skill|base> <haiku|sonnet|opus> <first> <last> [concurrency]
./run.sh tb4 base opus 0 12
./run.sh tb4 skill opus 0 12
./run.sh swepro base opus 0 32 3

# Rerun cells that are missing or stopped by infrastructure errors, while total spend is under $200.
harness/fill.sh 3 200 swepro 0 32

.venv/bin/python harness/summarize.py   # writes results.csv and prints scores and cost
.venv/bin/python harness/plot.py        # writes results.png and results.pdf from results.csv
```

`harness/plot.py --tex numbers.tex` also writes the quoted numbers, including both rounds, as LaTeX macros
(`\benchnum{key}`).

`tasks.json` is committed. `harness/select_tasks.py` writes it again from the downloaded datasets.

## Files

| Path | What it holds |
| --- | --- |
| `results.png`, `results.pdf` | The plot above, drawn from `results.csv` by `harness/plot.py`; the PDF is the paper's Figure 2 |
| `results.csv` | One row per trial: reward, status, cost and token counts. `trial` names the Harbor trial folder under `jobs/`, which is not committed (several GB of logs). |
| `run.sh` | Runs one Harbor job for a benchmark, condition, model and task range |
| `tasks.json` | The seed-0 task subsets |
| `harness/aya_agent.py` | The two Harbor agents |
| `harness/aya_settings.json` | The container's Claude Code settings with the hook |
| `harness/swepro_prompt.j2` | The SWE-bench Pro prompt template, used in both conditions |
| `harness/summarize.py`, `harness/plot.py` | Scoring, `results.csv`, and the plot |
| `harness/missing.py`, `harness/fill.sh` | Find and rerun missing trials |
| `harness/select_tasks.py`, `harness/precompute_hooks.py` | Task selection and hook caching |
| `harness/cleanup.sh`, `harness/watch.sh` | Disk cleanup, and a monitor that stops all runs past a spend limit |
