#!/bin/zsh
# Exact scoring on the bot's search (2026-12-06, the user: "yes test the exact scoring"): self-play from the bot's own recent pairings
# (results/exact_bot/starts.jsonl from bot/real_starts.py: our real four and theirs, their open sheet with the bot's spreads; battle_starts.js
# explicit mode, SEED_PER_JOB=1). Both sides play the bot's search (BATTLE_EVAL tree search, depth 2, k0 2, 80,000 leaf evaluations, the
# h64 net with its Perish / progress / Trick Room terms, M-D rules), side 0 (ours) with the bot's own-side rules. Arm A: nothing else.
# Arm B: side 0's search scores accuracy, full paralysis and secondary effects exactly (EXACT_ACC=s0 EXACT_PAR=1 EXACT_SEC=1, champ-battle
# v56: the deep search takes EXACT_ACC's side from the searching side). Same leaf budget in both arms: the live bot's time cap (15 s)
# would cut only its slowest decisions at exact scoring's ~1.9x. Same starts and luck in both arms; each arm on the progress page
# (pssim/exact_bot_<tag>_<arm>.log).
#   T=3 G=0 ./exact_bot.sh            (G: the game index to play, one line a job; ARMS="B": one arm against an earlier paired one)
emulate -R zsh   # a renamed argv[0] starting with b or s makes zsh emulate sh
cd "$(dirname $0)"
SP=$PWD/results/exact_bot; T=${T:-3}; G=${G:-0}; TAG=${TAG:-g$G}
B=${BIN:-../native/champ/bin/champ-battle-v56}; ED=../native/engine_data_full.json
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
  local a=$1 out=$SP/${TAG}_$1; mkdir -p $out; local x=(); [ $a = B ] && x=(EXACT_ACC=s0 EXACT_PAR=1 EXACT_SEC=1)
  local desc="Exact scoring on the bot's search, arm $a$([ $a = B ] && echo ": our side exact" || echo ": the bot's search")"
  echo "$desc" > $out.title
  echo "$(date +%H:%M:%S) $SP/idx_$TAG.json -> $out, $T threads ($desc)" > exact_bot_${TAG}_$a.log
  env $F $x nice -n 10 zsh -c 'exec -a "$0" "$@"' battlesim-champ-exact$a $B battle $ED $SP/starts_$TAG.jsonl $out $T >> exact_bot_${TAG}_$a.log 2>&1
  echo "$(date +%H:%M:%S) done: arm $a" >> exact_bot_${TAG}_$a.log
}
for a in ${=ARMS:-A B}; do arm $a & done; wait
echo "$(date '+%I:%M %p') done"
