"""Emit a Training-Studio deployment contract for a registered HD1910 task.

The contract is the metadata half of a model package: joint home poses, the
observation term mapping, the action mapping and the command ranges. The ONNX
graph and its SHA256 are added later by the packaging step. The shape mirrors
``deploy/walk_5249/deployment-contract.json`` so a freshly exported policy can
be imported by the robot's Studio without hand editing.

Run it inside the training environment (CPU is enough)::

    uv run --frozen --no-sync --offline python -m mjlab_microduck.studio_contract \
        Mjlab-Velocity-Flat-MicroDuck-HD1910 --out /tmp/contract.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
from enum import Enum
from pathlib import Path

JOINT_NAMES = (
    "left_hip_yaw", "left_hip_roll", "left_hip_pitch", "left_knee", "left_ankle",
    "neck_pitch", "head_pitch", "head_yaw", "head_roll", "right_hip_yaw",
    "right_hip_roll", "right_hip_pitch", "right_knee", "right_ankle",
)

# Actor observation sizes for the fixed HD1910 observation layout. These terms
# are shared by the velocity and balance tasks; a mismatch means the caller is
# exporting a task whose observation layout the robot runtime does not know.
OBS_DIM = {
    "base_ang_vel": 3, "projected_gravity": 3, "joint_pos": 14, "joint_vel": 14,
    "actions": 14, "command": 3, "head_command": 4, "body_command": 6,
}
INPUT_DIM = 61
OUTPUT_DIM = 14
CONTROL_HZ = 50.0


def _callable_path(func):
    module = getattr(func, "__module__", "") or ""
    qualname = getattr(func, "__qualname__", None) or getattr(func, "__name__", "")
    if module and qualname:
        return f"{module}.{qualname}"
    return repr(func)


def _jsonable(value):
    """Best-effort JSON-safe view of a config value (params, ranges, ...)."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Path):
        return str(value)
    if callable(value) and not isinstance(value, type):
        return {"callable": _callable_path(value)}
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if hasattr(value, "name") and hasattr(value, "joint_names"):
        # SceneEntityCfg: keep the fields the runtime actually reads.
        joint_names = getattr(value, "joint_names", None)
        return {"name": value.name,
                "joint_names": list(joint_names) if joint_names else None,
                "preserve_order": bool(getattr(value, "preserve_order", False))}
    try:
        import dataclasses

        if dataclasses.is_dataclass(value):
            return {k: _jsonable(v) for k, v in vars(value).items()}
    except Exception:  # pragma: no cover - defensive only
        pass
    return repr(value)


def _resolve_home(joint_pos, joint):
    """Pick the most specific regex/literal entry that matches ``joint``."""
    best, best_len = 0.0, -1
    for pattern, value in joint_pos.items():
        literal = pattern.replace(".*", "").replace("^", "").replace("$", "")
        if literal and literal in joint and len(literal) > best_len:
            best, best_len = float(value), len(literal)
    return best


def _transmission(value):
    return value.value if isinstance(value, Enum) else str(value)


def _parameter_file(actuator):
    path = getattr(actuator, "_resolved_json_path", None) or getattr(actuator, "json_path", None)
    if not path or not Path(path).is_file():
        raise ValueError("找不到 HD1910 参数文件，无法生成部署合同")
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return {"name": "hd1910_m6.json", "sha256": digest}


def _slot_for(task):
    if task.startswith(("Mjlab-Velocity-", "Mjlab-VelStand-")):
        return "walk"
    for prefix, slot in (("Mjlab-SitStand-", "sitstand"), ("Mjlab-StandUp-", "stand"),
                         ("Mjlab-GroundPick-", "ground_pick"), ("Mjlab-Roulade-", "roulade"),
                         ("Mjlab-Balance-", "balance")):
        if task.startswith(prefix):
            return slot
    return "walk"


def _control_hz(env_cfg):
    sim = getattr(env_cfg, "sim", None)
    dt = getattr(sim, "timestep", None) or getattr(sim, "dt", None)
    decimation = int(getattr(env_cfg, "decimation", 0) or 0)
    if dt and decimation:
        return round(1.0 / (float(dt) * decimation), 3)
    return CONTROL_HZ


def build_contract(env_cfg, task):
    """Build the deployment-contract dict from a resolved env config."""
    robot = env_cfg.scene.entities["robot"]
    joint_pos = robot.init_state.joint_pos
    home = [_resolve_home(joint_pos, name) for name in JOINT_NAMES]

    terms_cfg = env_cfg.observations["actor"].terms
    terms = {}
    for name, term in terms_cfg.items():
        terms[name] = {
            "func": {"callable": _callable_path(term.func)},
            "params": _jsonable(term.params),
            "clip": _jsonable(term.clip),
            "scale": _jsonable(term.scale),
            "history_length": int(getattr(term, "history_length", 0) or 0),
            "flatten_history_dim": bool(getattr(term, "flatten_history_dim", True)),
        }
    input_dim = sum(OBS_DIM.get(name, 0) for name in terms)
    if input_dim != INPUT_DIM:
        raise ValueError(f"观测布局不是 HD1910 的 {INPUT_DIM} 维（得到 {input_dim}）：{list(terms)}")

    action = env_cfg.actions["joint_pos"]
    actuator = robot.articulation.actuators[0]
    transmission = _transmission(getattr(actuator, "transmission_type", "joint"))
    parameter_file = _parameter_file(actuator)
    kp_fw = float(getattr(actuator, "kp_fw", 5.0))

    command_names = [name for name in ("twist", "head_pose", "body_pose") if name in env_cfg.commands]
    if command_names != ["twist", "head_pose", "body_pose"]:
        raise ValueError(f"命令布局不是 twist/head_pose/body_pose：{command_names}")

    commands = {}
    twist = env_cfg.commands["twist"]
    ranges = twist.ranges
    if hasattr(ranges, "lin_vel_x"):  # Ranges dataclass (live config)
        twist_ranges = {key: _jsonable(getattr(ranges, key))
                        for key in ("lin_vel_x", "lin_vel_y", "ang_vel_z")
                        if hasattr(ranges, key)}
    else:  # plain mapping (asdict / older configs)
        twist_ranges = {key: _jsonable(value) for key, value in dict(ranges).items()
                        if key in ("lin_vel_x", "lin_vel_y", "ang_vel_z")}
    commands["twist"] = {
        "ranges": twist_ranges,
        "resampling_time_range": _jsonable(twist.resampling_time_range),
        "heading_command": bool(twist.heading_command),
        "heading_control_stiffness": float(twist.heading_control_stiffness),
    }
    for name in ("head_pose", "body_pose"):
        command = env_cfg.commands[name]
        commands[name] = {"ranges": _jsonable(command.ranges),
                          "resampling_time_range": _jsonable(command.resampling_time_range)}

    default_joint_pos = ",".join(f"{value:.3f}" for value in home)
    onnx_metadata = {
        "run_path": "local",
        "joint_names": ",".join(JOINT_NAMES),
        "joint_stiffness": ",".join(["1.000"] * len(JOINT_NAMES)),
        "joint_damping": ",".join(["0.000"] * len(JOINT_NAMES)),
        "default_joint_pos": default_joint_pos,
        "command_names": ",".join(command_names),
        "observation_names": ",".join(terms),
        "action_scale": "1.0",
    }

    slot = _slot_for(task)
    return {
        "schema": "microduck-deployment-contract/v1",
        "task": task,
        "task_adapter": "hd1910-v1",
        "slot": slot,
        "role": slot,
        "input_dim": INPUT_DIM,
        "output_dim": OUTPUT_DIM,
        "obs_normalizer": "baked_in_onnx",
        "control_hz": _control_hz(env_cfg),
        "model_api": 1,
        "deployment_verified": False,
        "note": "Generated by Training Studio from the resolved training config; "
                "run robotd validate-policy before installing on the robot.",
        "action_filter": {
            "enabled": False, "head_alpha": 1.0, "legs_alpha": 1.0, "version": 1,
            "control_hz": _control_hz(env_cfg),
            "stage": "joint_position_target_after_home_and_scale",
            "formula": "filtered = alpha * target + (1 - alpha) * previous_filtered",
            "head_joints": ["neck_pitch", "head_pitch", "head_yaw", "head_roll"],
            "leg_joints": ["left_hip_yaw", "left_hip_roll", "left_hip_pitch", "left_knee",
                           "left_ankle", "right_hip_yaw", "right_hip_roll", "right_hip_pitch",
                           "right_knee", "right_ankle"],
            "update": "once_per_policy_step",
            "reset": "first_target_passthrough_per_environment",
            "previous_action_observation": "raw_policy_output",
            "onnx": "external_filter_not_baked_into_graph",
        },
        "required_policy_settings": {"head_lowpass": 1.0, "legs_lowpass": 1.0, "action_scale": 1.0},
        "inference_action_scale": {"value": 1.0, "baked_into_onnx": False},
        "action_ema_old_weight": 0.0,
        "onnx_metadata": onnx_metadata,
        "model": {
            "joints": [{"name": name, "home_rad": value} for name, value in zip(JOINT_NAMES, home)],
            "actuators": [{
                "target_names_expr": list(JOINT_NAMES),
                "transmission_type": transmission,
                "kp_fw": kp_fw,
                "parameter_file": parameter_file,
            }],
        },
        "observations": {"terms": terms, "concatenate_terms": True, "concatenate_dim": -1},
        "actions": {"joint_pos": {
            "entity_name": getattr(action, "entity_name", "robot"),
            "clip": _jsonable(getattr(action, "clip", None)),
            "transmission_type": _transmission(getattr(action, "transmission_type", "joint")),
            "actuator_names": _jsonable(getattr(action, "actuator_names", [".*"])),
            "scale": float(getattr(action, "scale", 1.0)),
            "offset": float(getattr(action, "offset", 0.0)),
            "preserve_order": bool(getattr(action, "preserve_order", False)),
            "use_default_offset": bool(getattr(action, "use_default_offset", True)),
            "head_alpha": 1.0,
            "legs_alpha": 1.0,
        }},
        "commands": commands,
        "runtime_only_settings": {
            "voltage_adapt": {
                "export_behavior": "inherit_existing_runtime_configuration",
                "training_action_compensation": "not_present_in_training_action_term",
            },
            "gain_and_gain_ratios": {
                "keys": ["gain", "standing_gain_ratio", "ground_pick_gain_ratio", "roulade_gain_ratio"],
                "export_behavior": "inherit_existing_runtime_configuration",
            },
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_id")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    import mjlab_microduck.tasks  # noqa: F401 - registers tasks
    from mjlab.tasks.registry import load_env_cfg

    contract = build_contract(load_env_cfg(args.task_id), args.task_id)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(contract, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
