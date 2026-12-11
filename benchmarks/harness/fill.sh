#!/bin/bash
# Usage: fill.sh <concurrency> <gate-usd> <missing.py args...>
# Runs every missing cell that missing.py lists, one Harbor job per (bench, cond, model), one after another. Each job
# starts only while total API-equivalent spend is under the gate. Infrastructure errors are retried once at the end.
B="$(cd "$(dirname "$0")/.." && pwd)"
cd "$B" || exit 1
conc=$1
gate=$2
shift 2

spend() {
  .venv/bin/python harness/summarize.py | grep -o 'cost: \$[0-9.]*' | grep -o '[0-9.]*$'
}

list=$(mktemp)
trap 'rm -f "$list"' EXIT
for pass in 1 2; do
  .venv/bin/python harness/missing.py "$@" > "$list"
  while read -r bench cond model tasks; do
    [ -z "$bench" ] && continue
    s=$(spend)
    if awk -v s="$s" -v g="$gate" 'BEGIN{exit !(s >= g)}'; then
      echo "$(date +%H:%M) spend \$$s >= \$$gate, skipping $bench $cond $model"
      continue
    fi
    echo "$(date +%H:%M) pass $pass, spend \$$s: $bench $cond $model, $(echo $tasks | wc -w) tasks"
    RETRY_TASKS="$tasks" ./run.sh "$bench" "$cond" "$model" fill "p$pass$(date +%H%M%S)" "$conc" \
      > "logs_fill_${bench}_${cond}_${model}_$(date +%H%M%S).txt" 2>&1
  done < "$list"
done
echo "$(date +%H:%M) fill $* done, spend \$$(spend)"
