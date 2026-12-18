"""Local, immutable robot versions. CAD conversion runs outside the HTTP process."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import threading
import uuid

from .config import StudioError

_LOCK = threading.Lock()


def digest(folder):
    hash_ = hashlib.sha256()
    for path in [folder / "robot_walk.xml", *sorted((folder / "assets").glob("*.stl"))]:
        hash_.update(path.name.encode())
        hash_.update(path.read_bytes())
    return hash_.hexdigest()


def inventory(service):
    return [dict(json.loads(p.read_text()), id=p.parent.name)
            for p in sorted((service.state_dir / "robots").glob("*/robot.json"))]


def lookup(service, key):
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{32}", key):
        raise StudioError("机械模型编号无效")
    folder = service.state_dir / "robots" / key
    if not (folder / "robot.json").is_file():
        raise StudioError("找不到机械模型", 404)
    info = dict(json.loads((folder / "robot.json").read_text()), id=key)
    if info["sha256"] != digest(folder):
        raise StudioError("模型文件已变化，请重新生成", 409)
    return folder, info


def convert(service, data):
    if service.mode != "real":
        raise StudioError("请在真实训练环境导入 STEP")
    base = service.state_dir / "robots"
    key = uuid.uuid4().hex
    folder = base / key
    mode = "draft" if isinstance(data, bytes) else "robot"
    if mode == "robot":
        if not isinstance(data, dict) or not isinstance(data.get("draft"), str) or not re.fullmatch("[0-9a-f]{32}", data["draft"]):
            raise StudioError("STEP 编号无效")
        if not (base / data["draft"] / "draft.json").is_file():
            raise StudioError("找不到 STEP 草稿")
        if not isinstance(data.get("name"), str) or not 1 <= len(data["name"].strip()) <= 50:
            raise StudioError("请填写 1 至 50 字的机器人名称")
    elif not data.lstrip().startswith(b"ISO-10303-21;"):
        raise StudioError("请选择 STEP 或 STP 文件")
    python = service.training_root / ".venv/bin/python"
    if not python.is_file():
        python = service.training_root / ".venv/Scripts/python.exe"
    with _LOCK:
        folder.mkdir(parents=True)
        try:
            if mode == "draft":
                (folder / "source.step").write_bytes(data)
            else:
                (folder / "config.json").write_text(json.dumps(data))
            subprocess.run([str(python), str(Path(__file__).with_name("cad_worker.py")),
                            str(service.training_root), str(folder), mode],
                           timeout=120, check=True, capture_output=True, cwd=folder)
            path = folder / ("result.json" if mode == "robot" else "draft.json")
            info = json.loads(path.read_text())
            if mode == "robot":
                info["sha256"] = digest(folder)
                temp = folder / "summary.tmp"
                temp.write_text(json.dumps(info))
                temp.replace(folder / "robot.json")
            return dict(info, id=key)
        except (OSError, subprocess.SubprocessError, ValueError):
            shutil.rmtree(folder, ignore_errors=True)
            raise StudioError("转换失败，请检查 STEP 实体封闭性、尺寸、质量、坐标及 CAD 依赖") from None
