# SR20 G6 ground engine indications in 1.39

This follows the [1.39 AI ground tests](egt-1.39.md#stationary-starts-on-139-ai).
It uses a separate Field systems aircraft. The [Rhino build](rhino-1.38v.md)
remains on 1.38V. All measurements here are for comparing the
simulation with recorded indications. They do not define operating
limits or starting procedures.

The [AP engine tests](engine-1.39-ap.md) follow the deposit,
fuel-flow and starter behavior through shutdown and restart.
The [final AP checks](verification-1.39-ap.md) verify continuity
through 0.40 and repeat the AO temperature comparisons.

The [AO update](#cold-egt-and-heated-restarts-on-139-ao)
reduces last-minute EGT error at 1,600 RPM and adds two
heated restart comparisons. The [verification notes](#verification-on-ao)
cover a fuel trim change observed with accumulated deposits.

The [AM update](#head-temperature-and-hot-starts-on-139-am)
adds head temperature lag, a faster cold EGT response at
higher power and a separate comparison for hot restarts.
The two-minute CHT rise is within 2.2 °F of the median
recorded rise at 1,000, 1,200 and 1,600 RPM. Initial
temperatures and the amount of recorded evidence vary.

On [1.39 AL](#live-ground-rerun-on-139-al) the 1,200 RPM cold
test settled at 12.92 inHg and 3.20 US gal/h. The first 16
seconds of per-cylinder EGT error fell from 281 to 8 °F.
The last minute fell from 144 to 4 °F. No probe rebounded on
the five measured stops. See AM below for the subsequent
tests of starts, throttle movement and head temperature.

## Ground reference

At 1,200 RPM a single EGT reading 20 seconds into the earlier cold
start matched the recordings within 1 °F. At the 500 RPM crossing
it was 704 °F above the median. At two minutes it was 163 °F below.
At shutdown the native reading fell to about 69 °F and jumped
more than 550 °F as the propeller stopped. At comparable low RPM
the running simulator also had low manifold pressure and low fuel
flow. The cruise temperature correction was inactive throughout.

### Temperature during shutdown

The three recorder groups supplied 512 stops from 510 files.
There were 141, 69 and 302 stops respectively. Use the first
sample below 480 RPM after ten seconds from 480 to below 1,700
RPM at less than 3 kt. Require at least five seconds of coverage
including the crossing, with speed below 200 RPM from the third
second onward through the available interval up to 180 s.
Take the mean of the four EGT readings minus the mean of the
four CHT readings. Normalize by this difference two seconds
before the crossing, requiring at least 200 °F excess then. This estimates how much of the excess over
head temperature remains. The crossing is observable in both
sets of logs. Exact mixture cutoff time is absent from the
aircraft recordings.

Use the earlier 60% of files by time in each recorder group to
estimate a decay curve. The table includes the remaining files
as a comparison. Coverage falls rapidly as recorders turn off.
These figures are development data.

| Seconds from 480 RPM | Earlier n | Earlier median | Later n | Later median | Model |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 271 | .892 | 241 | .899 | .892 |
| 2 | 271 | .822 | 241 | .828 | .828 |
| 5 | 224 | .774 | 212 | .782 | .771 |
| 10 | 129 | .711 | 124 | .724 | .712 |
| 30 | 36 | .560 | 31 | .567 | .563 |
| 60 | 12 | .435 | 17 | .440 | .434 |
| 120 | 4 | .294 | 5 | .293 | .299 |

The original [ground probe model](../../crates/sr20g6-core/src/eis/ground.rs)
uses the simulator's loss of combustion for the transition.
It retains each cylinder's last indicated value. For elapsed
time t the retained fraction is
`0.16 exp(−t/2.7) + 0.30 exp(−t/30) + 0.54 exp(−t/200)`.
The table uses t equal to the crossing time plus two seconds.
In the simulator t starts at zero at the transition. The time
alignment is approximate. The propeller rocking on compression
cannot restart the clock. A restart uses the residual heat
individually for each probe.


### Heating after a start through AL

The initial temperature of a stopped engine comes from the
heads. A flight loaded already running initializes at the running
estimate. Given native temperature in °F and actual RPM, the
estimate adds 204 °F and 0.032 °F per RPM from 1,200, with RPM
clamped to 700–1,650. The four additional offsets are +26, −44,
+19 and −1 °F in cylinder order. The entire addition fades out on
a cold channel between 700 and 350 °F and at high temperatures
between 1,410 and 1,650 °F. The raw channel remains the input
to both thermal responses.

Each channel follows this estimate through two first-order
responses with time constants of 6 and 65 simulated seconds
weighted 79% and 21%. Each step uses the exact exponential for
a constant input over the frame. The estimate is separate from
the ignition offsets, which the plugin adds afterward. It has no
authority over combustion or CHT. Speed above 12 m/s or engine
speed above 1,750 RPM progressively removes the thermal
correction. At 22 m/s, at 2,250 RPM or off the ground it is zero.
Invalid inputs and a released aircraft discard the probe history.
The established cruise model is unchanged.

## Ground pressure and consumption on AJ through AM

For an independent check on the two-minute runs, select
non-overlapping 11-second stationary windows with RPM range
under 95, MAP range under 0.65 inHg and flow range under
0.35 US gal/h. Take the median per file within each band and
then the median across files. Select pressure altitude from
−500 to below 1,800 ft, ambient 10–30 °C, groundspeed below 4 kt
and actual RPM within 50 of the listed speed. Oil bands use °F.
The recordings do not include throttle and mixture positions.

| RPM | Oil | Files | MAP, inHg | US gal/h |
| ---: | --- | ---: | ---: | ---: |
| 1,000 | 50–100 | 389 | 12.68 | 2.75 |
| 1,200 | 50–100 | 720 | 12.91 | 3.17 |
| 1,400 | 50–100 | 292 | 13.76 | 3.86 |
| 1,600 | 50–100 | 75 | 15.60 | 5.10 |
| 700 | 140–235 | 267 | 14.11 | 1.77 |
| 1,000 | 140–235 | 1,500 | 12.08 | 2.36 |
| 1,200 | 140–235 | 1,579 | 12.55 | 2.93 |
| 1,400 | 140–235 | 901 | 13.25 | 3.49 |
| 1,600 | 140–235 | 211 | 14.89 | 4.70 |

The [ground induction estimate](../../crates/sr20g6-core/src/power/ground.rs)
changes the simulator's manifold reference through the existing
[pressure owner](../../plugins/sr20g6-field/src/engine/adjust.rs).
Both the fuel calculation and Field displays receive the resulting
native manifold reading. No throttle, power or propeller adjustment
is used to impose a ground RPM. Throttle movement still changes the charge.

The extra scale fades with opening, ground speed, altitude,
temperature and RPM. It is fully available below 10 m/s between
700 and 1,650 RPM, at up to 32% lever, −500 to 1,700 ft pressure
altitude and 10 to 30 °C outside. It is absent while cranking and off the
ground. It reaches zero by 57% lever or 2,100 RPM, whichever
comes first. Retain the [existing warm-day correction](../../tools/sr20g6/matrix.md)
separately. Ground authority requires a successful write and
readback. If another plugin takes ownership leave its value alone.

The fuel calculation uses the [existing fresh-charge estimate](../../tools/sr20g6/airframe.md#fuel-flow-below-governing-speed-in-138)
with a filling factor of 0.925 at 80 °F oil and below, decreasing
smoothly to 0.868 at 145 °F and above. This empirical change
preserves the mixture curve. The transition starts above 800 RPM
and reaches full authority at 1,000 RPM with adequate manifold
pressure and mixture travel. There is no extra metering during
cranking, on a single magneto, with lost pressure or during a
modeled power loss. The simulation adjusts the fuel consumption coefficients.
At a healthy ground operating point the maximum ratio to
baseline can rise from 2.0 to 2.6 times. Keep the larger of
this allowance and the earlier descent allowance. Limit the
result by the highest individual coefficient and remove the
additional authority when the conditions cease to apply.

## Ground results on 1.39 AK

Two failures in the first trial, AJ, prompted a second build.
The old fuel limit held consumption to 2.77 US gal/h. On both
stops, the shaft briefly reversed with the ignition still selected.
This disabled the plugin and discarded the retained heat. Mean
EGT stepped down by 482 and 384 °F respectively. The AJ run
ended after the restart.

AK keeps the system active for a short reverse movement up to
100 RPM at rest on the ground with combustion and starter off.
If the ignition is still selected the mixture must be at cutoff.
This does not grant parked maintenance access. Replaying the
−44 RPM case with ignition on failed on AJ and passed on AK.

### Cold start at 1,200 RPM

Use the same 146 recorded starts as [the AI comparison](egt-1.39.md#stationary-starts-on-139-ai).
Each point below is the four-channel mean in °F, with the
recording median calculated across files. Zero is the first
sample above 500 RPM.

| Seconds | AI | AK | Recorded |
| ---: | ---: | ---: | ---: |
| 0 | 868 | 153 | 164 |
| 5 | 904 | 588 | 593 |
| 10 | 955 | 787 | 794 |
| 20 | 951 | 956 | 950 |
| 30 | 951 | 1,005 | 1,007 |
| 60 | 951 | 1,064 | 1,068 |
| 90 | 951 | 1,098 | 1,094 |
| 120 | 951 | 1,119 | 1,114 |

For the errors below, compare each cylinder to the median for
that channel at each second. Take the mean absolute difference
across those channels and seconds. Use one channel each for
MAP and flow.

| Seconds | EGT AI → AK, °F | MAP AI → AK, inHg | Flow AI → AK, US gal/h |
| --- | ---: | ---: | ---: |
| 0–15 | 281.20 → 8.16 | 4.893 → 2.609 | 1.876 → 1.454 |
| 16–60 | 71.72 → 7.70 | 2.274 → 0.227 | 0.613 → 0.135 |
| 61–120 | 144.35 → 3.99 | 1.976 → 0.082 | 0.460 → 0.024 |

Over seconds 61–120 the AI simulator had no matches across
RPM, fuel flow and MAP together. With AK, 24 files match within
50 RPM, 0.25 US gal/h and 0.5 inHg. Those files had medians of
1,206 RPM, 3.19 US gal/h and 12.84 inHg.

The pilot still reaches a lower power than most recordings
during the first few seconds. At five seconds the simulator was
at 1,035 RPM and 2.63 US gal/h versus 1,299 RPM and 4.76 US gal/h.
The test does not constrain transient throttle position in the
recorded aircraft. The head temperatures also remain different.
At 120 s the mean CHT was 130 °F against a median of 155 °F.
This work leaves CHT unchanged.

### Metering during a magneto check

During run-up on AK, the right and left magnetos gave 10.12
and 8.69 US gal/h respectively with the same throttle. At
2,114 RPM the new ground pressure correction already had
zero weight. The difference came from the original part-load
fuel calculation. It treated the normal left magneto timing
penalty as a malfunction.

AL keeps the existing RPM loss and the temperature response.
It allows normal part-load metering on the left magneto during
the ground check when the entire loss is the modeled timing
penalty. A failed plug, any additional modeled loss, cranking or
zero fuel pressure still blocks the part-load correction.
Neither single-magneto selection gets the additional ground
fuel allowance.

## Live ground rerun on 1.39 AL

The same five trials ran again on AL. In the final 1.5 seconds
of the right and left magneto windows fuel flow was 10.098 and
10.096 US gal/h at fixed lever. Both-magneto flow was 10.096
before the first selection and 10.102 on recovery. RPM fell
by 66.0 and 78.3 respectively. All four indicated EGTs rose
on each single magneto. The means rose by 68 and 67 °F.
The run-up passed the pilot's RPM and oil pressure checks.
The absolute run-up flow lacks a matched reference.

### Pressure and fuel balance

Take the median RPM from seconds 61–120 and the time-weighted
flow and pressure over the sampled portion of the last minute.
For the tank column use the change in total fuel mass, at six
pounds per US gallon. The used column comes from the change in the
Field totalizer over that same interval. All four flow columns are
US gal/h. The final column counts files matching speed, flow
and pressure together among all starts selected for that hold.

| Start | RPM | MAP, inHg | Indicated | Native | Tank | Used | Matches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cold | 991 | 13.005 | 2.642 | 2.642 | 2.613 | 2.611 | 5/85 |
| Cold | 1,207 | 12.924 | 3.197 | 3.197 | 3.162 | 3.160 | 25/146 |
| Restart | 1,215 | 12.640 | 2.967 | 2.967 | 2.927 | 2.926 | 6/23 |
| Cold | 1,616 | 15.211 | 5.287 | 5.286 | 5.316 | 5.316 | 2/8 |

The simulated MAP and its Field readback agreed within 0.001
inHg. Tank loss was within 1.4% of indicated consumption.
Treat the individual minute-long rates as estimates. At
1,207 RPM the 60 speed-matched records had medians of
12.94 inHg and 3.21 US gal/h. The earlier AI simulator was
at 10.88 inHg and 2.72 US gal/h.

At closed throttle after the restart, the last ten readings
averaged 715 RPM, 13.37 inHg and 1.98 US gal/h at 131 °F oil.
The median across 55 stationary files at 715 ±50 RPM and
120–145 °F oil was 14.02 inHg and 1.79 US gal/h. The middle
80% spanned 12.95–15.45 inHg and 1.56–2.09 US gal/h. The
aircraft mixture positions are unknown. Treat closed-throttle idle
separately from the correction above 800 RPM.

### Cold and warm EGT

On the 1,200 RPM repeat mean EGT was 152, 588, 788 and
1,119 °F at 0, 5, 10 and 120 seconds. Mean per-cylinder
absolute errors over the three time intervals were 8.24, 7.70
and 3.99 °F. The final minute's MAP and flow errors were
0.081 inHg and 0.023 US gal/h. At 1,000 RPM the same three
EGT errors were 15.48, 8.04 and 7.97 °F.

At 1,600 RPM they were 85.46, 72.45 and 63.68 °F. The eight
selected starts include lower flows. Only two match all
three operating variables. Their median EGT in the last minute
was about 1,193 °F versus 1,165 °F here. That small sample
does not establish a separate high-RPM probe adjustment.

Before the restart the probes averaged 839 °F, compared with
96 °F in the 23 recordings matched on speed, oil temperature
and outside air temperature.
Retain the residual heat and treat this as a continuity check.
A recording with comparable initial EGT and CHT would be
needed to assess hot restart accuracy.

### Cutoff

Each row reports a single, simultaneous interval. Find the
largest positive change in the mean of the four native channels
after combustion stops. Then measure the change over the same
interval in the four Field channels. Temperatures are in °F.

| After | Samples | Minimum RPM | Native jump | Field change | Field at 0 s | Field at 10 s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,200 cold | 97 | −49 | +553 | −2.90 | 994 | 777 |
| 1,200 restart | 99 | −41 | +489 | −2.78 | 1,011 | 815 |
| Run-up | 98 | −38 | +450 | −2.96 | 955 | 753 |
| 1,000 cold | 98 | −47 | +438 | −3.16 | 989 | 771 |
| 1,600 cold | 99 | −45 | +496 | −2.50 | 1,004 | 798 |

No individual Field EGT rose in these 491 samples. The longest
gap was 0.139 seconds. The engine monitor stayed active through
shaft reversal. These are measured datarefs, without a guarantee
that the panel was powered for every sample.

For comparison with the recordings, align to the first sample
below 480 RPM and normalize excess over CHT at −2 seconds.
The simulation retained 0.948–0.951 at the crossing and
0.862–0.865 at two seconds. Both are higher than the recorded
medians. The aircraft logs sample once a second and do not
identify the exact instant of cutoff. By five seconds the
simulation retained 0.791–0.793 and by ten seconds 0.724–0.727.

## Repeating the comparison

Use an isolated 1.39 Field aircraft. Run
[start_card.py](../../tools/sr20g6/start_card.py) with
`--warmup --probes --warmup-rpm 1200`, again with
`--warm-restart`, and separately with cold starts at 1,000
and 1,600 RPM. For the magneto check use `--probes` without
a warm-up. The observer samples an additional 11 seconds
after cutoff before switching off the ignition. That extension
applies to the final shutdown only.

Supply the four warm-up logs to
[reference_start_thermal.py](../../tools/sr20g6/reference_start_thermal.py)
with one `--sim` per log, one `--recordings` per group,
`--ground-checks` and a fresh `--out` file. Use the exact
observer that flew the trials. The report validates the
pilot hash, stable idle, pause and shutdown state, sample
spacing and active channels. It measures both fuel consumption
and the change in the EGT indications at the largest native
upward step. For the magneto-only log use `coast_down`
directly and retain the pilot's run-up checks.

## Cruise and software checks

The final trial used plugin SHA-256
`4f86b739860722d4a2b41fd5c8fc8bee1ce3a7767f2d3a9bb538850e14fd1a78`.
The aircraft file and systems script stayed the same as AI.
The six [cruise mixture profiles](egt-1.39.md) supplied 4,112
samples from 2,000 to 8,000 ft. Cruise probe weight stayed at
one, with no clipped temperatures. Across pairs with AI, the
largest absolute differences in the aligned samples were
0.0161 inHg, 0.0373 US gal/h and 1.59 RPM. AL's four EGT
channels agreed with replay of the same inputs within 0.72 °F.

The Lean Assist screen on the deliberate sweep showed four
marks, cylinder 2 first and 1 last, with −29 °F displayed.
The rapid sweep showed three marks, cylinder 2 first and
−13 °F. Cylinder 1 and the last label remained unconfirmed.
Both screenshots agreed with the detector at capture.
Real cylinder order remains unverified.

Rust formatting, Clippy, 521 ordinary Rust tests, the separate
long sweep, 1,065 aircraft tooling tests, 12 force tests and 300
headless plugin scenarios passed. The 26 live steps on AL
included five temporary idle diagnostics at ratio 1.200.
Each restored 1.316. The two sessions exited normally and
restored the protected files. Rhino 1.38V, the force profile
and its bridge remain unchanged. These systems trials do
not extend the runway or handling results.

## Head temperature and hot starts on 1.39 AM

The [head probe model](../../crates/sr20g6-core/src/eis/ground.rs)
now integrates a heating rate after an observed engine stop.
An aircraft loaded running keeps its native CHT until a stop.
The estimate uses RPM times actual manifold pressure as a
proxy for charge. Ambient temperature and head temperature
determine heat loss. A first-order lag of 20 simulated seconds
lets the indicated rise build and persist briefly after cutoff.
A separate cooling rate applies with combustion off. The same
correction goes to all four heads so that native cylinder
differences survive. The ignition model applies last.

Limit the mean correction to −30 through +32 °F. Fade it with
ground speed and RPM at the same thresholds as EGT, and
with the hottest native cylinder between 260 and 320 °F.
Discard history at liftoff, invalid input and discontinuous
head temperature. No simulator temperature datarefs are
written. These estimates apply to Field indications only.

### Cold head response

Compare each four-cylinder mean with its value at the first
sample over 500 RPM. For every second take the median rise
across the matching files. The errors below average the
absolute differences over all 121 seconds. Both the native
and Field indications come from the same AM run.

| RPM target | Starts | Recorded rise, °F | Field rise, °F | Native error, °F | Field error, °F |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 85 | 80.18 | 79.07 | 7.49 | 0.76 |
| 1,200 | 146 | 88.21 | 89.15 | 6.02 | 1.32 |
| 1,600 via 1,000 | 8 | 110.12 | 108.01 | 17.60 | 1.02 |
| 1,600 direct | 8 | 110.12 | 108.01 | 18.86 | 1.34 |

The initial conditions still matter for absolute temperature.
At 1,000 RPM the final mean was 148.5 °F versus a recorded
149.8 °F. At 1,200 RPM the simulation started 6 °F cooler
and ended at 148.6 °F versus 154.7 °F. Both 1,600 RPM runs ended at 177.4 °F versus
187.5 °F. The median rise need not equal the difference of
the two pointwise medians.

### High power during the warm-up

At 1,600 RPM and cold heads the probe estimate can add up to
45 °F more heat and shorten the fast response from 6 to
5.45 seconds. This term increases smoothly from 1,200 to
1,600 RPM and falls to zero as the heads warm from 180 to
265 °F. It leaves the cruise estimator unchanged.

The standard test pilot first holds 1,000 RPM. A separate
`--direct-warmup` test begins acquiring 1,600 RPM as soon
as oil pressure and the starter release checks pass. At five
seconds the standard and direct tests were at 1,037 and
1,588 RPM respectively. The recorded median was 1,644 RPM.
Use the same eight recorded starts for both tests.

| Trial | 0–15 s | 16–60 s | 61–120 s | Mean EGT at 120 s |
| --- | ---: | ---: | ---: | ---: |
| AL, standard | 85.46 | 72.45 | 63.68 | 1,187 |
| AM, standard | 80.73 | 35.43 | 23.51 | 1,230 |
| AM, direct | 29.91 | 31.78 | 25.10 | 1,226 |

Errors in the first three columns are mean absolute per-cylinder
differences in °F. The median recorded EGT at 120 s was 1,242 °F.
Only two files matched the standard trial's RPM, flow and MAP
during the last minute. Their median EGT was 1,193 °F versus
1,207 °F on AM. One file matched the direct trial. Avoid tuning
to one file or attributing the early difference to heat alone.

### Restart with measured residual heat

Use `--warmup --probes --warm-restart --warmup-rpm 1000 --soak-seconds 28`
on the separate trial. Count the additional 28 seconds from a
verified parked engine with the electrical controls off. No
temperatures are written and the pilot does not prime before
the restart. The additional wait allows the stored probe heat
to fall into the range of two observed starts.

The [comparison](../../tools/sr20g6/reference_start_thermal.py)
now retains short starts even if the pilot taxis after the
first 15 seconds. The normal two-minute comparison excludes
these. Use `--ground-checks` to select the short records for a
restart. Require continuous, stationary coverage from three
seconds before the 500 RPM crossing through second 15.
The earlier sample must have less than 200 RPM and at least
150 °F mean CHT. Match that sample within 60 °F mean EGT and
20 °F mean CHT, oil within 25 °F and ambient within 10 °C at
the crossing, and median RPM over seconds 5–15 within 120.
Keep one qualifying start per file. Of 218 short hot candidates,
two from different recorder groups matched the soaked start.

| Seconds | Field EGT | Recorded EGT | Field CHT | Recorded CHT |
| ---: | ---: | ---: | ---: | ---: |
| −3 | 653 | 642 | 232 | 229 |
| 0 | 670 | 662 | 232 | 229 |
| 5 | 872 | 863 | 232 | 230 |
| 10 | 957 | 971 | 232 | 231 |
| 15 | 1,005 | 1,029 | 232 | 232 |

These are four-cylinder means in °F. Recorded values are the
median of the two means. Over seconds 0–15 the mean absolute
differences were 13.25 °F for EGT and 1.38 °F for CHT.
The two aircraft records differ in starting technique. At
−3 seconds one was turning at 170 RPM and the other was at
rest. Fuel flow and elapsed time since cutoff are not matched.

The immediate test had 841 °F EGT and 234 °F CHT at −3 s.
No recording passed the same matching rule. There is separate
evidence for the heat left before ignition. In the two tests,
the 480 RPM crossing falls between samples about 1.65 s apart.
Using each boundary to estimate the EGT excess over CHT at
−2 s relative to that crossing gives these approximate fractions
remaining three seconds before the restart.

| Test | Time since 480 RPM | Field fraction | Later recorder group at nearest whole second |
| --- | ---: | ---: | --- |
| Immediate | 3.2–4.9 s | .805–.809 | At 4 s, 241 stops, median .795, middle 80% .771–.820 |
| Additional wait | 31.4–33.1 s | .558–.561 | At 32 s, 29 stops, median .554, middle 80% .536–.570 |

Both starting conditions fall within the observed spread for
cooling. The immediate restart still lacks a matched heating
trace. Keep it as a continuity test.

### Verification and recovery on AM

The final plugin SHA-256 is
`2c3d99404dd45d9f120ebb3734c760022feb31be17a86c8ccc939b5c33a5430f`.
Formatting, Clippy, 524 ordinary Rust tests, the separate long
sweep, 1,068 Python aircraft tests, 12 force tests and 300
headless scenarios passed. The last change affected only the
test pilot and its checks. The simulator aircraft file and
systems script match AL. The two completed sessions covered
13 live steps including the four temporary idle checks.
The six cruise sweeps and Lean Assist captures above apply
to AL. They were not repeated for AM.

In the main session all six holds had tank consumption within
1.3% of indicated flow. At 1,209 RPM MAP was 12.93 inHg and
flow was 3.20 US gal/h. The run-up after repeated full-rich
holds had plug deposits on both magnetos. RPM drops were
81 and 92. A separate session started with a fresh engine
condition and gave drops of 67 and 79. Flow on the right and
left was 10.114 and 10.111 US gal/h respectively. Both run-ups
passed the RPM and pressure checks.

Repeating the additional 28-second wait in the fresh session
gave 13.31 °F EGT and 1.38 °F CHT error against the same two
recordings. Across nine final shutdowns in the two completed
sessions no individual indicated EGT increased. There were
885 samples with a maximum interval of 0.144 s.

Two earlier sessions ended before completing the sequence.
One observer required exactly zero RPM throughout the wait
and rejected residual movement of 0.11 RPM. The revised test
requires the parked state and absolute speed below 1 RPM
during the wait, with zero RPM at each endpoint. On the next
attempt X-Plane exited with an access violation during flight
reload. The harness deferred recovery until the process exited.
Recovery verified the original scenery, preferences and protected
installation. Preflight caught the orphaned GTN helper from
that process. Its identity was checked before stopping it.
The two subsequent sessions exited normally and the frozen
pilot installation and profile remained unchanged.

## Cold EGT and heated restarts on 1.39 AO

### Probe changes

The [ground probe model](../../crates/sr20g6-core/src/eis/ground.rs)
adds 9 °F to AM's common cold term at full effect. The fast
time constant falls from 5.45 to 5.15 seconds. The additional
cylinder offsets are +9, −13, +22 and −18 °F. Their sum is zero
before the existing per-channel limits. In the AM standard test,
the mean signed shortfall against each channel's median during
the last minute was 32, 0, 55 and 2 °F. Increasing all four by
the same amount would move cylinders 2 and 4 away from the
recordings. The cold term reaches full effect at 1,600 RPM with
mean native CHT at or below 180 °F. It fades out by 265 °F and
at or below 1,200 RPM. The flight model, mixture and fuel metering
are unchanged.

AN ran the new cold calibration with AM's hot response.
On the 135-second soak, EGT was still 104 °F below the
recorded median after 15 seconds. AO allows the slow thermal
component to recover at up to the fast rate when exhaust
flow increases after a hot shutdown. The weight depends on
the cooler of the mean head temperatures at shutdown and
first fire, rising smoothly from 250 to 300 °F. It scales
with the fraction of excess probe heat lost during the stop
and fades with a 65-second time constant after firing. The
effect increases from zero at 1,200 RPM to full authority at
1,600 RPM. The starting indication and the steady target
are unchanged. A load without observed shutdown history
receives no recovery term.

### Cold 1,600 RPM comparison

Each run uses the same eight files as AM. Six are from one
recorder group and one each from two others. The table shows
the mean absolute error in °F against the median of each
recorded cylinder at each second. Each second and each
cylinder carry equal weight. The last column is the simulation's
four-cylinder mean at second 120. The recorded median of those
means was 1,242 °F.

| Trial and throttle sequence | 0–15 s | 16–60 s | 61–120 s | Mean EGT at 120 s |
| --- | ---: | ---: | ---: | ---: |
| AM standard | 80.73 | 35.43 | 23.51 | 1,230 |
| AO standard | 79.42 | 25.02 | 13.41 | 1,239 |
| AM direct | 29.91 | 31.78 | 25.10 | 1,226 |
| AO direct | 19.94 | 22.43 | 17.24 | 1,234 |

The standard pilot held 1,036 RPM at five seconds. Every
recording was already above 1,450 RPM and the median was
1,644 RPM. The direct test reached 1,615 RPM. Keep the early
errors separate. The difference includes throttle timing.

Removing any one file preserves the improvement. With seven
files, last-minute error ranges from 9.0 to 18.4 °F on AO
standard and 20.8 to 28.2 °F on AM standard. Individual runs
vary much more than the median. Giving every recording equal
weight and taking absolute errors **before** averaging across
files gives 57.65 to 50.95 °F for standard and 58.70 to
52.30 °F for direct.

Only two files match the last minute of both standard runs
within 50 RPM, 0.25 US gal/h and 0.5 inHg. Error against that
pair's per-channel median **increases** from 17.05 to
25.67 °F. Against the individual files the changes are
45.93 to 54.56 °F and 13.58 to 8.58 °F. The two recordings
differ by about 54 °F in median bank EGT. For direct acquisition
the tighter filter selected one file on AM and two on AO.
The broader improvement is a calibration result. It does not
establish accuracy for each mixture or individual aircraft.

### Separate short and sustained restarts

The [test pilot](../../tools/sr20g6/start_card.py) can now
generate a hot start from a running engine in one simulator load.
Use `--probes --warmup --warmup-rpm 1600 --warm-restart --heated-restart --direct-warmup`
and specify `--soak-seconds 10` or `--soak-seconds 135`.
The pilot holds power until oil reaches 166 °F and native mean
CHT reaches 322 °F. It idles for at least 20 seconds and waits
for mean CHT at or below 315 °F before cutoff. The soak begins
with the engine parked and power off. The pilot checks for a
restart without priming and waits for starter release and oil
pressure before increasing throttle. No probe values are set.

The [comparison](../../tools/sr20g6/reference_start_thermal.py)
retains the [AM matching rules](#restart-with-measured-residual-heat)
for seconds 0–15. A separate comparison covers every second
from 0 to 5. Its RPM check uses seconds 2–5 and the same
120 RPM tolerance. Both comparisons require continuous data
starting three seconds before the 500 RPM crossing. Out of
232 short and 218 sustained candidates, the highest qualifying
pre-start mean EGT was 800 °F for the short interval and 649 °F
for the sustained interval. A file can qualify for both.
Do not add the two counts.

| Additional wait and interval | Files | AO pre-start EGT / CHT | Reference EGT / CHT | AN EGT error | AO EGT error | AO CHT error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Immediate, 0–15 s | 0 | 843 / 234 | — | — | — | — |
| 28 s, 0–15 s | 2 | 653 / 232 | 642 / 229 | — | 13.25 | 1.38 |
| 10 s heated, 0–5 s | 1 | 812 / 311 | 793 / 294 | 28.22 | 29.24 | 16.50 |
| 10 s heated, 0–15 s | 0 | 812 / 311 | — | — | — | — |
| 135 s heated, 0–5 s | 1 | 498 / 296 | 539 / 278 | 44.67 | 41.11 | 18.20 |
| 135 s heated, 0–15 s | 3 | 498 / 296 | 475 / 299 | 84.65 | 45.94 | 1.64 |

All temperatures are in °F. Pre-start values are from three
seconds before the crossing. Errors are mean absolute differences
from the median of recorded four-cylinder means each second.
The immediate and 28-second runs use the original 1,200 and
1,000 RPM tests respectively. AN ran only the two heated tests.
The two-minute oil-based comparison has no qualifying files for
either heated run. The short comparison for the longer soak
uses a different file because its speed match is earlier.

In the 10-second test the one matching recording fell from
1,383 RPM at second five to 326 RPM at second nine. The cause
is unknown. EGT was already 29 °F higher in the
simulator at the crossing. Scoring the rise relative to second
zero gives 8.61 °F error on AN and 7.45 °F on AO. This check
cannot validate a sustained restart above 800 °F. There is no
match even for the shorter interval of the immediate test.

The same three recordings from a single recorder group matched
both 135-second tests. Errors against the individual recordings
fell from 83, 108 and 62 °F to 44, 70 and 40 °F. The simulated
and recorded throttle histories still differ. At the crossing
the AO simulation was at 519 RPM and 2.2 US gal/h. The recorded
medians were 734 RPM and 3.5 US gal/h. At second five EGT was
853 °F versus 934 °F. At second 15 it was 1,133 °F versus
1,157 °F. The results support faster heating in this comparison.
They cannot identify a unique probe time constant or establish
hot-start reliability.

### Verification on AO

The trial plugin SHA-256 is
`3639e57396a9ef7f37c9a24ad4ca7215ee53f24867985c318c520d1f021e9fb6`.
Formatting, Clippy, 527 Rust tests, the separate long sweep,
1,069 Python aircraft tests, 12 force tests and 300 headless
scenarios passed. AO ran 14 steps across two X-Plane sessions,
including four temporary idle checks, nine two-minute holds
and a clean magneto check. The earlier AN session ran four
steps. All three sessions exited normally and verified restoration.
The original aircraft, frozen Rhino build and profile were
unchanged. This was a ground rerun. The cruise and Lean Assist
results above remain those of AL.

Rebuilding the comparison from the original recordings reproduced
the cached evaluation of all eleven holds across AN and AO.
On AO, the last-minute tank depletion rate agreed with indicated
fuel flow within 1.2% for all nine holds. No EGT channel heated
during any of the ten final cutoffs. There were 980 samples with
a maximum interval of 0.146 seconds. The clean magneto check
gave drops of 66 and 80 RPM and fuel flows of 10.082 and 10.080
US gal/h. Cold last-minute cylinder EGT error was 7.85 °F at
1,000 RPM against 85 recordings and about 3.71 °F at 1,200 RPM
against 152 recordings.

One separate issue remains in the [fuel correction](../../plugins/sr20g6-field/src/engine/adjust.rs).
After repeated full-rich holds, the simulated plug deposit level
passed 0.40 at 109.7 seconds in the cold 1,200 RPM test. A small
positive power loss disabled metering trim. Flow fell from 3.20
to 1.89 US gal/h with virtually constant RPM and throttle.
The last-minute average was 2.98 US gal/h. In the second session
the same test with deposits under 0.10 held 3.20 US gal/h at
1,209 RPM and 12.93 inHg. No 1,600 RPM hold reached the threshold.
AO leaves the existing derating logic in place. Check continuity
at the onset of fouling separately from fuel starvation, wear
and single-magneto faults before changing it.
