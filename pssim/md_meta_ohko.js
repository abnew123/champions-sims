// Do any meta Pokémon come close to one-shotting all six (the user, 2026-12-03: "are there any meta pokemon that get close? if our
// hole is ice, would something like choice frolass with blizzard + triple axel + thunder work?"). Same rule as md_ohko_all.js: a
// target counts when the chance is over 50% (accuracy x damage rolls x multi-hit odds; no crits; Focus Sash needs 2+ hits).
//  1. the 50 forms on 2%+ of M-D ladder sheets: their best set anywhere in md_ohko_all.js's search (saved per-species results)
//  2. the same forms with the set the ladder actually runs (most common set and its 4 most common moves)
//  1 and 2 again with getting Whimsicott down to its Focus Sash counted as a one-shot (the user: "if getting whims down to sash
//  counted as \"ohkoing\" it, who can go 6/6?")
//  3. Froslass ideas: Choice Specs Froslass, Life Orb mixed Froslass, Mega Froslass (Snow Warning), with Blizzard / Triple Axel /
//     Thunder / Shadow Ball
//  bin/teamsearch-node pssim/md_meta_ohko.js  -> teamsearch/backtest/md/ladder_test/meta_ohko.json and meta_ohko.txt
'use strict';
const O = require('./md_ohko_all.js'); const SV = require('./md_survive.js'); const {Dex} = require('pokemon-showdown'); const dex = Dex.mod('champions');
const fs = require('fs'); const path = require('path');
const OUT = path.join(__dirname, '../teamsearch/backtest/md/ladder_test'); const RUN = OUT + '/ohko_all_run';
const usage = {}; for (const [form, f] of Object.entries(SV.forms)) usage[form] = f.n / SV.pool.length;
const FORMS = Object.keys(usage).filter(k => usage[k] >= 0.02).sort((a, b) => usage[b] - usage[a]);
const SETS = {};
for (const form of FORMS) {
  const key = SV.top(SV.forms[form].sets)[0][0]; const [species, item, ability, nature, evs] = JSON.parse(key); const mc = {};
  for (const e of SV.pool) for (const s of e.six) if (JSON.stringify([s.species, s.item, s.ability, s.nature, s.evs]) === key) for (const m of s.moves) mc[m] = (mc[m] || 0) + 1;
  SETS[form] = {species, item, ability, nature, evs, moves: SV.top(mc).slice(0, 4).map(([m]) => m)};
}
const RANDOM_TARGET = mv => dex.moves.get(mv).target === 'randomNormal';
const ASTERISK = mv => { const m = dex.moves.get(mv); return m.id === 'focuspunch' || !!m.selfdestruct; };
// a set's chance into each of ours with its own moves: {target: [best p, move]}
function setProbs(set, k = 0) {                              // k = 1: getting Whimsicott to its Focus Sash counts
  const out = {};
  for (const sp of Object.keys(O.OURS)) {
    let best = [0, null];
    for (const mv of set.moves) { if (dex.moves.get(mv).category === 'Status') continue; let p = O.evalHit(set, mv, sp)[k]; if (RANDOM_TARGET(mv)) p /= 2; if (p > best[0]) best = [p, mv]; }
    out[sp] = best;
  }
  return out;
}
const pc = x => `${Math.round(100 * x)}%`;
const L = ['One-shots at over 50% (accuracy x damage rolls x multi-hit odds; no crits; Focus Sash needs 2+ hits). See pssim/md_meta_ohko.js.', ''];
const res = {note: 'see pssim/md_meta_ohko.js', best: {}, ladder: {}, froslass: {}};

// 1 + 2: meta forms
const J = JSON.parse(fs.readFileSync(OUT + '/ohko_all_jobs.json')); const best = {};
J.forEach((j, i) => {
  const f = `${RUN}/${i}.json`; if (!fs.existsSync(f)) return; const r = JSON.parse(fs.readFileSync(f));
  for (const g of r.groups) {
    const form = g.mega || r.species; if (!FORMS.includes(form)) continue;
    for (const c of g.configs) {
      const P = {}; for (const [mv, o] of Object.entries(c.P)) if (!ASTERISK(mv)) P[mv] = RANDOM_TARGET(mv) ? Object.fromEntries(Object.entries(o).map(([t, v]) => [t, v.map(x => x / 2)])) : o;
      for (const [tn, team] of Object.entries(O.TEAMS)) for (const sk of [0, 1]) {
        const b = O.bestFour(P, team, sk); const k = form + '|' + tn + '|' + sk;
        if (!best[k] || b.n > best[k].n || (b.n === best[k].n && b.min > best[k].min)) best[k] = {...b, ability: g.mega ? '(Mega)' : g.ability, item: c.item, nature: c.nature};
      }
    }
  }
});
for (const sk of [0, 1]) for (const [tn, team] of Object.entries(O.TEAMS)) {
  L.push(`== ${tn}: meta Pokémon (2%+ of sheets), the most of our six they can one-shot${sk ? ' (getting Whimsicott to its Focus Sash counts)' : ''} ==`,
    `form                  usage | best set anywhere (search: 32 Atk / 32 SpA, +Atk or +SpA)                        | the set the ladder runs`);
  const rows = FORMS.map(f => {
    const b = best[f + '|' + tn + '|' + sk] || {n: 0, moves: [], hit: []}; const lp = setProbs(SETS[f], sk); const lh = team.filter(t => lp[t][0] > 0.5);
    res.best[f + '|' + tn + '|' + sk] = b; res.ladder[f + '|' + tn + '|' + sk] = {set: SETS[f], probs: Object.fromEntries(team.map(t => [t, lp[t]]))};
    return {f, b, lh};
  }).sort((x, y) => y.b.n - x.b.n || y.lh.length - x.lh.length || usage[y.f] - usage[x.f]);
  for (const {f, b, lh} of rows) {
    const bs = b.n ? `${b.n}/6 (${b.ability}, ${b.item}, ${b.nature}: ${b.moves.join(' / ')}; misses ${team.filter(t => !b.hit.includes(t)).join(', ') || '-'})` : '0/6';
    L.push(`${f.padEnd(20)} ${(100 * usage[f]).toFixed(1).padStart(5)}% | ${bs.padEnd(100)} | ${lh.length}/6${lh.length ? ' (' + lh.join(', ') + ')' : ''}`);
  }
  L.push('');
}

// 3: Froslass
const S = (species, item, ability, nature, evs, moves) => ({species, item, ability, nature, evs, moves});
const MV = ['Blizzard', 'Triple Axel', 'Thunder', 'Shadow Ball'];
const FROS = {
  'Froslass, Choice Specs, Timid, 32 SpA / 32 Spe': S('Froslass', 'Choice Specs', 'Cursed Body', 'Timid', [2, 0, 0, 32, 0, 32], MV),
  'Froslass, Choice Specs, Modest, 32 SpA / 32 Spe': S('Froslass', 'Choice Specs', 'Cursed Body', 'Modest', [2, 0, 0, 32, 0, 32], MV),
  'Froslass, Life Orb, Mild, 32 Atk / 32 SpA': S('Froslass', 'Life Orb', 'Cursed Body', 'Mild', [2, 32, 0, 32, 0, 0], MV),
  'Mega Froslass, Timid, 32 SpA / 32 Spe (ladder spread)': S('Froslass', 'Froslassite', 'Cursed Body', 'Timid', [2, 0, 0, 32, 0, 32], MV),
  'Mega Froslass, Modest, 32 SpA / 32 Spe': S('Froslass', 'Froslassite', 'Cursed Body', 'Modest', [2, 0, 0, 32, 0, 32], MV),
  'Mega Froslass, Mild, 32 Atk / 32 SpA': S('Froslass', 'Froslassite', 'Cursed Body', 'Mild', [2, 32, 0, 32, 0, 0], MV),
};
L.push('== Froslass with Blizzard / Triple Axel / Thunder / Shadow Ball: chance to one-shot each of ours (best of the four) ==');
for (const [k, set] of Object.entries(FROS)) {
  const pr = setProbs(set); res.froslass[k] = pr;
  for (const [tn, team] of Object.entries(O.TEAMS)) L.push(`${k.padEnd(52)} ${tn.padEnd(16)} ${team.filter(t => pr[t][0] > 0.5).length}/6: ` + team.map(t => `${t} ${pc(pr[t][0])}${pr[t][1] ? ' ' + pr[t][1] : ''}`).join(', '));
}
// damage ranges of the Mega Froslass moves into each of ours (lowest-highest roll, per hit for Triple Axel)
L.push('', 'Mega Froslass (Timid, 32 SpA / 32 Spe) damage into each of ours, lowest-highest roll:');
const mf = FROS['Mega Froslass, Timid, 32 SpA / 32 Spe (ladder spread)'];
for (const sp of Object.keys(O.OURS)) L.push(`  ${sp.padEnd(12)} ` + MV.map(mv => { const lo = O.battle(mf, mv, O.OURS[sp], 15), hi = O.battle(mf, mv, O.OURS[sp], 0); const s = r => r.hits.reduce((a, d) => a + d, 0);
  return `${mv} ${lo.hits.length ? Math.round(100 * s(lo) / lo.hp) + '-' + Math.round(100 * s(hi) / hi.hp) + '%' + (lo.hits.length > 1 ? ` (${lo.hits.length} hits)` : '') : 'none'} (acc ${Math.round(100 * hi.acc)}%)`; }).join(';  '));
fs.writeFileSync(OUT + '/meta_ohko.json', JSON.stringify(res, null, 1)); fs.writeFileSync(OUT + '/meta_ohko.txt', L.join('\n') + '\n'); console.log(L.join('\n'));
