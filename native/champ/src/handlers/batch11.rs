//! Handlers ported 2026-12-02, batch 11: items the user heard will come with Regulation M-D (Choice Band, Choice Specs, Weakness Policy,
//! Adrenaline Orb, Mirror Herb; Assault Vest, Choice Scarf, Flame Orb and Toxic Orb were already ported). As Showdown's data/items.ts,
//! which the Champions mod leaves alone (it only marks them Past). Inert in M-C: no M-C set carries any of them.
use super::Reg;
use crate::battle::*;
use crate::dex::*;
use crate::h;
use crate::state::*;

fn boosts_of(rv: &RV) -> Boosts { if let RV::Boosts(b) = rv { b.clone() } else { vec![] } }
/// Mirror Herb's effectState.boosts, kept in the item state as Opportunist keeps its own (batch9): "atk:1,spe:2" in insertion order
fn mh_boosts(b: &Battle) -> Option<Boosts> {
    let s = b.es_ref()?.get("boosts")?.s()?;
    Some(s.split(',').filter(|x| x.contains(':')).filter_map(|x| { let (k, v) = x.split_once(':')?; Some((boost_idx(k) as u8, v.parse().ok()?)) }).collect())
}
/// if (!this.effectState.ready) return; this.effectState.target.useItem();
fn mh_use(b: &mut Battle) -> RV {
    if !b.es_ref().and_then(|s| s.get("ready")).map(|v| v.truthy()).unwrap_or(false) { return RV::Undef; }
    let m = b.holder(); b.use_item(m, None, None); RV::Undef
}

pub fn register(r: &mut Reg) {
    // Choice Band / Choice Specs: as Choice Scarf (items.rs), with x1.5 Atk / SpA (no Dynamax in Champions)
    for it in ["choiceband", "choicespecs"] {
        h!(r, Item, it, "onStart", |b, a| { let m = a.t(); b.remove_volatile(m, "choicelock"); RV::Undef });
        h!(r, Item, it, "onModifyMove", |b, a| { let m = a.t(); b.add_volatile(m, "choicelock", None, None); RV::Undef });
    }
    h!(r, Item, "choiceband", "onModifyAtk", |b, a| { b.cm(1.5, 1.0) });
    h!(r, Item, "choicespecs", "onModifySpA", |b, a| { b.cm(1.5, 1.0) });
    // Weakness Policy: hit super effectively by a move without fixed damage (damage / damageCallback): +2 Atk and SpA (the item's boosts, in use_item)
    h!(r, Item, "weaknesspolicy", "onDamagingHit", |b, a| {
        let (t, am) = (a.t(), a.am()); let mid = b.am(am).id;
        if b.am(am).fixed_damage.is_some() || b.am(am).level_damage || b.dex.mv(mid).eff.has_fn("damageCallback") { return RV::Undef; }
        let sl = b.slot_name(t);
        if b.amm(am).hd(sl).type_mod > 0 { b.use_item(t, None, None); }
        RV::Undef });
    // Adrenaline Orb: +1 Spe when Intimidated, also when an ability blocks the drop (boost.atk deleted), not when Atk is already at -6
    // (boost.atk capped to 0) or Spe at +6
    h!(r, Item, "adrenalineorb", "onAfterBoost", |b, a| {
        let t = a.t();
        if b.p(t).boosts[4] == 6 || boosts_of(&a.relay).iter().any(|(k, v)| *k == 0 && *v == 0) { return RV::Undef; }
        if a.src_eff.map(|e| e.id == "intimidate").unwrap_or(false) { b.use_item(t, None, None); }
        RV::Undef });
    // Mirror Herb: the foes' raised stats, copied (and the herb used up) once the current action ends; Opportunist's twin
    h!(r, Item, "mirrorherb", "onFoeAfterBoost", |b, a| {
        if a.src_eff.map(|e| e.id == "opportunist" || e.id == "mirrorherb").unwrap_or(false) { return RV::Undef; }
        let mut cur = mh_boosts(b).unwrap_or_default();
        let mut ready = false;
        for (k, v) in boosts_of(&a.relay) {
            if v > 0 { match cur.iter_mut().find(|(x, _)| *x == k) { Some(e) => e.1 += v, None => cur.push((k, v)) } ready = true; }
        }
        let s = if cur.is_empty() { "-".to_string() } else { cur.iter().map(|(k, v)| format!("{}:{}", BOOST_NAMES[*k as usize], v)).collect::<Vec<_>>().join(",") };
        b.es().set("boosts", SV::S(id(&s)));
        if ready { b.es().set("ready", SV::B(true)); }
        RV::Undef });
    h!(r, Item, "mirrorherb", "onAnySwitchIn", |b, a| { mh_use(b) });
    h!(r, Item, "mirrorherb", "onAnyAfterMega", |b, a| { mh_use(b) });
    h!(r, Item, "mirrorherb", "onAnyAfterTerastallization", |b, a| { mh_use(b) });
    h!(r, Item, "mirrorherb", "onAnyAfterMove", |b, a| { mh_use(b) });
    h!(r, Item, "mirrorherb", "onResidual", |b, a| { mh_use(b) });
    h!(r, Item, "mirrorherb", "onUse", |b, a| { let m = a.t(); if let Some(bo) = mh_boosts(b) { b.boost(bo, Some(m), None, None, false, false); } RV::Undef });
    h!(r, Item, "mirrorherb", "onEnd", |b, a| {
        if let Some(s) = b.es_ref() { if s.get("boosts").is_some() || s.get("ready").is_some() { let e = b.es(); e.del("boosts"); e.del("ready"); } }
        RV::Undef });
}
