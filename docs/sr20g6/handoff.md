# SR20 G6 Field Edition · handoff and open issues

State on 15 December 2026, version 1.27. Start here when you pick the work up again. Change this file whenever an item is closed or a new one is found.

The [audit](audit-1.19.md) has the history, one addendum per version. The guides in [`tools/sr20g6`](../../tools/sr20g6/README.md) explain each model and hold every measured result.

## Where things stand

* 1.27 is installed. Its aircraft file and plugin are identical to the trial copy that was test-flown.
* Offline: 112 model, 118 plugin and 6 window tests, 159 tool tests, 112 scripted scenarios and the contract test pass.
* Handbook agreement: cruise, climb, full-weight takeoff, full-flap landing and wings-level stalls are inside their limits. Cruise was not repeated on 1.27. The exceptions are below.
* Nobody has flown any of it by hand. Every result comes from scripted cards.

## Open issues

In the order I would take them.

### 1. Go-around: the nose drops when all the flaps come up at once

**What happens.** From a full-flap approach at 80 KIAS and 33% power, with full power, flaps up in one movement and the stick held still, the nose goes down 12.6° in 10 s and the aircraft sinks at 3,100 fpm. The FAA report's aircraft C, which matches the SR20, rises 10° in the same test ([airframe](../../tools/sr20g6/airframe.md#pitch-change-with-flaps)). 1.26 was worse, at 16.3°, so the flap change did not cause it.

The go-around card flies the two parts separately (`SR20FE_I127`, installed 1.27):

| From full flaps, 80 KIAS and 33% power, stick still | Nose after 5 s | After 10 s | Vertical speed after 10 s |
| --- | ---: | ---: | ---: |
| Full power, flaps to none | −4.2° | −12.6° | −3,100 fpm |
| Full power, flaps left at full | +5.1° | +10.2° | +1,110 fpm |
| Power left alone, flaps to none | −7.6° | −18.7° | −4,170 fpm |
| Full power, flaps to 50%, the handbook's first step | +5.4° | +10.9° | +930 fpm |

Full power and flaps to 50%, as the handbook has it, climbs away normally. The fault shows when the last 50% comes up. Power alone gives +10.2°, so the earlier idea that this model gets no nose-up pitch from power was wrong.

**Next.**

1. Find how much nose-up pitch full power should give. Neither flight test says: the 2020 paper kept the power constant, and the [FAA report](https://rosap.ntl.bts.gov/view/dot/62680) always moved power and flaps together. Its Table 27 also gives aircraft C's largest stick force in the go-around, 12 lb. A pilot's account of the push needed at full power, or a [flight log](#data-that-would-settle-the-most), would help.
2. Repeat the card on a 3° approach, as the report flew it. The card holds 33% power and sinks 257 fpm, where 3° is about 420. Use a lower `--approach-power`. More added power should help a little. It is unlikely to close a gap of 23°.
3. Fly 50% to none by itself at climb speed. A pilot meets that step on every go-around and takeoff, and no card covers it.
4. Look at what can change the balance. The first notch's moment is held by the flap-lowering test, which the model matches, so power looks like the side to change: the height and angle of the thrust line in the aircraft file, and the propeller wash over the flaps and tail. X-Plane's own propeller moment pushes the nose down harder with power, from −147 to about −350 N·m. The plugin's [propeller loss](../../tools/sr20g6/airframe.md#rolling-resistance-propeller-installation-loss-and-brakes-124) also takes thrust away below about 80 KTAS, which is where a go-around starts. It is a fit to the takeoff roll.
5. Change one thing at a time, then repeat the trim, climb, takeoff and stall cards. All of them depend on thrust and pitch balance.

**Done when** the nose rises with the flaps coming up in one movement, and the takeoff, climb and stall cards still pass.

### 2. Full flaps, hands off: what happens after six seconds

In the real flight test the pilot took over at 25° nose up to prevent a stall. The model tops out at 22.7° by itself, comes down and does not stall. No data was found for what the real aircraft does from there. Do not present the model's recovery as real behaviour. Closing this needs new data, see [below](#data-that-would-settle-the-most).

### 3. The first notch by itself

Half flaps at 95 KIAS now give 1.45 g and 4.8° nose up in two seconds. These follow from fitting the full movement and the second notch. Nobody has measured the first notch alone, and a 2004 magazine flight test of an SR22 says the first notch needs hardly any trim change. Needs data too.

### 4. Landing with 50% flaps rolls 8.5% short

The limit is 5%. 1.26 was the same, and the flaps 50% card had not been flown with maximum braking before. The braking schedule was fitted to the full-flap landing only. Check the touchdown speed and the lift left on the wheels before changing the brakes, because the full-flap landing passes with them ([landing](../../tools/sr20g6/landing.md#127-flap-lift)).

### 5. The light takeoff crosses 50 ft too slowly

At 2,600 lb both distances pass, but the speed at 50 ft is 71.1 KIAS against 75. The limit is 3 kt. The scripted pilot's stick and climb attitude were last set for 1.26, so check those first. Acceleration at this weight was already 8% to 10% long in 1.26 ([takeoff](../../tools/sr20g6/takeoff.md#127-flap-lift)).

### 6. Cards not repeated on 1.27

* The 30 °C takeoffs and landing. They passed on distance in 1.26.
* The clean stall. Nothing that acts with the flaps up has changed.
* Cruise.

### 7. Stalls vary from run to run

One clean stall in 1.24 dropped a wing 22° and its repeat 3°. The banked full-flap stall passes but reaches 68° of bank and loses 307 ft. Fly each stall at least three times before judging a wing change ([stalls](../../tools/sr20g6/stalls.md)).

Crossed-control stalls have never been flown. The FAA report has results to compare with: its aircraft C passed all 20 coordinated stalls but only 7 of 32 entries with rudder held against the turn or too much into it. The pilots broke some of those off early for safety, so read that score as a trend and not as a limit.

### 8. Values still inherited from the SR22

Flap travel time (4 s, inside the 3 to 5 s seen on video), roll and yaw trim times, and gear stiffness and damping. No SR20 figure was found for them.

### 9. Never flown

* With the plugin switched off. The aircraft file keeps the 1.26 flap numbers for that case.
* Takeoff at altitude. The simulator ignored the pressure setting, so only temperature was varied.
* Icing, crosswind, unpaved runways and turbulence.

## Systems and cockpit

* **Throttle override at startup.** Something clears the throttle and propeller overrides once while X-Plane loads its first flight. The plugin takes them back after about two seconds. The cause was not found.
* **Standby altimeter knob.** It cannot be clicked. Set it in the Systems window.
* **Estimates.** Load currents, alternator output by RPM, battery life, oil and plug damage rates, and flooding limits have no source ([electrics](../../tools/sr20g6/electrics.md#estimates-and-known-differences), [condition](../../tools/sr20g6/condition.md)). The model runs the PFD on BAT 2 for about 80 minutes. The handbook says 30, so plan on 30.
* **Not tried in the simulator.** Full battery discharge, a blown fuse and electrical faults in flight.
* **Frame cost** was last measured before the final 1.24 engine fixes: 1.29 ms parked with the engine page open.

## Needs a person

The chime, mouse reach of the 3-D controls, VR, stick forces, and how the flaps, trim and flare feel by hand. The test sessions run hidden, without sound or joystick.

## Out of scope for now

Avionics. The aircraft uses X-Plane's X1000, not Perspective+. There is no envelope protection and no Perspective+ page tree. The owner set this aside in December 2026.

## Data that would settle the most

A flight-data log from a real SR20 G6. Garmin logs normally hold airspeed, pitch, vertical speed and load factor each second. Flap position is normally missing, so someone has to note the times. Ordinary circuits with both flap steps and a go-around flown by the handbook would be enough to check issues 1 and 3, idle glide and trim speeds.

Do not fly the hands-off tests in a real aircraft to get this. The test pilot had to prevent a stall.

## How to work on it

**Where things are**

| Part | Place |
| --- | --- |
| Models, no simulator needed | [`crates/sr20g6-core`](../../crates/sr20g6-core) |
| X-Plane plugin | [`plugins/sr20g6-field`](../../plugins/sr20g6-field) |
| Plugin windows | [`crates/sr20g6-ui`](../../crates/sr20g6-ui) |
| Aircraft file conversion | [`airframe.py`](../../tools/sr20g6/airframe.py), [`package.py`](../../tools/sr20g6/package.py) |
| Flight cards | `tools/sr20g6/*.py`, described in [trial](../../tools/sr20g6/trial.md), [controls](../../tools/sr20g6/controls.md), [takeoff](../../tools/sr20g6/takeoff.md), [landing](../../tools/sr20g6/landing.md), [stalls](../../tools/sr20g6/stalls.md) |
| Flap model | `crates/sr20g6-core/src/flaps.rs`, plugin module `airframe` |

**A change, start to finish**

1. Edit the model and its tests. Run the offline checks in the [README](../../tools/sr20g6/README.md#reproduce-the-checks).
2. Raise the version in `plugins/sr20g6-field/src/flight.rs`, `tools/sr20g6/release.py` and the "loaded" message in `engine/mod.rs`.
3. Package a trial copy beside the installed aircraft, under a new folder name for each build. A loaded plugin file is locked.
4. Fly cards on it with `--acf`. [`session.ps1`](../../tools/sr20g6/session.ps1) starts one hidden session through the flight-test harness, and [`standby.py`](../../tools/sr20g6/standby.py) runs cards dropped into a folder while it stays up.
5. Record the results in the guide for that card, including misses, and add an addendum to the audit.
6. Installing, committing and pushing each need the owner's go-ahead. Keep the engine condition file and `TDSGTN.ini` from the old folder when installing.

**Tuning without a rebuild.** The flap numbers are writable while the simulator runs, as `sr20g6/field/tune/flap_lift_half`, `flap_lift_full`, `flap_moment_half` and `flap_moment_full`. Change those, not X-Plane's own flap values, or the plugin sees a conflict and stands down.

## Lessons that cost time

* **Let the flight settle first.** Early flap tests started before speed and throttle were steady, and gave the wrong verdict on 1.26. `maneuvers.py free` and `go` now wait.
* **Compare at equal speed.** Differences in angle of attack change with speed.
* **Suspect the scripted pilot before the aircraft.** It is tuned to the wing. After a wing change, look at its stick and attitude before calling a card a miss.
* **Offline tests prove what the plugin writes, not what X-Plane does with it.**
* **X-Plane's flap lift** rises in proportion to 20° of flap and then at about a quarter of that rate. One number in the aircraft file scales the whole curve, which is why the plugin now sets it by position.
* **A session ends at 40 minutes** whatever the job file says. A card takes about two.
* **A large result with no reference is a finding.** The 1.74 g on the first notch was first recorded as normal behaviour. It was a fault.
