"""Run the built plugin through scripted scenarios in the headless xphost host.

Each `headless_<area>.py` beside this file has a `scenarios(host)` function
that calls `host.run(name, script, ...)`. The real win.xpl is loaded against a
synthetic aircraft: no simulator, no flight model, no picture. A scenario
proves what the plugin does with the inputs it is given, for example which
failure flag a breaker sets or which message a fuel quantity raises. Engine
response, performance and the look of a display need X-Plane.

    python tools/sr20g6/tests/headless.py build/sr20g6/win.xpl --out tmp/headless

In scripts `@name` is the plugin dataref or command `sr20g6/field/name`. The
script language is described in tools/xphost/README.md.
"""
import argparse
import importlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PLUGIN = ROOT / "plugins/sr20g6-field/src"
XPHOST = ROOT / "tools/xphost/build/xphost.exe"
ACF = "SR20_G6.acf"
CONDITION = "1 110 52 5.8 0.9 0.5\n"
FONT = "ProFontWindows.ttf"
# The aircraft's own controls, which its Lua script makes in the simulator.
AIRCRAFT = ("laminar/sr22/alt_air_pull", "laminar/sr22/climate_fan_speed", "laminar/sr22/temp_control")

# A cruise-like running aircraft with healthy electrics. Nothing here answers
# the plugin: a value stays where the seed or the script puts it.
SEEDS = {
    "aircraft2/engine/engine_friction_ratio": ("float", 1.0),
    "aircraft/electrical/battery_watt_hr_max": ("float", 240),
    "cockpit/electrical/battery_charge_watt_hr": ("float_array", [240, 240]),
    "cockpit2/electrical/bus_volts": ("float_array", [28, 28.75, 28]),
    "cockpit2/electrical/bus_load_amps": ("float_array", [4, 32, 7]),
    "cockpit2/electrical/plugin_bus_load_amps": ("float_array", [0, 0, 0, 0, 0, 0]),
    "cockpit2/electrical/battery_on": ("int_array", [1, 1]),
    "cockpit2/electrical/generator_on": ("int_array", [1, 1]),
    "cockpit2/switches/avionics_power_on": ("int", 1),
    "cockpit2/electrical/battery_amps": ("float_array", [0, 0]),
    "cockpit2/electrical/generator_amps": ("float_array", [4, 32]),
    "cockpit2/fuel/fuel_totalizer_init_kg": ("float", 76),
    "cockpit2/fuel/fuel_tank_selector": ("int", 1),
    "aircraft/view/acf_ICAO": ("bytes", "SR20"),
    "aircraft2/engine/max_power_limited_watts": ("float", 160325),
    "aircraft/prop/acf_min_pitch": ("float_array", [6.5]),
    "aircraft/prop/acf_max_pitch": ("float_array", [23.1]),
    "aircraft/overflow/acf_stall_warn_alpha": ("float", 11),
    **{f"aircraft/overflow/SFC_best_{curve}_{level}_recip": ("float", 8e-8)
       for curve in ("pwr", "eco") for level in ("lo", "hi")},
    "flightmodel/engine/ENGN_running": ("int_array", [1]),
    "flightmodel/engine/ENGN_tacrad": ("float_array", [261.7994]),
    "flightmodel2/engines/prop_pitch_deg": ("float_array", [16]),
    "flightmodel/engine/ENGN_MPR": ("float_array", [22.3]),
    "flightmodel/engine/ENGN_thro": ("float_array", [.80]),
    "flightmodel/engine/ENGN_mixt": ("float_array", [.80]),
    "flightmodel/engine/ENGN_oil_temp_c": ("float_array", [190]),
    "flightmodel/engine/ENGN_oil_press_psi": ("float_array", [75]),
    "cockpit2/engine/actuators/ignition_key": ("int_array", [3]),
    "flightmodel/engine/ENGN_FF_": ("float_array", [.00831586]),
    "flightmodel2/position/pressure_altitude": ("double", 6000),
    "weather/aircraft/temperature_ambient_deg_c": ("float", 3.12),
    "weather/aircraft/barometer_current_pas": ("float", 101325),
    "weather/aircraft/speed_sound_ms": ("float", 340.294),
    "flightmodel/position/true_airspeed": ("float", 34.982222),
    "cockpit2/engine/indicators/power_watts": ("float_array", [105814]),
    "cockpit2/engine/indicators/CHT_CYL_deg_cel": ("float_array", [150, 151, 152, 153, 154, 155]),
    "cockpit2/engine/indicators/EGT_CYL_deg_cel": ("float_array", [600, 601, 602, 603, 604, 605]),
    "flightmodel2/engines/CHT_CYL_cel": ("float_array", [180, 185, 180, 190]),
    "flightmodel2/engines/EGT_CYL_cel": ("float_array", [740, 750, 730, 740]),
    "flightmodel/weight/m_total": ("float", 1179.35),
    "flightmodel/weight/m_fuel": ("float_array", [49, 49]),
}


def sim_names():
    """Every complete `sim/...` name in the plugin's own sources."""
    names = set()
    for source in PLUGIN.rglob("*.rs"):
        if source.name != "tests.rs":
            names.update(re.findall(r'"(sim/[A-Za-z0-9_/]+[A-Za-z0-9_])"', source.read_text(encoding="utf8")))
    return names


def catalog_rows(path):
    rows = path.read_text(encoding="utf8", errors="replace").splitlines()
    return {row.split()[0]: row for row in rows if row.startswith("sim/")}


class Result:
    """One finished scenario: its output folder, exit code and console text."""

    def __init__(self, name, folder, code, text):
        self.name, self.folder, self.code, self.text = name, folder, code, text
        self.errors = []

    def need(self, ok, what):
        """An assertion on captures or traces, after the script has run."""
        if not ok:
            self.errors.append(what)

    def surfaces(self, capture):
        """The surfaces of a `draw <capture>` instruction."""
        frame = json.loads((self.folder / capture).read_text(encoding="utf8"))
        self.need(not frame["errors"], f"{capture}: {frame['errors']}")
        return frame["surfaces"]

    def texts(self, capture, device=None):
        """Every string drawn in a capture, in order; `device` narrows it.

        Closely set lettering is drawn a character at a time on one baseline
        and comes back as the string it spells.
        """
        out, run = [], None
        for s in self.surfaces(capture):
            if device is not None and str(s.get("device")) != str(device):
                continue
            for c in s["commands"]:
                if c["op"] != "text":
                    continue
                text, (x, y) = c["args"]["text"], c["args"]["anchor"]
                if len(text) == 1 and run and run[1] == y and 0 < x - run[0] < 25:
                    # CAS uses the 11-texel strike at 9–10 texel pitch.
                    # A fitted word break can be just 13 texels between
                    # glyph origins after rounding. Keep the old cutoff
                    # for other gauges and larger lettering.
                    fitted = c["args"].get("spacing") == 11 and run[0] >= 880
                    word = x - run[0] > (12 if fitted else 15)
                    out[-1] += (" " if word else "") + text
                else:
                    out.append(text)
                run = (x, y) if len(text) == 1 else None
        return out

    def trace(self, name):
        """Rows of a `trace <name>` file: simulated time, then the values."""
        rows = (self.folder / name).read_text(encoding="utf8").splitlines()
        return [[float(v) if v else None for v in row.split("\t")] for row in rows
                if re.match(r"-?\d", row)]


class Host:
    def __init__(self, binary, xplane, out):
        self.out = out.resolve()
        self.out.mkdir(parents=True)
        self.pkg = self.out / "pkg"
        self.binary = self.pkg / "plugins/SR20Field/64/win.xpl"
        self.binary.parent.mkdir(parents=True)
        shutil.copyfile(binary, self.binary)
        self.condition = self.binary.parents[1] / "condition-v1.txt"
        self.font = xplane / "Resources/fonts" / FONT
        plugins = xplane / "Resources/plugins"
        datarefs, commands = catalog_rows(plugins / "DataRefs.txt"), catalog_rows(plugins / "Commands.txt")
        names = sim_names()
        # Names the simulator lists nowhere: a misspelling, or an undocumented
        # dataref that the plugin must treat as optional.
        self.unlisted = sorted(names - set(datarefs) - set(commands))
        self.datarefs = self.out / "datarefs.txt"
        # XPLM exposes the [16][12] cylinder arrays as 192 contiguous floats.
        rows = [datarefs[n].replace("float[16][12]", "float[192]") for n in sorted(names & set(datarefs))]
        rows += [f"{n}\tfloat\ty\tratio\tthe aircraft's own" for n in AIRCRAFT]
        self.datarefs.write_text("\n".join(rows) + "\n", encoding="utf8", newline="\n")
        self.commands = self.out / "commands.txt"
        self.commands.write_text("\n".join(commands.values()) + "\n", encoding="utf8", newline="\n")
        self.results = []

    def run(self, name, script, seeds=None, condition=CONDITION, acf=ACF, dt=None, timeout=60, clock="fast"):
        """Run one script on a fresh host. `seeds` override or extend SEEDS
        (names without the leading `sim/`); `condition` is the plugin's saved
        state, or None to keep what the previous scenario left. The display
        pages repaint on wall time, so a script that reads text drawn after a
        change needs clock="real", where a second of `wait` takes a second."""
        folder = self.out / name
        (folder / "xplane/Resources/fonts").mkdir(parents=True)
        if self.font.is_file():
            shutil.copyfile(self.font, folder / "xplane/Resources/fonts" / FONT)
        if condition is not None:
            self.condition.write_text(condition, newline="\n")
        (self.pkg / acf).touch()
        values = {**SEEDS, **(seeds or {})}
        profile = folder / "profile.json"
        profile.write_text(json.dumps(dict(
            schema_version=1, name="sr20g6", description="Synthetic SR20", parked_height_m=1.0,
            engine_count=0, datarefs={"sim/" + k: dict(type=t, value=v) for k, (t, v) in values.items()})))
        path = folder / "script.xps"
        path.write_text(script.replace("@", "sr20g6/field/"), newline="\n")
        command = [XPHOST, "--pkg", self.pkg, "--acf", acf, "--xpl", self.binary,
                   "--datarefs", self.datarefs, "--commands", self.commands, "--profile", profile,
                   "--clock", clock, "--script", path, "--out", folder]
        if dt:
            command += ["--dt", str(dt)]
        begun = time.monotonic()
        try:
            done = subprocess.run(command, capture_output=True, timeout=timeout,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            code, text = done.returncode, (done.stdout + done.stderr).decode("utf8", "replace")
        except subprocess.TimeoutExpired:
            code, text = -1, f"no answer in {timeout} s"
        (folder / "console.txt").write_text(text, encoding="utf8", newline="\n")
        result = Result(name, folder, code, text)
        result.seconds = round(time.monotonic() - begun, 1)
        if code:
            result.errors.append(f"exit {code}")
            result.errors += [line.strip() for line in text.splitlines()
                              if re.search(r"FAIL|fault|error|invalid|missing", line)][:20]
        self.results.append(result)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary", type=Path, help="the built win.xpl")
    parser.add_argument("areas", nargs="*", help="areas to run (default: every headless_<area>.py)")
    parser.add_argument("--out", type=Path, required=True, help="a new folder for logs and captures")
    parser.add_argument("--xplane", type=Path, default=Path("D:/X-Plane 12"), help="for the dataref and command lists")
    args = parser.parse_args()
    if not XPHOST.is_file():
        parser.error("build the host first: tools/xphost/build.ps1")
    sys.path.insert(0, str(HERE))
    known = sorted(p.stem.removeprefix("headless_") for p in HERE.glob("headless_*.py"))
    unknown = sorted(set(args.areas) - set(known))
    if unknown:
        parser.error(f"unknown areas {unknown}; there are {known}")
    host = Host(args.binary, args.xplane, args.out)
    failed, report = 0, []
    for area in args.areas or known:
        first = len(host.results)
        try:
            importlib.import_module("headless_" + area).scenarios(host)
            crash = None
        except Exception as exc:  # one area's mistake must not hide the others
            crash = repr(exc)
        for r in host.results[first:]:
            failed += bool(r.errors)
            report.append(dict(area=area, scenario=r.name, errors=r.errors, seconds=r.seconds))
            print(f"{'FAIL' if r.errors else 'pass'}  {area}/{r.name}  {r.seconds} s")
            for error in r.errors:
                print("      ", error)
        if crash:
            failed += 1
            report.append(dict(area=area, scenario=None, errors=[crash]))
            print(f"FAIL  {area}: {crash}")
    (host.out / "results.json").write_text(json.dumps(
        dict(binary=str(args.binary), unlisted=host.unlisted, scenarios=report), indent=1), newline="\n")
    print(f"{len(report) - failed} passed, {failed} failed; not in the simulator's lists: {host.unlisted}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
