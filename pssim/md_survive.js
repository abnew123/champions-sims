// Which M-D ladder Pokémon survive the Raichu-Y Regidrago six's best hits most easily (the user, 2026-12-03: "which Pokémon survive
// our best hits the easiest"). Exact damage from Showdown's Champions engine, one turn per (our attacker, move, ladder Pokémon):
//  - the ladder Pokémon: each form's (species, or its Mega) most common sheet set on the saved M-D Bo3 ladder (pool.json), at full HP,
//    Mega Evolved when it holds its stone, using Splash; its own switch-in weather or terrain stays up; its Intimidate is undone
//  - our side: the six of md_ladder_swap.py (Raichu Mega Evolves the same turn); Dragon Energy at full HP as a spread hit (a Blissey
//    beside the target), Rillaboom's own Grassy Terrain up, Last Respects with 0 and with 2 fainted allies
//  - lowest and highest damage roll, no crits, sure hits; damage before Focus Sash / Sturdy / Disguise (flagged) and before HP caps
//  bin/teamsearch-node pssim/md_survive.js [min usage %, default 2]  -> teamsearch/backtest/md/ladder_test/survive.json and survive.txt
'use strict';
const T = require('./t1sim.js'); const {Battle, Dex} = require('pokemon-showdown'); const dex = Dex.mod('champions');
const fs = require('fs'); const path = require('path');
T.MEGA_ABILITY.heatranmega = 'Water Compaction';     // Showdown's M-D launch (live): Mega Heatran is Water Compaction; this package's data says Flash Fire
const OUT = path.join(__dirname, '../teamsearch/backtest/md', process.env.LT_DIR || 'ladder_test');   // LT_DIR: a later pool (md_ladder_pool.py)
const MINUSE = Number(process.argv[2] || 2) / 100;

const S = (species, item, ability, nature, evs, moves) => ({species, item, ability, nature, evs, moves});
const RAICHU = [
  S('Raichu', 'Raichunite Y', 'Lightning Rod', 'Timid', [32, 0, 11, 0, 0, 23], ['Zap Cannon', 'Focus Blast', 'Fake Out', 'Protect']),
  S('Regidrago', 'Life Orb', "Dragon's Maw", 'Timid', [2, 0, 0, 32, 0, 32], ['Dragon Energy', 'Dragon Pulse', 'Earth Power', 'Protect']),
  S('Whimsicott', 'Focus Sash', 'Prankster', 'Timid', [2, 0, 0, 32, 0, 32], ['Tailwind', 'Moonblast', 'Encore', 'Protect']),
  S('Rillaboom', 'Assault Vest', 'Grassy Surge', 'Adamant', [32, 32, 0, 0, 2, 0], ['Fake Out', 'Wood Hammer', 'Grassy Glide', 'U-turn']),
  S('Sneasler', 'White Herb', 'Unburden', 'Adamant', [2, 32, 0, 0, 0, 32], ['Fake Out', 'Close Combat', 'Dire Claw', 'Protect']),
  S('Basculegion', 'Choice Scarf', 'Adaptability', 'Adamant', [2, 32, 0, 0, 0, 32], ['Last Respects', 'Wave Crash', 'Aqua Jet', 'Flip Turn']),
];
const S6 = RAICHU.filter(m => !['Raichu', 'Basculegion'].includes(m.species));
const TEAMS = {raichu: RAICHU,                                                                     // MD_TEAM=charizard: the sure-hit Charizard-Y six of md_ladder_test.py
  charizard: [S('Charizard', 'Charizardite Y', 'Blaze', 'Modest', [28, 0, 13, 1, 0, 24], ['Heat Wave', 'Weather Ball', 'Solar Beam', 'Protect']),
              S('Gholdengo', 'Choice Specs', 'Good as Gold', 'Modest', [17, 0, 0, 17, 0, 32], ['Make It Rain', 'Shadow Ball', 'Power Gem', 'Trick']), ...S6]};
const TEAM = process.env.MD_TEAM || 'raichu', MINE = TEAMS[TEAM], SUF = TEAM === 'raichu' ? '' : '_' + TEAM;
const FILL = T.toSet({species: 'Blissey', item: '', ability: 'naturalcure', moves: ['splash'], nature: 'Bold', evs: [0, 0, 0, 0, 0, 0]});
const SHIELD_ITEMS = new Set(['focussash']), SHIELD_ABIL = new Set(['sturdy', 'disguise', 'iceface']);

// our attacks: [label, move slot, fainted allies]
const ATTACKS = [];
for (const me of MINE) me.moves.forEach((m, i) => {
  const mv = dex.moves.get(m); if (mv.category === 'Status') return;
  if (mv.id === 'lastrespects') for (const f of [0, 2]) ATTACKS.push({me, slot: i, move: m, fainted: f, label: `${m} (${f} fainted)`, cond: f > 0});
  else ATTACKS.push({me, slot: i, move: m, fainted: 0, label: m, cond: false});
});

function damage(atk, foeSet, roll) {
  const b = T.fixMegas(new Battle({formatid: 'gen9championsdoublescustomgame', seed: [1, 2, 3, 4]}));
  b.randomizer = function (d) { return this.trunc(this.trunc(d * (100 - roll)) / 100); };       // roll 0 = highest, 15 = lowest
  b.actions.hitStepAccuracy = (targets) => targets.map(() => true);
  const gd = b.actions.getDamage.bind(b.actions); let got = null;
  b.actions.getDamage = (src, tgt, move, sup) => {
    if (src.side === b.sides[0] && typeof move === 'object') move.willCrit = false;
    const d = gd(src, tgt, move, sup); if (src.side === b.sides[0] && tgt === b.sides[1].active[0] && typeof d === 'number') got = d; return d;
  };
  b.setPlayer('p1', {name: 'Us', team: [T.toSet(atk.me), FILL, FILL, FILL]});
  b.setPlayer('p2', {name: 'Them', team: [foeSet, FILL, FILL, FILL]});
  b.choose('p1', 'team 1234'); b.choose('p2', 'team 1234');
  for (const p of b.sides[0].active) p.clearBoosts();                                              // undo their Intimidate
  b.sides[0].totalFainted = atk.fainted || 0;
  const us = b.sides[0].active[0], them = b.sides[1].active[0];
  if (atk.hp) us.hp = Math.floor(us.maxhp * atk.hp);                                               // e.g. Dragon Energy at half HP
  if (atk.noItem) us.item = '';                                                                    // e.g. Acrobatics after White Herb
  const mv = dex.moves.get(atk.move); const tgt = ['normal', 'any', 'adjacentFoe'].includes(mv.target) ? ' 1' : '';
  const fmv = dex.moves.get(foeSet.moves[0]); const ft = ['normal', 'any', 'adjacentFoe'].includes(fmv.target) ? ' 1' : '';   // a foe attack (for Sucker Punch) aims at our attacker
  const c1 = `move ${atk.slot + 1}${tgt}${us.canMegaEvo ? ' mega' : ''}, move 1`, c2 = `move 1${ft}${them.canMegaEvo ? ' mega' : ''}, move 1`;
  if (!b.choose('p1', c1) || !b.choose('p2', c2)) throw new Error(`bad choice ${c1} / ${c2}: ${b.sides.map(s => s.choice.error).join(' ')}`);
  return {dmg: got, maxhp: them.maxhp, form: them.species.name, ability: them.ability, weather: b.field.weather, terrain: b.field.terrain};
}

// ladder forms and their most common sheet set
const pool = JSON.parse(fs.readFileSync(OUT + '/pool.json')).entries;
const forms = {};
for (const e of pool) {
  const seen = new Set();
  for (const s of e.six) {
    const ms = dex.items.get(s.item).megaStone; const form = (ms && ms[s.species]) || s.species;
    if (seen.has(form)) continue; seen.add(form);
    const f = forms[form] = forms[form] || {n: 0, sets: {}, items: {}, abil: {}};
    f.n++; f.items[s.item] = (f.items[s.item] || 0) + 1; f.abil[s.ability] = (f.abil[s.ability] || 0) + 1;
    const k = JSON.stringify([s.species, s.item, s.ability, s.nature, s.evs]); f.sets[k] = (f.sets[k] || 0) + 1;
  }
}
const top = o => Object.entries(o).sort((a, b) => b[1] - a[1]);
module.exports = {damage, MINE, RAICHU, TEAM, SUF, FILL, forms, pool, top};
if (require.main === module) {
const rows = [];
const list = top(Object.fromEntries(Object.entries(forms).map(([k, v]) => [k, v.n]))).filter(([, n]) => n / pool.length >= MINUSE);
const t0 = Date.now();
for (const [form, n] of list) {
  const f = forms[form]; const [species, item, ability, nature, evs] = JSON.parse(top(f.sets)[0][0]);
  const foeSet = T.toSet({species, item, ability, nature, evs, moves: ['splash']});
  const hits = [];
  for (const atk of ATTACKS) {
    const lo = damage(atk, foeSet, 15), hi = damage(atk, foeSet, 0);
    hits.push({mon: atk.me.species, move: atk.label, cond: atk.cond, lo: lo.dmg, hi: hi.dmg, maxhp: hi.maxhp,
               pct: lo.dmg == null ? null : [100 * lo.dmg / hi.maxhp, 100 * hi.dmg / hi.maxhp]});
    var field = hi;
  }
  const real = hits.filter(h => h.pct && !h.cond);
  const best = real.sort((a, b) => b.pct[1] - a.pct[1])[0];
  const perMon = {};
  for (const h of hits) if (h.pct && (!perMon[h.mon] || h.pct[1] > perMon[h.mon].pct[1]) && !h.cond) perMon[h.mon] = h;
  const lr2 = hits.find(h => h.cond);
  const iSash = Object.entries(f.items).filter(([i]) => SHIELD_ITEMS.has(dex.toID(i))).reduce((s, [, c]) => s + c, 0) / f.n;
  const iAV = (f.items['Assault Vest'] || 0) / f.n;
  rows.push({form, usage: n / pool.length, sheets: n, set: {species, item, ability: dex.abilities.get(field.ability).name, nature, evs}, item_share: f.items[item] / f.n,
             sash_share: iSash, av_share: iAV, shield_ability: SHIELD_ABIL.has(field.ability), intimidate: (f.abil['Intimidate'] || 0) / f.n,
             weather: field.weather || null, terrain: field.terrain || null, best, per_mon: perMon, last_respects_2: lr2,
             ohko_sure: Object.values(perMon).filter(h => h.pct[0] >= 100).length, ohko_some: Object.values(perMon).filter(h => h.pct[1] >= 100).length,
             twohko: Object.values(perMon).filter(h => h.pct[0] >= 50).length, hits});
}
rows.sort((a, b) => a.best.pct[1] - b.best.pct[1]);
fs.writeFileSync(OUT + `/survive${SUF}.json`, JSON.stringify({note: 'see pssim/md_survive.js', sides: pool.length, rows}, null, 1));
const r0 = x => x.toFixed(0);
const L = [`${pool.length} M-D ladder sheets; forms on at least ${100 * MINUSE}% of them; most common set; easiest to survive first`,
  `best = our best unconditional hit (Last Respects at 0 fainted), lowest-highest roll; OHKO = our six that OHKO it on every roll / on some roll; 2HKO = our six that 2HKO on every roll`, ''];
for (const r of rows) {
  const notes = [];
  if (r.sash_share >= 0.1) notes.push(`Sash on ${r0(100 * r.sash_share)}% of sheets`);
  if (r.av_share >= 0.1 && r.set.item !== 'Assault Vest') notes.push(`AV on ${r0(100 * r.av_share)}%`);
  if (r.shield_ability) notes.push(r.set.ability + ' (survives one hit at full HP)');
  if (r.intimidate >= 0.5) notes.push('Intimidate (physical hits less)');
  if (r.weather) notes.push(r.weather); if (r.terrain && r.terrain !== 'grassyterrain') notes.push(r.terrain);
  const lr = r.last_respects_2 && r.last_respects_2.pct ? `; Last Respects (2 fainted) ${r0(r.last_respects_2.pct[0])}-${r0(r.last_respects_2.pct[1])}%` : '';
  L.push(`${r.form.padEnd(18)} ${(100 * r.usage).toFixed(1).padStart(4)}%  ${(r.set.item + ', ' + r.set.ability + ', ' + r.set.nature).padEnd(44)} best ${r.best.mon} ${r.best.move} ` +
    `${r0(r.best.pct[0])}-${r0(r.best.pct[1])}%  OHKO ${r.ohko_sure}/${r.ohko_some}  2HKO ${r.twohko}${lr}${notes.length ? '  [' + notes.join('; ') + ']' : ''}`);
  L.push('    ' + MINE.map(m => r.per_mon[m.species] ? `${m.species} ${r.per_mon[m.species].move} ${r0(r.per_mon[m.species].pct[0])}-${r0(r.per_mon[m.species].pct[1])}%` : `${m.species} none`).join(' | '));
}
const n2 = r => Object.values(r.per_mon).filter(h => h.pct[0] >= 50).length, wsum = l => l.reduce((t, r) => t + r.usage, 0) / wsum0, wsum0 = rows.reduce((t, r) => t + r.usage, 0);
const none = rows.filter(r => n2(r) === 0), one = rows.filter(r => n2(r) === 1);
L.push('', `team: ${MINE.map(m => m.species).join(', ')}; average number of the six that 2HKO a foe on every roll (usage-weighted): ${(rows.reduce((t, r) => t + r.usage * n2(r), 0) / wsum0).toFixed(2)}`,
  `no one 2HKOs (${(100 * wsum(none)).toFixed(1)}% of the usage-weighted field): ${none.map(r => r.form).join(', ') || '-'}`,
  `only one 2HKOs (${(100 * wsum(one)).toFixed(1)}%): ${one.map(r => `${r.form} (${Object.values(r.per_mon).find(h => h.pct[0] >= 50).mon})`).join(', ') || '-'}`);
fs.writeFileSync(OUT + `/survive${SUF}.txt`, L.join('\n') + '\n');
console.log(L.join('\n')); console.error(`${list.length} forms, ${ATTACKS.length} attacks, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
}
