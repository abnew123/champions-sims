"""M-D ladder opponent pool (the user, 2026-12-03: "sim it against the ladder teams", for the near-100%-accuracy Regidrago six).
Every human side of a saved Showdown M-D Bo3 ladder game (predictor/replays, from M-D's start, Dec 2 8:39 am) with an open team sheet
becomes one entry, as pssim/opp_pool.py does for M-C: the six's sets from the sheet, the four brought in lead order (missing slots
filled from the same six's other games), the rating, the result. Bot accounts are left out (named "bot", or 90%+ of 10+ opponents
bots, as predictor/ladder_bots.py). Sheets show no stat points: species in regionals/smogon_mc_sets.json get that spread, others a
default by nature (+Spe natures: 2 HP / 32 attacking stat / 32 Spe; +Atk/+SpA: 32 HP / 32 attacking stat / 2 Spe; +Def/+SpD:
32 HP / 32 that stat / 2 attacking stat). Groups: the six's Mega (its first Mega Stone, else "no Mega") plus its speed mode (Tailwind,
Trick Room, both or neither); groups under 1% or 8 entries fold into "other". No usernames are written.
  bin/teamsearch-py backtest/md_ladder_pool.py   -> backtest/md/ladder_test/pool.json, pool_keys.json
  LT_DIR=<folder>: write to backtest/md/<folder> instead (a later pool, earlier tests' pools kept)
"""
import os, re, sys, json, glob, calendar, collections, random
HERE = os.path.dirname(os.path.abspath(__file__)); TS = os.path.dirname(HERE); ROOT = os.path.dirname(TS)
sys.path.insert(0, TS); sys.path.insert(0, os.path.join(ROOT, 'pssim'))
import sets_lib as L
from opp_pool import parse
OUT = os.path.join(HERE, 'md', os.environ.get('LT_DIR', 'ladder_test')); MD0 = calendar.timegm((2026, 12, 2, 13, 39, 0)); OPTIN = calendar.timegm((2026, 10, 20, 22, 49, 0))
SM = json.load(open(os.path.join(ROOT, 'regionals', 'smogon_mc_sets.json')))
PHYS = {'Adamant', 'Jolly', 'Brave', 'Naughty', 'Lonely', 'Hasty', 'Impish', 'Careful'}

def spread(species, nature):
    s = SM.get(species) or SM.get(species.split('-')[0])
    if s and s.get('evs'): return s['evs']
    a = 1 if nature in PHYS else 3
    if nature in ('Jolly', 'Timid', 'Hasty', 'Naive'): v = [2, 0, 0, 0, 0, 32]; v[a] = 32; return v
    if nature in ('Bold', 'Impish', 'Relaxed'): return [32, 0, 32, 0 if a == 1 else 2, 0, 0] if a == 3 else [32, 2, 32, 0, 0, 0]
    if nature in ('Calm', 'Careful', 'Sassy'): return [32, 0, 0, 2, 32, 0] if a == 3 else [32, 2, 0, 0, 32, 0]
    v = [32, 0, 0, 0, 0, 2]; v[a] = 32; return v

def players(path):
    names, t, rating = {}, None, {}
    for l in open(path, encoding='utf-8', errors='replace'):
        if l.startswith('|player|'):
            p = l.rstrip('\n').split('|')
            if len(p) > 3 and p[3]:
                names[p[2]] = re.sub(r'[^a-z0-9]', '', p[3].lower())
                if len(p) > 5 and p[5].isdigit(): rating[p[2]] = int(p[5])
        elif l.startswith('|t:|') and t is None: t = int(l[4:])
        elif l.startswith('|turn|1'): break
    return names, t, rating

def bots(files):
    G = [(t, n['p1'], n['p2']) for n, t, _ in map(players, files) if t and 'p1' in n and 'p2' in n]
    named = {x for _, a, b in G for x in (a, b) if 'bot' in x}; B = set(named); opp = collections.defaultdict(list)
    for t, a, b in G:
        if t >= OPTIN: opp[a].append(b); opp[b].append(a)
    for _ in range(10):
        new = {x for x, o in opp.items() if x not in B and len(o) >= 10 and sum(y in B for y in o) >= 0.9 * len(o)}
        if not new: break
        B |= new
    return B

def mega_of(six):
    for s in six:
        it = L.DEX['items'].get(L.idf(s['item'])) or {}
        if it.get('megaStone'): return L.battle_forme(s['species'], s['item'])
    return 'no Mega'

def mode(six):
    mv = {m for s in six for m in s['moves']}
    return {(True, True): 'TW+TR', (True, False): 'Tailwind', (False, True): 'Trick Room', (False, False): 'no speed control'}[('Tailwind' in mv, 'Trick Room' in mv)]

def main():
    D = os.path.join(TS, 'predictor', 'replays')
    allf = [f for f in glob.glob(os.path.join(D, '*.log')) if re.search(r'regm[cd]', os.path.basename(f))]
    B = bots(allf); files = sorted(f for f in allf if os.path.basename(f).startswith('gen9championsvgc2026regmdbo3-'))
    entries, by_six, pid = [], collections.defaultdict(list), {}
    for f in files:
        names, t, rating = players(f)
        if not t or t < MD0: continue
        sides, winner, turns = parse(open(f, encoding='utf-8', errors='replace').read())
        for s in ('p1', 'p2'):
            sd = sides[s]
            if names.get(s) in B or not sd['six'] or len(sd['six']) != 6 or len(sd['lead']) != 2: continue
            sp = [m['species'] for m in sd['six']]; lead = [sd['lead'].get(s + 'a'), sd['lead'].get(s + 'b')]
            if any(x is None or x not in sp for x in lead): continue
            for m in sd['six']: m['evs'] = spread(m['species'], m['nature'])
            seen = [x for x in sd['seen'] if x in sp]
            e = dict(id=os.path.basename(f)[:-4], side=s, six=sd['six'], lead=lead, seen=seen, rating=rating.get(s),
                     won=None if winner is None else winner == s, player=pid.setdefault(names.get(s), len(pid)))
            entries.append(e); by_six[frozenset(sp)].append(e)
    rng = random.Random(0)
    for e in entries:
        sp = [m['species'] for m in e['six']]; bring = list(e['seen'])[:4]; e['bring_seen'] = len(bring)
        if len(bring) < 4:
            others = collections.Counter(x for o in by_six[frozenset(sp)] if o is not e for x in o['seen'] if x not in bring)
            for x, _ in others.most_common():
                if len(bring) >= 4: break
                bring.append(x)
            rest = [x for x in sp if x not in bring]; rng.shuffle(rest)
            while len(bring) < 4: bring.append(rest.pop())
        e['bring'] = bring; e['arch'] = mode(e['six']); e['group'] = f"{mega_of(e['six'])} / {e['arch']}"
    c = collections.Counter(e['group'] for e in entries); n = len(entries)
    small = {g for g, k in c.items() if k < 8 or k < 0.01 * n}
    for e in entries:
        if e['group'] in small: e['group'] = 'other'
    c = collections.Counter(e['group'] for e in entries)
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(entries=entries, note='one entry per human side of a saved Showdown M-D Bo3 ladder game with an open team sheet; '
                   'sets from the sheet, spreads by species or nature default; players as numbers, no usernames'), open(os.path.join(OUT, 'pool.json'), 'w'))
    json.dump(dict(keys={g: dict(share=k / n, pool=k) for g, k in c.items()}), open(os.path.join(OUT, 'pool_keys.json'), 'w'), indent=1)
    print(f"{n} entries from {len({e['id'] for e in entries})} games and {len(pid)} players; brings fully seen {sum(e['bring_seen'] == 4 for e in entries)}; "
          f"rated {sum(1 for e in entries if e['rating'])}; {len(B)} bot accounts left out")
    for g, k in c.most_common(): print(f"   {g:45s} {k:5d} ({100 * k / n:.1f}%)")

if __name__ == '__main__': main()
