"""The sure-hit Regidrago six with Mega Raichu Y in Charizard-Y's place, against M-D ladder teams (the user, 2026-12-03: "Let's try
raichu first"). Raichu-Y's No Guard makes every move sure-hit, so with it the six's only move that can miss is Make It Rain.
Raichu-Y: the ladder's set (96% of human sheets: Zap Cannon / Focus Blast / Fake Out / Protect, Timid, Lightning Rod before it Mega
Evolves) with the most common regional spread, Timid 32/0/11/0/0/23 (Smogon M-C usage 14%; 2/0/0/32/0/32 is 5%).
Same opponents, sim, seeds and bring procedure as md_ladder_test.py and md_ladder_lead.py:
  1. bring searches for the Raichu six: free (the outcome model's top 3) and with the Regidrago + Whimsicott lead forced
  2. both scored on the same entries and seeds as the Charizard six's games (those come back from cache), paired: Raichu minus
     Charizard with free brings, with the forced lead, and each six with the better of its two bring plans per group
  bin/teamsearch-py backtest/md_ladder_raichu.py   -> backtest/md/ladder_test/raichu_result.json, log backtest/md/ladder_raichu.log
"""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import md_ladder_test as T, md_ladder_lead as LD
PM, E = T.PM, T.E
LOG = os.path.join(HERE, 'md', 'ladder_raichu.log')
def say(s):
    with open(LOG, 'a') as f: f.write(f"{time.strftime('%I:%M %p')} {s}\n")

T.SETS['rd/Raichu-Y'] = s = T.S('Raichu', 'Raichunite Y', 'Lightning Rod', 'Timid', [32, 0, 11, 0, 0, 23], ['Zap Cannon', 'Focus Blast', 'Fake Out', 'Protect'])
E.G['rd/Raichu-Y'] = s; PM.Fx.G['rd/Raichu-Y'] = s
CHAR = T.TEAMS['sure-hit']; RAI = [g if g != 'rd/Charizard-Y' else 'rd/Raichu-Y' for g in CHAR]; T.TEAMS['raichu'] = RAI

def paired(A, B):
    """B minus A over the same jobs, group-weighted"""
    d = []
    for j in A['per_job']:
        (wa, na), (wb, nb) = A['per_job'][j], B['per_job'][j]
        if na and nb: d.append((A['w_job'][j], wb / nb - wa / na))
    m = sum(w * x for w, x in d) / sum(w for w, _ in d); var = sum(w * (x - m) ** 2 for w, x in d) / sum(w for w, _ in d)
    return m, (var / len(d)) ** 0.5

def main():
    K, W = PM.keys(); old = json.load(open(os.path.join(T.OUT, 'result.json'))); lead = json.load(open(os.path.join(T.OUT, 'lead_result.json')))
    N = 2 * len(K) * 3 * PM.E_S + 4 * len(T.SEEDS) * sum(min(PM.E_C, len(T.entries()[k])) for k in K); done = [0]; t0 = time.time()
    say(f"v51n1: Regidrago six with Mega Raichu Y in Charizard-Y's place vs the Charizard six, {len(K)} groups, seeds {T.SEEDS}, free and "
        f"forced-lead brings (the Charizard six's games come from cache)")
    def tick(n, what):
        done[0] += n; say(f"  score (all runs): {done[0]}/{N} games, {round((time.time() - t0) / 60)} min ({what})")
    by_sp = {T.SETS[g]['species']: g for g in CHAR}
    sp = lambda b: {k: ([by_sp[x] for x in l], [by_sp[x] for x in bk]) for k, (l, bk) in b.items()}
    brings = {('charizard', 'free'): sp(old['brings']['sure-hit']), ('charizard', 'forced'): sp(lead['forced_brings']['sure-hit'])}
    r = PM.search_team(RAI, 920000, T.THREADS); brings[('raichu', 'free')] = r['chosen']; tick(r['games'], 'Raichu six: bring search')
    fb, n = LD.forced_search(RAI, 920000, T.THREADS); brings[('raichu', 'forced')] = fb; tick(n, 'Raichu six: forced-lead bring search')
    R = {}
    for (team, mode), b in brings.items():
        gids = CHAR if team == 'charizard' else RAI
        for sd in T.SEEDS:
            R[(team, mode, sd)] = x = PM.evaluate_team(gids, b, sd, T.THREADS); tick(x['games'], f'{team} six, {mode} brings, seed {sd}')
    res = {'sets': {'Raichu-Y': s}, 'brings': {f'{t} {m}': {k: [[E.G[g]['species'] for g in v[0]], [E.G[g]['species'] for g in v[1]]] for k, v in b.items()}
                                                for (t, m), b in brings.items()}, 'weights': W}
    avg = lambda t, m: sum(R[(t, m, sd)]['score'] for sd in T.SEEDS) / len(T.SEEDS)
    grp = lambda t, m: {k: sum(R[(t, m, sd)]['by_arch'][k] for sd in T.SEEDS) / len(T.SEEDS) for k in K}
    for t in ('charizard', 'raichu'):
        for m in ('free', 'forced'): res[f'{t} {m}'] = dict(score=avg(t, m), by_group=grp(t, m))
        best = {k: max(grp(t, 'free')[k], grp(t, 'forced')[k]) for k in K}            # better plan per group: optimistic, same for both
        res[f'{t} best plan per group'] = dict(score=sum(W[k] * best[k] for k in K), by_group=best)
    for m in ('free', 'forced'):
        ps = [paired(R[('charizard', m, sd)], R[('raichu', m, sd)]) for sd in T.SEEDS]
        res[f'raichu minus charizard, {m}'] = dict(diff=sum(p[0] for p in ps) / len(ps), se=sum(p[1] ** 2 for p in ps) ** 0.5 / len(ps))
    json.dump(res, open(os.path.join(T.OUT, 'raichu_result.json'), 'w'), indent=1)
    say("results: " + '; '.join(f"{k} {100 * v['score']:.1f}%" for k, v in res.items() if isinstance(v, dict) and 'score' in v))
    say("Raichu minus Charizard, same brings plan and games: " + '; '.join(f"{m} {100 * res[f'raichu minus charizard, {m}']['diff']:+.1f} ± "
        f"{100 * res[f'raichu minus charizard, {m}']['se']:.1f}" for m in ('free', 'forced')))
    say("raichu test done")

if __name__ == '__main__': main()
