// Is there any legal M-D Pokémon, set, nature and stat spread that one-shots all six of our team (the user, 2026-12-03: "is there a
// theoretical pokemon + set + nature + stat distribution that could ohko all 6? not necessarily one that sees any actual play"; "it
// must ohko over 50%. so an 95% accurate move that ohkos on 15 of 16 damage rolls counts. fissure does not count (unless the pokemon
// also has no guard or something similar)"). Ditto left out (the user: "outside of weird cases like ditto/smeargle"; Smeargle isn't legal).
//  - attackers: every legal species of Showdown's M-D list (showdown_md_2026-12-02.json), each ability, and each legal Mega; every
//    legal damaging move it learns; stat points 2 HP / 32 Atk / 32 SpA, Lonely (+Atk) or Mild (+SpA); items: Choice Band (Lonely),
//    Choice Specs (Mild), Life Orb, Wide Lens, Light Ball (Pikachu), Thick Club (Cubone, Marowak), or its Mega Stone. Loaded Dice,
//    Power Herb and Booster Energy aren't legal on M-D. Weaker damage items (Expert Belt, type boosters, Gems, Muscle Band, Wise
//    Glasses) can't beat Life Orb on a one-item set, so they're left out.
//  - targets: the Raichu-Y six (Basculegion) and the sure-hit Charizard-Y six (Gholdengo) of md_survive.js, Megas Mega Evolved,
//    Charizard's sun and Rillaboom's Grassy Terrain up when they're the target, a Blissey beside the target (spread moves take the
//    spread cut); our Pokémon Tackle their own Blissey (Sucker Punch works; nothing hits the attacker); turn 1, nothing fainted, no boosts, no crits
//    (always-crit moves still crit). Damage our Pokémon does to itself before the hit (Regidrago's Life Orb recoil) doesn't double
//    Assurance (the user, Dec 3: "it's not really an ohko in my eyes if the mon has to do damage to itself first via life orb")
//  - one-shot chance per target = accuracy (from the engine: abilities, Wide Lens, weather, No Guard; one-hit KO moves 30%) x the
//    chance the hit KOs over the 16 damage rolls; multi-hit moves: rolls independent per hit, 2-5 hit moves 35/35/15/15% (Skill Link
//    5), Triple Axel / Population Bomb stop at the first miss; Whimsicott's Focus Sash needs 2+ hits; Fickle Beam doubles 30% of the
//    time (it doubled every time before Dec 4). A target counts at over 50%.
//  - a set counts when four of its moves one-shot all six (Choice items allowed: each KO is its own turn 1)
//  bin/teamsearch-node pssim/md_ohko_all.js [workers, default 6]  -> teamsearch/backtest/md/ladder_test/ohko_all.json and .txt
'use strict';
process.env.MD_TEAM = 'charizard';
const SV = require('./md_survive.js'); const T = require('./t1sim.js'); const {Battle, Dex} = require('pokemon-showdown'); const dex = Dex.mod('champions');
const fs = require('fs'); const path = require('path'); const cp = require('child_process');
const OUT = path.join(__dirname, '../teamsearch/backtest/md/ladder_test'); const RUN = OUT + '/ohko_all_run'; const JOBS = OUT + '/ohko_all_jobs.json';
const LOG = path.join(__dirname, 'teamsearch-ohko.log');
const SD = JSON.parse(fs.readFileSync(path.join(__dirname, '../teamsearch/backtest/md/showdown_md_2026-12-02.json')));
const PI = new Set(SD.past_items), PM = new Set(SD.past_moves), LEGAL = new Set(SD.legal_species);
const OURS = {}; for (const m of [...SV.RAICHU, ...SV.MINE]) OURS[m.species] = m;
const TEAMS = {'Raichu-Y six': SV.RAICHU.map(m => m.species), 'Charizard-Y six': SV.MINE.map(m => m.species)};
const SASH = new Set(Object.values(OURS).filter(m => m.item === 'Focus Sash').map(m => m.species));
const NEEDS_ATTACK = new Set(['suckerpunch', 'thunderclap']); const SKIP = new Set(['fling', 'naturalgift']);
const EVS = [2, 32, 0, 32, 0, 0];

function jobs() {
  const out = [];
  for (const id of SD.legal_species) {
    const s = dex.species.get(id); if (!s.exists || s.battleOnly || s.isMega || s.name === 'Ditto') continue;
    const learn = SD.learnsets[s.id] || SD.learnsets[dex.toID(s.baseSpecies)]; if (!learn) { console.error('no learnset: ' + s.name); continue; }
    const moves = learn.filter(m => !PM.has(m)).map(m => dex.moves.get(m)).filter(m => m.exists && m.category !== 'Status' && !SKIP.has(m.id)).map(m => m.name);
    const groups = [];
    for (const ab of [...new Set(Object.values(s.abilities))]) {
      const cf = [['Choice Band', 'Lonely'], ['Choice Specs', 'Mild']];
      if (s.baseSpecies === 'Pikachu') cf.push(['Light Ball', 'Lonely'], ['Light Ball', 'Mild']);
      if (['Cubone', 'Marowak'].includes(s.baseSpecies)) cf.push(['Thick Club', 'Lonely']);
      groups.push({ability: ab, mega: null, base: cf, extra: [['Life Orb', 'Lonely'], ['Life Orb', 'Mild'], ['Wide Lens', 'Lonely'], ['Wide Lens', 'Mild']]});
    }
    for (const it of dex.items.all()) {
      if (!it.megaStone || PI.has(it.id) || !it.megaStone[s.name] || !LEGAL.has(dex.toID(it.megaStone[s.name]))) continue;
      groups.push({ability: Object.values(s.abilities)[0], mega: it.megaStone[s.name], base: [[it.name, 'Lonely'], [it.name, 'Mild']], extra: []});
    }
    out.push({species: s.name, moves, groups});
  }
  return out;
}

// one turn: per-hit damage on our Pokémon (it takes 1 a hit so every hit lands), the accuracy, the multi-hit rule
function battle(att, mv, mine, roll, opt = {}) {          // opt.atk: set the attacker's Attack stage after switch-in (e.g. -1 for an Intimidate)
  const b = T.fixMegas(new Battle({formatid: 'gen9championsdoublescustomgame', seed: [1, 2, 3, 4]}));
  b.randomizer = function (d) { return this.trunc(this.trunc(d * (100 - roll)) / 100); };
  let acc = 1, inAcc = false, info = null; const hits = [];
  b.randomChance = (n, d) => { if (inAcc) { acc = Math.min(acc, n / d); return true; } return opt.luck !== false; };   // opt.luck false: chance effects don't fire
  b.random = (m, n) => n === undefined ? 0 : n - 1;                                   // the most hits of a [a, b] range
  const smp = b.sample.bind(b); b.sample = a => a.length > 1 && a.every(x => typeof x === 'number') ? Math.max(...a) : smp(a);
  const ha = b.actions.hitStepAccuracy.bind(b.actions);
  b.actions.hitStepAccuracy = (tg, src, move) => { if (src !== b.sides[0].active[0]) return ha(tg, src, move); inAcc = true; try { return ha(tg, src, move); } finally { inAcc = false; } };
  const hl = b.actions.hitStepMoveHitLoop.bind(b.actions);
  b.actions.hitStepMoveHitLoop = (tg, src, move) => { if (src === b.sides[0].active[0]) info = {mh: move.multihit, ma: !!move.multiaccuracy}; return hl(tg, src, move); };
  const gd = b.actions.getDamage.bind(b.actions);
  b.actions.getDamage = (src, tgt, move, sup) => {
    if (src.side === b.sides[0] && typeof move === 'object' && move.willCrit === undefined) move.willCrit = false;
    if (src === b.sides[0].active[0] && tgt === b.sides[1].active[0] && !hits.length) tgt.hurtThisTurn = null;   // our own Life Orb recoil isn't being hurt (Assurance)
    const d = gd(src, tgt, move, sup);
    if (src === b.sides[0].active[0] && tgt === b.sides[1].active[0] && typeof d === 'number' && d > 0) { hits.push(d); return 1; }
    return d;
  };
  const att2 = NEEDS_ATTACK.has(dex.toID(mv));
  b.setPlayer('p1', {name: 'Them', team: [T.toSet({...att, moves: [mv]}), SV.FILL, SV.FILL, SV.FILL]});
  b.setPlayer('p2', {name: 'Us', team: [T.toSet({...mine, moves: ['tackle']}), SV.FILL, SV.FILL, SV.FILL]});   // into our own Blissey: Assault Vest blocks Splash (Struggle)
  b.choose('p1', 'team 1234'); b.choose('p2', 'team 1234');
  if (opt.atk != null) b.sides[0].active[0].boosts.atk = opt.atk;
  const a = b.sides[0].active[0], us = b.sides[1].active[0];
  const tgt = ['normal', 'any', 'adjacentFoe'].includes(dex.moves.get(mv).target) ? ' 1' : '';
  const c1 = `move 1${tgt}${a.canMegaEvo ? ' mega' : ''}, move 1`, c2 = `move 1 -2${us.canMegaEvo ? ' mega' : ''}, move 1`; void att2;
  if (!b.choose('p1', c1) || !b.choose('p2', c2)) return {hits: [], acc: 0, info: null, hp: us.maxhp, spe: [a.storedStats.spe, us.storedStats.spe]};
  return {hits, acc, info, hp: us.maxhp, spe: [a.storedStats.spe, us.storedStats.spe]};
}

// P(the first k hits add up to hp), each hit's roll independent: byRoll[r][i] = hit i's damage on roll r
function pSum(byRoll, k, hp) {
  let dist = new Map([[0, 1]]);
  for (let i = 0; i < k; i++) {
    const nd = new Map();
    for (const [s, q] of dist) for (let r = 0; r < 16; r++) { const v = Math.min(hp, s + byRoll[r][i]); nd.set(v, (nd.get(v) || 0) + q / 16); }
    dist = nd;
  }
  return dist.get(hp) || 0;
}
// one-shot chance (and the same with no Focus Sash): [p, praw, hiOK]
function evalHit(att, mv, sp) { return evalDef(att, mv, OURS[sp]); }
// the same into any defender set (Focus Sash or Sturdy at full HP need 2+ hits)
const CHANCE = {ficklebeam: 0.3};                                                         // moves whose power hangs on a chance roll
function evalDef(att, mv, mine, opt = {}) {
  const ch = CHANCE[dex.toID(mv)];
  if (ch && opt.luck === undefined) { const a = evalDef(att, mv, mine, {...opt, luck: true}), z = evalDef(att, mv, mine, {...opt, luck: false}); return [ch * a[0] + (1 - ch) * z[0], ch * a[1] + (1 - ch) * z[1], a[2]]; }
  const hi = battle(att, mv, mine, 0, opt); const n = hi.hits.length; const hp = hi.hp;
  if (!n || hi.hits.reduce((s, d) => s + d, 0) < hp) return [0, 0, false];
  const sash = mine.item === 'Focus Sash' || dex.toID(mine.ability) === 'sturdy';
  if (n === 1) {
    let lo = 0, hiR = 15;                                                                  // largest roll index that still KOs (0 does)
    if (battle(att, mv, mine, 15, opt).hits[0] >= hp) lo = 15;
    else { let a = 0, z = 15; while (z - a > 1) { const m = (a + z) >> 1; if ((battle(att, mv, mine, m, opt).hits[0] || 0) >= hp) a = m; else z = m; } lo = a; }
    const p = hi.acc * (lo + 1) / 16; void hiR;
    return [sash ? 0 : p, p, true];
  }
  const byRoll = [hi.hits]; for (let r = 1; r < 16; r++) { const h = battle(att, mv, mine, r, opt).hits; while (h.length < n) h.push(0); byRoll.push(h); }
  const {mh, ma} = hi.info || {}; let kd;
  if (Array.isArray(mh) && mh[0] === 2 && mh[1] === 5) kd = {2: 0.35, 3: 0.35, 4: 0.15, 5: 0.15};
  else if (Array.isArray(mh)) { kd = {}; for (let k = mh[0]; k <= mh[1]; k++) kd[k] = 1 / (mh[1] - mh[0] + 1); }
  else if (ma) { kd = {}; const q = hi.acc; for (let k = 1; k < n; k++) kd[k] = q ** (k - 1) * (1 - q); kd[n] = q ** (n - 1); }
  else kd = {[n]: 1};
  let p = 0, praw = 0;
  for (const [k, pk] of Object.entries(kd)) { const kk = Math.min(+k, n); const s = pSum(byRoll, kk, hp); praw += pk * s; if (kk >= 2) p += pk * s; }
  return [hi.acc * (sash ? p : praw), hi.acc * praw, true];
}

function runJob(j) {
  const res = {species: j.species, groups: []}; const mk = (ab, it, nat) => ({species: j.species, item: it, ability: ab, nature: nat, evs: EVS});
  for (const g of j.groups) {
    const gr = {ability: g.ability, mega: g.mega, configs: []}; const ok = {};                // ok[move|target]: a base config reaches 100% on the top roll
    for (const [it, nat] of g.base) {
      const P = {};
      for (const mv of j.moves) for (const sp of Object.keys(OURS)) {
        const [p, praw, hiOK] = evalHit(mk(g.ability, it, nat), mv, sp);
        if (hiOK) ok[mv + '|' + sp] = true; if (praw > 0) (P[mv] = P[mv] || {})[sp] = [+p.toFixed(4), +praw.toFixed(4)];
      }
      gr.configs.push({item: it, nature: nat, P});
    }
    for (const [it, nat] of g.extra) {
      const P = {};
      for (const key of Object.keys(ok)) { const [mv, sp] = key.split('|'); const [p, praw] = evalHit(mk(g.ability, it, nat), mv, sp); if (praw > 0) (P[mv] = P[mv] || {})[sp] = [+p.toFixed(4), +praw.toFixed(4)]; }
      gr.configs.push({item: it, nature: nat, P});
    }
    res.groups.push(gr);
  }
  return res;
}

// best four moves for a team: the most targets one-shot at over 50%, then the best weakest-target chance, then the best total
// (k = 0: with Focus Sash, 1: ignoring it)
function bestFour(P, team, k) {
  const cover = Object.entries(P).filter(([, o]) => team.some(sp => o[sp] && o[sp][k] > 0.5));
  const pr = (mv, sp) => (P[mv][sp] ? P[mv][sp][k] : 0);
  let best = {n: 0, min: -1, sum: -1, moves: [], hit: []}; const m = cover.length;
  const score = moves => { const ps = team.map(sp => Math.max(0, ...moves.map(mv => pr(mv, sp)))); const hit = team.filter((sp, i) => ps[i] > 0.5);
    return {n: hit.length, min: Math.min(...ps), sum: ps.reduce((x, y) => x + y, 0), moves, hit}; };
  const better = (x, y) => x.n !== y.n ? x.n > y.n : x.min !== y.min ? x.min > y.min + 1e-9 : x.sum !== y.sum ? x.sum > y.sum + 1e-9 : x.moves.length < y.moves.length;
  const rec = (i, chosen) => {
    if (chosen.length) { const s = score(chosen); if (better(s, best)) best = s; }
    if (chosen.length === 4) return;
    for (let x = i; x < m; x++) rec(x + 1, [...chosen, cover[x][0]]);
  };
  if (m <= 40) rec(0, []); else { cover.sort((x, y) => team.filter(sp => y[1][sp] && y[1][sp][k] > 0.5).length - team.filter(sp => x[1][sp] && x[1][sp][k] > 0.5).length); cover.length = 40; rec(0, []); }
  return best;
}

const hhmmss = () => new Date().toTimeString().slice(0, 8);
if (process.argv[2] === 'worker') {
  const [w, W] = [+process.argv[3], +process.argv[4]]; const J = JSON.parse(fs.readFileSync(JOBS));
  J.forEach((j, i) => { if (i % W !== w || fs.existsSync(`${RUN}/${i}.json`)) return; fs.writeFileSync(`${RUN}/${i}.json`, JSON.stringify(runJob(j))); });
  process.exit(0);
}
// Outrage, Thrash, Petal Dance, Raging Fury pick a random foe in doubles: half the chance on any one target (never over 50%).
// "Asterisk" moves, listed apart: Focus Punch (fails if the user is hit first) and moves that make the user faint.
const RANDOM_TARGET = mv => dex.moves.get(mv).target === 'randomNormal';
const ASTERISK = mv => { const m = dex.moves.get(mv); return m.id === 'focuspunch' || !!m.selfdestruct; };
module.exports = {jobs, battle, evalHit, evalDef, runJob, bestFour, OURS, TEAMS};
if (require.main !== module) return;
if (process.argv[2] === 'report') { finish(JSON.parse(fs.readFileSync(JOBS)), null); return; }    // re-read the saved results
const W = +(process.argv[2] || 6); const J = jobs(); fs.mkdirSync(RUN, {recursive: true}); fs.writeFileSync(JOBS, JSON.stringify(J));
fs.appendFileSync(LOG, `${hhmmss()} ${JOBS} -> ${RUN}, ${W} threads (Team search: can any legal M-D set one-shot all six?)\n`);
const t0 = Date.now(); let left = W;
for (let w = 0; w < W; w++) cp.fork(__filename, ['worker', w, W], {execPath: path.join(__dirname, '../teamsearch/bin/teamsearch-node')}).on('exit', code => { if (code) console.error(`worker ${w} exit ${code}`); if (--left === 0) finish(J, t0); });

function finish(J, t0) {
  const rows = [];
  for (let i = 0; i < J.length; i++) {
    const f = `${RUN}/${i}.json`; if (!fs.existsSync(f)) { console.error('missing ' + J[i].species); continue; }
    const r = JSON.parse(fs.readFileSync(f));
    for (const g of r.groups) for (const c of g.configs) {
      const P = {}; for (const [mv, o] of Object.entries(c.P)) P[mv] = RANDOM_TARGET(mv) ? Object.fromEntries(Object.entries(o).map(([t, v]) => [t, v.map(x => x / 2)])) : o;
      const clean = Object.fromEntries(Object.entries(P).filter(([mv]) => !ASTERISK(mv)));
      for (const [tn, team] of Object.entries(TEAMS)) for (const k of [0, 1]) for (const [kind, PP] of [['clean', clean], ['all', P]]) {
        const b = bestFour(PP, team, k); if (!b.n) continue;
        const probs = Object.fromEntries(team.map(t => [t, Math.max(0, ...b.moves.map(mv => (PP[mv] && PP[mv][t] ? PP[mv][t][k] : 0)))]));
        rows.push({team: tn, sash: k === 0, kind, form: g.mega || r.species, ability: g.mega ? '(Mega)' : g.ability, item: c.item, nature: c.nature, n: b.n,
                   moves: b.moves, missing: team.filter(t => !b.hit.includes(t)), probs, min: Math.min(...Object.values(probs)), sum: Object.values(probs).reduce((s, x) => s + x, 0)});
      }
    }
  }
  const L = ['Can any legal M-D set one-shot all six? Each target at over 50% (accuracy x damage rolls, multi-hit odds; no crits; random-target moves',
    'at half; Choice items allowed, each KO its own turn 1); "clean" = no Focus Punch and no self-KO moves. See pssim/md_ohko_all.js.', ''];
  const res = {note: 'see pssim/md_ohko_all.js', lists: {}};
  const show = (rs, n) => { const seen = new Set(), top = []; for (const r of rs) { const key = r.form + r.ability; if (seen.has(key)) continue; seen.add(key); top.push(r); if (top.length >= n) break; } return top; };
  const line = (r, team) => `  ${r.n}/${team.length}  ${r.form} (${r.ability}, ${r.item}, ${r.nature}): ${r.moves.join(' / ')}   ` +
    team.map(t => `${t} ${Math.round(100 * r.probs[t])}%`).join(', ') + (r.missing.length ? `   misses ${r.missing.join(', ')}` : '');
  const order = (a, b) => b.n - a.n || b.min - a.min || b.sum - a.sum;
  for (const [tn, team] of Object.entries(TEAMS)) {
    const pick = (sash, kind) => rows.filter(r => r.team === tn && r.sash === sash && r.kind === kind).sort(order);
    const clean = pick(true, 'clean'), all = pick(true, 'all'), raw = pick(false, 'clean'); const full = rs => rs.filter(r => r.n === team.length);
    const forms = rs => new Set(full(rs).map(r => r.form)).size;
    L.push(`== ${tn}: clean sets one-shotting all ${team.length}: ${full(clean).length} (${forms(clean)} Pokémon); with Focus Punch / self-KO moves: ${full(all).length} (${forms(all)} Pokémon);` +
      ` ignoring Whimsicott's Focus Sash (clean): ${full(raw).length} (${forms(raw)} Pokémon) ==`);
    const top = show(clean, 30); L.push('clean, by the weakest of the six:'); for (const r of top) L.push(line(r, team));
    const nc = show(clean.filter(r => !/^Choice/.test(r.item)), 12); L.push('', 'clean, no Choice item:'); for (const r of nc) L.push(line(r, team));
    const extra = show(full(all).filter(r => !full(clean).some(c => c.form === r.form)), 12); L.push('', 'only with Focus Punch or a self-KO move:'); for (const r of extra) L.push(line(r, team));
    L.push('');
    res.lists[tn] = {clean: top, no_choice: nc, asterisk_only: extra, counts: {clean: full(clean).length, all: full(all).length, no_sash: full(raw).length}};
  }
  fs.writeFileSync(OUT + '/ohko_all.json', JSON.stringify(res, null, 1)); fs.writeFileSync(OUT + '/ohko_all.txt', L.join('\n') + '\n');
  if (t0) fs.appendFileSync(LOG, `${hhmmss()} done: ${J.length} species in ${((Date.now() - t0) / 60000).toFixed(1)} min\n`);
  console.log(L.join('\n'));
}
