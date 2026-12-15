"""Fit the bring heuristic's weights to what Showdown M-C Bo3 players actually brought and led (previews.json).

Two conditional logits: which four of the six (15 options), then which two of those four lead (6 options), each on feats.py's
features plus a per-species prior (smoothed log-odds of being brought when on the team / of leading when brought, from the
training games only). Held-out games (1 in 5, by replay id) report top-1 / top-3 accuracy against simple baselines.
  python3 fit.py [--winners]        -> bring_model.json      (--winners: fit only on the winning side's choices)
  python3 fit.py --md               -> bring_model_md.json   (M-D: the rated M-D Bo3 ladder's human sides from md_previews.py, sets for
                                       M-D's new species from md_sets.json, i.e. TS_BRING_MD=1; held out by player pair, so a Bo3's games
                                       stay together; also scores the M-C fit on the same held-out M-D choices)
"""
import json, os, sys, math, hashlib, collections
import numpy as np
from scipy.optimize import minimize
HERE = os.path.dirname(os.path.abspath(__file__))
MDFIT = '--md' in sys.argv
if MDFIT: os.environ['TS_BRING_MD'] = '1'
import feats as Fx

def samples(games):
    out, skip = [], collections.Counter()
    for g in games:
        for s, o in (('p1', 'p2'), ('p2', 'p1')):
            me, op = g[s], g[o]
            if me.get('bot'): skip['bot side'] += 1; continue
            if len(me['six']) != 6 or len(op['six']) != 6: skip['six'] += 1; continue
            if len(me['brought']) != 4 or len(me['lead']) != 2 or not set(me['lead']) <= set(me['brought']): skip['bring'] += 1; continue
            mine = [Fx.canon(x) for x in me['six']]; theirs = [Fx.canon(x) for x in op['six']]
            if None in mine: skip['no set'] += 1; continue
            try:
                S = tuple(sorted(me['six'].index(x) for x in me['brought'])); Lp = tuple(sorted(me['six'].index(x) for x in me['lead']))
            except ValueError: skip['name'] += 1; continue
            out.append(dict(id=g['id'], won=me['won'], six=me['six'], mine=mine, opp=[(t, 1.0) for t in theirs if t], S=S, L=Lp,
                            pair=' '.join(sorted((Fx.L.idf(g['p1']['name'] or ''), Fx.L.idf(g['p2']['name'] or '')))),
                            new_mine=any(x in Fx.MD_SPECIES for x in me['six']), opp_six=op['six']))
    return out, skip

def test_split(rid): return int(hashlib.md5(rid.encode()).hexdigest(), 16) % 5 == 0

def priors(train):
    on, br, led = collections.Counter(), collections.Counter(), collections.Counter()
    for x in train:
        for i, sp in enumerate(x['six']):
            on[sp] += 1; br[sp] += i in x['S']; led[sp] += i in x['L']
    pb = {sp: math.log((br[sp] + 1) / (on[sp] - br[sp] + 1)) for sp in on}
    pl = {sp: math.log((led[sp] + 1) / (br[sp] - led[sp] + 1)) for sp in on}
    return pb, pl

def design(x, pb, pl):
    m = Fx.Matchup(x['mine'], x['opp'])
    XB = np.array([m.bring_feats(S) + [sum(pb.get(x['six'][i], 0.0) for i in S)] for S in Fx.BRINGS])
    XL = {S: np.array([m.lead_feats(Lp, S) + [sum(pl.get(x['six'][i], 0.0) for i in Lp)] for Lp in Fx.leads(S)]) for S in Fx.BRINGS}
    return XB, XL

def clogit(Xs, ys, l2=0.01):
    X = np.stack(Xs); y = np.asarray(ys); k = X.shape[2]; Xy = X[np.arange(len(y)), y]   # every choice set has the same size (15 or 6)
    def nll(w):
        u = X @ w; u = u - u.max(axis=1, keepdims=True); p = np.exp(u); p /= p.sum(axis=1, keepdims=True)
        f = -np.log(np.maximum(p[np.arange(len(y)), y], 1e-300)).sum(); g = -(Xy - np.einsum('nj,njk->nk', p, X)).sum(axis=0)
        return f + l2 * w @ w, g + 2 * l2 * w
    r = minimize(nll, np.zeros(k), jac=True, method='L-BFGS-B')
    return r.x

def loglik(Xs, ys, w):
    """mean log-probability of the actual choice"""
    out = []
    for X, y in zip(Xs, ys):
        u = X @ w; u = u - u.max(); out.append(u[y] - math.log(np.exp(u).sum()))
    return float(np.mean(out))

def acc(Xs, ys, w, top=1):
    return np.mean([y in np.argsort(-(X @ w))[:top] for X, y in zip(Xs, ys)])

if __name__ == '__main__' and not MDFIT:
    winners = '--winners' in sys.argv; noprior = '--noprior' in sys.argv
    games = json.load(open(os.path.join(HERE, 'previews.json')))['games']
    S_all, skip = samples(games)
    print(f'{len(S_all)} decisions from {len(games)} games; skipped {dict(skip)}')
    train = [x for x in S_all if not test_split(x['id']) and (x['won'] or not winners)]
    test = [x for x in S_all if test_split(x['id'])]
    pb, pl = priors(train)
    if noprior: pb, pl = {}, {}                                         # features only, no species popularity
    def build(xs):
        XB, yB, XL, yL = [], [], [], []
        for x in xs:
            b, l = design(x, pb, pl)
            XB.append(b); yB.append(Fx.BRINGS.index(x['S'])); XL.append(l[x['S']]); yL.append(Fx.leads(x['S']).index(x['L']))
        return XB, yB, XL, yL
    trB, tryB, trL, tryL = build(train); teB, teyB, teL, teyL = build(test)
    names_b = Fx.Matchup.BRING_NAMES + ['species_prior']; names_l = Fx.Matchup.LEAD_NAMES + ['species_lead_prior']
    wB = clogit(trB, tryB); wL = clogit(trL, tryL)
    # baselines: species prior only; matrix coverage only
    only = lambda k, j: np.eye(k)[j]
    pri_b, pri_l = only(len(names_b), -1), only(len(names_l), -1)
    cov_b, cov_l = only(len(names_b), 0), only(len(names_l), 0)
    print(f"bring (1 of 15)   held-out top-1 {acc(teB, teyB, wB):.3f}  top-3 {acc(teB, teyB, wB, 3):.3f}   | prior only {acc(teB, teyB, pri_b):.3f}  matrix cov only {acc(teB, teyB, cov_b):.3f}  random {1/15:.3f}")
    print(f"lead given bring  held-out top-1 {acc(teL, teyL, wL):.3f}  top-3 {acc(teL, teyL, wL, 3):.3f}   | prior only {acc(teL, teyL, pri_l):.3f}  matrix cov only {acc(teL, teyL, cov_l):.3f}  random {1/6:.3f}")
    sd_b = np.std(np.vstack(trB), axis=0); sd_l = np.std(np.vstack(trL), axis=0)
    print('bring weights (x feature SD):', ', '.join(f'{n} {w*s:+.2f}' for n, w, s in sorted(zip(names_b, wB, sd_b), key=lambda t: -abs(t[1] * t[2]))))
    print('lead weights  (x feature SD):', ', '.join(f'{n} {w*s:+.2f}' for n, w, s in sorted(zip(names_l, wL, sd_l), key=lambda t: -abs(t[1] * t[2]))))
    json.dump(dict(bring=dict(zip(names_b, wB.tolist())), lead=dict(zip(names_l, wL.tolist())), prior_bring=pb, prior_lead=pl,
                   n_train=len(train), n_test=len(test), winners_only=winners),
              open(os.path.join(HERE, 'bring_model' + ('_win' if winners else '') + ('_noprior' if noprior else '') + '.json'), 'w'), indent=1)

def md_main():
    """fit.py --md: the M-D fit, and the M-C fit scored on the same held-out M-D choices"""
    import time
    t0 = time.time()
    games = json.load(open(os.path.join(HERE, 'md_previews.json')))['games']
    S_all, skip = samples(games)
    print(f'{len(S_all)} human decisions from {len(games)} rated M-D Bo3 games; skipped {dict(skip)}', flush=True)
    held = lambda x: int(hashlib.md5(x['pair'].encode()).hexdigest(), 16) % 5 == 0
    train = [x for x in S_all if not held(x)]; test = [x for x in S_all if held(x)]
    pb, pl = priors(train)
    mc = json.load(open(os.path.join(HERE, 'bring_model.json')))
    wB0, wL0 = np.array(list(mc['bring'].values())), np.array(list(mc['lead'].values()))
    def build(xs, pb, pl, live=False, every_lead=False):
        XB, yB, XL, yL, XLall = [], [], [], [], []
        for n, x in enumerate(xs):
            if live: x = dict(x, opp=[(t, w) for t, w in x['opp'] if not t.startswith('md:')])   # as the bots run today: M-D species dropped
            b, l = design(x, pb, pl)
            XB.append(b); yB.append(Fx.BRINGS.index(x['S'])); XL.append(l[x['S']]); yL.append(Fx.leads(x['S']).index(x['L']))
            if every_lead: XLall.append(np.stack([l[S] for S in Fx.BRINGS]))
            if (n + 1) % 2000 == 0: print(f'  {n + 1} of {len(xs)} built, {time.time() - t0:.0f} s', flush=True)
        return XB, yB, XL, yL, XLall
    trB, tryB, trL, tryL, _ = build(train, pb, pl)
    wB = clogit(trB, tryB); wL = clogit(trL, tryL)
    names_b = Fx.Matchup.BRING_NAMES + ['species_prior']; names_l = Fx.Matchup.LEAD_NAMES + ['species_lead_prior']
    def score(xs, wB, wL, pb, pl, live=False):
        XB, yB, XL, yL, XLall = build(xs, pb, pl, live, every_lead=True)
        joint_hit = []
        for b, la, y in zip(XB, XLall, zip(yB, yL)):
            uB = b @ wB; uB = uB - uB.max(); uB = uB - math.log(np.exp(uB).sum())
            uL = la @ wL; uL = uL - uL.max(axis=1, keepdims=True); uL = uL - np.log(np.exp(uL).sum(axis=1, keepdims=True))
            j = np.unravel_index(np.argmax(uB[:, None] + uL), uL.shape); joint_hit.append(j == y)
        return dict(n=len(xs), bring1=acc(XB, yB, wB), bring3=acc(XB, yB, wB, 3), lead1=acc(XL, yL, wL), lead3=acc(XL, yL, wL, 3),
                    joint1=float(np.mean(joint_hit)), ll=loglik(XB, yB, wB) + loglik(XL, yL, wL))
    known = [x for x in test if not x['new_mine']]
    R = {'M-D fit, all held-out': score(test, wB, wL, pb, pl),
         'M-C fit + M-D sets, all held-out': score(test, wB0, wL0, mc['prior_bring'], mc['prior_lead']),
         'M-D fit, own six known to M-C': score(known, wB, wL, pb, pl),
         'M-C fit + M-D sets, own six known to M-C': score(known, wB0, wL0, mc['prior_bring'], mc['prior_lead']),
         'M-C fit as live today, own six known to M-C': score(known, wB0, wL0, mc['prior_bring'], mc['prior_lead'], live=True)}
    lines = [f'M-D bring fit ({time.strftime("%Y-%m-%d")}): {len(train)} train / {len(test)} held-out human decisions (held out by player pair), '
             f'{len(games)} rated M-D Bo3 games {time.strftime("%b %d", time.localtime(min(g["t"] for g in games if g["t"])))}'
             f'-{time.strftime("%b %d", time.localtime(max(g["t"] for g in games if g["t"])))}',
             f'held-out decisions whose own six has an M-D species the M-C fit lacks: {sum(x["new_mine"] for x in test)} of {len(test)} '
             f'(the bots fall back to the pool team\'s recorded four there); opposing six has one: '
             f'{sum(any(t.startswith("md:") for t, _ in x["opp"]) for x in test)} of {len(test)}',
             '', f'{"":46s} {"n":>5s}  bring top-1 / top-3 (of 15)   lead top-1 / top-3 (of 6)   four+lead top-1 (of 90)   log-lik per choice',
             f'{"random":46s} {"":5s}  {1/15:.3f} / {3/15:.3f}                {1/6:.3f} / {3/6:.3f}               {1/90:.3f}                     {math.log(1/90):.2f}']
    for k, r in R.items():
        lines.append(f'{k:46s} {r["n"]:5d}  {r["bring1"]:.3f} / {r["bring3"]:.3f}                {r["lead1"]:.3f} / {r["lead3"]:.3f}               {r["joint1"]:.3f}                     {r["ll"]:.2f}')
    sd_b = np.std(np.vstack(trB), axis=0); sd_l = np.std(np.vstack(trL), axis=0)
    lines += ['', 'M-D bring weights (x feature SD): ' + ', '.join(f'{n} {w*s:+.2f}' for n, w, s in sorted(zip(names_b, wB, sd_b), key=lambda t: -abs(t[1] * t[2]))),
              'M-D lead weights  (x feature SD): ' + ', '.join(f'{n} {w*s:+.2f}' for n, w, s in sorted(zip(names_l, wL, sd_l), key=lambda t: -abs(t[1] * t[2])))]
    print('\n'.join(lines), flush=True)
    open(os.path.join(HERE, 'bring_model_md.txt'), 'w').write('\n'.join(lines) + '\n')
    json.dump(dict(bring=dict(zip(names_b, wB.tolist())), lead=dict(zip(names_l, wL.tolist())), prior_bring=pb, prior_lead=pl,
                   n_train=len(train), n_test=len(test), winners_only=False, data='rated M-D Bo3 ladder, human sides (md_previews.py)',
                   held_out=R), open(os.path.join(HERE, 'bring_model_md.json'), 'w'), indent=1)

if __name__ == '__main__' and MDFIT:
    md_main()
