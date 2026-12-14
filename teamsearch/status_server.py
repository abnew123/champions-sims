"""Live progress page for all sims: the team search's stages (below) plus the other thread's runs (the project's status_server.py,
port 8766, run read-only and embedded). Team-search cards, one per stage —
one-on-one matrix cells, replay team previews, bring training battles, bring fit + check, hill-climb rounds — with job counts
from the result folders and time left from the rate since the stage started. Refreshes in place every 10 s.
usage: python3 status_server.py [port=8767]
The project's page (status_server.py, port 8766) shows these cards too, via cards() below.
  TS_CLIMB_DIR=cloud_results/v12: read the hill climb from that folder; default: whichever of teamsearch/, cloud_results/v12/ and
  cloud_results/ has the newest climb progress, state or round log (local runs, the AWS rerun's pulled results, the first AWS climb)"""
import http.server, json, os, re, glob, time, datetime, html, sys, subprocess, runpy
TS = os.path.dirname(os.path.abspath(__file__))
J = lambda *p: os.path.join(TS, *p)
CLIMB_DIRS = ['', os.path.join('cloud_results', 'v12'), 'cloud_results']
def climb_dir():
    """(folder relative to teamsearch/, path joiner) for the hill climb's files: TS_CLIMB_DIR, else the candidate with the newest activity.
    Climbs with their own file names (TS_STATE=climb_v27_state.json ...: climb_v27_progress.json, climb_v27_log.jsonl) are found in
    any cloud_results/* folder; the joiner maps climb_progress.json / climb_state.json / climb_log.jsonl to that climb's names."""
    cd = os.environ.get('TS_CLIMB_DIR'); pre = 'climb'
    if cd is None:
        cands = [(d, 'climb') for d in CLIMB_DIRS]
        for f in glob.glob(J('cloud_results', '*', 'climb_*progress.json')) + glob.glob(J('climb_*progress.json')):
            d = os.path.relpath(os.path.dirname(f), TS); d = '' if d == '.' else d
            cands.append((d, os.path.basename(f)[:-len('_progress.json')]))
        def newest(c):
            d, p = c
            return max([os.path.getmtime(f) for f in (J(d, f'{p}_progress.json'), J(d, f'{p}_state.json'), J(d, 'round.log'),
                                                      J(d, 'round1.log')) if os.path.exists(f)] + [0])
        cd, pre = max(cands, key=newest)
    ren = lambda x: pre + x[len('climb'):] if pre != 'climb' and x in ('climb_progress.json', 'climb_state.json', 'climb_log.jsonl') else x
    return cd, (lambda *p: os.path.join(TS, cd, *p[:-1], ren(p[-1])) if p else os.path.join(TS, cd))

def ampm(t, sec=False): return t.strftime('%-I:%M:%S %p' if sec else '%-I:%M %p').lower()
def fmt(sec):
    sec = int(max(0, sec)); h, r = divmod(sec, 3600); m, s = divmod(r, 60)
    return f'{h}h {m:02d}m' if h else f'{m}m {s:02d}s'
def load(p, default=None):
    try: return json.load(open(p))
    except Exception: return default
def files(pattern): return glob.glob(pattern)
def dt(ts): return datetime.datetime.fromtimestamp(ts)

def card(title, state, done, total, unit, started=None, live=False, rate_files=None, lines=(), note=''):
    """state: running | finished | waiting | stopped"""
    now = time.time(); frac = done / total if total else (1.0 if state == 'finished' else 0.0)
    meta = [f'{done:,} of {total:,} {unit} ({100 * frac:.0f}%)'] if total else []
    if live and started:
        el = now - started; meta.append(f'started {ampm(dt(started))}, running {fmt(el)}')
        new = sum(1 for f in (rate_files or []) if os.path.getmtime(f) >= started)
        rate = new / el if el > 60 else 0
        if rate > 0 and total: left = (total - done) / rate; meta.append(f'about {fmt(left)} left (done around {ampm(dt(now + left))})')
        else: meta.append('estimating time left…')
    meta += list(lines)
    label = {'running': 'Running', 'finished': 'Complete', 'waiting': 'Waiting', 'stopped': 'Stopped'}[state]
    return f'''<div class="card {state}"><div class="top"><b>{html.escape(title)}</b><span class="st">{label}</span></div>
      <div class="bar"><div style="width:{100 * frac:.1f}%"></div></div>
      <div class="meta">{"".join(f"<span>{x}</span>" for x in meta)}</div>{f'<div class="note">{note}</div>' if note else ''}</div>'''

def log_rate(seg):
    """teams per minute from a stage's "n/N teams, m min" points: the slope over points at 5+ minutes (a relaunch fast-forwards through
    finished teams in under 5), or n/m from one point when the stage has no fast-forward lines"""
    pts = [x for x in seg if x[2] >= 5]
    if len(pts) >= 2 and pts[-1][2] > pts[0][2]: return (pts[-1][0] - pts[0][0]) / (pts[-1][2] - pts[0][2])
    return pts[-1][0] / pts[-1][2] if pts and len(pts) == len(seg) else None

def log_progress(C, pr):
    """(teams done, teams in the stage, teams per minute or None, time of the latest progress) of the current round stage, from the
    climb's round log (round_<name>.log next to climb_<name>_progress.json): the log's "<stage> (seed s): n/N teams, m min" lines for
    the progress file's seed since the round's last start; the log's mtime is when its last line was written. Counting result files
    can't follow a pool climb: its bring search runs two stages under other seeds, and the game cache serves many games without a file
    (2026-10-15, the user: the card showed 0 of 383,786). Each extra batch of the sharpen step is a stage of its own under a new seed;
    before its first line (the log writes one every 10 teams) it is 0 done since the progress file's time, at the last stage's rate
    (2026-10-16, the user: batch 6's card showed batch 5's 23 of 23, due half an hour before)."""
    base = os.path.basename(C('climb_progress.json'))[len('climb'):-len('_progress.json')]
    log = C(f'round{base}.log'); label = {'screen': 'bring search', 'confirm': 'confirm games', 'sharpen': 'confirm games'}.get(pr['phase'])
    if not label or not os.path.exists(log): return None
    segs = {}                                           # stage label (with its seed) -> points, in log order
    for l in open(log, errors='replace'):
        if re.match(r'^round \d+: sim setup', l) or l.startswith('--- relaunched'): segs = {}
        m = re.match(r'^\d\d:\d\d [AP]M\s+(' + re.escape(label) + r'[^:]*): (\d+)/(\d+) teams, (\d+) min', l)
        if m: segs.setdefault(m.group(1), []).append(tuple(map(int, m.groups()[1:])))
    if not segs and not pr.get('at'): return None
    tag = f"(seed {pr['seed']})" if pr.get('seed') is not None else None
    cur = next((v for k, v in segs.items() if tag and tag in k), None) if tag else (list(segs.values())[-1] if segs else None)
    if cur: return cur[-1][0], cur[-1][1], log_rate(cur), os.path.getmtime(log)
    prev = [v for k, v in segs.items() if not tag or tag not in k]
    return 0, pr['teams'], log_rate(prev[-1]) if prev else None, pr['at']

def late(due, n, N, remote):
    """the time-left text once the estimate has passed: a pulled copy of the log is older than the run (2026-10-15, the user); a local
    run is slower than the estimate, and its next log line comes at the next ten teams (2026-10-16, the user)"""
    if remote: return f"due around {ampm(dt(due))}; likely finished, waiting for the next copy from the box"
    return f"running past the estimate of {ampm(dt(due))}; the log's next line comes at {min(N, n // 10 * 10 + 10)} teams"

def step_card(path, title, done_marker, remote=True):
    """a card for a post-climb step (archverify.py, accrefine.py) from its log: the current stage's "<stage>: n/N teams, m min" lines
    since the step's last header ("round 2: 8 teams, 27 candidates", "final check: ..."), time left from the recent rate, finished on
    its done line, stopped on a "failed" line or when the log has been quiet for 30 minutes (the user, 2026-10-15: "make sure it
    shows up on the status page")"""
    if not os.path.exists(path): return None
    L = [l.rstrip('\n') for l in open(path, errors='replace') if 'RuntimeWarning' not in l and 'frozen site' not in l]
    if not L: return None
    mt = os.path.getmtime(path); quiet = time.time() - mt > 1800
    if any(done_marker in l for l in L): return card(title, 'finished', 1, 1, 'step', lines=[f"finished {ampm(dt(mt))}"])
    failed = next((l for l in reversed(L) if ' failed' in l and 'UTC' in l), None)
    head = next((l[9:].strip() for l in reversed(L) if re.match(r'^\d\d:\d\d [AP]M (round \d+:|v\d+\w*:|final check:)', l)), '')
    seg, label, stage, unit, k = [], None, None, 'teams', 0
    paused = re.match(r'^\d\d:\d\d [AP]M paused', L[-1])                     # cloud/pause_until.sh
    for l in L:
        if re.match(r'^\d\d:\d\d [AP]M (round \d+:|final check:)', l): seg, label, stage, k = [], None, None, 0
        if re.match(r'^\d\d:\d\d [AP]M resumed', l): k = len(seg)             # the stage's minutes include the pause: rate from here
        m = re.match(r'^\d\d:\d\d [AP]M\s+((bring search|confirm games|confirm|final check|score)[^:]*): (\d+)/(\d+) (teams|games|fits), (\d+) min', l)
        if m:
            if m.group(1) != stage: seg, stage, label, k = [], m.group(1), m.group(2), 0   # a new seed is a new stage
            seg.append((int(m.group(3)), int(m.group(4)), int(m.group(6)))); unit = m.group(5)   # games: the M-B calibration sims
    state = 'stopped' if failed else 'waiting' if paused else 'stopped' if quiet else 'running'; extra = [head] if head else []
    if failed: extra.append(failed.split('UTC: ', 1)[-1])
    if paused: extra.append(L[-1][9:].strip())
    if not seg: return card(title, state, 0, 0, '', lines=extra + ([] if failed or quiet or paused else ['starting the next stage…']))
    n, N, _ = seg[-1]; rate = log_rate(seg[k:]) if not k or len(seg) - k >= 2 else None
    if state == 'running':
        if rate and mt + (N - n) / rate * 60 > time.time():
            done_at = mt + (N - n) / rate * 60; extra.append(f"{label}: about {fmt(done_at - time.time())} left in this stage (done around {ampm(dt(done_at))})")
        elif rate: extra.append(f"{label}: " + late(mt + (N - n) / rate * 60, n, N, remote))
        else: extra.append(f"{label}: estimating time left…")
        if remote and time.time() - mt > 300: extra.append(f"progress as of {ampm(dt(mt))} (results copy from the box every 15 minutes)")
    return card(title, state, n, N, f'{unit} ({label})', None, state == 'running', None, extra)

def other_thread():
    """the other thread's progress cards (the project's status_server.py, run read-only), or a link if its layout changes"""
    try:
        o = runpy.run_path(os.path.join(TS, '..', 'status_server.py'))['page']()
        m = re.search(r'<div class="wrap" id="wrap">(.*?)</div>\s*<script>', o, re.S)
        inner = m.group(1)
        inner = re.sub(r'<h1>.*?</h1>', '', inner, flags=re.S); inner = re.sub(r'<div class="now">.*?</div>', '', inner, count=1, flags=re.S)
        return inner.replace('<h2>Recent</h2>', '<h3>Recent</h3>')
    except Exception as e:
        return f'<p class="idle">Couldn\'t read the other thread\'s page ({html.escape(type(e).__name__)}); it\'s at <a href="http://localhost:8766">localhost:8766</a>.</p>'

def cards():
    """the team search's progress cards as HTML (no heading); the project's page at 8766 calls this"""
    CD, C = climb_dir()
    ps = subprocess.run(['ps', '-axo', 'command'], capture_output=True, text=True).stdout
    running = lambda pat: any(pat in l for l in ps.splitlines())
    cards = []
    # 1. one-on-one matrix cells
    pool = load(J('swap_pool.json'), []); idx = load(J('teams', 'start', 'index.json'), {})
    extra = [l.strip() for l in open(J('mx', 'extra_ids.txt'))] if os.path.exists(J('mx', 'extra_ids.txt')) else []
    ids = set([p['gid'] for p in pool] + [g for v in idx.values() for g in v['gids']] + [e for e in extra if e])
    have = sum(os.path.exists(J('mx', 'out', t, g.replace('/', '_') + '.json')) for t in ('notr', 'tr') for g in ids)
    live = running('grid_pool.py')
    cards.append(card('One-on-one matrix cells', 'running' if live else 'finished' if have >= 2 * len(ids) else 'stopped', have, 2 * len(ids), 'set × mode files'))
    # 2. replay team previews
    pv = load(J('bring', 'previews.json'), {}); ng = len(pv.get('games', [])) if pv else 0
    live = running('fetch_preview.py')
    cards.append(card('Replay team previews (bring heuristic data)', 'running' if live else 'finished' if ng >= 3060 else 'stopped', ng, 3060, 'replays'))
    # 3. bring training battles
    src = open(J('bring', 'train_battles.py')).read(); m = re.search(r"TEAMS = \[(.*?)\]", src, re.S)
    nteams = len(re.findall(r"'([^']+)'", m.group(1))) if m else 12
    dirs = sorted(glob.glob(J('runs', 'train_*')), key=os.path.getmtime)
    per_team = 480; outs = [f for d in dirs for f in files(os.path.join(d, 'out_0_2', '*.json'))]
    live = running('train_battles.py')
    started = min((os.path.getmtime(f) for f in outs), default=None)
    lab = load(J('bring', 'train_labels.json'), [])
    teams_done = len({r['team'] for r in lab}) if lab else 0
    st = 'running' if live else 'finished' if len(outs) >= nteams * per_team else ('waiting' if not outs else 'stopped')
    cards.append(card('Bring training battles', st, len(outs), nteams * per_team, 'jobs (2 games each)', started, live, outs,
                      [f'team {min(teams_done + 1, nteams)} of {nteams}' if live else f'{teams_done} of {nteams} teams labelled']))
    # 4. bring fit + check against the sheet
    om = load(J('bring', 'outcome_model.json')); sb = load(J('bring', 'sheet_battle.json'))
    lines = []
    if om: lines.append(f"fitted picks beat a random pick by {100 * om['heldout_gain']:+.1f} points on held-out teams (human-imitation picks {100 * om['human_gain']:+.1f})")
    if sb: lines.append('Trick Room six, weighted win %: ' + ', '.join(f"{k} {100 * v['score']:.1f}" for k, v in sb.items()))
    live = running('sheet_battle.py') or running('fit_outcome.py')
    chk = [f for f in files(J('runs', '*_check_*', 'out_*', '*.json'))]
    cards.append(card('Bring fit + check vs the sheet', 'running' if live else 'finished' if (om and sb) else 'waiting',
                      len(chk) if live else (2 if om and sb else int(bool(om))), 180 if live else 2, 'jobs' if live else 'steps', lines=lines))
    # 5. hill climb
    stt = load(C('climb_state.json')); pr = load(C('climb_progress.json'))
    live = running('climb.py round') if not CD else bool(pr) and pr.get('phase') != 'done' and \
        time.time() - max([os.path.getmtime(f) for f in files(C('runs', '*', 'out_*', '*.json'))[-2000:]] + [0]) < 1800   # remote: recent results
    if not pr:
        cards.append(card('Hill climb', 'waiting', 0, 0, '', lines=['round 1 starts after the bring check']))
    else:
        phase = pr['phase']; rnd = pr['round']
        if phase in ('screen', 'confirm', 'sharpen'):
            sfx = f"{pr['seed']}_{pr['per_job']}"; tag = pr.get('sim')
            if tag is None:                             # (older climb.py: take the setup whose outputs for this seed are newest)
                ds = files(C('runs', '*', f'out_*{sfx}'))
                tag = max(ds, key=os.path.getmtime).rsplit('/out_', 1)[1][:-len(sfx)].rstrip('_') if ds else 'v3'
                tag = tag or 'v3'
            outs = files(C('runs', '*', f"out_{sfx}" if tag == 'v3' else f"out_{tag}_{sfx}", '*.json'))
            title = f"Hill climb round {rnd} ({pr['mode']}): " + {'screen': 'screening swaps (bring search)', 'confirm': 'confirming the best swaps (fresh games)',
                                                                  'sharpen': f"extra paired batch {pr.get('batch', '')} for undecided swaps"}[phase]
            lp = log_progress(C, pr) if os.environ.get('TS_CLIMB_FILES') != '1' else None
            if lp:                                      # pool climbs: teams done from the round log (see log_progress)
                n, N, rate, t_last = lp      # the progress file is written as each stage starts (2026-10-16, the user: a started time)
                extra = [f"started {ampm(dt(pr['at']))}" + (f", running {fmt(time.time() - pr['at'])}" if live else '')] if pr.get('at') else []
                if live and rate:
                    done_at = t_last + (N - n) / rate * 60
                    extra.append(f"about {fmt(done_at - time.time())} left (done around {ampm(dt(done_at))}), {rate:.1f} teams a minute" if done_at > time.time()
                                 else late(done_at, n, N, bool(CD)))
                elif live: extra.append('estimating time left…')
                if live and CD and time.time() - t_last > 300: extra.append(f"progress as of {ampm(dt(t_last))} (results copy from the box every 15 minutes)")
                cards.append(card(title, 'running' if live else 'stopped', n, N, 'teams', None, live, None,
                                  extra + [f"{pr['teams']} teams for {pr['starts']} start teams; the log counts teams in tens"]))
            else:
                cards.append(card(title, 'running' if live else 'stopped', len(outs), pr['teams'] * pr.get('jobs_per_team', 60), f"jobs ({pr['per_job']} games each)",
                                  pr['at'], live, outs, [f"{pr['teams']} teams for {pr['starts']} start teams"]))
        else:
            label = {'prefilter': 'matrix pre-filter', 'done': 'finished'}[phase]
            cards.append(card(f"Hill climb round {rnd} ({pr['mode']}): {label}", 'running' if live else 'finished' if phase == 'done' else 'stopped',
                              0, 0, '', lines=[f"{pr.get('moved', '?')} of {pr['starts']} start teams moved to a better team" if phase == 'done' else '']))
    for logname, title, done in (('round_archverify.log', 'Finals verified against their starts (fresh games, two seeds)', 'verification done'),
                                 ('round_accrefine.log', 'Sure-hit pass (set swaps toward more sure hits, then a final check)', 'accuracy refinement done'),
                                 ('round_scoreteams.log', 'Scoring candidate teams against the current-meta pool', 'scores (win share'),
                                 ('backtest/selfplay.log', 'M-B to M-C self-play backtest (field scoring; its climbs show as the climb card)', 'self-play backtest finished'),
                                 ('backtest/v2/selfplay.log', 'M-B to M-C self-play backtest v2 (field scoring; its climbs show as the climb card)', 'self-play backtest finished'),
                                 ('backtest/md/selfplay.log', 'M-C to M-D self-play: Stuttgart\'s field with M-D\'s new species and items (field scoring; its climbs show as the climb card)', 'self-play finished'),
                                 ('backtest/calib_mb.log', 'M-B calibration sims: the sim plays real M-B ladder matchups (both sheets, the brings played)', 'calibration sims done'),
                                 ('round_synergy_v43.log', 'Synergy check on v43n1: does the sim value a team\'s game plan beyond an ordinary swap?', 'synergy check done'),
                                 ('regsim/regsim.log', 'Regional sims: the five M-C regionals through v43n1 (real pairings, then Monte Carlo)', 'report done'),
                                 ('predictor/predictor.log', 'Matchup predictor: a model fitted to real games (ridge tuning, then the three tests)', 'done'),
                                 ('predictor/regional_meta.log', 'Stuttgart meta forecast: predictor fits at each cutoff, then the ten-event backtest', 'regional meta finished'),
                                 ('predictor/stuttgart_score.log', 'Stuttgart forecast scoring: waits for the final results on Limitless, fetches the field, scores', 'stuttgart score finished'),
                                 ('backtest/md/ladder_test.log', 'Regidrago six: sure-hit sets vs the usual ladder sets, against M-D ladder teams', 'regidrago test done'),
                                 ('backtest/md/ladder_lead.log', 'Regidrago six: Regidrago + Whimsicott lead forced vs free brings, against M-D ladder teams', 'lead test done'),
                                 ('backtest/md/ladder_games.log', 'Regidrago six: its ladder-test games replayed with logs, how each Pokémon plays', 'games analysis done'),
                                 ('backtest/md/ladder_raichu.log', 'Regidrago six: Mega Raichu Y in place of Charizard-Y, against M-D ladder teams', 'raichu test done'),
                                 ('backtest/md/ladder_swap.log', 'Raichu-Y Regidrago six: Gholdengo replaced by sure-hit partners, against M-D ladder teams', 'swap test done'),
                                 ('backtest/md/ladder_whimswap.log', 'Raichu-Y + Basculegion six: Whimsicott replaced by Kingambit or Archaludon, against Dec 2-13 M-D ladder teams', 'whimsicott swap test done'),
                                 ('backtest/md/ladder_whimforced.log', 'Raichu-Y + Basculegion six: Regidrago + Whimsicott lead forced vs free brings and vs Kingambit, against Dec 2-13 M-D ladder teams', 'whimsicott forced-lead test done'),
                                 ('backtest/md/ladder_kingambit.log', 'Raichu-Y + Basculegion six: Kingambit in Whimsicott\'s place, Chople Berry vs Black Glasses vs Focus Sash, against Dec 2-13 M-D ladder teams', 'kingambit set test done'),
                                 ('predictor/ladder_bots.log', 'Ladder bots: label bot accounts in the M-C ladder replays, then rescore the ladder source without them', 'ladder check finished')):
        c = step_card(C(logname), title, done, bool(CD))
        if c and (not pr or pr.get('phase') == 'done' or os.path.getmtime(C(logname)) > (pr.get('at') or 0)): cards.append(c)
    if stt:
        act = sum(1 for t in stt['teams'].values() if not t['done'])
        moves = [json.loads(l) for l in open(C('climb_log.jsonl'))] if os.path.exists(C('climb_log.jsonl')) else []
        last = [m for m in moves if m['round'] == stt['round']]
        rows = ''.join(f"<tr><td>{html.escape(m['start'])}</td><td>{html.escape(m['best']['out'])} → {html.escape(m['best']['into'])}</td>"
                       f"<td>{100 * m['best']['diff']:+.1f} ± {100 * m['best']['se']:.1f}</td><td>{({'move': 'moved', 'stop': 'local max', 'undecided': 'local max (undecided)'}.get(m['verdict'], m['verdict']) if 'verdict' in m else ('moved' if m['best']['diff'] > m['best']['se'] else 'local max'))}</td></tr>"
                       for m in sorted(last, key=lambda m: -m['best']['diff']))
        cards.append(f'''<div class="card finished"><div class="top"><b>Climb state after round {stt['round']}</b><span class="st">{act} still climbing</span></div>
          {f'<table><tr><th>start</th><th>best swap</th><th>gain (win-share pts)</th><th></th></tr>{rows}</table>' if rows else ''}</div>''')
    return ''.join(cards)

def page():
    now = datetime.datetime.now()
    return f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sim progress</title><style>
:root{{--bg:#f5f6f8;--panel:#fff;--ink:#15171a;--ink2:#666b73;--rule:#dfe2e7;--acc:#1f6feb;--ok:#00734f}}
@media (prefers-color-scheme:dark){{:root{{--bg:#131518;--panel:#1b1d21;--ink:#f1f3f5;--ink2:#9da3ab;--rule:#2c3036;--acc:#58a6ff;--ok:#4cc79a}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 -apple-system,system-ui,sans-serif}}.wrap{{max-width:760px;margin:0 auto;padding:20px 16px 40px}}
h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:17px;margin:22px 0 8px}}h3{{font-size:14px;color:var(--ink2);margin:16px 0 8px;font-weight:600}}.idle{{color:var(--ink2)}}.now{{color:var(--ink2);font-size:13px;margin-bottom:14px}}.now a{{color:var(--acc)}}
.card{{background:var(--panel);border:1px solid var(--rule);border-radius:8px;padding:12px 14px;margin-bottom:10px}}.top{{display:flex;justify-content:space-between;gap:8px}}
.st{{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--acc);font-weight:700;white-space:nowrap}}.finished .st{{color:var(--ok)}}
.stopped .st,.waiting .st{{color:#c9822b}}.stopped .bar div{{background:#c9822b}}
.bar{{height:10px;background:var(--rule);border-radius:5px;overflow:hidden;margin:9px 0 7px}}.bar div{{height:100%;background:var(--acc)}}.finished .bar div{{background:var(--ok)}}
.meta{{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13.5px}}.note{{font-size:13px;color:var(--ink2);margin-top:6px}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin-top:8px}}td,th{{text-align:left;padding:3px 6px;border-top:1px solid var(--rule)}}th{{color:var(--ink2);font-weight:600}}
@media (max-width:520px){{table{{font-size:12px}}}}</style></head>
<body><div class="wrap" id="wrap"><h1>Sim progress</h1>
<div class="now">Updated {ampm(now, True)} &middot; refreshes every 10 s</div>
<h2>Team search (this thread)</h2>{cards()}
<h2>Trick Room six sims (other thread)</h2>{other_thread()}</div>
<script>
setInterval(async () => {{ try {{ const r = await fetch('/?t=' + Date.now(), {{cache: 'no-store'}}); const t = await r.text();
  const d = new DOMParser().parseFromString(t, 'text/html'); const w = d.getElementById('wrap'); if (w) document.getElementById('wrap').innerHTML = w.innerHTML; }} catch (e) {{}} }}, 10000);
</script></body></html>'''

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        try: b = runpy.run_path(__file__)['page']().encode()       # re-read this file each time, so page edits need no restart
        except Exception as e: b = f'<pre>status page error: {html.escape(repr(e))}</pre>'.encode()
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
if __name__ == '__main__':
    http.server.ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1]) if len(sys.argv) > 1 else 8767), H).serve_forever()
