// Why don't the sets that one-shot all of our six (md_ohko_all.js) see play? (the user, 2026-12-03: "what makes these sets not
// viable? ... are they too slow? I would expect tailwind/trick support to help in that case"). Each candidate, next to ladder staples
// on their most common sheet sets, against the 50 forms on 2%+ of M-D ladder sheets (md_survive.js; most common set and its 4 most
// common moves; usage-weighted):
//  - offense: share of the ladder it one-shots at over 50% (md_ohko_all.js evalDef: accuracy x rolls x multi-hit odds; Focus Sash and
//    Sturdy need 2+ hits), with the target's own Intimidate (if it has one) and again at -1 Attack (one Intimidate on the field);
//    share it 2HKOs (lowest roll, 2-5 hit moves at 3 hits)
//  - bulk: share of the ladder that one-shots it at over 50% with its best move, and share that 2HKOs it (lowest roll)
//  - speed: share of the ladder it moves before (speed after Mega Evolution, Choice Scarf x1.5; ties half): as is, in its own
//    Tailwind, and under Trick Room
//  - how many M-D ladder sheets (pool.json, 1,840) carry it, and how many have an Intimidate user
//  bin/teamsearch-node pssim/md_viability.js  -> teamsearch/backtest/md/ladder_test/viability.json and viability.txt
'use strict';
const O = require('./md_ohko_all.js'); const SV = require('./md_survive.js'); const {Dex} = require('pokemon-showdown'); const dex = Dex.mod('champions');
const fs = require('fs'); const path = require('path');
const OUT = path.join(__dirname, '../teamsearch/backtest/md/ladder_test');
const S = (species, item, ability, nature, evs, moves) => ({species, item, ability, nature, evs, moves});
const BULKY = [32, 32, 0, 0, 2, 0];
const CANDS = {
  'Crabominable (Band)': S('Crabominable', 'Choice Band', 'Iron Fist', 'Adamant', BULKY, ['Ice Punch', 'Icicle Spear', 'Knock Off', 'Thunder Punch']),
  'Mega Crabominable': S('Crabominable', 'Crabominite', 'Iron Fist', 'Adamant', BULKY, ['Ice Hammer', 'Icicle Spear', 'Knock Off', 'Close Combat']),
  'Hisuian Avalugg (Life Orb)': S('Avalugg-Hisui', 'Life Orb', 'Strong Jaw', 'Adamant', BULKY, ['Crunch', 'Icicle Spear', 'Ice Spinner', 'Stomping Tantrum']),
  "Sirfetch'd (Life Orb)": S('Sirfetch’d', 'Life Orb', 'Scrappy', 'Adamant', BULKY, ['Meteor Assault', 'Dual Wingbeat', 'Knock Off', 'Protect']),
  'Beartic (Band)': S('Beartic', 'Choice Band', 'Slush Rush', 'Adamant', BULKY, ['Icicle Spear', 'Ice Punch', 'Earthquake', 'Crunch']),
  'Kleavor (Band)': S('Kleavor', 'Choice Band', 'Sharpness', 'Adamant', BULKY, ['Dual Wingbeat', 'Night Slash', 'X-Scissor', 'Close Combat']),
};
const REFS = ['Rillaboom', 'Sneasler', 'Kingambit', 'Staraptor-Mega', 'Camerupt-Mega', 'Basculegion'];

const usage = {}; for (const [form, f] of Object.entries(SV.forms)) usage[form] = f.n / SV.pool.length;
const FORMS = Object.keys(usage).filter(k => usage[k] >= 0.02).sort((a, b) => usage[b] - usage[a]);
const WS = FORMS.reduce((s, k) => s + usage[k], 0); const W = Object.fromEntries(FORMS.map(k => [k, usage[k] / WS]));
const SETS = {};
for (const form of FORMS) {
  const key = SV.top(SV.forms[form].sets)[0][0]; const [species, item, ability, nature, evs] = JSON.parse(key); const mc = {};
  for (const e of SV.pool) for (const s of e.six) if (JSON.stringify([s.species, s.item, s.ability, s.nature, s.evs]) === key) for (const m of s.moves) mc[m] = (mc[m] || 0) + 1;
  SETS[form] = {species, item, ability, nature, evs, moves: SV.top(mc).slice(0, 4).map(([m]) => m)};
}
const dmgMoves = set => set.moves.filter(m => dex.moves.get(m).category !== 'Status' && m !== 'Fake Out');
const scarf = (set, spe) => set.item === 'Choice Scarf' ? Math.floor(spe * 1.5) : spe;

// lowest-roll damage % of one move (2-5 hit moves at 3 hits)
function lowPct(att, mv, def, opt) {
  const r = O.battle(att, mv, def, 15, opt); if (!r.hits.length) return {p: 0, r};
  const mh = r.info && r.info.mh; const k = Array.isArray(mh) && mh[0] === 2 && mh[1] === 5 ? Math.min(3, r.hits.length) : r.hits.length;
  return {p: 100 * r.hits.slice(0, k).reduce((s, d) => s + d, 0) / r.hp, r};
}
const ladderSpe = {};
function profile(set) {
  const out = {off: {ohko: 0, ohko_int: 0, two: 0, two_int: 0}, def: {ohko: 0, two: 0}, spe: null, speed: {}, hardest: []}; const phys = dmgMoves(set).some(m => dex.moves.get(m).category === 'Physical');
  for (const f of FORMS) {
    const foe = SETS[f]; let best = 0, bestI = 0, two = 0, twoI = 0;
    for (const mv of dmgMoves(set)) {
      best = Math.max(best, O.evalDef(set, mv, foe)[0]); if (phys) bestI = Math.max(bestI, O.evalDef(set, mv, foe, {atk: -1})[0]);
      const l = lowPct(set, mv, foe); two = Math.max(two, l.p); if (phys) twoI = Math.max(twoI, lowPct(set, mv, foe, {atk: -1}).p);
      if (out.spe == null) out.spe = l.r.spe[0]; if (ladderSpe[f] == null) ladderSpe[f] = scarf(foe, l.r.spe[1]);
    }
    if (!phys) { bestI = best; twoI = two; }
    out.off.ohko += W[f] * (best > 0.5); out.off.ohko_int += W[f] * (bestI > 0.5); out.off.two += W[f] * (two >= 50); out.off.two_int += W[f] * (twoI >= 50);
    let inP = 0, inLow = 0, by = null;                          // the ladder form attacking this set
    for (const mv of dmgMoves(foe)) { const p = O.evalDef(foe, mv, set)[0]; const l = lowPct(foe, mv, set).p; if (p > inP) { inP = p; by = mv; } inLow = Math.max(inLow, l); }
    out.def.ohko += W[f] * (inP > 0.5); out.def.two += W[f] * (inLow >= 50); if (inP > 0.5) out.hardest.push([f, by, W[f]]);
  }
  const sp = scarf(set, out.spe); const share = cmp => FORMS.reduce((s, f) => s + W[f] * cmp(ladderSpe[f]), 0);
  out.speed = {stat: sp, before: share(x => x < sp ? 1 : x === sp ? 0.5 : 0), tailwind: share(x => x < 2 * sp ? 1 : x === 2 * sp ? 0.5 : 0), trick_room: share(x => x > sp ? 1 : x === sp ? 0.5 : 0)};
  out.hardest.sort((a, b) => b[2] - a[2]); return out;
}

const t0 = Date.now(); const rows = {};
for (const [k, set] of Object.entries(CANDS)) rows[k] = {kind: 'candidate', set, ...profile(set)};
for (const f of REFS) rows[`${f} (ladder set)`] = {kind: 'ladder staple', set: SETS[f], ...profile(SETS[f])};
const sheets = sp => SV.pool.filter(e => e.six.some(s => s.species === sp)).length;
const intim = SV.pool.filter(e => e.six.some(s => s.ability === 'Intimidate')).length / SV.pool.length;
const pc = x => `${Math.round(100 * x)}%`.padStart(4);
const L = [`${FORMS.length} M-D ladder forms (2%+ of sheets), usage-weighted; see pssim/md_viability.js. ${Math.round(100 * intim)}% of ladder sheets have an Intimidate user.`,
  `candidates: 32 HP / 32 Atk / 2 SpD, Adamant. OHKO = over 50% (accuracy x rolls x hits); 2HKO = lowest roll 50%+; "-1" = after an Intimidate`, '',
  `set                              sheets  | one-shots  2HKOs   at -1: OHKO 2HKO | ladder that OHKOs it  2HKOs it | speed  moves first: as is  Tailwind  Trick Room`];
for (const [k, r] of Object.entries(rows)) {
  const sp = r.kind === 'candidate' ? r.set.species : k.replace(' (ladder set)', '').replace(/-Mega.*/, '');
  L.push(`${k.padEnd(32)} ${String(sheets(sp)).padStart(5)}   |   ${pc(r.off.ohko)}    ${pc(r.off.two)}         ${pc(r.off.ohko_int)} ${pc(r.off.two_int)} |       ${pc(r.def.ohko)}            ${pc(r.def.two)}   | ${String(r.speed.stat).padStart(4)}          ${pc(r.speed.before)}     ${pc(r.speed.tailwind)}      ${pc(r.speed.trick_room)}`);
}
L.push('', 'ladder Pokémon that one-shot each candidate (usage order):');
for (const [k, r] of Object.entries(rows)) if (r.kind === 'candidate') L.push(`  ${k}: ` + r.hardest.slice(0, 10).map(([f, mv]) => `${f} (${mv})`).join(', '));
fs.writeFileSync(OUT + '/viability.json', JSON.stringify({note: 'see pssim/md_viability.js', intimidate_sheets: intim, rows}, null, 1));
fs.writeFileSync(OUT + '/viability.txt', L.join('\n') + '\n'); console.log(L.join('\n')); console.error(`${((Date.now() - t0) / 1000).toFixed(0)} s`);
