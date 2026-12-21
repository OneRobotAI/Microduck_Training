"""HD1910 observation bridge for simulation. No motor transport."""
import math

if __package__:
    from .deploy_package import JOINT_NAMES, CONTROL_HZ
else:
    from deploy_package import JOINT_NAMES, CONTROL_HZ


class RejectedFrame(ValueError):
    pass


class ExplorationBridge:
    """Consume pre-normalization HD1910 frames at 50 Hz, one instance per trial."""

    def __init__(self, names, home, limits, hold, stand, recover):
        if tuple(names) != tuple(JOINT_NAMES) or len(home) != 14 or len(limits) != 14:
            raise ValueError("HD1910 关节布局不匹配")
        if any(not all(map(math.isfinite, (lo, center, hi))) or not lo <= center <= hi
               for center, (lo, hi) in zip(home, limits)):
            raise ValueError("关节零位或范围无效")
        if min(hold, stand) < 1:
            raise ValueError("阶段时长无效")
        self.home, self.limits = home, limits
        self.hold, self.stand, self.recover = hold, stand, recover
        # 100 ms confirmation window before counting sustained orientation.
        self.confirm = round(.1 * CONTROL_HZ)
        self.hold_ticks = self.stand_ticks = 0
        self.last = None
        self.inverted = self.upright = self.clips = 0
        self.stopped = False

    def reject(self, reason):
        self.stopped = True
        raise RejectedFrame(reason)

    def observe(self, frame, timestamp):
        if self.stopped or len(frame) != 61 or not all(map(math.isfinite, frame)):
            self.reject("观测无效或控制已停止")
        if not math.isfinite(timestamp) or (self.last is not None and
                not 0 < timestamp - self.last <= 1.5 / CONTROL_HZ):
            self.reject("帧乱序或丢帧")
        if not .8 <= math.hypot(*frame[3:6]) <= 1.2:
            self.reject("重力向量异常")
        if self.last is not None:
            up, angular = -frame[5], math.hypot(*frame[:3])
            # The contact and root velocity terms are deliberately unavailable.
            ready = self.recover or self.inverted == self.hold
            if ready:
                self.inverted = self.hold
            elif up <= -.8660254 and angular < 1.5:
                self.hold_ticks += 1
                self.inverted = max(0, self.hold_ticks - self.confirm)
            else:
                self.inverted = self.hold_ticks = 0
            if ready and up >= .95 and angular < 1.0:
                self.stand_ticks += 1
                self.upright = min(self.stand, max(0, self.stand_ticks - self.confirm))
            else:
                self.upright = self.stand_ticks = 0
        self.last = timestamp
        return [*frame[:48], self.inverted / self.hold, self.upright / self.stand]

    def action(self, values):
        if self.stopped or self.last is None or len(values) != 14 or not all(map(math.isfinite, values)):
            self.reject("策略输出异常")
        bounded = []
        for value, center, (lo, hi) in zip(values, self.home, self.limits):
            target = center + value
            self.clips += int(target < lo or target > hi)
            bounded.append(min(hi, max(lo, target)) - center)
        return bounded


def rollout(env, raw, policy, goal, seed):
    """Only simulation scoring may read contact-based phase ground truth."""
    import torch
    robot = raw.scene["robot"]
    if list(raw.cfg.observations["actor"].terms) != [
        "base_ang_vel", "projected_gravity", "joint_pos", "joint_vel", "actions", "phase"
    ]:
        raise ValueError("观测顺序不匹配")
    action = raw.cfg.actions["joint_pos"]
    if action.scale != 1.0 or not action.use_default_offset:
        raise ValueError("关节动作缩放或零位不匹配")
    if abs(raw.step_dt * CONTROL_HZ - 1) > 1e-6:
        raise ValueError("控制周期不匹配")
    bridge = ExplorationBridge(robot.joint_names, robot.data.default_joint_pos[0].tolist(),
                               robot.data.joint_pos_limits[0].tolist(), goal.HOLD, goal.STAND, goal.RECOVER)
    raw.reset(seed=seed)
    obs = env.get_observations()
    count = mismatches = false_ready = 0
    best = [0, 0]
    stop = ""
    try:
        for i in range(goal.STEPS):
            actor = obs["actor"]
            if tuple(actor.shape) != (1, 50):
                raise ValueError("探索输入布局不匹配")
            # A stationary controller frame has zero twist, head and body commands.
            frame = actor[0, :48].tolist() + [0.] * 13
            adapted = bridge.observe(frame, i * raw.step_dt)
            reference = actor[0, 48:].tolist()
            mismatches += int(any(abs(a-b) > 1e-5 for a,b in zip(adapted[-2:], reference)))
            false_ready += int(any(a >= 1 and b < 1 for a,b in zip(adapted[-2:], reference)))
            obs["actor"] = actor.new_tensor([adapted])
            actions = policy(obs)
            bounded = bridge.action(actions[0].tolist())
            obs, _, done, _ = env.step(actions.new_tensor([bounded]))
            count += 1
            if bool(done.any()):
                stop = "仿真提前终止"
                break
            best = goal.progress(raw)[0, 2:].tolist()
    except RejectedFrame as exc:
        stop = str(exc)
    return dict(simulation_only=True, steps=count, seed=seed, phase_mismatch_frames=mismatches,
                false_ready_frames=false_ready, limited_targets=bridge.clips, stop=stop,
                success=not stop and best[1] >= goal.STAND,
                inverted_seconds=0 if goal.RECOVER else round(best[0]/CONTROL_HZ, 3),
                standing_seconds=round(best[1]/CONTROL_HZ, 3))


class OfflinePolicy:
    """Replay recorded HD1910 frames with a trusted ONNX policy, without device I/O."""

    def __init__(self, policy, bridge):
        import onnxruntime as ort
        self.bridge = bridge
        self.session = ort.InferenceSession(str(policy), providers=["CPUExecutionProvider"])
        inp, = self.session.get_inputs()
        out, = self.session.get_outputs()
        meta = self.session.get_modelmeta().custom_metadata_map
        if (inp.shape != [1, 50] or out.shape != [1, 14]
                or inp.type != "tensor(float)" or out.type != "tensor(float)"
                or meta.get("joint_names") != ",".join(JOINT_NAMES)
                or meta.get("observation_names") != "base_ang_vel,projected_gravity,joint_pos,joint_vel,actions,phase"
                or float(meta["action_scale"]) != 1.0):
            raise ValueError("ONNX 输入、关节或动作配置不匹配")
        positions = [float(x) for x in meta["default_joint_pos"].split(",")]
        if len(positions) != 14 or any(not math.isclose(a,b,abs_tol=.00051)
                                      for a,b in zip(positions,bridge.home)):
            raise ValueError("ONNX 零位不匹配")
        self.input_name = inp.name

    def replay_frame(self, frame, timestamp):
        import numpy as np
        try:
            actor = self.bridge.observe(frame, timestamp)
            values, = self.session.run(None, {self.input_name: np.asarray([actor], dtype=np.float32)})
            action = self.bridge.action(values[0].tolist())
        except Exception:
            self.bridge.stopped = True
            raise
        return dict(simulation_only=True, phase=actor[-2:], action=action)
