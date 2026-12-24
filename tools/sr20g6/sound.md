# Engine and propeller sound

The donor aircraft's sound bank is a six-cylinder engine. In the bank's
idle and taxi range nearly all of the tone is at three pulses per turn and
its multiples. The SR20 G6 has a four-cylinder IO-390 and a three-blade
propeller. The Field plugin computes that sound as it plays. It contains no
recording.

One crank angle drives everything. Four cylinders fire once each in two
turns, so the firing tone is twice shaft speed (90 Hz at 2,700 rpm). The
blades pass three times per turn (135 Hz). Cylinders of unequal strength,
heard through paths of unequal length, put weaker tones on the half orders.
The model follows shaft speed, manifold pressure, combustion, the starter,
the magneto key, rough running from the [condition model](condition.md),
the doors and the position of the camera.

* **Plugins > SR20 G6 > Engine sound: Field Edition or stock** switches
  between the two while flying. A new session starts with this sound.
* `sr20g6/field/sound_level` scales it (1 is standard, up to 3). The
  simulator's exterior and interior sliders apply as usual.
* Stall horn, alerts, switches, flaps, tires, wind and avionics still come
  from the donor bank. Only its seven engine events wait while
  `sr20g6/field/sound_active` is 1. If the audio streams cannot be opened
  the plugin says so in `Log.txt` and the stock engine plays.

Idle is about 8 dB below full power in the cabin and 10 dB outside. Real
recordings, whose cameras even out their level, show 8 to 17 dB. Full power
in X-Plane 12.4.5 is within 1 dB of the stock engine in the cabin and 2 dB
louder outside. The stock engine is as loud at idle as at full power.

## What it is modelled on

Public videos of the SR20 G6 and of other aircraft with an injected
four-cylinder Lycoming were measured, never copied. They cover cranking, the
first firings, idle, run-up, full power, flyby and shutdown. Four commercial
sound packs were studied for how they are built.

* **Starter.** Recorded starters are broadband noise, strongest at 1 to 3 kHz
  outside and duller in the cabin. It swells 8 to 18 dB as each piston passes
  the top of its stroke, about six times a second, and no two swells match. A
  trace of gear pitch shows near 1.7 kHz. The sound stops when the engine
  outruns the pinion.
* **First firings** are separate broadband cracks with misses between them,
  settling in about a second.
* **Running.** A steady rush fills the gaps between firings and each firing
  only swells it. Cylinders drift slowly in strength, the shaft hunts by a
  few tenths of a percent and the airframe rings on. Outside, the ground and
  nearby walls answer.
* **Shutdown.** The rush fades, then single compressions and the magneto's
  impulse coupling remain until the propeller stops.

## How close it is

Three figures compare each state with the mean of its recordings: level in 24
bands from 50 Hz to 7 kHz, spread of 5 ms levels, and depth of pulsing with
the crank. The first row of each group is one recording against the others.

| State | Level | Spread | Pulsing |
| --- | ---: | ---: | ---: |
| Cabin taxi, one recording | 5.8 dB | 2.3 dB | 9 % |
| This sound | 2.5 dB | 1.7 dB | 16 % |
| Cabin take-off, one recording | 4.8 dB | 2.2 dB | 6 % |
| This sound | 2.1 dB | 1.9 dB | 8 % |
| Outside idle, one recording | 5.1 dB | 0.5 dB | 11 % |
| This sound | 2.6 dB | 1.0 dB | 9 % |

`sound_orders.py` compares the individual tones, which differ by 3 to 4 dB on
average after removing a common offset. The filters were fitted to these
recordings, so this is the quality of a fit and not an independent test. The
cabin idle still pulses more than the recordings. Nothing below about 50 Hz
could be compared.

## Trying it without the simulator

~~~powershell
cargo run --release -p sr20g6-core --example sound -- flight <folder>
cargo run --release -p sr20g6-core --example sound -- hold idle.wav cabin 950 11 10
python tools/sr20g6/sound_orders.py wav <folder>/takeoff-inside.wav 14 20 2500 2800
~~~

The two voices took about 1.8 % of one processor core together. They run on
the audio system's own thread. Ten balanced pairs in the simulator showed no
difference in frame time from the stock sound (-0.02 ± 0.03 ms). `XPLANE_PATH` plus
`cargo test -p xplane-plugin --features audio-stream audio_stream -- --include-ignored`
plays a stream through the simulator's installed FMOD library into a file.

## Recording it in the simulator

X-Plane 12.4.5 has no sound in scripted test mode, which the Field harness
normally uses. Add `-Sound` to [session.ps1](session.ps1) to start with a
flight request and a quiet master volume. An ordinary start stops at the
simulator's update prompt when a newer version is available. Deal with that
prompt first.

~~~powershell
python tools/sr20g6/sound_card.py --port 8097 --acf "Aircraft/SR20 G6 Field Trials/<trial>/SR20_G6.acf" --out <folder>
python tools/sr20g6/sound_orders.py card <folder>
~~~

The card records the default output device with the stock and the new sound at
idle, run-up and full power, inside and outside, then the magneto check,
shutdown, start, cruise, a flyby and a pause. `--part controls` tries the
sliders, the menu command and an aircraft reload.
