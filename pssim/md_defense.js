// The reverse of md_survive.js (the user, 2026-12-03: "how many pokemon can we swap in to tank a hit of each type for the teams we've
// been discussing? and maybe what pokemon has the greatest coverage into our teams?"). The ladder Pokémon attack; ours take the hits.
//  - attackers: the 50 forms on 2%+ of M-D ladder sheets (md_survive.js), most common set, and the 4 moves most often on that set's
//    sheets; Mega Evolved when holding the stone; full HP (Dragon Energy, Eruption, Water Spout at full power); 0 fainted allies
//  - ours: the Raichu-Y six (Basculegion) and the sure-hit Charizard-Y six (Gholdengo), Megas Mega Evolved, Charizard's sun up,
//    Rillaboom's Grassy Terrain up, a Blissey beside each (spread moves take the spread cut), full HP
//  - exact Showdown damage, sure hits, no crits (always-crit moves still crit), the final move type (-ate abilities, Weather Ball)
//    from the engine; multi-hit moves summed (2-5 hit moves at 3 hits, Loaded Dice as the engine rolls it); Fake Out left out
//  Switch-ins (A): per type, the usage-weighted share of the ladder's hits of that type (each form's strongest move of that type) that
//    take under half of our Pokémon's HP on the highest roll; Sucker Punch fails on a switch-in.
//  Coverage into us (B): per ladder form, its best move into each of ours, hits to KO on the lowest roll (Whimsicott's Focus Sash
//    stops a one-hit KO from a single hit). Our Pokémon Tackle their own Blissey (so Sucker Punch works and nothing hits the attacker;
//    Splash would be Struggle for Assault Vest Rillaboom, fixed Dec 3).
//  bin/teamsearch-node pssim/md_defense.js  -> teamsearch/backtest/md/ladder_test/defense.json and defense.txt
'use strict';
process.env.MD_TEAM = 'charizard';
const SV = require('./md_survive.js'); const T = require('./t1sim.js'); const {Battle, Dex} = require('pokemon-showdown'); const dex = Dex.mod('champions');
const fs = require('fs'); const path = require('path');
const OUT = path.join(__dirname, '../teamsearch/backtest/md/ladder_test'); const CAP = 4;
const TEAMS = {'Raichu-Y six': SV.RAICHU, 'Charizard-Y six': SV.MINE};
const OURS = {}; for (const t of Object.values(TEAMS)) for (const m of t) OURS[m.species] = m;
const NEEDS_ATTACK = new Set(['suckerpunch', 'thunderclap']); const LEAVE_OUT = new Set(['fakeout']);

function hit(attacker, mv, mine, roll, theyAttack) {
  const b = T.fixMegas(new Battle({formatid: 'gen9championsdoublescustomgame', seed: [1, 2, 3, 4]}));
  b.randomizer = function (d) { return this.trunc(this.trunc(d * (100 - roll)) / 100); };
  b.actions.hitStepAccuracy = (targets) => targets.map(() => true);
  const smp = b.sample.bind(b); b.sample = a => a.length > 1 && a.every(x => typeof x === 'number') ? a[a.length >> 1] : smp(a);
  let got = null, type = null, n = 0;
  const inv = b.actions.hitStepInvulnerabilityEvent.bind(b.actions);
  b.actions.hitStepInvulnerabilityEvent = (targets, src, move) => { if (src === b.sides[0].active[0] && move.category !== 'Status') type = move.type; return inv(targets, src, move); };   // not the partner's Splash
  const gd = b.actions.getDamage.bind(b.actions);
  b.actions.getDamage = (src, tgt, move, sup) => {
    if (src.side === b.sides[0] && typeof move === 'object' && move.willCrit === undefined) move.willCrit = false;
    if (src.side === b.sides[0] && tgt === b.sides[1].active[0] && !n) tgt.hurtThisTurn = null;   // our own Life Orb recoil isn't being hurt (Assurance)
    const d = gd(src, tgt, move, sup);
    if (src.side === b.sides[0] && tgt === b.sides[1].active[0] && typeof d === 'number') { got = (got || 0) + d; n++; }
    return d;
  };
  b.setPlayer('p1', {name: 'Them', team: [T.toSet({...attacker, moves: [mv]}), SV.FILL, SV.FILL, SV.FILL]});
  b.setPlayer('p2', {name: 'Us', team: [T.toSet({...mine, moves: ['tackle']}), SV.FILL, SV.FILL, SV.FILL]});   // Tackle into our own Blissey: Assault Vest blocks Splash (Struggle)
  b.choose('p1', 'team 1234'); b.choose('p2', 'team 1234');
  const a = b.sides[0].active[0], us = b.sides[1].active[0];
  const tgt = m => ['normal', 'any', 'adjacentFoe'].includes(dex.moves.get(m).target) ? ' 1' : '';
  const c1 = `move 1${tgt(mv)}${a.canMegaEvo ? ' mega' : ''}, move 1`, c2 = `move 1 -2${us.canMegaEvo ? ' mega' : ''}, move 1`; void theyAttack;
  if (!b.choose('p1', c1) || !b.choose('p2', c2)) throw new Error(`bad choice ${c1} / ${c2}`);
  return {dmg: got, n, type, maxhp: us.maxhp, form: a.species.name};
}

// ladder forms, their most common set and its 4 most common moves
const usage = {}; for (const [form, f] of Object.entries(SV.forms)) usage[form] = f.n / SV.pool.length;
const FORMS = Object.keys(usage).filter(k => usage[k] >= 0.02).sort((a, b) => usage[b] - usage[a]);
const SETS = {};
for (const form of FORMS) {
  const key = SV.top(SV.forms[form].sets)[0][0]; const [species, item, ability, nature, evs] = JSON.parse(key); const mc = {};
  for (const e of SV.pool) for (const s of e.six) if (JSON.stringify([s.species, s.item, s.ability, s.nature, s.evs]) === key) for (const m of s.moves) mc[m] = (mc[m] || 0) + 1;
  SETS[form] = {species, item, ability, nature, evs, moves: SV.top(mc).slice(0, 4).map(([m]) => m)};
}

// tab[form][move][mine] = {lo, hi (% of our HP, null = no damage), n hits, type, sw (switch-in highest roll %, Sucker Punch fails)}
const t0 = Date.now(); const tab = {}; let nb = 0;
for (const form of FORMS) {
  tab[form] = {};
  for (const mv of SETS[form].moves) {
    const m = dex.moves.get(mv); if (m.category === 'Status' || LEAVE_OUT.has(m.id)) continue; tab[form][mv] = {};
    for (const [sp, mine] of Object.entries(OURS)) {
      const att = NEEDS_ATTACK.has(m.id);
      const lo = hit(SETS[form], mv, mine, 15, att), hi = hit(SETS[form], mv, mine, 0, att); nb += 2;
      const sw = att ? {dmg: null} : hi;                                // Sucker Punch fails on a switch-in
      const pc = r => r.dmg == null ? null : 100 * r.dmg / r.maxhp;
      tab[form][mv][sp] = {lo: pc(lo), hi: pc(hi), n: hi.n, type: hi.type || lo.type || m.type, sw: pc(sw)};
    }
  }
  process.stderr.write(`\r${FORMS.indexOf(form) + 1}/${FORMS.length} forms, ${nb} turns, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
}
process.stderr.write('\n');

// A: switch-ins by type
const TYPES = [...new Set(Object.values(tab).flatMap(t => Object.values(t).flatMap(o => Object.values(o).map(x => x.type))))].sort();
const A = {};
for (const ty of TYPES) {
  A[ty] = {carriers: 0, mons: {}};
  for (const sp of Object.keys(OURS)) {
    let w = 0, safe = 0, alive = 0; const pcts = [];
    for (const form of FORMS) {
      const ms = Object.keys(tab[form]).filter(mv => tab[form][mv][sp].type === ty); if (!ms.length) continue;
      const worst = Math.max(...ms.map(mv => tab[form][mv][sp].sw ?? 0));
      w += usage[form]; if (worst < 50) safe += usage[form]; if (worst < 100) alive += usage[form]; pcts.push([worst, usage[form], form]);
    }
    if (!w) continue; A[ty].carriers = w; pcts.sort((x, y) => x[0] - y[0]);
    let acc = 0, med = 0; for (const [p, u] of pcts) { acc += u; if (acc >= w / 2) { med = p; break; } }
    const top = pcts[pcts.length - 1];
    A[ty].mons[sp] = {safe: safe / w, alive: alive / w, median: med, worst: top[0], worst_by: top[2]};
  }
}
// B: coverage into us
const hko = p => p && p > 0 ? Math.min(CAP, Math.ceil(100 / p - 1e-9)) : CAP;
const B = {};
for (const form of FORMS) {
  B[form] = {};
  for (const sp of Object.keys(OURS)) {
    let best = null;
    for (const [mv, o] of Object.entries(tab[form])) { const x = o[sp]; if (!best || (x.lo ?? -1) > (best.lo ?? -1)) best = {move: mv, ...x}; }
    let h = best ? hko(best.lo) : CAP; if (sp === 'Whimsicott' && h === 1 && best.n === 1) h = 2;   // Focus Sash at full HP
    B[form][sp] = {h, ...best};
  }
}

const L = [`${FORMS.length} M-D ladder forms (2%+ of sheets), most common set and its 4 most common moves, attacking our Pokémon (Megas Mega Evolved,`,
  `Charizard's sun and Rillaboom's terrain up); exact Showdown damage, no crits. See pssim/md_defense.js.`, ''];
const sh = x => `${Math.round(100 * x)}`.padStart(3);
for (const [tn, team] of Object.entries(TEAMS)) {
  const sps = team.map(m => m.species);
  L.push(`== ${tn}: switch-ins by type ==`, `share of the ladder's hits of that type (each form's strongest, usage-weighted) that take under 50% on the highest roll`,
    `type       ladder mons/team  ${sps.map(s => s.slice(0, 10).padStart(11)).join('')}   under-50% on 85%+ of hits`);
  for (const ty of TYPES) {
    const r = A[ty]; if (!r.carriers) continue;
    const ok = sps.filter(s => r.mons[s].safe >= 0.85);
    L.push(`${ty.padEnd(10)} ${r.carriers.toFixed(2).padStart(8)}         ${sps.map(s => sh(r.mons[s].safe).padStart(10) + '%').join('')}   ${ok.length}: ${ok.join(', ') || '-'}`);
  }
  L.push('', `== ${tn}: ladder Pokémon with the most coverage into it (best move into each of ours, lowest roll) ==`,
    `form                 usage  2HKO OHKO  avg hits   ${sps.map(s => s.slice(0, 10).padStart(11)).join('')}`);
  const rows = FORMS.map(f => { const hs = sps.map(s => B[f][s].h); return {f, two: hs.filter(h => h <= 2).length, one: hs.filter(h => h <= 1).length, avg: hs.reduce((a, b) => a + b, 0) / hs.length}; })
    .sort((x, y) => y.two - x.two || x.avg - y.avg);
  for (const r of rows) L.push(`${r.f.padEnd(20)} ${(100 * usage[r.f]).toFixed(1).padStart(5)}%  ${String(r.two).padStart(3)}  ${String(r.one).padStart(3)}   ${r.avg.toFixed(2).padStart(6)}   ` +
    sps.map(s => { const x = B[r.f][s]; return `${x.h}${x.lo == null ? ' none' : ' ' + Math.round(x.lo) + '%'}`.padStart(11); }).join(''));
  L.push('', 'best move into each (lowest roll):');
  for (const r of rows.slice(0, 12)) L.push(`  ${r.f}: ` + sps.map(s => { const x = B[r.f][s]; return `${s} ${x.move} ${x.lo == null ? 'none' : Math.round(x.lo) + '-' + Math.round(x.hi) + '%'}`; }).join('; '));
  L.push('');
}
L.push('sets used: ' + FORMS.map(f => `${f} (${SETS[f].item}, ${SETS[f].ability}, ${SETS[f].nature}: ${SETS[f].moves.join(' / ')})`).join('; '));
fs.writeFileSync(OUT + '/defense.json', JSON.stringify({note: 'see pssim/md_defense.js', forms: FORMS.map(f => [f, usage[f]]), sets: SETS, tab, switch_ins: A, coverage: B}, null, 1));
fs.writeFileSync(OUT + '/defense.txt', L.join('\n') + '\n');
console.log(L.join('\n')); console.error(`${nb} turns, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
