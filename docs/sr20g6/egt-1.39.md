# SR20 G6 exhaust temperature evidence for 1.39

This [systems trial](systems-1.39.md) tests what appears on the
[Field engine displays](../../tools/sr20g6/eis.md#four-cruise-egt-indications-in-the-139-systems-trial).
The pilot build remains [frozen on V](rhino-1.38v.md).
All control changes in these tests are simulator inputs.

X-Plane's four EGT channels followed almost the same curve in
the previous cruise sweeps. The EIS could show four marks at one
instant, even though the [Garmin description](https://static.garmin.com/pumac/190-02183-03_a.pdf#page=127)
distinguishes the first and last cylinders to peak. Real recordings
also show ties at one-second resolution. The goal is to model
temperature response first and ask whether a difference can
actually be measured.

## Evidence and limits

- The [aircraft handbook](https://bluetailaviation.com/wp-content/uploads/2023/06/Pilots-Operating-Handbook_SR20.pdf#page=150)
  treats the fuel-flow target as an alternative to an EGT reference.
  The advisory caret and the [performance table](https://bluetailaviation.com/wp-content/uploads/2023/06/Pilots-Operating-Handbook_SR20.pdf#page=207)
  cannot establish the exact temperature or the first cylinder on a
  particular engine.
- [Recorder cleanup](recorded-1.38.md#comparing-private-garmin-recordings)
  yielded 14,262,712 seconds in 33,226 continuous sections from 5,135
  files. Group numbers refer to distinct recorded systems. Neither
  injector flow, actual manifold air temperature, mixture-lever
  position nor pilot intent was established. No private flight record
  is needed in the aircraft.
- A first pass used a quadratic curve for the lean side. It
  substantially improved mean readings but retained too much
  temperature during several observed flow reductions. The
  subsequent fit used separate rich and lean slopes and time
  constants. All comparisons here include the less successful
  cases. The later recordings were also examined while comparing
  approaches, so these are development results.

## What was fitted

The [exhaust model](../../crates/sr20g6-core/src/eis/exhaust.rs)
uses a normalized flow q. Multiply measured US gal/h by
2,500 / RPM, by 22.5 / MAP and by (273.15 + OAT) / 288.15,
with MAP in inches of mercury and OAT in degrees C.
The linear temperature reference at q = 11 is 1,428 °F plus
3.85 times the departure of MAP from 22.5 and 1.64 times
the departure of OAT from 10. The coefficients are empirical.
They do not provide a physical determination of fuel-air ratio.

A first estimate used robust weighted fits of the four-channel
mean on steady holds. RPM and altitude added little after
normalization. To estimate changes, a separate search used
4,540 non-overlapping 45-second sections from 1,808 files,
selected for flow movement before looking at temperatures.
The candidate sections stayed within 65 RPM and 0.60 inHg,
and spanned at least 0.65 in normalized flow. The 57 files
in the earlier Lean Assist timing comparison were excluded
from the search. The earlier 60% of files per recorder supplied
2,608 sections, of which 752 from 460 files reached the region
of interest between q = 7.9 and 10.6. A further 1,737 sections
were in later files and 195 in the excluded group.

Fitting used changes within each section. A constant offset
and the decaying initial probe error were removed before
scoring the temperature residuals. A smooth absolute error
with a 5 °F scale reduced the effect of outliers. Comparing
equal weighting per section, per file and per recorder gave
different curvatures. The chosen fit takes the square root
of each section's equal-file, equal-recorder weight and
renormalizes. This limits the influence of the largest group
while retaining evidence from the group that supplied most
of the lower flows.

| Channel | Offset at q = 11, °F | Flow at curve maximum | Rich slope magnitude | Lean slope magnitude | Time constant, s |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | −16 | 9.70 | 59.5 | 49 | 5.1 |
| 2 | 2 | 10.04 | 60.5 | 53 | 4.9 |
| 3 | −8 | 10.04 | 59.5 | 53 | 5.1 |
| 4 | 22 | 10.00 | 60 | 59 | 5.0 |

Slopes use °F per unit of q. Their magnitudes decrease to zero
over the last 0.4 unit on the rich side and 0.3 on the lean
side. Above q = 12 a quadratic term reduces the rich slope.
The sensor response is a first-order exponential in simulated
time. No cylinder number or recorder identity is passed to the
peak detector as a preferred winner.

## Replaying the calibration

[reference_egt_windows.py](../../tools/sr20g6/reference_egt_windows.py)
selects 31-second sections. Hold windows cannot overlap. The
median uses the complete window with no filling of gaps. The
same file may supply both a flow increase and a decrease. Each
direction retains at most one window per file, selected for
greatest qualifying flow change. The first 60% of files by
start time within a recorder form the earlier group. Any
record crossing the split is excluded from that group.

[reference_egt.py](../../tools/sr20g6/reference_egt.py) passes
only RPM, MAP, pressure altitude, ambient temperature, fuel
flow and a time step to the compiled
[replay](../../crates/sr20g6-core/examples/exhaust.rs). The
temperatures from the recording are used only for comparison.
A first run on the extracted sections and a fresh read of the
original recordings produced identical reports. The calibration
is measured before the simulator's range transitions, the limit
on corrections and the native channel deviations.

| Section | Candidates | Usable | Earlier | Later |
| --- | ---: | ---: | ---: | ---: |
| Steady | 81,499 | 71,995 | 42,144 | 29,851 |
| Flow falling | 1,224 | 1,118 | 720 | 398 |
| Flow rising | 600 | 562 | 358 | 204 |

### Later recordings

The steady column is the mean absolute error over all four
channels. The other columns compare changes from the first
four seconds of each channel. Each file has equal weight within
its group. All errors are in °F. “Instant” applies the current
equilibrium value without a probe delay.

| Group | Holds | Steady | Falling, instant | Falling, delayed | Rising, instant | Rising, delayed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 6,437 | 13.56 | 19.01 | 6.22 | 16.71 | 8.69 |
| 2 | 1,828 | 16.34 | 15.81 | 6.21 | 17.20 | 7.87 |
| 3 | 21,586 | 35.45 | 18.86 | 6.92 | 17.31 | 8.79 |

The earlier quadratic version had steady errors of 13.58, 16.64
and 35.79 °F. Timing improves the response to a common change
more than the differences between channels. Even with delay,
errors in deviations about the four-channel mean were about
2–3 °F on these changes.

### Matching simulator inputs

All 51 recorded V cruise points were rechecked with the original
matrix reviewer and pilot. The newer pilot has a different hash
and rejected the archived flights. No original result or hash
was changed. For each eligible point, take the nearest qualifying
hold per later file, allowing 0.25 US gal/h, 50 RPM, 0.5 inHg,
7 °C and 1,000 ft independently. Eighteen simulator points had
at least one match. Both calculations use the same simulator
inputs. Only cylinder 1 was sampled directly in the old matrix.

| Group | Files | Pairs | Native C1 | Fitted C1 | Estimated native, four | Fitted, four |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 31 | 45 | 35.7 | 13.9 | 33.4 | 16.8 |
| 2 | 7 | 9 | 60.0 | 19.5 | 62.5 | 17.7 |
| 3 | 50 | 69 | 94.5 | 39.7 | 81.2 | 36.2 |

Errors are mean absolute °F, again with equal weight per file.
For the estimated native four-channel column alone, apply the
observed simulator ratios from the separate
[hot hold](../../tools/sr20g6/cylinder_response.py). A larger
sample is needed in group 2. The spread in group 3 rules out
using these figures for an individual engine.

### Peak timing

The earlier [peak samples](systems-1.39.md#rechecking-stored-egt-peaks-before-139z)
supply a different question. Select only the windows inside the
warm cruise comparison limits. Of the 96 windows at three
durations, 71 qualified. Durations may use the same flight.
Each actual trace in this subset fell more than 5 °F on all four
channels from its individual maximum to its last three-second
mean. Count how often the calculated trace does as well. This
end-point measure does not by itself establish the detector's
two seconds below peak.

| Seconds | Windows | Four drops, initial | Four drops, revised | Mean absolute peak time error, s | First matched | Last matched |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 32 | 23 | 7 | 16 | 2.47 | 1 of 13 | 15 of 18 |
| 60 | 25 | 7 | 16 | 2.44 | 0 of 13 | 12 of 18 |
| 100 | 23 | 10 | 13 | 8.11 | 0 of 18 | 3 of 18 |

For timing, take the highest three-sample moving average per
cylinder. Score a label only when the recording has a unique
earliest or latest sample. The revised calculation still gives
many simultaneous maxima at 1 Hz. It does **not** predict which
cylinder on a particular aircraft will peak first. Keep this
limit separate from the display test with supplied temperature
readings.

## What the simulator changed

### Finding an indication limit without using a power loss

The first AH test stopped with the simulator still paused. A clock
readback of zero is valid in that state. The revised observer
requires a confirmed pause for zero and normal speed throughout
the running sweep. The next AH run completed the shallow decrease
at 6,000 ft. The following run aimed for 0.42 on the simulator's
mixture input. The shaft lost torque near 0.433 and the observer
stopped at 2,433 RPM. In the last in-range sample the engine was
already down to 42.6% of rated power, from about 66%. The original
setting of 0.55 was restored. The partial run is excluded from
all completed comparisons.

The extended input and the Assist exercise now stop at 0.445.
Both observers reject excursions beyond 15% of the starting
shaft power as well as deviations beyond 65 RPM from 2,500.
The new limit applies to this simulator setup only. On the
completed deep run the shaft stayed within 62.14–67.83% of
rated power and the governor held 2,495–2,506 RPM.

A fixed correction limit of 180 °F created a turn in the
indication even as the estimated probe temperature continued
rising. Allowing more correction only below q = 10.5 still
clipped 113 samples at 2,000 ft and 24.9 inHg. One channel
appeared to cool by 19 °F there. That is sufficient to mislead
the peak detector.

AI retains the 180 °F negative bound. The positive bound rises
smoothly from 180 °F at q = 11, the reference for the rich
curve, to 460 °F at q = 9.7, the lowest of the fitted maxima.
The bound is a limit on the correction, not an added offset.
The model multiplies shaft percent by q divided by actual flow
to check power at a common air charge. The correction fades out
as this value falls from 56 to 47, or rises from 79 to 93.
A large channel disagreement or out-of-range probe also
suppresses the correction. Signal handling and plug faults
remain separate from the fit.

### Predicting the AH sweeps before installing AI

Each pair began with a new paused, stabilized cruise at
2,500 RPM on a standard day. The
[mixture pilot](../../tools/sr20g6/mixture_response.py) used a
30-second decrease, except for the extended 60-second run.
Each run included a rich hold, the decrease, a 13-second hold,
a return at twice the original rate and restoration of the
original controls and pause. These are diagnostic flights.
None contributes to the POH performance score.

The [display replay](../../crates/sr20g6-core/examples/exhaust_display.rs)
used 4,114 observations in six flights. It initialized each
sequence at the paused entry condition, treating it as steady,
then used that run's actual sample intervals, raw temperatures,
flight state and engine inputs. The table shows the drop in
°F from each channel maximum during the decreasing flow and hold
to its own last five-sample median. The native column gives
the range across cylinders. The four predictions are in order
from cylinder 1 to 4.

| Pressure altitude, ft | MAP, inHg | Samples | Flow, US gal/h | Native drop | Predicted drops |
| ---: | ---: | ---: | ---: | ---: | --- |
| 6,000 | 22.3 | 639 | 10.24–11.90 | 135–138 | 0.1 / 0.0 / 0.0 / 0.0 |
| 6,000 extended | 22.3 | 921 | 9.55–11.95 | 350–357 | 10.9 / 32.8 / 30.3 / 33.5 |
| 2,000 | 20.5 | 636 | 8.91–10.36 | 194–198 | 0.0 / 7.8 / 6.9 / 6.3 |
| 2,000 | 24.9 | 638 | 11.46–13.31 | 184–187 | 0.1 / 0.1 / 0.1 / 0.1 |
| 4,000 | 23.0 | 638 | 10.52–12.22 | 157–160 | 0.1 / 0.0 / 0.1 / 0.1 |
| 8,000 | 20.5 | 642 | 9.51–11.01 | 63–64 | 0.1 / 0.0 / 0.0 / 0.0 |

All four native channels peaked in the same API sample in the
extended run. The predicted maxima came at 71.62, 62.90, 63.54
and 63.85 seconds. This separation is an output to check against
the live indications. The predicted end drops are a separate
test from confirmed cyan marks on the operating display.

### Installed cruise indications on 1.39 AI

The six repeats produced 4,107 samples at full model weight.
No estimated correction reached a limit in the sampled records.
The largest absolute difference between a native and indicated
channel was 405.03 °F on the extended decrease. At 2,000 ft
and 24.9 inHg the maximum apparent drop was just 0.10 °F.
There was no longer a false peak from the correction limit.

Two comparisons use different inputs. First, compare the final
drops with the prediction from AH. The largest difference over
24 channel results was 0.03 °F using the rounded values.
Second, [replay](../../tools/sr20g6/mixture_review.py) each
**AI** flight's inputs at the API observation rate. The last two
columns give the 95th percentile and maximum absolute difference
from live indicated samples across all four probes. All
temperature differences are in °F.

| Pressure altitude, ft | MAP, inHg | Samples | Indicated drops, cylinders 1 to 4 | Replay p95 | Maximum |
| ---: | ---: | ---: | --- | ---: | ---: |
| 6,000 | 22.3 | 640 | 0.09 / 0.03 / 0.03 / 0.04 | 0.404 | 0.605 |
| 6,000 extended | 22.3 | 918 | 10.91 / 32.77 / 30.29 / 33.48 | 0.339 | 0.594 |
| 2,000 | 20.5 | 639 | 0.04 / 7.78 / 6.90 / 6.36 | 0.477 | 0.680 |
| 2,000 | 24.9 | 635 | 0.10 / 0.07 / 0.08 / 0.08 | 0.528 | 0.745 |
| 4,000 | 23.0 | 638 | 0.10 / 0.05 / 0.05 / 0.05 | 0.454 | 0.658 |
| 8,000 | 20.5 | 637 | 0.08 / 0.01 / 0.02 / 0.02 | 0.351 | 0.569 |

On the extended AI sweep, X-Plane's four native values all
peaked at 52.247 s. The installed display peaked at 71.701,
62.920, 63.561 and 63.883 s. These span 8.781 s. Each peak was
within 0.09 s of the peak predicted from the earlier flight.
The largest observed step between successive API samples was
1.34 °F on the display and 49.55 °F in the native readings.

The paired flights have the same input schedule. Cruise trim
settles anew before each run. Comparing the runs every 0.5 s,
the largest differences were 0.0166 KIAS, 2.02 RPM, 0.0091 inHg,
0.065 US gal/h, 0.316 percentage point of shaft power, 0.29 °F
oil and 0.46 °F on any CHT channel. Both runs of each pair
restored the original controls and pause. This checks that the
display follows the implementation. The [recorded peak timing](#peak-timing)
still limits its use as a prediction of an individual engine.

### Lean Assist at two sweep rates

Two new flights tested the actual ENGINE page at 6,000 ft and
22.3 inHg. [The pilot](../../tools/sr20g6/lean_check.py) entered
from the map, opened the page, enabled ASSIST, reduced the
simulator mixture input from 0.620 toward 0.445 in steps of
0.005 and held the final position. First check the indicated
temperatures and flow. Then read the detector, inspect the
screen and verify restoration of the entry state.

The [detector](../../crates/sr20g6-core/src/eis/mod.rs)
requires a drop of at least 5 °F for two continuous seconds
during leaning. The test requires a separate final window
of at least 2.25 s. A maximum can occur well before confirmation.
Cylinders are ordered by the time of their maxima. Equal times
at the relevant extreme leave the label blank.

On the slow run the four native channels peaked together at
26.121 s after the first observation with ASSIST active. The
sampled indications peaked at 47.262, 37.707, 38.213 and
39.220 s in cylinder order. The first mark appeared in the
45.760 s sample and the fourth in the 54.820 s sample. The
last 2.368 s qualified. At the last sample the indicated
drops were 7.49, 27.99, 25.18 and 28.07 °F.

The screen showed four cyan marks, **1st** below cylinder 2
and **Last** below cylinder 1. Cylinder 2 was selected at
1,431 °F with Δ PEAK of −29 °F. The screenshot time readback
came 0.502 s after the last telemetry sample with the engine
still running.

On the rapid run, cylinders 2, 3 and 4 reached their recorded
high in the same 14.736 s API sample. At 20.343 s cylinder 1
was still at its highest observed temperature. The other three
had dropped 12.77, 10.81 and 12.60 °F. Exactly three qualified
through the final 2.392 s. The live detector confirmed the
third by 19.815 s. No sample showed a fourth mark or Last.

The screen showed marks on 2, 3 and 4, **1st** below 2 and
Δ PEAK of −14 °F. There was no **Last**. The detector runs
at the simulator frame rate. The slower API samples resolve
the three drops but cannot independently establish which
of those three maxima came first.

Both checks used the same lever range at full cruise model
weight. The governor stayed within 2 RPM of 2,500 and power
at the shaft stayed between 62.03% and 66.44%. The cockpit
percent gauge uses the [separate indication model](systems-1.39.md#engine-power-indication-on-139-ab).
The observed difference between these two screen states
applies to the tested rates, initial settings and observation
times. It does not imply that a rapid sweep always produces
three marks.

## Stationary starts on 1.39 AI

[Two new ground runs](../../tools/sr20g6/eis.md#checking-the-start-separately)
test where the cruise correction should be zero. Both use the
same 20 °C day, full rich mixture after firing and 1,200 RPM
target after the initial 1,000 RPM check. The cold run begins
with the aircraft shut down. The other begins running, idles,
shuts down and restarts. Neither writes an engine temperature.

The [comparison](../../tools/sr20g6/reference_start_thermal.py)
uses the first sample above 500 RPM following a stopped engine.
Require six preceding seconds in the aircraft file, with the
first four below 150 RPM. Retain uninterrupted two-minute records
at less than 4 kt groundspeed and starting pressure altitude
from −500 to below 1,800 ft. From second 15 the median must be
within 120 RPM and each reading within 275 RPM of the target.
Match initial oil within 25 °F and outside air within 10 °C.
Keep the first qualifying start per file. A single aircraft
can account for many files. Only the simulator readings are
interpolated to whole seconds. The first observed crossing
has finer timing in the simulator than at 1 Hz in a recording.

### Cold start

The matched files supplied 146 starts, 46 from group 1, five
from group 2 and 95 from group 3. The parked simulator EGT was
59.8 °F. The recording median before the crossing was 67.0 °F.
Recorded starting temperatures here and on the warm comparison
use the median of the four readings from −6 through −3 s.
The simulation uses its verified parked reading.

The table compares the four-channel means in °F. Brackets give
the 10th to 90th percentiles across recordings. The simulator
columns use Field datarefs, including before the displays power
up. These are instrument inputs. Only the airborne Assist tests
above include screenshots.

| Seconds after crossing | Field EGT | Recorded EGT | Field CHT | Recorded CHT |
| ---: | ---: | --- | ---: | ---: |
| 0 | 868 | 164 [117–219] | 60 | 66 |
| 5 | 904 | 593 [437–699] | 63 | 67 |
| 10 | 955 | 794 [685–911] | 66 | 69 |
| 20 | 951 | 950 [890–1,053] | 73 | 74 |
| 30 | 951 | 1,007 [955–1,085] | 80 | 81 |
| 60 | 951 | 1,068 [1,024–1,129] | 99 | 105 |
| 90 | 951 | 1,094 [1,061–1,158] | 116 | 130 |
| 120 | 951 | 1,114 [1,083–1,180] | 130 | 155 |

A reading around 20 seconds would miss both problems. The
simulated probes heat too quickly at first, then level off
while recorded temperatures continue to rise. At the crossing
the simulator was at 532 RPM and 2.31 US gal/h. The recording
medians were 752 RPM and 3.42 US gal/h. One-second sampling
and the initial throttle sequence matter most in the first few
seconds.

Check each trace's median between seconds 61 and 120. The
simulator was at 1,208 RPM, 2.72 US gal/h, 10.88 inHg and
951 °F EGT. Of 146 recorded starts, 59 matched within
50 RPM. Their median MAP was 12.92 inHg and EGT was 1,106 °F.
Ten also matched within 0.25 US gal/h. Their MAP was 12.32 inHg
and EGT was 1,116 °F. **None** also matched MAP within 0.5 inHg.
The late difference cannot be assigned to probe response alone.
Retain the [earlier 1,600 RPM comparison](recorded-1.38.md#simulated-warm-up-on-137g)
as a separate condition.

### Warm restart and shutdown

After shutting down a running aircraft the simulator crossed
500 RPM just 2.8 s after the test confirmed a parked engine.
The comparison found 23 files with comparable oil, ambient
conditions and speed. Five came from group 1, one from group 2
and 17 from group 3. The measured starting conditions differ
too much for estimating a warm restart correction.

| Four-channel mean, °F | Field | Recorded median | Recorded 10th–90th |
| --- | ---: | ---: | ---: |
| Parked EGT | 651 | 96 | 80–159 |
| Parked CHT | 232 | 107 | 90–135 |
| EGT at crossing | 806 | 206 | 155–255 |
| EGT at 120 s | 952 | 1,118 | 1,105–1,162 |
| CHT at 120 s | 239 | 186 | 167–202 |

Of the 23 files, 11 matched the simulator's median speed in
the final minute within 50 RPM. Three also matched flow within
0.25 US gal/h. None also matched manifold pressure within
0.5 inHg. The flight records do not establish the time since
the previous shutdown.

There is independent evidence of an abrupt change in the
native EGT input. At mixture cutoff, with combustion stopped
and the shaft slowing through 150 RPM, compare adjacent samples
less than a second apart. The table gives the largest change
in four-channel mean in each stop. Field datarefs followed the
native channels to within 0.01 °F in these pairs. Cruise weight
was zero throughout both ground tests. These measurements do
not establish that a powered screen showed each change.

| Stop | RPM before and after | Interval, s | Native mean EGT, °F |
| --- | ---: | ---: | ---: |
| After cold start | 71 to 10 | 0.511 | 69 to 621 |
| Before restart | 64 to −7 | 0.229 | 69 to 652 |
| After restart | 62 to −37 | 0.487 | 69 to 622 |

The [subsequent ground trial](ground-1.39.md) addresses this
rebound and the low-power readings. The AI findings called for
separating probe cooling after
cutoff from heat input after firing. A global temperature offset
would move the first and last samples in the same direction.
