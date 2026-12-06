"""The command line: python abuse.py <command>.

    hook --host claude|codex          the UserPromptSubmit hook (reads the event on stdin)
    on | off | status | last | help   the plugin's switch, its settings, and the last emphasized prompt
    set style|planner|level VALUE      change a setting (style rude|neutral, planner auto|model|rules,
                                       level mild|moderate|strong)
    rewrite [TEXT ...]                 print an instruction with emphasis (TEXT, or stdin)
"""
import argparse
import io
import json
import sys

from . import hook, planners
from . import plan as planmod


def _utf8_stdout():
    if hasattr(sys.stdout, "buffer") and (sys.stdout.encoding or "").lower().replace("-", "") != "utf8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["hook"]:
        host = argv[argv.index("--host") + 1] if "--host" in argv[:-1] else "claude"
        return hook.main(host if host in ("claude", "codex") else "claude")
    _utf8_stdout()
    p = argparse.ArgumentParser(prog="abuse.py", description="Mark the important parts of an instruction with "
                                "graded rude words (or neutral emphasis).")
    sub = p.add_subparsers(dest="command")
    for name in ("on", "off", "status", "last", "help"):
        sub.add_parser(name)
    s = sub.add_parser("set")
    s.add_argument("key", choices=["style", "planner", "level"])
    s.add_argument("value")
    r = sub.add_parser("rewrite")
    r.add_argument("text", nargs="*", help="the instruction (default: stdin)")
    r.add_argument("--style", choices=hook.CHOICES["style"])
    r.add_argument("--planner", choices=hook.CHOICES["planner"])
    r.add_argument("--level", choices=["mild", "moderate", "strong", "1", "2", "3"])
    r.add_argument("--host", choices=["claude", "codex"],
                   help="whose CLI the model planner uses (default: claude if installed, else codex)")
    r.add_argument("--json", action="store_true", help="print the plan and the result as JSON")
    args = p.parse_args(argv)

    if args.command in (None, "help"):
        print(hook.HELP)
        return 0
    if args.command in ("on", "off", "status", "last"):
        print(hook.control(args.command))
        return 0
    if args.command == "set":
        message = hook.control("%s %s" % (args.key, args.value))
        if message is None:
            print("unknown value %r for %s" % (args.value, args.key), file=sys.stderr)
            return 2
        print(message)
        return 0

    text = " ".join(args.text) if args.text else sys.stdin.read()
    cfg = hook.load_config()
    if args.style:
        cfg["style"] = args.style
    if args.planner:
        cfg["planner"] = args.planner
    if args.level:
        cfg["max_level"] = hook.LEVEL_WORDS.get(args.level) or int(args.level)
    host = args.host or ("claude" if planners.find_cli("claude") else "codex")
    try:
        result = hook.rewrite(text, cfg, host=host)
    except planmod.PlanError as e:
        print("no valid plan: %s" % e, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"planner": result and result["planner"], "note": result and result["note"],
                          "plan": result and result["plan"], "emphasized": result and result["emphasized"]},
                         indent=2))
    elif result is None:
        print(text)
        print("(nothing to mark)", file=sys.stderr)
    else:
        print(result["emphasized"])
        print("(%s planner: %s%s)" % (result["planner"], planmod.summary(result["plan"]),
                                      "; " + result["note"] if result["note"] else ""), file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
