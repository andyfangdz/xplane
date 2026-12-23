# An independent comparison with recorded SR20 circuits

**What this can settle.** The Field Edition reproduces the two governed speed ranges and the scale of the fuel flow on departure. One aircraft's RPM runs about 30 lower on its takeoff roll. The file gives a useful reference for power changes. It cannot establish a stick force, a flap pitching moment, the exact moment of wheel contact or an acceptable touchdown load.

## Source and selection

The NTSB [aircraft record, page 5](https://data.ntsb.gov/carol-repgen/api/Aviation/ReportMain/GenerateNewestReport/106252/pdf#page=5) identifies a 2020 SR20 with a Lycoming IO-390-C3B6. [Investigation WPR23FA027](https://web.ntsb.gov/Docket/?ntsbnumber=WPR23FA027) lists the [electronic devices report](https://ntsb.box.com/s/yz3qy06ap4lzv5hjtpq8w5zv7lejajax) as item 17 and the [redacted CSV](https://ntsb.box.com/s/ztx2717g03qf5lf3w4toooar39m7v36q) as item 18. The observations here use only the five **completed** circuits before the final flight segment. No accident reconstruction or aircraft handling recommendation is intended.

[reference_circuits.py](../../tools/sr20g6/reference_circuits.py) checks the attachment hash, recorder, units and clock sequence. The Appareo RDM-300 export has 29,352 rows. Each full clock second has five rows. RPM and manifold pressure can change between rows in the same second. IAS, groundspeed and vertical speed normally update once per second at different offsets. The times below use the row index divided by five, relative to the first record. The export rounds the clock to seconds.

A circuit requires at least 60 seconds at or above 52 KIAS and at least ten seconds below 15 kt groundspeed in both 90-second buffers. The final segment has no slow return and is excluded. The five rising crossings occur at 1,205.8, 1,965.8, 2,685.8, 3,571.8 and 4,519.8 seconds. Neither crossing identifies contact. The comparison reports the median of each window within each circuit. Each circuit contributes at most one result per window. All five are from the same aircraft on the same day.

| Window | Selection relative to the speed crossings | Circuits | RPM | MAP, inHg | Flow, US gal/h |
| --- | --- | ---: | ---: | ---: | ---: |
| Departure | 52–70 KIAS, first 16 s after rising crossing | 5 | 2,670–2,672 | 29 | 19–20 |
| Initial climb | 90–105 KIAS, 15–60 s after rising, climb above 300 fpm | 5 | 2,672–2,680 | 28–29 | 19 |
| Pattern | 100–115 KIAS, 16–22 inHg, bank within 10°, vertical speed within 300 fpm, excluding first 75 and last 60 s | 3 | 2,489–2,495 | 16–20 | 10–12 |
| Final | 75–85 KIAS, 160–800 fpm descent, 45–7 s before falling crossing | 5 | 2,099–2,218 | 11–12 | 4–6 |
| Rollout region | 45–65 kt groundspeed, within 10 s of falling crossing | 5 | 1,003–1,137 | 7–8 | 2 |

The file gives whole numbers for MAP and fuel flow. The acceleration columns read zero for long stretches, even in flight. Do not extract touchdown peaks from them. Recorded pitch and roll torque are servo channels. There are no pilot-force, power-lever, flap-position or wheel-contact samples. Gross weight and CG are unknown. The final windows have different pitch and power histories and cannot be assigned to particular flap settings.

## Electrical and thermal reference

The same attachment provides one stationary cold start. Time zero here is the first sample at or above 500 RPM, 248.0 s after the file begins. The recorded OAT was 20 °C and the oil began at 15 °C. Each row below is a six-second window centered on the indicated time, with the median taken for each channel. The cylinder ranges span the four individual medians. Manifold pressure and fuel flow were 15 inHg and 6 US gal/h throughout these four windows at the file's integer resolution.

| Seconds | RPM | Main Bus 1, V | BAT 1, A | Oil, °C | Oil, psi | CHT range, °F | EGT range, °F |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 1,541 | 25 | +1 | 17 | 102 | 69–75 | 1,029–1,099 |
| 60 | 1,576 | 28 | +3 | 19 | 100 | 87–106 | 1,105–1,166 |
| 90 | 1,600 | 28 | +2 | 23 | 96 | 113–139 | 1,136–1,194 |
| 120 | 1,618 | 28 | +2 | 28 | 91 | 141–167 | 1,153–1,203 |

The five departure and climb windows each showed 28 V with 0 or +1 A on BAT 1. Switch timing, battery charge before the start and individual electrical loads are unknown. This recording has no BAT 2 channel and cannot verify emergency endurance. The warm-up comparison uses a similar simulated RPM and ambient temperature. Check the initial oil temperature, elapsed time at power and mixture before attributing a difference to the thermal model.

### Simulated warm-up on 1.37G

The cold stationary test began with 15 °C oil and 20 °C ambient. After starting, the pilot established 1,000 RPM, then 1,600 RPM with full rich mixture, pump off and both alternators selected. All four windows gave 13.5 inHg and 3.4 US gal/h. At these times the donor oil pressure indicator has settled and the model's gallery is full. The first attempt lost its web connection during the return to idle. Only the complete repeat, including the 30-second idle check at 718 RPM and shutdown, contributes below.

| Seconds | RPM | Main Bus 1, V | BAT 1, A | Oil, °C | Oil, psi | CHT range, °F | EGT range, °F |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 1,617 | 27.6 | +7.1 | 18.5 | 66 | 93–95 | 997–1,017 |
| 60 | 1,618 | 27.6 | +3.6 | 22.4 | 66 | 130–132 | 997–1,017 |
| 90 | 1,618 | 27.7 | +1.8 | 26.3 | 66 | 161–164 | 997–1,017 |
| 120 | 1,619 | 27.7 | +0.9 | 30.2 | 66 | 186–189 | 997–1,017 |

The simulator produces a flat oil-pressure trace as the oil warms. The recording also shows pressure falling at similar RPM later in the taxi. Restricting the recording to 1,500–1,650 RPM before the first circuit gives about 80 psi at 40 °C, 75 psi near 60 °C and 67 psi near 79 °C. These observations motivate a **fitted** correction to the [Field indication](../../tools/sr20g6/condition.md) in 1.38. The same recording cannot provide independent validation of that fit.

The simulated oil warms slightly faster, CHT rises faster and the cylinder spread is much narrower. EGT and fuel flow are low against the recording. Both the manifold pressure difference and the unrecorded mixture and switch positions matter here. Applying a global fuel-flow factor from this one stationary comparison would also change the departure and cruise comparisons.

### Warm engine on the ground

For each completed circuit, take the longest consecutive interval before departure and after the preceding circuit with less than 4 kt groundspeed, 1,500–1,700 RPM and oil at or above 70 °C. Require at least six seconds. This screen uses the same aircraft as the cold fit. It can reveal a correction that persists at high temperature. It cannot isolate mixture, airflow or prior heat soak.

| Circuit | Seconds | RPM | MAP, inHg | Flow, US gal/h | Oil, °C | Oil, psi | CHT range, °F | EGT range, °F |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 23.6 | 1,579 | 14 | 5 | 79 | 67 | 292–316 | 1,190–1,242 |
| 2 | 81.0 | 1,562 | 14 | 4 | 87 | 65 | 295–313 | 1,226–1,280 |
| 3 | 28.0 | 1,515 | 13 | 4 | 86 | 64 | 293–309 | 1,168–1,219 |
| 4 | 100.2 | 1,526 | 13 | 4 | 87 | 64 | 304–320 | 1,191–1,239 |
| 5 | 104.8 | 1,574 | 14 | 4 | 88 | 64 | 299–317 | 1,211–1,255 |

The simulation uses `start_card.py --warmup --warm-restart` on a separate trial. It starts from X-Plane's running condition, shuts down and restarts the engine. The four six-second windows use the first 500 RPM crossing following the **verified shutdown**. Report the measured oil temperature to identify overlap with the reference. The earlier running start is excluded.

Two extended 1.37G holds reached 79 °C oil for ten continuous seconds, 342.1 and 340.9 s after the restart. At that point, the two eight-second windows were within 2 RPM and 0.02 psi of each other. The second run continued through six mixture settings for 20 seconds each. The pilot continued to control power for approximately 1,600 RPM, so MAP also changed.

| 1.37G, mixture travel | RPM | MAP, inHg | Flow, US gal/h | Oil, °C | Oil, psi | CHT range, °F | EGT range, °F |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First run, full rich | 1,616 | 13.54 | 3.36 | 79.3 | 65.97 | 338–345 | 998–1,017 |
| Second run, full rich | 1,618 | 13.55 | 3.37 | 79.3 | 65.99 | 339–345 | 998–1,017 |
| 1.00 | 1,617 | 13.55 | 3.37 | 80.3 | 65.98 | 342–349 | 998–1,017 |
| 0.90 | 1,613 | 13.32 | 2.99 | 81.3 | 65.93 | 346–352 | 1,097–1,119 |
| 0.80 | 1,610 | 12.96 | 2.73 | 82.3 | 65.91 | 349–356 | 1,173–1,196 |
| 0.70 | 1,618 | 12.89 | 2.64 | 83.3 | 65.98 | 354–361 | 1,231–1,256 |
| 0.60 | 1,596 | 12.98 | 2.49 | 84.1 | 65.76 | 357–364 | 1,273–1,298 |
| 1.00 again | 1,589 | 13.34 | 3.15 | 84.7 | 65.69 | 358–365 | 994–1,014 |

EGT overlaps the recording at some settings. All eight windows show lower fuel flow and higher CHT than the five recorded windows. The short steps include heat retained from previous settings. The two mean idle speeds over the last four seconds of 30 at closed throttle were 698.45 and 698.32 RPM, both below the 700–750 check. These are engine diagnostics with the runway start's electrical loads. Keep the normal checklist idle test separate.

## 1.37G reference

Use the normal-speed Caldwell 22 °C runs. The recorded departures have median outside temperatures of 21–23 °C. Pressure altitude is about 285–304 ft in those windows and about 177 ft at simulated Caldwell. The simulator pilot establishes power against the brakes. The recorded aircraft was already moving as power came in. Comparing by speed reduces the effect of the different starts.

| Flight | Window | RPM | MAP, inHg | Flow, US gal/h | Pitch |
| --- | --- | ---: | ---: | ---: | ---: |
| 3,150 lb | Departure | 2,702 | 28.79 | 19.87 | −1.14° |
| 2,600 lb | Departure | 2,702 | 28.79 | 19.87 | −1.13° |
| 100% flaps | Final | — | — | 6.59 | −0.75° |
| 50% flaps | Final | — | — | 3.41 | +1.28° |
| Both landings | Rollout region | — | — | 2.11 | −0.47 to −0.34° |

The recorded departure pitch was +1° on each circuit. Check ramp attitude, runway slope, instrument datum, rotation timing and loading before using this difference to change the aircraft. The gear model is frozen for 1.38. Recorded final pitch medians were −6 to −1°. Differences in flap setting, power, mass, pilot technique and descent angle are unresolved.

The published [powerplant limitations](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=32) give 2,700 RPM with a note on temporary excursions. The [control description](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=258) gives 2,500 RPM through cruise and 2,700 at full power. These remain the design commands. The observed offset on one airframe is about 1.2%. The simulator's 6,000 ft engine series gave 2,498–2,500 RPM on its lower branch. There is no direct altitude and mixture match with the pattern data.

## Second source and data quality

Jing Lu, Yali Fang, Ziyi Huang, Yuan Zhang, Songhan Fan and Xuan Wu (2026) published [CAFUC2](https://doi.org/10.5281/zenodo.19124264) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [data descriptor](https://doi.org/10.1038/s41597-026-07733-y) and [channel list](https://github.com/lnnnm/CAFUC2_code/blob/main/README.md). The comparisons below use derived speed, screening and aggregated statistics. The [reader](../../tools/sr20g6/reference_fleet.py) accepts only the original archive. It reads 243,437 rows in the 30 baseline SR20G6 files. All anomaly injections, other models and the older SR20 group are excluded.

The authors interpolated gaps and replaced outliers using rolling 30-second windows. There is one row per second. The files lack IAS, MAP, flap position, pilot input, mass, mixture and an independent time field. File count is not airframe count.

**Excluded from handling comparisons.** At 20,120 samples with derived groundspeed between 70 and 140 kt and 15–45° of estimated coordinated bank, the median of the files' median absolute bank readings was 1.92°. The corresponding estimate was 18.42° using a four-second heading change and groundspeed. Wind and slip limit that check, but the disagreement is too large to use these channels for a handling fit. The median normal acceleration in each file is near zero. Its reference and processing do not support comparison with total simulator load factor. No flap timing, wheel contact or landing peaks are inferred.

**Engine screening.** A file needs over 20 low-speed samples below 12 kt with flow of 1–4 US gal/h, median RPM of 650–1,500 in those samples, and less than 5% of adjacent RPM readings repeated exactly over the file. Nineteen files missed the low-speed test. Eleven met both conditions. Within each file the reader takes the median of the window medians. Each file then contributes one value to each applicable comparison.

| Screened window | Files / windows | Median RPM (range of file values) | Median flow, US gal/h |
|---|---:|---:|---:|
| Departure, 52–70 kt derived groundspeed | 11 / 24 | 2,651 (2,603–2,657) | 18.89 |
| Same departures, 20–44 s later | 11 / 24 | 2,650 (2,615–2,659) | 18.95 |
| Below 4 kt at 1,500–1,700 RPM for at least 6 s | 5 / 12 | 1,572 (1,533–1,582) | 4.24 |

The departure window starts at a sustained 52 kt crossing after slow taxi. It requires a height increase, continuous high fuel flow, plausible speed and changing RPM. Median field indication was 850 ft. Tightening the repeat filter to 2% leaves ten files and 2,650 RPM. Removing only the repeat filter leaves the original eleven and 2,651 RPM. The stationary examples had warm oil (median 190 °F), so they cannot validate the cold-start correction above.

### Stationary power by RPM

The [fleet reader](../../tools/sr20g6/reference_fleet.py) also extracts intervals lasting at least six seconds with oil at or above 140 °F, derived speed below 4 kt and RPM within 50 of the indicated center. It excludes flat RPM and fuel channels. The table gives the median within each window, then within each file, then across files. Cylinder temperatures use the mean of the four individual cylinder medians within a window. Each file receives equal weight. The 1,600 RPM row uses a narrower interval than the 1,500–1,700 comparison above.

| RPM center | Files / windows | Recorded RPM | Flow, US gal/h (file range) | CHT, °F | EGT, °F |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 900 | 6 / 29 | 891 | 1.86 (1.64–2.14) | 316 | 1,098 |
| 1,000 | 9 / 41 | 1,033 | 1.83 (1.71–2.27) | 318 | 1,143 |
| 1,100 | 11 / 53 | 1,114 | 2.38 (2.00–2.65) | 312 | 1,147 |
| 1,200 | 11 / 95 | 1,202 | 2.79 (2.21–3.42) | 319 | 1,182 |
| 1,300 | 10 / 42 | 1,276 | 2.88 (2.56–3.46) | 309 | 1,176 |
| 1,400 | 7 / 14 | 1,390 | 3.84 (3.25–4.24) | 305 | 1,187 |
| 1,500 | 5 / 11 | 1,496 | 4.20 (3.88–4.63) | 312 | 1,222 |
| 1,600 | 3 / 4 | 1,590 | 4.58 (4.09–4.89) | 317 | 1,248 |
| 1,800 | 9 / 12 | 1,812 | 6.70 (5.87–7.55) | 314 | 1,187 |
| 1,900 | 7 / 10 | 1,881 | 7.35 (5.58–8.04) | 326 | 1,194 |
| 2,100 | 6 / 8 | 2,092 | 10.80 (10.11–11.63) | 303 | 1,257 |
| 2,200 | 11 / 34 | 2,198 | 11.27 (9.76–11.96) | 285 | 1,233 |

There were no qualifying intervals at 1,700 or 2,000 RPM. These are observed values for an unknown mixture, propeller load and thermal history. For the [stationary simulation](../../tools/sr20g6/static_power.py), keep the full-rich and 80% mixture runs separate. Report the actual RPM, MAP, gauge flow and engine flow over the last six seconds at each setting and flag steps with more than 35 RPM of variation. Include CHT as a transient. A short hold cannot establish thermal equilibrium.

### Comparing a stationary sweep

The [static power card](../../tools/sr20g6/static_power.py) starts at
Caldwell at 20 °C and restarts the engine. It uses the power lever at
14 settings from 900 through 2,200 RPM. The throttle may change during
acquisition. Each comparison uses the final six seconds of a 12-second
hold. The pilot tests full rich and 80% mixture travel on separate
starts. Neither the fleet nor the recorder documents mixture position.

For the preheated comparison repeat both sweeps with `--warm-oil`.
The pilot holds 1,600 RPM at full rich until 124 seconds after the
observed restart. Require at least 140 °F oil throughout the final
nine seconds. The 1.37G pretest reached 144 °F. The separate 79 °C
comparison with the single aircraft applies only to the extended
1,600 RPM holds. A first-order fit to the warm-up of cylinder 2
gave about 244 s for the temperature time constant. Carrying that
estimate into the sweep after the extended hold suggested a final
temperature near 420 °F, above the 410 °F diagnostic guard. That
projection informed test duration. It is not a measured overheat.

[The comparison](../../tools/sr20g6/reference_static.py) reports all
14 rows. For its headline error only, require a stable simulator step,
at least three qualifying files and simulated oil of at least 140 °F.
Keep the first series with cooler oil for diagnosis. There is no fleet
observation at 1,700 or 2,000 RPM under this selection. Cylinder
temperatures carry over between steps. Even a stable RPM interval does
not establish a steady temperature.

The engine manufacturer's [IO-390-C manual, Fig. C-1](https://www.lycoming.com/sites/default/files/attachments/IOM-IO-390-C%2520Series%2520-%25201-31-17.pdf#page=77)
provides a separate near-sea-level power check. The local approximation
uses readings around 22 inHg at 2,000–2,500 RPM, with the chart's
intake-temperature correction and no correction for the field's 171 ft.
Only use this approximation from 19 to 26 inHg here. The [part-throttle
fuel chart, Fig. C-3](https://www.lycoming.com/sites/default/files/attachments/IOM-IO-390-C%2520Series%2520-%25201-31-17.pdf#page=79)
starts at 45% rated brake horsepower. The reader restricts it further
to 140 hp and below, using actual shaft output and 6 lb per US gallon.
It has best-power and best-economy curves. A full-rich stop is a different
condition. These readings are approximate and never enter the aircraft.

The separate `--series lower` and `--series upper` starts cover
2,200–2,450 RPM in 50 RPM steps without a prolonged hot hold. Each
series begins at 1,000 RPM. Repeat at full, 80% and 66% mixture
travel. These are control positions. They do not establish peak
power or best economy. Exclude these short series from the fleet
score. Retain the 410 °F maximum for every stationary power step.

For a direct check on consumption, integrate engine flow over simulator
time, including each acquisition between the first and last holds.
Compare the integral to measured loss of mass from the selected tank
and report the corresponding integral of the panel indication separately.
Use a 2% consistency screen and reject a competing draw from the second
tank. This is a test of fuel accounting within the simulation.

### Measured stationary differences

The 1.37G full-rich sweep with preheated oil held all 14 RPM settings.
Actual oil temperature was at least 142 °F for the last nine seconds of
preheat. The selected tank lost 0.6901 kg. Integrated engine flow gave
0.6940 kg and the panel gave 0.6913 kg. The opposite tank was unchanged.
The low flow extends to simulated consumption.

At 80% mixture travel the 1.37G preheated sweep held the first 13
steps. Cylinder 2 reached 410.35 °F at 2,185 RPM about 11 seconds
into the final step. The guard stopped the run. Its partial steps
do not enter the table. For a separate comparison on both builds use
`--warm-oil --series descending`. This keeps the original guard,
the 1,000 RPM entry, all 14 settings and the hold duration, then
works down from 2,200 through 1,100 and ends at 900 RPM. Only compare
temperature results within the same order.

Compare each stable, warm setting with the median of the qualifying
files in its RPM bin. Errors in this table are mean absolute differences.
The earlier runs without preheat qualified only at 1,800, 1,900, 2,100
and 2,200 RPM. Compare those two with each other. Their smaller sample
does not establish a change due to preheating.

| Build and schedule | Mixture travel | Bins | Flow, US gal/h | Inside recorded range | CHT, °F | EGT, °F |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.37G, no preheat | 100% | 4 | 1.88 | 1/4 | 46 | 159 |
| 1.37G, no preheat | 80% | 4 | 3.12 | 0/4 | 48 | 23 |
| 1.37G, preheated | 100% | 12 | 1.20 | 3/12 | 39 | 198 |
| 1.37G, preheated descending | 80% | 12 | 1.82 | 0/12 | 49 | 39 |

The two lowest full-rich settings agree within 0.04 US gal/h. Above
1,000 RPM all ten comparable points are low. At 1,601 RPM, 13.41 inHg
and 34.3 shaft hp the simulated flow was 3.23 US gal/h against 4.58.
At 2,190 RPM the original sweep still fell below the lower power limit
of Fig. C-3. The separate transition sweeps address that limitation.

#### Effect of engine temperature history

The descending sweep completed all 14 steps at 80% mixture travel.
Both preheated runs at this setting started the 1,000 RPM step with
cylinder 2 within 1 °F of 281 °F. At the 2,200 RPM step, the two
histories differed by 100 °F at entry.

| Order | Entry oil, °F | Cylinder 2 at entry and last sample, °F | Observed hold, s | Median RPM | Median flow, US gal/h |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ascending, guard stopped the hold | 182.3 | 392.7 to 410.4 | 10.90 | 2,186 | 7.84 |
| Descending, step complete | 149.5 | 292.8 to 323.2 | 11.85 | 2,198 | 7.98 |

This table uses all available samples within each step to show the
interruption. The highest CHT in the descending run was 386.9 °F while
approaching 1,700 RPM. At 1,600 RPM flow was 2.67 US gal/h, 1.91 below
the file median. Tank depletion was 0.5936 kg, within 0.56% of the
integral of 0.5969 kg. The opposite tank was unchanged. The changed
schedule explains why the guard was reached only in the ascending
test. It does not establish correct temperature response or fuel flow.

#### Transition to governed operation

These short sweeps check the change from the low-speed fuel model
to the normal engine schedule. The three values on each row follow
the 1,000 RPM check. They are steady medians from the last six
seconds of each hold. Each row used a separate warm engine start.
Peak cylinder head temperature covers the entire run. The tank
comparison includes transitions between the measured steps. Tank error is the measured loss divided by integrated
engine demand, less one. The C-3 column subtracts the approximate
best-power flow at the measured RPM and shaft power. A dash denotes
power below the chart range. Mixture travel is the test setting.

| Build | Mixture | Series | Measured RPM | Engine flow, US gal/h | Flow minus C-3, US gal/h | Peak CHT, °F | Tank error, % |
| --- | ---: | --- | --- | --- | --- | ---: | ---: |
| 1.37G | 100% | lower | 2192 / 2240 / 2288 | 9.57 / 10.28 / 11.12 | – / 1.82 / 2.09 | 354.2 | −1.07 |
| 1.37G | 100% | upper | 2338 / 2389 / 2441 | 12.18 / 13.35 / 14.32 | 2.53 / 3.04 / 3.29 | 389.2 | +0.08 |
| 1.37G | 80% | lower | 2193 / 2241 / 2287 | 7.92 / 8.51 / 9.09 | – / 0.04 / 0.07 | 362.2 | +0.23 |
| 1.37G | 80% | upper | 2337 / 2388 / 2438 | 9.93 / 10.98 / 11.78 | 0.29 / 0.67 / 0.78 | 405.8 | −0.51 |
| 1.37G | 66% | lower | 2188 / 2239 / 2286 | 7.40 / 7.98 / 8.52 | – / −0.46 / −0.50 | 363.1 | −0.36 |
| 1.37G | 66% | upper | 2337 / 2387 / 2438 | 9.21 / 10.00 / 10.69 | −0.43 / −0.30 / −0.31 | 402.3 | +0.04 |

A positive difference at full mixture is expected. The manual
does not give a full-rich reference on that chart. At 80% travel
on 1.37G, the 2,241 RPM and 2,287 RPM readings lay within
0.08 US gal/h of the best-power line. At 2,438 RPM the difference
reached +0.78 US gal/h. At 66% travel all five comparable
readings lay between the best-economy and best-power lines.
This does not establish optimum mixture. Shaft power, manifold
pressure and fuel flow change together during the sweep.

### RPM during the rolling power increase

The five circuits also give a different test of the governor from
stabilized takeoffs. Use the 20 seconds up to each rising 52 KIAS
crossing. Align the samples on the first reading of 24 inHg or higher,
at the recorder's whole-inch precision. The rise column times the
first 20 to the first 28 inHg. Speed at 24 inHg is groundspeed. The
last column runs from 24 inHg to the first reading of 2,640 RPM.

| Circuit | Speed at 24 inHg, kt | Rise, s | Crest, RPM | Low, RPM | Drop, RPM | Duration, s | Time to 2,640, s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 5 | 3.0 | 2,574 | 2,289 | 285 | 1.2 | 4.2 |
| 2 | 3 | 2.8 | 2,555 | 2,351 | 204 | 1.0 | 4.2 |
| 3 | 16 | 5.0 | 2,551 | 2,470 | 81 | 0.8 | 5.6 |
| 4 | 14 | 3.8 | 2,559 | 2,442 | 117 | 1.0 | 4.4 |
| 5 | 4 | 4.0 | 2,552 | 2,442 | 110 | 1.0 | 8.0 |

For each circuit the [reader](../../tools/sr20g6/reference_circuits.py)
reports the largest RPM drop over at most two seconds before the
2,640 RPM crossing. Require at least 2,400 RPM at the crest, within
four seconds of the alignment point. Reported pressure at the trough
must be at least that at the crest. Allow one inch of variation between
them. The file has no power lever or blade angle channel. The repeatable
dip is an observation on this aircraft. Several engine and propeller
effects can contribute to it. Quantization and asynchronous updates
limit precision.

The [rolling power diagnostic](../../tools/sr20g6/rolling_power.py)
uses the virtual lever at Caldwell at 22 °C and 50% flaps. Let the
engine stabilize at 28% lever with brakes applied for five seconds.
After release, begin advancing immediately or at 9 kt groundspeed.
Use six, ten and fourteen seconds for the move to full lever at
2,600 lb and repeat the ten-second move at 3,150 lb. The numbers
bracket different application rates. The recording does not identify
the actual takeoff weights, lever positions or onset of brake release.

End the test at 52 KIAS before rotation. Sample the result at 5 Hz
and use the recorder's whole-inch pressure resolution. Vary the start
of the sampling grid in five 40 ms steps to check how much a missed
peak could change the apparent dip. Keep this comparison separate from
the runway performance tests, which stabilize power against the brakes.

#### 1.37G rolling starts

All eight runs reached full lever before 52 KIAS. The replay checks
the five-second hold, brake release, throttle schedule, aircraft state
and continuous wheel contact. The first speed column selects the
start of lever travel. Compare pressure rise and speed at 24 inHg
with the circuits above. The last column starts at 24 inHg.

| Weight, lb | Start, kt | Lever time, s | Speed at 24 inHg, kt | Rise, s | Crest, RPM | Low, RPM | Drop, RPM | Duration, s | To 2,640, s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2,600 | 0 | 6 | 5.9 | 2.6 | 2,608 | 2,570 | 37.9 | 0.6 | 3.0 |
| 2,600 | 0 | 10 | 10.0 | 4.2 | 2,571 | 2,523 | 47.9 | 1.4 | 4.6 |
| 2,600 | 9 | 6 | 14.7 | 2.6 | 2,610 | 2,571 | 38.2 | 0.8 | 3.0 |
| 2,600 | 9 | 10 | 18.4 | 4.2 | 2,572 | 2,525 | 47.3 | 1.4 | 4.6 |
| 3,150 | 0 | 10 | 7.4 | 4.2 | 2,570 | 2,523 | 47.1 | 1.2 | 4.6 |
| 3,150 | 9 | 10 | 15.9 | 4.0 | 2,570 | 2,524 | 46.4 | 1.4 | 4.6 |
| 2,600 | 0 | 14 | 14.6 | 5.6 | 2,552 | 2,510 | 42.0 | 2.0 | 5.8 |
| 2,600 | 9 | 14 | 22.6 | 5.4 | 2,550 | 2,511 | 38.6 | 2.0 | 5.8 |

The simulated drop had a median of 44 RPM against 117 on the five
circuits. None of the 40 combinations of schedule and sampling phase
exceeded 50 RPM. The recorded drops ranged from 81 to 285. For example,
the heavier delayed start had similar speed, pressure rise and time to
2,640 RPM to circuit 4. Its trough was still 82 RPM higher. The later
maximum during the eight rolls was 2,705–2,708 RPM.

The smaller drop persists across both weights and entry speeds.
The pressure profiles overlap only partly. A lever transient, the
propeller load and the oil governor could all affect the trough.
Keep this difference open until a comparison with known inputs
can distinguish them.

### Decision on governor speed

The [G6 maintenance manual](https://www.scribd.com/document/600081303/AMM-RA1) describes different checks. Section 61-20 uses approximately 2,650 RPM for static rigging and 2,700 in flight. Section 5-30 item 20 gives 2,700–2,730 for its ground full-power check. The recorded departures describe moving aircraft. The screened files also show little increase 20–44 s later. None records exact lever position. Keep the POH's 2,700 full-power command, report the observed 30–51 RPM difference and verify governor response under load separately. These observations provide no basis for a forced RPM change at liftoff.

## Reproduction

Keep the original CSV outside the repository. Pass normal runway files as additional arguments for the comparison. The reader takes one observed sample per 0.2 s simulator bin and checks for gaps. It rejects accelerated runs and envelope exercises. Use the separate runway review to check wheel contact, load and distance.

```powershell
python tools/sr20g6/reference_circuits.py $attachment $heavyTakeoff $lightTakeoff $fullLanding $halfLanding
python tools/sr20g6/reference_circuits.py $attachment $warmupStartJson
python tools/sr20g6/rolling_power.py review $rollingJson
python tools/sr20g6/reference_fleet.py $cafuc2Zip
python tools/sr20g6/reference_static.py $cafuc2Zip $richStaticJson $reducedStaticJson
```

The reference is an observational cross-check. All POH, contact, handling and systems limits remain separate.

## Comparing private Garmin recordings

The [GIFD reader](../../tools/sr20g6/reference_garmin.py) is an optional
offline comparison for local copies. Keep recorder files and the report
outside the checkout. Select one folder per collection. Each should
contain only regular files. The reader accepts CSVs, ZIPs and one further
ZIP level. It reads members directly without writing their names to disk.
It expects the Cirrus SR20 GIFD 1.03 header, content revision 1.02 and
the 80-column layout. It validates the units and looks up each channel by
name. It does not use coordinates, frequencies, waypoints or tail numbers.
A recorder ID distinguishes devices in memory. The report refers to
devices and folders by ordinal. Check the cross-tabulation before
associating a device with an aircraft.

### Sample eligibility

* Count empty CSVs and configuration-mode files separately. For normal
  files remove byte duplicates using SHA-256. Within a device keep the
  first 3-D fix at each valid UTC second, derived from the local date,
  time and UTC offset. Count malformed rows, trailing incomplete records,
  time conflicts and missing fixes. A break starts a new interval.
* Record counts cover ground and airborne observations. Many files
  contain only part of a session or a short ground power cycle. A file
  need not represent an entire flight. A recorder second is not an
  independent replicate.
* Use indicated altitude and the altimeter setting to estimate pressure
  altitude. Use the first four CHT and EGT channels. Drop non-finite
  readings and exclude a nonpositive or implausibly high flow during
  engine operation from fuel comparisons. Leave the other channels
  available. Use the peak across all four cylinders at each observation
  before taking a median. A missing cylinder invalidates that peak.
* The 1 Hz acceleration record cannot resolve individual contacts, peak
  gear loads or a short bounce. Lever position, flap position, pilot
  force, weight and CG are unavailable in the supported layout. A speed
  crossing is a reference for timing only.

### Comparisons

The output takes medians within each interval, then within each file,
then across files for a device. The counts belong to individual channels.
For five or more files it also gives the inclusive quartiles. Avoid pooling
devices with different instrumentation or unknown proportions of repeat
flights. A published set point remains distinct from a measured
distribution.

| Output | Selection |
| --- | --- |
| Warm idle and hold | Longest run per file at 650–800 or 1,500–1,700 RPM, oil 158–245 °F, under 4 kt groundspeed, at least 6 consecutive observations |
| Departure | 52–70 KIAS after a rising crossing, with a groundspeed of 15 kt or less in the prior 20 seconds, followed by at least 70 KIAS |
| Climb | 90–105 KIAS, 500–2,500 ft pressure altitude, above 300 ft/min, 26–31 inHg, at least 2,600 RPM |
| Level | 2,450–2,550 RPM, 21.8–22.8 inHg, vertical speed within ±150 ft/min, at least 15 consecutive observations in either altitude band |
| Final | 75–85 KIAS, descending 160–800 ft/min within 10° of wings level, 7–45 s before the falling 52 KIAS crossing, followed by low ground speed |

The suffix `_22` selects −500 to +500 ft pressure altitude and
17–27 °C at the crossing. The tighter approach comparison takes the
longest continuous run of four or more observations at 76–80 KIAS,
350–490 ft/min descent, bank within 5° and a difference between
groundspeed and indicated speed of at most 6 kt. The pitch change on
departure subtracts the early 20–40 kt groundspeed median to test
sensitivity to a fixed instrument offset. This also includes any slope
change during the roll.

For the corresponding arrival check, subtract the pitch on rollout
from the matched approach pitch. Start at the first groundspeed at
or below 40 kt within 20 seconds of the descending crossing. Require
at least three consecutive samples between 20 and 40 kt ending slower
than they began. Use the median over this first interval. Compute the
difference within the same arrival, before aggregation. Braking and
gear compression may affect this reference. Keep the unadjusted
approach result alongside it.

### Two power levels at the same stop

The [stationary comparison](../../tools/sr20g6/reference_idle.py)
looks for two consecutive engine speed bands at a stop, without
assuming a particular throttle position. It requires the last six
steady seconds at 1,500–1,700 RPM and the first six at 650–800 RPM
with at most 25 s from the end of the high window to the beginning
of the low one. The RPM range within each window must be at most 40.
Groundspeed must stay below 4 kt, IAS below 20 kt, pressure altitude
between −500 and 1,500 ft, oil between 158 and 245 °F and RPM between
500 and 1,750 throughout. A clock break or an invalid pressure sample
ends the attempt.

For the narrower comparison, both windows must have median oil
between 158 and 195 °F, OAT between 12 and 28 °C and pressure
altitude between −350 and 700 ft. The median speeds must be
1,550–1,650 and 680–770 RPM respectively. Neither screen uses
the size of the MAP change. For each channel subtract the low
median from the high one before taking file and recorder medians.
An additional low window ten seconds later requires uninterrupted
low RPM and another six steady observations.

For the simulator supply the `idle_load.json` from
`idle_load.py --thermal hot` with the original idle ratios.
The replay checks warm hold status, loads and restoration. It samples
the warm-up and idle phases once a second at 25 offsets, with the
first reading on or after each tick. Gear, brake and groundspeed
confirm the simulated stop. The weather request supplies standard
pressure at the runway elevation. The real logs omit switch and
lever positions, so paired differences cannot establish the correct
closed-throttle MAP or fuel flow.

### Stopped-engine pressure check

The [pressure check](../../tools/sr20g6/reference_pressure.py)
compares manifold pressure with the pressure calculated by
inverting the reader's pressure-altitude equation. It requires
12 consecutive stopped seconds at less than 4 kt groundspeed
and 20 KIAS between −500 and 1,500 ft pressure altitude.
The absolute readings must stay within 1 RPM and 5 psi oil
pressure. Use the last half of the first 12 seconds to allow
time for equalization. The comparison accepts finite positive
MAP below 40 inHg. A difference from ambient is positive when
the indicated MAP is higher.

Where available, compare the last six steady warm idle readings
ending up to a minute before the stopped interval, with no clock
gap, taxi above the speed limit or excursion above 1,000 RPM in
between. Subtract the stopped residual from the low-power residual
in the same recording. These two indicated pressures can share
measurement errors. This checks the size of a possible constant
offset only. It cannot establish accuracy at a different pressure.

For a separate simulator observation, append `--pressure` to
`idle_load.py --thermal cold` with a 1.38 trial and the original
idle settings. The extra channels read local static pressure in Pa,
pressure altitude in feet, the simulator MAP gauge and the Field MAP
dataref. The existing trace supplies the engine model's manifold
pressure. No additional control commands are sent. Use
[pressure_readback.py](../../tools/sr20g6/pressure_readback.py)
on that `idle_load.json` to check the last three engine-off seconds,
two seconds at each run-up point and five at each idle setting.
The script also repeats the load and restoration checks. It rejects
a partial trace. Compare medians at steady points because API
requests can read different frames.

### Mixture sensitivity at the idle stop

The optional [separate exercise](../../tools/sr20g6/idle_response.py)
uses the ordinary 1.38 trial, with no probe and the original 1.316
idle ratios. Run `idle_response.py` with the same harness arguments
as the other stationary tests, including `--version 138`, the actual
trial path, API port and a new output folder. Allow about eleven
minutes. The test pilot first makes a warm restart and establishes
the hot 1,600 RPM condition with the lights on. It reduces the lever
to zero with full mixture and records 30 seconds. It repeats the
reduction with mixture fractions 0.80, 0.66 and 1.00, acquiring the
entry RPM separately each time. The final full-rich repeat checks
drift. The pilot leaves the idle ratios and airframe alone.

Use `idle_response.py review path/to/idle_response.json` for the
replay. The table of endpoint changes uses the last six seconds at
each power. The separate one-second comparison takes the eligible
six-sample windows described above. It reports how many of 25 clock
alignments qualified. An idle outside the selected band still has
an endpoint result. Do not use an unmatched endpoint as a paired
recorder comparison. As with the other ground tests, this is a
simulator experiment only.

### Rolling power and sampling rate

Use the same [pressure and RPM crossings](../../tools/sr20g6/reference_circuits.py)
at each recorder's native cadence. The rolling comparison requires a
partial-power entry, a continued rise through a rounded 24 inHg, at
least 28 inHg and a subsequent high RPM sample with follow-up.
It counts zero when no qualifying drop occurs. The warm low-altitude
subset restricts the rounded 20–28 inHg rise to 3–6 seconds and
groundspeed at 24 inHg to 0–20 kt.

The simulator [rolling trace](../../tools/sr20g6/rolling_power.py)
must pass the original replay. Five 5 Hz grids with 40 ms offsets,
each decimated in five ways, give 25 alignments for a 1 Hz comparison.
Each trace contributes one median. For each eligible real advance
the reader selects at most one simulator case within 3 kt of the
groundspeed at 24 inHg and within one second of the pressure rise.
It minimizes squared differences scaled by those limits. The
`paired_rpm` sensitivity adds a 150 RPM bound and distance term at
the 24 inHg crossing. Neither selection uses the size of the dip.
Errors are simulator minus recorder, paired before aggregation. A
negative error in the RPM drop means a smaller simulated dip.

For a separate input sensitivity, `rolling_power.py --detent-hold 2`
interrupts the simulated lever movement at 87.5% travel for two seconds.
It resumes at the original rate. Compare the same ramp, initial speed
and weight using zero and two seconds. Keep these cases separate from
the continuous ramps. The recorder cannot establish a pilot's dwell.

The optional `--detent` comparison tests both inputs on the
**same recorded advances**. It checks the build, pilot, initial
speed, weight, duration and both sets of 25 sampling offsets.
The two traces must independently meet the matching criteria.
The reader picks the pair with the lowest sum of squared distances,
using the same scales as above. It scores the RPM drop and time
to 2,640 RPM separately. A negative change in absolute error means
the pause improved agreement on that quantity. It also repeats the
selection with the 150 RPM entry restriction. See the
[simulator inputs](results-1.38.md#rolling-power-with-a-pause).

The [joint comparison](../../tools/sr20g6/lever_comparison.py) checks
how often **both** changes favor the pause in the same file. It first
computes each change in absolute error within a single advance. For
each file it takes the median change for each quantity separately.
The nine cells count combinations of smaller, equal or larger errors
for drop and time. An absolute change below 1e-8 counts as equal.
The two file medians can describe different advances in one file.
The `repeated` count shows how many files had multiple advances.
Compare the two screens within each recorder before pooling files.
A change in counts can reflect a different sample of departures.

### Local reproduction

Supply the eight ordinary rolling trace files in their planned order.
The runway comparison uses separate 22 °C takeoffs and full-flap
landings. It checks 25 offsets and takes the first observation on or
after each clock tick. For sensitivity cases, also run the
[envelope and contact review](../../tools/sr20g6/landing_envelope.py).
The attitude reader alone provides no wheel-load or performance score.

Set `$privateReport` to the path of the first JSON report outside
the checkout. Pass the same folders and detent pairs in the same
order to the joint comparison. It checks the input summaries,
simulator pairs, event counts and distributions of both changes.

```powershell
$cases = foreach ($path in $continuousRolls) { '--rolling', $path }
$pairs = foreach ($path in $detentPairs) { '--detent', $path }
python tools/sr20g6/reference_garmin.py @collections @cases @pairs | Set-Content -Encoding utf8 -LiteralPath $privateReport
python tools/sr20g6/lever_comparison.py @collections @pairs --reference $privateReport
python tools/sr20g6/reference_runway.py @runwayCases
python tools/sr20g6/reference_attitude.py @collections
python tools/sr20g6/reference_idle.py @collections --hot $hotIdle
python tools/sr20g6/reference_pressure.py @collections
```

The reports contain operating points only. Do not put the raw data,
device mapping or a report derived from private recordings in the
package or repository.

### Checking pitch against an airborne reference

The [attitude comparison](../../tools/sr20g6/reference_attitude.py)
selects the same approach intervals as the main reader. Each selected
second contributes pitch minus the inverse sine of vertical speed
divided by true airspeed, with both speeds in the same units. It
repeats that calculation with the second channel, `VSpdG`, without
choosing a different interval. Each result is a median over seconds,
then over approaches within a file, then over files on the same
recorder. Calculate the change between channels before these medians.

The narrower comparison requires agreement within 80 ft/min on every
row, absolute recorded `NormAc` no greater than 0.08 and an indicated
speed trend within ±0.5 kt/s. The trend is a least squares slope.
The `quiet_wind` subset also requires a recorded wind of 0–8 kt.
These are sensitivity tests. The acceleration field is used as
recorded, with no conversion to a tire load.

For an airborne reference, take the last qualifying group in the
same uninterrupted file, in the 30 minutes before the crossing and
before the approach window. Discard any group separated from the
crossing by a speed below 52 KIAS or a missing airspeed. Require ten
consecutive observations at 125–135 KIAS, 1,800–6,500 ft pressure
altitude, 20–26 inHg, 2,400–2,600 RPM, within 5° of wings level
and 120 ft/min of level flight. The two vertical speeds must agree
within 80 ft/min. Subtract this interval's median from the approach
median to cancel a fixed pitch offset before aggregating by file.

For calm runway simulations, recompute the path angle from vertical
speed and horizontal groundspeed. Check it against the corrected
angle stored on the landing card. The two methods have different
assumptions. Neither provides a measured wing angle of attack. Vertical
air motion, heading, sideslip, sensor lag, loading, flap setting and
pilot technique can affect the comparison. Tank indications alone
cannot identify weight or CG.

### Matching two airborne speeds in one simulation

Use [attitude_card.py](../../tools/sr20g6/attitude_card.py) in
a separate, joystick-disabled 1.38 trial. The virtual pilot starts
clean and establishes level flight at 130 KIAS. It reduces to
90 KIAS and holds that speed in level flight at zero, half and
full flaps. It then establishes a 3° descent at 78 KIAS, keeping
full flaps. This compares the two speeds from the recorder check
in one simulator flight. The intermediate measurements compare
flap positions at a common target IAS. Power can change at each
step. The trial uses 80% mixture travel at 130 KIAS and full travel
through all slower holds. Trim stays at zero.

Use the [Field session](../../tools/sr20g6/trial.md) arguments for
port, aircraft, version and output. Specify `--weight` and `--cg`
for one case per flight. The loads use the existing station presets
in [maneuvers.py](../../tools/sr20g6/maneuvers.py). The CG names
describe payload placements rather than the edges of the envelope.

| Nominal weight, lb | Placements |
| ---: | --- |
| 2,400 | solo |
| 2,500 | solo |
| 2,600 | fwd, rear, bags |
| 2,850 | pair, bags |
| 3,150 | fwd, mid, aft |

Pass the ten output directories to `attitude_card.py review` to
recompute every comparison. Retain any failed attempts separately.
The reader requires a single pilot and aircraft identity, demand
and station readbacks, a continuous simulator clock, correct control
ownership and restoration. It scores the final ten seconds of each
settled hold. Check pitch minus path using vertical speed and true
airspeed against the height change divided by distance flown. The
estimates must agree within 0.25°. The two calculations share the
pitch measurement. This checks the path calculation and provides
no independent check of the pitch datum.

### Separating indicated airspeed from dynamic pressure

The [normal airspeed table](../../tools/sr20g6/airspeed.md)
converts 90 KIAS to 89, 91 and 89 KCAS with flaps up, half and
full. To compare the three settings at equal dynamic pressure,
use nine [balance flights](../../tools/sr20g6/controls.md#measuring-steady-pitch-trim)
at one loading. Test 85, 90 and 95 KIAS at each setting. Exclude
any runs with the tail moment disabled. Supply the nine
`maneuver.json` files to [trim_review.py](../../tools/sr20g6/trim_review.py)
with `--pressure`.

For both the fixed trim and the centered stick intervals, compute
the mean of pitch minus path angle and the mean of ½ρV² from
density and true airspeed at each sample. Interpolate the angle
between adjacent observations at 90 KIAS and separately at
1,313.01 Pa, equivalent to 90 kt at 1.225 kg/m³. Repeat the
latter calculation with reciprocal pressure as the interpolation
variable. The reader rejects missing points and extrapolation.
Subtract each flapped angle from the clean angle. A positive
result means the nose sits lower relative to the path with flaps.
Power, pitching moment and tail load can all change across these
equilibria. The difference cannot isolate a wing coefficient.

### Comparing over a range of speeds

Repeat the [airborne comparison](#matching-two-airborne-speeds-in-one-simulation)
with `--warm-band`. Use the same ten loads. This separate test
starts near 1,950 ft pressure altitude, with 22 °C at sea level.
Begin with clean holds at 137, 130 and 121 KIAS and keep the three
flap positions at 90 KIAS. Establish a 3° descent with full flaps
at 82 KIAS, then slow to 78 and 74 KIAS on that path. The first
descent must remain stable for 90 s to reduce the altitude at
which the pilot measures the two slower speeds. The other holds
require 12 s. Use the last ten seconds of each. Keep the same
timing, loading, control, restoration and geometric path checks.

The normal [maneuver pilot](../../tools/sr20g6/maneuvers.py)
stops below 2,000 ft pressure altitude. Only the straight warm
test at the fixed offshore start can continue below this height.
There the floor is 200 ft pressure altitude with a separate 60 m
minimum geometric height. Abort on a stall warning, below 72 KIAS,
above 15° bank or at a descent faster than 1,500 ft/min.

Pass each of the ten files to
[reference_band.py](../../tools/sr20g6/reference_band.py).

```powershell
$cards = foreach ($file in $warmFlights) { '--flight', $file }
python tools/sr20g6/reference_band.py @collections @cards
```

Each recording supplies the earlier level and later descending
[intervals](#matching-two-airborne-speeds-in-one-simulation) used
for the original airborne calculation. Do not reselect on pitch,
power error or how close the result is to any simulator run.
Use the slope of a line fitted to altitude over the same seconds
as a check on descent rate. Compare GPS and pressure altitude
separately. Use each slope with median TAS and pitch. Omit a
height estimate if its slope differs from the median of `VSpdG`
by more than 500 ft/min. Resolution and filtering can differ
between channels. Several of them may share sensors.

For each flight and each endpoint, interpolate simulated pitch
relative to the path by measured IAS. Repeat using estimated
dynamic pressure, then its reciprocal. Use the [matrix atmosphere](../../tools/sr20g6/matrix.py)
with the indicated pressure altitude, temperature and true airspeed
from each second of the recording. For the simulator use its
reported density and true airspeed. Compare the two pressure
calculations on the simulator. Each interpolation needs both
endpoints inside their respective measured ranges for all ten
loads. Withhold the middle point and predict it from the outside
pair as a separate curvature check.

Subtract each simulated level angle from its own descent angle.
Compare the smallest and largest changes across those loads with
the change for that record. Calculate differences before taking
the median within a file and then across files. The lowest and
highest examples can differ between records. This procedure does
not infer a mass or CG. Repeat the comparison for the steadier
subset. Preserve the results of the original narrower simulator
test and the unfiltered record count.

The separate engine comparison uses the original final windows,
including those without an earlier level segment. Pair the 78 KIAS
simulator hold closest in indicated and true airspeed, manifold
pressure, air temperature and pressure altitude. Divide differences
by 2 kt, 3 kt, 0.5 inHg, 5 °C and 1,000 ft respectively. Reject
any pair beyond any of these limits. Minimize the sum of squared
scaled differences, then compare RPM and fuel flow. Repeat with
flow included in the selection at a scale of 0.5 US gal/h.
For both comparisons report separately the subset with airspeed
trend within ±0.5 kt/s and a manifold pressure range of at most
1 inHg. There is no restriction on recorded RPM beyond the
requirement for a finite reading. Reuse of a simulator observation
is allowed.

### Propeller stop sensitivity at constant airspeed

Use [approach_power.py](../../tools/sr20g6/approach_power.py) on a
separate numbered trial with the ordinary 6.5° fine stop. Each
diagnostic uses the same low-altitude offshore weather, clock and
flight envelope as the warm speed comparison. Start near 90 KIAS
and extend the flaps in stages. Establish the initial 78 KIAS
descent on a 3° path. Keep full mixture travel and full flaps.
The virtual pilot now controls only speed, bank, sideslip and
manifold pressure. The path is free to change.

Select `--weight 2600` for the forward loading and `--weight 3150`
for the mid loading. For each, run `--stop 6.5`, `--stop 7`,
`--stop 7.5` and `--stop 8` in separate flights. The numbers use
the [simulator blade datum](../../tools/sr20g6/airframe.md#power-and-fuel).
The pilot holds 15, 13.5, 12 and 10.5 inHg in order. Add
`--reverse` to repeat at 6.5° in the other direction. Require ten
seconds within 0.6 KIAS and 0.15 inHg, with steady controls and
the airframe checks in the reader. Take the median of the last
eight seconds. Report the RPM range over that interval separately.
Pass the resulting `approach-power.json` files to
`approach_power.py review` to replay the measurements.

For a second set with smaller differences in pressure altitude,
repeat the eight descending sweeps with `--lower`. The pilot
starts at the same 1,950 ft, ISA +7 °C. It holds the initial
3° descent at 78 KIAS for 110 s before controlling pressure.
Check the last 109 s and require an entry between 800 and 1,050 ft
pressure altitude. The 200 ft offshore floor remains in effect.
Keep the two sets separate through replay and matching. Apply
the same matching rules to both and report file counts separately.

Check consequences on a second set of flights with the
[runway observer](../../tools/sr20g6/takeoff.md). Use the same four
stops, the later pilot and whole-knot light cue, 3,150 lb and
KCDW with requested temperatures of 5, 22 and 30 °C. Use
`takeoff.py --fine-stop` with the selected value even for 6.5°.
Supply those twelve `takeoff.json` files to
`approach_power.py runway`. Check RPM and actual blade angle at
brake release and through 52–70 KIAS. Retain all power, distance,
control and wheel-return failures. These diagnostics do not
contribute to the normal runway series.

All changes are temporary, limited to slot zero of the native
minimum pitch array. Check its restoration in full before accepting
a result. Shaft speed and vertical speed remain simulator outputs.
These flights measure how the modeled propeller reacts to a
different effective minimum blade angle. They do not measure
the installed propeller's physical stop or identify a real governor
setting.

### Comparing the four stops on identical observations

Run [reference_propeller.py](../../tools/sr20g6/reference_propeller.py)
with the same private collections and one `--flight` argument per
`approach-power.json` file. Use the descending manifold-pressure
sweeps for matching. Keep the reverse flights for checking the
effect of order.

Start with the same approach intervals as the warm speed comparison.
Require finite, positive RPM, an indicated speed trend within
±0.5 kt/s and a manifold pressure range at most 1 inHg. Interpolate
simulated results at each observed median manifold pressure between
adjacent measured pressures at the same load and stop. Never use
the target value as a substitute for a measured pressure.

For each loading, require all four stops to cover that pressure.
Each prediction must be within 2 KIAS, 3 KTAS, 5 °C and 1,200 ft
pressure altitude of the observation. Then calculate differences
in RPM, indicated vertical speed and flow. Repeat on the subset
where all four predictions are within 100 ft/min of the measured
descent rate. Keep a single median per file before comparing across
files. An aircraft can contribute observations to both loadings.
The observations cannot identify the actual aircraft loading.

### Cylinder channel comparison

For a repeatable test of channel independence, collect a full-rich
hot run and a separate run that continues through six mixture
settings. Use one cruise EGT sweep with all four channels and the
original postflight restoration check. The
[reader](../../tools/sr20g6/cylinder_response.py) takes the median
ratio of each CHT channel to CHT 1 in the first warm-up. It uses
the same three ratios for EGT and for the separate runs. Check the
largest absolute difference between predicted and observed temperature
in each row and count rows with the same cylinder ordering. The
ratios depend on the displayed units and have no thermodynamic
interpretation. They are never inputs to the flight model.

```powershell
python tools/sr20g6/cylinder_response.py $hold $mixture $lean
python tools/sr20g6/reference_garmin.py @collections --cylinder-reference $hold
```

The optional Garmin comparison uses each channel's median over the
selected hold. It reports the maximum residual across the four
channels, with one observation per recording and operating band.
The order flag requires a strict match. Equal values leave the
ordering unresolved and count as a nonmatch. Missing channels are
excluded by sensor. Compare the distributions by recorder. A mismatch
alone cannot separate probe installation, mixture, cooling, wear or
other aircraft-specific differences.

### Transferring cylinder patterns between recorders

Use [reference_channels.py](../../tools/sr20g6/reference_channels.py)
to test whether a single four-cylinder pattern describes the
other installations. This exercise compares readings in °F.
A gauge, probe installation, engine, atmospheric conditions or
a fault can change the result. No model input is fitted to
absolute temperature.

```powershell
python tools/sr20g6/reference_channels.py @collections --hold $hold
```

Use at least three independent recorder groups. Each file supplies
at most the longest warm 1,500–1,700 RPM hold, the longest low
climb and the first [steady level window](#indicated-power-at-a-matched-cruise-point).
A hold or climb needs at least six consecutive seconds. Choose
windows before examining the cylinder temperatures. The four
channels in the selected family must all be present for every
second. Reject CHT outside 40–500 °F or EGT outside 400–1,800 °F
as a data quality screen. These ranges do not define operating
limits. Take each channel's median over the interval.

For each sensor family and flight phase, sort the files of each
recorder by first valid time. Test the later half, including the
middle file when the count is odd. Drop any earlier file that
overlaps the start of this test period. Require ten files in each
part and ten files from each other recorder. Compare four predictions
at the observed mean of the four channels.

1. Assign the same temperature to all four channels.
2. Scale the [simulator ratios](#cylinder-channel-comparison) to
   the observed mean.
3. Subtract the four-channel mean in each file on the other
   recorders. Take the median of these offsets for each cylinder
   within a recorder, recenter to zero mean and average the resulting
   profiles with equal weight per recorder.
4. Use the offsets from the earlier files of the test recorder
   alone, computed in the same way.

The score is the mean absolute error over four cylinders in a
single file. Report medians across test files and the fraction
with smaller errors than prediction 2. The comparison isolates
differences within a set of probes. It cannot establish the
absolute temperatures, calibrate a particular engine or show
that a fixed correction would produce independent peak timing.

#### Individual responses to a reduction in fuel flow

Reuse the strongest qualifying 30 s reduction from the
[peak timing check](#can-the-peak-order-be-resolved). No peak is
required. Look for a control interval with 31 one-second readings
in the same continuous run. Its start must be 36–240 s from
the event start, leaving at least five seconds between windows.
Select the nearest eligible interval, preferring the earlier
one on a tie. Require the same airborne envelope and pressure
and RPM stability. Limit the control's fuel flow range to 0.2
US gal/h. Compare its medians to the event's first three or
last three samples, whichever are on the adjacent side. Use the
five original [cruise matching bounds](#indicated-power-at-a-matched-cruise-point).
Test EGT completeness only after choosing both intervals.
Require all four EGTs within 950–1,690 °F throughout.

Take the last three seconds' median less the first three for each
EGT. Compute the change that the fixed simulator ratios would
predict from the same four-cylinder mean temperatures at the two
endpoints. Subtract that prediction from the measured changes.
Within each interval, subtract the smallest residual from the
largest. Compare this range in the event and the control by
subtraction within the file. The comparison tests movement beyond
a common temperature change. Recorded flow cannot isolate the
effect of the mixture lever or of the injectors.

#### Does the direction also transfer?

Repeat the same earlier-file and other-recorder comparisons for
each file's strongest 30 s fall. Divide the four individual EGT
changes by the positive decrease in flow, using the first and last
three seconds' medians. Score each prediction in °F per US gal/h
after matching the mean change. Also report each channel's signed
difference from the fixed-ratio prediction. Repeat on the subset of
events with a valid matched steady interval. Split each cohort
independently, as some eligible events lack a nearby control.

This is a test of one constant vector of responses per unit of flow
change. Its denominator is delivered fuel flow. The recorder supplies
no independent measurement of the fuel through each injector. No
temperature or performance coefficient is installed by this test.

### Indicated power at a matched cruise point

Use [reference_power.py](../../tools/sr20g6/reference_power.py) with the
recordings and all 51 cruise trials from one build. Every simulator
case must replay from the recorded samples. An out-of-tolerance point
remains in the comparison. Supply only one completed trial per point.

```powershell
$cards = foreach ($file in $cruiseCases) { '--cruise', $file }
python tools/sr20g6/reference_power.py @collections @cards --sweep $lean
```

Take nonoverlapping 15-second intervals from the start of each
continuous level segment. Require 105–166 KIAS, 1,200–15,000 ft
pressure altitude, 16–28.5 inHg, 2,400–2,750 RPM, 6–21 US gal/h,
bank within ±5° and vertical speed within ±150 ft/min. The range
over the interval may not exceed 0.6 inHg, 45 RPM or 0.5 US gal/h.

Match to the nearest simulator interval using median pressure altitude,
manifold pressure, RPM, outside air temperature and flow. Require
differences within 500 ft, 0.5 inHg, 50 RPM, 5 °C and 0.5 US gal/h
respectively. Divide differences by these scales and minimize the sum
of squares across all qualifying pairs for the file. Repeat with all
five bounds halved. One simulation may match many recordings.

Neither indicated power nor airspeed is part of the distance.
Interpret the observed GIFD `E1 %Pwr` values as fractions and exclude
the pair if any value is missing, zero, negative or above 1.2.
This interpretation applies only to exports using that scale.
The difference is simulator shaft power as a percent of rated power
less the logged indication, in percentage points. The [display
discussion](../../tools/sr20g6/eis.md) explains why the quantities can
differ. This exercise cannot identify torque, airframe mass or the
avionics algorithm.

### Can the peak order be resolved?

The same tool checks EGT changes in 15, 30 and 60 second windows,
including both endpoints. In each file and for each duration, retain
the largest qualifying fall in flow before examining the temperature
readings. The file groups can overlap. Require 100–166 KIAS, bank
within ±10°, 1,500–12,000 ft pressure altitude, 2,400–2,750 RPM,
18–27.5 inHg and 6–21 US gal/h. RPM and manifold pressure ranges
must stay within 60 RPM and 0.5 inHg. Flow must fall by 0.6 US gal/h
at the endpoints and 0.8 US gal/h between the first and last
three-sample medians. Reject any step down over 1.5 US gal/h, step
up over 0.2 US gal/h or cumulative rise over 0.4 US gal/h.

Require four complete EGT channels between 950 and 1,690 °F. Each
maximum must be at least 5 °F above all of the first and last three
readings. Measure the time span of first maxima and the range of
flow at those instants. Then bracket each maximum by the earliest
and latest times within 5 °F. The latest start minus the earliest
end, floored at zero, gives the smallest span compatible with those
intervals. A zero means the intervals overlap. Even a positive span
cannot identify the cause or fully order all four cylinders.

For the [ASSIST run](results-1.38.md#why-assist-did-not-pick-a-first-cylinder)
use the last 15 seconds with 25 sampling offsets back from the last
sample, separated by 40 ms. Take the first reading on or after each
tick. This tests the flow and peak calculations only. The screenshot
card does not record continuous manifold pressure or RPM. The offsets
resample one sweep. None establishes the mixture history of a recorded
aircraft.

### Lower descent and power application

The [warm approach test](../../tools/sr20g6/approach_power.py)
also accepts `--lower`. That option extends the stabilized descent
from 9 to 110 s. The four pressure holds begin between 800 and
1,050 ft pressure altitude. Score the eight descending sweeps
separately at each height. Use the same pressure, speed, altitude
and temperature matching rules. Do not pool the two entry heights
or treat repeated flights as independent recordings.

The [warm transition test](../../tools/sr20g6/warm_reversal.py) uses
the same offshore start, weather and low-altitude guards. It uses
full mixture, zero pitch trim and 81 KIAS. It requests full power
from a 3° or 4° descent with full flaps. Each path runs at 2,600 lb
forward and 3,150 lb mid-CG with 1, 3 and 5 s lever movements. The
pilot uses the [early pitch correction](validation-1.38.md#staged-go-arounds-with-fixed-trim)
and two flap commands. Record 30 s from entry. These flights are
separate from the 6,000 ft test.

Use `warm_reversal.py review` with all twelve JSON files. To compare
them with private logs, use the [transition reader](../../tools/sr20g6/reference_reversal.py)
with the same folders as above. Repeat `--flight` once per file.
Without flight arguments it returns just the recorder observations.

* Anchor each continuous 19-second window at an upward
  crossing of 2,600 RPM between the sixth and seventh samples.
  Require five readings from six to two seconds before the crossing
  at 68–95 KIAS, 1,000–2,600 RPM exclusive and median vertical speed
  from −900 to −160 ft/min.
* Require RPM strictly between 2,550 and 2,900 from the crossing
  through 12 s later. Require three consecutive positive vertical
  speeds and a median of at least +250 ft/min over the final five
  readings. Throughout the window require bank below 18° absolute
  and speed strictly between 62 and 120 KIAS.
* Compare crossings below 1,500 ft separately from those at
  1,500–4,500 ft and at or above 4,500 ft. Exclude crossings at or
  below −500 ft and at or above 6,500 ft. Sample each verified
  simulator trace at 25 offsets of 40 ms. Take the first reading
  on or after each one-second tick.
* Require all offsets and all three ramps to qualify before matching
  a weight and path. Compare the medians of those offsets with the
  same recorded event. Apply limits of 1,200 ft at the crossing,
  3 KIAS, 150 ft/min, 6 °C and 2 inHg in the earlier window and
  1.5 inHg in the later one. Take medians within a file first.
  A file can contribute to several comparisons.
* Measure the time between the first 10% and 90% manifold-pressure
  crossings only when the early and late medians differ by at least
  8 inHg, the trace is complete and the first reading precedes the
  10% crossing. A zero-second result means
  both crossings occurred in the same recorder interval.

The pressure-altitude drop starts three seconds before the RPM
crossing. The simulator's separate height measurement starts
at lever movement. The recording lacks that time and cannot
distinguish a go-around from a touch-and-go or another maneuver.
Neither the altitude drop nor the time to climb is a validation
of the scripted recovery.

#### Checking whether the earlier window is already under power

First check that the three simulator runs can admit the same
recording. For each matching variable, subtract the limit from the
largest simulator median and add it to the smallest. If the first
number exceeds the second, the intersection is empty. In the
original K comparison the 1 s and 5 s prior pressure medians differed
by more than 4 inHg at all four weight and path combinations. No
recording could satisfy the 2 inHg limit for both. Several seconds of
the slow advance were already in the earlier window.

Run the separate [entry comparison](../../tools/sr20g6/reference_entry.py)
with the same folders and twelve `--flight` arguments. It first
reconstructs the original observations. For each low event, require
an additional five uninterrupted readings at −11 through −7 s.
Apply the same entry speed, RPM, median vertical speed and bank tests
to those samples. Require finite pitch, vertical speed and pressure
altitude throughout. Use the additional five readings for the prior
medians only. Keep the crossing, final window, six matching limits,
all three lever rates and all 25 sampling offsets. Exclude missing
channels from their comparisons. The pressure rise measurement uses
the longer interval. The loss and climb measurements still use the
original one.

Count each qualifying event only once in `matched`. Events may
appear in multiple combinations. The `_speed` subsets also require
the final speed to be within 3 KIAS for every ramp. That additional
selection concerns the outcome and can only be used to show
sensitivity. Neither comparison identifies the real flap position,
loading, throttle schedule, clearance above ground or pilot intent.

For both five-second windows take the median pressure altitude
and the median of true airspeed squared divided by twice standard
gravity, expressed in feet. Compare the changes separately before
adding them. This checks how much acceleration could account for a
difference in height gained. The two window centres are 19 s apart.
The sum uses pressure altitude, so it is a diagnostic for comparing
profiles. It cannot establish excess power or validate a climb rate.

#### How often a one-second sample misses a brief peak

The transition reader also gives `cadence` for each simulator flight.
Use the same 25 clock offsets. For this check take the maximum RPM
over 30 one-second ticks starting at the lever command plus that
offset. Keep every offset regardless of whether the event above
qualifies. Count the maxima strictly above 2,730 RPM. Check the
largest delay between a requested tick and the first recorded value
at or after that tick. Retain the individual peaks and the maximum
at the simulator pilot's original sampling rate.

This is a sampling experiment on one flight. The count can depend on
the clock, sensor filtering, sample delay and duration of the peak.
Keep it separate from the peak in the 13 readings following a detected
2,600 RPM crossing and from the [frame timing check](verification-1.38.md#sampling-brief-rpm-peaks).

### Fuel flow on approach

The [flow comparison](../../tools/sr20g6/reference_flow.py) uses the
same flights and arguments as `reference_propeller.py`. Compare
the lower pressure sweeps with no extrapolation. Keep the original
file counts alongside all filtered groups.

1. At the recorded pressure, require measured positive fuel flow.
   Use the existing descent-rate group, which requires every stop
   within 100 ft/min. Repeat at the current 6.5° stop with flow
   differences no larger than 0.5 and 0.25 US gal/h. Also test a
   common subset within 0.5 US gal/h at all four stops.
2. Report the flow difference that would result from scaling logged
   flow by the ratio of simulated to recorded RPM. Subtract that
   difference from the observed flow difference. This is an
   arithmetic comparison. It cannot distinguish a change in mixture,
   volumetric efficiency or fuel metering.
3. Starting with the pressure matches before the additional
   descent-rate limit, find an alternative pressure at 6.5° that
   would agree with the recorded flow. Separately solve for RPM.
   Interpolate only on strictly increasing measured curves. Require
   the same bounds on speed, temperature and altitude at the
   alternative point. Compare both predictions on those same
   windows. The recorded pressure remains the primary reference.

Matching a second quantity changes which files qualify. A smaller
difference in that selected quantity is expected. Compare the
other outputs before considering a calibration change.

### Varying mixture at the same effective stop

For a separate simulator sensitivity check, add `--mix-test`
to the lower pressure sweep with `--lower --stop 6.5`. Use 1.0,
0.9, 0.8 and 0.7 at each weight. The pilot holds full rich
through the stabilized descent. The selected mixture command
takes effect at the start of the four pressure steps. Check actual
mixture throughout, including the 1.0 control. Retain the same
speed, pressure, clock, engine, pitch-stop and restoration checks.

Pass the eight JSON files to `approach_power.py mixture`. The
ordinary `review` command rejects these inputs, including the two
full-rich controls. Lever fractions are simulator inputs. The
recorder does not supply the corresponding mixture setting.

### Checking fuel flow at smaller throttle openings

Use the separate `--low-map --stop 6.5 --mix-test` series on the
standard trial, at each of the same four lever settings and both
weights. Omit `--lower`. The pilot leaves the 3° descent after
nine seconds on the path, with more than 1,400 ft pressure altitude
available for the seven holds. At 78 KIAS, step down from 12 to
9 inHg in intervals of 0.5 inHg. Keep the original height, attitude,
speed, clock and control guards. Use the last eight seconds of each
steady hold. Preserve a failed flight separately if it runs out of
height.

Run `approach_power.py low-map` on the eight JSON outputs. Keep each
build together and separate from the four-pressure comparison.
Compare full rich to 90%, 80% and 70% at each pressure. Report any
increase in delivered fuel as the mixture lever moves back a step,
including increases smaller than the display resolution. Small
differences in RPM, pressure and temperature remain possible.

The instrumented mixture tests record fuel mass in all tanks, engine
flow, indicated flow, the fuel map scale and the power correction.
Integrate the two flow readings by the trapezoidal rule from the
first pressure command to the final reading, including transitions.
Compare each integral with the other and the change in total fuel.
Use the medians of the steady holds for gauge comparisons. A
difference during throttle motion can include gauge lag. Older traces
can reproduce the original speed and flow scores without providing
the new measurements.

The 1.38 plugin publishes the governed target as `deck_gph`. For
the estimated flow below governing speed use
[`Deck::metering`](../../crates/sr20g6-core/src/power.rs) at the
recorded mixture, pressure, RPM, pressure altitude and temperature.
Check the feedback weight before interpreting a difference. With
partial authority, part of the native fuel response remains. The
estimate at these small openings is a consistency check within
the simulation. It is outside the handbook cruise tables.

### Checking the engine estimate during other descents

The [metering comparison](../../tools/sr20g6/reference_meter.py)
evaluates the [model itself](../../crates/sr20g6-core/examples/metering.rs).
Build the example from the same revision as the candidate.

```powershell
cargo build --release --locked -p sr20g6-core --example metering
python -B tools/sr20g6/reference_meter.py --probe target/release/examples/metering.exe $Folder1 $Folder2 $Folder3
```

Pass the same local collections in the original order. The example
reads five numbers per line from standard input. They are lever
fraction, inHg, RPM, pressure altitude in feet and outside air
temperature in °C. It returns the estimated gal/h and feedback weight
for a healthy engine. No aircraft identifier goes to the example.
Keep the resulting summary with the private records.

Use the common reader and deduplication rules. Select disjoint,
continuous eight-second intervals. After an accepted interval,
resume the search at the next unused second.

| Reading | Required throughout | Largest span |
| --- | ---: | ---: |
| Manifold pressure | 8.75–12.25 inHg | 0.5 inHg |
| RPM | 1,750–2,400 | 60 |
| Indicated speed | 60–125 kt | 5 kt |
| True speed | 60–135 kt | |
| Descent | 75–1,500 ft/min | |
| Absolute bank | At most 15° | |
| Oil temperature | 120–240 °F | |
| Outside temperature | −20 to 45 °C | |
| Pressure altitude | −500 to 3,000 ft | |
| Fuel flow | Over 0.1 and under 25 US gal/h | |

Use the medians of the observations in each interval. Estimate fuel
at 100%, 90% and 80% lever travel. Subtract the measured flow
**before** taking further medians. Split by recorder and at 9.75,
10.25, 10.75 and 11.25 inHg. Include each boundary in the higher
band. Compute one median per file per band and then the median
and quartiles across files. The same file may appear in several
bands.

This sample is broader than the stabilized final approach comparison.
It tests the estimated fuel demand at observed engine states. It
cannot identify actual mixture or reproduce flight conditions. Check
installed fuel delivery, the gauge and the tanks separately.

### Comparing tank changes and continuous flow

Keep the raw integral across the entire pressure sequence. Compare
it with [a second calculation](../../tools/sr20g6/meter_balance.py)
that recognizes the timing of the tank indication. X-Plane can
report dozens of flow readings between changes in total tank mass.

* Locate successive decreases in the tank reading. Reject increases,
  telemetry gaps and irregular or missing steps. Require at least
  30 updates and 0.7–1.3 s between them. Keep the same sampling
  and flight clock checks.
* Start from the mass **after** the first update. Stop immediately
  after the last. Place each endpoint midway between the readings
  bracketing its change. Integrate to interpolated endpoints.
* Repeat with the shortest and longest possible intervals from those
  brackets. This bounds uncertainty due to sampling the endpoints.
  It does not bound instrument accuracy or modeling error.
* As a separate timing check, sum one second of flow per observed
  debit after the first, using the mean flow on either side of the
  step. Compare the result with the same tank loss. This calculation
  tests a possible update rule. Keep the continuous comparison even
  if the discrete check agrees more closely.

#### Parked sweeps

For a `static_power.json` with tank observation enabled, use the
parked variant from the repository root. It replays the original
sweep checks. Retain the whole-interval 2% decision even when
aligning to the updates reduces the measured difference.

```powershell
python -B -c "import json,sys,pathlib; sys.path.insert(0,'tools/sr20g6'); import meter_balance as m; print(m.parked(json.loads(pathlib.Path(sys.argv[1]).read_bytes())))" $trace
```

Set `$trace` to the path of the saved sweep. This comparison starts
at the first 1,000 RPM hold and ends with the last target. It
includes the moves between settings. Only the selected left tank
may change. The parked sample spacing sometimes exceeds 0.4 s.
Reject gaps over 0.6 s, require at least 30 mass changes and check
that each pair of brackets admits a spacing of 0.95–1.05 s.
Require the mean spacing to be in the same range. A first or last
plateau over 1.05 s also rejects the comparison. The in-flight
check retains its own 0.21 s maximum sample spacing.

### Leaving the low-power range

Run [warm_reversal.py](../../tools/sr20g6/warm_reversal.py) with
`--path 5` in the separate trial. From 81 KIAS and full flaps,
use 70 s on the steeper path to reach the low pressure region.
The scripted pilot advances power over 1, 3 or 5 s and uses the
same flap gates as the 3° and 4° series. Test each ramp at both
weights. This simulator stress case is separate from the approach
comparisons with flight recordings.

Use `warm_reversal.py meter` on the six results. Check initial
consumption and map scale, the first pressure sample at or above
12 inHg, every subsequent reading above that pressure, peak engine
and gauge flow, height loss, RPM, flap timing, tank and clock checks.
Use the pressure sampled by the plugin to check the correction and
retain the native pressure as a cross-check. Keep any late release
in the score. The original `review` command excludes these flights.

### Replaying the paired mixture checks

Use [fuel_review.py](../../tools/sr20g6/fuel_review.py) with the
eight baseline files and eight candidate files for each profile.
The reader arrived after the K build. It uses the same flight and
sensor checks and requires the two trials to share a pilot and
entry profile. It allows the original four-pressure reference
without the extra fuel sensors. Keep the diagnostic repeat separate.

```powershell
python -B tools/sr20g6/fuel_review.py --reference $FourJ --candidate $FourK
python -B tools/sr20g6/fuel_review.py --low-map --reference $SevenJ --candidate $SevenK
```

Each variable holds the paths to the eight corresponding
`approach-power.json` files. The report includes observation hashes,
tanks, paired changes in aircraft response and every nonpositive
drop at successive mixture and pressure settings. Exit status 2
reports a tie or reversal on the candidate. A missing or invalid
flight stops comparison. This checks direction in these simulator
samples. Very small differences may be dominated by sampling.

### Checking the fuel scale on the same frame

A pilot sample reads several datarefs over separate Web API requests.
When pressure rises quickly, the scale and pressure in one sample
can come from different frames. Keep the original pilot trace and
repeat all six 5° flights on an instrumented copy.

Build [meter_probe.cpp](../../tools/sr20g6/tests/meter_probe.cpp)
as a 64-bit aircraft plugin as for the
[touchdown observer](../../tools/sr20g6/landing.md).
Use a separate trial such as `f138k` and put its single additional
file at `plugins/MeterProbe/64/win.xpl`. Match the aircraft file,
Field plugin, manifest and all other installed files to the
ordinary trial. Keep the six flights in order in a single session.
The pilot allows the `f` trial prefix only for this metering profile.

The observer reads Field pressure, RPM, scale, fuel flow and
governor demand alongside the native low-altitude best-power fuel
coefficient in one callback after the flight model. A second
callback records the cycle number before physics. Each pair must
have the same separation throughout the flight. In this simulator
the counter advances between phases. In the offline host they
share a number. In both cases the next before-physics callback
must follow the previous after-physics callback by one count.
The observer counts
frames with scale above 2 on both sides of 12 inHg. It saves
1.5 s before and 8 s after the first rising crossing following
15 s below the threshold. Output goes to the simulator log when
sampling ends. The fuel flow in a frame can reflect the previous
map setting. Use the coefficient readback to check the scale.

```powershell
python -B tools/sr20g6/meter_frames.py $SessionLog $OrderedCards
```

Supply the closed session's `Log.txt` and the six `reversal.json`
paths in flight order. The [reader](../../tools/sr20g6/meter_frames.py)
checks the flight identity, crossing time, entry pressure, RPM,
fuel scale, peak RPM, continuity and native coefficient divided
by scale. Any late frame sets exit status 2. Missing coverage or
a mismatched trace invalidates the comparison. Keep pilot and
observer counts separate. A repeat cannot recover the exact frames
from an earlier uninstrumented flight.

For every apparent Web API exception, search the saved window
independently for the pressure and scale readings. Allow 0.000001
inHg and 0.00000025 of scale for decimal rounding. Attribute a
reading only if each value occurs once in the window and both
match times within 0.21 s of the pilot timestamp. The report gives
the actual scale at the pressure sample, pressure at the scale
sample, both frame indices and their signed time difference.
Ambiguous matches stay unresolved. No pilot observation is
replaced by a reconstructed value.

## Pitch during deceleration

The [slowdown comparison](../../tools/sr20g6/reference_slowdown.py)
compares attitude changes across five indicated speeds. It uses the
same approach and rollout pairs as the 22 °C analysis. Read the
recordings with `--roots` and folders in the original order. Confirm
that the file counts, overlap, repeated timestamps and starting
pitch distributions match before comparing the narrower set.

1. Find the longest qualifying group between 45 and seven seconds
   before the downward 52 KIAS crossing. The usual four consecutive
   seconds at 76–80 KIAS, 350–490 ft/min down, within 5° of level
   bank and with groundspeed within 6 kt of indicated speed apply.
   Keep the original final and rollout criteria.
2. From the last reading of the stable interval through that crossing,
   reject a missing pitch, bank, airspeed or groundspeed, bank over 10°,
   an increase more than 3 kt from the running minimum or a drop
   exceeding 6 kt in one second.
3. At 72, 68, 64, 60 and 56 KIAS interpolate pitch between the two
   adjacent samples at the first downward crossing. Subtract the
   stable approach median. Also take differences between the actual
   crossings within each record. Take medians per file, then across
   files for that recorder. A constant installation offset cancels.
4. With `--sim` supply the 22 °C calm full-flap `landing.json` records.
   Sample the trace at the first observation after each one-second
   tick at 25 offsets. Each set of offsets describes one approach.
   Retain the number surviving the same filters.

Use the [post-contact comparison](validation-1.38.md#post-contact-pilot-comparison)
to assess pilot sensitivity. Neither an indicated speed nor a sudden
pitch change locates wheel contact in the recordings. The measured
difference can include gear compression, braking, flap changes, local
slope, different types of landing or aerodynamic differences. Keep
the uncertainty about airframe loading and control inputs.

### Comparing records with similar deceleration

Use [slowdown_match.py](../../tools/sr20g6/slowdown_match.py) after
reviewing the landing and the original slowdown comparison. Verify
the starting distributions of the duration and both pitch changes
per recorder, including the quartiles when there are five or more
files. For each simulator sampling phase, keep recorded events
within one second of the time from 72 to 56 KIAS. For the narrower
comparison also require pitch change from 72 to 64 KIAS to match
within 1°. The outcome is the change from 64 to 56 KIAS. Leave that
measurement out of both filters.

An event must pass both filters itself. Take the median outcome of
the retained events in each source file, then subtract it from the
simulated outcome. Report the range of contributing file counts
across all sampling phases, including zeros. Compute gap statistics
only for phases with data. This is an exploratory sensitivity test.
The intervals share the pitch reading at 64 KIAS. The 72–56 kt time
can span braking. Neither filter recovers the brake or elevator
inputs in the recorded aircraft.

### Timing the pitch change through the roll

The [transition check](../../tools/sr20g6/reference_transition.py)
reuses the paired approach and slowdown filters. Retain the complete
baseline and slowdown summaries so a second reader can reproduce
the population before adding the new timing checks. Use the first
one-second sample below 72 KIAS through the first groundspeed at or
below 40 kt in the matched rollout. The first sample below 52 KIAS
appears once in the joined sequence. Reject an invalid attitude,
bank beyond 10° or a groundspeed increase over 3 kt between
consecutive samples in the added segment.

Use the earliest highest pitch reading. Measure its difference from
the earlier approach and the later roll within that same event.
Take the largest signed decrease over one second and over two
seconds using the actual readings. The two intervals need not end
on the same sample. Count seconds before the first sample below
52 KIAS as positive. Negative values indicate a later reading. These
are discrete changes over fixed intervals. They cannot recover the
instantaneous pitch rate or the moment of tire contact.

Aggregate repeated events by file, then by recorder. Reproduce the
same measurements from the 25 alignments of each verified simulator
flight. Treat a full set of alignments as one flight. Compare the
whole change, the peak and the maximum decrease separately. In the
[simulator pilot test](verification-1.38.md#stick-release-after-main-contact),
a change in release technique can affect the maximum one-second
drop while leaving the earlier peak and the 64–56 KIAS difference
nearly unchanged.

## Speed and pitch during rotation

[Compare takeoff windows](../../tools/sr20g6/reference_rotation.py)
using the first sample at or above 52 KIAS after a groundspeed
of 15 kt or less in the preceding 30 seconds. Require at least
three pitch readings at 20–40 kt groundspeed. Use their median
as the reference, which reduces a constant pitch offset. Time
the next crossing of 63 or 71 KIAS within 20 seconds. Apply both
speeds to the real files independently of any loading assumption.
These numbers identify samples. They do not identify rotation,
wheel contact or pilot intent.

Keep six readings from the speed crossing through five seconds
later. From 52 KIAS through the end of the window require bank
within 5°, 45–110 KIAS, 2,450–2,850 RPM, 15–32 inHg and complete
pitch readings. A clock break starts a new segment. Never reuse
a later crossing on the same acceleration as a substitute for
a failed window. Retain decreases in pitch. Measure the largest
fall from the highest earlier sample within those six readings.
Summarize events within a file before taking medians by recorder.

Compare pressure altitude within 500 ft and temperature within
5 °C of the selected simulator conditions. These groups overlap.
The 22 °C comparison uses 171 ft pressure altitude. For each
simulated departure, [verify the pilot](../../tools/sr20g6/rotation_review.py)
and repeat the selection on 25 one-second grids, shifting the
first sample by 0.04 s between grids. Use 63 KIAS for the light
card and 71 KIAS for the heavy one, including when testing an
alternative pilot. Count sampling phases separately from flights.

[Match similar speed changes](../../tools/sr20g6/reference_rotation_match.py)
on a standard 22 °C Caldwell exercise at each weight. At each
sampling phase keep events within one second of the elapsed time
from 52 KIAS to the reference and within one knot of the following
five-second gain. A second comparison also requires median RPM
within 50 over the entire window. Apply all filters to the same
event before taking the median per file. Show the range of file
counts including empty phases. Compute gaps only where there is
evidence and keep the unsigned count separate from the signed
simulator minus observed difference.

Use `--folders` for local recorder directories, `--takeoffs`
for the takeoff JSON files and `--out` for a new private report
outside the repository. The second tool requires both weights on
the same build. RPM and acceleration also depend on technique,
wind and loading. Even a close match cannot establish elevator
input, aerodynamic incidence or a real-world flap setting.

### Same recorded departures across four pilot settings

The [paired pilot comparison](../../tools/sr20g6/rotation_pilot_match.py)
uses two weights and four pilot settings in the separate
[Z sensitivity session](verification-1.38.md#pilot-sensitivity-on-z).
Use `--folders` for local inputs, `--session` for that complete
monitored session and `--out` for a new private file. The two
speed clocks stay fixed while changing the pilot inputs.

Within each recorder, speed clock and sampling offset, require a
single observed departure to meet the timing, speed gain and optional
RPM criteria against all four simulated departures. If two events
from the same recording match different pilots, discard both unless
one matches every pilot. Compute the median pitch change per file
among the common observations. Subtract it from each simulated
pitch change. Compare absolute errors on the same files before
taking medians over files and then eligible offsets. Preserve empty
offsets in coverage counts. One simulated departure per case cannot
establish repeatability. This comparison does not identify the
aircraft mass, actual rotation cue or flap position.

### Matched cruise across three builds

[reference_cruise_pair.py](../../tools/sr20g6/reference_cruise_pair.py)
uses the [same input limits](#indicated-power-at-a-matched-cruise-point).
Pass one `--first`, `--second` or `--last` argument per simulator
case in each of three distinct builds. For the G, K and V
comparison the three builds are in that order. Each must have
the same 51 named cruise points. The earlier independent
comparisons can select a different window or point on each build.

Require one recorded window and one common named simulator
case to meet all five limits on all three builds. Calculate the
sum of squared input differences divided by their respective
squared limits for each build. Select the smallest worst sum per
file. Resolve ties by earlier window and then by case name.
Exclude invalid outcomes after selection. Report a missing true
airspeed separately from an invalid power indication. Preserve
each build's recorded aircraft and input hashes locally.

Repeat with the original bounds halved and separately with a
longer steady segment. In the latter screen use a 15-second
block only after another 45 contiguous seconds. Over the whole
minute require the same stability bands on manifold pressure,
RPM and flow, and vertical speed within 100 ft/min of level.
Use the final 15 seconds for matching and measurement. The
screens overlap. For each recorder take the median of the paired
changes within files. The difference of two unpaired medians
can conceal a change in which samples qualify.

### Rotation timing on a common set of recorder files

Use [rotation_timing_match.py](../../tools/sr20g6/rotation_timing_match.py)
with `--folders` for the local log folders, `--timing` for the
two opposite-order transition sessions, and `--out` for a new
private report. Optionally add both aft-rate sessions with
`--rate`. Review each build separately. Do not publish device
identities or raw positions.

Use four planned low-elevation conditions. Compare the heavy
near-sea-level case to the 15 °C band and the other three
cases to the corresponding Caldwell band, at 5 °C or 30 °C.
Allow 500 ft and 5 °C either side. Require the same departure
to match the time from 52 KIAS to the common cue within one
second and the subsequent five-second airspeed gain within
one knot on every selected simulation. The second screen
also requires RPM within 50. Use the 71 KIAS clock at 3,150 lb
and 63 KIAS at 2,600 lb. Those are simulation weights only.

For each phase, take the median recorded pitch rise per file.
Calculate signed and absolute errors for both repeats before
averaging the two via their median. For the paired change in
absolute error, subtract the airspeed pilot error within the
same file. Give each file one vote, then report medians over
eligible phases. Keep all 25 phase counts. The comparison
includes captured failures with their flags. It cannot waive
a failed test or identify actual rotation inputs. Matching
speed gain also selects on an outcome affected by pitch.

### How much of the pitch difference follows the pull rate?

The four-pilot comparison used the same recorder files within
each build, case and offset. For V, use the
[split-session reader](../../tools/sr20g6/rotation_segments.py)
for the rate repeats. Every low-elevation pair came from a
complete pair in the final reverse session. Flight flags were
retained. The table gives ranges of the median signed difference
in pitch rise by recorder and condition, simulator minus recorder,
after the airspeed, time and RPM checks. Each row uses its own
intersection across all four pilots. There are six heavy and
five light comparisons per build. One light combination yielded
no matches. The weight labels apply to the simulations only.

| Build and lb | Aft limit per s | At 2 s, degrees | At 5 s, degrees |
| --- | ---: | ---: | ---: |
| U, 3,150 | 0.38 | −0.60 to +2.89 | +1.88 to +3.39 |
| U, 3,150 | 0.32 | −1.04 to +2.48 | +1.78 to +3.30 |
| U, 3,150 | 0.28 | −1.80 to +1.49 | +1.68 to +3.22 |
| V, 3,150 | 0.38 | −0.63 to +2.85 | +1.87 to +3.32 |
| V, 3,150 | 0.32 | −1.06 to +2.56 | +1.79 to +3.27 |
| V, 3,150 | 0.28 | −1.83 to +1.53 | +1.72 to +3.18 |
| U, 2,600 | 0.38 | +4.21 to +6.76 | +8.26 to +12.16 |
| U, 2,600 | 0.32 | +2.48 to +5.01 | +8.21 to +12.11 |
| U, 2,600 | 0.28 | +0.79 to +3.78 | +8.02 to +12.08 |
| V, 2,600 | 0.38 | +4.36 to +6.72 | +8.31 to +12.15 |
| V, 2,600 | 0.32 | +2.33 to +5.08 | +8.21 to +12.11 |
| V, 2,600 | 0.28 | +0.80 to +3.85 | +8.05 to +12.05 |

All rows use the airspeed handover. The clock pilot was included
in matching. At five seconds its range was +2.09 to +3.54° for
the heavy simulations and +8.29 to +12.17° for the light ones
across both builds. Some heavy comparisons had only one file
at the median offset. Keep the file and offset counts alongside
the values in the local report.

The initial pull changed early pitch more than pitch after five
seconds. The slowest pull narrowed the two-second gap in the
light tests but [exceeded the ground roll limit](verification-1.38.md#repeating-the-rate-experiment-on-v)
in the cold. The five-second light discrepancy remains large.
Without measured loading, trim, flap position, wind and control
inputs, it cannot be assigned to the flight model alone.
