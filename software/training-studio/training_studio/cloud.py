"""Provider-specific HTTPS transport. Browser input never selects an arbitrary host."""
import http.client
import json
import os
import re
from urllib.parse import urlsplit

from .config import StudioError

SERVICES = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "deepseek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY"),
    "qwen": ("", "DASHSCOPE_API_KEY"),
    "custom": ("", "STUDIO_AI_KEY"),
}
REGIONS = {
    "cn-beijing": "dashscope.aliyuncs.com",
    "ap-southeast-1": "dashscope-intl.aliyuncs.com",
    "us-east-1": None,
    "ap-northeast-1": None,
}


def endpoint(provider, settings):
    if not isinstance(provider, str) or provider not in SERVICES:
        raise StudioError("请选择支持的 AI 服务")
    base, variable = SERVICES[provider]
    if provider == "qwen":
        region = settings.get("region", "cn-beijing")
        workspace = settings.get("workspace", "")
        if not isinstance(region, str) or region not in REGIONS:
            raise StudioError("请选择千问服务地域")
        host = REGIONS[region]
        if workspace != "":
            if not isinstance(workspace, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,63}", workspace):
                raise StudioError("请填写业务空间 ID，不要填写完整网址")
            host = f"{workspace}.{region}.maas.aliyuncs.com"
        if not host:
            raise StudioError("该地域需要填写业务空间 ID")
        base = f"https://{host}/compatible-mode/v1"
    if provider == "custom":
        base = os.environ.get("STUDIO_AI_BASE_URL", "").rstrip("/")
        if not base.startswith("https://"):
            raise StudioError("请在训练主机配置 HTTPS 地址 STUDIO_AI_BASE_URL")
    try:
        url = urlsplit(base)
        if not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError
        port = url.port or 443
    except ValueError:
        raise StudioError("AI 服务地址无效") from None
    return url.hostname, port, url.path + "/chat/completions", variable


def complete(settings, model, messages):
    provider = settings.get("provider")
    host, port, path, variable = endpoint(provider, settings)
    secret = settings.get("api_key") or os.environ.get(variable)
    if not isinstance(secret, str) or not re.fullmatch(r"[!-~]{1,1024}", secret):
        raise StudioError(f"请输入 API Key 或在训练主机设置 {variable}")
    payload = {"model":model, "messages":messages, "stream":False,
               "response_format":{"type":"json_object"}}
    if provider == "qwen":
        payload["enable_thinking"] = False
    conn = http.client.HTTPSConnection(host, port, timeout=90)
    try:
        conn.request("POST", path, body=json.dumps(payload).encode(),
                     headers={"Content-Type":"application/json", "Authorization":"Bearer "+secret})
        response = conn.getresponse()
        if response.status != 200:
            hint = {401:"请检查密钥和地域",403:"请检查服务权限和业务空间",
                    404:"请检查模型名和地域",429:"请检查额度或稍后重试"}.get(
                        response.status,"请确认模型支持 JSON 格式的对话请求")
            raise StudioError(f"AI 服务返回 HTTP {response.status}，{hint}", 502)
        return json.loads(response.read(262144))["choices"][0]["message"]["content"]
    except (OSError, http.client.HTTPException, KeyError, TypeError, ValueError, IndexError, RecursionError):
        raise StudioError("AI 服务连接失败或回复格式无效，请检查网络和模型名称", 502) from None
    finally:
        conn.close()
