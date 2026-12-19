import unittest

from training_studio.config import StudioError
from training_studio.server import choreograph


class GoalTests(unittest.TestCase):
    def test_auto_select_instead_of_cloud(self):
        clip = choreograph(None, {"prompt":"鸭子倒立，然后起身，恢复到站立", "provider":"gemini"})
        self.assertEqual(clip["goal"],"invert")
        self.assertEqual(clip["spec"]["hold"],.5)
        self.assertNotIn("frames",clip)
        self.assertEqual(clip["segments"][-1]["title"],"站稳 1 秒")

    def test_duration_and_recovery(self):
        self.assertEqual(choreograph(None,{"prompt":"倒立保持 1.5 秒后起身"})["spec"]["hold"],1.5)
        self.assertEqual(choreograph(None,{"mode":"explore","prompt":"摔倒后自己爬起来"})["goal"],"recover")
        for data in [{"prompt":"倒立保持 6 秒"}, {"prompt":"倒立", "robot_id":"custom"},
                     {"prompt":"别做倒立"},{"mode":"explore","prompt":"踢球"}]:
            with self.assertRaises(StudioError):
                choreograph(None,data)
