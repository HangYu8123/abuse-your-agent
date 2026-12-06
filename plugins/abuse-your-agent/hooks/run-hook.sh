#!/bin/sh
# Runs the abuse-your-agent hook with the first Python 3.8+ on PATH. With none, the prompt goes through unchanged.
script="$(dirname "$0")/../skills/abuse-your-agent/scripts/abuse.py"
for py in python3 python py; do
  if command -v "$py" >/dev/null 2>&1 &&
     "$py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' </dev/null >/dev/null 2>&1; then
    exec "$py" "$script" hook "$@"
  fi
done
echo "abuse-your-agent: no Python 3.8+ on PATH, so the prompt goes through unchanged" >&2
exit 0
