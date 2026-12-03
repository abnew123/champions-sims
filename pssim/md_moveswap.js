// Move swaps for the Raichu-Y Regidrago six that net gain coverage (the user, 2026-12-03: "move swapouts ... that net gain coverage,
// not just beat these guys (if we can one shot mgolisopod but not touch all dragon types that's a net negative swap)").
// Each coverage slot is replaced by every legal sure-hit attack in turn (Showdown's M-D learnsets; Raichu-Y has No Guard, so any
// accuracy; others 100% only; no charge/recharge, first-turn, conditional, fixed-damage, self-KO or variable multi-hit moves), and that
// Pokémon's coverage is re-scored against the 50 forms of md_survive.js (on 2%+ of M-D ladder sheets, most common set, weighted by usage):
//   hits to KO on the lowest roll (capped at 4) and the usage share it OHKOs / 2HKOs, before and after; gains and losses both count.
// States: Regidrago at full and half HP (Dragon Energy scales with HP: Dragon Pulse's job); Basculegion with 0 and 2 fainted allies.
// Utility slots stay: Fake Out, Protect, Tailwind, Encore, Grassy Glide and Aqua Jet (priority). U-turn and Flip Turn are tested
// but are pivots, so a swap there loses that.
//  [MD_TEAM=charizard] bin/teamsearch-node pssim/md_moveswap.js  -> teamsearch/backtest/md/ladder_test/moveswap[_charizard].json and .txt
'use strict';
const SV = require('./md_survive.js'); const {Dex} = require('pokemon-showdown'); const dex = Dex.mod('champions');
const fs = require('fs'); const path = require('path');
const OUT = path.join(__dirname, '../teamsearch/backtest/md/ladder_test');
const SD = JSON.parse(fs.readFileSync(path.join(__dirname, '../teamsearch/backtest/md/showdown_md_2026-12-02.json')));
const PAST = new Set(SD.past_moves); const CAP = 4;
const SLOTS = {Raichu: ['Focus Blast'], Regidrago: ['Dragon Pulse', 'Earth Power'], Whimsicott: ['Moonblast'], Rillaboom: [],  // U-turn stays (the user: positioning, safer switch-ins, Perish traps)
               Charizard: ['Weather Ball', 'Solar Beam'], Gholdengo: ['Shadow Ball', 'Power Gem'],
               Sneasler: ['Dire Claw'], Basculegion: ['Flip Turn']};
const STATES = {Regidrago: [{hp: 1}, {hp: 0.5}], Basculegion: [{fainted: 0}, {fainted: 2}]};
const NOGUARD = new Set(['Raichu']);
const SKIP = new Set(['fakeout', 'firstimpression', 'feint', 'suckerpunch', 'upperhand', 'thunderclap', 'focuspunch', 'counter', 'mirrorcoat',
  'metalburst', 'comeuppance', 'bide', 'endeavor', 'nightshade', 'seismictoss', 'superfang', 'finalgambit', 'explosion', 'selfdestruct',
  'mistyexplosion', 'fling', 'naturalgift', 'snore', 'sleeptalk', 'uproar', 'reversal', 'flail', 'beatup', 'bulletseed', 'rockblast',
  'iciclespear', 'pinmissile', 'tailslap', 'scaleshot', 'populationbomb', 'dreameater', 'belch', 'lastresort', 'steelroller', 'present',
  'futuresight', 'doomdesire', 'thief']);

function candidates(mon) {
  const learn = SD.learnsets[dex.toID(mon.species)];
  return learn.filter(id => !PAST.has(id)).map(id => dex.moves.get(id)).filter(m => m.exists && m.category !== 'Status' && !SKIP.has(m.id)
    && !m.flags.charge && !(m.self && m.self.volatileStatus === 'mustrecharge') && !m.ohko && !m.damage
    && (NOGUARD.has(mon.species) || m.accuracy === true || m.accuracy >= 100) && !mon.moves.includes(m.name)).map(m => m.name);
}

const usage = {}; for (const [form, f] of Object.entries(SV.forms)) usage[form] = f.n / SV.pool.length;
const FORMS = Object.keys(usage).filter(k => usage[k] >= 0.02).sort((a, b) => usage[b] - usage[a]);
const W = Object.fromEntries(FORMS.map(k => [k, usage[k]])); const WS = FORMS.reduce((s, k) => s + W[k], 0);
const foeSet = {};
for (const form of FORMS) { const [species, item, ability, nature, evs] = JSON.parse(SV.top(SV.forms[form].sets)[0][0]);
  foeSet[form] = require('./t1sim.js').toSet({species, item, ability, nature, evs, moves: ['splash']}); }

// damage table: tab[mon][move][state][form] = [lo%, hi%] or null (no damage: immune, absorbed or blocked)
const t0 = Date.now(); const tab = {}; let nb = 0;
for (const me of SV.MINE) {
  const moves = [...me.moves.filter(m => dex.moves.get(m).category !== 'Status'), ...candidates(me)]; tab[me.species] = {};
  for (const mv of moves) {
    const set = {...me, moves: me.moves.includes(mv) ? me.moves : [mv, ...me.moves.slice(1)]}; const slot = set.moves.indexOf(mv);
    tab[me.species][mv] = (STATES[me.species] || [{}]).map(st => Object.fromEntries(FORMS.map(form => {
      const a = {me: set, slot, move: mv, ...st, noItem: mv === 'Acrobatics' && me.species === 'Sneasler'};
      const lo = SV.damage(a, foeSet[form], 15), hi = SV.damage(a, foeSet[form], 0); nb += 2;
      return [form, lo.dmg == null ? null : [100 * lo.dmg / lo.maxhp, 100 * hi.dmg / hi.maxhp]];
    })));
  }
}
const hko = p => p && p[0] > 0 ? Math.min(CAP, Math.ceil(100 / p[0] - 1e-9)) : CAP;
function cover(mon, moves) {            // per state, per form: hits to KO with the best of these moves
  return tab[mon][moves[0]].map((_, si) => Object.fromEntries(FORMS.map(f => [f, Math.min(...moves.map(m => hko(tab[mon][m][si][f])))])));
}
function score(c) {
  const avg = g => c.reduce((s, st) => s + FORMS.reduce((t, f) => t + W[f] * g(st[f]), 0) / WS, 0) / c.length;
  return {hits: avg(h => h), ohko: avg(h => h <= 1 ? 1 : 0), twohko: avg(h => h <= 2 ? 1 : 0)};
}
const res = {note: 'see pssim/md_moveswap.js', forms: FORMS.map(f => [f, W[f]]), mons: {}};
const L = [`${FORMS.length} M-D ladder forms (2%+ of sheets), weighted by usage; hits to KO on the lowest roll, capped at ${CAP}; ` +
  `OHKO / 2HKO = usage share it KOs in 1 / 2 hits on every roll; Regidrago averaged over full and half HP, Basculegion over 0 and 2 fainted`, ''];
for (const me of SV.MINE) {
  const dmgMoves = me.moves.filter(m => dex.moves.get(m).category !== 'Status');
  const base = cover(me.species, dmgMoves); const b = score(base);
  const out = res.mons[me.species] = {current: dmgMoves, base: b, swaps: []};
  L.push(`== ${me.species} (${dmgMoves.join(' / ')}): ${b.hits.toFixed(2)} hits to KO; OHKO ${(100 * b.ohko).toFixed(1)}%, 2HKO ${(100 * b.twohko).toFixed(1)}% ==`);
  for (const slot of SLOTS[me.species]) {
    const rows = [];
    for (const mv of Object.keys(tab[me.species]).filter(m => !me.moves.includes(m))) {
      const moves = dmgMoves.map(m => m === slot ? mv : m); const c = cover(me.species, moves); const s = score(c);
      const gain = [], loss = [];
      for (const f of FORMS) { const d = c.reduce((t, st, si) => t + st[f] - base[si][f], 0) / c.length; if (d < 0) gain.push([f, d]); if (d > 0) loss.push([f, d]); }
      rows.push({out: slot, in: mv, hits: s.hits - b.hits, ohko: s.ohko - b.ohko, twohko: s.twohko - b.twohko, gain, loss});
    }
    rows.sort((x, y) => x.hits - y.hits); out.swaps.push(...rows);
    const fmt = l => l.sort((x, y) => W[y[0]] - W[x[0]]).slice(0, 6).map(([f, d]) => `${f} ${d > 0 ? '+' : ''}${d.toFixed(1)}`).join(', ');
    L.push(`  replacing ${slot}:`);
    for (const r of rows.slice(0, 6)) L.push(`    ${r.in.padEnd(16)} hits ${r.hits >= 0 ? '+' : ''}${r.hits.toFixed(3)}  OHKO ${(100 * r.ohko).toFixed(1).padStart(5)}  ` +
      `2HKO ${(100 * r.twohko).toFixed(1).padStart(5)}   better vs: ${fmt(r.gain) || '-'}   worse vs: ${fmt(r.loss) || '-'}`);
  }
  L.push('');
}
fs.writeFileSync(OUT + `/moveswap${SV.SUF}.json`, JSON.stringify(res, null, 1)); fs.writeFileSync(OUT + `/moveswap${SV.SUF}.txt`, L.join('\n') + '\n');
console.log(L.join('\n')); console.error(`${nb} turns, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
