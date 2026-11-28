"""The M-C events after Louisville, for the Stuttgart meta forecast (the user, 2026-11-28: predict Stuttgart's Day 1 and Day 2 meta
without looking at it; these five give the forecast more events to be backtested on). Same pages and politeness as fetch_field.py,
into their own files so the regional sims' inputs stay as they were:
  later_pairings.json {event: {"rounds": ...}}, later_sets.json {"<event>|<pid>": six sets}, later_teams.json [{event, pid, six, arch}]
  ../teamsearch/bin/teamsearch-py fetch_later.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_field as FF
FF.EV = {'São Paulo': '0046', 'Gdańsk': '0044', 'Buenos Aires': '0045', 'Puebla': '0043', 'Nice': '0042'}
FF.PP, FF.FS, FF.FT = (os.path.join(FF.HERE, f) for f in ('later_pairings.json', 'later_sets.json', 'later_teams.json'))
if __name__ == '__main__': FF.main()
