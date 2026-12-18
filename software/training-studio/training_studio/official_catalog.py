"""Read only pinned release metadata and task identifiers. Never import upstream code."""
import ast
import copy
import json
import re
import threading
import time
import urllib.request
from pathlib import Path

from .pretrained import pretrained_models

REPO = "pollen-robotics/microduck-policies"
HF = "https://huggingface.co/" + REPO
API = "https://huggingface.co/api/models/" + REPO
RL = "pollen-robotics/microduck_rl"
REGISTRY = "src/mjlab_microduck/tasks/__init__.py"
DAY = 86400
SNAPSHOT = Path(__file__).with_name("source_tasks.json")


def read(url):
    with urllib.request.urlopen(url, timeout=12) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("目录过大")
    return data.decode("utf-8")


def revision(value):
    if not re.fullmatch("[a-f0-9]{40}", value):
        raise ValueError("无效的版本号")
    return value


def release(version, sha):
    sha = revision(sha)
    info = json.loads(read(f"{API}/revision/{sha}?blobs=true"))
    manifest = json.loads(read(f"{HF}/raw/{sha}/manifest.json"))
    if info["sha"] != sha or manifest["schema_version"] != 2 or manifest["robot"]["model"] != "microduck":
        raise ValueError("模型清单不兼容")
    files = {f["rfilename"]: f for f in info["siblings"]}
    templates = {m["model_file"]: m for m in pretrained_models() if m["source_kind"] == "official"}
    robot = manifest["robot"]
    servo = robot["servos"].upper()
    models = {}
    for policy in manifest["policies"]:
        name = policy["file"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,96}\.onnx", name) or name in models:
            raise ValueError("模型文件名异常")
        blob = files[name]["lfs"]
        if not re.fullmatch("[0-9a-f]{64}", blob["sha256"]):
            raise ValueError("模型缺少 SHA-256")
        base = templates.get(name, {})
        roller = bool(base.get("requires_rollers") or "roller" in name or policy.get("mode") == "roller")
        training = policy.get("training", {})
        models[name] = dict(
            id="official-" + name[:-5], version=f"V{version}", revision=sha, model_file=name,
            source_kind="official", source_label="Pollen Robotics 官方", author="Pollen Robotics",
            title=base.get("title", name[:-5].replace("_", " ")), category=base.get("category", "新增动作"),
            tags=base.get("tags", []), description=base.get("description") or str(policy.get("description") or name)[:240],
            format="ONNX", servos=servo, requires_rollers=roller,
            hardware=servo+" 舵机 · "+("滑轮脚" if roller else "普通脚掌" if base else "脚部配置待核对"),
            observation_dim=int(manifest["obs_len"]), action_dim=int(manifest["action_len"]),
            control_hz=float(robot["control_hz"]), task_id=training.get("task_id"),
            training_checkpoint=training.get("checkpoint"), sha256=blob["sha256"], size_bytes=int(blob["size"]),
            capabilities=dict(installed=False, local_evaluation=False, resume_training=False),
            verification="已收录官方发布清单和文件摘要，未安装或验证真机表现。",
            compatibility=f"原策略适配 {servo}，请核对舵机与控制接口。HD1910 配方需重新训练。",
            license_label=info.get("cardData", {}).get("license") or "查看上游许可",
            license_url=f"{HF}/blob/{sha}/README.md", source_url=f"{HF}/blob/{sha}/manifest.json",
            hash_source_url=f"{HF}/blob/{sha}/{name}", download_url=f"{HF}/resolve/{sha}/{name}?download=true",
            download_label="获取 ONNX", details=["官方发布文件仅用于推理，不能直接作为 PPO 检查点续训。",
                "请核对关节顺序、站姿、命令编码、归一化与动作缩放。"])
    if not 1 <= len(models) <= 200:
        raise ValueError("模型清单异常")
    return list(models.values())


def source_tasks(sha):
    sha = revision(sha)
    text = read(f"https://raw.githubusercontent.com/{RL}/{sha}/{REGISTRY}")
    ids = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "register_mjlab_task":
            values = [kw.value for kw in node.keywords if kw.arg == "task_id"]
        elif isinstance(node, ast.Tuple) and len(node.elts) >= 2:
            values = node.elts[:1]
        else:
            continue
        for item in values:
            if isinstance(item, ast.Constant) and isinstance(item.value, str) and re.fullmatch(
                    r"Mjlab-[A-Za-z0-9_-]{1,100}-MicroDuck(?:-Rollers)?", item.value):
                ids.add(item.value)
    if not 1 <= len(ids) <= 500:
        raise ValueError("未识别官方任务注册表")
    return {"revision": sha, "ids": sorted(ids)}


def latest_models(current):
    tags = json.loads(read(API + "/refs"))["tags"]
    number, sha = max((int(t["name"][1:]), revision(t["targetCommit"])) for t in tags
                      if re.fullmatch("v[0-9]{1,6}", t["name"]))
    if number < int(current[0]["version"][1:]):
        raise ValueError("上游版本回退")
    return current if current[0]["revision"] == sha else release(number, sha)


def latest_tasks(current):
    sha = revision(json.loads(read(f"https://api.github.com/repos/{RL}/commits/main"))["sha"])
    return current if current["revision"] == sha else source_tasks(sha)


class OfficialCatalog:
    def __init__(self, folder, save):
        self.path = folder / "official-catalog.json"
        self.save = save
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.busy = False
        self.community = [m for m in pretrained_models() if m["source_kind"] != "official"]
        self.data = dict(models=[m for m in pretrained_models() if m["source_kind"] == "official"],
                         tasks=json.loads(SNAPSHOT.read_text(encoding="utf-8")), checked={}, errors=[])
        try:
            cached = json.loads(self.path.read_text(encoding="utf-8"))
            if (cached["models"] and int(cached["models"][0]["version"][1:]) >= 11
                    and cached["tasks"]["ids"] and isinstance(cached["checked"], dict)
                    and all(type(v) in (int, float) for v in cached["checked"].values())):
                self.data = cached
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            pass

    def state(self):
        with self.lock:
            data = self.data
            return {"pretrained_models": copy.deepcopy(data["models"] + self.community),
                    "official_catalog": dict(tasks=copy.deepcopy(data["tasks"]), busy=self.busy,
                                             version=data["models"][0]["version"], checked=data["checked"],
                                             errors=data.get("errors", []))}

    def start(self):
        def schedule():
            while not self.stop.is_set():
                checked = self.data["checked"]
                if any(time.time() - checked.get(k, 0) >= DAY for k in ("models", "tasks")):
                    self.refresh()
                self.stop.wait(3600)
        threading.Thread(target=schedule, daemon=True).start()

    def refresh(self):
        with self.lock:
            if self.busy or self.stop.is_set():
                return False
            self.busy = True
        threading.Thread(target=self._update, daemon=True).start()
        return True

    def _update(self):
        data = copy.deepcopy(self.data)
        data["errors"] = []
        try:
            for key, label, fetch in (("models", "官方模型", latest_models), ("tasks", "训练源码", latest_tasks)):
                if self.stop.is_set():
                    return
                try:
                    data[key] = fetch(data[key])
                    data["checked"][key] = int(time.time())
                except Exception as exc:
                    data["errors"].append(f"{label}同步失败（{type(exc).__name__}），保留已有目录")
            if not self.stop.is_set():
                try:
                    self.save(self.path, data)
                except OSError:
                    data["errors"].append("本次更新仅在内存生效，无法写入缓存")
                with self.lock:
                    self.data = data
        finally:
            with self.lock:
                self.busy = False
