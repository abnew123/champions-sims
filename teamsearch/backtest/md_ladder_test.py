"""Regidrago six, near-100% accuracy vs the usual ladder sets, against M-D ladder teams (the user, 2026-12-03: "sim it against the
ladder teams. also, let me know what stat spreads you end up going with").
Opponents: backtest/md_ladder_pool.py's pool (human sides of M-D Bo3 ladder games, brought fours as played), in its groups by
Mega and speed mode, weighted by share; entries drawn by rating and once-ish per player (TS_POOL_BY_PLAYER). Sim v51n1 (in-game
rules: the Dec 2 balance patch) with M-D's 2x Toxic Boost.
  1. each version's bring search per group (poolmode.search_team: the outcome model's top 3 brings, E_S games each, best kept)
  2. both versions scored with each version's brings on the same entries and seeds (E_C per group, SEEDS): the paired difference
     isolates the set changes; each version with its own brings is its score as a player would bring it
Spreads: the most common regional spread with the ladder's usual nature for the returning species; Regidrago (no regional data)
Timid 2/0/0/32/0/32, the ladder's usual nature. Sheets show no stat points.
  bin/teamsearch-py backtest/md_ladder_test.py     -> backtest/md/ladder_test/result.json, log backtest/md/ladder_test.log
"""
import os, sys, json, time, functools, collections
HERE = os.path.dirname(os.path.abspath(__file__)); TS = os.path.dirname(HERE)
OUT = os.path.join(HERE, 'md', os.environ.get('LT_DIR', 'ladder_test')); LOG = os.path.join(HERE, 'md', 'ladder_test.log')
os.environ.update(TS_SIM='v51n1', TS_TOXIC_BOOST='2', TS_POOL_BY_PLAYER='1', TS_POOL_ES=os.environ.get('TS_POOL_ES', '4'),
                  TS_POOL_EC=os.environ.get('TS_POOL_EC', '40'), TS_POOL_KEYS=os.path.join(OUT, 'pool_keys.json'))
os.environ.pop('TS_GAME_CACHE', None); os.environ.pop('TS_POOL_FIELD', None)
sys.path.insert(0, TS); os.chdir(TS)
import evaluate as E, poolmode as PM
THREADS = int(os.environ.get('LT_THREADS', 6)); SEEDS = [930000, 930500]
def say(s):
    with open(LOG, 'a') as f: f.write(f"{time.strftime('%I:%M %p')} {s}\n")

def S(species, item, ability, nature, evs, moves): return dict(species=species, item=item, ability=ability, nature=nature, evs=evs, moves=moves)
SETS = {
 'rd/Charizard-Y':   S('Charizard', 'Charizardite Y', 'Blaze', 'Modest', [28, 0, 13, 1, 0, 24], ['Heat Wave', 'Weather Ball', 'Solar Beam', 'Protect']),
 'rd/Gholdengo':     S('Gholdengo', 'Choice Specs', 'Good as Gold', 'Modest', [17, 0, 0, 17, 0, 32], ['Make It Rain', 'Shadow Ball', 'Power Gem', 'Trick']),
 'rd/Whimsicott':    S('Whimsicott', 'Focus Sash', 'Prankster', 'Timid', [2, 0, 0, 32, 0, 32], ['Tailwind', 'Moonblast', 'Encore', 'Protect']),
 'rd/Regidrago-std': S('Regidrago', 'Life Orb', "Dragon's Maw", 'Timid', [2, 0, 0, 32, 0, 32], ['Dragon Energy', 'Draco Meteor', 'Earth Power', 'Protect']),
 'rd/Regidrago-acc': S('Regidrago', 'Life Orb', "Dragon's Maw", 'Timid', [2, 0, 0, 32, 0, 32], ['Dragon Energy', 'Dragon Pulse', 'Earth Power', 'Protect']),
 'rd/Rillaboom-std': S('Rillaboom', 'Assault Vest', 'Grassy Surge', 'Adamant', [32, 32, 0, 0, 2, 0], ['Fake Out', 'Wood Hammer', 'Grassy Glide', 'High Horsepower']),
 'rd/Rillaboom-acc': S('Rillaboom', 'Assault Vest', 'Grassy Surge', 'Adamant', [32, 32, 0, 0, 2, 0], ['Fake Out', 'Wood Hammer', 'Grassy Glide', 'U-turn']),
 'rd/Sneasler-std':  S('Sneasler', 'White Herb', 'Unburden', 'Adamant', [2, 32, 0, 0, 0, 32], ['Close Combat', 'Gunk Shot', 'Rock Tomb', 'Protect']),
 'rd/Sneasler-acc':  S('Sneasler', 'White Herb', 'Unburden', 'Adamant', [2, 32, 0, 0, 0, 32], ['Fake Out', 'Close Combat', 'Dire Claw', 'Protect']),
}
TEAMS = {'usual': ['rd/Charizard-Y', 'rd/Gholdengo', 'rd/Whimsicott', 'rd/Regidrago-std', 'rd/Rillaboom-std', 'rd/Sneasler-std'],
         'sure-hit': ['rd/Charizard-Y', 'rd/Gholdengo', 'rd/Whimsicott', 'rd/Regidrago-acc', 'rd/Rillaboom-acc', 'rd/Sneasler-acc']}
for g, s in SETS.items(): E.G[g] = s; PM.Fx.G[g] = s                     # in memory only: grid_sets.json is not changed

@functools.lru_cache(maxsize=None)
def entries():
    P = json.load(open(os.path.join(OUT, 'pool.json')))['entries']; out = collections.defaultdict(list); bad = 0
    for e in P:
        names = {m['species'] for m in e['six']}
        if len(e['bring']) == 4 and set(e['bring']) <= names: out[e['group']].append(e)
        else: bad += 1
    if bad: say(f"  {bad} pool entries left out (a brought species not on the sheet)")
    return dict(out)
PM.entries = entries

def main():
    K, W = PM.keys(); N = 2 * len(K) * 3 * PM.E_S + 4 * len(SEEDS) * sum(min(PM.E_C, len(entries()[k])) for k in K); done = [0]; t0 = time.time()
    say(f"v51n1: Regidrago six, usual sets vs sure-hit sets, against {sum(map(len, entries().values()))} M-D ladder sides in {len(K)} groups; "
        f"{PM.E_S} screening and {PM.E_C} scoring games per group, seeds {SEEDS}")
    def tick(n, what):
        done[0] += n; say(f"  score (all runs): {done[0]}/{N} games, {round((time.time() - t0) / 60)} min ({what})")
    brings, R = {}, {}
    for name, gids in TEAMS.items():
        r = PM.search_team(gids, 920000, THREADS); brings[name] = r['chosen']; tick(r['games'], f'{name}: bring search')
    for b in TEAMS:
        for name, gids in TEAMS.items():
            for sd in SEEDS:
                tr = {n: (list(map(lambda x: TEAMS[name][TEAMS[b].index(x)], l)), list(map(lambda x: TEAMS[name][TEAMS[b].index(x)], bk))) for n, (l, bk) in brings[b].items()}
                r = PM.evaluate_team(gids, tr, sd, THREADS); R[(name, b, sd)] = r; tick(r['games'], f'{name} with {b} brings, seed {sd}')
    res = {}
    for b in TEAMS:
        for name in TEAMS:
            sc = [R[(name, b, sd)]['score'] for sd in SEEDS]; res[f'{name} with {b} brings'] = dict(score=sum(sc) / len(sc), by_seed=sc,
                by_group={k: sum(R[(name, b, sd)]['by_arch'][k] for sd in SEEDS) / len(SEEDS) for k in K})
    def paired(b):
        d = []
        for sd in SEEDS:
            A, B = R[('usual', b, sd)], R[('sure-hit', b, sd)]
            for j in A['per_job']:
                (wa, na), (wb, nb) = A['per_job'][j], B['per_job'][j]
                if na and nb: d.append((A['w_job'][j] / len(SEEDS), wb / nb - wa / na))
        m = sum(w * x for w, x in d) / sum(w for w, _ in d); n = len(d)
        var = sum(w * (x - m) ** 2 for w, x in d) / sum(w for w, _ in d); return dict(diff=m, se=(var / n) ** 0.5, games=n)
    res['paired'] = {b: paired(b) for b in TEAMS}
    res['brings'] = {b: {k: [[E.G[g]['species'] for g in v[0]], [E.G[g]['species'] for g in v[1]]] for k, v in brings[b].items()} for b in TEAMS}
    res['weights'] = W; res['sets'] = SETS; res['teams'] = TEAMS
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1)
    say("results: " + '; '.join(f"{k} {100 * v['score']:.1f}%" for k, v in res.items() if 'score' in v))
    say("sure-hit minus usual, same brings and games: " + '; '.join(f"{b} brings {100 * v['diff']:+.1f} ± {100 * v['se']:.1f}" for b, v in res['paired'].items()))
    say("regidrago test done")

if __name__ == '__main__': main()
