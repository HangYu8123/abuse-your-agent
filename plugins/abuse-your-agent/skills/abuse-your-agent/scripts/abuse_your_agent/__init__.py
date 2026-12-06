"""abuse-your-agent: mark the important parts of an instruction with graded rude words (or neutral emphasis).

Modules:
    lexicon   the graded rude-word base, its roles, and the code and grammar guards
    plan      a plan (marked parts and insertions): resolve, validate, and render it
    planners  the two planners: a model through the host's CLI, and a deterministic rule-based one
    hook      the UserPromptSubmit hook for Claude Code and Codex, its settings, and its history
"""

__version__ = "1.0.0"
