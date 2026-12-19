"""Argument construction audited against mjlab v1.3.0 scripts/train.py."""
import re
import math
from pathlib import Path

from .config import RECIPE_BY_ID, StudioError, recipe_config, validate_skill


EXPERIMENT = "microduck_hd1910_velocity"
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


def experiment_for(run):
    recipe_id = run.get("recipe_id")
    recipe = RECIPE_BY_ID.get(recipe_id) if isinstance(recipe_id, str) else None
    if recipe is None or run.get("task_id") != recipe["task_id"]:
        raise StudioError("不支持的训练任务")
    return recipe["experiment_name"]


def train_overrides(run):
    result = {k:v for k,v in (run.get("overrides") or {}).items() if not k.startswith("goal.")}
    skill = validate_skill(run.get("recipe_id"), run.get("skill"))
    if skill is not None:
        result["env.commands.twist.support_side"] = skill["support_side"]
        result["env.commands.twist.lift_height_m"] = float(skill["lift_height_m"])
        result["env.commands.twist.hold_seconds"] = float(skill["hold_seconds"])
    return result


def build_train_argv(run, training_root, checkpoint=None, overrides_path=None):
    experiment = experiment_for(run)
    cfg = recipe_config(run["recipe_id"], run["config"], run.get("kind", "train"))
    validate_skill(run["recipe_id"], run.get("skill"))
    argv = ["uv", "run", "--frozen", "--no-sync", "--offline", "python", "-m",
            "mjlab_microduck.studio_train", run["task_id"],
            "--experiment-name", experiment, "--run-name", "studio_" + run["id"],
            "--num-envs", str(cfg["num_envs"]), "--iterations", str(cfg["iterations"]),
            "--save-interval", str(cfg["save_interval"]), "--seed", str(cfg["seed"]),
            "--learning-rate", str(cfg["learning_rate"])]
    if overrides_path is not None:
        argv += ["--overrides-json", str(overrides_path)]
    if checkpoint is not None:
        checkpoint = Path(checkpoint).resolve()
        log_root = (Path(training_root) / "logs" / "rsl_rl" / experiment).resolve()
        if checkpoint.parent.parent != log_root or not re.fullmatch(r"model_\d+\.pt", checkpoint.name):
            raise StudioError("检查点不属于当前引擎实验目录")
        argv += ["--resume", "--load-run", "^" + re.escape(checkpoint.parent.name) + "$",
                 "--load-checkpoint", "^" + re.escape(checkpoint.name) + "$"]
    return argv


def parse_metric(line):
    line = ANSI.sub("", line)
    result = {}
    patterns = (("iteration", r"Learning iteration\s+(\d+)\s*/"),
                ("reward", r"Mean (?:total )?reward\s*:\s*([-+\d.eE]+|[-+]?inf(?:inity)?|nan)"),
                ("episode_length", r"Mean episode length\s*:\s*([-+\d.eE]+|[-+]?inf(?:inity)?|nan)"),
                ("fps", r"Steps per second:\s*([-+\d.eE]+|[-+]?inf(?:inity)?|nan)"),
                ("fps", r"(?:Computation:\s*|)([\d.]+)\s+steps/s"))
    for key, pattern in patterns:
        match = re.search(pattern, line, re.I)
        if match:
            try:
                value = int(match[1]) if key == "iteration" else float(match[1])
                if not math.isfinite(value):
                    raise StudioError("训练日志出现非有限指标，任务不能被视为成功。", 409)
                result[key] = value
            except ValueError:
                pass
    return result
