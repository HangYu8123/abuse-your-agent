"""Harbor agents for testing the abuse-your-agent plugin inside benchmark containers.

ClaudeCodePlain: Harbor's stock Claude Code agent, authenticated with the host's Claude subscription token
(read fresh from ~/.claude/.credentials.json for every trial, since access tokens expire).

ClaudeCodeAYA: the same, plus the plugin. Before each trial it runs the plugin's own UserPromptSubmit hook
(abuse_your_agent.hook.handle, unmodified, with its default settings: rude style, auto planner, strong level) on
the task's instruction on the host, and uploads the hook's JSON output into the container. The job's Claude Code
settings register a UserPromptSubmit hook that prints that JSON, so the model receives exactly the additional
context the installed plugin would give it, without needing Python inside the task image. The plugin's SKILL.md is
also installed in the container (harbor --skill), as it would be with the plugin installed.

The hook output for an instruction is cached by its sha256, so all three models get the same emphasized copy.
"""
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from harbor.agents.installed.claude_code import ClaudeCode

PLUGIN_SCRIPTS = Path(__file__).resolve().parents[2] / "plugins/abuse-your-agent/skills/abuse-your-agent/scripts"
CACHE = Path(os.environ.get("AYA_CACHE", Path(__file__).resolve().parent.parent / "aya_cache"))
REMOTE_HOOK_OUTPUT = "/tmp/aya-hook-output.json"
CREDENTIALS = Path.home() / ".claude" / ".credentials.json"

_lock = threading.Lock()


def _token():
    oauth = json.loads(CREDENTIALS.read_text())["claudeAiOauth"]
    left_min = (oauth["expiresAt"] / 1000 - time.time()) / 60
    return oauth["accessToken"], left_min


def hook_output(instruction):
    """The plugin hook's JSON answer to this instruction (None if it leaves the prompt unchanged)."""
    key = hashlib.sha256(instruction.encode("utf-8")).hexdigest()[:16]
    path = CACHE / ("%s.json" % key)
    with _lock:
        if path.exists():
            return json.loads(path.read_text())["hook_output"]
        if str(PLUGIN_SCRIPTS) not in sys.path:
            sys.path.insert(0, str(PLUGIN_SCRIPTS))
        from abuse_your_agent import hook  # the plugin's own code, unmodified

        home = CACHE / "home" / key
        os.environ["ABUSE_YOUR_AGENT_HOME"] = str(home)
        os.environ.pop("ABUSE_YOUR_AGENT", None)
        started = time.time()
        out = hook.handle({"hook_event_name": "UserPromptSubmit", "prompt": instruction, "session_id": key},
                          host="claude")
        last = hook.history(1)
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"hook_output": out, "instruction": instruction, "seconds": time.time() - started,
                                    "planner": last[0].get("planner") if last else None,
                                    "note": last[0].get("note") if last else None,
                                    "summary": last[0].get("summary") if last else None}, indent=2))
        return out


# The container gets a static access token, which it cannot refresh. A trial only starts when the token has this many
# minutes left (AYA_TOKEN_MIN, default 150, enough for a long Terminal-Bench trial); otherwise it waits for the host
# to refresh the token, and nudges the refresh with a one-word Haiku call once the token is about to expire.
TOKEN_MIN = float(os.environ.get("AYA_TOKEN_MIN", 150))


async def wait_for_token(need_min=TOKEN_MIN):
    while True:
        _, left_min = _token()
        if left_min >= need_min:
            return
        if left_min < 3:
            await asyncio.to_thread(_nudge_refresh)
        await asyncio.sleep(30)


def _nudge_refresh():
    """One process at a time: if the token is still about to expire, make a one-word Haiku call so the host CLI
    refreshes it."""
    import fcntl
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / "refresh.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if _token()[1] >= 3:
            return
        env = dict(os.environ, ABUSE_YOUR_AGENT_INNER="1")
        subprocess.run(["claude", "-p", "ok", "--model", "haiku", "--effort", "low", "--tools", "",
                        "--no-session-persistence"], env=env, capture_output=True, timeout=120)


async def stop_on_cancel(agent_run, environment):
    """Run the agent; if Harbor cancels it (agent time limit), kill Claude Code inside the container first. Otherwise
    the in-container process outlives the timeout and keeps spending, unrecorded, until the container is removed."""
    try:
        await agent_run
    except (asyncio.CancelledError, TimeoutError):
        try:
            await asyncio.wait_for(environment.exec(command="pkill -f 'claude --verbose' || true", user="root"), 30)
        except BaseException:
            pass
        raise


class ClaudeCodePlain(ClaudeCode):
    async def install(self, environment):
        # Some SWE-bench Pro images (teleport) carry stale Debian security lists, so apt cannot fetch nodejs. The
        # native Claude Code installer needs neither nodejs nor npm, so on failure retry without them. Trials whose
        # normal install works are unchanged.
        try:
            await super().install(environment)
        except Exception as e:
            self.logger.warning("Claude Code install failed (%s); retrying without nodejs and npm", str(e)[-200:])
            original = self.ensure_system_dependencies

            async def without_node(env, deps):
                return await original(env, tuple(d for d in deps if d not in ("nodejs", "npm")))

            self.ensure_system_dependencies = without_node
            try:
                await super().install(environment)
            finally:
                del self.ensure_system_dependencies

    async def run(self, instruction, environment, context):
        await wait_for_token()
        await stop_on_cancel(super().run(instruction, environment, context), environment)

    def _resolve_auth_env(self):
        token, left_min = _token()
        if left_min < 20:
            raise RuntimeError("Claude OAuth access token expires in %.0f min; refresh it on the host" % left_min)
        os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = token
        os.environ["CLAUDE_FORCE_OAUTH"] = "1"
        self._extra_env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        return super()._resolve_auth_env()


class ClaudeCodeAYA(ClaudeCodePlain):
    async def run(self, instruction, environment, context):
        # Render the prompt template first, so the hook sees exactly the prompt Claude Code receives, then call the
        # undecorated parent run() so the template is not applied twice.
        instruction = self.render_instruction(instruction)
        out = await asyncio.to_thread(hook_output, instruction)
        (Path(self.logs_dir) / "aya_hook_output.json").write_text(json.dumps(out, indent=2))
        if out:
            await self._upload_config_text(environment, content=json.dumps(out), remote_path=REMOTE_HOOK_OUTPUT,
                                           filename="aya-hook-output.json")
        await wait_for_token()
        await stop_on_cancel(ClaudeCode.run.__wrapped__(self, instruction, environment, context), environment)
