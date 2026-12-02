"""The back-row guess weighted by the engine (bot/position.py engine_back; the user, 2026-12-02: "working out commander is better (where
tatsu naturally makes sense), rather than an explicit flag"): fit beta in  weight = statistics (live.hyps) x exp(beta x logit(the player's
own value with that back row))  on M-C Bo3 replays, where open sheets show every set and the game shows the real back row.
  python backfit.py build <n player-games> [seed]   turn 1 of each game, for one player whose four all came in (and whose opponent's did):
        every back pair from the sheet members not leading, the opponent as the game showed it -> out/backfit/pos.jsonl, meta.json
  python backfit.py eval <pos> <out> <rolls> <threads> <mc|md>   the bot's engine and net, the one-turn search (staged) at that many rolls
  python backfit.py fit <meta> <eval>...   beta by log loss of the real back row: in sample, 5-fold held out, bootstrap, top-guess rate
2026-12-02, 900 player-games (seed 3) at 8 rolls, M-C rules: prior only 1.5981, prior x value 1.5755 held out (beta 1.15 .. 1.65 by
fold, 1.4 on all), gain +0.025 (bootstrap 5-95% +0.013 .. +0.040), top guess right 32.4% -> 33.9%; the value alone (no statistics)
1.7523 against uniform 1.7918. The statistics were built from these same replays, which favours them"""
import os, sys, json, math, random, itertools, collections
EV = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(EV); sys.path.insert(0, EV)
def build():
    import common as C, replay as R, live as LV, recorded as RC
    LV.evalbar_mode()
    orig = LV.hyps
    LV.hyps = lambda sd, state, six, sets, leads, topk=None: orig(sd, state, six, sets, leads, topk=10 ** 6)
    N = int(sys.argv[2]); rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    D = os.path.join(EV, 'out', 'backfit'); os.makedirs(D, exist_ok=True)
    games = list(C.games()); rnd.shuffle(games)
    specs = []; meta = {}; done = 0; skipped = 0
    for rid, log in games:
        if done >= N: break
        L = log.split('\n')
        for sd in rnd.sample(['p1', 'p2'], 2):
            if done >= N: break
            team = [l.split('|')[3].split(',')[0] for l in L if l.startswith(f'|poke|{sd}|')]
            order = list(dict.fromkeys(l.split('|')[3].split(',')[0].split('-Mega')[0] for l in L if l.startswith((f'|switch|{sd}', f'|drag|{sd}'))))
            if len(team) != 6 or len(order) != 4 or not set(order) <= set(team) or any(x.startswith('Zoroark') for x in team): continue
            other = 'p2' if sd == 'p1' else 'p1'
            if len(set(l.split('|')[3].split(',')[0].split('-Mega')[0] for l in L if l.startswith((f'|switch|{other}', f'|drag|{other}')))) != 4: continue
            try:
                pre = LV.Live.upto(log, 1); gp = R.parse(pre); full = R.parse(log)
                step = next(x for x in gp['steps'] if x['turn'] == 1); later = next(x for x in full['steps'] if x['turn'] == 1)
                st = json.loads(json.dumps(step['state'])); st[other] = later['state'][other]
                step = {**step, 'state': st, 'acts': {}}
                six, sets, dropped = LV.sets_for(full, log, True)
                leads = {s: [m['sp'] for m in st[s]['mons']][:2] for s in ('p1', 'p2')}
                sp, H = LV.specs_for(f'bf{rid[-10:]}{sd}', gp, step, six, sets, leads, None, pre)
            except Exception as e:
                skipped += 1; continue
            if not sp or len(H[sd][0]) < 2: skipped += 1; continue
            hy = H[sd][0]; back = sorted(order[2:])
            # specs_for names hypotheses h{i}{j}: i over p1's, j over p2's; the other side has one
            for w, x in sp:
                k = int(x['name'].rsplit(' h', 1)[1][0 if sd == 'p1' else 1])
                combo = sorted(hy[k][1])
                meta[x['name'] + ' p1'] = {'pg': f'{rid}:{sd}', 'side': sd, 'w': w, 'prior': hy[k][0], 'pair': combo, 'actual': combo == back}
                specs.append((w, x))
            done += 1
    LV.positions(specs, os.path.join(D, 'pos.jsonl'))
    json.dump(meta, open(os.path.join(D, 'meta.json'), 'w'))
    print(done, 'player-games,', len(specs), 'positions,', skipped, 'skipped')
def evaluate():
    import engine as EN
    pos, out, seeds, thr, rules = sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
    B = os.path.join(M, 'bot', 'value')
    env = {'CHAMP_BIN': os.path.join(M, 'native', 'champ', 'bin', 'champ-bot-2026-12-02b'), 'EG_VNET': os.path.join(B, 'vnet_h64_search_acc.json'),
           'RACE_PRIO': '1', 'FEATS22': '1', 'CHAMP_DATA': 'engine_data_full.json', 'CALC_DATA': '../native/champions_data_full.json', 'EG_MEGA_TIE': '0',
           'VNET_PERISH': '1', 'VNET_PROGRESS': '1', 'PERISH_DOOM': '1', 'TR_HEAD': os.path.join(B, 'trhead_v41.json')}
    if rules == 'md': env.update(BALANCE_DEC2='1', TOXIC_BOOST='2')
    for k in ('BALANCE_DEC2', 'TOXIC_BOOST'): os.environ.pop(k, None)
    os.environ['EVAL_TITLE'] = os.environ.get('EVAL_TITLE') or f'Back-row fit: {os.path.basename(pos)} at {seeds} rolls'
    if os.path.exists(out) and os.environ.get('FRESH'): os.remove(out)
    EN.run(pos, out, thr, seeds, 1, extra=env, nice=19)
def fit():
    M = json.load(open(sys.argv[2])); V = {}
    for f in sys.argv[3:]:
        for l in open(f):
            r = json.loads(l); V[r['name']] = r['value']
    lg = lambda p: math.log(max(p, 1e-4) / max(1 - p, 1e-4))
    G = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0.0, None, None]))
    for n, m in M.items():
        if n not in V: continue
        v = V[n] if m['side'] == 'p1' else 1 - V[n]
        c = G[m['pg']][tuple(m['pair'])]; w = m.get('w', 1.0)
        c[0] += w * v; c[1] += w; c[2] = m['prior']; c[3] = m['actual']
    rows = []
    for pg, P in G.items():
        L = [(c[2], lg(c[0] / c[1]), c[3]) for c in P.values()]
        if sum(a for _, _, a in L) != 1 or len(L) < 2: continue
        rows.append((pg, L))
    def nll(rs, b, prior=True):
        s = 0
        for _, L in rs:
            z = [(math.log(p) if prior else 0) + b * x for p, x, _ in L]; mx = max(z)
            lz = mx + math.log(sum(math.exp(t - mx) for t in z))
            s -= next(t for t, (_, _, a) in zip(z, L) if a) - lz
        return s / len(rs)
    def best(rs, prior=True):
        bs = [i / 20 for i in range(-20, 81)]
        return min(bs, key=lambda b: nll(rs, b, prior))
    print(len(rows), 'player-games;', 'pairs per game', collections.Counter(len(L) for _, L in rows))
    b = best(rows); print(f'in-sample: prior only {nll(rows, 0):.4f}  best β {b}  {nll(rows, b):.4f}  value only (uniform prior) β {best(rows, False)} {nll(rows, best(rows, False), False):.4f}  uniform {nll(rows, 0, False):.4f}')
    # 5-fold by player-game
    rnd = random.Random(7); idx = list(range(len(rows))); rnd.shuffle(idx); K = 5; tot0 = tot1 = 0; bsel = []
    for k in range(K):
        te = [rows[i] for i in idx[k::K]]; tr = [rows[i] for j, i in enumerate(idx) if j % K != k]
        bb = best(tr); bsel.append(bb); tot0 += nll(te, 0) * len(te); tot1 += nll(te, bb) * len(te)
    print(f'held-out (5-fold): prior only {tot0 / len(rows):.4f}  prior x value {tot1 / len(rows):.4f}  βs {bsel}')
    # bootstrap the in-sample gain
    gs = []
    for _ in range(200):
        bsmp = [rows[rnd.randrange(len(rows))] for _ in rows]; gs.append(nll(bsmp, 0) - nll(bsmp, b))
    gs.sort(); print(f'gain at β={b}: {nll(rows,0)-nll(rows,b):.4f}  bootstrap 5-95% {gs[10]:.4f} .. {gs[190]:.4f}')
    top = lambda rs, bb: sum(max(L, key=lambda t: math.log(t[0]) + bb * t[1])[2] for _, L in rs) / len(rs)
    print(f'top guess right: prior {top(rows, 0):.3f}  prior x value {top(rows, b):.3f}')
if __name__ == '__main__':
    {'build': build, 'eval': evaluate, 'fit': fit}[sys.argv[1]]()
