"""Wait for Stuttgart's results (Limitless 0047), fetch the field, score the meta forecast (the user, 2026-11-28: "score it once day 2
results are up"; the forecast, made blind, is teamsearch/predictor/regional_meta.txt, commit cec3ed9).
Every 20 minutes: is the final played (last round 1 table with a winner, the round before it 2 tables) and are team sheets up (3 of 3
round-1 players checked)? Then the pairings and every player's sheet (fetch_field.py, player ids only) into stuttgart_*.json, then
predictor/regional_meta.py score. Gives up on Dec 4. Log: teamsearch/predictor/stuttgart_score.log (the progress page card).
  ../teamsearch/bin/teamsearch-py wait_stuttgart.py
"""
import os, sys, time, random, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_field as FF
EID = '0047'
FF.EV = {'Stuttgart': EID}
FF.PP, FF.FS, FF.FT = (os.path.join(FF.HERE, f) for f in ('stuttgart_pairings.json', 'stuttgart_sets.json', 'stuttgart_teams.json'))
TS = os.path.join(FF.ROOT, 'teamsearch'); LOG = os.path.join(TS, 'predictor', 'stuttgart_score.log')
GIVE_UP = time.mktime((2026, 12, 4, 12, 0, 0, 0, 0, -1))

def say(s):
    with open(LOG, 'a') as f: f.write(f"{time.strftime('%I:%M %p')} {s}\n")

def ready():
    R = FF.rounds(EID)
    if len(R) < 3: return False, f"{len(R)} rounds posted"
    last, before = FF.matches(EID, R[-1]), FF.matches(EID, R[-2])
    if not last or not before or len(last) != 1 or len(before) != 2 or not last[0][2]:
        return False, f"{len(R)} rounds posted, the final not played yet"
    first = FF.matches(EID, R[0]) or []
    ps = random.sample([p for t in first for p in t[:2] if p], 3)
    got = sum(1 for p in ps if len(FF.teamlist(EID, p) or []) == 6)
    return got == 3, f"{len(R)} rounds posted, final played; team sheets for {got} of 3 round-1 players checked"

def main():
    say("waiting for Stuttgart's Day 2 results (checks every 20 minutes)")
    while True:
        ok, why = ready()
        if ok: break
        if time.time() > GIVE_UP: say(f"stuttgart wait failed at {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}: results not up by Dec 4 ({why})"); sys.exit(1)
        say(f"paused until the results are up: {why} (next check in 20 minutes)"); time.sleep(1200)
    say(f"results up ({why}); fetching every round's pairings and every player's sheet")
    FF.LOG = LOG; FF.main()
    say("fetch done; scoring the forecast")
    r = subprocess.run([os.path.join(TS, 'bin', 'teamsearch-py'), os.path.join(TS, 'predictor', 'regional_meta.py'), 'score'], cwd=TS,
                       env=dict(os.environ, PYTHONPATH=os.path.join(FF.ROOT, '.venv', 'lib', 'python3.14', 'site-packages') + ':' + TS))
    if r.returncode: say(f"stuttgart score failed at {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}: exit {r.returncode}"); sys.exit(r.returncode)

if __name__ == '__main__': main()
