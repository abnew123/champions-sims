"""Engine-scored team preview (2026-12-15, the user: "yes, build it and test in self-play", after the lead check found that the bot's
four-and-lead picks, sampled from Team search's bring model (fitted on M-C human Bo3 choices), differ by about 8.5 points of the engine's
own turn-1 value for the same team against the same six, and that those differences show up in results about one for one).

pick(mine, theirs): the bring model proposes our top K picks (lead pair + back pair) and the opponent's top M; every (ours, theirs) pair is
built as a turn-1 position (native/battle_starts.js, explicit mode) and scored by champ evalpos (side 0's win chance); the K x M matrix is
then solved:
  mode "eq": the zero-sum game's equilibrium (the opponent assumed to pick well among its M candidates), our pick sampled from our mix
  mode "br": the pick with the best value against the bring model's own weights for their M candidates
Nothing here reads chat or names. Used offline by bot/preview_test.py, and live by bot/brain.py through `preview_engine.py live` (below)."""
import json, os, sys, math, subprocess, tempfile, random
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS = os.path.join(ROOT, 'pssim')
for d in (os.path.join(ROOT, 'teamsearch', 'bring'), os.path.join(ROOT, 'teamsearch')):
    if d not in sys.path: sys.path.insert(0, d)
import feats as Fx, policy as Pol
_MODEL = None
def model():
    global _MODEL
    if _MODEL is None: _MODEL = Pol.model()
    return _MODEL

def bring_cands(team_sets, opp_sets, k):
    """the bring model's top k (bring, lead) picks for team_sets against opp_sets, as planner_bring ranks them (pssim/play_server.py):
    [(p, lead index pair, back index pair)] with p the model's probability renormalized over the k; None when a species is unknown to it"""
    team = [Fx.canon(x['species']) for x in team_sets]
    if any(g is None for g in team): return None
    opp = [(Fx.canon(x['species']), 1.0) for x in opp_sets]; opp = [(g, w) for g, w in opp if g]
    wB, wL, pb, pl = model(); m = Fx.Matchup(team, opp); sp = [Fx.G[g]['species'] for g in team]
    def lsm(u): u = np.asarray(u, float); return u - (u.max() + math.log(np.exp(u - u.max()).sum()))
    uB = lsm([np.dot(wB, m.bring_feats(S) + [sum(pb.get(sp[i], 0.0) for i in S)]) for S in Fx.BRINGS])
    cands = []
    for b, S in enumerate(Fx.BRINGS):
        Ls = Fx.leads(S); uL = lsm([np.dot(wL, m.lead_feats(Lp, S) + [sum(pl.get(sp[i], 0.0) for i in Lp)]) for Lp in Ls])
        for l, Lp in enumerate(Ls): cands.append((float(uB[b] + uL[l]), tuple(Lp), tuple(i for i in S if i not in Lp)))
    cands.sort(key=lambda c: -c[0]); top = cands[:k]
    w = np.exp(np.array([c[0] for c in top]) - top[0][0]); w = w / w.sum()
    return [(float(p), L, B) for p, (_, L, B) in zip(w, top)]

def solve(V):
    """the row player's maximin mix of the zero-sum game V (rows: ours, cols: theirs, entries: our win chance) and its value"""
    from scipy.optimize import linprog
    V = np.asarray(V, float); K, M = V.shape
    c = np.zeros(K + 1); c[-1] = -1.0                                   # maximize v
    A = np.hstack([-V.T, np.ones((M, 1))]); b = np.zeros(M)              # v - x.V[:, m] <= 0
    Aeq = np.hstack([np.ones((1, K)), np.zeros((1, 1))]); beq = [1.0]
    r = linprog(c, A_ub=A, b_ub=b, A_eq=Aeq, b_eq=beq, bounds=[(0, None)] * K + [(None, None)], method='highs')
    x = np.clip(r.x[:K], 0, None); x = x / x.sum(); return x, float(r.x[-1])

def score(mine, theirs, K=8, M=6, env=None, bin_=None, threads=2, workdir=None, budget=None, keep=False):
    """the K x M matrix of turn-1 values (our win chance) for the bring model's top K picks of ours against its top M of theirs.
    mine / theirs: six full sets each ({species, item, ability, nature, evs: [6], moves}). Returns (ours, theirs_c, V) or None"""
    ours = bring_cands(mine, theirs, K); them = bring_cands(theirs, mine, M)
    if not ours or not them: return None
    wd = workdir or tempfile.mkdtemp(prefix='preview_'); os.makedirs(wd, exist_ok=True)
    jobs = []
    for i, (_, L, B) in enumerate(ours):
        for j, (_, L2, B2) in enumerate(them):
            jobs.append({'mine': [mine[x] for x in L + B], 'theirs': [theirs[x] for x in L2 + B2], 'meta': {'i': i, 'j': j}})
    jf, sf, pf, of = (os.path.join(wd, n) for n in ('jobs.json', 'starts.jsonl', 'pos.jsonl', 'eval.jsonl'))
    json.dump(jobs, open(jf, 'w'))
    for f in (sf, of):
        if os.path.exists(f): os.remove(f)
    subprocess.run(['node', '../native/battle_starts.js', jf, sf, '1'], cwd=PS, check=True, capture_output=True)
    with open(pf, 'w') as f:
        for l in open(sf):
            s = json.loads(l); m = s['meta']
            f.write(json.dumps({'name': f"k{m['i']} m{m['j']}", 'turn': 1, 'side': 'p1', 'state': s['state']}) + '\n')
    e = dict(os.environ, **(env or {}))
    if budget: e['EVAL_BUDGET'] = str(budget)
    subprocess.run([bin_ or e['CHAMP_BIN'], 'evalpos', '../native/engine_data_full.json', pf, of, str(threads)], cwd=PS, env=e, check=True,
                   capture_output=True)
    V = np.full((len(ours), len(them)), np.nan)
    for l in open(of):
        r = json.loads(l)
        if 'value' not in r: continue
        i, j = (int(x[1:]) for x in r['name'].split())
        V[i, j] = r['value']
    if not keep:
        for f in (jf, sf, pf, of): os.remove(f)
        if not workdir: os.rmdir(wd)
    if np.isnan(V).any(): return None
    return ours, them, V

def pick(mine, theirs, rng=None, mode='eq', **kw):
    """our four for the battle (indices into mine: lead, lead, back, back) and the reasoning (the matrix, both mixes)"""
    rng = rng or random.Random()
    sc = score(mine, theirs, **kw)
    if sc is None: return None, None
    ours, them, V = sc
    q = np.array([p for p, _, _ in them]); x, val = solve(V)
    br = V @ q
    if mode == 'br': k = int(np.argmax(br)); mix = None
    else: k = rng.choices(range(len(ours)), weights=list(x))[0]; mix = [round(float(t), 3) for t in x]
    _, L, B = ours[k]
    info = {'mode': mode, 'k': k, 'eq_value': round(val, 4), 'mix': mix, 'br': [round(float(t), 4) for t in br],
            'ours': [[round(p, 3), list(L_), list(B_)] for p, L_, B_ in ours], 'theirs': [[round(p, 3), list(L_), list(B_)] for p, L_, B_ in them],
            'V': [[round(float(t), 4) for t in row] for row in V]}
    return list(L) + list(B), info

# The live bots' settings (2026-12-16, the user: "yes, put it on both bots with the fallback"): bot/preview_test.py's arm M as tested,
# +6.1 +- 2.6 points of win rate over the bot's own picks in self-play on 600 open-sheet M-D pairings. The bring model's M-D fit's
# candidates (run with TS_BRING_MD=1), K 10 of ours x M 4 of theirs, evalpos budget 10,000 on champ-battle-v57, mode br.
LIVE_BIN = os.path.join(ROOT, 'native', 'champ', 'bin', 'battlesim-champ-preview')   # -> champ-battle-v57
LIVE_K, LIVE_M, LIVE_BUDGET = 10, 4, 10000
LIVE_ENV = dict(RACE_TIES='avg', RACE='1', TRSYM='1', EG_MEGA_TIE='0', GRID_DIR=os.path.join(ROOT, 'bot', 'out', 'preview_grid'),
                CALC_DATA='../native/champions_data_full.json', RACE_PRIO='1', FEATS22='1', EG_VALUE='egvalue9_sym2.json',
                EG_VNET=os.path.join(ROOT, 'bot', 'value', 'vnet_h64_search_acc.json'), VNET_PERISH='1', VNET_PROGRESS='1', PERISH_DOOM='1',
                TR_HEAD=os.path.join(ROOT, 'bot', 'value', 'trhead_v41.json'), BALANCE_DEC2='1', TOXIC_BOOST='2', EG_LAST_PROTECT='0',
                EG_NO_DOUBLE_PROTECT='0', EVAL_SEEDS='32', EVAL_ADAPT='1', EVAL_DEPTH='2', EVAL_DEEP_K0='2')

def live():
    """bot/brain.py's engine pick, one process per team preview (the brain cuts it off at its time limit):
    {"mine": [6 sets], "theirs": [6 sets], "threads": 2} on stdin -> {"four": [lead, lead, back, back indices into mine] or null, "info"}"""
    req = json.load(sys.stdin)
    os.makedirs(LIVE_ENV['GRID_DIR'], exist_ok=True)
    four, info = pick(req['mine'], req['theirs'], rng=random.Random(), mode='br', K=LIVE_K, M=LIVE_M, env=LIVE_ENV, bin_=LIVE_BIN,
                      threads=int(req.get('threads', 2)), budget=LIVE_BUDGET)
    json.dump({'four': four, 'info': info, 'md_fit': bool(getattr(Fx, 'MD', False))}, sys.stdout)

if __name__ == '__main__' and sys.argv[1:2] == ['live']: live()
