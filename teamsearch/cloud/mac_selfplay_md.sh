#!/bin/bash
# M-C to M-D self-play on the Mac, SP_CORES cores (default 4; the user allowed 6 on 2026-12-03) (the user, 2026-12-02: "some self play would be good", the day M-D's species and items
# were announced):
#   1. backtest/build_md.py: Stuttgart's field and sets, blind sets for M-D's new species and Megas, and M-D's new items on M-C sets
#   2. one-on-one cells for the sets that lack them
#   3. waits for the sim's binary (SP_SIM, default v51n1: Battle sim's champ-battle-v51, Showdown's M-D launch rules, with the Dec 2 balance patch)
#   4. backtest/selfplay.py run with SP_VER=md (outputs in backtest/md/)
# Every process runs as teamsearch-<program>. Progress cards come from backtest/md/selfplay.log and the climbs' round_md.log.
# A relaunch resumes (backtest/md/sp_state.json, the game cache). "prep" stops after the cells. It stops at the first failure,
# which is logged. TS_TOXIC_BOOST=<multiplier> passes M-D's Toxic Boost to the engine (unset: the engine's 1.5; the user: 2x, so
# launch with TS_TOXIC_BOOST=2).
#   usage, from the repo root: nohup teamsearch/bin/teamsearch-bash teamsearch/cloud/mac_selfplay_md.sh [prep] &
cd "$(dirname "$0")/.."
C=${SP_CORES:-4}; export TS_PARALLEL=1 TS_THREADS=$C TS_PREFILTER_PROCS=$C NPROC=$C
export PYTHONPATH="$(../.venv/bin/python3 -c 'import site; print(site.getsitepackages()[0])'):$PWD"
export TS_PROC_EXE=$PWD/bin/teamsearch-py TS_MOVESET=$PWD/../regionals/smogon_mc_2026-09_moveset.txt
PY=$PWD/bin/teamsearch-py; mkdir -p backtest/md; LOG=backtest/md/selfplay.log; SIM=${SP_SIM:-v51n1}
fail() { echo "$(date -u '+%m-%d %H:%M UTC'): $1 failed (exit $2)" >> $LOG; exit $2; }
if [ ! -f backtest/md/md_swap_pool.json ]; then
  echo "$(date '+%I:%M %p') $SIM M-D: building the field (Stuttgart), the blind sets and the new-item sets" >> $LOG
  nice -n 10 $PY backtest/build_md.py >> $LOG 2>&1 || fail build $?
fi
ids=(); while IFS= read -r l; do [ -n "$l" ] && ids+=("$l"); done < backtest/md/cells_md.txt
if [ ${#ids[@]} -gt 0 ]; then
  echo "$(date '+%I:%M %p') $SIM M-D: one-on-one cells for ${#ids[@]} sets" >> $LOG
  for t in 0 1; do (cd mx && TR=$t NPROC=$C nice -n 10 $PY grid_pool.py "${ids[@]}" >> ../round_cells.log 2>&1) || fail cells $?; done
  : > backtest/md/cells_md.txt
fi
[ "$1" = prep ] && exit 0
BIN=$($PY -c "import evaluate as E; print(E.SIMS['$SIM']['bin'])") || fail "sim lookup" $?
while [ ! -x ../native/champ/bin/$BIN ]; do
  echo "$(date '+%I:%M %p') paused until Battle sim's $BIN is in native/champ/bin (next check in 5 minutes)" >> $LOG; sleep 300
done
SP_VER=md SP_SIM=$SIM nice -n 10 $PY backtest/selfplay.py run >> $LOG 2>&1 || fail self-play $?
