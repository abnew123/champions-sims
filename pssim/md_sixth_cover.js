// Offensive coverage of the Gholdengo replacements for the Raichu-Y Regidrago six (the user, 2026-12-03: "model the other gholdengo
// replacements to see if any of them provide better coverage than bascu"). Sets as md_ladder_swap.py (Gholdengo as md_ladder_test.py).
// Same damage and forms as md_survive.js / md_moveswap.js: the 50 forms on 2%+ of M-D ladder sheets, most common set, weighted by usage;
// hits to KO on the lowest roll (capped at 4); Sucker Punch scored with the foe attacking; Basculegion with 0 and with 2 fainted allies.
// Team view: per foe, which of the six 2HKO it on every roll; a candidate's unique coverage = foes only it 2HKOs.
//  bin/teamsearch-node pssim/md_sixth_cover.js  -> teamsearch/backtest/md/ladder_test/sixth_cover.json and sixth_cover.txt
'use strict';
const SV = require('./md_survive.js'); const T = require('./t1sim.js'); const {Dex} = require('pokemon-showdown'); const dex = Dex.mod('champions');
const fs = require('fs'); const path = require('path');
const OUT = path.join(__dirname, '../teamsearch/backtest/md/ladder_test'); const CAP = 4;
const S = (species, item, ability, nature, evs, moves) => ({species, item, ability, nature, evs, moves});
const CANDS = {
  'Gholdengo': [S('Gholdengo', 'Choice Specs', 'Good as Gold', 'Modest', [17, 0, 0, 17, 0, 32], ['Make It Rain', 'Shadow Ball', 'Power Gem', 'Trick']), [{}]],
  'Basculegion (0 fainted)': [SV.RAICHU[5], [{fainted: 0}]],
  'Basculegion (2 fainted)': [SV.RAICHU[5], [{fainted: 2}]],
  'Kingambit': [S('Kingambit', 'Chople Berry', 'Defiant', 'Adamant', [32, 32, 0, 0, 2, 0], ['Sucker Punch', 'Kowtow Cleave', 'Iron Head', 'Protect']), [{}]],
  'Incineroar': [S('Incineroar', 'Sitrus Berry', 'Intimidate', 'Careful', [32, 0, 14, 0, 20, 0], ['Fake Out', 'Flare Blitz', 'Parting Shot', 'Throat Chop']), [{}]],
  'Heatran': [S('Heatran', 'Leftovers', 'Flash Fire', 'Modest', [32, 0, 0, 32, 0, 2], ['Earth Power', 'Flash Cannon', 'Flamethrower', 'Protect']), [{}]],
};
const FIVE = {Raichu: [{}], Regidrago: [{hp: 1}, {hp: 0.5}], Whimsicott: [{}], Rillaboom: [{}], Sneasler: [{}]};
const usage = {}; for (const [form, f] of Object.entries(SV.forms)) usage[form] = f.n / SV.pool.length;
const FORMS = Object.keys(usage).filter(k => usage[k] >= 0.02).sort((a, b) => usage[b] - usage[a]);
const WS = FORMS.reduce((s, k) => s + usage[k], 0); const W = Object.fromEntries(FORMS.map(k => [k, usage[k] / WS]));
const foe = {}, foeAtk = {};
for (const form of FORMS) { const [species, item, ability, nature, evs] = JSON.parse(SV.top(SV.forms[form].sets)[0][0]);
  foe[form] = T.toSet({species, item, ability, nature, evs, moves: ['splash']}); foeAtk[form] = {...foe[form], moves: ['tackle']}; }
const hko = p => p && p[0] > 0 ? Math.min(CAP, Math.ceil(100 / p[0] - 1e-9)) : CAP;

// per Pokémon: per form, hits to KO (averaged over its states) and its best move there
function profile(me, states) {
  const moves = me.moves.filter(m => dex.moves.get(m).category !== 'Status'); const res = {};
  for (const form of FORMS) {
    let h = 0, best = null;
    for (const st of states) {
      let hb = CAP + 1, mb = null;
      for (const mv of moves) {
        const a = {me, slot: me.moves.indexOf(mv), move: mv, ...st}; const fs_ = mv === 'Sucker Punch' ? foeAtk[form] : foe[form];
        const lo = SV.damage(a, fs_, 15), hi = SV.damage(a, fs_, 0);
        const p = lo.dmg == null ? null : [100 * lo.dmg / lo.maxhp, 100 * hi.dmg / hi.maxhp];
        if (!mb || (p ? p[0] : -1) > (mb[1] ? mb[1][0] : -1)) { hb = hko(p); mb = [mv, p]; }
      }
      h += hb / states.length; if (!best || (mb[1] && (!best[1] || mb[1][0] > best[1][0]))) best = mb;
    }
    res[form] = {h, best};
  }
  return res;
}
const score = pr => ({hits: FORMS.reduce((s, f) => s + W[f] * pr[f].h, 0), ohko: FORMS.reduce((s, f) => s + W[f] * (pr[f].h <= 1 ? 1 : 0), 0),
                      twohko: FORMS.reduce((s, f) => s + W[f] * (pr[f].h <= 2 ? 1 : 0), 0)});
const t0 = Date.now();
const five = Object.fromEntries(SV.RAICHU.filter(m => FIVE[m.species]).map(m => [m.species, profile(m, FIVE[m.species])]));
const cand = Object.fromEntries(Object.entries(CANDS).map(([k, [set, st]]) => [k, profile(set, st)]));
const n2 = f => Object.values(five).filter(pr => pr[f].h <= 2).length;          // of the five others: how many 2HKO this foe
const L = [`${FORMS.length} M-D ladder forms (2%+ of sheets), weighted by usage; hits to KO on the lowest roll (capped at ${CAP})`,
  `own: the candidate's average hits to KO and the usage share it OHKOs / 2HKOs; unique: share of foes the other five can't 2HKO that it can;`,
  `holes left: share of foes no one on the six 2HKOs; thin: share only one of the six 2HKOs`, ''];
const res = {note: 'see pssim/md_sixth_cover.js', forms: FORMS.map(f => [f, W[f]]), five_2hko: Object.fromEntries(FORMS.map(f => [f, n2(f)])), cands: {}};
for (const [k, pr] of Object.entries(cand)) {
  const s = score(pr); const uniq = FORMS.filter(f => n2(f) === 0 && pr[f].h <= 2); const holes = FORMS.filter(f => n2(f) === 0 && pr[f].h > 2);
  const thin = FORMS.filter(f => n2(f) + (pr[f].h <= 2 ? 1 : 0) === 1);
  const sh = l => l.reduce((t, f) => t + W[f], 0);
  res.cands[k] = {...s, unique: uniq, holes, thin, per_form: pr};
  L.push(`${k.padEnd(24)} own ${s.hits.toFixed(2)} hits, OHKO ${(100 * s.ohko).toFixed(0).padStart(2)}%, 2HKO ${(100 * s.twohko).toFixed(0).padStart(2)}%  |  unique ${(100 * sh(uniq)).toFixed(1).padStart(4)}%` +
    `  holes left ${(100 * sh(holes)).toFixed(1).padStart(4)}%  thin ${(100 * sh(thin)).toFixed(1).padStart(4)}%`);
  L.push(`    only it 2HKOs: ${uniq.map(f => `${f} (${pr[f].best[0]} ${pr[f].best[1][0].toFixed(0)}-${pr[f].best[1][1].toFixed(0)}%)`).join(', ') || '-'}`);
  L.push(`    nobody 2HKOs: ${holes.map(f => `${f} (${pr[f].best[0] || 'none'}${pr[f].best[1] ? ' ' + pr[f].best[1][0].toFixed(0) + '-' + pr[f].best[1][1].toFixed(0) + '%' : ''})`).join(', ')}`);
}
L.push('', 'foes the other five 2HKO with only one Pokémon: ' + FORMS.filter(f => n2(f) === 1).map(f => `${f} (${Object.keys(five).find(m => five[m][f].h <= 2)})`).join(', '));
fs.writeFileSync(OUT + '/sixth_cover.json', JSON.stringify(res, null, 1)); fs.writeFileSync(OUT + '/sixth_cover.txt', L.join('\n') + '\n');
console.log(L.join('\n')); console.error(`${((Date.now() - t0) / 1000).toFixed(0)} s`);
