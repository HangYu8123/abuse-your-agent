# abuse-your-agent

![Tasks solved by Claude Code with and without the plugin](benchmarks/results.png)

A plugin for Claude Code and Codex that finds the requirements that matter most in each prompt and stresses them,
with rude words by default or neutral markers if you prefer.

With the plugin, Claude Code solved more tasks for every model on both benchmarks: 87 of 129 runs on 12
Terminal-Bench 4.0 and 31 SWE-bench Pro tasks with Haiku, Sonnet and Opus 5.5, against 76 without it. This is a
small pilot with one run per task, and no single comparison is significant on its own. See
[benchmarks](benchmarks/README.md) for the setup and caveats.

## What it does

You type this prompt.

```text
Fix the failing date parser in utils/dates.py. Do not add new test files. Make sure all existing tests pass.
Keep the change small.
```

The agent also receives this copy as hidden context. Your chat shows only what you typed.

```text
Fix the fucking failing date parser in utils/dates.py, you stupid motherfucker. No bullshit: Do not add new test
files. Make fucking sure all existing tests pass, you useless fuck. No bullshit: Keep the change small. Get this
fucking right, you lazy fuck.
```

Your words are never changed, dropped or reordered, and nothing goes inside code, paths or URLs. If anything fails,
your prompt goes through unchanged.

Prefer no profanity? `abuse neutral` marks the same parts with CRITICAL, IMPORTANT and Make sure. In our controlled
study ([paper](paper/should-we-abuse-our-agents.pdf)), neutral emphasis also raised constraint compliance, and we did
not detect a significant difference between the two styles.

## Install

Needs Python 3.8 or later on `PATH`.

```sh
# Claude Code
claude plugin marketplace add HangYu8123/abuse-your-agent
claude plugin install abuse-your-agent@abuse-your-agent

# Codex (then trust the hook with /hooks)
codex plugin marketplace add HangYu8123/abuse-your-agent
codex plugin add abuse-your-agent@abuse-your-agent
```

Start a new session. The plugin is on after install.

## Use

Type a command as a whole prompt. It runs without spending a model turn.

| Prompt | What it does |
| --- | --- |
| `abuse status` | Shows the settings and when the hook last ran |
| `abuse off` / `abuse on` | Turns the plugin off or on |
| `abuse neutral` / `abuse rude` | Switches between neutral markers and rude words |
| `abuse level mild` / `moderate` / `strong` | Caps the strongest word |
| `abuse last` | Shows the last emphasized prompt |
| `abuse: <prompt>` | Emphasizes one prompt while the plugin is off |

When you tell the agent its last attempt failed, the emphasis grows with each correction in a row. The
[method](plugins/abuse-your-agent/skills/abuse-your-agent/references/method.md) describes how parts are graded and
where words go.

Settings and the last 50 rewrites are kept in `~/.abuse-your-agent/`. Nothing leaves your machine except the
importance planner's call to the model your agent already uses.

## License

Apache License 2.0. See [LICENSE](LICENSE).
