"""Wait for Reg M-D on Showdown (the user, 2026-12-02: "is m-d live on showdown? if so we should turn the bots back on"): every 10
minutes, read the live server's format list (play.pokemonshowdown.com/data/formats.js) for a Champions VGC M-D format; exit when one is
there (the session that started it then tells Battle sim, which runs the bots). Gives up after 7 days. Log: predictor/wait_md.log.
  teamsearch/bin/teamsearch-py predictor/wait_md.py
"""
import os, re, time, urllib.request
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wait_md.log')
URL = 'https://play.pokemonshowdown.com/data/formats.js'

def say(s):
    with open(LOG, 'a') as f: f.write(f"{time.strftime('%I:%M %p')} {s}\n")

def md():
    try:
        with urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'champions-sims research (personal, low rate)'}), timeout=30) as r:
            s = r.read().decode('utf-8', 'replace')
    except Exception as e: return None, f"fetch failed ({type(e).__name__})"
    f = sorted(set(re.findall(r'\[Gen 9 Champions\][^"\']*Reg M-D[^"\']*', s)))
    return f, f"{len(f)} M-D formats"

t0 = time.time(); say("waiting for an M-D format on Showdown (checks every 10 minutes)")
while True:
    f, why = md()
    if f: say(f"M-D is on Showdown: {'; '.join(f)} (format ids: {', '.join(re.sub(r'[^a-z0-9]', '', x.lower()) for x in f)})"); break
    if time.time() - t0 > 7 * 86400: say(f"wait md failed at {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}: no M-D format in 7 days"); break
    say(f"paused until M-D is listed: {why} (next check in 10 minutes)"); time.sleep(600)
