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
