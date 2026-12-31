"""The bots' M-D team pool, kept fresh (the user, 2026-12-13: "play the worst teams less. also, I think we should drop the worst
performing 10 teams each day, and add ten common ladder teams somehow").

bot/out/md_pool_live.json is the pool the bots draw their M-D teams from (bot/experiment.json "pools"). It started as Team search's
pool (bot/out/md_pool.json, frozen since the self-play stopped on Dec 3), which this script never writes.
  weights  each team's edge over its rating expectation, shrunk toward the average by how much the teams really differ (both
           from every team the md arm has played; empirical Bayes, DerSimonian-Laird; units are Bo1 games and finished Bo3 matches,
           each against its Elo expectation from the two ratings, which on the Bo3 ladder are match ratings). A team below the
           average is drawn 2^(edge / 5 points) as often (5 points below: half as often, 10 or more: a quarter); every other team
           1. The client draws by weight in a pool.
  rotate   once a day: the DROP teams with the lowest shrunk edge leave (kept in md_pool_dropped.json with their records), among
           teams with at least MIN_N units (the user, 2026-12-18: by Dec 17 the cut had run out of clearly weak teams and was dropping
           new ladder teams after 1-4 results, at -1 to -2 points, mostly noise against a real spread of ~6), and as many
           common ladder sixes join (at most ADD): the sixes with the most distinct players on Showdown's M-D Bo3 ladder over the last DAYS
           days, from the replay collector's saves (teamsearch/predictor/replays, rated games only), bot accounts left out (a name
           with "bot" in it, or 10+ games with 90%+ bot opponents, the rule of teamsearch/predictor/ladder_bots.py). Each six joins
           as the sheet among its players' that best agrees with the six's most common sets. Sheets don't show spreads, so each set
           takes sets_lib.fill_spread (Smogon's M-C spread for the forme and nature, else the nature's role default). A six already
           in the pool (the same six species holding the same items) or dropped before is skipped. Names: "md ladder-MMDD #k".
           Both pools since 2026-12-27 (the user: "have our daily rotation drop from either pool, and just backfill m-d ladder
           sixes in both cases"): the DROP teams come from one list over the M-D pool and the M-C regional pool, ranked by each
           team's expected edge vs rating (its pool's average + its shrunk edge; M-D games only), and a ladder six takes the slot in
           the pool the team left, so both pools keep their size and their half of the draws. The regional pool M-D plays is
           bot/out/regional_pool_live.json, started from bot/out/regional_pool.json (frozen; the M-C formats' pool), its teams
           drawn evenly (the weights above are the M-D pool's alone). One pool once a rotation leaves fewer than MC_MERGE of the
           M-C teams (the user, 2026-12-27: "once we hit <25 reg m-c teams we can start weighting the pool (or rather we should just
           combine pools at that point)"; 75 since later that day, "yeah let's do 75": the last M-C teams are the good ones, so 25 was months
           away): `merge` moves the regional pool's teams into the M-D pool and leaves regional_pool_live.json
           an empty list, which the client skips; from then on every draw is by weight, the pool's size is MERGED, and
           the edges count both arms' M-D games. Done by hand on 2026-12-31 with 139 M-C teams left (the user: "let's just do 300 and
           merge today (add 21 roughly evenly ...)"): `python3 bot/md_rotate.py merge` merges the pools and fills the pool to MERGED with
           the rotation's own picks, ladder sixes and tournament teams in turn, dropping none.
           Tournament teams since 2026-12-29 (the user, asked whether to split the slots evenly: "yeah I like that"): every other
           open slot goes to a six with a top finish at an M-D online tournament of the last TOUR_DAYS days (tour_sixes; the predictor's
           Limitless saves), drawn at random with a deeper finish likelier (draw_tours: weight log2(players / placing); the user,
           2026-12-29: "let's pick the tournament teams randomly, weighted by finish"; strictly deepest first would have left most of
           them no chance within TOUR_DAYS), and only a six neither pool has had, whatever its items. Names: "md tour-MMDD #k". Either kind fills the other's slots when it runs out. By then 203 teams the bots had
           played showed no link between a six's tournament record and its edge here (slope -0.01 +- 0.14), and ladder sixes with a top
           finish did as well as the rest: this is for variety, not rating.
  memes    the meme teams (the user, 2026-12-18: "5 dedicated meme slots that don't drop out with bad win rate", and their own
           rotation): bot/out/meme_pool_live.json, MEME_SLOTS teams from bot/meme_teams.json in its order, each with its own fixed
           bring (brain.preview), weight 1, drawn as their own pool (bot/experiment.json, arm 'meme'): only in the daily meme hour
           (experiment.json "meme_hour", the user 2026-12-23; before that at pool weight 0.05 all day). Never dropped for a bad record; at each daily rotation, once a team has MEME_MIN
           games (Bo1 games and Bo3 games): promoted into the main pool when its edge is at least the main pool's average (results as
           the main pool counts them: Bo1 games and finished Bo3 matches against their Elo expectations; it then rotates like any team,
           its meme results counted), removed when it has won under MEME_DEAD of them ("meme teams aren't that interesting if they can't
           at least pop off now and then"); either way the next unused design takes the slot. bot/out/meme_state.json lists the
           promoted and removed (with their records); a team the server rejects counts as removed. Its "since" {team: UTC time}
           starts a team's record afresh from then (the user, 2026-12-29: Mono-Water Commander and Kaboom, whose games until then were
           played with Commander read wrongly). `python3 bot/md_rotate.py memes` prints each meme team's record.
  loop     weights every 30 min, the rotation at ROTATE_HOUR each day (md_rotate_state.json holds the last rotation's date).
Logs to bot/out/md_rotate.log; each rotation first copies the pool to bot/out/md_pool_hist/. Prints counts and team names only.
  python3 bot/md_rotate.py weights | rotate [--dry] | merge | loop        (the loop runs as battlesim-mdrotate)
"""
import os, re, sys, json, glob, time, math, random, hashlib, shutil, calendar, datetime, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); OUT = os.path.join(HERE, 'out')
sys.path.insert(0, os.path.join(ROOT, 'teamsearch'))
import sets_lib as L
LIVE, SEED = os.path.join(OUT, 'md_pool_live.json'), os.path.join(OUT, 'md_pool.json')
DROPPED, STATE, LOG = os.path.join(OUT, 'md_pool_dropped.json'), os.path.join(OUT, 'md_rotate_state.json'), os.path.join(OUT, 'md_rotate.log')
HIST = os.path.join(OUT, 'md_pool_hist')
REG_LIVE, REG_SEED = os.path.join(OUT, 'regional_pool_live.json'), os.path.join(OUT, 'regional_pool.json')
MEME_DEF, MEME_LIVE, MEME_STATE = os.path.join(HERE, 'meme_teams.json'), os.path.join(OUT, 'meme_pool_live.json'), os.path.join(OUT, 'meme_state.json')
MEME_SLOTS, MEME_MIN, MEME_DEAD, TARGET, MERGED = 5, 15, 0.2, 100, 300   # TARGET: the M-D pool's size, MERGED: the one pool's; MEME_DEAD: the win share under which a meme team is out (2026-12-21; before: 2 wins or fewer)
REPLAYS = os.path.join(ROOT, 'teamsearch', 'predictor', 'replays')
DROP, ADD, DAYS, ROTATE_HOUR, MIN_N = 10, 10, 7, 3, 15
TOURS, TOUR_DAYS = os.path.join(ROOT, 'teamsearch', 'predictor', 'tours'), 14
LEARN = os.path.join(ROOT, 'teamsearch', 'backtest', 'md', 'showdown_md_2026-12-02.json')
SLIPS = {('kingambit', 'knockoff'): 'Kowtow Cleave', ('heatran', 'playrough'): 'Protect', ('maushold', 'hyperfang'): 'Super Fang'}   # mistyped on tournament sheets (the user, 2026-12-29)
TOP = ((128, 16), (32, 8), (16, 4))   # a top finish: (players at least, placing at most)
OFF_META = re.compile(r'off.?meta|mono|draft|random|singles|\bbss\b|1v1|little cup|\blc\b|\buu\b|\bnu\b|\bru\b|\bpu\b', re.I)   # parse_games.OFFMETA
MC_MERGE = 75   # fewer M-C teams than this left in the regional pool: the two pools become one
HALF, FLOOR, TAU_MIN = 0.05, 0.25, 0.02
UNPORTED = {'revivalblessing'}
idf = L.idf

def say(s):
    line = f"{time.strftime('%-m/%-d %-I:%M %p')} {s}"
    print(line, flush=True)
    with open(LOG, 'a') as f: f.write(line + '\n')

def save(path, obj):
    json.dump(obj, open(path + '.tmp', 'w'), indent=1); os.replace(path + '.tmp', path)

def load_pool():
    if not os.path.exists(LIVE): save(LIVE, [{k: v for k, v in t.items() if k != 'weight'} for t in json.load(open(SEED))])
    return json.load(open(LIVE))

def load_regional():
    if not os.path.exists(REG_LIVE): save(REG_LIVE, json.load(open(REG_SEED)))
    return json.load(open(REG_LIVE))

def merged(): return os.path.exists(REG_LIVE) and not json.load(open(REG_LIVE))

def merge():
    """the regional pool's teams into the M-D pool, the regional pool left empty (safe to run again if it stopped half way)"""
    pool, reg = load_pool(), load_regional(); have = {t['name'] for t in pool}
    save(LIVE, pool + [t for t in reg if t['name'] not in have]); save(REG_LIVE, [])
    do_weights()

# ---- each team's shrunk edge ----
def meme_state():
    return json.load(open(MEME_STATE)) if os.path.exists(MEME_STATE) else {'promoted': [], 'removed': []}

def counts(g, since):
    """does this meme-arm game count? Not when the team's record starts later (meme_state.json "since", same UTC format as 'when')"""
    return g.get('arm') != 'meme' or str(g.get('when', '')) >= since.get(g.get('team'), '')

def units(arm='md'):
    """team name -> [(won, expected)] from the md arm (with a promoted meme team's meme results), the regional arm (its M-D
    games only: it played M-C too) or the meme arm: Bo1 games, finished Bo3 matches. Once the pools are one, md takes both arms"""
    u = collections.defaultdict(list); m = collections.defaultdict(list)
    S = meme_state(); since = S.get('since', {}); promoted = {x['name'] for x in S['promoted']} if arm == 'md' else set()
    arms = {'md', 'regional'} if arm == 'md' and merged() else {arm}
    for l in open(os.path.join(OUT, 'games.jsonl')):
        try: g = json.loads(l)
        except ValueError: continue
        if not (g.get('arm') in arms or (g.get('arm') == 'meme' and g.get('team') in promoted)) or not g.get('myRating') or not g.get('oppRating'): continue
        if g.get('arm') == 'regional' and 'regmd' not in str(g.get('format', '')): continue
        if not counts(g, since): continue
        p = 1 / (1 + 10 ** ((g['oppRating'] - g['myRating']) / 400))
        if str(g.get('format', '')).endswith('bo3'): m[(g['team'], g.get('match') or g['room'])].append((g['when'], g['won'], p))
        else: u[g['team']].append((bool(g['won']), p))
    for (t, _), gs in m.items():
        gs.sort(); w = sum(1 for x in gs if x[1]); l = len(gs) - w
        if w >= 2 or l >= 2: u[t].append((w >= 2, gs[0][2]))
    return u

def edges(names, arm='md'):
    """name -> dict(n, w, l, raw, post) with post the shrunk edge relative to the average; and (mean, tau). The average and the real
    spread come from every team the arm has played, dropped ones included: the pool alone, cut by its rotations, would look as
    if its teams barely differed (on Dec 13 the 100 teams left after the first rotation gave 0 against 5.5 points before it)"""
    U = units(arm); st = {}
    for t in set(names) | set(U):
        x = U.get(t, [])
        n = len(x); a = sum(w for w, _ in x); e = sum(p for _, p in x); v = sum(p * (1 - p) for _, p in x)
        st[t] = dict(n=n, w=a, l=n - a, raw=(a - e) / n if n else 0.0, var=v / n / n if n and v > 0 else None)
    k = [s for s in st.values() if s['var']]
    if len(k) < 3: return {t: {**s, 'post': 0.0} for t, s in st.items()}, (0.0, TAU_MIN)
    W = [1 / s['var'] for s in k]; mu = sum(w * s['raw'] for w, s in zip(W, k)) / sum(W)
    Q = sum(w * (s['raw'] - mu) ** 2 for w, s in zip(W, k)); c = sum(W) - sum(w * w for w in W) / sum(W)
    tau2 = max(TAU_MIN ** 2, (Q - (len(k) - 1)) / c)
    for s in st.values():
        s['post'] = (s['raw'] - mu) * tau2 / (tau2 + s['var']) if s['var'] else 0.0
    return st, (mu, math.sqrt(tau2))

def weight(post): return 1.0 if post >= 0 else max(FLOOR, 2 ** (post / HALF))

def do_weights(pool=None, quiet=False, write=True):
    pool = pool if pool is not None else load_pool()
    st, (mu, tau) = edges([t['name'] for t in pool])
    for t in pool: t['weight'] = round(weight(st[t['name']]['post']), 3)
    if write: save(LIVE, pool)
    if not quiet:
        lo = sum(1 for t in pool if t['weight'] < 1)
        say(f"weights: {len(pool)} teams, {lo} below 1 (lowest {min(t['weight'] for t in pool):.2f}); pool average {mu * 100:+.1f} points "
            f"vs rating, real spread between teams about {tau * 100:.1f} points")
    return pool, st

# ---- common ladder sixes ----
def sheets(text):
    """{side: [(species, item, ability, nature, moves)]} from |showteam| lines (packed names; nicknames never read)"""
    out = {}
    for l in text.split('\n'):
        if not l.startswith('|showteam|'): continue
        p = l.split('|', 3)
        if len(p) < 4: continue
        team = []
        for blob in p[3].split(']'):
            f = blob.split('|')
            if len(f) < 6 or not (f[1] or f[0]): continue
            team.append((f[1] or f[0], f[2], f[3], f[5] or 'Serious', tuple(sorted(m for m in f[4].split(',') if m))))
        if len(team) == 6: out[p[2]] = team
    return out

def ladder_sixes(now):
    """[(players, six key, best sheet)] for the M-D Bo3 ladder's sixes over the last DAYS days, most players first; the number of
    bot accounts and of games; and what the ladder has accepted since M-D began (`accepted`)"""
    games = []
    for f in glob.glob(os.path.join(REPLAYS, 'gen9championsvgc2026regmdbo3-*.log')):
        try: text = open(f, errors='replace').read()
        except OSError: continue
        if not re.search(r'^\|rated\|', text, re.M): continue
        ts = [int(x) for x in re.findall(r'^\|t:\|(\d+)', text, re.M)]
        who = {}
        for side, name in re.findall(r'^\|player\|(p[12])\|([^|\n]+)', text, re.M): who.setdefault(side, idf(name))
        if len(who) < 2 or not ts: continue
        games.append((min(ts), who, sheets(text)))
    # bot accounts: named, then linked (10+ games, 90%+ of opponents bots), repeated until stable
    opp = collections.defaultdict(list)
    for _, who, _ in games: opp[who['p1']].append(who['p2']); opp[who['p2']].append(who['p1'])
    bots = {n for n in opp if 'bot' in n}
    while True:
        more = {n for n, o in opp.items() if n not in bots and len(o) >= 10 and sum(x in bots for x in o) >= 0.9 * len(o)}
        if not more: break
        bots |= more
    cut = now - DAYS * 86400
    by = collections.defaultdict(dict)                       # six key -> player hash -> (time, sheet)
    for t, who, sh in games:
        if t < cut: continue
        for side, team in sh.items():
            n = who.get(side)
            if not n or n in bots: continue
            key = tuple(sorted(s[0] for s in team)); h = hashlib.sha1(n.encode()).hexdigest()
            if t >= by[key].get(h, (0,))[0]: by[key][h] = (t, team)
    out = []
    for key, pl in by.items():
        cnt = collections.Counter(s for _, team in pl.values() for s in team)
        best = max(pl.values(), key=lambda x: (sum(cnt[s] for s in x[1]), x[0]))[1]
        out.append((len(pl), key, best))
    out.sort(key=lambda x: -x[0])
    return out, len(bots), sum(1 for g in games if g[0] >= cut), accepted(sh for _, _, sh in games)

def dexid(sp): return idf((L.DEX['species'].get(idf(sp)) or {}).get('name') or sp)

def accepted(sheet_maps):
    """what Showdown accepts: (items, {(species, move)}, {species: {ability: times}}) from ladder sheets, and the moves of its M-D
    learnsets (rare ones may never have been on a ladder sheet)"""
    d = json.load(open(LEARN)); past = set(d['past_moves'])
    items, moves, abil = set(), {(k, m) for k, ms in d['learnsets'].items() for m in ms if m not in past}, collections.defaultdict(collections.Counter)
    for sh in sheet_maps:
        for team in sh.values():
            for sp, it, ab, _, mv in team:
                k = dexid(sp); items.add(idf(it)); abil[k][idf(ab)] += 1; moves.update((k, idf(m)) for m in mv)
    return items, moves, abil

def as_accepted(sheet, seen):
    """a tournament sheet as the ladder would take it, or None: every species and item must have been on an M-D ladder sheet, and the
    species must learn each move (custom events may allow others, and hand-typed sheets have slips); an ability never seen on the species (the
    Mega's own, typed for the base forme's) becomes its most common one, and a known slip (SLIPS) the move that was meant"""
    items, moves, abil = seen; out = []
    for sp, it, ab, nat, mv in sheet:
        k = dexid(sp); mv = tuple(SLIPS.get((k, idf(m)), m) for m in mv)
        if len(set(map(idf, mv))) != len(mv): return None
        if k not in abil or idf(it) not in items or any((k, idf(m)) not in moves for m in mv): return None
        out.append((sp, it, ab if idf(ab) in abil[k] else abil[k].most_common(1)[0][0], nat, mv))
    return out

def tour_sixes(now):
    """[(placing, players, six key, sheet)] for the sixes with a top finish at an M-D online tournament of the last TOUR_DAYS days,
    each by its deepest finish (placing / players), deepest first. Player and event names are never kept"""
    best = {}; events = 0
    for t in json.load(open(os.path.join(TOURS, 'index.json'))).values():
        if t.get('format') != 'M-D' or OFF_META.search(t.get('name', '')): continue
        if calendar.timegm(time.strptime(t['date'][:19], '%Y-%m-%dT%H:%M:%S')) < now - TOUR_DAYS * 86400: continue
        try: st = json.load(open(os.path.join(TOURS, t['id'] + '.json'))).get('standings') or []
        except (OSError, ValueError): continue
        n = len(st); cut = next((k for m, k in TOP if n >= m), 0); events += bool(cut)
        for p in st:
            dl, pl = p.get('decklist') or [], p.get('placing')
            if not pl or pl > cut or len(dl) != 6 or not all(x.get('nature') for x in dl): continue
            sheet = [(x.get('id') or x.get('name') or '', x.get('item') or '', x.get('ability') or '', x['nature'],
                      tuple(sorted(m for m in (x.get('attacks') or []) if m))) for x in dl]
            sheet = [('Floette-Eternal',) + s[1:] if (idf(s[0]), idf(s[1])) == ('floette', 'floettite') else s for s in sheet]   # often listed as plain Floette
            key = tuple(sorted(idf(s[0]) for s in sheet))
            if key not in best or pl / n < best[key][0] / best[key][1]: best[key] = (pl, n, key, sheet)
    return sorted(best.values(), key=lambda x: (x[0] / x[1], -x[1])), events

def draw_tours(tours, now):
    """tour_sixes' list in a random order, each next one drawn with weight log2(players / placing): how many times the field was halved
    to get there (1st of 128: 7, 8th of 32: 2). One draw a day per six, so a dry run shows the day's real picks"""
    day = time.strftime('%Y-%m-%d', time.localtime(now))
    wait = lambda t: random.Random(f"{day} {' '.join(t[2])}").expovariate(math.log2(t[1] / t[0]))
    return sorted(tours, key=wait)

def to_set(s):
    """a sheet entry -> a pool set (Showdown display names, a spread from fill_spread), or None if the engine data lacks a part"""
    sp, it, ab, nat, mv = s
    D = L.DEX; spn = (D['species'].get(idf(sp)) or {}).get('name')
    itn = (D['items'].get(idf(it)) or {}).get('name') if it else ''
    abn = (D['abilities'].get(idf(ab)) or {}).get('name')
    mvn = [(D['moves'].get(idf(m)) or {}).get('name') for m in mv]
    natn = (D['natures'].get(idf(nat)) or {}).get('name') or nat.capitalize()
    if not spn or itn is None or not abn or None in mvn or len(mvn) != 4 or any(idf(m) in UNPORTED for m in mv): return None
    evs, _ = L.fill_spread(spn, itn, natn, mvn)
    return dict(species=spn, item=itn, ability=abn, nature=natn, evs=evs, moves=mvn)

def key_of(sets): return sorted([s['species'], s['item'] or ''] for s in sets)

def meme_games():
    """meme team name -> [games, wins], every game (Bo1 games and each Bo3 game)"""
    c = collections.defaultdict(lambda: [0, 0]); since = meme_state().get('since', {})
    for l in open(os.path.join(OUT, 'games.jsonl')):
        try: g = json.loads(l)
        except ValueError: continue
        if g.get('arm') == 'meme' and counts(g, since): c[g.get('team')][0] += 1; c[g.get('team')][1] += bool(g.get('won'))
    return c

def meme_records():
    """meme team name -> dict(games, wins, n, raw, post, avg): post is the edge over the main pool's average, shrunk as the main pool's"""
    st, (mu, tau) = edges([t['name'] for t in load_pool()]); U = units('meme'); G = meme_games(); out = {}
    for t, (ng, nw) in list(G.items()) + [(k, [0, 0]) for k in U if k not in G]:
        x = U.get(t, []); n = len(x); a = sum(w for w, _ in x); e = sum(p for _, p in x); v = sum(p * (1 - p) for _, p in x)
        raw = (a - e) / n if n else 0.0; var = v / n / n if n and v > 0 else None
        out[t] = dict(games=ng, wins=nw, n=n, raw=raw, post=(raw - mu) * tau ** 2 / (tau ** 2 + var) if var else 0.0, avg=mu)
    return out

def do_memes(dry=False, rotate=True):
    """fill the meme slots; with rotate, first promote and remove (MEME_MIN games: edge at least the main pool's average -> main pool;
    under MEME_DEAD of them won -> out). Returns the teams promoted."""
    designs = json.load(open(MEME_DEF))['teams']; live = json.load(open(MEME_LIVE)) if os.path.exists(MEME_LIVE) else []
    S = meme_state(); R = meme_records() if live else {}
    rejected = json.load(open(os.path.join(OUT, 'rejected_teams.json'))) if os.path.exists(os.path.join(OUT, 'rejected_teams.json')) else []
    promote, keep = [], []; stamp = time.strftime('%Y-%m-%d %H:%M'); tag = 'memes (dry run)' if dry else 'memes'
    fmt = lambda t, r: f"{t['name']} ({r['wins']} wins in {r['games']} games, edge {r['raw'] * 100:+.1f} vs the pool's {r['avg'] * 100:+.1f})"
    for t in live:
        r = R.get(t['name']) or dict(games=0, wins=0, n=0, raw=0.0, post=0.0, avg=0.0)
        rec = {k: r[k] for k in ('games', 'wins', 'n', 'raw', 'post')}
        if t['name'] in rejected:
            say(f"{tag}: {t['name']} out (the server rejected it)"); S['removed'].append({'name': t['name'], 'when': stamp, 'why': 'rejected', 'record': rec})
        elif rotate and r['games'] >= MEME_MIN and r['wins'] < MEME_DEAD * r['games']:
            say(f"{tag}: {fmt(t, r)} out: under {MEME_DEAD:.0%} wins"); S['removed'].append({'name': t['name'], 'when': stamp, 'why': 'no pop-off', 'record': rec})
        elif rotate and r['games'] >= MEME_MIN and r['n'] and r['post'] >= 0:
            say(f"{tag}: {fmt(t, r)} promoted into the main pool"); S['promoted'].append({'name': t['name'], 'when': stamp, 'record': rec}); promote.append(t)
        else: keep.append(t)
    used = {t['name'] for t in keep} | {x['name'] for x in S['promoted'] + S['removed']} | {t['name'] for t in promote} | set(rejected)
    for d in designs:
        if len(keep) >= MEME_SLOTS: break
        if d['name'] in used: continue
        keep.append({'name': d['name'], 'sets': d['sets'], 'bring': d['bring'], 'opening': d.get('opening'), 'gimmick': d['gimmick'], 'weight': 1}); used.add(d['name'])
        say(f"{tag}: {d['name']} in ({d['gimmick']})")
    if len(keep) < MEME_SLOTS: say(f"{tag}: {MEME_SLOTS - len(keep)} slot(s) empty: bot/meme_teams.json has no unused design left")
    if dry: return promote
    save(MEME_LIVE, keep); save(MEME_STATE, S)
    return promote

def do_rotate(dry=False, fill=False):
    """the daily rotation; with fill, no team leaves, the memes stay as they are, and every open slot is filled at once"""
    promoted = [] if fill else do_memes(dry)
    now = time.time(); pool = load_pool()
    if promoted and not dry: pool += [{'name': t['name'], 'sets': t['sets'], 'source': 'meme, promoted ' + time.strftime('%Y-%m-%d')} for t in promoted]
    pool, st = do_weights(pool, quiet=True, write=not dry); mu = edges([])[1][0]
    reg = load_regional(); rst, (rmu, _) = edges([t['name'] for t in reg], 'regional'); seed = {t['name'] for t in json.load(open(REG_SEED))}
    size, target = (len(seed), TARGET) if reg else (0, MERGED)   # one pool once they are merged
    dropped = json.load(open(DROPPED)) if os.path.exists(DROPPED) else []
    # the DROP lowest expected edges over both pools (ties: more units first) among teams with MIN_N units or more
    new = {p['name'] for p in promoted}
    cand = [(mu + st[t['name']]['post'], -st[t['name']]['n'], 'md', t, st[t['name']]) for t in pool if t['name'] not in new]
    cand += [(rmu + rst[t['name']]['post'], -rst[t['name']]['n'], 'regional', t, rst[t['name']]) for t in reg]
    out = [c for c in sorted(cand, key=lambda c: c[:2]) if c[4]['n'] >= MIN_N][:0 if fill else DROP]
    gone = {(c[2], c[3]['name']) for c in out}
    keep, rkeep = [t for t in pool if ('md', t['name']) not in gone], [t for t in reg if ('regional', t['name']) not in gone]
    # the open slots (at most ADD unless filling), the M-D pool's first: every other one a common ladder six, the rest tournament teams; in neither
    # pool and never dropped
    slots = (['md'] * max(0, target - len(keep)) + ['regional'] * max(0, size - len(rkeep)))[:None if fill else ADD]
    sixes, nbots, ngames, seen = ladder_sixes(now); tours, nev = tour_sixes(now)
    old = pool + reg + dropped; have = [key_of(t['sets']) for t in old]; used = {t['name'] for t in old}
    species = lambda sets: tuple(sorted(s['species'] for s in sets)); played = {species(t['sets']) for t in old}
    def fresh(sheet, new_six):
        sets = [to_set(s) for s in sheet]
        if None in sets: return None
        its = [s['item'] for s in sets if s['item']]
        if len(set(its)) != len(its) or key_of(sets) in have or (new_six and species(sets) in played): return None
        return sets
    def from_ladder():
        for n, key, sheet in sixes:
            sets = fresh(sheet, False)
            if sets: yield dict(kind='ladder', sets=sets, note=f'{n} players')
    def from_tours():
        for pl, n, key, sheet in draw_tours(tours, now):
            sheet = as_accepted(sheet, seen); sets = sheet and fresh(sheet, True)
            if sets: yield dict(kind='tour', sets=sets, note=f'placed {pl} of {n}')
    tag = datetime.datetime.fromtimestamp(now).strftime('%m%d'); add = []; count = collections.Counter()
    src = [from_ladder(), from_tours()]
    for i, slot in enumerate(slots):
        a = next(src[i % 2], None) or next(src[1 - i % 2], None)
        if not a: break
        while True:   # the first free number: a fill may follow the day's rotation
            count[a['kind']] += 1; name = f"md {a['kind']}-{tag} #{count[a['kind']]}"
            if name not in used: break
        have.append(key_of(a['sets'])); played.add(species(a['sets'])); used.add(name)
        add.append(dict(a, name=name, pool=slot))
    fmt = lambda c: f"{c[3]['name']} ({c[2]} pool, {c[4]['w']}-{c[4]['l']}, {c[0] * 100:+.1f})"
    say(f"{'fill' if fill else 'rotate'}{' (dry run)' if dry else ''}: averages {mu * 100:+.1f} (M-D pool)" + (f" and {rmu * 100:+.1f} (regional pool)" if reg else '') + f"; drop {', '.join(map(fmt, out)) or 'none'}")
    say(f"  ladder: {ngames} rated M-D Bo3 games in the last {DAYS} days, {nbots} bot accounts left out, {len(sixes)} distinct sixes; "
        f"tournaments: {nev} in the last {TOUR_DAYS} days, {len(tours)} sixes with a top finish; "
        f"adding " + ', '.join(f"{a['name']} ({a['pool']} pool, {a['note']}: {'/'.join(s['species'] for s in a['sets'])})" for a in add))
    left = sum(t['name'] in seed for t in rkeep) if reg else sum(t['name'] in seed for t in keep)
    join = bool(reg) and left < MC_MERGE
    say(f"  M-C teams left: {left}" + (f": under {MC_MERGE}, the two pools become one" if join else ''))
    if dry: return out, add
    os.makedirs(HIST, exist_ok=True); stamp = time.strftime('%Y-%m-%d_%H%M')
    shutil.copy(LIVE, os.path.join(HIST, stamp + '.json')); shutil.copy(REG_LIVE, os.path.join(HIST, stamp + '_regional.json'))
    for edge, _, where, t, r in out:
        dropped.append({**t, 'pool': where, 'dropped': time.strftime('%Y-%m-%d %H:%M'), 'record': {**{k: r[k] for k in ('n', 'w', 'l', 'raw', 'post')}, 'edge': edge}})
    save(DROPPED, dropped)
    team = lambda a: {'name': a['name'], 'sets': a['sets'], 'source': f"{'ladder' if a['kind'] == 'ladder' else 'tournament'} {tag}, {a['note']}"}
    save(REG_LIVE, rkeep + [team(a) for a in add if a['pool'] == 'regional'])
    do_weights(keep + [team(a) for a in add if a['pool'] == 'md'])
    if join: merge()
    if not fill: save(STATE, {'last_rotation': time.strftime('%Y-%m-%d'), 'at': time.strftime('%Y-%m-%d %H:%M')})
    return out, add

def loop():
    say('loop started: weights every 30 min, rotation daily at %d am' % ROTATE_HOUR)
    if not os.path.exists(MEME_LIVE): do_memes(rotate=False)
    while True:
        try:
            s = json.load(open(STATE)) if os.path.exists(STATE) else {}
            now = datetime.datetime.now()
            if now.hour >= ROTATE_HOUR and s.get('last_rotation') != now.strftime('%Y-%m-%d'): do_rotate()
            else: do_weights()
        except Exception as e: say(f"error: {type(e).__name__}: {e}")
        time.sleep(1800)

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'weights'
    if cmd == 'weights': do_weights()
    elif cmd == 'rotate': do_rotate('--dry' in sys.argv)
    elif cmd == 'loop': loop()
    elif cmd == 'merge':   # stop the loop first
        if not merged(): merge()
        do_rotate(fill=True)
    elif cmd == 'memes':
        if '--fill' in sys.argv: do_memes(rotate=False)
        R = meme_records()
        for t in (json.load(open(MEME_LIVE)) if os.path.exists(MEME_LIVE) else []):
            r = R.get(t['name'])
            print(f"{t['name']:28s} " + (f"{r['wins']} wins in {r['games']} games; edge {r['raw'] * 100:+.1f} (pool average {r['avg'] * 100:+.1f})" if r else 'no games yet'))
    else: print(__doc__)
