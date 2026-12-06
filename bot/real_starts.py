"""Explicit-team battle jobs (native/battle_starts.js) from the bot's real games with open team sheets (2026-12-05, the user: test the
deeper Perish search, then exact scoring, offline on the bot's own pairings). Per game: our real four in lead order (the first request
after team preview), sets from the bot's team pools; their real leads in slot order and their back as it showed, filled from the unseen
part of their sheet (FILL list first, then sheet order); their sets from the open sheet with the bot's assumed spreads
(rain_study.full_set). Only |player| / |poke| / |showteam| / |switch| / |drag| / |request| / |turn| / |win| lines are read (rain_study.lines),
never chat; the opponent filter takes a hash of the account name, and nothing here prints names.
  .venv/bin/python3 bot/real_starts.py <out jobs.json> [--since ISO] [--format f,...] [--n N] [--per-match] [--opp-hash h4] [--fill A,B]
  then (from pssim/): SEED_PER_JOB=1 node ../native/battle_starts.js <jobs.json> <starts.jsonl> <games> [G0]"""
import json, os, sys, re, hashlib, collections, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'bot'), os.path.join(ROOT, 'evalbar')]
ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('--since', default='2026-12-02'); ap.add_argument('--format', default='gen9championsvgc2026regmd,gen9championsvgc2026regmdbo3')
ap.add_argument('--n', type=int, default=0, help='the most recent N games (0: all)'); ap.add_argument('--per-match', action='store_true', help="a Bo3 match's first game only")
ap.add_argument('--opp-hash', default='', help="sha1(account name)[:4] of one opponent"); ap.add_argument('--fill', default='', help='species to fill an unseen back with first')
a = ap.parse_args(); a.out = os.path.abspath(a.out)
os.chdir(os.path.join(ROOT, 'bot'))
import brain, rain_study as RS
own = set()
try:
    acc = json.load(open(os.path.join(ROOT, 'bot', 'account.json')))
    own = {re.sub(r'[^a-z0-9]', '', str(v).lower()) for k, v in acc.items() if 'user' in k.lower() or 'name' in k.lower()}
except Exception: pass
T = {}
for f in ('teams.json', 'out/regional_pool.json', 'out/md_pool.json'):
    if os.path.exists(f):
        for t in json.load(open(f)): T.setdefault(t['name'], t)
fmts = set(a.format.split(',')); fill = [x for x in a.fill.split(',') if x]
G = [json.loads(l) for l in open('out/games.jsonl') if l.strip()]
G = [g for g in G if g.get('format') in fmts and g['when'] >= a.since and g.get('won') is not None]
if a.per_match:
    seen = set(); G2 = []
    for g in G:
        k = g.get('match') if 'bo3' in g['format'] else g['room']
        if k in seen: continue
        seen.add(k); G2.append(g)
    G = G2
J = []; skip = collections.Counter(); filled = 0
for g in reversed(G):   # newest first, so --n keeps the most recent
    if a.n and len(J) >= a.n: break
    me = g['side']; them = 'p2' if me == 'p1' else 'p1'; L = RS.lines(g['room'])
    if a.opp_hash:
        nm = next((l.split('|')[3] for l in L if l.startswith(f'|player|{them}|') and len(l.split('|')) > 3 and l.split('|')[3]), '')
        if re.sub(r'[^a-z0-9]', '', nm.lower()) in own or hashlib.sha1(nm.encode()).hexdigest()[:4] != a.opp_hash: continue
    six = brain.showteam(L, them); team = T.get(g.get('team'))
    if not six: skip['no open sheet'] += 1; continue
    if not team: skip['our team not in the pools'] += 1; continue
    sets = {RS.base(s['species']): RS.full_set(s) for s in six}
    lead = {}; seen_sp = []; turn1 = False
    for l in L:
        p = l.split('|')
        if p[1] == 'turn': turn1 = True
        if p[1] in ('switch', 'drag') and p[2].startswith(them):
            sp = RS.base(p[3])
            if not turn1 and p[2][2] not in lead: lead[p[2][2]] = sp
            if sp not in seen_sp: seen_sp.append(sp)
    lead = [lead[k] for k in sorted(lead)]
    back = [s for s in seen_sp if s not in lead][:2]
    for c in fill + [s for s in sets if s not in fill]:
        if len(back) < 2 and c in sets and c not in back and c not in lead: back.append(c); filled += 1
    ours = None
    for l in L:
        p = l.split('|', 2)
        if p[1] == 'request' and len(p) > 2 and p[2].strip():
            try: q = json.loads(p[2])
            except Exception: continue
            if q.get('teamPreview'): continue
            ours = [RS.base(x['details']) for x in q['side']['pokemon']][:4]; break
    mine = {RS.base(s['species']): s for s in team['sets']}
    if not ours or len(lead) != 2 or not all(o in mine for o in ours) or not all(x in sets for x in lead + back):
        skip['a four not readable'] += 1; continue
    J.append({'mine': [RS.full_set(mine[o]) for o in ours], 'theirs': [sets[x] for x in lead + back],
              'meta': {'room': g['room'][-10:], 'format': g['format'], 'won': g['won'], 'arm': g.get('arm'), 'our_four': ours, 'their_four': lead + back}})
J.reverse()   # oldest first
for i, j in enumerate(J): j['meta']['seed_index'] = i
json.dump(J, open(a.out, 'w'))
print(f"{len(J)} jobs -> {a.out}; skipped {dict(skip)}; unseen back filled {filled} times; real record in these "
      f"{sum(j['meta']['won'] for j in J)}-{sum(1 - j['meta']['won'] for j in J)}; formats {dict(collections.Counter(j['meta']['format'] for j in J))}")
