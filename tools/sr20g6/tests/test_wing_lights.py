"""A bright strip or a single flash must not stand in for visible ground light."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wing_lights as w


def samples():
    return {label: [dict(strip=85 if label == "wing" else 3,
                         pavement=13 if label == "wing" else 2, background=2)
                    for _ in range(3)] for label in w.STATES}


class Spill(unittest.TestCase):
    def test_flash_and_broad_changes_in_exposure(self):
        frames = samples()
        frames["expired"][1].update(pavement=135, strip=110)
        for frame in frames["unlit"]:
            for k in frame:
                frame[k] += 40
        self.assertEqual(w.contrasts(frames)["errors"], [])
        frames["wing"][0].update(pavement=2)
        frames["wing"][2].update(pavement=2)
        self.assertIn("Low pavement contrast against unlit", w.contrasts(frames)["errors"])

    def test_permanent_spill_or_strip_and_missing_frame(self):
        for k in ("pavement", "strip"):
            frames = samples()
            frames["expired"] = frames["wing"]
            self.assertIn("Low "+k+" contrast against expired", w.contrasts(frames)["errors"])
        frames["wing"].pop()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            w.contrasts(frames)

    def test_image_digest(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)/"probe.png"
            image = Image.new("RGB", (1296, 759), (1, 1, 1))
            image.paste((10, 10, 10), w.BOXES["pavement"])
            image.save(f)
            self.assertEqual(w.measure(f, sha256(f.read_bytes()).hexdigest()),
                             dict(strip=1., pavement=10., background=1.))
            with self.assertRaisesRegex(ValueError, "digest"):
                w.measure(f, "other")

    def test_require_fixed_pose_clock_and_lamp_readbacks(self):
        with tempfile.TemporaryDirectory() as d, patch.object(w.card, "judge", return_value=[]), \
                patch.object(w, "measure", return_value=samples()["wing"][0]):
            folder = Path(d)
            log = dict(status="pass_pending_image_and_log_review", errors=[], restore_errors=[],
                       samples={"relit": {"halo_level": .2}}, captures={}, spill_states={})
            stamp = 1
            for label in w.STATES:
                on = int(label == "wing")
                for suffix in ("", "_2", "_3"):
                    name = label+suffix
                    log["captures"][name] = dict(readback={w.TIME: stamp+.5}, sha256="fixture")
                    log["spill_states"][name] = [
                        {**dict.fromkeys(w.card.HEAD, 0.), w.TIME: t,
                         w.card.EXTRA["ground_lit"]: on, w.card.EXTRA["halo_level"]: .2*on}
                        for t in (stamp, stamp+1)]
                    stamp += 2

            def run():
                (folder/"lighting.json").write_text(json.dumps(log))
                return w.review(folder)

            self.assertEqual(len(run()["errors"]), 4)
            for key in (w.card.HEAD[0], w.TIME, w.card.EXTRA["ground_lit"], w.card.EXTRA["halo_level"]):
                state = log["spill_states"]["wing_2"][1]
                backup = state[key]
                state[key] = -100.
                with self.assertRaises(ValueError):
                    run()
                state[key] = backup
