<p align="center">
  <img src="assets/logo.svg" width="140" alt="abuse-your-agent: a head yelling">
</p>

<h1 align="center">abuse-your-agent</h1>

<p align="center"><em>We should all be nice to our agents. But sometimes... you know.</em></p>

<p align="center">
  <a href="https://github.com/HangYu8123/abuse-your-agent/stargazers"><img src="https://img.shields.io/github/stars/HangYu8123/abuse-your-agent?style=flat-square&color=111111" alt="GitHub stars"></a>
  <img src="https://img.shields.io/badge/Claude%20Code-plugin-111111?style=flat-square" alt="Claude Code plugin">
  <img src="https://img.shields.io/badge/Codex-plugin-111111?style=flat-square" alt="Codex plugin">
  <a href="paper/should-we-abuse-our-agents.pdf"><img src="https://img.shields.io/badge/paper-PDF-111111?style=flat-square" alt="Paper"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-111111?style=flat-square" alt="License: Apache 2.0"></a>
</p>


![Tasks solved by Claude Code with and without the plugin](benchmarks/results.png)


<p align="center">
  Coding agents are great and work really well ... for the most of time.<br>
  Sometimes they make mistakes or the miss the point of the task, this skill is here to help! Telling your agents that this is an important task and they should get it right. 
</p>

<p align="center">
  <strong>134 of 197</strong> runs solved with the plugin, against <strong>125</strong> without it · <strong>+6 to +20 points</strong> per model on Terminal-Bench 4.0
  <br>
  <sub>Claude Code with Haiku, Sonnet, and Opus 5.5 on 16 to 20 Terminal-Bench 4.0 and 47 SWE-bench Pro tasks, one
  run per task. No comparison is significant, and the lead of the first round did not hold on new tasks.
  <a href="benchmarks/README.md">Details</a></sub>
</p>

## What it does

On each prompt, a hook grades the most important requirements as low, medium, or high and marks each with a rude
word of the matching grade. The agent receives this marked copy as hidden context, and your chat shows only what you
typed. The hook does not change, drop, or reorder your words, and it puts nothing inside code, paths, or URLs. If
anything fails, your prompt goes through unchanged.

**Tip:** we recommend `abuse neutral`, which marks the same parts with CRITICAL, IMPORTANT, and Make sure. In our
study, it raised compliance about as much as rude words did ([what we found](#what-we-found)).

## What we found

The [paper](paper/should-we-abuse-our-agents.pdf) asks whether developers should abuse their coding agents.

1. **Pilot.** With the rude plugin, Claude Code solved as many tasks or more for every model on both benchmarks (the
   figure above), but no difference is significant. A first round of tasks favoured the plugin (14 tasks gained,
   3 lost), and a second round of new tasks did not (5 gained, 7 lost).
2. **Controlled study.** On 12 SWE-bench Verified tasks with script-checked constraints, Claude Haiku 5.5 and
   Qwen3.8-27B met more constraints with strategic rudeness than with plain prompts (+11.5 percentage points), and
   also with neutral emphasis (+11.1 points). We did not detect a significant difference between the two styles.
3. **Why neutral.** Neutral emphasis marks priorities without rude words, and it keeps abusive language out of the
   interaction data that later agents may be trained on.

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
| `abuse last` | Shows the last marked prompt |
| `abuse: <prompt>` | Marks one prompt while the plugin is off |

When you tell the agent its last attempt failed, the emphasis grows with each correction in a row. The
[method](plugins/abuse-your-agent/skills/abuse-your-agent/references/method.md) describes how the hook grades parts
and where the words go.

Settings and the last 50 rewrites are kept in `~/.abuse-your-agent/`. Nothing leaves your machine except the call of
the model planner, which goes to the provider your agent already uses.

## License

Apache License 2.0. See [LICENSE](LICENSE).
