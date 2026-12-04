//! EXACT_ACC (champ-battle-v53, 2026-12-03, the user: "there are legitimate reasons to use a 70 or even 50% accurate move", e.g. an
//! unevolved Raichu's Zap Cannon into a Lightning Rod-free endgame, so not MEGA_ACC's blanket rule): a cell's turn is played with each
//! accuracy check that can go either way forced to hit and forced to miss, the outcomes weighted by the real hit chance, instead of
//! trusting the sampled seeds (with Team search's one roll per cell a 50% move either fully hits or fully misses).
//!   EXACT_ACC=1 | s0 | s1     both sides' cells, or one side's (off by default; off leaves every result as v52)
//!   EXACT_ACC_P=85            only checks at most this likely to hit branch (a 90% move stays sampled)
//!   EXACT_ACC_MAX=3           the first this many such checks in a turn branch (up to 2^3 plays); later ones stay sampled
//! v54 (2026-12-04, the user: "yes, extend exact scoring to paralysis and secondaries"): two more kinds of roll, each with its own
//! budget a turn, inside the sides EXACT_ACC picks (EXACT_ACC_MAX=0 leaves only these):
//!   EXACT_PAR=1               full paralysis (1 in 8) branches: moves and is fully paralysed
//!   EXACT_PAR_MAX=2           at most this many paralysis checks a turn
//!   EXACT_SEC=1               a move's secondary effect with a chance (flinch, burn, a stat drop, ...) branches: happens and doesn't
//!   EXACT_SEC_P=10            only chances of at least this many percent (and below 100)
//!   EXACT_SEC_MAX=2           at most this many secondary checks a turn
//! A secondary that cannot change anything does not use the budget: a flinch alone on a target that has already moved this turn, or any
//! effect on a target already fainted (unless it also acts on the user). Unset, EXACT_PAR / EXACT_SEC leave every result as v53.
//! Everything else (damage rolls, crits, contact abilities, speed ties) stays on the seed: a forced roll still takes its PRNG draw, so the
//! rest of the turn draws the same numbers as the unforced play wherever the outcomes agree.
use crate::battle::Battle;
use crate::prng::Prng;
use crate::sim::PChoice;

/// the forced outcomes of one play of a turn (Battle::acc_force, set only inside turn_branches)
#[derive(Clone)]
pub struct AccForce {
    /// the first branchable checks' outcomes, in the order the turn makes them (true: the check's event happens: the move hits, the
    /// Pokemon is fully paralysed, the secondary effect applies); later branchable checks take true
    pub forced: Vec<bool>,
    /// each branchable check met: (its event's chance, the PRNG draw's own outcome)
    pub seen: Vec<(f64, bool)>,
    pub limit: usize,
    pub thr: f64,
    /// EXACT_PAR's and EXACT_SEC's budgets (0: off) and EXACT_SEC_P; n: the checks of each kind (accuracy, paralysis, secondary) taken
    pub par_limit: usize, pub sec_limit: usize, pub sec_min: f64, pub n: [usize; 3],
}
impl AccForce {
    fn take(&mut self, p: f64, drawn: bool, k: usize) -> bool {
        let t = self.seen.len();
        self.seen.push((p, drawn)); self.n[k] += 1;
        self.forced.get(t).copied().unwrap_or(true)
    }
    /// the outcome of an accuracy check with hit chance p (percent, as rolled) whose PRNG draw gave `drawn`
    pub fn check(&mut self, p: i64, drawn: bool) -> bool {
        if p <= 0 || p >= 100 || p as f64 > self.thr || self.n[0] >= self.limit { return drawn; }
        self.take(p as f64 / 100.0, drawn, 0)
    }
    /// full paralysis, chance num/den, the draw `drawn` (true: fully paralysed)
    pub fn check_par(&mut self, num: i64, den: i64, drawn: bool) -> bool {
        if self.n[1] >= self.par_limit || num <= 0 || num >= den { return drawn; }
        self.take(num as f64 / den as f64, drawn, 1)
    }
    /// a secondary effect with chance c percent, the draw `drawn` (true: it applies)
    pub fn check_sec(&mut self, c: i64, drawn: bool) -> bool {
        if self.n[2] >= self.sec_limit || c <= 0 || c >= 100 || (c as f64) < self.sec_min { return drawn; }
        self.take(c as f64 / 100.0, drawn, 2)
    }
}
pub fn exact_acc() -> [bool; 2] {
    static F: std::sync::OnceLock<[bool; 2]> = std::sync::OnceLock::new();
    *F.get_or_init(|| match std::env::var("EXACT_ACC").as_deref() { Ok("1") => [true, true], Ok("s0") => [true, false], Ok("s1") => [false, true], _ => [false, false] })
}
fn thr() -> f64 { static F: std::sync::OnceLock<f64> = std::sync::OnceLock::new(); *F.get_or_init(|| std::env::var("EXACT_ACC_P").ok().and_then(|s| s.parse().ok()).unwrap_or(85.0)) }
fn limit() -> usize { static F: std::sync::OnceLock<usize> = std::sync::OnceLock::new(); *F.get_or_init(|| std::env::var("EXACT_ACC_MAX").ok().and_then(|s| s.parse().ok()).unwrap_or(3)) }
fn env_on(k: &str) -> bool { std::env::var(k).as_deref() == Ok("1") }
fn env_num<T: std::str::FromStr>(k: &str, d: T) -> T { std::env::var(k).ok().and_then(|s| s.parse().ok()).unwrap_or(d) }
fn par_limit() -> usize { static F: std::sync::OnceLock<usize> = std::sync::OnceLock::new(); *F.get_or_init(|| if env_on("EXACT_PAR") { env_num("EXACT_PAR_MAX", 2) } else { 0 }) }
fn sec_limit() -> usize { static F: std::sync::OnceLock<usize> = std::sync::OnceLock::new(); *F.get_or_init(|| if env_on("EXACT_SEC") { env_num("EXACT_SEC_MAX", 2) } else { 0 }) }
fn sec_min() -> f64 { static F: std::sync::OnceLock<f64> = std::sync::OnceLock::new(); *F.get_or_init(|| env_num("EXACT_SEC_P", 10.0)) }
/// the turn ch from b on this seed, once per outcome of the branchable checks: f(position after the turn, its probability, whether it is the
/// unforced play, i.e. the one plain run_turn gives). Weights sum to 1; exactly one call is the unforced play. Returns the plays made.
pub fn turn_branches(b: &Battle, seed: [u16; 4], ch: [[PChoice; 2]; 2], mut f: impl FnMut(&mut Battle, f64, bool)) -> usize {
    let mut stack: Vec<(Vec<bool>, f64)> = vec![(vec![], 1.0)];
    let mut n = 0;
    while let Some((pre, w)) = stack.pop() {
        let mut x = b.clone(); x.prng = Prng::gen5(seed);
        x.acc_force = Some(Box::new(AccForce { forced: pre.clone(), seen: vec![], limit: limit(), thr: thr(), par_limit: par_limit(), sec_limit: sec_limit(), sec_min: sec_min(), n: [0; 3] }));
        x.run_turn(ch);
        let af = x.acc_force.take().unwrap();
        let (mut lw, mut nat) = (w, true);
        for (t, &(p, drawn)) in af.seen.iter().enumerate() {
            let hit = if t < pre.len() { pre[t] } else {
                // the event not happening at check t (a miss, ...), with every check between the prefix and t taking its event
                let mut q = pre.clone(); q.resize(t, true); q.push(false);
                stack.push((q, lw * (1.0 - p))); lw *= p; true
            };
            if hit != drawn { nat = false; }
        }
        f(&mut x, lw, nat); n += 1;
    }
    n
}

/// `champ exactcheck <engine data> <cases.jsonl> [seeds per case=2000] [max cases]` (v54, a test of turn_branches under the EXACT_*
/// env): for each case's position and choices, over `seeds` seeds: the branch weights sum to 1, exactly one branch is the unforced
/// play and it equals a plain run_turn, and the weighted features (each side's HP fraction, fainted count, statused count, boost sum)
/// average to what plain sampling gives (the paired z-score of the difference, over all cases)
pub fn check_main(args: &[String]) {
    use crate::turntest::{load_all, new_battle, parse_choice};
    let (dex, reg) = load_all(&args[0]);
    let k: usize = args.get(2).and_then(|x| x.parse().ok()).unwrap_or(2000);
    let maxc: usize = args.get(3).and_then(|x| x.parse().ok()).unwrap_or(usize::MAX);
    let feats = |b: &Battle| -> Vec<f64> {
        let mut v = vec![];
        for s in &b.sides {
            let (mut hp, mut fnt, mut st, mut bo) = (0.0, 0.0, 0.0, 0.0);
            for p in &s.pokemon { hp += p.hp as f64 / p.maxhp.max(1) as f64; if p.hp == 0 { fnt += 1.0; } if !p.status.is_empty() { st += 1.0; } bo += p.boosts.iter().sum::<i64>() as f64; }
            v.extend([hp, fnt, st, bo]);
        }
        v
    };
    let (mut cases, mut branched, mut bad_w, mut bad_nat, mut bad_eq, mut plays) = (0, 0, 0, 0, 0, 0usize);
    let mut kinds = [0usize; 3]; let mut zmax: f64 = 0.0; let mut zs = vec![];
    for line in std::fs::read_to_string(&args[1]).unwrap().lines().take(maxc) {
        let c: serde_json::Value = serde_json::from_str(line).unwrap();
        let ch = [parse_choice(c["choices"][0].as_str().unwrap()), parse_choice(c["choices"][1].as_str().unwrap())];
        let b0 = new_battle(dex, reg, &c["pre"], crate::prng::Mode::Real);
        cases += 1;
        let nf = feats(&b0).len();
        let (mut sd1, mut sd2, mut sp) = (vec![0.0; nf], vec![0.0; nf], vec![0.0; nf]);
        let mut any = false;
        for r in 0..k {
            // splitmix64 of the seed index: seeds differing in one word give correlated first draws
            let mut z = (r as u64 + 1).wrapping_mul(0x9E3779B97F4A7C15); z = (z ^ (z >> 30)).wrapping_mul(0xBF58476D1CE4E5B9); z = (z ^ (z >> 27)).wrapping_mul(0x94D049BB133111EB); z ^= z >> 31;
            let seed = [z as u16, (z >> 16) as u16, (z >> 32) as u16, (z >> 48) as u16];
            let mut x = b0.clone(); x.prng = Prng::gen5(seed); x.run_turn(ch);
            let fp = feats(&x);
            // one unforced pass to count the kinds met
            let mut y = b0.clone(); y.prng = Prng::gen5(seed);
            y.acc_force = Some(Box::new(AccForce { forced: vec![], seen: vec![], limit: limit(), thr: thr(), par_limit: par_limit(), sec_limit: sec_limit(), sec_min: sec_min(), n: [0; 3] }));
            y.run_turn(ch); let af = y.acc_force.take().unwrap(); for i in 0..3 { kinds[i] += af.n[i]; }
            let (mut wsum, mut nats, mut eq) = (0.0, 0, true); let mut fe = vec![0.0; nf];
            let n = turn_branches(&b0, seed, ch, |z, w, nat| {
                let f = feats(z); wsum += w; for i in 0..nf { fe[i] += w * f[i]; }
                if nat { nats += 1; if f != fp { eq = false; } }
            });
            plays += n; if n > 1 { any = true; }
            if (wsum - 1.0).abs() > 1e-9 { bad_w += 1; } if nats != 1 { bad_nat += 1; } if !eq { bad_eq += 1; }
            for i in 0..nf { let d = fe[i] - fp[i]; sd1[i] += d; sd2[i] += d * d; sp[i] += fp[i]; }
        }
        if any { branched += 1; }
        let kf = k as f64;
        for i in 0..nf {
            // paired: the exact estimate and the plain play share the seed
            let md = sd1[i] / kf; let vd = (sd2[i] / kf - md * md).max(0.0); let sd = (vd / (kf - 1.0)).sqrt();
            if sd > 1e-12 { let z = md / sd; zmax = zmax.max(z.abs()); zs.push(z);
                if z.abs() > 3.0 { println!("  case {} feature {}: sampled {:.4}, exact - sampled {:+.4} (z {:+.2})", c["id"], i, sp[i] / kf, md, z); } }
        }
    }
    let n = zs.len().max(1) as f64; let m = zs.iter().sum::<f64>() / n; let v = zs.iter().map(|z| (z - m) * (z - m)).sum::<f64>() / n;
    println!("{} cases x {} seeds: {} with a branch; {} plays ({:.2} a turn); checks met unforced: accuracy {}, paralysis {}, secondary {}", cases, k, branched, plays, plays as f64 / (cases * k) as f64, kinds[0], kinds[1], kinds[2]);
    println!("weights not summing to 1: {}; not exactly one unforced play: {}; unforced play != plain run_turn: {}", bad_w, bad_nat, bad_eq);
    println!("exact vs sampled feature means: {} comparisons, z mean {:+.3} sd {:.3}, max |z| {:.2} (paired; unbiased: mean ~0, sd ~1)", zs.len(), m, v.sqrt(), zmax);
}
