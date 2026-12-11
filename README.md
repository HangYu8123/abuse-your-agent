# abuse-your-agent

abuse-your-agent is a plugin for Claude Code and Codex. It emphasizes the requirements that matter most in your
prompts. On each prompt, a hook grades the most important requirements as low, medium, or high, and marks each with a
rude word of the matching grade. It also adds a closing push for effort. The hook sends this emphasized copy to the
agent as hidden context, so the chat in Claude Code and the Codex CLI shows only what you typed.

For instance, you type this prompt.

```text
Fix the failing date parser in utils/dates.py. Do not add new test files. Make sure all existing tests pass.
Keep the change small.
```

The agent also receives this copy, which the chat does not show.

```text
Fix the fucking failing date parser in utils/dates.py, you stupid motherfucker. No bullshit: Do not add new test
files. Make fucking sure all existing tests pass, you useless fuck. No bullshit: Keep the change small. Get this
fucking right, you lazy fuck.
```

The plugin never changes, drops, or reorders your words. Before the hook sends a copy, code checks that removing the
inserted words gives back your text word for word, and that no word falls inside code, URLs, file paths, or
variables. To avoid rude words, `abuse neutral` marks the same parts with CRITICAL, IMPORTANT, and Make sure. In the
study behind this plugin, no significant difference in constraint compliance was detected between the two styles
(see [Background](#background)).

## Install

The plugin needs Python 3.8 or later on `PATH` and uses only its standard library. On Windows, Claude Code runs the
hook in Git Bash, and Codex runs `python` from PowerShell.

### Install in Claude Code

```sh
claude plugin marketplace add HangYu8123/abuse-your-agent
claude plugin install abuse-your-agent@abuse-your-agent
```

Start a new session. To install from a local clone, give the path of the clone in place of
`HangYu8123/abuse-your-agent`. To try the plugin for one session without installing it, run
`claude --plugin-dir "<clone>/plugins/abuse-your-agent"`.

### Install in Codex

```sh
codex plugin marketplace add HangYu8123/abuse-your-agent
codex plugin add abuse-your-agent@abuse-your-agent
```

Start a new session, then trust the plugin's hook with `/hooks` in the CLI or **Settings > Hooks** in the desktop
app. Codex asks again after the plugin's files change.

### Install the skill alone

A copy of `plugins/abuse-your-agent/skills/abuse-your-agent/` in `~/.claude/skills/` or `~/.codex/skills/` provides the commands and
`rewrite` without the hook, so nothing is added to your prompts. In that case, `status` reports that the hook has not
run.

## Use the plugin

The plugin is on after install. To change a setting, type its command as a whole prompt. The hook applies the command
and stops the prompt there, so no model turn is spent.

| Prompt | What it does |
| --- | --- |
| `abuse status` | Shows whether the plugin is on, its settings, and when the hook last ran |
| `abuse off` / `abuse on` | Turns the plugin off or on in every session |
| `abuse neutral` / `abuse rude` | Switches to neutral markers, or back to rude words (the default) |
| `abuse level mild` / `moderate` / `strong` | Caps the strongest grade of word |
| `abuse planner auto` / `model` / `rules` | Chooses who judges importance (see [How it works](#how-it-works)) |
| `abuse last` | Shows the last emphasized prompt |
| `abuse: <prompt>` | Emphasizes this one prompt while the plugin is off |

`/abuse-your-agent <command>` in Claude Code and `$abuse-your-agent <command>` in Codex work the same way. When you
ask in your own words, such as "turn the rude mode off", the agent runs the same commands through the skill.

When you tell the agent that its last attempt failed, such as "still failing" or "that's wrong", the emphasis grows
with each correction in a row. The closing push then asks for another attempt, up to "Try the fuck harder".

## How it works

- **Who judges importance.** `auto` (the default) uses the rule planner for short prompts, and the model planner for
  prompts with three or more requirements or 60 or more words. The rule planner grades each sentence by its cue
  words, such as never, do not, must, make sure, or an imperative verb. The model planner asks the host's own model
  through its CLI (`claude -p` with Haiku at low effort, or `codex exec`), with the tools and hooks of that nested run
  turned off. In tests on Windows, the model planner added about 4 seconds per prompt in Claude Code and about 6
  seconds in Codex. On any failure, the rule planner takes over.
- **Where the words go.** Code places every word at a grammatical slot, such as "do not fucking add", "make fucking
  sure", "every damn function", or "No bullshit: Keep ...". The grade of the word matches the importance of the part.
  Each copy holds at most three insults and one closing push. The [method](plugins/abuse-your-agent/skills/abuse-your-agent/references/method.md)
  lists the rules.
- **How the copy stays hidden.** The hook returns the copy as `UserPromptSubmit` additional context. Claude Code and
  the Codex CLI pass this context to the model without showing it in the chat. Claude Code still saves the copy in the
  session transcript on disk. `abuse last` shows the latest copy on request. The copy tells the agent not to quote it
  unless you ask, and to answer in its usual tone. A copy longer than 8,000 characters is reduced to its marked parts.
- **When something fails.** On any error, a missing Python, or a timeout, your prompt goes through unchanged.

## Settings and privacy

| Path | What it holds |
| --- | --- |
| `~/.abuse-your-agent/config.json` | The settings |
| `~/.abuse-your-agent/history.jsonl` | The last 50 rewrites, each with your prompt and its emphasized copy |
| `~/.abuse-your-agent/sessions/` | The number of corrections in a row in each session, by hashed session id |

`ABUSE_YOUR_AGENT_HOME` moves this folder. `ABUSE_YOUR_AGENT=off` turns the hook off for one shell. Nothing leaves
your machine except the call of the model planner, which sends the prompt to the provider your agent already uses
through that agent's CLI.

## Background

The plugin packages the rudeness skill of the study "Should We Abuse Our Agents? Strategic Rudeness as Emphasis in
Instructions to Coding Agents" ([paper](paper/should-we-abuse-our-agents.pdf)). In the study's pilot on 12 SWE-bench
Verified tasks, both strategic rudeness and neutral emphasis improved compliance over plain prompts across all
applicable constraints. No significant difference in compliance was detected between strategic rudeness and neutral
emphasis. The paper concludes that neutral emphasis is enough to make
priorities explicit. Both styles mark the same parts at the same levels, so you can compare them on your own work.

## Benchmarks

[`benchmarks/`](benchmarks/README.md) tests the plugin with its defaults on Terminal-Bench 4.0 (12 tasks) and
SWE-bench Pro (31 tasks). It runs Claude Haiku 5.5, Sonnet 5.5 and Opus 5.5 with and without the plugin on the same
tasks. With the plugin, each model solved as many tasks or more in all six comparisons. No single comparison is
statistically significant, and each task ran once per condition. The folder has the results, the caveats and the
harness to rerun the test.

## Development

```sh
python -m unittest discover -s tests
python plugins/abuse-your-agent/skills/abuse-your-agent/scripts/abuse.py rewrite "Fix the bug. Do not touch the tests."
```

| Path | What it holds |
| --- | --- |
| `plugins/abuse-your-agent/` | The plugin, with its manifests for Claude Code (`.claude-plugin/`) and Codex (`.codex-plugin/`) |
| `.../skills/abuse-your-agent/SKILL.md` | The skill, with its commands and how the agent treats the copy |
| `.../skills/abuse-your-agent/scripts/abuse_your_agent/` | `lexicon.py` (the graded word base), `plan.py` (validation and rendering), `planners.py` (the rule and model planners), `hook.py`, and `cli.py` |
| `.../skills/abuse-your-agent/references/` | The method, and the prompt of the model planner |
| `.../hooks/` | `hooks.json` for Claude Code, `codex.json` for Codex, and `run-hook.sh`, which finds Python |
| `.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json` | The marketplaces of Claude Code and Codex, which list the plugin |
| `paper/should-we-abuse-our-agents.pdf` | The paper of the study |
| `tests/` | The tests |
| `benchmarks/` | The benchmark harness and results |

## Uninstall

```sh
claude plugin uninstall abuse-your-agent@abuse-your-agent
codex plugin remove abuse-your-agent@abuse-your-agent
```

Then delete `~/.abuse-your-agent/`.

## License

Apache License 2.0. See [LICENSE](LICENSE).
