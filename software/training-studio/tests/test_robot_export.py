import io
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from training_studio.server import robot_data, StudioError


class RobotExportTests(unittest.TestCase):
    def test_missing_engine(self):
        with tempfile.TemporaryDirectory() as root, self.assertRaises(StudioError):
            robot_data(Path(root), "info")

    @unittest.skipUnless(os.environ.get("ROBOT_TEST_ROOT"), "needs training engine")
    def test_reference(self):
        root = Path(os.environ["ROBOT_TEST_ROOT"])
        info = json.loads(robot_data(root, "info"))
        self.assertEqual(info["joints"], 14)
        with zipfile.ZipFile(io.BytesIO(robot_data(root, "urdf"))) as archive:
            robot = ET.fromstring(archive.read("microduck.urdf"))
            self.assertEqual(len(robot.findall("link")), info["links"])
            self.assertEqual(len(robot.findall("joint")), info["joints"])
            self.assertEqual(len(robot.findall(".//collision")), 5)
            self.assertEqual(sum(c.get("name", "").endswith("_self_collision_only")
                                 for c in robot.iter("collision")), 3)
            self.assertIsNone(robot.find(".//self_collision_only"))
            self.assertEqual(len(robot.findall(".//visual")), 70)
            for mesh in robot.iter("mesh"):
                self.assertIn(mesh.get("filename"), archive.namelist())
        with zipfile.ZipFile(io.BytesIO(robot_data(root, "mjcf"))) as archive:
            tree = ET.fromstring(archive.read("robot_walk.xml"))
            for mesh in tree.findall("asset/mesh"):
                self.assertIn("assets/" + mesh.get("file"), archive.namelist())
        self.assertEqual(robot_data(root, "glb")[:4], b"glTF")

class CustomRobotTests(unittest.TestCase):
    def test_version_integrity(self):
        from training_studio import robots
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            service = SimpleNamespace(state_dir=Path(tmp))
            key = "1" * 32
            folder = service.state_dir / "robots" / key
            folder.mkdir(parents=True)
            xml = folder / "robot_walk.xml"
            xml.write_text("original")
            (folder / "robot.json").write_text(json.dumps({"sha256": robots.digest(folder)}))
            self.assertEqual(robots.lookup(service, key)[0], folder)
            xml.write_text("changed")
            for invalid in [key, "../", [], "0"*32]:
                with self.assertRaises(StudioError):
                    robots.lookup(service, invalid)

    def test_no_implicit_robot_switch(self):
        from training_studio.service import StudioService
        with tempfile.TemporaryDirectory() as tmp:
            s = StudioService(Path(tmp), Path(tmp), demo=True)
            try:
                with self.assertRaises(StudioError):
                    s.create_run({"robot_id": "x"*32, "recipe_id": "hd1910-rough"})
            finally:
                s.shutdown()
