# Reading the SR20 G6 performance references

The plugin compares simulated conditions with [Cirrus SR20 handbook data](poh/README.md). It never drives speed, climb, mixture, throttle or instrument values from these tables. All results are for simulator testing only.

## Cruise

The reference assumes **2,600 lb**, zero wind, fairings installed, air conditioning off and no enhanced vision pod. Its power percentage is the handbook value at the specified mixture. The aircraft's measured shaft power and fuel flow can differ.

* Use measured pressure altitude from 2,000 to 14,000 ft. Subtract the handbook standard temperature, `15 − 0.00198 × altitude_ft`, from actual OAT. The table spans ISA −30°C through ISA +30°C.
* Select the 2,500 or 2,700 RPM table within ±25 RPM. The 2,700 RPM table has only the full-throttle point. The 2,500 RPM table steps down in 1.1 inHg increments from the same maximum manifold pressure.
* Linearly interpolate maximum MAP between altitude rows. Index by the drop from that value, so a halfway point between 27.1 inHg at 2,000 ft and 25.2 inHg at 4,000 ft corresponds to 26.15 inHg at 3,000 ft. Allow half a displayed increment (0.05 inHg) at a boundary and use the endpoint value. Both bounding altitude rows must support the requested MAP step.
* Linearly interpolate between adjacent temperature columns, then between supported MAP steps and finally between altitude rows. Cruise above 85% power is discouraged in the handbook.
* The handbook changes mixture technique above 75% power. If a lookup spans that boundary, `flow_valid` is false and `gph` is an unavailable sentinel of zero. The interpolated speed and power remain approximate references. At an exact table point the published flow is available.

## Climb

Select the 0%, 50% or 100% flap table within half a percentage point. Each assumes full throttle and the top of the fuel-flow green arc. The clean table reaches 14,000 ft. Takeoff and balked landing tables reach 10,000 ft. Each starts at sea level. The 100% flap table uses 78 KIAS.

Linearly interpolate between 2,600 and 3,150 lb and adjacent pressure altitudes. Use the numeric OAT columns from −20°C to 50°C with the additional standard-day column placed at the actual altitude's ISA temperature. Interpolate between the two temperatures surrounding the observed OAT. Keep negative rates where printed. A reference outside its envelope has `valid == false`.

The separate maximum-power fuel flow uses only the five published **ISA** points between sea level and 16,000 ft, linearly interpolated by pressure altitude. Zero signifies an unavailable reference. These points cannot predict the dynamic green arc under nonstandard conditions.

## Verification

`generate.py` checks that all expected coordinates in the three performance tables and two [airspeed calibration tables](airspeed.md) are present exactly once. It writes the values into the checked-in [`book_data.rs`](../../crates/sr20g6-core/src/book_data.rs) (`python tools/sr20g6/generate.py crates/sr20g6-core/src/book_data.rs`), and `build.ps1` refuses a stale copy. The performance test in [`book/tests.rs`](../../crates/sr20g6-core/src/book/tests.rs) checks all 389 cruise, climb and fuel-flow cells, independent numerical examples, unsupported combinations and nonfinite inputs. Passing these checks establishes lookup behavior. Establishing flight performance requires stabilized simulator observations at the matching configuration, mass, mixture and atmosphere.
