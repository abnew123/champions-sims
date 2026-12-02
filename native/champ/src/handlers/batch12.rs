//! Handlers ported 2026-12-02, batch 12: the rest of Regulation M-D's new species (the user, via Team search: Regieleki, Regidrago and
//! Grafaiai are new too; Grafaiai's abilities and Doodle were already ported): Transistor (Regieleki), Dragon's Maw and Dragon Energy
//! (Regidrago; the move is Past in M-C's data), and Lock-On / Mind Reader and Snore, legal moves on those learnsets that `champ missing`
//! still listed. As Showdown's data/*.ts (the Champions mod leaves them alone). Inert in M-C: no M-C set uses any of them.
use super::Reg;
use crate::battle::*;
use crate::h;

pub fn register(r: &mut Reg) {
    // Transistor: Electric moves x5325/4096 (Atk and SpA); Dragon's Maw: Dragon moves x1.5
    h!(r, Ability, "transistor", "onModifyAtk", |b, a| { if b.am(a.am()).mtype == "Electric" { return b.cm(5325.0, 4096.0); } RV::Undef });
    h!(r, Ability, "transistor", "onModifySpA", |b, a| { if b.am(a.am()).mtype == "Electric" { return b.cm(5325.0, 4096.0); } RV::Undef });
    h!(r, Ability, "dragonsmaw", "onModifyAtk", |b, a| { if b.am(a.am()).mtype == "Dragon" { return b.cm(1.5, 1.0); } RV::Undef });
    h!(r, Ability, "dragonsmaw", "onModifySpA", |b, a| { if b.am(a.am()).mtype == "Dragon" { return b.cm(1.5, 1.0); } RV::Undef });
    // Dragon Energy: power x the user's HP share, as Eruption (moves.rs)
    h!(r, Move, "dragonenergy", "basePowerCallback", |b, a| { let (s, am) = (a.s(), a.am()); let p = b.p(s); RV::N(b.am(am).base_power * p.hp as f64 / p.maxhp as f64) });
    // Lock-On / Mind Reader: the user's next move against that target can't miss (the lockon volatile on the user, its source the target)
    for mv in ["lockon", "mindreader"] {
        h!(r, Move, mv, "onTryHit", |b, a| { let s = a.s(); if b.has_vol(s, "lockon") { return RV::B(false); } RV::Undef });
    }
    h!(r, Move, "lockon", "onHit", |b, a| {
        let (t, s) = (a.t(), a.s()); b.add_volatile(s, "lockon", Some(t), None);
        if b.logging { let (n, o) = (b.mon_name(s), b.mon_name(t)); b.add(&["-activate", &n, "move: Lock-On", &format!("[of] {}", o)]); }
        RV::Undef });
    h!(r, Move, "mindreader", "onHit", |b, a| {
        let (t, s) = (a.t(), a.s()); b.add_volatile(s, "lockon", Some(t), None);
        if b.logging { let (n, o) = (b.mon_name(s), b.mon_name(t)); b.add(&["-activate", &n, "move: Mind Reader", &format!("[of] {}", o)]); }
        RV::Undef });
    // if (move && source === this.effectState.target && target === this.effectState.source) return 0 / true
    h!(r, Cond, "lockon", "onSourceInvulnerability", |b, a| {
        let h_ = b.holder(); let locked = b.es_ref().and_then(|s| s.source);
        if a.source == Some(h_) && a.target.mon().is_some() && a.target.mon() == locked { return RV::N(0.0); } RV::Undef });
    h!(r, Cond, "lockon", "onSourceAccuracy", |b, a| {
        let h_ = b.holder(); let locked = b.es_ref().and_then(|s| s.source);
        if a.source == Some(h_) && a.target.mon().is_some() && a.target.mon() == locked { return RV::B(true); } a.relay.clone() });
    // Snore: only while asleep (or Comatose)
    h!(r, Move, "snore", "onTry", |b, a| { let m = a.t(); RV::B(b.p(m).status == "slp" || b.has_ability(m, "comatose")) });
}
