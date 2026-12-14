"""Offline VPforce TelemFFB v3 profile for one SR20 G6. No hardware API."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET


AIRCRAFT = "Cirrus SR20 G6 Field Edition"
MODEL = f"^{AIRCRAFT}$"
PROFILE = "Field Edition spring trim"
ROOT = "TelemFFB_v3"
PITCH_UP = 17 / 25
PITCH_DOWN = 10.5 / 15
ROLL = 6 / 12.5


def pitch_offset(trim):
    t = trim * (PITCH_UP if trim >= 0 else PITCH_DOWN)
    return t / (1 + abs(t))


def settings():
    # Single speed-independent mechanical curve. There are no flown speed
    # labels because this is a surface-neutrality model, not a flight sweep.
    points = [{"t": i / 50, "offs": round(pitch_offset(i / 50), 7)}
              for i in range(-50, 51)]
    # X gets only one linear gain. Equalize worst positive and negative
    # neutral-surface errors across the full trim range (see forces.md).
    x_gain = ROLL / (1 + 2 * (math.sqrt(2) - 1) * ROLL)
    return {
        "type": "PropellerAircraft",
        "spring_mode": "CENTER",
        "trim_following": "true",
        "joystick_trim_follow_gain_physical_x": f"{x_gain:.7f}",
        "joystick_trim_follow_gain_virtual_x": "0.0",
        "joystick_trim_follow_use_curve_y": "true",
        "joystick_trim_follow_curve_y": json.dumps(
            {"curves": [{"t0": 0.0, "points": points}]}, separators=(",", ":")),
        "joystick_trim_follow_curve_gain_y": "1.0",
        "joystick_trim_follow_stick_position": "Follows Trim",
    }


def check_acf(path):
    values = {}
    for line in path.read_text(encoding="latin-1").splitlines():
        if line.startswith("P acf/_") and len(parts := line.split(maxsplit=2)) == 3:
            values[parts[1][5:]] = parts[2]
    if path.name != "SR20_G6.acf" or values.get("name") != AIRCRAFT or values.get("ICAO") != "SR20":
        raise ValueError("Expected the SR20 G6 Field Edition ACF")
    for key, expected in {
        "ptch_acft_trim_mode": 1, "roll_acft_trim_mode": 1,
        "ptch_acft_up_trim_rat": PITCH_UP, "ptch_acft_dn_trim_rat": PITCH_DOWN,
        "roll_acft_lf_trim_rat": ROLL, "roll_acft_rt_trim_rat": ROLL,
        "elev1_up": 25, "elev1_dn": 15, "ailn1_up": 12.5, "ailn1_dn": 12.5,
    }.items():
        if not math.isclose(float(values[key]), expected, abs_tol=1e-6):
            raise ValueError(f"Control geometry has changed. Review {key} before installation.")


def entries():
    def node(tag, **items):
        element = ET.Element(tag)
        for key, value in items.items():
            ET.SubElement(element, key).text = value
        return element

    yield node("profileMappings", model=MODEL, sim="XPLANE", cls="PropellerAircraft",
               active_profile=PROFILE)
    for name, value in settings().items():
        yield node("models", name=name, model=MODEL, value=value, sim="XPLANE",
                   device="any" if name == "type" else "joystick", profile=PROFILE)


def installed(data):
    root = ET.fromstring(data)
    if root.tag != ROOT:
        raise ValueError("Expected TelemFFB v3 XML")
    target = [e for e in root if e.findtext("model") == MODEL and e.findtext("sim") == "XPLANE"]
    if not target:
        return False
    def signature(elements):
        return sorted((e.tag, sorted((x.tag, x.text) for x in e)) for e in elements)
    if signature(target) != signature(entries()):
        raise ValueError("Conflicting or edited exact profile. No changes made.")
    return True


def patched(data):
    if installed(data):
        return data
    # Preserve existing bytes, including comments, encoding, attributes, and
    # any settings from newer applications. Validate before and after splicing.
    i = data.rindex(f"</{ROOT}>".encode())
    eol = b"\r\n" if b"\r\n" in data else b"\n"
    block = b"".join(b" " + ET.tostring(e) + eol for e in entries())
    new = data[:i] + block + data[i:]
    if not installed(new):
        raise ValueError("Could not validate generated profile")
    return new


def digest(data):
    return hashlib.sha256(data).hexdigest()


def replace(path, before, after):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(after)
    try:
        if path.read_bytes() != before:
            raise RuntimeError("Settings changed during preparation")
        os.replace(temp, path)
        if path.read_bytes() != after:
            raise RuntimeError("Unexpected settings after replacement. Keep the backup.")
    finally:
        temp.unlink(missing_ok=True)


def install(path):
    original = path.read_bytes()
    changed = patched(original)
    if changed == original:
        return None
    backup = path.with_name(f"{path.name}.sr20g6-{digest(original)}.bak")
    if not backup.exists():
        with backup.open("xb") as f:
            f.write(original)
    if backup.read_bytes() != original:
        raise ValueError("Backup verification failed")
    replace(path, original, changed)
    return backup


def restore(path, backup):
    original = backup.read_bytes()
    current = path.read_bytes()
    if backup.name != f"{path.name}.sr20g6-{digest(original)}.bak" or patched(original) != current:
        raise ValueError("Backup mismatch or later edits. Remove only the exact profile in Profile Manager.")
    replace(path, current, original)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "install", "verify", "restore"))
    parser.add_argument("--acf", type=Path)
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    path = args.config or Path(os.environ["LOCALAPPDATA"]) / "VPForce-TelemFFB/userconfig_v3.xml"
    if args.action in ("install", "restore"):
        # Source builds of TelemFFB run under Python.
        query = r"""$ErrorActionPreference='Stop'
        Get-CimInstance Win32_Process | Where-Object {
            $_.Name -match '^(TelemFFB.*|X-Plane)\.exe$' -or
            ($_.ProcessId -ne OWNER_PID -and $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -match 'TelemFFB')
        } | ForEach-Object Name""".replace("OWNER_PID", str(os.getpid()))
        if subprocess.check_output(["pwsh", "-NoProfile", "-Command", query]).strip():
            raise RuntimeError("Close X-Plane and TelemFFB before changing profiles")
    if args.action == "restore":
        if not args.backup:
            parser.error("restore requires --backup")
        restore(path, args.backup)
    else:
        if args.action == "install" and not args.acf:
            parser.error("install requires --acf")
        if args.acf:
            check_acf(args.acf)
        if args.action == "install":
            backup = install(path)
            if backup:
                print(f"Verified backup {backup}")
        if args.action == "check":
            print(f"Proposed SHA-256 {digest(patched(path.read_bytes()))}")
        elif not installed(path.read_bytes()):
            raise ValueError("Field Edition profile absent")
    print(f"{args.action} succeeded. Current SHA-256 {digest(path.read_bytes())}")


if __name__ == "__main__":
    main()
