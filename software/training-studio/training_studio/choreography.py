"""Local language templates for original duck motion sketches, never servo commands."""
import math
import re

ACTIONS = {
    "nod": ("节拍点头", "颈部和头部反向俯仰，双腿轻屈", r"点头|打拍子|打招呼"),
    "glide": ("交替滑步", "髋膝踝配合提脚和前后摆腿，原地模拟滑步，不产生后移", r"太空步|月球漫步|滑步|moonwalk"),
    "sway": ("左右律动", "用双髋和头部反向摆动表达肩部律动", r"摇摆|摆动|扭腰|摆胯|扭胯|律动|抖肩|耸肩|扭髋"),
    "shake": ("左右摇头", "头部左右转动，配合轻微倾斜", r"摆头|摇头|左右看|头部动作"),
    "turn": ("转头扭髋", "用转头和髋部小角度转动替代整圈旋转", r"转圈|旋转|转身|转头"),
    "pose": ("歪头亮相", "用歪头、侧望和屈膝替代手势，停顿后回正", r"定格|摆.{0,5}姿势|造型|挥手(?:打招呼)?|招手|比心|歪头|敬礼|卖萌|摆手|亮相"),
    "bow": ("鞠躬", "颈部前伸、低头、两腿同步弯曲", r"鞠躬|低头|行礼"),
    "step": ("原地踏步", "双腿交替屈伸，脚掌尽量保持朝向", r"踏步|抬脚|抬腿|踢腿|跑步|走路"),
    "bounce": ("弹膝", "两腿同步屈伸替代腾空跳跃", r"弹膝|蹦|跳跃|跳高|起跳|下蹲|深蹲|跳起来"),
}
DANCE = ["nod", "glide", "sway", "turn", "pose"]


def plan(prompt, previous=None):
    if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 400:
        raise ValueError("请用 1 到 400 字描述动作")
    text = prompt.lower().strip()
    old = previous or {}
    if not isinstance(old, dict):
        raise ValueError("修改上下文无效")
    prior = old.get("actions", [])
    if not isinstance(prior, list) or len(prior)>10 or any(not isinstance(a, str) or a not in ACTIONS for a in prior):
        raise ValueError("请重新生成动作")
    duration = old.get("duration", 15)
    bpm = old.get("bpm", 108)
    power = old.get("power", 1)
    if any(type(n) not in (float, int) or not 0 < n <= 1000 for n in (duration, bpm, power)):
        raise ValueError("节奏参数无效")
    seconds = re.search(r"(\d+(?:\.\d+)?)\s*秒", text)
    tempo = re.search(r"(\d+)\s*(?:bpm|拍/分)", text)
    if seconds:
        duration = float(seconds[1])
    if tempo:
        bpm = int(tempo[1])
    slower = re.search("慢|舒缓|放缓", text)
    faster = re.search("快|加速|活泼", text)
    bigger = re.search("明显|大一点|大些|夸张|有力", text)
    smaller = re.search("轻柔|温柔|小一点|小些|收敛", text)
    if not tempo:
        bpm += 18 * (bool(faster) - bool(slower))
    power += .25 * (bool(bigger) - bool(smaller))
    hits = sorted((m.start(), key) for key, (_, _, pattern) in ACTIONS.items()
                  for m in re.finditer(pattern, text))
    removed = {k for pos, k in hits if re.search(r"(不要|去掉|取消|别|删掉|不做|不想要)(再|做|一个|左右)?$", text[:pos])}
    asked = [k for _, k in hits if k not in removed]
    dance = re.search(r"舞|杰克[逊森]|杰克遜|jackson|迪斯科|disco|\bmj\b", text)
    if prior and text == "保持节奏":
        actions = prior
    elif prior and re.search("加上|加个|加一|再加|最后|接着|开头|追加", text) and asked:
        actions = asked + prior if "开头" in text else prior + asked
    elif prior and (removed or slower or faster or bigger or smaller or (not asked and (seconds or tempo))):
        actions = prior
    elif dance and not asked:
        actions = DANCE
    else:
        actions = asked
    actions = [a for a in actions if a not in removed]
    if not actions or len(actions) > 10:
        raise ValueError("请描述 1 到 10 段动作，例如「先点头，再滑步，最后鞠躬」")
    edits = old.get("edits", {})
    if not isinstance(edits, dict) or any(k not in ACTIONS or not isinstance(v, list) or
            len(v)!=2 or any(type(x) not in (float, int) or not .4 <= x <= 1.6 for x in v)
            for k,v in edits.items()):
        raise ValueError("动作参数无效")
    edits = edits.copy()
    if prior and asked and (bigger or smaller or faster or slower) and not removed:
        for k in set(asked):
            speed, gain = edits.get(k, [1,1])
            edits[k] = [min(1.6,max(.4,speed+.2*(bool(faster)-bool(slower)))),
                        min(1.6,max(.4,gain+.2*(bool(bigger)-bool(smaller))))]
        bpm = int(tempo[1]) if tempo else old.get("bpm",108)
        power = old.get("power",1)
    return dict(actions=actions, edits=edits, duration=round(min(45, max(2*len(actions), duration)), 1),
                bpm=round(min(150, max(60, bpm))), power=round(min(1.4, max(.4, power)), 2))


def offset(kind, u, beats):
    # Zero position and velocity at segment boundaries.
    sin, cos, pi = math.sin, math.cos, math.pi
    phase = u * beats * pi
    envelope = sin(pi * min(.5, u * 3, (1-u) * 3)) ** 2
    wave, pulse = sin(phase), (1-cos(2*phase)) / 2
    q = {}
    bend = .065 * pulse
    if kind == "nod":
        q.update(head_pitch=.22*pulse, neck_pitch=-.10*pulse)
    elif kind == "bow":
        hold = sin(pi*u)**2
        q.update(head_pitch=.45*hold, neck_pitch=-.33*hold)
        bend = .22*hold
    elif kind == "pose":
        q.update(head_roll=.30, head_yaw=.39, head_pitch=-.10)
        bend = .12
    elif kind == "shake":
        q.update(head_yaw=.55*wave, head_roll=.11*wave)
    elif kind == "sway":
        q.update(head_roll=.24*wave, head_yaw=.22*wave)
    elif kind == "turn":
        q.update(head_yaw=.77*wave, head_roll=-.10*wave)
    elif kind == "bounce":
        bend = .31*pulse
    for side, sign in (("left", 1), ("right", -1)):
        lift = max(0, wave*sign)**2 if kind in ("step", "glide") else 0
        slide = .16*cos(phase)*sign if kind == "glide" else 0
        flex = bend + (.38 if kind == "step" else .26)*lift
        q[side+"_hip_pitch"] = sign*(flex*.5 + slide)
        q[side+"_knee"] = sign*flex
        q[side+"_ankle"] = sign*(flex*.5 - slide)
        q[side+"_hip_roll"] = (.09*wave if kind == "sway" else .045*wave if kind in ("step", "glide") else 0)
        q[side+"_hip_yaw"] = -.14*wave if kind == "turn" else 0
    return {k:v*envelope for k,v in q.items()}


def generate(xml, spec, home):
    import mujoco as mj
    import numpy as np
    model = mj.MjModel.from_xml_path(str(xml))
    data = mj.MjData(model)
    names = [model.joint(i).name for i in range(1, model.njnt)]
    if len(names) != 14 or set(names) != set(home) or not model.jnt_limited[1:].all():
        raise ValueError("需要兼容的 14 关节模型")
    neutral = np.array([home[n] for n in names])
    limits = model.jnt_range[1:]
    low, high = (limits[:,i]*.9 + neutral*.1 for i in (0,1))
    fps = 30
    count = round(spec["duration"]*fps)
    feet = [model.geom(side+"_foot_collision").id for side in ("left","right")]
    address = model.jnt_qposadr[1:]
    data.qpos[address] = neutral
    mj.mj_forward(model, data)
    floor = min(data.geom_xpos[feet,2])
    frames, segments = [], []
    for idx, kind in enumerate(spec["actions"]):
        start, end = [round(count*i/len(spec["actions"])) for i in (idx,idx+1)]
        speed, gain = spec.get("edits",{}).get(kind,[1,1])
        beats = (end-start)/fps*spec["bpm"]/60*speed
        rows = [offset(kind, i/(end-start), beats) for i in range(end-start+1)]
        delta = np.array([[row.get(n,0) for n in names] for row in rows])*spec["power"]*gain
        # Keep the whole phrase coordinated instead of clipping individual joints.
        scale = min(1., np.min((high-neutral)/np.maximum(delta.max(0), 1e-9)),
                    np.min((neutral-low)/np.maximum(-delta.min(0), 1e-9)),
                    4./max(1e-9, abs(np.diff(delta,axis=0)).max()*fps))
        if scale <= 0:
            raise ValueError("站姿超出关节范围")
        for _ in range(12):
            chunk = []
            for angles in neutral + delta*scale:
                data.qpos[address] = angles
                mj.mj_forward(model, data)
                z = data.geom_xpos[feet,2]
                if data.ncon or abs(z[0]-z[1]) > .022 or abs(min(z)-floor) > .018:
                    break
                chunk.append([*angles.round(6).tolist(), round(float(floor-min(z)),6)])
            if len(chunk) == len(rows):
                break
            scale *= .8
        else:
            raise ValueError("当前结构未通过接触或足高筛查，请检查站姿与装配")
        frames.extend(chunk[:-1])
        segments.append(dict(title=ACTIONS[kind][0], note=ACTIONS[kind][1],
                             start=start, end=end, speed=speed, gain=gain, scale=round(float(scale),3)))
    frames.append(chunk[-1])
    return dict(spec=spec, fps=fps, names=names, frames=frames, segments=segments,
                mass=round(float(model.body_mass.sum())*1000,2), preview_only=True,
                columns=names+["trunk_z_offset_m"], angle_unit="rad")


if __name__ == "__main__":
    import ast
    import json
    from pathlib import Path
    import sys
    source = Path(sys.argv[1]) / "src/mjlab_microduck/robot"
    # Read only the literal HOME_FRAME joint defaults, without loading GPU tasks.
    tree = ast.parse((source / "microduck_constants.py").read_text())
    frame = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                 and getattr(n.targets[0], "id", "") == "HOME_FRAME")
    patterns = ast.literal_eval(next(k.value for k in frame.keywords if k.arg == "joint_pos"))
    names = [s+"_"+j for s in ("left","right") for j in ("hip_yaw","hip_roll","hip_pitch","knee","ankle")]
    names += ["head_yaw","head_pitch","head_roll","neck_pitch"]
    home = {name:next(v for k,v in patterns.items() if re.fullmatch(k,name)) for name in names}
    try:
        result = generate(sys.argv[2], json.load(sys.stdin), home)
    except ValueError as exc:
        result = {"error":str(exc)}
    print(json.dumps(result, allow_nan=False))
