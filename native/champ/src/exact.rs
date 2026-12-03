//! EXACT_ACC (champ-battle-v53, 2026-12-03, the user: "there are legitimate reasons to use a 70 or even 50% accurate move", e.g. an
//! unevolved Raichu's Zap Cannon into a Lightning Rod-free endgame, so not MEGA_ACC's blanket rule): a cell's turn is played with each
//! accuracy check that can go either way forced to hit and forced to miss, the outcomes weighted by the real hit chance, instead of
//! trusting the sampled seeds (with Team search's one roll per cell a 50% move either fully hits or fully misses).
//!   EXACT_ACC=1 | s0 | s1     both sides' cells, or one side's (off by default; off leaves every result as v52)
//!   EXACT_ACC_P=85            only checks at most this likely to hit branch (a 90% move stays sampled)
//!   EXACT_ACC_MAX=3           the first this many such checks in a turn branch (up to 2^3 plays); later ones stay sampled
//! Everything else (damage rolls, crits, secondary effects, speed ties) stays on the seed: the accuracy draw is still taken from the
//! PRNG when forced, so the rest of the turn draws the same numbers as the unforced play wherever the outcomes agree.
use crate::battle::Battle;
use crate::prng::Prng;
use crate::sim::PChoice;

/// the forced accuracy outcomes of one play of a turn (Battle::acc_force, set only inside turn_branches)
#[derive(Clone)]
pub struct AccForce {
    /// the first checks' outcomes, in the order the turn makes them; later branchable checks hit
    pub forced: Vec<bool>,
    /// each branchable check met: (hit chance, the PRNG draw's own outcome)
    pub seen: Vec<(f64, bool)>,
    pub limit: usize,
    pub thr: f64,
}
impl AccForce {
    /// the outcome of an accuracy check with hit chance p (percent, as rolled) whose PRNG draw gave `drawn`
    pub fn check(&mut self, p: i64, drawn: bool) -> bool {
        if p <= 0 || p >= 100 || p as f64 > self.thr || self.seen.len() >= self.limit { return drawn; }
        let t = self.seen.len();
        self.seen.push((p as f64 / 100.0, drawn));
        self.forced.get(t).copied().unwrap_or(true)
    }
}
pub fn exact_acc() -> [bool; 2] {
    static F: std::sync::OnceLock<[bool; 2]> = std::sync::OnceLock::new();
    *F.get_or_init(|| match std::env::var("EXACT_ACC").as_deref() { Ok("1") => [true, true], Ok("s0") => [true, false], Ok("s1") => [false, true], _ => [false, false] })
}
fn thr() -> f64 { static F: std::sync::OnceLock<f64> = std::sync::OnceLock::new(); *F.get_or_init(|| std::env::var("EXACT_ACC_P").ok().and_then(|s| s.parse().ok()).unwrap_or(85.0)) }
fn limit() -> usize { static F: std::sync::OnceLock<usize> = std::sync::OnceLock::new(); *F.get_or_init(|| std::env::var("EXACT_ACC_MAX").ok().and_then(|s| s.parse().ok()).unwrap_or(3)) }
/// the turn ch from b on this seed, once per accuracy outcome: f(position after the turn, its probability, whether it is the
/// unforced play, i.e. the one plain run_turn gives). Weights sum to 1; exactly one call is the unforced play. Returns the plays made.
pub fn turn_branches(b: &Battle, seed: [u16; 4], ch: [[PChoice; 2]; 2], mut f: impl FnMut(&mut Battle, f64, bool)) -> usize {
    let mut stack: Vec<(Vec<bool>, f64)> = vec![(vec![], 1.0)];
    let mut n = 0;
    while let Some((pre, w)) = stack.pop() {
        let mut x = b.clone(); x.prng = Prng::gen5(seed);
        x.acc_force = Some(Box::new(AccForce { forced: pre.clone(), seen: vec![], limit: limit(), thr: thr() }));
        x.run_turn(ch);
        let af = x.acc_force.take().unwrap();
        let (mut lw, mut nat) = (w, true);
        for (t, &(p, drawn)) in af.seen.iter().enumerate() {
            let hit = if t < pre.len() { pre[t] } else {
                // the miss at check t, with every check between the prefix and t hit
                let mut q = pre.clone(); q.resize(t, true); q.push(false);
                stack.push((q, lw * (1.0 - p))); lw *= p; true
            };
            if hit != drawn { nat = false; }
        }
        f(&mut x, lw, nat); n += 1;
    }
    n
}
