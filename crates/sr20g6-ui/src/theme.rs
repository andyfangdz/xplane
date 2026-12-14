//! Colours, sizes and the egui style of the windows.
use egui::{Color32, CornerRadius, Stroke, TextStyle, Vec2, Visuals};

/// What a piece of text means. Each tone keeps the colour the windows have
/// always used for it.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash)]
pub enum Tone {
    /// Normal text.
    #[default]
    White,
    /// Headings and things to select.
    Cyan,
    /// Captions and unavailable items.
    Grey,
    /// Cautions.
    Amber,
    /// Normal states.
    Green,
    /// Warnings.
    Red,
}

impl Tone {
    /// The colour of the tone.
    pub fn color(self) -> Color32 {
        match self {
            Tone::White => Color32::from_rgb(242, 247, 255),
            Tone::Cyan => Color32::from_rgb(74, 219, 237),
            Tone::Grey => Color32::from_rgb(184, 199, 214),
            Tone::Amber => Color32::from_rgb(255, 184, 79),
            Tone::Green => Color32::from_rgb(138, 230, 158),
            Tone::Red => Color32::from_rgb(255, 89, 77),
        }
    }
}

/// Window background.
pub const CANVAS: Color32 = Color32::from_rgb(22, 29, 36);
/// Background of a group of readouts.
pub const CARD: Color32 = Color32::from_rgb(31, 41, 50);
/// A control at rest.
pub const CONTROL: Color32 = Color32::from_rgb(40, 54, 66);
/// A control under the pointer.
pub const CONTROL_HOVER: Color32 = Color32::from_rgb(54, 74, 90);
/// A control being pressed, or the selected one of a choice.
pub const CONTROL_ACTIVE: Color32 = Color32::from_rgb(38, 92, 112);
/// A control that cannot be used now.
pub const CONTROL_DISABLED: Color32 = Color32::from_rgb(30, 38, 45);
/// Control and card outlines.
pub const OUTLINE: Color32 = Color32::from_rgb(64, 82, 96);

/// Size of body text, points.
pub const BODY: f32 = 13.;
/// Size of small notes, points.
pub const SMALL: f32 = 11.5;
/// Height of a control, points.
pub const CONTROL_HEIGHT: f32 = 24.;

/// Put the windows' style on a context.
pub fn apply(context: &egui::Context) {
    let mut style = (*context.style_of(egui::Theme::Dark)).clone();
    let mut v = Visuals::dark();
    v.panel_fill = CANVAS;
    v.window_fill = CANVAS;
    v.extreme_bg_color = CANVAS;
    v.override_text_color = Some(Tone::White.color());
    v.weak_text_color = Some(Tone::Grey.color());
    v.selection.bg_fill = CONTROL_ACTIVE;
    v.selection.stroke = Stroke::new(1., Tone::Cyan.color());
    v.widgets.noninteractive.bg_stroke = Stroke::new(1., OUTLINE);
    v.widgets.inactive.bg_fill = CONTROL;
    v.widgets.inactive.weak_bg_fill = CONTROL;
    v.widgets.hovered.bg_fill = CONTROL_HOVER;
    v.widgets.hovered.weak_bg_fill = CONTROL_HOVER;
    v.widgets.active.bg_fill = CONTROL_ACTIVE;
    v.widgets.active.weak_bg_fill = CONTROL_ACTIVE;
    v.widgets.open = v.widgets.active;
    v.window_corner_radius = CornerRadius::same(4);
    v.warn_fg_color = Tone::Amber.color();
    v.error_fg_color = Tone::Red.color();
    style.visuals = v;
    style.spacing.item_spacing = Vec2::new(8., 5.);
    style.spacing.button_padding = Vec2::new(8., 4.);
    style.spacing.interact_size = Vec2::new(32., CONTROL_HEIGHT);
    // A solid bar shows there is more to scroll to.
    style.spacing.scroll = egui::style::ScrollStyle::solid();
    style.spacing.scroll.bar_width = 8.;
    for (kind, size) in [
        (TextStyle::Heading, BODY),
        (TextStyle::Body, BODY),
        (TextStyle::Button, BODY),
        (TextStyle::Monospace, BODY),
        (TextStyle::Small, SMALL),
    ] {
        if let Some(font) = style.text_styles.get_mut(&kind) {
            font.size = size;
        }
    }
    context.set_style_of(egui::Theme::Dark, style);
    context.set_theme(egui::Theme::Dark);
}
