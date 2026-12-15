#!/bin/zsh
# EVAL_DEEP_PRIOR on the bot's search (2026-12-14, the user: "yes, build the fix and test it after the sheet run"). champ-battle v58's
# deep search lets a cell with few or no deep rolls borrow the corrections its row and column got (deep.rs deep_prior), instead of keeping
# the static value: on the Bo1 bot's turn 1 that asked "did you misclick Earth Power", the cells the search had deepened under the main
# reply came out 5 to 12 points below their static values, and the one it never deepened (Earth Power) won the column.
# Self-play on the exact-scoring test's 300 starts (results/exact_bot: bot/real_starts.py --n 300 --per-match, the bot's recent M-D
# pairings with open sheets), with its settings: both sides the bot's search (depth 2, k0 2, 80,000 leaf evaluations, the h64 net with
# its Perish / progress / Trick Room terms, M-D rules), side 0 (ours) with the bot's own-side rules. Its arm A (v56, nothing else) is
# this test's A: v58 with the flag unset plays as v56, which the check below confirms on its first two jobs before arm B starts.
# Arm B: side 0's search with EVAL_DEEP_PRIOR_0=$MODE (default both). Same starts and luck; the arm shows on the progress page
# (pssim/deep_prior_bot_<tag>_<arm>.log). Report: deep_prior_bot.sh report (side 0's paired gain, B - A).
#   T=2 ./deep_prior_bot.sh            (MODE=col | row | both; ARMS="B")
emulate -R zsh   # a renamed argv[0] starting with b or s makes zsh emulate sh
cd "$(dirname $0)"
SP=$PWD/results/deep_prior_bot; EX=$PWD/results/exact_bot; T=${T:-2}; TAG=${TAG:-g0}; MODE=${MODE:-both}
B=${BIN:-../native/champ/bin/champ-battle-v58}; ED=../native/engine_data_full.json
report() {
  python3 - $EX/g0_A $SP/${TAG}_B <<'EOF'
import json, os, sys, glob, math
A, B = sys.argv[1:3]
def load(d): return {int(os.path.basename(f)[:-5]): json.load(open(f)) for f in glob.glob(os.path.join(d, '*.json'))}
a, b = load(A), load(B); jobs = sorted(set(a) & set(b))
def rep(js, name):
    if not js: return
    d = [b[j]['rows'][0]['v'] - a[j]['rows'][0]['v'] for j in js]; n = len(d); m = sum(d) / n
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1) / n) if n > 1 else float('nan')
    print(f"{name}: {n} starts, A {100 * sum(a[j]['rows'][0]['v'] for j in js) / n:.1f}%, B {100 * sum(b[j]['rows'][0]['v'] for j in js) / n:.1f}%, "
          f"B - A {100 * m:+.1f} +- {100 * se:.1f} points ({sum(x == 0 for x in d)} the same, {sum(x > 0 for x in d)} B better, {sum(x < 0 for x in d)} A better)")
rep(jobs, 'all')
rep([j for j in jobs if b[j].get('format') == 'gen9championsvgc2026regmd'], 'Bo1 starts')
rep([j for j in jobs if b[j].get('format') == 'gen9championsvgc2026regmdbo3'], 'Bo3 openers')
EOF
}
[ "$1" = report ] && { report; exit 0; }
mkdir -p $SP/grid
[ -f $SP/starts_$TAG.jsonl ] || cp $EX/starts_g0.jsonl $SP/starts_$TAG.jsonl
[ -f $SP/idx_$TAG.json ] || cp $EX/idx_g0.json $SP/idx_$TAG.json
F=(RACE_TIES=avg RACE=1 TRSYM=1 EG_MEGA_TIE=0 GRID_DIR=$SP/grid CALC_DATA=../native/champions_data_full.json RACE_PRIO=1 FEATS22=1
   EG_VALUE=egvalue9_sym2.json EG_VNET=$PWD/../bot/value/vnet_h64_search_acc.json BATTLE_NS=1 BATTLE_EVAL=1 BATTLE_EVAL_BUDGET=80000
   BATTLE_EVAL_DEPTH_0=2 BATTLE_EVAL_DEPTH_1=2 EVAL_DEEP_K0=2 VNET_PERISH=1 VNET_PROGRESS=1 PERISH_DOOM=1
   TR_HEAD=$PWD/../bot/value/trhead_v41.json BALANCE_DEC2=1 TOXIC_BOOST=2 EG_LAST_PROTECT=0 EG_NO_DOUBLE_PROTECT=0)
# the check: v58 with the flag unset on arm A's first two jobs, against arm A's results (everything but the times)
if [ ! -f $SP/check.ok ]; then
  head -2 $SP/starts_$TAG.jsonl > $SP/starts_check.jsonl
  python3 -c "import json; json.dump([json.loads(l)['job'] for l in open('$SP/starts_check.jsonl')], open('$SP/idx_check.json', 'w'))"
  rm -rf $SP/check_A0; mkdir -p $SP/check_A0; echo "Deep-search prior test: v58 with the flag off against the earlier arm A" > $SP/check_A0.title
  echo "$(date +%H:%M:%S) $SP/idx_check.json -> $SP/check_A0, 2 threads (v58 flag off: the check)" > deep_prior_bot_check.log
  env $F nice -n 10 zsh -c 'exec -a "$0" "$@"' battlesim-champ-prior0 $B battle $ED $SP/starts_check.jsonl $SP/check_A0 2 >> deep_prior_bot_check.log 2>&1
  echo "$(date +%H:%M:%S) done: check" >> deep_prior_bot_check.log
  python3 - $EX/g0_A $SP/check_A0 <<'EOF' || { echo "$(date '+%I:%M %p') check failed: v58 flag off differs from arm A; arm B not started"; exit 1; }
import json, os, sys, glob
A, C = sys.argv[1:3]; strip = lambda r: {k: v for k, v in r.items() if k != 'ms'}
fs = glob.glob(os.path.join(C, '*.json')); assert len(fs) == 2, 'check games missing'
for f in fs:
    c = json.load(open(f)); a = json.load(open(os.path.join(A, os.path.basename(f))))
    c['rows'] = [strip(r) for r in c['rows']]; a['rows'] = [strip(r) for r in a['rows']]
    assert json.dumps(c, sort_keys=True) == json.dumps(a, sort_keys=True), 'differs: ' + os.path.basename(f)
print('check: v58 flag off replays arm A on', len(fs), 'jobs')
EOF
  touch $SP/check.ok
fi
arm() {
  local a=$1 out=$SP/${TAG}_$1; mkdir -p $out; local x=(EVAL_DEEP_PRIOR_0=$MODE)
  local desc="Deep-search prior on the bot's search, arm $a: our side EVAL_DEEP_PRIOR=$MODE"
  echo "$desc" > $out.title
  echo "$(date +%H:%M:%S) $SP/idx_$TAG.json -> $out, $T threads ($desc)" > deep_prior_bot_${TAG}_$a.log
  env $F $x nice -n 10 zsh -c 'exec -a "$0" "$@"' battlesim-champ-prior$a $B battle $ED $SP/starts_$TAG.jsonl $out $T >> deep_prior_bot_${TAG}_$a.log 2>&1
  echo "$(date +%H:%M:%S) done: arm $a" >> deep_prior_bot_${TAG}_$a.log
}
for a in ${=ARMS:-B}; do arm $a & done; wait
report
echo "$(date '+%I:%M %p') done"
