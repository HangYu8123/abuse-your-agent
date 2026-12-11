#!/bin/bash
# Emits one status line every 15 min, plus a line at once on new infra errors or low disk (then cleans it up).
# Kills every Harbor run once total spend passes $LIMIT.
B="$(cd "$(dirname "$0")/.." && pwd)"; cd "$B"
last_tick=0
# Only errors that appear after the watcher starts are reported.
last_err=$(.venv/bin/python harness/summarize.py --errors 2>&1 | grep -c '^error ')
while true; do
  s=$(.venv/bin/python harness/summarize.py --errors 2>&1)
  total=$(echo "$s" | grep -o 'cost: \$[0-9.]*' | tr -d 'cost: $')
  trials=$(echo "$s" | grep -o 'over [0-9]* trials' | grep -o '[0-9]*')
  nerr=$(echo "$s" | grep -c '^error ')
  disk=$(df --output=avail -BG / | tail -1 | tr -d ' G')
  mem=$(free -g | awk '/Mem:/{print $7}')
  running=$(sg docker -c "docker ps -q" 2>/dev/null | wc -l)
  now=$(date +%s)
  line="$(date +%H:%M) trials=$trials cost=\$$total containers=$running disk=${disk}G memfree=${mem}G errors=$nerr"
  if [ "$nerr" -gt "$last_err" ]; then echo "NEW INFRA ERROR: $line"; echo "$s" | grep '^error ' | tail -3; last_err=$nerr; fi
  if [ "$disk" -lt 15 ]; then harness/cleanup.sh >/dev/null 2>&1; disk2=$(df --output=avail -BG / | tail -1 | tr -d " G"); echo "LOW DISK $disk G, cleaned to ${disk2}G: $line"; fi
  # Kill switch: past the budget limit (LIMIT, default $150 API-equivalent) stop every Harbor run.
  if awk -v t="$total" -v l="${LIMIT:-150}" 'BEGIN{exit !(t > l)}'; then
    pkill -f "bin/harbor run"
    echo "BUDGET LIMIT \$${LIMIT:-150} PASSED, killed all runs: $line"
    exit 0
  fi
  if [ $((now - last_tick)) -ge 900 ]; then echo "$line"; last_tick=$now; fi
  sleep 60
done
