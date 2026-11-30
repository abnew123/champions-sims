"""Which ladder games have bots in them (the user, 2026-11-30, after the Stuttgart score: the ladder source, at half the weight, had
the risers far below every tournament source; "yes" to testing whether that is the bots that fill the ladder since Showdown's bot
opt-in, 2026-10-20 6:49 pm EDT, and whether human-only or higher-rated ladder games track in-person events better).

Showdown pairs a bot account (isUserBot) only with other bots or with humans who opted in (/allowbots); the replays don't carry the
flag, so an account is labelled a bot if
  named     its name has "bot" in it, or
  linked    from Oct 20 on it played 10+ games and 90%+ of its opponents were bots (named or linked; repeated until stable):
            a human who never opted in meets no bots at all, an opted-in human meets both.
Reads the saved replays (pssim/replays_protect, predictor/replays), M-C only. Writes per game id the two sides' labels, no names:
  predictor/ladder_bots.json {"<game id>": [p1, p2]} with 0 human, 1 named bot, 2 linked bot
  teamsearch/bin/teamsearch-py predictor/ladder_bots.py
"""
import os, re, sys, json, glob, time, calendar, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = [os.path.join(ROOT, 'pssim', 'replays_protect'), os.path.join(HERE, 'replays')]
OUT = os.path.join(HERE, 'ladder_bots.json'); LOG = os.path.join(HERE, 'ladder_bots.log')
OPTIN = calendar.timegm((2026, 10, 20, 22, 49, 0))          # 6:49 pm EDT
MIN_GAMES, SHARE = 10, 0.9

def say(s):
    with open(LOG, 'a') as f: f.write(f"{time.strftime('%I:%M %p')} {s}\n")

def read(path):
    names, t = {}, None
    with open(path, encoding='utf-8', errors='replace') as f:
        for l in f:
            if l.startswith('|player|'):
                p = l.rstrip('\n').split('|')
                if len(p) > 3 and p[3]: names[p[2]] = re.sub(r'[^a-z0-9]', '', p[3].lower())
            elif l.startswith('|t:|') and t is None: t = int(l[4:])
            if t is not None and len(names) == 2: break
    return names, t

def main():
    files = sorted({os.path.basename(f): f for d in SRC for f in glob.glob(os.path.join(d, '*.log'))}.values())
    files = [f for f in files if re.search(r'regmc', os.path.basename(f)) and not os.path.basename(f).startswith(('smogtours', 'eternity'))]
    say(f"ladder bots: {len(files)} M-C ladder replays")
    G = []
    for k, f in enumerate(files, 1):
        n, t = read(f)
        if 'p1' in n and 'p2' in n and t: G.append((os.path.basename(f)[:-4], t, n['p1'], n['p2']))
        if k % 10000 == 0: say(f"  score (ladder bots, reading): {k}/{len(files)} games, 0 min")
    named = {x for _, _, a, b in G for x in (a, b) if 'bot' in x}
    bots = set(named); opp = collections.defaultdict(list)
    for _, t, a, b in G:
        if t >= OPTIN: opp[a].append(b); opp[b].append(a)
    for it in range(10):
        new = {x for x, o in opp.items() if x not in bots and len(o) >= MIN_GAMES and sum(y in bots for y in o) >= SHARE * len(o)}
        if not new: break
        bots |= new
    lab = lambda x: 1 if x in named else 2 if x in bots else 0
    out = {gid: [lab(a), lab(b)] for gid, _, a, b in G}
    json.dump(out, open(OUT, 'w'))
    acc = {x for _, _, a, b in G for x in (a, b)}
    pre = [g for g in G if g[1] < OPTIN]; post = [g for g in G if g[1] >= OPTIN]
    side = lambda gs, f: sum(f(lab(a)) + f(lab(b)) for _, _, a, b in gs) / max(1, 2 * len(gs))
    say(f"ladder bots: {len(acc)} accounts, {len(named)} named bots, {len(bots) - len(named)} linked bots ({it + 1} passes); "
        f"bot share of ladder sheets before the opt-in {100 * side(pre, bool):.0f}% ({len(pre)} games), after {100 * side(post, bool):.0f}% ({len(post)} games)")
    wk = collections.defaultdict(list)
    for g in G: wk[time.strftime('%m-%d', time.gmtime(g[1] - (g[1] - 4 * 86400) % (7 * 86400)))].append(g)
    say("  by week (Thursday start): " + ', '.join(f"{w} {100 * side(v, bool):.0f}% of {len(v)}" for w, v in sorted(wk.items())))
    say("ladder bots done")

if __name__ == '__main__': main()
