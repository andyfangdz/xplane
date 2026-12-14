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

The plugin uses X-Plane's `override_ias` interface. It leaves the underlying flight dynamics alone and yields to another owner. It also releases the instruments for pitot or static icing, blocked sources, an air-data computer or airspeed failure, extreme air-data inputs, pause, replay or plugin disable. Existing faults remain under simulator control. The stall tests compare indicated readings and independently computed calibrated speed. The raw simulator indicated and cockpit calibrated values can differ from the pressure-derived result at high angle of attack.

### Deployed parachute

During an airborne deployment with healthy instruments, flow at or beyond 25° angle of attack or 20° sideslip switches to a simple forward pitot estimate. The velocity term is `max(0, TAS × cos(alpha) × cos(beta))`. The plugin converts that component to impact pressure without applying a forward-flight installation correction. This prevents negative indicated speeds under the canopy. A low or zero reading cannot measure descent rate. The model is an estimate outside the calibrated range. The `sr20g6/field/caps_axial_pitot` flag identifies those samples. Sensor failure, icing, ownership and replay checks still take priority.

## Tests

`build.ps1` checks that both generated tables in `book_data.rs` are current and runs [`airspeed/tests.rs`](../../crates/sr20g6-core/src/airspeed/tests.rs). The test checks all 65 published cells against independently transcribed columns, slope continuity, bounded correction between stations and monotonic indication at 101 flap positions from 0.1 to 250 KCAS. The tests cover numerical behavior only. Validate instrument readback, failed sensors and override release in the simulator separately.
