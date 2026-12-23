# POH validation matrix and the 1.20 engine deck

**Simulator use only.** These are observations in X-Plane 12.4.5 on Windows x64. They describe a trial build, 1.20, flown from a copy beside the installed 1.19 aircraft. They are not real-world performance data.

Up to 1.19 the flight model was checked at one cruise point and two climb points, and each was also a tuning target. The original matrix has 31 points from the handbook's cruise, climb and balked-landing tables. Ten were used to fit the 1.20 model. The other 21 retained the label `hold` even when they informed later changes. Keep the original set as a regression check.

## Standard-day coverage in 1.38

Run `matrix.py list --group coverage` for the separate 51-point
extension. This selection uses all remaining standard-day cruise
rows and every remaining interior standard-day climb row at both
weights, including the half-flap and full-flap tables. No result
from a flight determines which cards to include.

| Condition | Original | Extra | Total |
| --- | ---: | ---: | ---: |
| ISA cruise | 14 | 34 | 48 |
| ISA climb, interior altitudes | 11 | 17 | 28 |
| Off-standard temperature | 6 | 0 | 6 |

The moving climb window can extend above or below its target.
At the ends of the table this could require extrapolation. For
clean climbs the extension stops at 12,000 ft, for flapped climbs
at 8,000 ft. All start at 2,000 ft or higher. Cruise uses the
original boundary checks at the edges. The engine deck already
uses published values across the range, so these new flights
check interpolation and the combined aircraft response. They
do not supply an independent aircraft reference.

Use `matrix.py run --cards NAME,NAME --retry 0` with the usual trial,
version, port and output options to split the coverage list over
several sessions. The default `all` group still flies 31 cards.
Use `matrix.py report --attempts` on the resulting matrix folders
to retain unsuccessful and repeated observations alongside successes.
Review the simulator logs and count each named point once when
reporting coverage. Preserve rejection counts separately.

For a second check, replay all 15 samples in every recording from
one build with [matrix_review.py](matrix_review.py). Supply the
matrix output directories, including every repeated attempt.

```powershell
python tools/sr20g6/matrix_review.py --group original $originalA $originalB
python tools/sr20g6/matrix_review.py --group coverage $extraA $extraB $extraC
python tools/sr20g6/matrix_review.py $originalA $originalB $extraA $extraB $extraC
```

The reviewer requires the recorded revision of `trial.py`. It
recreates each target and load request, checks power control,
autopilot modes and active aircraft identity, then reruns the
flight scoring code. It compares the result to the stored sample
statistics, deltas and limits. Mixed builds and duplicate samples
are errors. A miss counts as a measured point, a rejected run does
not, and both prevent a clean result even after a successful repeat.
Check session shutdown, restoration and plugin logs separately.

## The cards

`matrix.py list` prints every card. Each is one [flight card](trial.md) at the named table row.

| Group | Cruise, 2,600 lb | Climb |
| --- | --- | --- |
| Fit, 10 | 2,000 to 10,000 ft at 2,500 RPM, high and low manifold pressure, and one full-throttle 2,700 RPM row | 3,150 lb at 2,000 and 8,000 ft, 2,600 lb at 6,000 ft, and 3,150 lb at 2,000 ft with flaps 50% and 100% |
| Hold, 21 | 4,000 to 14,000 ft, two more 2,700 RPM rows, 6,000 ft at ISA +30 and −30 °C, and the full-throttle 2,700 RPM row at ISA +30 °C | 3,150 lb at 4,000 and 12,000 ft, 2,600 lb at 2,000 and 10,000 ft, 2,600 lb at 6,000 ft with flaps 50% and 100%, 3,150 lb at 2,000 and 6,000 ft on an ISA +20 °C day, and 2,600 lb at 10,000 ft on an ISA −15 °C day |

A cruise card passes within 3 KTAS and 1.5 percentage points of rated power. A climb card passes within 75 fpm. Both references are interpolated at the altitude, temperature and manifold pressure the card measured. X-Plane's atmosphere gives less than the requested temperature offset at altitude. A card that asks for ISA +30 °C flies at about ISA +23 °C at 6,000 ft and is compared with the handbook at that temperature.

## Running it

Start one [Field session](../flight-test-harness/README.md#sr20-g6-field-edition) and fly cards through it. A card takes about two minutes, so a 36-minute session holds about fifteen.

```powershell
python tools/sr20g6/matrix.py run --port 8097 --out tmp/sr20g6/fit --group fit
python tools/sr20g6/matrix.py report tmp/sr20g6/fit tmp/sr20g6/hold
```

* `--acf` flies a trial copy of the aircraft, by its path under the simulator folder, instead of the installed one. The takeoff, landing, glide, stall and idle cards accept it too.
* `--set DATAREF=VALUE` applies a temporary value for one card and restores it. Such a card is a tuning diagnostic and the report marks it. Only the values listed as `TUNABLE` in `trial.py` are accepted.
* `standby.py` is a session step that runs commands dropped into a folder as JSON files, one at a time. It lets the next card depend on the last result without restarting the simulator. It stops when the simulator stops answering.
* `enginemap.py` steps the power lever and mixture in one level flight and records manifold pressure, power and fuel flow. `--isa` sets the temperature offset.
* A card that rolls into a turn in its first seconds is rejected as "Unstable air start". This happened on about one card in fifteen and is a start-up race in the scripted autopilot set-up. `--retry 1` flies it again.

## What 1.19 showed

Speeds and climb rates were mostly inside tolerance. Engine power was not.

* Four of sixteen cruise cards missed the power tolerance, by up to 5.4 points. The speed matched because the airframe had been tuned around that power.
* Leaned to best power, the engine made far more than the handbook. At 2,500 RPM, 23.4 inHg and 6,000 ft it made 81.4% against 70.7%.
* Full rich could not reach the handbook's fuel schedule on a hot day, so the ISA +20 °C climb card could not be flown.
* Light climbs with flaps were strong. The 2,600 lb, flaps 100% card was 122 fpm above the table.
* The condition model's power derate did nothing. It wrote `sim/aircraft/engine/acf_pmax_per_engine`, which X-Plane reads only when the aircraft loads. A worn engine made the same power as a new one.

## The engine deck

[`power.rs`](../../crates/sr20g6-core/src/power.rs) computes what the handbook says the engine makes, and the plugin's [`engine/adjust.rs`](../../plugins/sr20g6-field/src/engine/adjust.rs) trims X-Plane's engine to it. The aircraft still flies to the result. Nothing commands speed, attitude or climb rate.

**Power.** One plane through the cruise tables gives percent power from manifold pressure, RPM, pressure altitude and temperature. `generate.py` fits it from `poh/cruise.csv` and writes it to `book_data.rs`. Over all 144 table cells it is within 0.8 points on a standard day and 1.6 points at ISA ±30 °C.

**Fuel.** Below 75% the best-economy flow follows manifold pressure, altitude, RPM and temperature. The rule matches all 125 such cells within 0.15 gal/h. At 75% and above the tables hold 0.494 lb/hp/h. Full rich follows the handbook's maximum-power schedule, scaled for temperature.

**Mixture.** The mixture lever sets fuel strength relative to the best-economy flow. Power is the published figure from just lean of peak EGT to best power. Leaner than that it falls. Richer than best power it falls by 0.15 per unit of strength, which is 2.5% in a full-rich climb at 2,000 ft and 3.8% at 8,000 ft. That one slope was fitted to the three clean climb fit cards.

**How it acts.** Shaft power is trimmed through `sim/aircraft2/engine/max_power_limited_watts`. Power is proportional to it at every throttle setting and manifold pressure does not move. Fuel flow is trimmed through the four specific-fuel-consumption values, as before. Both trims close on the measured shaft power and fuel flow within about a second. The condition derate now multiplies the same power limit, so it works.

**Where it applies.** Above 2,400 RPM and 14 inHg. It fades out by 2,250 RPM and 12 inHg. Below that, at idle, taxi and low-power descent, X-Plane's own engine model is unchanged.

Each value in the deck is readable while flying as `sr20g6/field/deck_pct`, `deck_gph`, `power_trim`, `mixture_relative` and `mixture_strength`. The calibration values under `sr20g6/field/tune/` are writable for trials and are recorded with every card.

### Manifold pressure on a warm day

The first 1.20 build passed every standard-day card and then missed the ISA +20 °C climb hold card by 93 fpm. The cause was the manifold pressure the deck reads, not the deck.

X-Plane's manifold pressure follows air density. At a fixed throttle it is proportional to standard temperature over actual temperature. It is capped at 0.967 of ambient pressure plus about a quarter of the dynamic pressure. Wide open at 2,700 RPM it sits on that cap at and below ISA, and above ISA +5 °C it loses 0.35% a degree. At 6,000 ft and ISA +23 °C full throttle showed 21.9 inHg. The handbook prints the same manifold pressures at ISA −30, ISA and ISA +30 °C, and its full-throttle row there is 23.4 inHg.

Throttle sweeps at 2,000, 6,000 and 10,000 ft between ISA −16 and ISA +31 °C fixed the rule, and showed that `sim/aircraft/engine/acf_mpmax` scales the gauge while flying. Above ISA the plugin now raises that value until manifold pressure is back on the standard-day cap, or until the temperature term is gone. It was not fitted to a climb rate.

At 6,000 ft and ISA +23 °C full throttle at 2,700 RPM now shows 23.32 inHg, against 23.38 on a standard day. Lever position 0.72 shows 20.19 inHg, against 20.18. The power trim stays between 0.94 and 1.00 there, inside its 0.70 to 1.12 range.

At and below ISA nothing is written. On a cold day full throttle is right, but a given lever position below it shows about 6% more manifold pressure at ISA −16 °C than on a standard day, so the lever reaches the cap early. The applied scale is readable as `sr20g6/field/map_scale`. Writing 0 to `tune/warm_map` switches the correction off.

## The airframe

One value changed. Flap drag (`acf/_flap1_cd`) went from the donor's 0.048 to 0.0585. With handbook power the flaps 50% and 100% fit cards were 17 and 55 fpm above the tables. They are now 14 below and 13 above. The smaller flap lift of 1.26 leaves them at 20 below and 13 above (`SR20FE_FL3`), and the lift by flap position of 1.27 at 15 below and 17 above (`SR20FE_FR3`).

Body drag, the wing, the propeller and the rolling coefficient are as in 1.19. With handbook power they reproduce the cruise and clean climb tables, so the earlier fit of the airframe stands.

Trials that changed nothing and were dropped:

* Blade twist for a 200 kt or 250 kt design speed, and blades 20% narrower. Takeoff roll stayed between 1,561 and 1,570 ft. X-Plane's low-speed thrust follows shaft power and disc area, not blade shape.
* Blade chord and design speed written while flying. X-Plane reads propeller geometry only at load.

Wing span efficiency can be scaled for a trial with `sr20g6/field/tune/wing_e`. At 1.15 it added 45 fpm to the 2,600 lb climb. It is left at 1, which is off.

## Results

All 31 cards are inside tolerance on 1.20, with no temporary values set. Each figure is the flight's difference from the handbook at the conditions that flight measured. Cruise cards also give the difference in percent power. The POH column is the reference for the 1.20 flight.

| Group | Measure | 1.19 | 1.20 |
| --- | --- | --- | --- |
| Fit | Cruise speed, 5 cards | mean +1.2 kt, RMS 1.9, worst +3.2 | mean −0.2 kt, RMS 0.5, worst −0.7 |
| Fit | Climb rate, 5 cards | mean +21 fpm, RMS 30, worst +57 | mean −6 fpm, RMS 13, worst −19 |
| Hold | Cruise speed, 12 cards (11 on 1.19) | mean +0.9 kt, RMS 1.2, worst +2.0 | mean −0.4 kt, RMS 0.7, worst −2.0 |
| Hold | Climb rate, 9 cards (6 on 1.19) | mean +41 fpm, RMS 58, worst +122 | mean −4 fpm, RMS 29, worst −48 |
| All | Cruise power, 17 cards (16 on 1.19) | RMS 2.0 points, worst +5.4, four outside 1.5 | RMS 0.4 points, worst −0.7 |

| Card | Set | POH | 1.19 | 1.20 |
| --- | --- | ---: | ---: | ---: |
| `cr02-25-249` | fit | 144.1 KTAS | −0.7 kt, −1.4 pp | +0.3 kt, +0.0 pp |
| `cr06-25-223` | fit | 144.1 KTAS | +0.3 kt, +0.4 pp | +0.2 kt, +0.2 pp |
| `cr06-25-179` | fit | 122.7 KTAS | +2.6 kt, +2.4 pp | −0.3 kt, +0.2 pp |
| `cr10-25-200` | fit | 144.0 KTAS | +0.5 kt, +0.6 pp | −0.6 kt, −0.3 pp |
| `cr06-27-234` | fit | 154.0 KTAS | +3.2 kt, +5.4 pp | −0.7 kt, −0.1 pp |
| `cl02-3150-f0` | fit | 729.4 fpm | −6.9 fpm | −10.8 fpm |
| `cl08-3150-f0` | fit | 399.3 fpm | +9.0 fpm | −19.3 fpm |
| `cl06-2600-f0` | fit | 736.6 fpm | +25.1 fpm | +2.6 fpm |
| `cl02-3150-f50` | fit | 673.7 fpm | +21.2 fpm | −13.6 fpm |
| `cl02-3150-f100` | fit | 576.9 fpm | +56.5 fpm | +13.0 fpm |
| `cr04-25-252` | hold | 150.0 KTAS | +1.9 kt, +3.5 pp | −0.5 kt, +0.2 pp |
| `cr04-25-197` | hold | 127.9 KTAS | +1.7 kt, +1.1 pp | +0.0 kt, −0.3 pp |
| `cr08-25-216` | hold | 146.0 KTAS | +0.7 kt, −0.0 pp | +0.0 kt, −0.7 pp |
| `cr08-25-172` | hold | 123.8 KTAS | +2.0 kt, +1.4 pp | −0.9 kt, −0.7 pp |
| `cr12-25-185` | hold | 140.8 KTAS | +0.4 kt, +0.2 pp | −0.4 kt, −0.5 pp |
| `cr12-25-152` | hold | 120.0 KTAS | −0.0 kt, +1.1 pp | −2.0 kt, −0.0 pp |
| `cr14-25-171` | hold | 137.9 KTAS | −0.1 kt, +1.1 pp | −0.8 kt, +0.7 pp |
| `cr02-27-271` | hold | 156.0 KTAS | +0.9 kt, +2.1 pp | +0.0 kt, +0.7 pp |
| `cr10-27-200` | hold | 150.0 KTAS | +1.3 kt, +1.3 pp | −0.0 kt, +0.0 pp |
| `cr06-25-223-isa+30` | hold | 144.9 KTAS | +1.1 kt, +0.4 pp | +0.5 kt, −0.1 pp |
| `cr06-25-223-isa-30` | hold | 142.4 KTAS | −0.4 kt, −0.4 pp | −0.6 kt, −0.7 pp |
| `cl04-3150-f0` | hold | 627.6 fpm | −8.5 fpm | −17.1 fpm |
| `cl12-3150-f0` | hold | 176.1 fpm | +40.7 fpm | −6.5 fpm |
| `cl02-2600-f0` | hold | 992.4 fpm | +19.3 fpm | +9.6 fpm |
| `cl10-2600-f0` | hold | 479.2 fpm | +56.8 fpm | +9.1 fpm |
| `cl06-2600-f50` | hold | 714.7 fpm | +13.0 fpm | −48.4 fpm |
| `cl06-2600-f100` | hold | 545.3 fpm | +122.1 fpm | +44.1 fpm |
| `cl06-3150-f0-isa+20` | hold | 445.8 fpm | could not be flown | −30.0 fpm |
| `cr06-27-234-isa+30` | hold | 155.5 KTAS | not flown | −0.4 kt, −0.3 pp |
| `cl02-3150-f0-isa+20` | hold | 681.5 fpm | not flown | −27.4 fpm |
| `cl10-2600-f0-isa-15` | hold | 512.3 fpm | not flown | +30.8 fpm |

The standard-day cards and the two 2,500 RPM off-ISA cruise cards were first flown on the build before the warm-day correction. Eight of them were flown again after it and repeated within 0.1 kt and 4 fpm. The table shows the later flight where there are two. The last three cards were added after the ISA +20 °C climb card exposed the warm-day loss. They test the correction on rows that had never been flown.

Other checks on 1.20, each one flight:

| Check | Handbook | 1.20 | Difference |
| --- | ---: | ---: | ---: |
| Takeoff ground roll, 3,150 lb | 1,710 ft | 1,566 ft | −8.4% |
| Takeoff over 50 ft | 2,566 ft | 2,388 ft | −7.0% |
| Landing ground roll | 857 ft | 801 ft | −6.6% |
| Landing over 50 ft | 2,644 ft | 2,529 ft | −4.4% |
| Glide ratio, propeller windmilling, 100 KIAS | about 9 | 8.84 | |
| Stall, flaps 0%, aft CG | 71 KIAS, 69 KCAS | 70.6 KIAS, 68.7 KCAS | −0.4, −0.3 kt |
| Stall, flaps 50%, aft CG | 64 KIAS, 61 KCAS | 63.9 KIAS, 60.4 KCAS | −0.1, −0.6 kt |
| Stall, flaps 100%, aft CG | 60 KIAS, 57 KCAS | 61.7 KIAS, 58.8 KCAS | +1.7, +1.8 kt |

Takeoff roll was 1,568 ft and the windmilling glide 8.86 on 1.19, so both are unchanged. The takeoff and landing cards pass within 10%. Landing and glide were flown on the build before the warm-day correction. Both were flown on a standard day, where the correction writes nothing.

Raw records are in the simulator's `Output/performance-tests` folder: `SR20FE_M119a`, `SR20FE_M119b` and `SR20FE_P119c` for 1.19, and `SR20FE_X120b` to `SR20FE_X120g` for the trials and 1.20.

## Limits

* The hold cards show the fit generalises across the tables. They do not show the tables are right for a real aircraft.
* Takeoff is still 8% short of the handbook, as in 1.19, and the rolling coefficient is still three times the donor's. No propeller setting changed it. See [takeoff](takeoff.md).
* Climb is slightly too sensitive to temperature. The two warm climb cards are 27 and 30 fpm low and the cold one is 31 fpm high, 1 to 2 fpm per degree more than the tables. All three pass. Nothing was tuned to them.
* Flap drag was fitted at 3,150 lb. At 2,600 lb the flaps 50% card is 48 fpm low and the flaps 100% card 44 fpm high.
* The slowest cruise card, 15.2 inHg at 12,000 ft, is 2.0 kt slow at the right power.
* On a cold day the lever reaches full manifold pressure before the end of its travel.
* The deck covers the handbook's range. Idle, taxi, engine-out glide, stalls and landing use the same model as 1.19.
* One flight per card. Eight cards and the takeoff were repeated on a second build with the same aircraft file and agreed within 0.1 kt, 4 fpm and 2 ft.
* One trial session ended in a simulator crash. A calibration value was writable through a null pointer in a trial build. That build was removed, the plugin now checks the pointer, and the harness restored the installation.

## 1.24 regression (propeller installation loss, rolling 0.03, brake schedule)

The propeller loss fades out by J = 0.48; every matrix point flies at J ≥ 0.49, so the matrix should not move. Nine cards were re-flown, three on trial a124d (`SR20FE_SQ1`, `air-mx-*`) and six on the merged build r124b (`SR20FE_SQ2`, `r-air-mx-*`):

| Card | J | 1.20 error | 1.24 error |
| --- | ---: | ---: | ---: |
| `cl02-3150-f0` | 0.60 | −10.8 fpm | −9.9 fpm (−1.4%) |
| `cl02-3150-f50` | 0.55 | −13.6 fpm | −20 fpm (−3.1%) |
| `cl02-3150-f100` | 0.49 | +13.0 fpm | +8 fpm (+1.5%) |
| `cl08-3150-f0` | 0.64 | −19.3 fpm | −17.6 fpm (−4.4%) |
| `cl06-2600-f0` | 0.62 | +2.6 fpm | +2.7 fpm (+0.4%) |
| `cl06-2600-f100` (hold-out) | 0.52 | +44.1 fpm | +46.9 fpm (+9.0%) |
| `cr02-25-249` | 0.95 | +0.3 kt | +0.3 kt |
| `cr10-25-200` | 0.94 | −0.6 kt | −0.6 kt |
| `cr12-25-152` (hold-out) | 0.77 | −2.0 kt | −2.1 kt |

All within a few fpm or 0.1 kt of 1.20; the flap climbs differ by no more than the card-to-card scatter.

## Host memory during long trials

Use one trial aircraft per hidden Field session. The wrapper `session.ps1` passes the selected simulator root and texture resolution to the harness. On the 1.35 development host, use `-TextureResolution 1 -CheckMemory`. This optional check reserves 39 GiB free commit and 27 GiB available physical memory before launch. It enables `standby.py --check-memory` to check for 12 GiB free commit and 6 GiB physical before claiming each queued command. At a low reading or unavailable counter the queue stays intact, the driver asks the harness to shut down and the wrapper returns 4. These are host-specific guardrails. Memory can still run out during an individual command. Keep the harness state checks and inspect its shutdown record.
