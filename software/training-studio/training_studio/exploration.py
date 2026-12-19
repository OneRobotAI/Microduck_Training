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
