import unittest
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from mjlab_microduck.agent_config import apply_saved_agent_cfg


@dataclass
class Actor:
    hidden_dims: tuple = (512, 256, 128)
    activation: str = "elu"


@dataclass
class Agent:
    seed: int = 0
    actor: Actor = field(default_factory=Actor)
    algorithm: dict = field(default_factory=lambda: {"entropy_coef": 0.01})


class ApplySavedAgentCfgTests(unittest.TestCase):
    def test_saved_values_replace_registry_defaults(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            checkpoint = root / "model_4.pt"
            checkpoint.write_bytes(b"checkpoint")
            params = root / "params"
            params.mkdir()
            (params / "agent.yaml").write_text(
                "seed: 42\n"
                "actor:\n"
                "  hidden_dims: !!python/tuple [256, 128, 64]\n"
                "  activation: relu\n"
                "algorithm:\n"
                "  entropy_coef: 0.005\n",
                encoding="utf-8",
            )

            cfg = Agent()
            apply_saved_agent_cfg(cfg, checkpoint)

            self.assertEqual(cfg.seed, 42)
            self.assertEqual(cfg.actor.hidden_dims, (256, 128, 64))
            self.assertEqual(cfg.actor.activation, "relu")
            self.assertEqual(cfg.algorithm, {"entropy_coef": 0.005})

    def test_missing_saved_yaml_keeps_defaults(self):
        cfg = Agent()
        apply_saved_agent_cfg(cfg, Path("/tmp/definitely-missing/model_0.pt"))

        self.assertEqual(cfg.seed, 0)
        self.assertEqual(cfg.actor.hidden_dims, (512, 256, 128))
        self.assertEqual(cfg.algorithm, {"entropy_coef": 0.01})


if __name__ == "__main__":
    unittest.main()
