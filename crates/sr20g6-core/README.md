# sr20g6-core

Models for the Cirrus SR20 G6 Field Edition. Each module takes measured
simulator values and returns numbers: handbook performance, the engine deck,
engine condition, the 28 V electrical network, crew alerts, engine
indications and weight and balance. The crate has no dependencies, never calls
the X-Plane SDK and is `#![forbid(unsafe_code)]`. The
[`sr20g6-field`](../../plugins/sr20g6-field) plugin samples the aircraft,
steps these models and applies the results.

- `book` and `airspeed`: cruise, climb and fuel-flow references and the
  airspeed calibration, read from `book_data`.
- `book_data`: tables generated from `tools/sr20g6/poh/*.csv` and checked in.
  Write it again with
  `python tools/sr20g6/generate.py crates/sr20g6-core/src/book_data.rs`;
  `tools/sr20g6/build.ps1` and `tools/sr20g6/tests/test_generate.py` refuse
  a stale copy.
- `power`: the IO-390 engine deck and its trial calibration values (`Tune`).
- `condition` and `engine_health`: oil, wear, plug fouling, start transients
  and the oil-driven propeller governor.
- `elec`: breaker, fuse and bus tables in `mod.rs`; the network solver in
  `model.rs` and `network.rs`.
- `alerts` and `braking`: crew alert conditions and ground-roll braking.
- `eis`: page selection, colours and lean assist; `limits` holds the
  indication bands and `data` the fuel statistics.
- `wb`: the loading calculator (`model`), its editor (`editor`) and the
  destination fuel estimate (`route`).
- `num`: NaN-aware comparisons with a fixed operand order.

The aircraft docs in [`tools/sr20g6`](../../tools/sr20g6/README.md) give the
handbook references and the estimates behind each model.

~~~powershell
cargo test -p sr20g6-core
cargo test -p sr20g6-core -- --ignored   # the long electrical sweep
~~~

Tests sit in a `tests.rs` beside each module.
