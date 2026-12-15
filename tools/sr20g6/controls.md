# Simulator control response

Use this optional diagnostic last in a [dedicated Field test session](../flight-test-harness/README.md#sr20-g6-field-edition), after the performance and pause checks. It loads a new flight, so it replaces the prior flight in that session.

```powershell
python tools/sr20g6/controls.py --port 8097 --out tmp/sr20g6/controls1
```

The driver uses the same [air-start request](trial.md) as the 6,000 ft cruise card. The setup aims for 2,600 lb, 200 lb in front and 108 lb of fuel per tank. The trim and power settings are estimates for the start. This is a short manual-flight maneuver with no cruise stabilization or performance score.

After confirming a Field Edition load and free control overrides, the script disconnects servos and the yaw damper. It acquires joystick input, centers the three simulator pilot axes and checks that the engine is running, the aircraft is clean, the plugin is active and airspeed has settled into the test envelope. Each axis receives +10% and −10% commands for at least 0.24 seconds of simulator time each. The driver then centers it before moving to the next axis. It checks pilot readback, retains all measurements in `controls.json`, pauses, restores staged pilot inputs and releases joystick ownership. It never writes body rates, attitude or individual surfaces.

| Positive input | Readback from sim/flightmodel2/wing | Body rate |
| --- | --- | --- |
| Pitch up | elevator1_deg[8] and [9] | Q |
| Roll right | aileron1_deg[4] left, [5] right | P |
| Yaw right | rudder1_deg[10] | R |

Positive surface angles are trailing-edge down for the elevator and ailerons and trailing-edge right for the rudder. Each observation reports the surface change from the preceding neutral baseline and the body rate at the start and end of that pulse in degrees per second. The second pulse follows the first immediately, so its initial rate includes the first pulse's response. Web API batches span multiple frames. Check actual time intervals, inputs and rates in the trace. These measurements describe simulator response only. They do not establish physical stick force, hardware centering or agreement with flight-test data.
## Pitch trim with a centered stick

Run `python tools/sr20g6/trim_card.py --port 8097 --out NEW_DIRECTORY` in the disposable harness. The two independent starts use 6,000 ft, nominal 2,600 lb and pitch trim −0.017. Each holds the pilot axes at zero and changes trim briefly by 0.10 in one direction. Look at the actual elevator angles, pitch rates and airspeed drift before, during and after each step. The results show how the simulator maps reversible trim with fixed input. Use the [force measurement procedure](forces.md) to compare independently measured grip-force data.

## Handling cards (1.24)

`maneuvers.py` flies scripted manoeuvres on the pilot axes only (yoke, pedals, throttle, flap handle). Stalls are described in [stalls](stalls.md). The other modes:

```powershell
python tools/sr20g6/maneuvers.py roll --config cruise|takeoff|approach --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py slip --flaps 0|100 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py trim --trim 0.05 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py free --start-flaps 0|50 --flaps 50|100 --kias 100 --seconds 8 --port 8097 --out NEW_DIR
python tools/sr20g6/maneuvers.py go --flaps 0|50|100 [--hold-power] --cg mid --seconds 12 --port 8097 --out NEW_DIR
```

* **roll**: stabilise in a coordinated 30° bank at the configuration's speed and power (cruise: clean, 120 KIAS; take-off: 50% flaps, 81 KIAS, full power; approach: full flaps, 78 KIAS, power for level flight), then full aileron the other way, rudder free (or `--coordinate`), elevator holding level flight; time to 30° the other side, both directions. Adverse yaw is the largest sideslip toward the rising wing during the roll.
* **slip**: stabilise at the flap setting's approach speed, then hold heading with bank against rudder steps of 0, ¼, ½, ¾ and full, elevator holding speed and power fixed. Each step averages the last 5 s of 9.
* **trim**: stick-fixed response to flaps 0→50% at 95 KIAS and 50→100% at 90 KIAS (8 s each), then an idle full-flap descent at 78 KIAS followed by full power over 3 s with the stick fixed (go-around), then the stick needed to hold 81 KIAS.
* **free**: the flap test of a published flight-test study. Level at the starting flaps, then the flap handle moves once and the stick and power stay where they were; only small roll and rudder inputs keep the wings level. It reports pitch, speed ratio and height for each second and stops early at a stall, 40° of pitch change or the envelope guard. [Airframe](airframe.md#pitch-change-with-flaps) compares it with the real aircraft.
* **go**: the go-around of the FAA report. A steady full-flap approach at 80 KIAS and 33% power, then full power and the flaps to `--flaps` in one movement, with the stick where it was. `--flaps 100` shows the power alone, `--hold-power` the flaps alone. It also records the pitching moments of the airframe and the propeller.

Acceptance:

| Item | Rule | Limit |
| --- | --- | --- |
| Roll 30° to 30°, take-off configuration | 14 CFR 23.157(c)(1), W ≤ 6,000 lb | ≤ 5 s |
| Roll 30° to 30°, approach configuration | 23.157(d)(1) | ≤ 4 s |
| Steady-heading sideslip to full rudder | 23.177 | bank, sideslip and aileron grow with rudder (no reversal); aileron not at its stop |
| Flap extension and go-around | 23.145, 23.161 | recorded as characterisation: pitch and speed change stick fixed, stick change to hold speed |

Cruise roll rate, adverse yaw, rudder power and sink in the slip are characterisation; the documents give no figures.

### Results (merged build r124b, session SR20FE_SQ4)

Roll, 14 CFR 23.157 (30° bank to 30° the other way, full aileron, rudder free, 3,150 lb):

| Card | Configuration | Right, s | Left, s | Limit, s | Peak roll rate, °/s | Adverse sideslip, ° |
|---|---|---|---|---|---|---|
| air-h2-roll-takeoff | flaps 50%, 81 KIAS, take-off power | 3.71 | 3.69 | 5 | 19.0 | 3.4 / 3.3 |
| air-h2-roll-approach | flaps 100%, 78 KIAS, approach power | 3.69 | 3.60 | 4 | 19.3 | 3.2 / 2.7 |

Both pass; the cruise card on trial a124a (`SR20FE_GA1`, 120 KIAS clean) took 2.23 and 2.24 s with 2.2° and 2.7° of adverse sideslip.

Steady-heading sideslips, 23.177 (rudder in quarter steps, bank and elevator hold heading and speed, power fixed):

| Card | Full-rudder sideslip, ° | Bank, ° | Aileron used | Margin to the aileron stop | Extra sink, fpm | Reversal |
|---|---|---|---|---|---|---|
| air-h2-slip-f0 (90 KIAS) | 10.7 | 5.5 | 0.75 | 0.25 | 355 | none |
| air-h2-slip-f100 (78 KIAS) | 10.5 | 5.0 | 0.57 | 0.43 | 183 | none |

Sideslip, bank and aileron grow steadily with rudder in both, so there is no reversal, and full rudder (20°) is reached before the aileron stop; the slip is rudder-limited. The scripted pilot's proportional heading hold let the heading drift up to 8.7° at full rudder, which the card reports separately (`heading_drift`) and does not count as a reversal.

Pitch trim change with flaps and in a go-around (`air-h4-trim`): 50% flaps with the stick still raised the nose 9.6° in 2 s at 1.74 g. That was a fault of the flap lift, corrected in 1.26 to 2.9° and 1.35 g. Figures and reasons are in [airframe](airframe.md#flap-lift).

### Results with the 1.26 flap lift

| Card (`SR20FE_FL2`, `FL3`) | Right, s | Left, s | Limit, s | Peak roll rate, °/s | Adverse sideslip, ° |
|---|---|---|---|---|---|
| 46-roll-takeoff, rudder free | 4.00 | 3.96 | 5 | 17.9 | 3.8 / 3.3 |
| 67-roll-approach-c, rudder against the sideslip (`--coordinate`) | 3.83 | 3.81 | 4 | 19.0 | 2.9 / 2.4 |
| 68-roll-approach, rudder free | **4.10** | 3.94 | 4 | 17.8 | 3.8 / 2.9 |

Rolls with flaps are about 0.3 s slower than in 1.24. With less flap lift the wing flies at a higher angle, the ailerons yaw the aircraft more and the sideslip slows the roll. In the approach configuration one direction now misses 4 s with the rudder free. The rule allows a favorable combination of controls, and with rudder against the sideslip both directions pass, so the card is to be judged with `--coordinate`.

A full-flap sideslip to full rudder (`48-slip-f100`) held 10.8° of sideslip at 5.3° of bank with 0.65 of the aileron, 232 fpm of extra sink and no reversal.
