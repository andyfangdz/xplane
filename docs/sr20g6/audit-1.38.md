# SR20 G6 Field Edition · Study use in 1.38

**Engineering trial for X-Plane.** Keep 1.27 available. Use the [validation record](validation-1.38.md) for build identity, simulator conditions and counts. The [independent comparison](recorded-1.38.md) covers five recorded circuits from one airframe and a second, filtered fleet sample. A [separate reader](recorded-1.38.md#comparing-private-garmin-recordings) checks private GIFD exports locally. These recordings leave the control inputs, mass, balance and mixture incompletely specified. Do not use this add-on for flight planning or as a substitute for a specific airplane's handbook, avionics or instructor.

## Release decisions

The [±10% distance check](verification-1.38.md#runway-distance-policy) applies separately to takeoff roll, distance to 50 ft, landing roll on both recorders and distance from 50 ft. All [286 ordinary flights on G, K, V, Z and U](verification-1.38.md#complete-runway-comparison-on-v) met both sets of distance limits. Of these, 269 passed every check. Wheel returns and missed speed or slope criteria still prevent release.

For touchdown handling, keep the [additional 30 tire rejections](verification-1.38.md#did-braking-coincide-with-the-tire-flags) separate from the scheduled arrivals. The independent [pitch moment comparison](verification-1.38.md#contact-timing-and-pitch-moments-on-v) showed that the main gear and aerodynamics both contributed to the initial nose-down rotation. The peak attitude preceded gear contact by over a second. Both Westchester repeats on each trial still failed descent rate at the surveyed height.

For the K trial, start with the [tested files](validation-1.38.md#reference-build) and the [candidate results](results-1.38.md). K adds a [low-pressure fuel correction](verification-1.38.md#mixture-response-in-a-full-flap-descent-on-j) to J. J keeps H's airframe and changes [governor ownership at idle](results-1.38.md#governor-ownership-at-idle-on-j). S includes L's [alternate airspeed change](verification-1.38.md#alternate-static-calibration-on-the-separate-l-trial) and a [stopped manifold display correction](verification-1.38.md#simulator-results-at-two-fields) verified against X-Plane at two airports. T verifies the [cabin controls and indicator lights](verification-1.38.md#what-lit-in-the-cockpit). The [alternate altitude indication with heat and defrost](verification-1.38.md#heat-and-alternate-static-on-t) and [running manifold pressure](verification-1.38.md#manifold-pressure-on-k) still have limitations. The findings below describe the G baseline. Where a candidate test failed, keep both that run and the follow-up.

* Keep 1.37G frozen. K passed [51 of 58 normal trials](verification-1.38.md#complete-runway-comparison-on-k) despite meeting the distance limits in all 58. Z repeated the [right-main return at Newark](verification-1.38.md#newark-return-on-z-and-recovery-time-on-u). [U](verification-1.38.md#complete-runway-comparison-on-u) changes the relaxation time of each leg. All 54 lower-elevation normal flights passed on U. The original 16L series still had three failures, including a 1.254 s wheel return. Use the original gear through V and assess the [Y and Z changes](verification-1.38.md#further-returns-and-the-z-rate-correction) separately. Compare first contact, compression, peak ground load, wheel returns and runway distances at matched mass, CG, weather and speed. Expand the envelope separately. A short roll cannot cancel a firm arrival.
* Preserve the original flight and systems scores. Record a failed observation separately from a rejected setup. A pilot change, extended hold, reposition or repeat gets its own result.
* Keep control inputs, surface motion, instrument indication and physical resistance distinct. Each needs its own evidence.
* Retain the existing X1000 page structure. The Field pages and alerts cover selected functions. They cannot establish equivalence to Perspective+.

## Defects reproduced on 1.37G

| Finding | Evidence | Required check on the candidate |
| --- | --- | --- |
| Electric pitch trim runs at half rate | Both directions took about 40 s against AMM 22-10's 17–23 s | Time both stops, repeat the interrupt and check the new rate on a go-around |
| Pitch trim current outlasts motion | AP DISC stopped travel within 61 ms. Current persisted for 295–303 ms | Check a held interrupt and one applied during motion in each direction |
| BAT 2 retains excessive reserve | Host supplied simulated essential power for 78 min 3 s, down to 11 V | Run the compiled model at three loads and time power loss in X-Plane |
| Standby power and display disagree | The native panes went black with both feeds out while the standby model was still reporting internal power | Check the independent display on the ground and in flight. Verify the knob, barometer, countdown and failure indications against captures |
| Electrical failures can disappear during engine recoil | Eleven samples with the X-Plane pitch trim failure clear and the modeled breaker still open | Leave a breaker pulled through shutdown and restart and trace both states |
| Audio panel power failure leaves pilot selectors and lamps active | With COM 2 and NAV 2 selected, breaker and avionics power cuts left the original indications | Isolate panel and radio separately, verify direct COM 1 and restore selections without transmitting |
| Idle changes with two competing electrical load estimates | Hot, lights on, 698.74 and 699.41 RPM against the 700–750 range. Turning NAV and LAND off gained 37 RPM | Match the three native lamp loads to Field. B then [missed high twice](results-1.38.md#electrical-load-and-idle-speed). Check C's lower idle stop across cold, warm and hot loads. |
| Startup can lose both engine overrides | Resets of both flags at rest at 2.047, 2.048, 2.078 and 2.187 s caused the governor to suspend briefly | Verify paired recovery, individual ownership, yielding to another writer and no unexpected takeover after flight starts |
| Excessive windmilling drag near the fine stop | At 2,600 lb and 92 KIAS, 8.063 and 8.064 against a project minimum of 8.10 | [Compare governor and drag changes](validation-1.38.md#matched-speeds-across-builds) and check both speeds, drift and the flight-idle margin on the final trial |

## Flight guidance and climb

The [K director comparison](verification-1.38.md#measuring-native-takeoff-and-go-around-guidance-on-k)
reproduced pitch settings of 13° on the ground and 10° in the air
instead of the 7° reference. The director was uncoupled in all six
observations. The ground screen read GA and lacked ALTS. The
[separate V trial](../../tools/sr20g6/avionics.md#takeoff-and-go-around-in-138v)
corrected the pitch reference in [six selections](verification-1.38.md#flight-director-on-v)
and [two flights](verification-1.38.md#moving-takeoff-and-go-around-on-v).
Altitude capture armed on the ground with 2,823 ft to climb.
The legacy display still showed GA. In flight, ALTS also appeared
with only 200 ft to climb. Keep the
[mode checks in motion](validation-1.38.md#moving-flight-director-checks-on-k-and-v)
separate from the power and flap measurements.

The [climb comparison](validation-1.38.md#testing-a-residual-installation-loss-in-climb)
uses five calibration cases and a larger set of checks. A favorable
mean cannot outweigh a missed individual performance limit, a new
wheel return or a control problem.

## Handling findings that need interpretation

* **Roll response with full flaps.** Six of 52 timed [bank reversals](validation-1.38.md#bank-reversals) missed the simulator screen, all with neutral pedals in left reversals at reduced power. At 30% lever even the last sample before crossing 30° was late in all three. At the higher 63% lever both directions passed. Both ailerons reached their stops. Keep the original readings alongside the independent frame timing. Check power, bank entry, yaw and onset timing before considering any change to the wing.
* **Pitch response.** All six [extended releases](validation-1.38.md#ninety-second-pitch-releases) passed the original 18-second speed band. One gross-weight pull exceeded the band at 29 s, peaking at 105.43 KIAS. Opposite pulses show decay in all three loadings. The test pilot held pitch input through a climb, so a change in equilibrium speed remains possible.
* **Sideslips.** The six steady averages preserved control margin. Two transitions reached the roll stop briefly, and heading strayed as much as 10.85° from the entry. The speed change in the reference window even reversed the sign of the half-flap comparison based on indicated vertical speed. The [energy calculation](validation-1.38.md#stepped-sideslips) provides a second measure. All six [matched sideslips](validation-1.38.md#matched-sideslips) on 1.37G lost energy and indicated climb relative to the adjacent neutral holds. Their slower entry kept at least 21% roll travel in reserve. Retain the faster transitions separately.

* **Flapped trim.** The [extra tail moment](validation-1.38.md#isolating-the-residual-tail-moment) accounts for about 40% of the trim change from 85 to 95 KIAS at half flaps, and 35% at full flaps. Retain the current fit pending a matching G6 reference. Changing it would also affect pitch during flap travel and power changes.
* **Flap retraction.** Moving the [half-flap moment](validation-1.38.md#isolating-half-flap-moment) from −0.22 to −0.25 added 12.04 ft of loss in a deliberately abrupt descent test. The current setting also preserved the climb in all twelve 85 KIAS retractions. The abrupt power step still peaked near 2,755 RPM. Keep the two exercises and their pilot inputs separate.
* **Power-on turns.** An early test pilot drifted outside the bank target before detecting the break. With delayed release two left turns exceeded 60° of bank. A second pilot passed the 16-case series and six repeats on the same aircraft. Three of 64 prompt recoveries still missed the ±3° tracking screen at gross weight, aft CG, full lever and full flaps. Treat the configuration as sensitive. Neither the successful repeats nor the stress tests establish real stall behaviour.
* **Aft CG with a two-second hold.** The [release comparison](validation-1.38.md#releasing-pitch-input-at-full-power) reproduced 47–53° left bank in three of three gross weight, half-flap cases with 20% back input after release. Three neutral releases stayed under 10°. At 2,600 lb with full flaps one departure started during the hold itself. Keep those distinct from the prompt recovery checks. No automatic roll correction has been added.
* **Forward CG.** Several idle full-flap approaches to a stall ended at the elevator stop. The stall warning flag came on and the elevator reached its measured travel limit. The earliest pilot waited for separation even if the elevator was already at its stop. Keep the timeout and the control-limit observation distinct. Avoid tuning the wing to create a visible break solely to satisfy that pilot.
* **Power lever.** The modeled governor passed 24 airborne changes in two loading conditions. The 2,700 RPM command comes from the handbook. The independent recordings were lower by roughly 30–51 RPM around departure. In [eight rolling starts](recorded-1.38.md#137g-rolling-starts) the pre-takeoff RPM dip was smaller than in all five recorded circuits. Neither recording source identifies the lever position precisely enough to tune the stop or the response time.
* **Engine indications.** The stationary comparison reproduced elevated simulated CHT, low EGT at full mixture and a narrow cylinder spread. The present health model and the displayed quantities are separate. Verify any calibration against independent indications and avoid changing damage thresholds to improve a display comparison.

In [eight additional flights](validation-1.38.md#timing-the-full-flap-reversal-on-frames)
timing from actual roll input resolved both left misses with the
power lever at 43.5%. Both neutral-pedal misses at 30% remained.
The slow cases began around 0.32° beyond the intended bank.
[Tighter entries](validation-1.38.md#tighter-full-flap-bank-entry) within
0.033° still gave three late left reversals at 30% with neutral pedals.
With rudder feedback both directions passed at both power settings.

## Evidence still missing

| Area | What the bench or simulator can establish | What it cannot establish |
| --- | --- | --- |
| Control feel | [TelemFFB profile](../../tools/sr20g6/forces.md), surface mapping, motor speed and simulated spring centre | Breakout force, friction, damping or force versus displacement on the installed Rhino |
| Cockpit | Manipulator placement, occlusion, yoke geometry, command responses and rendered screenshots | Reach from the user's seat or headset, tactile switches and perceived sound |
| Approach and flare | Repeated scripted inputs, pitch and height changes, spring position, wheel contact history | Pilot workload and matching control gradients in a specific G6 |
| Systems | Breaker, bus, charge, alert, control state and visible failure transitions | Hardware-specific current curves, precise recovery procedures for every avionics option or actual headset routing |
| Fidelity | Published cruise and climb operating points plus selected independent comparisons | Certification, approval for training credit or reproduction of spin dynamics and envelope protection |

The simulator sessions disable physical joystick input and sound. No test commands the physical stick, keys a transmitter or requires a pilot to reproduce a stall, hands-off upset, battery exhaustion or electrical failure in a real aircraft.
