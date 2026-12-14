//! What a window shows, as plain data. The plugin fills a [`Page`] from the
//! aircraft's state every frame; the view only draws it.
pub use crate::theme::Tone;

/// A run of text in one tone.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Text {
    pub text: String,
    pub tone: Tone,
}

impl Text {
    pub fn new(text: impl Into<String>, tone: Tone) -> Self {
        Self {
            text: text.into(),
            tone,
        }
    }
}

/// Shorthand for [`Text::new`].
pub fn text(text: impl Into<String>, tone: Tone) -> Text {
    Text::new(text, tone)
}

/// Something the pilot can select. Its name sits at the left and its state,
/// when it has one, at the right.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Control {
    /// Reported back in the [`Action`](crate::view::Action).
    pub id: u32,
    /// Runs of text at the left, side by side.
    pub name: Vec<Text>,
    /// Right-aligned state.
    pub state: Option<Text>,
    /// False shows the control dimmed and reports nothing.
    pub enabled: bool,
    /// The chosen one of a set of choices.
    pub selected: bool,
    /// Whether a right click reports [`Action::Secondary`](crate::view::Action::Secondary).
    pub secondary: bool,
}

impl Control {
    /// An enabled control with one run of text and no state.
    pub fn new(id: u32, name: Text) -> Self {
        Self {
            id,
            name: vec![name],
            enabled: true,
            ..Self::default()
        }
    }

    /// The same with a right-aligned state.
    pub fn with_state(mut self, state: Text) -> Self {
        self.state = Some(state);
        self
    }

    /// Enabled or not.
    pub fn enabled(mut self, enabled: bool) -> Self {
        self.enabled = enabled;
        self
    }

    /// Selected or not.
    pub fn selected(mut self, selected: bool) -> Self {
        self.selected = selected;
        self
    }
}

/// One part of a window, top to bottom.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Block {
    /// A section heading, with an optional caption at the right.
    Heading(Text, Option<Text>),
    /// Runs of text side by side. They wrap onto more lines when narrow.
    Line(Vec<Text>),
    /// Rows of cells in aligned columns. The header, when not empty, is the
    /// first row.
    Table {
        header: Vec<Text>,
        rows: Vec<Vec<Text>>,
    },
    /// Controls in equal columns, row by row. `None` leaves a slot empty.
    Controls {
        columns: usize,
        items: Vec<Option<Control>>,
    },
    /// A small wrapped note.
    Note(Text),
    /// Extra space between groups.
    Gap,
}

/// A whole window.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Page {
    /// Tab names. Empty shows no tab bar.
    pub tabs: Vec<String>,
    /// The tab shown.
    pub tab: usize,
    /// The content. It scrolls when it does not fit.
    pub body: Vec<Block>,
    /// Kept in view at the bottom of the window.
    pub footer: Vec<Block>,
}

impl Page {
    /// Every text the page shows, in order, with its tone. For tests.
    pub fn texts(&self) -> Vec<&Text> {
        let mut out = Vec::new();
        for block in self.body.iter().chain(&self.footer) {
            match block {
                Block::Heading(title, aside) => {
                    out.push(title);
                    out.extend(aside);
                }
                Block::Line(runs) => out.extend(runs),
                Block::Table { header, rows } => {
                    out.extend(header);
                    for row in rows {
                        out.extend(row);
                    }
                }
                Block::Controls { items, .. } => {
                    for control in items.iter().flatten() {
                        out.extend(&control.name);
                        out.extend(&control.state);
                    }
                }
                Block::Note(note) => out.push(note),
                Block::Gap => {}
            }
        }
        out
    }

    /// The tone of the first text that reads exactly `wanted`.
    pub fn tone_of(&self, wanted: &str) -> Option<Tone> {
        self.texts()
            .into_iter()
            .find(|t| t.text == wanted)
            .map(|t| t.tone)
    }

    /// Whether the page shows exactly this text somewhere.
    pub fn has(&self, wanted: &str) -> bool {
        self.tone_of(wanted).is_some()
    }

    /// Every control on the page.
    pub fn controls(&self) -> Vec<&Control> {
        self.body
            .iter()
            .chain(&self.footer)
            .filter_map(|block| match block {
                Block::Controls { items, .. } => Some(items.iter().flatten()),
                _ => None,
            })
            .flatten()
            .collect()
    }

    /// The control with this id.
    pub fn control(&self, id: u32) -> Option<&Control> {
        self.controls().into_iter().find(|c| c.id == id)
    }
}
