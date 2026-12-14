# SR20 G6 egui windows

Egui views of the Cirrus SR20 G6 Field Edition utility windows: the engine
log, the six-tab systems window and the circuit breaker panel. The crate owns
layout, styling, scrolling and pointer handling. It knows nothing of the
aircraft model or the simulator and is `#![forbid(unsafe_code)]`.

The [`sr20g6-field`](../../plugins/sr20g6-field) plugin describes what a
window shows as a `page::Page` every frame and gets back the `view::Action`s
the pilot made:

- `page.rs`: a page is optional tabs, a scrolling body and a footer that stays
  in view. Both are lists of blocks: headings, lines of text runs, aligned
  tables, grids of controls, notes and gaps. A control has an id, its name, an
  optional right-aligned state, and whether it is enabled, selected or takes a
  right click. Text, states and tones all arrive as data.
- `theme.rs`: the six tones (white, cyan, grey, amber, green, red), the
  window colours and the egui style.
- `view.rs`: `ViewState::show` draws a page and reports `Tab`, `Press` or
  `Secondary`. A control acts when the button is released over it. A disabled
  control is dimmed and reports nothing. The wheel only scrolls: it never
  changes the control under the pointer.
- `surface.rs` (feature `xplane`, Windows): `WindowSurface` puts a page into an
  X-Plane window through the shared `xplane-egui` renderer and feeds it the
  window's mouse, wheel and key events.

The view changes nothing itself. The plugin applies each action and checks
its own guards again there, so a control that became unavailable between the
frame and the click does nothing.

```powershell
cargo test -p sr20g6-ui
cargo check -p sr20g6-ui --features xplane
```

The view tests lay pages out without a simulator and check tabs, presses,
right clicks, disabled controls and that the wheel leaves controls alone. The
plugin's `preview` feature draws every window to a picture; see the
[plugin README](../../plugins/sr20g6-field/README.md).
