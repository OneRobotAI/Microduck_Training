"""Build a Microduck Studio import package from an exported policy.

Training Studio used to ship a ``policy-bundle.zip`` with provenance but none of
the files Studio's model importer requires. This module turns a generated
deployment contract plus the ONNX bytes into the layout the robot expects::

    policy.onnx
    manifest.json
    deployment-contract.json
    model-info.json        (optional, for a nicer name)

The checks mirror ``software/studio/studio/model_package.py`` so a package that
passes here should import on the robot. The robot's ``robotd validate-policy``
remains the authoritative compatibility check.
"""

from __future__ import annotations

import hashlib
import json
import math
import zipfile
from pathlib import Path

SCHEMA = "microduck-deployment-contract/v1"
ADAPTERS = ("hd1910-v1", "hd1910-v2", "hd1910-official0151")
JOINT_NAMES = (
    "left_hip_yaw", "left_hip_roll", "left_hip_pitch", "left_knee", "left_ankle",
    "neck_pitch", "head_pitch", "head_yaw", "head_roll", "right_hip_yaw",
    "right_hip_roll", "right_hip_pitch", "right_knee", "right_ankle",
)
BAM_SHA256 = "ef2d51adfb1cc0831b9b02ca19aa9176fceecdf725148d084378d7d9a64afceb"
INPUT_DIM = 61
OUTPUT_DIM = 14
CONTROL_HZ = 50.0


class DeployPackageError(ValueError):
    """A package Studio would reject, with a user-facing reason."""


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _validate_basics(contract):
    if (contract.get("schema") != SCHEMA
            or contract.get("task_adapter") not in ADAPTERS
            or type(contract.get("input_dim")) is not int or contract["input_dim"] != INPUT_DIM
            or type(contract.get("output_dim")) is not int or contract["output_dim"] != OUTPUT_DIM
            or contract.get("obs_normalizer") != "baked_in_onnx"
            or not isinstance(contract.get("task"), str) or not contract["task"].strip()):
        raise DeployPackageError("部署合同必须是适配 HD1910 的 v1 合同（61 维观测、14 维动作、归一化内置）")
    model = contract.get("model")
    if not isinstance(model, dict) or not isinstance(model.get("joints"), list):
        raise DeployPackageError("部署合同缺少 model.joints")
    for name in JOINT_NAMES:
        rows = [row for row in model["joints"] if isinstance(row, dict) and row.get("name") == name]
        if len(rows) != 1 or not _finite(rows[0].get("home_rad")):
            raise DeployPackageError(f"部署合同关节 Home 缺失或无效：{name}")
    metadata = contract.get("onnx_metadata")
    if not isinstance(metadata, dict) or metadata.get("joint_names") != ",".join(JOINT_NAMES):
        raise DeployPackageError("部署合同 ONNX 关节顺序与主程序不一致")
    actuators = model.get("actuators")
    if not isinstance(actuators, list) or len(actuators) != 1 or not isinstance(actuators[0], dict):
        raise DeployPackageError("部署合同缺少唯一的 HD1910 驱动参数")
    actuator = actuators[0]
    parameter = actuator.get("parameter_file")
    kp = actuator.get("kp_fw")
    if (not isinstance(parameter, dict) or parameter.get("sha256") != BAM_SHA256
            or not _finite(kp) or not 1 <= kp <= 32 or int(kp) != kp):
        raise DeployPackageError("部署合同 HD1910 参数校验或固件 P 值无效")
    if not isinstance(contract.get("actions"), dict) or not isinstance(contract["actions"].get("joint_pos"), dict):
        raise DeployPackageError("部署合同缺少 actions.joint_pos")
    observations = contract.get("observations")
    if not isinstance(observations, dict) or not isinstance(observations.get("terms"), dict):
        raise DeployPackageError("部署合同缺少 observations.terms")


def build_package(contract, policy_bytes, *, name, kind="perpetual", description="",
                  entry_pose="standing", source=None):
    """Return ``{filename: bytes}`` for an importable Studio model package."""
    if not isinstance(policy_bytes, (bytes, bytearray)) or not policy_bytes:
        raise DeployPackageError("ONNX 权重为空，不能生成部署包")
    _validate_basics(contract)
    digest = hashlib.sha256(policy_bytes).hexdigest()
    name = (name or "policy").strip()[:100]
    task = contract["task"]
    slot = contract.get("slot")
    manifest = {
        "schema_version": 2,
        "model_api": 1,
        "obs_len": INPUT_DIM,
        "action_len": OUTPUT_DIM,
        "robot": {"model": "microduck", "hw_rev": 1, "servos": "hd1910", "control_hz": CONTROL_HZ},
        "name": name,
        "kind": kind,
        "description": description,
        "entry_pose": entry_pose,
        "command": {
            "encoding": "constant",
            "idle": [0, 0, 0],
            "twist": "vx / vy / yaw velocity",
            "head": "neck pitch / head pitch / yaw / roll",
            "body": "body pose command in official observation order",
        },
        "action_scale": 1.0,
        "action_filter": contract["action_filter"],
        "required_policy_settings": contract["required_policy_settings"],
        "normalization": "embedded_in_onnx_once",
        "task": task,
        "slot": slot,
        "onnx_sha256": digest,
        "deployment_verified": False,
    }
    info = {
        "name": name,
        "title": name,
        "description": description,
        "task": task,
        "slot": slot,
        "onnx_sha256": digest,
        "deployment_verified": False,
    }
    if isinstance(source, dict):
        for key in ("checkpoint", "source_run", "source_onnx", "training_iteration"):
            if key in source:
                info[key] = source[key]
    files = {
        "policy.onnx": bytes(policy_bytes),
        "manifest.json": (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        "deployment-contract.json": (json.dumps(contract, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        "model-info.json": (json.dumps(info, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    }
    _verify(files, digest, task)
    return files


def _verify(files, digest, task):
    manifest = json.loads(files["manifest.json"])
    contract = json.loads(files["deployment-contract.json"])
    if manifest.get("onnx_sha256") != digest:
        raise DeployPackageError("manifest.json 的 ONNX SHA256 不一致")
    if manifest.get("task") != task or contract.get("task") != task:
        raise DeployPackageError("manifest.json 与部署合同的 task 不一致")


def write_zip(destination, files):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return destination
