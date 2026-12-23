//! The initial fuel entry page.
//!
//! Fuel entry and the weight-and-balance calculator share one transaction;
//! only a confirmed fuel change reaches the simulator's totalizer.
use super::display::{BLACK, Pen};
use sr20g6_core::{
    eis::{CYAN, GRAY, WHITE, fraction},
    num::{max, min},
    wb::Editor,
};

pub(super) fn draw_fuel(p: &mut Pen, state: &Editor) {
    let proposed = state.proposed;
    let prior_fuel = state.prior_fuel;
    p.softkey(10, "UNDO", false);
    // Perspective+ Pilot's Guide 190-02183-03 Rev A, Figs 3-9 and 5-83.
    p.softkey(2, "FULL", false);
    p.softkey(3, "TABS", false);
    p.softkey(11, "W&B", false);
    p.label(588.0, 108.0, 14, WHITE, "Cirrus SR20");
    p.frame(476.0, 144.0, 700.0, 198.0, "Initial Usable Fuel");
    p.label(588.0, 188.0, 14, CYAN, &format!("{proposed:.1}"));
    let level = |gallons: f64| 607.0 - 380.0 * fraction(gallons, 0.0, 56.0);
    p.rect(521.0, 226.0, 655.0, 608.0, GRAY);
    p.rect(522.0, 227.0, 654.0, 607.0, BLACK);
    let old_y = level(prior_fuel);
    let new_y = level(proposed);
    let base_y = max(old_y, new_y);
    if base_y < 607.0 {
        p.rect(522.0, base_y, 654.0, 607.0, 0xffdbb579);
    }
    if old_y != new_y {
        p.rect(522.0, min(old_y, new_y), 654.0, base_y, 0xffb6744e);
    }
    for gallons in [0, 10, 20, 30, 40, 50, 56] {
        let y = level(f64::from(gallons));
        p.rect(655.0, y - 1.0, 663.0, y + 1.0, GRAY);
        p.label(701.0, y + 5.0, 8, WHITE, &format!("{gallons:2} GAL"));
    }
    p.pointer(521.0, new_y, -13.0, CYAN);
    p.label(588.0, 656.0, 11, WHITE, "Adjust level with FMS knob");
    p.label(588.0, 684.0, 11, WHITE, "Inner knob:  1 gal");
    p.label(588.0, 712.0, 11, WHITE, "Outer knob: 10 gal");
    p.frame(796.0, 671.0, 1008.0, 727.0, "Fuel Added");
    p.label(
        902.0,
        716.0,
        14,
        CYAN,
        &format!("{:+.1}", proposed - prior_fuel),
    );
}
