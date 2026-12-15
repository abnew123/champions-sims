"""Team preview decisions from the rated M-D Bo3 ladder (the replay collector's saves, teamsearch/predictor/replays), for the M-D
bring fit (Battle sim's request, approved by the user 2026-12-15: the M-C fit has no set for M-D's new species).

  decisions  per game and side: the six (team preview), the two led, the four brought (every switch-in), the winner, as
             fetch_preview.py does for M-C; bot sides flagged with bot/md_rotate.py's rule (a name with "bot" in it, or 10+ games
             with 90%+ bot opponents, repeated until stable), so fit.py --md trains on human choices only
  sets       for each species the M-C fit has no set for (feats.canon -> None), its most common open-sheet set among human
             sides, a spread from sets_lib.fill_spread (bot/md_rotate.py to_set) -> md_sets.json, which feats.py reads under
             TS_BRING_MD=1
  python3 md_previews.py        -> md_previews.json (not committed: data), md_sets.json
"""
import os, re, sys, glob, json, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'bot')); sys.path.insert(0, HERE)
import md_rotate as MR
os.environ.pop('TS_BRING_MD', None)
import feats as Fx                                                   # without the switch: which species the M-C fit can't place
idf = MR.idf

def species(s): return s.split(',')[0].strip()

def parse(text, rid):
    six = {'p1': [], 'p2': []}; lead = {'p1': [], 'p2': []}; brought = {'p1': [], 'p2': []}; mega = {'p1': None, 'p2': None}
    name = {}; win = None; turn = 0; t0 = None
    for l in text.split('\n'):
        p = l.split('|')
        if len(p) < 2: continue
        if p[1] == 'player' and len(p) > 3 and p[3]: name.setdefault(p[2], p[3])
        elif p[1] == 'poke' and p[2] in six: six[p[2]].append(species(p[3]))
        elif p[1] in ('switch', 'drag', 'replace'):
            side = p[2][:2]; sp = re.sub(r'-Mega.*$', '', species(p[3]))
            if turn == 0 and len(lead[side]) < 2: lead[side].append(sp)
            if sp not in brought[side]: brought[side].append(sp)
        elif p[1] == 'detailschange' and '-Mega' in p[3]: mega[p[2][:2]] = species(p[3])
        elif p[1] == 'turn': turn = int(p[2])
        elif p[1] == 'win': win = p[2]
        elif p[1] == 't:' and t0 is None: t0 = int(p[2])
    sides = {s: dict(name=name.get(s), six=six[s], lead=lead[s], brought=brought[s], mega=mega[s],
                     won=(win == name.get(s)) if win else None) for s in ('p1', 'p2')}
    return dict(id=rid, t=t0, turns=turn, sheets={k: [list(x[:4]) + [list(x[4])] for x in v] for k, v in MR.sheets(text).items()}, **sides)

if __name__ == '__main__':
    games = []
    for f in sorted(glob.glob(os.path.join(MR.REPLAYS, 'gen9championsvgc2026regmdbo3-*.log'))):
        try: text = open(f, errors='replace').read()
        except OSError: continue
        if not re.search(r'^\|rated\|', text, re.M): continue
        games.append(parse(text, os.path.basename(f)[:-4]))
    opp = collections.defaultdict(list)                               # bot accounts, as bot/md_rotate.py ladder_sixes
    for g in games:
        a, b = idf(g['p1']['name'] or ''), idf(g['p2']['name'] or '')
        if a and b: opp[a].append(b); opp[b].append(a)
    bots = {n for n in opp if 'bot' in n}
    while True:
        more = {n for n, o in opp.items() if n not in bots and len(o) >= 10 and sum(x in bots for x in o) >= 0.9 * len(o)}
        if not more: break
        bots |= more
    for g in games:
        for s in ('p1', 'p2'): g[s]['bot'] = idf(g[s]['name'] or '') in bots
    # sets for the species the M-C fit can't place: the most common human open-sheet set (species, item, ability, nature, moves)
    cnt = collections.defaultdict(collections.Counter)
    for g in games:
        for s in ('p1', 'p2'):
            if g[s]['bot']: continue
            for x in g['sheets'].get(s, []):
                sp = (MR.L.DEX['species'].get(idf(x[0])) or {}).get('name')
                if sp and Fx.canon(sp) is None: cnt[sp][(x[0], x[1], x[2], x[3], tuple(x[4]))] += 1
    sets = {}
    for sp, c in sorted(cnt.items(), key=lambda kv: -sum(kv[1].values())):
        for key, n in c.most_common():
            s = MR.to_set(key)
            if s: sets[sp] = dict(s, n=n, of=sum(c.values())); break
    human = sum(1 for g in games for s in ('p1', 'p2') if not g[s]['bot'])
    json.dump(dict(games=games, bots=sorted(bots)), open(os.path.join(HERE, 'md_previews.json'), 'w'))
    json.dump(sets, open(os.path.join(HERE, 'md_sets.json'), 'w'), indent=1)
    print(f'{len(games)} rated M-D Bo3 games, {len(bots)} bot accounts, {human} human sides; sets for {len(sets)} species the M-C fit lacks:')
    for sp, s in sets.items(): print(f"  {sp:18s} {s['n']:5d} of {s['of']:5d} sheets  {s['item']} / {s['ability']} / {s['nature']} / {', '.join(s['moves'])}")
