// Kingambit's Chople Berry vs Focus Sash, by exact damage (the user, 2026-12-13: "is there a simpler test we could do for sash vs
// chople? like in how many places do the hits actually differ? I imagine in many scenarios those two play out identically").
// The two items only differ when Kingambit is hit: Chople halves the first super-effective Fighting hit (once, at any HP); Sash
// leaves it at 1 HP after a single hit that would KO it from full HP (once, at full HP only; a multi-hit move gets through).
//  - attackers: md_defense.js's way on the Dec 2-13 pool (LT_DIR, default ladder_test_dec13): forms on 1%+ of M-D ladder sheets, most
//    common set and its 4 most common moves, Mega Evolved, full HP, a Blissey beside each side (spread moves take the spread cut),
//    exact Showdown damage, sure hits, no crits, no Intimidate, no terrain or weather but their own; Fake Out left out
//  - ours: Kingambit, Adamant 32 HP / 32 Atk / 2 SpD, full HP, holding Chople Berry or Focus Sash
//  bin/teamsearch-node pssim/md_kingambit_items.js -> teamsearch/backtest/md/<LT_DIR>/kingambit_items.json, .txt
'use strict';
process.env.LT_DIR = process.env.LT_DIR || 'ladder_test_dec13';
const SV = require('./md_survive.js'); const T = require('./t1sim.js'); const {Battle, Dex} = require('pokemon-showdown'); const dex = Dex.mod('champions');
const fs = require('fs'); const path = require('path');
const OUT = path.join(__dirname, '../teamsearch/backtest/md', process.env.LT_DIR); const MINUSE = 0.01;
const KG = item => ({species: 'Kingambit', item, ability: 'Defiant', nature: 'Adamant', evs: [32, 32, 0, 0, 2, 0], moves: ['tackle']});
const LEAVE_OUT = new Set(['fakeout']);

function hit(attacker, mv, mine, roll) {                                  // md_defense.js's hit(): one turn, their move into ours
  const b = T.fixMegas(new Battle({formatid: 'gen9championsdoublescustomgame', seed: [1, 2, 3, 4]}));
  b.randomizer = function (d) { return this.trunc(this.trunc(d * (100 - roll)) / 100); };
  b.actions.hitStepAccuracy = (targets) => targets.map(() => true);
  const smp = b.sample.bind(b); b.sample = a => a.length > 1 && a.every(x => typeof x === 'number') ? a[a.length >> 1] : smp(a);
  let got = null, type = null, n = 0;
  const inv = b.actions.hitStepInvulnerabilityEvent.bind(b.actions);
  b.actions.hitStepInvulnerabilityEvent = (targets, src, move) => { if (src === b.sides[0].active[0] && move.category !== 'Status') type = move.type; return inv(targets, src, move); };
  const gd = b.actions.getDamage.bind(b.actions);
  b.actions.getDamage = (src, tgt, move, sup) => {
    if (src.side === b.sides[0] && typeof move === 'object' && move.willCrit === undefined) move.willCrit = false;
    const d = gd(src, tgt, move, sup);
    if (src.side === b.sides[0] && tgt === b.sides[1].active[0] && typeof d === 'number') { got = (got || 0) + d; n++; }
    return d;
  };
  b.setPlayer('p1', {name: 'Them', team: [T.toSet({...attacker, moves: [mv]}), SV.FILL, SV.FILL, SV.FILL]});
  b.setPlayer('p2', {name: 'Us', team: [T.toSet(mine), SV.FILL, SV.FILL, SV.FILL]});
  b.choose('p1', 'team 1234'); b.choose('p2', 'team 1234');
  const a = b.sides[0].active[0], us = b.sides[1].active[0];
  const tgt = m => ['normal', 'any', 'adjacentFoe'].includes(dex.moves.get(m).target) ? ' 1' : '';
  const c1 = `move 1${tgt(mv)}${a.canMegaEvo ? ' mega' : ''}, move 1`, c2 = `move 1 -2, move 1`;     // Tackle into our own Blissey: Sucker Punch works
  if (!b.choose('p1', c1) || !b.choose('p2', c2)) throw new Error(`bad choice ${c1} / ${c2}`);
  return {dmg: got, n, type, maxhp: us.maxhp, hp: us.hp, form: a.species.name};
}

const usage = {}; for (const [form, f] of Object.entries(SV.forms)) usage[form] = f.n / SV.pool.length;
const FORMS = Object.keys(usage).filter(k => usage[k] >= MINUSE && k !== 'Kingambit').sort((a, b) => usage[b] - usage[a]);
const SETS = {};
for (const form of FORMS) {
  const key = SV.top(SV.forms[form].sets)[0][0]; const [species, item, ability, nature, evs] = JSON.parse(key); const mc = {};
  for (const e of SV.pool) for (const s of e.six) if (JSON.stringify([s.species, s.item, s.ability, s.nature, s.evs]) === key) for (const m of s.moves) mc[m] = (mc[m] || 0) + 1;
  SETS[form] = {species, item, ability, nature, evs, moves: SV.top(mc).slice(0, 4).map(([m]) => m)};
}
const pc = r => r.dmg == null ? 0 : 100 * r.dmg / r.maxhp;
const rows = []; const t0 = Date.now();
for (const form of FORMS) {
  for (const mv of SETS[form].moves) {
    const m = dex.moves.get(mv); if (m.category === 'Status' || LEAVE_OUT.has(m.id)) continue;
    const s = {lo: hit(SETS[form], mv, KG('Focus Sash'), 15), hi: hit(SETS[form], mv, KG('Focus Sash'), 0)};
    const c = {lo: hit(SETS[form], mv, KG('Chople Berry'), 15), hi: hit(SETS[form], mv, KG('Chople Berry'), 0)};
    const raw = [pc(s.lo), pc(s.hi)], ch = [pc(c.lo), pc(c.hi)], n = s.hi.n, type = s.hi.type || m.type;
    const ko = x => x[1] >= 100 ? (x[0] >= 100 ? 'always' : 'some rolls') : 'no';
    const sashKO = n > 1 ? ko(raw) : 'no';                               // Sash stops a single hit from full HP; a multi-hit move gets through
    const differ = ch[0] !== raw[0] || ch[1] !== raw[1];                  // Chople changed the damage (a super-effective Fighting hit)
    rows.push({form, use: usage[form], move: mv, type, n, raw, chople: ch, ko_noitem: ko(raw), ko_chople: ko(ch), ko_sash: sashKO, chople_acts: differ});
  }
}
// per form: its best move into Kingambit with each item (KO from full on the highest roll)
const per = {};
for (const r of rows) { const p = per[r.form] = per[r.form] || {use: r.use, chople: 'no', sash: 'no', noitem: 'no', moves: []}; p.moves.push(r);
  const better = (a, b) => ({always: 2, 'some rolls': 1, no: 0})[a] >= ({always: 2, 'some rolls': 1, no: 0})[b] ? a : b;
  p.chople = better(r.ko_chople, p.chople); p.sash = better(r.ko_sash, p.sash); p.noitem = better(r.ko_noitem, p.noitem); }
const W = Object.values(per).reduce((a, p) => a + p.use, 0);
const share = f => 100 * Object.values(per).filter(f).reduce((a, p) => a + p.use, 0) / W;
const fmt = x => `${Math.round(x[0])}-${Math.round(x[1])}%`;
const formsOf = e => new Set(e.six.map(s => { const ms = dex.items.get(s.item).megaStone; return (ms && ms[s.species]) || s.species; }));
const teams = f => 100 * SV.pool.filter(e => [...formsOf(e)].some(x => per[x] && f(per[x]))).length / SV.pool.length;   // forms under 1% count as no KO
const L = [`Kingambit (Adamant 32 HP / 32 Atk / 2 SpD) at full HP, hit once by each of ${FORMS.length} M-D ladder forms on 1%+ of sheets (${process.env.LT_DIR}),`,
  `most common set and its 4 most common moves; exact Showdown damage, no crits, no Intimidate. See pssim/md_kingambit_items.js.`, '',
  `ladder forms (weighted by how often they appear) with a move that KOs Kingambit from full HP in one hit, on the highest roll:`,
  `  no defensive item  ${share(p => p.noitem !== 'no').toFixed(1)}%`,
  `  Chople Berry       ${share(p => p.chople !== 'no').toFixed(1)}%`,
  `  Focus Sash         ${share(p => p.sash !== 'no').toFixed(1)}%   (only multi-hit moves get through)`,
  `forms where the two items differ on a one-hit KO from full: ${share(p => p.chople !== p.sash).toFixed(1)}%`,
  `ladder teams with at least one such form: no item ${teams(p => p.noitem !== 'no').toFixed(0)}%, Chople ${teams(p => p.chople !== 'no').toFixed(0)}% ` +
  `(${teams(p => p.chople === 'always').toFixed(0)}% on every roll), Sash ${teams(p => p.sash !== 'no').toFixed(0)}%`,
  `forms with a hit Chople halves (super-effective Fighting): ${share(p => p.moves.some(r => r.chople_acts)).toFixed(1)}%`, '',
  `form                  use   hits that KO from full (no item / Chople)                                 Chople halves`];
for (const [f, p] of Object.entries(per).sort((a, b) => b[1].use - a[1].use)) {
  const kos = p.moves.filter(r => r.ko_noitem !== 'no').map(r => `${r.move}${r.n > 1 ? ` x${r.n}` : ''} ${fmt(r.raw)}${r.chople_acts ? ` / ${fmt(r.chople)}` : ''}`);
  const ch = p.moves.filter(r => r.chople_acts && r.ko_noitem === 'no').map(r => `${r.move} ${fmt(r.raw)} -> ${fmt(r.chople)}`);
  if (!kos.length && !ch.length) continue;
  L.push(`${f.padEnd(20)} ${(100 * p.use).toFixed(1).padStart(5)}%  ${(kos.join('; ') || '-').padEnd(72)} ${ch.join('; ')}`);
}
L.push('', `forms not listed: no move KOs Kingambit from full and none is a super-effective Fighting hit, so the two items play alike against them`,
  `(until Kingambit has taken a hit: below full HP Sash does nothing, and Chople still halves its first super-effective Fighting hit).`);
fs.writeFileSync(path.join(OUT, 'kingambit_items.json'), JSON.stringify({note: 'see pssim/md_kingambit_items.js', sets: SETS, rows}, null, 1));
fs.writeFileSync(path.join(OUT, 'kingambit_items.txt'), L.join('\n') + '\n');
console.log(L.join('\n')); console.error(`${rows.length} hits x 4, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
