"""Read the saved actor without executing training code or allocating GPU tensors."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def actor_dimensions(actor):
    layers = sorted((int(match[1]), value.shape) for key, value in actor.items()
                    if (match := re.fullmatch(r"mlp\.(\d+)\.weight", key)))
    if not layers or any(len(shape) != 2 for _, shape in layers):
        raise ValueError("missing actor layers")
    if any(a[1][0] != b[1][1] for a, b in zip(layers, layers[1:])):
        raise ValueError("inconsistent actor layers")
    inputs, outputs = layers[0][1][1], layers[-1][1][0]
    if actor["obs_normalizer._mean"].shape[-1] != inputs or actor["distribution.std_param"].shape[-1] != outputs:
        raise ValueError("inconsistent actor metadata")
    return inputs, outputs


def inspect_actor(root, path):
    try:
        result = subprocess.run(
            [str(root / ".venv/bin/python"), "-I", str(Path(__file__).resolve()), str(path)],
            env=dict(os.environ, CUDA_VISIBLE_DEVICES=""), stdin=subprocess.DEVNULL,
            capture_output=True, timeout=30, check=True)
        inputs, outputs = json.loads(result.stdout)
        if all(type(x) is int and x > 0 for x in (inputs, outputs)):
            return inputs, outputs
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        pass
    return None, None


def report(run, checkpoint, dimensions, digest):
    from .deploy_package import INPUT_DIM, OUTPUT_DIM
    goal = run["motion"]["goal"]
    inputs, outputs = dimensions
    checks = []

    def add(label, passed, detail):
        checks.append(dict(label=label, passed=passed, detail=detail))

    add("策略输入", inputs == INPUT_DIM if inputs else None,
        f"检查点 {inputs or '未读出'} 维，HD1910 接口要求 {INPUT_DIM} 维。")
    add("动作维度", outputs == OUTPUT_DIM if outputs else None,
        f"检查点 {outputs or '未读出'} 维，接口要求 {OUTPUT_DIM} 维。关节顺序、零位与缩放仍需核对。")
    native = run["motion"].get("input_dim", 50) == INPUT_DIM
    if native:
        add("动作进度", None, "策略不读取仿真阶段进度。需验证控制端保持 13 维空闲指令和相同观测顺序。")
    else:
        add("动作进度", False, "策略使用两个阶段进度值。当前控制端没有等价数据，估算值仅用于仿真对照。")
    summary = checkpoint.get("evaluation_summary") or {}
    evaluated = summary.get("exploration") is True
    success = summary.get("success") is True
    add("仿真评估", success if evaluated else None,
        ("本次评估达标，仍需验证真机表现。" if success else "本次评估未达标，请查看回放。")
        if evaluated else "请对本检查点运行「评估回放」。训练奖励不能判定动作达标。")
    trial = summary.get("sensor_bridge")
    if trial:
        safe_trial = (trial["success"] and not trial["stop"] and not trial["false_ready_frames"]
                      and not trial["limited_targets"] and trial["steps"] == summary["requested_steps"])
        add("传感器仿真", safe_trial,
            f"运行 {trial['steps']} 帧，阶段偏差 {trial['phase_mismatch_frames']} 帧，"
            f"提前达标 {trial['false_ready_frames']} 帧，关节目标限幅 {trial['limited_targets']} 次。"
            + ("仿真目标达成。" if trial["success"] else "仿真目标未达成。") + trial["stop"])
    elif not native:
        add("传感器仿真", None, "请重新评估，比较原策略与传感器估算策略。")
    add("真机验证", None,
        ("倒立涉及头颈承重，尚无承载能力验证。" if goal == "invert" else "尚未验证俯卧和仰卧两种起身条件。")
        + "缺少关节负载、异常停止和受控真机测试记录。")
    return dict(schema="studio-hardware-check/v1", run_id=run["id"], checkpoint_id=checkpoint["id"],
                checkpoint_sha256=digest, goal=goal, checks=checks, sensor_bridge=trial, simulation_only=True,
                deployable=False, reason="仍缺少控制端接入和受控真机验收。" if native else "自主探索尚无匹配的 HD1910 控制接口和真机验证流程。")


if __name__ == "__main__":
    import torch
    data = torch.load(sys.argv[1], weights_only=True, map_location="meta", mmap=True)
    print(json.dumps(actor_dimensions(data["actor_state_dict"])))
