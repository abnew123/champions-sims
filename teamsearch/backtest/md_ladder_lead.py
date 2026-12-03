"""Regidrago six with the Regidrago + Whimsicott lead forced, against M-D ladder teams (the user, 2026-12-03: "Let's try forcing the
whim+drago start, I suspect it's being overplayed (since it fun to try out the new mon) but let's confirm via actually simmed matches").
Humans lead it in 28% of their games with Regidrago and bring Whimsicott 88% of the time; the free bring search (md_ladder_test.py)
almost never chose it. Same opponents, sets, sim and seeds as md_ladder_test.py (imported from it).
  1. per group and team (usual, sure-hit): the outcome model's top 3 brings among those leading Regidrago + Whimsicott (the back two
     vary), E_S games each on the free search's entries and seed, the best kept
  2. each team with its forced brings on the same entries and seeds as md_ladder_test.py's scoring games, paired with its free brings
     (those games come back from md_ladder_test.py's run dirs): forced minus free, per group and overall
  bin/teamsearch-py backtest/md_ladder_lead.py     -> backtest/md/ladder_test/lead_result.json, log backtest/md/ladder_lead.log
"""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import md_ladder_test as T
PM, E = T.PM, T.E
LOG = os.path.join(HERE, 'md', 'ladder_lead.log')
def say(s):
    with open(LOG, 'a') as f: f.write(f"{time.strftime('%I:%M %p')} {s}\n")

def forced_search(gids, seed0, threads, K=3):
    """search_team restricted to brings leading Regidrago + Whimsicott"""
    G_, _ = PM.keys(); pair = {g for g in gids if T.SETS[g]['species'] in ('Regidrago', 'Whimsicott')}
    R = {k: [c for c in PM.ranked(gids, k) if set(c[0]) == pair][:K] for k in G_}; ents = {k: PM.sample(k, PM.E_S, seed0) for k in G_}
    jobs, meta = [], []
    for k in G_:
        for c, (lead, back) in enumerate(R[k]):
            for ei, e in enumerate(ents[k]): jobs.append(PM.job(gids, lead, back, e, PM.sidx(k, ei))); meta.append((k, c, ei))
    rows = PM._run(gids, jobs, seed0, threads, f'plead{K}_{E.sim()}_es{PM.E_S}_{PM._jobhash(jobs)}')
    val = {m: PM._wins(r) for m, r in zip(meta, rows)}
    mean = lambda k, c: (lambda xs: sum(s / n for s, n in xs) / len(xs) if xs else 0.0)([val[(k, c, ei)] for ei in range(len(ents[k])) if val[(k, c, ei)][1]])
    best = {k: max(range(len(R[k])), key=lambda c: mean(k, c)) for k in G_}
    return {k: R[k][best[k]] for k in G_}, sum(n for _, n in val.values())

def paired(A, B):
    """B minus A over the same jobs, group-weighted"""
    d = []
    for j in A['per_job']:
        (wa, na), (wb, nb) = A['per_job'][j], B['per_job'][j]
        if na and nb: d.append((A['w_job'][j], wb / nb - wa / na))
    m = sum(w * x for w, x in d) / sum(w for w, _ in d); var = sum(w * (x - m) ** 2 for w, x in d) / sum(w for w, _ in d)
    return dict(diff=m, se=(var / len(d)) ** 0.5, games=len(d))

def main():
    K, W = PM.keys(); old = json.load(open(os.path.join(T.OUT, 'result.json')))
    N = 2 * len(K) * 3 * PM.E_S + 4 * len(T.SEEDS) * sum(min(PM.E_C, len(T.entries()[k])) for k in K); done = [0]; t0 = time.time()
    say(f"v51n1: Regidrago six with the Regidrago + Whimsicott lead forced vs its free brings, {len(K)} groups, seeds {T.SEEDS} "
        f"(the free brings' games come from the earlier test's cache)")
    def tick(n, what):
        done[0] += n; say(f"  score (all runs): {done[0]}/{N} games, {round((time.time() - t0) / 60)} min ({what})")
    res = {'forced_brings': {}, 'teams': {}}
    for name, gids in T.TEAMS.items():
        by_sp = {T.SETS[g]['species']: g for g in gids}
        free = {k: ([by_sp[s] for s in l], [by_sp[s] for s in b]) for k, (l, b) in old['brings'][name].items()}
        forced, n = forced_search(gids, 920000, T.THREADS); tick(n, f'{name}: forced-lead bring search')
        res['forced_brings'][name] = {k: [[E.G[g]['species'] for g in v[0]], [E.G[g]['species'] for g in v[1]]] for k, v in forced.items()}
        Rf, Rx = {}, {}
        for sd in T.SEEDS:
            Rf[sd] = PM.evaluate_team(gids, free, sd, T.THREADS); tick(Rf[sd]['games'], f'{name} free brings, seed {sd}')
            Rx[sd] = PM.evaluate_team(gids, forced, sd, T.THREADS); tick(Rx[sd]['games'], f'{name} forced lead, seed {sd}')
        avg = lambda R: sum(R[sd]['score'] for sd in T.SEEDS) / len(T.SEEDS)
        grp = lambda R: {k: sum(R[sd]['by_arch'][k] for sd in T.SEEDS) / len(T.SEEDS) for k in K}
        pd = [paired(Rf[sd], Rx[sd]) for sd in T.SEEDS]
        m = sum(p['diff'] for p in pd) / len(pd); se = (sum(p['se'] ** 2 for p in pd)) ** 0.5 / len(pd)
        res['teams'][name] = dict(free=avg(Rf), forced=avg(Rx), diff=m, se=se, free_by_group=grp(Rf), forced_by_group=grp(Rx))
        say(f"{name}: free brings {100 * avg(Rf):.1f}%, Regidrago + Whimsicott lead {100 * avg(Rx):.1f}%, paired {100 * m:+.1f} ± {100 * se:.1f}")
    res['weights'] = W
    json.dump(res, open(os.path.join(T.OUT, 'lead_result.json'), 'w'), indent=1)
    say("lead test done")

if __name__ == '__main__': main()
