"""Does a filtered ladder track in-person events better (the user, 2026-11-30, after the Stuttgart score)? At each of the eleven M-C
in-person events (the ten of regional_meta.py, and Stuttgart from regionals/stuttgart_counts.json) the ladder source (14 days before
the cutoff) is cut several ways and scored against the event's real Day 1 (mean abs error over Pokemon at 2%+, as regional_meta.py);
then each cut replaces the ladder in the Day 1 blend, weights refitted leaving each event out, over all eleven.
Cuts: all; Bo3 / Bo1 games; no bot sheets / human-vs-human games only (predictor/ladder_bots.json); the player's rating >= 1300 / 1500
(games with a rating only; many saved replays have none).
  teamsearch/bin/teamsearch-py predictor/ladder_check.py      -> predictor/ladder_check.json, lines in predictor/ladder_bots.log
"""
import os, sys, json, gzip, time, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import regional_meta as R
import model as M
M.LOG = os.path.join(M.HERE, 'ladder_bots.log')
OUT = os.path.join(M.HERE, 'ladder_check.json')
DAY = 86400

def ladder():
    """[(Sheet, fmt, bot label, rating)] for every M-C ladder side"""
    B = json.load(open(os.path.join(M.HERE, 'ladder_bots.json'))); out = []
    for l in gzip.open(os.path.join(M.HERE, 'games.jsonl.gz'), 'rt'):
        g = json.loads(l)
        if g['reg'] != 'M-C' or g['src'] != 'ladder' or not g['t']: continue
        lb = B.get(g['id'], [None, None]); bo = 'Bo3' if g['fmt'].endswith('bo3') else 'Bo1'
        for s, six, sets, r in ((0, g['six1'], g['sets1'], g['r1']), (1, g['six2'], g['sets2'], g['r2'])):
            if len(six) != 6: continue
            out.append((R.Sheet(g['p1'] if s == 0 else g['p2'], six, sets, g['t'], team=True), bo, lb[s], lb[1 - s], r))
    return out

CUTS = {'all': lambda bo, me, op, r: True,
        'Bo3': lambda bo, me, op, r: bo == 'Bo3',
        'Bo1': lambda bo, me, op, r: bo == 'Bo1',
        'no bots': lambda bo, me, op, r: me == 0,
        'human vs human': lambda bo, me, op, r: me == 0 and op == 0,
        'rated 1300+': lambda bo, me, op, r: r is not None and r >= 1300,
        'rated 1500+': lambda bo, me, op, r: r is not None and r >= 1500,
        'Bo3, no bots': lambda bo, me, op, r: bo == 'Bo3' and me == 0}

def main():
    t0 = time.time(); LAD = ladder(); EV = R.load_events(); ON = R.load_online()
    (s1f, s1a), _, C = R.real_counts(os.path.join(R.REG, 'stuttgart_counts.json'))
    evs = [(ev, EV[ev]['d0'], EV[ev]['region']) for ev, *_ in R.EVENTS if ev in EV] + [R.TARGET]
    real = {ev: (R.shares([(s, 1) for s in EV[ev]['sheets']])[0] if ev in EV else s1f) for ev, _, _ in evs}
    M.say(f"ladder check: {len(LAD)} ladder sheets, {len(evs)} events")
    J = dict(alone={}, window={}, blend={})
    per = collections.defaultdict(dict)                    # cut -> event -> {source: forme shares}
    for ev, d0, rg in evs:
        c = R.cutoff(d0); win = [x for x in LAD if c - 14 * DAY <= x[0].t < c]
        days = sorted({time.strftime('%m-%d', time.gmtime(x[0].t)) for x in win})
        J['window'][ev] = dict(sheets=len(win), days=len(days), first=days[0] if days else None, last=days[-1] if days else None,
                               bo1=sum(x[1] == 'Bo1' for x in win) / max(1, len(win)), bots=sum(bool(x[2]) for x in win) / max(1, len(win)),
                               rated=sum(x[4] is not None for x in win) / max(1, len(win)))
        base = R.sources(c, rg, EV, ON, [])
        for cut, keep in CUTS.items():
            lad = R.one_vote([x[0] for x in win if keep(*x[1:])])
            us = {k: R.shares(v)[0] for k, v in base.items()}
            if len({s.p for s, _ in lad}) >= 20: us['ladder'] = R.shares(lad)[0]
            per[cut][ev] = us
            if 'ladder' in us: J['alone'].setdefault(cut, {})[ev] = R.mae(us['ladder'], real[ev])
        M.say(f"  score (ladder check): {len(J['window'])}/{len(evs)} fits, {int((time.time() - t0) / 60)} min   ({ev}: ladder window {len(win)} sheets on {len(days)} days,"
              f" Bo1 {100 * J['window'][ev]['bo1']:.0f}%, bots {100 * J['window'][ev]['bots']:.0f}%)")
    W = list(R.grid(len(R.SOURCES))); Wm = np.array([[w[s] for s in R.SOURCES] for w in W]); names = [e for e, _, _ in evs]
    for cut in CUTS:
        L_all = np.zeros((len(W), len(names)))
        for j, ev in enumerate(names):
            us = per[cut][ev]; r = real[ev]; F = sorted(set(r).union(*us.values()))
            U = np.array([[us[s].get(f, 0.0) if s in us else 0.0 for f in F] for s in R.SOURCES]); rr = np.array([r.get(f, 0.0) for f in F])
            eff = Wm * np.array([s in us for s in R.SOURCES], float); tot = eff.sum(1); ok = tot > 0
            pred = eff @ U / np.where(ok, tot, 1)[:, None]; mask = (pred >= R.MIN_F) | (rr >= R.MIN_F)[None, :]
            L_all[:, j] = np.where(ok, (np.abs(pred - rr) * mask).sum(1) / np.maximum(1, mask.sum(1)), 1.0)
        loo = {}
        for i, ev in enumerate(names):
            o = [j for j in range(len(names)) if j != i]; b = int(np.argmin(L_all[:, o].mean(1))); loo[ev] = (float(L_all[b, i]), W[b]['ladder'])
        J['blend'][cut] = dict(mean=float(np.mean([v[0] for v in loo.values()])), per_event={k: v[0] for k, v in loo.items()},
                               ladder_weight={k: v[1] for k, v in loo.items()}, weights_all=W[int(np.argmin(L_all.mean(1)))])
    json.dump(J, open(OUT, 'w'), indent=1)
    pt = lambda x: f"{100 * x:.1f}"
    M.say("  the ladder alone, Day 1 error by event (points; '-' under 20 players): " + ' | '.join(
        f"{cut}: " + ' '.join(f"{ev[:4]} {pt(J['alone'][cut][ev]) if ev in J['alone'].get(cut, {}) else '-'}" for ev in names) for cut in CUTS))
    M.say("  the blend with that ladder, leaving each event out (mean of 11 / Stuttgart / ladder weight at Stuttgart): " + ', '.join(
        f"{cut} {pt(v['mean'])} / {pt(v['per_event']['Stuttgart'])} / {v['ladder_weight']['Stuttgart']:.1f}" for cut, v in J['blend'].items()))
    M.say(f"ladder check finished ({int((time.time() - t0) / 60)} min)")

if __name__ == '__main__': main()
