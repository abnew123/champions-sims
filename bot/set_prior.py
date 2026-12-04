"""What sets people bring, for playing without open team sheets (2026-10-12, the user: a capable Bo1 bot that guesses items, natures and
moves the way it already guesses spreads). Every open team sheet in the cached Bo3 games (pssim/replays_protect, |showteam| lines) is
counted per species: whole sets (item, ability, nature, the four moves) and each part on its own. Packed names are kept as the sheets
write them (FocusSash, WeatherBall), so a guessed sheet can be written back in the same form.
  .venv/bin/python3 bot/set_prior.py      -> bot/out/set_prior.json
  .venv/bin/python3 bot/set_prior.py --md -> bot/out/set_prior_md.json (the species new in M-D; bot/bo1.py rebuilds it once a day)"""
import os, re, json, glob, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
toid = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
def sheets(text):
    """(side, [(species, item, ability, nature, moves)]) for each |showteam| line of a log"""
    for l in text.split('\n'):
        if not l.startswith('|showteam|'): continue
        p = l.split('|', 3)
        if len(p) < 4: continue
        team = []
        for blob in p[3].split(']'):
            f = blob.split('|')
            if len(f) < 6: continue
            team.append((f[1] or f[0], f[2], f[3], f[5] or 'Serious', tuple(sorted(m for m in f[4].split(',') if m))))
        yield p[2], team
def count(full, part, names, team):
    for sp, item, ab, nat, moves in team:
        k = toid(sp); names[k] = sp
        full[k][(item, ab, nat, moves)] += 1
        part[k]['item'][item] += 1; part[k]['ability'][ab] += 1; part[k]['nature'][nat] += 1
        for m in moves: part[k]['move'][m] += 1
def summary(full, part, names):
    out = {}
    for k, c in full.items():
        n = sum(c.values())
        out[k] = {'species': names[k], 'n': n, 'sets': [[v, list(s[:3]), list(s[3])] for s, v in c.most_common(60)],
                  'item': part[k]['item'].most_common(), 'ability': part[k]['ability'].most_common(), 'nature': part[k]['nature'].most_common(),
                  'move': part[k]['move'].most_common()}
    return out
def build_md(fmt='gen9championsvgc2026regmd'):
    """the species set_prior.json never saw (new in M-D: Heatran, Regidrago, Latios, Dondozo, ...; 2026-12-03: a Bo1 opponent bringing one
    left the bot with no position, so it played Showdown's default all game, in 79 of 245 Bo1 M-D games): the opponents' open sheets in
    the bot's own M-D games (Bo3, and Bo1 when both sides accepted), one per opponent and match, and (2026-12-03, Eval bar: M-C sheets
    never had Battle Bond Greninja) the open sheets in the cached M-D replays (teamsearch/predictor/replays, each distinct sheet once;
    1,294 sheets that day); a species no sheet has shown comes from Team search's M-D pool (bot/out/md_pool.json).
    -> bot/out/set_prior_md.json; prints nothing (the brain builds it)"""
    out_dir = os.path.join(ROOT, 'bot', 'out')
    full = collections.defaultdict(collections.Counter); part = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    names = {}; seen = set()
    for l in open(os.path.join(out_dir, 'games.jsonl')):
        try: r = json.loads(l)
        except ValueError: continue
        if not str(r.get('format', '')).startswith(fmt) or not r.get('ots'): continue
        opp = 'p2' if r.get('side') == 'p1' else 'p1'
        try: text = open(os.path.join(out_dir, r['room'] + '.log'), errors='replace').read()
        except OSError: continue
        for side, team in sheets(text):
            key = (r.get('match') or r['room'], tuple(sorted(team)))
            if side != opp or not team or key in seen: continue
            seen.add(key); count(full, part, names, team)
    mine = {k[1] for k in seen}
    for f in glob.glob(os.path.join(ROOT, 'teamsearch', 'predictor', 'replays', '*' + fmt + '*.log')):
        text = open(f, errors='replace').read()
        if '|showteam|' not in text: continue
        for side, team in sheets(text):
            k = tuple(sorted(team))
            if team and k not in mine: mine.add(k); count(full, part, names, team)
    pf = collections.defaultdict(collections.Counter); pp = collections.defaultdict(lambda: collections.defaultdict(collections.Counter)); pn = {}
    try: pool = json.load(open(os.path.join(out_dir, 'md_pool.json')))
    except (OSError, ValueError): pool = []
    pk = lambda s: re.sub(r'[^A-Za-z0-9]', '', s or '')
    for t in pool:
        count(pf, pp, pn, [(s['species'], pk(s['item']), pk(s['ability']), s.get('nature') or 'Serious', tuple(sorted(pk(m) for m in s['moves'])))
                           for s in t.get('sets', []) if toid(s['species']) not in full])
    out = {**summary(pf, pp, pn), **summary(full, part, names)}
    json.dump(out, open(os.path.join(out_dir, 'set_prior_md.json.tmp'), 'w')); os.replace(os.path.join(out_dir, 'set_prior_md.json.tmp'), os.path.join(out_dir, 'set_prior_md.json'))
    return out
def build():
    full = collections.defaultdict(collections.Counter); part = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    names = {}; n_sheets = 0; seen = set()
    for f in glob.glob(os.path.join(ROOT, 'pssim', 'replays_protect', '*.log')):
        text = open(f, errors='replace').read()
        for side, team in sheets(text):
            key = tuple(sorted(team))
            # a player's sheet repeats across the games of a match: count each distinct (player side, sheet) once per match file
            if (os.path.basename(f), side) in seen: continue
            seen.add((os.path.basename(f), side)); n_sheets += 1
            count(full, part, names, team)
    out = summary(full, part, names)
    os.makedirs(os.path.join(ROOT, 'bot', 'out'), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, 'bot', 'out', 'set_prior.json'), 'w'))
    top = sorted(out.values(), key=lambda x: -x['n'])[:5]
    print(f"{n_sheets} sheets, {len(out)} species -> bot/out/set_prior.json; most seen:", ', '.join(f"{x['species']} {x['n']}" for x in top))
    for x in top[:3]:
        s = x['sets'][0]; print(f"  {x['species']}: commonest whole set {s[0]}/{x['n']} ({100 * s[0] / x['n']:.0f}%): {s[1]} {s[2]}")
if __name__ == '__main__':
    import sys
    if '--md' in sys.argv:
        out = build_md(); print(f"{len(out)} species -> bot/out/set_prior_md.json:", ', '.join(f"{x['species']} {x['n']}" for x in sorted(out.values(), key=lambda x: -x['n'])))
    else: build()
