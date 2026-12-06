#!/usr/bin/env python3
"""abuse-your-agent: python abuse.py help (Python 3.8+, standard library only)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True  # keep the plugin folder unchanged, so Codex's hook trust holds

from abuse_your_agent.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
