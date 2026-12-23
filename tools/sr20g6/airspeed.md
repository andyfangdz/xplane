# SR20 G6 indicated airspeed

`sr20::indicated_kias(kcas, flaps_ratio, alternate_static)` takes calibrated airspeed in knots and actual flap deployment from 0 to 1. The default is the normal static source. Its return value is a simulated instrument indication in knots. The calculation does not affect aerodynamic forces, the stall break, groundspeed or true airspeed.

## Handbook sources

The [Cirrus SR20 POH P/N 11934-005, Reissue A](poh/README.md) gives KCAS for each KIAS row. The lookup inverts each flap column. Both charts assume zero instrument error and the lesser of level-flight and maximum continuous power.

| Source | Flaps up | 50% | Full | Data |
| --- | ---: | ---: | ---: | --- |
| [Normal, 5-11](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=187) | 57–203 KCAS | 56–149 KCAS | 57–111 KCAS | [31 cells](poh/airspeed.csv) |
| [Alternate, 5-12](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=188) | 61–198 KCAS | 58–155 KCAS | 54–110 KCAS | [34 cells](poh/airspeed_alternate.csv) |

The alternate chart assumes the heater, defroster and vents are on. Its separate lookup is appropriate only for an input free of existing alternate-source bias. A simulator adapter should avoid counting that bias twice. These calibration ranges do not define the aircraft's operating limits.

## Interpolation and extensions

Each point supplies installation error `E = KIAS − KCAS`. At 68 KCAS with flaps up, the normal-source chart gives 70 KIAS. At 163 KCAS the indication is 160 KIAS. The correction therefore changes sign over the envelope.

Between KCAS stations, cubic Hermite interpolation of the **error** preserves the shape of each column. Tangents use the interval-weighted harmonic mean of neighboring secants. They are zero where secants change sign, on flat portions and at both ends. Intermediate flap positions linearly blend the errors from adjacent detents at the same KCAS. This avoids abrupt instrument movement when the flaps move.

Below the first point, multiply its error by `u² (3 − 2u)`, with `u = KCAS / first_KCAS`. A stationary aircraft therefore shows zero and the correction joins the chart smoothly. Above the last point, continue with its fixed error in knots. These extensions and intermediate flap positions are simulation approximations. The function passes negative, invalid or nonfinite inputs through without correction. The runtime adapter owns sensor validation and override release.

The [stall table on 5-17](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=193) describes a separate idle-power test and cautions about indicated speed at the break. Use its published IAS and CAS pairs when evaluating stalls. The level-flight chart alone cannot establish stall accuracy.

## X-Plane integration

The flight loop computes subsonic impact pressure from true airspeed, local speed of sound and static pressure, then converts it to KCAS at standard sea level. This separates aerodynamic speed from the installation error. The pilot, copilot and standby IAS gauges use the same model. Actual flap position blends the three flap curves, and the alternate static selector blends the two charts. The alternate-air table assumes the handbook ventilation configuration. The model cannot reproduce other cabin pressure conditions.

The plugin uses X-Plane's `override_ias` interface. It leaves the underlying flight dynamics alone and yields to another owner. It releases the instruments for pitot or static icing, blockage of the active source, an air-data computer or airspeed failure, extreme air-data inputs, replay or plugin disable. Since 1.24, an already active flight holds the last indication and ownership through pause. The [static source exercise](static_card.py) and [lifecycle check](lifecycle.py) use the same rule. The [alternate source](#primary-static-blockage-with-the-alternate-source-selected) is the only exception to yielding on blockage. The stall tests compare indicated readings and independently computed calibrated speed. The raw simulator indicated and cockpit calibrated values can differ from the pressure-derived result at high angle of attack.

### Deployed parachute

During an airborne deployment with healthy instruments, flow at or beyond 25° angle of attack or 20° sideslip switches to a simple forward pitot estimate. The velocity term is `max(0, TAS × cos(alpha) × cos(beta))`. The plugin converts that component to impact pressure without applying a forward-flight installation correction. This prevents negative indicated speeds under the canopy. A low or zero reading cannot measure descent rate. The model is an estimate outside the calibrated range. The `sr20g6/field/caps_axial_pitot` flag identifies those samples. Sensor failure, icing, ownership and replay checks still take priority.

## Tests

`build.ps1` checks that both generated tables in `book_data.rs` are current and runs [`airspeed/tests.rs`](../../crates/sr20g6-core/src/airspeed/tests.rs). The test checks all 65 published cells against independently transcribed columns, slope continuity, bounded correction between stations and monotonic indication at 101 flap positions from 0.1 to 250 KCAS. The tests cover numerical behavior only. Validate instrument readback, failed sensors and override release in the simulator separately.

## Primary static blockage with the alternate source selected

The alternate static selector selects which handbook curve to use.
[POH 3A-17](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=111)
and [7-67](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=261)
describe the alternate cabin source. The Field calibration assumes
the ventilation conditions in the section 5 chart.

Through the [1.38K trial](../../docs/sr20g6/verification-1.38.md#climbing-and-descending-with-a-blocked-static-source-on-k),
any active static blockage gave all three airspeed indications
to X-Plane, even after alternate selection. On **1.38L** only a
fully selected cabin source bypasses a single external blockage
(`rel_static = 6`). The active failure indication stays set. The
plugin still yields with a partially selected source, a static
error, another blocked source, a pitot, indicator or ADC failure,
icing, replay or an occupied IAS override. This exception affects
only the existing airspeed calibration. X-Plane retains control of
all altimeter and vertical speed indications.

The [motion pilot](static_motion.py) requires a separate Field
trial and the same dedicated harness used for the other maneuvers.
Use `--direction climb` and `--direction descent` once each with
`--reference` and once without. For L add
`--calibrated-alternate` to all four commands. Two additional
blocked flights with `--cycle-source` test closing and reopening
the alternate before repair. The pilot changes pitch and power
using calculated KCAS and local vertical motion, leaving the
indicated instruments out of the control loop. Save the
`static-motion.json` files. After the simulator has quit, run
`python tools/sr20g6/static_motion.py review` with their paths to
check timing, input restoration, achieved flight conditions and
readback. Review the logged aircraft path and installed hashes
separately.

## Level altitude comparison

[altitude_source.py](altitude_source.py) uses the same guarded
pilot and a separate trial. It flies clean at 112 KCAS. Request
`--weight 3150` once each with `--cg fwd` and `--cg aft`. Use
`--weight 2600 --cg fwd` for a lighter comparison. Each flight
selects the alternate twice with the primary source clear. Keep
all the `altitude-source.json` files for
`python tools/sr20g6/altitude_source.py review`.

The test records the PFD, right and standby readings, the barometer
settings and the cabin controls. For each gauge it subtracts
pressure altitude and then compares the final four seconds of
each alternate interval with the average of the normal intervals
on either side. This removes a fixed bias. The peak magnitude
of each vertical speed indication includes the switch transient.

The diagnostic interpolates a subset of [POH 11934-005 Reissue A,
5-13 to 5-16](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=159)
at the measured density altitude and the relevant indicated speed
on **each** source. It compares the difference in the two corrections
for the PFD and for the standby. No chart is assigned to the
right-hand gauge. The normal charts specify 3,150 lb. The
alternate charts assume heat, defrost and vents on. The test
leaves those controls alone and cannot establish equivalent
cabin pressure. The chart comparison is conditional and has
no pass threshold.

On T, `altitude_cabin.py` repeats this pilot with one of two verified
[panel settings](avionics.md#cabin-panel-in-138t). `--ventilation ram`
uses the panel position, blower off and full cool. `--ventilation heated`
uses speed 3, full heat and shared windshield, floor and panel air.
Both keep A/C and recirculation off. The replay checks every knob and
valve sample and verifies that the starting positions were restored.
These profiles test the indications against matched settings. The
actual pressure difference between inside and outside remains unknown.

For the [paired simulator results](../../docs/sr20g6/verification-1.38.md#heat-and-alternate-static-on-t)
compare each alternate hold against the average of the surrounding
primary holds. Track the difference between the two altimeters
separately. Adding a book value to the standby display alone reverses
their expected order on alternate in these conditions. Leave that
indication, the primary altitude and all barometers under native control.
