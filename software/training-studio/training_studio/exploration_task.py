"""Tensorized phase rewards for inversion and ground recovery, simulation only."""
import math
import torch
from mjlab.managers.observation_manager import ObservationTermCfg
from mjlab.managers.reward_manager import RewardTermCfg

TASK = "Mjlab-StudioExplore-Flat-MicroDuck-HD1910"
SOURCE = "Mjlab-Roulade-Flat-MicroDuck"


def progress(env):
    if not hasattr(env, "_studio_progress"):
        env._studio_progress = torch.zeros((env.num_envs, 4), device=env.device)
    return env._studio_progress


def observation(env):
    state = progress(env)
    state[env.episode_length_buf == 0] = 0
    return torch.stack((state[:, 0]/HOLD, state[:, 1]/STAND), dim=-1)


def advance(state, inverted, standing, hold, stand, recover):
    # Completed inversion stays latched; momentary contact cannot skip a phase.
    phase = state[:, 0]
    ready = (phase >= hold) | recover
    phase.copy_(torch.where(ready, float(hold), (phase+1)*inverted))
    state[:, 1] = ((state[:, 1]+1)*standing*ready).clamp_max(stand)
    state[:, 2:] = torch.maximum(state[:, 2:], state[:, :2])
    return ready


def reward(env, invert_weight=1.5, hold_weight=3., rise_weight=2., balance_weight=5., stand_weight=6.):
    robot = env.scene["robot"].data
    sensors = env.scene.sensors
    up = -robot.projected_gravity_b[:,2]
    height = robot.root_link_pos_w[:,2] - env.scene.terrain.env_origins[:,2]
    angular = robot.root_link_ang_vel_b.norm(dim=1)
    speed = robot.root_link_lin_vel_w.norm(dim=1)
    head = sensors["head_ground_contact"].data.found.reshape(env.num_envs,-1).gt(0).any(dim=1)
    feet = sensors["feet_ground_contact"].data.found.reshape(env.num_envs,-1).gt(0)
    inverted = head & ~feet.any(dim=1) & (up <= -.8660254) & (angular < 1.5) & (speed < .25)
    stable = feet.all(dim=1) & ~head & (up >= .95) & (height > .095) & (angular < 1.) & (speed < .15)
    state = progress(env)
    ready = advance(state, inverted, stable, HOLD, STAND, RECOVER)
    seeking = (1-up)*invert_weight + head.float() + hold_weight*(inverted.float() + state[:,0]/HOLD)
    rising = 5. + rise_weight*(1+up+(height/.12).clamp(0,1)) + stable*balance_weight + state[:,1]/STAND*stand_weight
    return torch.nan_to_num(torch.where(ready, rising, seeking), nan=0., posinf=0., neginf=0.)


def install(clip):
    global HOLD, STAND, RECOVER, STEPS, INPUT_DIM
    INPUT_DIM = clip.get("input_dim", 50)
    if INPUT_DIM not in (50, 61):
        raise ValueError("未知策略输入布局")
    from mjlab.tasks.registry import load_env_cfg, load_rl_cfg, load_runner_cls, register_mjlab_task
    from official_task import check_special
    RECOVER = clip["goal"] == "recover"
    HOLD = max(1,round(clip["spec"]["hold"]*50))
    STEPS = round(clip["spec"]["duration"]*50)
    STAND = round(clip["spec"]["stand"]*50)

    def adapt(play):
        cfg = load_env_cfg(SOURCE, play=play)
        base = load_env_cfg("Mjlab-Velocity-Flat-MicroDuck-HD1910", play=play)
        cfg.scene.entities["robot"].articulation.actuators = base.scene.entities["robot"].articulation.actuators
        check_special(cfg, base, SOURCE+"-HD1910")
        cfg.episode_length_s = (STEPS + 1)/50
        cfg.curriculum.clear()
        if RECOVER:
            cfg.events.pop("set_roulade_state")
            reset = load_env_cfg("Mjlab-StandUp-Flat-MicroDuck").events["set_ground_state"]
            reset.params.update(sitting_prob=0., standing_prob=0., face_down_prob=.5, face_up_prob=.5)
            cfg.events["set_ground_state"] = reset
        else:
            cfg.events["set_roulade_state"].params.update(standing_prob=1.,midroll_prob=0.,
                                                          forward_vel_range=(0.,0.))
        for name, group in cfg.observations.items():
            if name == "actor" and INPUT_DIM == 61:
                from copy import deepcopy
                from mjlab_microduck.tasks.mdp import zero_command_padding
                group.terms = deepcopy(base.observations["actor"].terms)
                if list(group.terms) != ["base_ang_vel", "projected_gravity", "joint_pos", "joint_vel",
                                        "actions", "command", "head_command", "body_command"]:
                    raise ValueError("HD1910 策略观测顺序发生变化")
                for term, width in (("command", 3), ("head_command", 4), ("body_command", 6)):
                    group.terms[term] = ObservationTermCfg(func=zero_command_padding, params={"dim": width})
                continue
            # The critic keeps phase information and resets the reward counters.

            for key in ("command","head_command","body_command"):
                group.terms.pop(key,None)
            group.terms["phase"] = ObservationTermCfg(func=observation)
        keep = {"action_rate_l2","dof_pos_limits","self_collisions","joint_torque_rate_l2"}
        cfg.rewards = {k:v for k,v in cfg.rewards.items() if k in keep}
        cfg.rewards["exploration"] = RewardTermCfg(
            func=reward, weight=2., params=dict(invert_weight=1.5, hold_weight=3.,
                                              rise_weight=2., balance_weight=5., stand_weight=6.))
        cfg.viewer.distance = .75
        cfg.viewer.elevation = -12.
        return cfg

    agent = load_rl_cfg(SOURCE)
    # Original mirror loss indexes velocity commands removed from the phase observations.
    agent.algorithm.symmetry_cfg = None
    register_mjlab_task(TASK, adapt(False), adapt(True), agent, load_runner_cls(SOURCE))
