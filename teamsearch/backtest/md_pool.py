"""About N (100) M-D sixes for the bots (Battle sim asked on 2026-12-02 for the user: "I'd like to also try some random m-d teams based on
what team search's findings are"). Drawn from the M-C to M-D self-play's current state, backtest/md/sp_state.json.
Each field team gets round(N * its weight) slots, at least one when its weight is >= 0.5%. Its slots are filled in this order:
  1. the team itself
  2. the single swaps its climbs found better, best first: confirmed gains, then screened ones. These come from the climb logs of
     every iteration so far (md/iter*/climb_md_log.jsonl and the live climb_md_log.jsonl).
  3. the team with one set changed to another catalog set of the same forme: the hand-written and M-D new-item sets first, then
     M-C's item clusters
No near-duplicates: two teams with the same six Pokemon holding the same six items count as one. The item clause holds (no item
twice), and each team has one forme per species. Every set is legal on Showdown's M-D (md/showdown_md_2026-12-02.json: the species,
its item not Past, its moves in Showdown's Champions learnset), since the bots play there: the self-play's catalog also holds
Granbull and Porygon2, which are on the user's list but Past on Showdown. Slots a team can't fill go to the other teams by weight.
Written to bot/out/md_pool.json (git-ignored; Battle sim's bots read it) and backtest/md/md_pool.json. The shape matches
bot/out/regional_pool.json: [{"name": "md <field team> #<k>", "sets": [six {species, item, ability, nature, evs (stat points), moves}]}].
selfplay.py (SP_VER=md) reruns it after each scoring and climb step.
  bin/teamsearch-py backtest/md_pool.py [N]
"""
import json, os, sys, glob, collections
HERE = os.path.dirname(os.path.abspath(__file__)); TS = os.path.dirname(HERE); ROOT = os.path.dirname(TS)
sys.path.insert(0, TS)
import sets_lib as L
MD = os.path.join(HERE, 'md')
OUTS = [os.path.join(ROOT, 'bot', 'out', 'md_pool.json'), os.path.join(MD, 'md_pool.json')]
MIN_W = 0.005

def main(n=100):
    G = json.load(open(os.path.join(TS, 'grid_sets.json'))); S = json.load(open(os.path.join(MD, 'sp_state.json')))
    P = json.load(open(os.path.join(MD, 'md_swap_pool.json')))
    forme = lambda g: L.battle_forme(G[g]['species'], G[g]['item'])
    base = lambda g: (L.DEX['species'].get(L.idf(G[g]['species'])) or {}).get('base') or G[g]['species']
    alts = collections.defaultdict(list)                     # forme -> catalog gids, the new sets first
    for q in sorted((q for q in P if not q['fallback']), key=lambda q: 0 if q.get('new') in ('user', 'item') else 1):
        alts[q['forme']].append(q['gid'])
    logs = sorted(glob.glob(os.path.join(MD, 'iter*', 'climb_md_log.jsonl'))) + [p for p in [os.path.join(TS, 'climb_md_log.jsonl')] if os.path.exists(p)]
    swaps = collections.defaultdict(list)                    # start -> [(rank, gain, team)]
    for p in logs:
        for l in open(p):
            r = json.loads(l)
            for rank, key in ((0, 'confirmed'), (1, 'screened')):
                for c in r.get(key) or []:
                    if c['diff'] > 0 and c['out'] in r['team']:
                        swaps[r['start']].append((rank, -c['diff'], [c['into'] if g == c['out'] else g for g in r['team']]))
    SD = json.load(open(os.path.join(MD, 'showdown_md_2026-12-02.json'))); LEG, PAST, LS = set(SD['legal_species']), set(SD['past_items']), SD['learnsets']
    def legal(g):
        s = G[g]; sid = L.idf(s['species']); ls = LS.get(sid) or LS.get(L.idf(base(g)))
        return sid in LEG and L.idf(s['item'] or '') not in PAST and ls is not None and all(L.idf(m) in ls for m in s['moves'])
    def ok(team):
        its = [G[g]['item'] for g in team if G[g]['item']]
        return len(set(its)) == len(its) and len({base(g) for g in team}) == 6 and all(map(legal, team))
    key = lambda team: frozenset((G[g]['species'], G[g]['item']) for g in team)
    field = sorted(S['field'].items(), key=lambda kv: -kv[1]['w'])
    def candidates(name, t):
        yield t['gids']
        for _, _, team in sorted(swaps.get(name, []), key=lambda x: (x[0], x[1])): yield team
        for k in range(max((len(alts[forme(g)]) for g in t['gids']), default=0)):   # one slot changed, slots taking turns
            for i, g in enumerate(t['gids']):
                a = [x for x in alts[forme(g)] if x != g]
                if k < len(a): yield t['gids'][:i] + [a[k]] + t['gids'][i + 1:]
    gens = {nm: candidates(nm, t) for nm, t in field}; seen, pool = set(), collections.defaultdict(list)
    def take(nm):
        for team in gens[nm]:
            if ok(team) and key(team) not in seen:
                seen.add(key(team)); pool[nm].append(team); return True
        return False
    want = {nm: max(1, round(n * t['w'])) if t['w'] >= MIN_W else 0 for nm, t in field}
    for nm, _ in field:
        while len(pool[nm]) < want[nm] and take(nm): pass
    while sum(map(len, pool.values())) < n:                  # short teams' slots go to the others by weight
        if not any([take(nm) for nm, t in field if t['w'] >= MIN_W and sum(map(len, pool.values())) < n]): break
    out = []
    for nm, _ in field:
        for k, team in enumerate(pool[nm], 1):
            sets = [{f: G[g][f] for f in ('species', 'item', 'ability', 'nature', 'evs', 'moves')} for g in team]
            assert all(len(s['moves']) == 4 and sum(s['evs']) <= 66 and max(s['evs']) <= 32 for s in sets), (nm, k)
            out.append(dict(name=f"md {nm} #{k}", sets=sets))
    for p in OUTS:
        os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(out, open(p + '.tmp', 'w'), indent=1); os.replace(p + '.tmp', p)
    use = collections.Counter(L.battle_forme(s['species'], s['item']) for t in out for s in t['sets'])
    items = collections.Counter(s['item'] for t in out for s in t['sets'] if s['item'] in ('Choice Band', 'Choice Specs', 'Assault Vest', 'Toxic Orb',
                                'Flame Orb', 'Weakness Policy', 'Adrenaline Orb', 'Mirror Herb', 'Eviolite'))
    new = {L.DEX['species'][L.idf(x)]['name'] for x in json.load(open(os.path.join(MD, 'prior_zero.json')))}
    print(f"md pool: {len(out)} sixes from {sum(1 for v in pool.values() if v)} field teams (iteration {S['iter']}, step {S['step']}); "
          f"M-D species on {sum(any(s['species'] in new for s in t['sets']) for t in out)} sixes; new items: "
          + (', '.join(f'{i} {c}' for i, c in items.most_common()) or 'none') + "; most used: " + ', '.join(f'{f} {c}' for f, c in use.most_common(8)))

if __name__ == '__main__': main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
