"""Offline checks of cockpit geometry and the staged XLua command handlers."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import caps
import caps_check as check


class Caps(unittest.TestCase):
    def test_geometry(self):
        header = "POINT_COUNTS 1 0 0 1\nVT 0 0 0 0 0 0 0 0\nIDX 0\n"
        draw = caps.visible(header+"TRIS\t66834 327762\n")
        manip = caps.manipulators(header+"ATTR_manip_command hand "+caps.NATIVE+
                                  " Deploy Parachute\nTRIS 7752 330\n")
        self.assertNotIn(caps.NATIVE,manip)
        for key in caps.COMMANDS:
            self.assertIn(key,manip)
        for obj in (draw,manip):
            for ref in caps.REFS[:3]:
                self.assertIn(ref,obj)
            self.assertEqual(obj.count("ANIM_begin"),obj.count("ANIM_end"))
            rows = obj.splitlines()
            verts = [tuple(map(float,r.split()[1:])) for r in rows if r.startswith("VT")]
            indices = [int(r.split()[1]) for r in rows if r.startswith("IDX")]
            self.assertEqual(rows[0].split()[1:],[str(len(verts)),"0","0",str(len(indices))])
            for i in range(1,len(indices),3):
                a,b,c = [verts[k] for k in indices[i:i+3]]
                normal = caps.cross([x-y for x,y in zip(b[:3],a)],[x-y for x,y in zip(c[:3],a)])
                self.assertLess(sum(x*y for x,y in zip(normal,a[3:6])),0)
        with self.assertRaises(ValueError):
            caps.manipulators(manip)

    def test_closed_cover_hides_the_handle(self):
        header = "POINT_COUNTS 1 0 0 1\nVT 0 0 0 0 0 0 0 0\nIDX 0\n"
        rows = caps.visible(header+"TRIS\t66834 327762\n").splitlines()
        verts = [tuple(map(float,r.split()[1:])) for r in rows if r.startswith("VT")]
        indices = [int(r.split()[1]) for r in rows if r.startswith("IDX")]
        closed = f"ANIM_hide 0 0.5 {caps.REFS[1]}"
        shown, hidden, stack = [], [], [False]
        for row in rows:
            words = row.split()
            if words[:1] == ["ANIM_begin"]:
                stack.append(stack[-1])
            elif words[:1] == ["ANIM_end"]:
                stack.pop()
            elif " ".join(words) == closed:
                stack[-1] = True
            elif words[:1] == ["TRIS"] and int(words[1]) < len(indices):
                first, count = map(int,words[1:])
                (hidden if stack[-1] else shown).extend(verts[k] for k in indices[first:first+count])
        self.assertEqual(stack,[False])
        # Inside the cover outline the closed state leaves nothing below its
        # skin (2.010 m at the rim). The tab hangs just forward of the outline.
        def under(points):
            return [p for p in points if p[1] < 2.010 and
                    (p[0]/.0826)**2+((p[2]+.1695)/.1322)**2 < 1]
        self.assertFalse(under(shown))
        self.assertLess(min(p[1] for p in hidden),2.018)
        self.assertFalse([p for p in shown if abs(p[0]) < .02 and -.26 < p[2] < -.08 and p[1] < 2.018])
        # The WARNING label starts at z -0.300. The tab stays in its click box.
        tab = [p for p in shown if p[2] < -.300]
        self.assertTrue(tab)
        for x,y,z,*_ in tab:
            self.assertTrue(abs(x) <= .0245 and 1.9985 <= y <= 2.0115 and -.305 <= z <= -.302)

    @unittest.skipUnless(os.getenv("SR20_STOCK_ACF"),"Set SR20_STOCK_ACF for the local donor")
    def test_staged(self):
        import avionics
        donor = Path(os.environ["SR20_STOCK_ACF"]).parent
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in (caps.COCKPIT,caps.PANEL,caps.LUA,"plugins/xlua/init.lua"):
                path = root/rel
                path.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(donor/rel,path)
            (root/"SR20_G6.acf").touch()
            script = root/caps.LUA
            script.write_text(avionics._systems(script.read_text(encoding="latin1")),encoding="latin1")
            caps.convert(root)
            with self.assertRaises(ValueError):
                caps.convert(root)
            if exe := os.getenv("SR20_LUA51"):
                # Exercise the same opening callback without faking unrelated
                # donor lighting and instrument datarefs.
                with script.open("a",encoding="latin1") as test_module:
                    test_module.write("\nfunction test_caps_sync() caps_sync() end\n")
                subprocess.run([exe,Path(__file__).with_name("caps.lua").resolve()],
                               cwd=root,check=True,timeout=10)


class Flight:
    commands = {check.DISCONNECT,*caps.COMMANDS,"sim/operation/pause_on","sim/operation/pause_off"}
    def __init__(self):
        self.data = dict.fromkeys(check.READ,0)
        self.data.update(paused=1,running=1,version=118,matched=1,servos=1,
                         heading_status=2,vertical_mode=6,alt_status=2,height_m=1900,kias=122)
        self.path = check.t.PATH
        self.events = []

    def refresh_catalogs(self): pass
    def require_datarefs(self, refs): pass
    def get_raw(self, name): return self.path.encode()
    def get_scalar(self, name):
        assert name == check.t.PAUSED
        return self.data["paused"]

    def get_batch(self, refs):
        self.data["time"] += .5
        if self.data["native"]:
            self.data.update(height_m=self.data["height_m"]-5,vy=-10)
        return {ref:self.data[k] for k,ref in check.READ.items()}

    def set_dataref(self, ref, value):
        assert ref == check.t.THROTTLE and value == 0
        self.events.append(ref)

    def command(self, cmd, duration):
        self.events.append(cmd)
        if cmd == check.DISCONNECT:
            self.data["servos"] = 0
        elif cmd == caps.COMMANDS[1]:
            self.data["cover"] = 1
        elif cmd == caps.COMMANDS[2]:
            assert self.data["cover"] and duration >= 1 and not self.data["servos"]
            self.data.update(native=1,deployed=1,handle=1)
        elif cmd.startswith("sim/operation/pause_"):
            self.data.update(paused=int(cmd.endswith("on")),active=int(cmd.endswith("off")))
        else:
            raise AssertionError(cmd)


class DeploymentTest(unittest.TestCase):
    @patch("time.sleep",lambda seconds:None)
    def test_separate_field_trial_matches_both_aircraft_and_version(self):
        path = "Aircraft/SR20 G6 Field Trials/r118b/SR20_G6.acf"
        for candidate in (path.replace("118", "119"), path.replace("r118", "q118"),
                          path.replace("r118b", "../r118b"), path.replace("r118b", "r118b-copy")):
            api = Flight()
            api.path = candidate
            with self.assertRaises(ValueError):
                check.run(api, dict(version=118, trace=[], acf=candidate))
            self.assertFalse(api.events)
        api = Flight()
        with self.assertRaises(RuntimeError):
            check.run(api, dict(version=118, trace=[], acf=path))
        self.assertFalse(api.events)
        api.path = path
        result = dict(version=118, trace=[], acf=path)
        check.run(api, result)
        self.assertEqual(result["status"], "observed")

    @patch("time.sleep",lambda seconds:None)
    def test_disposable_flight(self):
        api = Flight()
        result = dict(version=118,trace=[])
        check.run(api,result)
        self.assertEqual(result["status"],"observed")
        self.assertTrue(api.data["paused"])
        self.assertEqual(api.events.count(caps.COMMANDS[2]),1)
        self.assertGreater(result["observed"]["loss_ft"],100)

    def test_reject_without_changes(self):
        for bad in ("path","height_m","version","paused","servos","pin"):
            api = Flight()
            if bad == "path":
                api.path = "Aircraft/Other.acf"
            else:
                api.data[bad] = int(bad=="pin")
            with self.assertRaises(RuntimeError):
                check.run(api,dict(version=118,trace=[]))
            self.assertFalse(api.events)
