"""M-C to M-D self-play (the user, 2026-12-02: "some self play would be good", the day M-D's species and items were announced),
step 1. Starts from Stuttgart's sheets (Nov 28-29, 980 players; regionals/stuttgart_sets.json, player ids only), the M-C meta
closest to M-D. Builds under backtest/md/:
  md_field.json       the starting field: Stuttgart's most common sixes, one sheet a player (at least MIN_PLAYERS, at most N_FIELD),
                      each as 6 grid ids (each species' most common set among that six's sheets), with its share of the sheets
  md_swap_pool.json   the climb's catalog (swap_pool.json's shape):
                        - the formes on >= MIN_USE of Stuttgart's sheets with their item clusters (build_mb.py's rules)
                        - M-D's new species and Megas (NEW, NEW_MEGA; the user's lists, 2026-12-02) with blind sets: build_mb.py's
                          v2 sets (blind2: 'balanced', 'offense'), plus an 'attacker' kind (four attacks, Choice Band / Specs or
                          Assault Vest, M-D's new items); a species with Toxic Boost, Guts, Poison Heal, Flare Boost, Quick Feet or
                          Marvel Scale also gets its sets with that ability and the matching Orb
                        - M-D's new items on M-C formes: each catalog forme's main set, if it has no Mega Stone, at most two
                          status moves and at least two attacks. Each status move is swapped for its best further attack, and the
                          item for Choice Band / Specs (by the set's attacking side) and for Assault Vest
                      blind entries carry blind=True and new='blind' (climb.py TS_FORCE_NEW screens one swap to each blind forme a
                      round). Item entries carry new='item' (TS_FORCE_ITEMS screens one swap to each new item a round), and
                      USER_SETS new='user' (TS_FORCE_ITEMS screens one swap to each a round).
  inject.json         hand-built sixes (INJECT) that selfplay.py adds to the field at its next scoring step
  md_blind.json       how each new set was chosen; prior_zero.json: the new base species (TS_PRIOR_ZERO); cells_md.txt: grid ids
                      without one-on-one cells; dex_md.json: dexdump.js's output
Learnsets:
  - Showdown's M-D launch learnsets (md/showdown_md_2026-12-02.json, SD_MD) for every species they cover, the new ones included.
    Before M-D went live (the run on v49n1, archived in md/run_v49n1/) M-C species used learnsets_champions_upstream.ts and the
    new species their Gen 9 learnsets; that gave Heatran Eruption, Seviper Infestation and Regice Aurora Veil, which M-D lacks.
  - A new species Showdown has no learnset for would take its Gen 9 learnset, cut to moves that some Champions species learns, or
    that in Gen 9 only M-D's new species learn (none now; Granbull and Porygon2 did, from 9:02 to 10:00 am on Dec 2).
Stats, types and abilities come from champions_data_full.json.
Spreads: Smogon's September M-C stats (TS_MOVESET), else the nature's role default.
Commander: no Tatsugiri + Dondozo pair is forced (the value net doesn't model Commander; Battle sim, 2026-12-02). Each set takes
Showdown's highest-rated ability.
  cd teamsearch && TS_MOVESET=../regionals/smogon_mc_2026-09_moveset.txt bin/teamsearch-py backtest/build_md.py     (DRY=1: print only)
"""
import json, os, re, sys, collections, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); TS = os.path.dirname(HERE); ROOT = os.path.dirname(TS)
sys.path.insert(0, TS); sys.path.insert(0, HERE)
import sets_lib as L
import build_lowelo_starts as B
from build_meta_candidates import gid_of
import build_mb as MB
B.UNPORTED = B.UNPORTED - {'Beat Up'}                              # ported in champ-battle v29 (Showdown-exact); the list there predates it
OUT = os.path.join(HERE, 'md')
SHEETS = os.path.join(ROOT, 'regionals', 'stuttgart_sets.json')
MIN_PLAYERS, N_FIELD, MIN_USE = 3, 16, 0.03
# Grumpig and Porygon-Z, not Granbull and Porygon2 (the user, 2026-12-02, via Battle sim: "yeah I think showdown is probably right on
# pokemon (grumpig over granbull and porygonz over porygon2)"); Greninja-Bond: legal on Showdown's M-D at launch
NEW = ['Grumpig', 'Flygon', 'Zangoose', 'Seviper', 'Kecleon', 'Regirock', 'Regice', 'Registeel', 'Regigigas', 'Regieleki', 'Regidrago',
       'Latias', 'Latios', 'Porygon-Z', 'Heatran', 'Cryogonal', 'Cobalion', 'Terrakion', 'Virizion', 'Greninja', 'Flamigo', 'Dondozo',
       'Tatsugiri', 'Tatsugiri-Droopy', 'Tatsugiri-Stretchy', 'Grafaiai', 'Greninja-Bond']
NEW_MEGA = ['Latias-Mega', 'Latios-Mega', 'Heatran-Mega', 'Tatsugiri-Curly-Mega', 'Tatsugiri-Droopy-Mega', 'Tatsugiri-Stretchy-Mega',
            'Greninja-Mega']                                     # Greninjite: legal on Showdown's M-D at launch
# Showdown's M-D launch data (play.pokemonshowdown.com/data/teambuilder-tables.js, its champions table, 2026-12-02 9:00 am ET):
# learnsets, legal species, Past items and moves. It had Grumpig and Porygon-Z where the user's image read Granbull and Porygon2;
# the user sided with Showdown. md_pool.py keeps the bots' teams to Showdown's list.
SD_MD = os.path.join(HERE, 'md', 'showdown_md_2026-12-02.json')
# hand-built sixes added to the field at ENTRY weight (selfplay.py reads md/inject.json at its next scoring step): pairs single swaps
# can't reach. 'doodle' (the user, 2026-12-02: "Grafaiai doodle + regigas could be interesting as well, although probably more as a
# meme"): Prankster Doodle copies a foe's ability onto Grafaiai and its partner, replacing Regigigas's Slow Start; with four of
# Stuttgart's most common six (mc1 without Basculegion and Mega Floette)
# The rest (2026-12-02, about 12:30 pm): a content creator's M-D strategy predictions (images the user shared, "he has some strategy
# predictions as well"), one six each on the field team nearest its idea; a string in 'add' is a grid id. The planner plays Commander
# as the engine does (the value net doesn't model it), Skill Swap at its partner always, and Beat Up at a Justified partner with
# PARTNER_EXTRA=1 (on in v50n1). Water into its own Mega Heatran (Water Compaction) comes only from spread moves like Surf.
# 'doodle''s Regigigas held Life Orb beside mc1's Life Orb Rillaboom until then (item clause); it holds Leftovers now.
_P = 'hand-built from a content creator\'s M-D prediction (shared by the user): '
INJECT = {'doodle': dict(base='mc1', drop=['Basculegion', 'Floette-Mega'], origin='hand-built: Doodle Grafaiai + Regigigas (the user)',
                         add=[dict(species='Grafaiai', item='Focus Sash', ability='Prankster', nature='Jolly', moves=['Doodle', 'Knock Off', 'Encore', 'Protect']),
                              dict(species='Regigigas', item='Leftovers', ability='Slow Start', nature='Adamant', moves=['Crush Grip', 'Knock Off', 'Drain Punch', 'Protect'])]),
          'commander': dict(base='mc1', drop=['Basculegion', 'Floette-Mega'], origin=_P + 'Dondozo + Tatsugiri (Commander)',
                            add=[dict(species='Dondozo', item='Leftovers', ability='Unaware', nature='Adamant', moves=['Order Up', 'Wave Crash', 'Earthquake', 'Protect']),
                                 dict(species='Tatsugiri', item='Focus Sash', ability='Commander', nature='Modest', moves=['Draco Meteor', 'Muddy Water', 'Icy Wind', 'Protect'])]),
          'dozo-poison': dict(base='mc9', drop=['Delphox-Mega', 'Sneasler'], origin=_P + 'Dondozo + Mortal Spin Glimmora (poison both foes, stall with Dondozo)',
                              add=[dict(species='Dondozo', item='Leftovers', ability='Unaware', nature='Impish', moves=['Wave Crash', 'Body Press', 'Curse', 'Protect']),
                                   dict(species='Glimmora', item='Focus Sash', ability='Toxic Debris', nature='Modest', moves=['Mortal Spin', 'Power Gem', 'Earth Power', 'Protect'])]),
          'tailwind-regidrago': dict(base='mc6', drop=['Basculegion', 'Kingambit'], origin=_P + 'Tailwind Whimsicott + Gholdengo + Choice Specs Regidrago',
                                     add=['Gholdengo#2', dict(species='Regidrago', item='Choice Specs', ability="Dragon's Maw", nature='Timid', moves=['Dragon Energy', 'Draco Meteor', 'Earth Power', 'Dragon Pulse'])]),
          'heatran-water': dict(base='mc9', drop=['Delphox-Mega', 'Floette-Mega', 'Sneasler'], origin=_P + 'Mega Heatran (Water Compaction) + Greninja\'s Surf; Scarf Flip Turn Basculegion and Sinistcha',
                                add=[dict(species='Heatran', item='Heatranite', ability='Flash Fire', nature='Modest', moves=['Heat Wave', 'Earth Power', 'Body Press', 'Protect']),
                                     dict(species='Greninja', item='Mystic Water', ability='Protean', nature='Timid', moves=['Surf', 'Water Shuriken', 'Dark Pulse', 'Protect']),
                                     'Basculegion#1']),
          'beatup-terrakion': dict(base='mc11', drop=['Whimsicott', 'Kingambit'], origin=_P + 'Beat Up Whimsicott + Justified Terrakion',
                                   add=[dict(species='Whimsicott', item='Focus Sash', ability='Prankster', nature='Timid', moves=['Beat Up', 'Tailwind', 'Moonblast', 'Protect']),
                                        dict(species='Terrakion', item='Sitrus Berry', ability='Justified', nature='Jolly', moves=['Close Combat', 'Rock Slide', 'High Horsepower', 'Protect'])]),
          'gigas-skillswap': dict(base='mc1', drop=['Basculegion', 'Floette-Mega'], origin=_P + 'Regigigas + Skill Swap Mega Starmie (Huge Power for Slow Start)',
                                  add=[dict(species='Regigigas', item='Leftovers', ability='Slow Start', nature='Adamant', moves=['Crush Grip', 'Knock Off', 'Drain Punch', 'Protect']),
                                       dict(species='Starmie', item='Starminite', ability='Natural Cure', nature='Timid', moves=['Skill Swap', 'Hydro Pump', 'Psychic', 'Protect'])])}
base_of = lambda m: m.replace('-Curly', '').rsplit('-Mega', 1)[0]
ORB = {'Toxic Boost': 'Toxic Orb', 'Poison Heal': 'Toxic Orb', 'Quick Feet': 'Toxic Orb', 'Guts': 'Flame Orb', 'Flare Boost': 'Flame Orb',
       'Marvel Scale': 'Flame Orb'}
CHOICE = {'Physical': 'Choice Band', 'Special': 'Choice Specs'}
# hand-written sets (new='user'; climb.py TS_FORCE_ITEMS screens one swap to each a round): the user's asks (2026-12-02, after the
# run started: "a rilla set with fake out / wood hammer / grassy glide / u turn", "maybe choice dragonite?"), and Adrenaline Orb
# Kingambit (Team search's pick: Intimidate is on 64% of Stuttgart's sheets; against it Defiant gives +2 Attack and the Orb +1 Speed;
# Stuttgart's most common Kingambit moves). Team search's Eviolite Porygon2 is gone: Eviolite is Past in Showdown's M-D data.
USER_SETS = [dict(species='Rillaboom', item='Assault Vest', ability='Grassy Surge', nature='Adamant', moves=['Fake Out', 'Wood Hammer', 'Grassy Glide', 'U-turn']),
             dict(species='Dragonite', item='Choice Band', ability='Inner Focus', nature='Adamant', moves=['Extreme Speed', 'Scale Shot', 'Stomping Tantrum', 'Iron Head']),
             dict(species='Kingambit', item='Adrenaline Orb', ability='Defiant', nature='Adamant', moves=['Kowtow Cleave', 'Sucker Punch', 'Swords Dance', 'Protect'])]
# a content creator's prediction of M-D's new-item holders (an image the user shared, 2026-12-02: "an interesting prediction ... for
# who might use the new items"), the holders not already in the catalog; tested like the hand-written sets (new='user'). Moves:
# Stuttgart's most common for the species (Typhlosion-Hisui: Smogon's September M-C stats), minus status moves for the Vest.
# Identified from the image: Choice Band Basculegion, Garchomp, Arcanine-Hisui, Dragonite, Sneasler, Dragapult; Choice Specs
# Gholdengo, Regidrago, Regieleki (likely), Typhlosion-Hisui, Sylveon, Torkoal, Latios, Dragapult; Assault Vest Rillaboom,
# Kingambit, Tyranitar, Dragonite, Annihilape, Incineroar, Archaludon. Regidrago, Regieleki and Latios have blind Choice sets.
PRED_SETS = [dict(species='Dragapult', item='Choice Band', ability='Clear Body', nature='Jolly', moves=['Dragon Darts', 'Phantom Force', 'U-turn', 'Sucker Punch']),
             dict(species='Dragapult', item='Choice Specs', ability='Clear Body', nature='Timid', moves=['Draco Meteor', 'Shadow Ball', 'Thunderbolt', 'Flamethrower']),
             dict(species='Typhlosion-Hisui', item='Choice Specs', ability='Blaze', nature='Modest', moves=['Eruption', 'Shadow Ball', 'Heat Wave', 'Overheat']),
             dict(species='Torkoal', item='Choice Specs', ability='Drought', nature='Quiet', moves=['Eruption', 'Heat Wave', 'Earth Power', 'Weather Ball']),
             dict(species='Tyranitar', item='Assault Vest', ability='Sand Stream', nature='Adamant', moves=['Rock Slide', 'Knock Off', 'Low Kick', 'High Horsepower']),
             dict(species='Dragonite', item='Assault Vest', ability='Multiscale', nature='Adamant', moves=['Extreme Speed', 'Scale Shot', 'Stomping Tantrum', 'Fire Punch']),
             dict(species='Annihilape', item='Assault Vest', ability='Defiant', nature='Adamant', moves=['Rage Fist', 'Drain Punch', 'Ice Punch', 'Rock Slide'])]
NEW_ITEMS = ['Choice Band', 'Choice Specs', 'Assault Vest']
forme = lambda s: L.battle_forme(s['species'], s['item'])
# HP-scaled attacks (Eruption, Water Spout, Dragon Energy) stay out of blind2's Protect sets (they move after taking hits; the user,
# 2026-12-02, expects Heatran to be good, and Eruption, popular through Mega Camerupt, crowded out Heat Wave); the all-attack kind
# keeps them (the Choice Specs set that leads with one)
HP_SCALED = {'Eruption', 'Water Spout', 'Dragon Energy'}
_value2 = MB.value2
cat_of = lambda m: (L.DEX['moves'].get(L.idf(m)) or {}).get('category', 'Status')

def sheets():
    """{player id: six normalised sets} for Stuttgart's full sheets"""
    out = {}
    for pid, six in json.load(open(SHEETS)).items():
        if not six or len(six) != 6: continue
        ss = [L.normalize(dict(s, species=L.species_name(s['species']))) for s in six]
        if all(MB.ok_set(s) for s in ss): out[pid] = ss
    return out

def upstream():
    """(Showdown's Champions learnsets {species id: [move ids]}, every move id some Champions species learns): its M-D launch
    snapshot (SD_MD) when there is one, else the M-C file"""
    if os.path.exists(SD_MD):
        ls = json.load(open(SD_MD))['learnsets']; return ls, {x for v in ls.values() for x in v}
    s = open(os.path.join(HERE, 'learnsets_champions_upstream.ts')).read(); ls = {}
    for m in re.finditer(r'\n\t(\w+): \{\s*learnset: \{(.*?)\n\t\t\}', s, re.S): ls[m.group(1)] = re.findall(r'\n\t\t\t(\w+):', m.group(2))
    return ls, {x for v in ls.values() for x in v}

def gen9(names):
    """(Gen 9 move ids per species, the move ids that in Gen 9 only these species learn): signatures like Dragon Energy and Magma
    Storm, which no M-C species could have, so their absence from the Champions learnsets says nothing"""
    js = ("const {Dex} = require(process.argv[1]); const g = Dex.mod('gen9'); const names = JSON.parse(process.argv[2]);"
          "const mine = new Set(names.map(n => g.species.get(n).id)); const who = {}, learn = {};"
          "for (const [id, ls] of Object.entries(g.data.Learnsets)) { if (!ls.learnset) continue; const sp = g.species.get(id);"
          "const own = mine.has(id) || mine.has(g.toID(sp.baseSpecies)); for (const m of Object.keys(ls.learnset)) (who[m] = who[m] || new Set()).add(own); }"
          "for (const n of names) { const sp = g.species.get(n); const s = new Set();"
          "for (const id of [sp.id, g.toID(sp.baseSpecies), g.toID(sp.changesFrom || '')]) { const ls = id && g.data.Learnsets[id]; if (ls && ls.learnset) Object.keys(ls.learnset).forEach(m => s.add(m)); }"
          "learn[n] = [...s]; }"
          "console.log(JSON.stringify({learn, own: Object.keys(who).filter(m => !who[m].has(false))}));")
    r = subprocess.run(['node', '-e', js, os.path.join(ROOT, 'pssim', 'node_modules', 'pokemon-showdown'), json.dumps(names)],
                       check=True, capture_output=True, text=True)
    j = json.loads(r.stdout); return j['learn'], set(j['own'])

def dexdump(names, over):
    tmp, tov, out = (os.path.join(OUT, f) for f in ('.dex_in.json', '.dex_over.json', 'dex_md.json'))
    json.dump(sorted(set(names)), open(tmp, 'w'), ensure_ascii=False); json.dump(over, open(tov, 'w'), ensure_ascii=False)
    subprocess.run(['node', os.path.join(HERE, 'dexdump.js'), tmp, out, tov], check=True, capture_output=True); os.remove(tmp); os.remove(tov)
    return json.load(open(out))

def champions_d(name, d, base_d=None):
    """dexdump's entry with types, stats, abilities and the required item from champions_data_full.json (Showdown's ability ratings
    kept by name); a Mega learns its base forme's moves"""
    x = L.DEX['species'].get(L.idf(name))
    if not x or not (base_d or d): return d
    rate = dict((base_d or {}).get('abilities', {}), **((d or {}).get('abilities', {})))
    return dict(name=x['name'], types=x['types'], stats=x['stats'], abilities={a: rate.get(a) for a in x['abilities'].values()},
                requiredItem=x.get('requiredItem'), legalMB=True, moves=(base_d or d)['moves'])

def attack_pool(d):
    eng = lambda m: L.idf(m) in B.ENG['moves'] and m not in B.UNPORTED and m not in MB.EXCLUDE
    return {m: x for m, x in d['moves'].items() if eng(m) and x['cat'] != 'Status' and x['bp'] and ((x['acc'] >= 80 and x['pri'] >= 0) or m == 'Grassy Glide')}

def attacker(d, base_d, p, intim):
    """four attacks and no Protect, by blind2's values and category rule: the four best-scoring attacks, one per slot type, at least
    one STAB; Choice Band / Specs and Assault Vest. Megas keep their stone, so they get none"""
    if d['requiredItem']: return []
    mv = attack_pool(d); ab = d['abilities']
    ability = max(ab, key=lambda a: (ab[a] or 0, -list(ab).index(a)))
    V = {m: _value2(m, x, d, ability, intim) for m, x in mv.items()}; V = {m: v for m, v in V.items() if v}
    def best3(cat):
        out, keys = [], set()
        for m in sorted((m for m in V if mv[m]['cat'] == cat), key=lambda m: -V[m][0]):
            if V[m][1] in keys: continue
            out.append(V[m][0]); keys.add(V[m][1])
            if len(out) == 3: break
        return sum(out)
    cat = 'Physical' if best3('Physical') >= best3('Special') else 'Special'
    att = {m: v for m, v in V.items() if mv[m]['cat'] == cat}
    if not att: return []
    top = max(v[0] for v in att.values()); an = {m: v[0] / top for m, v in att.items()}
    pp = lambda m: max(p.get(m, 0.3), 0.3) if att[m][2] else p.get(m, 0.3)
    score = {m: max(pp(m), 0.5 * an[m] + 0.5 * pp(m)) for m in att}
    out, keys = [], set()
    for m in sorted(att, key=lambda m: (-score[m], m)):
        if att[m][1] in keys: continue
        out.append(m); keys.add(att[m][1])
        if len(out) == 4: break
    if len(out) < 4: return []
    stab = [m for m in att if att[m][1][0] in d['types']]
    if stab and not any(m in stab for m in out):
        out[out.index(min(out, key=lambda m: score[m]))] = max(stab, key=lambda m: an[m])
    st = d['stats']; phys = cat == 'Physical'
    nat = ('Brave' if phys else 'Quiet') if st['spe'] <= 50 else ('Jolly' if phys else 'Timid') if st['spe'] >= 80 else ('Adamant' if phys else 'Modest')
    return [dict(species=d['name'], item=it, ability=ability, nature=nat, moves=list(out), kind='attacker', fallback=False) for it in (CHOICE[cat], 'Assault Vest')]

def orbs(d, sets):
    """for each Orb ability the species has, its non-fallback sets with that ability and the Orb"""
    out = []
    for a in d['abilities']:
        if a not in ORB: continue
        for s in sets:
            if s['fallback'] or s['item'] in (ORB[a],): continue
            o = dict(s, ability=a, item=ORB[a], kind=s['kind'] + '-orb')
            if not any(o['moves'] == x['moves'] and o['ability'] == x['ability'] for x in out): out.append(o)
    return out

def item_variants(f, d, intim):
    """M-D's new items on an M-C set (B.full): no Mega Stone, at least two attacks; each status move (at most two) gives way to its
    best further attack on the set's attacking side (a new slot type); then Choice Band / Specs and Assault Vest. (Two status moves
    allowed from 2026-12-02, the user expecting Choice Sylveon: Calm Mind / Detect / Hyper Voice / Moonblast)"""
    if (L.DEX['items'].get(L.idf(f['item'] or ''), {}) or {}).get('megaStone') or not d: return []
    status = [m for m in f['moves'] if cat_of(m) == 'Status']; atk = [m for m in f['moves'] if cat_of(m) != 'Status']
    if len(status) > 2 or len(atk) < 2: return []
    n = collections.Counter(cat_of(m) for m in atk)
    cat = max(('Physical', 'Special'), key=lambda c: (n[c], d['stats']['atk' if c == 'Physical' else 'spa']))
    moves = list(atk)
    if status:
        mv = attack_pool(d)
        V = {m: _value2(m, x, d, f['ability'], intim) for m, x in mv.items() if x['cat'] == cat}; V = {m: v for m, v in V.items() if v}
        keys = {V[m][1] for m in atk if m in V} | {((L.DEX['moves'].get(L.idf(m)) or {}).get('type'), False) for m in atk}
        for m in sorted(V, key=lambda m: -V[m][0]):
            if len(moves) == 4: break
            if m not in moves and V[m][1] not in keys: moves.append(m); keys.add(V[m][1])
        if len(moves) < 4: return []
    return [dict(species=f['species'], item=it, ability=f['ability'], nature=f['nature'], moves=moves) for it in (CHOICE[cat], 'Assault Vest')
            if it != f['item']]

def main():
    assert os.environ.get('TS_MOVESET', '').endswith('smogon_mc_2026-09_moveset.txt'), 'run with TS_MOVESET=../regionals/smogon_mc_2026-09_moveset.txt'
    os.makedirs(OUT, exist_ok=True)
    SH = sheets(); full = [dict(six=v) for v in SH.values()]; nplay = len(SH)
    newset = {L.idf(x) for x in NEW}
    leaked = sorted({s['species'] for v in SH.values() for s in v if L.idf(s['species']) in newset})
    if leaked: print('M-D species already on Stuttgart sheets:', leaked)
    per = {}
    for pid, six in SH.items():
        for s in six: per[(pid, json.dumps(s, sort_keys=True))] = (pid, s)
    sets = [s for _, s in per.values()]; users = collections.defaultdict(set)
    for pid, s in per.values(): users[forme(s)].add(pid)
    LS, ALL = upstream()
    names = sorted({forme(s) for s in sets} | {s['species'] for s in sets} | set(NEW) | {base_of(m) for m in NEW_MEGA})
    over = {}
    for n in names:
        sid = L.idf(n.split('-Mega')[0]); bid = L.idf((L.DEX['species'].get(sid) or {}).get('base') or '')
        if sid in LS: over[n] = LS[sid]
        elif bid in LS: over[n] = LS[bid]                        # a forme Showdown files under its base species (Tatsugiri-Droopy)
    G9, OWN = gen9(NEW)                                          # the rest of M-D's: Gen 9 learnsets cut to Champions' moves and their own
    for n in NEW:
        if n not in over: over[n] = [m for m in G9[n] if m in ALL or m in OWN]
    dd = dexdump(names, over)
    for n in NEW: dd[n] = champions_d(n, dd.get(n))              # Champions' own types, stats and abilities
    if 'Crush Grip' in dd['Regigigas']['moves']:                 # power by the target's HP: valued at its full 120 (Battle sim, v48)
        dd['Regigigas']['moves']['Crush Grip'] = dict(dd['Regigigas']['moves']['Crush Grip'], bp=120)
    for m in NEW_MEGA: dd[m] = champions_d(m, None, dd[base_of(m)])
    p, items = MB.priors(sets, dd)
    q, intim = MB.intimidate_rate(full)
    print(f"{nplay} Stuttgart sheets; Intimidate on {100 * q:.0f}% -> physical attacks x{intim:.3f} in the blind values")
    gid = {L.set_key({k: v for k, v in s.items() if k != 'regional_count'}): g for g, s in B.G.items()}
    nper = collections.Counter()
    for g in B.G:
        fid, n = g.rsplit('#', 1)
        if n.isdigit(): nper[fid] = max(nper[fid], int(n))
    # catalog: build_mb.py's rules on Stuttgart's sets
    by = collections.defaultdict(list)
    for s in sets: by[forme(s)].append(s)
    swap, mains = [], []
    for fm, ss in sorted(by.items(), key=lambda kv: -len(users[kv[0]])):
        if len(users[fm]) < MIN_USE * nplay: continue
        its = collections.Counter(s['item'] for s in ss)
        clusters = [i for i, c in its.most_common() if c >= 0.25 * len(ss)][:2] or [its.most_common(1)[0][0]]
        one_item = its.most_common(1)[0][1] >= 0.85 * len(ss)
        fallbacks = [] if one_item else [i for i, c in its.most_common() if i and i not in clusters and c >= 0.05 * len(ss)]
        for it in clusters + fallbacks:
            cs = [s for s in ss if s['item'] == it]; nat = collections.Counter(s['nature'] for s in cs).most_common(1)[0][0]
            cs2 = [s for s in cs if s['nature'] == nat]; ab = collections.Counter(s['ability'] for s in cs2).most_common(1)[0][0]
            mv = collections.Counter(tuple(sorted(s['moves'])) for s in cs2).most_common(1)[0][0]
            ex = next(s for s in cs2 if tuple(sorted(s['moves'])) == mv)
            f = B.full(dict(species=ex['species'], item=it, ability=ab, nature=nat, moves=list(ex['moves'])))
            if not B.runnable(f): print('  catalog set skipped (engine):', fm, it); continue
            swap.append(dict(forme=fm, use=round(100 * len(users[fm]) / nplay, 1), cluster_share=round(100 * len(cs) / len(ss)),
                             gid=gid_of(f, gid, nper), fallback=it in fallbacks, one_item=one_item))
            if it == clusters[0]: mains.append((fm, f))
    nb = len(swap); why = {}
    def add(f, name, kind, fallback, new, one_item):
        f = B.full({k: v for k, v in f.items() if k not in ('kind', 'fallback')})
        if not B.runnable(f): print('  not runnable:', name, f['item'], f['moves'], f['ability']); return
        g = gid_of(f, gid, nper)
        if any(x['gid'] == g for x in swap): return
        why[g] = dict(forme=name, kind=kind, fallback=fallback, new=new)
        swap.append(dict(forme=forme(f), use=0.0, cluster_share=50, gid=g, fallback=fallback, one_item=one_item, new=new, **({'blind': True} if new == 'blind' else {})))
    for name in NEW + NEW_MEGA:
        d = dd.get(name)
        if not d or not d.get('moves'): print('no data for', name); continue
        base_d = dd.get(base_of(name)) if name in NEW_MEGA else None
        ex = MB.EXCLUDE; MB.EXCLUDE = ex | HP_SCALED                    # blind2 reads EXCLUDE from build_mb's namespace
        ss = MB.blind2(name, d, base_d, p, items, intim); MB.EXCLUDE = ex
        ss += attacker(d, base_d, p, intim); ss += orbs(d, ss)
        for s in ss: add(s, name, s['kind'], s['fallback'], 'blind', bool(d['requiredItem']))
    nblind = len(swap) - nb
    for fm, f in mains:
        for v in item_variants(f, dd.get(fm) or dd.get(f['species']), intim): add(v, fm, 'item ' + v['item'], False, 'item', False)
    for u in USER_SETS: add(u, u['species'], 'hand-written', False, 'user', False)
    for u in PRED_SETS: add(u, u['species'], 'predicted holder', False, 'user', False)
    # starting field
    six_players = collections.defaultdict(set)
    for pid, six in SH.items(): six_players[frozenset(forme(s) for s in six)].add(pid)
    field = {}
    for six, ps in sorted(six_players.items(), key=lambda t: (-len(t[1]), sorted(t[0]))):
        if len(field) == N_FIELD or len(ps) < MIN_PLAYERS: break
        cnt = collections.defaultdict(collections.Counter)
        for pid in sorted(ps):                                      # sorted: ties go to the earliest sheet, not to set order
            for s in SH[pid]: cnt[forme(s)][json.dumps(s, sort_keys=True)] += 1
        team = [B.full(json.loads(cnt[fm].most_common(1)[0][0])) for fm in sorted(six)]
        if not all(B.runnable(f) for f in team): print('  field six skipped (engine):', sorted(six)); continue
        field[f"mc{len(field) + 1}"] = dict(gids=[gid_of(f, gid, nper) for f in team], players=len(ps), share=len(ps) / nplay, species=[forme(f) for f in team])
    if os.path.exists(os.path.join(OUT, 'sp_state.json')): field = json.load(open(os.path.join(OUT, 'md_field.json')))
    has = lambda g: all(os.path.exists(os.path.join(TS, 'mx', 'out', t, g.replace('/', '_') + '.json')) for t in ('tr', 'notr'))
    need = sorted({x['gid'] for x in swap} | {g for t in field.values() for g in t['gids']}); miss = [g for g in need if not has(g)]
    print(f"catalog: {nb} Stuttgart sets ({len({x['forme'] for x in swap[:nb]})} formes) + {nblind} blind sets for "
          f"{len({x['forme'] for x in swap[nb:nb + nblind]})} new formes + {sum(x.get('new') == 'item' for x in swap)} new-item sets on M-C formes"
          f" + {sum(x.get('new') == 'user' for x in swap)} hand-written or predicted; "
          f"field {len(field)} sixes ({100 * sum(t['share'] for t in field.values()):.1f}% of Stuttgart's sheets); {len(miss)} sets need cells")
    for n, t in field.items(): print(f"  {n} {100 * t['share']:4.1f}%  " + ', '.join(t['species']))
    inject = {}
    for n, t in INJECT.items():
        fs = [B.full(a) for a in t['add'] if not isinstance(a, str)]
        if not all(B.runnable(f) for f in fs): print('  inject skipped (engine):', n, [f['species'] for f in fs if not B.runnable(f)]); continue
        keep = [g for g, fm in zip(field[t['base']]['gids'], field[t['base']]['species']) if fm not in t['drop']]
        it = iter(fs); gids = keep + [a if isinstance(a, str) else gid_of(next(it), gid, nper) for a in t['add']]
        held = [B.G[g]['item'] for g in gids if B.G[g]['item']]; bases = {(L.DEX['species'].get(L.idf(B.G[g]['species'])) or {}).get('base') or B.G[g]['species'] for g in gids}
        if len(gids) != 6 or len(set(held)) != len(held) or len(bases) != 6: print('  inject skipped (not a legal six):', n, gids); continue
        inject[n] = dict(gids=gids, origin=t['origin'])
    need = sorted(set(need) | {g for t in inject.values() for g in t['gids']}); miss = [g for g in need if not has(g)]
    if os.environ.get('DRY') == '1':
        for g, w in why.items(): print(f"  {w['new']:5} {w['forme']:22} {w['kind']:18} {B.G[g]['item']:14} {B.G[g]['ability']:13} {B.G[g]['nature']:8} {', '.join(B.G[g]['moves'])}")
        print('DRY=1: nothing written'); return
    json.dump(B.G, open(B.GPATH + '.tmp', 'w'), indent=0); os.replace(B.GPATH + '.tmp', B.GPATH)      # a running self-play reads it
    json.dump(swap, open(os.path.join(OUT, 'md_swap_pool.json'), 'w'), indent=1)
    if os.path.exists(os.path.join(OUT, 'sp_state.json')): print('field kept: md_field.json is the running self-play\'s start (sp_state.json)')
    else: json.dump(field, open(os.path.join(OUT, 'md_field.json'), 'w'), indent=1)
    json.dump(dict(priors={m: round(x, 3) for m, x in sorted(p.items(), key=lambda t: -t[1])}, items={r: c.most_common(8) for r, c in items.items()},
                   sets={g: dict(why[g], set=B.G[g]) for g in why}), open(os.path.join(OUT, 'md_blind.json'), 'w'), indent=1, ensure_ascii=False)
    json.dump(sorted({L.DEX['species'][L.idf(x)]['name'] for x in NEW}), open(os.path.join(OUT, 'prior_zero.json'), 'w'), ensure_ascii=False)
    json.dump(inject, open(os.path.join(OUT, 'inject.json'), 'w'), indent=1)
    open(os.path.join(OUT, 'cells_md.txt'), 'w').write('\n'.join(miss) + ('\n' if miss else ''))

if __name__ == '__main__': main()
