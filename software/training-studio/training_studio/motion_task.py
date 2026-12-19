"""Reference-conditioned motion tracking in a Studio-owned engine process."""
import json
import torch
from mjlab.managers.observation_manager import ObservationTermCfg
from mjlab.managers.reward_manager import RewardTermCfg

TASK = "Mjlab-StudioMotion-Flat-MicroDuck-HD1910"
BASE = "Mjlab-Velocity-Flat-MicroDuck-HD1910"


def reference(env, ahead=0):
    if not hasattr(env, "_studio_frames"):
        asset = env.scene["robot"]
        ids, names = asset.find_joints(CLIP["names"], preserve_order=True)
        if list(names) != CLIP["names"]:
            raise ValueError("Motion joint map does not match robot")
        env._studio_ids = ids
        env._studio_frames = torch.tensor(CLIP["frames"], device=env.device, dtype=torch.float32)[:, :14]
    frames = env._studio_frames
    # Stagger training environments at neutral segment boundaries. A fall
    # early in the routine must not starve later segments of training data.
    phase = (env.episode_length_buf + ahead) * (env.step_dt * CLIP["fps"])
    if env.num_envs > 1:
        if not hasattr(env, "_studio_offset"):
            starts = torch.tensor([s["start"] for s in CLIP["segments"]], device=env.device)
            env._studio_offset = starts[torch.arange(env.num_envs, device=env.device) % len(starts)]
        phase = (phase + env._studio_offset) % (len(frames)-1)
    else:
        phase = phase.clamp(0, len(frames)-1)
    i = phase.long().clamp_max(len(frames)-2)
    return torch.lerp(frames[i], frames[i+1], (phase-i).unsqueeze(-1))


def goals(env):
    return torch.cat((reference(env), reference(env, 5)), dim=1)


def errors(env):
    target = reference(env)
    return env.scene["robot"].data.joint_pos[:, env._studio_ids] - target


def match(env):
    # A still leg must not hide a missed nod. Score each joint independently.
    diff = errors(env)
    return torch.exp(-diff.square() / .0225).mean(dim=1)


def install(path):
    global CLIP
    CLIP = json.loads(path.read_text())
    from mjlab.tasks.registry import load_env_cfg, load_rl_cfg, load_runner_cls, register_mjlab_task

    def adapt(play):
        cfg = load_env_cfg(BASE, play=play)
        cfg.episode_length_s = CLIP["spec"]["duration"] + .4
        for group in cfg.observations.values():
            for name in ("command", "head_command", "body_command"):
                group.terms.pop(name, None)
            group.terms["motion_targets"] = ObservationTermCfg(func=goals)
        cfg.curriculum.clear()
        cfg.events.pop("push_robot", None)
        keep = {"upright", "body_ang_vel", "angular_momentum", "dof_pos_limits",
                "action_rate_l2", "self_collisions"}
        cfg.rewards = {k:v for k,v in cfg.rewards.items() if k in keep}
        cfg.rewards["motion_tracking"] = RewardTermCfg(func=match, weight=12.)
        cfg.viewer.distance = .7
        cfg.viewer.lookat = (0., 0., .05)
        cfg.viewer.elevation = -15.
        return cfg

    register_mjlab_task(TASK, adapt(False), adapt(True), load_rl_cfg(BASE), load_runner_cls(BASE))
