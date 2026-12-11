#!/bin/bash
# Frees disk: prunes build cache and dangling images, and removes images of Terminal-Bench tasks that all three
# models have finished in both conditions (images still used by a container are kept, since rmi is not forced).
B="$(cd "$(dirname "$0")/.." && pwd)"; cd "$B"
sg docker -c "docker builder prune -f >/dev/null; docker image prune -f >/dev/null"
done_tasks=$(.venv/bin/python -c "
import csv, collections
c = collections.defaultdict(set)
for r in csv.DictReader(open('results.csv')):
    if r['bench'] == 'tb4' and r['status'] != 'error': c[r['task'].split('/')[-1]].add((r['model'], r['cond']))
print(' '.join(t for t, m in c.items() if len(m) == 6))")
for t in $done_tasks; do
  for img in $(sg docker -c "docker images --format '{{.Repository}}:{{.Tag}}'" | grep -F ":$t-"); do
    sg docker -c "docker rmi $img" >/dev/null 2>&1 && echo "removed $img"
  done
done
df -h / | tail -1
