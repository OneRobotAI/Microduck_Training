"""Local and remote planners. The model only selects from known duck actions."""
import http.client
import json
import re

from .choreography import ACTIONS, plan
from .config import StudioError
from . import cloud


def _request(path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=2 if body is None else 90)
    try:
        conn.request("GET" if body is None else "POST", path,
                     body=None if body is None else json.dumps(body).encode(),
                     headers={"Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError
        data = json.loads(response.read(262144))
        if not isinstance(data, dict):
            raise ValueError
        return data
    except (http.client.HTTPException, ValueError, OSError, RecursionError):
        raise StudioError("本地 Ollama 未响应，请检查模型服务或切换到本地动作模板", 503) from None
    finally:
        conn.close()


def models():
    entries = _request("/api/tags").get("models")
    if not isinstance(entries, list):
        return []
    return [m["name"] for m in entries if isinstance(m, dict) and isinstance(m.get("name"), str)
            and re.fullmatch(r"[A-Za-z0-9._:/-]{1,140}", m["name"])
            and "cloud" not in m["name"].lower() and not m.get("remote_host")]


def interpret(model, prompt, previous=None, settings=None):
    settings = settings or {}
    provider = settings.get("provider", "ollama")
    if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,140}", model):
        raise StudioError("请填写有效的模型名称")
    if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 400:
        raise StudioError("请用 1 到 400 字描述动作")
    if provider == "ollama" and model not in models():
        raise StudioError("请选择已安装的本地模型")
    if previous is not None:
        previous = plan("保持节奏", previous)
    choices = {key:value[0] for key,value in ACTIONS.items()}
    system = ("为14关节双足小鸭编排原创动作。只有双腿和头颈，没有手臂。"
              "根据意图选取动作，修改时保留没有提及的片段。只返回JSON对象，"
              "actions是按时间顺序排列的1至10个动作英文编号，duration是秒数，"
              "bpm是节拍数，power是幅度倍率0.4至1.4。不允许输出代码或关节角。"
              "无法表达时actions返回空数组。动作字典" + json.dumps(choices, ensure_ascii=False))
    messages = [{"role":"system","content":system},
                {"role":"user","content":json.dumps({"previous":previous,"prompt":prompt},
                                                    ensure_ascii=False)}]
    try:
        if provider == "ollama":
            reply = _request("/api/chat", {"model":model, "stream":False, "format":"json",
                             "options":{"temperature":.2,"num_predict":400}, "messages":messages})
            content = reply["message"]["content"]
        else:
            content = cloud.complete(settings, model, messages)
        result = json.loads(content)
        if not isinstance(result, dict) or not result.get("actions"):
            raise ValueError
        return plan("保持节奏", {k:result[k] for k in ("actions","duration","bpm","power")})
    except (KeyError, TypeError, ValueError, RecursionError):
        raise StudioError("模型未返回可用的动作序列，请换一种说法或使用本地模板") from None
