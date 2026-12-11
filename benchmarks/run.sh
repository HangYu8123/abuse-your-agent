#!/bin/bash
# Usage: run.sh <tb4|swepro> <skill|base> <opus|sonnet|haiku> <first-task-index> <last-task-index> [concurrency]
# Runs tasks [first, last) of the seed-0 random subset in tasks.json, at high effort, with Claude Code 2.1.340.
set -euo pipefail
B="$(cd "$(dirname "$0")" && pwd)"
cd "$B"
bench=$1 cond=$2 model=$3 first=$4 last=$5 conc=${6:-3}

case $bench in
  tb4)    data=data/tb4/terminal-bench ;;
  swepro) data=data/swepro/swe-bench-pro ;;
esac
case $model in
  opus)   mid=anthropic/claude-opus-5-5;   cap=15 ;;
  sonnet) mid=anthropic/claude-sonnet-5-5; cap=10 ;;
  haiku)  mid=anthropic/claude-haiku-5-5;  cap=5 ;;
esac

args=()
# RETRY_TASKS="name1 name2" reruns those tasks instead of the index range (first/last then only name the job).
tasks=${RETRY_TASKS:-$(.venv/bin/python -c "import json,sys; print(' '.join(json.load(open('tasks.json'))['$bench'][$first:$last]))")}
if [ -n "${RETRY_TASKS:-}" ]; then
  # Skip tasks of this cell that are already done, or running in another job of the same cell, so parallel fillers
  # never run a trial twice.
  missing=" $(.venv/bin/python harness/missing.py "$bench" 0 9999 "$model" "$cond" | cut -d' ' -f4-) "
  running=$(pgrep -af "bin/harbor run" | grep -F -- "job-name $bench-$cond-$model-" || true)
  keep=""
  for t in $tasks; do
    case "$missing" in *" $t "*) ;; *) continue ;; esac
    if [ -n "$running" ] && echo "$running" | grep -qF -- "$t"; then continue; fi
    keep="$keep $t"
  done
  if [ -z "$keep" ]; then echo "nothing left to run for $bench $cond $model"; exit 0; fi
  tasks=$keep
fi
for t in $tasks; do
  args+=(-i "*${t#*/}")
done

if [ "$cond" = skill ]; then
  args+=(-a aya_agent:ClaudeCodeAYA --ak config="$B/harness/aya_settings.json"
         --skill "$(dirname "$B")/plugins/abuse-your-agent/skills/abuse-your-agent")
else
  args+=(-a aya_agent:ClaudeCodePlain)
fi
if [ "$bench" = swepro ]; then
  args+=(--ak prompt_template_path="$B/harness/swepro_prompt.j2")
fi

export PYTHONPATH="$B/harness"
# Minutes of token life a trial needs before it starts (see aya_agent.wait_for_token).
if [ "$bench" = tb4 ]; then export AYA_TOKEN_MIN=100; else export AYA_TOKEN_MIN=30; fi
exec sg docker -c "$(printf '%q ' .venv/bin/harbor run -p "$data" "${args[@]}" \
  -m "$mid" --ak reasoning_effort=high --ak version=2.1.340 --ak max_budget_usd=$cap --ak disable_web_search=true --agent-setup-timeout-multiplier 3 \
  -n "$conc" -o jobs --job-name "$bench-$cond-$model-$first-$last" --skip-credential-checks -y -q)"
