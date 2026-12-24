# Cirrus SR20 G6 · Field Edition

The [frozen Rhino trial](../../docs/sr20g6/rhino-1.38v.md) uses the
search tag `RHINO138V`. [Systems development](../../docs/sr20g6/systems-1.39.md)
uses a separate aircraft. The [AP engine trials](../../docs/sr20g6/engine-1.39-ap.md)
cover starting, deposits, ground power, temperature indications
and a full flight with a condition check on reload.
For 1.39, try **DISPLAY BACKUP → ENGINE → SYSTEM**
on either screen. **BACK** returns to the normal strip. Key 12 opens the
[alerts list](cas.md#system-messages-in-139) on that screen.
On the PFD, [SENSOR](eis.md#sensor-selection) selects air data and
attitude separately. In the Systems window, **Guidance** lets you
[interrupt either GPS receiver](eis.md#gps-failures) without a GIA
breaker pull. On 1.39X, try [ANN TEST](avionics.md#annunciator-test-in-139x)
on MFD **AUX → System Status**. Press key 9 again to cancel.
On 1.39Y, [COURSE SEL and ELE](avionics.md#elevator-trim-and-course-selection-on-139y)
use the selected course and the pilot autopilot's pitch-trim request.
On 1.39 AH and later, try [NAV with no active GPS
course](avionics.md#hdg-with-no-active-gps-course-in-139-ah).
In HDG with GPS selected, NAV leaves the heading mode active.
Selecting an actual leg changes which modes are available.
For 1.39 AI, see [cruise temperatures and Lean
Assist](eis.md#four-cruise-egt-indications-in-the-139-systems-trial).
Different cylinders can reach their maximum at the same time.
A label cannot predict the order on an individual aircraft.
Use these exercises in a separate simulator flight.
The separate `u139s` trial has a [four-cylinder engine and propeller
sound](sound.md) in place of the donor's.

An independent X-Plane 12 aircraft conversion for Windows x64. It starts from the installed Laminar Research Cirrus SR22 and uses the four-cylinder, normally aspirated, Perspective+ G6 as its reference. It requires no REP, EFM or other SR20 package. This simulation is unsuitable for operating an aircraft or planning a real flight.

Version 1.38 is a separate validation trial. Builds through V keep the 1.37G [landing gear model](airframe.md#compression-damping-in-137). Y and Z test changes to [slow rebound](airframe.md#slow-extension-in-138y). U follows Z with [independent relaxation on each main](airframe.md#recovery-time-on-each-main-in-138u). Eight settings change in the aircraft file shared by 1.38H, J, K, L, R, S, T, V, Y, Z and U, covering [pitch trim motor time](airframe.md#electric-pitch-trim-in-138), [exterior light loads and idle settings](airframe.md#idle-with-electrical-load-in-138) and [native governor demand](trial.md#native-single-lever-checks). See the [two-weight glide checks](trial.md#paired-glide-checks-in-138) for the change to engine drag after cutoff. The trial revises the [yokes, switches and VR seat references](geometry.md), [standby instrument](avionics.md#using-the-standby-instrument-in-138), [electrical reserve](electrics.md#bat-2-calibration-in-138), convenience lighting, [audio panel failure response](electrics.md), cold oil pressure indication, [low-speed fuel consumption](airframe.md#fuel-flow-below-governing-speed-in-138) and startup recovery of the power lever. The main installation remains on 1.27.

**Simulation trial.** The [wheel trace](takeoff.md#departure-trace-in-136) and [braking model](landing.md#brake-load-and-recording-in-135) use measured simulator loads. The [go-around comparison](controls.md#staged-go-around-in-135) changes the scripted test pilot only. The engine comparison uses five recorded circuits and selected stationary observations from a second dataset. Physical control forces and gear loads still need measurements. In the source repository, see `audit-1.38.md`, `validation-1.38.md`, `recorded-1.38.md` and `handoff.md` under `docs/sr20g6`.

[Compare candidate builds](iteration.md) in one hidden session. Accelerated screens are for development only.

## Identifying the two aircraft

* For the later pilot evaluation, keep the dedicated 1.38V Rhino copy
  and its existing force profile. Its version dataref is `138`.
* For the 1.39 systems series, look for the trial path ending in
  `r139<letter>/SR20_G6.acf` for A–Z or
  `u139<letter>/SR20_G6.acf` from AA onward. For example, AH uses
  `u139h`. Check version dataref `139` and the plugin checksum in
  the build manifest. Each letter is a separate experiment.
  The systems series uses the equipped, coupled go-around configuration
  from 1.39N on. See the [test record](../../docs/sr20g6/systems-1.39.md)
  before interpreting a result.

## Identifying the 1.38 trial

Some intermediate trials are archived. The following names refer to
their original validation folders. Local builds can share the same
selector name and icon. Look for
the aircraft path in the simulator's `Log.txt` along with the
message `[SR20 G6] Field Edition 1.38 loaded`.

* `Aircraft/SR20 G6 Field Trials/r138k/SR20_G6.acf` is the broad
  validation build with the [fuel map correction](airframe.md#fuel-map-limit-in-138k).
* `Aircraft/SR20 G6 Field Trials/r138l/SR20_G6.acf` is a separate
  trial of [alternate static airspeed](airspeed.md#primary-static-blockage-with-the-alternate-source-selected).
  It uses K's aircraft, cockpit and engine model.
* `Aircraft/SR20 G6 Field Trials/r138r/SR20_G6.acf` builds on L
  and changes the [manifold pressure indication at rest](eis.md#manifold-pressure-with-the-engine-stopped).
  The earlier correction misses two Salt Lake conditions.
* `Aircraft/SR20 G6 Field Trials/r138s/SR20_G6.acf` adds the
  elevated-field pressure check and a brief wait for propeller
  motion to stop. These trials share the same aircraft file.
  Use `sr20g6/field/eis_map_inhg` for the Field EIS reading and
  `sr20g6/field/map_inhg` for the unchanged engine input.
* `Aircraft/SR20 G6 Field Trials/r138t/SR20_G6.acf` adds the
  [cabin panel](avionics.md#cabin-panel-in-138t). It retains S's aircraft
  file and pressure indications. The new cabin settings do not drive
  X-Plane's static pressure, altimeters or VSI.
* `Aircraft/SR20 G6 Field Trials/r138v/SR20_G6.acf` adds a
  [7° flight director reference](avionics.md#takeoff-and-go-around-in-138v)
  and a [small residual propeller installation loss](airframe.md#climb-installation-loss-in-the-138v-trial).
  It uses T's aircraft file, panel and wheel model. The current V
  plugin checksum begins with `ffd42390a2b9`. Do not identify a
  build by a staging directory alone.
* `Aircraft/SR20 G6 Field Trials/r138y/SR20_G6.acf` retains V’s aircraft
  file and systems. It tests a change in the main gear damper after a
  second contact at Newark on K. The plugin checksum begins with
  `074d00e70f9c`. This was an intermediate bench trial. Two more
  recorded departures reproduced the return with Y’s damper.
* `Aircraft/SR20 G6 Field Trials/r138z/SR20_G6.acf` adds the
  [rate correction](airframe.md#rebound-rate-history-in-138z).
  The plugin checksum begins with `696528167a28`. V and Z share the
  same aircraft file. Keep their runway results separate.

The plugin's `sr20g6/field/version` dataref reads 138. Each folder
has its own engine condition record. Verify the Field plugin checksum
against the appropriate entry in the source validation record before comparing
results. Keep the normal installation
and its service record separate. Builds carrying a timing, runway
or contact observer are for the test harness.

For a first simulator comparison, check these three changes.

* **Trim.** The pitch trim motor now covers the same range in half
  the time it took on 1.37G. The [Rhino profile](forces.md) uses
  the same position curve. No physical grip loads have been measured.
* **Electrical supply.** In the electrical panel compare the source
  feeding each bus with the loads and annunciations. The
  [BAT 2 estimate](electrics.md#bat-2-calibration-in-138) depends on
  charge, temperature and load. The [standby instrument](avionics.md#using-the-standby-instrument-in-138)
  has a separate internal supply. Its display can outlast the main
  screens.
* **Propeller.** Compare indicated RPM with the powered plugin's
  `sr20g6/field/governor_rpm` demand while coupled. The propeller
  can stay below demand at its fine stop. [Flight idle and cutoff](trial.md#paired-glide-checks-in-138)
  use different loss models.

## In the simulator

Select **Cirrus SR20 G6 Field Edition** and use **Plugins → SR20 G6** for these simulator tools. The [1.19 systems guide](study-1.19.md) records earlier tests.

| Menu item | What to try |
| --- | --- |
| Inspect the parked aircraft | Stop the engine and propeller, turn off ignition and leave the sim unpaused. The [exterior controls](geometry.md) and Walkaround tab share the dipstick, five fuel samples and inspection results. |
| Compare loading and POH speeds | Open W&B first. Check the actual occupants by row, baggage, fuel, gross weight and CG against the entries. Amber differences deserve a second look. |
| Engine start and run-up observations | Review priming, cranking, oil pressure and magneto readings. An engine that is short of fuel or flooded [does not catch](condition.md). The intake restriction button blocks the normal air path until ALT AIR is pulled. |
| Electrical panel and simulated failures | Read the three engine-page voltages, both alternators and batteries, and every panel bus from the [electrical system model](electrics.md). Set a practice fault or connect ground power. **Reset breakers and faults** restores the panel. |
| Circuit breaker panel | Pull or reset any of the 47 breakers here or on the [3-D panel](geometry.md) on the left side of the centre console. Right-click shorts a circuit so its breaker trips. A breaker that removes power from a unit fails that unit in X-Plane. |
| Flight guidance history and speed references | Review GPS receivers, CDI scale, flight director, approach and vertical modes. Reference speeds follow the simulator's loaded weight. |
| Systems alerts, standby barometer and cabin air | Acknowledge the PFD [crew alerts](cas.md), practice faults, adjust the standby barometer or disconnect the 36 W accessory. T also shows the [vent valves and recirculation](avionics.md#cabin-panel-in-138t). The CO and brake buttons simulate sensor inputs. |
| Landing roll and brake inputs | See distance to rest, mean deceleration from 50 to 10 kt groundspeed, peak pedal input and wheel skid. |

The [cockpit guide](avionics.md) shows the selector release, alternate air and static controls, yoke switches and TO/GA. Use the raised release before selecting either fuel OFF position. The [CAPS controls](caps.md) now include a pin, cover and handle. Use a disposable flight for failure and deployment practice.

The PFD shows the [crew alerting window](cas.md) beside the lower altimeter: warnings red, cautions yellow, advisories white, new messages flashing, with a synthesised double chime, until **ALERTS** (softkey 12, or `sr20g6/field/cas_ack`) acknowledges them. That press also opens the Alerts window, which the FMS knob scrolls; the next press closes it. With no aircraft message listed the key shows the simulator's own messages.

Press **ENGINE** on the MFD to open the [Perspective+ engine page](eis.md). **DCLTR** hides normal temperature data. **ASSIST** highlights the exhaust gas temperature peaks while leaning. Press **ENGINE** again to return to the map. Use **Plugins → SR20 G6 → Toggle four-cylinder MFD engine instruments** to compare the underlying X1000 page. The [airspeed installation model](airspeed.md) covers both static sources.

Open [Weight and balance](weight-balance.md) with **ENGINE → FUEL-W&B → W&B** or assign `sr20g6/field/weight_balance` for direct access. In 1.39 push the FMS knob and enter taxi fuel, reserves, occupants and baggage in pounds. The inner ring changes a value and the outer ring changes fields. The GCU accepts digits. **ENT** accepts and advances. **CONFIRM** keeps the plan and returns to NAV. A changed initial fuel entry preserves fuel already used. Verify the inferred seat assignments and the fuel totalizer. The calculator leaves the actual payload and tanks unchanged.

Select **Cirrus SR20 G6 Field Edition**. Start with **Plugins → SR20 G6 → Show or hide engine log and POH references**. The engine log shows four cylinder readings, oil quantity, simulated deposits and wear, engine time and service alerts. Values marked **LAST SAMPLE** describe the last active frame. Close the panel using its title bar or the menu command.

Use one power lever and an independent mixture axis. The governor targets 2,500 rpm through cruise and increases to 2,700 rpm in the last eighth of lever travel. Actual rpm depends on load and blade stops. The linkage uses engine-side throttle and propeller pitch only. Leave other plug-ins that take over either of those two controls disabled for this aircraft. The model does not write your hardware lever positions, stick, rudder, trim, autopilot, attitude or velocity. The [airframe model](airframe.md#power-and-trim-in-130) adds an axial propeller installation loss at takeoff speeds and an estimated nose-up moment that depends on net thrust, dynamic pressure, flap position and angle of attack. It also schedules the brake coefficient with ground speed.

* The window compares actual readings with [Cirrus P/N 11934-005, Reissue A and TC 21-01](poh/README.md). Cruise speed and fuel references assume 2,600 lb. The full-power climb line uses current weight, flap detent, pressure altitude and outside temperature. Full-power fuel is labeled ISA. Missing or ambiguous cells stay blank. See [interpolation rules](book.md).
* Engine condition persists in `plugins/SR20Field/condition-v1.txt`. Oil use, deposit accumulation, heat stress, wear and the power penalty are estimates. See the [condition model](condition.md). Park with the engine and propeller stopped and unpause for **Top up oil** or **Service engine and reset inspection interval**. A top-up preserves the inspection clock. Full service retains total operating hours.
* The aircraft uses Laminar's native X1000 and FMOD assets. The [avionics notes](avionics.md) describe differences from Perspective+. The [airframe](airframe.md) and [exterior](geometry.md) notes identify measured dimensions, loading and estimated handling. The [1.13 simulator results](validation.md) are historical. Use the repository’s 1.38 validation record for current checks.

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

The [runway comparison](../../docs/sr20g6/verification-1.38.md#runway-distance-policy) requires **±10% for each distance**. Compare takeoff roll, total to 50 ft, landing roll and total from 50 ft separately. Also check the onboard landing roll and the independent touchdown and liftoff evidence.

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

The native plugin uses `sr20g6/field/`. CAPS uses `sr20g6/caps/`. Bind **monitor**, **toggle_eis**, **top_up** or **service** as desired. Every breaker has a `cb_<name>` command, listed in the [electrical guide](electrics.md). Writing **enabled** to zero releases the engine linkage, mixture correction, airspeed instruments, flap-dependent warning threshold, EIS, crew alerts, propeller installation loss, propeller-wash pitching moment, brake schedule, flap lift and moment schedule and wear penalty. When another plugin writes a value this one corrects, only that correction stands down; `conflict` reports it as a bit and it comes back after two quiet seconds. Practice faults without a button are writable values: `fault/oil_leak_qt_h`, `fault/induction_block`, `fault/magneto` and `fault/plug` (see the [condition model](condition.md)). Read-only diagnostics include version, aircraft_match, active, coupled, governor_rpm, throttle_cmd, blade_deg, wash_nm, bsfc_ratio, ias_active, kias, kcas, warning_alpha_deg, eis_registered, oil_qt, wear, power_loss and state_ok. The selector's ICAO is SR20. Do not rename SR20_G6.acf.
