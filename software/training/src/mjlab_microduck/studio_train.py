"""Launch an mjlab training run with studio-applied overrides.

Training Studio used to flatten every knob into a tyro CLI flag. That breaks for
dict-valued config (reward terms, events) and tuple ranges. Instead the studio
writes a small JSON patch and this wrapper mutates the resolved ``TrainConfig``
in memory before ``launch_training`` builds the environment and runner.

Paths are dotted and rooted at ``env`` or ``agent``, e.g.::

    {"env.rewards.track_linear_velocity.weight": 2.5,
     "agent.algorithm.entropy_coef": 0.02,
     "env.events.push_robot.params.velocity_range.x": [-0.4, 0.4]}

``--dry-run`` applies the patch and prints the effective scalar values without
starting training, which is how the wrapper is tested without a GPU.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOTS = ("env", "agent")


class OverrideError(ValueError):
    """A dotted override path or value the config cannot accept."""


def _coerce(existing, value, path):
    if isinstance(existing, bool):
        if not isinstance(value, bool):
            raise OverrideError(f"{path} 需要布尔值")
        return value
    if isinstance(existing, tuple):
        if not isinstance(value, (list, tuple)) or len(value) != len(existing):
            raise OverrideError(f"{path} 需要 {len(existing)} 个数字")
        return tuple(_coerce(item, new, path) for item, new in zip(existing, value))
    if isinstance(existing, list):
        if not isinstance(value, (list, tuple)):
            raise OverrideError(f"{path} 需要数组")
        return [_coerce(item, new, path) for item, new in zip(existing, value)] if existing else list(value)
    if isinstance(existing, int):
        if isinstance(value, bool) or type(value) not in (int, float):
            raise OverrideError(f"{path} 需要整数")
        if isinstance(value, float) and not value.is_integer():
            raise OverrideError(f"{path} 需要整数")
        return int(value)
    if isinstance(existing, float):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise OverrideError(f"{path} 需要有限数字")
        return float(value)
    if isinstance(existing, str):
        if not isinstance(value, str):
            raise OverrideError(f"{path} 需要字符串")
        return value
    return value


def _head(obj, part, path):
    if isinstance(obj, dict):
        if part not in obj:
            raise OverrideError(f"未知参数：{path}")
        return obj[part]
    if not hasattr(obj, part):
        raise OverrideError(f"未知参数：{path}")
    return getattr(obj, part)


def apply_overrides(cfg, overrides):
    """Apply a flat ``{dotted.path: value}`` patch to a TrainConfig in place."""
    if not isinstance(overrides, dict):
        raise OverrideError("overrides 必须是 JSON 对象")
    for path, value in overrides.items():
        if not isinstance(path, str) or "." not in path:
            raise OverrideError(f"参数路径无效：{path!r}")
        parts = path.split(".")
        if parts[0] not in ROOTS:
            raise OverrideError(f"参数必须以 env. 或 agent. 开头：{path}")
        node = cfg
        for index, part in enumerate(parts):
            last = index == len(parts) - 1
            if last:
                if isinstance(node, dict):
                    if part not in node:
                        raise OverrideError(f"未知参数：{path}")
                    node[part] = _coerce(node[part], value, path)
                else:
                    if not hasattr(node, part):
                        raise OverrideError(f"未知参数：{path}")
                    setattr(node, part, _coerce(getattr(node, part), value, path))
            else:
                node = _head(node, part, path)
    return cfg


def _resolved(cfg):
    return {
        "num_envs": int(cfg.env.scene.num_envs),
        "max_iterations": int(cfg.agent.max_iterations),
        "save_interval": int(cfg.agent.save_interval),
        "seed": int(cfg.agent.seed),
        "learning_rate": float(cfg.agent.algorithm.learning_rate),
        "num_steps_per_env": int(cfg.agent.num_steps_per_env),
        "actor_hidden_dims": list(cfg.agent.actor.hidden_dims),
        "actor_activation": str(cfg.agent.actor.activation),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_id")
    parser.add_argument("--experiment-name")
    parser.add_argument("--run-name")
    parser.add_argument("--num-envs", type=int)
    parser.add_argument("--iterations", type=int)
    parser.add_argument("--save-interval", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--learning-rate", type=float)
    parser.add_argument("--overrides-json")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--load-run")
    parser.add_argument("--load-checkpoint")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    from mjlab.scripts.train import TrainConfig

    cfg = TrainConfig.from_task(args.task_id)
    if args.learning_rate is not None:
        cfg.agent.algorithm.learning_rate = float(args.learning_rate)
    if args.num_envs is not None:
        cfg.env.scene.num_envs = int(args.num_envs)
    if args.iterations is not None:
        cfg.agent.max_iterations = int(args.iterations)
    if args.save_interval is not None:
        cfg.agent.save_interval = int(args.save_interval)
    if args.seed is not None:
        cfg.agent.seed = int(args.seed)
    if args.experiment_name:
        cfg.agent.experiment_name = args.experiment_name
    if args.run_name:
        cfg.agent.run_name = args.run_name
    cfg.agent.logger = "tensorboard"

    overrides = {}
    if args.overrides_json:
        overrides = json.loads(Path(args.overrides_json).read_text(encoding="utf-8"))
        apply_overrides(cfg, overrides)

    if args.resume:
        cfg.agent.resume = True
        if args.load_run:
            cfg.agent.load_run = args.load_run
        if args.load_checkpoint:
            cfg.agent.load_checkpoint = args.load_checkpoint

    if args.dry_run:
        print(json.dumps({"ok": True, "applied": sorted(overrides), **_resolved(cfg)},
                         ensure_ascii=False))
        return 0

    from mjlab.scripts.train import launch_training

    launch_training(args.task_id, cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
