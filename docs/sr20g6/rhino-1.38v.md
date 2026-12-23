# Frozen SR20 G6 for the Rhino

In X-Plane 12 Flight Configuration, search for **RHINO138V**. Check the aircraft path if other copies are in the results.

```text
Aircraft/SR20 G6 Rhino 1.38V/SR20_G6.acf
```

The studio label contains the search tag. The [aircraft name](https://developer.x-plane.com/article/aircraft-metadata/) stays `Cirrus SR20 G6 Field Edition` so the [Field Edition spring trim profile](../../tools/sr20g6/forces.md) still matches. All Field variants with this name match the same profile. The tag only helps select the intended aircraft. The profile verifier matched the installed aircraft, and the X-Plane bridge was present. Actual activation and forces at the grip are untested.

## Why V

V uses the original 1.37G landing gear and has the 1.38 power, governor, trim, electrical and instrument changes. It passed the [performance comparison](validation-1.38.md) and [55 of 58 runway trials](verification-1.38.md#complete-runway-comparison-on-v). U tied that score with a different damper. V keeps the longer-tested mechanical configuration for pilot feedback.

All 58 V flights met the ±10% distance limits. The two hot Salt Lake departures had wheel returns. Both light Salt Lake departures missed the speed and climb grade requirements. Those failures overlap. No return was recorded in the 15 cold heavy Caldwell or nine heavy ISA Newark departures on V. The runs leave intermittent returns, light-aircraft rotation and actual control feel open.

## When the pilot is ready

* Confirm that TelemFFB has selected **Field Edition spring trim**. Leave the settings unchanged for the initial comparison.
* Check centering and response to a brief trim input in the parked simulator first. [Pitch trim travels twice as fast](../../tools/sr20g6/airframe.md#electric-pitch-trim-in-138) as on 1.37G. The relationship between trim and center position is unchanged.
* For later feedback, record the simulated weight, CG, flap position, airspeed and trim. Distinguish resistance around center from the rate at which the aircraft pitches, and note any change in grip force during rotation, flap movement or a go-around.

## Build identity

The installed copy differs from the archived V package only in the studio search label and matching build manifest. No flight-test observer is installed. Keep development, failure trials and engine service history in separate aircraft folders.

| File | SHA-256 at freeze |
| --- | --- |
| Original V aircraft file | `6216e72c56801510d89343be30e41c3a8d8cd9edaa893928a15a82430ff2e868` |
| Tagged aircraft file | `d099815c058bd7be1627fbd1ec02c32fc784dc85ea61fba90a1147670072ff7a` |
| Field plugin, both copies | `ffd42390a2b9ae94e738fd6a8fdd673127852d95029f4e1393d107c1549051a4` |

The version dataref reads 138 in several builds. Use the folder and plugin checksum to identify this one. This is a simulator evaluation copy. No pilot has validated the physical control forces.
