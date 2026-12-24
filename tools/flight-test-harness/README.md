# X-Plane flight-test harness

This package runs temporary native guidance, records every simulator frame, supervises a test matrix, produces comparison plots, and restores the installation. It currently includes the TorqueSim SR20 power-off 180 adapter at KCDW runway 22, full fuel and 200 lb in each front seat.

On X-Plane 12.4.3, the Rust release passed 14/14 retained flights across seven wind cases, each flown twice. Touchdown speeds were 64.39–66.11 KIAS and roundout began no higher than 34.99 ft AGL. The [migration report](../../docs/poweroff180/README.md) includes the live results, C++ parity checks, restoration records and left-crosswind repeat variation. See [POWER_OFF_180.md](POWER_OFF_180.md) for the controls and [VALIDATION.md](VALIDATION.md) for the earlier C++ validation history.

The [SR20 landing repair](../../docs/poweroff180/timing-fix-20260911/README.md) restores the original 75 ms attitude release threshold, records actual control authority every frame, and adds a bounded late-flare correction. The eight failed flights in the [initial 12.4.4 beta 1 compatibility run](../../docs/compatibility/xplane-12.4.4-b1/README.md) remain separate diagnostic evidence; their historical measurement-valid flags predate the continuous-authority check. Cold startup has a 180-second resume window, with menu recovery attempted only after the first resume fails. Airborne entry and landing limits are unchanged.

The final build passed 20/20 flown landings: 14 wind-matrix flights, four additional left-crosswind repeats and two recorded calm flights. The recordings used broader optional-plugin isolation after a separate startup crash and API-readiness timeout; both failures are retained, and neither is a landing pass. The report includes exact profiles, observed margins, continuous-authority evidence and verified restoration.

## Run a campaign

Close X-Plane, then run from this folder:

```powershell
.\Run-XPlaneTest.ps1 -Config .\configs\smoke.json
```

The command validates configuration, builds the temporary plugin, snapshots the installation, isolates Custom Scenery, deploys the two temporary helpers, launches a dedicated hidden X-Plane process, flies fresh loads, restores everything and generates the report. Global plugins are retained. It refuses to start over an active X-Plane process or an existing helper directory.

`configs/smoke.json` flies calm, left crosswind and strong headwind twice, including a deliberate three-second supervision gap. `configs/wind-matrix.json` flies all seven wind cases twice. `configs/gust-matrix.json` flies six gusty cases (headwind 5G13, 10G20 and 15G23, crosswind 10G18 from each side, tailwind 5G10). A card may add `wind_gust_kt`; the adapter reads back every loaded wind layer's steady speed and gust while paused before flight. A card may also set `start_along_ft` (12,000–16,000) to shift X-Plane's otherwise nearly repeatable gust sequence; `configs/gust-matrix-phased.json` flies each gust case at three start distances, and `configs/gust-matrix-extended.json` flies six further gust conditions (quartering winds, lighter crosswind, two more headwind strengths) the same way. See [the gust section](POWER_OFF_180.md#gusty-wind-guidance-v9). Change a named parameter or acceptance limit in a copied JSON card; unknown fields, strings where numbers are expected, and invalid ranges fail before installation changes.

The worker waits for 20 seconds of continuous Web API responses before requesting the first flight and records catalog sizes in `simulator-readiness.json`. On 12.4.4 beta 1, a flight requested in the few seconds between API availability and the main menu loaded without a primary window or first frame and never resumed (three retained sessions); the main-menu catalog is empty and `Log.txt` is buffered, so neither can serve as the readiness signal. A resume failure also records `resume-failure.json`.

Results go to `Output/performance-tests/XPT_<timestamp>` under the simulator root. `-Name` supplies a unique explicit name. Existing runs are never overwritten. Use `-XPlaneRoot` and `-ApiPort` for another compatible installation. The current setup adapter fixes the SR20 loading and atmospheric setup explicitly; other aircraft require an adapter rather than pretending generic controls own their state.

The launcher bootstraps its Python 3.13 environment if needed. Dependencies are pinned in `requirements.lock`. All three native helpers build from the parent Cargo workspace using the SDK bindings/import libraries supplied by `xplane-sdk-sys`; a separate SDK or Zig installation is unnecessary. Stable Rust with the MSVC target and Visual Studio Build Tools are required. The attitude helper preserves the original v1.9 behavior and its GPL-3.0-or-later provenance; see [the notice](../../crates/xplane-attitude/NOTICE.md).

If external hardware software writes control axes despite `--no_joysticks`, isolate its plugin explicitly for a test. For example, the Rust verification campaigns use `-IsolateGlobalPlugin TelemFFB-XPP`. The launcher records every file before the atomic move and recovery verifies the exact files, hashes, and restored plugin names. The default retains all global plugins.

## SR20 G6 Field Edition

For a cold start in a separate trial, add `-FieldTrial r136c` to the Field harness or `tools/sr20g6/session.ps1`. The identifier must have one letter, three digits and one letter. The harness resolves it under `Aircraft/SR20 G6 Field Trials`, checks the aircraft and native plugin against the build manifest and passes that ACF to X-Plane at launch. Set the flight client's aircraft path and version to the same trial. Omit the switch to keep the Field Edition startup path.

A Field session is silent. Add `-Sound` for a [recording of the aircraft's sound](../sr20g6/sound.md#recording-it-in-the-simulator). X-Plane 12.4.5 has no audio in scripted test mode, so the harness then starts an ordinary flight, with a master volume of 0.1 and the environment, interface and radio groups at zero for that session only. Without scripted mode an available simulator update stops the hidden start at its prompt. The harness gives up after four minutes and restores everything. Settle the update in X-Plane first.

Use `-Mode Field` with the separately installed [SR20 G6 Field Edition](../sr20g6/) for a hidden session driven by its Web API trials. This mode hashes the Field Edition ACF and plugin files and skips the TorqueSim setup, helper deployment and landing worker. The installation guard, preference backup, owner watchdog and recovery still apply.

Run `./Run-XPlaneTest.ps1 -Mode Field -Name XPT_Field_01 -ApiPort 8097` in a dedicated PowerShell 7 process. The simulator starts with the Field Edition ACF. Wait for `simulator-readiness.json` under `Output/performance-tests/XPT_Field_01` before starting the client on the same port. That marker confirms 20 seconds of Web API availability and at least two seconds on the simulator clock. The client must load and verify the aircraft for each trial.

Create an empty `stop.request` in the run directory when the client has finished. The session times out after 40 minutes. Check `quit.json` for a clean exit and `restoration.json` for verified recovery. Flight outcomes belong to the trial records.

Read live results by their specific card paths. Until restoration finishes, the run folder may contain the original scenery tree and links under `original-scenery`. A recursive scan of the whole run can hold a directory handle open across shutdown and block the return of that tree. Close the reader before invoking the recovery procedure below.

The owner monitor retries a transient missing or busy session record for about one second during replacement. A malformed record still fails. The Field launcher checks the monitor before starting the simulator and throughout the session. If the monitor exits early, the launcher ends the run and attempts normal recovery. Inspect `watchdog-error.log`, `runner-error.json` and the restoration evidence before another run.

## Observe and cancel

The worker publishes `status.json` atomically and appends phase changes to `events.jsonl`. Its read-only browser status URL appears in `worker.log` and `status.json`. The server binds only to loopback and exposes `/status` and `/events`; it cannot operate the aircraft or read arbitrary files.

```powershell
.\.venv\Scripts\python.exe -m xpt.cli status --run 'D:\X-Plane 12\Output\performance-tests\XPT_<timestamp>' --watch
.\.venv\Scripts\python.exe -m xpt.cli cancel --run 'D:\X-Plane 12\Output\performance-tests\XPT_<timestamp>'
```

Cancellation pauses and disarms the native test, then restores the session. Native guidance does not depend on status polling. A missing supervisor heartbeat pauses the simulator and releases test authority. A separate hidden owner watchdog restores the installation if the launcher process dies. Recovery verifies executable path and start time before stopping recorded processes, so a reused PID is never enough authority to stop a process.

## Recovery

Normal completion, a Python exception, and launcher errors all call the same idempotent recovery procedure. A recovery manifest exists before the first installation mutation. If a collision or mismatch prevents automatic restoration, the quarantine is preserved and `recovery-error.json` identifies the problem.

```powershell
.\scripts\Restore-Session.ps1 -RunDirectory 'D:\X-Plane 12\Output\performance-tests\XPT_<timestamp>'
```

Recovery atomically restores the original scenery tree and its links, restores all recorded preference and aircraft-state files, retires temporary helpers into the run directory, and checks original aircraft hashes and the protected-installation snapshot. It never recursively merges scenery or silently blesses a changed baseline. `restoration.json` is required before calling a session complete.

## Preflight, clean quit and repeated failures

`scripts/Session-Common.ps1` also holds three helpers for any unattended launcher. They report problems; they never fix them.

- `Test-SimReady` / `Assert-SimReady` check before launch that the X-Plane version still matches the last baseline (a new version can raise an update modal and breaks comparisons), that no X-Plane or orphaned `TDSROARService` is running, that VPforce TelemFFB is not running (its plugin writes the physical stick into the yoke datarefs even with `--no_joysticks`; pass `-AllowTelemFfb` only after turning its axis control off for the aircraft under test), that the Web API port is free, that the target drives have free space, that the launch arguments include `--script=` and omit `--no_prefs`, and that `confirm_quit` is `0` in `Output/preferences/Miscellaneous.prf`. `--no_prefs` restores the default "Confirm before quitting", so `sim/operation/quit` opens a popup in the hidden window and the quit times out; use `--no_save_prefs`.
- `Stop-XPlaneCleanly` unpauses, releases only the overrides the caller names, sends `sim/operation/quit`, waits up to 60 s, and copies `Log.txt` before any forced stop. Its record includes `clean`, `forced_stop` and the furthest shutdown stage written to the log (`exit-requested`, `plugins-unloading`, `plugins-unloaded`, `threads-exited` or `shut-down`).
- `Update-StrikeLedger` and `Get-BlockedStrikes` count consecutive fail/error verdicts per `<case>@<build>`. After three, a launcher should stop and report the attempts instead of trying again. A pass or warn clears the count. `Clear-StrikeLedger` resets a key after someone has looked at it.

`scripts/Test-SessionCommon.ps1` checks these helpers offline, and `Test-Harness.ps1` runs it.

## Evidence and comparisons

Runtime 0.8.4 introduced monotonic wall-clock timing in each native trace. Runtime 0.8.5 retains that schema and buffers numeric rows in memory, exporting CSV after completion or an orderly abort. Use the status server for live progress. `wall_frame_dt_s` measures time between successive after-physics callback entries; it is not the capped simulation timestep or a display-present timestamp. `wall_elapsed_s` provides the corresponding monotonic timeline. The first active sample after starting or pausing has a zero interval and is excluded from hitch statistics. The SDK global `flight_loop_counter` is retained as a diagnostic (it advances by two per callback on the tested beta); `native_steps` records the controller's own sequence.

The [September 13 measurements](../../docs/compatibility/xplane-12.4.4-b1/stutters-and-cache-20260913/README.md) retain twelve passing landings and a separate four-load cache-capacity comparison. The flag removed the observed >50 ms wall intervals, and 10 GB reduced the measured scene-loading interval by about 17% relative to 5 GB. The report documents the profile, sample sizes and limits.

`render_frame_period_s` is X-Plane's smoothed render-period dataref, and `gpu_frame_time_s_approx` is the SDK's explicitly approximate GPU estimate. Neither substitutes for raw wall intervals. Keep average FPS, tail percentiles and counts above a stated interval threshold separate. A 50 ms simulator step does not establish a 50 ms wall-clock pause.

For reversible 12.4.4 stutter comparisons, use `-NoDefragment` to pass `--gfx_no_defragment` and `-TextureCacheGB 0` through `10` to select disk cache capacity. Omitting the cache parameter preserves the saved preference. Each fresh session records these selections in `session.json`, and recovery restores the original complete preference snapshot. These switches do not change the standard automated scenery or graphics profile. For example:

```powershell
.\Run-XPlaneTest.ps1 -Name XPT_stutter_flag_cache5 -Config .\configs\smoke.json -NoDefragment -TextureCacheGB 5 -IsolateGlobalPlugin TelemFFB-XPP
```

Use the same configuration, binaries and optional-plugin isolation on both sides of a comparison, disable intentional disconnect probes for performance measurements, and verify cache capacity and launch arguments in the retained evidence. Repeated flights share an evolving disk cache; toggling capacity is not a controlled cold-cache experiment.

- `resolved-config.json`: one fully resolved campaign configuration.
- `cards/<name>/effective-config.json`: exactly the native and setup settings for that flight.
- `native-effective.ini`: the plugin’s parsed configuration, read back and compared before flight.
- `startup-resume.json`: initial pause readback and count of menu-recovery attempts; zero means ordinary resume succeeded.
- `trace.csv`: coherent native-frame telemetry, phase transitions, commands, contact latch and timing.
- `supervision.json`: polling observations and supervision-gap evidence, separate from flight truth.
- `native-terminal-safety.json`: paused state, controller authority, throttle and path override read back before Python cleanup.
- `assessment.json`: landing acceptance and measurement validity, with explicit reasons.
- `report.md`, `summary.json`, `charts/*.png` and `charts/*.svg`: repeated path, airspeed, pitch and physical-sink overlays with divergence times.

The report includes every attempt. It distinguishes a functioning harness from a landing that meets its precision limits. Native-frame pitch-rate measurements can reveal peaks missed by the older HTTP polling, so comparisons retain measurement-method labels. The previous SR20 campaign is overlaid when available; it is not pooled into native repeat statistics. Result schema v3 adds v8 guidance identification; schemas v2 and later require healthy attitude armed/active/release and axis-override readbacks on every recorded frame. The native runtime aborts immediately on lost attitude authority.

Rebuild a report without running X-Plane:

```powershell
.\.venv\Scripts\python.exe -m xpt.cli report --run '<run directory>' --baseline '<earlier campaign directory>'
```

## Development and verification

```powershell
.\scripts\Test-Harness.ps1
```

This checks strict configuration, native/Python protocol agreement, native entry gates and timing failures, live-status behavior, and comparison calculations. Rust tests replay 88,586 frozen C++ guidance frames across all seven winds, plus 12,000 complete attitude-loop frames covering all four modes and all eight release reasons. The historical guidance replay explicitly disables the new float correction; separate tests and actual simulator flights verify that behavior. Timing-boundary tests cover 50.25–75 ms frames missed by the frozen attitude fixture. Other checks cover entry/abort/roundout behavior, projection, drums, clipping and readbacks.

Failure probes exercise real installation preparation and recovery; run them only with X-Plane closed:

```powershell
.\Run-XPlaneTest.ps1 -Name XPT_prepare_failure -InjectFailure after_prepare
.\Run-XPlaneTest.ps1 -Name XPT_owner_death -InjectFailure owner_exit_after_prepare
.\Run-XPlaneTest.ps1 -Name XPT_launch_failure -InjectFailure after_launch
.\Run-XPlaneTest.ps1 -Name XPT_worker_failure -InjectFailure after_worker_launch
.\Run-XPlaneTest.ps1 -Name XPT_watchdog -Config .\configs\watchdog-probe.json
```

These intentionally return failure (the owner-death probe exits abruptly). Success means the expected error/abort is retained and `restoration.json` verifies recovery. The watchdog flight must show `supervisor_lost`; it is not performance evidence. Any native abort stops the matrix so the next attempt starts in a new clean session.

## Extension points

`../../crates/poweroff180/src/guidance.rs` contains the SDK-independent maneuver state machine. `../../plugins/poweroff180-controller/src/runtime.rs` owns X-Plane datarefs, the watchdog and frame logging. `xpt/adapter.py` owns aircraft readiness and paused setup. `../../crates/poweroff180/parameters.csv` defines every native parameter; Cargo and `xpt/config.py` both consume it. Python validates complete campaign cards. `xpt/analysis.py` and `xpt/report.py` assess and compare evidence. `scripts/Session-Common.ps1` and `Restore-Session.ps1` own installation transactions.

Native guidance writes ordinary bank/pitch targets, throttle, flaps and rollout controls; it does not set forces or airborne position. Setup uses the existing bounded paused air-start initialization and explicitly releases it before flight.

`../../crates/poweroff180/snapshot.csv` defines the ordered telemetry fields and native dataref sources. Cargo generates the Rust indexes and CSV header, and `xpt/protocol.py` reads the same schema. Both test suites check the frozen protocol v1 header. Campaign source manifests include this schema alongside the parameter schema.

## HUD video capture

Add `-RecordVideo` to a campaign command to record the maneuver from stabilized downwind through touchdown and initial rollout. This temporarily selects the unobstructed forward view, the native custom HUD, 1920-pixel native movie capture at 30 fps, and audible simulator sound. Original preferences, including VR, are restored with the session.

The temporary `XPTVideoHUD` v5 helper draws the custom instrument layout inside X-Plane. Its shallow magenta command bars, faceted yellow aircraft symbol, continuous bank arc and solid pitch marks follow the supplied G1000 reference. Its airspeed/altitude tapes, rolling digits, speed bands, selected bugs, tapered VSI and heading-up GPS HSI follow Garmin pilot-guide illustrations. It includes camera-projected attitude and flight-path cues, engine/flap/control indications, live RNAV navigation and accumulated flight paths. Drawing only reads guidance. See [CUSTOM_HUD.md](CUSTOM_HUD.md) for display semantics and reproduction details.

Each card retains native AVI segments, WASAPI loopback audio, audio metadata and `capture.json` with measured recording times and errors. Final MP4 export must align the audio and video using those times and verify non-silent audio and complete decoding. Current lower-flare exports and verification records are in `Output/performance-tests/TORQUESIM_SR20_LOWER_FLARE_20260909`. Earlier HSI/tape recordings remain in `TORQUESIM_SR20_G1000_HSI_TAPES_20260909`. Earlier v4 command-bar exports remain in `TORQUESIM_SR20_G1000_MATCH_20260909`, and v3 exports remain in `TORQUESIM_SR20_NATIVE_CUSTOM_HUD_20260909`.


## Automated rendering and loading profile

By default, automated trials temporarily select 2D rendering with reduced object, vegetation, shadow and texture detail to avoid the observed memory failures during reload. The exact preference map is stored in each session manifest. Original preferences, including VR and graphics detail, are restored and hash-verified. The HUD remains native v5.

For rendering diagnosis, `-RenderingProfile User2D` changes only the saved VR-enable preference to 0; `-RenderingProfile User` retains the saved rendering preferences. `-KeepCustomScenery` retains the complete enabled scenery arrangement and preserves/restores the exact scenery index. The retained-scene path allows up to 600 seconds for startup position and first-resume readiness, with unchanged position tolerances and native flight gates. `-VisibleSimulator` shows the simulator window; the supervisor and recovery helpers remain hidden. `-OpenXR` preserves an OpenXR launch path when testing VR. Verify actual `sim/graphics/VR/enabled` readbacks before describing a run as VR; the launch argument alone is insufficient.

`-TextureResolution 1` through `5` optionally overrides texture detail for that session (internal `_tex_res` and its zero-based UI preference). Omit it to keep the selected rendering profile's value. This changes texture quality separately from the disk-cache capacity and is restored with the original preferences.

In Field mode, `-FlightModelsPerFrame 2` through `10` temporarily sets the existing `_fms_per_frame` preference. Omit this option for the saved setting. Record the value when comparing solver sensitivity. The harness restores the preference file with the rest of the session state.

The [September 14 follow-up](../../docs/compatibility/xplane-12.4.4-b1/stutter-followup-20260914/README.md) records the user's persistent xOrganizer/cache changes and detailed profiler captures. Keep window interaction and profiler-request times with the evidence: screen capture, focus changes and profile dumps can affect a timing study. A failed landing precision check remains a failed landing even when its continuous-control and timing evidence is valid.

The v3 SR20 adapter verifies the requested full-tank loading, tank-mass stability and 200 lb in each front seat. Its native mass guard is bound to the measured starting load, with the existing 3 lb drift limit. Wind is added to the initial velocity. Achieved airspeed is verified by the sustained native 100 KIAS airborne entry gate; held-path airspeed readbacks are not used as flight evidence. The nominal weight alone is not used as proof of loading; each card retains the actual weight and configuration readback.

## Rendering performance investigations

See [PERFORMANCE.md](PERFORMANCE.md) for short reusable-scene benchmarks, synchronized WPR/PresentMon capture, stutter markers and fresh-process flag/cache comparisons. The [tooling validation report](../../docs/compatibility/xplane-12.4.4-b1/performance-tooling-20260914/README.md) retains the overhead measurements, two landing regressions, four recovery probes and final flag comparison, including failed development attempts and limitations.

## Rust migration

Guidance, inner attitude control, and the HUD are Rust plugins in the parent workspace. Python performs paused setup, supervision, capture and analysis; PowerShell owns reversible installation transactions. [The migration report](../../docs/poweroff180/README.md) records tests and live evidence. Frozen C++ files are replay-test references only; no C++ controller binary is required or deployed.
