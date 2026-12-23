# Simulator control response

Use this optional diagnostic last in a [dedicated Field test session](../flight-test-harness/README.md#sr20-g6-field-edition), after the performance and pause checks. It loads a new flight, so it replaces the prior flight in that session.

```powershell
python tools/sr20g6/controls.py --port 8097 --out tmp/sr20g6/controls1
```

For a trial, include the simulator-relative path and its version, for example `--acf "Aircraft/SR20 G6 Field Trials/r133a/SR20_G6.acf" --version 133`. Use the same trial folder with the [offline response auditor](forces.md#replay-pilot-response-offline).

The driver uses the same [air-start request](trial.md) as the 6,000 ft cruise card. The setup aims for 2,600 lb, 200 lb in front and 108 lb of fuel per tank. The trim and power settings are estimates for the start. This is a short manual-flight maneuver with no cruise stabilization or performance score.

After confirming a Field Edition load and free control overrides, the script disconnects servos and the yaw damper. It acquires joystick input, centers the three simulator pilot axes and checks that the engine is running, the aircraft is clean, the plugin is active and airspeed has settled into the test envelope. Each axis receives +10% and −10% commands for at least 0.24 seconds of simulator time each. The driver then centers it before moving to the next axis. It checks pilot readback, retains all measurements in `controls.json`, pauses, restores staged pilot inputs and releases joystick ownership. It never writes body rates, attitude or individual surfaces.

| Positive input | Readback from sim/flightmodel2/wing | Body rate |
| --- | --- | --- |
| Pitch up | elevator1_deg[8] and [9] | Q |
| Roll right | aileron1_deg[4] left, [5] right | P |
| Yaw right | rudder1_deg[10] | R |

Positive surface angles are trailing-edge down for the elevator and ailerons and trailing-edge right for the rudder. Each observation reports the surface change from the preceding neutral baseline and the body rate at the start and end of that pulse in degrees per second. The second pulse follows the first immediately, so its initial rate includes the first pulse's response. Web API batches span multiple frames. Check actual time intervals, inputs and rates in the trace. These measurements describe simulator response only. They do not establish physical stick force, hardware centering or agreement with flight-test data.
## Pitch trim with a centered stick

Run `python tools/sr20g6/trim_card.py --port 8097 --out NEW_DIRECTORY` in the disposable harness. The two independent starts use 6,000 ft, nominal 2,600 lb and pitch trim −0.017. Each holds the pilot axes at zero and changes trim briefly by 0.10 in one direction. Look at the actual elevator angles, pitch rates and airspeed drift before, during and after each step. The results show how the simulator maps reversible trim with fixed input. Use the [force measurement procedure](forces.md) to compare independently measured grip-force data.

## Measuring steady pitch trim

In the Field harness, use the trial path explicitly. Each output directory must be new. Keep the pilot trim, actual elevator deflection and applied pitch input separate. The [G6 POH, section 7, page 7-6](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf) describes a motor repositioning a spring in the elevator linkage. A centered X-Plane input does not measure the real neutral position or spring force.

```powershell
$acf = 'Aircraft/SR20 G6 Field Trials/t130c/SR20_G6.acf'
python tools/sr20g6/maneuvers.py balance --acf $acf --cg mid --flaps 50 --kias 95 --port 8097 --out NEW_DIR
```

`balance` begins level at the selected detent. The script measures the steady input at the requested trim (default +0.16), then adjusts the **test pilot's** trim at up to 0.07 units per simulated second until the pitch input centers. The plugin never sets pitch trim. Both phases use the same level and speed feedback. The card pauses, restores the original inputs, including trim, and releases the test controls.

Each measurement requires five continuous seconds at constant trim, at least 25 samples, no time step over 0.25 s, speed within 0.5 kt, vertical speed within 50 fpm, pitch rate under 0.3°/s and bank under 1°. Airspeed span is limited to 0.35 kt, lever span to 0.015 and RPM span to 20. The centered window must stay within 0.012 of zero pitch input. The means of the two speed windows must agree within 0.4 kt. The summary stores extrema and means alongside the original trace. These are simulator measurement tolerances.

For a complete series, pass the nine `balance` recordings to
[`trim_review.py`](trim_review.py). Use a single build and test pilot,
3,150 lb at mid loading, +0.16 initial pitch trim and three speeds
(85, 90, 95 KIAS) at each flap detent. Each file is a `maneuver.json`.
The review rebuilds the steady windows from the samples, checks
overrides and control restoration, and compares the measured elevator
to [static rigging](forces.md). The predicted grip position uses
linear interpolation between the profile's points. A second calculation
holds the first predicted grip position while moving trim to the final
setting. The difference in elevator angle isolates the nonlinear trim
mixing at that position. It does not predict a force in newtons.

For the separate sensitivity test run a fresh balance card with
`--set sr20g6/field/tune/wash_arm_m=0`. Use `trim_review.py --compare-arm`
with the normal file first and the temporary one second. The reader
requires the same mass, loading, detent, target and pilot, plus the
original 1.10 m value, the zero setting, inactive residual moment
and clean restoration. Only the extra pitching moment is removed.
X-Plane still models the propeller and airframe.

For a longer response test, fly `maneuvers.py stability` with
`--release-seconds 90 --pulse -.04` and then repeat with
`--pulse .04`. Pass both files to [`pitch_decay.py`](pitch_decay.py).
The 1.5-second inputs start in a full-power climb at 100 KIAS.
The pilot returns the pitch input to its original mean and keeps
the lateral controls active. The reader samples the two responses
on a common quarter-second grid. Half their difference reduces
the effect of climbing through changing air density. It reports
speed spans in successive 30-second windows and periods between
turning points of the same sign. Individual histories remain
important because the method can cancel a disturbance common to
both flights.

## Handling cards (1.24)

`maneuvers.py` flies scripted manoeuvres on the yoke, pedals, throttle and flap handle. The `balance` mode above also moves pitch trim. Stalls are described in [stalls](stalls.md). The other modes:

```powershell
python tools/sr20g6/maneuvers.py roll --config cruise|takeoff|approach --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py roll --config takeoff --roll-lever 1 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py roll --config approach --center-entry --coordinate --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py slip --flaps 0|100 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py trim --trim 0.05 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py free --start-flaps 0|50 --flaps 50|100 --kias 100 --seconds 8 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py go --flaps 0|50|100 [--hold-power] --cg mid --seconds 12 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py go --path-deg 3 --cg mid --seconds 12 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py go --start-flaps 50 --kias 85 --cg mid --seconds 10 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py go --path-deg 3 --ramp 3 --staged --cg mid --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py go --path-deg 3 --ramp 3 --staged --cg mid --accel .5 --seconds 55 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py stability --cg mid --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py stability --cg mid --descending --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py stability --cg mid --pulse -.04 --port 8097 --out NEW_DIR
```

* **roll** starts in a steady 30° bank. The pilot reverses with full aileron and neutral pedals or uses `--coordinate` for rudder feedback. Measure time to the opposite 30° in both directions. The presets select clean at 120 KIAS, half flaps at 81 KIAS and full flaps at 78 KIAS. The default pilot varies power to hold speed in a nearly level turn and then holds that lever setting through the reversal. For example the 1.31 takeoff preset entered at lever fractions 0.589 and 0.603. Adverse yaw is the largest sideslip toward the rising wing.
* **slip**: stabilise at the flap setting's approach speed, then hold heading with bank against rudder steps of 0, ¼, ½, ¾ and full, elevator holding speed and power fixed. Each step averages the last 5 s of 9. The original pilot can settle at an offset from the entry heading. Report that offset and the variation within the measuring window separately.

  The [slip replay](lateral_review.py) retains the mean aileron margin and also reports the smallest sampled margin in the measuring windows. Count samples with at least 99.9% roll command during the full step and within the window separately. The duration is the time from the first through last sample of the longest continuous run at the stop. One sample alone spans zero seconds.

  Report both the change in indicated climb rate and the change in energy rate. For each window divide the change in geometric height plus the change in `TAS² / (2 × 9.80665)` by elapsed simulator time, using meters and seconds. Divide by 0.00508 for ft/min. Subtract the full-rudder rate from the initial rate. A positive value means less available climb or a greater rate of descent. This accounts for airspeed changes during a step. It cannot isolate drag from changes in thrust or power.
* **trim**: stick-fixed response to flaps 0→50% at 95 KIAS and 50→100% at 90 KIAS (2 s fixed, then held level), then an idle full-flap descent at 78 KIAS followed by a 3 s power advance, with the stick fixed for the first 2 s. This last part leaves the flaps down and measures the stick needed to hold 81 KIAS.
* **free**: the flap test of a published flight-test study. Level at the starting flaps, then the flap handle moves once and the stick and power stay where they were; only small roll and rudder inputs keep the wings level. It reports pitch, speed ratio and height for each second and stops early at a stall, 40° of pitch change or the envelope guard. [Airframe](airframe.md#pitch-change-with-flaps) compares it with the real aircraft.
* **go** starts at 80 KIAS with full flaps and 33% power by default. For the FAA comparison use `--path-deg 3`. The pilot adjusts power for vertical speed at the measured true airspeed. After settling, pitch input and trim stay fixed while the lever goes forward and the flap handle moves directly to `--flaps` (default clean). Use `--flaps 100` for power alone, `--hold-power` for flaps alone, or `--ramp 3` for a three-second lever advance. With `--start-flaps 50`, the entry is a full-power climb at the requested speed and only the last notch retracts.
* **go --staged** flies the sequence in [POH 4-22](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=140) using the scripted pilot. Full power must register before the half-flap command. The test obstacle is 50 ft above entry altitude. The pilot commands clean only once above it, climbing at 81 KIAS or more with actual flaps at half, then gradually accelerates toward 96 KIAS. The clean speed target rises at 0.8 kt/s by default. Use `--accel` for a different rate. The field `clean_dip_ft` measures the largest drop from a preceding high point after the clean command. The height, acceleration schedule, response gains and default 40 s duration are simulator test choices. This card measures the pitch input needed to fly the sequence. It cannot measure stick force.

On staged cards `--damping` sets the scripted pilot's feedback on measured airspeed rate **after** the clean command. The default 0.04 retains the earlier pilot. The speed target still rises by `--accel` knots per second. More feedback counters rapid acceleration by increasing the pilot's normal-load demand. The controller has no vertical-speed target during cleanup. The `cleanup` summary separates the largest drop during flap travel from the drop after measured travel ends at 0.5% or less. It records the onset of descent relative to that event and the fastest airspeed increase over intervals of about two seconds.

The go-around trace includes measured RPM, governor demand, actual and commanded blade angle, thrust, propeller and aerodynamic moments, pilot inputs and actual flap position. Each of the two [POH 2-9](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=33) RPM bands (2,710 through 2,730 and above 2,730) is timed from first sample inside to first sample outside, with flags for unfinished intervals. Settling means the samples stay within 10 RPM of 2,700 through the end of the run for at least a second. That band is a diagnostic choice. The card rejects a change of pitch input during a fixed-stick run, a trim change, or loss of the engine linkage. A stall ends sampling early. Check the duration before quoting an endpoint.

Temporary `--set sr20g6/field/tune/NAME=VALUE` overrides are read back and restored. These runs are diagnostics only. Compare the installed coefficients and use fresh output directories for acceptance runs.

The [1.28 comparison](airframe.md#power-and-flap-retraction-in-128) includes both fixed-stick tests and the scripted pilot. The Field harness initially loads the main installation even when a card specifies a trial copy. Preserve the main aircraft's engine condition file before starting a session and check it after exit.

### Matched sideslips

[slip_pair.py](slip_pair.py) supplements the five steps with a neutral
hold on either side of one full pedal input. Fly each side separately
with `--side -1` and `--side 1` in the same disposable simulator setup
as the handling cards. Supply `--acf`, `--port`, `--version` and a fresh
`--out` directory for each. Use the 3,150 lb aft preset and +0.16 trim.

| `--flaps` | KIAS | Lever after entry |
| ---: | ---: | ---: |
| 0 | 90 | 66% |
| 50 | 84 | 69% |
| 100 | 78 | 78% |

The pilot holds a fixed lever, ramps the pedal over seven seconds in
each direction and uses roll to maintain heading. Pitch follows speed.
Every phase needs eight continuous seconds within 0.4 KIAS of target
and 0.75° of the original heading. Within each window the spans of
heading, sideslip and vertical speed may reach 0.60°, 0.50° and
55 ft/min respectively. True airspeed change may contribute up to
20 ft/min to the energy balance.

Interpolate the two neutral results to the midpoint in time of the
crossed-control window. Record indicated climb, geometric climb and
the rate of change of total energy per unit weight. Retain misses for
a neutral energy-rate difference above 50 ft/min, a speed discrepancy
over 0.4 KCAS or a shaft-power discrepancy over 2 hp. Report any roll
stop even during the ramp. Changes in bank, lateral input and
sideslip must have the expected signs. These internal screens help
isolate how much climb the maneuver costs in the simulation. A fixed
lever still allows power and propeller efficiency to vary.

### Interpreting the handling checks

Use the table as a simulator regression screen. The timing references come from [historical 14 CFR 23.157](https://www.govinfo.gov/content/pkg/CFR-2016-title14-vol1/pdf/CFR-2016-title14-vol1-sec23-157.pdf). The scripted pilot uses POH operating speeds and simulated trim. These runs cannot demonstrate certification or real pilot force limits.

On a 1.37 or later trial, `--roll-lever` holds the selected lever position during entry and reversal. Pitch holds speed. This lets the aircraft climb or descend. The separate `--center-entry` runs first settle in straight flight. For the takeoff preset this means full lever at 81 KIAS. For approach it means a 3° descent at 78 KIAS. The pilot trims out the pitch input and keeps the measured trim and lever setting through both reversals. Each reversal begins after at least 3 seconds within the bank, coordination and speed tolerances. `lateral_review.py` reports the last sample before 30° and the first at or beyond it. The upper sample remains the measured time. Use `--fixed` or `--centered` for those separate series and keep every repeat.

The staged 3° go-around also accepts `--center-entry`. This makes a separate comparison with the historical fixed trim of +0.16. Check each group with `go_gate.py`. The reader verifies the last six seconds of trim, path, pilot input and speed. It rejects repeated traces, mixing the two entry techniques and trim movement after the power change. A centered simulator input says nothing about measured grip force.

| Item | Rule | Limit |
| --- | --- | --- |
| Roll 30° to 30°, take-off configuration | 2016 §23.157(a)(1), conditions in (b), W ≤ 6,000 lb | ≤ 5 s |
| Roll 30° to 30°, approach configuration | 2016 §23.157(c)(1), conditions in (d) | ≤ 4 s |
| Steady-heading sideslip to full rudder | 23.177 | bank, sideslip and aileron grow with rudder (no reversal); aileron not at its stop |
| Flap extension and go-around | 23.145, 23.161 | recorded as characterisation: pitch and speed change stick fixed, stick change to hold speed |

Cruise roll rate, adverse yaw, rudder power and sink in the slip are characterisation; the documents give no figures.

### Clean power and speed stability

Start clean, nominally 6,000 ft and 95 KIAS. After five seconds of settled level flight, advance to full throttle for four seconds with the pitch axis fixed. Keep lateral control and fixed pitch trim throughout. Use the recorded pilot pitch input, where positive means aft and 1.0 is full aft from center. Elevator angle has the opposite sign. The pilot uses speed feedback only between the fixed-input phases.

* A sweep holds 85, 95, 105 and 115 KIAS in order. `--descending` reverses the speed order. A separate `--interleave` sweep measures 90, 100 and 110 KIAS. For three continuous seconds the aircraft must stay within 0.8 kt of target, with filtered speed change below 0.16 kt/s, pitch rate below 0.4°/s, bank below 2°, normal load within 0.04 g of 1 and RPM within 20 of 2,700. The lever stays at full. At each point `points` records means and ranges. In increasing airspeed order, `stick_trend` flags a mean change greater than 0.01 aft when the measured input ranges are disjoint. This threshold is a screening choice. The aircraft climbs between measurements, so altitude, engine output and air density vary.
* A pulse replaces the sweep with a single 100 KIAS point. Apply the requested fraction of pitch input relative to the three-second mean for 1.5 s, then hold that mean for 18 s without pitch or speed feedback. The pilot still holds the wings level and corrects sideslip. Use `--pulse 0` to observe the effect of simply holding the mean. Check the actual input, airspeed and pitch rate at release. Small residual trends at the end of the settling window can matter.

The card rejects changes in control ownership, trim, loading, flap position, power linkage or calm conditions. It also stops at a stall warning, significant wing separation or excessive bank. The results describe the simulated pilot axis at fixed trim. Stick-free behavior, grip force and agreement with an aircraft require independent measurements.

### Before tuning the go-around

Run these checks on the exact trial binary before judging flap calibration. In a dedicated hidden Field session, use a fresh output root. Set `$acf` to the simulator-relative path of the trial and `$out` to the new directory. For an older build add the corresponding `--version` to each flight command.

```powershell
$common = @('stability','--cg','mid','--port','8097','--acf',$acf)
python tools/sr20g6/maneuvers.py @common --out "$out/sweep"
python tools/sr20g6/maneuvers.py @common --pulse -.04 --out "$out/push"
python tools/sr20g6/maneuvers.py @common --pulse .04 --out "$out/pull"
python tools/sr20g6/maneuvers.py @common --interleave --out "$out/between"
python tools/sr20g6/pitch_gate.py "$out/sweep" "$out/push" "$out/pull" "$out/between"
if ($LASTEXITCODE) { throw "Review clean handling before judging flap calibration" }
```

`pitch_gate.py` reads the recorded results without contacting the simulator. It requires the standard sweep and both pulse directions at the nominal mid load, rejects mixed aircraft paths or versions, incomplete runs and temporary tuning, and also checks any extra sweeps supplied. Keep each build in a distinct directory and verify the binary hash against the manifest. Review the raw traces and simulator log separately.

For a separate light-load set, replace `--cg mid` with `--weight 2600 --cg aft` on the sweep and both pulse commands. Pass `--light` to the checker with just these new directories. The same thresholds apply. Use `stability --ramp 3` to measure a gradual lever advance from the same entry through four seconds. That diagnostic ends before the sweep and is excluded from the automated check.

The screening limits are engineering choices for regression testing. The four-second step must stay within 8° of the initial pitch at the endpoint, with peak load factor at most 1.20 g. Each ten-knot target increase must require at least 0.01 less aft axis. Both releases must stay within 5 kt of 100 KIAS throughout the 18 s observation. The step limits screen out the 1.28 surge. The slope criterion also rejects the near-flat half-strength trial, and the pulse band allows the smaller excursions seen with the previous native pitch response. No G6-specific stick-force or damping limit is implied.

### Separating the pulse from drift in a climb

Use the same stability setup for three flights. Add `--release-seconds 90`
to each. Set `--pulse -.04`, `--pulse .04` and `--pulse 0` in turn.
With zero pulse the pilot keeps the entry mean pitch input during
the 1.5 s interval as well as the 90 s observation. Bank and yaw
control continue in all three. Use separate output directories.

```powershell
python tools/sr20g6/pitch_decay.py "$push/maneuver.json" "$pull/maneuver.json" --reference "$plain/maneuver.json"
```

[The reader](pitch_decay.py) preserves the two-pulse comparison.
It also compares their pointwise mean speed against the third
climb at quarter-second intervals, including both endpoints. Require
the three entry heights to span at most 30 ft, entry speeds at
most 0.8 KIAS and the three held inputs at most 0.01 of one side
of travel. These are comparison tolerances for this pilot. No
altitude correction or time shift is applied. Retain the timing
of excursions on the original samples even when comparing speeds
on the regular grid.

A changing speed with zero pulse measures the drift of a climb at
fixed pilot input. Differences between this reference and the
two-pulse mean can include entry variations, control asymmetry and
nonlinear response. The 18 s screen remains separate.

### Longitudinal audit of 1.28

Session `SR20FE_L128a` used disposable copies of the 1.27 installation and the 1.28 trial `r128f`. The diagnostic labeled “wash off” is the same 1.28 build with `--set sr20g6/field/tune/wash_arm_m=0`. The governor remains active. No tuning is saved. The nominal 3,150 lb mid load uses 335 lb front, 295 lb rear and 168 lb of fuel per side. Pitch trim is +0.16 throughout.

**Clean power step.** The three pulse runs started at 94.77–94.79 KIAS, 5.14–5.20° nose up, 62.6–62.8% lever and +0.052 to +0.054 pitch input. The power step lasted 4.01–4.06 s. These are abrupt throttle changes with pitch input fixed. The staged approach below uses a three-second ramp and continuous pilot corrections.

| Card | Pitch change | Peak pitch rate | Peak g | Peak RPM | End KIAS | End fpm |
|---|---:|---:|---:|---:|---:|---:|
| 07, 1.27 | +1.18° | 0.63°/s | 1.05 | 2,747 | 97.07 | +143 |
| 06, wash off | +1.22° | 0.63°/s | 1.05 | 2,707 | 97.03 | +149 |
| 05, 1.28 | +16.04° | 6.24°/s | 1.39 | 2,704 | 90.03 | +1,591 |

The added nose-up moment peaked at 2,075 N·m on 05. Removing it recovered nearly the 1.27 pitch response while retaining the smaller RPM peak. This separates the two effects within the simulator. It gives no real G6 target for either one.

**Clean sweeps.** Each speed column reports the mean pilot pitch input during the qualifying window, by target KIAS. Both differences subtract the 95 point from the 105 point, irrespective of flight order, before rounding. A positive change means the aircraft needed **more aft stick at the higher speed**. The altitude column uses pressure altitude. The CG column is X-Plane's measured offset at entry, in meters.

| Card and load | CG | 85 | 95 | 105 | 115 | Δ input | Δ ft |
|---|---:|---:|---:|---:|---:|---:|---:|
| 04, 1.27, mid | +0.132 | +0.1353 | +0.0367 | −0.0320 | −0.0740 | −0.0687 | +107 |
| 09, Wash off, mid | +0.132 | +0.1353 | +0.0366 | −0.0321 | −0.0739 | −0.0687 | +106 |
| 15, Half wash, mid | +0.132 | +0.0272 | −0.0292 | −0.0361 | −0.0739 | −0.0068 | +108 |
| 08, 1.28, mid | +0.132 | −0.0663 | −0.0882 | −0.0381 | −0.0740 | +0.0501 | +130 |
| 17b, 1.28, mid, fast first | +0.132 | −0.0604 | −0.0604 | −0.0326 | −0.0699 | +0.0278 | −354 |
| 13, 1.28, forward | +0.113 | −0.0453 | −0.0714 | −0.0269 | −0.0621 | +0.0446 | +106 |
| 18, 1.28, aft | +0.163 | −0.1000 | −0.1221 | −0.0598 | −0.0928 | +0.0623 | +130 |
| 14, 1.28, light rear | +0.103 | −0.0948 | −0.1191 | −0.0632 | −0.0942 | +0.0558 | +209 |

At 94.41 and 104.27 KIAS on 08 the measured input ranges were −0.0885 to −0.0874 and −0.0395 to −0.0369. Shaft power changed from 120.0 to 119.6 kW while the added moment fell from 1,809 to 161 N·m. The trend also reversed on 17b, where the high-speed point came first. The difference in magnitude across the two orders is a reason to retain the raw airspeeds and altitudes. On 04 and 09 the mean inputs agreed within 0.0001 at each target.

At 3,150 lb the forward and aft presets carry 400/230 and 230/400 lb front/rear. The 2,600 lb light rear preset carries 0/200 lb with 108 lb fuel per side. Its actual CG offset is farther forward than the heavy presets. The presets do not establish envelope limits.

**Excluded runs.** Cards 01–03 failed to settle at 115, 85 and 95 KIAS respectively with earlier versions of the scripted pilot. Card 12 ran out of settling time at 115 KIAS when starting the sweep at the fastest point. Card 17b allows 78 s instead of 48 s to reach that first point, with the same three-second acceptance window and limits. The four rejected records remain in the session and supply none of the reported comparisons.

**Stick held after a pulse.** The pilot returned to each model's own three-second mean at 100 KIAS. Time zero below is the last sample with the pulse still applied. The inputs lasted 1.52–1.58 s. The three 1.28 runs with wash on began at 100.25 KIAS and 6,348 ft, within 1 ft of one another. The other three began at 100.59–100.60 KIAS and 6,066–6,067 ft. The preceding power response affected the altitude at which the pilot could settle.

| Card | Input | Release KIAS | 3 s | 6 s | 12 s | 18 s |
|---|---|---:|---:|---:|---:|---:|
| 07, 1.27 | −0.04 | 100.90 | 101.66 | 101.50 | 99.38 | 97.85 |
| 06, wash off | −0.04 | 100.89 | 101.64 | 101.49 | 99.43 | 97.89 |
| 05, 1.28 | −0.04 | 100.72 | 102.40 | 104.33 | 109.21 | 112.04 |
| 09a, 1.28 | zero | 100.33 | 100.42 | 100.46 | 100.60 | 101.19 |
| 09b, 1.28 | +0.04 | 99.94 | 98.45 | 96.30 | 85.18 | 73.37 |
| 10b, wash off | +0.04 | 100.22 | 98.89 | 97.98 | 98.23 | 100.21 |

The extra moment fell from 661 N·m at release to zero by 12 s on 05. On 09b it rose from 809 to a peak of 2,133 N·m. Pitch reached 19.8° nose up, then fell to 13.5° with pitch rate −2.39°/s at 18 s. Neither run triggered the stall warning. A short record shows large excursions in both directions. It cannot establish long-term damping or the ultimate recovery.

**Staged go-around.** Same 3° approach, 80 KIAS, mid load and three-second lever advance as the [earlier test](airframe.md#power-and-flap-retraction-in-128). The first two rows use the original traces from `SR20FE_128a` and `SR20FE_128b`. The clean command came at 81.0–81.1 KIAS, 12.1–12.3 s after starting the go-around. The pitch input column measures maximum absolute movement from the input **at that command**. The last three columns cover the time from that command to the end of each card.

| Card | Target kt/s | Run | Peak RPM | End KIAS | Pitch input change | Minimum fpm | Dip |
|---|---:|---:|---:|---:|---:|---:|---:|
| 18-staged-127, 1.27 | 0.8 | 40 s | 2,722 | 96.6 | 0.237 | −42 | 2.4 ft |
| 05-staged, 1.28 | 0.8 | 40 s | 2,703 | 96.5 | 0.044 | −131 | 9.7 ft |
| 11-slow127, 1.27 | 0.5 | 55 s | 2,722 | 95.6 | 0.252 | +188 | 0 ft |
| 10-slow128, 1.28 | 0.5 | 55 s | 2,703 | 95.4 | 0.053 | +113 | 0 ft |

Slower acceleration avoided the dip on both builds. The initial height loss before the climb remained 29.0–29.2 ft. The longer cards allow more time to gain height, so comparing net height across durations would be misleading. These are observations of a particular scripted pilot. The reversal in the clean stick position versus speed trend remains a separate release concern.

**Half-strength diagnostic.** Cards 15, 16 and 17 used `--set sr20g6/field/tune/wash_arm_m=0.55` in place of the trial's 1.10 m. On 15 the initial pitch rise was 8.06°, peak load 1.20 g and peak propeller speed 2,705 RPM. The change in stick input from 94.62 to 104.40 KIAS was −0.0068, about a tenth of the wash-off change. On 17 the forward pulse began at 99.47 KIAS and 6,228 ft. It gave 99.87 KIAS at release and 107.07 KIAS after 18 s.

The tradeoff appeared on 16, the isolated `go --start-flaps 50 --kias 85 --cg mid --seconds 10` with pitch input fixed. From 85.05 KIAS and +508 fpm it pitched down 21.86° and lost 246 ft in 10.10 s, ending at −3,454 fpm. Earlier 1.28 card `SR20FE_128b/04-clean` started at 84.74 KIAS and +560 fpm and pitched down 7.70° in 10.00 s. The smaller arm compromises cleanup while still showing large speed excursions. Revisit how quickly the estimated moment fades with decreasing propeller loading.

### 1.29 clean-flight regression

Session `SR20FE_W128a`, 3,150 lb, mid preset, pitch trim +0.16, 6,000 ft start. The same pilot inputs and settling rules apply as in the [previous audit](#longitudinal-audit-of-128). Trial A is the first revision. Trials B, C and D change only the flaps-down part of the [moment estimate](airframe.md#slipstream-and-flap-interaction-in-129). Trial D used a fresh session `SR20FE_W128b`. All four ran with default settings. “Step” is the change in pitch over the first four seconds after advancing to full power with the pitch axis held. The speed columns are mean pitch input at each indicated speed target.

| Card | Step | Peak g | Peak RPM | 85 | 95 | 105 | 115 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 01, A | +6.88° | 1.17 | 2,706 | −0.0605 | −0.1017 | −0.1493 | −0.1784 |
| 10, B | +6.84° | 1.17 | 2,706 | −0.0606 | −0.1017 | −0.1493 | −0.1785 |
| 19, C | +6.84° | 1.17 | 2,706 | −0.0606 | −0.1017 | −0.1493 | −0.1784 |
| 01, D | +6.21° | 1.15 | 2,706 | −0.0606 | −0.1016 | −0.1493 | −0.1785 |

On 10 the measured middle speeds were 94.62 and 104.27 KIAS. The input ranges were −0.1029 to −0.0999 and −0.1509 to −0.1473. The extra nose-up moment decreased from 1,998 to 1,826 N·m. On 04 the intermediate targets 90, 100 and 110 KIAS gave −0.0808, −0.1291 and −0.1628. Each point fits between its neighbors. On 10 the level entry required −0.044 at 95.07 KIAS against +0.054 on 1.28. More forward stick displacement at a given trim setting is a change in the simulation that still needs checking against aircraft data.

| Pulse | KIAS at release | Lowest KIAS | Highest KIAS | KIAS at 18 s |
|---|---:|---:|---:|---:|
| 02, A forward | 99.71 | 99.71 | 103.63 | 103.48 |
| 03, A aft | 99.31 | 98.47 | 102.00 | 102.00 |
| 11, B forward | 99.74 | 99.74 | 103.68 | 103.51 |
| 12, B aft | 99.30 | 98.50 | 102.03 | 102.03 |
| 20, C forward | 99.78 | 99.78 | 103.51 | 103.32 |
| 21, C aft | 99.29 | 98.57 | 102.18 | 102.18 |
| 02, D forward | 99.75 | 99.75 | 103.47 | 103.33 |
| 03, D aft | 99.29 | 98.55 | 102.14 | 102.14 |

The [clean checks](#before-tuning-the-go-around) passed for each build. On B the forward pulse reached 103.46 at 12 s. The aft pulse was still gaining speed at 18 s. These short responses establish neither the damping of a complete long-period oscillation nor physical control forces.

**Load checks on trial D.** Same presets as the [1.28 comparison](#longitudinal-audit-of-128). Control positions are fractions of travel from center to a stop, with positive aft. For each build Δ is the mean input at the 105 KIAS target minus that at 95 KIAS. The step is an abrupt power advance with pitch input fixed.

| Card and load | Step | Peak g | 85 | 95 | 105 | 115 | Δ 1.29 | Δ 1.28 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 01, 3,150 lb mid | +6.21° | 1.15 | −0.0606 | −0.1016 | −0.1493 | −0.1785 | −0.0477 | +0.0501 |
| 16, 2,600 lb light rear | +8.88° | 1.23 | −0.0936 | −0.1498 | −0.1878 | −0.2124 | −0.0380 | +0.0558 |
| 17, 3,150 lb forward | +6.65° | 1.16 | −0.0401 | −0.0834 | −0.1256 | −0.1575 | −0.0421 | +0.0446 |
| 18b, 3,150 lb aft | +7.46° | 1.18 | −0.0931 | −0.1496 | −0.1887 | −0.2116 | −0.0391 | +0.0623 |

All four sweeps showed decreasing pitch input over every ten-knot interval. Card 18 at the mid load gave −0.0808, −0.1291 and −0.1628 at 90, 100 and 110 KIAS, again between the standard points. The 2,600 lb step improved from +15.60° and 1.42 g on 1.28, but exceeds the mid-load screen of 8° and 1.20 g. Retain this as a finding. The automated screen applies only to the 3,150 lb mid preset.

**Rejected entry.** On 15 the level pilot had not damped the pitch-rate oscillation below 0.3°/s for five seconds when the 100 s settling timeout expired. No power step was flown. From 17 onward the stability card allows up to 160 s to settle. The acceptance thresholds, pilot gains, measured phases and aircraft were unchanged. On 18b the settled entry came at 123.54 s on the card clock. The reverse-order check remains to be repeated on D.

**Level trim.** The means over the final five seconds of settled, level flight on 01 and the previous 08 show a shift even before the step. At 95.06 KIAS the new build needed −0.0467 pitch input, 1.43° up elevator and 61.9% lever. At 94.79 KIAS the old build needed +0.0532, 3.91° up and 62.6%. The new estimate added an average 1,220 N·m here. At the same +0.16 trim the light and forward cases also needed more forward stick, by 0.0695 and 0.1044 respectively. The [performance checks](airframe.md#slipstream-and-flap-interaction-in-129) record autopilot trim in climb and cruise separately.

### 1.30 clean-flight regression

Session `SR20FE_T130a`, 6,000 ft nominal start, +0.16 pitch trim, no tuning writes. Trial A failed the slowest interval in the fast-first sweep. [Trial B](airframe.md#power-and-trim-in-130) was screened with the same limits. These are simulator pilot inputs, positive aft. Each speed column is a three-second mean. Δ subtracts the 95 KIAS point from the 105 KIAS point before rounding.

| Card | Load and order | Step | Peak g | 85 | 95 | 105 | 115 | Δ |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 04, A | 3,150 mid, slow first | +4.97° | 1.122 | −0.0606 | −0.0773 | −0.0956 | −0.1216 | −0.0183 |
| 08, A | 3,150 mid, fast first | +4.98° | 1.122 | −0.0605 | −0.0672 | −0.0890 | −0.1190 | −0.0218 |
| 05, A | 2,600 rear | +6.74° | 1.175 | −0.0937 | −0.1121 | −0.1310 | −0.1571 | −0.0189 |
| 13, B | 3,150 mid, fast first | +5.88° | 1.140 | −0.0605 | −0.0736 | −0.0953 | −0.1279 | −0.0217 |
| 14, B | 3,150 mid, slow first | +5.22° | 1.130 | −0.0607 | −0.0836 | −0.1052 | −0.1305 | −0.0216 |
| 15, B | 2,600 rear | +7.47° | 1.193 | −0.0937 | −0.1227 | −0.1414 | −0.1663 | −0.0187 |

The 85–95 KIAS change in the fast-first sweep went from −0.0067 on A to −0.0132 on B. The smallest magnitude of any adjacent change on these B sweeps was 0.0132. The full-weight mid set passed including both directions. The lighter set passed the same limits with `pitch_gate.py --light`. The three light steps (15, 18, 19) were +7.09° to +7.47° with peaks of 1.187 to 1.193 g. The 1.29 light step had reached +8.88° and 1.23 g.

| B release from 100 KIAS | Minimum KIAS | Maximum KIAS | At 18 s |
|---|---:|---:|---:|
| 16, mid forward | 99.85 | 104.28 | 104.28 |
| 17, mid aft | 97.12 | 99.70 | 99.70 |
| 18, light forward | 99.76 | 104.66 | 104.66 |
| 19, light aft | 98.18 | 100.83 | 100.83 |

The mid-load excursions are wider than 1.29's 98.55–103.47 KIAS. The forward light run was still gaining speed at the last sample. The 18 s screen cannot establish long-period damping.

On the separate light card 20 the pilot advanced the lever in three seconds. Full lever registered at 3.20 s. Pitch rose 4.85° by 4.06 s and peak load factor was 1.172 g. Pitch was still rising at 1.93°/s at the end. The same endpoint time gives less exposure to full throttle on this card than on the abrupt step.

### 1.30 level trim

The first series measures the effect of the change to the pressure law. The [final C measurements](#130-trial-c-trim) include the half-flap moment revision as well.

Session `SR20FE_T130a`. Each row is an independent [balance card](#measuring-steady-pitch-trim), nominal 3,150 lb mid load at 6,000 ft. The first three measurements are mean indicated airspeed, pitch input and estimated moment at +0.16 trim. The last three show the second window with the pitch axis centered. Positive elevator angle is trailing edge down. Both phases require steady level flight with trim stationary.

| Card and flaps | Fixed KIAS | Input | Moment N·m | Centered KIAS | Trim | Elevator |
|---|---:|---:|---:|---:|---:|---:|
| 02, 1.29 half | 85.45 | −0.131 | 138 | 85.24 | −0.031 | +0.41° |
| 03b, 1.29 half | 90.43 | −0.307 | 1,059 | 90.13 | −0.311 | +3.33° |
| 01, 1.29 half | 95.42 | −0.402 | 1,501 | 95.10 | −0.485 | +5.02° |
| 23, B half | 85.47 | −0.120 | 46 | 85.29 | −0.019 | +0.28° |
| 22, B half | 90.43 | −0.218 | 344 | 90.21 | −0.175 | +1.90° |
| 21, B half | 95.43 | −0.300 | 645 | 95.13 | −0.306 | +3.30° |
| 03, 1.29 clean | 95.01 | −0.047 | 1,238 | 95.07 | +0.095 | −1.42° |
| 24, B clean | 94.97 | −0.036 | 1,072 | 95.04 | +0.114 | −1.75° |

Between the nominal 85 and 95 KIAS points at half flaps, the trim change decreased in magnitude from 0.454 to 0.288. The largest five-knot interval decreased from 0.279 to 0.156. The half-flap cap also governed on A (09 and 10), giving −0.307 trim at 95.13 and −0.019 at 85.28 KIAS. The large forward input at +0.16 is partly a consequence of retaining the same trim across configurations. The new curve is smoother across these points, but a matching G6 trim or force trace is still needed.

### Retraction with speed feedback

In a dedicated trial session use `maneuvers.py go --cg mid --start-flaps 50 --kias 85 --seconds 10 --hold-kias` with the matching `--acf`, `--version`, `--port` and `--out`. This keeps the entry pilot controlling pitch for airspeed through the last notch. Omit `--hold-kias` to keep the pitch input fixed. Compare speed, vertical speed, height change and stick travel at the same load and trim. Neither test measures force at a physical stick.

For the staged go-around, use `go --path-deg 3 --ramp 3 --staged --seconds 40` and compare the default damping of 0.04 with `--damping .12`. The parameter changes the scripted pilot's feedback during acceleration. Report the initial loss and any dip after the clean command separately.

## 1.30 trial C handling

Trial C repeats the tests above with the half-flap correction in the compiled plugin. Session `SR20FE_T130c`, no tuning writes. The ascending and descending mid-load sweeps and both mid-load pulse cards passed together. The 2,600 lb rear set passed separately with `--light`. All versions below use the same +0.16 pitch trim.

| Card | Load and order | Step | Peak g | 85 | 95 | 105 | 115 |
|---|---|---:|---:|---:|---:|---:|---:|
| 01 | 3,150 mid, slow first | +5.26° | 1.130 | −0.0607 | −0.0836 | −0.1053 | −0.1304 |
| 02 | 3,150 mid, fast first | +5.90° | 1.141 | −0.0605 | −0.0737 | −0.0953 | −0.1280 |
| 03 | 2,600 rear | +7.12° | 1.188 | −0.0936 | −0.1228 | −0.1413 | −0.1663 |
| 22 | 3,150 forward | +5.50° | 1.132 | −0.0401 | −0.0669 | −0.0884 | −0.1116 |
| 23 | 3,150 aft | +6.36° | 1.152 | −0.0932 | −0.1208 | −0.1386 | −0.1631 |

Across the forward and aft CG limits the smallest increase in forward input was 0.0178 on 23 from 95 to 105 KIAS. Both loads stayed inside the step and slope limits. These two additional sweeps did not include pulse tests.

The nominal mid load needed 0.0217 more forward input per 95–105 KIAS interval in both orders before rounding. The 85–95 KIAS fast-first change was −0.0132. The three light steps across cards 03, 06 and 07 spanned 7.12–7.30° and 1.187–1.188 g. The maximum sampled propeller speed on those cards during the step was 2,715 RPM.

| Pulse | Minimum KIAS | Maximum KIAS | At 18 s |
|---|---:|---:|---:|
| 04, mid forward | 99.87 | 103.95 | 103.95 |
| 05, mid aft | 97.20 | 100.01 | 100.01 |
| 06, light forward | 99.79 | 104.64 | 104.64 |
| 07, light aft | 98.13 | 100.89 | 100.89 |

On 06 the speed was still increasing at 18 seconds. The maximum recorded was only 0.36 kt inside the screening limit. Retain the observation length and consider a separate long-duration test.

Intermediate sweep 12 returned −0.0722, −0.0933 and −0.1163 at the 90, 100 and 110 KIAS targets. All three sit between their neighbors on 01. Gradual advance 08 at 2,600 lb reached full lever after 3.10 s and raised pitch by 4.70° at 4.03 s with a peak of 1.170 g. This short test ended with pitch still increasing.

### 1.30 trial C trim

With the [modified half-flap moment](airframe.md#half-flap-moment-and-retraction-in-130), the same 3,150 lb mid load gave the following measurements. Each row is an independent flight. Session names below omit the common `SR20FE_T130` prefix. The lever, trim and elevator columns are means over the centered window. The input column comes from the earlier +0.16 trim window.

| Session / card | Flaps | Fixed KIAS | Input | Centered KIAS | Lever | Trim | Elevator |
|---|---:|---:|---:|---:|---:|---:|---:|
| c / 11 | 0% | 84.55 | +0.004 | 84.65 | 61.5% | +0.1600 | −2.77° |
| c / 10 | 0% | 89.75 | −0.014 | 89.71 | 61.3% | +0.1457 | −2.27° |
| c / 09 | 0% | 94.96 | −0.035 | 95.03 | 62.2% | +0.1144 | −1.75° |
| b / 12 | 50% | 85.40 | −0.098 | 85.43 | 64.4% | +0.0117 | −0.03° |
| b / 11 | 50% | 90.43 | −0.194 | 90.21 | 67.2% | −0.1376 | +1.52° |
| b / 10 | 50% | 95.43 | −0.276 | 95.13 | 71.1% | −0.2675 | +2.89° |
| b / 24 | 100% | 84.70 | −0.140 | 85.01 | 71.3% | −0.0693 | +0.82° |
| b / 23 | 100% | 89.62 | −0.224 | 89.99 | 75.1% | −0.2080 | +2.28° |
| b / 22 | 100% | 95.44 | −0.325 | 95.13 | 79.8% | −0.3487 | +3.72° |

The 85–95 KIAS trim difference is −0.2792 with half flaps and −0.2794 with full flaps. The centered trim ratio shifts by −0.070 to −0.081 going from half to full at each nominal speed. These points come from separate flights. At the slowest pair the centered windows differ by 0.42 KIAS. The fixed-trim results at the 95 KIAS half-flap point give 27.6% forward pitch travel on C, down from 40.2% on 1.29. The lever settings reflect the power required for level flight and are not percentages of rated power.

On c / 11 the pitch input already met the center criterion at the initial trim. The trim ratios represent settings within the ±0.012 axis band. They cannot resolve an exact zero-force point.

### Results (merged build r124b, session SR20FE_SQ4)

The original 3,150 lb near-level reversals used full aileron and neutral pedals. Lever fractions below come from the recorded entries in each direction.

| Card | Configuration | Right, s | Left, s | Limit, s | Peak roll rate, °/s | Adverse sideslip, ° |
|---|---|---|---|---|---|---|
| air-h2-roll-takeoff | flaps 50%, 81 KIAS, lever 0.552 / 0.576 | 3.71 | 3.69 | 5 | 19.0 | 3.4 / 3.3 |
| air-h2-roll-approach | flaps 100%, 78 KIAS, lever 0.615 / 0.610 | 3.69 | 3.60 | 4 | 19.3 | 3.2 / 2.7 |

Both pass; the cruise card on trial a124a (`SR20FE_GA1`, 120 KIAS clean) took 2.23 and 2.24 s with 2.2° and 2.7° of adverse sideslip.

Steady-heading sideslips, 23.177 (rudder in quarter steps, bank and elevator hold heading and speed, power fixed):

| Card | Full-rudder sideslip, ° | Bank, ° | Aileron used | Margin to the aileron stop | Extra sink, fpm | Reversal |
|---|---|---|---|---|---|---|
| air-h2-slip-f0 (90 KIAS) | 10.7 | 5.5 | 0.75 | 0.25 | 355 | none |
| air-h2-slip-f100 (78 KIAS) | 10.5 | 5.0 | 0.57 | 0.43 | 183 | none |

Sideslip, bank and aileron grow steadily with rudder in both, so there is no reversal, and full rudder (20°) is reached before the aileron stop; the slip is rudder-limited. The scripted pilot's proportional heading hold let the heading drift up to 8.7° at full rudder, which the card reports separately (`heading_drift`) and does not count as a reversal.

Pitch trim change with flaps and in a go-around (`air-h4-trim`): 50% flaps with the stick still raised the nose 9.6° in 2 s at 1.74 g. That was a fault of the flap lift, corrected in 1.26 to 2.9° and 1.35 g. Figures and reasons are in [airframe](airframe.md#flap-lift).

### Results with the 1.26 flap lift

| Card (`SR20FE_FL2`, `FL3`) | Right, s | Left, s | Limit, s | Peak roll rate, °/s | Adverse sideslip, ° |
|---|---|---|---|---|---|
| 46-roll-takeoff, rudder free | 4.00 | 3.96 | 5 | 17.9 | 3.8 / 3.3 |
| 67-roll-approach-c, rudder against the sideslip (`--coordinate`) | 3.83 | 3.81 | 4 | 19.0 | 2.9 / 2.4 |
| 68-roll-approach, rudder free | **4.10** | 3.94 | 4 | 17.8 | 3.8 / 2.9 |

Rolls with flaps are about 0.3 s slower than in 1.24. With less flap lift the wing flies at a higher angle, the ailerons yaw the aircraft more and the sideslip slows the roll. In the approach configuration one direction now misses 4 s with the rudder free. The rule allows a favorable combination of controls, and with rudder against the sideslip both directions pass, so the card is to be judged with `--coordinate`.

A full-flap sideslip to full rudder (`48-slip-f100`) held 10.8° of sideslip at 5.3° of bank with 0.65 of the aileron, 232 fpm of extra sink and no reversal.

## Establishing a turn at fixed power

The fixed-lever and centered-entry roll comparisons need a steady
bank at the target airspeed for three seconds. Compute the change in
bank and pitch angles from body rates P, Q, R. For bank φ and pitch θ
the rates in degrees per second are

```
bank rate  = P + tan(θ) × (Q sin(φ) + R cos(φ))
pitch rate = Q cos(φ) − R sin(φ)
```

Even a steady coordinated turn can have positive Q. Damping raw Q
produces a persistent pitch input as the aircraft turns. For these
tests [the pilot](maneuvers.py) damps the bank and pitch angle rates
on entry, and the pitch angle rate through the reversal. It requires
both angle rates below 2°/s, bank within 1° of ±30°, speed within
1.5 kt of target, sideslip below 2°, the requested power, no warning
and less than 3% separated wing area. The [reader](lateral_review.py)
replays the entire three-second window before each reversal. It still
scores the time to the first observed opposite bank of 30°, and
reports the two readings bracketing that crossing. Retain the upper
time even when the interval includes the threshold.

The original level-flight pilot and recovery controllers retain their
own damping. None of this logic runs in the aircraft plugin.

### Reversal timing on simulator frames

Use the optional [observer](tests/reversal_probe.cpp) only on a
separate test copy. Build it as a 64-bit X-Plane aircraft plugin in
the same way as the [touchdown observer](landing.md). Put only its
`win.xpl` under `plugins/ReversalProbe/64/` in the duplicate. Verify
the original manifest and every other file against the uninstrumented
aircraft. Run only roll flights in that session. For the full-flap
comparison, fly two `--center-entry` neutral-pedal cases with a
`--center-entry --coordinate` case between them. Follow with neutral
pedals at `--roll-lever 0.63` and `--roll-lever 0.30`. Use
`--config approach --sample-delay .005` throughout. The sample
delay is a requested wait, separate from the measured data interval.

For the extended series add 30% lever with rudder feedback, a
second 30% neutral run and 63% with feedback. Each run makes both
reversals. In a separate session, use [settled_roll.py](settled_roll.py)
with the same port, version, trial path and a new output directory
per flight. Use `--roll-lever 0.30` or `--roll-lever 0.63` and
optionally `--coordinate`. It retains the first three seconds at
steady bank. The pilot continues holding until the last full second
is within 0.04° of the target with an absolute bank rate no greater
than 0.15°/s. Check both frames around input onset against a 0.05°
limit. This records an additional diagnostic. Retain the original
time and starting bank in the regression record.

On each post-flight-model callback, the observer reads the simulated
roll input and bank on the same clock. It retains the last frame before
full travel, the first at full travel and the two frames bracketing
the opposite 30° bank. It discards incomplete attempts on interrupted
input, a pause, replay, loss of joystick override, a time step above
70 ms or a clock reset. It logs each finished event after the input is
released. Simulator physics substeps between callbacks remain unseen.

After shutdown, pass [the reader](reversal_timing.py) the session's
`Log.txt` followed by its roll directories in flight order. It replays
the pilot's original checks, matches the direction and clocks and
requires exactly two frame observations per flight.

```powershell
$cards = (Get-ChildItem -LiteralPath $run -Directory | Where-Object Name -Match '^[0-9]{4}-' | Sort-Object Name).FullName
python -B tools/sr20g6/reversal_timing.py "$run/Log.txt" @cards
```

The shortest plausible duration runs from first full input to the
last frame before crossing. The longest runs from the preceding
input frame to the first frame at or beyond 30°. A third comparison
uses the pilot's initial read as the start. It includes the time
needed to send the roll command. Keep the original upper sample and
its score in all cases. For the independent timing, an interval that
spans the screen is unresolved.

## Matched flap extensions in 1.38

Use [the extension review](flap_review.py) to compare the first and
second detents at the same **target** speed and loading. The pitch
input and throttle are frozen at their values just before the command.
The pilot still corrects roll and yaw. Check actual initial airspeed,
pitch rate and trim before interpreting a difference. Power and pitch
input can differ between level clean flight and level half-flap flight.

The historical 17-case regression uses two names for the same light
load. At 2,600 lb both `mid` and `fwd` put 200 lb in front and 216 lb in
the tanks, at station 142.92 in. Their flight records are independent
repeats. The historical `aft` case at that weight uses 200 lb of rear
ballast and no front load. Keep those names in the historical results.

The matched series uses the following six occupied loads. Fuel is
the total across both tanks, split equally. The rear-passenger and
front-pair cases move one occupant between rows without changing weight
or fuel. The baggage case has a different fuel load.

| Gross lb | Preset | Front lb | Rear lb | Baggage lb | Fuel lb | Calculated station, in |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 3,150 | `fwd` | 400 | 230 | 0 | 336 | 146.12 |
| 3,150 | `mid` | 335 | 295 | 0 | 336 | 146.87 |
| 3,150 | `aft` | 230 | 400 | 0 | 336 | 148.09 |
| 2,600 | `pair` | 340 | 0 | 0 | 76 | 142.30 |
| 2,600 | `rear` | 170 | 170 | 0 | 76 | 144.69 |
| 2,600 | `bags` | 170 | 0 | 130 | 116 | 145.70 |

For each row run `maneuvers.py free` twice with the trial, version,
port, `--weight`, `--cg`, `--kias 95` and a separate output directory.
Use `--flaps 50 --seconds 8` and then
`--start-flaps 50 --flaps 100 --seconds 14`. The extra 2,600 lb
seating options also apply to `go` on trials from 1.37 onward.
The version in the command must match the aircraft.

Pass the twelve maneuver JSON files to
`python tools/sr20g6/flap_review.py --matched`. The reader verifies
the actual loads, arm, inputs and flap movement, rejects reused traces
and reports missing conditions. It linearly interpolates the pitch
change at two, six and seven seconds in simulator time. The original
six-second metric uses the first sample at or after six seconds.
Retain the raw peaks and separation or warning flags. Compare each
detent separately from a single command to full flaps at 100 KIAS.

### Isolated flap moment diagnostic

Use the same 3,150 lb mid-load approach as the 12-second abrupt
retraction. Only in the separate test aircraft, compare
`maneuvers.py go --cg mid --kias 80 --path-deg 3 --seconds 12`
with the temporary setting `--set sr20g6/field/tune/flap_moment_half=-0.22`
and again after restoration with no setting. Keep the usual trial path,
version, port and separate output directories on both commands.

Use `flap_review.py --moment` with the altered recording first and
the restored recording second. The reader requires control restoration,
matching entry conditions, the prescribed half and full moment schedule
and unchanged flap drag. It checks the measured coefficients throughout
travel. The reported loss difference is the nominal loss minus the
diagnostic loss. The altered recording cannot satisfy a nominal case.
This does not recreate an earlier build's drag, propulsion or wing.

## Staged go-around in 1.35

Use `maneuvers.py go --cg aft --weight 3150 --path-deg 3 --ramp 3 --staged --seconds 40` for the original 0.04 damping pilot. Repeat with `--damping .12` for the previous comparison. Both ramp the speed target from the clean command. The new `--smooth-climb` comparison uses 0.12 damping by default after the command, holds the reference at 81 KIAS until actual flap deployment falls to 0.5% or less, then accelerates toward 96 KIAS. The reference acceleration rises linearly for four seconds, holds the requested rate (default 0.8 kt/s) and falls linearly over the final four seconds. The controller damps the difference between measured and commanded rates. It has no altitude-hold loop. The speed target, acceleration and damping are recorded for each sample.

Score the initial low point and the later loss from a local high point separately. A positive final rate alone can hide a dip. Compare pitch, stick, stall state, overspeed, achieved speed and climb at the same elapsed time. The aircraft receives normal control inputs. No test pilot runs in the installed plugin.

### Early pitch comparison

Add `--arrest-sink --smooth-climb` to the staged card to compare early back pressure with the original pilot and the smooth acceleration control. The original speed controller can initially move the stick forward when the 81 KIAS target replaces the 80 KIAS approach target. The extra pitch response only operates during the initial descent. Its contribution ends at the first nonnegative vertical speed and stays off for the remainder of the maneuver.

For descent rate `s` in positive fpm, the pilot asks for up to `min(0.14, 0.00032 × s)` extra g above the bank-adjusted reference. It blends toward this value only when the ordinary speed controller asks for less. The blend fades linearly over the final 100 fpm of descent and from 79 to 76 KIAS. The same stick rate and travel limits still apply. These are simulator experiment settings. There are no changes to the installed pitch, trim or power model.

Review the 40-second, three-degree, three-second power ramp comparison with `go_gate.py` and the seven maneuver JSON paths. Use one original and one smooth control at 3,150 lb aft, two early pitch runs at that load and one each at 3,150 mid, 2,600 mid and 2,600 aft. The gate verifies the actual loading and CG, control ownership, power and flap sequence, command timing, the acceleration target and the absence of data gaps. It independently measures both losses from the recorded height. The pass flag covers the early pitch series and requires the control runs to be present. All control outcomes remain visible. The 15 ft loss criterion is a scripted comparison target.
