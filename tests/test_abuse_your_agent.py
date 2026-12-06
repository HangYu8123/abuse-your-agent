"""Tests of abuse-your-agent: python -m unittest discover -s tests (Python 3.8+, no network, no model calls)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "abuse-your-agent"
SCRIPTS = PLUGIN / "skills" / "abuse-your-agent" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.dont_write_bytecode = True

from abuse_your_agent import hook, lexicon, planners  # noqa: E402
from abuse_your_agent import plan as P  # noqa: E402

SAMPLES = [
    "Fix the failing date parser in utils/dates.py. Do not add new test files. Make sure all existing tests pass. "
    "Keep the change small.",
    "fix the login bug",
    "Refactor the auth module.\n\n- Never commit secrets or tokens.\n- You must keep the public API unchanged.\n"
    "- Don't touch `setup.py`.\n- Update every docstring you change.\n\n```python\nx = parse('2026-01-01')\n"
    "# do not edit this line\n```",
    "The parser never terminates on leap years. Can you look into it? It is important that you do not change the "
    "CLI flags.",
    "Write a summary of https://example.com/a/b.html. Only use the facts on the page.",
    "IMPORTANT: Never push to main. Always open a PR. Run the tests before you commit. Do not skip the linter. "
    "Do not use sudo. Never edit generated files. Do not add dependencies.",
    "Please update $HOME/.config/app.toml and C:\\Users\\me\\app.ini so that every option you add has a default. "
    "You should keep the old keys.",
    "Add type hints to every function in src/core.py; don't change behavior, and make sure mypy passes!",
    "```\nonly code here, never touch it\n```",
]


def code_text(text):
    return [text[s:e].rstrip("\n") for s, e in lexicon.code_block_ranges(text) + lexicon.inline_code_ranges(text)]


class Lexicon(unittest.TestCase):
    def test_grades(self):
        self.assertEqual(lexicon.grade_of("fucking"), 3)
        self.assertEqual(lexicon.grade_of("No fucking bullshit:"), 3)
        self.assertEqual(lexicon.grade_of("No bullshit:"), 2)
        self.assertEqual(lexicon.grade_of("shitty"), 2)
        self.assertEqual(lexicon.grade_of("damn"), 1)
        self.assertEqual(lexicon.grade_of("you stupid agent", "insult"), 1)
        self.assertEqual(lexicon.grade_of("you stupid agent", "push"), 0)
        for role, by_grade in lexicon.EXAMPLES.items():
            for grade, examples in by_grade.items():
                for ex in examples:
                    self.assertEqual(lexicon.grade_of(ex, role), grade, ex)

    def test_strip_and_detect(self):
        self.assertEqual(lexicon.strip_rude("Try the fuck harder. The task is easy as fuck."),
                         "Try harder. The task is easy.")
        self.assertEqual(lexicon.strip_rude("just do the fucking job"), "Just do the job")
        self.assertEqual(lexicon.strip_rude("get this shit done"), "Get this done")
        self.assertEqual(lexicon.detect("git diff && git status"), [])

    def test_protected_ranges_spare_closing_punctuation(self):
        text = "Fix utils/dates.py. See https://x.org/a."
        self.assertFalse(lexicon.is_protected(text, text.index(". See")))
        self.assertTrue(lexicon.is_protected(text, text.index("/dates")))
        self.assertTrue(lexicon.is_protected(text, text.index("x.org")))
        self.assertFalse(lexicon.is_protected(text, len(text) - 1))

    def test_code_guards(self):
        text = "Header.\r\n```\r\nx = 1\r\n```\r\nAfter `y = 2` fence.\r\n"
        self.assertTrue(lexicon.in_code(text, text.index("x = 1")))
        self.assertTrue(lexicon.in_code(text, text.index("= 2")))
        self.assertFalse(lexicon.in_code(text, text.index("fence")))
        self.assertTrue(lexicon.in_code("```\nopen fence", 6))

    def test_grammar_artifacts(self):
        for bad in ("Do not change shitting any file.", "Do not damn add tests.", "Bad.. here", "Bad,, here"):
            self.assertTrue(lexicon.grammar_artifacts(bad), bad)
        self.assertEqual(lexicon.grammar_artifacts("Wait... every damn function must fucking work."), [])
        self.assertEqual(lexicon.grammar_artifacts("Odd.. text, kept.", plain="Odd.. text."), [])


class Plans(unittest.TestCase):
    TEXT = "Fix the parser in utils/dates.py. Do not add `tests/`."

    def plan(self, spans, level=3):
        return {"parts": [{"id": 1, "start": 0, "end": len(self.TEXT), "level": level, "spec": "task"}],
                "spans": spans}

    def test_valid_plan_renders_and_restores(self):
        text = self.TEXT
        pos = text.index("add")
        plan = self.plan([{"pos": pos, "text": "fucking", "role": "intensifier", "part": 1},
                          {"pos": len(text) - 1, "text": ", you lazy fuck", "role": "insult", "part": 1},
                          {"pos": len(text), "text": "Just do the fucking job", "role": "push", "part": "effort"}])
        self.assertEqual(P.validate(text, plan), [])
        self.assertEqual(P.render(text, plan), "Fix the parser in utils/dates.py. Do not fucking add `tests/`, you "
                                               "lazy fuck. Just do the fucking job.")

    def test_rejects_bad_plans(self):
        text = self.TEXT
        cases = {
            "inside code": [{"pos": text.index("tests/") + 2, "text": "fucking", "role": "intensifier", "part": 1}],
            "inside a path": [{"pos": text.index("/dates"), "text": "fucking", "role": "intensifier", "part": 1}],
            "inside a word": [{"pos": text.index("arser"), "text": "fucking", "role": "intensifier", "part": 1}],
            "wrong grade": [{"pos": text.index("add"), "text": "damn", "role": "intensifier", "part": 1}],
            "no intensifier": [{"pos": len(text) - 1, "text": ", you lazy fuck", "role": "insult", "part": 1}],
            "no base word": [{"pos": text.index("add"), "text": "really", "role": "intensifier", "part": 1}],
            "not a push": [{"pos": text.index("add"), "text": "fucking", "role": "intensifier", "part": 1},
                           {"pos": len(text), "text": "Cut the shit", "role": "push", "part": "effort"}],
            "too many insults": [{"pos": text.index("add"), "text": "fucking", "role": "intensifier", "part": 1}] + [
                {"pos": len(text), "text": ", you lazy fuck", "role": "insult", "part": "effort"}] * 4,
        }
        for name, spans in cases.items():
            self.assertTrue(P.validate(text, self.plan(spans)), name)
        too_strong = self.plan([{"pos": text.index("add"), "text": "fucking", "role": "intensifier", "part": 1}])
        self.assertTrue(P.validate(text, too_strong, max_level=2))

    def test_push_after_a_closing_parenthesis(self):
        text = "Fix it. (Do not touch the tests.)"
        out, _ = P.apply(text, [{"pos": len(text), "text": "Just do the fucking job", "role": "push",
                                 "part": "effort"}])
        self.assertEqual(out, text + " Just do the fucking job.")

    def test_push_after_unpunctuated_text_is_its_own_sentence(self):
        out, _ = P.apply("fix it", [{"pos": 6, "text": ", you lazy agent", "role": "insult", "part": 1},
                                    {"pos": 6, "text": ", just do the damn job", "role": "push", "part": "effort"}])
        self.assertEqual(out, "fix it, you lazy agent. Just do the damn job.")


class RulePlanner(unittest.TestCase):
    def test_samples_are_valid_and_keep_the_words(self):
        for text in SAMPLES:
            plan = planners.plan_rules(text)
            self.assertEqual(P.validate(text, plan), [], text)
            out = P.render(text, plan)
            self.assertEqual(code_text(out), code_text(text), text)
            self.assertEqual(lexicon.detect(P.render(text, plan, "neutral")), [], text)
            levels = [p["level"] for p in plan["parts"]]
            self.assertLessEqual(levels.count(3), 3)
            self.assertLessEqual(levels.count(2), 4)

    def test_safe_slots_always_validate(self):
        for text in SAMPLES:
            plan = planners.place(text, planners.requirements(text), safe=True)
            self.assertEqual(P.validate(text, plan), [], text)

    def test_conjunction_is_not_a_determiner(self):
        out = P.render(SAMPLES[6], planners.plan_rules(SAMPLES[6]))
        self.assertNotIn("that damn every", out)
        self.assertNotIn("that bloody every", out)

    def test_marks_requirements_not_descriptions(self):
        text = SAMPLES[3]
        out = P.render(text, planners.plan_rules(text))
        self.assertTrue(out.startswith("The parser never terminates on leap years."))
        self.assertIn("do not fucking change the CLI flags", out)

    def test_insults_do_not_repeat(self):
        for text in SAMPLES:
            insults = [s["text"] for s in planners.plan_rules(text)["spans"] if s["role"] == "insult"]
            self.assertEqual(len(insults), len(set(insults)), text)

    def test_code_only_prompt_is_untouched(self):
        plan = planners.plan_rules(SAMPLES[-1])
        self.assertEqual(plan["parts"], [])
        self.assertEqual(plan["spans"], [])

    def test_level_cap(self):
        for text in SAMPLES:
            plan = planners.plan_rules(text, max_level=1)
            self.assertEqual(P.validate(text, plan, max_level=1), [], text)
            self.assertLessEqual(max([lexicon.grade_of(s["text"], s["role"]) for s in plan["spans"]] or [0]), 1)

    def test_escalation(self):
        self.assertTrue(planners.is_correction("still failing, same error"))
        self.assertTrue(planners.is_correction("That's wrong, the build doesn't compile"))
        self.assertFalse(planners.is_correction("Add a test for the parser"))
        first = P.render("still failing", planners.plan_rules("still failing", escalation=1))
        second = P.render("still failing", planners.plan_rules("still failing", escalation=2))
        self.assertEqual(lexicon.grade_of(first.replace("still failing", "")), 2)
        self.assertEqual(lexicon.grade_of(second.replace("still failing", "")), 3)

    def test_neutral_style(self):
        text = SAMPLES[0]
        out = P.render(text, planners.plan_rules(text), "neutral")
        self.assertEqual(lexicon.detect(out), [])
        self.assertIn("CRITICAL: DO NOT add new test files.", out)


def fake_model(answer):
    def call(prompt, host, model=None, timeout=40):
        call.prompts.append(prompt)
        return answer if isinstance(answer, str) else "Here you go:\n```json\n%s\n```" % json.dumps(answer)
    call.prompts = []
    return call


class ModelPlanner(unittest.TestCase):
    TEXT = SAMPLES[0]

    def test_valid_answer(self):
        call = fake_model({"parts": [
            {"quote": "Fix the failing date parser", "importance": "high", "spec": "task"},
            {"quote": "Make sure all existing tests pass", "importance": "high", "spec": "correctness"},
            {"quote": "Keep the change small", "importance": "low", "spec": "other"}]})
        plan, used, note = planners.make_plan(self.TEXT, planner="model", call=call)
        self.assertEqual((used, note), ("model", ""))
        out = P.render(self.TEXT, plan)
        self.assertIn("Make fucking sure all existing tests pass", out)
        self.assertIn(self.TEXT.split(".")[1].strip(), out)  # "Do not add new test files" left unmarked
        self.assertIn("<instruction>\n%s\n</instruction>" % self.TEXT, call.prompts[0])

    def test_loose_quotes_and_clauses_map_to_sentences(self):
        text = "Keep the change small, and do not touch the public API of `parse_date`."
        call = fake_model({"parts": [{"quote": "Keep the change small", "importance": "low"},
                                     {"quote": "do not touch the public API of parse_date", "importance": "high",
                                      "spec": "correctness"}]})
        plan, used, _ = planners.make_plan(text, planner="model", call=call)
        self.assertEqual(used, "model")
        self.assertEqual(len(plan["parts"]), 1)
        self.assertIn("do not fucking touch", P.render(text, plan))

    def test_failures_fall_back_to_rules(self):
        for answer in ("I can't help with that.", {"parts": [{"quote": "not in the text at all", "importance": "high"}]}):
            plan, used, note = planners.make_plan(self.TEXT, planner="model", call=fake_model(answer))
            self.assertEqual(used, "rules")
            self.assertIn("model planner failed", note)
            self.assertEqual(P.validate(self.TEXT, plan), [])

    def test_retry_carries_the_errors(self):
        call = fake_model("no json")
        planners.make_plan(self.TEXT, planner="model", call=call)
        self.assertEqual(len(call.prompts), 2)
        self.assertIn("previous answer was rejected", call.prompts[1])

    def test_auto_choice(self):
        self.assertEqual(planners.choose("fix the login bug", "auto"), "rules")
        self.assertEqual(planners.choose(SAMPLES[5], "auto"), "model")

    def test_parse_json_takes_the_largest_object(self):
        self.assertEqual(planners.parse_json('{"a": 1} then {"parts": [], "x": {"y": 2}}'),
                         {"parts": [], "x": {"y": 2}})


class Hook(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="aya-test-")
        self.env = {k: os.environ.get(k) for k in ("ABUSE_YOUR_AGENT_HOME", "ABUSE_YOUR_AGENT", planners.INNER_ENV)}
        os.environ["ABUSE_YOUR_AGENT_HOME"] = self.home
        os.environ.pop("ABUSE_YOUR_AGENT", None)
        os.environ.pop(planners.INNER_ENV, None)
        hook.save_config(dict(hook.DEFAULTS, planner="rules"))

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.home, ignore_errors=True)

    def event(self, prompt, session="s1"):
        return {"hook_event_name": "UserPromptSubmit", "session_id": session, "prompt": prompt, "cwd": self.home}

    def test_injects_hidden_context(self):
        out = hook.handle(self.event(SAMPLES[0]))
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertNotIn("decision", out)
        self.assertIn("<emphasized_message>", ctx)
        self.assertIn("Do not fucking add new test files", ctx)
        self.assertIn("do not quote or mention it unless the user asks", ctx)
        self.assertEqual(hook.history(1)[0]["original"], SAMPLES[0])

    def test_control_commands_block_the_prompt(self):
        for prompt in ("/abuse-your-agent off", "/abuse-your-agent:abuse-your-agent off", "$abuse-your-agent off",
                       "abuse off"):
            out = hook.handle(self.event(prompt), host="claude")
            self.assertEqual(out["decision"], "block", prompt)
            self.assertIn("is off", out["reason"])
            self.assertTrue(out["hookSpecificOutput"]["suppressOriginalPrompt"])
        self.assertIsNone(hook.handle(self.event(SAMPLES[0])))
        self.assertNotIn("hookSpecificOutput", hook.handle(self.event("abuse on"), host="codex"))
        self.assertIsNotNone(hook.handle(self.event(SAMPLES[0])))
        self.assertIn("style neutral", hook.handle(self.event("abuse neutral"))["reason"])
        self.assertIn("strongest grade 1", hook.handle(self.event("abuse level mild"))["reason"])
        self.assertIn("Last emphasized prompt", hook.handle(self.event("abuse last"))["reason"])
        self.assertIsNone(hook.handle(self.event("abuse of notation in the proof is fine")))

    def test_one_shot_and_skips(self):
        hook.control("off")
        out = hook.handle(self.event("abuse: " + SAMPLES[0]))
        self.assertIn("Do not fucking add", out["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("abuse:", out["hookSpecificOutput"]["additionalContext"].split("<emphasized_message>")[1])
        hook.control("on")
        for prompt in ("/review this", "$skill do it", "<task-notification>done</task-notification>", "thanks!", ""):
            self.assertIsNone(hook.handle(self.event(prompt)), prompt)
        os.environ[planners.INNER_ENV] = "1"
        self.assertIsNone(hook.handle(self.event(SAMPLES[0])))
        os.environ.pop(planners.INNER_ENV)
        os.environ["ABUSE_YOUR_AGENT"] = "off"
        self.assertIsNone(hook.handle(self.event(SAMPLES[0])))

    def test_corrections_escalate_per_session(self):
        hook.handle(self.event("still failing, same error"))
        second = hook.handle(self.event("still failing, same error"))["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(hook.history(1)[0]["corrections"], 2)
        self.assertEqual(lexicon.grade_of(second.split("<emphasized_message>")[1]), 3)
        hook.handle(self.event("still failing", session="other"))
        self.assertEqual(hook.history(1)[0]["corrections"], 1)
        hook.handle(self.event(SAMPLES[0]))
        hook.handle(self.event("still failing"))
        self.assertEqual(hook.history(1)[0]["corrections"], 1)

    def test_long_prompts_send_only_the_marked_parts(self):
        filler = " ".join("This is background sentence number %d about the system." % i for i in range(300))
        out = hook.handle(self.event("Do not delete the database. " + filler + " Make sure the tests pass."))
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertLess(len(ctx), hook.CONTEXT_LIMIT + 1000)
        self.assertIn("<emphasized_parts>", ctx)
        self.assertIn("Do not fucking delete the database", ctx)

    def test_status_reports_the_hook(self):
        self.assertIn("has not run yet", hook.control("status"))
        hook.handle(self.event(SAMPLES[1]))
        self.assertIn("The hook last ran", hook.control("status"))


class EntryPoints(unittest.TestCase):
    """The commands the hooks run, as subprocesses."""

    def run_hook(self, cmd, prompt, **env):
        home = tempfile.mkdtemp(prefix="aya-test-")
        try:
            full_env = dict(os.environ, ABUSE_YOUR_AGENT_HOME=home, PYTHONDONTWRITEBYTECODE="1", **env)
            full_env.pop(planners.INNER_ENV, None)
            event = json.dumps({"hook_event_name": "UserPromptSubmit", "session_id": "x", "prompt": prompt})
            proc = subprocess.run(cmd, input=event.encode("utf-8"), capture_output=True, timeout=60, env=full_env)
            return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_python_entry(self):
        code, out, _ = self.run_hook([sys.executable, str(SCRIPTS / "abuse.py"), "hook", "--host", "codex"],
                                     "fix the login bug")
        self.assertEqual(code, 0)
        self.assertIn("damn", json.loads(out)["hookSpecificOutput"]["additionalContext"])

    def test_fails_open(self):
        proc = subprocess.run([sys.executable, str(SCRIPTS / "abuse.py"), "hook"], input=b"not json",
                              capture_output=True, timeout=60)
        self.assertEqual((proc.returncode, proc.stdout), (0, b""))
        self.assertIn(b"abuse-your-agent", proc.stderr)

    @unittest.skipUnless(shutil.which("sh"), "no POSIX shell")
    def test_shell_launcher(self):
        code, out, err = self.run_hook(["sh", str(PLUGIN / "hooks" / "run-hook.sh"), "--host", "claude"],
                                       "fix the login bug")
        self.assertEqual(code, 0, err)
        self.assertIn("additionalContext", out)

    def test_manifests(self):
        for rel in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
            market = json.loads((ROOT / rel).read_text(encoding="utf-8"))
            source = market["plugins"][0]["source"]
            self.assertEqual(ROOT / (source if isinstance(source, str) else source["path"]), PLUGIN)
        for rel in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", "hooks/hooks.json", "hooks/codex.json"):
            json.loads((PLUGIN / rel).read_text(encoding="utf-8"))
        codex = json.loads((PLUGIN / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertTrue((PLUGIN / codex["hooks"]).is_file())
        self.assertTrue((PLUGIN / codex["interface"]["logo"]).is_file())
        self.assertTrue((PLUGIN / "LICENSE").is_file())
        for path in PLUGIN.rglob("*"):  # the plugin directory refuses files over 256 KiB
            self.assertLess(path.stat().st_size, 256 * 1024, path)


if __name__ == "__main__":
    unittest.main()
