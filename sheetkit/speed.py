"""The Speed table for a team's page: the six among the common opposing spreads. Writes speed.json (rows: [speed, yours, theirs, tie]).

Opposing tiers come from Smogon's Reg M-C moveset stats (regionals/smogon_mc_2026-09_moveset.txt): for each of the most-used
Pokemon (and every threat on the team's Matchups list), each of its listed top spreads gives one Speed, labelled by nature and
Speed points. Champions stats: floor((base + 20 + SP) x nature). A Mega is listed at its Mega forme's Speed.

sheet.json "speed" options (all optional):
  order   "fastest-first" (default) or "slowest-first" (default for a team scored with the slower-four Trick Room credit)
  top     how many of the most-used Pokemon to list (default 30)
  tiers   at most this many Speeds per Pokemon, its most common first (default 2; 0 = every listed spread)
  range   [low, high]: Speeds outside it are folded into one "everything else" row at each end
          (default: from 15 below the six's slowest to 15 above its fastest)
  para_groups  N: a run of more than N of their Speeds between two of yours becomes one row per place a paralysed foe (half Speed)
          lands among your six, its Speeds given as a range (default: off)
  scarf   share: also list a Choice Scarf version (Speed x 1.5) of each listed Pokemon that holds one on at least this share of
          its sets (e.g. 0.2; default: off). Smogon gives items and spreads apart, so its Speeds are its listed spreads' x 1.5
  merge_faster  true: a Pokemon whose every common spread (5%+ of its sets) outspeeds your fastest gets one row, "<its slowest>+" (default: off)
A sheet for a later regulation with its own pool (sheet.json "regulation", e.g. "M-D", and "pool"; Smogon has no stats for it yet) takes
its Pokemon, their natures and items from the pool's open team sheets instead (pool_moveset; player-weighted). The sheets carry no Speed points: each forme and nature takes
the most common Speed points of the M-C stats' spreads with that nature, else 32 for a +Speed or neutral nature and 0 for a -Speed one
(M-C's most common: 93% and 46% of those spreads run 32, every -Speed one 0); natures on under 5% of a forme's sets are left out;
speed.json lists the formes and natures whose points are assumed.
Range rows (para_groups, merge_faster) carry a line with the Speeds a paralysed foe drops to and where they fall among your six.
A speed.json with "hand": true was written by hand and is not overwritten (--force does)."""
import re, collections
from common import *
from page import dex, idf, stats

STATS = os.path.join(ROOT, 'regionals', 'smogon_mc_2026-09_moveset.txt')
SECTIONS = ('Abilities', 'Items', 'Spreads', 'Moves', 'Teammates', 'Checks and Counters')

def moveset(path=STATS):
    """{species as Smogon names it: {count, spreads: [(nature, [6 SP], %)], items: {item: %}}}, most used first"""
    out, cur, sec = {}, None, None; lines = open(path).read().splitlines()
    for i, ln in enumerate(lines):
        m = re.match(r'^\| (.+?) +\|$', ln)
        if not m: continue
        txt = m.group(1).strip()
        if lines[i - 1].startswith('+') and i + 1 < len(lines) and lines[i + 1].startswith('+') and txt not in SECTIONS \
                and not txt.startswith(('Raw count', 'Avg', 'Viability')):
            cur = txt; out[cur] = {'count': 0, 'spreads': [], 'items': {}}; sec = None; continue
        if cur is None: continue
        if txt in SECTIONS: sec = txt
        elif txt.startswith('Raw count'): out[cur]['count'] = int(txt.split(':')[1])
        elif sec == 'Spreads':
            mm = re.match(r'^(\w+):([\d/]+) ([\d.]+)%$', txt)
            if mm: out[cur]['spreads'].append((mm.group(1), [int(x) for x in mm.group(2).split('/')], float(mm.group(3))))
        elif sec == 'Items':
            mm = re.match(r'^(.+?) +([\d.]+)%$', txt)
            if mm: out[cur]['items'][mm.group(1)] = float(mm.group(2))
    return dict(sorted(out.items(), key=lambda kv: -kv[1]['count']))

def shown(name):
    """Smogon / engine forme name -> how the page writes it"""
    m = re.match(r'^(.*)-Mega(-[XYZ])?$', name)
    if m: return 'Mega ' + m.group(1) + (' ' + m.group(2)[1:] if m.group(2) else '')
    return {'Indeedee-F': 'Indeedee F', 'Indeedee': 'Indeedee M', 'Arcanine-Hisui': 'Arcanine-H', 'Floette-Eternal': 'Floette'}.get(name, name)

GRID_NAMES = {'Arcanine-H': 'Arcanine-Hisui', 'M-Floette': 'Floette-Mega', 'M-Garchomp Z': 'Garchomp-Mega-Z', 'M-Charizard Y': 'Charizard-Mega-Y',
              'M-Raichu Y': 'Raichu-Mega-Y'}
def smogon_name(threat):
    """a Matchups threat name ('M-Salamence') -> its name in the stats ('Salamence-Mega')"""
    return GRID_NAMES.get(threat) or (threat[2:] + '-Mega' if threat.startswith('M-') else threat)
def grid_name(form):
    """smogon_name's inverse: a forme ('Salamence-Mega', 'Garchomp-Mega-Z') -> its Matchups threat name ('M-Salamence', 'M-Garchomp Z')"""
    inv = {v: k for k, v in GRID_NAMES.items()}
    m = re.match(r'^(.*)-Mega(?:-([XYZ]))?$', form)
    return inv.get(form) or (f"M-{m.group(1)}{' ' + m.group(2) if m.group(2) else ''}" if m else form)

def tiers(species, spreads, keep=0):
    """[(Speed, label)] for one Pokemon: one entry per distinct Speed among its listed spreads (the `keep` most common, 0 = all)"""
    sp = dex()['species'].get(idf(species))
    if not sp: return []
    by = {}
    for nat, pts, pct in spreads:
        by.setdefault(stats(sp['stats'], nat, pts)[5], []).append((nat, pts[5], pct))
    if keep: by = dict(sorted(by.items(), key=lambda kv: -sum(x[2] for x in kv[1]))[:keep])
    out = []
    for v, xs in sorted(by.items()):
        if len(by) == 1: out.append((v, shown(species))); continue
        nats = list(dict.fromkeys(n for n, _, _ in sorted(xs, key=lambda x: -x[2]))); pts = sorted({p for _, p, _ in xs})
        pt = ('no Speed points' if pts == [0] else 'max Speed' if pts == [32] else f"{pts[0]} Speed point{'s' if pts[0] != 1 else ''}" if len(pts) == 1
              else f"{pts[0]}-{pts[-1]} Speed points")
        # the nature is enough when no other tier of this Pokemon shares it; otherwise say the Speed points too
        shared = any(n in {m for m, _, _ in ys} for w, ys in by.items() if w != v for n in nats)
        out.append((v, f"{shown(species)} ({', '.join(nats)}{', ' + pt if shared else ''})"))
    return out

def common_speeds(species, spreads, min_pct=5):
    """the Speeds of a Pokemon's listed spreads that together make at least min_pct% of its sets"""
    sp = dex()['species'].get(idf(species)); by = {}
    if not sp: return []
    for nat, pts, pct in spreads: v = stats(sp['stats'], nat, pts)[5]; by[v] = by.get(v, 0) + pct
    return sorted(v for v, p in by.items() if p >= min_pct)

def para_where(mine, h0, h1=None):
    """where a paralysed foe at h0 (..h1) falls among your Speeds"""
    ms = sorted(mine); name = lambda v: ', '.join(mine[v]); h1 = h0 if h1 is None else h1
    place = lambda h: (sum(m < h for m in ms), sum(m <= h for m in ms))
    if place(h0) != place(h1): return 'either side of ' + ' and '.join(name(m) for m in ms if h0 <= m <= h1)
    if h0 in mine: return f"ties {name(h0)}"
    lo = [m for m in ms if m < h0]; hi = [m for m in ms if m > h0]
    return (f"between {name(hi[0])} and {name(lo[-1])}" if lo and hi else f"slower than {name(hi[0])}" if hi else f"faster than {name(lo[-1])}")

def para_line(mine, v0, v1):
    h0, h1 = v0 // 2, v1 // 2
    return f'<span class="u">paralysed {h0 if h0 == h1 else f"{h0}–{h1}"}: {para_where(mine, h0, h1)}</span>'

def para_fold(rows, mine, theirs, n, usage, plain=shown):
    """rows (slowest first, [speed, yours, theirs, tie]): each run of more than n rows of theirs only, with one of yours on both sides,
    becomes one row per place floor(Speed / 2) lands among your Speeds (between two of them, or tied with one). A Pokemon whose listed
    Speeds all fall in one such row is named plainly; one spread over several rows keeps its nature labels."""
    ms = sorted(mine)
    def place(h): return (sum(m < h for m in ms), sum(m <= h for m in ms))
    out, run = [], []
    def flush(nxt):
        if len(run) > n and out and out[-1][1] and nxt is not None and nxt[1]:
            groups = {}
            for r in run: groups.setdefault(place(r[0] // 2), []).append(r[0])
            for vs in sorted(groups.values()):
                sps = {}
                for v in vs:
                    for sp, label in theirs[v]: sps.setdefault(sp, []).append(label)
                spread_out = lambda sp: any(s == sp and v not in vs for v, xs in theirs.items() for s, _ in xs)
                names = [plain(sp) if not spread_out(sp) else ', '.join(dict.fromkeys(sps[sp])) for sp in sorted(sps, key=usage)]
                out.append([f"{min(vs)}–{max(vs)}" if len(set(vs)) > 1 else min(vs), '', ', '.join(names) + para_line(mine, min(vs), max(vs)), ''])
        else: out.extend(run)
        run.clear()
    for r in rows:
        if isinstance(r[0], int) and not r[1]: run.append(r); continue
        flush(r); out.append(r)
    flush(None)
    return out

def pool_moveset(sheet):
    """moveset()'s shape from the sheet's pool (see the top), and the [forme, nature] pairs whose Speed points are assumed"""
    import pool as POOL
    MC = moveset(); N = dex()['natures']; out, assumed = {}, []
    for form, f in POOL.forms(POOL.load(sheet)).items():
        spreads = []
        for nat, w in f['natures'].most_common():
            if not nat or w < 0.05 * f['w']: continue                # a nature on under 5% of its sets is left out
            seen = collections.Counter()
            for n, pts, pct in MC.get(form, {}).get('spreads', []):
                if n == nat: seen[pts[5]] += pct
            if seen: sp = seen.most_common(1)[0][0]
            else: sp = 0 if N[idf(nat)]['minus'] == 'spe' else 32; assumed.append([form, nat])
            spreads.append((nat, [0, 0, 0, 0, 0, sp], 100 * w / f['w']))
        out[form] = {'count': f['w'], 'spreads': spreads, 'items': {i: 100 * w / f['w'] for i, w in f['items'].items() if i}}
    return out, assumed

def build(sheet, out=None, force=False):
    out = out or sheet.p('speed.json')
    if os.path.exists(out) and rj(out).get('hand') and not force: sys.exit(f"{os.path.relpath(out, ROOT)} is hand-written (\"hand\": true); --force overwrites it")
    c = sheet.cfg.get('speed', {}); D = dex()
    import pool as POOL
    MS, assumed = pool_moveset(sheet) if POOL.for_stats(sheet) else (moveset(), None)
    slow_first = c.get('order', 'slowest-first' if sheet.cfg.get('t1', {}).get('tr_credit') == 'slower-four' else 'fastest-first') == 'slowest-first'
    # mine
    mine = {}
    for n, s in sheet.team.items():
        sp = D['species'][idf(s['species'])]; name = sheet.my_names.get(n, n)
        mega = (D['items'].get(idf(s['item']), {}).get('megaStone') or {}).get(sp['name'])
        if mega: sp = D['species'][idf(mega)]; name = 'Mega ' + name
        mine.setdefault(stats(sp['stats'], s['nature'], s['evs'])[5], []).append(name)
    # theirs: the most-used Pokemon plus the team's Matchups threats, most used first within a row
    want = list(MS)[:c.get('top', 30)] + [smogon_name(t) for t in sheet.cfg.get('threats', []) if smogon_name(t) in MS]
    # a key is the species, or "<species>|scarf" for its Choice Scarf version
    base = lambda k: k.split('|')[0]; usage = lambda k: -MS[base(k)]['count']
    plain = lambda k: shown(base(k)) + (' (Choice Scarf)' if k.endswith('|scarf') else '')
    def scarfed(label): return label[:-1] + ', Choice Scarf)' if label.endswith(')') else label + ' (Choice Scarf)'
    keys = {}                                                    # key -> [(Speed, label)], the shown tiers
    allv = {}                                                    # key -> its common Speeds, 5%+ of its sets (merge_faster looks at all of them)
    for species in sorted(dict.fromkeys(want), key=lambda s: -MS[s]['count']):
        keys[species] = tiers(species, MS[species]['spreads'], c.get('tiers', 2)); allv[species] = common_speeds(species, MS[species]['spreads'])
        if c.get('scarf') and MS[species]['items'].get('Choice Scarf', 0) >= 100 * c['scarf']:
            k = species + '|scarf'; keys[k] = [(v * 3 // 2, scarfed(l)) for v, l in keys[species]]; allv[k] = [v * 3 // 2 for v in allv[species]]
    merged = {k: (min(allv[k]), max(allv[k])) for k in keys if c.get('merge_faster') and allv[k] and min(allv[k]) > max(mine)}
    theirs = {}
    for k, ts in keys.items():
        if k in merged: continue
        for v, label in ts: theirs.setdefault(v, []).append((k, label))
    lo, hi = c.get('range', [min(mine) - 15, max(mine) + 15])
    rows = [[v, ', '.join(mine.get(v, [])), ', '.join(l for _, l in theirs.get(v, [])), 'Tie' if v in mine and v in theirs else '']
            for v in sorted(set(mine) | set(theirs)) if lo <= v <= hi]
    if c.get('para_groups'): rows = para_fold(rows, mine, theirs, c['para_groups'], usage, plain)
    first = lambda r: r[0] if isinstance(r[0], int) else int(re.match(r'\d+', r[0]).group(0))
    for k, (v0, v1) in sorted(merged.items(), key=lambda kv: (kv[1][0], usage(kv[0]))):       # one row each, after the rows at or below its slowest
        if v0 > hi: continue
        at = next((i for i, r in enumerate(rows) if first(r) > v0), len(rows))
        rows.insert(at, [f"{v0}+", '', plain(k) + para_line(mine, v0, v1), ''])
    out_of = {v: list(xs) for v, xs in theirs.items()}           # what folds into the "everything else" rows: merged ones at their slowest
    for k, (v0, _) in merged.items(): out_of.setdefault(v0, []).append((k, plain(k)))
    inside = {k for v in theirs if lo <= v <= hi for k, _ in theirs[v]}
    def rest(vals, word):                                        # the most-used Pokemon with a spread out there (with its nature if it has a row too)
        names = sorted({k for v in vals for k, _ in out_of[v]}, key=usage)
        lab = lambda k: ', '.join(dict.fromkeys(l for v in vals for s, l in out_of[v] if s == k)) if k in inside else plain(k)
        return f"Everything {word}, including {', '.join(lab(k) for k in names[:8])}"
    exact = lambda v: [v, '', ', '.join(l for _, l in out_of[v]), '']      # a single Speed out there: its own row, not "everything else"
    below = sorted(v for v in out_of if v < lo); above = sorted(v for v in out_of if v > hi)
    if below: rows.insert(0, exact(below[0]) if len(below) == 1 else [f"{below[-1]} or less", '', rest(below, 'slower'), ''])
    if above: rows.append(exact(above[0]) if len(above) == 1 and not any(k in merged for k, _ in out_of[above[0]]) else [f"{above[0]}+", '', rest(above, 'faster'), ''])
    if not slow_first: rows.reverse()
    made = {'made': f"kit speed step from {os.path.basename(STATS)}"} if assumed is None else \
        {'made': f"kit speed step from the sheet's pool ({os.path.relpath(sheet.w('pool.json'), ROOT)}), Speed points from {os.path.basename(STATS)}",
         'assumed': [a for a in assumed if any(a[0] == k.split('|')[0] for k in keys)]}
    wj({**made, 'order': 'slowest-first' if slow_first else 'fastest-first', 'rows': rows}, out, indent=1, ensure_ascii=False)
    print(f"{os.path.relpath(out, ROOT)}: {len(rows)} rows ({'slowest' if slow_first else 'fastest'} first), your six at {sorted(mine)}")
