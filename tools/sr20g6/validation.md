# SR20 G6 Field Edition 1.13 flight checks

See the [current trial guide](README.md#identifying-the-138-trial) for 1.38. The [1.18 study guide and verification record](study-1.18.md) and the 1.13 results below are historical comparisons.

See the [1.16 weight and balance checks](weight-balance.md#simulator-checks)
and [1.14 engine instrument checks](eis.md#simulator-checks) for the MFD
tests. The 1.13 results below describe the existing flight model.

**Simulator use only.** These are observations in X-Plane 12.4.5-b1, build 124507, Windows x64. They apply to the tested conditions. Use the [handbook source index](poh/README.md) for the reference tables. The [1.00 report](validation-1.00.md) records earlier experiments and limitations.

## What changed

The [airframe](airframe.md) and [exterior](geometry.md) now agree at the 7.26 ft wheelbase, 9.10 ft track and 74 in propeller diameter. The simulator uses aircraft-local lift curves, a flap-dependent stall warning threshold, revised propeller stops, tuned idle ratios and a corrected fuel-consumption map. The [instrument model](airspeed.md) implements normal and alternate static installation errors. The [MFD](eis.md) has separate four-cylinder layouts on the map and ENGINE pages, with a selectable leaning aid.

The short-field trials use calm dry conditions on KCDW runway 22 at 3,150 lb. The distance reference is interpolated for the observed temperature and pressure altitude. Minor terrain gradients remain. An automated pilot applies simulated stick, pedals and power. The plugin does not prescribe motion, add corrective forces, move the pilot axes or force the aircraft to a target speed. The results depend on pilot technique.

## Ground checks

| Event | Measured | POH at measured conditions | Deviation |
| --- | ---: | ---: | ---: |
| Mean takeoff roll, three trials | 1,568 ft | 1,710 ft | −8.3% |
| Mean takeoff distance to 50 ft | 2,382 ft | 2,566 ft | −7.2% |
| Landing roll, one trial | 821 ft | 857 ft | −4.3% |
| Landing distance from 50 ft | 2,589 ft | 2,644 ft | −2.1% |

Each [takeoff](takeoff.md) met the ±10% distance and ±3 kt speed limits. At 178 ft pressure altitude and 14.65°C, the engine held 2,700 rpm and approximately 20.08 US gal/h before release. The pilot began rotation at 71 KIAS with half flaps. Actual liftoff ranged from 75.61 to 75.69 KIAS, with 80.15–80.16 KIAS at 50 ft. Ground rolls were 1,569, 1,570 and 1,566 ft. Corresponding totals were 2,383, 2,383 and 2,382 ft. The mean bias remains large enough to matter in practice. The tests do not establish performance on a different surface or with another pilot.

The [landing](landing.md) crossed 50 ft at 78.09 KIAS on a −3.11° path with full flaps. First contact was at 62.41 KIAS and 6.31° nose up. The test pilot used 13% nominal pedal travel with directional corrections. This pressure was chosen during calibration. Maximum braking was not tested. Distances use the actual stopping point, with no credit taken for slope.

After returning from full power in the dedicated [idle check](airframe.md), the mean was 734 rpm with a range of 728–745 rpm, inside the handbook’s 700–750 rpm range. The average oil temperature was 126°F. A six-point calibration sweep of the earlier propeller showed 2,394 rpm at the donor-derived fine limit and governing at 2,700 rpm by 6.8°. The new fine limit is 6.5° in the simulator's blade datum.

## Climb and cruise

The [flight cards](trial.md) compare performance at the measured pressure altitude and temperature. The climb points use 3,150 lb, full throttle and flight level change. Cruise uses 2,600 lb, heading and altitude hold. Each row uses 15 observations with fixed levers after stabilization. Fuel flow is a mixture setup condition. The simulator computes shaft power and flight performance. The rightmost columns use ft/min for climb and KTAS for cruise. Power is percent of 215 hp. Differences use unrounded means.

| Test | PA, ft | KIAS | RPM | inHg | GPH | Power / POH | Measured / POH | Difference |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Climb | 2,239 | 95.8 | 2,700 | 26.77 | 18.81 | — | 732 / 736 | -4 |
| Climb | 8,053 | 93.9 | 2,700 | 21.55 | 16.13 | — | 415 / 405 | +10 |
| Cruise | 6,001 | 130.3 | 2,500 | 22.35 | 11.07 | 66.59 / 66.23 | 144.55 / 144.19 | +0.36 |
| Cruise | 4,001 | 129.0 | 2,500 | 21.92 | 10.66 | 63.37 / 63.07 | 138.86 / 138.07 | +0.79 |

The predefined comparison limits are ±75 ft/min for climb, ±3 KTAS for cruise and ±1.5 percentage points of rated power for cruise. The independent shaft-power check was added after the previous version matched cruise speed with a 2.6–2.8 percentage point power deficit.

## Idle-power stalls

The [stall cards](stalls.md) use 3,150 lb, wings level, a slow deceleration in a shallow descent and a measured aerodynamic break. The POH cautions that IAS can be inaccurate at the stall. The calibrated speed column uses independently computed subsonic air data. A warning lead measures the reduction in indicated speed from the first warning to the break. One observation per cell cannot establish repeatability.

| CG, FS in | Flaps | KIAS / POH | KCAS / POH | Δ KCAS | Warning lead, kt | Decel, kt/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 148.10 | 0% | 70.83 / 71 | 68.93 / 69 | -0.07 | 6.93 | 1.02 |
| 148.10 | 50% | 64.07 / 64 | 60.55 / 61 | -0.45 | 5.74 | 0.94 |
| 148.10 | 100% | 62.13 / 60 | 59.40 / 57 | +2.40 | 4.69 | 1.11 |
| 141.10 | 0% | No break / 71 | No break / 69 | — | — | — |
| 141.10 | 50% | 64.92 / 67 | 61.59 / 64 | -2.41 | 6.07 | 0.95 |
| 141.10 | 100% | 62.69 / 62 | 60.13 / 60 | +0.13 | 5.21 | 1.14 |

The forward point uses the [separate ballast fixture](stalls.md) in session `SR20FE_113f`. The standard empty weight and passenger stations cannot reach this CG at gross weight. Only the front station arm differed in the test ACF. The simulator reported FS 141.10 without a CG override. This artificial distribution can affect pitch inertia and must not be treated as a loadable cabin option. It is absent from the release.

With pilot travel initially limited to 92%, the clean and half-flap forward tests reached the input stop without a break. The forward runs in the table allow full pilot travel. In the clean repeat the aircraft reached 72.26 KIAS and 70.53 KCAS at full aft stick, descending at 751 ft/min with no main-wing separation. This is the minimum recorded speed. It does not verify the clean forward stall. In the five measured cases, absolute differences were at most 2.42 KCAS. The warning led by 4.69 to 6.93 indicated knots.

## Controls, maintenance and displays

* The [control test](controls.md) used the actual plugin in a fresh air start with the autopilot disconnected. At ±10% pilot inputs the elevator changed −2.41° / +1.48°, left aileron +1.24° / −1.26° and rudder +2.00° / −2.00°. End rates for the positive and negative pulses were +6.10 / −5.08°/s pitch, +4.43 / −3.15°/s roll and +3.30 / −1.80°/s yaw. Pilot inputs and control ownership were restored.
* A pause, resume, disable and re-enable check verified the throttle, blade pitch and IAS overrides, fuel coefficients, unchanged levers and continued autopilot engagement. At rest, actual gear data confirmed 2.212848 m wheelbase and 2.773680 m track. Oil increased from 6.989 to 7 qt without moving the two clocks. The cold start check verified pump operation, flap angles and indicator lights at all three positions.
* Cockpit captures show the map strip, ENGINE page, ASSIST selection, pop-out and maintenance log. Switching to the native gauges and back restored the custom instruments. Four exterior views in the separate forward session show the final mesh. The last visual revision raises the added 93 mm tips and light origins by about 1.3 mm, with no change to the flight model.

## Test records

Local records are in `Output/performance-tests` under the simulator root. Session `SR20FE_113` contains takeoffs `to1` through `to3`, landing `la1`, `idle`, `aft`, `low`, `high`, `normal`, `economy`, `state`, `control`, `park` and `live`. Session `SR20FE_113f` retains the two limited-travel attempts and the `clean`, `half2` and `full` full-travel traces, plus the parked visual check. Calibration attempts and rejections are retained in the earlier 1.10–1.12 sessions.

All five sessions for this revision ended cleanly and passed protected-state checks. Each restoration verified the 125 preference files and 235 scenery entries, including 79 links. No Field Edition load, OBJ, airfoil or sound errors were found. The logs retain unrelated startup messages from SAM and XJet. The 1.13 build passed 88 synthetic plugin assertions, 60 Python tests, four additional profile tests and the C++ model checks. The release uses the tested stock-station ACF and plugin, the final exterior and regenerated selector images. Test oil levels and engine hours are excluded.

## Limits of the evidence

* This is an independent simulation. It retains Laminar's X1000 navigation, autopilot and FMOD audio. The custom engine instruments do not reproduce all Perspective+ software, timed alerts, reversionary behavior or electrical pages. Oxygen pressure, airframe contours and small hardware retain donor approximations.
* Engine wear, deposits and service effects are estimates. See [condition](condition.md). The numbers above describe an undamaged model near ISA, with wheel fairings. Hot and high operations, high-power cruise, icing, crosswinds, turns at the stall, maximum braking and unpaved surfaces have no validated performance claim here.
* The [VPforce profile](forces.md) derives trim compensation from simulated deflections. It retains the configured force limits. No motor was driven for this test. Grip forces, breakout, travel, damping and real-aircraft feel require separate physical measurements.

## 1.24 airframe checks

Scripted cards on trial copies and the merged 1.24 build; no hand flying. Details and acceptance in the linked guides.

* Take-off ([takeoff](takeoff.md)): 3,150 lb at 0, 15, 20 and 40 °C within 5% roll and 7% total (−2.9% to +2.0% roll); 2,600 lb at or just past the limit (acceleration 4.5 to 7% long). Pressure-altitude rows not flown: the simulator ignored pressure changes.
* Maximum-braking landing ([landing](landing.md)): 0, 15 and 30 °C within 5% roll (+0.8% to +3.1%) and 7% total.
* Stalls ([stalls](stalls.md)): power-off breaks within 1 KCAS clean and at 50%, +2.4 KCAS at full flaps; warning 5.5 to 8.7 kt; one clean card dropped a wing 22° with controls fixed (its repeat 3°).
* Glide ([trial](trial.md)): windmilling 8.91:1 at 100 KIAS against about 9:1; idle 9.00:1 at 100 KIAS and 9.59:1 at 89 KIAS after the idle drag correction, with no handbook figure to compare.
* Climb and cruise regression ([matrix](matrix.md)): nine cards unchanged from 1.20.
* Roll, sideslip and flap/go-around trim: [controls](controls.md).
