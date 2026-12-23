# VPforce Rhino and TelemFFB v3

The optional **Field Edition spring trim** profile follows pitch and roll trim on the joystick. It matches only `^Cirrus SR20 G6 Field Edition$` in X-Plane. This keeps another SR20's measured trim curve separate. [TelemFFB gives an exact name priority](https://docs.vpforce.eu/telemffb/aircraft-profiles/) over a general pattern such as `Cirrus SR20.*`.

The [G6 handbook describes pitch](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=232) and [roll](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=235) as mechanically linked controls with electrically repositioned spring cartridges. TelemFFB's [Dynamic + Spring Centered mode](https://docs.vpforce.eu/telemffb/msfs-xp-axis-spring/) supplies the base spring and airspeed-dependent resistance. The profile inherits the device force limits, axis scales and spring gains from the user's defaults. Setting both base gains to maximum can leave no range for speed-related changes.

The handbook does not give a grip force versus displacement curve. Resistance in newtons, friction, breakout force, stick throw and damping remain hardware dependent. A pivoting stick cannot reproduce the sliding pitch mechanism of the Cirrus side yoke. No physical stick movements or bench force measurements are part of the checks below.

## Parked simulator check

Version 1.38 doubles the simulated pitch trim motor rate to match the
[end-to-end travel time](airframe.md#electric-pitch-trim-in-138). The
installed profile still maps the same trim position to the same spring
center. With trim following enabled, the commanded center moves faster
while the rocker is held. Physical force, motion and latency have not
been measured on this device.

Run `rigging_card.py --acf TRIAL_ACF --version 138 --port 8097 --out NEW_DIR` only in a hidden, joystick-disabled trial. The card sets pilot-axis and trim inputs with the engine off and servos disengaged. It checks both directions of all three axes, the reversible trim relationships, the predicted centered-grip offsets, electrical trim travel and the pitch and roll trim breakers. It records load while actuating trim, isolates each circuit and verifies movement after restoration. Read `rigging.json` together with the simulator shutdown and restoration records.

For a second test add `--engine` to use stationary idle. This separates trim speeds from the [stopped-engine interruption](electrics.md#power-continuity-with-the-engine-stopped) seen on 1.37G. It requires the simulated parking brake, closed throttle and 500–1,000 RPM during the measurements. Both tests reject an electrical interruption during the control checks.

The short pulses report extrapolated travel time. The independent full pitch strokes bracket each stop using actual positions. The [simulator API](https://developer.x-plane.com/article/x-plane-web-api/) permits ten seconds per REST activation and holds simultaneous activations of the same command until the last release. The test renews the input just before expiry. It rejects gaps in the telemetry, reversals, missing motor load and discontinuities in the time per tenth of trim travel. Both directions must fit 17 to 23 seconds under the [AMM 22-10](https://www.scribd.com/document/600081303/AMM-RA1) comparison. The control assignments and timing apply only to this simulator.

Use `python -B tools/sr20g6/rigging_card.py review path/to/rigging.json`
to replay the raw positions without a simulator or controller. The replay
checks every static pose within 0.05°, each moving surface within 0.10°
of its predicted position, time bounds, breaker effects and restoration.
The 1.37G idle run missed both stroke times and all three powered pitch
rate checks. The largest moving-surface error was 0.031°. The replay
returns 2 for a scored miss. Reject incomplete or invalid traces.

The flight log identifies the aircraft name transmitted by TelemFFB-XPP. Compare it with the anchored profile and check for a second active force provider before interpreting a bench log. The software checks cannot determine which effects were actually felt at the grip.

### Grip animation and trim interrupt

Two shorter runs of the same card isolate the yoke switches and animation
from the stop-to-stop measurements. Use a new recording directory for
each. Both work at stationary idle with `--engine` or with the engine off.

* `--yokes` samples both [linked yoke animations](geometry.md#side-yokes-in-138)
  at each stationary pose, at +0.16 pitch trim and with four mixed inputs.
  Compare the simulator's total input with the fraction of the available
  elevator and aileron deflection. Keep the fixed roll tab in the comparison.
  The allowed errors are 0.2% of pitch travel and 1.2% of roll travel.
  For a visual pass add `--engine --shots XPLANE_ROOT` to `--yokes`.
  The 21 images include a pilot view, close-ups of both yokes at the four
  stops, trim and combined inputs, and click regions at two positions.
  The replay checks screenshot hashes, the axes at exposure, click spot
  state and camera restoration. Inspect the images for panel occlusion,
  travel direction and whether the hit areas follow each grip.
* `--interrupt` uses the red yoke switch, as in the G6
  [maintenance manual](https://www.scribd.com/document/600081303/AMM-RA1),
  section 22-10 p. 29. The simulated pitch rocker must be ineffective
  while AP DISC is held. A separate overlap tests interruption of a motor
  that's already running. Repeat both directions and require normal powered
  travel before and after each pair. The recording includes each request,
  its acknowledgement times, the motion and the motor current. The REST
  acknowledgement confirms delivery of the command request. Version
  1.38 also records the pitch, roll and disconnect commands observed by
  XLua, checking overlap, direction and return to center. The responses
  measured on the motor are a separate check.

## Electric trim in flight

Use [trim_flight.py](trim_flight.py) to exercise the simulator's electric
pitch trim commands separately from the direct trim used by the steady
handling tests. Fly all three loading presets at both 2,600 and 3,150 lb,
one fresh directory per case on a joystick-disabled trial. Keep variants
separate. For example,

```powershell
python tools/sr20g6/trim_flight.py --port 8097 --acf $acf --version 138 --weight 3150 --cg aft --out $new
python tools/sr20g6/trim_flight.py review $directories
```

The pilot starts at +0.16 trim. Once close to the approach speed with
full flaps, it taps or holds the simulated trim switch and relaxes its
axis as the trim actually moves. It uses the reversible-trim relationship
below to preserve elevator angle as the grip unloads. A command cannot
overlap the preceding press. The test measures surface position, switch
direction, current, trim travel and time. It changes no installed profile.

Require a six-second centered approach at 80 KIAS on a 3° path. The
subsequent 40 seconds use the same staged pilot and
[go-around review](go_gate.py) as the other tests, with the trim left exactly where
the approach required it. Only after this interval may the pilot trim
again. Verify a positive clean climb at full power and a further six
seconds within 0.8 kt of 96 KIAS and 1% of the centered pitch axis.

The reader rejects movement without a press, a reversal, missing load,
overlapping commands or loss of the trim circuit. Record each pulse.
For pulses with at least six moving samples, compute the slope inside
the press, excluding the first and last samples of motion. The rate
screen uses 2 units in 17–23 s. The parked end-to-end measurement remains
the direct check of travel. The time a rocker is pressed, the time the
aircraft takes to settle and the time it takes the actuator to move
through its full range measure different things.

## Replay pilot response offline

The [response auditor](forces/audit_response.py) reads a completed [control card](controls.md) and prints JSON. Both audit modes work offline without opening the device, installed profile or simulator. Run from the repository root.

```powershell
$audit = 'tools/sr20g6/forces/audit_response.py'
python -B $audit trace '<recording directory>/controls.json'
python -B tools/sr20g6/forces/test_audit_response.py
```

On a recording from a trial, append `--trial r133a` or the exact trial folder that appears in the recording. The auditor checks the requested path and the loaded aircraft. Without that argument it requires the main aircraft. Neither mode communicates with the stick.

The trace check recomputes each pulse from the raw samples, including the previous pulse's terminal rate when the input reverses. It checks the Field Edition aircraft, active plugin, joystick ownership, disengaged servos, clean configuration, weight, airspeed, altitude, wind, timing and return to center. It compares both elevators, both ailerons and the 20° rudder model against every post-entry input. It rejects missing phases, cross-axis inputs, nonfinite samples and reversed or absent rate changes. The 0.01° surface tolerance and 0.0001 trim tolerance are software regression thresholds. The card uses the fitted roll bias and pitch trim −0.017 discussed below.

| Archived card | Field version | Samples after entry | KIAS range | Rate changes with expected sign |
| --- | ---: | ---: | ---: | ---: |
| SR20FE_test04/controls | 1.00 | 46 | 120.37–131.60 | 6/6 |
| SR20FE_test05/controls | 1.00 | 50 | 120.00–131.60 | 6/6 |
| SR20FE_113/control | 1.13 | 46 | 129.37–129.64 | 6/6 |
| SR20FE_G133e/24-surfaces | 1.33 | 51 | 126.00–128.77 | 6/6 |
| SR20FE_Audit137B/0021-pulse | 1.37G | 51 | 125.94–128.76 | 6/6 |

All five surfaces agreed within 0.000001° of the fitted relationship across those records. At ±10% command in 1.13 the measured changes in body rate were +6.30 and −11.17°/s in pitch, +3.33 and −7.58°/s in roll, and +2.10 and −5.09°/s in yaw. The pulses lasted 0.240–0.289 seconds. Because the second input reverses an existing rate, the two changes do not directly measure directional asymmetry. These are historical X-Plane observations. They establish neither current-build response nor real G6 handling.

## Replay the moving spring center

Use the [response reader](forces/audit_response.py) on complete
parked and airborne trim recordings. The reader first repeats the
source review and retains its failures in the result.

```powershell
python tools/sr20g6/forces/audit_response.py spring "$parked/rigging.json"
python tools/sr20g6/forces/audit_response.py spring "$airborne/rocker.json"
```

At each sample the reader interpolates the same 101-point pitch
curve used by the profile. A centered, unloaded grip would follow
this offset. To achieve the scripted pilot's axis input with trim
following, the grip would need to be at the offset plus the input.
The smallest remaining travel is the distance from that hypothetical
grip to the nearer stop, in units of center-to-stop travel. Negative
values indicate an input the profile could not reproduce with this
axis range. The estimate assumes a linear, unit-scale axis without
dead zones or additional filters.

For the center speed, interpolate the recorded positions in simulator
time. Check half-second intervals that start or end at every sample
and take the largest absolute displacement divided by 0.5 s. Also
report the modeled surface error if the grip stayed at geometric
center throughout. This last check quantifies curve interpolation.
It does not measure the force needed to hold a grip there.

For 1.37G at stationary idle, the predicted center moved 0.81653
axis units from one trim stop to the other. Peak half-second rates
were 0.03498 and 0.03475 per simulator second. The fixed-grip elevator
error stayed below 0.0012°. The original five motor-speed and
stop-to-stop misses remain in the replay.

### Level flight with a moving spring

The [steady trim series](../../docs/sr20g6/validation-1.38.md#steady-trim-in-level-flight)
compares three speeds at each flap detent. Read the virtual input as
displacement relative to spring center. Add the interpolated trim offset
to estimate the physical position on a unit-scale axis. This calculation
uses [the generated curve](forces/telemffb_profile.py) from the same profile as
the installation check. Actual device scaling, resistance and hysteresis
are outside the calculation.

For example, at 95 KIAS with full flaps on the 1.37G reference, the
estimated grip positions were 24.50% forward at +0.16 trim and 21.48%
forward with the pilot input centered to within 0.7%. Fixing the
physical grip at the first position would leave a small forward input
at the second trim setting. The effect is position dependent because
the simulator reduces trim authority near the stops. A curve fitted
with the grip held at mechanical center cannot remove that dependence.

The [steady trim reader](trim_review.py) also solves the opposite
problem. Given the first mean elevator angle, where would the grip
need to be to keep exactly that angle through the trim change?
It solves the [static pitch mixer](rigging_card.py) for virtual input
at each trim setting, then adds the profile's spring offset.
The two slopes meet at zero input, which can occur with the elevator
deflected. Reapplying the mixer must reproduce the original angle.

* `constant_elevator_grip_change` is the difference between the two
  estimated positions. Positive means aft, in units of travel from
  mechanical center to a stop.
* `remaining_grip_change` is the rest of the measured change. Small
  differences in airspeed, elevator angle, centering precision and
  averaging can contribute.
* `constant_elevator_margin` is the smaller distance to a stop at
  the two endpoints. A negative margin means a physical stop would
  prevent one of the predicted positions on a unit-scale axis.

These estimates do not command hardware or change the profile.

## Usable travel with trim following

The [upstream joystick path](https://github.com/walmis/VPforce-TelemFFB/blob/48b51e8e30aa58f84a549c4d362c806831b98294/telemffb/sim/msfs_xp/MsfsXpFlightControlsMixIn.py#L717-L783)
subtracts the virtual trim offset before axis scaling. With that path active,
unit scale, no secondary mapping and a physical limit of +1, trim following
can reduce available aft input. A positive offset of 0.0981241 at +0.16
pitch trim leaves 0.9018759. The [rigging model](rigging_card.py) then
predicts an elevator angle of −22.81° at full pull, compared with −25°
from a direct virtual input of +1. The software trim switch and a moving
spring center cannot establish the installed stick's actual endpoint.

The [travel comparison](grip_stop.py) uses only the simulator's pilot
inputs. Its `screen` command replays completed stall approaches at
+0.16 trim and reports any exceeding the predicted limit by more than
0.002. Keep rejected approaches separate. Each matched flight pair
in `cases()` starts with the same trim. One permits full input and one
uses the predicted limit. Keep the two test directories separate.

```powershell
python tools/sr20g6/grip_stop.py screen $completedStallDirectories
python tools/sr20g6/grip_stop.py --version 138 --acf $acf --port 8097 --weight 3150 --cg fwd --flaps 100 --power 0 --travel direct --out $direct
python tools/sr20g6/grip_stop.py --version 138 --acf $acf --port 8097 --weight 3150 --cg fwd --flaps 100 --power 0 --travel profile --out $limited
python tools/sr20g6/grip_stop.py review $comparisonDirectories
```

The pilot unloads at the first detected break, separation with sink at
the selected limit, a protective guard, or five seconds of continuous
travel at that limit. The last condition uses both elevator angles and
works even if there is no warning. The first warning, minimum airspeed,
endpoint, separation, recovery and height loss are separate observations.
Neither these trials nor the replay changes the installed profile.

## Compare recorded grip forces

No measured G6 or Rhino force sweeps were available for this review. The following procedure accepts existing calibrated data. It does not command a motor or select gains.

The published [SR20 control loader study](https://www.academia.edu/35425147/Design_and_Validation_of_a_Control_Loading_System_for_FAA_Level_5_Flight_Training_Device_of_Cirrus_SR_20_Airplanes)
compares a simulator mechanism with its software model. Those breakout
values cannot establish grip forces on the G6 or on a Rhino installation.

1. Prepare one UTF-8 device CSV per setup with the exact header below. Use one source ID identifying the recording and keep its calibration, grip geometry, trim scale, airspeed, aircraft loading, power, flap position and measurement uncertainty with the source. Only compare equivalent configurations with servos disengaged.

   ```csv
   source,axis,kias,trim,sweep,grip_ratio,force_n,input_ratio
   ```

2. Group by `pitch` or `roll`, nominal KIAS and fixed signed trim ratio. Use positive for aft or right. For each axis normalize grip displacement from the untrimmed center to each physical stop separately (−1 to +1). Use signed **pilot effort** in newtons along the direction of travel, with aft or right positive in both sweeps. Invert device reaction forces if necessary. The synchronized `input_ratio` is X-Plane's pilot input after trim compensation. Keep full numeric precision.
3. Supply at least three distinct grip positions per slow sweep in acquisition order. Mark increasing grip as `inc` and decreasing grip as `dec`. Each must span negative and positive effort with a unique zero crossing. Use a separate file for repeat trials. A broad dead zone or ambiguous crossing needs separate investigation.
4. For comparison, supply an independent measured G6 CSV with the same columns **except** `input_ratio`, a different source ID, identical axis, speed and trim groups, and full coverage of each corresponding grip range. Omit the reference argument for device characterization alone.

```powershell
python -B $audit bench '<device.csv>'
python -B $audit bench '<device.csv>' --reference '<measured-G6.csv>'
```

The report gives both force-zero positions, their midpoint minus the profile's predicted center, maximum virtual input error versus the profile's clamped trim subtraction, and each sweep's end-to-end slope in newtons per unit normalized travel. Peak hysteresis is the largest force separation over overlapping grip travel. Reference errors are peak absolute and root mean square differences in newtons over the device samples, interpolating the corresponding reference direction linearly without extrapolation. Denser regions carry more weight in RMS. A successful comparison means the records could be analyzed. Assess differences against the measurement uncertainties. No factory force tolerances, dynamic damping estimates or automatic gain adjustments are implied.

## Install or undo

Exit X-Plane and TelemFFB before installing or restoring. From the repository root in PowerShell, substitute the path to the converted aircraft.

```powershell
$tool = 'tools/sr20g6/forces/telemffb_profile.py'
$acf = '<X-Plane root>/Aircraft/SR20 G6 Field Edition/SR20_G6.acf'
python $tool check --acf $acf
python $tool install --acf $acf
python $tool verify
python tools/sr20g6/forces/test_telemffb_profile.py
```

The installer edits only the TelemFFB v3 user XML. It first saves a verified, SHA-256-named backup next to the original and prints its path. Reinstallation of an identical profile is a no-op. The installer neither starts the simulator or TelemFFB nor sends device commands. On a subsequent flight TelemFFB selects the profile automatically. This can move a powered stick. Keep its travel clear when starting the software.

To reverse the change, use `python $tool restore --backup '<printed backup path>'`. Restoration stops if the file changed since installation. In that case remove just the Field Edition profile in TelemFFB Profile Manager to retain subsequent edits.

[Trim following](https://docs.vpforce.eu/telemffb/msfs-xp-trim-following/) needs TelemFFB axis control and its X-Plane plugin. The model assumes unit axis scales, X-Plane's own [reversible trim centering](https://developer.x-plane.com/article/types-of-flight-control-trim/) and no second control-loading application. If the device's X-Plane axis definitions already specify `ffb`, native trim centering is suppressed and this model does not apply. The installer leaves those device and simulator settings alone.

## Derivation and limits

This is a calculated trim response. The simulation's [travel limits](airframe.md) set the full-trim fraction of neutral-to-stop surface travel. Positive pitch means pull aft, positive roll means right. For trim command `r` in [−1, 1], let `t` be `0.68 r` nose up, `0.70 r` nose down, and `0.48 r` in roll.

The Field Edition v1.00 control trace observed the following deflections in degrees. Each axis was sampled separately with the autopilot disengaged. The test established direction and local displacement only.

| Axis | Input −0.10 | Centered | Input +0.10 |
| --- | ---: | ---: | ---: |
| Elevator, trim −0.017 | +1.66065 | +0.17850 | −2.23225 |
| Left aileron | −1.13750 | +0.12500 | +1.36250 |

Both rows fit the surface model `d = u + (1 − abs(u)) t`, where `u` is simulator axis input. Elevator angle is `−25 d` for positive displacement and `−15 d` for negative displacement. Left aileron angle is `12.5 d`. For the aileron, use `t = 0.48 r + 0.010 (1 − abs(r))`. The tab gives +0.125° at center. The 1.37G static check found that its contribution tapers to zero at both stops, giving −6° and +6°. The previous constant-tab assumption missed both by 0.125°. The spring offset tracks only the electrically movable part.

TelemFFB [subtracts an offset from the physical stick](https://github.com/walmis/VPforce-TelemFFB/blob/48b51e8e30aa58f84a549c4d362c806831b98294/telemffb/sim/msfs_xp/MsfsXpFlightControlsMixIn.py#L717-L783). Solving for zero surface displacement when the grip is held at center gives offset `t / (1 + abs(t))`. Positive trim shifts spring center in the positive direction. At rest, subtracting the offset cancels the grip movement, so the simulator still applies its native trim once.

* Pitch uses 101 evenly spaced trim values, one speed-independent curve, zero anchor and unity spring travel. At full trim the offsets are −0.4118 forward and +0.4048 aft.
* Roll accepts a single linear gain. The installed physical gain `0.3434348` minimizes the largest predicted centered-grip residual of the movable trim alone by equalizing the interior and endpoint errors. Virtual gain zero subtracts that entire offset. The maximum residual of the movable term is about 0.354° of aileron. Including the tapered tab, the measured differences from untrimmed center at trim −1, −0.5, +0.5 and +1 were +0.229°, −0.412°, +0.265° and −0.479°. Two exceed the previous 0.40° estimate. Optimizing for the tab as well gives gain 0.34104 and still leaves 0.434° at worst. This small calculated difference does not justify a hardware change without measurements. The original profile remains installed.

The offline test evaluates 2,001 trim commands on each axis, compares the six control observations, verifies model isolation, and exercises backup, repeat installation, conflict refusal and restoration. A separate check against the [upstream parser and interpolation](https://github.com/walmis/VPforce-TelemFFB/blob/48b51e8e30aa58f84a549c4d362c806831b98294/telemffb/utils/_math.py) and [matcher](https://github.com/walmis/VPforce-TelemFFB/blob/48b51e8e30aa58f84a549c4d362c806831b98294/telemffb/xml/match.py) used a disposable copy of the local XML. It selected the exact entry and preserved the older aircraft's match. Peak calculated centered-grip residuals relative to the fitted model were 0.0000484 of pitch travel and 0.028284 of roll travel. The installed TelemFFB build may differ from upstream.
## Field Edition 1.18 response

The 46 samples in `SR20FE_118b/control` spanned 129.37 to 129.62 KIAS. All six scripted pulse signs and the five surface relationships matched the fitted model to within 0.000001°. The paired changes in pitch, roll and yaw rates were +6.50 / −12.60, +3.38 / −7.50 and +2.06 / −4.68 °/s. The second pulse in each pair started during recovery from the first.

Two additional fresh flights kept the yoke input at zero. A +0.10 pitch trim step from −0.017 moved both elevators 1.5895° up in the sample, and a −0.10 step moved both 1.05° down. Pitch rate changed by +4.21 and −2.83 °/s over 0.381 and 0.362 s. Airspeed drift stayed below 0.07 kt. The recorder verified trim and axis restoration. The unequal surface responses follow the model's different up and down trim authority. They cannot determine real grip loads or force-feedback motor gains.
