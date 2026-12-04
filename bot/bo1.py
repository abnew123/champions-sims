"""Playing without open team sheets (Bo1; 2026-10-12, the user: guess items, natures and moves the way spreads are guessed, and update
them as the game shows more). The opponent's six species are known from team preview (|poke| lines). Each one starts as its commonest
whole set on real open sheets (bot/set_prior.py: item, ability, nature, moves), then narrows to the commonest set consistent with what the
game has revealed: moves it used, its item (shown, consumed, knocked off, Mega Evolution, item-triggered damage or healing), its ability
(announced or named as a [from] source). With no consistent whole set the guess is built part by part: the revealed parts plus the
commonest of the rest. The guess is written into the log as an ordinary |showteam| line, so everything downstream (spread inference,
sheet picks, the position builder) works as with open sheets; spreads are then inferred as usual.
  reveals(lines, side) -> {species id: {'moves', 'item', 'ability'}}
  guess(species, rev) -> (species, item, ability, nature, moves)          (packed names, as sheets write them)
  inject(lines, side, my_sets=None) -> lines with |showteam| for side (guessed) and, given our sets, for us (known), if absent"""
import os, re, json, sys, time, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
toid = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
pack = lambda s: re.sub(r'[^A-Za-z0-9]', '', s or '')
_P = None
def prior():
    global _P
    if _P is None: _P = json.load(open(os.path.join(ROOT, 'bot', 'out', 'set_prior.json')))
    return _P
_MD = None
def md_prior():
    """the species prior() never saw (new in M-D: Heatran, Regidrago, Latios, ...; 2026-12-03: with no set for one the bot had no position
    and played Showdown's default all game, in 79 of 245 Bo1 M-D games): bot/set_prior.py build_md, the opponents' sheets in the bot's own
    M-D games, then Team search's M-D pool; rebuilt when a day old (read once per brain)"""
    global _MD
    if _MD is None:
        f = os.path.join(ROOT, 'bot', 'out', 'set_prior_md.json')
        try:
            if not os.path.exists(f) or time.time() - os.path.getmtime(f) > 86400:
                sys.path.insert(0, os.path.join(ROOT, 'bot')); import set_prior; set_prior.build_md()
            _MD = json.load(open(f))
        except Exception as e: sys.stderr.write(f'M-D set prior failed: {e!r}\n'); _MD = {}
    return _MD
_ENG = None
def random_prior(species):
    """the last resort, a species neither prior has (2026-12-03: Grafaiai, Registeel, Regirock, Grumpig, Porygon-Z, one or two Bo1 games
    each): Showdown's gen9 random doubles sets, the moves Champions has (not isNonstandard in the engine's data), the first ability the
    species has, Sitrus Berry, a neutral nature (spreads are inferred as usual)"""
    global _ENG
    try:
        if _ENG is None:
            _ENG = (json.load(open(os.path.join(ROOT, 'native', 'engine_data_full.json'))),
                    json.load(open(os.path.join(ROOT, 'pssim', 'node_modules', 'pokemon-showdown', 'data', 'random-battles', 'gen9', 'doubles-sets.json'))))
        D, R = _ENG; k = toid(base(species)); sp = D['species'].get(k); rs = (R.get(k) or {}).get('sets') or []
        if not sp or not rs: return None
        ok = lambda m: (D['moves'].get(toid(m)) or {}).get('exists') and not D['moves'][toid(m)].get('isNonstandard')
        moves = list(dict.fromkeys(pack(m) for s in rs for m in s['movepool'] if ok(m)))
        abil = list(sp['abilities'].values()); ab = next((a for s in rs for a in s.get('abilities', []) if a in abil), abil[0] if abil else '')
        if not moves: return None
        return {'species': sp['name'], 'n': 0, 'sets': [[1, ['SitrusBerry', pack(ab), 'Serious'], moves[:4]]], 'item': [['SitrusBerry', 1]],
                'ability': [[pack(ab), 1]], 'nature': [['Serious', 1]], 'move': [[m, 1] for m in moves]}
    except Exception as e: sys.stderr.write(f'random set for {species} failed: {e!r}\n'); return None
def base(sp): return re.sub(r'-Mega(-[XYZ])?$', '', sp)
# formes a game shows under the base name (team preview and switches show a Greninja-Bond as Greninja; its sheets say Greninja-Bond)
HIDDEN_FORMES = ('bond',)
def entry(P, species):
    """a prior's entry for the species as the game shows it, with its hidden formes' sheets merged in (Greninja-Bond under Greninja)"""
    k = toid(species); es = ([P[k]] if k in P else []) + [P[k + f] for f in HIDDEN_FORMES if k + f in P]
    if len(es) <= 1: return es[0] if es else None
    merge = lambda key: sorted(sum((collections.Counter({x: c for x, c in e[key]}) for e in es), collections.Counter()).items(), key=lambda x: -x[1])
    return {'species': P[k]['species'] if k in P else species, 'n': sum(e['n'] for e in es), 'sets': sorted((s for e in es for s in e['sets']), key=lambda s: -s[0]),
            'item': merge('item'), 'ability': merge('ability'), 'nature': merge('nature'), 'move': merge('move')}
MD_MIN = 5
def lookup(species):
    """the species' prior: the M-D sheets when they have at least MD_MIN of it (2026-12-03: on the opponents' sheets in the bot's own M-D
    games, the commonest M-D set was right 28.5% of the time against 23.6% for M-C's, item 61% against 54%; M-C sheets never had Battle
    Bond Greninja), else M-C's, else whatever M-D has, else random_prior"""
    d = entry(md_prior(), species) or entry(md_prior(), base(species))
    if d and d['n'] >= MD_MIN: return d
    return entry(prior(), species) or d or random_prior(species)
def reveals(lines, side):
    """per opposing species (base species id): moves it used, its original item, its ability; 'mega' if it Mega Evolved"""
    nick = {}; out = {}
    def mon(ref):
        if not ref or not ref.startswith(side) or ': ' not in ref: return None
        sp = nick.get(ref.split(': ', 1)[1])
        if sp is None: return None
        return out.setdefault(toid(sp), {'moves': set(), 'item': None, 'ability': None, 'mega': False})
    for l in lines:
        p = l.split('|')
        if len(p) < 3: continue
        k = p[1]; tags = {x.split(']', 1)[0][1:]: x.split(']', 1)[1].strip() for x in p[3:] if x.startswith('[') and ']' in x}
        if k in ('switch', 'drag', 'replace') and len(p) > 3 and p[2].startswith(side):
            nick[p[2].split(': ', 1)[1]] = base(p[3].split(',')[0])
        elif k == 'move' and len(p) > 3:
            m = mon(p[2])
            if m is not None and ('from' not in tags or tags['from'].endswith('lockedmove')): m['moves'].add(toid(p[3]))
        elif k == '-mega' and len(p) > 4:
            m = mon(p[2])
            if m is not None: m['item'] = toid(p[4]); m['mega'] = True
        elif k == '-enditem' and len(p) > 3:
            m = mon(p[2])
            if m is not None and m['item'] is None: m['item'] = toid(p[3])
        elif k == '-item' and len(p) > 3:
            m = mon(p[2])                                             # Frisk shows the real item; Trick / Switcheroo hands over a new one
            if m is not None and m['item'] is None and not tags.get('from', '').lower().startswith('move:'): m['item'] = toid(p[3])
        elif k == '-ability' and len(p) > 3:
            m = mon(p[2])
            if m is not None and not m['mega'] and m['ability'] is None and 'from' not in tags: m['ability'] = toid(p[3])
        f = tags.get('from', '')
        if f.startswith('item:') or f.startswith('ability:'):
            m = mon(tags.get('of') or p[2]) if (tags.get('of') or '').startswith(side) or ('of' not in tags) else None
            if m is not None:
                what = toid(f.split(':', 1)[1])
                if f.startswith('item:') and m['item'] is None: m['item'] = what
                if f.startswith('ability:') and m['ability'] is None and not m['mega']: m['ability'] = what
    return out
def use_setguess():
    """limits.json bo1_setguess (2026-10-12 evening, the Eval bar's evalbar/setguess.py: the set given the whole previewed team, by team
    cores; whole set right 40% vs 25% for the species' commonest, held out by team)"""
    try: return bool(json.load(open(os.path.join(ROOT, 'bot', 'limits.json'))).get('bo1_setguess'))
    except Exception: return False
def reg_of(lines):
    """'md' when the log's |tier| line names Reg M-D (Eval bar's setguess has an M-D model since 65c5873), else None (M-C's)"""
    t = next((l for l in lines if l.startswith('|tier|')), '')
    return 'md' if 'Reg M-D' in t else None
def guess(species, rev=None, teammates=None, reg=None):
    """the commonest whole set consistent with the reveals, else part by part, from lookup() (M-D sheets first); None only if no prior
    has the species. With
    bo1_setguess on and the other five known, the Eval bar's setguess.best_set (the team's other Pokemon count) comes first, its M-D model
    for an M-D game (reg='md', from inject's |tier| line; 2026-12-03, held out on the opponents' sheets in the bot's own M-D games: whole
    set right 32.7%, against 28.7% for the commonest M-D set and 19.8% for the M-C model)"""
    P = lookup(species)
    rev = rev or {'moves': set(), 'item': None, 'ability': None}
    if teammates is not None and use_setguess():
        try:
            sys.path.insert(0, os.path.join(ROOT, 'evalbar')); import setguess as SG
            r = {'moves': sorted(rev['moves']), **({'item': rev['item']} if rev['item'] else {}), **({'ability': rev['ability']} if rev['ability'] else {})}
            b = SG.best_set(base(species), [base(t) for t in teammates], r, reg=reg)
            if b: return ((P or {}).get('species') or base(species), b['item'], b['ability'], b['nature'], list(b['moves']))
        except Exception as e: sys.stderr.write(f'setguess failed, the species prior used: {e}\n')
    if not P: return None
    ok = lambda s: (rev['item'] is None or toid(s[1][0]) == rev['item']) and (rev['ability'] is None or toid(s[1][1]) == rev['ability']) \
        and rev['moves'] <= {toid(m) for m in s[2]}
    for n, (item, ab, nat), moves in P['sets']:
        if ok((n, (item, ab, nat), moves)): return (P['species'], item, ab, nat, list(moves))
    pick = lambda key, want: next((x for x, _ in P[key] if want is None or toid(x) == want), want or (P[key][0][0] if P[key] else ''))
    item = pick('item', rev['item']); ab = pick('ability', rev['ability']); nat = P['nature'][0][0] if P['nature'] else 'Serious'
    moves = [m for m, _ in P['move'] if toid(m) in rev['moves']]
    moves += [m for m, _ in P['move'] if m not in moves][:max(0, 4 - len(moves))]
    return (P['species'], item, ab, nat, moves[:4] if len(rev['moves']) <= 4 else moves)
def packed(sets):
    return ']'.join(f"{sp}||{item}|{ab}|{','.join(moves)}|{nat}||||||50|" for sp, item, ab, nat, moves in sets)
def inject(lines, side, my_sets=None, my_side=None):
    """the log with a guessed |showteam| for `side` (and our own, known, for my_side) when the log has none; lines as a list"""
    have = {l.split('|')[2] for l in lines if l.startswith('|showteam|') and len(l.split('|')) > 2}
    add = []
    if side not in have:
        six = [l.split('|')[3].split(',')[0] for l in lines if l.startswith(f'|poke|{side}|')]
        rv = reveals(lines, side)
        reg = reg_of(lines)
        sets = [g for g in (guess(sp, rv.get(toid(base(sp))), [x for x in six if x != sp], reg) for sp in six) if g]
        if sets: add.append(f'|showteam|{side}|{packed(sets)}')
    if my_sets and my_side and my_side not in have:
        add.append(f"|showteam|{my_side}|{packed([(s['species'], pack(s['item']), pack(s['ability']), s['nature'], [pack(m) for m in s['moves']]) for s in my_sets])}")
    if not add: return lines
    k = max((i for i, l in enumerate(lines) if l.startswith('|poke|') or l.startswith('|teampreview')), default=-1)
    return lines[:k + 1] + add + lines[k + 1:]
