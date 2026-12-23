# SR20 G6 Field Edition · 1.39 AP handoff

**23 December 2026 · Windows · X-Plane 12.4.5-b1, build 124507**

Resume systems work from **AP**. The next experiment is to measure
oil heating at matched power on the ground and in climb. Leave the
Rhino build frozen until the pilot is ready.

| Purpose | Folder under X-Plane's `Aircraft` | Status |
| --- | --- | --- |
| Systems baseline | `SR20 G6 Field Trials/u139p` | 1.39 AP, separate test aircraft |
| Pilot evaluation | `SR20 G6 Rhino 1.38V` | Search for `RHINO138V`. Physical feedback is pending. |
| Freeze reference | `SR20 G6 Field Trials/r138v` | Original V, retained for comparison |
| Main installation | `SR20 G6 Field Edition` | Still 1.27 |

The folder matters. AP and AO share the same ACF and all 1.39
trials report version 139. Verify the [plugin and manifest hashes](verification-1.39-ap.md#regression-checks-and-build-identity)
before comparing results. The installed AP plugin starts with
`4105ad5ca86f`. The [Rhino profile](rhino-1.38v.md) can match
several Field aircraft by name. Preserve the existing settings.

## What to work on next

1. **Oil heating and cooling.** The three AP circuits reached 100 °F
   in 358–361 seconds. The median was 237 seconds in 45 ground
   recordings with similar power. In the first 145 seconds of
   departure AP gained 87 °F against 49 °F in 14 recordings.
   The plugin reads native X-Plane oil temperature. Start with the
   [temperature traces](thermal-1.39-ap.svg),
   [warm-up reader](../../tools/sr20g6/reference_warmup.py) and
   [climb reader](../../tools/sr20g6/reference_climb.py). Separate
   heat input from airspeed-dependent cooling. Match starting heat,
   RPM, flow, pressure and elapsed time. The two groups represent
   different flights. Changing the oil value also affects pressure,
   starting, governor behavior and wear.
2. **Run-up manifold pressure.** At 2,115 RPM AP read 1.37 inHg
   low against 24 level intervals matched within 15 RPM. Flow was
   0.09 US gal/h high. Repeat the [seven holds](verification-1.39-ap.md#manifold-pressure-remains-low-at-higher-rpm)
   and compare shaft power and propeller load before changing
   [ground induction](../../crates/sr20g6-core/src/power/ground.rs).
   The recordings do not identify magneto position.
3. **Repeat the restart and EGT comparisons.** At 135 seconds
   the standard restart improved from 45.94 to 24.66 °F mean EGT
   error against the same three recordings from one system.
   Preserve the zero time offset, both throttle sequences and the
   original 1,600 RPM comparison pairs. The direct sequence improved
   against eight starts and the standard one slipped slightly. The
   10- and 13-second stops lack sustained matches. Continuous prior
   shutdown history extends only to 274 seconds.

## What should stay working

- [Ground fuel flow](engine-1.39-ap.md) stayed continuous through
  a deposit index of 0.40. Rich operation, clearing, single magnetos, four
  failed-start recoveries and 18 unprimed warm restarts were exercised.
- [Three complete circuits](verification-1.39-ap.md#5-full-circuits-and-saved-condition)
  passed the cold load and full reload checks for hours, service time,
  oil, wear and deposits. Preserve engine state before future flights.
- The [AP verification](verification-1.39-ap.md) covers 100 steps in
  18 hidden sessions. Its five runway checks stayed within the
  **±10% limit per distance**. Keep speed, climb, contact and load
  checks independent. Hot Salt Lake wheel returns and light departures
  remain open in the [larger handling matrix](verification-1.38.md#complete-runway-comparison-on-v).

## Reproduce the offline checks

Use PowerShell 7.4 or later from the repository root with Rust, Python, the
[flight harness dependencies](../../tools/flight-test-harness/README.md)
and the local simulator installation. Set `XPLANE_PATH` to its root
folder and `SR20_LUA51` to a Lua 5.1 executable for the switch tests.
Run these commands in a fresh shell. They use the AP installation
and create scratch output outside the simulator.

~~~powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$xp = $env:XPLANE_PATH
if (!(Test-Path -LiteralPath "$xp/X-Plane.exe")) { throw 'Check XPLANE_PATH' }
if (!(Test-Path -LiteralPath $env:SR20_LUA51)) { throw 'Check SR20_LUA51' }
$env:SR20_STOCK_ACF = "$xp/Aircraft/Laminar Research/Cirrus SR22/Cirrus SR22.acf"
$env:SR20_AIRCRAFT = "$xp/Aircraft/SR20 G6 Field Trials/u139p"
$env:PATH = "$xp/Resources/plugins;$env:PATH"
$run = Join-Path $env:TEMP ("sr20-ap-" + [guid]::NewGuid())
$bin = "$run/bin/win.xpl"

./tools/flight-test-harness/scripts/Test-Harness.ps1 -XPlaneRoot $xp
./tools/sr20g6/build.ps1 -OutDir "$run/bin"
cargo test --locked -p sr20g6-core long_sweep -- --ignored
cargo test --locked -p xplane-g1000 softkey_bar_and_rotated_text_paint -- --ignored
rustc --test --edition 2024 tools/sr20g6/tests/circuit.rs -o "$run/circuit.exe"
& "$run/circuit.exe"
python -B -m unittest discover -s tools/sr20g6/tests
python -B -m unittest discover -s tools/sr20g6/forces
./tools/xphost/build.ps1
python -B tools/sr20g6/tests/contract.py $bin "$xp/Resources/plugins/DataRefs.txt" "$run/contract" --prior-rebound
python -B tools/sr20g6/tests/headless.py $bin --xplane $xp --out "$run/headless"
python -B tools/sr20g6/package.py $xp "$run/aircraft" --plugin $bin
~~~

Two settings matter. `SR20_AIRCRAFT` must point at AP for the cockpit
and seat checks. The contract reader defaults to the experimental
1.38U damper. AP uses V's response, selected by `--prior-rebound`.
The AP checks included 564 Rust tests, the electrical sweep, six
circuit tests, 1,140 Python aircraft tests, 12 force tests, 14
plugin contract scenarios and 311 headless scenarios. For a packaging
check compare the generated `field-build.json` with the installed copy.
The AP manifest records 688 source files and 203 aircraft files.

## Before another simulator run

Use a new trial identifier and a fresh output directory. The
[harness](../../tools/flight-test-harness/README.md#sr20-g6-field-edition)
starts on the main aircraft if `-FieldTrial` is omitted. Pass the
same trial to [session.ps1](../../tools/sr20g6/session.ps1) and the
client's `--acf`, with `--version 139` for this series. Run one hidden
session at a time and retain failures. Check the loaded aircraft,
clean quit, restored preferences and scenery, removed helpers and
protected file hashes. Preserve the original recordings and local
aircraft archives outside Git.

See the [broader handoff](handoff.md) for handling, cockpit and
pilot checks, and the [systems history](systems-1.39.md) for the
Perspective+ trainer comparisons. The model is for simulation only.
