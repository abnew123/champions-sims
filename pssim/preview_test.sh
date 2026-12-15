#!/bin/zsh
# Self-play test of the engine-scored team preview (2026-12-15, the user: "yes, build it and test in self-play"): see bot/preview_test.py.
# Steps (each resumes): arms A and A2 (our real four) then C (the M-D fit's own pick) on one chain; arm M's picks (preview_engine on the
# M-D fit's candidates, T threads) then arm M (the engine-scored pick, only where it differs from A) on the other; all on the bot's search
# (exact_bot.sh's settings, champ-battle-v57), each arm on the progress page (pssim/preview_test_<arm>.log), then the paired report.
#   T=2 ./preview_test.sh            (T: threads for each chain: 2T in all)
emulate -R zsh   # a renamed argv[0] starting with b or s makes zsh emulate sh
cd "$(dirname $0)"
SP=$PWD/results/preview_test; T=${T:-2}; PY=$PWD/../.venv/bin/python3; PT=$PWD/../bot/preview_test.py
B=../native/champ/bin/battlesim-champ-preview; ED=../native/engine_data_full.json
mkdir -p $SP/grid
F=(RACE_TIES=avg RACE=1 TRSYM=1 EG_MEGA_TIE=0 GRID_DIR=$SP/grid CALC_DATA=../native/champions_data_full.json RACE_PRIO=1 FEATS22=1
   EG_VALUE=egvalue9_sym2.json EG_VNET=$PWD/../bot/value/vnet_h64_search_acc.json BATTLE_NS=1 BATTLE_EVAL=1 BATTLE_EVAL_BUDGET=80000
   BATTLE_EVAL_DEPTH_0=2 BATTLE_EVAL_DEPTH_1=2 EVAL_DEEP_K0=2 VNET_PERISH=1 VNET_PROGRESS=1 PERISH_DOOM=1
   TR_HEAD=$PWD/../bot/value/trhead_v41.json BALANCE_DEC2=1 TOXIC_BOOST=2 EG_LAST_PROTECT=0 EG_NO_DOUBLE_PROTECT=0)
arm() {
  local a=$1 out=$SP/out_$1; mkdir -p $out
  local desc="Engine-scored team preview, arm $a: $(case $a in A|A2) echo "the bot's real pick";; B) echo "the engine's pick, M-C fit";;
    M) echo "the engine's pick, M-D fit";; C) echo "the M-D fit's own pick";; esac)"
  echo "$desc" > $out.title
  echo "$(date +%H:%M:%S) $SP/idx_$a.json -> $out, $T threads ($desc)" > preview_test_$a.log
  env $F nice -n 10 $B battle $ED $SP/starts_$a.jsonl $out $T >> preview_test_$a.log 2>&1
  echo "$(date +%H:%M:%S) done: arm $a" >> preview_test_$a.log
}
# after Team search's M-D fit (TS_BRING_MD=1): two chains of T threads each. One plays our real four (A: the jobs the M-C fit covers, A2: the
# rest), then arm C (the M-D fit's own pick); the other makes arm M's engine-scored picks on the M-D fit's candidates, then plays them.
# Arm B (the M-C fit's candidates) was stopped after 148 of 600 picks.
[ -f $SP/starts_A.jsonl ] || $PY $PT starts A || { echo "arm A starts failed"; exit 1; }
[ -f $SP/starts_A2.jsonl ] || $PY $PT starts A2 || { echo "arm A2 starts failed"; exit 1; }
[ -d $SP/picks_c ] || TS_BRING_MD=1 $PY $PT cpick || { echo "arm C picks failed"; exit 1; }
[ -f $SP/starts_C.jsonl ] || $PY $PT starts C || { echo "arm C starts failed"; exit 1; }
{ arm A; arm A2; arm C; } &
{ { [ -f $SP/picks_md.done ] || { TS_BRING_MD=1 $PY $PT pick $T && touch $SP/picks_md.done; }; } &&
  { [ -f $SP/starts_M.jsonl ] || $PY $PT starts M; } && arm M || echo "arm M failed"; } &
wait
$PY $PT report
echo "$(date '+%I:%M %p') done"
