"""The matchup predictor on M-D (the user, 2026-12-13: "go with option 1, rerun the predictor"; the Singapore wait lifted for lack of
event results). Three readings, after parse_games.py has picked up the M-D ladder replays and online tournaments:
  holdout   does it predict M-D games at all? Fit on everything up to a cut day, test on the M-D games after it (ladder Bo3,
            ladder Bo1, online) from the two sheets alone (no player or rating terms), against a coin flip; and the same with no M-D game in the fit (what M-C alone carries over)
  forecast  where M-D usage goes (meta.py's reading: the ladder Bo3 pool, 5 replicator steps on the predictor's win chances):
            usage seen so far, seen + the pool's shift, and the online-tournament usage beside them
  ours      our M-D sixes (the Raichu-Y + Basculegion sheet's six, the sure-hit Charizard-Y six of backtest/md_ladder_test.py)
            scored against the online-tournament field and the ladder Bo3 field, mean ± sd over bootstrap refits, with where
            that falls among the seen sixes (scored out of sample, as best.py)
  swaps     every one-Pokemon swap of the Raichu-Y six (best.py's rules: each top species' most common recent set, item clause,
            at most two Mega Stones, a species real sheets pair with 3+ of the kept five; Floette-Eternal left out, the user can't
            get it), scored against the online-tournament field as the change from the six as it is, mean ± sd over refits
  teamsearch/bin/teamsearch-py predictor/md_rerun.py [holdout|forecast|ours|swaps|all] [cut=2026-12-10]
      -> predictor/md_rerun.json and md_rerun.txt, lines in predictor.log
"""
import os, sys, json, time, random, collections
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model as M, meta as X, best as B
L = X.L
OUT = os.path.join(M.HERE, 'md_rerun.json'); TXT = os.path.join(M.HERE, 'md_rerun.txt')
REG = 'M-D'; START = '2026-12-02'; BOOT = int(os.environ.get('TS_BEST_BOOT', 8))
ROOT = M.ROOT

def our_sixes():
    t = json.load(open(os.path.join(ROOT, 'sheets', 'raichu-basculegion', 'team.json')))
    rd = {}
    src = open(os.path.join(ROOT, 'teamsearch', 'backtest', 'md_ladder_test.py')).read()
    block = src[src.index('SETS = {'):src.index('}\n', src.index('SETS = {')) + 2]
    S = lambda species, item, ability, nature, evs, moves: dict(species=species, item=item, ability=ability, nature=nature, moves=moves)
    exec(block, {'S': S}, rd)
    cz = [rd['SETS'][k] for k in ('rd/Charizard-Y', 'rd/Gholdengo', 'rd/Whimsicott', 'rd/Regidrago-acc', 'rd/Rillaboom-acc', 'rd/Sneasler-acc')]
    return {'Raichu-Y + Basculegion (the sheet)': [dict(species=s['species'], item=s['item'], ability=s['ability'], nature=s['nature'], moves=s['moves']) for s in t.values()],
            'Charizard-Y sure-hit (Gholdengo)': cz}

def holdout(rows, y, meta, lam, cut, J, txt):
    use = B.USE
    days = [X.day(g['t']) for g in meta]
    test = [i for i, g in enumerate(meta) if g['reg'] == REG and days[i] > cut]
    parts = {'ladder Bo3': [i for i in test if meta[i]['src'] == 'ladder' and meta[i]['fmt'].endswith('bo3')],
             'ladder Bo1': [i for i in test if meta[i]['src'] == 'ladder' and not meta[i]['fmt'].endswith('bo3')],
             'online': [i for i in test if meta[i]['src'] == 'online']}
    fits = {f'everything to {cut} (M-D included)': [i for i in range(len(meta)) if days[i] <= cut],
            'no M-D game (M-B and M-C only)': [i for i in range(len(meta)) if meta[i]['reg'] != REG and days[i] <= cut]}
    J['holdout'] = dict(cut=cut, md_fit_games=sum(1 for i in fits[f'everything to {cut} (M-D included)'] if meta[i]['reg'] == REG), res={})
    txt.append(f"Holdout: M-D games after {cut}; log loss (coin flip 0.6931) / favourite won; {J['holdout']['md_fit_games']} M-D games in the first fit")
    for fname, fi in fits.items():
        m = M.Model(lam, use=use).fit([rows[i] for i in fi], y[fi]); J['holdout']['res'][fname] = {}
        line = f"  fit on {fname} ({len(fi)} games):"
        for pname, pi in parts.items():
            if not pi: continue
            z = m.logit([(rows[i][0], rows[i][1], None, None, rows[i][4]) for i in pi])       # the two sheets only: no player, no rating
            ll = M.logloss(z, y[pi]); acc = float(np.mean((z > 0) == (y[pi] > 0.5)))
            J['holdout']['res'][fname][pname] = dict(n=len(pi), logloss=ll, acc=acc)
            line += f"  {pname} {len(pi)}: {ll:.4f} / {100 * acc:.1f}%"
        txt.append(line); M.say('md ' + line.strip())

def forecast(rows, y, meta, lam, J, txt):
    last = max(X.day(g['t']) for g in meta if g['reg'] == REG)
    r = X.predict(rows, y, meta, REG, START, last, lam)
    seen, shift, pool = r['seen'], r['pred'][X.CHOSEN]['shift'], r['pred'][X.CHOSEN]['pool']
    on, n_on = X.usage([(p, f) for p, _, _, f in X.sides(meta, rows, REG, START, last, 'online')])
    J['forecast'] = dict(data_to=last, fit_games=r['fit_games'], ladder_sheets=r['sheets'], pool=r['pool'], cover=r['cover'], online_players=n_on,
                         formes={f: dict(seen=seen.get(f, 0), forecast=shift.get(f, 0), online=on.get(f, 0)) for f in set(seen) | set(shift) | set(on)})
    txt.append(f"\nMeta forecast ({START} to {last}): ladder Bo3 pool of {r['pool']} sixes seen by 2+ players ({100 * r['cover']:.0f}% of the votes),"
               f" {X.CHOSEN} replicator steps on the predictor (fitted on {r['fit_games']} games); online tournaments: {n_on} players")
    txt.append(f"  {'forme':24s} {'ladder now':>10s} {'forecast':>9s} {'change':>7s} {'online':>7s}")
    fs = sorted((f for f in J['forecast']['formes'] if max(seen.get(f, 0), shift.get(f, 0), on.get(f, 0)) >= 0.04), key=lambda f: -shift.get(f, 0))
    for f in fs:
        a, b, c = seen.get(f, 0), shift.get(f, 0), on.get(f, 0)
        txt.append(f"  {f:24s} {100 * a:9.1f}% {100 * b:8.1f}% {100 * (b - a):+6.1f} {100 * c:6.1f}%")
    mv = sorted(J['forecast']['formes'].items(), key=lambda kv: -abs(kv[1]['forecast'] - kv[1]['seen']))[:8]
    M.say("md forecast: biggest moves " + ', '.join(f"{f} {100 * v['seen']:.0f}->{100 * v['forecast']:.0f}" for f, v in mv))

def ours(rows, y, meta, lam, J, txt):
    t0 = time.time(); use = B.USE
    last = max(X.day(g['t']) for g in meta if g['reg'] == REG)
    fields = {'online tournaments': (B.field(meta, rows, REG, START, last, 'online'), 1), 'ladder Bo3': (B.field(meta, rows, REG, START, last, 'ladder'), 0)}
    six = our_sixes(); names = list(six); teams = [[B.team_of(six[k])] for k in names]
    keys6 = {k: tuple(sorted(M.idf(s['species']) for s in six[k])) for k in names}
    own = [i for i, (A, Bt, *_) in enumerate(rows) if tuple(sorted(A.sp)) in keys6.values() or tuple(sorted(Bt.sp)) in keys6.values()]
    rec = {k: [0, 0] for k in names}
    for i in own:
        g = meta[i]
        if g['reg'] != REG: continue
        for T, w in ((rows[i][0], g['win']), (rows[i][1], 1 - g['win'])):
            for k in names:
                if tuple(sorted(T.sp)) == keys6[k]: rec[k][0] += w; rec[k][1] += 1
    keep = np.ones(len(rows), bool); keep[own] = False                      # our sixes scored by a model that never saw their games
    C = B.candidates(meta, rows, REG, START, last); ck = list(C)
    J['ours'] = dict(data_to=last, fields={n: dict(players=F['players'], sheets=F['sheets']) for n, (F, _) in fields.items()}, sixes={})
    seen_sc = {n: B.crossfit(rows, y, lam, use, ck, [C[k][0] for k in ck], F, ctx) for n, (F, ctx) in fields.items()}
    M.say(f"md ours: seen sixes scored out of sample ({len(ck)} seen by 2+ players), {int(time.time() - t0)} s")
    mid = [g.get('match') or g['id'] for g in meta]; grp = collections.defaultdict(list)
    for i, k in enumerate(mid):
        if keep[i]: grp[k].append(i)
    gk = list(grp); rng = random.Random(7); sc = {n: [] for n in fields}
    for b in range(BOOT + 1):
        idx = np.where(keep)[0] if b == 0 else [i for k in (gk[rng.randrange(len(gk))] for _ in range(len(gk))) for i in grp[k]]
        mb = M.Model(lam, use=use).fit([rows[i] for i in idx], y[idx])
        for n, (F, ctx) in fields.items(): sc[n].append(B.score(mb, teams, F, ctx))
        M.say(f"  md ours: {b + 1}/{BOOT + 1} fits, {int((time.time() - t0) / 60)} min")
    txt.append(f"\nOur sixes (data {START} to {last}; scored by models that never saw their games; mean ± sd over {BOOT} bootstrap refits;"
               f" rank among the sixes seen by 2+ players, also scored out of sample)")
    for j, k in enumerate(names):
        J['ours']['sixes'][k] = dict(sets=six[k], record=rec[k], fields={})
        txt.append(f"  {k}: {' / '.join(L.battle_forme(s['species'], s['item']) for s in six[k])}"
                   + (f"   real M-D record: {100 * rec[k][0] / rec[k][1]:.0f}% of {rec[k][1]} games" if rec[k][1] else '   never played in our M-D data'))
        for n, (F, ctx) in fields.items():
            v = np.array([s[j] for s in sc[n][1:]]); full = sc[n][0][j]; ss = seen_sc[n]
            rank = int(np.sum(ss > full)) + 1
            J['ours']['sixes'][k]['fields'][n] = dict(full=float(full), mean=float(v.mean()), sd=float(v.std()), rank=rank, of=len(ss),
                                                     seen_median=float(np.median(ss)), seen_best=float(ss.max()))
            txt.append(f"    vs the {n} field ({F['players']} players): {100 * v.mean():.1f}% ± {100 * v.std():.1f}; would rank {rank} of {len(ss)} seen sixes"
                       f" (best {100 * ss.max():.1f}%, median {100 * np.median(ss):.1f}%)")
    M.say(f"md ours done ({int((time.time() - t0) / 60)} min)")

def swaps(rows, y, meta, lam, J, txt, nboot=int(os.environ.get('TS_SWAP_BOOT', 4))):
    t0 = time.time(); use = B.USE
    last = max(X.day(g['t']) for g in meta if g['reg'] == REG)
    F = B.field(meta, rows, REG, START, last, 'online'); psets = B.recent_sets(meta, REG, START, last)
    use_sp = collections.Counter(M.idf(s['species']) for g in meta if g['reg'] == REG and X.bo3(g) for v in (g['sets1'], g['sets2']) for s in (v or []))
    top = [s for s, _ in use_sp.most_common(B.NSWAP) if s != 'floetteeternal']
    together = collections.Counter()
    for g in meta:
        if g['reg'] == REG and X.bo3(g):
            for v in (g['six1'], g['six2']):
                ids = sorted({M.idf(x) for x in v})
                for a in range(len(ids)):
                    for b in range(a + 1, len(ids)): together[(ids[a], ids[b])] += 1
    base = our_sixes()['Raichu-Y + Basculegion (the sheet)']
    cand = [(base, 'as is')] + B.swaps(base, psets, top, together)
    teams = [[B.team_of(c[0])] for c in cand]
    mid = [g.get('match') or g['id'] for g in meta]; grp = collections.defaultdict(list)
    for i, k in enumerate(mid): grp[k].append(i)
    gk = list(grp); rng = random.Random(11); D = []
    for b in range(nboot + 1):
        idx = np.arange(len(rows)) if b == 0 else [i for k in (gk[rng.randrange(len(gk))] for _ in range(len(gk))) for i in grp[k]]
        m = M.Model(lam, use=use).fit([rows[i] for i in idx], y[idx]); sc = B.score(m, teams, F, 1); D.append(sc - sc[0])
        M.say(f"  md swaps: {b + 1}/{nboot + 1} fits, {int((time.time() - t0) / 60)} min")
    D = np.array(D[1:]) if nboot else np.array(D); mu, sd = D.mean(0), D.std(0)
    J['swaps'] = [dict(swap=c[1], formes=[L.battle_forme(s['species'], s['item']) for s in c[0]], new_set=[s for s in c[0] if s not in base],
                       delta=float(mu[i]), sd=float(sd[i])) for i, c in enumerate(cand) if i]
    txt.append(f"\nOne-Pokemon swaps of the Raichu-Y six against the online-tournament field ({F['players']} players): change in predicted game win share,"
               f" mean ± sd over {nboot} refits; {len(cand) - 1} swaps")
    for r in sorted(J['swaps'], key=lambda r: -(r['delta'] - r['sd'])):
        ns = r['new_set'][0] if r['new_set'] else {}
        txt.append(f"  {100 * r['delta']:+5.1f} ± {100 * r['sd']:.1f}  {r['swap']:38s} ({ns.get('item', '')}: {', '.join(ns.get('moves', []))})")
    M.say(f"md swaps done ({int((time.time() - t0) / 60)} min)")

def main():
    a = sys.argv[1:]; what = a[0] if a else 'all'; cut = a[1] if len(a) > 1 else '2026-12-10'
    t0 = time.time()
    rows, y, meta = M.load(lambda g: g['src'] in ('ladder', 'online'))
    lam = B.lambdas(); J = json.load(open(OUT)) if os.path.exists(OUT) else {}; txt = []
    n = collections.Counter((g['src'], g['fmt'].endswith('bo3')) for g in meta if g['reg'] == REG)
    M.say(f"md rerun {what}: {len(meta)} games loaded; M-D: ladder Bo3 {n[('ladder', True)]}, ladder Bo1 {n[('ladder', False)]}, online {n[('online', False)] + n[('online', True)]}")
    if what in ('holdout', 'all'): holdout(rows, y, meta, lam, cut, J, txt)
    if what in ('forecast', 'all'): forecast(rows, y, meta, lam, J, txt)
    if what in ('ours', 'all'): ours(rows, y, meta, lam, J, txt)
    if what in ('swaps', 'all'): swaps(rows, y, meta, lam, J, txt)
    json.dump(J, open(OUT, 'w'), indent=1, default=float)
    open(TXT, 'a' if what != 'all' else 'w').write('\n'.join(txt) + '\n')
    M.say(f"md rerun {what} finished ({int((time.time() - t0) / 60)} min)")

if __name__ == '__main__': main()
