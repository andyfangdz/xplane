"""Prepare an isolated, non-operational forward-CG test package outside Aircraft."""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import shutil


ACF = "SR20_G6.acf"
PLUGIN = "plugins/SR20Field/64/win.xpl"
MANIFEST = "field-build.json"
AUDIT = "forward-fixture.json"
KEY = "acf/_fixed_ref/0,2"
ORIGIN = Decimal("139.5")
TARGET = Decimal("141.10")
MASSES = {"empty": 2184, "front": 400, "rear": 230, "fuel_left": 168, "fuel_right": 168}
GROSS = sum(MASSES.values())
ARMS = {"empty": "acf/_cgZ", "front": KEY, "rear": "acf/_fixed_ref/1,2",
        "fuel_left": "acf/_tank_xyz_full/0,2", "fuel_right": "acf/_tank_xyz_full/1,2"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def moments(data):
    required = set(ARMS.values()) | {"acf/_ICAO", "acf/_name", "acf/_m_max", "acf/_m_empty",
        "acf/_m_fuel_max_tot", "acf/_tank_xyz/0,2", "acf/_tank_xyz/1,2", "acf/_tank_rat/0", "acf/_tank_rat/1"}
    fields = {}
    for line in data.splitlines():
        parts = line.split(maxsplit=2)
        if len(parts) < 3 or parts[0] != b"P":
            continue
        key = parts[1].decode("ascii")
        if key in required:
            if key in fields:
                raise ValueError(f"Duplicate ACF key {key}")
            fields[key] = parts[2].strip().decode("ascii")
    if (required != fields.keys() or fields["acf/_ICAO"] != "SR20"
            or fields["acf/_name"] != "Cirrus SR20 G6 Field Edition"):
        raise ValueError("Missing fields or wrong aircraft")
    for key, expected in {"acf/_m_max": GROSS, "acf/_m_empty": MASSES["empty"],
                          "acf/_m_fuel_max_tot": 336, "acf/_tank_rat/0": .5, "acf/_tank_rat/1": .5}.items():
        if Decimal(fields[key]) != expected:
            raise ValueError(f"Unexpected mass or tank split at {key}")
    for i in (0, 1):
        if fields[f"acf/_tank_xyz/{i},2"] != fields[f"acf/_tank_xyz_full/{i},2"]:
            raise ValueError("Unexpected fuel arm variation")
    arms = {name: ORIGIN + 12 * Decimal(fields[key]) for name, key in ARMS.items()}
    moment = sum(MASSES[k] * arms[k] for k in MASSES)
    return dict(front_z_ft=fields[KEY], arms_in=arms, moment_lb_in=moment, fs_in=moment / GROSS)


def prepare(data):
    before = moments(data)
    arms = before["arms_in"]
    for name, fs in zip(MASSES, ("141.68", "143.5", "180", "154.9", "154.9")):
        if abs(arms[name] - Decimal(fs)) > Decimal(".000001"):
            raise ValueError(f"Unexpected original {name} arm")
    # Solve the required moment using the serialized ACF arms. Only the forward
    # station's longitudinal coordinate changes. Keep Plane Maker's precision.
    other = sum(MASSES[k] * arms[k] for k in MASSES if k != "front")
    front = (GROSS * TARGET - other) / MASSES["front"]
    z = (front - ORIGIN) / 12
    prefix = f"P {KEY} ".encode()
    old = prefix + before["front_z_ft"].encode()
    new = prefix + f"{z:.9f}".encode()
    if data.count(old) != 1 or old not in data.splitlines():
        raise ValueError("Unexpected front station record")
    return data.replace(old, new, 1)


def verify_arm(original, fixture):
    before = moments(original)
    after = moments(fixture)
    if abs(after["fs_in"] - TARGET) > Decimal(".00000001"):
        raise ValueError("Forward limit missed")
    old, new = original.splitlines(keepends=True), fixture.splitlines(keepends=True)
    changed = [i for i, (a, b) in enumerate(zip(old, new)) if a != b]
    if len(old) != len(new) or len(changed) != 1 or fixture != prepare(original):
        raise ValueError("Unexpected ACF difference")
    return dict(property=KEY, line=changed[0] + 1, origin_fs_in=ORIGIN, target_fs_in=TARGET,
                mass_lb=MASSES, total_lb=GROSS, before=before, after=after,
                original_sha256=sha256(original).hexdigest(), fixture_sha256=sha256(fixture).hexdigest())


def build(source, out):
    source, out = source.resolve(strict=True), out.resolve()
    if (out.is_relative_to(source) or
            any(p.casefold() == "aircraft" for path in (source, out) for p in path.parts)):
        raise ValueError("Use separate scratch locations outside Aircraft")
    manifest = source / MANIFEST
    if manifest.resolve() != manifest:
        raise ValueError("Linked build manifest")
    manifest_hash = digest(manifest)
    build_info = json.loads(manifest.read_bytes())
    files = build_info["files"]
    if build_info["baseline"] is not False or not {ACF, PLUGIN} <= files.keys() or MANIFEST in files:
        raise ValueError("Requires a complete Field Edition build")
    files[MANIFEST] = manifest_hash
    for name, expected in files.items():
        path = source / name
        if (Path(name).anchor or ".." in Path(name).parts or ":" in name or
                path.resolve() != path or not path.is_relative_to(source) or digest(path) != expected):
            raise ValueError(f"Unsafe path or original hash mismatch for {name}")
    original = (source / ACF).read_bytes()
    modified = prepare(original)
    out.mkdir(parents=True, exist_ok=False)
    stage = out / "stage"
    for name in files:
        dest = stage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as output:
            if name == ACF:
                output.write(modified)
            else:
                with (source / name).open("rb") as input_file:
                    shutil.copyfileobj(input_file, output)
    audit = verify_arm((source / ACF).read_bytes(), (stage / ACF).read_bytes())
    hashes = {p.relative_to(stage).as_posix(): digest(p) for p in stage.rglob("*") if p.is_file()}
    if hashes != {**files, ACF: audit["fixture_sha256"]} or any(digest(source / k) != v for k, v in files.items()):
        raise ValueError("Discrepancy in on-disk verification")
    audit.update(diagnostic_only=True, source=str(source), source_manifest_sha256=manifest_hash,
                 tool_sha256=digest(Path(__file__)), stage_sha256=hashes)
    with (out / AUDIT).open("x", encoding="utf8") as report:
        json.dump(audit, report, indent=2, default=str)
    return audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Original staged Field Edition build")
    parser.add_argument("out", type=Path, help="New scratch directory for the duplicate and audit")
    args = parser.parse_args()
    record = build(args.source, args.out)
    print(f"Diagnostic fixture only. FS {record['after']['fs_in']} at {record['total_lb']} lb")
    print(f"ACF SHA-256 {record['fixture_sha256']}\nAudit {args.out / AUDIT}")
