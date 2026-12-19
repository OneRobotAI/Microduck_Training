"""Validated public configuration. No user input becomes a shell fragment."""
import copy
import json
import math
from .official_task import ADAPTERS, SPECIAL


class StudioError(Exception):
    def __init__(self, error, status=400, detail=None):
        super().__init__(error)
        self.error, self.status, self.detail = error, status, detail


DEFAULTS = {"num_envs": 2048, "iterations": 1000, "save_interval": 50,
            "seed": 42, "learning_rate": 0.001}
BALANCE_RECIPE = "hd1910-single-leg"
SKILL_DEFAULTS = {"support_side": "left", "lift_height_m": 0.01, "hold_seconds": 3.0}
SKILL_LIMITS = {"support_side": ["left", "right"],
                "lift_height_m": {"min": 0.005, "max": 0.02, "step": 0.005},
                "hold_seconds": {"min": 1, "max": 5, "step": 1}}
RECIPES = [
    {"id": "hd1910-flat", "official_model": "official-alpha_walking", "title": "HD1910 平地行走", "description": "练习在平地站稳、向前行走和转向。先短试跑，确认环境能正常运行。",
     "catalog": {"category": "行走", "tags": ["平地", "基础步态", "转向"],
                 "preview_kind": "robot_model", "source_label": "项目内置",
                 "verification_state": "pipeline", "verification_label": "已完成短试跑",
                 "instructions": ["从双脚站立开始。", "根据速度目标练习行走和转向。", "训练后通过检查点评估观察实际步态。"]},
     "task_id": "Mjlab-Velocity-Flat-MicroDuck-HD1910", "experiment_name": "microduck_hd1910_velocity", "defaults": dict(DEFAULTS),
     "hardware": "Linux + NVIDIA CUDA 显卡；HD1910 舵机模型", "validation": "已通过 WSL / RTX 5060 Ti 的 64 环境、5 轮短试跑；只验证流程，不代表已经学会走路。"},
    {"id": "hd1910-rough", "title": "HD1910 起伏地形", "description": "练习在有起伏的地面保持平衡和行走。先完成同一配置的短试跑。",
     "catalog": {"category": "行走", "tags": ["起伏地形", "步态", "平衡"],
                 "preview_kind": "text", "source_label": "项目内置",
                 "verification_state": "unverified", "verification_label": "待 GPU 验证",
                 "instructions": ["在有起伏的地面练习行走。", "在速度目标与地形变化中保持身体稳定。", "目前提供任务说明，尚无经过本项目验证的实际回放。"]},
     "task_id": "Mjlab-Velocity-Rough-MicroDuck-HD1910", "experiment_name": "microduck_hd1910_velocity", "defaults": dict(DEFAULTS),
     "hardware": "Linux + NVIDIA CUDA 显卡；HD1910 舵机模型", "validation": "尚未在 GPU 上验证；训练后请先看回放，再决定是否用于机器人。"},
    {"id": BALANCE_RECIPE, "title": "HD1910 单脚平衡", "description": "选择支撑脚、另一只脚抬高多少和保持多久，训练完整的抬脚、保持和落脚动作。",
     "catalog": {"category": "平衡", "tags": ["单脚站立", "抬脚", "自选目标"],
                 "preview_kind": "balance_target", "source_label": "项目内置",
                 "verification_state": "pipeline", "verification_label": "已完成短试跑",
                 "instructions": ["先双脚站立，向支撑脚转移重心。", "抬起另一只脚，保持设定的高度和时间。", "落脚，恢复双脚支撑后才算完成一次动作。"]},
     "task_id": "Mjlab-Balance-Flat-MicroDuck-HD1910", "experiment_name": "microduck_hd1910_balance",
     "defaults": dict(DEFAULTS, num_envs=256, save_interval=25),
     "skill_defaults": dict(SKILL_DEFAULTS), "skill_limits": copy.deepcopy(SKILL_LIMITS),
     "hardware": "Linux + NVIDIA CUDA 显卡；HD1910 舵机模型",
     "validation": "已完成左右两组真实 GPU 短试跑、评估和导出；当前 5 轮策略为 0/8 成功，尚未学会动作，也未经过真机验证。"},
    {"id": "hd1910-velstand", "title": "HD1910 行走与倒地恢复", "official_model": "official-velstand",
     "description": "在起伏地形练习行走和倒地恢复。沿用官方 VelStand 任务，使用 HD1910 M6 执行器从头训练。",
     "catalog": {"category": "行走", "tags": ["起身", "倒地恢复", "官方任务"],
                 "preview_kind": "text", "source_label": "官方任务 · HD1910 适配",
                 "verification_state": "pipeline", "verification_label": "已完成短试跑",
                 "instructions": ["先完成 64 个环境、5 轮短试跑。", "正式训练保留官方恢复课程，不加载 XL330 权重。", "先在仿真中单独验证起身和步态。普通回放不保证出现倒地场景。"]},
     "task_id": "Mjlab-VelStand-Rough-MicroDuck-HD1910", "experiment_name": "microduck_hd1910_velstand",
     "defaults": dict(DEFAULTS, num_envs=512, iterations=3000, save_interval=100),
     "hardware": "Linux + NVIDIA CUDA · HD1910 普通脚掌",
     "validation": "使用非 Backlash 版 VelStand，未验证真机。导出为行走策略，安装前需核对站姿、关节及控制参数。"},
    {"id": "hd1910-standup", "title": "HD1910 独立起立",
     "description": "从坐姿平稳起身。训练保留官方混合姿态课程，评估从坐姿开始。",
     "catalog": {"category": "姿态", "tags": ["起身", "坐姿", "官方任务"],
                 "preview_kind": "text", "source_label": "官方任务 · HD1910 适配",
                 "verification_state": "pipeline", "verification_label": "已验证短试跑与导出",
                 "instructions": ["先完成 64 个环境、5 轮短试跑。", "观察从坐姿起身及保持站立的表现。", "导出到 stand 用途，需核对真机坐姿和切换条件。"]},
     "task_id": "Mjlab-StandUp-Flat-MicroDuck-HD1910", "experiment_name": "microduck_hd1910_standup",
     "defaults": dict(DEFAULTS, num_envs=512, iterations=3000, save_interval=100),
     "hardware": "Linux + NVIDIA CUDA · HD1910 普通脚掌",
     "validation": "已在 RTX 5060 Ti 验证 5 轮短试跑、坐姿评估和导出。尚未验证起立成功率或真机表现。"},
]
for task, spec in SPECIAL.items():
    roller = spec["roller"]
    title = spec["title"]
    RECIPES.append({
        "id": "hd1910-" + spec["slug"], "task_id": task, "title": "HD1910 " + title,
        "source_task": spec["source"], "requires_rollers": roller, "simulation_only": True,
        "official_model": "official-" + spec["published"] if spec["published"] else None,
        "description": f"使用官方{title}任务和 HD1910 M6 驱动进行仿真训练。",
        "experiment_name": ADAPTERS[task][2],
        "catalog": {"category": "滑轮" if roller else "姿态" if spec["slug"] == "sitstand" else "技巧",
                    "tags": [title, "HD1910", "仿真训练"], "preview_kind": "text",
                    "source_label": "官方任务 · HD1910 适配", "verification_state": "unverified",
                    "verification_label": "仅仿真", "instructions": ["先完成 5 轮短试跑。", "在仿真回放中检查动作。"]},
        "defaults": dict(DEFAULTS, num_envs=512, iterations=3000, save_interval=100),
        "hardware": "HD1910 · " + ("滑轮脚" if roller else "普通脚掌"),
        "validation": "仅供仿真，训练归档不可直接导入机器人。"
    })
RECIPE_BY_ID = {r["id"]: r for r in RECIPES}


def validate_skill(recipe_id, value):
    if not isinstance(recipe_id, str) or recipe_id not in RECIPE_BY_ID:
        raise StudioError("未知训练配方")
    if recipe_id != BALANCE_RECIPE:
        if value is not None:
            raise StudioError("行走配方不接受单脚平衡参数")
        return None
    if value is None:
        value = {}
    if not isinstance(value, dict) or set(value) - set(SKILL_DEFAULTS):
        raise StudioError("动作参数包含未知字段，或不是 JSON 对象")
    result = dict(SKILL_DEFAULTS, **value)
    if result["support_side"] not in ("left", "right"):
        raise StudioError("support_side 必须是 left 或 right")
    for name in ("lift_height_m", "hold_seconds"):
        number, limits = result[name], SKILL_LIMITS[name]
        if type(number) not in (int, float) or not limits["min"] <= number <= limits["max"] or not math.isfinite(number):
            raise StudioError(f"{name} 必须是 {limits['min']}–{limits['max']} 的有限数字")
        result[name] = float(number)
    return result


def skill_command_contract(skill):
    """Portable copy of engine balance_parameters contract; parity is tested.

    The Studio runtime need not have the engine's Python package installed.
    Update the version together with the engine when command semantics change.
    """
    skill = validate_skill(BALANCE_RECIPE, skill)
    return {
        "version": "microduck.single_leg_balance.v1",
        "actor_observation_size": 61, "action_size": 14, "control_hz": 50,
        "twist_slots": ["support_sign (+1 left, -1 right)",
                        "scheduled swing sole clearance (metres)",
                        "phase / 3 (0 init, 1 lift, 2 hold, 3 return)"],
        "phase_seconds": {"init": 1.0, "lift": 1.0,
                          "hold": skill["hold_seconds"], "return": 1.5},
        "return_includes_settle_seconds": .5,
        "cycle_seconds": skill["hold_seconds"] + 3.5,
        "head_body_commands": "Near-zero pose command padding; deployment uses zeros.",
        "runtime_adapter_required": True,
        "runtime_note": "A matching phase scheduler is required; this is not a velocity policy.",
        "hardware_validated": False, "skill": skill,
    }


def recipe_config(recipe_id, value, kind):
    if not isinstance(value, dict):
        raise StudioError("配置必须是 JSON 对象")
    return validate_config(dict(RECIPE_BY_ID[recipe_id]["defaults"], **value), kind)


def validate_config(config, kind):
    if kind not in ("smoke", "train"):
        raise StudioError("任务类型必须是 smoke 或 train")
    if not isinstance(config, dict) or set(config) - set(DEFAULTS):
        raise StudioError("配置包含未知字段，或不是 JSON 对象")
    result = dict(DEFAULTS, **config)
    for name, lower, upper in (("num_envs", 16, 16384), ("iterations", 1, 100000),
                               ("save_interval", 1, 10000), ("seed", 0, 2147483647)):
        value = result[name]
        if type(value) is not int or not lower <= value <= upper:
            raise StudioError(f"{name} 必须是 {lower}–{upper} 的整数")
    if result["num_envs"] % 4:
        raise StudioError("num_envs 必须是 4 的倍数（PPO 小批次约束）")
    lr = result["learning_rate"]
    if type(lr) not in (int, float) or not 0.000001 <= lr <= 0.01 or not math.isfinite(lr):
        raise StudioError("learning_rate 必须在 0.000001–0.01 之间")
    result["learning_rate"] = float(lr)
    if kind == "smoke":
        result.update(num_envs=64, iterations=5, save_interval=1)
    return result


_PARAM_GROUPS = [
    {"id": "ppo", "title": "PPO 优化", "params": [
        {"key": "agent.algorithm.num_learning_epochs", "label": "学习轮数", "type": "number",
         "default": 5, "min": 1, "max": 20, "step": 1, "integer": True,
         "help": "每批数据的 PPO 优化轮数；过大容易过拟合当前批次。"},
        {"key": "agent.algorithm.num_mini_batches", "label": "小批次数", "type": "number",
         "default": 4, "min": 1, "max": 16, "step": 1, "integer": True,
         "help": "每轮把数据切成多少小批；num_envs 必须能被它整除。"},
        {"key": "agent.algorithm.gamma", "label": "折扣因子 γ", "type": "number",
         "default": 0.99, "min": 0.8, "max": 0.9999, "step": 0.001,
         "help": "越大越看重长期回报。"},
        {"key": "agent.algorithm.lam", "label": "GAE λ", "type": "number",
         "default": 0.95, "min": 0.8, "max": 0.999, "step": 0.001,
         "help": "优势估计的偏差/方差权衡。"},
        {"key": "agent.algorithm.entropy_coef", "label": "熵奖励", "type": "number",
         "default": 0.01, "min": 0.0, "max": 0.1, "step": 0.001,
         "help": "越大探索越多；太大会学不会稳定步态。"},
        {"key": "agent.algorithm.desired_kl", "label": "目标 KL", "type": "number",
         "default": 0.01, "min": 0.001, "max": 0.1, "step": 0.001,
         "help": "自适应学习率用它约束策略更新幅度。"},
        {"key": "agent.algorithm.clip_param", "label": "裁剪系数", "type": "number",
         "default": 0.2, "min": 0.05, "max": 0.5, "step": 0.01,
         "help": "PPO 策略比率裁剪范围。"},
        {"key": "agent.algorithm.value_loss_coef", "label": "价值损失系数", "type": "number",
         "default": 1.0, "min": 0.0, "max": 5.0, "step": 0.1,
         "help": "价值网络损失的权重。"},
        {"key": "agent.algorithm.max_grad_norm", "label": "梯度裁剪", "type": "number",
         "default": 1.0, "min": 0.1, "max": 10.0, "step": 0.1,
         "help": "梯度范数上限，防止一次更新过大。"},
    ]},
    {"id": "network", "title": "网络结构", "params": [
        {"key": "agent.actor.hidden_dims", "label": "隐藏层维度", "type": "vector",
         "default": [512, 256, 128], "length": 3, "min": 16, "max": 2048,
         "help": "用逗号分隔，例如 512,256,128。改动越大越吃显存。"},
        {"key": "agent.actor.activation", "label": "激活函数", "type": "select",
         "default": "elu", "options": [{"value": "elu", "label": "ELU"},
                                       {"value": "relu", "label": "ReLU"},
                                       {"value": "tanh", "label": "Tanh"}],
         "help": "默认 ELU 与现有策略一致。"},
        {"key": "agent.num_steps_per_env", "label": "每环境步数", "type": "number",
         "default": 24, "min": 8, "max": 64, "step": 1, "integer": True,
         "help": "每次采样每个环境走多少步；越大越稳但更慢。"},
    ]},
    {"id": "rewards", "title": "奖励权重", "params": [
        {"key": "env.rewards.track_linear_velocity.weight", "label": "线速度跟踪", "type": "number",
         "default": 2.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "跟随前进/侧移速度目标。"},
        {"key": "env.rewards.track_angular_velocity.weight", "label": "角速度跟踪", "type": "number",
         "default": 2.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "跟随转向速度目标。"},
        {"key": "env.rewards.upright.weight", "label": "保持直立", "type": "number",
         "default": 2.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "躯干保持竖直。"},
        {"key": "env.rewards.pose.weight", "label": "姿态", "type": "number",
         "default": 1.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "贴合默认站姿。"},
        {"key": "env.rewards.body_ang_vel.weight", "label": "躯干角速度（惩罚）", "type": "number",
         "default": -0.05, "min": -10.0, "max": 10.0, "step": 0.01, "help": "抑制躯干乱晃，通常为负。"},
        {"key": "env.rewards.angular_momentum.weight", "label": "角动量（惩罚）", "type": "number",
         "default": -0.02, "min": -10.0, "max": 10.0, "step": 0.01, "help": "抑制整体旋转，通常为负。"},
        {"key": "env.rewards.dof_pos_limits.weight", "label": "关节限位（惩罚）", "type": "number",
         "default": -1.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "靠近关节限位时惩罚。"},
        {"key": "env.rewards.action_rate_l2.weight", "label": "动作平滑（惩罚）", "type": "number",
         "default": -0.1, "min": -10.0, "max": 10.0, "step": 0.01, "help": "抑制相邻两步动作突变。"},
        {"key": "env.rewards.air_time.weight", "label": "腾空时间", "type": "number",
         "default": 3.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "鼓励抬脚腾空，形成步幅。"},
        {"key": "env.rewards.foot_clearance.weight", "label": "离地高度（惩罚）", "type": "number",
         "default": -2.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "偏离目标离地高度时惩罚。"},
        {"key": "env.rewards.foot_swing_height.weight", "label": "摆腿高度（惩罚）", "type": "number",
         "default": -0.25, "min": -10.0, "max": 10.0, "step": 0.05, "help": "摆动腿高度偏差惩罚。"},
        {"key": "env.rewards.foot_slip.weight", "label": "脚底打滑（惩罚）", "type": "number",
         "default": -0.1, "min": -10.0, "max": 10.0, "step": 0.01, "help": "支撑脚滑动惩罚。"},
        {"key": "env.rewards.self_collisions.weight", "label": "自碰撞（惩罚）", "type": "number",
         "default": -1.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "身体部件互相穿插惩罚。"},
        {"key": "env.rewards.head_pose_tracking.weight", "label": "头部姿态跟踪", "type": "number",
         "default": 2.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "跟随头部姿态目标。"},
        {"key": "env.rewards.body_pose_tracking.weight", "label": "身体姿态跟踪", "type": "number",
         "default": 0.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "跟随身体姿态目标。"},
        {"key": "env.rewards.head_pose_bias.weight", "label": "头部偏置", "type": "number",
         "default": 0.0, "min": -10.0, "max": 10.0, "step": 0.1, "help": "可选的头部偏置项，默认关闭。"},
    ]},
    {"id": "randomization", "title": "域随机化", "params": [
        {"key": "env.events.push_robot.params.velocity_range.x", "label": "推力范围 X (m/s)", "type": "range",
         "default": [-0.3, 0.3], "min": -2.0, "max": 2.0, "step": 0.05, "help": "每次重置施加的前后向扰动。"},
        {"key": "env.events.push_robot.params.velocity_range.y", "label": "推力范围 Y (m/s)", "type": "range",
         "default": [-0.3, 0.3], "min": -2.0, "max": 2.0, "step": 0.05, "help": "每次重置施加的左右向扰动。"},
        {"key": "env.events.foot_friction.params.ranges", "label": "脚底摩擦系数", "type": "range",
         "default": [0.7, 1.3], "min": 0.1, "max": 3.0, "step": 0.05, "help": "不同地面摩擦，增强鲁棒性。"},
        {"key": "env.events.encoder_bias.params.bias_range", "label": "编码器偏置 (rad)", "type": "range",
         "default": [-0.015, 0.015], "min": -0.1, "max": 0.1, "step": 0.001, "help": "模拟关节零位误差。"},
        {"key": "env.events.randomize_com.params.ranges", "label": "质心偏移 (m)", "type": "range",
         "default": [-0.003, 0.003], "min": -0.05, "max": 0.05, "step": 0.001, "help": "随机化躯干质心。"},
        {"key": "env.events.randomize_mass_inertia.params.alpha_range", "label": "质量/惯量比例", "type": "range",
         "default": [-0.02564664719377529, 0.024395082084716024], "min": -0.2, "max": 0.2, "step": 0.005,
         "help": "按比例缩放质量与惯量。"},
        {"key": "env.events.randomize_joint_friction.params.scale_range", "label": "关节摩擦比例", "type": "range",
         "default": [0.9, 1.1], "min": 0.5, "max": 1.5, "step": 0.01, "help": "缩放关节摩擦。"},
        {"key": "env.events.randomize_armature.params.ranges", "label": "电枢比例", "type": "range",
         "default": [0.9, 1.1], "min": 0.5, "max": 1.5, "step": 0.01, "help": "缩放转子惯量（电枢）。"},
    ]},
]
PARAM_GROUPS = copy.deepcopy(_PARAM_GROUPS)
PARAM_BY_KEY = {p["key"]: p for group in PARAM_GROUPS for p in group["params"]}


def _number(key, label, default, help_text, low=0, high=20, step=.1):
    return dict(key=key, label=label, default=default, type="number",
                min=low, max=high, step=step, help=help_text)


def motion_groups(task, hold=.5):
    if task not in ("tracking", "invert", "recover"):
        raise StudioError("未知动作训练类型")
    groups = copy.deepcopy(PARAM_GROUPS)
    by_id = {g["id"]:g for g in groups}
    randomization = by_id["randomization"]
    randomization["params"] = [p for p in randomization["params"] if ".push_robot." not in p["key"]]
    common = {"action_rate_l2","dof_pos_limits","self_collisions"}
    rewards = []
    if task == "tracking":
        common.update(("upright","body_ang_vel","angular_momentum"))
        rewards.append(_number("env.rewards.motion_tracking.weight","关节轨迹跟踪",12.,
                              "调高更重视还原每个关节的目标角度，过高可能牺牲站立稳定性。",0,40))
    else:
        timing = [_number("goal.stand","站稳时间（秒）",1.,"双脚落地且躯干稳定的连续时长。中断后重新计时。",.2,5,.02),
                  _number("goal.duration","每次尝试时长（秒）",10,"训练和评估共用的单次时限。时限应给翻身和起身留出时间。",3,30,.02)]
        prefix = "env.rewards.exploration.params."
        if task == "invert":
            timing.insert(0,_number("goal.hold","倒立保持时间（秒）",hold,
                                    "从头部接触地面且双脚离地的稳定倒置姿态开始连续计时。",.2,3,.02))
            rewards.extend([
                _number(prefix+"invert_weight","倒立奖励",1.5,"调高会更积极地尝试翻转躯干，过大可能鼓励快速翻倒。"),
                _number(prefix+"hold_weight","倒立保持奖励",3.,"奖励稳定倒立和连续保持进度。过高可能推迟起身。")])
        groups.insert(0,dict(id="timing", title="目标与时长", params=timing))
        rewards.extend([
            _number(prefix+"rise_weight","起身奖励",2.,"鼓励躯干升高并恢复直立。倒立任务需先完成保持阶段。"),
            _number(prefix+"balance_weight","站稳奖励",5.,"奖励双脚着地、躯干直立且速度较低的姿态。"),
            _number(prefix+"stand_weight","持续站稳奖励",6.,"增加连续站稳的收益，减少站起来后马上跌倒的情况。")])
    for p in by_id["rewards"]["params"]:
        if p["key"].split(".")[2] in common:
            if task != "tracking" and ".self_collisions." in p["key"]:
                p["default"] = -.1
            if p["default"] < 0:
                p["max"] = 0.
            rewards.append(p)
    by_id["rewards"]["params"] = rewards
    return groups


def schema_for(recipe_id, task=None, hold=.5):
    if not isinstance(recipe_id, str) or recipe_id not in RECIPE_BY_ID:
        raise StudioError("未知训练配方")
    if task:
        if recipe_id != "hd1910-flat":
            raise StudioError("动作任务需要 HD1910 平地环境")
        return {"recipe_id":recipe_id, "groups":motion_groups(task, hold)}
    # VelStand has a phase-dependent reward curriculum, unlike the walking schema.
    groups = [] if RECIPE_BY_ID[recipe_id]["task_id"] in ADAPTERS else PARAM_GROUPS
    return {"recipe_id": recipe_id, "groups": copy.deepcopy(groups)}


def validate_overrides(overrides, task=None):
    if overrides is None:
        return {}
    if not isinstance(overrides, dict):
        raise StudioError("overrides 必须是 JSON 对象")
    allowed_params = (PARAM_BY_KEY if not task else
               {p["key"]:p for g in motion_groups(task) for p in g["params"]})
    if len(overrides) > len(allowed_params):
        raise StudioError("overrides 参数过多")
    result = {}
    for key, value in overrides.items():
        spec = allowed_params.get(key) if isinstance(key, str) else None
        if spec is None:
            raise StudioError(f"未知训练参数：{key!r}")
        kind = spec["type"]
        if kind == "number":
            if type(value) not in (int, float) or not math.isfinite(value):
                raise StudioError(f"{spec['label']} 必须是有限数字")
            if not spec["min"] <= value <= spec["max"]:
                raise StudioError(f"{spec['label']} 必须在 {spec['min']}–{spec['max']} 之间")
            if key.startswith("goal.") and abs(value*50-round(value*50)) > 1e-6:
                raise StudioError("时长需要是 0.02 秒的整数倍")
            if spec.get("integer"):
                if isinstance(value, float) and not value.is_integer():
                    raise StudioError(f"{spec['label']} 必须是整数")
                result[key] = int(value)
            else:
                result[key] = float(value)
        elif kind == "range":
            if (not isinstance(value, (list, tuple)) or len(value) != 2
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in value)):
                raise StudioError(f"{spec['label']} 需要两个有限数字")
            low, high = float(value[0]), float(value[1])
            if low > high:
                raise StudioError(f"{spec['label']} 的最小值不能大于最大值")
            if not spec["min"] <= low <= spec["max"] or not spec["min"] <= high <= spec["max"]:
                raise StudioError(f"{spec['label']} 必须在 {spec['min']}–{spec['max']} 之间")
            result[key] = [low, high]
        elif kind == "select":
            allowed = [option["value"] for option in spec["options"]]
            if value not in allowed:
                raise StudioError(f"{spec['label']} 必须是 {allowed} 之一")
            result[key] = value
        elif kind == "vector":
            if (not isinstance(value, (list, tuple)) or len(value) != spec["length"]
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in value)):
                raise StudioError(f"{spec['label']} 需要 {spec['length']} 个整数")
            items = []
            for v in value:
                if isinstance(v, float) and not v.is_integer():
                    raise StudioError(f"{spec['label']} 需要整数")
                n = int(v)
                if not spec["min"] <= n <= spec["max"]:
                    raise StudioError(f"{spec['label']} 每项必须在 {spec['min']}–{spec['max']} 之间")
                items.append(n)
            result[key] = items
    return result


def validate_profile(profile):
    if profile is None:
        return None
    if not isinstance(profile, dict) or profile.get("schema") != "microduck-studio-duck-profile/v1":
        raise StudioError("档案 schema 必须是 microduck-studio-duck-profile/v1")
    allowed = {"schema", "exported_at", "note", "duck", "body", "imu", "joints", "servo", "walk_model", "policy_global", "voltage"}
    if set(profile) - allowed:
        raise StudioError("档案包含未知的顶层字段")
    try:
        encoded = json.dumps(profile, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, RecursionError):
        raise StudioError("档案包含非有限数字或无效 JSON 值") from None
    if len(encoded) > 65536:
        raise StudioError("档案不得超过 64 KiB")

    def walk(value, depth=0):
        if depth > 10:
            raise StudioError("档案嵌套过深")
        if isinstance(value, dict):
            if len(value) > 128:
                raise StudioError("档案对象字段过多")
            for key, child in value.items():
                if not isinstance(key, str) or len(key) > 100:
                    raise StudioError("档案字段名无效")
                walk(child, depth + 1)
        elif isinstance(value, list):
            if len(value) > 256:
                raise StudioError("档案数组过长")
            for child in value:
                walk(child, depth + 1)
        elif isinstance(value, str):
            if len(value) > 4096 or any(ord(c) < 32 and c not in "\n\r\t" for c in value):
                raise StudioError("档案文本无效或过长")
        elif type(value) in (int, float):
            if abs(value) > 1e12 or not math.isfinite(value):
                raise StudioError("档案数字超出范围")
        elif value is not None and type(value) is not bool:
            raise StudioError("档案值类型无效")

    walk(profile)
    for key in ("duck", "body", "imu", "servo", "walk_model", "policy_global", "voltage"):
        if profile.get(key) is not None and not isinstance(profile[key], dict):
            raise StudioError(f"档案 {key} 必须是对象或 null")
    for key, value in (profile.get("body") or {}).items():
        if key.endswith("_g") and value is not None and (type(value) not in (int, float) or not 0 < value <= 10000):
            raise StudioError("档案重量必须在 0–10000 克之间")
    quat = (profile.get("imu") or {}).get("mount_quat_wxyz")
    if (profile.get("imu") or {}).get("verified") is not None and type(profile["imu"]["verified"]) is not bool:
        raise StudioError("IMU verified 必须是布尔值或 null")
    if quat is not None and (not isinstance(quat, list) or len(quat) != 4 or
                             any(type(v) not in (int, float) for v in quat) or
                             not 0.8 <= sum(v * v for v in quat) <= 1.2):
        raise StudioError("IMU 四元数必须包含 4 个归一化有限数字")
    joints = profile.get("joints")
    if joints is not None:
        if not isinstance(joints, list) or len(joints) > 32:
            raise StudioError("关节档案必须是最多 32 项的数组")
        ids = set()
        for joint in joints:
            if not isinstance(joint, dict):
                raise StudioError("关节档案必须是对象")
            jid = joint.get("id")
            if jid is not None:
                if type(jid) is not int or not 1 <= jid <= 253 or jid in ids:
                    raise StudioError("关节 ID 必须唯一且在 1–253 之间")
                ids.add(jid)
            if joint.get("direction") is not None and (type(joint["direction"]) not in (int, float) or joint["direction"] not in (-1, 1)):
                raise StudioError("关节方向必须为 -1 或 1")
            for key in ("min_rad", "max_rad"):
                if joint.get(key) is not None and (type(joint[key]) not in (int, float) or abs(joint[key]) > 4 * math.pi):
                    raise StudioError("关节角度超出范围")
            if joint.get("min_rad") is not None and joint.get("max_rad") is not None and joint["min_rad"] >= joint["max_rad"]:
                raise StudioError("关节最小角必须小于最大角")
    voltage = profile.get("voltage") or {}
    if set(voltage) - {"adapt", "nominal_v", "mult"}:
        raise StudioError("电压档案包含未知字段")
    if voltage.get("adapt") is not None and type(voltage["adapt"]) is not bool:
        raise StudioError("电压 adapt 必须是布尔值或 null")
    for key, upper in (("nominal_v", 30), ("mult", 10)):
        value = voltage.get(key)
        if value is not None and (type(value) not in (int, float) or not 0 < value <= upper):
            raise StudioError("电压档案数值超出范围")
    return copy.deepcopy(profile)
