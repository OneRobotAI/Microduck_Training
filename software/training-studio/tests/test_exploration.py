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


class HardwareCheckTests(unittest.TestCase):
    def test_actor_dimensions(self):
        from types import SimpleNamespace
        from training_studio.hardware_check import actor_dimensions
        actor = {k:SimpleNamespace(shape=v) for k,v in {
            "mlp.0.weight":(32,50), "mlp.10.weight":(14,32),
            "obs_normalizer._mean":(1,50), "distribution.std_param":(14,)}.items()}
        self.assertEqual(actor_dimensions(actor),(50,14))
        actor["mlp.10.weight"].shape=(14,31)
        with self.assertRaises(ValueError):
            actor_dimensions(actor)

    def test_simulation_never_unlocks_hardware(self):
        from training_studio.hardware_check import report
        for goal in ("invert","recover"):
            for dims in ((50,14),(61,14),(None,None)):
                cp = dict(id="model-999",evaluation_summary=dict(exploration=True,success=True))
                result = report(dict(id="abc",motion=dict(goal=goal)),cp,dims,"digest")
                self.assertFalse(result["deployable"])
                self.assertTrue(result["simulation_only"])
                self.assertFalse(result["checks"][2]["passed"])
                self.assertTrue(result["checks"][3]["passed"])


class PreflightTests(unittest.TestCase):
    def test_modes(self):
        from training_studio.exploration import input_dim
        self.assertEqual(input_dim(None),61)
        self.assertEqual(input_dim(None, {"motion":{}}),50)
        self.assertEqual(input_dim(None, {"motion":{"input_dim":61}}),61)
        for x in (True, "61", 49, 61.0, 61):
            with self.assertRaises(StudioError):
                input_dim(x, {"motion":{}})

    def test_preflight(self):
        from training_studio.exploration import preflight
        for dim in (50,61):
            self.assertIn("高风险",preflight("invert",dim)["verdict"])
            self.assertFalse(preflight("recover",dim)["deployable"])
        self.assertIn("不兼容",preflight("recover",50)["verdict"])
        self.assertIn("暂不可上机",preflight("recover",61)["verdict"])
