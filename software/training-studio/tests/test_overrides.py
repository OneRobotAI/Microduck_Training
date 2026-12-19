import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from training_studio import commands, config
from training_studio.config import StudioError
from training_studio.service import StudioService, smoke_family


def wait_done(service, run_id, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = service.get_run(run_id)
        if run["status"] in ("completed", "failed", "stopped", "interrupted"):
            if run["status"] != "completed":
                raise AssertionError(run)
            return run
        time.sleep(0.02)
    raise AssertionError(service.get_run(run_id))


class SchemaTests(unittest.TestCase):
    def test_schema_groups_and_unique_typed_params(self):
        schema = config.schema_for("hd1910-flat")
        self.assertEqual([group["id"] for group in schema["groups"]],
                         ["ppo", "network", "rewards", "randomization"])
        keys = [param["key"] for group in schema["groups"] for param in group["params"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("agent.algorithm.entropy_coef", keys)
        self.assertIn("env.rewards.track_linear_velocity.weight", keys)
        for group in schema["groups"]:
            for param in group["params"]:
                self.assertIn(param["type"], ("number", "range", "select", "vector"))
                self.assertTrue(param["key"].startswith(("env.", "agent.")))
                self.assertIn("default", param)

    def test_schema_rejects_unknown_recipe(self):
        for recipe in ("nope", None, 3):
            with self.subTest(recipe=recipe), self.assertRaises(StudioError):
                config.schema_for(recipe)


class OverrideValidationTests(unittest.TestCase):
    def test_accepts_and_normalises_each_type(self):
        out = config.validate_overrides({
            "agent.algorithm.gamma": 0.995,
            "agent.algorithm.num_learning_epochs": 6,
            "agent.actor.hidden_dims": [256, 128, 64],
            "agent.actor.activation": "relu",
            "env.rewards.upright.weight": 2.5,
            "env.events.push_robot.params.velocity_range.x": [-0.4, 0.4],
        })
        self.assertEqual(out["agent.algorithm.gamma"], 0.995)
        self.assertEqual(out["agent.algorithm.num_learning_epochs"], 6)
        self.assertEqual(out["agent.actor.hidden_dims"], [256, 128, 64])
        self.assertEqual(out["env.events.push_robot.params.velocity_range.x"], [-0.4, 0.4])
        self.assertEqual(config.validate_overrides({}), {})
        self.assertEqual(config.validate_overrides(None), {})

    def test_rejects_unknown_out_of_range_and_malformed(self):
        bad = [
            {"nope": 1},
            {"agent.algorithm.gamma": 2.0},
            {"agent.algorithm.gamma": True},
            {"agent.algorithm.gamma": float("nan")},
            {"agent.algorithm.num_learning_epochs": 1.5},
            {"env.events.foot_friction.params.ranges": [1.4, 0.6]},
            {"env.events.foot_friction.params.ranges": [0.7]},
            {"agent.actor.activation": "gelu"},
            {"agent.actor.hidden_dims": [512, 256]},
            {"agent.actor.hidden_dims": [512, 256, 1.5]},
            [],
        ]
        for value in bad:
            with self.subTest(value=str(value)[:80]), self.assertRaises(StudioError):
                config.validate_overrides(value)


class FamilyAndCommandTests(unittest.TestCase):
    def test_smoke_family_separates_different_overrides(self):
        cfg = config.recipe_config("hd1910-flat", {}, "smoke")
        base = smoke_family("hd1910-flat", "real", cfg, None, None, {})
        same = smoke_family("hd1910-flat", "real", cfg, None, None, {})
        changed = smoke_family("hd1910-flat", "real", cfg, None, None, {"agent.algorithm.gamma": 0.995})
        self.assertEqual(base, same)
        self.assertNotEqual(base, changed)

    def test_train_overrides_merges_balance_skill(self):
        run = {"id": "abc123", "recipe_id": "hd1910-single-leg", "task_id": "Mjlab-Balance-Flat-MicroDuck-HD1910",
               "config": {}, "kind": "train",
               "skill": {"support_side": "right", "lift_height_m": 0.015, "hold_seconds": 4.0},
               "overrides": {"agent.algorithm.gamma": 0.99}}
        result = commands.train_overrides(run)
        self.assertEqual(result["agent.algorithm.gamma"], 0.99)
        self.assertEqual(result["env.commands.twist.support_side"], "right")
        self.assertEqual(result["env.commands.twist.lift_height_m"], 0.015)
        self.assertEqual(result["env.commands.twist.hold_seconds"], 4.0)


class ServiceOverrideTests(unittest.TestCase):
    def test_overrides_are_archived_and_affect_smoke_family(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = StudioService(Path(tmp), Path(tmp) / "engine", demo=True, demo_interval=0.01)
            try:
                first = service.create_run({"kind": "smoke", "overrides": {"agent.algorithm.gamma": 0.995}})
                finished = wait_done(service, first["id"])
                self.assertEqual(finished["overrides"], {"agent.algorithm.gamma": 0.995})
                self.assertEqual(finished["smoke_family"]["overrides"], {"agent.algorithm.gamma": 0.995})
                other = service.create_run({"kind": "smoke", "overrides": {"agent.algorithm.gamma": 0.99}})
                other_done = wait_done(service, other["id"])
                self.assertNotEqual(finished["smoke_family"], other_done["smoke_family"])
            finally:
                service.shutdown()

    def test_invalid_override_is_rejected_before_any_run_is_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = StudioService(Path(tmp), Path(tmp) / "engine", demo=True, demo_interval=0.01)
            try:
                with self.assertRaises(StudioError):
                    service.create_run({"kind": "smoke", "overrides": {"agent.algorithm.gamma": 5}})
                self.assertEqual(service.state()["runs"], [])
            finally:
                service.shutdown()


@unittest.skipUnless(os.environ.get("STUDIO_ENGINE_TESTS") == "1",
                     "set STUDIO_ENGINE_TESTS=1 to probe the mjlab engine")
class EngineSchemaTests(unittest.TestCase):
    engine = Path(__file__).resolve().parents[3] / "software/training"

    def python(self):
        candidate = self.engine / ".venv/bin/python"
        if not candidate.is_file():
            self.skipTest("training venv is not installed")
        return candidate

    def test_every_schema_default_applies(self):
        defaults = {param["key"]: param["default"]
                    for group in config.schema_for("hd1910-flat")["groups"]
                    for param in group["params"]}
        code = (
            "import json,sys\n"
            "from mjlab.scripts.train import TrainConfig\n"
            "from mjlab_microduck.studio_train import apply_overrides\n"
            "cfg = TrainConfig.from_task('Mjlab-Velocity-Flat-MicroDuck-HD1910')\n"
            "apply_overrides(cfg, json.load(sys.stdin))\n"
            "print('ok')\n")
        result = subprocess.run([str(self.python()), "-c", code], cwd=self.engine,
                                input=json.dumps(defaults), capture_output=True, text=True, timeout=240)
        self.assertEqual(result.returncode, 0, result.stderr[-3000:])
        self.assertEqual(result.stdout.strip().splitlines()[-1], "ok")

    def test_dry_run_reports_applied_overrides(self):
        patch = {"agent.algorithm.entropy_coef": 0.02,
                 "agent.actor.hidden_dims": [256, 128, 64],
                 "env.rewards.track_linear_velocity.weight": 2.5}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "overrides.json"
            path.write_text(json.dumps(patch), encoding="utf-8")
            result = subprocess.run(
                [str(self.python()), "-m", "mjlab_microduck.studio_train",
                 "Mjlab-Velocity-Flat-MicroDuck-HD1910",
                 "--overrides-json", str(path), "--dry-run", "--num-envs", "8", "--iterations", "2"],
                cwd=self.engine, capture_output=True, text=True, timeout=240)
        self.assertEqual(result.returncode, 0, result.stderr[-3000:])
        payload = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["applied"], sorted(patch))
        self.assertEqual(payload["num_envs"], 8)


if __name__ == "__main__":
    unittest.main()

class TaskControlsTests(unittest.TestCase):
    def test_motion_parameters(self):
        for task,count in [('invert',29),('recover',26),('tracking',25)]:
            params={p["key"]:p for group in config.schema_for("hd1910-flat",task,.72)["groups"]
                    for p in group["params"]}
            self.assertEqual(len(params),count)
            self.assertNotIn("env.rewards.track_linear_velocity.weight",params)
            self.assertNotIn("env.events.push_robot.params.velocity_range.x",params)
            if task=="invert":
                self.assertEqual(params["goal.hold"]["default"],.72)
            config.validate_overrides({k:p["default"] for k,p in params.items()},task)
            with self.assertRaises(StudioError):
                config.validate_overrides({"env.rewards.pose.weight":2.},task)

    def test_time_and_goal_validation(self):
        for task,params in [(None,{"goal.hold":.5}),("recover",{"goal.hold":.5}),
                            ("invert",{"goal.hold":.51}),("tracking",{"goal.duration":6}),
                            ("invert",{"env.rewards.action_rate_l2.weight":.2})]:
            with self.assertRaises(StudioError):
                config.validate_overrides(params,task)
        key="env.rewards.exploration.params.rise_weight"
        values=config.validate_overrides({"goal.stand":.6,key:4},"invert")
        self.assertEqual(commands.train_overrides({"recipe_id":"hd1910-flat","overrides":values}),{key:4})
