"""The bot's brain: one long-lived process; JSON lines in (from bot/client.js), JSON lines out.
  {"type": "pack", "sets": [...]}                       -> {"packed": "<Showdown packed team>"}
  {"type": "preview", "log": [...], "request": {...}, "side": "p1"|"p2", "team": {...}} -> {"order": [1,2,3,4]}  (4 of 6, leads first)
  {"type": "turn", "log": [...], "request": {...}, "side": ...}                          -> {"choice": "move 1 2, switch 3"}
Team preview: Team search's bring heuristic against the opponent's open team sheet (|showteam| in the log). Turns: the position is built
from the room log plus our own |request| (bot/position.py; the Eval bar thread's live builder for the opponent's side), evaluated by
champ evalpos with the kit's setup, and a joint action is sampled from the planner's mix. Never prints anything else to stdout."""
import json, os, sys, subprocess, random, re, traceback, math, time, signal
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PS = os.path.join(ROOT, 'pssim')
sys.path.insert(0, PS); sys.path.insert(0, os.path.join(ROOT, 'bot'))
sys.path.insert(0, os.path.join(ROOT, 'evalbar'))
import replay; replay.BATON_PASS = True; replay.MEGA_ABIL = True   # the log reading: Baton Pass / Shed Tail pass boosts and volatiles; Mega Evolution clears a gained ability (the user, 2026-10-12 evening)
def out(o): sys.stdout.write(json.dumps(o) + '\n'); sys.stdout.flush()
def err(e): sys.stderr.write(e + '\n'); sys.stderr.flush()
def pack(sets):
    js = "const {Teams}=require('pokemon-showdown'); const s=JSON.parse(require('fs').readFileSync(0)); console.log(Teams.pack(s.map(x=>({name:x.species,species:x.species,item:x.item,ability:x.ability,moves:x.moves,nature:x.nature,level:50,evs:{hp:x.evs[0],atk:x.evs[1],def:x.evs[2],spa:x.evs[3],spd:x.evs[4],spe:x.evs[5]}}))))"
    r = subprocess.run(['node', '-e', js], input=json.dumps(sets), capture_output=True, text=True, cwd=PS)
    return r.stdout.strip()
def showteam(log, side):
    """the opponent's open sheet from the room log: |showteam|p2|<packed>  -> list of sets"""
    for l in log:
        p = l.split('|', 3)   # the packed team itself uses '|' as its field separator
        if len(p) > 3 and p[1] == 'showteam' and p[2] == side: return unpack(p[3])
    return None
def unpack(packed):
    js = "const {Teams}=require('pokemon-showdown'); console.log(JSON.stringify(Teams.unpack(require('fs').readFileSync(0,'utf8').trim())))"
    r = subprocess.run(['node', '-e', js], input=packed, capture_output=True, text=True, cwd=PS)
    try: team = json.loads(r.stdout)
    except Exception: return None
    return [{'species': t['species'] or t['name'], 'item': t.get('item', ''), 'ability': t.get('ability', ''), 'moves': t.get('moves', []), 'nature': t.get('nature', 'Serious'),
             'evs': [t.get('evs', {}).get(k, 0) for k in ('hp', 'atk', 'def', 'spa', 'spd', 'spe')]} for t in team]
def sheet_pick(sheet, team, theirs):
    """the team sheet's bring for this opponent (sheets/<team>/picks.json: lead + back per opposing group, the sheet kit's both-sides
    pick): the opponent's six classified as the pool does (cluster_opps rules, pssim/opp_pool.json), then 'Other <archetype>', then the
    group whose likely sixes share the most species with it; None when the sheet has nothing usable"""
    from cluster_opps import tag, norm
    from pro_replays import arch
    picks = json.load(open(os.path.join(ROOT, sheet)))['picks']
    rules = json.load(open(os.path.join(PS, 'opp_pool.json')))['rules']
    six = [x['species'] for x in theirs]; g = tag(six, rules); how = 'group'
    if g not in picks: g = 'Other ' + arch([norm(x) for x in six]); how = 'archetype'
    if g not in picks:
        S = set(norm(x) for x in six)
        def overlap(k): return max((len(S & set(norm(y) for y in a['six'].split(', '))) for a in picks[k].get('answers', [])), default=0)
        g = max(picks, key=overlap); how = 'nearest group'
    pk = picks[g]; names = [x['species'] for x in team]
    mix = pk.get('mix') or []   # the sheet's mixed bring when it has one ([{lead, back, p}]), sampled; else its single pick
    if mix:
        c = random.choices(mix, weights=[m['p'] for m in mix])[0]; lead, back = c['lead'], c['back']
        tag_ = f" (mix {100 * c['p']:.0f}% of {len(mix)})" if len(mix) > 1 else ''
    else: lead, back, tag_ = pk['lead'], pk['back'], ''
    try: four = [team[names.index(sp)] for sp in lead + back]
    except ValueError: return None, None
    return four, f'sheet pick for {g} ({how}){tag_}'
# The engine-scored team preview (2026-12-16, the user: "yes, put it on both bots with the fallback"): bot/preview_engine.py live in its
# own process (the bring model's M-D fit, TS_BRING_MD=1, while this process keeps the M-C fit the fallback uses), stopped after
# limits.json engine_preview[format].timeout seconds (45: Showdown's team preview clock is 90 s, the open-sheet wait up to 8 s). On a
# timeout, a failure, or a species the M-D fit lacks, the pick is the bring model's as before. Self-play on 600 open-sheet M-D pairings:
# +6.1 +- 2.6 points of win rate over the bot's own picks (bot/preview_test.py arm M); Bo1 games without open sheets were not in that
# test (here the opponent's sets are bo1.inject's guess). Each preview goes to bot/out/preview_engine.jsonl (room, format, how, seconds,
# species), to compare on the ladder.
def engine_pick(team, theirs, fmt, cfg=None):
    if cfg is None: cfg = (json.load(open(os.path.join(ROOT, 'bot', 'limits.json'))).get('engine_preview') or {}).get(fmt or '')
    if not cfg: return None, None
    limit = float(cfg.get('timeout', 45)); idx = None
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'TMPDIR') if k in os.environ}; env['TS_BRING_MD'] = '1'
    p = subprocess.Popen(['zsh', '-c', 'exec -a "$0" "$@"', 'battlesim-botpreview', sys.executable, os.path.join(ROOT, 'bot', 'preview_engine.py'), 'live'],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, cwd=ROOT, start_new_session=True)
    try:
        o, e = p.communicate(json.dumps({'mine': team, 'theirs': theirs, 'threads': int(cfg.get('threads', 2))}), timeout=limit)
        if p.returncode:
            how = 'engine failed'; err('engine preview failed: ' + (e or '')[-800:])
        else:
            r = json.loads(o); idx = r.get('four')
            how = 'engine pick' if idx else 'engine: a species the M-D fit lacks'
    except subprocess.TimeoutExpired:
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        p.communicate(); how = f'engine timed out at {limit:.0f} s'
    except Exception as x:
        how = 'engine failed'; err('engine preview failed: ' + repr(x))
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
    return idx, how
def preview(msg):
    team = msg['team']['sets']; opp_side = 'p2' if msg['side'] == 'p1' else 'p1'
    theirs = showteam(msg['log'], opp_side)
    four = None
    # a team's own fixed bring (the meme teams, bot/meme_teams.json, the user 2026-12-18): {lead: [2 species], back: [2 species]},
    # whatever the opponent brings, so the gimmick's pieces come together (Starmie with Regigigas, Grafaiai with Zangoose, ...)
    bring = msg['team'].get('bring')
    if bring:
        names = [x['species'] for x in team]
        try: four = [team[names.index(sp)] for sp in bring['lead'] + bring['back']]
        except (ValueError, KeyError, TypeError): four = None
        if four: return {'order': [team.index(x) + 1 for x in four], 'note': 'bring ' + '/'.join(x['species'] for x in four) + " (the team's own bring)"}
    if theirs and msg['team'].get('sheet'):
        four, why = sheet_pick(msg['team']['sheet'], team, theirs)
        if four: return {'order': [team.index(x) + 1 for x in four], 'note': 'bring ' + '/'.join(x['species'] for x in four) + f' ({why})'}
    room = msg.get('room') or ''; fmt = room.split('-')[1] if room.count('-') >= 2 else None   # battle-<format>-<id>
    t0 = time.time(); idx, how = engine_pick(team, theirs, fmt) if theirs else (None, None)
    if idx: four = [team[i] for i in idx]
    else:
        import play_server as P
        rnd = random.Random()
        four = P.planner_bring(team, theirs, rnd) if theirs else None
    if not four:   # no sheet seen: the first four
        four = team[:4]
    if how:
        try:
            with open(os.path.join(ROOT, 'bot', 'out', 'preview_engine.jsonl'), 'a') as f:
                f.write(json.dumps({'when': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'room': room, 'format': fmt, 'how': how,
                                    'engine': bool(idx), 's': round(time.time() - t0, 1), 'four': [x['species'] for x in four]}) + '\n')
        except Exception as x: err('preview_engine.jsonl: ' + repr(x))
    order = [team.index(x) + 1 for x in four]
    return {'order': order, 'note': 'bring ' + '/'.join(x['species'] for x in four) + ('' if theirs else ' (no sheet seen)') + (f' ({how})' if how else '')}
# the Bo1 net A/B (2026-10-21, the user: "set up the bo1 A/B"): the deployed net against the one fitted on the depth-at-4x search's values
# (pssim/drift_nets.py: it removes most of the drift by kind of play, after Fake Out -3.0 -> -0.8 and Protect +2.2 -> +0.2, the leak the
# Eval bar's ledger found; the same log loss against results). limits.json "net_ab": {format: {odd / even: {name, EG_VNET, cal}}}: a game's
# arm by its battle number's parity, so every engine call of the game (turns, replacements) runs on that arm's net and its forfeit line
# on that net's CAL (d4: 0.736 x 0.671 / 0.798, the bot's CAL scaled by the two nets' rescales on the value rebuild's held-out games).
# Other formats keep the defaults position.py set. The team preview's bring does not use the net.
DEFAULTS = {}
def net_arm(msg, fmt, POS):
    if not DEFAULTS: DEFAULTS.update(EG_VNET=os.environ['EG_VNET'], cal=POS.LV.CAL)
    ab = (json.load(open(os.path.join(ROOT, 'bot', 'limits.json'))).get('net_ab') or {}).get(fmt or '')
    num = (msg.get('room') or '').split('-')
    arm = ab and len(num) > 2 and num[2].isdigit() and ab.get('odd' if int(num[2]) % 2 else 'even')
    os.environ['EG_VNET'] = os.path.join(ROOT, arm['EG_VNET']) if arm else DEFAULTS['EG_VNET']
    POS.LV.CAL = arm['cal'] if arm else DEFAULTS['cal']
    return arm['name'] if arm else None
def turn(msg):
    import position as POS
    req = msg['request']
    fmt = (msg.get('room') or '').split('-')[1] if (msg.get('room') or '').count('-') >= 2 else None   # battle-<format>-<id>
    # the Eval bar's fitted default spreads for the opponent (spreads.FITTED), per format from limits.json fitted_spreads, read every
    # decision. On the bot's own 376 games, the bot's side at its real sets (2026-10-13): Bo3 hits dealt observed / predicted 0.985 -> 0.995,
    # in the predicted range 72.0% -> 77.3% (z +3.9), hits taken 0.975 -> 0.991 (z +0.5): on. Bo1 both a little worse (z -0.8, -1.2): off
    # and (2026-12-19) the Eval bar's M-D table for Reg M-D games (spreads.FIT_MD, limits.json fitted_spreads_md; it needs fitted_spreads too)
    import spreads; LIM = json.load(open(os.path.join(ROOT, 'bot', 'limits.json')))
    spreads.FITTED = bool((LIM.get('fitted_spreads') or {}).get(fmt or '', False)); spreads.FIT_MD = bool((LIM.get('fitted_spreads_md') or {}).get(fmt or '', False))
    net_arm(msg, fmt, POS)
    if req.get('forceSwitch'): return {'choice': POS.replacement(req, msg['log'], msg['side'], team=(msg.get('team') or {}).get('sets')), 'note': 'replacement'}
    specs, info = POS.build(msg['log'], req, msg['side'], topk=POS.back_row_k(fmt), team=(msg.get('team') or {}).get('sets'),
                            back=POS.back_engine_of(fmt), room=msg.get('room'))   # back: off unless limits.json back_engine has the format
    cap = json.load(open(os.path.join(ROOT, 'bot', 'limits.json'))).get('protect_chain_cap')
    choice, note, value = POS.decide(specs, req, msg['side'], log=msg['log'], cap=cap, fmt=fmt, opening=(msg.get('team') or {}).get('opening'))
    # a lost game is forfeited rather than played out (the user: Protect-stalling a lost position is what would annoy people most):
    # the planner's value rescaled to a real win chance as the eval bar does (log-odds x CAL), under limits.json's forfeit_below. CAL is
    # the Eval bar's, fitted for the engine and net the bot runs (live.CAL: 0.676 for v31 + the h64 net); until the outside review
    # (2026-10-14) it was v25's 0.7538 with egvalue9_sym2, which forfeited a little early (raw 0.4%: 1.5% instead of 2.3%)
    real = 1 / (1 + math.exp(-POS.LV.CAL * math.log(max(1e-6, value) / max(1e-6, 1 - value))))
    below = json.load(open(os.path.join(ROOT, 'bot', 'limits.json'))).get('forfeit_below', 0.0)
    # value and real go back to the client, which keeps them per turn in games.jsonl ("wc"; the user, 2026-11-08: is the bot misjudging
    # rain, or is rain a bad matchup?)
    if real < below: return {'forfeit': True, 'note': f'forfeit: win chance {100 * real:.1f}% (value {100 * value:.1f}%)', 'value': value, 'real': real}
    return {'choice': choice, 'note': note + (f" hyp {info.get('hyp', [])[:1]}" if info.get('need') else ''), 'value': value, 'real': real}
def main():
    for line in sys.stdin:
        line = line.strip()
        if not line: continue
        try:
            msg = json.loads(line)
            if msg['type'] in ('preview', 'turn') and msg.get('log') and msg.get('side'):
                # no open team sheets (Bo1): the opponent's sets guessed from the commonest real sheets and what the game has shown,
                # written into the log as a sheet (bot/bo1.py); our own sheet from our team. Logs that have sheets are left as they are.
                import bo1
                opp = 'p2' if msg['side'] == 'p1' else 'p1'
                msg['log'] = bo1.inject(list(msg['log']), opp, (msg.get('team') or {}).get('sets'), msg['side'])
            if msg['type'] == 'pack': out({'packed': pack(msg['sets'])})
            elif msg['type'] == 'preview': out(preview(msg))
            elif msg['type'] == 'turn': out(turn(msg))
            else: out({'error': 'unknown type'})
        except Exception as e:
            err(traceback.format_exc()); out({'error': repr(e)})
if __name__ == '__main__': main()
