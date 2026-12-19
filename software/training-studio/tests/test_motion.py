import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from training_studio.config import StudioError
from training_studio.language import interpret
from training_studio.service import StudioService, atomic_json


class MotionTests(unittest.TestCase):
    @patch("training_studio.language._request")
    def test_local_language(self, request):
        def outputs(actions):
            return [{"models":[{"name":"duck"}]},
                    {"message":{"content":json.dumps(dict(actions=actions, duration=999, bpm=230, power=4))}}]
        request.side_effect = outputs(["pose","nod"])
        result = interpret("duck", "和观众打个招呼")
        self.assertEqual(result["actions"], ["pose","nod"])
        self.assertEqual((result["duration"],result["bpm"],result["power"]), (45,150,1.4))
        request.side_effect = outputs(["unknown"])
        with self.assertRaises(StudioError):
            interpret("duck", "unknown")

    def test_motion_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = StudioService(Path(tmp),Path(tmp),demo=True)
            try:
                clip = dict(segments=[dict(title="点头")],spec=dict(duration=4,bpm=90),robot_id=None)
                motion = s.remember_motion(clip)
                key = motion["id"]
                with self.assertRaises(StudioError):
                    s._motion(key, "another-robot")
                with self.assertRaises(StudioError):
                    s.create_run({"motion_id":key})
                s._motions.clear()
                rid="a"*12
                s._runs[rid] = {"id":rid,"motion":motion}
                path=s._run_dir(rid)/"motion.json"
                atomic_json(path,clip)
                self.assertEqual(s._motion(key,None),clip)
                atomic_json(path,{**clip,"frames":[]})
                with self.assertRaises(StudioError):
                    s._motion(key,None)
            finally:
                s.shutdown()
