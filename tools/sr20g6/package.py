"""Build a local aircraft from a known Laminar donor, with no vendor files in git."""
import argparse
import hashlib
import json
from pathlib import Path
import posixpath
import re
import shutil

import airframe

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# The plugin and its models, recorded with the tools in the build manifest.
CRATES = ("crates/sr20g6-core", "crates/sr20g6-ui", "crates/xplane-g1000", "plugins/sr20g6-field")
NAME = "SR20 G6 Field Edition"
ACF = "SR20_G6.acf"
PLUGIN = Path("plugins/SR20Field/64/win.xpl")
DONOR_HASH = "31093ea62ab7276135b71bc2c539a55da9f814401b89752ee7b1f9f1667e08c1"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def anchor_seats(vr, original):
    """Keep the donor's seats fixed in its cabin as the empty CG changes.

    Plane Maker stores CG coordinates in ft. VRCONFIG uses metres and
    defaults to an origin at the aircraft's default CG.
    """
    if vr.splitlines()[:3] != ["A", "1100", "VRCONFIG"] or "REF_POINT_ACF" in vr:
        raise ValueError("Unexpected donor VR reference")
    if vr.count("BEGIN_TELEPORT_HOTSPOT SITTING") != 4 or vr.count("PRESET_XYZ") != 4:
        raise ValueError("Expected four seat hotspots")
    def coordinate(axis):
        value, = re.findall(rb"^P acf/_cg" + axis + rb" ([-+.0-9]+)\r?$", original, re.MULTILINE)
        return float(value) * .3048

    lines = vr.splitlines(keepends=True)
    boxes = [i for i, row in enumerate(lines) if row.lstrip().startswith("AABB ")]
    if len(boxes) != 4:
        raise ValueError("Missing seat bounds")
    for i in boxes:
        # Two stock boxes have commas after some of the numbers.
        lines[i] = re.sub(r"(?<=\d),(?=\s)", "", lines[i])
        lo_x, lo_y, lo_z, hi_x, hi_y, hi_z = map(float, lines[i].split()[1:])
        if not (lo_x < hi_x and lo_y < hi_y and lo_z < hi_z):
            raise ValueError("Invalid seat bounds")
    lines.insert(3, f"REF_POINT_ACF {coordinate(b'Y'):.6f} {coordinate(b'Z'):.6f}\n")
    return "".join(lines)


def installed_guide(doc):
    """Keep the installed manual self-contained when build tools stay in the repository."""
    def source(match):
        name, target = match.groups()
        if not target or ":" in target or target.startswith("//"):
            return match.group(0)
        target = posixpath.normpath(target)
        if target.startswith("poh/") or ("/" not in target and target.endswith(".md")):
            return match.group(0)
        location = posixpath.normpath(posixpath.join("tools/sr20g6", target))
        return f"{name} (see `{location}` in the repository)"

    # A Markdown label may wrap. Preserve links to manuals and the web,
    # but convert source references even if the label spans two lines.
    return re.sub(r"\[([^\[\]\n]+(?:\n[^\[\]\n]+)*)\]\(([^#)\n]*)(?:#[^)\n]*)?\)",
                  source, doc.read_text(encoding="utf8"))


# The stock engine and propeller events. The plugin plays its own sound in
# their place and publishes 1 here while it does.
ENGINE_EVENTS = ("engine", "engine_int", "load", "starter", "starter_int", "start_int", "shutdown")
SOUND_ACTIVE = "sr20g6/field/sound_active"


def hand_over_engine(snd):
    """Silence the stock engine events while the plugin's own sound plays.

    Every other event stays as the donor has it. A sustained event also has
    to stop when the plugin takes over, so it ends with its start conditions.
    """
    lines, found = [], []
    event = None
    for line in snd.splitlines(keepends=True):
        words = line.split()
        if words[:1] == ["BEGIN_SOUND_ATTACHMENT"]:
            event = None
        elif words[:1] == ["EVENT_NAME"]:
            folder, _, name = words[1].rpartition("/")
            event = name if folder == "/sr22/engines" and name in ENGINE_EVENTS else None
            found += [event] if event else []
        elif event in ("engine", "engine_int") and words[:1] == ["EVENT_END_COND"]:
            line = line.replace(" ".join(words), "EVENT_AUTO_END_FROM_START_COND")
        lines.append(line)
        if event and words[:1] == ["EVENT_START_COND"]:
            lines.append(line.replace(" ".join(words[1:]), f"{SOUND_ACTIVE} == 0"))
            event = event if event in ("engine", "engine_int") else None
    if sorted(found) != sorted(ENGINE_EVENTS):
        raise ValueError(f"Unexpected engine events in the donor sound file: {found}")
    return "".join(lines)


def stock_files():
    yield "Cirrus SR22.acf", ACF
    for suffix in ("_vrconfig.txt", "_icon11.png", "_icon11_thumb.png"):
        yield "Cirrus SR22" + suffix, "SR20_G6" + suffix
    yield "fmod/Cirrus SR22.snd", "fmod/SR20_G6.snd"
    for name in (
        "SR22_cockpit.obj", "fmod/GUIDS.txt", "fmod/Master Bank.bank",
        "plugins/xlua/init.lua", "plugins/xlua/win_x64/xlua.xpl",
        "plugins/xlua/scripts/SR22.systems/SR22.systems.lua",
    ):
        yield name, name


def duplicate(xp, dest):
    donor = xp / "Aircraft/Laminar Research/Cirrus SR22"
    if digest(donor / "Cirrus SR22.acf") != DONOR_HASH:
        raise ValueError("Unrecognized SR22 donor. Verify this X-Plane build before converting.")
    if dest.is_relative_to((xp / "Aircraft").resolve()):
        raise ValueError("Stage outside Aircraft so incomplete packages cannot be scanned.")
    dest.mkdir(parents=True, exist_ok=False)
    files = dict(stock_files())
    for folder, extensions in (("objects", (".png", ".obj")), ("cockpit_3d", (".png", ""))):
        for src in (donor / folder).rglob("*"):
            if src.is_file() and src.suffix.lower() in extensions:
                rel = src.relative_to(donor).as_posix()
                if "efm" not in rel.lower() and not src.name.startswith("."):
                    files[rel] = rel
    inputs = {}
    for src, target in files.items():
        source = donor / src
        if not source.resolve().is_relative_to(donor.resolve()):
            raise ValueError(f"External source link: {src}")
        path = dest / target
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, path)
        inputs[src] = digest(path)
    return inputs


def identity(file):
    new = {
        "acf/_name": "Cirrus SR20 G6 Field Edition",
        "acf/_ICAO": "SR20",
        "acf/_descrip": "SR20 G6 | 215 hp IO-390 | 56 US gal usable | Plugins > SR20 G6 for condition and POH references. Simulation only.",
        "acf/_studio": "Field Edition (local SR22 conversion)",
    }
    rows = file.read_bytes().splitlines(keepends=True)
    for i, row in enumerate(rows):
        parts = row.split(maxsplit=2)
        if len(parts) > 1 and parts[0] == b"P":
            key = parts[1].decode("ascii")
            if key in new:
                eol = row[len(row.rstrip(b"\r\n")):]
                rows[i] = f"P {key} {new.pop(key)}".encode("ascii") + eol
    if new:
        raise ValueError(f"Donor lacks {list(new)}")
    file.write_bytes(b"".join(rows))


def verify(xp, path):
    assert list(path.rglob("*.acf")) == [path / ACF]
    assert not any("efm" in f.name.lower() for f in path.rglob("*"))
    for row in (path / ACF).read_bytes().splitlines():
        if b"/_v10_att_file_stl " in row or b"/_afl_file_" in row:
            cells = row.split(maxsplit=2)
            if len(cells) == 3:
                name = cells[2].decode("ascii").strip()
                directory = xp / "Airfoils" if name.endswith(".afl") else path / "objects"
                if not (directory / name).is_file() and not (path / "Airfoils" / name).is_file():
                    raise FileNotFoundError(name)
    for name in ("fmod/SR20_G6.snd", "plugins/xlua/win_x64/xlua.xpl", "SR20_G6_vrconfig.txt"):
        if not (path / name).is_file():
            raise FileNotFoundError(name)


def build(xp, path, plugin, baseline=False, gear_trial=airframe.DEFAULT_GEAR_TRIAL):
    import polars
    inputs = duplicate(xp, path)
    if not baseline:
        vr = path / "SR20_G6_vrconfig.txt"
        anchored = anchor_seats(vr.read_text(encoding="utf8"), (path / ACF).read_bytes())
        vr.write_text(anchored, encoding="utf8", newline="\n")
    identity(path / ACF)
    airframe.convert(path, gear_trial)
    library = polars.convert(xp, path, reduction=.075, advance_deg=.8)
    if not baseline:
        import avionics
        import cabin_details
        import caps
        import exterior_paint
        import geometry
        import inspection
        avionics.convert(path)
        caps.convert(path)
        cabin_details.convert(path)
        geometry.convert(path)
        inspection.convert(path)
        exterior_paint.convert(path)
        snd = path / "fmod/SR20_G6.snd"
        snd.write_bytes(hand_over_engine(snd.read_bytes().decode("utf8")).encode("utf8"))
        (path / PLUGIN).parent.mkdir(parents=True)
        shutil.copyfile(plugin, path / PLUGIN)
        for doc in HERE.glob("*.md"):
            (path / doc.name).write_text(installed_guide(doc), encoding="utf8", newline="\n")
        shutil.copytree(HERE / "poh", path / "poh", ignore=shutil.ignore_patterns("__pycache__"))
    verify(xp, path)
    outputs = {f.relative_to(path).as_posix(): digest(f) for f in path.rglob("*") if f.is_file()}
    code = {p.relative_to(HERE).as_posix(): digest(p) for p in HERE.rglob("*")
            if p.is_file() and p.suffix in {".py", ".ps1", ".csv", ".xps", ".lua", ".rs"}}
    code.update({p.relative_to(ROOT).as_posix(): digest(p) for crate in CRATES for p in (ROOT / crate).rglob("*")
                 if p.is_file() and p.suffix in {".rs", ".toml"}})
    manifest = dict(baseline=baseline, gear_trial=gear_trial, stock=inputs, library=library, files=outputs, source=code)
    (path / "field-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print(f"Verified {len(outputs)} files in {path}\nACF SHA-256 {outputs[ACF]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xp", type=Path)
    parser.add_argument("stage", type=Path, help="New folder outside Aircraft")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plugin", type=Path)
    mode.add_argument("--baseline", action="store_true", help="Physical ACF only for development trials")
    parser.add_argument("--gear-trial", choices=sorted(airframe.GEAR_TRIALS),
                        default=airframe.DEFAULT_GEAR_TRIAL,
                        help="Use a named main-gear configuration (default %(default)s). A reproduces 1.35.")
    args = parser.parse_args()
    build(args.xp.resolve(), args.stage.resolve(), args.plugin, args.baseline, args.gear_trial)
