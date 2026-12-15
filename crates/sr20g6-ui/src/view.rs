//! The egui view of a [`Page`]. It draws the page and reports the control the
//! pilot used; it changes nothing itself. The mouse wheel only scrolls.
use crate::{
    page::{Block, Control, Page, Text},
    theme::{self, Tone},
};
use egui::{
    Align, Align2, Color32, FontId, Frame, Layout, Margin, Rect, RichText, Sense, Stroke, Ui, vec2,
};
use std::collections::BTreeMap;

/// What the pilot did.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action {
    /// Selected a tab, by position.
    Tab(usize),
    /// Selected a control, by id.
    Press(u32),
    /// Right-clicked a control that takes a right click, by id.
    Secondary(u32),
}

/// What the view keeps between frames.
#[derive(Clone, Debug, Default)]
pub struct ViewState {
    /// What was done in the last frame.
    pub actions: Vec<Action>,
    /// Where each control was drawn in the last frame, by id.
    pub hit_regions: BTreeMap<u32, Rect>,
    /// Where each tab was drawn in the last frame.
    pub tab_regions: Vec<Rect>,
    /// How far the body was scrolled down in the last frame, in points.
    pub body_scroll: f32,
}

/// Gap between the runs of a line.
const RUN_GAP: f32 = 18.;
/// Inner margin of the window.
const MARGIN: i8 = 10;

fn rich(text: &Text) -> RichText {
    RichText::new(&text.text).color(text.tone.color())
}

impl ViewState {
    /// The actions of the last frame, leaving none.
    pub fn take_actions(&mut self) -> Vec<Action> {
        std::mem::take(&mut self.actions)
    }

    /// Draw a page into the whole of `ui`.
    pub fn show(&mut self, ui: &mut Ui, page: &Page) {
        self.actions.clear();
        self.hit_regions.clear();
        self.tab_regions.clear();
        let frame = Frame::new()
            .fill(theme::CANVAS)
            .inner_margin(Margin::symmetric(MARGIN, 6));
        if !page.tabs.is_empty() {
            egui::Panel::top("sr20g6-tabs")
                .frame(frame)
                .resizable(false)
                .show(ui, |ui| self.tabs(ui, page));
        }
        if !page.footer.is_empty() {
            egui::Panel::bottom("sr20g6-footer")
                .frame(frame)
                .resizable(false)
                .show(ui, |ui| self.blocks(ui, &page.footer, "footer"));
        }
        egui::CentralPanel::default()
            .frame(frame.inner_margin(Margin::symmetric(MARGIN, 8)))
            .show(ui, |ui| {
                let body = egui::ScrollArea::vertical()
                    .id_salt(("sr20g6-body", page.tab))
                    .auto_shrink([false; 2])
                    .show(ui, |ui| self.blocks(ui, &page.body, "body"));
                self.body_scroll = body.state.offset.y;
            });
    }

    fn tabs(&mut self, ui: &mut Ui, page: &Page) {
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = 4.;
            let count = page.tabs.len() as f32;
            let width = ((ui.available_width() - 4. * (count - 1.)) / count)
                .max(ui.spacing().interact_size.x);
            for (index, name) in page.tabs.iter().enumerate() {
                let selected = index == page.tab;
                let tone = if selected { Tone::Cyan } else { Tone::Grey };
                let (rect, response) =
                    ui.allocate_exact_size(vec2(width, theme::CONTROL_HEIGHT + 2.), Sense::click());
                let fill = if selected {
                    theme::CONTROL_ACTIVE
                } else if response.hovered() {
                    theme::CONTROL_HOVER
                } else {
                    theme::CONTROL
                };
                let painter = ui.painter();
                painter.rect(
                    rect,
                    3.,
                    fill,
                    Stroke::new(
                        1.,
                        if selected {
                            tone.color()
                        } else {
                            theme::OUTLINE
                        },
                    ),
                    egui::StrokeKind::Inside,
                );
                painter.text(
                    rect.center(),
                    Align2::CENTER_CENTER,
                    name,
                    FontId::proportional(theme::BODY),
                    tone.color(),
                );
                if response.clicked() {
                    self.actions.push(Action::Tab(index));
                }
                self.tab_regions.push(rect);
            }
        });
    }

    fn blocks(&mut self, ui: &mut Ui, blocks: &[Block], salt: &str) {
        for (index, block) in blocks.iter().enumerate() {
            match block {
                Block::Heading(title, aside) => {
                    ui.horizontal(|ui| {
                        ui.label(rich(title).strong());
                        if let Some(aside) = aside {
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                ui.label(rich(aside));
                            });
                        }
                    });
                }
                Block::Line(runs) => {
                    ui.horizontal_wrapped(|ui| {
                        ui.spacing_mut().item_spacing.x = RUN_GAP;
                        for run in runs {
                            ui.label(rich(run));
                        }
                    });
                }
                Block::Table { header, rows } => {
                    egui::Grid::new((salt, index))
                        .spacing(vec2(RUN_GAP, 3.))
                        .show(ui, |ui| {
                            if !header.is_empty() {
                                for cell in header {
                                    ui.label(rich(cell));
                                }
                                ui.end_row();
                            }
                            for row in rows {
                                for cell in row {
                                    ui.label(rich(cell));
                                }
                                ui.end_row();
                            }
                        });
                }
                Block::Controls { columns, items } => self.controls(ui, *columns, items),
                Block::Note(note) => {
                    ui.add(egui::Label::new(rich(note).size(theme::SMALL)).wrap());
                }
                Block::Gap => ui.add_space(6.),
            }
        }
    }

    fn controls(&mut self, ui: &mut Ui, columns: usize, items: &[Option<Control>]) {
        let columns = columns.max(1);
        let gap = 6.;
        let width =
            ((ui.available_width() - gap * (columns as f32 - 1.)) / columns as f32).max(40.);
        for row in items.chunks(columns) {
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                for slot in row {
                    match slot {
                        Some(control) => self.control(ui, control, width),
                        None => {
                            ui.allocate_exact_size(
                                vec2(width, theme::CONTROL_HEIGHT),
                                Sense::hover(),
                            );
                        }
                    }
                }
            });
        }
    }

    fn control(&mut self, ui: &mut Ui, c: &Control, width: f32) {
        let sense = if c.enabled {
            Sense::click()
        } else {
            Sense::hover()
        };
        let (rect, response) = ui.allocate_exact_size(vec2(width, theme::CONTROL_HEIGHT), sense);
        self.hit_regions.insert(c.id, rect);
        let fill = if !c.enabled {
            theme::CONTROL_DISABLED
        } else if c.selected || response.is_pointer_button_down_on() {
            theme::CONTROL_ACTIVE
        } else if response.hovered() {
            theme::CONTROL_HOVER
        } else {
            theme::CONTROL
        };
        let outline = if c.selected {
            Tone::Cyan.color()
        } else {
            theme::OUTLINE
        };
        let ink = |tone: Tone| -> Color32 {
            if c.enabled {
                tone.color()
            } else {
                tone.color().gamma_multiply(0.6)
            }
        };
        let painter = ui.painter_at(rect);
        painter.rect(
            rect,
            3.,
            fill,
            Stroke::new(1., outline),
            egui::StrokeKind::Inside,
        );
        let font = FontId::proportional(theme::BODY);
        let inner = rect.shrink2(vec2(8., 0.));
        let mut right = inner.right();
        if let Some(state) = &c.state {
            let galley = painter.layout_no_wrap(state.text.clone(), font.clone(), ink(state.tone));
            right -= galley.size().x;
            painter.galley(
                egui::pos2(right, rect.center().y - galley.size().y / 2.),
                galley,
                Color32::WHITE,
            );
            right -= 8.;
        }
        let names =
            painter.with_clip_rect(Rect::from_x_y_ranges(inner.left()..=right, rect.y_range()));
        let mut x = inner.left();
        for run in &c.name {
            let galley = names.layout_no_wrap(run.text.clone(), font.clone(), ink(run.tone));
            let size = galley.size();
            names.galley(
                egui::pos2(x, rect.center().y - size.y / 2.),
                galley,
                Color32::WHITE,
            );
            x += size.x + 8.;
        }
        if !c.enabled {
            return;
        }
        if response.clicked() {
            self.actions.push(Action::Press(c.id));
        }
        if c.secondary && response.secondary_clicked() {
            self.actions.push(Action::Secondary(c.id));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::page::text;
    use egui::{Event, PointerButton, Pos2};

    fn page() -> Page {
        let mut breaker =
            Control::new(7, text("PITOT HEAT", Tone::White)).with_state(text("7.5", Tone::Green));
        breaker.secondary = true;
        Page {
            tabs: vec!["One".into(), "Two".into()],
            tab: 0,
            body: vec![
                Block::Heading(text("HEADING", Tone::Cyan), None),
                Block::Controls {
                    columns: 2,
                    items: vec![
                        Some(breaker),
                        Some(Control::new(8, text("Locked", Tone::White)).enabled(false)),
                        None,
                        Some(Control::new(9, text("Plain", Tone::Cyan))),
                    ],
                },
            ],
            footer: vec![Block::Line(vec![text("Footer", Tone::Grey)])],
        }
    }

    fn frame(ctx: &egui::Context, state: &mut ViewState, page: &Page, events: Vec<Event>) {
        let input = egui::RawInput {
            screen_rect: Some(Rect::from_min_size(Pos2::ZERO, vec2(600., 400.))),
            events,
            ..Default::default()
        };
        let mut output = ctx.run_ui(input, |ui| state.show(ui, page));
        output.textures_delta.clear();
    }

    fn press(pos: Pos2, button: PointerButton, pressed: bool) -> Event {
        Event::PointerButton {
            pos,
            button,
            pressed,
            modifiers: Default::default(),
        }
    }

    /// Press and release `button` at `pos`; the actions of both frames.
    fn click_at(
        ctx: &egui::Context,
        state: &mut ViewState,
        page: &Page,
        pos: Pos2,
        button: PointerButton,
    ) -> Vec<Action> {
        frame(
            ctx,
            state,
            page,
            vec![Event::PointerMoved(pos), press(pos, button, true)],
        );
        let mut actions = state.take_actions();
        frame(ctx, state, page, vec![press(pos, button, false)]);
        actions.extend(state.take_actions());
        actions
    }

    fn setup() -> (egui::Context, ViewState, Page) {
        let ctx = egui::Context::default();
        theme::apply(&ctx);
        let mut state = ViewState::default();
        let page = page();
        frame(&ctx, &mut state, &page, vec![]);
        frame(&ctx, &mut state, &page, vec![]);
        (ctx, state, page)
    }

    #[test]
    fn a_click_reports_the_control() {
        let (ctx, mut state, page) = setup();
        let pos = state.hit_regions[&9].center();
        let actions = click_at(&ctx, &mut state, &page, pos, PointerButton::Primary);
        assert_eq!(actions, [Action::Press(9)]);
        let pos = state.hit_regions[&7].center();
        let actions = click_at(&ctx, &mut state, &page, pos, PointerButton::Primary);
        assert_eq!(actions, [Action::Press(7)]);
    }

    #[test]
    fn a_disabled_control_reports_nothing() {
        let (ctx, mut state, page) = setup();
        let pos = state.hit_regions[&8].center();
        for button in [PointerButton::Primary, PointerButton::Secondary] {
            assert!(click_at(&ctx, &mut state, &page, pos, button).is_empty());
        }
    }

    #[test]
    fn a_right_click_reports_the_secondary_action_where_taken() {
        let (ctx, mut state, page) = setup();
        let pos = state.hit_regions[&7].center();
        let actions = click_at(&ctx, &mut state, &page, pos, PointerButton::Secondary);
        assert_eq!(actions, [Action::Secondary(7)]);
        let pos = state.hit_regions[&9].center();
        assert!(click_at(&ctx, &mut state, &page, pos, PointerButton::Secondary).is_empty());
    }

    #[test]
    fn tabs_report_their_position() {
        let (ctx, mut state, page) = setup();
        assert_eq!(state.tab_regions.len(), 2);
        let pos = state.tab_regions[1].center();
        let actions = click_at(&ctx, &mut state, &page, pos, PointerButton::Primary);
        assert_eq!(actions, [Action::Tab(1)]);
    }

    #[test]
    fn the_wheel_changes_nothing() {
        let (ctx, mut state, page) = setup();
        for id in [7, 8, 9] {
            let pos = state.hit_regions[&id].center();
            for clicks in [3., -3.] {
                frame(
                    &ctx,
                    &mut state,
                    &page,
                    vec![
                        Event::PointerMoved(pos),
                        Event::MouseWheel {
                            unit: egui::MouseWheelUnit::Line,
                            delta: vec2(0., clicks),
                            phase: egui::TouchPhase::Move,
                            modifiers: Default::default(),
                        },
                    ],
                );
                assert!(state.actions.is_empty());
            }
        }
        let pos = state.tab_regions[1].center();
        frame(
            &ctx,
            &mut state,
            &page,
            vec![
                Event::PointerMoved(pos),
                Event::MouseWheel {
                    unit: egui::MouseWheelUnit::Line,
                    delta: vec2(0., -3.),
                    phase: egui::TouchPhase::Move,
                    modifiers: Default::default(),
                },
            ],
        );
        assert!(state.actions.is_empty());
    }

    #[test]
    fn the_page_lists_its_texts_and_controls() {
        let page = page();
        assert_eq!(page.tone_of("7.5"), Some(Tone::Green));
        assert!(page.has("Footer"));
        assert_eq!(page.controls().len(), 3);
        assert!(!page.control(8).unwrap().enabled);
    }
}
