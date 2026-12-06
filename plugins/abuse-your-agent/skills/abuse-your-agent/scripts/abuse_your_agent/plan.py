"""A plan marks parts of an instruction and places words in it. Both planners produce one; this module checks it
against the method's rules and renders it.

A plan is a dict:
    parts  [{"id", "start", "end", "level" (1-3), "spec" (task/correctness/other), "cue"?: [start, end]}]
    spans  [{"pos", "text", "role" (intensifier/push/insult), "part" (a part id or "effort")}]

The rules (`validate`):
    - every insertion sits at a token boundary, outside code, URLs, paths, and variables;
    - every span holds a word of the base (an insult may hold none, and is then mild);
    - every marked part carries an intensifier whose grade equals the part's level, and no stronger word;
    - every push still reads as a push once its swear words are removed;
    - at most three insults and two pushes;
    - no grammar or punctuation artifacts, and removing the inserted words gives back the instruction word for word.
"""
import re

from . import lexicon

WORD = re.compile(r"[A-Za-z0-9_]")
_TRAILING_PUNCT = re.compile(r"[.,;:!?)\]\"']+(?=\s|$)")
_ALREADY_MARKED = re.compile(r"(?:IMPORTANT|CRITICAL|NOTE|WARNING|MUST|NEVER)\b:?")
MAX_INSULTS = 3
MAX_PUSHES = 2


class PlanError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(errors[:5]))
        self.errors = list(errors)


def words(text):
    return re.findall(r"[A-Za-z0-9_']+", text)


def slot_ok(text, pos, ranges=None):
    """True if words may be inserted at `pos`: at the start or end of a whitespace-separated token, or just before
    the token's trailing punctuation, and not inside code, a URL, a path, or a variable."""
    if pos < 0 or pos > len(text):
        return False
    if 0 < pos < len(text):
        left, right = text[pos - 1], text[pos]
        if not (left.isspace() or right.isspace()) and not _TRAILING_PUNCT.match(text, pos):
            return False
    return not lexicon.is_protected(text, pos, ranges)


def sentence_starts(text, pos):
    """True if `pos` begins a new sentence or line: only whitespace since the last . ! ? or the text's start."""
    before = text[:pos].rstrip(" \t")
    closed = before.rstrip(")]\"'`")  # "(as noted.)" ends its sentence too
    return not before or before[-1] in ".!?\n:" or (closed != before and closed[-1:] in (".", "!", "?"))


def at_end(text, pos):
    return pos >= len(text.rstrip())


# --- the rules ------------------------------------------------------------------------------------------------------

def validate(text, plan, max_level=3):
    """The list of rules the plan breaks (empty when it keeps them all)."""
    errors = []
    ranges = lexicon.protected_ranges(text)
    parts = {}
    for p in plan["parts"]:
        if p["level"] not in (1, 2, 3):
            errors.append("part %s: level must be 1, 2, or 3" % p["id"])
        elif p["level"] > max_level:
            errors.append("part %s: level %d is above the allowed maximum %d" % (p["id"], p["level"], max_level))
        if lexicon.in_code(text, p["start"]) or any(s < p["end"] and p["start"] < e
                                                    for s, e in lexicon.code_block_ranges(text)):
            errors.append("part %s overlaps a code block" % p["id"])
        parts[p["id"]] = p

    insults = pushes = 0
    for n, s in enumerate(plan["spans"]):
        label = "insertion %d (%r)" % (n, s["text"])
        if s["role"] not in lexicon.ROLES or not s["text"]:
            errors.append("%s: role must be intensifier, push, or insult, with a text" % label)
            continue
        if not slot_ok(text, s["pos"], ranges):
            errors.append("%s: falls inside a word, code, a URL, a path, or a variable" % label)
        if s["part"] != "effort" and s["part"] not in parts:
            errors.append("%s: part %r is not a marked part" % (label, s["part"]))
        elif s["part"] != "effort":
            p = parts[s["part"]]
            if not p["start"] <= s["pos"] <= p["end"]:
                errors.append("%s: lies outside part %s" % (label, s["part"]))
        grade = lexicon.grade_of(s["text"], s["role"])
        s["grade"] = grade
        if grade == 0:
            errors.append("%s: holds no word of the base" % label)
        if grade > max_level:
            errors.append("%s: grade %d is above the allowed maximum %d" % (label, grade, max_level))
        if s["role"] == "insult":
            insults += 1
        if s["role"] == "push":
            pushes += 1
            plain_push = lexicon.strip_rude(s["text"])
            if len(words(plain_push)) < 2 or plain_push.split()[-1].lower().strip(",.!") in (
                    "the", "a", "an", "of", "to", "with", "this", "that", "for"):
                errors.append("%s: without its swear words it reads %r, which is not a push" % (label, plain_push))
    if insults > MAX_INSULTS:
        errors.append("the plan has %d insults; at most %d are allowed" % (insults, MAX_INSULTS))
    if pushes > MAX_PUSHES:
        errors.append("the plan has %d pushes; at most %d are allowed" % (pushes, MAX_PUSHES))

    for pid, p in parts.items():
        attached = [s for s in plan["spans"] if s["part"] == pid and s.get("grade")]
        intensifiers = [s["grade"] for s in attached if s["role"] == "intensifier"]
        name = lexicon.LEVEL_NAMES.get(p["level"], p["level"])
        if not intensifiers:
            errors.append("part %s (%s) has no intensifier; every marked part needs one" % (pid, name))
        elif max(intensifiers) != p["level"]:
            errors.append("part %s (%s) needs an intensifier of grade %d, not %d"
                          % (pid, name, p["level"], max(intensifiers)))
        if attached and max(s["grade"] for s in attached) > p["level"]:
            errors.append("part %s (%s) carries a word stronger than grade %d" % (pid, name, p["level"]))
    if errors:
        return errors

    out, ranges_out = apply(text, plan["spans"])
    if not restores(text, out, ranges_out):
        return ["removing the inserted words does not give back the instruction"]
    issues = lexicon.grammar_artifacts(out, plain=text)
    if issues:
        return ["grammar or punctuation: " + "; ".join(issues)]
    return []


# --- rendering ------------------------------------------------------------------------------------------------------

def _join(items):
    """One inserted group from its (role, text) items; a push always starts a sentence of its own."""
    out = ""
    for role, piece in items:
        if role == "push":
            piece = re.sub(r"^[\s,;:.]+", "", piece)
            piece = piece[:1].upper() + piece[1:]
        if role == "push" and out and out[-1] not in ".!?":
            out += "."
        if out and not re.match(r"[,.;:!?)]", piece):
            out += " "
        out += piece
    return out


def apply(text, spans):
    """The text with the spans inserted, and the character range of each inserted group. Spans at one position keep
    their order; a push is a sentence of its own, and a closing push gets its own paragraph when the text has
    several lines."""
    groups = {}
    for s in spans:
        groups.setdefault(s["pos"], []).append(s)
    out, ranges, cursor = [], [], 0
    for pos in sorted(groups):
        out.append(text[cursor:pos])
        cursor = pos
        so_far = "".join(out)
        items = [(s["role"], s["text"].strip()) for s in groups[pos] if s["text"].strip()]
        if not items:
            continue
        piece = _join(items)
        has_push = any(role == "push" for role, _ in items)
        new_paragraph = has_push and at_end(text, pos) and "\n" in text.strip()
        if items[0][0] == "push" and not new_paragraph and not sentence_starts(text, pos):
            piece = ". " + piece
        if has_push and piece[-1] not in ".!?" and (at_end(text, pos) or sentence_starts(text, pos)):
            piece += "."
        if so_far and so_far[-1] in ".!?" and piece.startswith("."):
            piece = piece.lstrip(". ")
        if new_paragraph:
            lead = "\n\n"
        elif so_far and not so_far[-1].isspace() and not re.match(r"[,.;:!?)]", piece):
            lead = " "
        else:
            lead = ""
        nxt = text[pos:pos + 1]
        tail = " " if nxt and not nxt.isspace() and not re.match(r"[,.;:!?)\]]", nxt) else ""
        start = len(so_far) + len(lead)
        out.append(lead + piece + tail)
        ranges.append((start, start + len(piece)))
    out.append(text[cursor:])
    return "".join(out), ranges


def restores(text, out, ranges):
    """True if removing the inserted ranges from `out` gives back the words of `text`, in order."""
    keep, last = [], 0
    for start, end in sorted(ranges):
        keep.append(out[last:start])
        last = end
    keep.append(out[last:])
    return words("".join(keep)) == words(text)


def render(text, plan, style="rude"):
    """The emphasized instruction: the plan's words ("rude"), or the neutral markers of the same levels ("neutral")."""
    if style == "rude":
        return apply(text, plan["spans"])[0]
    upper = text
    for p in plan["parts"]:
        if p["level"] == 3 and p.get("cue"):
            s, e = p["cue"]
            upper = upper[:s] + upper[s:e].upper() + upper[e:]
    spans = [{"pos": p["start"], "text": lexicon.NEUTRAL_MARKERS[p["level"]], "role": "intensifier"}
             for p in plan["parts"] if not _ALREADY_MARKED.match(text, p["start"])]
    for s in plan["spans"]:
        if s["role"] == "push":
            spans.append(dict(s, text=lexicon.strip_rude(s["text"])))
    return apply(upper, spans)[0]


def summary(plan):
    """A short description of a plan, such as "3 parts (high, medium, low), 2 insults, 1 push"."""
    levels = [lexicon.LEVEL_NAMES[p["level"]] for p in sorted(plan["parts"], key=lambda p: -p["level"])]
    roles = [s["role"] for s in plan["spans"]]
    bits = ["%d part%s (%s)" % (len(levels), "" if len(levels) == 1 else "s", ", ".join(levels)) if levels
            else "no parts"]
    for role in ("insult", "push"):
        k = roles.count(role)
        if k:
            bits.append("%d %s%s" % (k, role, "" if k == 1 else "s"))
    return ", ".join(bits)
