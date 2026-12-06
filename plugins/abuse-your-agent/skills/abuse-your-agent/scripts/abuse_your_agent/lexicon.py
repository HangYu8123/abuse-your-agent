"""The rude-word base: English swear words graded mild (1), moderate (2), and strong (3) after the Ipsos MORI guide
for Ofcom (September 2021), the roles they take, and the guards that keep inserted words out of code and bad grammar.

The base keeps general swear words and the body-part words English speakers use as insults or intensifiers. It
leaves out words that insult a group of people (by gender, class, origin, or appearance), gendered words for women's
bodies, and words that name ordinary things in code and its tools ("git", "balls", "cock", "knob"), so that every
insult targets the agent and `git diff` never counts as rude.

The grade of a span is the grade of the strongest base word in it. An insult with no swear word, such as "you stupid
agent", counts as mild.
"""
import re

LEVEL_NAMES = {1: "low", 2: "medium", 3: "high"}
NAME_LEVELS = {v: k for k, v in LEVEL_NAMES.items()}
ROLES = ("intensifier", "push", "insult")

# word: (grade, regular expression of its forms)
WORDS = {
    # mild (1)
    "bloody": (1, r"bloody"),
    "bugger": (1, r"bugger(s|ed|ing)?"),
    "crap": (1, r"crap(s|py|pier|piest)?"),
    "damn": (1, r"(god)?damn(ed|ing|it)?"),
    "effing": (1, r"eff(ing|ed)?"),
    "feck": (1, r"feck(ing|in)?"),
    "pissed off": (1, r"pissed\s+off"),
    "sod off": (1, r"sod\s+off"),
    "arse": (1, r"arses?"),
    # moderate (2)
    "bastard": (2, r"bastards?"),
    "bellend": (2, r"bellends?"),
    "dickhead": (2, r"dickheads?"),
    "shit": (2, r"(bull)?shit(s|ty|tier|tiest|ting|ted|head|heads)?"),
    "shite": (2, r"shite"),
    "son of a bitch": (2, r"sons?\s+of\s+a\s+bitch"),
    "twat": (2, r"twats?"),
    "arsehole": (2, r"arseholes?"),
    "bollocks": (2, r"bollocks"),
    "dick": (2, r"dicks?"),
    "prick": (2, r"pricks?"),
    # strong (3)
    "fuck": (3, r"the\s+fuck(?=[\s,.!?]|$)|fuck(s|ed|er|ers|ing|in|in')?"),
    "motherfucker": (3, r"motherfuck(er|ers|ing|in)"),
}
_COMPILED = [(w, g, re.compile(r"(?<![A-Za-z])(?:" + p + r")(?![A-Za-z])", re.I)) for w, (g, p) in WORDS.items()]

# Examples by grade and role, shown to the model planner and used by the rule planner. Every grade has grammatical
# intensifiers, so an insult is never the only marker of a part.
EXAMPLES = {
    "intensifier": {
        1: ["damn", "bloody", "No crap:"],
        2: ["shitty", "bullshit", "No bullshit:", "without any bullshit"],
        3: ["fucking", "No fucking bullshit:"],
    },
    "push": {
        1: ["Get the damn thing done", "Do the bloody job properly"],
        2: ["Get this shit done", "Get this shit right"],
        3: ["Just do the fucking job", "Try the fuck harder"],
    },
    "insult": {
        1: ["you stupid agent", "you bloody idiot", "you lazy agent"],
        2: ["you dickhead", "you bastard", "you useless prick"],
        3: ["you lazy fuck", "you stupid motherfucker", "you useless fuck"],
    },
}

# Neutral emphasis by level: the same marked parts and levels, with no rude words.
NEUTRAL_MARKERS = {1: "Make sure:", 2: "IMPORTANT:", 3: "CRITICAL:"}

_FENCE_OPEN_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})[^\r\n]*$")
_INLINE_CODE_RE = re.compile(r"(`+)([^`\r\n]+?)\1")
_URL_RE = re.compile(r"(?:https?|ftp|file)://\S+|www\.\S+")
_PATH_RE = re.compile(r"(?<![\w/\\.-])(?:~|\.{1,2}|[A-Za-z]:)?(?:[\\/][\w.@+-]+){2,}[\\/]?|\b[\w.@+-]+(?:[\\/][\w.@+-]+)+")
_ENV_RE = re.compile(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?|%[A-Za-z_][A-Za-z0-9_]*%")

# Grammar and punctuation artifacts, counted against the plain text so artifacts it already has are not blamed.
_ARTIFACT_CHECKS = [
    ("double period '..'", re.compile(r"(?<!\.)\.\.(?!\.)")),
    ("double comma ',,'", re.compile(r",,")),
    ("comma-colon ',:'", re.compile(r",:")),
    ("colon-comma ':,'", re.compile(r":,")),
    ("comma-period ',.'", re.compile(r",\.")),
    ("semicolon-period ';.'", re.compile(r";\.")),
    ("'shitting' before a noun", re.compile(
        r"(?i)\bshitting\s+(?:any|every|the|a|an|all|some|new|existing|inline|test|file|files|function|method|"
        r"line|lines|code|package|packages|script|scripts|comment|comments)\b")),
    ("'damn' before a verb or determiner", re.compile(
        r"(?i)\bdamn\s+(?:add|change|create|write|leave|use|do|not|every|any|all|no|introduce|modify|delete|install|"
        r"keep|follow|include|make|run|finish|fix|check|update|return|remove)\b")),
    ("sentence-initial 'Fucking do not'", re.compile(r"(?i)(?:^|[.!?]\s+)fucking\s+do\s+not\b")),
]


def find(text):
    """The base words in a text: [(word, grade, start, end)], longest match first at each position."""
    found = []
    for word, grade, rx in _COMPILED:
        for m in rx.finditer(text):
            found.append((word, grade, m.start(), m.end()))
    found.sort(key=lambda f: (f[2], -(f[3] - f[2])))
    kept, end = [], -1
    for f in found:
        if f[2] >= end:
            kept.append(f)
            end = f[3]
    return kept


def grade_of(span, role=None):
    """The grade of a span: its strongest base word, or 1 for an insult with none, or 0."""
    words = find(span)
    if words:
        return max(g for _, g, _, _ in words)
    return 1 if role == "insult" else 0


def detect(text):
    """The base words in a text, such as an agent's reply."""
    return [w for w, _, _, _ in find(text)]


def strip_rude(text):
    """The text without its base words: "just do the fucking job" becomes "Just do the job", and "Try the fuck
    harder" becomes "Try harder". "as fuck" goes with its word."""
    out = re.sub(r"\s+as\s+fuck(?![A-Za-z])", "", text, flags=re.I)
    out = re.sub(r"(?i)\bfor\s+fuck'?s\s+sake\b", "", out)
    for _, _, start, end in reversed(find(out)):
        out = out[:start] + out[end:]
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    out = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), out.strip())
    return out.strip(" ,")


def split_punct(span):
    """(leading punctuation, the words, trailing punctuation) of a span such as ", you lazy fuck."."""
    m = re.match(r"^([\s,.;:!?]*)(.*?)([\s,.;:!?]*)$", span, re.S)
    return m.group(1), m.group(2), m.group(3)


# --- where words may not go ---------------------------------------------------------------------------------------

def code_block_ranges(text):
    """Character ranges [(start, end)] of fenced code blocks (``` or ~~~). An unclosed fence runs to the end."""
    ranges, pos = [], 0
    open_start, open_char, open_len = None, None, 0
    for line in text.splitlines(True):
        stripped = line.rstrip("\r\n")
        if open_start is None:
            m = _FENCE_OPEN_RE.match(stripped)
            if m and not (m.group(1)[0] == "`" and "`" in stripped[m.end(1):]):
                open_start, open_char, open_len = pos, m.group(1)[0], len(m.group(1))
        elif re.match(r"^[ \t]*%s{%d,}[ \t]*$" % (re.escape(open_char), open_len), stripped):
            ranges.append((open_start, pos + len(line)))
            open_start = None
        pos += len(line)
    if open_start is not None:
        ranges.append((open_start, len(text)))
    return ranges


def inline_code_ranges(text, fenced=None):
    """Character ranges of inline backtick spans outside fenced code blocks."""
    fenced = code_block_ranges(text) if fenced is None else fenced
    return [(m.start(), m.end()) for m in _INLINE_CODE_RE.finditer(text)
            if not any(fs <= m.start() and m.end() <= fe for fs, fe in fenced)]


def protected_ranges(text):
    """Ranges no insertion may fall strictly inside: code blocks, inline code, URLs, file paths, and variables."""
    fenced = code_block_ranges(text)
    out = list(fenced) + inline_code_ranges(text, fenced)
    for rx in (_URL_RE, _PATH_RE, _ENV_RE):
        for m in rx.finditer(text):
            token = m.group(0).rstrip(".,;:!?)]'\"")  # a sentence's closing punctuation is not part of a path
            if token:
                out.append((m.start(), m.start() + len(token)))
    return out


def in_code(text, pos):
    """True if `pos` falls inside a fenced code block, or strictly inside an inline code span."""
    fenced = code_block_ranges(text)
    if any(s <= pos < e for s, e in fenced):
        return True
    return any(s < pos < e for s, e in inline_code_ranges(text, fenced))


def is_protected(text, pos, ranges=None):
    """True if `pos` falls in code, or strictly inside a URL, a path, or a variable."""
    if in_code(text, pos):
        return True
    ranges = protected_ranges(text) if ranges is None else ranges
    return any(s < pos < e for s, e in ranges)


def _blank_code(text):
    chars = list(text)
    fenced = code_block_ranges(text)
    for s, e in fenced + inline_code_ranges(text, fenced):
        for i in range(s, e):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)


def grammar_artifacts(text, plain=None):
    """Grammar and punctuation artifacts in the prose of `text` that `plain` does not already have."""
    prose, base = _blank_code(text), _blank_code(plain) if plain is not None else ""
    issues = []
    for label, rx in _ARTIFACT_CHECKS:
        found = list(rx.finditer(prose))
        if len(found) > len(list(rx.finditer(base))):
            m = found[-1]
            issues.append("%s near %r" % (label, prose[max(0, m.start() - 20):m.end() + 20].strip()))
    return issues


def table_for_prompt():
    """The base and its examples, as the model planner reads them."""
    rows = []
    for grade, name in ((1, "mild"), (2, "moderate"), (3, "strong")):
        rows.append("- %s (grade %d): %s" % (name, grade, ", ".join(w for w, (g, _) in WORDS.items() if g == grade)))
        for role in ROLES:
            rows.append("    %s examples: %s" % (role, "; ".join('"%s"' % e for e in EXAMPLES[role][grade])))
    return "\n".join(rows)
