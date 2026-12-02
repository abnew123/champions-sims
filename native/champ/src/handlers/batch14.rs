//! Handlers ported 2026-12-02, batch 14: what Showdown changed when Regulation M-D went live (8:39 am): Greninja-Bond is legal (its
//! Greninjite now Mega Evolves it too, see Dex::load), so Battle Bond; Porygon-Z is legal, so Conversion 2; and the other callbacks that
//! `champ missing` lists for any species legal in Showdown's M-D data (most were legal in M-C too, on sets nobody played): Axe Kick,
//! Aftermath, Stench, Run Away (the Champions mod's: never trapped), Forewarn, Corrosive Gas, Stuff Cheeks (the Champions mod drops its
//! onDisableMove). As Showdown's data/*.ts and data/mods/champions/*.ts. Still left: Magnetic Flux (Plus / Minus users) and Teatime.
use super::Reg;
use crate::battle::*;
use crate::dex::*;
use crate::h;
use crate::state::*;

pub fn register(r: &mut Reg) {
    // Battle Bond: the first KO by a move of Greninja-Bond's: +1 Atk / SpA / Spe, once a battle, while foes remain
    h!(r, Ability, "battlebond", "onSourceAfterFaint", |b, a| {
        let s = b.holder(); if b.p(s).bond_triggered { return RV::Undef; }
        let Some(e) = a.src_eff else { return RV::Undef }; if b.etype_of(&e) != EType::Move { return RV::Undef; }
        if b.p(s).species == "greninjabond" && b.p(s).hp > 0 && !b.p(s).transformed && b.sides[1 - s.0 as usize].pokemon_left > 0 {
            b.boost(vec![(0, 1), (2, 1), (4, 1)], Some(s), Some(s), None, false, false);
            if b.logging { let n = b.mon_name(s); b.add(&["-activate", &n, "ability: Battle Bond"]); }
            b.pm(s).bond_triggered = true;
        }
        RV::Undef });
    // Battle Bond's other half: Greninja-Ash's Water Shuriken hits 3 times (Greninja-Ash is Past; ported so Greninja-Bond is supported)
    h!(r, Ability, "battlebond", "onModifyMove", |b, a| {
        let (am, m) = (a.am(), a.t());
        if b.am(am).id == "watershuriken" && b.dex.species.get(b.p(m).species).map(|x| x.name) == Some("Greninja-Ash") && !b.p(m).transformed { b.amm(am).multihit = Some((3, 3)); }
        RV::Undef });
    // Conversion 2: the user becomes a random type that resists the type of the target's last move (lastMoveUsed, an ActiveMove: its type
    // after ModifyType); types in the type chart's order
    h!(r, Move, "conversion2", "onHit", |b, a| {
        let (t, s) = (a.t(), a.s());
        let Some(lm) = b.p(t).last_move_used else { return RV::B(false) };
        let at = b.p(t).last_move_used_type.unwrap_or(b.dex.mv(lm).tmpl.mtype);
        let mut names: Vec<Id> = b.dex.types.keys().copied().collect(); names.sort();
        let mut poss: Vec<Id> = vec![];
        for n in names { if b.has_type(s, n) { continue; } let c = b.dex.types[n].get(at).copied().unwrap_or(0); if c == 2 || c == 3 { poss.push(n); } }
        if poss.is_empty() { return RV::B(false); }
        let ty = poss[b.prng.sample_idx(poss.len())];
        if !b.set_type_one(s, ty) { return RV::B(false); }
        if b.logging { let n = b.mon_name(s); b.add(&["-start", &n, "typechange", ty]); }
        RV::Undef });
    // Axe Kick: crash damage (half the user's max HP) when it misses, as High Jump Kick
    h!(r, Move, "axekick", "onMoveFail", |b, a| {
        let s = a.source.unwrap(); let d = b.p(s).base_maxhp as f64 / 2.0;
        b.damage(d, Some(s), Some(s), Some(Eff::cond(id("axekick"))), false); RV::Undef });
    // Aftermath: fainting to a contact move costs the attacker a quarter of its max HP
    h!(r, Ability, "aftermath", "onDamagingHit", |b, a| {
        let (t, s) = (a.t(), a.s());
        if b.p(t).hp == 0 && b.makes_contact(a.am(), s) { let d = b.p(s).base_maxhp as f64 / 4.0; b.damage(d, Some(s), Some(t), None, false); }
        RV::Undef });
    // Stench: damaging moves get a 10% flinch (as King's Rock)
    h!(r, Ability, "stench", "onModifyMove", |b, a| {
        let am = a.am(); if b.am(am).category == "Status" { return RV::Undef; }
        let mut secs = b.am(am).secondaries.clone().unwrap_or_default();
        if secs.iter().any(|x| x.volatile_status == Some("flinch")) { return RV::Undef; }
        secs.push(HitEff { part: id(&format!("secondaries.{}", secs.len())), chance: Some(10), volatile_status: Some("flinch"), ..Default::default() });
        b.amm(am).secondaries = Some(secs); RV::Undef });
    // Run Away (Champions mod): never trapped
    h!(r, Ability, "runaway", "onTrapPokemon", |b, a| { let m = a.t(); b.pm(m).trapped = false; RV::Undef });
    h!(r, Ability, "runaway", "onMaybeTrapPokemon", |b, a| { let m = a.t(); b.pm(m).maybe_trapped = false; RV::Undef });
    // Forewarn: announces a foe's strongest move (ties drawn at random, which takes a PRNG call)
    h!(r, Ability, "forewarn", "onStart", |b, a| {
        let m = a.t(); let mut warn: Vec<(Id, MonRef)> = vec![]; let mut wbp = 1.0;
        let foes: Vec<MonRef> = b.foes(m).iter().copied().collect();
        for t in foes {
            let slots: Vec<Id> = b.p(t).move_slots.iter().map(|x| x.id).collect();
            for mid in slots {
                let tm = &b.dex.mv(mid).tmpl; let mut bp = tm.base_power;
                if tm.ohko.is_some() { bp = 150.0; }
                if mid == "counter" || mid == "metalburst" || mid == "mirrorcoat" { bp = 120.0; }
                if bp == 1.0 { bp = 80.0; }
                if bp == 0.0 && tm.category != "Status" { bp = 80.0; }
                if bp > wbp { warn = vec![(mid, t)]; wbp = bp; } else if bp == wbp { warn.push((mid, t)); }
            }
        }
        if warn.is_empty() { return RV::Undef; }
        let (mid, t) = warn[b.prng.sample_idx(warn.len())];
        if b.logging { let (n, o) = (b.mon_name(m), b.mon_name(t)); let nm = b.dex.mv(mid).tmpl.name; b.add(&["-activate", &n, "ability: Forewarn", nm, &format!("[of] {}", o)]); }
        RV::Undef });
    // Corrosive Gas: removes the targets' items
    h!(r, Move, "corrosivegas", "onHit", |b, a| {
        let (t, s) = (a.t(), a.s());
        match b.take_item(t, Some(s)) {
            Some(it) => if b.logging { let (n, o) = (b.mon_name(t), b.mon_name(s)); let nm = b.dex.items.get(it).map(|x| x.name).unwrap_or(it); b.add(&["-enditem", &n, nm, "[from] move: Corrosive Gas", &format!("[of] {}", o)]); },
            None => if b.logging { let n = b.mon_name(t); b.add(&["-fail", &n, "move: Corrosive Gas"]); },
        }
        RV::Undef });
    // Stuff Cheeks: only with a Berry; +2 Def, then eats it
    h!(r, Move, "stuffcheeks", "onTry", |b, a| {
        let m = a.t(); let it = b.p(m).item;
        RV::B(b.dex.items.get(it).map(|i| i.raw.get("isBerry").and_then(|x| x.as_bool()).unwrap_or(false)).unwrap_or(false)) });
    h!(r, Move, "stuffcheeks", "onHit", |b, a| {
        let m = a.t(); if !b.boost(vec![(1, 2)], None, None, None, false, false).truthy() { return RV::Null; }
        b.eat_item(m, true, None, None); RV::Undef });
}
