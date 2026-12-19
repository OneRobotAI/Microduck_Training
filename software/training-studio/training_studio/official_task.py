"""Register reviewed official tasks in an isolated HD1910 engine process."""
from pathlib import Path
import runpy
import sys

SOURCE = "Mjlab-VelStand-Rough-MicroDuck"
TASK = SOURCE + "-HD1910"


STAND = "Mjlab-StandUp-Flat-MicroDuck-HD1910"
# Only these reviewed configurations may become executable. Catalog data is untrusted.
ADAPTERS = {
    TASK: ("rough", "walk", "microduck_hd1910_velstand"),
    STAND: ("flat", "stand", "microduck_hd1910_standup"),
}


# recipe slug, source suffix, title, command generator, published file stem, roller feet
ACTIONS = [
    ("sitstand", "SitStand-Flat", "坐下与站起", "SitStandCommandCfg", "alpha_sitstand", False),
    ("pick", "GroundPick-Flat", "低头捡取", "GroundPickPhaseCommandCfg", "alpha_ground_pick", False),
    ("kick-left", "BallKick-Flat", "左脚踢球", "VelocityCommandCommandOnlyCfg", "ball_kick_left", False),
    ("kick-right", "BallKick-Flat", "右脚踢球", "VelocityCommandCommandOnlyCfg", "ball_kick_right", False),
    ("roll", "Roulade-Flat", "前滚翻", "VelocityCommandCommandOnlyCfg", "roulade", False),
    ("roller", "Velocity-Flat", "滑轮滑行", "RelativeHeadingVelocityCommandCfg", "roller", True),
    ("crouch", "RollerCrouch-Flat", "滑轮下蹲", "GroundPickPhaseCommandCfg", "roller_crouch", True),
    ("slope", "RollerSlope-Flat", "滑轮下坡", "RelativeHeadingVelocityCommandCfg", None, True),
    ("roller-up", "RollerStandUp-Flat", "滑轮起身", "VelocityCommandCommandOnlyCfg", "roller_stand_up", True),
    ("spin", "Spin-Flat", "滑轮原地旋转", "GroundPickPhaseCommandCfg", None, True),
    ("swizzle", "Velocity-Swizzle", "葫芦滑行", "RelativeHeadingVelocityCommandCfg", None, True),
]
SPECIAL = {}
for slug, family, title, command, published, roller in ACTIONS:
    source = f"Mjlab-{family}-MicroDuck" + ("-Rollers" if slug == "roller" else "")
    foot = slug.split("-")[1] if slug.startswith("kick-") else None
    task = source + ("-" + foot.title() if foot else "") + "-HD1910"
    SPECIAL[task] = dict(slug=slug, source=source, title=title, command=command,
                         published=published, roller=roller, foot=foot)
    ADAPTERS[task] = ("flat", None, "microduck_hd1910_" + slug.replace("-", "_"))


def source_id(task):
    return SPECIAL.get(task, {}).get("source", task.removesuffix("-HD1910"))


def check_special(cfg, baseline, task):
    from mjlab_microduck.studio_contract import build_contract
    spec = SPECIAL[task]
    command = cfg.commands["twist"]
    if type(command).__name__ != spec["command"]:
        raise ValueError("任务指令类型已变化")
    terms = cfg.observations["actor"].terms
    if list(terms) != list(baseline.observations["actor"].terms):
        raise ValueError("任务观测布局与行走基线不一致")
    for name, key, dim in (("head_pose", "head_command", 4), ("body_pose", "body_command", 6)):
        term = terms[key]
        if name in cfg.commands:
            if term.params.get("command_name") != name:
                raise ValueError("任务指令与观测不匹配")
        elif term.func.__name__ != "zero_command_padding" or term.params.get("dim") != dim:
            raise ValueError("缺少零填充的指令通道")
    # Compare the actual kinematics, not an invented set of runtime commands.
    from copy import deepcopy
    check = deepcopy(baseline)
    check.scene.entities["robot"] = cfg.scene.entities["robot"]
    check.actions = cfg.actions
    check.observations = cfg.observations
    base = "Mjlab-Velocity-Flat-MicroDuck-HD1910"
    check_contract(build_contract(check, base), build_contract(baseline, base), "walk",
                   cfg.decimation * cfg.sim.mujoco.timestep)


def check_contract(contract, reference, slot, dt):
    # Reuse the same hardware digest, dimensions and joint checks as export.
    runpy.run_path(str(Path(__file__).with_name("deploy_package.py")))["_validate_basics"](contract)
    if contract["slot"] != slot or contract["model"]["joints"] != reference["model"]["joints"]:
        raise ValueError("用途、关节或站姿不匹配")
    if list(contract["observations"]["terms"]) != list(reference["observations"]["terms"]):
        raise ValueError("观测顺序不匹配")
    if contract["actions"] != reference["actions"] or abs(dt - .02) > 1e-8:
        raise ValueError("关节动作或控制周期不匹配")
    if contract["model"]["actuators"] != reference["model"]["actuators"]:
        raise ValueError("执行器参数不匹配")


def roller_leg_indices(cfg):
    # The three pose rewards consume servo-only tensors, without passive wheels.
    servo = [0, 1, 2, 3, 4, 9, 10, 11, 12, 13]
    for key in ("pose_stand_legs", "pose_stand_l1", "standing_composite"):
        params = cfg.rewards[key].params
        if params["joint_indices"] not in (servo, [0, 1, 2, 3, 4, 11, 12, 13, 14, 15]):
            raise ValueError("滑轮起身腿部关节布局已变化")
        params["joint_indices"] = servo.copy()


def register(task):
    terrain, slot, experiment = ADAPTERS[task]
    source = source_id(task)
    base = f"Mjlab-Velocity-{terrain.title()}-MicroDuck-HD1910"
    import mjlab_microduck.tasks  # populate registry
    from mjlab.tasks.registry import (load_env_cfg, load_rl_cfg, load_runner_cls,
                                      register_mjlab_task)
    from mjlab_microduck.studio_contract import build_contract

    def adapt(play):
        # Registry loads return deep copies. Keep VelStand's full collision geometry.
        foot = SPECIAL.get(task, {}).get("foot")
        if foot:
            from mjlab_microduck.tasks.microduck_ball_kick_env_cfg import make_microduck_ball_kick_env_cfg
            from copy import deepcopy
            cfg = deepcopy(make_microduck_ball_kick_env_cfg(play=play, kick_foot=foot))
        else:
            cfg = load_env_cfg(source, play=play)
        baseline = load_env_cfg(base, play=play)
        robot = cfg.scene.entities["robot"]
        robot.articulation.actuators = baseline.scene.entities["robot"].articulation.actuators
        if task in SPECIAL:
            if SPECIAL[task]["slug"] == "roller-up":
                roller_leg_indices(cfg)
            check_special(cfg, baseline, task)
            return cfg
        check_contract(build_contract(cfg, task), build_contract(baseline, base),
                       slot, cfg.decimation * cfg.sim.mujoco.timestep)
        return cfg

    rl = load_rl_cfg(source)
    rl.experiment_name = experiment
    rl.logger = "tensorboard"
    register_mjlab_task(task, adapt(False), adapt(True), rl, load_runner_cls(source))


def probe():
    from mjlab.tasks.registry import list_tasks
    reports = {}
    for task in ADAPTERS:
        try:
            if source_id(task) not in list_tasks():
                raise ValueError("本地训练引擎缺少对应的官方源码任务")
            register(task)
            reports[task] = {"ok": True, "slot": ADAPTERS[task][1]}
        except Exception as exc:
            reports[task] = {"ok": False, "error": str(exc)[:240]}
    return reports


def engine_command(argv, task):
    if task not in ADAPTERS:
        return argv
    index = argv.index("python") + 1
    return [*argv[:index], str(Path(__file__).resolve()), *argv[index:]]


if __name__ == "__main__":
    motion = None
    if sys.argv[1] == "--motion":
        motion = Path(sys.argv[2])
        del sys.argv[1:3]
    if sys.argv[1] == "--robot":
        import mjlab_microduck.tasks  # populate registry before resolving the robot
        from mjlab_microduck.robot import microduck_constants as constants
        constants.MICRODUCK_WALK_XML = Path(sys.argv[2])
        del sys.argv[1:3]
        from mjlab.tasks.registry import load_env_cfg
        task = sys.argv[3] if sys.argv[1] == "-m" else sys.argv[2]
        cfg = load_env_cfg(task, play=sys.argv[1].endswith("evaluate.py"))
        spec_fn = cfg.scene.entities["robot"].spec_fn
        if spec_fn is not constants.get_walk_spec:
            raise SystemExit("当前任务未使用自定义行走模型")
        mass = spec_fn().compile().body_mass.sum()
        print(f"Studio robot {constants.MICRODUCK_WALK_XML.parent.name} mass={mass:.7f}", flush=True)
    elif not motion:
        register(sys.argv[3] if sys.argv[1] == "-m" else sys.argv[2])
    if motion:
        import mjlab_microduck.tasks
        import motion_task
        i = 3 if sys.argv[1] == "-m" else 2
        if sys.argv[i] != motion_task.BASE:
            raise SystemExit("Motion tracking requires the flat robot")
        import json
        clip = json.loads(motion.read_text())
        if clip.get("goal"):
            import exploration_task
            exploration_task.install(clip)
            sys.argv[i] = exploration_task.TASK
        else:
            motion_task.install(motion)
            sys.argv[i] = motion_task.TASK
    # Forward only Studio's four trusted entry points, preserving their argument parsers.
    if sys.argv[1] == "-m" and sys.argv[2] in ("mjlab_microduck.studio_train", "mjlab_microduck.studio_contract"):
        sys.argv = sys.argv[2:]
        runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
    elif sys.argv[1] in ("scripts/export.py", str(Path(__file__).with_name("evaluate.py"))):
        sys.argv = sys.argv[1:]
        runpy.run_path(sys.argv[0], run_name="__main__")
    else:
        raise SystemExit("Unsupported Studio entry point")
