import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from training_studio import deploy_package
from training_studio.deploy_package import DeployPackageError

REPO = Path(__file__).resolve().parents[3]
SAMPLE = REPO / "deploy/walk_5249/deployment-contract.json"
STUDIO = REPO / "software/studio/studio/model_package.py"


def studio_importer():
    spec = importlib.util.spec_from_file_location("studio_model_package", STUDIO)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sample_contract():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


class BuildPackageTests(unittest.TestCase):
    def test_builds_four_files_with_matching_manifest(self):
        policy = b"onnx fixture bytes" * 64
        files = deploy_package.build_package(sample_contract(), policy, name="studio_test",
                                             description="unit test", source={"training_iteration": 5249})
        self.assertEqual(sorted(files), ["deployment-contract.json", "manifest.json", "model-info.json", "policy.onnx"])
        manifest = json.loads(files["manifest.json"])
        self.assertEqual(manifest["onnx_sha256"], hashlib.sha256(policy).hexdigest())
        self.assertEqual(manifest["task"], sample_contract()["task"])
        self.assertEqual(manifest["slot"], "walk")
        info = json.loads(files["model-info.json"])
        self.assertEqual(info["training_iteration"], 5249)

    def test_studio_extracts_the_generated_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = deploy_package.build_package(sample_contract(), b"onnx" * 128, name="studio_test")
            archive = deploy_package.write_zip(Path(tmp) / "policy-studio.zip", files)
            metadata = studio_importer().extract_package(archive, Path(tmp) / "imported")
            self.assertEqual(metadata["task"], sample_contract()["task"])
            self.assertEqual(metadata["slot"], "walk")
            self.assertEqual(metadata["files"],
                             ["deployment-contract.json", "manifest.json", "model-info.json", "policy.onnx"])

    def test_rejects_empty_policy(self):
        with self.assertRaises(DeployPackageError):
            deploy_package.build_package(sample_contract(), b"", name="x")
        with self.assertRaises(DeployPackageError):
            deploy_package.build_package(sample_contract(), "not bytes", name="x")


class ContractRejectionTests(unittest.TestCase):
    def reject(self, mutate):
        contract = sample_contract()
        mutate(contract)
        with self.assertRaises(DeployPackageError):
            deploy_package.build_package(contract, b"onnx" * 16, name="x")

    def test_rejects_schema_and_adapter(self):
        self.reject(lambda c: c.__setitem__("schema", "other/v1"))
        self.reject(lambda c: c.__setitem__("task_adapter", "hd1910-v9"))

    def test_rejects_wrong_dimensions(self):
        self.reject(lambda c: c.__setitem__("input_dim", 60))
        self.reject(lambda c: c.__setitem__("output_dim", 13))
        self.reject(lambda c: c.__setitem__("input_dim", 61.0))

    def test_rejects_normalizer_and_empty_task(self):
        self.reject(lambda c: c.__setitem__("obs_normalizer", "external"))
        self.reject(lambda c: c.__setitem__("task", "  "))

    def test_rejects_missing_or_duplicated_joint(self):
        self.reject(lambda c: c["model"]["joints"].pop(0))
        self.reject(lambda c: c["model"]["joints"].append(dict(c["model"]["joints"][0])))
        self.reject(lambda c: c["model"]["joints"][0].__setitem__("home_rad", float("nan")))

    def test_rejects_wrong_onnx_joint_order(self):
        self.reject(lambda c: c["onnx_metadata"].__setitem__("joint_names", "right_ankle,left_hip_yaw"))
        self.reject(lambda c: c["onnx_metadata"].pop("joint_names"))

    def test_rejects_bad_actuator(self):
        self.reject(lambda c: c["model"]["actuators"][0]["parameter_file"].__setitem__("sha256", "0" * 64))
        self.reject(lambda c: c["model"]["actuators"][0].__setitem__("kp_fw", 0.5))
        self.reject(lambda c: c["model"]["actuators"][0].__setitem__("kp_fw", 64))
        self.reject(lambda c: c["model"].__setitem__("actuators", []))

    def test_rejects_missing_actions_or_observations(self):
        self.reject(lambda c: c["actions"].pop("joint_pos"))
        self.reject(lambda c: c.pop("observations"))
        self.reject(lambda c: c["observations"].__setitem__("terms", []))


@unittest.skipUnless(os.environ.get("STUDIO_ENGINE_TESTS") == "1",
                     "set STUDIO_ENGINE_TESTS=1 to run the mjlab contract probe")
class EngineContractTests(unittest.TestCase):
    def test_engine_contract_satisfies_package_and_studio(self):
        engine = REPO / "software/training"
        python = engine / ".venv/bin/python"
        if not python.is_file():
            self.skipTest("training venv is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "contract.json"
            result = subprocess.run(
                [str(python), "-m", "mjlab_microduck.studio_contract",
                 "Mjlab-Velocity-Flat-MicroDuck-HD1910", "--out", str(out)],
                cwd=engine, capture_output=True, text=True, timeout=240)
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            contract = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual((contract["input_dim"], contract["output_dim"]), (61, 14))
            self.assertEqual(contract["model"]["actuators"][0]["parameter_file"]["sha256"],
                             deploy_package.BAM_SHA256)
            self.assertEqual(contract["actions"]["joint_pos"]["entity_name"], "robot")
            self.assertIsInstance(contract["observations"]["terms"], dict)
            self.assertTrue(contract["observations"]["terms"])
            files = deploy_package.build_package(contract, b"onnx" * 64, name="engine_contract")
            archive = deploy_package.write_zip(Path(tmp) / "engine.zip", files)
            metadata = studio_importer().extract_package(archive, Path(tmp) / "imported")
            self.assertEqual(metadata["task"], "Mjlab-Velocity-Flat-MicroDuck-HD1910")


if __name__ == "__main__":
    unittest.main()
