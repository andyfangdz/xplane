"""Read-only comparison of a local 1.37G reference and an uninstrumented 1.38 trial.

No simulator access. This checks packaged bytes and the recorded source
identifiers. It does not inspect executable instructions or measure handling.
"""
import argparse
import hashlib
import json
from pathlib import Path

if __package__:
    from . import climate
else:
    import climate

MANIFEST = "field-build.json"
ACF = "SR20_G6.acf"
PLUGIN = "plugins/SR20Field/64/win.xpl"
REFERENCE = {ACF: "ed83e41e7de0c38b9374dbf49555da75bcfdf03272539dbf2a9df5c8de04aa54",
             PLUGIN: "9b966886e4a166a11d56b9054f32829845a88209f2e50c724a0dbf01bd84fbe6"}
STATE = {"TDSGTN.ini", "plugins/SR20Field/condition-v1.txt"}
PRODUCT = {ACF, PLUGIN, "SR20_G6_vrconfig.txt", "SR22_cockpit.obj", "objects/SR22_exterior.obj",
           "objects/SR22_int1.obj", "objects/SR22_int2.obj", "plugins/xlua/scripts/SR22.systems/SR22.systems.lua"}
INSTALLATION = "crates/sr20g6-core/src/installation.rs"
LOSS_PAIR = ("f70ff203a5a1dff9a7d0969c00726e42a2816f652908c76432bbf677b1f585d1",
             "33af5ba67eaacd441988e23202de1863cb27d18a5569c62463c5b02d859d457b")
DAMPER = "plugins/sr20g6-field/src/airframe/damper.rs"
REBOUND_PAIR = ("5e4156ec80a0c9245b847846e818cdc3dc668e18671c46386a6f2e95d6369a59",
                "6865195af4e5282bf9d0356c924cc889c4b6716a31f9f5ccc9174588b8609120")
RATE_PAIR = (REBOUND_PAIR[0], "3604fa586075f60758df41b22c176806daa1d06d98facfee21f28f903d30cdf2")
APPLIED_PAIR = (REBOUND_PAIR[0], "f68cc899a1f5346069aa515c39a810d1e4a00e9fe712fd847a4a3229562fb3a3")
FROZEN = (DAMPER, "plugins/sr20g6-field/src/airframe/mod.rs",
          "crates/sr20g6-core/src/braking.rs", INSTALLATION,
          "crates/sr20g6-core/src/flaps.rs")
EDITS = {"_elev_trim_time": (20., 10.), "_esys_amperage/rel_lites_land": (7.5, 4.),
         "_esys_amperage/rel_lites_nav": (3., 1.), "_esys_amperage/rel_lites_strobe": (3., 2.),
         "_auto_omega_idle": (2000., 2500.), "_auto_omega_open": (2500., 2675.),
         "_idle_rat/0": (1.326, 1.316), "_idle_rat/1": (1.326, 1.316)}
EARLY_EDITS = {k: v for k, v in EDITS.items() if not k.startswith("_idle_rat/")}


def acf_check(before, after, *, original_idle=False):
    """Require an exact match to a specified trial, including line endings."""
    edits = EARLY_EDITS if original_idle else EDITS
    expected = before
    for key, (old, new) in edits.items():
        prefix = f"P acf/{key} ".encode()
        original = prefix+f"{old:.9f}".encode()
        if expected.count(prefix) != 1 or expected.count(original) != 1:
            raise ValueError("Reference field missing or ambiguous: " + key)
        expected = expected.replace(original, prefix+f"{new:.9f}".encode())
    if after != expected:
        raise ValueError("Unexpected aircraft file difference")
    return edits


def inventory(root):
    root = root.resolve(strict=True)
    actual = {}
    for p in root.rglob("*"):
        if p.is_symlink() or getattr(p, "is_junction", lambda: False)() or p.resolve() != p:
            raise ValueError("Linked package entry")
        if p.is_file():
            actual[p.relative_to(root).as_posix()] = p
    manifest = json.loads(actual.pop(MANIFEST).read_bytes())
    state = sorted(STATE.intersection(actual))
    for name in state:
        del actual[name]
    if (manifest["baseline"] is not False or manifest["gear_trial"] != "K"
            or set(actual) != set(manifest["files"]) or not {ACF, PLUGIN} <= set(actual)):
        raise ValueError("Expected the ordinary K trial and its exact file inventory")
    for name, p in actual.items():
        with p.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != manifest["files"][name]:
                raise ValueError("File differs from the manifest: "+name)
    return manifest, state


def compare(reference, candidate, plugin_sha256=None, *, original_idle=False, extended_loss=False,
            rebound_y=False, rebound_z=False, rebound_u=False):
    a, first = inventory(reference)
    b, second = inventory(candidate)
    if any(a["files"][k] != v for k, v in REFERENCE.items()):
        raise ValueError("Expected 1.37G reference")
    if plugin_sha256 is not None and b["files"][PLUGIN] != plugin_sha256.lower():
        raise ValueError("Candidate plugin differs from the requested build")
    if any(a[k] != b[k] for k in ("stock", "library")) or set(a["files"]) != set(b["files"]):
        raise ValueError("Donor, library or file inventory changed")
    changed = {k for k, v in a["files"].items() if v != b["files"][k]}
    expected = PRODUCT.copy()
    if "climate.py" in b["source"]:
        if a["files"].get(climate.PATH) != climate.STOCK:
            raise ValueError("Expected stock ventilation indicator object")
        original = (reference/climate.PATH).read_text(encoding="latin1")
        if (candidate/climate.PATH).read_bytes() != climate.lights(original).encode("latin1"):
            raise ValueError("Unexpected ventilation indicator change")
        expected.add(climate.PATH)
    if {k for k in changed if not k.endswith(".md")} != expected:
        raise ValueError("Unexpected set of product changes")
    edits = acf_check((reference/ACF).read_bytes(), (candidate/ACF).read_bytes(),
                      original_idle=original_idle)
    changes = {}
    if extended_loss:
        if original_idle or plugin_sha256 is None:
            raise ValueError("Extended installation loss needs the specific plugin and revised idle")
        if tuple(m["source"].get(INSTALLATION) for m in (a, b)) != LOSS_PAIR:
            raise ValueError("Unrecognized installation loss pair")
        changes[INSTALLATION] = LOSS_PAIR
    if sum(map(bool, (rebound_y, rebound_z, rebound_u))) > 1:
        raise ValueError("Choose one rebound trial")
    if rebound_y or rebound_z or rebound_u:
        if not extended_loss:
            raise ValueError("Rebound trials need the extended installation loss check")
        pair = APPLIED_PAIR if rebound_u else RATE_PAIR if rebound_z else REBOUND_PAIR
        if tuple(m["source"].get(DAMPER) for m in (a, b)) != pair:
            raise ValueError("Unrecognized rebound pair")
        changes[DAMPER] = pair
    equal = tuple(name for name in FROZEN if name not in changes)
    for name in equal:
        if not a["source"].get(name) or a["source"][name] != b["source"].get(name):
            raise ValueError("Recorded source differs: "+name)
    return dict(files_per_build=len(a["files"]), product_changes=sorted(expected),
                acf_changes=edits, matching_sources=equal,
                changed_sources=changes,
                reference_state=first, trial_state=second,
                candidate={k: b["files"][k] for k in REFERENCE})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--plugin-sha256", help="Require the specific plugin from the validation record")
    parser.add_argument("--extended-loss", action="store_true",
                        help="Require the reviewed G to V installation loss change and a plugin hash")
    history = parser.add_mutually_exclusive_group()
    history.add_argument("--rebound-y", action="store_true",
                         help="Also require the reviewed G to Y rebound change")
    history.add_argument("--rebound-z", action="store_true",
                         help="Also require the reviewed G to Z rebound change")
    history.add_argument("--rebound-u", action="store_true",
                         help="Also require the reviewed G to U rebound change")
    parser.add_argument("--original-idle", action="store_true",
                        help="Require the original idle settings of 1.38A or 1.38B")
    args = parser.parse_args()
    try:
        result = compare(args.reference, args.candidate, args.plugin_sha256, original_idle=args.original_idle,
                         extended_loss=args.extended_loss, rebound_y=args.rebound_y, rebound_z=args.rebound_z,
                         rebound_u=args.rebound_u)
        print(json.dumps(result, indent=2))
    except (KeyError, OSError, ValueError, TypeError) as e:
        parser.error(str(e))
