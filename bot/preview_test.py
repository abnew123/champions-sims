"""Self-play test of the engine-scored team preview (bot/preview_engine.py; 2026-12-15, the user: "yes, build it and test in self-play").

The bot's own recent pairings with open team sheets (as bot/real_starts.py: our pool team, their sheet with the bot's assumed spreads,
their real lead and back as it showed, an unseen back filled from the sheet), one per Bo3 match plus the open-sheet Bo1 games:
  arm A: our real four, the one the bot brought (sampled from the bring model's top six, or its sheet pick)
  arm B: the engine-scored pick (preview_engine.pick, mode br: the bring model's top K of ours scored against its top M of theirs, the
         pick with the best value against the model's weights for theirs), made from both sixes only, never their real four
Both arms play the same opposing four with the same luck (battle_starts.js SEED_PER_JOB with the job's seed_index; champ battle's turn
and planning seeds from their four), both sides on the bot's search (pssim/exact_bot.sh's settings) with champ-battle-v57 (the bot's
engine). A job where B picks the same lead pair and back pair as A is the same game: B - A = 0 there, and it isn't played again.
Only jobs where the bring model knows all twelve species are played (covered(): it was fitted on M-C, and 304 of the first 600 M-D
jobs have a species it lacks, mostly Heatran, the Regis and the Latis; preview_engine makes no pick there).
Reads only |player| (hashed) / |poke| / |showteam| / |switch| / |drag| / |request| / |turn| lines through rain_study.lines; never chat.
  .venv/bin/python3 bot/preview_test.py build [--n N] [--since ISO]   jobs from the logs -> pssim/results/preview_test/jobs.json
  .venv/bin/python3 bot/preview_test.py pick [threads]                 arm B's picks (resumable; progress card)
  .venv/bin/python3 bot/preview_test.py starts [A|B|AB]                 the arms' battle starts (A needs no picks)
  .venv/bin/python3 bot/preview_test.py report                         B - A, paired"""
import json, os, sys, re, collections, random, time, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'bot'), os.path.join(ROOT, 'evalbar')]
SP = os.path.join(ROOT, 'pssim', 'results', 'preview_test'); os.makedirs(SP, exist_ok=True)
JOBS, PICKS = os.path.join(SP, 'jobs.json'), os.path.join(SP, 'picks')
BIN = os.path.join(ROOT, 'native', 'champ', 'bin', 'battlesim-champ-preview')   # -> champ-battle-v57, the bot's engine
K, M, BUDGET = 10, 4, 10000
ENV = dict(RACE_TIES='avg', RACE='1', TRSYM='1', EG_MEGA_TIE='0', GRID_DIR=os.path.join(SP, 'grid'), CALC_DATA='../native/champions_data_full.json',
           RACE_PRIO='1', FEATS22='1', EG_VALUE='egvalue9_sym2.json', EG_VNET=os.path.join(ROOT, 'bot', 'value', 'vnet_h64_search_acc.json'),
           VNET_PERISH='1', VNET_PROGRESS='1', PERISH_DOOM='1', TR_HEAD=os.path.join(ROOT, 'bot', 'value', 'trhead_v41.json'), BALANCE_DEC2='1',
           TOXIC_BOOST='2', EG_LAST_PROTECT='0', EG_NO_DOUBLE_PROTECT='0', EVAL_SEEDS='32', EVAL_ADAPT='1', EVAL_DEPTH='2', EVAL_DEEP_K0='2')

def build(n=600, since='2026-12-02'):
    os.chdir(os.path.join(ROOT, 'bot'))
    import brain, rain_study as RS
    T = {}
    for f in ('teams.json', 'out/regional_pool.json', 'out/md_pool.json'):
        if os.path.exists(f):
            for t in json.load(open(f)): T.setdefault(t['name'], t)
    hist = os.path.join('out', 'md_pool_hist')
    if os.path.isdir(hist):   # earlier days' pools: a team may have rotated out since its game
        for f in sorted(os.listdir(hist)):
            try:
                for t in json.load(open(os.path.join(hist, f))): T.setdefault(t['name'], t)
            except Exception: pass
    G = [json.loads(l) for l in open('out/games.jsonl') if l.strip()]
    G = [g for g in G if 'regmd' in g.get('format', '') and g.get('when', '') >= since and g.get('won') is not None]
    seen = set(); J = []; skip = collections.Counter()
    for g in reversed(G):   # newest first
        if len(J) >= n: break
        key = g.get('match') if 'bo3' in g['format'] else g['room']
        if key in seen: continue
        me = g['side']; them = 'p2' if me == 'p1' else 'p1'; L = RS.lines(g['room'])
        six = brain.showteam(L, them); team = T.get(g.get('team'))
        if not six or len(six) != 6: skip['no open sheet'] += 1; continue
        if not team or len(team['sets']) != 6: skip['our team not in the pools'] += 1; continue
        theirs6 = [RS.full_set(s) for s in six]; tn = [RS.base(s['species']) for s in theirs6]
        mine6 = [RS.full_set(s) for s in team['sets']]; mn = [RS.base(s['species']) for s in mine6]
        lead = {}; seen_sp = []; turn1 = False
        for l in L:
            p = l.split('|')
            if len(p) < 3: continue
            if p[1] == 'turn': turn1 = True
            if p[1] in ('switch', 'drag') and p[2].startswith(them) and len(p) > 3:
                sp = RS.base(p[3])
                if not turn1 and p[2][2] not in lead: lead[p[2][2]] = sp
                if sp not in seen_sp: seen_sp.append(sp)
        lead = [lead[k] for k in sorted(lead)]
        back = [s for s in seen_sp if s not in lead][:2]
        for c in tn:
            if len(back) < 2 and c not in back and c not in lead: back.append(c)
        ours = None
        for l in L:
            p = l.split('|', 2)
            if len(p) > 2 and p[1] == 'request' and p[2].strip():
                try: q = json.loads(p[2])
                except Exception: continue
                if q.get('teamPreview'): continue
                ours = [RS.base(x['details']) for x in q['side']['pokemon']][:4]; break
        if not ours or len(lead) != 2 or not all(o in mn for o in ours) or not all(x in tn for x in lead + back):
            skip['a four not readable'] += 1; continue
        seen.add(key)
        J.append({'mine6': mine6, 'theirs6': theirs6, 'a': [mn.index(o) for o in ours], 'theirs4': [tn.index(x) for x in lead + back],
                  'meta': {'room': g['room'][-10:], 'format': g['format'], 'won': g['won'], 'team': g.get('team')}})
    J.reverse()
    for i, j in enumerate(J): j['meta']['seed_index'] = i
    json.dump(J, open(JOBS, 'w')); json.dump(list(range(len(J))), open(os.path.join(SP, 'idx_pick.json'), 'w'))
    print(f"{len(J)} jobs -> {JOBS}; skipped {dict(skip)}; formats {dict(collections.Counter(j['meta']['format'] for j in J))}; "
          f"real record {sum(j['meta']['won'] for j in J)}-{sum(1 - j['meta']['won'] for j in J)}")

def pick(threads=2):
    import preview_engine as PE
    J = json.load(open(JOBS)); os.makedirs(PICKS, exist_ok=True); os.makedirs(ENV['GRID_DIR'], exist_ok=True)
    log = os.path.join(ROOT, 'pssim', 'preview_test_pick.log')
    with open(SP + '/picks.title', 'w') as f: f.write("Engine-scored team preview: arm B's picks\n")
    with open(log, 'a') as f: f.write(f"{time.strftime('%H:%M:%S')} {SP}/idx_pick.json -> {PICKS}, {threads} threads (engine-scored team preview: the picks)\n")
    for i, j in enumerate(J):
        out = os.path.join(PICKS, f'{i}.json')
        if os.path.exists(out): continue
        t = time.time()
        four, info = PE.pick(j['mine6'], j['theirs6'], rng=random.Random(i), mode='br', K=K, M=M, env=ENV, bin_=BIN, threads=threads,
                             budget=BUDGET, workdir=os.path.join(SP, 'work'))
        json.dump({'four': four, 'info': info, 'ms': int(1000 * (time.time() - t))}, open(out + '.tmp', 'w')); os.replace(out + '.tmp', out)
        with open(log, 'a') as f: f.write(f"job {i}: {four} ({int(1000 * (time.time() - t))} ms)\n")
    with open(log, 'a') as f: f.write(f"{time.strftime('%H:%M:%S')} done: picks\n")

def same(a, b): return a and b and set(a[:2]) == set(b[:2]) and set(a[2:]) == set(b[2:])

def covered(j):
    """whether the bring model knows every species of both sixes: otherwise preview_engine makes no pick (the bring model was fitted on
    M-C and lacks M-D's additions such as Heatran, the Regis and the Latis), so the pairing can't be compared and arm A skips it"""
    import preview_engine as PE
    return all(PE.Fx.canon(x['species']) is not None for x in j['mine6'] + j['theirs6'])

def starts(arms='AB'):
    J = json.load(open(JOBS)); L = {'A': [], 'B': []}
    for i, j in enumerate(J):
        if not covered(j): continue
        theirs = [j['theirs6'][x] for x in j['theirs4']]
        meta = {**j['meta'], 'idx': i}
        L['A'].append({'mine': [j['mine6'][x] for x in j['a']], 'theirs': theirs, 'meta': meta})
        if 'B' in arms:
            p = json.load(open(os.path.join(PICKS, f'{i}.json')))['four']
            if p and not same(p, j['a']): L['B'].append({'mine': [j['mine6'][x] for x in p], 'theirs': theirs, 'meta': {**meta, 'pick': p}})
    for arm in arms:
        jf = os.path.join(SP, f'jobs_{arm}.json'); json.dump(L[arm], open(jf, 'w'))
        subprocess.run(['node', '../native/battle_starts.js', jf, os.path.join(SP, f'starts_{arm}.jsonl'), '1'], cwd=os.path.join(ROOT, 'pssim'),
                       env=dict(os.environ, SEED_PER_JOB='1'), check=True)
        json.dump(list(range(len(L[arm]))), open(os.path.join(SP, f'idx_{arm}.json'), 'w'))
        print(f"arm {arm}: {len(L[arm])} jobs" + (" (the rest pick A's four: the same game)" if arm == 'B' else ''))

def report():
    import math
    J = json.load(open(JOBS)); res = {}
    for arm in ('A', 'B'):
        L = json.load(open(os.path.join(SP, f'jobs_{arm}.json'))); d = os.path.join(SP, f'out_{arm}')
        for k, j in enumerate(L):
            f = os.path.join(d, f'{k}.json')
            if os.path.exists(f):
                r = json.load(open(f))
                if r.get('v') is not None: res[(arm, j['meta']['idx'])] = r['v']
    diffs = collections.defaultdict(list); nB = 0
    for i, j in enumerate(J):
        if ('A', i) not in res: continue
        p = json.load(open(os.path.join(PICKS, f'{i}.json')))['four']
        if same(p, j['a']): d = 0.0
        elif ('B', i) in res: d = res[('B', i)] - res[('A', i)]; nB += 1
        else: continue
        fm = 'Bo3' if 'bo3' in j['meta']['format'] else 'Bo1'
        diffs['all'].append(d); diffs[fm].append(d)
    for k, v in diffs.items():
        n = len(v); m = sum(v) / n; se = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1) / n) if n > 1 else float('nan')
        print(f"{k}: {n} pairings, B - A {100 * m:+.1f} ± {100 * se:.1f} points of win rate")
    print(f"({nB} played in both arms; the others picked A's four)")
    a = [res[('A', i)] for i in range(len(J)) if ('A', i) in res]
    print(f"arm A's self-play record {sum(a):.0f}-{len(a) - sum(a):.0f}")

if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'build':
        import argparse; ap = argparse.ArgumentParser(); ap.add_argument('c'); ap.add_argument('--n', type=int, default=600); ap.add_argument('--since', default='2026-12-02')
        a = ap.parse_args(); build(a.n, a.since)
    elif c == 'pick': pick(int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    elif c == 'starts': starts(sys.argv[2] if len(sys.argv) > 2 else 'AB')
    elif c == 'report': report()
