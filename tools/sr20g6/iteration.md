# Faster trial comparisons

Use [±10% per runway distance](../../docs/sr20g6/verification-1.38.md#runway-distance-policy) in both directions. Run `runway_gate.py` on the original sessions to rescore earlier flights. Keep each saved verdict and both sets of limits alongside the new result. A relaxed distance threshold cannot clear a speed, slope, contact, load, configuration or recording failure.

Use one hidden Field session for several **preinstalled** trial builds. Stage each variant separately while X-Plane is closed. Keep its aircraft and plugin immutable and save any existing condition file. Use the normal harness preflight and installation guards. Retain a fresh launch for testing startup itself.

Use `package.py --gear-trial` with a letter A through M and the usual source, stage and plugin arguments. A, H, J and K share the 1.35 spring curve with different damping. I keeps the A damping and changes the spring below the loaded segment. L and M change both damping and spring rate. The [gear notes](airframe.md#main-gear-and-governor-in-136) define the alternatives. The build manifest records the selection.

## Compare builds

The default K aircraft file is common to 1.36K and the 1.37 trials. Check the **plugin hash and version** to distinguish the [Caldwell reference](../../docs/sr20g6/caldwell-1.36.md) from the [damping trials](../../docs/sr20g6/touchdown-1.37.md). A direct flight on `r136k` requires `--version 136`. Use `--version 137` for `r137e`. The queue builder accepts only the source tree's current version.

Start `session.ps1` with a new job, `-FieldTrial r137e -CheckMemory -TextureResolution 1` and the simulator root. An example job for the repository root follows. Use a fresh session name and empty queue. The session owns the simulator, the Web API port and shutdown. The client queues individual flights for that session.

```json
{
  "name": "SR20FE_compare_001",
  "port": 8097,
  "limit_min": 28,
  "steps": [
    ["tools/sr20g6/standby.py", "--port", "8097", "--dir", "build/sr20-queue-001",
     "--run", "{run}", "--deadline", "{deadline}", "--idle-min", "7"]
  ]
}
```

From a second PowerShell in the repository root, set `$xp` to the simulator root, `$job` to the job file and `$run` to the performance-test output directory for this session. After readiness, submit installed candidates in order.

```powershell
python tools/sr20g6/iteration.py queue --xp "$xp" --queue build/sr20-queue-001 --port 8097 --first 1 --field KEWR --weight 2600 --pilot later --light-rotation whole r137e
```

The command verifies each ACF and plugin against its manifest and records the hashes beside each queued job. Use increasing sequence numbers within a queue. Submit only when all builds are ready. The worker checks memory and connectivity before taking the next job. A runner error ends the queue. A scored miss stays in the results. Allow the idle timer to finish or create an empty `stop` file in the queue after the final job starts. Wait for a clean quit, verified restoration and matching source hashes. Check the trial files and saved condition state for every build loaded, including those loaded through the Web API.

```powershell
python tools/sr20g6/iteration.py report "$run" --timing "$job.step1.log" --queue build/sr20-queue-001
```

The report includes misses and returns exit code 2 if any screen failed. The optional queue path lets it identify the currently running takeoff before reading that flight's unfinished file. Check again after the queue stops. The queue timer covers the client process through scoring, control restoration and JSON output. The first load of a region may incur extra scenery time.

## What the screen measures

`takeoff.py --screen 4` checks the loaded path, version, pause, reset flight clock and stationary runway start. It requests 4× simulated time for settling, run-up and the initial roll. It requests 1× at 42 KIAS, verifies the clock before 50 KIAS and checks ground-distance scaling stays at 1×. It then uses the usual scripted rotation, 50 ft crossing, raw wheel counters, tolerances and restoration. Use `--rate 2` in the queue command for slower machines.

These development results are excluded from the release series. Repeat selected builds without `--screen` at normal speed and inspect the log. Keep accelerated and normal runs in separate review sets. Cold startup, other maneuvers and the first session launch retain their original timing.

## Verify at normal speed

Use the next free sequence number. The following commands assume a warm session with enough time remaining. The first command queues one full Caldwell series. The second queues four takeoffs per additional field. Split long series across sessions with unique run numbers and supply each additional session using `--continuation` during review.

```powershell
python tools/sr20g6/iteration.py verify --xp "$xp" --queue build/sr20-queue-001 --port 8097 --first 101 --pilot later --light-rotation whole --brake-profile gradual r137e KCDW
python tools/sr20g6/iteration.py verify --xp "$xp" --queue build/sr20-queue-002 --port 8097 --first 201 --pilot later --light-rotation whole r137e KEWR KMMU KTEB
python tools/sr20g6/runway_gate.py "$run" --continuation "$secondRun" --separate-screens --require-newark --require-independent --require-holdout
```

The `verify` command checks the trial hashes just like `queue`. It never requests time acceleration. Each Caldwell temperature gets both departure weights and both maximum-braking landing configurations. The original pilot uses ISA and 30 °C. The revised and [later](takeoff.md#later-rotation-at-2600-lb) pilots also require 5 and 22 °C. Each additional field requires both departure weights at ISA and 30 °C.

Choose fields before flight. Westchester 16 exceeded the ±0.2% slope limit during the 1.35 trials. Reserve KHPN for a separate slope investigation. Every observed field is compulsory once flown.

The example selects the [slower full-flap pedal input](landing.md#maximum-braking-comparison-on-136) at Caldwell. Omit `--brake-profile gradual` for standard braking. Keep the two sets of landings separate or use `--compare-brakes` to show both.

Keep `--light-rotation whole` on every `verify` command for this series, including independent fields. The paired review can include a third set of runs. It scores all whole-knot departures with the gradual landings and lists the result under `braking.whole`. The paired exit status covers all the series, so a control failure still gives a nonzero exit.

For the optional timing experiment, use `--interpolate-cue` with `--pilot later --light-rotation whole`. The review checks the saved crossing against the samples and reports these departures as a separate series in `braking.timed`. Do not use this option to reproduce the main comparison.

By default a mixed session fails review. With `--separate-screens`, the reviewer checks the clock, control restoration and score for each accelerated flight and lists the results under `excluded_screens`. Only normal flights determine the matrix result. Each session must supply runway evidence outside the screens. A normal-speed miss on any field still fails the comparison, including a repeat. Inspect pending queue entries, runner exit codes, the simulator log and restored state independently.

## Compare spring curves without a simulator launch

This calculation uses the fixed coefficient in each aircraft file. It can check an unloading trace with full K damping. It cannot reproduce 1.37's variable compression damping or the rebound models in B through E.

```powershell
python tools/sr20g6/gear_screen.py --log "$run/Log.txt" --acf "$trialA/SR20_G6.acf" "$trialB/SR20_G6.acf"
```

This evaluates the two spring slopes and damping at *recorded* rates and deflections. It returns a diagnostic for each candidate and event. A window that begins unloaded, ends loaded or contains nose contact cannot establish a clean main-wheel departure. Filter landing bounces and reposition events using the matching cards. Changing the curve also changes the aircraft motion, so the comparison helps choose experiments and cannot qualify a build.

`support_at_recorded_lift_N` is the candidate's combined main-wheel reaction at the original first unloaded frame. `max_wheel_error_N` is the largest absolute difference between a predicted and recorded individual main load over the window. Use the original aircraft to check the calculation before comparing another curve. When a different damping coefficient is applied to the same motion, the force difference is intentional.

## Checking the first flight on 1.38

For a running start on the ground, add `--observe-startup` to the
[standby step](standby.py) along with `--port`. This optional
reader leaves controls, time and position alone. It waits for the
initial flight clock to reach 6.25 simulated seconds and for
consecutive healthy readings spanning at least 0.25 s before
dispatch. It checks that the aircraft remains on the ground below
0.25 m/s, the Field model is active and coupled, both native engine
overrides are set and the conflict mask is clear. The 20 s wall
budget covers collection, subject to individual API request timeouts.
A failed observation leaves unclaimed flights in the queue.

Inspect `startup-sample.json` in the harness result directory.
API reads need not land in the same frame. They check dispatch
conditions only. After a clean quit run
[startup_review.py](startup_review.py) on the complete session
directories, grouped by aircraft and plugin hash. Retain a logged
suspension even when the last API sample passed. Historical
sessions can be reviewed without the optional sample file. To test
an airborne handover, cold start or a launch intentionally timed
against a reposition, omit the option and record that setup.

The review also replays each available sample file. Use
`--require-samples` for a batch that requested observation throughout.
A sampled conflict counts as an interruption even when the simulator
log lacks the corresponding message. An incomplete set of overrides
in separate API reads is listed independently. The per-session
summary includes the sample digest, maximum speed and observed
duration of the final healthy interval.

## Scheduling the longer systems flights

The [Field harness](../flight-test-harness/Run-XPlaneTest.ps1) stops after
40 minutes. The timer includes the wait for the simulator API to
stabilize. [The session driver](session.ps1) takes the smaller of the
requested job deadline and the remaining Field time, leaving 15 seconds
to request shutdown. The usual two-minute dispatch margin still applies.

[The queue](standby.py) also checks the time needed for an individual
flight. With a fresh `systems_entry.py` immediately ahead of an AFCS
observer it includes 90 seconds for that setup. It budgets 210 seconds
for a low-speed power recovery or delayed go-around, 390 for an ILS
intercept, 540 if it continues to altitude capture and 840 for the
ten-minute HDG reminder. These are estimates for this host. A slow API
or a scenery load can still overrun a budget.

Keep each setup next to its observer in queue order. A deferred pair
stays unclaimed. Use a fresh session for pending tests and carry their
setup with them. An entry from another session cannot supply the initial
conditions. Verify the session exit, the saved flight records and the
queue separately. A clean shutdown alone does not mean all jobs ran.
