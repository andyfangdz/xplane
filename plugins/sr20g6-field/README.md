# SR20 G6 Field Edition plugin

The aircraft plugin of the Cirrus SR20 G6 Field Edition for X-Plane 12. It
fits the stock engine to the handbook deck, runs the 28 V electrical network,
calibrates the airspeed instruments, draws the Perspective+ engine, fuel and
weight-and-balance pages on the G1000 displays, and adds the systems, engine-log
and breaker-panel windows. The models it steps live in
[`sr20g6-core`](../../crates/sr20g6-core). The display pages are drawn with the
shared [`xplane-g1000`](../../crates/xplane-g1000) pages and widgets, and the
windows are egui views from [`sr20g6-ui`](../../crates/sr20g6-ui).

The plugin is aircraft-local, so the root `build.ps1` only builds it
(`-Plugin sr20g6-field -BuildOnly`) and never installs it.
`tools/sr20g6/build.ps1` builds `sr20g6_field.dll` and copies it to `win.xpl`,
and `tools/sr20g6/install.ps1` hands it to `tools/sr20g6/package.py`, which
places it in the aircraft's `plugins/SR20Field/64` folder.

- `plugin.rs`: X-Plane entry points, windows, menu, commands, published
  datarefs, frame loops and display overlays.
- `flight.rs`: the shared flight sample, the required datarefs and `VERSION`.
- `engine`: sampling, the frame loop and lifecycle; `adjust.rs` holds the
  power limit, fuel map, windmilling, wing efficiency and intake air.
- `instruments`, `electrics`: airspeed calibration and stall warning; the
  electrical network in the simulator.
- `eis`: page state, `logic` for page tracking and keys, `pages` for drawing.
  A page is composed into a `scene` of shapes, text and softkeys, split into
  a cached background and live indications, and `graphics` paints it into
  one shared `Page` per display.
- `study`, `panel`, `breaker_panel`: the systems, engine-log and breaker
  windows. Each builds an `sr20g6-ui` page from the aircraft's state and
  applies the actions that come back.
- `sound`: the engine and propeller sound. `mod.rs` reads the engine and
  camera, `speaker.rs` owns the two audio streams. The synthesis is
  `sr20g6_core::sound`.
- `runtime`, `board`, `commands`: shared state, published values and commands.

All simulator access goes through the `Sim` trait in `sim.rs`. The plugin
passes the real simulator; tests pass `sim::fake::FakeSim`, a table of values
held in memory, so the aircraft logic runs without X-Plane.

~~~powershell
cargo test -p sr20g6-field
./tools/sr20g6/build.ps1 [-OutDir <dir>] [-TargetDir <cargo target dir>]
~~~

The `preview` feature adds ignored tests that draw every window and display
page to a picture and check a few texels of the pages. They link the
simulator's SDK through the shared rasteriser, so they need an `XPLM_64.dll`
on `PATH` (X-Plane's `Resources/plugins` folder, or the headless host's), and
the pages read the simulator's font from the folder in `XPLANE_PATH`.

~~~powershell
$env:XPLANE_PATH = 'D:\X-Plane 12'
$env:PATH = "$env:XPLANE_PATH\Resources\plugins;$env:PATH"
$env:SR20G6_PREVIEW_DIR = '<folder>'
cargo test -p sr20g6-field --features preview -- --ignored
python tools/sr20g6/preview_png.py $env:SR20G6_PREVIEW_DIR 161d24
~~~

`tools/sr20g6/tests/contract.py` checks the built `win.xpl` in the headless
`tools/xphost` host. See [`tools/sr20g6`](../../tools/sr20g6/README.md) for the
aircraft, installation and flight cards.
