# X-Plane Native Plugins

[xphost](tools/xphost/README.md) is the Rust headless SDK host for fast plugin
integration testing, with selectable aircraft profiles and script/HTTP checks.
The [test-xplane-plugin skill](skills/test-xplane-plugin/SKILL.md) describes its
use before simulator trials.

The [aircraft overlay tool](tools/aircraft-overlay/README.md) records and reapplies
edits to ACF, OBJ8, airfoil and sound text files against an owner's original aircraft.

This repository contains native Windows x64 plugins for X-Plane 12, written in
Rust and built together in one Cargo workspace:

- **Position Aircraft Native** — a VR-capable replacement for Sandy Barbour's
  [Position Aircraft plugin](https://web.archive.org/web/20130908120408/http://www.xpluginsdk.org/position_aircraft.htm),
  with an [egui](https://github.com/emilk/egui) interface and joystick-bindable
  commands.
- **XGS Rust** — a Rust recreation of hotbso's GPL-2.0-licensed
  [Landing Speed (XGS) 3.46](https://github.com/hotbso/xgs/tree/V3.46), including
  its translucent VR overlay, touchdown scoring, rating files, landing log,
  and selectable automatic hide time.
- **Shuttle HUD** — a native collimated Space Shuttle display, approach/flare
  guidance, staged drag chute, and ball/bar landing lights. See the
  [source and installation instructions](plugins/shuttle-hud/README.md) and
  [illustrated reports and flight evidence](docs/shuttle-hud/README.md).
- **SR20 G6 Field Edition** builds a local aircraft from the installed Laminar SR22.
  Start with the [1.39 AP handoff](docs/sr20g6/handoff-1.39-ap.md) for the active
  systems trial, the frozen pilot build and the verified test commands.
- **Power-off 180** — deterministic TorqueSim SR20 maneuver and attitude guidance and a
  native G1000-style HUD, with a reversible flight-test runner. See the
  [runner and reproduction instructions](tools/flight-test-harness/README.md),
  [control formulas](tools/flight-test-harness/POWER_OFF_180.md) and
  [migration report and evidence](docs/poweroff180/README.md).
- **Aircraft harness and development libraries** — [plugin lifecycle and SDK resource ownership](crates/xplane-plugin/README.md),
  [C182 calibration and standby-battery models](crates/c182-core/README.md),
  [numerical compatibility primitives](crates/xplane-numerics/README.md),
  [DA40 and C182 G1000 engine pages](crates/xplane-g1000/README.md#aircraft-pages),
  [XML gauge definitions](crates/xplane-gauge-xml/README.md),
  [RPN interpreter](crates/xplane-rpn/README.md), [egui utility windows](crates/c182-ui/README.md),
  and [build and packaging tools](tools/c182/README.md). Recovered aircraft source,
  vendor assets and mutable aircraft state live in the private sibling repository
  `xplane-private`; these public packages can be tested without those inputs.

The [SR20 landing repair](docs/poweroff180/timing-fix-20260911/README.md)
documents the 50 ms/75 ms attitude-timing error, continuous control-authority
checks, and the subsequent flare correction. The final build passed 20/20 flown
landings, including two recorded flights with broader plugin isolation; separate
startup failures and narrow landing margins are retained in the report.
The eight failures in the
[initial 12.4.4 beta 1 checks](docs/compatibility/xplane-12.4.4-b1/README.md)
remain preserved as diagnostic evidence.

## Position Aircraft Native

Position Aircraft Native reads and writes the original
`Resources/plugins/PositionAircraft/*.pad` files. Captured PADs also record
propeller RPM, pitch/roll/yaw trim, and vertical speed; older PADs without
these values still load.

Positioning establishes the saved state immediately rather than letting the
simulator catch up, so a reposition straight after landing does not balloon or
lose speed. It snaps the flaps and propeller speed to their saved values
instead of letting them travel, restores trim, and releases the parking brake
(including the TorqueSim SR20's own brake control). The saved indicated
airspeed is flown through the air mass: the plugin converts it to true
airspeed at the local density and adds the wind, so the aircraft starts
without sideslip. A recorded vertical speed sets the flight path, leaving the
saved pitch as angle of attack. PADs without a prop RPM use 90% of the
propeller redline.

Its **Traffic Pattern** tab positions the aircraft at five visual starting
points—on final, intercepting final, base, downwind, or a 45-degree entry—for
any runway in the active X-Plane scenery. Left/right traffic, approach angle,
pattern altitude, downwind offset, base intercept, and final distance are
adjustable. Downwind is placed at the usable-runway midpoint, offset laterally
by the selected distance; downwind and 45-degree entry use the selected pattern
altitude in feet AGL. The collapsible selector lists those points in flight
order beside a tall plan-view
diagram. The selected PAD supplies airspeed, attitude, throttle, flap, gear,
prop RPM, trim, vertical speed, and optional autopilot state; the airport
geometry supplies the generated position, altitude, and magnetic heading. Runway calculations begin at the
usable threshold, including any displacement recorded in `apt.dat`.

The tab remembers its last airport, runway, configuration PAD, location,
direction, and dimensions in `Output/preferences/position-aircraft-rs.prf`.
Generated pattern points can also be saved as ordinary PAD files and reused on
the original tab.

The plugin intentionally uses a modern, decorated XPLM floating window
and leaves unhandled mouse/controller events to X-Plane. This is also a test of
X-Plane 12.4.3's native spatial VR window manipulation, which FlyWithLua's
always-consumed window input can interfere with.

## Screenshots

![Position Aircraft Native main window](docs/screenshots/main-window.png)

![PAD library dropdown and scrollbar](docs/screenshots/pad-dropdown.png)

![Traffic Pattern tab with the starting-point selector expanded](docs/screenshots/traffic-pattern-expanded.png)

![Traffic Pattern tab with the starting-point selector collapsed](docs/screenshots/traffic-pattern-collapsed.png)

## Requirements

- Windows x64 and X-Plane 12
- Rust 1.99.1 with the MSVC target (pinned by `rust-toolchain.toml`)
- Visual Studio C++ Build Tools

## Build and install

The commands below test the workspace and build each Rust plugin. Pass
`-XPlanePath` or set `XPLANE_PATH` so tests can load the simulator's SDK DLLs.

```powershell
.\build.ps1 -Plugin position-aircraft -BuildOnly
.\build.ps1 -Plugin xgs -BuildOnly
.\build.ps1 -Plugin shuttle-hud -BuildOnly
.\build.ps1 -Plugin poweroff180-controller -BuildOnly
.\build.ps1 -Plugin poweroff180-attitude -BuildOnly
.\build.ps1 -Plugin poweroff180-hud -BuildOnly
```

The workspace [SDK crate](crates/xplane-sdk-sys/README.md) includes the Rust
bindings and import libraries for X-Plane Plugin SDK 4.4.0-r2.

The release DLL is written to
`target/release/position_aircraft_native.dll`. To build, test, and install it
in one command:

```powershell
.\build.ps1 -Plugin position-aircraft -XPlanePath "D:\X-Plane 12"
.\build.ps1 -Plugin xgs -XPlanePath "D:\X-Plane 12"
```

The Shuttle artifact is `target/release/shuttle_hud.dll`; its
[aircraft installer](plugins/shuttle-hud/README.md#build-and-install) creates the
native HUD aircraft from a separately installed original. It must stay aircraft-local.

Power-off 180 artifacts are `target/release/poweroff180_controller.dll`,
`poweroff180_attitude.dll`, and `poweroff180_hud.dll`.
The [flight-test runner](tools/flight-test-harness/README.md)
temporarily installs them beside the TorqueSim SR20 and restores the simulator
after each campaign. They are not global plugins.

The installed global plugins are `Resources/plugins/PositionAircraftNative/64/win.xpl`
and `Resources/plugins/XgsRust/64/win.xpl`. Restart X-Plane after replacing a
binary.

## XGS Rust behavior

XGS Rust targets the native XGS 3.46 plugin—not the disabled FlyWithLua script.
It uses X-Plane's translucent XPWidgets window and moves that modern widget to
`xplm_WindowVR` in VR. The overlay appears shortly after touchdown while the
plugin continues sampling vertical speed and peak G for 10 seconds, and it
automatically disappears after the selected display duration. It reports IAS
and pitch interpolated at the 50-foot crossing, plus touchdown pitch and the
signed crab angle between true heading and ground track (positive means the
nose points right of the track). The compact overlay follows the landing in
chronological order: 50-foot snapshot, threshold crossing, then touchdown. The
**Plugins > Landing Speed Rust > Preview Overlay** item allows the visual/timer
behavior to be tested without flying.

### Screenshots

![XGS Rust translucent landing overlay](docs/screenshots/xgs-overlay.png)

![Landing Speed Rust display-duration menu](docs/screenshots/xgs-menu.png)

On first run, `xgs-rs.prf` imports the installed legacy `xgs.prf`, preserving
window position, landing-log/replay choices, and display duration. The verified
installation retained its 10-second setting. Per-aircraft `xgs_rating.cfg`, aircraft type
mapping, displaced thresholds, touchdown distance, threshold crossing height,
centerline deviation, ToLiss lowest selectable speed (VLS) and gear handling,
and replay behavior follow the 3.46 source.

Do not leave the legacy native XGS and XGS Rust enabled together, or both will
report the same touchdown. After comparison, rename or remove the legacy
`Resources/plugins/xgs/64/win.xpl`; this installation retains it reversibly as
`win.xpl.disabled`.

## X-Plane skills

The reusable Codex workflows are maintained in this repository:

- [test-xplane-aircraft](skills/test-xplane-aircraft/SKILL.md): repeatable
  performance tests, clean-profile recovery, and recorded evidence.
- [develop-xplane-aircraft-mod](skills/develop-xplane-aircraft-mod/SKILL.md):
  aircraft-local ACF/plugin development, POH calibration, and avionics integration.

See [skills and local setup](skills/README.md) to link a checkout into Codex.

## Source layout

- The root `Cargo.toml` defines a workspace with native plugins under
  `plugins/` and reusable infrastructure under `crates/`.
- Plugins and shared geometry use [`uom`](https://docs.rs/uom/0.38.0/uom/)
  directly for physical quantities and standard conversions. Construct typed
  quantities at input boundaries and extract explicit units for SDK calls,
  existing controller interfaces, files and displays. Replay tests use physical
  tolerances while checking safety states and event timing exactly.
- `crates/xplane-airports` loads the active `apt.dat` scenery stack and owns
  shared airport, runway, displaced-threshold, geodesy, and touchdown helpers,
  plus explicit local projections and runway axes used by the Shuttle and
  power-off 180 plugins.
- `crates/xplane-plugin` owns shared dataref, command, flight-loop, window,
  widget, Plugins-menu, metadata, logging, path, draw-callback, exported-dataref,
  terrain-probe and thread-local state
  utilities, plus the five-entry-point ABI adapter.
- [`crates/xplane-g1000`](crates/xplane-g1000/README.md) draws cached pages and overlays on the built-in PFDs and MFD, with bitmap text, antialiased instruments and native-resolution cropping.
- `crates/xplane-hud` shares pure points, rotation, camera projection, line
  clipping, and stroke quads between the SR20 and Shuttle displays. The HUDs
  use a borrowed OpenGL drawing context from `xplane-plugin`; fonts, layouts, and
  screen/panel transforms remain in their plugins.
- Each plugin's `src/lib.rs` declares metadata and lifecycle hooks through that
  shared entry-point adapter.
- `plugins/position-aircraft/src/runtime/` owns datarefs, simulator state,
  commands/menus, lifecycle/window setup, pattern placement, and the egui
  adapter.
- `plugins/position-aircraft/src/pad.rs` owns the original PAD format,
  validation, and form conversion.
- `plugins/xgs/src/runtime/` contains the XGS detector, rating/settings loader,
  translucent widget, menu, and lifecycle code.
- `xplane-sdk-sys` supplies generated XPLM declarations; `windows-sys`
  supplies the WGL and Windows loader declarations.

To add another plugin, create a Cargo package under `plugins/`, depend on the
workspace's `xplane-plugin` crate for the shared SDK boundaries, and add its
artifact/install mapping to `build.ps1`. Cargo discovers plugin and utility
members through the root workspace patterns.

## Safety boundaries

- Plugin state is thread-local, matching XPLM's plugin-thread callback model;
  XPLM and OpenGL handles are never declared `Send`.
- Datarefs, commands, flight loops, windows, widgets, Plugins menus, metadata
  buffers, drawing operations, geometry conversion, and SDK paths are exposed
  through shared safe wrappers. Their raw calls, opaque handles, ownership,
  callback registration, and buffer pointers stay at the common FFI boundary.
- Plugin control logic uses safe Rust. The shared SDK crate and native graphics
  renderers document their unavoidable XPLM, OpenGL/WGL and GDI calls.
- The crate denies unsafe operations inside unsafe functions unless they are
  placed in an explicit, documented `unsafe` block.

## Commands

All commands are assignable in X-Plane's keyboard/joystick settings under
`PositionAircraftNative/`:

- `toggle_window`
- `capture_current`
- `position_loaded`
- `quick_save`
- `quick_load`
- `quick_load_and_position`
- `previous_pad`
- `next_pad`
- `previous_pad_and_position`
- `next_pad_and_position`
- `position_pattern`
- `previous_pattern_location`
- `next_pattern_location`

The FlyWithLua implementation is not removed or disabled by installation.

## Window controls

- Blue and amber controls are actions; amber marks actions that immediately
  move the aircraft. Dark outlined controls are editable fields.
- Click the current PAD filename to open egui's bounded-height library
  dropdown. It supports wheel scrolling and a standard scrollbar; Load and
  Load + position remain separate deliberate actions.
- Hover, focus, text selection, keyboard navigation, clipping, and control
  styling are provided by egui rather than a custom widget implementation.
- The status indicator at the bottom is green for normal results and red for
  errors.

## Licenses

`plugins/position-aircraft` is MIT. `plugins/xgs` is GPL-2.0-only because it is
a reimplementation of the GPL-2.0 XGS source. See each package for details.

The power-off 180 guidance and HUD are MIT. Its separate
`crates/xplane-attitude` and `plugins/poweroff180-attitude` are GPL-3.0-or-later,
preserving the [ArduPilot-derived adapter's provenance](crates/xplane-attitude/NOTICE.md).
