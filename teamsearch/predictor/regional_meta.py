"""Regional meta forecast: Day 1 and Day 2 usage (Pokemon and archetypes) of an in-person event, from only what was known before
its first day (the user, 2026-11-28: "without looking at current results or teams, could you try to predict stuttgart's meta?
... how much of each archetype day 1, day 2 ... how much m-char y? how much incin? how many rilla day 2?").

Backtested on the ten M-C in-person events before Stuttgart (Baltimore to Louisville, then Nice, Puebla, Gdansk, Buenos Aires,
Sao Paulo; open team sheets from Limitless, regionals/), each forecast from data before its first day (cutoff: 12:00 UTC the day
before), then applied to Stuttgart (Nov 28-29; cutoff Nov 27 12:00 UTC, nothing from the event itself is read).

Day 1 is a blend of sources (one vote per player in each), with weights fitted on the backtest; each event is scored with the
weights fitted on the other nine (leave one out), so the reported errors are honest:
  events      the earlier M-C in-person events whose first day was in the last 28 days (their whole fields)
  events_last the most recent of them
  events_reg  the earlier events in the event's own region in the last 35 days
  events_d2   the Day 2 teams of the events of the last 28 days
  online      online-tournament sheets (Limitless) of the last 14 days
  online_cut  their top cuts (top eighth, at least top 4)
  online_reg  online sheets of the last 14 days from players in the event's own region (country on Limitless)
  ladder      Showdown M-C ladder sheets of the last 14 days
Day 2 from the Day 1 forecast, four ways:
  same        Day 2 looks like Day 1
  conv        each Pokemon's / archetype's Day 2 conversion at the earlier events (Day 2 share over Day 1 share, shrunk to 1)
  pred        the matchup predictor (fitted on every ladder and online game before the cutoff): each team in the forecast field is
              weighted by its chance of Day 2 from its Bo3 win share against the expected field, the slope fitted on the earlier
              events' real teams
  mix         the average of conv and pred
Backtest (Nov 28, ten events): Day 1, mean abs error over Pokemon at 2%+: blend 2.1 points (leave one out) against 2.2 for the
ladder alone, 2.5 for the last event carried over, 3.0 for online sheets; archetypes 9 points of 100 misplaced. Weights fitted on
all ten: ladder 0.5, last event 0.2, online top cuts 0.2, last events' Day 2 0.1. Day 2: mix 3.7 points, against 3.9 for 'Day 2
looks like Day 1' and 3.05 for knowing the real Day 1 (Day 2 is ~150 teams at most, so much of its error is sampling noise); the
Day 2 slope is 1.7 ± 0.15 per unit of z.
Stuttgart, scored Nov 30 (regional_meta_score.txt; sheets counted from pokemon-zone's standings while Limitless had none): Day 1
Pokemon error 2.1 (as the backtest; Sao Paulo alone would have scored 1.7, the ladder alone 3.2), archetypes 8 misplaced; Day 2
'mix' 2.6 (the real Day 1 as Day 2: 2.6). Biggest misses: Rillaboom 38% said, 47% real (Day 2: 54 teams said, 76 real),
Raichu-Mega-Y 17 / 25, Salamence-Mega 14 / 19; Tailwind under, Sun over.
Why the ladder missed at Stuttgart (ladder_check.py, Nov 30): its 14 days held only 6 days of replays (none saved Nov 14-23) and 43%
of them Bo1 (collect.py, from Nov 27, saves both ladders; the replays before were nearly all Bo3). The Bo1 ladder alone is 5.2-5.4
points off at every event where it has 20+ players, the Bo3 ladder alone 1.9 at Stuttgart; leaving out bots changes nothing (they
are 1-2% of ladder sheets before Nov 23), and rated 1300+ / 1500+ is worse. load_ladder keeps Bo3 games only since; the Stuttgart
forecast above (regional_meta.json) was made with both, and with Bo3 only its blend would have scored 1.7.
Archetypes as pssim/pro_replays.arch (Perish, Rain + Sun, Sun, Rain, Sand, Snow, Indeedee TR, Trick Room, Tailwind, Balance).
  teamsearch/bin/teamsearch-py predictor/regional_meta.py fit    the predictor at each cutoff -> predictor/cache_rm/<date>.pkl
  teamsearch/bin/teamsearch-py predictor/regional_meta.py        backtest + Stuttgart -> predictor/regional_meta.json, .txt (log: predictor/regional_meta.log)
  teamsearch/bin/teamsearch-py predictor/regional_meta.py score  the stored forecast against Stuttgart's real field (regionals/wait_stuttgart.py
                                                                 fetches it once the results are up) -> predictor/regional_meta_score.txt, .json
"""
import os, sys, json, glob, time, calendar, collections, pickle, itertools
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model as M
from parse_games import OFFMETA, TOURS
TS = os.path.dirname(M.HERE); sys.path.insert(0, TS); sys.path.insert(0, os.path.join(M.ROOT, 'pssim'))
import regsim, sets_lib as L
from pro_replays import arch as ARCH
from cluster_opps import norm
M.LOG = os.path.join(M.HERE, 'regional_meta.log')
REG = os.path.join(M.ROOT, 'regionals'); CACHE = os.path.join(M.HERE, 'cache_rm'); OUT = os.path.join(M.HERE, 'regional_meta.json')
EVENTS = [('Baltimore', '2026-09-18', 'NA', 'old'), ('Brisbane', '2026-09-26', 'OC', 'old'), ('Frankfurt', '2026-09-26', 'EU', 'old'),
          ('Recife', '2026-10-03', 'LA', 'old'), ('Louisville', '2026-10-09', 'NA', 'old'), ('Nice', '2026-10-17', 'EU', 'new'),
          ('Puebla', '2026-10-24', 'LA', 'new'), ('Gdańsk', '2026-10-31', 'EU', 'new'), ('Buenos Aires', '2026-11-14', 'LA', 'new'),
          ('São Paulo', '2026-11-20', 'LA', 'new')]
TARGET = ('Stuttgart', '2026-11-28', 'EU')
USE = ('sp', 'tok', 'attr', 'pair', 'tpair', 'pl', 'rat')
BO3 = lambda p: p * p * (3 - 2 * p)
DAY = 86400
SOURCES = ('events', 'events_last', 'events_reg', 'events_d2', 'online', 'online_cut', 'online_reg', 'ladder')
EU = set('AT BE BG CH CY CZ DE DK EE ES FI FR GB GR HR HU IE IS IT LT LU LV MT NL NO PL PT RO RS SE SI SK UA AL BA ME MK MD'.split())
LA = set('MX AR BR CL CO PE UY PY BO EC VE CR PA GT HN SV NI DO PR CU'.split())
REGION = lambda c: 'EU' if c in EU else 'LA' if c in LA else 'NA' if c in ('US', 'CA') else 'OC' if c in ('AU', 'NZ') else 'other'
SHRINK = 30          # Day 2 conversion: pseudo-teams pulling each ratio to 1
MIN_F = 0.02         # formes scored: 2%+ in the forecast or the real field

def cutoff(d0): return calendar.timegm(time.strptime(d0, '%Y-%m-%d')) - DAY // 2

class Sheet:
    __slots__ = ('p', 'key', 'formes', 'arch', 'team', 't', 'day2')
    def __init__(self, p, six, sets, t=0, day2=False, team=None):
        by = {M.idf(s['species']): s for s in (sets or [])}
        self.p, self.t, self.day2 = p, t, day2
        self.key = tuple(sorted(M.idf(x) for x in six))
        self.formes = frozenset(L.battle_forme(x, (by.get(M.idf(x)) or {}).get('item')) for x in six)
        self.arch = ARCH([norm(x) for x in six])
        self.team = team or M.Team(six, sets)

def one_vote(sheets):
    """[(sheet, weight)]: each player's sheets share one vote"""
    per = collections.defaultdict(list)
    for s in sheets: per[s.p].append(s)
    return [(s, 1 / len(v) / len(per)) for v in per.values() for s in v]

FILES = (('pairings.json', ('regional_sets.json', 'field_sets.json')), ('later_pairings.json', ('later_sets.json',)))
def load_events(files=FILES, events=EVENTS):
    out = {}
    for fp, fs in files:
        if not os.path.exists(os.path.join(REG, fp)): continue
        P = json.load(open(os.path.join(REG, fp))); S = {}
        for f in fs:
            if os.path.exists(os.path.join(REG, f)): S.update(json.load(open(os.path.join(REG, f))))
        for ev, d0, rg, *_ in events:
            if ev not in P or not P[ev]['rounds']: continue
            R = P[ev]['rounds']; d1, d2, cut = regsim.structure(R)
            later = {x for r in range(d1 + 1, d1 + d2 + 1) for m in R.get(str(r), []) for x in m[:2] if x}
            played = {x for ms in R.values() for m in ms for x in m[:2] if x}
            sh = []
            for p in sorted(played):
                v = S.get(f'{ev}|{p}')
                if not v or len(v) != 6: continue
                sets = [L.normalize(dict(s)) for s in v]
                sh.append(Sheet(f'{ev}|{p}', [s['species'] for s in sets], sets, cutoff(d0), p in later))
            out[ev] = dict(d0=d0, region=rg, sheets=sh, players=len(played), day2=len(later & played), structure=(d1, d2, cut))
    return out

def load_online():
    """M-C online-tournament sheets: [(t, Sheet, top cut?, region)]"""
    out = []
    for f in sorted(glob.glob(os.path.join(TOURS, '*.json'))):
        if f.endswith('index.json'): continue
        d = json.load(open(f)); T = d.get('t')
        if not T or d.get('no_sheets') or not d.get('standings') or T.get('format') != 'M-C' or OFFMETA.search(T['name']): continue
        t0 = calendar.timegm(time.strptime(T['date'][:19], '%Y-%m-%dT%H:%M:%S')); cut = max(4, (T.get('players') or 0) // 8)
        for p in d['standings']:
            dl = p.get('decklist') or []
            if len(dl) != 6: continue
            sets = [L.normalize(dict(species=x.get('name') or x.get('id'), item=x.get('item') or '', ability=x.get('ability') or '',
                                     moves=[m for m in (x.get('attacks') or []) if m], nature=x.get('nature') or '')) for x in dl]
            out.append((t0, Sheet('lt:' + str(p.get('player')).lower(), [s['species'] for s in sets], sets, t0),
                        bool(p.get('placing') and p['placing'] <= cut), REGION(p.get('country') or '')))
    return out

def load_ladder(rows, meta):
    out = []
    for g, (A, B, *_) in zip(meta, rows):
        if g['reg'] != 'M-C' or g['src'] != 'ladder' or not g['fmt'].endswith('bo3'): continue      # Bo3 only: ladder_check.py
        out.append(Sheet(g['p1'], g['six1'], g['sets1'], g['t'], team=A)); out.append(Sheet(g['p2'], g['six2'], g['sets2'], g['t'], team=B))
    return out

def sources(c, region, EV, ON, LAD):
    """the sources at cutoff c: {name: [(sheet, weight)]} (left out when under 20 players)"""
    prior = [e for e in EV.values() if c - 28 * DAY <= cutoff(e['d0']) < c]
    last = [e for e in prior if cutoff(e['d0']) == max(cutoff(x['d0']) for x in prior)]
    same = [e for e in EV.values() if c - 35 * DAY <= cutoff(e['d0']) < c and e['region'] == region]
    src = dict(events=one_vote([s for e in prior for s in e['sheets']]),
               events_last=one_vote([s for e in last for s in e['sheets']]),
               events_reg=one_vote([s for e in same for s in e['sheets']]),
               events_d2=one_vote([s for e in prior for s in e['sheets'] if s.day2]),
               online=one_vote([s for t, s, _, _ in ON if c - 14 * DAY <= t < c]),
               online_cut=one_vote([s for t, s, k, _ in ON if c - 14 * DAY <= t < c and k]),
               online_reg=one_vote([s for t, s, _, r in ON if c - 14 * DAY <= t < c and r == region]),
               ladder=one_vote([s for s in LAD if c - 14 * DAY <= s.t < c]))
    return {k: v for k, v in src.items() if len({s.p for s, _ in v}) >= 20}

def shares(ws):
    """forme usage and archetype shares of [(sheet, weight)]"""
    f, a = collections.Counter(), collections.Counter(); tot = sum(w for _, w in ws) or 1
    for s, w in ws:
        for x in s.formes: f[x] += w / tot
        a[s.arch] += w / tot
    return dict(f), dict(a)

def mae(pred, real):
    fs = [f for f in set(pred) | set(real) if pred.get(f, 0) >= MIN_F or real.get(f, 0) >= MIN_F]
    return float(np.mean([abs(pred.get(f, 0) - real.get(f, 0)) for f in fs])) if fs else 0.0

def tv(pred, real):
    return 0.5 * sum(abs(pred.get(a, 0) - real.get(a, 0)) for a in set(pred) | set(real))

def blend(us, w):
    """weighted average of usage dicts, weights renormalized over the sources present"""
    tot = sum(w[k] for k in us if w.get(k)); out = collections.Counter()
    if not tot: return {}
    for k, u in us.items():
        if w.get(k):
            for f, v in u.items(): out[f] += w[k] * v / tot
    return dict(out)

def grid(n, step=0.1):
    k = int(round(1 / step))
    for c in itertools.combinations(range(k + n - 1), n - 1):
        parts = np.diff((-1,) + c + (k + n - 1,)) - 1; yield dict(zip(SOURCES, (round(float(v), 2) for v in parts * step)))

def model_at(d0, rows=None, y=None, meta=None):
    path = os.path.join(CACHE, f'{d0}.pkl')
    if os.path.exists(path): return pickle.load(open(path, 'rb'))
    lam = json.load(open(os.path.join(M.HERE, 'lambdas.json'))); c = cutoff(d0)
    pre = [i for i, g in enumerate(meta) if g['t'] < c]
    m = M.Model(lam, use=USE).fit([rows[i] for i in pre], y[pre])
    os.makedirs(CACHE, exist_ok=True); pickle.dump(m, open(path, 'wb')); return m

def fit_all():
    t0 = time.time(); rows, y, meta = M.load(lambda g: g['src'] in ('ladder', 'online'))
    dates = sorted({d for _, d, *_ in EVENTS} | {TARGET[1]}); M.say(f"regional meta: predictor fits at {len(dates)} cutoffs")
    for k, d in enumerate(dates, 1):
        model_at(d, rows, y, meta); M.say(f"  score (regional meta fits): {k}/{len(dates)} fits, {int((time.time() - t0) / 60)} min")
    M.say("regional meta fits finished")

def strength(m, field, sheets_by_key, extra=()):
    """z (logit of the Bo3 win share against `field` = [(sheet, weight)]) for each six key in sheets_by_key (set details averaged),
    and for each sheet in `extra` on its own"""
    fk = collections.defaultdict(list); fw = collections.Counter()
    for s, w in field: fk[s.key].append(s.team); fw[s.key] += w
    keys = list(fk); x = np.array([fw[k] for k in keys]); x /= x.sum()
    FP = M.Pool(m, [fk[k][:40] for k in keys])
    ks = list(sheets_by_key); AP = M.Pool(m, [sheets_by_key[k][:40] for k in ks])
    p = np.clip(BO3(1 / (1 + np.exp(-AP.cross(FP)))) @ x, 1e-4, 1 - 1e-4); z = dict(zip(ks, np.log(p / (1 - p))))
    ze = []
    if extra:
        EP = M.Pool(m, [[s.team] for s in extra]); q = np.clip(BO3(1 / (1 + np.exp(-EP.cross(FP)))) @ x, 1e-4, 1 - 1e-4); ze = list(np.log(q / (1 - q)))
    return z, ze

def logit_slope(zs, ys, groups):
    """slope b of P(Day 2) = sigmoid(a_event + b z), Newton steps (tiny ridge)"""
    G = sorted(set(groups)); gi = {g: i for i, g in enumerate(G)}; n = len(G)
    X = np.zeros((len(zs), n + 1)); X[np.arange(len(zs)), [gi[g] for g in groups]] = 1; X[:, n] = zs; y = np.asarray(ys, float); w = np.zeros(n + 1)
    for _ in range(50):
        p = 1 / (1 + np.exp(-(X @ w))); g = X.T @ (y - p) - 1e-3 * w; H = X.T @ (X * (p * (1 - p))[:, None]) + 1e-3 * np.eye(n + 1)
        st = np.linalg.solve(H, g); w += st
        if np.abs(st).max() < 1e-8: break
    se = float(np.sqrt(np.linalg.inv(H)[n, n])); return float(w[n]), se

def d2_pred(pool, z, b, frac):
    """Day 2 shares: each pool sheet weighted by sigmoid(a + b z), a set so the pool's mean chance is `frac`"""
    zz = np.array([z.get(s.key, 0.0) for s, _ in pool]); w = np.array([w for _, w in pool]); w = w / w.sum()
    lo, hi = -20.0, 20.0
    for _ in range(60):
        a = (lo + hi) / 2; m = w @ (1 / (1 + np.exp(-(a + b * zz)))); lo, hi = (a, hi) if m < frac else (lo, a)
    q = w / (1 + np.exp(-(a + b * zz))); return shares([(s, qi) for (s, _), qi in zip(pool, q)])

def conv_ratios(prior_events):
    """per forme and archetype: (Day 2 count + SHRINK) / (expected Day 2 count at Day 1 share + SHRINK), over the earlier events"""
    A, E = collections.Counter(), collections.Counter()
    for e in prior_events:
        sh = e['sheets']; d2 = [s for s in sh if s.day2]
        if not d2: continue
        f1, a1 = shares([(s, 1) for s in sh]); f2, a2 = shares([(s, 1) for s in d2])
        for u1, u2, tag in ((f1, f2, 'f'), (a1, a2, 'a')):
            for k in set(u1) | set(u2): A[(tag, k)] += len(d2) * u2.get(k, 0); E[(tag, k)] += len(d2) * u1.get(k, 0)
    return {k: (A[k] + SHRINK) / (E[k] + SHRINK) for k in set(A) | set(E)}

def apply_conv(fu, au, r):
    f = {k: v * r.get(('f', k), 1.0) for k, v in fu.items()}; a = {k: v * r.get(('a', k), 1.0) for k, v in au.items()}
    tot = sum(a.values()) or 1; return f, {k: v / tot for k, v in a.items()}

def pairs(pred, real, n):
    return [(pred.get(f, 0), real.get(f, 0), n) for f in set(pred) | set(real) if pred.get(f, 0) >= MIN_F or real.get(f, 0) >= MIN_F]

BINS = (0.0, 0.05, 0.15, 0.30, 1.01)
def bands(pr):
    """by forecast share: rms error, and the forecast's own variance with each event's sampling noise (p(1-p)/n) taken out"""
    out = []
    for lo, hi in zip(BINS, BINS[1:]):
        e = [(r - p, p * (1 - p) / n) for p, r, n in pr if lo <= p < hi]
        if e: out.append(dict(lo=lo, hi=min(hi, 1.0), n=len(e), rms=float(np.sqrt(np.mean([d * d for d, _ in e]))), bias=float(np.mean([d for d, _ in e])),
                              model=float(max(0.0, np.mean([d * d - v for d, v in e])))))
    return out

def band_of(J, day, kind, p, n):
    """typical error at share p for an event with n teams (Day 1) or n Day 2 teams: the forecast's own variance plus sampling noise"""
    b = next((b for b in J['bands'][day][kind] if b['lo'] <= p < b['hi'] + 1e-9), J['bands'][day][kind][-1])
    return float(np.sqrt(b['model'] + p * (1 - p) / n))

ATTEND, D2_FRAC = 1000, 0.1445     # Stuttgart players (guess: 2025's 661 times the ~1.5 of the 2026 European M-C regionals over 2025's), and X-2 after 8 rounds

def report(J):
    T = J['target']; m2 = J['bands']['day2_method']; d1, d2 = T['day1'], T['day2'][m2]; n2 = ATTEND * D2_FRAC
    L_ = [f"Stuttgart (Nov 28-29) meta forecast, from data before {T['cutoff']} (nothing from the event read)",
          f"Day 1: blend of {', '.join(f'{s} {v:.0%}' for s, v in T['weights'].items() if v)}; Day 2: '{m2}' way; ± = typical error at that share (the backtest's forecast error plus sampling noise at this event's size)",
          f"Counts: Day 2 of about {n2:.0f} players (about {ATTEND} players at 14.45% making X-2)", '', 'Archetypes            Day 1          Day 2      (Day 2 count)']
    for a in sorted(set(d1['arch']) | set(d2['arch']), key=lambda a: -d1['arch'].get(a, 0)):
        p1, p2 = d1['arch'].get(a, 0), d2['arch'].get(a, 0)
        L_.append(f"  {a:16s} {100 * p1:5.1f}% ±{100 * band_of(J, 'day1', 'a', p1, ATTEND):3.1f}   {100 * p2:5.1f}% ±{100 * band_of(J, 'day2', 'a', p2, n2):3.1f}   ({p2 * n2:.0f})")
    L_ += ['', 'Pokemon (share of teams)  Day 1          Day 2      (Day 2 count)']
    for f in sorted(d1['formes'], key=lambda f: -d1['formes'][f])[:40]:
        p1, p2 = d1['formes'][f], d2['formes'].get(f, 0)
        L_.append(f"  {f:22s} {100 * p1:5.1f}% ±{100 * band_of(J, 'day1', 'f', p1, ATTEND):3.1f}   {100 * p2:5.1f}% ±{100 * band_of(J, 'day2', 'f', p2, n2):3.1f}   ({p2 * n2:.0f})")
    open(OUT.replace('.json', '.txt'), 'w').write('\n'.join(L_) + '\n')

def mixd(x, y): return {k: (x.get(k, 0) + y.get(k, 0)) / 2 for k in set(x) | set(y)}

def main():
    t0 = time.time()
    rows, y, meta = M.load(lambda g: g['src'] in ('ladder', 'online'))
    EV = load_events(); ON = load_online(); LAD = load_ladder(rows, meta)
    M.say(f"regional meta: {len(EV)} M-C in-person events with sheets ({', '.join(f'{k} {len(v['sheets'])}' for k, v in EV.items())});"
          f" {len(ON)} online sheets, {len(LAD)} ladder sheets")
    cases = [(ev, EV[ev]['d0'], EV[ev]['region']) for ev, *_ in EVENTS if ev in EV] + [TARGET]
    per = {}
    for k, (ev, d0, rg) in enumerate(cases, 1):
        c = cutoff(d0); src = sources(c, rg, EV, ON, LAD)
        us = {s: shares(v) for s, v in src.items()}
        m = model_at(d0, rows, y, meta)
        ref = src.get('online', []) + src.get('ladder', [])          # the expected field for team strength: online + ladder, half each
        if 'online' in src and 'ladder' in src: ref = [(s, w / 2) for s, w in ref]
        allk = collections.defaultdict(list)
        for v in src.values():
            for s, _ in v:
                if len(allk[s.key]) < 40: allk[s.key].append(s.team)
        real = EV[ev]['sheets'] if ev in EV else []
        z, zr = strength(m, ref, allk, real)
        per[ev] = dict(d0=d0, region=rg, src=src, us=us, z=z, zr=zr, real=real)
        M.say(f"  score (regional meta, strengths): {k}/{len(cases)} fits, {int((time.time() - t0) / 60)} min   ({ev}: sources {', '.join(f'{s} {len({x.p for x, _ in v})}' for s, v in src.items())})")
    evs = [ev for ev, *_ in EVENTS if ev in EV]
    real1 = {ev: shares([(s, 1) for s in per[ev]['real']]) for ev in evs}
    real2 = {ev: shares([(s, 1) for s in per[ev]['real'] if s.day2]) for ev in evs}
    # Day 1: blend weights, leave one event out
    W = list(grid(len(SOURCES))); Wm = np.array([[w[s] for s in SOURCES] for w in W])
    L_all = np.zeros((len(W), len(evs)))                              # (weights, events): mean abs error over formes at 2%+
    for j, ev in enumerate(evs):
        us = per[ev]['us']; real = real1[ev][0]; F = sorted(set(real).union(*[u[0] for u in us.values()]))
        U = np.array([[us[s][0].get(f, 0.0) if s in us else 0.0 for f in F] for s in SOURCES]); r = np.array([real.get(f, 0.0) for f in F])
        eff = Wm * np.array([s in us for s in SOURCES], float); tot = eff.sum(1); ok = tot > 0
        pred = eff @ U / np.where(ok, tot, 1)[:, None]; mask = (pred >= MIN_F) | (r >= MIN_F)[None, :]
        L_all[:, j] = np.where(ok, (np.abs(pred - r) * mask).sum(1) / np.maximum(1, mask.sum(1)), 1.0)
    J = dict(events={ev: dict(d0=per[ev]['d0'], players=EV[ev]['players'], sheets=len(per[ev]['real']), day2=EV[ev]['day2']) for ev in evs})
    loo = {}
    for i, ev in enumerate(evs):
        others = [j for j in range(len(evs)) if j != i]; best = int(np.argmin(L_all[:, others].mean(1))); loo[ev] = W[best]
    w_all = W[int(np.argmin(L_all.mean(1)))]
    def d1_of(ev, w):
        return (blend({s: u[0] for s, u in per[ev]['us'].items()}, w), blend({s: u[1] for s, u in per[ev]['us'].items()}, w))
    rep = {}
    singles = {s: {x: float(s == x) for x in SOURCES} for s in SOURCES}
    M.say("  Day 1 backtest (leave one event out): mean abs error over Pokemon at 2%+, points | archetype distance, points")
    pairs1 = dict(f=[], a=[])
    for nm, getw in [('blend (LOO)', lambda ev: loo[ev])] + [(s, lambda ev, s=s: singles[s]) for s in SOURCES]:
        e1, ea = [], []
        for ev in evs:
            if not any(getw(ev).get(s) for s in per[ev]['us']): continue
            fu, au = d1_of(ev, getw(ev)); e1.append(mae(fu, real1[ev][0])); ea.append(tv(au, real1[ev][1]))
            if nm == 'blend (LOO)': n1 = len(per[ev]['real']); pairs1['f'] += pairs(fu, real1[ev][0], n1); pairs1['a'] += pairs(au, real1[ev][1], n1)
        rep[nm] = dict(n=len(e1), mae=float(np.mean(e1)), arch=float(np.mean(ea)))
        M.say(f"    {nm:14s} {len(e1):2d} events: Pokemon {100 * np.mean(e1):.2f} | archetypes {100 * np.mean(ea):.1f}")
    M.say("    per event, each source alone (Pokemon error, points): " + '; '.join(
        f"{ev} " + ' '.join(f"{s.replace('events', 'ev').replace('online', 'on')} {100 * mae(per[ev]['us'][s][0], real1[ev][0]):.1f}" for s in SOURCES if s in per[ev]['us']) for ev in evs))
    # same-weights per-event errors
    per_ev = {ev: dict(mae=mae(d1_of(ev, loo[ev])[0], real1[ev][0]), arch=tv(d1_of(ev, loo[ev])[1], real1[ev][1])) for ev in evs}
    M.say("    per event (blend, LOO): " + ', '.join(f"{ev} {100 * v['mae']:.1f}/{100 * v['arch']:.0f}" for ev, v in per_ev.items()))
    J['day1'] = dict(methods=rep, per_event=per_ev, weights_all=w_all, weights_loo=loo)
    M.say(f"    weights fitted on all ten: " + ', '.join(f"{s} {v:.1f}" for s, v in w_all.items() if v))
    # Day 2
    M.say("  Day 2 backtest (from each event's Day 1 forecast; slope and conversions from earlier events only): Pokemon at 2%+ | archetypes")
    d2rep = collections.defaultdict(lambda: ([], [])); slopes = {}; pairs2 = collections.defaultdict(lambda: dict(f=[], a=[]))
    def d2_all(ev, w, prior):
        fu, au = d1_of(ev, w); out = dict(same=(fu, au))
        r = conv_ratios([EV[p] for p in prior]); out['conv'] = apply_conv(fu, au, r)
        zs = [z for p in prior for z in per[p]['zr']]; ys = [s.day2 for p in prior for s in per[p]['real']]; gs = [p for p in prior for s in per[p]['real']]
        if prior and len(set(ys)) > 1:
            b, se = logit_slope(zs, ys, gs); slopes[ev] = (b, se)
            pool = [(s, w[k] * x) for k, v in per[ev]['src'].items() if w.get(k) for s, x in v]
            frac = np.mean([EV[p]['day2'] / max(1, EV[p]['players']) for p in prior])
            out['pred'] = d2_pred(pool, per[ev]['z'], b, frac)
            out['mix'] = (mixd(out['conv'][0], out['pred'][0]), mixd(out['conv'][1], out['pred'][1]))
        return out
    for ev in evs:
        prior = [p for p in evs if cutoff(EV[p]['d0']) < cutoff(per[ev]['d0'])]
        o = d2_all(ev, loo[ev], prior)
        if 'pred' not in o: continue
        for nm, (fu, au) in o.items():
            d2rep[nm][0].append(mae(fu, real2[ev][0])); d2rep[nm][1].append(tv(au, real2[ev][1]))
            n2 = sum(s.day2 for s in per[ev]['real']); pairs2[nm]['f'] += pairs(fu, real2[ev][0], n2); pairs2[nm]['a'] += pairs(au, real2[ev][1], n2)
        d2rep['oracle Day 1 (the real Day 1 as Day 2)'][0].append(mae(real1[ev][0], real2[ev][0])); d2rep['oracle Day 1 (the real Day 1 as Day 2)'][1].append(tv(real1[ev][1], real2[ev][1]))
    J['day2'] = {}
    for nm, (a, b) in d2rep.items():
        J['day2'][nm] = dict(n=len(a), mae=float(np.mean(a)), arch=float(np.mean(b)))
        M.say(f"    {nm:40s} {len(a):2d} events: Pokemon {100 * np.mean(a):.2f} | archetypes {100 * np.mean(b):.1f}")
    M.say("    Day 2 slope by target (per unit of z, from earlier events): " + ', '.join(f"{ev} {b:.2f}±{se:.2f}" for ev, (b, se) in slopes.items()))
    best2 = min((nm for nm in J['day2'] if not nm.startswith('oracle')), key=lambda nm: J['day2'][nm]['mae'])
    J['bands'] = dict(day1=dict(f=bands(pairs1['f']), a=bands(pairs1['a'])), day2=dict(f=bands(pairs2[best2]['f']), a=bands(pairs2[best2]['a'])), day2_method=best2)
    M.say(f"    Day 2 way used for Stuttgart: {best2}; typical errors (rms, points) by forecast share: Day 1 " +
          ', '.join(f"{b['lo']:.0%}-{b['hi']:.0%} ±{100 * b['rms']:.1f} (own {100 * np.sqrt(b['model']):.1f}, bias {100 * b['bias']:+.1f}, n {b['n']})" for b in J['bands']['day1']['f']) + ' | Day 2 ' +
          ', '.join(f"{b['lo']:.0%}-{b['hi']:.0%} ±{100 * b['rms']:.1f} (own {100 * np.sqrt(b['model']):.1f}, bias {100 * b['bias']:+.1f}, n {b['n']})" for b in J['bands']['day2']['f']))
    # Stuttgart
    ev, d0, rg = TARGET
    o = d2_all(ev, w_all, evs)
    fu, au = o['same']
    J['target'] = dict(event=ev, d0=d0, cutoff=time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(cutoff(d0))), weights=w_all,
                       sources={s: len({x.p for x, _ in v}) for s, v in per[ev]['src'].items()}, day2_slope=slopes.get(ev),
                       day1=dict(formes=fu, arch=au), day2={nm: dict(formes=f, arch=a) for nm, (f, a) in o.items()},
                       source_shares={s: dict(formes=u[0], arch=u[1]) for s, u in per[ev]['us'].items()})
    json.dump(J, open(OUT, 'w'), indent=1, default=float)
    report(J)
    M.say(f"regional meta finished ({int((time.time() - t0) / 60)} min)")

def real_counts(path):
    """real Day 1 and Day 2 shares from team counts (stuttgart_counts.json: 'species' or 'species|Mega Stone' = all,day2), checked against
    six per team"""
    C = json.load(open(path)); f1, f2 = collections.Counter(), collections.Counter()
    for part in C['f'].split(';'):
        k, v = part.rsplit('=', 1); a, b = map(int, v.split(',')); sp, _, item = k.partition('|')
        fm = L.battle_forme(L.species_name(sp), item); f1[fm] += a; f2[fm] += b
    n1, n2 = C['n1'], C['n2']
    assert sum(f1.values()) == 6 * n1 and sum(f2.values()) == 6 * n2, (sum(f1.values()), sum(f2.values()))
    assert sum(a for a, _ in C['a'].values()) == n1 and sum(b for _, b in C['a'].values()) == n2
    return (({k: v / n1 for k, v in f1.items()}, {k: a / n1 for k, (a, _) in C['a'].items()}),
            ({k: v / n2 for k, v in f2.items() if v}, {k: b / n2 for k, (_, b) in C['a'].items() if b}), C)

def score(dry=None, out=OUT.replace('.json', '_score')):
    """the stored Stuttgart forecast (regional_meta.json) against the real field (regionals/stuttgart_*.json, wait_stuttgart.py);
    dry: score against that earlier event's field instead (a test of this code only)"""
    M.LOG = os.path.join(M.HERE, 'stuttgart_score.log')
    J = json.load(open(OUT)); T = J['target']; m2 = J['bands']['day2_method']
    if dry: e = load_events()[dry]
    else: e = load_events((('stuttgart_pairings.json', ('stuttgart_sets.json',)),), [TARGET]).get(T['event'])
    if e and e['sheets']:
        sh = e['sheets']; d2 = [s for s in sh if s.day2]; n1, n2 = len(sh), len(d2)
        (r1f, r1a), (r2f, r2a) = shares([(s, 1) for s in sh]), shares([(s, 1) for s in d2])
        src = f"{e['structure'][0]} Day 1 rounds, {e['structure'][1]} Day 2 rounds, top {e['structure'][2]}"
    else:                                   # no sheets on Limitless yet: the counts made in the browser from pokemon-zone's standings
        (r1f, r1a), (r2f, r2a), C = real_counts(os.path.join(REG, 'stuttgart_counts.json')); n1, n2 = C['n1'], C['n2']
        e = dict(players=C['players'], day2=C['n2'], structure=None)
        src = "sheets counted from pokemon-zone's standings (Limitless had no team lists yet); Day 2 = 9+ games in the record"
    f1, a1 = T['day1']['formes'], T['day1']['arch']; f2, a2 = T['day2'][m2]['formes'], T['day2'][m2]['arch']
    n2_said = ATTEND * D2_FRAC
    def cover(day, kind, pred, real, n):
        ks = [k for k in set(pred) | set(real) if pred.get(k, 0) >= MIN_F or real.get(k, 0) >= MIN_F]
        return sum(abs(real.get(k, 0) - pred.get(k, 0)) <= band_of(J, day, kind, pred.get(k, 0), n) for k in ks), len(ks)
    R = dict(event=T['event'] if not dry else f'dry run on {dry}', players=e['players'], sheets=n1, day2_players=e['day2'], day2_sheets=n2,
             structure=e['structure'], day2_method=m2,
             day1=dict(forecast=dict(mae=mae(f1, r1f), arch=tv(a1, r1a)),
                       sources={k: dict(mae=mae(v['formes'], r1f), arch=tv(v['arch'], r1a)) for k, v in T['source_shares'].items()},
                       cover_f=cover('day1', 'f', f1, r1f, n1), cover_a=cover('day1', 'a', a1, r1a, n1)),
             day2=dict(methods={k: dict(mae=mae(v['formes'], r2f), arch=tv(v['arch'], r2a)) for k, v in T['day2'].items()},
                       oracle=dict(mae=mae(r1f, r2f), arch=tv(r1a, r2a)),
                       cover_f=cover('day2', 'f', f2, r2f, n2), cover_a=cover('day2', 'a', a2, r2a, n2)),
             real=dict(day1=dict(formes=r1f, arch=r1a), day2=dict(formes=r2f, arch=r2a)))
    bt1, bt2 = J['day1']['methods']['blend (LOO)'], J['day2'][m2]; pe = [v['mae'] for v in J['day1']['per_event'].values()]
    pt = lambda x: f"{100 * x:.1f}"
    L_ = [f"{R['event']} meta forecast, scored (forecast made blind from data before {T['cutoff']}, commit cec3ed9; this file only adds the real field)",
          f"Field: {e['players']} players (forecast assumed {ATTEND}), {n1} full sheets; Day 2: {e['day2']} players, {n2} sheets (forecast assumed about {n2_said:.0f}); {src}", '',
          f"Day 1 Pokemon error (mean abs over Pokemon at 2%+, points): forecast {pt(R['day1']['forecast']['mae'])}"
          f" (backtest {pt(bt1['mae'])}, events {pt(min(pe))}-{pt(max(pe))}); each source alone: " +
          ', '.join(f"{k} {pt(v['mae'])}" for k, v in sorted(R['day1']['sources'].items(), key=lambda kv: kv[1]['mae'])),
          f"Day 1 archetypes misplaced (of 100 teams): forecast {100 * R['day1']['forecast']['arch']:.0f} (backtest {100 * bt1['arch']:.0f}); each source alone: " +
          ', '.join(f"{k} {100 * v['arch']:.0f}" for k, v in sorted(R['day1']['sources'].items(), key=lambda kv: kv[1]['arch'])),
          f"Day 2 Pokemon error: '{m2}' (the way used) {pt(R['day2']['methods'][m2]['mae'])} (backtest {pt(bt2['mae'])}); " +
          ', '.join(f"{k} {pt(v['mae'])}" for k, v in R['day2']['methods'].items() if k != m2) + f"; the real Day 1 as Day 2 {pt(R['day2']['oracle']['mae'])}",
          f"Day 2 archetypes misplaced: '{m2}' {100 * R['day2']['methods'][m2]['arch']:.0f} (backtest {100 * bt2['arch']:.0f}); " +
          ', '.join(f"{k} {100 * v['arch']:.0f}" for k, v in R['day2']['methods'].items() if k != m2) + f"; the real Day 1 as Day 2 {100 * R['day2']['oracle']['arch']:.0f}",
          "Inside the ± band (one typical error, so about two thirds expected): Day 1 Pokemon {}/{}, archetypes {}/{}; Day 2 Pokemon {}/{}, archetypes {}/{}".format(
              *R['day1']['cover_f'], *R['day1']['cover_a'], *R['day2']['cover_f'], *R['day2']['cover_a']), '',
          'Archetypes          Day 1 said  real     Day 2 said  real   (Day 2 teams said / real)']
    for a in sorted(set(a1) | set(r1a), key=lambda a: -max(a1.get(a, 0), r1a.get(a, 0))):
        L_.append(f"  {a:16s}  {pt(a1.get(a, 0)):>5s}%  {pt(r1a.get(a, 0)):>5s}%     {pt(a2.get(a, 0)):>5s}%  {pt(r2a.get(a, 0)):>5s}%   ({a2.get(a, 0) * n2_said:.0f} / {r2a.get(a, 0) * n2:.0f})")
    L_ += ['', 'Pokemon (share of teams)  Day 1 said  real   miss     Day 2 said  real   (Day 2 teams said / real)']
    top = sorted(set(f1) | set(r1f), key=lambda f: -max(f1.get(f, 0), r1f.get(f, 0)))[:40]
    for f in top:
        L_.append(f"  {f:22s}  {pt(f1.get(f, 0)):>5s}%  {pt(r1f.get(f, 0)):>5s}%  {100 * (r1f.get(f, 0) - f1.get(f, 0)):+5.1f}     {pt(f2.get(f, 0)):>5s}%  {pt(r2f.get(f, 0)):>5s}%"
                  f"   ({f2.get(f, 0) * n2_said:.0f} / {r2f.get(f, 0) * n2:.0f})")
    miss = sorted(set(f1) | set(r1f), key=lambda f: -abs(r1f.get(f, 0) - f1.get(f, 0)))[:8]
    L_ += ['', 'Biggest Day 1 misses: ' + ', '.join(f"{f} {pt(f1.get(f, 0))} said, {pt(r1f.get(f, 0))} real" for f in miss)]
    open(out + '.txt', 'w').write('\n'.join(L_) + '\n'); json.dump(R, open(out + '.json', 'w'), indent=1, default=float)
    M.say(f"stuttgart score finished: Day 1 Pokemon error {pt(R['day1']['forecast']['mae'])} points, Day 2 {pt(R['day2']['methods'][m2]['mae'])} ({out}.txt)")

if __name__ == '__main__':
    if sys.argv[1:2] == ['fit']: fit_all()
    elif sys.argv[1:2] == ['score']: score(*sys.argv[2:4])
    else: main()
