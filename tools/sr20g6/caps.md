# CAPS in the Field Edition simulator

The overhead cover sits on the centerline above the pilot’s right shoulder.
The cockpit uses the [SR20 POH 11934-005 Reissue A, pp. 7-94–95](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=320)
for its placement, cover tab, safety pin and initial 5 cm of handle travel.
The timing, grip shape, streamer dimensions and remaining travel are simulator
approximations. A mouse or key cannot reproduce the physical pull force.

## Using the simulator controls

1. Cold starts near the ground show the red pin streamer. Click the streamer
   to remove the pin. Running and airborne starts default to pin removed.
2. Click the placarded cover or its black forward tab to reveal the red
   T-handle. The forward tab toggles the cover back into place.
3. In a disposable simulator flight, press and hold the exposed handle for
   one second. Its first 50 mm of travel take 0.35 seconds. Releasing before
   the full hold returns the handle to its seat without deployment.

With the cover removed on the ground, the small socket beside the grip
allows the pin to be reinstalled. Pin and cover changes are blocked during
a pull. A new flight resets the simulator controls.

| Bindable command | Function |
|---|---|
| `sr20g6/caps/toggle_pin` | Remove or reinstall the pin |
| `sr20g6/caps/toggle_cover` | Remove or replace the cover |
| `sr20g6/caps/pull_handle` | Hold to complete the simulated pull |

The aircraft’s XLua script routes `sim/flight_controls/deploy_parachute`
through the same interlocks. A closed cover, installed pin, pause or replay
blocks activation. A completed pull sets
`sim/cockpit2/switches/parachute_deploy` once. A repeat press cannot jettison
the parachute. External software writing the native switch directly can
bypass the cockpit controls.

Read-only indications under `sr20g6/caps/` include `pin_installed`,
`cover_removed`, `handle_ratio`, `deployed` and `opening_seconds`.
The deployment indicator latches after activation. The timer measures
the opening model’s elapsed simulation time. Check the native deployment
switch independently when testing.

The grip and its cable are drawn only with the cover off. At rest they reach
4 mm below the cover's rim, so they used to show through it. The black tab
hangs from the cover's forward edge, clear of the WARNING label. Commands,
click areas and handle travel are the same in both states.

## Scope and verification

X-Plane supplies the drag model, trajectory, canopy graphics and sound.
The [handbook, pp. 7-93–95](https://atlasaviation.com/wp-content/uploads/2025/09/Cirrus-SR-20-G6-POH.pdf#page=319)
describes a 2,400 ft² canopy, three harness attachment points, inflation
starting about two seconds after deployment and a rear riser change at
eight seconds. The expected sequence includes a nose-low phase followed
by an approximately level descent with slight oscillation. X-Plane uses
a single attachment point and an effective drag area. Its inherited
308.12 m² full-area setting includes the effect of the simulator’s drag
model. The handbook’s canopy fabric dimensions serve a different purpose.

### Why the opening changed

At about 2,599 lb and 120 KIAS, the 1.17c test with immediate full area
pitched through vertical and reached 166.7° bank. In the 1.17d test,
progressive inflation limited bank to 11.7° and the final five seconds
averaged 1,454 ft/min down. Pitch still swung from −38° to +42°.
As airspeed fell, the effective attachment height rose from 0.10 m
at 8.0 seconds to 0.69 m at 9.5 seconds. The pitch change then reached
about 63°/s, estimated from adjacent samples. See the [1.17 flight
study](study-1.17.md) for the original test conditions.

### Version 1.18 opening model

* **Inflation.** The 1.17d drag schedule remains in place. Effective area
  starts at 0.08 m². The area available to the canopy increases over
  seconds two through six, with the product of area and squared true
  airspeed limited to 21,600 m⁴/s². This restriction fades from eight to
  twelve seconds.
* **Load transfer.** At high speed the effective height starts near
  0.021 m. It increases by up to 0.09 m as the opening slows the aircraft.
  From eight to thirteen seconds a smooth curve restores the full 0.823 m
  height. The curve starts and finishes with zero slope, spreading the
  change in pitching moment across the transition.
* **Riser loading.** The descending end of the fuselage takes a greater
  share of the modeled harness load. As airspeed falls from 30 to 12 m/s,
  the model progressively shifts the effective attachment aft during
  nose-up rotation and forward during nose-down rotation. The shift is
  0.40 m per radian/second of body pitch rate, limited to 0.16 m in
  either direction. It falls to zero as rotation stops and fades out
  completely from twelve to sixteen seconds.

These values approximate load distribution with one native attachment.
The handbook does not supply the simulated drag curve, damping coefficient
or attachment travel. The script only changes effective area and attachment
coordinates during opening. It leaves forces, attitude and velocity to
X-Plane. Flight reset, aircraft unload or loss of deployment restores the
original geometry where the script still owns it. Changes from another
plugin take precedence. No real-aircraft deployment envelope, trajectory,
impact protection or occupant outcome has been validated.

The optional offline tests exercise the donor XLua namespace, blocked
commands, interrupted pulls, flight reset and OBJ8 draw ranges. They
also replay sampled speeds and pitch rates from 1.17d to check the
new geometry schedule, displacement limits and restoration at multiple
frame rates. Only a flight test can establish the resulting pitch motion.

For a dedicated simulator test, run `caps_check.py` after a paused
HDG/ALT cruise card above 5,000 ft AGL. It retards the throttle, opens
the cover, disconnects the autopilot and commands the handle. It records
switch state, handle travel, attachment geometry, pitch rate and descent in
`caps.json`, then pauses before impact. The test consumes that flight.
### 1.18 simulator measurements

With the slower vertical transition alone, session `SR20FE_118b` showed pitch between −23.7° and +25.5° and 17.6° maximum bank. The longitudinal arm stayed fixed. The ACF specifies a zero fore/aft station, but X-Plane reports the arm relative to the reference CG. The installed script accepts the measured −0.055372 m starting arm. It yields to another owner if the arm changes unexpectedly.

In `SR20FE_118c` the longitudinal position moved between −0.081 and +0.056 m during opening. All three geometry values returned to their original settings. Pitch ranged from −22.9° to +5.1° during 30.06 seconds. Peak bank was **22.3°**, higher than the 11.7° seen in 1.17d. The final five seconds averaged 1,455 ft/min descent. Both indicated speed channels stayed nonnegative using the [axial pitot estimate](airspeed.md). Deployment began near 121 KIAS with about 3.5° of bank in both tests. These single runs support control sequencing and observation only. They cannot validate roll transients, descent loads or impact.
