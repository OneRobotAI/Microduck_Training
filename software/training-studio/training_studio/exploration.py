"""Reviewed simulation goals. User text never becomes executable reward code."""
import re
from .config import StudioError


def select_goal(payload):
    text = payload.get("prompt")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 400:
        raise StudioError("请描述希望鸭子完成的目标")
    if payload.get("robot_id"):
        raise StudioError("自主探索需要头部与脚底接触传感器，请选择官方 Microduck")
    if re.search("不要|取消|不做|别做|跳跃|后空翻|翻滚|前滚翻|转圈|跳舞", text):
        raise StudioError("暂不支持这个目标组合。翻滚请使用「探索动作」里的前滚翻配方。")
    if re.search("倒立|头朝下|头撑地|头顶地", text):
        goal = "invert"
    elif re.search("起身|恢复站立|站起来|爬起来|重新站立|站回去", text):
        goal = "recover"
    else:
        raise StudioError("自主探索支持「倒立后恢复站立」或「倒地后起身」。点头、跳舞等请用模仿学习。")
    hold = .5
    match = re.search(r"(?:倒立|保持|坚持|停留)\s*(\d+(?:\.\d+)?)\s*秒", text)
    if match and goal == "invert":
        hold = float(match[1])
        if not .2 <= hold <= 3:
            raise StudioError("请将倒立保持时间设在 0.2 至 3 秒之间")
        hold = round(hold*50)/50
    segments = ([dict(title="从站姿倒立", note="头部接触地面，双脚离地，躯干倒置角度至少 150°。"),
                 dict(title=f"保持 {hold:g} 秒", note="限制躯干转速，姿态中断时重新计时。")]
                if goal == "invert" else
                [dict(title="从倒地姿态起身", note="从俯卧或仰卧开始，尝试恢复直立。")])
    segments.append(dict(title="站稳 1 秒", note="双脚接触地面，头部离地，身体直立并保持低速。"))
    return dict(goal=goal, version=1, robot_id=None, segments=segments,
                spec=dict(duration=10, hold=hold if goal=="invert" else 0, stand=1))


def input_dim(requested, parent=None):
    inherited = parent["motion"].get("input_dim", 50) if parent else 61
    dim = inherited if requested is None else requested
    if type(dim) is not int or dim not in (50, 61) or (parent and dim != inherited):
        raise StudioError("自主探索仅支持 61 或 50 维，续训不能切换输入布局")
    return dim


def preflight(goal, dim):
    """Design review only. No claim about hardware or learned behavior."""
    if goal not in ("invert", "recover"):
        raise StudioError("未知自主探索目标")
    dim = input_dim(dim)
    invert = goal == "invert"
    return dict(input_dim=dim, output_dim=14, deployable=False,
                verdict=("高风险 · 仅限仿真" if invert else
                         "仅限仿真 · 输入不兼容" if dim == 50 else "可进入适配验证 · 暂不可上机"),
                interface=("61 维输入、14 维输出，按 HD1910 布局设计。13 维指令固定为空闲值，仅面向静止指令。"
                           if dim == 61 else "50 维输入、14 维输出。依赖两个仿真阶段进度，现有控制器不能直接提供。"),
                mechanics=("倒立时头颈承重，尚无结构强度、冲击和舵机负载验证。建议改为不以头部支撑的动作。"
                           if invert else "需分别验证俯卧和仰卧起身的冲击、关节负载、站稳与异常停止。"),
                next_step=("先在仿真中检查动作和关节限幅。需要适配 HD1910 时请选择 61 维重新训练。"
                           if dim == 50 else "先短试跑，训练后核对实际模型、动作范围和回放。仍需独立真机验收。"))
