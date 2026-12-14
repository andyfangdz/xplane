//! The aircraft load editor of the weight-and-balance page.
//!
//! Perspective+ 190-02183-03 Rev A, figure 5-81. The SR20 without ice
//! protection has six editable load entries.
use super::display::{BLACK, Pen, advance, pt};
use sr20g6_core::{
    eis::{CYAN, Ink, WHITE},
    wb::MAX_BAGGAGE_LB,
};

const OUTLINE: Ink = 0xff858585;

pub(super) fn wb_load(pen: &mut Pen, load: &[f64; 6], focus: i32, editing: bool) {
    pen.rect(720.0, 80.0, 1002.0, 702.0, BLACK);

    // Mirror each contour about the centreline. The wing and tail run past
    // the frame, as in the original planning view.
    for side in [-1.0_f32, 1.0] {
        let p = |dx: f32, y: f32| pt(861.0 + side * dx, y);
        let mut outline = |points: &[[f32; 2]]| pen.line_strip(OUTLINE, 1.0, points);
        let body = [
            p(70.0, 81.0),
            p(72.0, 123.0),
            p(73.0, 169.0),
            p(73.0, 281.0),
            p(72.0, 320.0),
            p(70.0, 356.0),
            p(66.0, 394.0),
            p(60.0, 434.0),
            p(53.0, 470.0),
            p(44.0, 511.0),
            p(35.0, 550.0),
            p(27.0, 584.0),
            p(21.0, 612.0),
            p(16.0, 642.0),
            p(12.0, 672.0),
            p(11.0, 701.0),
        ];
        let windshield = [
            p(0.0, 91.0),
            p(12.0, 92.0),
            p(24.0, 95.0),
            p(35.0, 100.0),
            p(45.0, 107.0),
            p(54.0, 116.0),
            p(62.0, 127.0),
            p(68.0, 140.0),
            p(71.0, 153.0),
            p(72.0, 166.0),
            p(69.0, 177.0),
            p(62.0, 184.0),
            p(50.0, 184.0),
            p(31.0, 179.0),
            p(14.0, 176.0),
            p(0.0, 175.0),
        ];
        let wing = [
            p(140.0, 186.0),
            p(85.0, 183.0),
            p(78.0, 182.0),
            p(73.0, 177.0),
        ];
        let flap_seam = [
            p(140.0, 336.0),
            p(106.0, 339.0),
            p(109.0, 371.0),
            p(140.0, 367.0),
        ];
        let fairing = [p(109.0, 371.0), p(71.0, 374.0), p(67.0, 377.0)];
        let door = [
            p(73.0, 181.0),
            p(66.0, 191.0),
            p(60.0, 205.0),
            p(57.0, 229.0),
            p(55.0, 256.0),
            p(55.0, 286.0),
            p(56.0, 295.0),
            p(59.0, 298.0),
            p(64.0, 297.0),
            p(69.0, 291.0),
            p(73.0, 281.0),
        ];
        let rear_window = [
            p(72.0, 300.0),
            p(69.0, 307.0),
            p(63.0, 312.0),
            p(53.0, 316.0),
            p(56.0, 344.0),
            p(55.0, 367.0),
            p(52.0, 385.0),
        ];
        let hatch = [
            p(0.0, 432.0),
            p(11.0, 433.0),
            p(20.0, 436.0),
            p(26.0, 440.0),
            p(29.0, 446.0),
            p(29.0, 457.0),
            p(26.0, 480.0),
            p(23.0, 492.0),
            p(0.0, 493.0),
        ];
        outline(&body);
        outline(&windshield);
        outline(&wing);
        outline(&flap_seam);
        outline(&fairing);
        outline(&door);
        outline(&rear_window);
        outline(&hatch);
    }
    pen.frame(720.0, 80.0, 1002.0, 702.0, "Aircraft Load");

    // These are the simulator's payload station capacities for the combined
    // front and rear rows. There is no separate per-seat warning.
    const ROW_LB: f64 = 440.0;
    const OVERLOAD_INK: Ink = 0xff00bfff;
    let front = load[0] + load[1] > ROW_LB;
    let rear = load[2] + load[3] + load[4] > ROW_LB;
    let baggage = load[5] > MAX_BAGGAGE_LB;
    let entries: [(&str, f32, f32, bool); 6] = [
        ("Pilot", 818.0, 198.0, front),
        ("Copilot", 904.0, 198.0, front),
        ("Pass M", 861.0, 322.0, rear),
        ("Pass L", 818.0, 388.0, rear),
        ("Pass R", 904.0, 388.0, rear),
        ("Baggage", 861.0, 477.0, baggage),
    ];
    pen.layer = xplane_g1000::Layer::Indications;
    for (i, &(name, x, y, over)) in entries.iter().enumerate() {
        let focused = focus == i as i32;
        let ink = if over { OVERLOAD_INK } else { CYAN };
        pen.rect(x - 43.0, y - 15.0, x + 43.0, y + 39.0, BLACK);
        pen.label(x, y, 8, WHITE, name);
        let valid = load[i].is_finite() && load[i] >= 0.0;
        let digits = if valid {
            format!("{:.0}", load[i])
        } else {
            String::new()
        };
        let count = digits.len();
        let value = if count > 0 && count <= 5 {
            digits.as_str()
        } else {
            "----"
        };
        let half = advance(11, value) * 0.5;
        let center = x - 9.0;
        // The unit stays outside the cursor so an over-limit row or baggage
        // load stays amber while the pilot edits its digits.
        if focused {
            pen.rect(
                center - half - 2.0,
                y + 11.0,
                center + half + 2.0,
                y + 35.0,
                CYAN,
            );
            if editing {
                pen.rect(center - half, y + 32.0, center + half, y + 34.0, BLACK);
            }
        }
        pen.label(
            center,
            y + 30.0,
            11,
            if focused { BLACK } else { ink },
            value,
        );
        pen.label(center + half + 10.0, y + 30.0, 8, ink, "LB");
    }
    pen.layer = xplane_g1000::Layer::Background;
}
