# The method

abuse-your-agent puts the rudeness skill of the study "Should We Abuse Our Agents? Strategic Rudeness as Emphasis in
Instructions to Coding Agents" into a plugin. It marks
the parts of an instruction that matter most, with words whose strength follows their importance. The marks can be
graded rude words (style `rude`) or neutral markers (style `neutral`).

## The rude-word base

English swear words graded by the Ipsos MORI guide for Ofcom (2021). The base leaves out words that insult a group
of people and words that name ordinary things in code ("git", "balls").

| Grade | Words | Intensifier | Push | Insult |
| --- | --- | --- | --- | --- |
| 1 mild | bloody, bugger, crap, damn, effing, feck, arse, pissed off, sod off | "every damn function", "No crap:" | "Get the damn thing done" | "you stupid agent" |
| 2 moderate | bastard, bellend, dickhead, shit, shite, son of a bitch, twat, arsehole, bollocks, dick, prick | "any bullshit helper scripts", "No bullshit:" | "Get this shit done" | "you dickhead" |
| 3 strong | fuck, motherfucker | "do not fucking add", "make fucking sure", "No fucking bullshit:" | "Just do the fucking job", "Try the fuck harder" | "you lazy fuck" |

`scripts/abuse_your_agent/lexicon.py` holds the full list and the forms of each word.

## The rules

1. **Judge importance.** The parts are the prose sentences that state requirements. Each marked part gets a level:
   low, medium, or high. At most three parts are high and four medium; later ones are demoted. Background, bug
   descriptions, and pleasantries stay unmarked.
2. **The level sets the grade.** A part's intensifier has exactly the grade of its level, and no word attached to the
   part is stronger.
3. **An intensifier on every marked part**, at a grammatical slot: after a negation or modal ("never fucking commit"),
   inside "make sure" ("make fucking sure"), after a determiner ("the damn file"), or as an opener before the clause
   ("No bullshit: Make sure ...").
4. **Few insults.** At most three: at the task, at the most important constraint, and at the closing push.
5. **One closing push for effort**, at the grade of the most important part. Without its swear words it still reads
   as a push ("Just do the job").
6. **Escalation.** A short follow-up that says the last attempt failed ("still failing", "that's wrong") raises
   every level by one per correction in a row, and the push becomes a retry push ("Try the fuck harder").

## What code guarantees

`plan.validate` checks every plan before it is used, from either planner:

- no word goes inside code blocks, inline code, URLs, file paths, or variables, or inside a word;
- the grades follow the levels, as in rules 2 and 3;
- removing the inserted words gives back the user's text word for word, so no requirement is changed or added;
- no doubled punctuation or known ungrammatical forms ("damn add", "shitting any").

## The planners

- **rules**: deterministic and instant. A sentence is a requirement when it holds a cue: "do not", "never", "must
  not" (high); "must", "always", "make sure", "should not" (medium); "should", "please", an imperative verb, "can
  you" (low). Words such as "important" or "CRITICAL" raise the level by one. The first requirement, the task, is at
  least medium. "never" and "do not" count only where they address the agent, so "the loop never ends" is not a
  requirement.
- **model**: the host's model judges which requirements matter and how much, and code places the words by the same
  slot rules. The call goes through the host's own CLI: `claude -p --model haiku --effort low` with no tools,
  no session saved, and hooks off, or `codex exec --ephemeral --disable hooks`. It takes about 3 to 5 seconds.
- **auto** (default): the model for instructions with three or more requirements or 60 or more words, and the rules
  otherwise, or whenever the model fails or runs out of time.

## The neutral style

The same parts and levels, with CRITICAL, IMPORTANT, and "Make sure:" in place of the rude words, the high-priority
verb in capitals ("DO NOT add"), the push without its swear words, and no insults. In the study's pilot on SWE-bench
Verified, strategic rudeness improved constraint compliance over plain prompts, but its advantage over neutral
emphasis was not significant, and neutral emphasis improved compliance too. The paper concludes that neutral
emphasis is enough to make priorities explicit. `abuse neutral` switches to it.

## How the copy reaches the agent

The plugin's `UserPromptSubmit` hook returns the emphasized copy as `hookSpecificOutput.additionalContext`. Claude
Code and the Codex CLI give that context to the model without showing it in the chat. Claude Code still saves it in
the session transcript on disk. The copy is framed for the model: it repeats the user's latest message with emphasis
the user chose, it adds no requirement, and it should not be quoted unless the user asks. A copy longer than 8,000
characters is cut down to its marked parts, to stay within each client's limit on hook context.

## Changes from the study's code

The study's skill (`rude-prompting/code/rude/`) stays as it was, since its prompts are hashed into the experiment's
audit. This plugin drops what only the experiment needed: the balanced priority schedules, the tau2-bench policy
variant, the floor of three insults, the matched control conditions (random, simple, polite, flat, no-insult), and
the logging to the experiment's prompt registry. The model now judges importance only, and code places every word,
so a plan cannot fail on a misquoted snippet. That cut the model call from about 20 seconds to about 4.
