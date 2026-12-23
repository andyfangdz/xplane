//! Perspective+ Appendix A message advisories. They share the rightmost
//! softkey and Alerts list with CAS, but have no upper-window row or tone.
//! One acknowledgement serves both GDUs. Each GDU has its own cursor.

use super::{Cas, Id, Press};

/// Discrete failures the host can actually distinguish. Default is healthy.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Faults {
    /// Individual receiver faults, with power available.
    pub gps: [bool; 2],
    /// Positive indication of a common loss of GPS position despite a
    /// powered path. Does not depend on DME, CDI or an active route.
    pub position_lost: bool,
    /// Inoperative or unpowered integrated avionics units.
    pub gia: [bool; 2],
    /// Unavailable COM paths.
    pub com: [bool; 2],
    /// Unavailable transponder.
    pub xpdr: bool,
}

/// Bit positions used in the system message diagnostics.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum Message {
    /// Receiver 1 fault.
    Gps1,
    /// Receiver 2 fault.
    Gps2,
    /// An integrated avionics path failed.
    Path,
    /// No valid GPS navigation solution.
    NavLost,
    /// Radio 1 fault.
    Com1,
    /// Radio 2 fault.
    Com2,
    /// Transponder unavailable.
    Xpdr,
}

impl Message {
    pub(super) const ALL: [Self; 7] = [
        Self::Gps1,
        Self::Gps2,
        Self::Path,
        Self::Com1,
        Self::Com2,
        Self::Xpdr,
        Self::NavLost,
    ];

    /// Mask for a single indication.
    pub fn bit(self) -> u32 {
        1 << self as u8
    }

    fn present(self, f: Faults) -> bool {
        let lost = |n: usize| f.gps[n] || f.gia[n];
        match self {
            Self::Gps1 => f.gps[0] && !f.gia[0],
            Self::Gps2 => f.gps[1] && !f.gia[1],
            Self::Path => f.gia.contains(&true),
            Self::NavLost => f.position_lost || (lost(0) && lost(1)),
            // A failed upstream GIA alone does not diagnose the radio.
            Self::Com1 => f.com[0] && !f.gia[0],
            Self::Com2 => f.com[1] && !f.gia[1],
            Self::Xpdr => f.xpdr,
        }
    }

    /// Short identifier from the message table, Guide pp. 509-518.
    pub fn title(self) -> &'static str {
        match self {
            Self::Gps1 => "GPS1 SERVICE",
            Self::Gps2 => "GPS2 SERVICE",
            Self::Path => "FAILED PATH",
            Self::NavLost => "GPS NAV LOST",
            Self::Com1 => "COM1 SERVICE",
            Self::Com2 => "COM2 SERVICE",
            Self::Xpdr => "XPDR1 FAIL",
        }
    }

    /// Short descriptions limited to the observable condition.
    pub fn detail(self) -> &'static str {
        match self {
            Self::Gps1 => "GPS 1 receiver fault.",
            Self::Gps2 => "GPS 2 receiver fault.",
            Self::Path => "Avionics data path unavailable.",
            Self::NavLost => "GPS navigation unavailable.",
            Self::Com1 => "COM 1 unavailable.",
            Self::Com2 => "COM 2 unavailable.",
            Self::Xpdr => "Transponder unavailable.",
        }
    }
}

/// A system message in the bottom Alerts list only.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Notice {
    /// The indicated fault.
    pub id: Message,
    /// False if cleared while pending or on display.
    pub active: bool,
    /// Seen on either GDU.
    pub acked: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Item {
    Crew(Id),
    System(Message),
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(super) struct List {
    open: bool,
    selected: Option<Item>,
}

impl Cas {
    pub(super) fn update_messages(&mut self, powered: bool, startup: bool, faults: Faults) {
        if !powered {
            self.messages.clear();
            self.lists = Default::default();
            return;
        }
        for id in Message::ALL {
            let active = id.present(faults);
            if let Some(i) = self.messages.iter().position(|m| m.id == id) {
                if !active || self.messages[i].active {
                    self.messages[i].active = active;
                    continue;
                }
                // A fault that returns while grey is a fresh occurrence.
                self.messages.remove(i);
            }
            if active {
                self.messages.insert(
                    0,
                    Notice {
                        id,
                        active,
                        acked: startup,
                    },
                );
            }
        }
        self.trim_lists();
    }

    fn trim_lists(&mut self) {
        if !self.any_window() {
            self.messages.retain(|m| m.active || !m.acked);
        }
        if !self.has_alerts() {
            self.lists = Default::default();
        }
    }

    /// System messages, newest first, following the CAS entries.
    pub fn messages(&self) -> &[Notice] {
        &self.messages
    }

    /// Active, unacknowledged or just-cleared text is available.
    pub fn has_alerts(&self) -> bool {
        !self.entries.is_empty() || !self.messages.is_empty()
    }

    /// A new system message is waiting for acknowledgement.
    pub fn message_pending(&self) -> bool {
        self.messages.iter().any(|m| !m.acked)
    }

    /// Count of new items across the two classes.
    pub fn pending_count(&self) -> usize {
        self.unacked() + self.messages.iter().filter(|m| !m.acked).count()
    }

    /// The list on this particular display is open.
    pub fn window_on(&self, pilot: bool) -> bool {
        self.lists[usize::from(!pilot)].open
    }

    /// At least one GDU has the Alerts list open.
    pub fn any_window(&self) -> bool {
        self.lists.iter().any(|l| l.open)
    }

    /// CLR, power loss or a native window replaced this list.
    pub fn dismiss(&mut self, pilot: bool) {
        self.lists[usize::from(!pilot)] = List::default();
        self.trim_lists();
    }

    /// The most urgent new CAS level takes precedence over messages.
    /// Once acknowledged, the selection stays with its entry when sorted.
    pub fn press_on(&mut self, pilot: bool) -> Press {
        let unit = usize::from(!pilot);
        if let Some(level) = self.pending_level() {
            if !self.lists[unit].open {
                self.lists[unit].selected = self
                    .entries
                    .iter()
                    .find(|e| !e.acked)
                    .map(|e| Item::Crew(e.id));
            }
            for e in self.entries.iter_mut().filter(|e| e.level == level) {
                e.acked = true;
            }
            self.sort();
            self.lists[unit].open = true;
            Press::Acknowledged(level)
        } else if let Some(first) = self.messages.iter().find(|m| !m.acked) {
            self.lists[unit] = List {
                open: true,
                selected: Some(Item::System(first.id)),
            };
            for m in &mut self.messages {
                m.acked = true;
            }
            Press::Messages
        } else {
            let open = !self.lists[unit].open && self.has_alerts();
            self.lists[unit] = List {
                open,
                selected: None,
            };
            self.trim_lists();
            Press::Window(open)
        }
    }

    /// Pilot ALERTS key.
    pub fn press(&mut self) -> Press {
        self.press_on(true)
    }

    /// Line under the cursor, preserved by identity across a reordering.
    pub fn cursor_on(&self, pilot: bool) -> usize {
        match self.lists[usize::from(!pilot)].selected {
            Some(Item::Crew(id)) => self.entries.iter().position(|e| e.id == id),
            Some(Item::System(id)) => self
                .messages
                .iter()
                .position(|m| m.id == id)
                .map(|i| self.entries.len() + i),
            None => None,
        }
        .unwrap_or(0)
    }

    /// Pilot's cursor, or the sole remaining GDU's cursor.
    pub fn cursor(&self) -> usize {
        self.cursor_on(self.window_on(true) || !self.window_on(false))
    }

    /// Scroll one list without moving the other.
    pub fn scroll_on(&mut self, pilot: bool, step: i32) {
        let last = (self.entries.len() + self.messages.len()).saturating_sub(1);
        let to = self
            .cursor_on(pilot)
            .saturating_add_signed(step as isize)
            .min(last);
        let selection = self.entries.get(to).map(|e| Item::Crew(e.id)).or_else(|| {
            self.messages
                .get(to.saturating_sub(self.entries.len()))
                .map(|m| Item::System(m.id))
        });
        self.lists[usize::from(!pilot)].selected = selection;
    }

    /// Turn the pilot's knob.
    pub fn scroll(&mut self, step: i32) {
        self.scroll_on(true, step);
    }
}
