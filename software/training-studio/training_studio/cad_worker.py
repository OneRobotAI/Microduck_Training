"""Isolated STEP tessellation and assembly on the Microduck walking skeleton."""
import json
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".cad-deps"))


def inspect_step(folder, model):
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.StlAPI import StlAPI_Writer
    reader = STEPControl_Reader()
    if reader.ReadFile(str(folder / "source.step")) != IFSelect_RetDone:
        raise ValueError("STEP")
    reader.TransferRoots()
    explorer = TopExp_Explorer(reader.OneShape(), TopAbs_SOLID)
    parts = []
    while explorer.More():
        if len(parts) >= 300:
            raise ValueError("too many solids")
        shape = explorer.Current()
        BRepMesh_IncrementalMesh(shape, 0.1, False, 0.3, False).Perform()
        path = folder / f"{len(parts)}.stl"
        if not StlAPI_Writer().Write(shape, str(path)):
            raise ValueError("mesh")
        mesh = trimesh.load_mesh(path)
        if not mesh.is_volume or np.max(mesh.extents) > 1000:
            raise ValueError("open solid or size")
        parts.append(dict(center=mesh.center_mass.round(3).tolist(), size=mesh.extents.round(3).tolist()))
        explorer.Next()
    if not parts:
        raise ValueError("empty")
    links = [dict(name=model.body(i).name, grams=round(model.body_mass[i]*1000, 5),
                  pos=(model.body_pos[i]*1000).round(6).tolist()) for i in range(1, model.nbody)]
    return dict(parts=parts, links=links)


def numbers(values):
    return " ".join(format(v, ".12g") for v in values)


def build(folder, source, model):
    config = json.loads((folder / "config.json").read_text())
    draft = folder.parent / config["draft"]
    parts = json.loads((draft / "draft.json").read_text())["parts"]
    mapping = config["mapping"]
    if len(mapping) != len(parts) or not any(mapping):
        raise ValueError("mapping")
    tree = ET.parse(source / "robot_walk.xml")
    links = list(tree.iter("body"))
    names = [b.get("name") for b in links]
    if not set(mapping) <= set(names) | {""}:
        raise ValueError("unknown link")
    for i, body in enumerate(links, 1):
        pos = np.asarray(config["positions"][i-1], dtype=float)
        if pos.shape != (3,) or not np.all(np.abs(pos) <= 500):
            raise ValueError("position")
        model.body_pos[i] = pos / 1000
        body.set("pos", numbers(model.body_pos[i]))
    model.qpos0[:3] = model.body_pos[1]
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    assets = folder / "assets"
    assets.mkdir()
    for i, body in enumerate(links, 1):
        selected = [k for k, name in enumerate(mapping) if name == body.get("name")]
        if not selected:
            continue
        grams = float(config["grams"][i-1])
        if not 0.1 <= grams <= 2000:
            raise ValueError("mass")
        pieces = []
        for k in selected:
            mesh = trimesh.load_mesh(draft / f"{k}.stl")
            mesh.vertices = (mesh.vertices / 1000 - data.xpos[i]) @ data.xmat[i].reshape(3, 3)
            if np.max(np.abs(mesh.vertices)) > .5:
                raise ValueError("alignment")
            pieces.append(mesh)
        mesh = trimesh.util.concatenate(pieces)
        mass = grams / 1000
        inertia = mesh.moment_inertia * (mass / mesh.volume)
        body.find("inertial").attrib = dict(mass=str(mass), pos=numbers(mesh.center_mass),
            fullinertia=numbers(inertia[[0,1,2,0,0,1],[0,1,2,1,2,2]]))
        key = f"step_{i}"
        mesh.export(assets / (key + ".stl"))
        ET.SubElement(tree.find("asset"), "mesh", file=key+".stl")
        for geom in body.findall("geom"):
            if geom.get("class") == "visual":
                body.remove(geom)
            else:
                geom.attrib.update(mesh=key, pos="0 0 0", quat="1 0 0 0")
        ET.SubElement(body, "geom", {"type":"mesh", "class":"visual", "mesh":key,
            "pos":"0 0 0", "quat":"1 0 0 0", "material":"step_color"})
    asset = tree.find("asset")
    ET.SubElement(asset, "material", name="step_color", rgba="0.1 0.75 0.8 1")
    used = {g.get("mesh") for g in tree.iter("geom")}
    for item in list(asset.findall("mesh")):
        filename = item.get("file")
        if Path(filename).stem not in used:
            asset.remove(item)
        elif not (assets / filename).exists():
            shutil.copyfile(source / "assets" / filename, assets / filename)
    xml = folder / "robot_walk.xml"
    tree.write(xml, encoding="utf-8")
    check = mj.MjModel.from_xml_path(str(xml))
    if check.nu != 14 or check.nbody != 16:
        raise ValueError("skeleton")
    return dict(name=config["name"], mass=round(check.body_mass.sum()*1000, 2),
                replaced=sorted(set(mapping)-{""}))


if __name__ == "__main__":
    root, folder, mode = sys.argv[1:]
    folder = Path(folder)
    source = Path(root) / "src/mjlab_microduck/robot/microduck"
    model = mj.MjModel.from_xml_path(str(source / "robot_walk.xml"))
    result = inspect_step(folder, model) if mode == "draft" else build(folder, source, model)
    (folder / ("result.json" if mode == "robot" else "draft.json")).write_text(json.dumps(result, allow_nan=False))
