"""Set guesses from the rest of the team (the user, 2026-10-12, after a Bo1 bot game where a Quiver Dance Volcarona was taken for the
support set: "Volcarona in that specific team style is basically always a Quiver Dance sweeper"). Learned from every distinct six on the
cached Bo3 open team sheets. For a species and the other five seen at team preview, each whole set (item, ability, nature, four moves) gets a
weight from:
  shared cores     every team with this species, counted B^(shared - 5) by how many of these five teammates it also has: the exact six
                   counts in full (popular teams are copied whole), a team sharing a core of four 1/B, three 1/B^2... (the user: teams are
                   built around cores, and a species' role follows the core)
  the teammates    naive Bayes on which species the other five are, one at a time, over the species' sets seen at least MIN_CLASS times:
                   worth KAPPA teams, so it decides only where no team shares much
  then whatever has been revealed (moves, item, ability) keeps only the sets that have it; if none does, the species' other sets that do,
  by how often they are run; if none at all, the likeliest set with the revealed parts put in.
On held-out teams (a fifth, by team) the whole set (item, ability, nature, moves) is right 24.6% of the time for the species' most common
set, 33.2% with the exact six and naive Bayes, 40% with shared cores (moves right, of 4: 3.07 -> 3.33); build prints the current figures. Names are packed as the sheets write them (FocusSash, QuiverDance), as bot/set_prior.py keeps them.
M-D (2026-12-03; Battle sim: in Bo1 the bot gave every Greninja Protean, the M-C sheets' set, while 56 of 62 Greninja on M-D Bo3 sheets
run Battle Bond): a second model from the M-D open sheets, reg='md' (out/setguess_md.json). Its sheets come from the M-D replays the matchup
predictor collects (teamsearch/predictor/replays, Bo1 or Bo3, any with |showteam|), plus the opponents' sheets in the bot's own M-D games. Hidden
formes are counted as the game shows them (Greninja-Bond as Greninja, its ability Battle Bond). reg=None stays M-C, so callers choose.
The M-D model is refitted, with the settings its last build chose, when it is a day old and the model is first loaded.
`test` on 2026-12-03 (trained on 1,294 M-D replay sheets; 474 Pokemon on 79 opponent sheets from the bot's M-D games that no replay
sheet has; nothing revealed): whole set (item, ability, four moves) right 19.8% with the M-C model (no answer for 126), 28.7% with the M-D
species' commonest set, 32.7% with the M-D model; item 43.5 / 61.0 / 66.2%, ability 66.7 / 91.8 / 92.2%, moves of 4 2.33 / 3.19 / 3.21.
  python3 evalbar/setguess.py build [md]                    -> out/setguess.json (or _md), and the held-out report
  python3 evalbar/setguess.py test                          M-D: trained without the bot's games, tested on its opponents' sheets
  python3 evalbar/setguess.py guess <species> <mate> ... [move=QuiverDance] [item=..] [ability=..] [reg=md]"""
import os, re, sys, json, math, zlib, glob, time, collections
import common as C
OUT = os.path.join(C.HERE, 'out', 'setguess.json')
OUTS = {'mc': OUT, 'md': os.path.join(C.HERE, 'out', 'setguess_md.json')}
SHOWN = {'greninjabond': 'Greninja'}                                        # a forme the game shows as its base (replay.SHOWN)
MIN_CLASS, MIN_VOCAB = 3, 20
TUNED = {'_tau': 0.5, '_beta': 0.5, '_B': 20.0, '_kappa': 0.01}           # what build chose on 2026-10-12 (held out by team)
toid = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
def base(sp):
    """the species as team preview shows it: a Mega form's base; a hidden forme's base (Greninja-Bond)"""
    sp = re.sub(r'-Mega(-[A-Z])?$', '', sp or ''); return SHOWN.get(toid(sp), sp)
def sixes(f, skip=None):
    """the open sheets in one log, as sixes of (species, item, ability, nature, moves); skip: a side to leave out"""
    out = []
    for l in open(f, errors='replace'):
        if l.startswith('|turn|'): break
        if not l.startswith('|showteam|') or l.split('|')[2] == skip: continue
        team = []
        for blob in l.rstrip('\n').split('|', 3)[3].split(']'):
            x = blob.split('|')
            if len(x) < 6: continue
            sp = x[1] or x[0]; sp = SHOWN.get(toid(sp), sp)
            team.append((sp, x[2], x[3], x[5] or 'Serious', tuple(sorted(m for m in x[4].split(',') if m))))
        if len(team) == 6: out.append(tuple(sorted(team)))
    return out
def bot_md(test=False):
    """the opponents' sheets in the bot's own M-D games: [(match, six)], one per match and sheet"""
    out, seen, d = [], set(), os.path.join(C.MAIN, 'bot', 'out')
    for l in open(os.path.join(d, 'games.jsonl')):
        try: r = json.loads(l)
        except ValueError: continue
        if not str(r.get('format', '')).startswith('gen9championsvgc2026regmd') or not os.path.exists(os.path.join(d, r['room'] + '.log')): continue
        for t in sixes(os.path.join(d, r['room'] + '.log'), skip=r.get('side')):
            k = (r.get('match') or r['room'], t)
            if k not in seen: seen.add(k); out.append(k)
    return out
def teams(reg='mc', bot=True):
    """every distinct six on the open team sheets: tuples of (species, item, ability, nature, moves). M-C: the cached Bo3 replays; M-D:
    the matchup predictor's M-D replays and (bot) the opponents' sheets in the bot's own M-D games"""
    if reg == 'md':
        out = {t for f in glob.glob(os.path.join(C.MAIN, 'teamsearch', 'predictor', 'replays', '*regmd*.log')) for t in sixes(f)}
        if bot: out |= {t for _, t in bot_md()}
        return sorted(out)
    return sorted({t for f in glob.glob(os.path.join(C.LOGS, '*regmcbo3*.log')) for t in sixes(f)})
def fit(ts):
    """the model from a list of sixes: {species id: {sets, six, vocab}}"""
    rows = collections.defaultdict(list)
    for t in ts:
        for m in t: rows[toid(m[0])].append((m[1:], frozenset(toid(x[0]) for x in t if x is not m), m[0]))
    model = {}
    for sp, rs in rows.items():
        cnt = collections.Counter(s for s, _, _ in rs); mates = collections.defaultdict(collections.Counter)
        for s, ms, _ in rs: mates[s].update(ms)
        vocab = collections.Counter(x for _, ms, _ in rs for x in ms)
        six = collections.defaultdict(collections.Counter)
        for s, ms, _ in rs: six[ms][s] += 1
        order = cnt.most_common(); idx = {s: i for i, (s, _) in enumerate(order)}
        sets = [[list(s[:3]), list(s[3]), n, dict(mates[s]) if n >= MIN_CLASS else {}] for s, n in order]
        model[sp] = {'name': rs[0][2], 'n': len(rs), 'vocab': sorted(v for v, k in vocab.items() if k >= MIN_VOCAB), 'sets': sets,
                     'teams': {','.join(sorted(k)): [[idx[s], n] for s, n in v.items()] for k, v in six.items()}}     # each five teammates: its sets
    return model
_MS, _PRE = {}, {}
def model(reg=None):
    reg = reg or 'mc'; out = OUTS[reg]
    if reg not in _MS:
        old = json.load(open(out)) if os.path.exists(out) else None
        if old is None or (reg == 'md' and time.time() - os.path.getmtime(out) > 86400):   # no tuning here (a few seconds): the settings build chose
            M = fit(teams(reg)); M.update({k: (old or TUNED).get(k, v) for k, v in TUNED.items()})
            os.makedirs(os.path.dirname(out), exist_ok=True); tmp = out + f'.{os.getpid()}'
            json.dump(M, open(tmp, 'w'), separators=(',', ':')); os.replace(tmp, out); old = M
        _MS[reg] = old
    return _MS[reg]
def _key(s): return (tuple(s[0]), tuple(s[1]))
def dist(species, teammates, revealed=None, M=None, tau=None, beta=None, B=None, kappa=None, reg=None):
    """[(weight, {'item', 'ability', 'nature', 'moves'})], likeliest first, weights summing to 1; [] for a species never on a sheet.
    teammates: the other species at team preview (Mega forms are taken back to their base); revealed: {'moves': [...], 'item', 'ability'}
    in any spelling (Quiver Dance, QuiverDance)"""
    M = M or model(reg); k = toid(base(species))
    D = M.get(k) or (next((v for x, v in M.items() if x.startswith(k) and isinstance(v, dict)), None) if base(species) != species else None)   # Floette-Mega -> Floette-Eternal
    if not D: return []
    tau = tau if tau is not None else M.get('_tau', TUNED['_tau']); beta = beta if beta is not None else M.get('_beta', TUNED['_beta'])
    B = B if B is not None else M.get('_B', TUNED['_B']); kappa = kappa if kappa is not None else M.get('_kappa', TUNED['_kappa'])
    mates = {toid(base(x)) for x in teammates} - {toid(base(species))}
    sets = D['sets']; tot = sum(s[2] for s in sets)
    # the teammates: naive Bayes over the sets run at least MIN_CLASS times, tempered (tau) so its weights mean what they say
    pre = _PRE.get(id(D))
    if pre is None:                                                             # per set: its score with no teammate, and what each one adds
        pre = []
        for i, (h, mv, n, mt) in enumerate(sets):
            if n < MIN_CLASS: continue
            ps = {v: (mt.get(v, 0) + 0.5) / (n + 1) for v in D['vocab']}
            pre.append((i, math.log(n), sum(math.log(1 - p) for p in ps.values()), {v: math.log(p) - math.log(1 - p) for v, p in ps.items()}))
        _PRE[id(D)] = pre
        _PRE[(id(D), 'teams')] = [(frozenset(k.split(',')) if k else frozenset(), v) for k, v in D['teams'].items()]
    sc = {i: tau * (lp + beta * (c + sum(dl.get(v, 0) for v in mates))) for i, lp, c, dl in pre}   # beta: how far the teammates move it from how often each set is run
    w = {}
    if sc:
        top = max(sc.values()); z = sum(math.exp(v - top) for v in sc.values()); w = {i: math.exp(v - top) / z for i, v in sc.items()}
    # shared cores: every team with this species, by how many of these teammates it shares (B ** 0 = 1 for the exact six); naive Bayes
    # counts as kappa teams
    if B:
        c = collections.Counter()
        for ks, v in _PRE[(id(D), 'teams')]:
            x = B ** (len(ks & mates) - 5)
            for i, n in v: c[i] += n * x
        tot = sum(c.values()); w = {i: (c.get(i, 0) + kappa * w.get(i, 0)) / (tot + kappa) for i in set(c) | set(w)}
    if not w: w = {i: s[2] / tot for i, s in enumerate(sets)}
    rv = revealed or {}; rm = {toid(m) for m in rv.get('moves') or [] if m}; ri, ra = toid(rv.get('item')), toid(rv.get('ability'))
    ok = lambda s: rm <= {toid(m) for m in s[1]} and (not ri or toid(s[0][0]) == ri) and (not ra or toid(s[0][1]) == ra)
    if rm or ri or ra:
        w = {i: x for i, x in w.items() if ok(sets[i])}
        if not w: w = {i: s[2] for i, s in enumerate(sets) if ok(s)}                 # the species' other sets that fit, by how often they are run
        if not w:                                                                   # none fits: the likeliest set with the revealed parts put in
            j = max(range(len(sets)), key=lambda i: (len(rm & {toid(m) for m in sets[i][1]}), sets[i][2]))
            h, mv = sets[j][0], sets[j][1]; names = {toid(m): m for s in sets for m in s[1]}
            moves = [names.get(m, m) for m in sorted(rm)] + [m for m in mv if toid(m) not in rm]
            item = next((s[0][0] for s in sets if toid(s[0][0]) == ri), rv.get('item')) if ri else h[0]
            abil = next((s[0][1] for s in sets if toid(s[0][1]) == ra), rv.get('ability')) if ra else h[1]
            return [(1.0, {'item': item, 'ability': abil, 'nature': h[2], 'moves': moves[:4]})]
    z = sum(w.values())
    return sorted(((x / z, {'item': sets[i][0][0], 'ability': sets[i][0][1], 'nature': sets[i][0][2], 'moves': list(sets[i][1])}) for i, x in w.items() if x > 0),
                  key=lambda t: -t[0])
def best_set(species, teammates, revealed=None, reg=None):
    """the likeliest set: {'item', 'ability', 'nature', 'moves'} (packed names), or None for a species never on a sheet. reg: 'md' for the
    M-D sheets' model, else M-C's"""
    d = dist(species, teammates, revealed, reg=reg); return d[0][1] if d else None
def build(reg='mc', ts=None, save=True):
    """tune on a fifth held out by team, fit on all; save: write the model (else return it)"""
    ts = ts if ts is not None else teams(reg); test = lambda t: zlib.crc32(repr(t).encode()) % 5 == 0
    tr, te = [t for t in ts if not test(t)], [t for t in ts if test(t)]
    Mt = fit(tr)
    def score(tau, beta, B=0, kappa=0):
        ll = right = mvs = base_r = base_m = n = 0; perr = collections.defaultdict(lambda: [0, 0, 0, 0])
        key = lambda s: (s['item'], s['ability'], s['nature'], tuple(s['moves']))
        for t in te:
            for m in t:
                if toid(m[0]) not in Mt: continue
                d = dist(m[0], [x[0] for x in t if x is not m], None, Mt, tau, beta, B, kappa)
                if not d: continue
                truth = (m[1], m[2], m[3], m[4])
                p = next((x for x, s in d if key(s) == truth), 0); ll -= math.log(max(p, 1e-3)); n += 1
                b = d[0][1]; right += key(b) == truth; mvs += len(set(b['moves']) & set(m[4]))
                top = Mt[toid(m[0])]['sets'][0]; bt = (top[0][0], top[0][1], top[0][2], tuple(top[1]))
                base_r += bt == truth; base_m += len(set(top[1]) & set(m[4]))
                e = perr[m[0]]; e[0] += 1; e[1] += bt == truth; e[2] += key(b) == truth
        return ll / n, right / n, mvs / n, base_r / n, base_m / n, n, perr
    # naive Bayes's beta on its own, then the cores' B and kappa, for the likeliest set (the whole set right most often); then tau for the
    # weights (the held-out sets' log loss)
    beta = max((1.0, 0.7, 0.5, 0.35, 0.25), key=lambda b: score(1.0, b)[1]); nb_only = score(1.0, beta)
    B, kappa = max(((b, k) for b in (8.0, 12.0, 20.0) for k in (0.01, 0.05)), key=lambda bk: score(1.0, beta, *bk)[1])
    tau = min((1.0, 0.7, 0.5), key=lambda t: score(t, beta, B, kappa)[0])
    ll, right, mvs, base_r, base_m, n, perr = score(tau, beta, B, kappa)
    _PRE.clear(); M = fit(ts); M['_tau'], M['_beta'], M['_B'], M['_kappa'] = tau, beta, B, kappa   # (the cache is by object: the held-out model's go with it)
    if not save: return M
    os.makedirs(os.path.dirname(OUTS[reg]), exist_ok=True); json.dump(M, open(OUTS[reg], 'w'), separators=(',', ':')); _MS.pop(reg, None)
    print(f"{reg}: {len(ts)} distinct sixes ({len(te)} held out); B {B}, kappa {kappa}, beta {beta}, tau {tau}. Whole set right (item, ability, nature, moves): "
          f"the species' most common {base_r:.3f}, naive Bayes alone {nb_only[1]:.3f}, with shared cores {right:.3f}; moves right of 4: {base_m:.2f} -> {mvs:.2f}; "
          f"log loss {nb_only[0]:.2f} -> {ll:.2f} ({n} held-out Pokemon)")
    for sp, e in sorted(perr.items(), key=lambda kv: -kv[1][0])[:12]: print(f"  {sp:18s} {e[0]:4d}  {e[1] / e[0]:.2f} -> {e[2] / e[0]:.2f}")
def test():
    """the M-D model trained on the replays' sheets only, tested on the opponents' sheets in the bot's own M-D games that no replay sheet has
    (one per match), nothing revealed, against the M-C model and the M-D species' commonest set. Whole set: item, ability and the four
    moves (Battle sim's test, 2026-12-03); nature apart"""
    tr = teams('md', bot=False); seen = set(tr); te = [t for _, t in bot_md() if t not in seen]
    Md = build('md', tr, save=False); Mc = model('mc')
    def top(M, sp, mates):
        D = M.get(toid(base(sp)))
        if not D: return None
        h, mv = D['sets'][0][0], D['sets'][0][1]; return {'item': h[0], 'ability': h[1], 'nature': h[2], 'moves': mv}
    G = {'M-C setguess (now)': lambda sp, mates: (dist(sp, mates, None, Mc) or [(0, None)])[0][1],
         'M-D setguess': lambda sp, mates: (dist(sp, mates, None, Md) or [(0, None)])[0][1],
         'M-D commonest set': lambda sp, mates: top(Md, sp, mates)}
    R = {k: collections.Counter() for k in G}
    for t in te:
        for m in t:
            mates = [x[0] for x in t if x is not m]
            for k, g in G.items():
                c = R[k]; c['n'] += 1; b = g(m[0], mates)
                if not b: c['none'] += 1; continue
                it, ab, mv = toid(b['item']) == toid(m[1]), toid(b['ability']) == toid(m[2]), {toid(x) for x in b['moves']} == {toid(x) for x in m[4]}
                c['item'] += it; c['ability'] += ab; c['nature'] += b['nature'] == m[3]; c['moves'] += len({toid(x) for x in b['moves']} & {toid(x) for x in m[4]})
                c['set'] += it and ab and mv
    print(f"trained on {len(tr)} M-D replay sheets; tested on {len(te)} opponent sheets from the bot's M-D games ({sum(len(t) for t in te)} Pokemon), nothing revealed")
    for k, c in R.items():
        n = c['n']; print(f"  {k:20s} whole set {100 * c['set'] / n:5.1f}%  item {100 * c['item'] / n:5.1f}%  ability {100 * c['ability'] / n:5.1f}%  "
                          f"nature {100 * c['nature'] / n:5.1f}%  moves {c['moves'] / n:.2f}/4  no answer {c['none']}")
    g = [m for t in te for m in t if toid(m[0]) == 'greninja']
    print('  Greninja in the test:', len(g), dict(collections.Counter(m[2] for m in g)), '| M-C guess', (best_set('Greninja', []) or {}).get('ability'),
          '| M-D guess', ((dist('Greninja', [], None, Md) or [(0, {})])[0][1]).get('ability'))
if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'build': build(a[1] if len(a) > 1 else 'mc')
    elif a and a[0] == 'test': test()
    elif a and a[0] == 'guess':
        rv = {'moves': [x[5:] for x in a if x.startswith('move=')], 'item': next((x[5:] for x in a if x.startswith('item=')), ''),
              'ability': next((x[8:] for x in a if x.startswith('ability=')), '')}
        names = [x for x in a[1:] if '=' not in x]
        for w, s in dist(names[0], names[1:], rv, reg=next((x[4:] for x in a if x.startswith('reg=')), None))[:5]: print(f"{w:.2f}  {s['item']:14s} {s['ability']:14s} {s['nature']:8s} {', '.join(s['moves'])}")
    else: sys.exit(__doc__)
