#!/bin/bash
# Freeze a run's process tree while the Mac is on battery below a charge floor, and thaw it on AC (SIGSTOP/SIGCONT:
# nothing is lost). Exits when the run ends.   cloud/pause_on_batt.sh <runner pid> <log> [floor %, default 100: any battery] [AC floor %]
# AC floor (default 10; Battle sim, 2026-12-03: the 70 W adapter can't keep up with ~10 busy cores, so the battery drains on AC too):
# also freeze at or below it on AC, and thaw only once the battery is back at the AC floor + 10.
cd "$(dirname "$0")/.."
ROOT=${1:?runner pid}; LOG=${2:?log}; FLOOR=${3:-100}; ACFLOOR=${4:-10}
tree() { local p=$1; echo $p; for c in $(pgrep -P $p); do tree $c; done; }
pct() { pmset -g batt | grep -o '[0-9]*%' | head -1 | tr -d %; }
onac() { pmset -g batt | head -1 | grep -q "AC Power"; }
low() { pmset -g batt | head -1 | grep -q "Battery Power" && [ $(pct) -lt $FLOOR ]; }
aclow() { onac && [ $(pct) -le $ACFLOOR ]; }
freeze() { kill -STOP $(tree $ROOT); sleep 1; kill -STOP $(tree $ROOT); frozen=1; }     # twice: a battle spawned meanwhile
frozen=0
while kill -0 $ROOT 2>/dev/null; do
  if [ $frozen = 0 ] && low; then
    freeze; echo "$(date '+%I:%M %p') paused (battery below $FLOOR%; frozen, nothing lost), resumes on AC power" >> $LOG
  elif [ $frozen = 0 ] && aclow; then
    freeze; echo "$(date '+%I:%M %p') paused (battery at $(pct)% on AC: the adapter can't keep up; frozen, nothing lost), resumes at $((ACFLOOR + 10))%" >> $LOG
  elif [ $frozen = 1 ] && onac && [ $(pct) -ge $((ACFLOOR + 10)) ]; then
    kill -CONT $(tree $ROOT); echo "$(date '+%I:%M %p') resumed (AC power, battery $(pct)%)" >> $LOG; frozen=0
  fi
  sleep 30
done
