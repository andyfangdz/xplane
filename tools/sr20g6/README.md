# Cirrus SR20 G6 · Field Edition

An independent X-Plane 12 aircraft conversion for Windows x64. It starts from the installed Laminar Research Cirrus SR22 and uses the four-cylinder, normally aspirated, Perspective+ G6 as its reference. It requires no REP, EFM or other SR20 package. This simulation is unsuitable for operating an aircraft or planning a real flight.

For the current state, the open issues and how to continue, see the [handoff](../../docs/sr20g6/handoff.md).

## In the simulator

See the [1.19 systems guide and verification record](study-1.19.md) for tested conditions and remaining limitations. Select **Cirrus SR20 G6 Field Edition** and use **Plugins → SR20 G6** for these simulator tools.

| Menu item | What to try |
| --- | --- |
| Inspect the parked aircraft | Stop the engine and propeller, turn off ignition and leave the sim unpaused. The [exterior controls](geometry.md) and Walkaround tab share the dipstick, five fuel samples and inspection results. |
| Compare loading and POH speeds | Open W&B first. Check the actual occupants by row, baggage, fuel, gross weight and CG against the entries. Amber differences deserve a second look. |
| Engine start and run-up observations | Review priming, cranking, oil pressure and magneto readings. An engine that is short of fuel or flooded [does not catch](condition.md). The intake restriction button blocks the normal air path until ALT AIR is pulled. |
| Electrical panel and simulated failures | Read the three engine-page voltages, both alternators and batteries, and every panel bus from the [electrical system model](electrics.md). Set a practice fault or connect ground power. **Reset breakers and faults** restores the panel. |
| Circuit breaker panel | Pull or reset any of the 47 breakers here or on the [3-D panel](geometry.md) on the left side of the centre console. Right-click shorts a circuit so its breaker trips. A breaker that removes power from a unit fails that unit in X-Plane. |
| Flight guidance history and speed references | Review GPS receivers, CDI scale, flight director, approach and vertical modes. Reference speeds follow the simulator's loaded weight. |
| Systems alerts, standby barometer and cabin air | The same [crew alerts](cas.md) the PFD shows, with acknowledgement and practice faults; step the standby barometer, or disconnect the simulated 36 W accessory. The CO and brake input buttons are for exercises. |
| Landing roll and brake inputs | See distance to rest, mean deceleration from 50 to 10 kt groundspeed, peak pedal input and wheel skid. |

The [cockpit guide](avionics.md) shows the selector release, alternate air and static controls, yoke switches and TO/GA. Use the raised release before selecting either fuel OFF position. The [CAPS controls](caps.md) now include a pin, cover and handle. Use a disposable flight for failure and deployment practice.

The PFD shows the [crew alerting window](cas.md) beside the lower altimeter: warnings red, cautions yellow, advisories white, new messages flashing, with a synthesised double chime, until **ALERTS** (softkey 12, or `sr20g6/field/cas_ack`) acknowledges them. That press also opens the Alerts window, which the FMS knob scrolls; the next press closes it. With no aircraft message listed the key shows the simulator's own messages.

Press **ENGINE** on the MFD to open the [Perspective+ engine page](eis.md). **DCLTR** hides normal temperature data. **ASSIST** highlights the exhaust gas temperature peaks while leaning. Press **ENGINE** again to return to the map. Use **Plugins → SR20 G6 → Toggle four-cylinder MFD engine instruments** to compare the underlying X1000 page. The [airspeed installation model](airspeed.md) covers both static sources.

Open [Weight and balance](weight-balance.md) with **ENGINE → FUEL-W&B → W&B** or assign `sr20g6/field/weight_balance` for direct access. Push the FMS knob, select a field with the outer ring and enter each occupant, baggage or reserve value with the inner ring or FMS keypad. Press **ENT** for each field, then **CONFIRM** for the plan. Verify the inferred seat assignments and the fuel totalizer. The calculator leaves the actual payload and tanks unchanged.

Select **Cirrus SR20 G6 Field Edition**. Start with **Plugins → SR20 G6 → Show or hide engine log and POH references**. The engine log shows four cylinder readings, oil quantity, simulated deposits and wear, engine time and service alerts. Values marked **LAST SAMPLE** describe the last active frame. Close the panel using its title bar or the menu command.

Use one power lever and an independent mixture axis. The governor targets 2,500 rpm through cruise and increases to 2,700 rpm in the last eighth of lever travel. Actual rpm depends on load and blade stops. The linkage uses engine-side throttle and propeller pitch only. Leave other plug-ins that take over either of those two controls disabled for this aircraft. The model does not write your hardware lever positions, stick, rudder, trim, autopilot, attitude or velocity. It adds one force to the flight model, a [propeller installation loss](airframe.md) at takeoff speeds, and schedules the brake coefficient with ground speed.

* The window compares actual readings with [Cirrus P/N 11934-005, Reissue A and TC 21-01](poh/README.md). Cruise speed and fuel references assume 2,600 lb. The full-power climb line uses current weight, flap detent, pressure altitude and outside temperature. Full-power fuel is labeled ISA. Missing or ambiguous cells stay blank. See [interpolation rules](book.md).
* Engine condition persists in `plugins/SR20Field/condition-v1.txt`. Oil use, deposit accumulation, heat stress, wear and the power penalty are estimates. See the [condition model](condition.md). Park with the engine and propeller stopped and unpause for **Top up oil** or **Service engine and reset inspection interval**. A top-up preserves the inspection clock. Full service retains total operating hours.
* The aircraft uses Laminar's native X1000 and FMOD assets. The [avionics notes](avionics.md) describe differences from Perspective+. The [airframe](airframe.md) and [exterior](geometry.md) notes identify measured dimensions, loading and estimated handling. See [simulator results](validation.md) before using this model for practice.

## Controls and hardware

Use the normal X-Plane pitch, roll and yaw axes and electric trim commands. Pitch and roll trim move the spring center. For a VPforce Rhino, the [TelemFFB instructions](forces.md) describe the separate aircraft-specific profile, how to verify or undo its installation, and what still depends on hardware. The aircraft installer alone leaves TelemFFB settings unchanged.

## Build a new local copy

Use PowerShell 7, the repository's Rust toolchain and Cargo with the Visual Studio build tools for linking, Python 3.11+ with Pillow and Windows Arial Bold. The plugin is three workspace crates: the models in [`crates/sr20g6-core`](../../crates/sr20g6-core), the egui window views in [`crates/sr20g6-ui`](../../crates/sr20g6-ui) and the X-Plane plugin in [`plugins/sr20g6-field`](../../plugins/sr20g6-field), which draws the display pages with the shared xplane-g1000 pages and widgets. `build.ps1` builds `sr20g6_field.dll` and copies it to `win.xpl`. The XPLM SDK comes from the workspace's `xplane-sdk-sys`. `-TargetDir` selects the Cargo target folder. The installer validates the known donor revision and stages outside Aircraft. It refuses to replace an existing copy.

~~~powershell
./tools/sr20g6/install.ps1 -XPlaneRoot 'D:\X-Plane 12'
~~~

The only distributed materials here are conversion code, independently authored plugin code, numeric reference data and tests. Preserve the original aircraft credits. Keep the resulting aircraft and derived assets on the licensed installation. The installed `field-build.json` records SHA-256 hashes of donor inputs, source and outputs. To uninstall with X-Plane closed, move the entire **SR20 G6 Field Edition** folder outside Aircraft. The original aircraft requires no restoration.

The initial package uses copies of the donor's two selector images. To refresh them after rebuilding, load the new aircraft and use X-Plane's **(Re)generate the icon for the current aircraft & livery** command. This local installation already has both simulator-rendered images.

## Reproduce the checks

~~~powershell
$xp = 'D:\X-Plane 12'
$env:SR20_STOCK_ACF = "$xp/Aircraft/Laminar Research/Cirrus SR22/Cirrus SR22.acf"
python -m unittest discover -s tools/sr20g6/tests -v
./tools/sr20g6/build.ps1
./tools/xphost/build.ps1
python tools/sr20g6/tests/contract.py build/sr20g6/win.xpl "$xp/Resources/plugins/DataRefs.txt" "tmp/sr20g6-$([guid]::NewGuid())"
python tools/sr20g6/tests/headless.py build/sr20g6/win.xpl --out "tmp/headless-$([guid]::NewGuid())"
~~~

`headless.py` runs the built plugin through scripted scenarios in the same host, without a simulator: the ground checklists from cold and dark to shut down, every crew alerting message at its limit, all 47 breakers, the standby display, the engine failure models, the airframe corrections, and pause, replay, disable and aircraft changes. Name one or more areas (`checklist`, `cas`, `breakers`, ...) to run only those. It proves what the plugin decides and writes. Performance, engine response and appearance need X-Plane.

Set SR20_LUA51 to a Lua 5.1 interpreter to exercise XLua switch logic. `build.ps1` runs the model, window and plugin tests (`cargo test -p sr20g6-core -p sr20g6-ui -p sr20g6-field`) before the release build. The plugin's `preview` feature draws every window and display page to a picture without a simulator, and `preview_png.py` converts the output; `windows_card.py` pictures every plugin window on a paused flight, and `power_card.py` pictures [percent power](eis.md#percent-power) on both displays after a matrix card, once paused and once with the simulator running. The xphost checks exercise a real plugin against synthetic inputs. [Flight cards](trial.md) test the aircraft under actual simulator physics. `checklist_card.py` works through the handbook's ground checklists in X-Plane from cold and dark to shut down and reads the crew alerts at each stage; `--auto-start` records what the simulator's own automatic start does instead. The electrical card checks the bus network against handbook bands with the engine stopped and running. The [validation matrix](matrix.md) flies 31 of them across the handbook's cruise and climb tables. The [control-response check](controls.md) measures deflection and body rates with the autopilot disconnected. Build and test paths refer to the source repository under `tools/sr20g6`.

The native plugin uses `sr20g6/field/`. CAPS uses `sr20g6/caps/`. Bind **monitor**, **toggle_eis**, **top_up** or **service** as desired. Every breaker has a `cb_<name>` command, listed in the [electrical guide](electrics.md). Writing **enabled** to zero releases the engine linkage, mixture correction, airspeed instruments, flap-dependent warning threshold, EIS, crew alerts, propeller installation loss, brake schedule, flap lift and moment schedule and wear penalty. When another plugin writes a value this one corrects, only that correction stands down; `conflict` reports it as a bit and it comes back after two quiet seconds. Practice faults without a button are writable values: `fault/oil_leak_qt_h`, `fault/induction_block`, `fault/magneto` and `fault/plug` (see the [condition model](condition.md)). Read-only diagnostics include version, aircraft_match, active, coupled, governor_rpm, throttle_cmd, blade_deg, bsfc_ratio, ias_active, kias, kcas, warning_alpha_deg, eis_registered, oil_qt, wear, power_loss and state_ok. The selector's ICAO is SR20. Do not rename SR20_G6.acf.
