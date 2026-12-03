"""The Raichu-Y Regidrago six with Gholdengo (Make It Rain: 95%, the six's last move that can miss) replaced, against M-D ladder teams
(the user, 2026-12-03: "if it also seems to be with raichu I wonder if we can also replace it, given it's the final non 100% er").
Candidates: the common partners of Regidrago + Whimsicott on the ladder, each with its most common all-100% ladder set and item not
already on the six; spreads as md_ladder_test.py (the most common regional spread with the ladder's usual nature; Heatran, new in
M-D, the default for a +SpA nature).
Each candidate six gets the bring searches of LT_MODES (free and/or forced: the Regidrago + Whimsicott lead) and is scored on the same
entries and seeds as the Raichu six (its games come back from cache), paired: candidate minus the Raichu six with Gholdengo.
  bin/teamsearch-py backtest/md_ladder_swap.py [candidate ...]   -> backtest/md/ladder_test/swap_result.json, log backtest/md/ladder_swap.log
"""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import md_ladder_test as T, md_ladder_lead as LD, md_ladder_raichu as RA
PM, E = T.PM, T.E
LOG = os.path.join(HERE, 'md', 'ladder_swap.log'); OUTF = os.path.join(T.OUT, 'swap_result.json')
MODES = os.environ.get('LT_MODES', 'forced').split(',')
def say(s):
    with open(LOG, 'a') as f: f.write(f"{time.strftime('%I:%M %p')} {s}\n")

CANDS = {
 'Gholdengo-acc': T.S('Gholdengo', 'Choice Specs', 'Good as Gold', 'Modest', [17, 0, 0, 17, 0, 32], ['Shadow Ball', 'Flash Cannon', 'Power Gem', 'Trick']),
 'Basculegion':   T.S('Basculegion', 'Choice Scarf', 'Adaptability', 'Adamant', [2, 32, 0, 0, 0, 32], ['Last Respects', 'Wave Crash', 'Aqua Jet', 'Flip Turn']),
 'Kingambit':     T.S('Kingambit', 'Chople Berry', 'Defiant', 'Adamant', [32, 32, 0, 0, 2, 0], ['Sucker Punch', 'Kowtow Cleave', 'Iron Head', 'Protect']),
 'Incineroar':    T.S('Incineroar', 'Sitrus Berry', 'Intimidate', 'Careful', [32, 0, 14, 0, 20, 0], ['Fake Out', 'Flare Blitz', 'Parting Shot', 'Throat Chop']),
 'Heatran':       T.S('Heatran', 'Leftovers', 'Flash Fire', 'Modest', [32, 0, 0, 32, 0, 2], ['Earth Power', 'Flash Cannon', 'Flamethrower', 'Protect']),
}
for k, s in CANDS.items(): g = f'rd/{k}'; T.SETS[g] = s; E.G[g] = s; PM.Fx.G[g] = s
BASE = RA.RAI

def main(names):
    K, W = PM.keys(); per = len(T.SEEDS) * sum(min(PM.E_C, len(T.entries()[k])) for k in K)
    N = len(names) * len(MODES) * (len(K) * 3 * PM.E_S + per) + len(MODES) * per; done = [0]; t0 = time.time()
    rr = json.load(open(os.path.join(T.OUT, 'raichu_result.json')))
    by_sp = {T.SETS[g]['species']: g for g in BASE}
    base_b = {m: {k: ([by_sp[x] for x in l], [by_sp[x] for x in bk]) for k, (l, bk) in rr['brings'][f'raichu {m}'].items()} for m in MODES}
    say(f"v51n1: Raichu-Y Regidrago six with Gholdengo replaced by {', '.join(names)}; {', '.join(MODES)} brings; {len(K)} groups, seeds {T.SEEDS} "
        f"(the Raichu six's games come from cache)")
    def tick(n, what):
        done[0] += n; say(f"  score (all runs): {done[0]}/{N} games, {round((time.time() - t0) / 60)} min ({what})")
    res = json.load(open(OUTF)) if os.path.exists(OUTF) else {}
    B = {m: {sd: PM.evaluate_team(BASE, base_b[m], sd, T.THREADS) for sd in T.SEEDS} for m in MODES}
    for m in MODES: tick(sum(B[m][sd]['games'] for sd in T.SEEDS), f'Raichu six, {m} brings (cache)')
    for nm in names:
        g = f'rd/{nm}'; team = [g if x == 'rd/Gholdengo' else x for x in BASE]; out = {'set': CANDS[nm]}
        for m in MODES:
            if m == 'free': r = PM.search_team(team, 920000, T.THREADS); b, n = r['chosen'], r['games']
            else: b, n = LD.forced_search(team, 920000, T.THREADS)
            tick(n, f'{nm}: {m} bring search')
            R = {sd: PM.evaluate_team(team, b, sd, T.THREADS) for sd in T.SEEDS}; tick(sum(R[sd]['games'] for sd in T.SEEDS), f'{nm}: {m} brings scored')
            ps = [RA.paired(B[m][sd], R[sd]) for sd in T.SEEDS]
            out[m] = dict(score=sum(R[sd]['score'] for sd in T.SEEDS) / len(T.SEEDS), base=sum(B[m][sd]['score'] for sd in T.SEEDS) / len(T.SEEDS),
                          diff=sum(p[0] for p in ps) / len(ps), se=sum(p[1] ** 2 for p in ps) ** 0.5 / len(ps),
                          by_group={k: sum(R[sd]['by_arch'][k] for sd in T.SEEDS) / len(T.SEEDS) for k in K},
                          base_by_group={k: sum(B[m][sd]['by_arch'][k] for sd in T.SEEDS) / len(T.SEEDS) for k in K},
                          brings={k: [[E.G[x]['species'] for x in v[0]], [E.G[x]['species'] for x in v[1]]] for k, v in b.items()})
            say(f"{nm}, {m} brings: {100 * out[m]['score']:.1f}% vs Gholdengo {100 * out[m]['base']:.1f}%, paired {100 * out[m]['diff']:+.1f} ± {100 * out[m]['se']:.1f}")
        res[nm] = out; res['weights'] = W
        json.dump(res, open(OUTF + '.tmp', 'w'), indent=1); os.replace(OUTF + '.tmp', OUTF)
    say("swap test done")

if __name__ == '__main__': main(sys.argv[1:] or list(CANDS))
