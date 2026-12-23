# SR20 G6 Field Edition · 1.38 validation

This is a simulator development record. The main installation remains on 1.27. The reference for this series is [1.37G](touchdown-1.37.md). That installation is frozen. The trials through V retain the gear, aerodynamic coefficients and control travel. The [Y and Z rebound trials](verification-1.38.md#right-main-return-at-newark-on-k) and the [U recovery trial](verification-1.38.md#newark-return-on-z-and-recovery-time-on-u) follow failed takeoffs on K. The eight changes in the aircraft file shared by H, J, K, L, R, S, T, V, Y, Z and U cover pitch trim timing, three [exterior light loads and two idle ratios](../../tools/sr20g6/airframe.md#idle-with-electrical-load-in-138) and two [native governor settings](#separating-engine-losses-and-governor-demand).

See the [candidate results](results-1.38.md) for the comparisons with 1.38.

## Reference build

The unmodified 1.37G trial used X-Plane 12.4.5 build 124507, two flight models per frame and the normal-speed hidden harness without sound or a physical joystick. Check the aircraft and plugin SHA-256 values of both builds before comparison.

| Component | SHA-256 |
| --- | --- |
| 1.37G aircraft | `ed83e41e7de0c38b9374dbf49555da75bcfdf03272539dbf2a9df5c8de04aa54` |
| 1.37G plugin | `9b966886e4a166a11d56b9054f32829845a88209f2e50c724a0dbf01bd84fbe6` |
| 1.38A and B aircraft | `a50e5f131f7ee98514a7c90c37fb807764ba3076751e99319056d6770912ad54` |
| 1.38C, H, J, K, L, R, S, T, V, Y, Z and U aircraft | `6216e72c56801510d89343be30e41c3a8d8cd9edaa893928a15a82430ff2e868` |
| 1.38A, B, C and H plugin | `57c79448778a31f05a8eef2ee84437544cb6afe1cb87e906c51707078a6a973d` |
| 1.38J plugin | `30abadb1fc35e5b76f19d4a16db29b92c056a4b8e1b0ecef9ce466cf928309ef` |
| 1.38K plugin | `30e4e0bbf01c9a181ebb6c10352397ef8999c578d9cf28febadeaffda724accf` |
| 1.38L plugin | `ad46d518ac7f67c3fc1a581ee8b01eb8dbcc6558802c2e8aa5ca52f747f5490c` |
| 1.38R plugin | `4be024ebd1ae8ca02fc73c81e445490ca1481115fbeaa9a55d455c935187ca95` |
| 1.38S plugin | `6bac8bf609fe88b356bc742f2f9c04873c10c2c0035cf01e54baa35bbd70faae` |
| 1.38T plugin | `f4670692c518562798c830613272cccf2cea50a3c6ea46a62cd8a1d9b26638c1` |
| 1.38V plugin | `ffd42390a2b9ae94e738fd6a8fdd673127852d95029f4e1393d107c1549051a4` |
| 1.38Y plugin | `074d00e70f9cb786e090ddb35f2a1a5d390061dd6c11039a71aa9e7391c364d9` |
| 1.38Z plugin | `696528167a287611f360320dc55c333f6ffe58a8690729d573dfa1e793b9ee82` |
| 1.38U plugin | `164ce7044484d8343299e3090d1638edf68d1b1a6cf19172f41399bd290e5d83` |

U has flight manifest `7eaa7675dfd15d92d64a31e6a3c8400d897deeaadf22c6214930379d90821454`. Use the [current ±10% distance criteria](verification-1.38.md#runway-distance-policy) for new runs and replays. Historical numbers retain their recorded limits.

The compiled reference passed its plugin contract and 114/114 headless scenarios. In a separate simulated discharge it initially reported 83.74 minutes at 2.94 A and stopped feeding the essential bus 4,682–4,683 s after the first sample. The last essential voltage was 11.00 V. See the [new reserve model and assumptions](../../tools/sr20g6/electrics.md#bat-2-calibration-in-138) for the comparison.

The 1.38B trial retains the 1.38A plugin and aircraft file. Of the
203 installed files, only the cockpit object and a copy of the
test guide changed between A and B. The object gained one diffuse
texture declaration for the [standby display](results-1.38.md#standby-display).
Both builds share the existing black texture. The manifest also
records updates to the builder, test cards and unit tests. Check the
trial folder as well as the numeric version. Each reports 138.

The 1.38C trial uses the same plugin and cockpit as B. Both idle
ratios went from 1.326 to 1.316 after two [checklist misses](results-1.38.md#electrical-load-and-idle-speed).
Select the package by its manifest and aircraft path. Test queue names
identify a session and may retain the letter used during planning.

The 1.38H trial keeps C's aircraft file, cockpit and plugin.
The exterior object changed to [switch the downward lamps off](results-1.38.md#breakers-and-wing-lighting).
The only other change among 203 package files is the electrical
guide. The tested H manifest SHA-256 is
`c37e6b7f3bbfe9ef30db821f8a11e6021c7c41ed96ee319c73090188c4f3f9ef`.
The manifest covers the tools available at build time. Later
offline analysis tools can differ.

The J package changes the [startup ownership logic](results-1.38.md#governor-ownership-at-idle-on-j).
The only runtime file that differs from H is the Field plugin.
Five guides also changed. The J manifest covers 203 aircraft files
and 384 source files. Its SHA-256 is
`1dec159bac22bb2ebfd0a437473d9fb8a07204db5318b667f10a79d69d1cb146`.
The aircraft, cockpit, exterior, control mappings and propeller
limits match H. The executable passed the plugin contract and
146 headless scenarios. The three Rust packages passed 294 tests.
A separate release run of the long electrical sweep also passed.
With J selected, the aircraft tools passed 564 tests and the force
profile tools passed 12. The G1000 run passed 18 unit tests and
three documentation tests. Two more tests passed against the
installed font. The C182 and DA40 aircraft frame renders were
excluded. These results cover the readers and pilots through the
[lower transition comparison](recorded-1.38.md#lower-descent-and-power-application).
They do not add simulator flights to the count. The tool changes
after packaging leave the recorded J package hashes unchanged.

The K plugin revises the [fuel map limit](../../tools/sr20g6/airframe.md#fuel-map-limit-in-138k)
following a [mixture reversal on J](verification-1.38.md#mixture-response-in-a-full-flap-descent-on-j).
The compiled plugin passed the 11 contract checks and 150 host scenarios,
including four new low-pressure cases. The three Rust packages passed
297 tests. The [metering example](../../crates/sr20g6-core/examples/metering.rs)
uses the same engine model in a standalone comparison. The aircraft
continues to run without it.

The K manifest covers 203 package files and 395 sources. Its SHA-256 is
`b42e6b71e6113e5fc7dc4c5e92adda676df0ef5bf6c0b496295a10d88e6748fa`.
The only changes from J in the installed files are the plugin and
four guides. The original 1.37G damper, frame integration, brake,
propeller installation and flap source hashes still match. The
separate contact, survey and reversal timing copies add one
observer each and share the K manifest.

With K selected the cockpit inventory counted 272 manipulators
including 47 breakers. All 581 aircraft tool tests and 12 force
profile tests passed. The shared G1000 library passed 18 unit and
three documentation tests, plus two installed-font tests run
separately. The two frame sets for unrelated aircraft were excluded.
The release-mode long electrical sweep passed. The physical stick
remained disconnected from the hidden pilot.

A later run with the same installed package passed all 592 tool
tests. This includes three [mixture comparison](recorded-1.38.md#replaying-the-paired-mixture-checks)
tests, five [meter observation](recorded-1.38.md#checking-the-fuel-scale-on-the-same-frame)
tests and three [governor recovery](verification-1.38.md#checking-return-from-a-coarse-governor-fault)
tests added after the build. Only the fuel probe trials accept
the additional `f` path on the 5° pilot. The profile suite, G1000
unit, documentation and installed-font tests and long electrical
sweep passed again. The package manifest still identifies the
original source snapshot.

The K run with [graph measurements](verification-1.38.md#checking-the-graph-against-the-entered-weights)
and [static source motion](verification-1.38.md#climbing-and-descending-with-a-blocked-static-source-on-k)
passed 601 aircraft tool tests. It also repeated the 12 force tests,
G1000 unit, documentation and installed-font tests and the long
electrical check. Both moving blockages exposed an airspeed
discontinuity when clearing the failure with alternate selected.

The separate L trial changes [airspeed selection](../../tools/sr20g6/airspeed.md#primary-static-blockage-with-the-alternate-source-selected).
On K two new Rust tests and three new compiled
[host scenarios](../../tools/sr20g6/tests/headless_static.py)
reproduced the loss of calibration. All five passed on L. L passed
299 Rust tests, 11 plugin contract checks and 153 host scenarios.
The extra coverage includes the other 13 fault inputs, all six
icing inputs, partial travel, another owner, pause and replay.
K remains the reference for the full systems and flight campaign.

L uses the ordinary `r138l` package without a probe. Its manifest
SHA-256 is
`5bb654fd1b8f30e89bd9882c09914328469af0f6fc93a53c2065acead63805e6`.
The manifest covers 203 installed files and 404 source files. The
Field plugin and three guides differ from K. Both builds use the
same engine model, controls, objects and aircraft file. The offline
suite with L installed passed 603 aircraft tool tests, 12 force
profile tests, 18 G1000 unit tests, three documentation tests,
two installed-font tests and the long electrical sweep. The other
aircraft render sets were excluded.

A later run on the same L package passed all 607 tool tests.
The four additional tests cover the
[joint comparison of RPM drop and elapsed time](recorded-1.38.md#rolling-power-and-sampling-rate).
The cockpit inventory, force profile tests, G1000 unit, documentation
and installed-font tests and long electrical sweep also passed again.
Adding this analysis changed no installed files.

The [paired ground and pressure checks](recorded-1.38.md#two-power-levels-at-the-same-stop)
added 13 offline tests. With L still selected, all 620 tool tests,
12 force profile tests, 18 G1000 unit tests, three documentation
tests, two installed-font tests and the long electrical sweep passed.
The extra pressure readings are optional in the test pilot.
The installed aircraft is unchanged.

Five more tests for [mixture and idle](recorded-1.38.md#mixture-sensitivity-at-the-idle-stop)
brought the same offline run to 625 aircraft tool tests. All passed.
The force, G1000, installed-font and long electrical tests passed again.

R uses the ordinary `r138r` package. Its manifest SHA-256 is
`b6ef1cf3fb23894769cb79697c77638ac5a3b07e1bb9efc73e323c3f82c75115`.
The manifest covers 203 installed files and 417 source files.
Only the Field plugin and EIS guide differ from L. The
[stopped MAP change](verification-1.38.md#stopped-manifold-indication-on-the-separate-r-trial)
does not change the ACF, gear, power or fuel logic. With R installed
the cockpit audit counted 272 manipulators and the test suites
passed 631 aircraft tool tests, 12 force profile tests, 18 G1000
unit tests, three documentation tests, two installed-font tests and
the long electrical sweep. This count excludes unrelated
aircraft frame sets.

S uses the ordinary `r138s` package. Its manifest SHA-256 is
`f8a0914e961e0b8907ed6c43fd63004832a67fa1229c9b1de47bb9e7b3b5c99e`.
All 203 installed files and 423 source files were checked before
dispatch. Only the Field plugin and three guides changed from R.
The [stationary pressure check](verification-1.38.md#stopped-pressure-on-the-separate-s-trial)
differs. The aircraft file is identical to K, L and R. With S selected, the
cockpit inventory found 272 manipulators. All 655 aircraft tool tests,
12 force profile tests, 18 G1000 unit tests, three documentation
tests, two installed-font tests and the long electrical sweep passed.
The DA40 and C182 aircraft frame sets were excluded.

T uses the ordinary `r138t` package. Its manifest SHA-256 is
`9c0af4197f4dbcf96b18efdeacf9824f4aa7106a5801171e73f2fdfc18dbe801`.
The installer checked 203 installed files and 435 sources. The
changes from S are the cockpit click geometry, indicator bindings,
Field plugin and five guides. The installed copy passed 672
aircraft tool tests, 12 profile tests, 18 G1000 unit tests, three
documentation tests, two installed-font checks and the long
electrical sweep. The DA40 and C182 frame sets were excluded.

The T [cabin panel](../../tools/sr20g6/avionics.md#cabin-panel-in-138t)
adds a separate operating check for the blower and cooling circuit
loads. On the first compiled prototype, nine current checks failed
in [one scenario](../../tools/sr20g6/tests/headless_climate.py).
The blower still drew 9.40 A with the air controller breaker open.
The clutch still drew 2.94 A with the condenser breaker open.
The corrected network checks controller power for blower demand
and requires both cooling circuits to operate. The load estimates
are simulation assumptions. The correction passed the same
scenario, all 163 compiled scenarios, the plugin contract, 310 Rust
tests, formatting and Clippy. The separate electrical sweep had
no failed solutions and required at most 41 solver passes.

V uses the ordinary `r138v` package. Its manifest SHA-256 is
`fbd2f10eb91dae06bb21b835ff54c1439421eb14304c50425596d1624156901b`.
The 203 package files correspond to 461 build inputs and an archived
set of 512 source hashes. See the [installation and display
checks](verification-1.38.md#installation-and-display-checks-on-v).
The observer in `q138v` is the same as in the following two trials.

Y uses the ordinary `r138y` package. Its manifest SHA-256 is
`9a5406c7a37102a8f82ddde9ca611fcc5e428f1ba0658ba7ed74088a37208590`.
The checks cover 203 package files and 473 build inputs. The archived
source set has 525 hashes including documentation and observers. The
Field plugin, airframe guide and README are the only package changes
from V. Only the damper and its tests changed among the Rust sources.
The separate `q138y` adds the detailed touchdown observer with SHA-256
`c03fd5b9f238d3bf09409678bc79de326f6d4f815c48423934067209d9e84584`.
With Y selected all 761 aircraft tool tests and 12 force profile
tests passed. See the [compiled tests and replay](verification-1.38.md#reproducing-the-return-before-changing-the-damper).
The unflown Y runway queue matched K and V command by command after substituting
the aircraft path. All three keep the original pilot and distance limits.

Y did not enter the runway series. Two further K returns also
appeared in the compiled Y replays. The Z trial takes its place
with the same 63 commands under a separate aircraft path.

Z uses the ordinary `r138z` package. Its manifest SHA-256 is
`a16e461b71dae612cbf00b73cda627b4ecc0e0a5ffa5913f0b2510b521529e90`.
The checks cover 203 package files, 475 build inputs and 527
archived source hashes. The package changes from V are the
plugin, airframe guide and README. The separate `q138z` adds
the same observer as `q138y`. The [rate correction and compiled
test](verification-1.38.md#further-returns-and-the-z-rate-correction)
leave the original pilot unchanged. With Z selected, all 766
aircraft tool tests and 12 force-profile tests passed. After the
[extended wheel return](verification-1.38.md#extended-wheel-return-at-salt-lake-city)
the updated readers passed 770 aircraft tool tests on the same
package. The reader changes are outside the sealed build.

#### Checking a local trial

With both ordinary trial folders available, run
[`build_comparison.py`](../../tools/sr20g6/build_comparison.py)
from the repository root. The tool reads the packages without loading
the aircraft. Substitute local folder names as needed.

```powershell
python tools/sr20g6/build_comparison.py "$trial/r137g" "$trial/r138k" --plugin-sha256 30e4e0bbf01c9a181ebb6c10352397ef8999c578d9cf28febadeaffda724accf
```

The comparison rehashes the installed files, checks donor and library
identity, and replays eight changes to the original aircraft file. It
requires byte agreement with the candidate after those replacements.
It also compares recorded source hashes for the damper, airframe
adapter, braking, propeller installation and flap model. A source hash
in a manifest cannot prove which code ran in the simulator. The plugin
hash identifies the tested binary. An extra observer fails this check
by design. Simulator-created service state and GTN settings are listed
separately and left untouched. For a saved A or B package use
`--original-idle` to require the six earlier changes instead. A mixed
pair of idle ratios fails both comparisons. On a T build the tool also
reconstructs the six climate indicator bindings from the checked
original object and verifies every byte of the resulting indicator file.

For V, supply both `--extended-loss` and its specific plugin SHA-256.
The default comparison rejects changes to the installation curve.
The extended check requires the exact G and V installation source
hashes in that order. The separate damper, airframe adapter, braking
and flap sources must still match. Their checks also apply to the
extended comparison. Neither option tests the aircraft's response
to power in flight.

For Y, keep `--extended-loss`, use Y’s specific plugin hash and add
`--rebound-y`. This requires the exact G and Y damper hashes in
addition to the same installation change as V. The earlier comparisons
continue to reject any damper change. Verify the ordinary aircraft
first, then check that the observer adds only the approved test plugin.

For Z, use `--extended-loss --rebound-z` and Z’s plugin SHA-256.
The Y and Z checks reject each other’s damper source. The ordinary
aircraft comparison retains the other source and inventory checks.

### Test clock

The pilot uses simulator time. Normal requested rates can still give more simulated seconds than elapsed wall seconds at high frame rates in this setup. A fresh governor exercise covered 2,717.23 m during 50.246 s of flight time, 50.261 s on the simulator running clock and 43.151 s on the wall clock. Integrating the three local velocity components over the same samples reproduced that distance within 0.043% on each simulator clock. Wall time undercounted distance by 14.15%. The [timing check](../../tools/sr20g6/flight_clock.py) rejects a multiplier, pause, reposition, gap, discontinuity, clock divergence or more than 1% distance error. Startup deadlines and session budgets still use wall time.

### Climb, cruise and engine

All 31 [performance points](../../tools/sr20g6/matrix.md) passed the existing checks without temporary settings. Differences below are simulator minus interpolated POH at the measured conditions. Power and speed come from the same 17 flights. The matrix is a regression set. Several points labelled holdout, including the light 6,000 ft flap cases, informed earlier model changes.

| Measurement | Flights | Mean | RMS | Largest absolute difference, signed | Card |
| --- | ---: | ---: | ---: | ---: | --- |
| Speed, KTAS | 17 | −0.22 | 0.81 | −1.39 | `cr06-27-234` |
| Power, percentage points | 17 | −0.10 | 0.44 | −0.84 | `cr06-25-223-isa-30` |
| Climb, ft/min | 14 | +25.7 | 32.0 | +65.9 | `cl10-2600-f0-isa-15` |

The [standard-day extension](../../tools/sr20g6/matrix.md#standard-day-coverage-in-138)
added 51 new points. All passed on 1.37G in three sessions, each with
17 flights. Combined coverage is 48 standard-day cruise points, 28
interior standard-day climb points and six off-standard cases. The
[offline replay](../../tools/sr20g6/matrix_review.py) regenerated all
82 target requests and reproduced the statistics and decisions from
1,230 samples. Nineteen of the 51 cruise cases used a manifold
pressure boundary. The nearest-row rule for altitude applied to
all 51 cruise cases.

| Additional 1.37G measurement | Flights | Mean | RMS | Largest absolute difference, signed | Card |
| --- | ---: | ---: | ---: | ---: | --- |
| Speed, KTAS | 34 | +0.11 | 0.74 | +1.80 | `cr02-25-194` |
| Power, percentage points | 34 | +0.06 | 0.37 | +0.86 | `cr14-27-171` |
| Climb, ft/min | 17 | +25.3 | 30.7 | +57.9 | `cl12-2600-f0` |

A separate 25-point engine series at 6,000 ft sampled five mixture settings at each lever position. The observed branches were 2,700–2,701 RPM at full lever and 2,498–2,500 at the other four positions. The [five recorded SR20 circuits](recorded-1.38.md) supply independent operating points. The engine series is a diagnostic, excluded from the 31 performance results.

The isolated [governor exercise](../../tools/sr20g6/governor_card.py) held 98.1–102.0 KIAS in clean flight. After establishing 72% lever from the entry, each pilot advanced to full, reduced to 72%, moved to 87.5%, advanced to full and returned to 87.5%. The percentages describe lever travel. Each change had seven more seconds of observation. The table shows the worst time after the commanded ramp ended until RPM remained within 10 of target.

| Weight, lb | Reversal, s | Peak RPM | Lowest RPM | Longest settling time after ramp, s |
| ---: | ---: | ---: | ---: | ---: |
| 3,150 | 3 | 2,701 | 2,463 | 1.20 |
| 3,150 | 1 | 2,701 | 2,444 | 1.47 |
| 2,600 | 3 | 2,701 | 2,463 | 1.25 |
| 2,600 | 1 | 2,701 | 2,444 | 1.54 |

All 24 changes passed the internal 2,730 RPM peak and three-second settling checks. The dip follows the full-to-72% reduction. There is no matching real lever trace to verify the transient. A 2,730 RPM test guard is not an operating limit.

Two [in-flight handovers](../../tools/sr20g6/handover_card.py) used the plugin's public enable switch. At 115 KIAS clean and 90 KIAS with half flaps, X-Plane regained throttle and propeller control and restored the aircraft file's flap drag and moment coefficients (0.0585 and −0.306) for the 25 s disabled period. The plugin restored both controls and its 0.044 and −0.25 coefficients within 0.09 simulator seconds. Final median RPM was 2,498 on both flights. This tests switching the model in flight. Unloading the plugin binary and competing with another installed controller are separate cases.

#### Fuel quantity and observed flow

The [fuel reader](../../tools/sr20g6/fuel_record.py) compares the
15 stabilized samples from each climb or cruise. It preserves the
original score separately. The left tank quantity decreased in steps
and the right stayed fixed. The 31 windows each spanned 13.343–13.647
simulator seconds. Each included 13 or 14 observed drops. Treating
the first and last tank samples as continuous measurements gave a
difference of −4.72 to +4.48% against the trapezoidal integral of
engine flow.

On 1.37G all 410 observed decreases matched one second of fuel at
the average flow bracketing that change to within 0.088%. The signed
differences summed over each window ranged from −0.053% to +0.041%
of the sum of those one-second estimates. These observations support
a discrete update with an unknown phase. The recorder cannot tell
exactly when fuel left the tank.

For repeatability, flag any drop more than 1% from that estimate,
or an aggregate discrepancy over 1.05 seconds of count or peak fuel
flow. Those are consistency screens defined after reading the baseline.
A single observation spanning multiple drops stays unresolved. Use the
longer parked tests for an elapsed-time comparison through power changes.

### Glide and window length

Compare clean, windmilling glides with the [handbook figure](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=72)
at its stated speeds. The [polar reader](../../tools/sr20g6/glide_polar.py)
also reports distance divided by energy height lost. That calculation
adds the change in kinetic energy per unit weight to the geometric height
lost. A decrease in true airspeed during a descent can make the geometric
ratio look better.

The first 1.37G series at 3,150 lb gave the following results. Idle and
windmilling use separate flights. The 15-second trials were a check on
duration after the 110 KIAS result changed with the energy correction.

| Power | Target KIAS | Seconds | Geometric ratio | Energy ratio | Change in TAS, m/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Idle | 100 | 10 | 8.929 | 8.937 | +0.010 |
| Windmill | 90 | 10 | 8.716 | 8.738 | +0.028 |
| Windmill | 95 | 10 | 8.580 | 8.601 | +0.029 |
| Windmill | 100, first | 10 | 8.875 | 8.885 | +0.012 |
| Windmill | 100, repeat | 10 | 8.877 | 8.886 | +0.012 |
| Windmill | 105 | 10 | 9.134 | 9.065 | −0.082 |
| Windmill | 110 | 10 | 9.285 | 9.029 | −0.299 |
| Windmill | 100 | 15 | 8.922 | 8.881 | −0.075 |
| Windmill | 110 | 15 | 9.129 | 8.962 | −0.300 |

At 115 KIAS the 15-second test reached its 3,900 ft pressure-altitude
floor after 91.8 seconds. The smallest absolute change in true airspeed
across 378 otherwise eligible windows was 0.318 m/s, above the 0.30 m/s
limit. A shorter window would have admitted 381 overlapping intervals.
These are neither independent flights nor a substitute for the rejected
result. The longer holds are excluded from the separate 10-second series.

#### Glide at the second handbook weight

In the ten-second series on 1.37G, the two flights at 2,600 lb and 92 KIAS
returned 8.063 and 8.064 against a project minimum of 8.10. Both energy
ratios were 8.077. The blade angle was 6.50° at 1,911 RPM with roughly
533 N of propeller drag. At 95 KIAS the propeller still sat on its stop
and drag reached 564 N. At 100 KIAS the angle rose to 8.09° at 2,000 RPM
and drag fell to 521 N. The high drag at 95 KIAS also appeared in the
3,150 lb run at almost the same blade angle and RPM.

At the heavier handbook point, 100 KIAS, the two flights returned
8.877 and 8.874. The blade was already 1.65° clear of its stop.
This provides a second constraint on any change to effective drag.
Changing mass or target speed must never select a different engine map.

With the engine idling, the same two reference speeds gave 8.927 at
3,150 lb and 8.891 at 2,600 lb. The [paired check](../../tools/sr20g6/trial.md#paired-glide-checks-in-138)
leaves a margin of only 0.050 over the longest windmilling repeat at
gross weight. A uniform reduction in windmilling drag could reverse
the ordering.

The original 1.37G series accepted 16 of 17 windmilling traces.
At 125 KIAS the pilot started with neutral pitch input and the
descent reached 3,004 ft/min after 9.70 s. With 10% forward input on
entry the two independent repeats peaked at 2,229 and 2,226 ft/min.
Each gave 8.833 in its scoring window. At 120 KIAS the control case
retained neutral entry and returned 9.157 against 9.155 originally.
These three observations have a separate script revision. They do
not replace the rejected run.

#### Glide over a range of air densities

The [continuous test](../../tools/sr20g6/trial.md#glide-through-changing-density)
uses a fresh 9,500 ft start and holds the handbook speed through
each 1,000 ft interval from 8,000 to 2,000 ft. The same pilot flies
the whole descent. It holds the wings level with neutral pedals.
Each column below is one flight on 1.37G. The first six rows
show horizontal path divided by geometric height lost. The final
row adds speed loss to the height denominator.

| Height, ft | 3,150 lb windmill | 3,150 lb idle | 2,600 lb windmill | 2,600 lb idle |
| --- | ---: | ---: | ---: | ---: |
| 8,000 to 7,000 | 9.312 | 9.013 | 8.228 | 8.937 |
| 7,000 to 6,000 | 9.175 | 9.041 | 8.200 | 8.971 |
| 6,000 to 5,000 | 9.038 | 9.076 | 8.185 | 9.008 |
| 5,000 to 4,000 | 8.894 | 9.116 | 8.165 | 9.055 |
| 4,000 to 3,000 | 8.747 | 9.155 | 8.149 | 9.106 |
| 3,000 to 2,000 | 8.601 | 9.194 | 8.133 | 9.156 |
| Whole path | 8.961 | 9.099 | 8.177 | 9.039 |
| Energy corrected | 8.825 | 8.961 | 8.073 | 8.924 |

The gross-weight whole path passed the idle consistency check
but the first two intervals reversed the expected order. At the
top, propeller drag was 471 N windmilling and 523 N at idle. At
the bottom it was 596 N and 486 N. The windmilling propeller held
2,000 RPM while pitch fell from 9.02° to 6.99°. At flight idle the
blades stayed at 6.50° and RPM fell from 2,317 to 2,170. At the
lighter weight, the long windmilling descent gave an energy ratio
very close to the 8.077 from the two short observations.

The [track comparison](../../tools/sr20g6/glide_track.py) also
revealed a limitation of this pilot. At 100 KIAS with the engine off,
bank stayed within 0.002° of level and sideslip averaged 0.75°.
Ground track changed by 20.71°. The flown path was 8.849 NM and
the distance between endpoints 8.793 NM. The corresponding ratios
were 8.961 and 8.904. A wings-level path cannot by itself establish
straight-line range.

#### Separating engine losses and governor demand

The first two 1.38 trials retained the donor's governor settings.
Each used four new, continuous descents with the same neutral-pedal
pilot. D reduced the unpowered loss ratio at minimum pitch to 0.30,
blending back to 0.38 over the first 1.5° of blade travel. E also
faded out this change between 2,000 and 1,750 RPM. The following
ratios use geometric height. The margin is the smallest idle ratio
minus the matching engine-off ratio across the six height bands.

| Trial | Weight, lb | Engine off | At idle | Minimum margin |
| --- | ---: | ---: | ---: | ---: |
| D | 3,150 | 9.033 | 9.105 | −0.304 |
| E | 3,150 | 9.033 | 9.105 | −0.302 |
| D | 2,600 | 8.525 | 9.046 | +0.330 |
| E | 2,600 | 8.466 | 9.046 | +0.329 |

At 2,600 lb in the lowest band, D averaged 1,892 RPM and 8.463
while E averaged 1,856 RPM and 8.260. Neither change addressed the
inversion above 6,000 ft at gross weight. The idle comparison is
an internal diagnostic. The handbook does not give a paired idle
curve or an engine-out RPM schedule.

The [parked linkage test](../../tools/sr20g6/trial.md#native-single-lever-checks)
on D recorded effective openings of 0, 0.35, 0.70 and 1.00 at zero,
quarter, half and three-quarter lever. The native propeller command
changed linearly from 2,000 to 2,700 RPM. Both returned to their
original values. This test used the default governor endpoints
with combustion off and both plugin overrides released.

F tested a wider range of effective losses. At and above 2,000 RPM
the ratio rose from 0.30 to 0.46 over the first 3° of blade travel.
Below 1,750 RPM it stayed at the original 0.38. Both transitions
used cubic interpolation with zero slope at the ends.

M used the same plugin binary as F. Its only additional ACF changes
were the native single-lever values for idle and full throttle.
On the parked sweep the indicated lever, native effective opening and
two governor demand channels agreed on the outward and return strokes.

| Lever | D opening | M opening | D demand, RPM | M demand, RPM |
| ---: | ---: | ---: | ---: | ---: |
| 0% | 0% | 0% | 2,000 | 2,500 |
| 25% | 35% | 28.57% | 2,175 | 2,550 |
| 50% | 70% | 57.14% | 2,350 | 2,600 |
| 75% | 100% | 85.71% | 2,525 | 2,650 |
| 87.5% | 100% | 100% | 2,612.5 | 2,675 |
| 100% | 100% | 100% | 2,700 | 2,700 |

The new idle command follows [POH 7-32](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=258).
The value 2,675 comes from interpolation at the plugin's estimated
full-throttle point. This is a native fallback setting. The normal
powered plugin still holds a 2,500 RPM demand through cruise. A
governor can only adjust RPM within its available blade travel.

M also flew two powered transfers to the native linkage. All the
following values are medians over the final three simulator seconds
in each phase. With the plugin disabled, native demand agreed with
the new linear schedule within 0.001 RPM in each sample of those
windows. When re-enabled, the plugin recovered both overrides within
the next 0.09 s observation interval.

| Flaps | Entry RPM | Native lever | Native opening | Native demand, RPM | Native shaft, RPM | Re-engaged shaft, RPM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Clean | 2,500 | 67.29% | 76.90% | 2,635 | 2,635 | 2,498 |
| Half | 2,498 | 63.04% | 72.05% | 2,626 | 2,626 | 2,498 |

During a separate M [return to flight idle](../../tools/sr20g6/trial.md#airborne-return-to-flight-idle)
at 3,150 lb and 100 KIAS the reported native demand was 2,500 RPM.
The propeller turned at 2,206 RPM against the fine stop. Fuelled
combustion, both control overrides and the firing loss were all
present on the next sample, 0.122 s after the last unpowered one.
Actual speed averaged 2,250 RPM over the final three seconds. The
polling interval cannot resolve the order of the first three events.

#### Low-speed pilot limit

The original 19-point glide comparison and four additional samples
at 93.5 and 97.5 KIAS completed on N. Its highest geometric ratios
were at the lower end of both speed ranges. Extending the sweep to
87.5 and 85 KIAS gave 9.087 and 9.052 at gross weight. At 2,600 lb
the 82.5 KIAS glide gave 8.733. The 80 KIAS pilot timed out at
90 s. Over the final 10.017 s all 109 samples were at the
script's +0.35 pitch limit. Indicated speed changed by 0.43 kt
and the vertical speed span was 85.5 ft/min. The limits were
0.30 kt and 80 ft/min. The extra point remains rejected.

The [trim sensitivity test](../../tools/sr20g6/slow_glide.py)
retained those limits and the original pilot. With pitch trim at
+0.32 instead of +0.16, the 82.5 KIAS control point gave 8.736.
Mean aft input decreased by 9.82 percentage points. The 80 KIAS
flight gave 8.733 with 25.31% mean aft input and a peak of 25.78%
in the window. These two glides are separate evidence. They cannot
locate the precise maximum or establish an elevator travel limit.

#### Comparing the loss models

M exposed a drawback to using blade angle as a proxy for engine
loss. At gross weight the propeller stayed within 1 RPM of 2,500
as the target increased from 110 to 125 KIAS. Blade angle increased
from 6.53° to 8.64° and the apparent torque absorbed by the engine
rose from 94.5 to 134.8 N·m. There is no engine measurement to
support that change at constant RPM. Torque here is the magnitude
of the mean negative shaft power divided by mean angular speed.

N kept the revised governor and used a constant 0.28 loss ratio.
It gave 88.5–90.8 N·m across the same four high-speed points. At
2,600 lb and 85 to 95 KIAS, the torque rose from 61.5 to 71.1 N·m.
In that range it tracked the product of RPM and the loss ratio
closely. P held that product at 600 where possible. This approximates
the 72 N·m seen near 2,000 RPM on M. P bounds the ratio between
0.28 and 0.38, retaining the faster end of N and capping the slower
end at the original setting. It uses no blade angle, mass, indicated
speed, altitude or target glide ratio as an input.

| Trial | Weight, lb | Ratio at handbook speed | Highest sample, KIAS | Ratio there | Extra range |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1.37G | 3,150 | 8.875 | 110 | 9.283 | 4.60% |
| N | 3,150 | 8.778 | 87.5 | 9.087 | 3.51% |
| P | 3,150 | 8.774 | 95 | 8.957 | 2.09% |
| 1.37G | 2,600 | 8.064 | 82.5 | 8.374 | 3.84% |
| N | 2,600 | 8.472 | 82.5 | 8.733 | 3.08% |
| P | 2,600 | 8.363 | 85 | 8.470 | 1.28% |

All three models completed the same 26 flights, including two idle
controls and two windmilling flights per handbook speed. This fresh
1.37G set used the corrected 125 KIAS entry. Both light 92 KIAS
points still missed the 8.10 screen. The 82.5 KIAS result was at
the endpoint. More nose-up trim on G gave 8.377 at 82.5 KIAS and
8.391 at 80 KIAS.

The rejected 80 KIAS run and separate high-trim runs are outside
that comparison. On P the two low-speed high-trim results were 8.464
at 82.5 KIAS and 8.426 at 80 KIAS. The overlapping 82.5 KIAS result
changed by 0.00054 with 9.81 percentage points less aft input.

The two light P flights at 92 KIAS gave about 479 N of propeller drag
at 1,970 RPM. P gives up 0.109 of glide ratio to N there. In exchange,
the sampled maximum lies closer to handbook speed at both weights.
With energy height included, the highest P ratios occurred at 93.5
and 85 KIAS. The fine differences between nearby points are sensitive
to residual acceleration. The exact best speeds remain unresolved.
On 1.37G the gross-weight energy peak was at 105 KIAS with a 2.02%
advantage. This specific measure is slightly better than P's 2.26%.
On the light airplane the energy advantage fell from 4.09% to 1.41%.

#### Matched speeds across builds

Each pair gives **3,150 lb at 100 KIAS / 2,600 lb at 92 KIAS**.
All ratios here use horizontal path and geometric height. The short
margin subtracts the longest engine-off result from flight idle.
The long margin is the smallest difference between matching 1,000 ft
bands, including any reversal. A positive aggregate difference can
hide a reversal higher up.

| Build | Short windmill mean | Short idle margin | 8,000–2,000 ft windmill | Minimum band margin |
| --- | ---: | ---: | ---: | ---: |
| 1.37G | 8.875 / 8.064 | +0.050 / +0.827 | 8.961 / 8.177 | −0.299 / +0.709 |
| D | 8.884 / 8.390 | — / — | 9.033 / 8.525 | −0.304 / +0.330 |
| E | 8.885 / 8.368 | +0.048 / +0.529 | 9.033 / 8.466 | −0.302 / +0.329 |
| F | 8.835 / 8.370 | +0.096 / +0.524 | 8.974 / 8.476 | −0.017 / +0.285 |
| M | 8.687 / 8.371 | +0.243 / +0.525 | 8.824 / 8.447 | +0.153 / +0.395 |
| N | 8.778 / 8.472 | +0.153 / +0.428 | 8.920 / 8.598 | +0.058 / +0.303 |
| P | 8.774 / 8.363 | +0.152 / +0.533 | 8.917 / 8.486 | +0.058 / +0.349 |

G, E, F, M, N and P each used the same 19 short flights and four
infill points. D had ten exploratory engine-off cases with one
gross-weight and two light reference points. Each build had four
fresh long descents. The neutral-pedal pilot was the same throughout.

F and M isolate the two native governor settings. The change reduced
the windmilling ratio over the complete descent by 0.149 at gross
weight and 0.028 at the lighter weight. At idle the differences were
below 0.001. At gross weight the mean blade angles in the first and
last bands changed from 8.68° and 7.39° on F to 6.50° in both on M.
The apparent torque still varied with blade travel at higher speeds.

#### Choice for 1.38A

Use P for the next regression. It reduced the range advantage of
the slower samples at both weights. The two handbook points passed
on both repetitions. The smallest idle advantage on the short
tests was 0.152. Idle also gave more range over each of the 12
matched altitude intervals, even after accounting for speed loss.
These tests informed the choice and cannot serve as independent
validation of the engine model.

| Neutral pedals on P | 3,150 lb at 100 KIAS | 2,600 lb at 92 KIAS |
| --- | ---: | ---: |
| Geometric ratio over 8,000–2,000 ft, windmilling | 8.917 | 8.486 |
| Windmilling range by endpoint displacement per unit of height | 8.862 | 8.426 |
| Energy ratio, windmilling | 8.781 | 8.379 |
| Smallest windmilling geometric ratio in any 1,000 ft | 8.864 | 8.378 |
| Geometric ratio over 8,000–2,000 ft at idle | 9.105 | 9.046 |
| Smallest geometric idle advantage in any 1,000 ft | +0.058 | +0.349 |
| Smallest energy-adjusted idle advantage in any 1,000 ft | +0.057 | +0.344 |

The largest difference between the expected and recorded loss ratio
was below 0.000034 over 15,797 observations in the 26 scoring windows
and four profiles. The long profiles held indicated speed within
0.023 kt but the track changed by 20–25° with neutral pedals.
Straight-line range needs a separate comparison with rudder input.

#### Glide with rudder feedback

Repeat the entire 8,000–2,000 ft descent with the same pitch and
bank controls. The [rudder loop](../../tools/sr20g6/trial.md#glide-through-changing-density)
uses sideslip only. The [range comparison](../../tools/sr20g6/glide_track.py)
estimates displacement between crossing positions on a spherical
Earth. This estimate can exceed integrated path by a few hundredths
of one percent because the local axes and Earth model differ.

| 1.37G | Track change, neutral | With feedback | Endpoint distance, neutral | With feedback |
| --- | ---: | ---: | ---: | ---: |
| 3,150 lb, off | +20.71° | +0.24° | 8.793 NM | 8.858 NM |
| 3,150 lb, idle | +21.18° | +0.01° | 8.926 NM | 8.994 NM |
| 2,600 lb, off | +20.42° | −0.01° | 8.024 NM | 8.082 NM |
| 2,600 lb, idle | +24.77° | +0.02° | 8.847 NM | 8.934 NM |

The feedback pilot held sideslip below 0.007° throughout the four
measured sections using 6.2–6.6% mean left input. Integrated path
increased by just 0.006–0.007 NM. The minimum idle advantage at
gross weight was still negative at −0.302 in the top 1,000 ft.
The neutral-pedal drift cannot explain that reversal.

### Controls

The six pilot-axis pulses at 125.94–128.76 KIAS gave the expected initial changes in pitch, roll and yaw rate. All five control surfaces matched the predicted angles within one millionth of a degree. This checks the input mapping, including a fitted roll bias, against the simulator. It does not establish real surface loads. The installed [TelemFFB profile](../../tools/sr20g6/forces.md) matched the aircraft name and expected configuration. No physical forces were commanded or measured.

#### Electric trim speed

Two cold measurements were interrupted during propeller recoil. The follow-up at stationary idle captured 1,574 samples with no interruption. Both breakers stopped the appropriate motor and removed its load. Reset restored movement. Simulated peak current was 1.00 A in pitch and 0.80 A in roll. All five surface angles agreed with the predicted spring mapping. With virtual offsets for a centered grip, the largest deviations from the original neutral positions were 0.000002° pitch and 0.479° roll.

| 1.37G idle, measured from end to end | Lower bound | Upper bound | AMM 22-10 range |
| --- | ---: | ---: | --- |
| Nose up | 39.82 s | 39.97 s | 17–23 s, missed |
| Nose down | 39.86 s | 40.00 s | 17–23 s, missed |

The short pulses also missed the pitch rate test, at +0.05015 and −0.04979 normalized units/s. The roll rocker gave +0.10004 and −0.10044 units/s. The [pitch time correction](../../tools/sr20g6/airframe.md#electric-pitch-trim-in-138) follows from the two-unit range. This does not establish the correct real roll trim speed.

The stationary [yoke comparison](../../tools/sr20g6/forces.md#grip-animation-and-trim-interrupt) passed all 45 poses. The largest difference between total yoke position and normalized surface travel was below 0.000001 on both axes. This establishes an animation input. Grip travel and cockpit geometry require their own checks.

Holding AP DISC before either pitch command prevented movement and current. Pressing it during motion stopped both directions within one 60 ms sample. The trim moved less than 0.0006 more units in either direction. Both **motor current** checks failed, with 1 A still present 303 and 295 ms after the command. The electrical adapter held the previous motor load for 0.3 s. The 1.38 change removes this timer from both axes and counts current during measured motion only.

#### Steady trim in level flight

The [balance test](../../tools/sr20g6/controls.md#measuring-steady-pitch-trim)
used nine separate flights at 3,150 lb with mid loading near 6,000 ft.
It measured the input at +0.16 trim, then adjusted trim to put the
virtual input within 0.012 of center. The first case was already
inside the band. The pilot held speed and altitude in both windows.
Grip is the predicted position relative to mechanical center, using
the TelemFFB pitch curve at unit axis scale. Positive means aft.
Each percentage is a fraction of center-to-stop travel. Positive
elevator angles are trailing edge down.

| Flaps | Target KIAS | Input at +0.16 | Centered KIAS | Trim | Elevator | Grip at +0.16 | Grip after trim |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0% | 85 | −0.006 | 84.64 | +0.160 | −2.52° | +9.20% | +9.09% |
| 0% | 90 | −0.023 | 89.74 | +0.131 | −2.02° | +7.56% | +7.43% |
| 0% | 95 | −0.044 | 95.06 | +0.100 | −1.51° | +5.41% | +5.65% |
| 50% | 85 | −0.085 | 85.26 | +0.035 | −0.43° | +1.27% | +1.67% |
| 50% | 90 | −0.175 | 90.21 | −0.107 | +1.20° | −7.67% | −7.53% |
| 50% | 95 | −0.257 | 95.13 | −0.236 | +2.57° | −15.86% | −14.88% |
| 100% | 85 | −0.156 | 84.92 | −0.093 | +1.07° | −5.81% | −6.80% |
| 100% | 90 | −0.245 | 89.93 | −0.234 | +2.55° | −14.64% | −14.82% |
| 100% | 95 | −0.343 | 95.14 | −0.376 | +4.02° | −24.50% | −21.48% |

[Recomputing](../../tools/sr20g6/trim_review.py) both five-second
windows gave 848 samples across 18 windows. Measured elevator angles
agreed with the modeled input and trim mix to within 0.000001°.
The largest shift in estimated grip position was 3.02 percentage
points with full flaps at 95 KIAS. Holding the first estimated grip
position while changing trim at that point would add 0.281° of down
elevator in the rigging calculation. This residual comes from the
nonlinear way trim and stick input combine away from center. It is
a prediction about the simulated hinge angle.

From 85 to 95 KIAS the trim changes were −0.060 clean, −0.271 at
half flaps and −0.283 at full flaps. Using the measured surface
angle to infer trim at exactly zero input gives −0.060, −0.270
and −0.281. The large differences between detents survive removal
of the pilot's centering tolerance. The flapped changes were close
to the earlier [trial C results](../../tools/sr20g6/controls.md#130-trial-c-trim)
of −0.279 at each setting.

#### Isolating the residual tail moment

Four [paired measurements](../../tools/sr20g6/controls.md#measuring-steady-pitch-trim)
removed only the extra pitch contribution from the fitted 1.10 m arm.
The simulator's native propeller model stayed active. The test pilot
read back the zero setting, then restored and verified the original
after each flight. These are sensitivity measurements.

In the regular series the [tail model](../../crates/sr20g6-core/src/installation.rs)
used its thrust term for all 285 clean samples and its dynamic-pressure
limit for all 563 flapped samples. Above 1,180 Pa at half flaps or
1,130 Pa at full flaps the flapped limit adds about 1.98 N·m per Pa
to the nose-up moment, until the thrust term takes over. Recomputing
the fitted contribution from the measured speed, density and thrust
agreed with the published simulator value to within 0.21 N·m.

| Flaps | Target KIAS | Extra moment, N·m | Normal trim | Zero-arm trim | Elevator difference, normal minus zero |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50% | 85 | 33 | +0.035 | +0.040 | +0.08° |
| 50% | 95 | 627 | −0.236 | −0.123 | +1.19° |
| 100% | 85 | 48 | −0.093 | −0.084 | +0.10° |
| 100% | 95 | 605 | −0.376 | −0.266 | +1.14° |

At half flaps the trim change with speed fell from −0.271 to −0.163.
At full flaps it fell from −0.283 to −0.183. Thus 40% and 35% of the
respective changes disappeared with the extra term removed. Centered
speeds in each pair agreed to within 0.08 kt. Power was allowed to
settle for level flight. These differences include its small change.
The measured effect is concentrated at 95 KIAS, where the additional
nose-up moment requires more down elevator.

After all four diagnostics the normal 95 KIAS half-flap repeat gave
626.88 N·m and −0.2362 trim, compared with 627.02 N·m and −0.2359
beforehand. The result identifies a source of the trim demand. No
matched G6 measurements establish that reducing it would be more
accurate. Keep the normal setting for the validation series.

#### Power steps and short pitch pulses

Ten clean flights repeated the [1.31 pitch tests](validation-1.31.md).
The pilot started near 6,000 ft and 95 KIAS, held pitch input fixed
for the first four seconds at full lever and kept trim at +0.16.
The table uses the first reading at or after four seconds. The
remaining columns give mean pitch input at each climb speed.
Positive input is aft. Read the down sweeps from right to left.

| Weight, preset | Speed order | Δ pitch | Peak g | 85 KIAS | 95 KIAS | 105 KIAS | 115 KIAS |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3,150 mid | Up | 5.37° | 1.133 | −0.0705 | −0.0950 | −0.1165 | −0.1470 |
| 3,150 mid | Down | 6.02° | 1.142 | −0.0703 | −0.0828 | −0.1084 | −0.1442 |
| 2,600 aft | Up | 7.37° | 1.191 | −0.1115 | −0.1396 | −0.1568 | −0.1819 |
| 2,600 aft | Down | 7.50° | 1.194 | −0.1035 | −0.1192 | −0.1500 | −0.1804 |
| 3,150 forward | Up | 5.61° | 1.133 | −0.0501 | −0.0784 | −0.0977 | −0.1275 |
| 3,150 aft | Up | 6.40° | 1.156 | −0.1065 | −0.1417 | −0.1542 | −0.1790 |

Each of the first two loads also had a 4% forward pulse and a 4%
aft pulse in separate climbs at 100 KIAS. Over the 18 s releases,
the speed range was 97.61–104.51 KIAS at gross weight and
98.42–104.23 KIAS at light weight. Both groups passed the
[pitch checks](../../tools/sr20g6/pitch_gate.py). The two extra
gross-weight CG sweeps also showed progressively more forward input
as speed increased. The light load came close to the 1.20 g screen
on all four full-power steps, at 1.191–1.194 g. Peak RPM was 2,716.

Compared with the ten archived 1.31 runs, the largest pitch change
difference was 0.151°. The final sample times differed by up to
0.087 s. Interpolating both recordings at exactly four seconds
reduced the largest difference to 0.070°. Differences in the
corresponding mean inputs were at most 0.021 percentage points
of travel. Neither interpolation nor a repeat replaces the
original score.

The input at a given target depends on how the pilot got there.
The largest order effect was 2.03 percentage points at the light
95 KIAS point. Actual means were 94.41 and 95.53 KIAS, at 6,725 and
7,137 ft. Pitch rates were −0.155 and +0.152°/s and load factors
0.974 and 1.008 g. These are short climb windows at different
states. Do not interpret the difference as friction in the controls.

#### Ninety-second pitch releases

Six extended climbs repeated the opposite 4% inputs. The pilot held
the original mean pitch input after each pulse, left power full and
controlled bank and yaw. All six kept within 5 kt of 100 KIAS through
the first sample at or after 18 seconds. The 3,150 lb pull crossed
105 KIAS 28.96 s after release and reached 105.43 KIAS at 33.04 s.
The 2,600 lb aft pull peaked at 104.98 KIAS at 87.23 s.

The [paired response](../../tools/sr20g6/pitch_decay.py) is half of
the speed after the push minus half of the speed after the pull, at
the same time from release. The first two speed columns show the
extremes of the **individual flights**. The three spans show the
range of the **paired response** over successive 30-second periods.

| Weight, loading | Push, KIAS | Pull, KIAS | 0–30 s, kt | 30–60 s, kt | 60–90 s, kt | Periods, s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3,150 mid | 99.76–104.52 | 97.64–105.43 | 4.02 | 3.41 | 2.60 | 49.25, 48.50 |
| 2,600 aft | 99.78–104.51 | 98.41–104.98 | 3.14 | 2.40 | 1.73 | 53.50 |
| 2,600 forward | 100.00–103.04 | 97.24–104.35 | 4.24 | 3.17 | 2.14 | 45.00, 45.00 |

All three paired traces decayed. The second positive peak was 55%,
46% and 52% of the first, respectively. Each flight gained 657–1,019 ft
and finished above 102 KIAS. The test separates a decaying response
from the drift both flights share. One or two observed periods in a
climb do not establish a level-flight damping ratio or force stability
on the real aircraft.

### Bank reversals

[The handling screens](../../tools/sr20g6/controls.md#interpreting-the-handling-checks)
time full aileron from a steady 30° bank until the first sample
at or beyond 30° on the other side. Keep the right and left results
separate. The right turn follows a left-bank entry. The pilot either
centers the pedals on command or uses sideslip feedback. Both
conditions use feedback during the initial turn.

The first entry into the half-flap turn failed to settle at 81 KIAS.
It held 84.43–84.46 KIAS over the final ten seconds with body-axis
pitch rate about 3.3°/s but almost no change in pitch angle. The
pilot was damping the rotation needed for a steady turn. No reversal
was attempted. After the [pilot correction](../../tools/sr20g6/controls.md#establishing-a-turn-at-fixed-power)
the first climb entered the two maneuvers at 80.65 and 80.78 KIAS.
No aircraft setting changed.

#### Centered pitch input before the turn

Each test at 3,150 lb aft began in straight flight with pitch input
trimmed out. During the reversal the pilot kept the power lever
and trim unchanged and adjusted pitch for speed. Half flaps used
full power. Full flaps used the lever setting from a 3° descent,
43.5% in these tests. All three attempts in each repeated group count.
These are simulator comparisons with different power and rudder
inputs. The approach time screen is four seconds and the takeoff
screen is five seconds.

| Entry | Pedals | Flights | Right, s | Left, s | Maximum adverse sideslip, right / left |
| --- | --- | ---: | ---: | ---: | ---: |
| 81 KIAS, half | Neutral | 1 | 3.952 | 3.552 | 4.09° / 2.12° |
| 81 KIAS, half | Feedback | 3 | 3.625–3.678 | 3.472–3.531 | 3.01° / 1.94° |
| 78 KIAS, full | Neutral | 3 | 3.887–3.905 | 4.037–4.067 | 3.77° / 3.94° |
| 78 KIAS, full | Feedback | 3 | 3.696–3.724 | 3.795–3.857 | 2.82° / 2.93° |

Seventeen of 20 reversals met their time screens. All three left
misses were at full flaps with neutral pedals. The first triggered
two additional paired reversals. The three left crossings fell
between samples at 3.967–4.055 s, 3.967–4.037 s and 3.996–4.067 s.
All three intervals include four seconds. The left starting bank
was 30.51–30.53°. Do not subtract the extra bank, subtract command
latency or interpolate a passing score. Use the separate
[flight-loop observations](../../tools/sr20g6/controls.md#reversal-timing-on-simulator-frames)
to investigate that margin.

On half flaps the right reversal took longer. On full flaps the left
reversal took longer. Reducing sideslip with rudder helped in both
directions. The slower approach reversal occurred at about 43.5%
lever, below the roughly 63% used by the
[1.31 level pilot](validation-1.31.md). Keep speed, trim and lever
consistent within each comparison.

#### Varying the lever to reach the entry speed

The earlier test pilot uses throttle to aim for level flight and
holds the lever through each reversal. At entry the vertical speed
indication still showed 137–243 ft/min down. These six flights used
3,150 lb, aft loading and +0.16 trim.

| KIAS target | Lever fraction | Neutral right / left, s | Rudder feedback right / left, s |
| ---: | ---: | ---: | ---: |
| 120 clean | 0.814–0.897 | 2.226 / 2.127 | 2.152 / 2.131 |
| 81 half | 0.568–0.595 | 3.981 / 3.880 | 3.722 / 3.721 |
| 78 full | 0.633–0.644 | 3.918 / 3.805 | 3.698 / 3.725 |

All eight timed flap cases passed. The neutral right approach
reversal had 0.082 s to spare, less than its last sampling interval.
There is no clean time screen. The left reversal in the last row was
over 0.23 s faster than the three neutral left reversals after the
trimmed approach. Both power and pitch control differed.

#### Fixed lever and fixed trim

These 14 flights kept the selected lever and +0.16 pitch trim from
turn entry through reversal. The pilot varied pitch for speed. The
shaft power column reports the range of per-reversal means after
applying full roll. It differs from the lever percentage.

| KIAS target | Lever | Shaft hp | Neutral right / left, s | With feedback right / left, s |
| ---: | ---: | ---: | ---: | ---: |
| 120 clean | 72% | 122.1–122.2 | 2.234 / 2.282 | 2.133 / 2.145 |
| 81 half | 100% | 162.2–162.9 | 3.949–3.964 / 3.549–3.617 | 3.730 / 3.496 |
| 78 full | 63% | 98.5–98.7 | 3.880–3.902 / 3.754–3.808 | 3.679 / 3.627 |
| 78 full | 30% | 30.5–30.8 | 3.870–3.889 / 4.074–4.120 | 3.695 / 3.804 |

The first row had one flight per pedal setting. Each later row had
three neutral flights and one with feedback. Of the 24 reversals
with a time screen, 21 passed. All three low-power left reversals
with neutral pedals were late. The preceding samples were already
at 4.026, 4.032 and 4.002 s. The mean body roll rate decreased from
16.42–16.46°/s at 63% lever to 14.96–15.02°/s at 30%. Peak adverse
sideslip increased from 2.70–2.73° to 4.74–4.75°. Right roll time
changed little. At 30% lever the aircraft entered the reversal
descending at over 830 ft/min. This was a steeper descent than in
the centered approach comparison.

Across the three series, the reader verified 60 reversals. Of the
52 with a time screen, 46 passed. All six misses were to the left,
full flaps and neutral pedals. All 2,545 samples following the
full command showed both ailerons at the expected opposing 12.5°
limits. Rudder stayed at 0° on the neutral trials. None showed
wing separation. These observations support a power and sideslip
effect. They do not establish how fast an actual G6 would respond.

#### Timing the full-flap reversal on frames

The [read-only observer](../../tools/sr20g6/reversal_timing.py)
recorded 7,659 frame intervals on a separate copy of 1.37G. The
longest interval was 38 ms. The pilot samples the bank before it
sends the roll command. Full input appeared roughly 57–65 ms after
that first reading. The bounds below use the frames bracketing both
the actual input and the opposite 30° crossing. The upper bound
includes the uncertainty at both ends.

| Lever | Pedals | Pilot left, s | Frames left, s | Frames right, s |
| ---: | --- | ---: | ---: | ---: |
| 43.5% | Neutral | 4.005 | 3.947–3.955 | 3.823–3.842 |
| 43.5% | Feedback | 3.833 | 3.725–3.734 | 3.638–3.646 |
| 43.5% | Neutral repeat | 4.057 | 3.934–3.958 | 3.834–3.843 |
| 63% | Neutral | 3.751 | 3.692–3.716 | 3.806–3.830 |
| 30% | Neutral | 4.087 | 4.022–4.031 | 3.808–3.817 |
| 30% | Feedback | 3.892 | 3.757–3.766 | 3.609–3.632 |
| 30% | Neutral repeat | 4.119 | 4.024–4.047 | 3.793–3.815 |
| 63% | Feedback | 3.619 | 3.561–3.584 | 3.595–3.617 |

The pilot met the four-second screen 12/16 times and the frame
observer 14/16. The distinction explains both misses at 43.5%.
Both left reversals at 30% with neutral pedals remained late.
At full input they started at 30.313° and 30.325° of opposite
bank. Peak adverse sideslip reached 4.75° and 4.74° compared with
3.54° under rudder feedback. The two low-power measurements
are close enough to the limit to warrant a tighter entry check.
These flights are separate from the 52 timed reversals above.

#### Tighter full-flap bank entry

The [additional hold](../../tools/sr20g6/settled_roll.py) kept the
original stabilization logic, then required three more seconds of
steady flight. Over the last second the bank had to remain within
0.04° of 30° and the absolute bank rate within 0.15°/s. The 1.37G
observer recorded 5,873 frame intervals. The largest was 38 ms.

| Lever | Pedals | Left starting bank | Left frames, s | Right frames, s |
| ---: | --- | ---: | ---: | ---: |
| 30% | Neutral 1 | 30.032° | 4.045–4.054 | 3.787–3.809 |
| 30% | Feedback | 30.030° | 3.781–3.790 | 3.610–3.633 |
| 30% | Neutral 2 | 30.029° | 4.048–4.057 | 3.783–3.806 |
| 63% | Neutral | 30.032° | 3.670–3.693 | 3.771–3.793 |
| 30% | Neutral 3 | 30.031° | 4.046–4.055 | 3.796–3.819 |
| 63% | Feedback | 30.031° | 3.543–3.566 | 3.568–3.577 |

Both clocks gave 9/12. All three left reversals with neutral pedals
at 30% missed the four-second screen despite tighter bank entries.
The left entries in that group took 15.3–16.1 extra seconds to settle.
Speed was within 0.06 kt of 78 KIAS. Mean power during those reversals
was 31.8 hp, against 99.0 hp at 63% lever. At 30% lever rudder feedback
reduced peak adverse sideslip from 4.58–4.59° to 3.38°. The lower-power
neutral-pedal delay persists. This test supplies no measured G6 response
at either power setting to justify changing aileron authority.

#### Stepped sideslips

The [reader](../../tools/sr20g6/lateral_review.py) checks the last
five seconds of each nine-second rudder step. All six flights showed
the expected direction of bank, sideslip and opposing aileron as
rudder increased. Margin here is the smallest remaining roll input
in any individual sample within a measurement window. Heading error
is the largest absolute mean offset from entry. The last two columns
compare zero and full rudder with a fixed lever within each test.

| Flaps | Rudder | Full rudder mean β | Margin | Heading error | Indicated loss of climb, ft/min | Loss including speed changes, ft/min |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Clean | Left | −11.66° | 20.6% | 8.84° | +415 | +210 |
| Clean | Right | +10.69° | 23.3% | 8.45° | +403 | +199 |
| Half | Left | −10.05° | 37.8% | 6.47° | −80 | +140 |
| Half | Right | +10.82° | 31.6% | 7.38° | −76 | +146 |
| Full | Left | −12.76° | 25.1% | 8.54° | +259 | +164 |
| Full | Right | +10.69° | 35.6% | 7.33° | +225 | +136 |

On the transition to full left pedal the script reached full roll
input for seven samples spanning 0.565 s clean and two spanning
0.093 s with full flaps. All occurred before the measuring window.
The largest heading deviation reached 10.85°. No window reached the
stop. The pilot settled on different headings. This limits claims
about steady heading, control reserve during entry and pilot effort.

With half flaps the indicated descent appeared to decrease under full
rudder. In the initial window the aircraft was gaining speed at an
energy rate equivalent to 278–281 ft/min of climb. In the final
window this contribution was below 1 ft/min in magnitude. Including
airspeed in the energy balance gives less available climb under full
rudder in every pair. This comparison does not measure a real-world
slip drag coefficient.

#### Matched sideslips

Each [matched flight](../../tools/sr20g6/slip_pair.py) held the lever
and pitch trim fixed, with neutral pedals before and after one full
rudder hold. The pilot ramped the pedals over seven seconds and
adjusted bank to recover the original heading. Each measurement
required eight continuous seconds within the settling limits.
The comparison interpolates between the two neutral windows at the
time of the crossed controls. Roll margin below includes the entry
and release. Heading error is the largest sample in the three
measurement windows.

| 1.37G flaps | Rudder | Mean β | Roll margin | Heading error | Indicated loss, ft/min | Energy loss, ft/min |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Clean | Left | −11.13° | 27.2% | 0.016° | 254 | 207 |
| Clean | Right | +10.78° | 25.6% | 0.034° | 253 | 204 |
| Half | Left | −11.38° | 29.7% | 0.037° | 225 | 180 |
| Half | Right | +10.69° | 30.4% | 0.047° | 220 | 174 |
| Full | Left | −12.45° | 21.2% | 0.098° | 155 | 164 |
| Full | Right | +10.71° | 29.0% | 0.160° | 116 | 143 |

All six matched flights passed. Speed differences were below 0.23
KCAS, shaft power differences below 0.17 hp and the largest energy
rate difference between the neutral windows was 12.7 ft/min or less.
Heading still moved up to 6.22° during transitions. The slower
entry avoided the roll stops and the steady half-flap comparison
now gives the same direction of change on both measures. Results
remain sensitive to the scripted transition and speed control.

### Flap changes

These [single-command tests](../../tools/sr20g6/flap_review.py) start
from steady flight. The pilot holds the existing pitch input and power
during extension. Roll and yaw corrections continue. All three runs
were at 3,150 lb and +0.16 pitch trim. The two- and six-second columns
interpolate between consecutive readings. Pitch changes are relative
to entry.

| Command | CG preset | Entry KIAS | Flap travel, s | Pitch at 2 s | Pitch at 6 s | Peak pitch rise, time | Peak g |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Clean to half | Aft | 95.75 | 2.10 | 2.96° | 11.43° | 11.65° at 6.72 s | 1.345 |
| Half to full | Mid | 94.27 | 2.11 | 0.53° | 3.00° | 3.10° at 5.42 s | 1.149 |
| Clean to full | Mid | 100.77 | 4.08 | 4.03° | 16.69° | 17.44° at 7.27 s | 1.503 |

The second step reached a height gain of about 90 ft and ended
descending at 551 ft/min at 14 s. The single command to full gained
286 ft in nine seconds and slowed to 64.8 KIAS. None triggered the
warning flag. These responses depend on starting speed, trim, power
and loading. Use the [matched extension series](../../tools/sr20g6/controls.md#matched-flap-extensions-in-138)
to compare detents at the same station loads.

#### Matched flap extensions

The 1.37G pilot held pitch input and power through each separate
command. The target was 95 KIAS in both starting configurations.
Clean entries were 95.75–95.87 KIAS, and half-flap entries were
94.25–94.27. Travel took 2.09–2.16 s. All 12 traces passed the
loading, control and timing checks. The columns give the peak
pitch change relative to entry and the peak normal load.

| Weight, lb | Loading | Clean to half | Peak g | Half to full | Peak g |
| ---: | --- | ---: | ---: | ---: | ---: |
| 3,150 | Forward | 9.45° | 1.305 | 2.88° | 1.144 |
| 3,150 | Mid | 10.33° | 1.321 | 3.10° | 1.149 |
| 3,150 | Aft | 11.47° | 1.343 | 3.45° | 1.160 |
| 2,600 | Pair in front | 8.01° | 1.282 | 2.41° | 1.141 |
| 2,600 | Front and rear | 10.71° | 1.337 | 2.76° | 1.151 |
| 2,600 | Front and bags | 12.01° | 1.365 | 3.17° | 1.161 |

At 2,600 lb moving one 170 lb occupant to the rear changed the
station from 142.30 to 144.69 in at constant fuel. The first peak
rose by 2.70° and the second by 0.35°. The baggage flight at
145.70 in carried 40 lb more fuel. These are open-loop responses.
The aircraft slowed by as much as 21 kt below target with the
first flap step. A pilot holding speed would have to change input.

#### Half to clean at 85 KIAS

Each row pairs one fixed-pitch-input climb with another in which the
pilot uses pitch to regulate speed. Both are full power for ten seconds.
Stick change is the largest absolute departure from the entry command,
in percentage points of center-to-stop travel.

| Gross lb | Preset | Fixed minimum / final ft/min | Speed feedback minimum / final ft/min | Max speed error with feedback, kt | Stick change, pp |
| ---: | --- | ---: | ---: | ---: | ---: |
| 3,150 | Forward | 217 / 217 | 537 / 700 | 1.08 | 3.99 |
| 3,150 | Mid | 103 / 103 | 538 / 707 | 1.12 | 4.21 |
| 3,150 | Aft | 103 / 103 | 524 / 726 | 1.31 | 5.13 |
| 2,600 | Forward | 609 / 612 | 667 / 1,073 | 2.07 | 3.95 |
| 2,600 | Mid, repeat of forward | 609 / 612 | 667 / 1,073 | 2.07 | 3.89 |
| 2,600 | Aft ballast | 353 / 353 | 662 / 1,091 | 2.11 | 5.57 |

All twelve stayed in a climb with 2,698–2,701 RPM. At both weights
the aft case required the largest change in stick position. With
input fixed, the greatest departure from target speed was 7.41 kt.
The two 2,600 lb forward records for each pilot had the same measured
entry station (142.913 in) and finished within 0.2 ft/min of each other.
These checks cover five distinct loadings.

At 81 KIAS, 3,150 lb and the mid preset, the separate fixed-input
climb reached a low of +351 ft/min and ended at +513 ft/min and
84.22 KIAS. It gained 69 ft. None of the 17 single-command recordings
was rejected or triggered a warning or separation flag.

#### Abrupt power and retraction from descent

At the same loading, the pilot applied full lever and commanded clean
in a single step from 79.85 KIAS and −454 ft/min on a 3° descent.
Pitch input stayed fixed. The aircraft lost 43.62 ft in 7.37 s, showed the first
positive vertical speed after 8.34 s, then ended the 12 s observation
18.13 ft below entry, climbing at 510 ft/min at 94.17 KIAS.

The 2,755 RPM peak lasted only briefly. The [RPM review](../../tools/sr20g6/controls.md)
measured 0.64 s continuously above 2,730 RPM and settling within
10 RPM of 2,700 at 1.42 s. This exceeded the staged comparison's
peak screen. The [display timer](../../crates/sr20g6-core/src/eis/limits.rs)
for the higher band requires over five seconds. These are different
checks. The earlier [1.31 abrupt test](validation-1.31.md#flap-changes)
lost 32.9 ft with similar RPM response. Replaying both recordings
with the same reader gave the following comparison.

| Measurement | 1.31 | 1.37G |
| --- | ---: | ---: |
| Entry KIAS | 79.85 | 79.85 |
| Entry pitch angle | −1.69° | −1.69° |
| Entry shaft hp | 55.5 | 57.3 |
| Pitch angle at four seconds | 4.5° | 3.5° |
| Shaft hp at four seconds | 167.4 | 167.4 |
| Height lost at four seconds, ft | 27.8 | 32.0 |
| Time to lowest height, s | 6.18 | 7.37 |
| Time to positive indicated climb, s | 7.29 | 8.34 |

Height uses geometric elevation. The vertical speed channel is
`vh_ind_fpm`. On 1.37G the indication at minimum height still
showed −123 ft/min. Keep the height difference
as a sensitivity to investigate. The following tests change both
power application and flap sequencing.

#### Isolating half-flap moment

A separate [coefficient comparison](../../tools/sr20g6/controls.md#isolated-flap-moment-diagnostic)
repeated the abrupt test on 1.37G. One flight temporarily changed
the half-flap pitching moment. The next used the restored setting
with no tuning commands. Both entered at 79.85 KIAS, −0.0677 pitch
input and about −454 ft/min. The reader checked the measured moment
and drag schedules and the restored configuration.

| Half-flap coefficient | Loss, ft | Lowest height at, s | Δ pitch at 6 s | Peak RPM | End KIAS | End ft/min |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| −0.22, temporary | 31.91 | 6.10 | 7.69° | 2,755 | 91.96 | +611 |
| −0.25, restored | 43.94 | 7.38 | 6.55° | 2,754 | 94.21 | +504 |

The restored setting gave 12.04 ft more loss in this pair. That
difference is large enough to account for the direction and scale
of the 1.31 comparison. The two runs cannot isolate every difference
between releases. Peak RPM barely changed. The [1.34 comparison](validation-1.34.md)
and the half-to-clean climbs above favor retaining −0.25 for now.
An independent recording of pitch, speed, flap travel, power and
pilot input is needed to judge the actual height response.

#### Staged go-arounds with fixed trim

These [scripted pilots](../../tools/sr20g6/controls.md#staged-go-around-in-135)
start on a three-degree approach at 80 KIAS. The lever reaches full
after three seconds. The pilot commands half flaps then, and clean
only after gaining 50 ft above the initial height, at a minimum of
81 KIAS with positive vertical speed. Each observation lasts 40 s.
The 50 ft gate and 15 ft initial loss screen are simulator test
choices. Pitch trim stays at +0.16. The pilot changes stick position.

| Weight, preset | Pilot | Initial loss, ft | Lowest height at, s | Positive indication at, s | Later loss, ft | Minimum after clean command, ft/min | Final KIAS |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3,150 aft | Original | 29.73 | 5.41 | 6.37 | 19.61 | −228 | 96.24 |
| 3,150 aft | Smooth | 29.95 | 5.41 | 6.39 | 0 | +47 | 96.82 |
| 3,150 aft | Early pitch | 12.90 | 2.77 | 3.88 | 0 | +57 | 96.83 |
| 3,150 mid | Early pitch | 12.88 | 2.77 | 3.78 | 0 | +56 | 96.76 |
| 3,150 forward | Early pitch | 13.08 | 2.67 | 3.80 | 0 | +53 | 96.76 |
| 2,600 aft ballast | Early pitch | 12.83 | 2.65 | 3.81 | 0 | +335 | 96.43 |
| 2,600 mid | Early pitch | 13.36 | 2.63 | 3.75 | 0 | +336 | 96.45 |
| 2,600 forward, repeat | Early pitch | 13.39 | 2.68 | 3.78 | 0 | +336 | 96.44 |
| 3,150 aft, repeat | Early pitch | 12.88 | 2.77 | 3.87 | 0 | +57 | 96.83 |

All seven early pitch runs passed the [staged checks](../../tools/sr20g6/go_gate.py).
Peak RPM stayed below 2,704 on all nine runs.
The original pilot missed the initial and secondary loss checks.
Smoothing acceleration kept the climb positive during cleanup.
Initial loss stayed near 30 ft. Adding earlier pitch correction
reduced initial loss by about 17 ft on the heavy aft comparison.
This required a larger pitch input. Maximum change from entry was
8.7% of center-to-stop travel, up from 5.5%. These differences arose
with the same aircraft and trim. The small remaining climb margin at
gross weight matters when assessing changes of pitch, load or timing.

At 2,600 lb and station 144.69 in with a rear passenger, the
early-pitch pilot entered with +0.160 trim and −7.65% stick. The
second run centered the stick first (+0.032 trim and +0.21% stick).
Initial loss was 12.70 and 12.97 ft, time to climb 3.70 and 3.71 s,
and minimum rate after commanding clean +342 and +341 ft/min.
Neither run showed a second dip. Peak speed of the engine was
2,704 RPM in both. These two 1.37G flights are separate from the
historical loadings.

#### Go-arounds using the trim switch

A separate [electric trim pilot](../../tools/sr20g6/forces.md#electric-trim-in-flight)
relieves the pitch input on approach, leaves trim untouched during the
40 s early-pitch maneuver and relieves the climb input after that.
It uses X-Plane's switch commands. The six approaches required 64
presses in total. Each climb took three. The measured switch demand
below is the sum of commanded durations in wall seconds. Time to
settle starts at the end of the 40 s maneuver and ends at the first
sample of six stable simulator seconds. These times also include
pilot reaction and aircraft response.

| Weight, preset | Approach trim | Climb trim | Approach / climb switch demand, s | Settled after, s | Initial loss, ft | Minimum after clean command, ft/min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3,150 aft | −0.041 | −0.073 | 3.80 / 0.54 | 4.60 | 12.98 | +54 |
| 3,150 mid | +0.049 | 0.000 | 2.09 / 0.78 | 5.48 | 13.10 | +54 |
| 3,150 forward | +0.100 | +0.028 | 1.22 / 1.19 | 5.47 | 13.23 | +51 |
| 2,600 aft ballast | −0.028 | −0.068 | 3.56 / 0.89 | 10.52 | 13.17 | +323 |
| 2,600 mid | +0.132 | +0.035 | 2.34 / 1.59 | 5.68 | 13.38 | +334 |
| 2,600 forward, repeat | +0.132 | +0.035 | 2.32 / 1.61 | 5.78 | 13.27 | +334 |

All six passed the flight-path checks. All six failed the trim speed
check. Every press produced movement in the requested direction and
a current indication. Twenty of the 82 presses included six or more
moving samples. Excluding switch-on and release, their rates ranged
from 0.0471 to 0.0538 normalized units/s, median 0.0504. Compare this
with the 0.0870–0.1176 units/s implied by end-to-end travel. The
script scales press duration with the configured motor time and
relaxes its input as the trim moves. A shorter motor time can change
the number and length of presses. This test cannot predict a person's
workload or measure stick force.

At 2,600 lb with aft ballast, the first two climb presses reduced
the input to 0.33% of full travel. After 5.86 s with no motor load
and less than 1% input, the pilot requested 0.704% in the other
direction. The pilot issues another pulse at 0.7%. That third press
at 9.72 s reset the six-second timer. Most of the delay here came
from the pilot's correction threshold and the timing check.

#### What centering the pitch input changed

The second nine-flight series trimmed on approach by adjusting
the trim axis directly. The full-power maneuver still used the
same three pilots. On the gross aft case the original pilot lost
29.69 ft initially, then another 20.60 ft during cleanup. Smoother
acceleration reduced the second loss to zero and left the first
at 29.62 ft. Early pitch reduced the first to 13.02 ft and kept the
climb positive. Compare that with 12.90 ft at fixed trim and 12.98 ft
using the electric switch on final.

All seven early-pitch flights with the centered trim axis passed,
with 13.02–13.47 ft initial loss. Across all 20 early-pitch flights,
the largest change in initial loss between matched trim methods
was 0.51 ft at 2,600 lb with aft ballast. At gross weight
the lowest indicated climb rate after the clean command varied
between +51 and +57 ft/min. Moving the spring center on final
changed the required stick offset much more than the flight path.

| Trim on final | Early-pitch flights | Peak absolute pitch input | Peak predicted grip displacement | Largest change in input from entry |
| --- | ---: | ---: | ---: | ---: |
| Fixed at +0.16 | 7 | 17.29% | 16.91% | 8.82 pp |
| Centered with trim axis | 7 | 9.35% | 17.32% | 9.08 pp |
| Centered with trim switch | 6 | 9.08% | 17.27% | 9.05 pp |

Each column takes its own maximum during the 40 s maneuver.
Percentages refer to center-to-stop travel. The [profile replay](../../tools/sr20g6/forces.md#replay-the-moving-spring-center)
adds the modeled spring offset back to the pilot's virtual command.
The largest estimated displacement from the geometric center
remained near 17% with all three techniques. This calculation
assumes ideal tracking. It does not measure grip force.

### Stalls

The [92-case series](../../tools/sr20g6/stalls.md) used one fixed test pilot. Each pilot holds the break for 1.5 s, then recovers. Keep the original scores even after testing different pilot inputs.

| Exercise | Passed | Observation |
| --- | ---: | --- |
| Straight, no deliberate roll input during the hold | 67/68 | Largest roll change 4.54°, heading change 2.05°. Warning margin 5.69–8.55 kt on completed runs. |
| Half aileron, both directions | 8/8 | Correct direction in every hold. Roll rates from −12.04 to +10.32°/s. None of the sampled aileron elements separated. |
| Turns starting at 30° | 0/16 | Bank drifted 4.23–12.36° before detection, outside the ±3° entry test. Two powered left turns also exceeded 60° of bank from level. |

Two independent sessions at 2,600 lb, forward loading, idle and full flaps reached minimums of 56.58 KIAS / 53.61 KCAS. The stall warning flag came on at 63.56 and 63.52 KIAS. Full up elevator (−25°) persisted for 46.84 and 46.76 s without any monitored wing element showing separation. Neither met the break criterion before timeout. The handbook gives no 2,600 lb stall speed for direct comparison.

With 75% lever, clean, at 3,150 lb, the left turns peaked at 70.56° aft and 60.06° forward. Bank angle is measured from level. Measuring only the additional roll after the break would have missed these excursions. This is a stress test with delayed release and added recovery power. Assess both the entry and recovery pilot before assigning the cause to the airframe.

The second pilot tracks bank angle with Euler roll rate, corrects sideslip more actively and neutralizes lateral input on detecting the break. The 1.5 s hold and powered recovery stay in place. All 16 cases and six extra left turns passed on the same aircraft. Pre-break tracking errors ranged from 1.01° to 2.50°. In the idle turns the indicated break speed differed from the nominal POH columns by −2.10 to +1.66 kt. The maximum bank into the turn was 58.40°, the maximum in the opposite direction 3.58°. Confirmed recovery took 9.29–11.98 s from detection, with 67–187 ft of altitude loss.

| Clean left, 75% lever | Original pilot | Revised, three repeats at ~93 ms per update | Revised, ~101 ms |
| --- | ---: | --- | ---: |
| 3,150 lb, aft | 70.56° | 42.12°, 49.34°, 53.92° | 51.47° |
| 3,150 lb, forward | 60.06° | 57.45°, 49.10°, 58.40° | 46.39° |

The left turns produced about 128 hp at detection. The original aft run had already reached 42.36° at detection with 86% and 57% of the two wing areas reporting separation. In the first repeat the values were 30.93° and 45% on each side. The comparison implicates the approach and control timing in the large excursions. The modest 1.60° margin and scatter among repeats still merit attention. No wing or artificial roll correction was applied.

#### Prompt recovery with power held constant

All 28 scheduled [coordinated turns](../../tools/sr20g6/stalls.md#separating-pilot-tracking-from-roll-at-the-break) and four repeats completed at 3,150 lb. The pilot began unloading within 61–66 ms of detection, held the power lever fixed and delayed rolling level until flow reattached. The results below keep the ±3° bank check through detection. The recovery endpoint requires two seconds clear and wings level within tolerance. Several idle-power runs were still descending, so the height figures are **losses to that endpoint**.

| Lever | Passed | Shaft power at break, % rated | Largest bank into turn | Longest time to endpoint, s | Height loss, ft |
| --- | ---: | ---: | ---: | ---: | ---: |
| Idle | 12/12 | −2.46 to −0.67 | 35.29° | 14.58 | 399–504 |
| 75% | 4/4 | 59.29–59.36 | 33.03° | 8.34 | 96–119 |
| Full | 14/16 | 74.72–75.17 | 40.21° | 8.95 | 56–183 |

All 32 trials stayed within 1.65° through the first 12% separation indication. The mean deceleration on each approach was 0.62–0.78 kt/s. Reattachment took 0.58–1.02 seconds after detection. The largest bank opposite the initial turn was 3.37°. All recorded aileron commands matched the pilot replay. Flight-time velocity integration agreed with distance to within 0.014%.

The two misses were the first aft, full-lever, full-flap turns. In the left turn the error crossed 3° 130 ms before detection, and the first recorded 80% aileron input followed 64 ms later. On the right it reached 80% 462 ms before detection and exceeded 3° 64 ms later. Peak errors were 3.27° and 4.04°. Four repeats with the same input limit reached 2.10–2.90° without saturating. None of these six runs failed the roll, recovery or timing checks. The first two misses remain in the score.

Raising the aileron command limit to 100% without changing the gains gave 31/32. All 31 passes used less than 75% travel. The only repeat that used more than 80% was an aft, full-power, full-flap right turn. Tracking error reached 1.49° by the first 12% separation sample. It exceeded 3° 124 ms before detection, when aileron first passed 80%. The peak error was 3.41° with 87.7% aileron and a maximum bank of 38.18°. Across the 32 flights, reattachment took at most 0.88 s and the maximum bank opposite the turn was 3.30°. The three misses in 64 flights all involved this loading and configuration. The extra travel did not prevent the third miss. The other flights give no evidence that raising the limit fixed the first two.

#### Fixed rudder in the turn

Keep the same aircraft, 3,150 lb, aft CG and ±30° bank. Each series has
eight centered-pedal turns and sixteen with the rudder held at the
selected offset. Each combination of direction, clean or full flaps,
and idle or full lever is represented. All releases were prompt.
The offset is a fraction of pedal travel, independent of ball position.
The pilot follows bank through the detected break. The earlier check
stops at the first sample with 12% separation.

| Pedal limit | Aileron limit | Passes through break | Largest tracking error through 12% / break | Worst bank into turn | Recoveries |
| --- | --- | ---: | ---: | ---: | ---: |
| 50% | 80% | 15/24 | 10.38° / 12.02° | 51.14° | 24/24 |
| 15% | 80% | 20/24 | 2.79° / 3.95° | 41.59° | 24/24 |
| 50% | 100% | 15/24 | 5.15° / 11.28° | 52.05° | 24/24 |

All nine original misses and the four in the reduced-pedal series
were bank tracking misses. Three cases with the larger offset were
already outside the ±3° screen at initial separation. All three used
full power and the same pedal direction as the turn. At full flaps
the errors at break fell from 12.02° to 3.10° left and 11.60° to
3.77° right. The smaller left input peaked at 3.15° just before
the break. Clean left fell from a peak of 7.21° to 1.63°.

The four reduced-pedal misses all used full flaps. The left turn at
idle with 15% right pedal reached 3.95° despite only 58% aileron.
The other three ran into the 80% aileron command limit. The left
turn at full power with pedals centered missed twice (3.50° and
3.59°), with 1.64° and 1.62° at initial separation. Centering the
pedals does not guarantee coordinated flight. These observations
describe sensitivity to pedal input and detection timing. They give
no support for an automatic wing-leveling force.

#### What full lateral travel changed

The third series allowed 100% roll input after pedal acquisition.
All nine misses were in bank tracking. Three began at or before
the 12% separation threshold and six after it. Seven of the nine
also missed in the first series. Only two turns reached the new
aileron limit. The full-power, full-flap right turn with right pedal
improved from 11.60° maximum error to 3.72° with 88% lateral input.
The corresponding left turn stayed outside the screen even at the
limit. All 24 turns recovered in 14.37 s or less.
The review checked the original 50% pedal limit and replayed the lateral commands.
The maximum pre-separation error below includes the first sample
with at least 12% of main wing area reporting separation. The next
column continues through detection. Maximum bank starts at detection
and includes recovery, so it can be smaller than the earlier peak
bank. All three entries used the same 30° left target with full
flaps, 3,150 lb aft and full lever.

| Left pedal / lateral input limit | Power at detection, % | Error through separation | Error through detection | Seconds at lateral limit | Maximum bank |
| --- | ---: | ---: | ---: | ---: | ---: |
| 50% / 80% | 75.56 | 10.38° | 12.02° | 5.87 | 47.58° |
| 15% / 80% | 75.30 | 2.79° | 3.15° | 0.06 | 37.32° |
| 50% / 100% | 75.50 | 5.15° | 11.28° | 4.00 | 52.05° |

At full lateral authority the 3° crossing preceded the separation
threshold by 5.68 s. Both wings still reported zero separated area at
the crossing. The left aileron reached 12.5° and the rudder remained
at −10°. The clean left turn also reached 12.5°. Its 3° crossing
preceded the separation threshold by 2.87 s. Peak error reached 7°.
Increasing lateral travel alone did not keep these forced-slip
entries on the requested bank.

The centered-pedal, full-flap, full-power left turn reached 2.79°
with 74% roll input. It would have fit inside the first series'
80% limit. Its success does not demonstrate that a wider limit
corrected the earlier misses. At idle, full flaps and neutral pedal,
the right turn reached 3.21°. Error was only 0.99° at the separation
threshold and crossed 3° in the last 64 ms before detection.
Separate the timing of these deviations from the amount of remaining
control travel.

#### Light and forward loading

All 24 [elevator-stop diagnostics](../../tools/sr20g6/stalls.md#distinguishing-a-control-stop-from-separation) recovered in 9.15–10.79 s. Neither horizontal tail separated. The short diagnostic holds leave the original two timeouts on record.

| Loading | CG (in) | Idle, full flaps | Idle, half / clean |
| --- | ---: | --- | --- |
| 2,400 lb solo | 142.18 | Elevator stop | Stop / stop |
| 2,500 lb solo | 142.57 | Elevator stop | — |
| 2,600 lb, front seats | 142.30 or 142.92 | Elevator stop | — |
| 2,600 lb, rear passenger or baggage | 144.69 or 145.70 | Break | — |
| 2,850 lb, front seats | 143.45 | Elevator stop | Break / break |
| 2,850 lb with baggage | 148.03 | Break | — |
| 3,150 lb, both loadings | 145.65 or 147.85 | Break | — |

At 2,600 lb and 142.92 in, changing entry deceleration from 0.65 to 1.4 kt/s or increasing trim to 0.40 still gave a control stop. Changing only the full-flap pitching moment from −0.400 to −0.380, −0.360 or −0.340 also ended at the stop. At −0.306 there was a break at 56.27 KIAS. This establishes sensitivity to flap moment. The light solo case also reaches the elevator stop clean, and no measured light-weight criterion here requires a break. Keep the original airframe until there is independent evidence for a change.

#### Roll control at full aft travel

The [crossover pilot](../../tools/sr20g6/stalls.md#roll-control-at-full-aft-travel)
uses the same five-second elevator stop, then commands 15° one way and
15° the other. It limits lateral input to 50% and allows up to seven
seconds per leg. Both are simulator pilot choices. With the elevator
still at its stop, 8 of the 14 approaches completed both legs. All 14
recovered after pitch release. The reported recovery allows continued
descent.

| Loading | Flaps | Left to right, s | Right to left, s or bank when time expired |
| --- | ---: | ---: | ---: |
| 2,400 lb solo | 0% | 5.57 | 6.52 |
| 2,400 lb solo | 50% | 5.76 | Break before first turn |
| 2,400 lb solo | 100% | 6.47 | 13.36° left |
| 2,500 lb solo | 100% | 6.45 | 13.26° left |
| 2,600 lb forward | 100% | 6.45 | 13.17° left |
| 2,600 lb front pair | 100% | 6.14 | 14.31° left |
| 2,850 lb front pair | 100% | 6.36 | 13.55° left |

The times start when the first bank is reached. No wing element was
flagged as separated during any of the five timed-out full-flap
reversals. At 2,600 lb forward the left aileron initially reached
about −6.2°. The pilot had reduced its input to 13% by the time the
timer expired. Roll rate was still about 3°/s to the left.

The directional difference was already present halfway through the
reversal. For all five full-flap pairs, the time from the first bank
to wings level was 3.43–3.76 s rolling right and 4.07–4.48 s rolling
left. The time through the central 20° of bank was 3.18–3.47 and
3.59–3.88 s respectively. These times interpolate the signed bank
crossings between consecutive readings. Peak bank rates reached
6.93–7.48°/s right and 5.65–6.09°/s left. Both directions used the
entire permitted half-stick input. Peak left aileron deflection in
the direction of the reversal was +6.31° and −6.19° respectively.

The half-flap pair shows how the phase boundary affects classification.
In one approach 11.6% of wing area was flagged at the end of the hold.
The fraction exceeded 12% with sink over 800 ft/min 0.83 s later.
In the other, 17.1% was flagged with 804 ft/min of sink after 4.59 s at
the stop. This triggered the test's break criterion before lateral input.
Pitch rate then was −1.72°/s and bank was −0.33°. No right-to-left
crossover time is available for that entry.

#### Full aileron available at the elevator stop

On a second set of 14 approaches, the pilot could use full aileron.
It retained the original bank targets, rate limit, damping, yaw
correction and seven-second limit. Thirteen completed both legs.
The light, half-flap approach scheduled to turn right first again met
the break criterion during the entry.

All ten full-flap reversals finished. The measured input exceeded half
travel by more than 0.001 for 2.50–2.98 seconds per reversal and reached
both mechanical limits across the series. None showed separation in
the monitored wing elements during the reversal.

| Full flaps, five loadings | Left to right | Right to left |
| --- | ---: | ---: |
| Reversal time, s | 4.76–4.91 | 5.38–5.53 |
| Time to wings level, s | 2.38–2.55 | 2.64–2.87 |
| Time through the central 20°, s | 2.50–2.62 | 2.65–2.79 |
| Peak bank rate, °/s | 9.68–10.36 | 8.52–9.32 |
| Peak absolute sideslip, ° | 3.92–4.37 | 4.43–4.80 |

The extra travel resolved the five full-flap timeouts. The directional
difference remained, with greater sideslip than at half travel
(2.17–2.61° and 2.90–3.23°). This also involved larger rudder inputs.
The test used independent pitch and roll axes. It cannot establish
the simultaneous travel or forces available on hardware.

Reversing the order of the two light half-flap entries added two
observations. The first reached the break criterion 4.57 s into the
hold. The next completed the hold and reversed in 4.55 s. In all six
half-flap approaches at 2,400 lb, speed at full elevator was within
60.47–60.51 KIAS. The three early detections coincided with the runs
scheduled to roll right first. The pilot does not use that direction
until after classifying the entry. All three detections occurred with
22.7% left and 11.6% right wing separation, 17.1% combined, and less
than 0.4° of bank. The other three reached five seconds with 11.6%
on each side. These observations cannot establish a control-direction
effect or a repeatable dependency on test order.

#### Holding full aft after the break

The other 14 entries were wings level. At 3,150 lb the pilot tried
both loading presets with all three flap positions at idle and full
lever. At 2,600 lb the pair used aft loading and full flaps. The
measurements below include every run. A break can follow a reduction
in load while climbing. It need not involve a sudden pitch down.

| Lever | Passed | Time at full aft, s | Peak bank in hold | Time to reattach after release, s | Height lost through recovery, ft |
| --- | ---: | ---: | ---: | ---: | ---: |
| Idle | 7/7 | 2.04–2.06 | 0.20–0.84° | 0.69–0.88 | 128–380 |
| Full | 6/7 | 2.00–2.06 | 1.69–5.79° | 0.69–13.02 | 53–138 |

In the 3,150 lb aft, half-flap, full-power case the pilot held bank
within 3.29° through the hold. On release it kept 20% back input and
withheld aileron until the detected separation fraction fell below 3%
with at least a 3° reduction in angle of attack. About 1.76 s after
release, 41% of the left wing and 11% of the right were still flagged.
At 10.6 s the left side alone was flagged and bank was 39° left. Bank
reached 47.06° left before the recovery finished at 20.43 s, exceeding
both the 30° and 15-second checks. These are limits of the test.

Three powered tests also had transient horizontal-tail flags. With
forward loading and flaps up, the first three samples on release were
flagged, peaking at 35% of modeled tail area. With aft loading at the
same weight, the clean and half-flap cases showed a peak of 26.7% and
4.5% respectively **during the hold**. These are simulator element
flags. They do not identify the real aircraft's tail flow. Keeping
power fixed, a repeat with neutral pitch input after release isolates
the recovery pilot's contribution.

#### Releasing pitch input at full power

The [recovery pilot](../../tools/sr20g6/aft_control.py) flew seven
additional full-power holds with neutral pitch input on release.
Six passed, the same count as in the original seven with 20% back
input. **Different cases failed.** Four further flights at each of the
two sensitive configurations brought the count to three per input
below. These rows include the corresponding original flights.

| Weight, aft loading | Flaps | Back input | Peak bank during hold | Peak left bank after release | Time to reattach, s | Passed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3,150 lb | 50% | 20% | 2.73–3.49° | 47.06–52.70° | 12.89–18.03 | 0/3 |
| 3,150 lb | 50% | 0% | 3.29–4.32° | 7.08–9.36° | 0.75–0.81 | 3/3 |
| 2,600 lb | 100% | 20% | 4.23–7.45° | 11.71–18.98° | 0.93–1.06 | 3/3 |
| 2,600 lb | 100% | 0% | 1.33–18.18° | 5.21–37.07° | 0.68–0.75 | 2/3 |

Replay verified all 1,272 input samples through reattachment
in the 59 full-aft exercises, including the lateral tests above.
The commanded change gave −7.18° versus −2.72° of elevator at
+0.16 trim. Both pilots kept the lever full and aileron centered
during this interval and applied the same sideslip feedback. At
gross weight both sets started recovery with 3.62–5.70°/s of left
roll. Keeping 20% back input prolonged wing separation. All three
of those recoveries exceeded 20 s. Neutral input kept recovery
under 5.5 s in all three.

In the light case with 37.07° peak left bank, the wing separation
flags already differed by more than 15 percentage points for a
continuous 1.38 s before release. The pilot reached its half-travel
aileron cap on 13 samples. Bank was already 18.18° left and roll
rate 19.91°/s left at release. Changing the recovery input cannot
explain the earlier departure. Entry states varied between runs.
These simulator stress tests do not give a probability of a wing
drop or a real-world recovery recommendation.

#### Input travel with spring trim

At +0.16 trim the [estimated spring offset](../../tools/sr20g6/forces.md#usable-travel-with-trim-following)
leaves 90.19% aft input on a unit-scale axis. The corresponding
elevator limit is −22.81°. Before the break, 57 of the 91 completed
stall approaches exceeded that estimate by more than 0.002 of an
axis. These include 37 of 67 ordinary approaches, 14 of 16 turns and
six of eight aileron tests. The two rejected approaches are excluded.
The flight tests directly command the virtual controls. The result
does not establish how much physical travel the installed device has.

### Shared G1000 drawing checks

The standby display uses the installed bitmap font at additional scales
and angles. Ordinary instrument text still uses unit scale. For a
regression comparison, build the original and revised
[`xplane-g1000`](../../crates/xplane-g1000/src/widgets.rs) separately,
with the same locked dependencies and installed ProFont. Set
`G1000_FRAME_DIR` to a new directory for each build. Run
`cargo test -p xplane-g1000 --all-features -- --ignored` in each.
All four optional rendering tests passed on both. The 26 complete
DA40 and C182 frame buffers matched byte for byte, including alpha.
This checks other users of the shared text code. It cannot establish
the placement, legibility or behaviour of the Field display itself.

### Electrical continuity

Three of four [stationary observations](../../tools/sr20g6/electrics.md#power-continuity-with-the-engine-stopped) on 1.37G captured propeller recoil to −50.6 through −53.2 RPM. The pitch trim breaker stayed open in the model. X-Plane's failure flag cleared in every one of the 11 samples below −30 RPM and in no others. The interruptions lasted at least 86–126 ms. The fourth observation never dropped below −0.48 RPM and kept the breaker effective. No trim command was sent in these four tests.

## Compiled plugin comparison

The [host tests](../../tools/sr20g6/README.md) load the Windows plugin
binary. The host drives inputs, clocks and plugin callbacks without
launching X-Plane. The 1.38 results below use SHA-256
`57c79448778a31f05a8eef2ee84437544cb6afe1cb87e906c51707078a6a973d`.

| Check | 1.37G | 1.38 |
| --- | ---: | ---: |
| Original named scenarios | 114/114 | 114/114 |
| Additional electrical scenarios | — | 13/13 |
| Additional engine scenarios | — | 10/10 |
| Contract checks over 11 plugin starts | 343/343 | 373/373 |
| Initial isolated BAT 2 estimate, minutes | 83.72 | 30.29 |

The original scenarios retain their checks. The additional cases
include simultaneous and individual override loss, propeller recoil,
fuel metering, cold oil pressure, panel power, alternator trips, trim
motor current, convenience lighting and BAT 2 depletion. The contract
now includes standby display dependencies and narrows the BAT 2
estimate from 30–120 to 30–32 minutes. These are separate tests
from the [timed discharges](../../tools/sr20g6/electrics.md#bat-2-calibration-in-138).
A displayed estimate cannot establish when a display actually goes dark.

## Recovery checks during validation

The owner monitor exited early once during the 1.38A governor
session. The launcher remained alive, shut down X-Plane and restored
the protected state. A session file had briefly been unavailable
while the launcher replaced it. The [monitor's reader](../../tools/flight-test-harness/scripts/Read-SessionRecord.ps1)
now shares the file for replacement and retries an I/O failure for
up to about a second. It still rejects corrupt or empty records.
The Field launcher checks that its monitor remains alive.

The harness preflight exercised a busy file, an absent file, invalid
JSON, atomic replacement and process identity checks. Three separate
failure probes on 1.38B also passed the recovery checks.

| Injected failure | Observed outcome |
| --- | --- |
| Error after preparation | Launcher handled the error and restored the installation |
| Owner exited after preparation | Monitor detected the missing owner and restored the installation |
| Error immediately after starting X-Plane | Web API was unavailable. After 60 s the harness stopped its own process by verified identity and restored the installation |

The last test had an unclean shutdown. It supplies recovery evidence
only. Each probe left the 120 protected files unchanged. The 203
package files of both 1.37G and 1.38B also matched their manifests
afterward. No test involved the landing worker for other aircraft.

One later checklist session shut down cleanly but initially failed
to return the scenery directory. A recursive result scan overlapped
shutdown and could hold open a directory in the parked tree. Both
the original attempt and the monitor reported access denied. After
the read ended, the harness recovery command restored the original
235 entries, 79 links and 125 state files. Separate verification
matched all 120 protected files and the 203 trial files. The reader
now selects only named files under numbered card folders. The
checklist failure remains part of the [idle evidence](results-1.38.md#electrical-load-and-idle-speed).

## Testing the power-lever TO/GA switch

Use the [native button test](../../tools/sr20g6/toga_card.py) in a
dedicated 1.38 session. It exercises the command assigned to the
power-lever manipulator, then one of the two G1000 NOSE buttons.
Test both directions. The [Perspective+ combination-mode table](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=422)
gives a 7° pitch reference and wings level for both modes. The
[selection logic](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=431)
distinguishes the ground and airborne cases and describes automatic
altitude arming with at least 400 ft to climb. The
[airborne example](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=433)
describes pitch hold after a NOSE adjustment.

* On the ground start a fresh stationary scene at idle with the brake
  set, servos and director off. Preselect 3,000 ft.
* In the air prepare a fresh paused `trial.py --case cruise --alt 6000
  --map 22.3 --rpm 2500 --wb-route --offset 0` with the same aircraft
  and version before each observation. Require HDG and ALT. In
  `manual` first use AP DISC. In `engaged` leave the autopilot in
  HDG and ALT to observe the mode change while clear of terrain.
  Preselect 7,000 or 6,200 ft. For the latter record the arm state
  without assuming the inverse of the 400 ft rule.
* Check the selected pitch setting, indicated flight director pitch
  and roll, mode codes and servos separately. Keep the last 0.6 s of
  each 3 s selection as an early observation. The 0.05° setting,
  0.25° pitch and 0.5° roll tolerances are simulator review criteria.
  Pause and capture the pilot display, then verify the response to
  the assigned NOSE command. Keep the command record and screenshot
  hash. A valid recording may still show a mode discrepancy.
* Restore the selected altitude and leave the disposable scene paused
  with the director and servos off. Reload for the next case. Run
  `toga_card.py review` with the saved `toga.json` paths.

The [POH balked landing procedure](https://mikegoulianaviation.com/wp-content/uploads/2022/11/G6-SR20-POH-Equipped-with-Perspective-Avionics-Reissue-A-copy.pdf#page=140)
and the [scripted flap and power comparison](verification-1.38.md#warm-go-arounds-on-k-with-two-distinct-flap-movements)
are separate. This test does not advance the power lever in flight,
fly a coupled approach, sequence an instrument procedure or test the
transition at 400 ft above the ground.

### Settling time and the failed airborne connection

At three seconds the ground bars were still pitching up at about
2°/s. Both original K runs read 13° at the native pitch setting,
with a director indication near 4.5° over the last 0.6 s. A parked
PFD capture showed GA on both sides of FD. No altitude capture
armed with 2,823 ft left to climb. The first follow-on airborne
reader stopped before any command because it lacked the dataref
catalogue. The corrected reader fetches a fresh catalogue and
verifies the aircraft path before touching any control. Retain
the two original captures and the failed reader in the session
record. Neither short run establishes a settled pitch.

Use [the extended test](../../tools/sr20g6/director_response.py)
to record seven more seconds before the original observation
window. Verify the same six profiles in `observe` mode, including
the 0.6 s final interval and the instrument captures. For the
separate K experiment only, with a running engine at idle, brake
set, servos off and the wheels on the ground, try each of two
inputs alone and together after the native switch. One changes
the native TO/GA pitch setting to 7° and restores it after
disconnect. The other presses the native altitude-arm command once
with the selected altitude at least 400 ft higher. Check both
axes, arm status and director output after settling. Exclude
all three deliberate interventions from the aircraft score.
The [X-Plane autopilot interface](https://developer.x-plane.com/article/accessing-the-x-plane-autopilot-from-datarefs/)
distinguishes armed altitude capture from active vertical modes.
This comparison does not write the autopilot state bit field.

## Testing a residual installation loss in climb

The [motion check](../../tools/sr20g6/climb_motion.py) replays all
31 climbs from one build. It retains the published target and original
score. It also fits height against the 15 measured sample times, once
using geometric height and once using pressure altitude. For each row
it reports the change in true airspeed squared divided by twice
standard gravity as a separate rate. The handbook comparison stays
in ft/min of climb.

On 1.37G, 27 of 28 standard-day indications exceeded the reference.
The mean difference was +25.66 ft/min. Fitting geometric height gave
+24.96 ft/min. The largest change in any of the 31 scores from using
geometric height was 1.37 ft/min. Pressure altitude behaved differently
in nonstandard air. On the cold 10,000 ft light case the pressure
slope gave +92.91 ft/min while geometric and indicated climb gave
+65.20 and +65.88. Keep the original comparison and use the slopes
to diagnose the difference.

### Forecast before simulator testing

Use only the original five climb fit points on 1.37G to estimate a
single loss fraction. At the recorded thrust, speed and mass, a small
additional fraction of propeller thrust changes the power available
for climb by that fraction times thrust times speed. Divide by weight
to estimate the change in vertical speed. Least squares gives 1.586%.
Omitting one point at a time gives 1.295–1.830%. Test 1.5%. This
calculation holds the original flight state fixed. It cannot account
for a change in speed, drag, engine load or the pilot's response.

The proposed curve blends with the existing takeoff loss, then fades
from 1.5% to zero between advance ratios 0.65 and 0.75. The G climb
points covered 0.490–0.666. Cruise started at 0.765. These ranges
informed the choice of limits. The remaining points are regression
checks. They are not independent validation of the shape.

| G climb subset | Points | Original mean absolute error, ft/min | Projected mean absolute error, ft/min |
| --- | ---: | ---: | ---: |
| Original fit | 5 | 22.66 | 10.37 |
| Other original | 9 | 27.51 | 18.73 |
| Extra standard-day | 17 | 25.33 | 13.12 |
| All | 31 | 25.53 | 14.30 |

The projection improves 23 absolute errors and worsens eight.
It predicts a change in overall bias from +25.44 to +3.72 ft/min
and a maximum absolute error of 44.33 against 65.88. The predicted
bias at standard temperature remains +12.11 at 2,600 lb and becomes
−4.33 at 3,150 lb. No mass, flap or altitude switch is proposed.
Keep the original takeoff and landing gates, review the individual
climbs, compare both loads, and repeat the full-power handling
checks on the new build before drawing a conclusion.

### Bench check of thrust and tail moment

The first V bench run passed the thrust tests but missed five
moment checks in the plugin contract. The existing check assumed
the full positive propeller thrust reached the tail after the
takeoff loss had faded. The airframe adapter passes **net** thrust
to the tail model. Retain the old isolated transfer test with loss
set to zero. Use a [second installed test](../../tools/sr20g6/tests/contract.py)
with the ordinary 0.17 setting. Both run at 2,500 RPM. For the
installed case at 1 kg/m³, clean and at 6° incidence, these are
the expected values before adding the host's −25 N·m.

| Speed, m/s | Propeller, N | Loss, N | Predicted pitch moment, N·m |
| ---: | ---: | ---: | ---: |
| 48 | 2,000 | 30.000 | 2,109.68 |
| 55 | 1,650 | 11.530 | 1,500.04 |
| 45 | 710 | 10.650 | 769.29 |

The first case reaches the pressure limit. The other two
exercise the upper fade and the constant residual. Verify the
moment disappears at full flap, that the host contribution
remains after release and that the installed case recovers after
replay. The same test binary passed all 12 contract scripts when
these two expectations were separated. No adapter or gain changed
to make this comparison pass. The [independent flight replay](../../tools/sr20g6/installation_trace.py)
uses thrust, RPM and true airspeed together. It excludes weak and
negative thrust and reports sampling disagreement separately
from the performance and handling scores.

## Moving flight-director checks on K and V

Use [director_flight.py](../../tools/sr20g6/director_flight.py)
in the hidden harness with a fresh 1.38 scene for each mode. Only
the K and V trial paths are accepted. Use normal clock and distance
settings, manual pilot axes, servos off and the standard loading at
3,150 lb. The test sends the native switch command and reads the
returned modes. Only the aircraft under test can change the pitch
reference or request altitude arm. Report the original native
setting after disconnect separately from the pre-test altitude bug.

* In `takeoff` select 3,000 ft and TO/GA at full power before brake
  release at Caldwell. Fly the unchanged runway pilot through 50 ft.
  Switch to the airspeed pilot and retract the half flaps in positive
  climb above 50 ft at 85 KIAS or more. Approach 96 KIAS and continue
  past 525 ft above local terrain relative to the parked reading.
  Record both axes, ALTS and the airspeed bug before, at and after
  400 ft. Keep the full sequence of mode changes. The pilot does not
  arm a lateral mode or command FLC. This checks a bare TO selection.
* In `go` establish a three-degree descent at 81 KIAS, full flaps,
  aft test loading and fixed pitch trim. Select 9,000 ft and TO/GA.
  Apply full power, select half flaps at full throttle and use the
  standard 50 ft obstacle, speed and positive-climb gate to retract.
  Record 32 seconds including the clean climb. No procedure is loaded.

Keep the switch test separate from the runway and handling scores.
Require uninterrupted director modes after the first 0.65 s through
the runway crossing or the full go-around. Report any target or arm
changes within those periods. A separate trace after the crossing
permits automatic transitions and records their height. Reject
lost ownership, clock changes, invalid samples or time gaps of half
a second or more. Check the restored altitude bug and director release
and leave the scene paused after restoring pilot controls. These
indication checks cannot verify the physical lever, forces or
navigation sequencing.

## Post-contact pilot comparison

The original 22 °C maximum-braking landing showed a rapid pitch
decrease after the first main wheel touched. In the 1.37G trace the
pilot input was 0.90 aft immediately before that decision and the
first new demand was 0.45. About half a second later the pitch
rate was near −20°/s. The nosewheel was still clear of the runway
and the brake demand remained close to zero. A replay of all 2,159
pilot decisions reproduced the commands. The main impact peak of
1.734 g occurred 0.038 s after first contact, well before the nose
lowered. Keep these events separate.

Use [rollout_response.py](../../tools/sr20g6/rollout_response.py)
in a dedicated session with the flight-loop touchdown observer.
The four 3,150 lb, forward-loaded trials at Caldwell all start on
the same final in calm air. They use 22 °C, full flaps, the original
50 ft roundout and the later maximum-braking pilot with gradual
pedal application. The alternate pilots change one input starting
at the first observed main contact. A positive fraction is aft.

| Pilot | Minimum aft demand from main contact |
| --- | --- |
| `original` | Original commands throughout |
| `ease` | Initial stick position minus 0.40 of travel per second |
| `hold` | Initial stick position for four seconds |
| `full` | Full aft for four seconds |

After four seconds both holds relax by half of full travel per
second. The original request always takes precedence if farther aft.
The original pilot still starts brake application and flap retraction
when all three wheels are down after the first quarter second.
Consequently those actions can occur at a different time even with
identical control logic. Run each variant in its own process.
Verify every command by replaying the timestamped inputs. Compare
first-contact speed, pitch and force, pitch rate before nose contact,
delay to nose contact, brake timing, wheel returns, frame-recorded
ground roll and the [one-second pitch comparison](recorded-1.38.md#pitch-during-deceleration).
Retain the distance and contact checks on these diagnostics. They
cannot replace the standard landing scores.

## Separate ground FLC and HDG tests

[director_button.py](../../tools/sr20g6/director_button.py) sends
the native PFD key after selecting TO/GA from rest. Each key gets
a fresh parked scene, 3,000 ft selected, engine idling, brake set
and no active override. Require both TO/GA axes and a flight director
with the servos off before the key. Log the status of each axis,
the airspeed and heading references, altitude arm and both mode
codes. Require stable readings for the last half second. Capture
the PFD between two paused readings and recheck the screenshot
hash. Turn the director off, restore the altitude selection and
pause before reloading.

Classify immediate activation, arming with TO/GA active and no
arm indication separately. If the key immediately replaces TO/GA,
that is a simulator limitation for practicing the armed sequence.
If a selection can be armed, repeat in motion to check the
400 ft transition. Both sets of tests send native commands. Pointer
hit testing requires a separate cockpit check.

## Checking the roll cue on the PFD

The selected roll command, aircraft bank and angle of the magenta
bars on a screenshot measure different things. A pilot can see the
bars tilt while the aircraft banks with the servos off. For a
wings-level command check whether the bars align with the drawn
horizon at the same instant.

Use [director_horizon.py](../../tools/sr20g6/director_horizon.py)
on the folders from the [selection test](#testing-the-power-lever-toga-switch).
It verifies the JSON sequence, capture hash and paused readings
through the pitch reader. The horizon measurement uses neither
attitude data nor a prior estimate of the bar angle. It samples two
50-column strips between the tapes and the magenta wings. It requires
a thin pale line supported by at least 45 columns on each side,
rejects ambiguous lines and limits the fit residual to 0.55 pixels RMS.
The reader is specific to this 1,296 × 759 pilot popup and small bank
angles. Three tests use synthetic coordinates to exercise tilted,
obscured, ambiguous and missing lines.

Compare that angle with the bisector of the two independently fitted
magenta wings. Report the difference in degrees, the column count and
the fit residual. Retain the [pitch comparison](verification-1.38.md#measuring-native-takeoff-and-go-around-guidance-on-k)
and logged bar commands separately. This measurement checks the
alignment of two visible symbols in a paused frame. It cannot tell
whether the attitude indication tracks actual bank without lag.

## Ground NAV and altitude preselection

The installed K and V cockpit objects each have a single manipulator
for the native TO/GA command and one each for the native PFD FLC,
HDG and NAV keys. The simulator trials send those commands. Their
results cannot establish how easy a switch is to find or actuate.

[director_nav.py](../../tools/sr20g6/director_nav.py) repeats the
parked selection with 500 ft and 600 ft set at Caldwell. Check the
actual indicated altitude in each fresh scene. The two margins
should straddle the 400 ft arming condition. The tests require
stable pitch, lateral, altitude-arm and flight director modes in
the final half second of each phase. Record the altitude arm state
*before* pressing NAV. Keep any unexpected arm outcome.

Then press the native NAV key and record GPS and HSI flags,
deviation, lateral modes and the annunciations on a paused PFD.
The pilot leaves the available route and CDI source alone. Report
GPS availability separately. An empty route or invalid source
cannot establish how a valid departure leg sequences. Switch the
director off, restore the altitude preselection and verify the
paused state. Keep NAV results separate from HDG and FLC because
the native NAV and GPSS readbacks distinguish armed and captured
states.

## Measuring brief trim taps

The [original trim pilot](#go-arounds-using-the-trim-switch)
occasionally finishes the task without a long press. In the first
K flight at 3,150 lb and mid CG, the longest approach command
lasted 0.282 wall seconds. The longest climb command lasted 0.213 s.
The remote reader saw at most five moving samples on approach and
four in climb. The original score requires six. Preserve the rate
miss even if a separate measurement succeeds.

Repeat that loading with the same pilot in two disposable copies,
`r138w` from K and `r138x` from V. Use the 203 parent files
unchanged and add only a [read-only trim observer](../../tools/sr20g6/tests/trim_probe.cpp)
under `plugins/TrimProbe/64/win.xpl`. Its SHA-256 is
`8f6cffd69bb0a01fd90ffb6e6c78cc1aeedc1481bd86d42841c572795256cbf1`.
The observer has no control or command imports. A 184-frame
host test yielded 368 callbacks and two sets of 12 moving frames.
The reader found the one deliberately missing interior motor
current sample on the second press.

With the test pilot in control, pair the callbacks before and
after each flight-model update. Read simulator time, pitch trim,
breaker current, weight and flap position in the second callback.
Buffer the observations. Once paused or released, log a continuity
summary, the first and last frames, all movement and current
samples and two neighbors on each side. Reject missing pairs,
overflow, invalid states or clock gaps greater than 70 ms.

[trim_frames.py](../../tools/sr20g6/trim_frames.py) checks the
original pilot hash, simulator clocks, control restoration,
flight score and complete command sequence. Match every movement
to one switch press in order, using direction, time, configuration
and endpoints. Require at least six moving frames per pulse,
exclude the first and last from the rate and check the original
2 units in 17–23 s screen. Record any lost motor current inside
the measured interval. The commanded duration uses wall seconds
and cannot be used as the denominator for travel in simulator
seconds. Preserve the two verdicts separately.

## Ground NAV and the altitude threshold

In a new, brake-set KCDW 22 scene, use
[director_nav.py](../../tools/sr20g6/director_nav.py) once
at each selected altitude of 500 and 600 ft. Record the actual
difference between the selection and pilot altimeter on that
run. The two values bracket a 400 ft climb. Record the status of
both TO/GA axes, the pitch target, armed altitude capture, selected
CDI, GPS readiness and lateral arm and capture indications before
and after pressing NAV. No source or flight plan is specified by
these two runs.

For a positive GPS control use
[director_direct.py](../../tools/sr20g6/director_direct.py)
only in a separate parked test with the GPS already selected and
empty at KCDW. Enter a temporary Direct-To KMMU through the native
GCU, check the identifier, valid indications and distance and use
the 600 ft selection. Reject a source change, missing guidance,
unexpected commands, cleanup failure, changed PFD capture, pilot
intervention or servo engagement. Do not save the leg. Require the
session's protected file checks after shutdown.

Inspect the captured PFD between the two matching status samples.
Report lateral capture, lateral arming and altitude arming
separately. An active GPS mode on an on-course direct leg cannot
demonstrate arming on an intercept or a later change at a particular
height above the runway.

### Regression on the 1.38V installation loss

The [complete comparison](verification-1.38.md#complete-handbook-comparison-on-v)
retested all 82 points. The 31 indicated climb rates gave a
14.35 ft/min mean absolute error against the 14.30 forecast.
Preserve the eight points whose absolute error increased from K.
The two warmer-than-standard clean climbs at 3,150 lb remain
a particular limitation. Keep the independent [cruise matching
method](recorded-1.38.md#matched-cruise-across-three-builds)
separate from the handbook results.

### Separating approach height and nose lowering on V

Hold the flight model and its two physics steps fixed. Use the
normal speed, observed V package. Exclude the following pilot
comparisons from the 58 ordinary runway checks.

* Fly the full 16-condition [height and aft command comparison](../../tools/sr20g6/landing.md#changing-the-roundout-and-aft-command-together)
  twice, reversing order. Compare at the same temperature, load
  and roundout. Require separate external and frame roll errors
  and total distance, all within 10%. Keep every independent flag
  and report any sensitivity to the old 5% and 7% limits.
* Use the [surveyed threshold plan](../../tools/sr20g6/landing.md#using-a-measured-threshold-on-handling-flights)
  to fly a further 12 calm, ISA, mid-CG trials twice in opposite
  orders. Test the same height scales at Caldwell, Westchester
  and Newark. Use both the frame descent and surveyed closing rate.
  Keep the original sink limit and the all-contact skid test.
  The surveyed elevation replaces only the approach height seed.
  No POH distances are available for this handling comparison.

For both experiments, check for duplicate traces, match every
recorded pilot input, preserve individual failures and keep
the original frame observer active on every flight.

## Fixed pilot for the five-airport check

Use the [recorded departure schedule](../../tools/sr20g6/takeoff.md#repeating-the-48-departures-with-an-airspeed-cue)
on U and V. The rule was chosen from the timing and U rate
comparisons before completing the separate V rate test. At
3,150 lb the 0.32 limit avoided all returns on U. At 2,600 lb
the 0.38 limit kept more distance margin at cold Caldwell. The
[private recorder comparison](recorded-1.38.md#how-much-of-the-pitch-difference-follows-the-pull-rate)
shows that neither rate fully explains the observed pitch rise.

Use this same rule at all five fields with the two original
loading points. Repeat the 48 normal-speed takeoffs per build,
including 15 cold heavy Caldwell and nine heavy ISA Newark
departures. The trial changes the pilot only. Check the two
distances independently against ±10%. Keep the separate speed,
grade, contact, control, configuration, recorder and sampling
checks. Compare matched cases even when the first departure
distance passes and the final departure is late. Keep every
original score.
