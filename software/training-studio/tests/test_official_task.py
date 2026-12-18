import tempfile
import unittest
from pathlib import Path

from training_studio import official_task
from training_studio.config import RECIPE_BY_ID, StudioError, schema_for
from training_studio.service import StudioService


class OfficialTaskTests(unittest.TestCase):
    def test_dispatch_only_registered_adapter(self):
        argv = ["uv", "run", "python", "-m", "mjlab_microduck.studio_train", official_task.TASK]
        self.assertEqual(official_task.engine_command(argv, "other"), argv)
        adapted = official_task.engine_command(argv, official_task.TASK)
        self.assertEqual(Path(adapted[3]).name, "official_task.py")
        self.assertEqual(adapted[4:], argv[3:])
        self.assertEqual(RECIPE_BY_ID["hd1910-velstand"]["task_id"], official_task.TASK)

    def test_unavailable_source_and_incompatible_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = StudioService(Path(tmp), Path(tmp)/"engine", demo=True)
            try:
                recipe = "hd1910-velstand"
                self.assertEqual(schema_for(recipe)["groups"], [])
                with self.assertRaises(StudioError):
                    service.create_run({"recipe_id":recipe,"overrides":{"agent.algorithm.gamma":0.98}})
                service._environment["adapters"][official_task.TASK]["ok"] = False
                self.assertNotIn(recipe, [r["id"] for r in service.state()["recipes"]])
                with self.assertRaises(StudioError):
                    service.create_run({"recipe_id":recipe})
            finally:
                service.shutdown()

    def test_standup_adapter_is_isolated_and_keeps_its_slot(self):
        task = official_task.STAND
        self.assertEqual(RECIPE_BY_ID["hd1910-standup"]["task_id"], task)
        self.assertEqual(official_task.ADAPTERS[task][1], "stand")
        self.assertFalse(schema_for("hd1910-standup")["groups"])
        with tempfile.TemporaryDirectory() as tmp:
            service = StudioService(Path(tmp), Path(tmp)/"engine", demo=True)
            try:
                service._environment["adapters"][task] = {"ok": False, "error": "wrong joint order"}
                ids = {r["id"] for r in service.state()["recipes"]}
                self.assertNotIn("hd1910-standup", ids)
                self.assertIn("hd1910-velstand", ids)
                with self.assertRaises(StudioError):
                    service.create_run({"recipe_id":"hd1910-standup"})
            finally:
                service.shutdown()

    def test_mismatched_hardware_cannot_be_registered(self):
        with self.assertRaises(ValueError):
            official_task.check_contract({"slot":"stand"}, {}, "stand", .02)

class SimulationTests(unittest.TestCase):
    def test_special_sources(self):
        self.assertEqual(len(official_task.SPECIAL), 11)
        for task, spec in official_task.SPECIAL.items():
            recipe = RECIPE_BY_ID["hd1910-" + spec["slug"]]
            self.assertEqual(recipe["task_id"], task)
            self.assertTrue(recipe["simulation_only"])
            self.assertIsNone(official_task.ADAPTERS[task][1])

    def test_roller_leg_indices(self):
        from types import SimpleNamespace
        cfg = SimpleNamespace(rewards={key: SimpleNamespace(params={
            "joint_indices": [0, 1, 2, 3, 4, 11, 12, 13, 14, 15]})
            for key in ("pose_stand_legs", "pose_stand_l1", "standing_composite")})
        official_task.roller_leg_indices(cfg)
        for term in cfg.rewards.values():
            self.assertEqual(term.params["joint_indices"], [0, 1, 2, 3, 4, 9, 10, 11, 12, 13])
        term.params["joint_indices"] = [42]
        with self.assertRaises(ValueError):
            official_task.roller_leg_indices(cfg)
