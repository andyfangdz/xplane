# SR20 G6 Field Edition · 1.38 trial results

This report compares an X-Plane engineering trial with 1.37G. See the
[study audit](audit-1.38.md) for the outstanding limitations, the
[validation record](validation-1.38.md) for reference flights, source
identity and timing, and the [recorded engine data](recorded-1.38.md)
for a separate comparison. The figures describe a simulator. They
do not provide operational limits for an airplane.

## Governor response under power

The [six lever movements](../../tools/sr20g6/governor_card.py) ran
at 2,600 and 3,150 lb, clean, with a 100 KIAS target. At each weight
the pilot moved to and from full power in one second and in three seconds.
The moves to 72% and to the 87.5% detent took two seconds. Each phase
included seven more seconds at the selected position.

| Measurement | 1.37G | 1.38A |
| --- | ---: | ---: |
| Phases within limits | 24/24 | 24/24 |
| Lowest sampled speed on reduction, RPM | 2,443.9 | 2,444.2 |
| Highest sampled speed, RPM | 2,701.1 | 2,701.1 |
| Range of final median RPM at the 2,500 command | 2,499.14–2,500.44 | 2,499.12–2,500.44 |
| Range of final median RPM at the 2,700 command | 2,699.44–2,699.75 | 2,699.45–2,699.77 |
| Longest settling time after the ramp, seconds | 1.54 | 1.51 |

Settling requires the remaining samples to stay within 10 RPM for
at least one second. Limits were three seconds after the scheduled
ramp and a 2,730 RPM peak. All four 1.38A traces passed the
[clock check](validation-1.38.md#test-clock). This exercises
the powered governor. Abrupt go-arounds, engine cutoff and recovery
of the native governor have separate tests. The result leaves the
[departure RPM difference](recorded-1.38.md#137g-rolling-starts)
unresolved.

### Switching the Field model off and back on

In two level flights the [handover test](../../tools/sr20g6/handover_card.py)
disabled the Field model through the aircraft's own switch. The switch
released the overrides and restored native flap coefficients. It also
handed the standby display back to the donor. Ownership changed within
0.087 simulated seconds on both legs of each handover. This measures
the change of ownership. The shaft needs more time to reach its target.

| Flaps | Entry KIAS | Entry RPM | Native demand, RPM | Native shaft, RPM | Re-engaged shaft, RPM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Up | 114.9 | 2,499.3 | 2,634.6 | 2,635.1 | 2,497.8 |
| Half | 89.9 | 2,498.3 | 2,626.0 | 2,626.4 | 2,497.6 |

The native governor follows the
[linear schedule](validation-1.38.md#separating-engine-losses-and-governor-demand).
It runs about 130 RPM faster at these settings with Field disabled.
The recorded demand followed the native schedule within 0.001 RPM.
These flights verify the owner flags and engine response. They do
not check what happens when the entire plugin is forcibly unloaded.

## Electric trim and control travel

All four stop-to-stop measurements in 1.38A fit the 17–23 second
[AMM comparison](../../tools/sr20g6/airframe.md#electric-pitch-trim-in-138).
The ranges bound the movement with the samples around each stop.
Times are simulated seconds, rounded to the nearest millisecond.

| Supply | Pitch direction | 1.37G | 1.38A |
| --- | --- | ---: | ---: |
| Battery | Up | Setup rejected | 19.906–20.030 |
| Battery | Down | Setup rejected | 19.877–19.984 |
| Engine at idle | Up | 39.822–39.962 | 19.892–20.040 |
| Engine at idle | Down | 39.864–39.995 | 19.854–20.003 |

Two battery runs on G lost the required stationary setup. They supply
no timing comparison. The two candidate runs contained 1,941 samples.
The largest discrepancy between the commanded and observed surface
positions was below 0.001° at rest and 0.063° in motion. With the
corresponding breaker open, both pitch and roll trim stayed put
and motor current was zero. Both worked again after reset.

The [offline spring replay](../../tools/sr20g6/forces.md#replay-the-moving-spring-center)
moved the modeled pitch centre through 0.817 normalized units over
a full stroke. Peak rate over 500 ms rose from about 0.035 to 0.070
units per second at idle. The tests used no physical joystick input
or force command. These are estimates of position and speed. They
cannot establish force, friction or the feel of the grip.

### Trim interrupt

The two [switch sequences](../../tools/sr20g6/forces.md#grip-animation-and-trim-interrupt)
covered normal travel, AP DISC held before the rocker, AP DISC
applied during travel and recovery after release, in both directions
on both supplies. All 16 candidate checks passed. Holding AP DISC
first suppressed both motion and current. When it interrupted a
moving trim motor, the first sample after the command already showed
the final trim position and current at or below 0.05 A.

| Supply and direction | Last powered sample on G after AP DISC | First stopped and unpowered sample on A |
| --- | ---: | ---: |
| Engine at idle, up | 303 ms | 88 ms |
| Engine at idle, down | 295 ms | 72 ms |
| Battery, up | No test | 69 ms |
| Battery, down | No test | 80 ms |

G had stopped moving by 61 ms in both directions. These sample
bounds show that the residual motor load has cleared. The polling
interval prevents a finer comparison of switch response time.

### Cockpit grips

The [rigging card](../../tools/sr20g6/rigging_card.py) reproduced
45 poses with 21 camera captures spanning the left and right seats,
the complete panel, trim, both axes at their stops, combined inputs
and selected click targets. All recorded grip positions matched the
surface-based prediction within 0.001 of full travel. The replay
verified the pose, click display setting, camera restoration and
file digest for each capture. Visual spot checks showed the trim and
disconnect targets following the grips. They did not measure reach in
a headset. These photos include the initial 1.38A standby display.

## Electrical continuity

### Propeller recoil

The [parked test](../../tools/sr20g6/parked_card.py) opened the
pitch trim breaker and observed the unstarted aircraft on battery
power for at least 21 simulated seconds. A reverse shaft speed of
30 RPM or more counts as a recoil sample. The original G runs
interrupted the electrical model in all three runs with recoil.
The fourth G run had no recoil, so it cannot confirm a repair.

| Observation | 1.37G | 1.38A |
| --- | ---: | ---: |
| Runs with recoil | 3/4 | 4/4 |
| Samples in all four runs | 1,909 | 1,950 |
| Samples at or beyond 30 RPM in reverse | 11 | 15 |
| Electrical interruptions | 3 | 0 |
| Samples missing the native failure flag | 11 | 0 |

On A the four reverse peaks reached 52.6–53.8 RPM. No sample
showed an active trim circuit or a lost breaker. The simulation
kept maintenance locked during recoil. These observations cover the
brief propeller motion at initial load. The shutdown and restart
check exercises a separate sequence.

### Standby display

In 1.37G both panes went black when both supplies failed, even
after selecting keep on. In 1.38A an independent device restored
battery operation but washed out in daylight. Turning it off left
a gray rectangle and both failure crosses missed the existing red
threshold. X-Plane's [OBJ8 specification](https://developer.x-plane.com/?article=obj8-file-format-specification)
describes how `ATTR_cockpit_device` supplies only the lit texture.
The donor cockpit object lacked a dark diffuse texture beneath the
two panes. Version B binds the donor's opaque black panel image to
that object. The builder checks the image digest before conversion.

| Fixed camera observation | 1.38A | 1.38B |
| --- | --- | --- |
| Left pane OFF, median RGB | 103, 108, 122 | 6, 7, 5 |
| Right pane OFF, median RGB | 95, 101, 116 | 5, 6, 4 |
| Left and right failure regions passing the red threshold | 0%, 0% | 11.38%, 11.35% |
| Green pixels in battery icon sample | 14.0% | 14.0% |

Both ten-image sequences were checked against the saved file hashes.
The B run passed the unchanged image thresholds. The
[standby card](../../tools/sr20g6/standby_card.py) also confirmed
independent 0.01 inHg changes, resynchronization from the primary,
a 57.3 second remaining shutdown prompt, battery selection, the
long-press menu, power off, restoration and failure recovery.
On internal power the display retained the horizon and pressure
instruments. Dashes replaced the lost heading source.

### Ground electrical loads

The [switching checks](../../tools/sr20g6/electrical_card.py) on B
passed at 20 engine-off and 13 engine-running points, without
an interruption. Currents below use positive values for alternator
output and negative battery values for discharge.

| State | Main 1 V | Main 2 V | Essential V | ALT 1 A | ALT 2 A | BAT 1 A | BAT 2 A |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BAT 2 only at switch-on | 0 | 0 | 24.80 | 0 | 0 | 0 | −3.57 |
| Both alternators | 27.66 | 28.64 | 27.90 | 8.02 | 12.83 | 0.33 | 0.21 |
| ALT 1 only | 27.60 | 26.86 | 26.89 | 20.22 | 0 | 0.33 | 0.21 |
| ALT 2 only | 25.44 | 28.64 | 27.90 | 0 | 12.83 | −6.91 | 0.21 |
| Both alternators off | 25.09 | 24.36 | 24.80 | 0 | 0 | −16.03 | −3.57 |
| ALT 2 overvoltage trip | 27.59 | 26.85 | 26.88 | 22.28 | 0 | 2.16 | 0.39 |
| After reset | 27.65 | 28.64 | 27.90 | 9.72 | 12.98 | 1.99 | 0.35 |

The first 1.38A run correctly reported 30.29 minutes at switch-on.
The test then required the full 30–32 minutes again after partial
discharge. It rejected 29.76 minutes at 98.29% charge. The revised
card retains the initial band. For the two final samples with a
steady isolated load it checks remaining time per unit charge and
the elapsed simulator time. On B the estimate declined by 8.44
seconds in 8.53 simulated seconds. This checks how the estimate
changes. Cutoff is measured separately.

### Crew alerts

The [alerts card](../../tools/sr20g6/cas_card.py) passed 29
observations and retained ten PFD captures. The fuel imbalance warning
produced three more simulated chime events during the observation
window and none after acknowledgment. The three low-fuel cautions
arrived with one new chime event. No new chime came with the ground
ALT 2 and stopped-engine oil pressure indications. The captured
ALERTS window displayed the three low-fuel messages and details,
and the reversionary view preserved the engine strip and alerts.
The test reads chime requests with simulator sound disabled.
It does not establish audibility, pitch or headset routing.

### Audio panel and convenience lighting

The [audio panel](../../tools/sr20g6/audio_card.py) passed all nine
snapshots. Starting from COM 2 and NAV 2 selected, opening the panel
breaker or switching avionics off selected direct COM 1 and cleared
the NAV selection. Removing COM 1 at the same time left its failure
visible. After panel power returned the prior COM 2 and NAV 2
selections returned. No transmission was requested.

The [lighting exercise](../../tools/sr20g6/lighting_card.py) checked
22 states and recorded 11 images. Door opening, ON, AUTO, OFF, a
pulled breaker, a short, fuse isolation and repair gave the expected
responses. On the timer check, the wingtip light had 1.33 seconds
remaining at the sample taken 58.19 seconds after the first reading.
It was off at 61.17 seconds. The paired exterior views confirmed
the strip switched off. An earlier interpretation that the pool
of light also disappeared was too strong. The background changed
brightness over the entire view.

The C repeat confirmed all 22 states. The wingtip command was
still active 58.12 seconds after the first reading and off at
61.12 seconds. Mean pixel values on the strip fell from 87.86 to
3.28. The pavement directly underneath measured 12.32 before and
12.64 after. The background measured about 1.6 in both frames.
The lighting command and the illuminated strip alone cannot
establish the state of the downward light.

## Starting and ground checks

Both [starts](../../tools/sr20g6/start_card.py) on B passed their
existing screens. These times run on the simulator clock from
detected firing to the first recorded oil pressure of at least
25 psi. Each idle mean uses the last 20 observations after reducing
power.

| Observation | Cold start | Warm restart |
| --- | ---: | ---: |
| Initial oil temperature, °F | 59.0 | 117.8 |
| Priming interval, seconds | 3.57 | 0 |
| Time to 25 psi, seconds | 0.40 | 0.39 |
| Settled idle, RPM | 738.5 | 729.0 |
| Settled range, RPM | 737.6–739.3 | 728.2–729.4 |

The cold run-up reached about 2,196 RPM. The right and left
magneto checks gave drops of 68.6 and 78.4 RPM. At fixed throttle
the intake restriction reduced manifold pressure from 19.48 to
16.16 inHg. Bypass restored 17.74 inHg. Removing the restriction
and returning to normal gave 19.08 inHg at the sampled point.
The warm test shut down the engine before restarting without
priming. Both runs reported successful cleanup.

### Electrical load and idle speed

The [full checklist](../../tools/sr20g6/checklist_card.py) switches
the navigation, landing and pitot loads off after the alternator
check. On B, both independent runs failed only the idle check. The
oil had reached 100 °F before throttle closure. The mean of the
last four seconds of each 30-second idle exceeded the 700–750 RPM
range. All 38 observations in the two windows exceeded 750 RPM.

| 1.38B run | Oil, °F | Mean, RPM | Range, RPM | Change between half windows, RPM |
| --- | ---: | ---: | ---: | ---: |
| First | 103.23 | 751.02 | 750.29–751.41 | +0.02 |
| Repeat | 103.27 | 751.08 | 750.11–751.94 | −1.26 |

The two runs each completed the nine stages, three screenshots
and shutdown. The repeat needed [harness recovery](validation-1.38.md#recovery-checks-during-validation)
after X-Plane exited. The saved result includes the complete trace
and a successful return of the test controls. Both misses count.

In two more [load sequences](../../tools/sr20g6/idle_load.py) on B,
each setting lasted 32 seconds. Each cell is the last five seconds.
The two alternators, batteries, avionics and strobes stayed on. The
pitot heater and fuel pump stayed off. Both NAV and LAND changed
together. The last step restored the original settings before
shutdown. All ten windows met the stationary, control, continuity
and stability checks when reviewed again from the trace.

| Sequence, RPM | 1.326 on | 1.326 off | 1.316 off | 1.316 on | 1.326 on again |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hot, 173 to 166 °F | 722.33 | 739.43 | 732.68 | 715.42 | 723.25 |
| Cold start after run-up, 90 to 100 °F | 730.42 | 746.73 | 739.47 | 722.26 | 729.35 |

The hot lamp effect fell from [37 RPM on G](../../tools/sr20g6/airframe.md#idle-with-electrical-load-in-138)
to 17 RPM on B. The change to both idle ratios in C was selected
from these diagnostics. The separate checklist checks the
result under its own load and temperature conditions.

The first packaged C checklist passed. The three checklist runs
used the same script digest. Replaying the 18 samples at the end
of C's idle gave 743.79 RPM at 103.19 °F, with a range of
743.24–745.02 RPM. The three-second mean near 11 seconds was
still 752.03 RPM. Every sample from 10.22 seconds after the first
idle reading through the end of the check was in range. The
right and left magneto drops were 67.0 and 79.1 RPM. The loaded
bus readings were unchanged at 27.62, 28.61 and 27.86 V.
The three captures on each of the three runs matched their hashes.

## Rolling power and fuel

The [rolling test](../../tools/sr20g6/rolling_power.py) replayed
[eight starts](recorded-1.38.md#137g-rolling-starts) from rest or
9 kt, with a 6, 10 or 14 second power increase. All eight C
traces passed the configuration and continuity checks across
3,559 samples. All three wheels remained down. This experiment
ends near 52 KIAS and excludes rotation.

| Measurement | 1.37G | 1.38C |
| --- | ---: | ---: |
| Median RPM drop during acceleration | 44.2 | 43.6 |
| Range of drops with five sampling offsets, RPM | 37.4–49.0 | 37.0–49.4 |
| Maximum speed of the propeller, RPM | 2,707.74 | 2,707.75 |
| Median seconds from first lever movement to 52 KIAS | 16.40 | 16.39 |
| Greatest lateral travel, m | 0.91 | 0.92 |
| Median flow at first 1,800 RPM crossing, US gal/h | 5.69 | 7.16 |
| Median flow at first 2,200 RPM crossing, US gal/h | 10.30 | 11.18 |
| Median flow at first 2,400 RPM crossing, US gal/h | 13.96 | 14.05 |
| Median flow at first 2,640 RPM crossing, US gal/h | 19.77 | 19.77 |

The new low-speed fuel schedule increases fuel flow in the
early roll. All paired times to 52 KIAS were within 0.02 seconds.
The [five recorded circuits](recorded-1.38.md#rpm-during-the-rolling-power-increase)
showed RPM dips of 81–285, median 117. The trend toward a smaller
simulated dip remains. Lever position is missing from those records.
The comparison cannot identify governor lag independently of lever
motion or certify the simulated response.

## Repeat checks on the packaged 1.38C

* With 68.4 °F initial oil, cold idle after the intake and run-up
  sequence was 731.58 RPM. Warm restart idle was 721.53 RPM
  from a 117.8 °F start. Time to 25 psi after firing was 0.394
  and 0.396 seconds respectively. Initial cold oil was 9.4 °F
  warmer than B at the same outside temperature.
* All 13 engine-running electrical states and 20 stopped states
  passed. The 29 alert checks and nine audio selector checks
  passed again. All ten standby display images passed the image
  tests. The internal power icon occupied 14% of its sampling
  area. The [exterior light](#audio-panel-and-convenience-lighting)
  needed separate examination. All 39 captures across the session
  matched their saved hashes.
* The four powered governor runs repeated all 24 transitions
  successfully over 3,044 samples. Final medians ranged from
  2,499.14 to 2,500.46 RPM and 2,699.44 to 2,699.76 RPM. The
  lowest and highest observations were 2,443.73 and 2,701.10.
  The longest post-ramp settling interval was 1.53 seconds.

* The four pitch motor sweeps, up and down with and without
  alternator power, bracketed full travel between 19.86 and
  20.04 seconds. Holding the interrupt blocked movement and the
  motor load. Applying it in motion stopped both within 80.5 ms
  up and 74.3 ms down with the engine running, or 73.6 and
  82.8 ms on batteries. All 45 grip poses and 21 camera checks
  passed again.

### Alternator warning with and without the engine

The original parked protection check expected an ALT 1 caution
when the ground cart came off and Main Bus 1 fell below 27 V.
On B the engine was stopped, so that check failed. An unfired
engine resets the alternator timers. The [revised test](../../tools/sr20g6/power_loss_card.py)
checks suppression at both voltages while stopped and the
20-second caution in a separate running test. None of the
limits on the running caution changed.

On C all 11 stopped states passed. The running trace held ALT 1
offline at zero amps for both voltages. Engine speed ranged
from 738.8 to 743.5 RPM. ALT 2 remained selected.

| External power | Samples | Time, s | Main Bus 1, V | ALT 1 indication |
| --- | ---: | ---: | ---: | --- |
| Connected | 163 | 22.07 | 27.848 | Quiet |
| Disconnected | 162 | 22.00 | 25.431–25.440 | Caution after 19.697–20.112 s |

The interval includes uncertainty in both the switch time and
the first alert sample. Reapplying external power cleared the
caution with ALT 1 output still at zero. Removing the cart and
restoring ALT 1 gave 11.2 A at 27.64 V.

### Breakers and wing lighting

On C the [breaker card](../../tools/sr20g6/breaker_card.py) passed
105 observations covering 47 breakers. With reduced test capacity, the
standby instrument reported a flat battery 61.5 seconds after KEEP ON.

To isolate the pool of light under the wing, the [image review](../../tools/sr20g6/wing_lights.py)
subtracts the mean brightness of a distant control patch from the
mean at each target. It takes the median of three such differences
in each state, which limits the effect of a single flash. It checks
camera position, switch state, image timestamps and file hashes.
Values use an 8-bit scale and describe the simulator image.

| Build and target | Before | On | Expired | Minimum increase required |
| --- | ---: | ---: | ---: | ---: |
| C strip | 1.75 | 87.50 | 1.82 | 30 |
| C pavement | 11.44 | 11.21 | 11.19 | 5 |
| H strip | 2.28 | 87.22 | 2.36 | 30 |
| H pavement | 0.00 | 11.10 | 0.00 | 5 |

The controlled C sequence failed both pavement comparisons. The
light remained visible on the ground even when the strip went
dark. The command was still on after 58.27 seconds and off
after 61.27 seconds.

On H, [explicit hide conditions](../../tools/sr20g6/convenience_lights.py)
suppress the downward lamps whenever the electrical model is
inactive or the lighting command is off. The pre-activation and
expired pavement samples each matched the control to within 0.02
brightness units. The timer remained active at 58.27 seconds and
expired by 61.24 seconds. Both visual checks and all 22 electrical
states passed. The lens geometry and beam power are unchanged.

### Parked recoil and governor fault

All four [parked runs](../../tools/sr20g6/parked_card.py) on C
exercised recoil. Minimum speeds ranged from −53.05 to −51.67 RPM.
All 2,029 observations retained the electrical model and breaker
state, including the 15 recoil samples. Three of four runs on G
had interrupted the model and lost the breaker failure. All 11
recoil observations on G lost it. The other G run had no recoil.

The [fault exercise](../../tools/sr20g6/engine_fault_card.py) followed
a stable cruise on C. The 15 cruise samples averaged 6,001 ft,
2,500 RPM, 22.32 inHg, 143.73 KTAS and 11.02 gph. The brief
coarse-pitch fault produced two samples with both the simulator
fault and the plugin indication set. Peak blade angle change was
+0.42° and engine speed fell by up to 21.34 RPM. Both fault flags
cleared. The final paused reading was 2,485.88 RPM at 17.07°,
compared with 2,499.90 RPM at 16.99° initially. This observation
covers fault detection, direction and cleanup. The trace ends
before complete recovery.

The session closed cleanly. All 43 image hashes matched. The
simulator log review found no new aircraft errors.

## Cockpit and MFD on 1.38H

The cold [electrical sequence](../../tools/sr20g6/electrical_card.py)
passed all 20 states with no recorded interruption. All eight
[pointer checks](../../tools/sr20g6/windows_card.py) passed. The
Systems window moved between Engine and Electrical, shrank from
620 × 560 to 620 × 336, scrolled 211 units and returned to its
initial scroll position and size. Pulling CONV LIGHTS showed one
open breaker in amber. Resetting it returned the open count to zero.
The pointer test uses the plugin's handlers and leaves the desktop
cursor alone.

The [ENGINE page](../../tools/sr20g6/engine_check.py) at 6,000 ft
showed 66%, 2,500 RPM, 22.3 inHg and 11.0 US gal/h. The reference
flow from simulator fuel consumption was 11.016 US gal/h. Fuel
entry previews read 56, 26 and then 27 US gal. Cancelling left
the original totalizer in place. The session included 56 verified
images across lighting, windows and displays.

### Weight and balance

The [edit check](../../tools/sr20g6/wb_check.py) showed 2,551 lb
at station 142.7 in with 202 lb in the pilot field. Independent
arithmetic gave 2,551.19 lb and 142.680 in. Undo left the initial
fuel register unchanged. Tank and totalizer burn differed by less
than 0.001 kg. The [calculator](../../tools/sr20g6/weight-balance.md)
uses the proposed load and fuel totalizer. A different physical tank
quantity in the flight model can give a different gross weight.

* The [keypad check](../../tools/sr20g6/wb_entry.py) entered 185 lb
  and 10.5 US gal of reserves. A proposed 350 lb baggage load plotted
  beyond the aft boundary. Current weight and station turned amber
  at 2,884 lb and 150.6 in. The edit was cancelled.
* The [destination check](../../tools/sr20g6/wb_destination.py) showed
  2,471 lb at landing and 87 lb of fuel. Raising reserves to 20 US gal
  (120 lb) showed an amber 33 lb shortfall. The observed fuel use
  agreed with the tank change within 0.001 kg.

### Frame timing setup

The first [timing attempt](../../tools/sr20g6/frame_cost_card.py)
requested ENGINE immediately after loading the runway. The simulator
still reported the strip one second later. The test rejected the
setup with zero timing blocks. The preceding 15 ENGINE captures
had succeeded in a settled flight. The timing card now checks for
actual drawing before a page change, waits for the requested page
to draw, and checks the counters and flight state at both ends of
each timing block.

## BAT 2 endurance in X-Plane

The [reserve exercise](../../tools/sr20g6/power_loss_card.py) on H
began with the engine stopped, avionics switch off and both batteries
and alternators off. BAT 2 alone powered the essential bus. There was
no injected battery charge or time override.

| State | Elapsed simulation time, s | Essential bus, V | BAT 2 charge, % | BAT 2 current, A |
| --- | ---: | ---: | ---: | ---: |
| First confirmed feed | 0 | 24.80 | 99.96 | −3.57 |
| Midpoint sample | 913.26 | 23.41 | 52.53 | −3.74 |
| Last powered sample | 1,828.14 | 18.96 | 0.058 | −4.47 |
| First unpowered sample | 1,829.30 | 0 | 0 | 0 |
| After BAT 1 on | 1,844.21 | 24.36 | 0.087 | +1.75 |

The feed lasted **30 min 28.14–29.30 s**. The initial estimate was
30.31 min. Across the 1,583 readings, the longest interval was 2.23 s
rounded up. The PFD strip continued drawing until bus loss. The
display was still lit at 20.3 V in the late capture, went black,
stayed without power for another eight seconds, and showed AHRS
alignment after BAT 1 came on. All three images matched their hashes.

Flight time to the first unpowered sample was 1,829.300 s. X-Plane
running time gave 1,829.315 s. Both requested rates stayed at one.
As in the [clock comparison](validation-1.38.md#test-clock), the
simulator advanced faster than the wall clock. The whole card took
1,730.876 wall seconds, including setup and restoration. This
validates the [simulated reserve assumption](../../tools/sr20g6/electrics.md#bat-2-calibration-in-138)
at this load. It supplies no service-life or endurance guarantee for
an installed battery.

## Paired frame times on H

Both [timing reruns](#frame-timing-setup) passed. Each observed
the previous page drawing, sent one page key, and confirmed drawing
on the requested page before starting the 20-second settling period.
Each of eight pairs per page compared the whole Field plugin enabled
and disabled. The first state alternated. Each block allowed three
seconds to settle and six to measure. The test verified the page and
draw counters at both ends of all 32 blocks and restored the plugin.

| Display | Samples | Enabled, ms | Disabled, ms | Median paired increase, ms | Range across pairs, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| ENGINE | 602 | 9.032 | 7.411 | 1.606 | 1.326–1.713 |
| Compact strip | 593 | 8.607 | 7.562 | 1.034 | 0.997–1.087 |

The paired increase is the median of the eight within-pair differences.
The simulator's GPU estimates for enabled and disabled blocks were
2.652 and 2.662 ms on ENGINE, 2.655 and 2.625 ms on the strip. These
figures describe the hidden simulator on this machine. The exercise
cannot isolate drawing cost from flight and systems logic, or predict
VR performance with the user's graphics settings.

## Checklist and cold idle on H

The full [ground sequence](../../tools/sr20g6/checklist_card.py)
passed again. The early idle window averaged 750.86 RPM. From 9.65
seconds after closing the lever onward the readings remained within
700–750 RPM. The final four seconds averaged **743.32 RPM** over 18
readings, range 742.87–743.81, with oil at 103.22 °F. The first
and second halves differed by 0.10 RPM. This repeats C's 743.79
at nearly the same oil temperature. Magneto drops were 67.59 and
77.18 RPM. The loaded bus readings were 27.62, 28.61 and 27.86 V.

A separate [cold test](../../tools/sr20g6/start_card.py) started
at 59.00 °F oil temperature. The pressure channel used by the start
card first reached 25 psi 0.42 simulated seconds after firing.
After warm-up, the 20 idle readings ranged from 730.92 to
732.23 RPM and averaged **731.76 RPM** with oil at 88.62 °F.
Both tests restored the original controls.

## Rolling power with a pause

On H the same simulator pilot ran four pairs of advances at 2,600 lb,
22 °C, half flaps and full mixture. It began moving the lever either
at rest or at 9 kt. The second input in each pair held 87.5% travel for
two additional seconds. Moving time excludes the pause. Each of the
eight [recordings](../../tools/sr20g6/rolling_power.py) replayed
successfully. The 1 Hz columns give the median of
[25 sampling alignments](recorded-1.38.md#rolling-power-and-sampling-rate)
per trace. The 5 Hz columns use the primary grid.

| Moving time, s | Start, kt | Continuous drop at 5 Hz, RPM | Paused drop at 5 Hz, RPM | Continuous drop at 1 Hz, RPM | Paused drop at 1 Hz, RPM | From 24 inHg to 2,640 RPM at 1 Hz, s |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 6 | 0 | 37.78 | 139.10 | 7.56 | 120.24 | 3 → 5 |
| 6 | 9 | 39.62 | 140.00 | 9.91 | 120.65 | 3 → 5 |
| 10 | 0 | 46.16 | 94.09 | 34.35 | 86.55 | 4 → 6 |
| 10 | 9 | 47.36 | 90.77 | 35.19 | 84.62 | 4 → 6 |

A pause changed the 1 Hz drop by 49–113 RPM while the median
20–28 inHg time stayed at three seconds on the faster ramp and
four on the slower one. Within each pair the observed ranges of
drops across all 25 alignments did not overlap. The eight peak
shaft speeds were 2,706.27–2,707.79 RPM. A drop measured without
lever position therefore cannot identify a change to the governor.
The scripted pause is a sensitivity test only.

## Electrical faults in cruise on H

All twelve [airborne observations](../../tools/sr20g6/power_loss_card.py)
passed replay and log review. During the fault sequence airspeed
stayed between 114.54 and 116.29 KIAS. The overvoltage trip took
ALT 1 offline. The caution followed 19.87–20.10 simulated seconds
later, allowing for the samples bracketing both transitions.
Repair cleared the caution and reconnected ALT 1.

With both alternators offline and BAT 1 isolated, the main buses
read zero and the essential bus read 24.79 V. BAT 2 supplied 3.57 A.
The MFD was off. The PFD engine display count advanced by 638 draws in
5.08 s. Applying the diode fault fed Main 2 at 24.09 V while Main 1
stayed at zero. BAT 2 current rose to 8.94 A. Removing the fault
restored isolation and the 3.57 A load. The original battery and
generator switches matched after recovery.

### Short trim steps in flight

The [two trim steps](../../tools/sr20g6/trim_card.py) started at
128.53 KIAS and an initial pitch rate of about +0.93°/s. A direct
+0.10 trim change moved both elevators −1.590° and changed pitch
rate by +4.16°/s in 0.371 s. The −0.10 step gave +1.050° and
−2.80°/s in 0.368 s. Both returned to the original elevator
positions within 0.10°. This checks the signed response at one
loading. The [motor check](#electric-trim-and-control-travel)
uses the electric switches.

### Standby display in flight

At 6,000 ft the [five supply combinations](../../tools/sr20g6/standby_flight.py)
went from both external feeds to B only, internal battery, A only and
both feeds. Each matched the expected breaker count and operating
mode. The internal interval ended at 99.915% charge. Charge recovered
from 99.906% on A to 99.928% on both. Across 192 readings, standby
and pilot IAS agreed within 0.001 kt. During the gauge comparisons,
standby IAS stayed within 0.039 kt of the independent linear table
and the two altimeters displayed the same altitude. The battery
symbol was visible with both feeds open. Both panes remained lit in
all three captures.

### Autopilot and GPS outage

The [guidance exercise](../../tools/sr20g6/afcs_card.py) observed
vertical speed, altitude hold, Direct-To capture and a change
to NAV 1. There was no separate sample in NAV armed mode.
The servo disconnect and the yoke switch each removed servo power.
The disconnect annunciator lit. Servos remained off after the
yoke button came up and re-engagement recovered HDG and ALT.

Captures repeated the earlier [en route indications](../../tools/sr20g6/eis.md).
The first GPS failure left one source and fuel range available.
With both faults active, the PFD and MFD showed yellow DR. The
native route, DME and flag continued reporting data and the servos
remained coupled during 18.03 s of observations. The separate
Guidance window showed both receiver failures and left DR status
unknown. At 2,598 lb, its clean glide field was blank, as intended
below the interpolation range. ENGINE blanked range and economy,
kept 2 h 30 min remaining and continued drawing. After repair,
range and economy recovered, ENR returned and both DR labels
cleared. The final heading and altitude modes, receiver fault
settings, view and MFD page passed the restoration checks. This
does not test prolonged dead reckoning, terminal operations or
approach failures.

### Normal, alternate and blocked static sources

The first exercise stopped before touching a switch. At 129.49 KIAS
the running model retained both airspeed flags on pause. The test
still expected both to be zero. Since 1.24 the
[lifecycle rule](../../tools/sr20g6/lifecycle.py) keeps the last
airspeed setting in an established, enabled flight through pause.
The [revised check](../../tools/sr20g6/static_card.py) requires the
correct version's ownership at entry and exit. It still requires
both flags off in flight during a blockage. The aircraft was unchanged.

All five sequences of seven samples on the repeat agreed with the
expected switch, blockage and ownership states. The final primary
reading was 129.49 KIAS at 131.48 KCAS before changing sources.
Alternate static gave 140.49 KIAS at 131.49 KCAS. All three indicated
speeds stayed within 0.041 kt of an independent linear interpolation
of the selected chart across the 28 healthy samples. With the fault
active, X-Plane had control. Repair restored Field at 129.70 KIAS.
This short level segment checks handover. It cannot establish how
a trapped static pressure behaves across a climb or descent.

### Pause and ownership

The [lifecycle exercise](../../tools/sr20g6/lifecycle.py) passed
all five phases. The running aircraft kept throttle, propeller and
IAS ownership through both pauses. Disabling Field in flight returned
all three overrides to zero and the four fuel map entries to their
native values. Re-enabling it reacquired all three and returned
the propeller demand to 2,500 RPM. Each of the four fuel map entries
followed the reported scale in all five states.

### Parachute sequence

The [simulated pull](../../tools/sr20g6/caps_check.py) began at
123.92 KIAS after servo disconnect. The first deployment sample was
at 121.50 KIAS, 2.70° bank and 2,598 lb. The handle and native
switch stayed deployed. In 30.10 s the aircraft lost 723.82 ft.
Pitch ranged from −22.00° to +5.94° and maximum bank was 14.32°.
The greatest downward speed was 2,271 ft/min. Over the last five
seconds the 40 samples averaged 1,456 ft/min down, consistent with
the height change. The [axial pitot estimate](../../tools/sr20g6/airspeed.md)
gave zero indicated speed in that interval despite the descent.

The [opening model](../../tools/sr20g6/caps.md) moved the longitudinal
arm from −0.0554 m through a range of −0.0877 to +0.0529 m. Effective
area and both attachment coordinates returned to their starting
values. This was one observation of the opening and descent. The
test paused before impact, then the dedicated session ended.
All ten images from the airborne systems session matched their
recorded hashes. Both systems sessions passed the restoration
checks, including the one stopped by the obsolete static-source
precondition.

## Temperature and fuel flow at 1,600 RPM

The four stationary exercises on H used 20 °C outside air. The first
began cold. The other three required a confirmed shutdown before the
starter was used again. All four returned to stable idle. The last
two held oil at or above 79 °C for ten seconds, as in the
[1.37G comparison](recorded-1.38.md). The second of those continued
through six 20-second mixture settings. The checks cover 3,356
warm-up and mixture samples. The maximum difference between the
reported pump pressure and the EIS channel was 0.088 psi or less.

| Starting condition | Oil at idle, °F | Idle mean, RPM | Range, RPM |
| --- | ---: | ---: | --- |
| Cold | 89.51 | 726.65 | 725.94–727.17 |
| Restart | 145.23 | 715.92 | 715.19–716.74 |
| Extended hold | 174.05 | 716.01 | 715.23–716.79 |
| Hold plus mixture sweep | 182.44 | 715.56 | 714.96–716.12 |

The two hot idle means on G were 698.45 and 698.32 RPM. In the
preceding full-rich holds, H read 4.90 and 4.88 US gal/h against
3.36 and 3.37 on G. At 60% mixture travel both read 2.49 US gal/h.
The following are medians over the last eight seconds per setting
of the second hot run. Power was adjusted to hold RPM and the
cylinders continued warming.

| Mixture | RPM | MAP, inHg | US gal/h | Oil, °C | EIS oil, psi | CHT, °F | EGT, °F |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.00 | 1,614 | 13.47 | 4.88 | 80.30 | 67.06 | 341–348 | 997–1,017 |
| 0.90 | 1,613 | 13.26 | 4.40 | 81.25 | 66.84 | 345–352 | 1,097–1,119 |
| 0.80 | 1,611 | 12.90 | 3.88 | 82.21 | 66.59 | 349–356 | 1,172–1,195 |
| 0.70 | 1,616 | 12.84 | 3.20 | 83.18 | 66.40 | 353–360 | 1,231–1,256 |
| 0.60 | 1,596 | 12.93 | 2.49 | 84.03 | 65.99 | 357–364 | 1,272–1,297 |
| 1.00 | 1,589 | 13.27 | 4.61 | 84.56 | 65.80 | 357–364 | 993–1,013 |

The full-rich flow now overlaps the five published circuit holds
at similar RPM. CHT is still higher and full-rich EGT is still
lower. Neither throttle adjustments nor the order of mixture
settings isolate the thermal time constants.

### Why ASSIST did not pick a first cylinder

In the first [mixture sweep](../../tools/sr20g6/lean_check.py),
the last reading was only 1.00 s after the highest observed EGT.
The screenshot still highlighted the hottest cylinder. It was
too early to test the [two-second confirmation](../../tools/sr20g6/eis.md).
The repeat kept the final mixture setting and verified 2.32 s of
continued temperature drop below the threshold. All four cyan
markers appeared. Their sampled peaks occurred together at 53%
lever travel and 10.76 US gal/h. At capture, EGTs were 29.0–29.6 °F
below their maxima. With a tie, the display correctly left the
order labels and first-cylinder delta blank. Mixture and page
settings were restored after both runs.

A [separate comparison](recorded-1.38.md#cylinder-channel-comparison)
fit only the first full-rich CHT trace. The median ratios to
cylinder 1, in °F, were 1.0198874, 1.0088130 and 1.0173023
for cylinders 2–4. Applied without refitting, they predicted the
other channels to the following precision.

| Input | Rows | Largest error, °F | Rows ordered 1, 3, 4, 2 from coolest to hottest |
| --- | ---: | ---: | ---: |
| First hold EGT | 1,107 | 0.0015 | 1,107 |
| Separate hot run and mixture sweep, CHT | 1,518 | 0.0069 | 1,518 |
| Separate hot run and mixture sweep, EGT | 1,518 | 0.0042 | 1,518 |
| First airborne EGT sweep | 37 | 0.0002 | 37 |
| Airborne EGT sweep with hold | 51 | 0.0002 | 51 |

The airborne sweeps read X-Plane's four native EGT temperatures.
The fixed relationship already exists before rendering. ASSIST
can exercise the display sequence and ties. This healthy-engine
model cannot reproduce four independently varying mixture peaks.
Keep probe, ignition-fault and cylinder-health tests separate.

## Idle under changing electrical loads

The [load sequence](../../tools/sr20g6/idle_load.py) turned NAV
and LAND on together, off together, then back on. Strobes, avionics,
both batteries and both generators remained on, with pitot heat off
and mixture full rich. Both idle ratios remained at 1.316. Each
segment lasted 32 s. The final five seconds provided 22–24 readings.
All 207 readings in those windows stayed between 714.52 and 740.69 RPM.
The system logged zero supply interruptions. All three runs restored
the original lamp switches and idle ratios.

| Condition | First window mean oil, °F | Lights on, RPM | Off, RPM | On again, RPM | Off minus average on, RPM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cold start | 90.3 | 722.94 | 740.10 | 723.25 | +17.00 |
| Warm restart | 122.9 | 716.13 | 733.31 | 715.76 | +17.36 |
| Extended hot hold | 172.6 | 715.13 | 732.17 | 715.11 | +17.05 |

On G the same calculation using only the original ratio gave
+36.76 and +37.06 RPM after the cold and hot starts. G also included
two temporary idle changes before the final repeat. Compare the first
on/off pair separately when assessing drift.

In the hot run, native generator 1 fell by 4.00 A with the lights
off. Field ALT 1 fell by 4.16 A and ALT 2 by 1.02 A. On the cold
lights-off segment, native generator 1 varied between 2.71 and 8.97 A
during the final five seconds. Field ALT 1 varied between 4.19 and
4.27 A and Main 1 stayed at 27.68 V to the recorded precision. The
speed and power continuity checks pass. The native and modeled current
channels remain separate measurements.

## Stationary power and mixture

The [individual readings and comparisons](stationary-1.38.md)
cover all 56 steps in the four completed sweeps and 24 steps in
six shorter tests. Each used the same H aircraft. All 80 steps
passed the 35 RPM stability check. The greatest observed range
was 4.9 RPM to one decimal. All ten completed runs passed the
2% tank check. The largest absolute difference was 1.49%.
One additional H sweep stopped on temperature.

* With oil preheated, the full-rich flow error over the 12 eligible
  RPM bins fell from 1.199 to 0.435 US gal/h. Ten readings lay
  inside the fleet range, up from three. At 1,500 and 2,100 RPM
  the differences from the medians were −0.35 and −1.89 US gal/h.
  Mean absolute CHT and EGT differences remained 39.5 and 198.4 °F.
* With the same preheat at 80% mixture, the ascending trial reached
  the 410 °F diagnostic guard during the last hold on both builds.
  The 1.37G run stopped at 410.35 °F after 10.90 s. On H cylinder 2
  rose from 391.95 to 410.20 °F in 11.20 s at the 2,200 RPM step.
  Cleanup and switch restoration completed. No partial step from
  either run contributes to the comparison.
* Reversing the order after the initial hold changed the entry
  temperature on H to 291.47 °F at the same step. It ended at
  322.25 °F and the highest temperature of the run was 386.56 °F
  near 1,700 RPM. Median flow across the available 2,200 RPM
  observations was 7.93 US gal/h on ascent and 8.04 on descent.
  The 12-bin descending comparison gave a mean absolute error
  of 1.821 on G, 1.248 on C and 1.245 on H. Only one H reading
  was inside the fleet range at that control setting.
* During the short 80% transition series the difference from the
  approximate C-3 best-power line ranged from −0.01 to +0.78
  US gal/h. At 66% the five comparable readings fell between
  the two manual-mixture lines. This checks continuity against
  a chart. It cannot identify the mixture in the recorded flights.

The sweep order explains the test stop. It leaves cylinder cooling,
individual temperature spread and mixture response open. The 410 °F
cutoff belongs to the simulator test.

### Peak timing at recorder cadence

The [timing reader](recorded-1.38.md#can-the-peak-order-be-resolved)
checked the 1.38H ASSIST trace again after confirming the mixture
hold and restoration. Across 25 ways of sampling the final 15 s
at one reading per second, all four first maxima still occurred
in the same second every time. The three-reading medians at the
ends differed by about 1.10 US gal/h. In every alignment all
four EGTs rose at least 5 °F above the first three readings and
fell at least 5 °F below their peaks for the final three readings.
The largest delay from the intended tick to the actual sample
was 0.736 s at ASSIST engagement.

These are 25 views of the original sweep. The result preserves
the tie at a coarser cadence. It cannot establish independent
probe behaviour, real mixture distribution or a cylinder order.
The [four-channel check](#why-assist-did-not-pick-a-first-cylinder)
uses native samples for the instrument test.

## Climb and cruise on H

All [31 original points](../../tools/sr20g6/matrix.md) met the
existing numerical tolerances on their first attempts. The
[replay](../../tools/sr20g6/matrix_review.py) reproduced the targets
and results from all 465 readings. Speed and power share the same
17 cruise flights. Differences are simulator minus POH, interpolated
at the measured conditions.

| Quantity | Flights | Mean | RMS | Largest absolute difference, signed | Flight |
| --- | ---: | ---: | ---: | ---: | --- |
| Speed, KTAS | 17 | −0.23 | 0.81 | −1.40 | `cr06-27-234` |
| Power, percentage points | 17 | −0.10 | 0.44 | −0.83 | `cr06-25-223-isa-30` |
| Climb, ft/min | 14 | +26.0 | 32.5 | +65.8 | `cl10-2600-f0-isa-15` |

Subtracting the [1.37G errors](validation-1.38.md#climb-cruise-and-engine)
from H at each point gave maximum absolute changes of 0.037 KTAS,
0.006 percentage points and 5.41 ft/min. Small differences in the
actual conditions and sample timing remain. All 17 cruise points
used the nearest altitude row rule and seven used a manifold
pressure boundary. These checks retain the existing reference
rules and cannot validate unrelated operating points.

### Engine and control checks after the original series

The [engine comparison](../../tools/sr20g6/enginemap.py) used
6,000 ft, five power lever positions and five mixture positions
per lever. I replayed both series from 251 samples apiece. All 25
four-sample averages per build reproduced the recorded positions,
shaft power and fuel flow. Each window started at least 3.5 s
after the first reading. Airspeed was free to change.

| Measurement | 1.37G | 1.38H |
| --- | ---: | ---: |
| Full lever, RPM | 2,700.31–2,700.72 | 2,700.33–2,700.74 |
| Other four lever positions, RPM | 2,498.23–2,500.04 | 2,498.19–2,500.04 |
| Largest power range in a window, points | 0.012 | 0.011 |

At paired settings, maximum absolute differences between builds
were 0.089 RPM, 0.045 percentage points of shaft power, 0.012 inHg
and 0.010 US gal/h, rounded up. The much larger [change at low
power](#temperature-and-fuel-flow-at-1600-rpm) was outside this
grid. This diagnostic does not contribute any POH flights.

The [control replay](../../tools/sr20g6/forces/audit_response.py)
verified all six 10% pulses on 1.38H. The 48 post-entry readings
covered 125.87–128.69 KIAS. Maximum surface model error remained
below 0.000001°. Both builds produced identical measured deflections
at the ends of the pulses. The 1.38H input intervals were
0.240–0.302 s, compared with 0.287–0.290 s on 1.37G, so the
endpoint rates sample different durations.

| Input | Positive rate change, °/s | Negative rate change, °/s |
| --- | ---: | ---: |
| Pitch | +6.45 | −11.85 |
| Roll | +3.28 | −7.38 |
| Yaw | +2.17 | −4.45 |

The installed profile passed the [offline TelemFFB verification](../../tools/sr20g6/forces.md)
against H and its original backup passed a file hash check. No
test moved the physical stick. The response test measures the
simulated surfaces and body rates only.

Both original sessions shut down cleanly and passed restoration.
Simulator log review found the previously observed airport, SAM
and XJet entries. No error line named the Field aircraft or plugin.

## Pitch relative to the flight path

The [five holds](recorded-1.38.md#matching-two-airborne-speeds-in-one-simulation)
separate the pitch change on approach from pitch measured on the
runway. I used the same ten station loads on 1.38H throughout.
`Angle138A` supplied five flights and `Angle138B` supplied four.
The first 3,150 lb mid-CG flight reached all five targets but had
a 0.449 s simulator time gap during the descent transition. The
recording failed the clock and sampling requirements. A fresh
flight at the start of `Pressure138A` used the same pilot, aircraft
and settings.

For each interval the table gives median pitch minus the path
angle, in degrees. Change is final minus fast. The last two columns
measure the **drop** from clean flight to the indicated flap setting
near 90 KIAS. Positive values there mean a lower nose. Differences
use unrounded observations. The [CG labels](../../tools/sr20g6/maneuvers.py)
describe station loads.

| lb | Load | Fast | Final | Change | Half drop | Full drop |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 2,400 | solo | −0.26 | −0.82 | −0.56 | +4.51 | +7.15 |
| 2,500 | solo | −0.12 | −0.43 | −0.31 | +4.54 | +7.19 |
| 2,600 | bags | −0.04 | −0.22 | −0.17 | +4.56 | +7.24 |
| 2,600 | fwd | +0.02 | −0.05 | −0.07 | +4.58 | +7.22 |
| 2,600 | rear | −0.02 | −0.15 | −0.13 | +4.56 | +7.21 |
| 2,850 | bags | +0.26 | +0.62 | +0.36 | +4.64 | +7.30 |
| 2,850 | pair | +0.38 | +0.93 | +0.55 | +4.59 | +7.20 |
| 3,150 | aft | +0.69 | +1.79 | +1.11 | +4.61 | +7.23 |
| 3,150 | fwd | +0.75 | +1.94 | +1.19 | +4.61 | +7.23 |
| 3,150 | mid | +0.72 | +1.88 | +1.16 | +4.61 | +7.23 |

The 50 intervals included 6,232 readings. Integrating speed over
both simulator clocks reproduced the traveled distance within
0.002%. Each second of wall time represented 1.175–1.188 seconds
of simulated flight. Computing the path from height change and
integrated true speed instead changed the result by at most 0.028°.

Median speeds were 129.29–129.33 KIAS in the clean fast intervals
and 77.84–77.97 KIAS on final. The latter had 3,326–3,340 ft of
pressure altitude and 449–452 ft/min of descent. All 1,247 final
readings had the blades at the 6.5° fine stop and a governor
demand of 2,500 RPM. Median engine speeds were 2,382–2,439 RPM.

Changing the station load at the same weight shifted the
cruise-to-final change by up to 0.18°. Across the ten loads that
change spanned 1.75°. The nominal 90 KIAS holds differed by flap
position. Half flaps gave 90.90–91.09 KCAS, against 88.04–88.35
clean and 88.11–88.22 at full flaps. The [equal pressure comparison](recorded-1.38.md#separating-indicated-airspeed-from-dynamic-pressure)
checks how much of the observed flap effect depends on speed.

### Flaps at equal dynamic pressure

`Pressure138A` and `Trim138A` supplied 27 further flights. Each
loading used three speeds at each of three flap settings near
6,000 ft. The [reader](../../tools/sr20g6/trim_review.py) verified
all 54 steady intervals. The table gives the drop in pitch relative
to the path, in degrees, at [equal indicated speed and equal
dynamic pressure](recorded-1.38.md#separating-indicated-airspeed-from-dynamic-pressure).
The first interval used +0.16 pitch trim. The pilot then trimmed
until the virtual pitch input was near center.

| lb, load | Pitch control | Half at 90 KIAS | Half at 1,313 Pa | Full at 90 KIAS | Full at 1,313 Pa |
| --- | --- | ---: | ---: | ---: | ---: |
| 2,600 forward | Fixed trim | 4.45 | 4.08 | 7.16 | 7.17 |
| 2,600 forward | Centered | 4.41 | 4.06 | 7.23 | 7.23 |
| 3,150 mid | Fixed trim | 4.41 | 4.01 | 7.28 | 7.29 |
| 3,150 mid | Centered | 4.41 | 4.01 | 7.26 | 7.28 |
| 3,150 aft | Fixed trim | 4.46 | 4.05 | 7.28 | 7.30 |
| 3,150 aft | Centered | 4.40 | 4.00 | 7.29 | 7.31 |

Matching pressure reduced the half-flap difference by 0.35–0.41°.
The largest absolute change with full flaps was 0.025°. Repeating
the interpolation with reciprocal pressure changed every result by
less than 0.01°. The mid-load pressure estimates on [1.37G](validation-1.38.md#steady-trim-in-level-flight)
were 4.01° and 7.30° at fixed trim, 4.01° and 7.29° after centering.

These results agree with the earlier [video estimates](../../tools/sr20g6/airframe.md#flap-lift)
of 4.0° ±0.4° and 7.5° ±0.6°. That comparison uses one aircraft of
unknown weight and informed the existing flap model. It cannot
independently validate absolute pitch in a descent. Retain the
current lift schedule.

### Trim and grip travel

The same 2,517 samples reproduced the modeled elevator angle to
within 0.000002°. The largest absolute mean pitch input in the
centered holds was 0.0078 or less. The trim changes below subtract
the 85 KIAS reading from the 95 KIAS reading. Negative means the
pilot moved trim toward nose down.

| lb, load | Clean | Half flaps | Full flaps | Trim at 95 KIAS, full flaps |
| --- | ---: | ---: | ---: | ---: |
| 2,600 forward | −0.089 | −0.264 | −0.270 | −0.278 |
| 3,150 mid | −0.059 | −0.271 | −0.282 | −0.377 |
| 3,150 aft | −0.049 | −0.274 | −0.268 | −0.457 |

At full flaps and 95 KIAS with the 3,150 lb aft load, the estimated
grip moved from 29.49% forward to 24.80% forward. In the
[static mixer calculation](../../tools/sr20g6/forces.md#level-flight-with-a-moving-spring),
holding the original grip position through that trim change adds
0.430° of down elevator. Keeping the elevator at its original angle
instead requires moving the grip aft by 4.21 percentage points.
The two measured windows differed by 4.69 points in predicted
position, 0.29 KIAS in speed and 0.049° in elevator angle.

The largest remaining difference after accounting for the mixer
was 0.97 percentage points across all 27 flights. It includes speed
and centering differences. Every predicted position remained inside
the assumed travel. The calculations use a linear unit axis and the
installed trim-following curve. They provide no measurement of
breakout force, friction or spring strength.

## Full-power pitch response over 90 seconds

`Trim138A` also supplied six [opposite 4% pitch inputs and three
matched climbs without a pulse](../../tools/sr20g6/controls.md#separating-the-pulse-from-drift-in-a-climb).
As on [1.37G](validation-1.38.md#ninety-second-pitch-releases),
all six pulses stayed within 5 kt of 100 KIAS through the first
sample at or after 18 seconds. Only the 3,150 lb pull crossed
105 KIAS later, at 28.85 s. It reached 105.48 KIAS at 33.03 s.
Keep this excursion visible even though the original screen ended
earlier.

The first two speed columns below use the individual samples. The
last three columns give the span of half the difference between
push and pull, measured on a common time grid in successive 30 s
intervals.

| lb, loading | Push, KIAS | Pull, KIAS | 0–30 s, kt | 30–60 s, kt | 60–90 s, kt |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3,150 mid | 99.76–104.53 | 97.61–105.48 | 4.07 | 3.46 | 2.63 |
| 2,600 aft | 99.77–104.52 | 98.41–104.95 | 3.12 | 2.39 | 1.73 |
| 2,600 forward | 100.00–102.98 | 97.26–104.39 | 4.19 | 3.13 | 2.11 |

The final spans were 64.6%, 55.3% and 50.4% of the first ones,
against 64.7%, 55.0% and 50.4% on G. With only one or two observed
periods these traces support a decay comparison. They cannot
establish a precise damping ratio.

### How much did the climb account for?

In the additional flights the pilot held the entry input through
the same 1.5 s interval without adding a pulse. Across each set of
three, the entry heights agreed within 3.36 ft, speeds within 0.021
KIAS and held pitch inputs within 0.00007 of one side of travel.
The climbs without a pulse gained 672, 965 and 1,019 ft. The table
compares speeds at the peak of the pull on a 0.25 s grid. The last
column compares the average of the two pulse flights with the
no-pulse flight over the entire 90 s.

| lb, loading | Peak time, s | Pull, KIAS | No pulse at that time, KIAS | Difference, kt | RMS difference of mean, kt |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3,150 mid | 33.00 | 105.48 | 103.41 | +2.07 | 0.36 |
| 2,600 aft | 87.25 | 104.95 | 104.26 | +0.70 | 0.13 |
| 2,600 forward | 32.00 | 104.39 | 102.42 | +1.97 | 0.28 |

The 3,150 lb climb without a pulse peaked at 104.05 KIAS. It
accounts for much of the rise but does not cross 105. The pull
still matters. Each pair also showed a smaller speed response later
in the climb. These observations support keeping the same pitch
model and tracking both drift and pulse response in future tests.
The pilot held pitch input and coordinated bank and yaw throughout
the release. This exercise does not measure a hands-off recovery.

## Lower, warmer approaches on H

The [speed comparison](../../tools/sr20g6/reference_band.py) repeated
the same ten loadings with an entry at 1,950 ft, ISA +7 °C. All 90
holds in `Band138A` and `Band138B` passed the setup, clock and
sampling checks. The nine measured intervals per flight supplied
11,442 readings. Over the final 90 seconds at 82 KIAS the largest
departure from the 3° path was 0.169° across 11,409 readings.
The lowest pressure altitude in the offshore exercise was 591 ft.

| Full flaps | Median pressure altitude, ft | Median pitch relative to path | Median RPM | Median MAP, inHg |
| --- | ---: | ---: | ---: | ---: |
| 82 KIAS | 1,107–1,122 | −1.83° to +0.68° | 2,431–2,476 | 13.59–14.20 |
| 78 KIAS | 854–874 | −0.94° to +1.81° | 2,332–2,385 | 13.12–14.17 |
| 74 KIAS | 623–642 | +0.13° to +3.18° | 2,235–2,304 | 12.69–13.82 |

At 78 KIAS, the difference in pitch relative to path between the
fast and final holds shifted down by 0.067–0.078° compared with the
[higher series](#pitch-relative-to-the-flight-path). Median RPM
fell by 50–54. All 1,272 readings at 78 KIAS showed the commanded
and measured blade angle at 6.5° with a 2,500 RPM governor demand.
The blade was already against the fine stop. Changing the governor
target alone cannot explain engine speed in that condition.

As a check on interpolation, I withheld the two central speeds for
each loading and estimated pitch from the adjacent speeds.
The maximum absolute errors were 0.109° with indicated airspeed,
0.122° with dynamic pressure and 0.011° with reciprocal dynamic
pressure. The last method only interpolates within the measured
range of the same flap setting and loading.

### Startup exception before the second group

On the ramp before the first flight in `Band138B`, both native
override flags cleared together at 2.670 simulator seconds with
zero groundspeed. H's 2.25 s window had expired. The governor
suspended, then recovered before the measured holds. The log
establishes the timing and flag states. It cannot identify which
component cleared them.

### Replaying the parked reset

The [compiled host scenario](../../tools/sr20g6/tests/headless_engine.py)
cleared the flags at 2.66 s with a 10 ms step. The H binary lost
coupling at 2.670 s, matching the log. A bench build reacquired
the free pair at 2.670 s and read them back in that frame. Clearing
the pair again at 2.690 s suspended the governor until both flags
had stayed free for two seconds. A test at 2.50 s showed the same
difference between builds.

In that build, the retry ended after three seconds or on the first
linkage update outside the stationary condition. The previous
code could retry even after moving and stopping within its window.
The [engine tests](../../plugins/sr20g6-field/src/engine/tests.rs)
now include that sequence, leaving and regaining ground contact,
reverse motion, missing speed and the 0.25 m/s boundary. They
also check that a reacquisition reads the current blade angle.
All 17 focused host scenarios passed, including single-flag loss,
occupied overrides and airborne cases. This is a deterministic
replay of the observed input. It does not identify the writer or
guarantee that later resets will never occur.

`Fine138B` exposed a later clear at 3.232 s. Replaying it at an
8 ms step reproduced the suspension in H and in the three-second
bench build. I kept that result and left the bench build out of the
simulator trials.

## Propeller response on approach

In [ten offshore flights](recorded-1.38.md#comparing-the-four-stops-on-identical-observations)
on H, the pilot held 78 KIAS with full flaps and rich mixture
and controlled manifold pressure through four steps per flight.
RPM and descent rate were free to change. The first eight sweeps
in the comparison went from higher to lower pressure. Two additional
sweeps reversed that sequence at 6.5°. The temporary setting changed
only propeller slot zero. Each run restored the starting array.

All 40 holds passed. Their last eight seconds supplied 4,069 samples.
The median speed per hold was 77.48–78.43 KIAS and median pressure
was within 0.010 inHg of target. The widest RPM range within a
hold was 15.82. Median blade angle equalled the selected stop in
each hold. The table gives median RPM in the descending sweeps,
with **2,600 lb forward / 3,150 lb mid-CG** in each cell.

| Effective fine stop | 15 inHg | 13.5 inHg | 12 inHg | 10.5 inHg |
| --- | ---: | ---: | ---: | ---: |
| 6.5° | 2,489 / 2,496 | 2,376 / 2,376 | 2,272 / 2,272 | 2,135 / 2,136 |
| 7.0° | 2,415 / 2,418 | 2,320 / 2,316 | 2,212 / 2,215 | 2,077 / 2,079 |
| 7.5° | 2,356 / 2,359 | 2,270 / 2,267 | 2,155 / 2,156 | 2,021 / 2,023 |
| 8.0° | 2,306 / 2,309 | 2,216 / 2,213 | 2,099 / 2,100 | 1,967 / 1,970 |

At fixed pressure and stop the two loadings differed by at most
6.66 RPM. Reversing order at 6.5° shifted median RPM by −26.34
to +16.16 and changed the measurement altitude by as much as
454 ft. Moving from 6.5° to 7.5° lowered RPM by 107–137 in the
descending sweeps. The largest corresponding change in pitch
relative to path was 0.12°. The approach comparison is much more
sensitive to the setting in RPM than in pitch.

These values use [the simulator's blade reference](../../tools/sr20g6/airframe.md#power-and-fuel).
They do not establish the physical stop or a fault in the
2,500 RPM command. The same minimum pitch also limits rotation
at high power and low airspeed. Check that trade-off before
adopting a different setting.

## Governor ownership at idle on J

The [startup review](../../tools/sr20g6/startup_review.py) found
17 verified retries and two interruptions among the 19 closed H
sessions through `Fine138B`. In `Load138H` a separate H copy carried
a [read-only observer](../../tools/sr20g6/tests/startup_probe.cpp).
The test queue stayed empty from launch to shutdown.

The observer stored the [two flight loop phases](https://developer.x-plane.com/sdk/XPLMProcessing/)
and [load messages](https://developer.x-plane.com/sdk/XPLMPlugin/)
in memory. It flushed 1,199 before/after pairs and two messages to
the simulator log at disable. Contact was continuous, the power
lever read zero and the highest groundspeed before the loss was
0.0662 m/s. The following numbers are specific to that launch.

| Observer cycle | Phase | Simulator running clock, s | Flight clock, s | Throttle and propeller flags |
| ---: | --- | ---: | ---: | --- |
| 623 | Before physics | 2.975693 | 2.975693 | 1, 1 |
| 624 | After physics | 2.975693 | 2.975693 | 0, 0 |
| 625 | Before physics | 3.025944 | 3.025944 | 0, 0 |
| 1,076 | After physics | 5.0382 | 5.0382 | 1, 1 |

The next update came 0.440 s later on the elapsed clock. Neither
simulator clock restarted. Both load messages preceded the first
physics update. Delaying the first flight command ruled out that
command as a necessary trigger. The trace does not identify which
component wrote the flags.

J keeps the 2.25 s maximum for a lever already advanced on load.
Only [continuous stationary idle](../../tools/sr20g6/airframe.md#startup-and-handover-in-138)
qualifies for a longer, six-second maximum. This is a bounded
exception for a specific observed state. A competing writer that
clears both flags once in the same state remains indistinguishable.
The 22 ownership and related engine checks included exact readbacks
at 2.670, 3.026, 3.044 and 3.232 s. All recovered immediately at
idle. The original 2.5 s advanced-lever check still gave way.
A lever advance and return, partial loss, repeated loss and expired
idle window all required the quiet period.

## Takeoff trade-off from the pitch-stop experiment

These 12 flights used the instrumented H copy at Caldwell, 3,150 lb,
the later takeoff pilot and the same whole-knot rotation cue. They
are separate from the normal runway series. Every temporary change
was read back and the original array restored. The captured
[runway sequence](../../tools/sr20g6/approach_power.py) showed one
departure and no wheel return in each flight.

| Stop | Release RPM at 5 °C | At 22 °C | At 30 °C | Outside the engine check |
| --- | ---: | ---: | ---: | --- |
| 6.5° | 2,700 | 2,700 | 2,700 | None |
| 7.0° | 2,660 | 2,700 | 2,700 | None |
| 7.5° | 2,584 | 2,626 | 2,641 | 5 °C |
| 8.0° | 2,515 | 2,557 | 2,579 | All three |

The existing screen allows 75 RPM from 2,700. Both cold misses
also exceeded the 1 US gal/h flow tolerance. All roll and total distance
differences were within 3.76% of the respective handbook values.
The four engine misses remain recorded as rejections.

At 6.5°, the governor was already commanding 6.76°, 7.03° and
7.17° at brake release. In the 52–70 KIAS interval all 12 median
speeds lay between 2,701.95 and 2,702.18 RPM. Raising the stop to
7° gave up 40 RPM in the cold case without changing that later
response. J keeps 6.5°. A single higher stop would link any
approach improvement to a new penalty at low speed and high power.

## Lower approach checks on H

The [second approach comparison](recorded-1.38.md#lower-descent-and-power-application)
extended the initial full-flap descent at 78 KIAS from 9 s to 110 s.
The pressure steps, weather, pitch stops and loadings were unchanged.

The first of these sessions, `Fine138C`, moved to the air start
before the original parked session had logged a retry. At 0.063 s
in the new flight the log recorded a paired loss, airborne at
48.36 m/s. The governor yielded. The first 28 flight samples
through 2.021 s show the interruption. Both flags and the linkage
were back at 2.097 s. The first pressure step started at 188.944 s.
J also yields to a paired loss in the air.

A separate repeat of that first flight stayed coupled throughout.
The four median speeds differed by at most 0.13 RPM, vertical
speed by at most 0.24 ft/min and pressure altitude by at most
0.39 ft. The comparison retains the original four holds. The
repeat serves as a cross-check.

In `Fine138D` the [standby reader](../../tools/sr20g6/iteration.md#checking-the-first-flight-on-138)
observed the parked start without repositioning. Both overrides
cleared at 2.913 s. The reader started at 4.042 s, recorded 16
conflict indications in 43 samples and dispatched the first flight
at 6.300 s after 1.38 s of consecutive healthy readings. This was
another H interruption. A pause before dispatch helps separate
the two tests but cannot repair an override loss.

### Lower pressure holds

The eight primary flights yielded 32 verified holds and 3,263
samples in their scoring windows. Median indicated speed ranged
from 77.49 to 78.49 KIAS and pressure altitude from 452 to 946 ft.
Manifold pressure stayed within 0.009 inHg of target by the median
of each hold. Each cell reports median RPM at **2,600 lb forward /
3,150 lb mid-CG**.

| Effective fine stop | 15 inHg | 13.5 inHg | 12 inHg | 10.5 inHg |
| --- | ---: | ---: | ---: | ---: |
| 6.5° | 2,455 / 2,457 | 2,350 / 2,349 | 2,247 / 2,247 | 2,110 / 2,112 |
| 7.0° | 2,388 / 2,385 | 2,298 / 2,295 | 2,188 / 2,190 | 2,054 / 2,055 |
| 7.5° | 2,337 / 2,334 | 2,251 / 2,247 | 2,131 / 2,131 | 1,998 / 2,000 |
| 8.0° | 2,285 / 2,288 | 2,192 / 2,189 | 2,075 / 2,076 | 1,945 / 1,947 |

The two loadings differed by at most 3.33 RPM under the same
conditions. The matched [higher holds](#propeller-response-on-approach)
were 646–669 ft higher and 19–39 RPM faster. At the lower height
a change from 6.5 to 7.5° reduced RPM by 99–123. Across all three
higher stops the largest difference in pitch relative to the flight
path was 0.14°. Retain the [takeoff comparison](#takeoff-trade-off-from-the-pitch-stop-experiment)
when evaluating this sensitivity.

Across the 23 closed H sessions through `Fine138D`, the log review
found 17 verified immediate retries, five interruptions on the
ground at 2.670–3.232 s and the airborne event above. This includes
the launch with the auxiliary probe and the takeoff series, where
the interruption occurred at 3.044 s. J has a different plugin.
Keep its [startup results](verification-1.38.md) separate.
