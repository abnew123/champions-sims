"""How each Pokemon of the Regidrago six plays (the user, 2026-12-03: "Can you go through some games and let me know how each mon
actually plays out? What moves are more commonly used, when does a Mon faint without doing anything, etc").
Replays one team's scoring games from md_ladder_test.py / md_ladder_lead.py (seed 930000; the forced Regidrago + Whimsicott lead and
the free brings) with spectator logs (BATTLE_SDLOG=1). Same jobs and seed keys, so each game is the scored game (checked: a replayed
result that differs from the scored one is counted). Per Pokemon of mine, from the logs:
  - games brought / led / on the field, turns on the field
  - moves used (share of its moves), switch-outs, misses and moves blocked by Protect
  - damage dealt (sum of % of the target's HP, direct hits only: no Life Orb, weather, poison or recoil), KOs (the last direct hit)
  - fainted, turn fainted, fainted before using a move, fainted "without doing anything" (no damage dealt, no Tailwind set, no
    Encore or Trick landed), and who knocked it out
  - items used up (Focus Sash, White Herb), Charizard's Mega turn, Whimsicott's Tailwind turns, turn-1 moves of the lead
  bin/teamsearch-py backtest/md_ladder_games.py [team (sure-hit; raichu: md_ladder_raichu.py's; basculegion etc.: md_ladder_swap.py's)]  -> backtest/md/ladder_test/games_<team>.json and games_<team>.txt,
                                                                     log backtest/md/ladder_games.log
"""
import os, sys, re, json, glob, time, hashlib, threading, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import md_ladder_test as T
PM, E = T.PM, T.E
LOG = os.path.join(HERE, 'md', 'ladder_games.log'); SEED = 930000
def say(s):
    with open(LOG, 'a') as f: f.write(f"{time.strftime('%I:%M %p')} {s}\n")

def brings_hash(b): return hashlib.md5(json.dumps({k: (list(v[0]), list(v[1])) for k, v in b.items()}, sort_keys=True).encode()).hexdigest()[:8]

def replay(name, variant, brings):
    gids = T.TEAMS[name]; h = brings_hash(brings)
    src = os.path.join(T.TS, 'runs', f"pool_{E.sim()}_{h}_{SEED}_ec{PM.E_C}_{E.team_key(gids)}")
    jobs = json.load(open(os.path.join(src, 'jobs.json'))); so = [d for d in glob.glob(os.path.join(src, 'out_*')) if '.stale' not in d][0]
    scored = [json.load(open(os.path.join(so, f'{i}.json')))['rows'][0]['v'] for i in range(len(jobs))]
    label = f'gameslog_{E.sim()}_{h}_{SEED}'; d = os.path.join(T.TS, 'runs', f'{label}_{E.team_key(gids)}'); t0 = time.time(); res = {}
    th = threading.Thread(target=lambda: res.update(rows=E.run_jobs_raw(gids, jobs, 1, SEED, T.THREADS, label,
                          extra=dict(TS_ENGINE_DATA=PM.FULL, SEED_PER_JOB='1', BATTLE_SDLOG='1')))); th.start()
    while th.is_alive():
        th.join(60)
        n = sum(len(glob.glob(os.path.join(o, '*.json'))) for o in glob.glob(os.path.join(d, 'out_*')) if '.stale' not in o)
        say(f"  score ({variant}): {n}/{len(jobs)} games, {round((time.time() - t0) / 60)} min")
    rows = res['rows']; mism = sum(abs(r['rows'][0]['v'] - v) > 1e-9 for r, v in zip(rows, scored))
    say(f"  {variant}: {len(rows)} games replayed, {mism} with a result other than the scored game's")
    return jobs, rows, mism

HP = re.compile(r'^(\d+)/(\d+)')
def parse(job, row, A, variant):
    """one game into the per-Pokemon tallies A[species]"""
    sd = row['rows'][0].get('sdlog') or []; v = row['rows'][0]['v']; mine = [s['species'] for s in job['mine']]; theirs = [s['species'] for s in job['theirs']]
    act = {'p1a': mine[0], 'p1b': mine[1], 'p2a': theirs[0], 'p2b': theirs[1]}; hp = {}; last_hit = {}; cur = None; turn = 0; up = False; acc = collections.Counter()
    g = {m: dict(on=m in mine[:2], enter=1 if m in mine[:2] else None, moves=0, dmg=0.0, did=False, fnt=None, ko=0) for m in mine}
    t1 = {}
    def who(tok): s = tok.split(': ', 1); return s[0][:3], s[1] if len(s) > 1 else ''
    for l in sd:
        p = l.split('|')
        if len(p) < 2: continue
        k = p[1]
        if k == 'turn': turn = int(p[2]); cur = None; up = False
        elif k == 'upkeep': cur = None; up = True
        elif k in ('switch', 'drag'):
            sl, nm = who(p[2]); prev = act.get(sl)
            if sl[:2] == 'p1':
                if prev in g and g[prev]['fnt'] is None and prev != nm: A[prev]['switch_out'][variant] += 1
                if nm in g and not g[nm]['on']: g[nm]['on'] = True; g[nm]['enter'] = turn + up
            if sl[:2] == 'p1' and turn == 1 and prev in g and prev in mine[:2] and prev not in t1: t1[prev] = 'switch out' if g[prev]['fnt'] is None else 'fainted'
            act[sl] = nm; cur = None; acc[(sl[:2], nm)] = 0
        elif k == 'move':
            sl, nm = who(p[2]); cur = (sl[:2], nm, p[3])
            if sl[:2] == 'p1' and nm in g:
                g[nm]['moves'] += 1; A[nm]['moves'][variant][p[3]] += 1
                if turn == 1: t1[nm] = p[3]
        elif k == '-damage':
            sl, nm = who(p[2]); m = HP.match(p[3]); key = (sl[:2], nm)
            if not m: continue
            new, mx = int(m.group(1)), int(m.group(2)); old = hp.get(key, mx); hp[key] = new
            direct = cur and not any('[from]' in x for x in p[4:]) and cur[0] != sl[:2]
            if direct:
                last_hit[key] = cur
                if cur[0] == 'p1' and cur[1] in g: g[cur[1]]['dmg'] += 100 * max(0, old - new) / mx; g[cur[1]]['did'] = True
        elif k == '-heal':
            sl, nm = who(p[2]); m = HP.match(p[3])
            if m: hp[(sl[:2], nm)] = int(m.group(1))
        elif k == '-miss' and cur and cur[0] == 'p1' and cur[1] in g:
            A[cur[1]]['miss'][variant][cur[2]] += 1
            if acc[('p1', cur[1])] < 0: A[cur[1]]['miss_acc_drop'][variant][cur[2]] += 1
        elif k in ('-unboost', '-boost') and len(p) > 4 and p[3] == 'accuracy':
            sl, nm = who(p[2]); acc[(sl[:2], nm)] += int(p[4]) * (1 if k == '-boost' else -1)
        elif k in ('-clearallboost', '-clearboost', '-clearnegativeboost'):
            if k == '-clearallboost': acc.clear()
            else: sl, nm = who(p[2]); acc[(sl[:2], nm)] = 0
        elif k == '-activate' and cur and cur[0] == 'p1' and cur[1] in g and len(p) > 3 and p[2][:2] == 'p2' and \
                any(x in p[3] for x in ('Protect', 'Detect', 'Wide Guard', 'Spiky Shield', 'Baneful Bunker', 'King\'s Shield', 'Silk Trap', 'Burning Bulwark')):
            A[cur[1]]['blocked'][variant][cur[2]] += 1
        elif k == '-sidestart' and p[2].startswith('p1') and 'tailwind' in p[3].lower() and cur and cur[1] in g:
            g[cur[1]]['did'] = True; A[cur[1]]['tailwind_turn'][variant][turn] += 1
        elif k == '-start' and p[2][:2] == 'p2' and len(p) > 3 and 'Encore' in p[3] and cur and cur[0] == 'p1' and cur[1] in g:
            g[cur[1]]['did'] = True; A[cur[1]]['landed'][variant]['Encore'] += 1
        elif k == '-item' and p[2][:2] == 'p2' and any('Trick' in x for x in p[4:]) and cur and cur[0] == 'p1' and cur[1] in g:
            g[cur[1]]['did'] = True; A[cur[1]]['landed'][variant]['Trick'] += 1
        elif k == '-mega' and p[2][:2] == 'p1':
            sl, nm = who(p[2])
            if nm in g: A[nm]['mega_turn'][variant][turn] += 1
        elif k == '-enditem' and p[2][:2] == 'p1':
            sl, nm = who(p[2])
            if nm in g: A[nm]['item_used'][variant][p[3] + (' (knocked off)' if any('Knock Off' in x for x in p[4:]) else '')] += 1
        elif k == 'cant' and p[2][:2] == 'p1':
            sl, nm = who(p[2])
            if nm in g: A[nm]['cant'][variant][p[3]] += 1
            if nm in g and turn == 1 and nm in mine[:2] and nm not in t1: t1[nm] = f"can't move ({p[3]})"
        elif k == 'faint':
            sl, nm = who(p[2]); key = (sl[:2], nm)
            if sl[:2] == 'p1' and nm in g:
                g[nm]['fnt'] = turn; A[nm]['killer'][variant][last_hit[key][1] + ' ' + last_hit[key][2] if key in last_hit else 'no direct hit (residual or recoil)'] += 1
            elif sl[:2] == 'p2' and key in last_hit and last_hit[key][0] == 'p1' and last_hit[key][1] in g:
                g[last_hit[key][1]]['ko'] += 1
    for nm, x in g.items():
        a = A[nm]; c = a['c'][variant]; c['brought'] += 1; c['led'] += nm in mine[:2]; c['win_brought'] += v
        if not x['on']: continue
        c['on'] += 1; c['win_on'] += v; c['moves'] += x['moves']; c['dmg'] += x['dmg']; c['ko'] += x['ko']
        c['turns'] += (x['fnt'] if x['fnt'] is not None else turn) - x['enter'] + 1
        if x['fnt'] is not None:
            c['fainted'] += 1; c['fnt_turn'] += x['fnt']
            if x['moves'] == 0: c['fnt_no_move'] += 1
            if not x['did']: c['fnt_nothing'] += 1; c['win_fnt_nothing'] += v
    if mine[0] in t1 or mine[1] in t1: A['_lead']['t1'][variant][f"{mine[0]} {t1.get(mine[0], '(none)')} + {mine[1]} {t1.get(mine[1], '(none)')}"] += 1

def tally():
    dd = lambda f: collections.defaultdict(f)
    return collections.defaultdict(lambda: dict(c=dd(collections.Counter), moves=dd(collections.Counter), miss=dd(collections.Counter), miss_acc_drop=dd(collections.Counter),
        blocked=dd(collections.Counter), killer=dd(collections.Counter), tailwind_turn=dd(collections.Counter), landed=dd(collections.Counter),
        mega_turn=dd(collections.Counter), item_used=dd(collections.Counter), cant=dd(collections.Counter), switch_out=collections.Counter(),
        t1=dd(collections.Counter)))

def report(A, variants, order):
    out = []
    for nm in order:
        a = A[nm]; out.append(f"\n== {nm} ({T.SETS[[g for g in T.TEAMS[NAME] if T.SETS[g]['species'] == nm][0]]['item']}) ==")
        for vr in variants:
            c = a['c'][vr]
            if not c['brought']: continue
            on = c['on'] or 1; f = c['fainted'] or 1; mv = sum(a['moves'][vr].values()) or 1
            out.append(f"  [{vr}] brought {c['brought']} (won {100 * c['win_brought'] / c['brought']:.0f}%), led {c['led']}, on the field {c['on']} (won {100 * c['win_on'] / on:.0f}%); "
                       f"{c['turns'] / on:.1f} turns on the field, {c['moves'] / on:.1f} moves; dealt {c['dmg'] / on:.0f}% HP and {c['ko'] / on:.2f} KOs per game on the field")
            out.append(f"    moves: " + ', '.join(f"{m} {100 * n / mv:.0f}%" + (f" (missed {a['miss'][vr][m]}" + (f", {a['miss_acc_drop'][vr][m]} with its accuracy lowered" if a['miss_acc_drop'][vr][m] else '') + ")" if a['miss'][vr][m] else '') +
                       (f" (into Protect {a['blocked'][vr][m]})" if a['blocked'][vr][m] else '') for m, n in a['moves'][vr].most_common()) +
                       f"; switched out {a['switch_out'][vr]} times")
            out.append(f"    fainted in {100 * c['fainted'] / on:.0f}% of its games on the field (on turn {c['fnt_turn'] / f:.1f} on average); "
                       f"before using a move {c['fnt_no_move']}; without doing anything {c['fnt_nothing']} ({100 * c['fnt_nothing'] / on:.0f}% of its games; "
                       f"won {100 * c['win_fnt_nothing'] / (c['fnt_nothing'] or 1):.0f}% of those)")
            out.append(f"    knocked out by: " + ', '.join(f"{k} {n}" for k, n in a['killer'][vr].most_common(6)))
            for lab, key in (('Tailwind set on turn', 'tailwind_turn'), ('Mega on turn', 'mega_turn'), ('item used up', 'item_used'), ('landed', 'landed'), ("couldn't move", 'cant')):
                if a[key][vr]: out.append(f"    {lab}: " + ', '.join(f"{k} {n}" for k, n in sorted(a[key][vr].items(), key=lambda kv: -kv[1])[:8]))
    for vr in variants:
        if A['_lead']['t1'][vr]:
            out.append(f"\n[{vr}] turn-1 moves of the lead: " + '; '.join(f"{k}: {n}" for k, n in A['_lead']['t1'][vr].most_common(8)))
    return '\n'.join(out)

NAME = sys.argv[1] if len(sys.argv) > 1 else 'sure-hit'
SWAPS = {'basculegion': 'Basculegion', 'kingambit': 'Kingambit', 'incineroar': 'Incineroar', 'heatran': 'Heatran'}
def main():
    if NAME == 'raichu': import md_ladder_raichu                # adds the Raichu-Y set and six to T
    if NAME in SWAPS:                                        # md_ladder_swap.py: the Raichu six with Gholdengo replaced
        import md_ladder_swap as SW; T.TEAMS[NAME] = [f'rd/{SWAPS[NAME]}' if g == 'rd/Gholdengo' else g for g in SW.BASE]
    gids = T.TEAMS[NAME]; by_sp = {T.SETS[g]['species']: g for g in gids}
    sp = lambda bb: {k: ([by_sp[s] for s in l], [by_sp[s] for s in b]) for k, (l, b) in bb.items()}
    if NAME in SWAPS:
        sw = json.load(open(os.path.join(T.OUT, 'swap_result.json')))[SWAPS[NAME]]
        var = {'forced lead': sp(sw['forced']['brings']), 'free brings': sp(sw['free']['brings'])}
    elif NAME == 'raichu':                                   # md_ladder_raichu.py's six and brings
        rr = json.load(open(os.path.join(T.OUT, 'raichu_result.json')))
        var = {'forced lead': sp(rr['brings']['raichu forced']), 'free brings': sp(rr['brings']['raichu free'])}
    else:
        old = json.load(open(os.path.join(T.OUT, 'result.json'))); lead = json.load(open(os.path.join(T.OUT, 'lead_result.json')))
        var = {'forced lead': sp(lead['forced_brings'][NAME]), 'free brings': sp(old['brings'][NAME])}
    say(f"v51n1: the {NAME} Regidrago six's seed-{SEED} scoring games replayed with spectator logs (forced Regidrago + Whimsicott lead, then the free brings)")
    A = tally(); summary = {}
    for vr, b in var.items():
        jobs, rows, mism = replay(NAME, vr, b); summary[vr] = dict(games=len(rows), mismatched=mism, won=sum(r['rows'][0]['v'] for r in rows) / len(rows))
        for j, r in zip(jobs, rows): parse(j, r, A, vr)
    order = ['Regidrago', 'Whimsicott', 'Charizard' if NAME == 'sure-hit' else 'Raichu', SWAPS.get(NAME, 'Gholdengo'), 'Rillaboom', 'Sneasler']
    txt = '\n'.join(f"{vr}: {s['games']} games, won {100 * s['won']:.1f}% ({s['mismatched']} replays differ from the scored game)" for vr, s in summary.items()) + report(A, list(var), order)
    base = os.path.join(T.OUT, f'games_{NAME}')
    open(base + '.txt', 'w').write(txt + '\n')
    json.dump(dict(summary=summary, per_mon={nm: {k: (dict(v) if k == 'switch_out' else {vr: {str(x): n for x, n in c.items()} for vr, c in v.items()}) for k, v in A[nm].items()} for nm in order + ['_lead']}),
              open(base + '.json', 'w'), indent=1)
    say("games analysis done")

if __name__ == '__main__': main()
