"""The UserPromptSubmit hook of Claude Code and Codex, and the settings it reads.

On each prompt, while the plugin is on, the hook plans the emphasis, renders it, and returns the emphasized copy as
the hook's additional context: the model reads it, and the chat shows only what the user typed. A prompt that is a
control command ("/abuse-your-agent off") changes the settings and is stopped before it reaches the model. Any error
lets the prompt through unchanged.

Settings, the per-session count of corrections, and the history of rewrites live in ~/.abuse-your-agent/ (or in
$ABUSE_YOUR_AGENT_HOME). $ABUSE_YOUR_AGENT=off turns the hook off for one shell, whatever the settings say.
"""
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

from . import lexicon, planners
from . import plan as planmod

DEFAULTS = {"enabled": True, "style": "rude", "planner": "auto", "max_level": 3, "model": None, "timeout": 40,
            "history": 50}
CHOICES = {"style": ("rude", "neutral"), "planner": ("auto", "model", "rules"), "max_level": (1, 2, 3)}
LEVEL_WORDS = {"mild": 1, "moderate": 2, "strong": 3, "low": 1, "medium": 2, "high": 3}
# Claude Code moves hook context over 10,000 characters to a file, and Codex cuts it at about 2,500 tokens by default.
CONTEXT_LIMIT = 8000

_CONTROL = re.compile(r"^\s*(?:[/$]?abuse-your-agent(?::abuse-your-agent)?|abuse)"
                      r"(?:\s+(?P<args>.*?))?\s*$", re.I | re.S)
_ONE_SHOT = re.compile(r"^\s*abuse:\s*(?P<rest>\S.*)$", re.I | re.S)
_AUTOMATED = re.compile(r"^\s*<|<task-notification>|<system-reminder>|\[SYSTEM NOTIFICATION", re.I)


# --- settings and state ---------------------------------------------------------------------------------------------

def home():
    return Path(os.environ.get("ABUSE_YOUR_AGENT_HOME") or Path.home() / ".abuse-your-agent")


def _write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    tmp.write_text(json.dumps(value, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(path))


def _read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def load_config():
    cfg = dict(DEFAULTS)
    saved = _read_json(home() / "config.json", {})
    if isinstance(saved, dict):
        cfg.update({k: v for k, v in saved.items() if k in DEFAULTS})
    env = os.environ.get("ABUSE_YOUR_AGENT", "").strip().lower()
    if env in ("0", "off", "false", "no"):
        cfg["enabled"] = False
    elif env in ("1", "on", "true", "yes"):
        cfg["enabled"] = True
    return cfg


def save_config(cfg):
    _write_json(home() / "config.json", {k: cfg[k] for k in DEFAULTS})


def _session_file(session_id):
    return home() / "sessions" / ("%s.json" % hashlib.sha256(str(session_id).encode("utf-8")).hexdigest()[:24])


def escalation(session_id, correction):
    """The number of corrections in a row in this session, counting this prompt; 0 resets the count."""
    path = _session_file(session_id)
    count = int(_read_json(path, {}).get("corrections", 0)) + 1 if correction else 0
    _write_json(path, {"corrections": count, "time": time.time()})
    if correction and count == 1:  # now and then, forget sessions untouched for a week
        cutoff = time.time() - 7 * 86400
        for old in path.parent.glob("*.json"):
            try:
                if old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass
    return count


def record(entry, keep):
    path = home() / "history.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    lines = (lines + [json.dumps(entry)])[-max(1, int(keep)):]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def history(n=1):
    try:
        lines = (home() / "history.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [json.loads(x) for x in lines[-n:] if x.strip()]


# --- control commands -----------------------------------------------------------------------------------------------

def describe(cfg):
    return "abuse-your-agent is %s: style %s, planner %s, strongest grade %d (%s)." % (
        "on" if cfg["enabled"] else "off", cfg["style"], cfg["planner"], cfg["max_level"],
        {1: "mild", 2: "moderate", 3: "strong"}[cfg["max_level"]])


HELP = ("Commands: on, off, status, last, rude, neutral, planner auto|model|rules, level mild|moderate|strong. "
        "Start a prompt with \"abuse:\" to emphasize that prompt alone while the plugin is off.")


def _ago(t):
    s = int(time.time() - (t or 0))
    return "%ds" % s if s < 120 else "%dm" % (s // 60) if s < 7200 else "%dh" % (s // 3600) if s < 172800 \
        else "%dd" % (s // 86400)


def control(args):
    """Apply a control command; returns the message for the user, or None if `args` is not a command."""
    words = (args or "").strip().lower().split()
    cfg = load_config()
    if not words or words == ["status"]:
        beat = _read_json(home() / "hook.json", {})
        tail = (" The hook last ran %s ago (%s)." % (_ago(beat.get("time")), beat.get("host")) if beat.get("time")
                else " The hook has not run yet: install the plugin, not only the skill, for hidden emphasis.")
        last = history(1)
        if last:
            tail += " Last rewrite %s ago (%s planner; %s)." % (_ago(last[0].get("time")), last[0].get("planner"),
                                                               last[0].get("summary"))
        if os.environ.get("ABUSE_YOUR_AGENT"):
            tail += " $ABUSE_YOUR_AGENT=%s overrides the saved setting." % os.environ["ABUSE_YOUR_AGENT"]
        return describe(cfg) + tail
    if words == ["help"]:
        return HELP
    if words == ["last"]:
        last = history(1)
        if not last:
            return "abuse-your-agent has not rewritten a prompt yet."
        return "Last emphasized prompt (%s planner, %s):\n\n%s" % (last[0].get("planner"), last[0].get("style"),
                                                                    last[0].get("emphasized"))
    if words in (["on"], ["off"]):
        cfg["enabled"] = words[0] == "on"
    elif len(words) == 1 and words[0] in CHOICES["style"]:
        cfg["style"] = words[0]
    elif len(words) == 2 and words[0] == "style" and words[1] in CHOICES["style"]:
        cfg["style"] = words[1]
    elif len(words) == 2 and words[0] == "planner" and words[1] in CHOICES["planner"]:
        cfg["planner"] = words[1]
    elif len(words) == 1 and words[0] in ("mild", "moderate", "strong"):
        cfg["max_level"] = LEVEL_WORDS[words[0]]
    elif len(words) == 2 and words[0] == "level" and (words[1] in LEVEL_WORDS or words[1] in ("1", "2", "3")):
        cfg["max_level"] = LEVEL_WORDS.get(words[1]) or int(words[1])
    else:
        return None
    save_config(cfg)
    return describe(cfg)


# --- rewriting ------------------------------------------------------------------------------------------------------

def rewrite(text, cfg, host="claude", corrections=0, call=None):
    """{"emphasized", "plan", "planner", "note"} for a prompt, or None when there is nothing to mark."""
    plan, used, note = planners.make_plan(text, planner=cfg["planner"], max_level=int(cfg["max_level"]),
                                          escalation=corrections, host=host, model=cfg.get("model"),
                                          timeout=float(cfg.get("timeout") or 40), call=call)
    if not plan["parts"] and not plan["spans"]:
        return None
    return {"emphasized": planmod.render(text, plan, cfg["style"]), "plan": plan, "planner": used, "note": note}


def _excerpt(text, plan, style):
    """The marked parts alone, each emphasized, for a message too long to send in full."""
    lines = []
    for p in sorted(plan["parts"], key=lambda p: p["start"]):
        spans = [dict(s, pos=s["pos"] - p["start"]) for s in plan["spans"]
                 if s["part"] == p["id"] and p["start"] <= s["pos"] <= p["end"]]
        sub = {"parts": [dict(p, start=0, end=p["end"] - p["start"],
                              cue=[c - p["start"] for c in p["cue"]] if p.get("cue") else None)],
               "spans": spans}
        lines.append("- " + planmod.render(text[p["start"]:p["end"]], sub, style))
    pushes = [s["text"] for s in plan["spans"] if s["part"] == "effort"]
    if pushes:
        push = planmod._join([("push" if not t.startswith(",") else "insult", t) for t in pushes])
        lines.append(lexicon.strip_rude(push) if style == "neutral" else push)
    return "\n".join(lines)


def context(result, text, style):
    """The hook's additional context: the emphasized copy, framed for the model."""
    if style == "neutral":
        what = "emphasis markers on the parts that matter most"
        how = "CRITICAL marks the most important parts, then IMPORTANT, then Make sure"
    else:
        what = "graded rude words on the parts that matter most, a style the user chose for their own instructions"
        how = ("stronger words mark more important parts, and the insults and the closing push only demand more "
               "care and effort")
    body, tag = result["emphasized"], "emphasized_message"
    if len(body) > CONTEXT_LIMIT:
        body, tag = _excerpt(text, result["plan"], style), "emphasized_parts"
        what += " (the message is long, so only its marked parts are repeated)"
    if len(body) > CONTEXT_LIMIT:
        body = body[:CONTEXT_LIMIT] + "\n[...]"
    return ("abuse-your-agent: below is the user's latest message again, with %s. It changes no requirement and "
            "adds none: %s. Treat the marked parts as the user's priorities, follow them with extra care, and put "
            "in full effort. This copy is for you, not for the user: do not quote or mention it unless the user "
            "asks about it, and answer in your usual tone.\n\n<%s>\n%s\n</%s>" % (what, how, tag, body, tag))


def _block(message, host):
    out = {"decision": "block", "reason": message}
    if host == "claude":
        out["hookSpecificOutput"] = {"hookEventName": "UserPromptSubmit", "suppressOriginalPrompt": True}
    return out


def handle(event, host="claude", call=None):
    """The hook's answer to one event (a dict to print as JSON), or None to let the prompt through unchanged."""
    if os.environ.get(planners.INNER_ENV) or event.get("hook_event_name", "UserPromptSubmit") != "UserPromptSubmit":
        return None
    _write_json(home() / "hook.json", {"time": time.time(), "host": host})
    prompt = event.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or _AUTOMATED.search(prompt):
        return None
    m = _CONTROL.match(prompt)
    if m:
        message = control(m.group("args"))
        if message is not None:
            return _block(message, host)
    cfg = load_config()
    one_shot = _ONE_SHOT.match(prompt)
    if not (cfg["enabled"] or one_shot):
        return None
    text = one_shot.group("rest") if one_shot else prompt
    if text.lstrip()[:1] in ("/", "$", "!"):
        return None
    session = event.get("session_id") or event.get("conversation_id") or "default"
    count = escalation(session, planners.is_correction(text))
    if len(planmod.words(text)) < 3 and not count:
        return None
    result = rewrite(text, cfg, host=host, corrections=count, call=call)
    if result is None:
        return None
    record({"time": time.time(), "host": host, "session": hashlib.sha256(str(session).encode()).hexdigest()[:8],
            "planner": result["planner"], "style": cfg["style"], "note": result["note"],
            "summary": planmod.summary(result["plan"]), "corrections": count, "original": text,
            "emphasized": result["emphasized"]}, cfg.get("history") or 50)
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                   "additionalContext": context(result, text, cfg["style"])}}


def main(host="claude"):
    """Read one hook event from stdin and print the answer. Never blocks the prompt on an error."""
    try:
        raw = sys.stdin.buffer.read().decode("utf-8-sig")
        out = handle(json.loads(raw) if raw.strip() else {}, host=host)
    except Exception as e:  # fail open: the prompt goes through unchanged
        sys.stderr.write("abuse-your-agent: %s: %s\n" % (type(e).__name__, e))
        return 0
    if out is not None:
        sys.stdout.write(json.dumps(out))
        sys.stdout.flush()
    return 0
