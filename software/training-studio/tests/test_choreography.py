import os
from pathlib import Path
from types import SimpleNamespace
import unittest

from training_studio.choreography import plan
from training_studio.server import choreograph


class ChoreographyTests(unittest.TestCase):
    def test_dance_and_edits(self):
        first = plan("我想要鸭子跳一个麦克杰克逊的舞，15秒，120 BPM")
        self.assertEqual(first["actions"], ["nod","glide","sway","turn","pose"])
        self.assertEqual(first["bpm"],120)
        changed = plan("滑步再明显一点", first)
        self.assertEqual(changed["actions"],first["actions"])
        self.assertEqual(changed["edits"],{"glide":[1,1.2]})
        self.assertEqual(changed["power"],1)
        self.assertEqual(plan("最后加一个鞠躬",changed)["actions"][-1],"bow")
        self.assertNotIn("turn",plan("不要旋转",changed)["actions"])

    def test_limits_and_unknown(self):
        self.assertEqual(plan("先点头再挥手，1秒")["duration"],4)
        self.assertEqual(plan("太空步 200 BPM")["bpm"],150)
        for text in ("", "做饭", "点头"*11):
            with self.assertRaises(ValueError):
                plan(text)

    @unittest.skipUnless(os.environ.get("ROBOT_TEST_ROOT"),"local training engine")
    def test_model(self):
        service = SimpleNamespace(training_root=Path(os.environ["ROBOT_TEST_ROOT"]))
        r=choreograph(service,{"prompt":"先点头、摇头、扭腰、挥手、鞠躬、转圈、滑步、踏步、弹膝，150 BPM"})
        self.assertTrue(r["preview_only"])
        self.assertEqual(len(r["names"]),14)
        self.assertEqual(len(r["segments"]),9)
        self.assertEqual(r["frames"][0],r["frames"][-1])
        self.assertEqual(len(r["frames"]),r["fps"]*18+1)
        for a,b in zip(r["frames"],r["frames"][1:]):
            self.assertLessEqual(max(abs(x-y)*r["fps"] for x,y in zip(a,b)),4.001)
