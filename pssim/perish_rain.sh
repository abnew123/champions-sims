#!/bin/zsh
# The Perish search against the Bo1 bot's fixed Perish-trap rain team (2026-12-05, the user: test the deeper Perish search offline).
# Starts: results/perish_rain/starts.jsonl from the bot's real Bo1 games against that team (jobs.json: our real four in lead order, their
# real leads and back as it showed, their open sheet with the bot's assumed spreads; native/battle_starts.js explicit mode, SEED_PER_JOB=1).
# Both sides play the bot's search (BATTLE_EVAL tree search, depth 2, k0 2, 80,000 leaf evaluations, the h64 net with its Perish /
# progress / Trick Room terms, M-D rules), side 0 (ours) with the bot's own-side rules. Arm A: nothing else. Arm B: side 0 only
# (BATTLE_PERISH_SIDE=0, champ-battle-v55) searches PDEPTH turns beyond the current one at PBUDGET leaves on turns with a Perish fight on
# (plan::perish_on). Same starts and luck in both arms. Each arm shows on the progress page (pssim/perish_rain_<arm>.log).
#   T=2 G=0 PDEPTH=3 ./perish_rain.sh            (G: the game index to play, one line a job)
# ARMS="B" TAG=g0p160 PBUDGET=160000: arm B only, paired with an earlier arm A on the same G (same starts and luck). At the bot's own
# 80,000 the extra depth gets no budget: v55 played the 129 games identically with and without PDEPTH=3 (128 same results; one game's
# log identical move for move), so arm B needs a larger PBUDGET to differ.
emulate -R zsh   # a renamed argv[0] starting with b or s makes zsh emulate sh
cd "$(dirname $0)"
SP=$PWD/results/perish_rain; T=${T:-2}; G=${G:-0}; PDEPTH=${PDEPTH:-3}; PBUDGET=${PBUDGET:-80000}; TAG=${TAG:-g$G}
B=${BIN:-../native/champ/bin/champ-battle-v55}; ED=../native/engine_data_full.json
mkdir -p $SP/grid
python3 -c "
import json
L=[l for l in open('$SP/starts.jsonl') if json.loads(l)['g']==$G]
open('$SP/starts_$TAG.jsonl','w').writelines(L)
json.dump(sorted({json.loads(l)['job'] for l in L}), open('$SP/idx_$TAG.json','w'))"
F=(RACE_TIES=avg RACE=1 TRSYM=1 EG_MEGA_TIE=0 GRID_DIR=$SP/grid CALC_DATA=../native/champions_data_full.json RACE_PRIO=1 FEATS22=1
   EG_VALUE=egvalue9_sym2.json EG_VNET=$PWD/../bot/value/vnet_h64_search_acc.json BATTLE_NS=1 BATTLE_EVAL=1 BATTLE_EVAL_BUDGET=80000
   BATTLE_EVAL_DEPTH_0=2 BATTLE_EVAL_DEPTH_1=2 EVAL_DEEP_K0=2 VNET_PERISH=1 VNET_PROGRESS=1 PERISH_DOOM=1
   TR_HEAD=$PWD/../bot/value/trhead_v41.json BALANCE_DEC2=1 TOXIC_BOOST=2 EG_LAST_PROTECT=0 EG_NO_DOUBLE_PROTECT=0)
arm() {
  local a=$1 out=$SP/${TAG}_$1; mkdir -p $out; local x=(); [ $a = B ] && x=(BATTLE_PERISH_DEPTH=$PDEPTH BATTLE_PERISH_BUDGET=$PBUDGET BATTLE_PERISH_SIDE=0)
  local desc="Perish search vs the rain team, arm $a$([ $a = B ] && echo ": our side depth $PDEPTH on Perish turns" || echo ": the bot's search")"
  echo "$desc" > $out.title
  echo "$(date +%H:%M:%S) $SP/idx_$TAG.json -> $out, $T threads ($desc)" > perish_rain_${TAG}_$a.log
  env $F $x nice -n 10 zsh -c 'exec -a "$0" "$@"' battlesim-champ-perish$a $B battle $ED $SP/starts_$TAG.jsonl $out $T >> perish_rain_${TAG}_$a.log 2>&1
  echo "$(date +%H:%M:%S) done: arm $a" >> perish_rain_${TAG}_$a.log
}
for a in ${=ARMS:-A B}; do arm $a & done; wait
echo "$(date '+%I:%M %p') done"
