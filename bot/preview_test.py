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
  [TS_BRING_MD=1] .venv/bin/python3 bot/preview_test.py pick [threads]   the engine-scored picks: arm B's (M-C fit), or arm M's with
                                                                       TS_BRING_MD=1 (the M-D fit's candidates; resumable; progress card)
  TS_BRING_MD=1 .venv/bin/python3 bot/preview_test.py cpick             arm C's picks: the M-D fit alone, as the live bot would sample it
  .venv/bin/python3 bot/preview_test.py starts A,A2,M,C                 the arms' battle starts (A / A2 without TS_BRING_MD)
  .venv/bin/python3 bot/preview_test.py report                         each arm against our real four, paired
After Team search's M-D fit (bb056a9, behind TS_BRING_MD=1; the user asked for it after this test found the gap): arm A2 plays our real
four on the jobs the M-C fit misses, arm M the engine-scored pick with the M-D fit's candidates on all jobs, arm C the M-D fit's own
sampled pick (the switch alone, no engine scoring). Arm B (the M-C fit's candidates) stopped after 148 of 600 picks."""
import json, os, sys, re, collections, random, time, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'bot'), os.path.join(ROOT, 'evalbar')]
SP = os.path.join(ROOT, 'pssim', 'results', 'preview_test'); os.makedirs(SP, exist_ok=True)
MD = bool(os.environ.get('TS_BRING_MD'))   # the bring model's M-D fit (teamsearch/bring, off by default; read when feats.py loads)
JOBS = os.path.join(SP, 'jobs.json')
PICKS_MC, PICKS_MD, PICKS_C = (os.path.join(SP, d) for d in ('picks', 'picks_md', 'picks_c'))
PICKS = PICKS_MD if MD else PICKS_MC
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
    """the engine-scored picks: arm B's on the M-C fit (picks/), or arm M's with TS_BRING_MD=1 (picks_md/: the M-D fit's candidates)"""
    import preview_engine as PE
    J = json.load(open(JOBS)); os.makedirs(PICKS, exist_ok=True); os.makedirs(ENV['GRID_DIR'], exist_ok=True)
    arm = 'M' if MD else 'B'; fit = 'M-D' if MD else 'M-C'
    log = os.path.join(ROOT, 'pssim', 'preview_test_pick' + ('md' if MD else '') + '.log')
    with open(PICKS + '.title', 'w') as f: f.write(f"Engine-scored team preview: arm {arm}'s picks ({fit} fit)\n")
    with open(log, 'a') as f: f.write(f"{time.strftime('%H:%M:%S')} {SP}/idx_pick.json -> {PICKS}, {threads} threads (engine-scored team preview: the picks, {fit} fit)\n")
    for i, j in enumerate(J):
        out = os.path.join(PICKS, f'{i}.json')
        if os.path.exists(out): continue
        t = time.time()
        four, info = PE.pick(j['mine6'], j['theirs6'], rng=random.Random(i), mode='br', K=K, M=M, env=ENV, bin_=BIN, threads=threads,
                             budget=BUDGET, workdir=os.path.join(SP, 'work'))
        json.dump({'four': four, 'info': info, 'ms': int(1000 * (time.time() - t))}, open(out + '.tmp', 'w')); os.replace(out + '.tmp', out)
        with open(log, 'a') as f: f.write(f"job {i}: {four} ({int(1000 * (time.time() - t))} ms)\n")
    with open(log, 'a') as f: f.write(f"{time.strftime('%H:%M:%S')} done: picks\n")

def cpick():
    """arm C's picks: what the live bot would bring with the M-D fit switched on (pssim/play_server.py planner_bring, sampled from its top
    six with the job's own seed; the first four if it still gives none, as bot/brain.py preview does). No pool team in the jobs has a sheet,
    so brain.preview's sheet pick never applies. Takes seconds."""
    assert MD, 'arm C is the M-D fit: run with TS_BRING_MD=1'
    J = json.load(open(JOBS)); sys.path.insert(0, os.path.join(ROOT, 'pssim')); import play_server as P
    os.makedirs(PICKS_C, exist_ok=True); n = collections.Counter()
    for i, j in enumerate(J):
        four = P.planner_bring(j['mine6'], j['theirs6'], random.Random(1000000 + i))
        p = [j['mine6'].index(x) for x in four] if four else [0, 1, 2, 3]
        n['model' if four else 'first four'] += 1; n['same as A' if same(p, j['a']) else 'differs'] += 1
        json.dump({'four': p}, open(os.path.join(PICKS_C, f'{i}.json'), 'w'))
    print(f"arm C's picks: {dict(n)}")

def same(a, b): return a and b and set(a[:2]) == set(b[:2]) and set(a[2:]) == set(b[2:])

def covered(j):
    """whether the M-C bring model knows every species of both sixes (preview_engine makes no pick otherwise: it was fitted on M-C and lacks
    M-D's additions such as Heatran, the Regis and the Latis). Arm A holds these jobs, arm A2 the rest; both play our real four"""
    import preview_engine as PE
    assert not PE.Fx.MD, 'arms A / A2 split on the M-C fit: run without TS_BRING_MD'
    return all(PE.Fx.canon(x['species']) is not None for x in j['mine6'] + j['theirs6'])

PICK_DIR = {'B': PICKS_MC, 'M': PICKS_MD, 'C': PICKS_C}
def starts(arms='A,B'):
    """the arms' battle starts. A / A2: our real four on the jobs the M-C fit covers / the rest; B, M, C: the picks in picks/, picks_md/,
    picks_c/, only where they differ from our real four (the rest are the same game)"""
    arms = arms.split(','); J = json.load(open(JOBS)); L = {a: [] for a in arms}
    for i, j in enumerate(J):
        theirs = [j['theirs6'][x] for x in j['theirs4']]; meta = {**j['meta'], 'idx': i}
        for a in arms:
            if a in ('A', 'A2'):
                if covered(j) == (a == 'A'): L[a].append({'mine': [j['mine6'][x] for x in j['a']], 'theirs': theirs, 'meta': meta})
                continue
            p = json.load(open(os.path.join(PICK_DIR[a], f'{i}.json')))['four']
            if p and not same(p, j['a']): L[a].append({'mine': [j['mine6'][x] for x in p], 'theirs': theirs, 'meta': {**meta, 'pick': p}})
    for arm in arms:
        jf = os.path.join(SP, f'jobs_{arm}.json'); json.dump(L[arm], open(jf, 'w'))
        subprocess.run(['node', '../native/battle_starts.js', jf, os.path.join(SP, f'starts_{arm}.jsonl'), '1'], cwd=os.path.join(ROOT, 'pssim'),
                       env=dict(os.environ, SEED_PER_JOB='1'), check=True)
        json.dump(list(range(len(L[arm]))), open(os.path.join(SP, f'idx_{arm}.json'), 'w'))
        print(f"arm {arm}: {len(L[arm])} jobs" + ("" if arm in ('A', 'A2') else " (the rest pick A's four: the same game)"))

def report():
    """each arm against our real four, paired: B - A (engine pick, M-C fit), M - A (engine pick, M-D fit), C - A (the M-D fit alone). A job
    counts 0 where the arm picks A's four; only jobs up to the arm's last finished one count, so a partial run isn't diluted by zeros"""
    import math
    J = json.load(open(JOBS)); res = {}; cov = set()
    for arm in ('A', 'A2', 'B', 'M', 'C'):
        jf = os.path.join(SP, f'jobs_{arm}.json')
        if not os.path.exists(jf): continue
        L = json.load(open(jf)); d = os.path.join(SP, f'out_{arm}')
        if arm == 'A': cov = {j['meta']['idx'] for j in L}
        for k, j in enumerate(L):
            f = os.path.join(d, f'{k}.json')
            if os.path.exists(f):
                r = json.load(open(f))
                if r.get('v') is not None: res[('A' if arm == 'A2' else arm, j['meta']['idx'])] = r['v']
    names = {'B': "engine-scored preview, the M-C fit's candidates", 'M': "engine-scored preview, the M-D fit's candidates",
             'C': 'the M-D fit alone (its sampled pick, as the live bot would make it)'}
    for X in ('M', 'C', 'B'):
        if not os.path.exists(os.path.join(SP, f'jobs_{X}.json')): continue
        last = max([i for (a, i) in res if a == X], default=-1); diffs = collections.defaultdict(list); nX = nS = 0
        for i, j in enumerate(J):
            f = os.path.join(PICK_DIR[X], f'{i}.json')
            if i > last or ('A', i) not in res or not os.path.exists(f): continue
            p = json.load(open(f))['four']
            if not p: continue
            if same(p, j['a']): d = 0.0; nS += 1
            elif (X, i) in res: d = res[(X, i)] - res[('A', i)]; nX += 1
            else: continue
            for k in ('all', 'Bo3' if 'bo3' in j['meta']['format'] else 'Bo1', 'M-C fit covers' if i in cov else 'new M-D species'): diffs[k].append(d)
        print(f"{X} - A: {names[X]}")
        for k, v in diffs.items():
            n = len(v); m = sum(v) / n; se = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1) / n) if n > 1 else float('nan')
            print(f"  {k}: {n} pairings, {100 * m:+.1f} ± {100 * se:.1f} points of win rate")
        print(f"  ({nX} played in both arms, {nS} picked A's four)")
    a = [res[('A', i)] for i in range(len(J)) if ('A', i) in res]
    if a: print(f"arm A's self-play record {sum(a):.0f}-{len(a) - sum(a):.0f}")

if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'build':
        import argparse; ap = argparse.ArgumentParser(); ap.add_argument('c'); ap.add_argument('--n', type=int, default=600); ap.add_argument('--since', default='2026-12-02')
        a = ap.parse_args(); build(a.n, a.since)
    elif c == 'pick': pick(int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    elif c == 'cpick': cpick()
    elif c == 'starts': starts(sys.argv[2] if len(sys.argv) > 2 else 'A,B')
    elif c == 'report': report()
