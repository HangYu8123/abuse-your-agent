"""The planners. Each finds the requirements of an instruction and grades them; `place` then puts the words, and the
result is a plan (see plan.py) that `plan.validate` accepts.

rules  Deterministic and instant. It grades each requirement sentence of the prose by its cue words ("never",
       "do not", "must", "make sure", an imperative verb, "important", ...).
model  The method's judgment: a language model, through the host's own CLI (`claude -p` or `codex exec`, with the
       nested run's hooks off), picks the requirements that matter most and grades them. It only judges; code places
       the words, so the user's text is never changed.
auto   The rule planner for short instructions, the model planner for longer ones with several requirements. The rule
       planner takes over whenever the model planner fails or runs out of time.

`place` keeps the levels graded (at most three high and four medium parts) and puts each word at a grammatical slot:
"fucking" after a negation or modal ("do not fucking add", "make fucking sure"), "damn" after a determiner ("every
damn function"), or an opener before the clause ("No bullshit: Make sure ..."). It insults the task and the most
important constraint, and closes with one push for effort.
"""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import lexicon
from . import plan as planmod

HERE = Path(__file__).resolve().parent
PROMPT_FILE = HERE.parents[1] / "references" / "planner-prompt.md"
INNER_ENV = "ABUSE_YOUR_AGENT_INNER"
SYSTEM = ("You judge which requirements of a user's instruction to an AI agent matter most. You answer at once with "
          "one JSON object and nothing else.")
AUTO_MODEL_MIN_REQUIREMENTS = 3
AUTO_MODEL_MIN_WORDS = 60
MAX_PARTS = 10
LEVEL_CAPS = {3: 3, 2: 4}

# --- sentences and cues ---------------------------------------------------------------------------------------------

_SENT_SPLIT = re.compile(r"([.!?][\"')\]]*)\s+(?=[A-Z0-9\"'`(\[])")
_ABBREV = re.compile(r"(?i)\b(?:e\.g|i\.e|etc|vs|cf|approx|incl|no|fig|eq)\.$")
_LIST_MARK = re.compile(r"^\s*(?:[-*+•]|\d+[.)]|[a-z][.)])\s+")
_HEADING = re.compile(r"^\s*#{1,6}\s")
_NOT_REQUIREMENT_VERBS = r"(?:know|understand|think|see|get\s+why|remember|recall|care|mind|like|believe)"

# (pattern, level, slot): the cue is the group "cue" when the pattern has one, else the whole match. Slot "after"
# puts the intensifier right after the cue, "inside" between its words ("make fucking sure"), and "none" leaves the
# slot to a determiner or an opener. "do not" and "never" count only where they address the agent, so a bug report's
# "it never returns" is not marked.
_CUES = [
    (r"\bunder no circumstances\b", 3, "none"),
    (r"\b(?:must|shall|should)\s+never\b|\bmust\s+not\b|\bmustn't\b|\bshall\s+not\b", 3, "after"),
    (r"(?:^|\b(?:you|we|i|please|and|but|so|then|also|just)\s+|[,;:]\s+)(?P<cue>do\s+not|don't|never)\b"
     r"(?!\s+%s\b)" % _NOT_REQUIREMENT_VERBS, 3, "after"),
    (r"\bshould\s+not\b|\bshouldn't\b|\bmay\s+not\b", 2, "after"),
    (r"\bmust\b|\balways\b|\bhas\s+to\b|\bhave\s+to\b|\bneeds?\s+to\b|\bbe\s+sure\s+to\b|\bis\s+required\b"
     r"|\bare\s+required\b", 2, "after"),
    (r"\bmake\s+sure\b", 2, "inside"),
    (r"\bensure\b|\bonly\b(?=\s+(?:change|edit|modify|touch|use|run|return|write|add))", 2, "none"),
    (r"\bshould\b", 1, "after"),
    (r"\btry\s+to\b|\bremember\s+to\b|\bplease\b|\bavoid\b|\bprefer\b", 1, "none"),
    (r"^(?:can|could|would|will)\s+you\b", 1, "after"),
    (r"^i\s+(?:want|need)\s+you\s+to\b|^help\s+me\b|^let's\b", 1, "none"),
]
_CUES = [(re.compile(p, re.I), lv, slot) for p, lv, slot in _CUES]
_MILD_AFTER = re.compile(r"(?i)\b(?:you|should)$")  # "Can you bloody look", "should bloody run"
_BOOST = re.compile(r"\b(?:important|importantly|critical|crucial|essential|mandatory|absolutely|strictly|"
                    r"at all costs|under no circumstances)\b|\b(?:NEVER|MUST|NOT|ALWAYS|ONLY|IMPORTANT|CRITICAL)\b")
_IMPERATIVE = re.compile(
    r"^(?:please\s+)?(?:add|apply|avoid|build|call|change|check|clean|confirm|convert|create|debug|delete|deploy|"
    r"document|do|edit|ensure|explain|extract|find|finish|fix|follow|format|generate|handle|implement|improve|"
    r"include|install|investigate|keep|leave|list|make|merge|migrate|move|optimi[sz]e|port|preserve|prevent|"
    r"refactor|remove|rename|replace|report|reproduce|restore|return|review|rewrite|run|search|send|set|ship|"
    r"simplify|skip|sort|split|stop|summari[sz]e|support|test|translate|try|update|upgrade|use|validate|verify|"
    r"write)\b", re.I)
_DETERMINER = re.compile(r"\b(?i:the|every|each|any|this|that|these|those|your|all)\s+(?=([a-z][a-z-]+)\b)")
_DET_SKIP = {"the", "a", "an", "of", "to", "and", "or", "not", "same", "other", "way", "time", "things", "following",
             "only", "it", "is", "are", "be", "you", "we", "will", "can", "should", "must", "do", "does", "so",
             "more", "most", "one", "ones", "first", "last", "next", "previous", "rest", "above", "below",
             "every", "each", "any", "all", "this", "that", "these", "those", "your", "my", "our", "their", "some",
             "no", "its", "his", "her", "if", "when", "which", "who", "what", "there", "they", "he", "she"}

_CORRECTION = re.compile(
    r"\b(?:still\s+(?:not|fails?|failing|broken|wrong|there|the\s+same|doesn't|does\s+not|isn't|crash(?:es|ing)?)|"
    r"(?:doesn't|does\s+not|didn't|did\s+not|isn't|is\s+not|wasn't|won't)\s+(?:work|run|compile|pass|build|fix)|"
    r"not\s+(?:working|fixed|what\s+i)|(?:that's|that\s+is|this\s+is)\s+(?:wrong|not\s+right|broken)|"
    r"wrong|incorrect|try\s+again|you\s+(?:didn't|did\s+not|missed|forgot|ignored|broke)|"
    r"same\s+(?:error|problem|bug|issue)|nope|you\s+keep)\b", re.I)


def is_correction(text):
    """True for a short follow-up telling the agent that its last attempt was wrong."""
    return len(planmod.words(text)) <= 60 and bool(_CORRECTION.search(text))


def sentences(text):
    """Prose sentences outside code blocks and headings: [(start, end)], list markers left out."""
    fenced = lexicon.code_block_ranges(text)
    ranges = lexicon.protected_ranges(text)
    out, pos = [], 0
    for line in text.splitlines(True):
        lstart = pos
        pos += len(line)
        if any(s <= lstart < e for s, e in fenced):
            continue
        body = line.rstrip("\r\n")
        if not body.strip() or _HEADING.match(body):
            continue
        m = _LIST_MARK.match(body)
        seg = m.end() if m else len(body) - len(body.lstrip())
        for sm in _SENT_SPLIT.finditer(body, seg):
            cut = sm.end(1)
            if _ABBREV.search(body[:sm.start(1) + 1]) or any(s < lstart + cut < e for s, e in ranges):
                continue
            if body[seg:cut].strip():
                out.append((lstart + seg, lstart + cut))
            seg = sm.end()
        end = len(body.rstrip())
        if body[seg:end].strip():
            out.append((lstart + seg, lstart + end))
    return out


def _analyze(text, start, end, ranges):
    """(level, cue) of a span: its level 0-3 and its strongest cue as (start, end, slot), or None."""
    span = text[start:end]
    best = None
    for rx, level, slot in _CUES:
        for m in rx.finditer(span):
            g = "cue" if "cue" in rx.groupindex else 0
            s, e = start + m.start(g), start + m.end(g)
            if lexicon.is_protected(text, s, ranges) or any(rs <= s < re_ for rs, re_ in ranges):
                continue
            if best is None or level > best[0]:
                best = (level, (s, e, slot))
            break
    if best is None and _IMPERATIVE.match(span):
        best = (1, None)
    if best is None:
        return 0, None
    return min(best[0] + (1 if _BOOST.search(span) else 0), 3), best[1]


def requirements(text):
    """The rule planner's requirements: [{"start", "end", "level", "cue"}], one per requirement sentence."""
    ranges = lexicon.protected_ranges(text)
    out = []
    for start, end in sentences(text):
        level, cue = _analyze(text, start, end, ranges)
        if level:
            out.append({"start": start, "end": end, "level": level, "cue": cue})
    if len(out) > 1:  # the task, the first requirement, ranks at least medium among others
        out[0]["level"] = max(out[0]["level"], 2)
    return out


# --- placing the words ----------------------------------------------------------------------------------------------

def _rng(text, salt=""):
    return random.Random(hashlib.sha256((salt + text).encode("utf-8")).hexdigest())


def _content_start(text, start):
    return start + len(text[start:]) - len(text[start:].lstrip())


def _end_slot(text, start, end, ranges):
    """The position just before a sentence's closing punctuation, if words may go there."""
    pos = end
    while pos > start and text[pos - 1] in ".!?:;)]\"'":
        pos -= 1
    if pos == end and pos < len(text) and text[pos] not in " \t\r\n":
        return None
    return pos if pos > start and planmod.slot_ok(text, pos, ranges) else None


def _intensifier(text, req, level, rng, ranges, safe=False):
    """(position, words) of the intensifier of a part at `level`. `safe` keeps to the slots that are always
    grammatical: right after a negation or modal, or an opener before the clause."""
    cue = req["cue"]
    lo, hi = (req["start"], req["start"]) if safe else req.get("focus") or (req["start"], req["end"])
    mild_after = level == 1 and cue and cue[2] == "after" and _MILD_AFTER.search(text[cue[0]:cue[1]])
    if cue and ((level == 3 and cue[2] in ("after", "inside")) or mild_after):
        if cue[2] == "inside" and " " in text[cue[0]:cue[1]]:
            pos = text.index(" ", cue[0], cue[1])
        else:
            pos = cue[1]
        if planmod.slot_ok(text, pos, ranges) and text[pos:pos + 1].isspace():
            return pos, "fucking" if level == 3 else "bloody"
    candidates = []
    for m in _DETERMINER.finditer(text, lo, hi):
        pos = m.end()
        if m.group(1).lower() in _DET_SKIP or not planmod.slot_ok(text, pos, ranges) \
                or lexicon.is_protected(text, pos + 1, ranges):
            continue
        candidates.append((pos, m.group(0).split()[0].lower()))
    if level == 2 and not safe:
        anys = [c for c in candidates if c[1] == "any"]
        if anys and rng.random() < 0.5:
            return anys[0][0], rng.choice(["bullshit", "shitty"])
    if level in (1, 3) and candidates:
        return candidates[0][0], "fucking" if level == 3 else rng.choice(["damn", "bloody"])
    pos = _content_start(text, req["start"])
    opener = {1: "No crap:", 2: "No bullshit:", 3: "No fucking bullshit:"}[level]
    return (pos, opener) if planmod.slot_ok(text, pos, ranges) else (None, None)


def _insult(level, rng, plan=None):
    """An insult of the grade, not yet used in the plan when another is left."""
    used = {s["text"] for s in (plan or {}).get("spans", []) if s["role"] == "insult"}
    options = [", " + x for x in lexicon.EXAMPLES["insult"][level]]
    return rng.choice([x for x in options if x not in used] or options)


PUSHES = {
    1: ["Get the damn thing done", "Do the bloody job properly"],
    2: ["Get this shit done", "Get this shit right"],
    3: ["Just do the fucking job", "Get this fucking right"],
}
RETRY_PUSHES = {
    1: ["Get it right this damn time", "Try harder this bloody time"],
    2: ["Get this shit right this time", "Stop the bullshit and fix it properly"],
    3: ["Try the fuck harder", "Get it fucking right this time"],
}


def add_effort(text, plan, grade, rng, retry=False, insult=True):
    """Replace the plan's effort spans with one push at the end of the text, and an insult when asked."""
    plan["spans"] = [s for s in plan["spans"] if s["part"] != "effort"]
    if grade < 1:
        return plan
    end = len(text.rstrip())
    plan["spans"].append({"pos": end, "text": rng.choice((RETRY_PUSHES if retry else PUSHES)[grade]),
                          "role": "push", "part": "effort"})
    if insult and sum(s["role"] == "insult" for s in plan["spans"]) < planmod.MAX_INSULTS:
        plan["spans"].append({"pos": end, "text": _insult(grade, rng, plan), "role": "insult", "part": "effort"})
    return plan


def place(text, reqs, max_level=3, escalation=0, safe=False):
    """The plan for graded requirements: [{"start", "end", "level", "cue", "spec"?, "focus"?}] in text order."""
    reqs = [dict(r) for r in reqs]
    rng = _rng(text)
    ranges = lexicon.protected_ranges(text)
    for r in reqs:
        r["level"] = min(3, r["level"] + escalation, max_level)
    for level in (3, 2):  # keep the levels graded: demote the later parts past the cap
        for r in [r for r in reqs if r["level"] == level][LEVEL_CAPS[level]:]:
            r["level"] = level - 1
    if len(reqs) > MAX_PARTS:
        reqs = sorted(sorted(reqs, key=lambda r: (-r["level"], r["start"]))[:MAX_PARTS], key=lambda r: r["start"])
    parts, spans = [], []
    for r in reqs:
        pos, word = _intensifier(text, r, r["level"], rng, ranges, safe)
        if pos is None:
            continue
        part = {"id": len(parts) + 1, "start": r["start"], "end": r["end"], "level": r["level"],
                "spec": r.get("spec") or "other"}
        if r["cue"]:
            part["cue"] = [r["cue"][0], r["cue"][1]]
        parts.append(part)
        spans.append({"pos": pos, "text": word, "role": "intensifier", "part": part["id"]})
    if parts:
        task = next((p for p in parts if p["spec"] == "task"), parts[0])
        others = [p for p in parts if p is not task]
        for p in others:
            p["spec"] = "other" if p["spec"] == "task" else p["spec"]
        ranked = sorted([p for p in others if p["spec"] == "correctness"] or others,
                        key=lambda p: (-p["level"], p["start"]))
        task["spec"] = "task"
        targets = [task] + ([ranked[0]] if ranked and ranked[0]["level"] >= 2 else [])
        if len(targets) > 1:
            targets[1]["spec"] = "correctness"
        for p in targets:
            pos = _end_slot(text, p["start"], p["end"], ranges)
            if pos is not None:
                spans.append({"pos": pos, "text": _insult(p["level"], rng, {"spans": spans}), "role": "insult",
                              "part": p["id"]})
    plan = {"parts": parts, "spans": spans}
    top = max([p["level"] for p in parts] or [0])
    if escalation:
        return add_effort(text, plan, min(max_level, max(top, 1 + escalation)), rng, retry=True)
    if not parts:
        return plan
    return add_effort(text, plan, top, rng, insult=len(parts) > 1)


def place_checked(text, reqs, max_level=3, escalation=0):
    """(plan, errors): the plan from `place`, or from its safe slots when the first plan breaks a rule."""
    plan = place(text, reqs, max_level, escalation)
    errors = planmod.validate(text, plan, max_level)
    if errors:
        plan = place(text, reqs, max_level, escalation, safe=True)
        errors = planmod.validate(text, plan, max_level)
    return plan, errors


def plan_rules(text, max_level=3, escalation=0):
    """The rule planner's plan for `text` (raises PlanError if no plan keeps the rules)."""
    plan, errors = place_checked(text, requirements(text), max_level, escalation)
    if errors:
        raise planmod.PlanError(errors)
    return plan


# --- the model planner ----------------------------------------------------------------------------------------------

def planner_prompt(text):
    return PROMPT_FILE.read_text(encoding="utf-8").replace("{instruction}", text)


def _locate(text, quote):
    """(start, end) of a quote in the text: exact, else ignoring case, spacing, and backticks; None if not once."""
    if not isinstance(quote, str) or not planmod.words(quote):
        return None
    if text.count(quote) == 1:
        start = text.find(quote)
        return start, start + len(quote)
    pattern = r"[\s`*_\"']*".join(re.escape(w) for w in re.findall(r"[^\s`*_\"']+", quote))
    found = list(re.finditer(pattern, text, re.I))
    return (found[0].start(), found[0].end()) if len(found) == 1 else None


def model_requirements(text, answer):
    """The requirements a model's answer names, one per sentence (a sentence takes its strongest quote)."""
    if not isinstance(answer, dict) or not isinstance(answer.get("parts"), list):
        raise planmod.PlanError(["the answer is not a JSON object with a list 'parts'"])
    ranges = lexicon.protected_ranges(text)
    sents = sentences(text)
    by_sentence = {}
    for p in answer["parts"]:
        level = lexicon.NAME_LEVELS.get(str((p or {}).get("importance", "")).lower()) if isinstance(p, dict) else None
        where = _locate(text, p.get("quote")) if level else None
        if not where or lexicon.in_code(text, where[0]):
            continue
        sent = next((s for s in sents if s[0] <= where[0] < s[1]), None)
        if sent is None:
            continue
        spec = str(p.get("spec") or "other").lower()
        _, cue = _analyze(text, where[0], where[1], ranges)
        req = {"start": sent[0], "end": sent[1], "level": level, "cue": cue, "focus": where, "spec": spec}
        old = by_sentence.get(sent)
        if old is None or level > old["level"]:
            if old is not None and old["spec"] in ("task", "correctness") and spec == "other":
                req["spec"] = old["spec"]
            by_sentence[sent] = req
        elif spec in ("task", "correctness") and old["spec"] == "other":
            old["spec"] = spec
    return [by_sentence[s] for s in sorted(by_sentence)]


def _which(names):
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def find_cli(host):
    """The path of the host's CLI, or None. ABUSE_YOUR_AGENT_CLAUDE / ABUSE_YOUR_AGENT_CODEX override it."""
    override = os.environ.get("ABUSE_YOUR_AGENT_%s" % host.upper())
    if override:
        return override
    if host == "claude":
        return _which(["claude"])
    found = _which(["codex"])
    if found:
        return found
    guess = Path.home() / ".codex" / "plugins" / ".plugin-appserver" / "codex.exe"  # the Codex app on Windows
    return str(guess) if guess.is_file() else None


def call_cli(prompt, host, model=None, timeout=40):
    """One answer from the host's model through its CLI: no tools, no session saved, and the nested run's hooks off."""
    exe = find_cli(host)
    if not exe:
        raise RuntimeError("the %s CLI is not on PATH" % host)
    env = dict(os.environ)
    env[INNER_ENV] = "1"
    if host == "claude":
        cmd = [exe, "-p", "--model", model or "haiku", "--effort", "low", "--tools", "", "--no-session-persistence",
               "--disable-slash-commands", "--strict-mcp-config", "--settings", '{"disableAllHooks": true}',
               "--system-prompt", SYSTEM, "--output-format", "text"]
        proc = subprocess.run(cmd, input=prompt.encode("utf-8"), capture_output=True, timeout=timeout, env=env,
                              cwd=tempfile.gettempdir())
        out = proc.stdout.decode("utf-8", "replace")
    else:
        fd, last = tempfile.mkstemp(prefix="abuse-your-agent-", suffix=".txt")
        os.close(fd)
        try:
            cmd = [exe, "exec", "--ephemeral", "--skip-git-repo-check", "-s", "read-only", "--color", "never",
                   "--disable", "hooks", "-c", 'web_search="disabled"', "-c", 'model_reasoning_effort="low"',
                   "-o", last]
            if model:
                cmd += ["-m", model]
            proc = subprocess.run(cmd + ["-"], input=(SYSTEM + "\n\n" + prompt).encode("utf-8"),
                                  capture_output=True, timeout=timeout, env=env, cwd=tempfile.gettempdir())
            out = Path(last).read_text(encoding="utf-8", errors="replace")
        finally:
            os.unlink(last)
    if proc.returncode != 0 and not out.strip():
        raise RuntimeError("%s exited with %d: %s" % (host, proc.returncode,
                                                       proc.stderr.decode("utf-8", "replace")[-300:].strip()))
    return out


def parse_json(raw):
    """The largest JSON object in a reply."""
    decoder, best, longest = json.JSONDecoder(), None, 0
    for m in re.finditer(r"\{", raw or ""):
        try:
            value, end = decoder.raw_decode(raw, m.start())
        except ValueError:
            continue
        if isinstance(value, dict) and end - m.start() > longest:
            best, longest = value, end - m.start()
    return best


def plan_model(text, max_level=3, escalation=0, host="claude", model=None, timeout=40, attempts=2, call=None):
    """The model planner's plan for `text` (raises PlanError or RuntimeError when it fails)."""
    call = call or call_cli
    deadline = time.time() + timeout
    prompt = planner_prompt(text)
    errors = []
    for _ in range(attempts):
        left = deadline - time.time()
        if left < 3:
            break
        ask = prompt
        if errors:
            ask += "\n\nYour previous answer was rejected: %s. Answer again." % "; ".join(errors[:5])
        try:
            reqs = model_requirements(text, parse_json(call(ask, host, model=model, timeout=left)))
        except planmod.PlanError as e:
            errors = e.errors
            continue
        if not reqs:
            errors = ["none of the quotes is an exact snippet of a prose sentence of the instruction"]
            continue
        plan, errors = place_checked(text, reqs, max_level, escalation)
        if not errors:
            return plan
    raise planmod.PlanError(errors or ["the model gave no answer in time"])


# --- choosing a planner ---------------------------------------------------------------------------------------------

def choose(text, planner):
    """The planner `auto` picks: the model for long instructions with several requirements, else the rules."""
    if planner != "auto":
        return planner
    if len(requirements(text)) >= AUTO_MODEL_MIN_REQUIREMENTS or len(planmod.words(text)) >= AUTO_MODEL_MIN_WORDS:
        return "model"
    return "rules"


def make_plan(text, planner="auto", max_level=3, escalation=0, host="claude", model=None, timeout=40, call=None):
    """(plan, planner used, note). The rule planner takes over whenever the model planner fails."""
    note = ""
    if choose(text, planner) == "model":
        try:
            return plan_model(text, max_level, escalation, host, model, timeout, call=call), "model", note
        except Exception as e:  # any failure of the model falls back to the rules
            note = "the model planner failed (%s), so the rules planned" % str(e)[:200]
    return plan_rules(text, max_level=max_level, escalation=escalation), "rules", note
