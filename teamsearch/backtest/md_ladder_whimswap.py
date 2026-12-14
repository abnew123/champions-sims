"""The Raichu-Y + Basculegion six with Whimsicott replaced, against M-D ladder teams (the user, 2026-12-13: "You can test the swaps.
I'll probably still stick to whims though"). The predictor's one-swap variants (predictor/md_rerun.py swaps) put Whimsicott as the
six's weakest slot, Archaludon and Kingambit among its best replacements; this checks that in the battle sim.
Opponents: md_ladder_pool.py's pool rebuilt from the Dec 2-13 Bo3 ladder games (LT_DIR=ladder_test_dec13; the Dec 3 tests' pool is
kept as it was). Candidates: each species' most common all-sure-hit ladder set whose item is not already on the six (Kingambit's
Life Orb and Assault Vest sets are taken by Regidrago and Rillaboom; Archaludon's Assault Vest sets too, and Snarl can miss), with
the regional spread as md_ladder_test.py. Each six gets its own free bring search (poolmode.search_team: the outcome model's top 3
brings per group, E_S games each, best kept) and is scored on the same entries and seeds, paired: candidate minus the six as it is.
Team ids are w13/..., so the Dec 3 tests' run folders are not touched.
  LT_DIR=ladder_test_dec13 bin/teamsearch-py backtest/md_ladder_whimswap.py [candidate ...]
      -> backtest/md/ladder_test_dec13/whimswap_result.json, .txt; log backtest/md/ladder_whimswap.log
  ... md_ladder_whimswap.py forced   (after the above; the user, 2026-12-13: "Can we test with forcing the whims drago lead for the
      whims version?"): the six as it is with the Regidrago + Whimsicott lead forced (md_ladder_lead.forced_search), on the same
      entries and seeds, paired with its free brings and with Kingambit's (those games come back from cache)
      -> whimforced_result.json, .txt; log backtest/md/ladder_whimforced.log
  ... md_ladder_whimswap.py kingambit   (the user, 2026-12-13: "let's test black glasses vs focus sash vs chople"): Kingambit's three
      ladder sets with an item free on the six, each in Whimsicott's place with its own free brings, paired with the six as it is and
      with the Chople Berry set (the six as it is and the Chople set's games come back from cache)
      -> kingambit_result.json, .txt; log backtest/md/ladder_kingambit.log
"""
import os, sys, json, time
os.environ.setdefault('LT_DIR', 'ladder_test_dec13')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import md_ladder_test as T, md_ladder_raichu as RA
PM, E = T.PM, T.E
LOG = os.path.join(HERE, 'md', 'ladder_whimswap.log'); OUTF = os.path.join(T.OUT, 'whimswap_result.json')
def say(s):
    with open(LOG, 'a') as f: f.write(f"{time.strftime('%I:%M %p')} {s}\n")
T.say = say                                                               # entries()'s notes go to this log

TEAM = json.load(open(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'sheets', 'raichu-basculegion', 'team.json')))
CANDS = {
 'Kingambit':  T.S('Kingambit', 'Chople Berry', 'Defiant', 'Adamant', [32, 32, 0, 0, 2, 0], ['Iron Head', 'Kowtow Cleave', 'Low Kick', 'Sucker Punch']),
 'Kingambit-BG':   T.S('Kingambit', 'Black Glasses', 'Defiant', 'Adamant', [32, 32, 0, 0, 2, 0], ['Kowtow Cleave', 'Sucker Punch', 'Swords Dance', 'Protect']),
 'Kingambit-Sash': T.S('Kingambit', 'Focus Sash', 'Defiant', 'Adamant', [32, 32, 0, 0, 2, 0], ['Iron Head', 'Kowtow Cleave', 'Low Kick', 'Sucker Punch']),
 'Archaludon': T.S('Archaludon', 'Leftovers', 'Stamina', 'Bold', [32, 0, 1, 1, 32, 0], ['Dragon Pulse', 'Electro Shot', 'Flash Cannon', 'Protect']),
}
SETS = {f'w13/{k}': {f: s[f] for f in ('species', 'item', 'ability', 'nature', 'evs', 'moves')} for k, s in TEAM.items()}
SETS.update({f'w13/{k}': s for k, s in CANDS.items()})
for g, s in SETS.items(): T.SETS[g] = s; E.G[g] = s; PM.Fx.G[g] = s
BASE = [f'w13/{k}' for k in TEAM]
LABEL = {'Kingambit-BG': 'Glasses', 'Kingambit-Sash': 'Sash'}                  # column names in the .txt
REF = None                                                                    # (kingambit mode) each other candidate also paired with this one

def main(names):
    K, W = PM.keys(); ents = T.entries(); per = len(T.SEEDS) * sum(min(PM.E_C, len(ents[k])) for k in K)
    N = (1 + len(names)) * (len(K) * 3 * PM.E_S + per); done = [0]; t0 = time.time()
    say(f"v51n1: Raichu-Y + Basculegion six with Whimsicott replaced by {', '.join(names)}; free brings; {sum(map(len, ents.values()))} "
        f"Dec 2-13 ladder sides in {len(K)} groups, {PM.E_S} screening and {PM.E_C} scoring games per group, seeds {T.SEEDS}, {T.THREADS} threads")
    def tick(n, what):
        done[0] += n; say(f"  score (all runs): {done[0]}/{N} games, {round((time.time() - t0) / 60)} min ({what})")
    sp = lambda b: {k: [[E.G[x]['species'] for x in v[0]], [E.G[x]['species'] for x in v[1]]] for k, v in b.items()}
    avg = lambda R: sum(R[sd]['score'] for sd in T.SEEDS) / len(T.SEEDS)
    grp = lambda R: {k: sum(R[sd]['by_arch'][k] for sd in T.SEEDS) / len(T.SEEDS) for k in K}
    r = PM.search_team(BASE, 920000, T.THREADS); bb = r['chosen']; tick(r['games'], 'six as it is: bring search')
    B = {}
    for sd in T.SEEDS: B[sd] = PM.evaluate_team(BASE, bb, sd, T.THREADS); tick(B[sd]['games'], f'six as it is: scored, seed {sd}')
    res = dict(base=dict(score=avg(B), by_group=grp(B), brings=sp(bb), sets=TEAM), weights=W,
               pool=dict(dir=os.path.basename(T.OUT), sides=sum(map(len, ents.values())), groups=len(K)))
    say(f"six as it is (Whimsicott): {100 * avg(B):.1f}%"); RR = {}
    for nm in names:
        g = f'w13/{nm}'; team = [g if x == 'w13/Whimsicott' else x for x in BASE]
        r = PM.search_team(team, 920000, T.THREADS); b = r['chosen']; tick(r['games'], f'{nm}: bring search')
        R = {}
        for sd in T.SEEDS: R[sd] = PM.evaluate_team(team, b, sd, T.THREADS); tick(R[sd]['games'], f'{nm}: scored, seed {sd}')
        ps = [RA.paired(B[sd], R[sd]) for sd in T.SEEDS]; RR[nm] = R
        res[nm] = dict(set=CANDS[nm], score=avg(R), diff=sum(p[0] for p in ps) / len(ps), se=sum(p[1] ** 2 for p in ps) ** 0.5 / len(ps),
                       by_group=grp(R), brings=sp(b))
        say(f"{nm} for Whimsicott: {100 * res[nm]['score']:.1f}% vs {100 * avg(B):.1f}%, paired {100 * res[nm]['diff']:+.1f} ± {100 * res[nm]['se']:.1f}")
        if REF in RR and nm != REF:
            ps = [RA.paired(RR[REF][sd], R[sd]) for sd in T.SEEDS]
            res[nm]['vs_ref'] = dict(ref=REF, diff=sum(p[0] for p in ps) / len(ps), se=sum(p[1] ** 2 for p in ps) ** 0.5 / len(ps))
            say(f"  {nm} minus {REF}: {100 * res[nm]['vs_ref']['diff']:+.1f} ± {100 * res[nm]['vs_ref']['se']:.1f}")
        json.dump(res, open(OUTF + '.tmp', 'w'), indent=1); os.replace(OUTF + '.tmp', OUTF)
    json.dump(res, open(OUTF + '.tmp', 'w'), indent=1); os.replace(OUTF + '.tmp', OUTF)
    L = [f"Raichu-Y + Basculegion six, Whimsicott replaced: v51n1 vs {res['pool']['sides']} M-D ladder sides (Dec 2-13 Bo3) in {len(K)} groups, "
         f"each six with its own free brings, seeds {T.SEEDS}", '',
         f"  six as it is (Whimsicott)   {100 * res['base']['score']:.1f}%"]
    L += [f"  {nm:14s} for Whimsicott   {100 * res[nm]['score']:.1f}%   paired {100 * res[nm]['diff']:+.1f} ± {100 * res[nm]['se']:.1f}" +
          (f"   minus {res[nm]['vs_ref']['ref']} {100 * res[nm]['vs_ref']['diff']:+.1f} ± {100 * res[nm]['vs_ref']['se']:.1f}" if 'vs_ref' in res[nm] else '')
          + f"   ({res[nm]['set']['item']}: {', '.join(res[nm]['set']['moves'])})" for nm in names]
    L += ['', f"  {'group':42s} {'share':>6s} {'Whims':>6s} " + ' '.join(f"{LABEL.get(nm, nm)[:9]:>9s}" for nm in names)]
    for k in sorted(K, key=lambda k: -W[k]):
        L.append(f"  {k:42s} {100 * W[k]:5.1f}% {100 * res['base']['by_group'][k]:5.1f}% " +
                 ' '.join(f"{100 * (res[nm]['by_group'][k] - res['base']['by_group'][k]):+8.1f} " for nm in names))
    L += ['', '  group columns after the first: points gained (+) or lost (-) against that group with the swap']
    open(OUTF[:-5] + '.txt', 'w').write('\n'.join(L) + '\n')
    say("kingambit set test done" if REF else "whimsicott swap test done")

def forced():
    global LOG
    import md_ladder_lead as LD
    LOG = os.path.join(HERE, 'md', 'ladder_whimforced.log'); OUTX = os.path.join(T.OUT, 'whimforced_result.json')
    K, W = PM.keys(); ents = T.entries(); per = len(T.SEEDS) * sum(min(PM.E_C, len(ents[k])) for k in K)
    old = json.load(open(OUTF)); N = len(K) * 3 * PM.E_S + 3 * per; done = [0]; t0 = time.time()
    say(f"v51n1: Raichu-Y + Basculegion six with the Regidrago + Whimsicott lead forced vs its free brings and vs Kingambit for "
        f"Whimsicott; {len(K)} groups, seeds {T.SEEDS}, {T.THREADS} threads (the free-brings games come from cache)")
    def tick(n, what):
        done[0] += n; say(f"  score (all runs): {done[0]}/{N} games, {round((time.time() - t0) / 60)} min ({what})")
    KG = [x if x != 'w13/Whimsicott' else 'w13/Kingambit' for x in BASE]
    gid = lambda team, b: {k: ([next(g for g in team if E.G[g]['species'] == x) for x in l], [next(g for g in team if E.G[g]['species'] == x) for x in bk])
                           for k, (l, bk) in b.items()}
    free, kb = gid(BASE, old['base']['brings']), gid(KG, old['Kingambit']['brings'])
    F, KR, X = {}, {}, {}
    for sd in T.SEEDS:
        F[sd] = PM.evaluate_team(BASE, free, sd, T.THREADS); KR[sd] = PM.evaluate_team(KG, kb, sd, T.THREADS)
        tick(F[sd]['games'] + KR[sd]['games'], f'free brings and Kingambit, seed {sd} (cache)')
    fb, n = LD.forced_search(BASE, 920000, T.THREADS); tick(n, 'forced-lead bring search')
    for sd in T.SEEDS: X[sd] = PM.evaluate_team(BASE, fb, sd, T.THREADS); tick(X[sd]['games'], f'forced lead: scored, seed {sd}')
    avg = lambda R: sum(R[sd]['score'] for sd in T.SEEDS) / len(T.SEEDS)
    grp = lambda R: {k: sum(R[sd]['by_arch'][k] for sd in T.SEEDS) / len(T.SEEDS) for k in K}
    def pr(A, B_):
        ps = [RA.paired(A[sd], B_[sd]) for sd in T.SEEDS]; return sum(p[0] for p in ps) / len(ps), sum(p[1] ** 2 for p in ps) ** 0.5 / len(ps)
    d1, d2 = pr(F, X), pr(X, KR); gF, gX, gK = grp(F), grp(X), grp(KR)
    best = {k: max(gF[k], gX[k]) for k in K}
    res = dict(free=avg(F), forced=avg(X), kingambit=avg(KR), forced_minus_free=dict(diff=d1[0], se=d1[1]),
               kingambit_minus_forced=dict(diff=d2[0], se=d2[1]), best_plan_per_group=sum(W[k] * best[k] for k in K),
               by_group=dict(free=gF, forced=gX, kingambit=gK),
               forced_brings={k: [[E.G[x]['species'] for x in v[0]], [E.G[x]['species'] for x in v[1]]] for k, v in fb.items()}, weights=W)
    json.dump(res, open(OUTX + '.tmp', 'w'), indent=1); os.replace(OUTX + '.tmp', OUTX)
    say(f"Whimsicott six: free brings {100 * res['free']:.1f}%, Regidrago + Whimsicott lead {100 * res['forced']:.1f}% (paired {100 * d1[0]:+.1f} ± "
        f"{100 * d1[1]:.1f}); Kingambit for Whimsicott {100 * res['kingambit']:.1f}%, minus the forced lead {100 * d2[0]:+.1f} ± {100 * d2[1]:.1f}")
    L = [f"Raichu-Y + Basculegion six: the Regidrago + Whimsicott lead forced, v51n1 vs the Dec 2-13 M-D ladder pool in {len(K)} groups, "
         f"seeds {T.SEEDS}", '',
         f"  Whimsicott six, free brings               {100 * res['free']:.1f}%",
         f"  Whimsicott six, Regidrago + Whimsicott lead {100 * res['forced']:.1f}%   paired vs free {100 * d1[0]:+.1f} ± {100 * d1[1]:.1f}",
         f"  Kingambit for Whimsicott, free brings     {100 * res['kingambit']:.1f}%   paired vs the forced lead {100 * d2[0]:+.1f} ± {100 * d2[1]:.1f}",
         f"  Whimsicott six, better of free / forced per group {100 * res['best_plan_per_group']:.1f}% (optimistic: picked on the same games)", '',
         f"  {'group':42s} {'share':>6s} {'free':>6s} {'forced':>7s} {'Kgambit':>8s}  forced lead's back two"]
    for k in sorted(K, key=lambda k: -W[k]):
        L.append(f"  {k:42s} {100 * W[k]:5.1f}% {100 * gF[k]:5.1f}% {100 * gX[k]:6.1f}% {100 * gK[k]:7.1f}%  {' + '.join(res['forced_brings'][k][1])}")
    open(OUTX[:-5] + '.txt', 'w').write('\n'.join(L) + '\n')
    say("whimsicott forced-lead test done")

if __name__ == '__main__':
    if sys.argv[1:] == ['forced']: forced()
    elif sys.argv[1:] == ['kingambit']:
        LOG = os.path.join(HERE, 'md', 'ladder_kingambit.log'); OUTF = os.path.join(T.OUT, 'kingambit_result.json'); REF = 'Kingambit'
        main(['Kingambit', 'Kingambit-BG', 'Kingambit-Sash'])
    else: main(sys.argv[1:] or list(CANDS))
