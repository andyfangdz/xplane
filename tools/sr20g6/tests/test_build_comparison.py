"""Synthetic packages exercise identity and exact comparison without aircraft assets."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_comparison as review


def make(folder, candidate):
    files = {}
    for name in review.PRODUCT | {"manual.md", "common.txt"}:
        path = folder/name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = (name+str(candidate and name != "common.txt")).encode()
        if name == review.ACF:
            data = b"".join(f"P acf/{key} {pair[int(candidate)]:.9f}\r\n".encode()
                            for key, pair in review.EDITS.items())
        path.write_bytes(data)
        files[name] = sha256(data).hexdigest()
    manifest = dict(gear_trial="K", baseline=False, stock={"stock": "test"}, library={"lib": "asset"},
                    files=files, source=dict.fromkeys(review.FROZEN, "ref"))
    (folder/review.MANIFEST).write_text(json.dumps(manifest))
    return manifest


class BuildComparison(unittest.TestCase):
    def setUp(self):
        self.work = TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.a, self.b = (Path(self.work.name)/p for p in ("A", "B"))
        a = make(self.a, False)
        self.info = make(self.b, True)
        hashes = {k: a["files"][k] for k in (review.ACF, review.PLUGIN)}
        self.enterContext(patch.object(review, "REFERENCE", hashes))

    def test_exact_builds_and_saved_state(self):
        (self.b/"TDSGTN.ini").write_text("unchanged")
        result = review.compare(self.a, self.b)
        self.assertEqual(result["trial_state"], ["TDSGTN.ini"])
        self.assertEqual(result["product_changes"], sorted(review.PRODUCT))
        with self.assertRaisesRegex(ValueError, "requested build"):
            review.compare(self.a, self.b, "unknown")
        with self.assertRaisesRegex(ValueError, "1.37G"):
            review.compare(self.b, self.a)

    def test_unknown_plugin_and_file_drift(self):
        (self.b/review.PLUGIN).write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "differs"):
            review.compare(self.a, self.b)
        (self.b/"observer.xpl").write_bytes(b"observer")
        with self.assertRaisesRegex(ValueError, "inventory"):
            review.compare(self.a, self.b)

    def test_native_lever_changes_are_mandatory(self):
        self.assertEqual(len(review.EDITS), 8)
        before = (self.a/review.ACF).read_bytes()
        after = (self.b/review.ACF).read_bytes()
        for key, old, new in (("idle", 2000, 2500), ("open", 2500, 2675)):
            field = f"P acf/_auto_omega_{key} ".encode()
            previous = field+f"{old:.9f}".encode()
            current = field+f"{new:.9f}".encode()
            self.assertIn(previous, before)
            self.assertIn(current, after)
            with self.assertRaisesRegex(ValueError, "aircraft file"):
                review.acf_check(before, after.replace(current, previous))

    def test_require_both_idle_ratios_and_explicit_early_build_selection(self):
        before = (self.a/review.ACF).read_bytes()
        after = (self.b/review.ACF).read_bytes()
        with self.assertRaisesRegex(ValueError, "aircraft file"):
            review.acf_check(before, after, original_idle=True)
        partial = after.replace(b"P acf/_idle_rat/0 1.316000000", b"P acf/_idle_rat/0 1.326000000")
        for early in (False, True):
            with self.assertRaisesRegex(ValueError, "aircraft file"):
                review.acf_check(before, partial, original_idle=early)
        old = partial.replace(b"P acf/_idle_rat/1 1.316000000", b"P acf/_idle_rat/1 1.326000000")
        with self.assertRaisesRegex(ValueError, "aircraft file"):
            review.acf_check(before, old)
        self.assertEqual(len(review.acf_check(before, old, original_idle=True)), 6)

    def test_manifest_cannot_hide_an_additional_change(self):
        path = self.b/review.ACF
        data = path.read_bytes()+b"P acf/_suspension 0.1\r\n"
        path.write_bytes(data)
        self.info["files"][review.ACF] = sha256(data).hexdigest()
        (self.b/review.MANIFEST).write_text(json.dumps(self.info))
        with self.assertRaisesRegex(ValueError, "aircraft file"):
            review.compare(self.a, self.b)

    def test_contact_source_mismatch(self):
        self.info["source"][review.FROZEN[0]] = "changed"
        (self.b/review.MANIFEST).write_text(json.dumps(self.info))
        with self.assertRaisesRegex(ValueError, "source differs"):
            review.compare(self.a, self.b)

    def test_extended_loss_is_an_exact_pair_and_keeps_the_gear_check(self):
        for folder, digest in zip((self.a, self.b), review.LOSS_PAIR):
            path = folder/review.MANIFEST
            info = json.loads(path.read_bytes())
            info["source"][review.INSTALLATION] = digest
            path.write_text(json.dumps(info))
        plugin = info["files"][review.PLUGIN]
        with self.assertRaisesRegex(ValueError, "source differs"):
            review.compare(self.a, self.b, plugin)
        with self.assertRaisesRegex(ValueError, "specific plugin"):
            review.compare(self.a, self.b, extended_loss=True)
        result = review.compare(self.a, self.b, plugin, extended_loss=True)
        self.assertNotIn(review.INSTALLATION, result["matching_sources"])
        self.assertEqual(result["changed_sources"], {review.INSTALLATION: review.LOSS_PAIR})
        for name in review.FROZEN:
            original = info["source"][name]
            info["source"][name] = "wrong"
            path.write_text(json.dumps(info))
            with self.subTest(name=name), self.assertRaises(ValueError):
                review.compare(self.a, self.b, plugin, extended_loss=True)
            info["source"][name] = original

    def test_y_requires_both_exact_pairs_and_rejects_other_changes(self):
        pairs = {review.INSTALLATION: review.LOSS_PAIR, review.DAMPER: review.REBOUND_PAIR}
        for i, folder in enumerate((self.a, self.b)):
            path = folder/review.MANIFEST
            info = json.loads(path.read_bytes())
            info["source"].update({name: pair[i] for name, pair in pairs.items()})
            path.write_text(json.dumps(info))
        plugin = info["files"][review.PLUGIN]
        with self.assertRaisesRegex(ValueError, "source differs"):
            review.compare(self.a, self.b, plugin, extended_loss=True)
        with self.assertRaisesRegex(ValueError, "extended installation loss"):
            review.compare(self.a, self.b, plugin, rebound_y=True)
        with self.assertRaisesRegex(ValueError, "specific plugin"):
            review.compare(self.a, self.b, extended_loss=True, rebound_y=True)
        result = review.compare(self.a, self.b, plugin, extended_loss=True, rebound_y=True)
        self.assertEqual(result["changed_sources"], pairs)
        self.assertEqual(set(result["matching_sources"]), set(review.FROZEN) - pairs.keys())
        with self.assertRaisesRegex(ValueError, "one rebound"):
            review.compare(self.a, self.b, plugin, extended_loss=True, rebound_y=True, rebound_z=True)
        with self.assertRaisesRegex(ValueError, "rebound pair"):
            review.compare(self.a, self.b, plugin, extended_loss=True, rebound_z=True)
        y = (self.b/review.MANIFEST).read_bytes()
        z = json.loads(y)
        z["source"][review.DAMPER] = review.RATE_PAIR[1]
        (self.b/review.MANIFEST).write_text(json.dumps(z))
        with self.assertRaisesRegex(ValueError, "rebound pair"):
            review.compare(self.a, self.b, plugin, extended_loss=True, rebound_y=True)
        result = review.compare(self.a, self.b, plugin, extended_loss=True, rebound_z=True)
        self.assertEqual(result["changed_sources"], pairs | {review.DAMPER: review.RATE_PAIR})
        with self.assertRaisesRegex(ValueError, "rebound pair"):
            review.compare(self.a, self.b, plugin, extended_loss=True, rebound_u=True)
        z["source"][review.DAMPER] = review.APPLIED_PAIR[1]
        (self.b/review.MANIFEST).write_text(json.dumps(z))
        result = review.compare(self.a, self.b, plugin, extended_loss=True, rebound_u=True)
        self.assertEqual(result["changed_sources"], pairs | {review.DAMPER: review.APPLIED_PAIR})
        with self.assertRaisesRegex(ValueError, "one rebound"):
            review.compare(self.a, self.b, plugin, extended_loss=True, rebound_u=True, rebound_z=True)
        (self.b/review.MANIFEST).write_bytes(y)
        for folder in (self.a, self.b):
            path = folder/review.MANIFEST
            original = path.read_bytes()
            for name in review.FROZEN:
                info = json.loads(original)
                info["source"][name] = "wrong"
                path.write_text(json.dumps(info))
                with self.subTest(folder=folder, name=name), self.assertRaises(ValueError):
                    review.compare(self.a, self.b, plugin, extended_loss=True, rebound_y=True)
            path.write_bytes(original)

    def test_unchanged_propeller_is_not_an_extended_build(self):
        with self.assertRaisesRegex(ValueError, "installation loss pair"):
            review.compare(self.a, self.b, self.info["files"][review.PLUGIN], extended_loss=True)
