//! Handlers ported 2026-12-02, batch 13: what `champ missing` still listed for the full Regulation M-D species list (the user's image):
//! Rattled (Granbull), Slow Start and Crush Grip (Regigigas; the move is Past in M-C's data), Covet (legal, on Granbull's and Latias's
//! learnsets). As Showdown's data/*.ts (the Champions mod leaves them alone). Battle Bond is left out: only Greninja-Bond / Greninja-Ash can use it, and both are Past (Greninja
//! and Mega Greninja run Torrent / Protean). Inert in M-C: no M-C set uses any of them.
use super::Reg;
use crate::battle::*;
use crate::dex::*;
use crate::h;
use crate::state::*;

fn boosts_of(rv: &RV) -> Boosts { if let RV::Boosts(b) = rv { b.clone() } else { vec![] } }
/// Slow Start's this.effectState.counter (0 once it has run out or was deleted)
fn ss_counter(b: &Battle) -> f64 { b.es_ref().and_then(|s| s.get("counter")).and_then(|v| v.num()).unwrap_or(0.0) }

pub fn register(r: &mut Reg) {
    // Rattled: +1 Spe when hit by a Dark / Bug / Ghost move, and when Intimidated (boost.atk still nonzero)
    h!(r, Ability, "rattled", "onDamagingHit", |b, a| {
        let ty = b.am(a.am()).mtype; if ty == "Dark" || ty == "Bug" || ty == "Ghost" { b.boost(vec![(4, 1)], None, None, None, false, false); }
        RV::Undef });
    h!(r, Ability, "rattled", "onAfterBoost", |b, a| {
        if a.src_eff.map(|e| e.id == "intimidate").unwrap_or(false) && boosts_of(&a.relay).iter().any(|(k, v)| *k == 0 && *v != 0) {
            b.boost(vec![(4, 1)], None, None, None, false, false);
        }
        RV::Undef });
    // Slow Start: Atk and Spe halved for 5 turns (counted down at the end of each turn the holder has been active)
    h!(r, Ability, "slowstart", "onStart", |b, a| {
        let m = a.t(); if b.logging { let n = b.mon_name(m); b.add(&["-start", &n, "ability: Slow Start"]); }
        b.es().set("counter", SV::N(5.0)); RV::Undef });
    h!(r, Ability, "slowstart", "onResidual", |b, a| {
        let m = a.t(); let c = ss_counter(b);
        if b.p(m).active_turns != 0 && c != 0.0 {
            let c = c - 1.0; b.es().set("counter", SV::N(c));
            if c == 0.0 { if b.logging { let n = b.mon_name(m); b.add(&["-end", &n, "Slow Start"]); } b.es().del("counter"); }
        }
        RV::Undef });
    h!(r, Ability, "slowstart", "onModifyAtk", |b, a| { if ss_counter(b) != 0.0 { return b.cm(0.5, 1.0); } RV::Undef });
    h!(r, Ability, "slowstart", "onModifySpe", |b, a| { if ss_counter(b) != 0.0 { return b.cm(0.5, 1.0); } RV::Undef });
    h!(r, Ability, "slowstart", "onEnd", |b, a| {
        let m = a.t(); if b.p(m).being_called_back { return RV::Undef; }
        if b.logging { let n = b.mon_name(m); b.add(&["-end", &n, "Slow Start", "[silent]"]); }
        RV::Undef });
    // Crush Grip: 120 x the target's HP share, rounded as Showdown's basePowerCallback (at least 1)
    h!(r, Move, "crushgrip", "basePowerCallback", |b, a| {
        let t = a.t(); let (hp, mx) = (b.p(t).hp as i64, b.p(t).maxhp as i64);
        let r_ = hp * 4096 / mx; let bp = (120 * (100 * r_) + 2048 - 1) / 4096 / 100;
        RV::N(if bp == 0 { 1.0 } else { bp as f64 }) });
    // Special Order (Mega Tatsugiri in M-D; the user: Intrepid Sword but special): +1 SpA each time it starts, as Showdown's data/abilities.ts
    // (a3f2e8a, live with M-D); v49 made it once a battle like Intrepid Sword, which SPECIAL_ORDER_ONCE=1 keeps
    h!(r, Ability, "specialorder", "onStart", |b, a| {
        let m = a.t(); let once = crate::dex::special_order_once();
        if once && b.p(m).special_order_boost { return RV::Undef; }
        if once { b.pm(m).special_order_boost = true; } b.boost(vec![(2, 1)], Some(m), None, None, false, false); RV::Undef });
    // Covet: as Thief (batch9), Normal type
    h!(r, Move, "covet", "onAfterHit", |b, a| {
        let (t, s) = (a.t(), a.s()); let e = a.src_eff;
        if !b.p(s).item.is_empty() || b.has_vol(s, "gem") { return RV::Undef; }
        let Some(it) = b.take_item(t, Some(s)) else { return RV::Undef };
        let ok = b.single_event("TakeItem", Eff::new(Kind::Item, it), Some(SLoc::Item(t)), Tgt::Mon(s), Some(t), e, RV::S(it)).truthy() && b.set_item(s, it, None, None);
        if !ok { b.pm(t).item = it; return RV::Undef; }
        if b.logging { let (n, o) = (b.mon_name(s), b.mon_name(t)); let nm = b.dex.items.get(it).map(|x| x.name).unwrap_or(it); b.add(&["-item", &n, nm, "[from] move: Covet", &format!("[of] {}", o)]); }
        RV::Undef });
}
