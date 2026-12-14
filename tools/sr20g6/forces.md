# VPforce Rhino and TelemFFB v3

The optional **Field Edition spring trim** profile follows pitch and roll trim on the joystick. It matches only `^Cirrus SR20 G6 Field Edition$` in X-Plane. This keeps another SR20's measured trim curve separate. [TelemFFB gives an exact name priority](https://docs.vpforce.eu/telemffb/aircraft-profiles/) over a general pattern such as `Cirrus SR20.*`.

The [G6 handbook describes pitch](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=232) and [roll](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=235) as mechanically linked controls with electrically repositioned spring cartridges. TelemFFB's [Dynamic + Spring Centered mode](https://docs.vpforce.eu/telemffb/msfs-xp-axis-spring/) supplies the base spring and airspeed-dependent resistance. The profile inherits the device force limits, axis scales and spring gains from the user's defaults. Setting both base gains to maximum can leave no range for speed-related changes.

The handbook does not give a grip force versus displacement curve. Resistance in newtons, friction, breakout force, stick throw and damping remain hardware dependent. A pivoting stick cannot reproduce the sliding pitch mechanism of the Cirrus side yoke. No physical stick movements or bench force measurements are part of the checks below.

## Replay pilot response offline

The [response auditor](forces/audit_response.py) reads a completed [control card](controls.md) and prints JSON. Both audit modes work offline without opening the device, installed profile or simulator. Run from the repository root.

```powershell
$audit = 'tools/sr20g6/forces/audit_response.py'
python -B $audit trace '<recording directory>/controls.json'
python -B tools/sr20g6/forces/test_audit_response.py
```

The trace check recomputes each pulse from the raw samples, including the previous pulse's terminal rate when the input reverses. It checks the Field Edition aircraft, active plugin, joystick ownership, disengaged servos, clean configuration, weight, airspeed, altitude, wind, timing and return to center. It compares both elevators, both ailerons and the 20° rudder model against every post-entry input. It rejects missing phases, cross-axis inputs, nonfinite samples and reversed or absent rate changes. The 0.01° surface tolerance and 0.0001 trim tolerance are software regression thresholds. The card uses the fitted roll bias and pitch trim −0.017 discussed below.

| Archived card | Field version | Samples after entry | KIAS range | Rate changes with expected sign |
| --- | ---: | ---: | ---: | ---: |
| SR20FE_test04/controls | 1.00 | 46 | 120.37–131.60 | 6/6 |
| SR20FE_test05/controls | 1.00 | 50 | 120.00–131.60 | 6/6 |
| SR20FE_113/control | 1.13 | 46 | 129.37–129.64 | 6/6 |

All five surfaces agreed within 0.000001° of the fitted relationship across those records. At ±10% command in 1.13 the measured changes in body rate were +6.30 and −11.17°/s in pitch, +3.33 and −7.58°/s in roll, and +2.10 and −5.09°/s in yaw. The pulses lasted 0.240–0.289 seconds. Because the second input reverses an existing rate, the two changes do not directly measure directional asymmetry. These are historical X-Plane observations. They establish neither current-build response nor real G6 handling.

## Compare recorded grip forces

No measured G6 or Rhino force sweeps were available for this review. The following procedure accepts existing calibrated data. It does not command a motor or select gains.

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

Both rows fit the surface model `d = u + (1 − abs(u)) t`, where `u` is simulator axis input. Elevator angle is `−25 d` for positive displacement and `−15 d` for negative displacement. Left aileron angle is `12.5 d`. The roll bias of +0.010 was inferred from the centered aileron. The model extrapolates this local relationship to full trim. Pitch response away from a centered grip, airspeed-dependent effects, actuator dynamics and the trim endpoints need further measurement.

TelemFFB [subtracts an offset from the physical stick](https://github.com/walmis/VPforce-TelemFFB/blob/48b51e8e30aa58f84a549c4d362c806831b98294/telemffb/sim/msfs_xp/MsfsXpFlightControlsMixIn.py#L794-L865). Solving for zero surface displacement when the grip is held at center gives offset `t / (1 + abs(t))`. Positive trim shifts spring center in the positive direction. At rest, subtracting the offset cancels the grip movement, so the simulator still applies its native trim once.

* Pitch uses 101 evenly spaced trim values, one speed-independent curve, zero anchor and unity spring travel. At full trim the offsets are −0.4118 forward and +0.4048 aft.
* Roll accepts a single linear gain. The installed physical gain `0.3434348` minimizes the largest predicted centered-grip residual across the full range by equalizing the interior and endpoint errors. Virtual gain zero subtracts that entire offset. The maximum residual is about 0.354° of aileron.

The offline test evaluates 2,001 trim commands on each axis, compares the six control observations, verifies model isolation, and exercises backup, repeat installation, conflict refusal and restoration. A separate check against the [upstream parser and interpolation](https://github.com/walmis/VPforce-TelemFFB/blob/48b51e8e30aa58f84a549c4d362c806831b98294/telemffb/utils/_math.py) and [matcher](https://github.com/walmis/VPforce-TelemFFB/blob/48b51e8e30aa58f84a549c4d362c806831b98294/telemffb/xml/match.py) used a disposable copy of the local XML. It selected the exact entry and preserved the older aircraft's match. Peak calculated centered-grip residuals relative to the fitted model were 0.0000484 of pitch travel and 0.028284 of roll travel. The installed TelemFFB build may differ from upstream.
## Field Edition 1.18 response

The 46 samples in `SR20FE_118b/control` spanned 129.37 to 129.62 KIAS. All six scripted pulse signs and the five surface relationships matched the fitted model to within 0.000001°. The paired changes in pitch, roll and yaw rates were +6.50 / −12.60, +3.38 / −7.50 and +2.06 / −4.68 °/s. The second pulse in each pair started during recovery from the first.

Two additional fresh flights kept the yoke input at zero. A +0.10 pitch trim step from −0.017 moved both elevators 1.5895° up in the sample, and a −0.10 step moved both 1.05° down. Pitch rate changed by +4.21 and −2.83 °/s over 0.381 and 0.362 s. Airspeed drift stayed below 0.07 kt. The recorder verified trim and axis restoration. The unequal surface responses follow the model's different up and down trim authority. They cannot determine real grip loads or force-feedback motor gains.
