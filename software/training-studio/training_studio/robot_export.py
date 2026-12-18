"""Export the local training engine's fixed walking reference, never uploaded XML."""
from pathlib import Path
import io
import json
import sys
import xml.etree.ElementTree as ET
import zipfile


def rotation(element):
    from scipy.spatial.transform import Rotation
    w, x, y, z = map(float, element.get("quat").split())
    return Rotation.from_quat([x, y, z, w])


def origin(parent, element):
    ET.SubElement(parent, "origin", xyz=element.get("pos"),
                  rpy=" ".join(map(str, rotation(element).as_euler("xyz"))))


def urdf(tree, model, meshes, colors):
    robot = ET.Element("robot", name="microduck")
    sub = ET.SubElement
    for body in tree.iter("body"):
        link = sub(robot, "link", name=body.get("name"))
        data = body.find("inertial")
        inertia = sub(link, "inertial")
        sub(inertia, "origin", xyz=data.get("pos"))
        sub(inertia, "mass", value=data.get("mass"))
        sub(inertia, "inertia", dict(zip(("ixx", "iyy", "izz", "ixy", "ixz", "iyz"),
                                        data.get("fullinertia").split(), strict=True)))
        for geom in body.findall("geom"):
            category = geom.get("class")
            kind = {"visual": "visual", "collision": "collision",
                    "self_collision_only": "collision"}[category]
            part = sub(link, kind)
            if category == "self_collision_only":
                part.set("name", body.get("name") + "_self_collision_only")
            origin(part, geom)
            sub(sub(part, "geometry"), "mesh", filename="assets/" + meshes[geom.get("mesh")])
            if kind == "visual":
                mat = geom.get("material")
                sub(sub(part, "material", name=mat), "color", rgba=colors[mat])
        for child in body.findall("body"):
            j = child.find("joint")
            joint = sub(robot, "joint", name=j.get("name"), type="revolute")
            sub(joint, "parent", link=body.get("name"))
            sub(joint, "child", link=child.get("name"))
            origin(joint, child)
            sub(joint, "axis", xyz=j.get("axis"))
            low, high = j.get("range").split()
            jid = model.joint(j.get("name")).id
            actuator, = (model.actuator_trnid[:, 0] == jid).nonzero()[0]
            effort = max(abs(model.actuator_forcerange[actuator]))
            sub(joint, "limit", lower=low, upper=high, effort=str(float(effort)), velocity="0")
    ET.indent(robot)
    return ET.tostring(robot, encoding="utf-8", xml_declaration=True)


def glb(tree, folder, meshes, colors):
    import numpy as np
    import trimesh

    def pose(element):
        matrix = np.eye(4)
        matrix[:3, :3] = rotation(element).as_matrix()
        matrix[:3, 3] = list(map(float, element.get("pos").split()))
        return matrix

    scene = trimesh.Scene()
    scene.graph.update(frame_to="robot", matrix=trimesh.transformations.rotation_matrix(
        -np.pi / 2, [1, 0, 0]))

    def add(body, parent):
        name = body.get("name")
        scene.graph.update(frame_from=parent, frame_to=name, matrix=pose(body))
        for index, geom in enumerate(body.findall("geom[@class='visual']")):
            source = geom.get("mesh")
            key = source + "_" + geom.get("material")
            if key not in scene.geometry:
                mesh = trimesh.load_mesh(folder / meshes[source])
                rgba = np.fromstring(colors[geom.get("material")], sep=" ")
                mesh.visual.vertex_colors = (rgba * 255).round().astype(np.uint8)
                scene.geometry[key] = mesh
            scene.graph.update(frame_from=name, frame_to=f"{name}_{index}_{key}",
                               matrix=pose(geom), geometry=key)
        for child in body.findall("body"):
            add(child, name)

    add(tree.find("worldbody/body"), "robot")
    return scene.export(file_type="glb")


def export(root, kind, custom=None):
    import mujoco
    folder = custom or root / "src/mjlab_microduck/robot/microduck"
    xml = folder / "robot_walk.xml"
    tree = ET.parse(xml)
    meshes = {}
    for item in tree.findall("asset/mesh"):
        filename = item.get("file")
        if Path(filename).name != filename or not filename.endswith(".stl"):
            raise ValueError("Unexpected mesh")
        meshes[Path(filename).stem] = filename
    colors = {m.get("name"): m.get("rgba") for m in tree.findall("asset/material")}
    model = mujoco.MjModel.from_xml_path(str(xml))
    if (model.nbody, model.njnt, model.nu) != (16, 15, 14) or model.jnt_pos.any():
        raise ValueError("Unexpected robot structure")
    if kind == "info":
        return json.dumps(dict(mass=round(model.body_mass.sum()*1000, 2),
                               links=model.nbody-1, joints=model.nu)).encode()
    if kind == "glb":
        return glb(tree, folder / "assets", meshes, colors)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        if kind == "urdf":
            archive.writestr("microduck.urdf", urdf(tree, model, meshes, colors))
        elif kind == "mjcf":
            archive.write(xml, xml.name)
        else:
            raise ValueError(kind)
        for filename in meshes.values():
            archive.write(folder / "assets" / filename, "assets/" + filename)
        if custom:
            archive.write(folder / "config.json", "robot-config.json")
            archive.write(folder / "robot.json", "robot.json")
        if (root / "LICENSE").is_file():
            archive.write(root / "LICENSE", "LICENSE")
        archive.writestr("README.txt", "Microduck / robot_walk.xml — Pollen Robotics\n"
                         "训练引擎行走参考模型，不含 HD1910 运行时驱动。解压后保持 assets 相对路径。\n"
                         "URDF 中名称以 _self_collision_only 结尾的碰撞体仅供自碰撞。需在目标引擎另配过滤。\n"
                         "URDF 为转换版本，根部固定，速度上限 0 表示未配置，使用控制器前须按实际硬件填写。\n")
    return output.getvalue()


if __name__ == "__main__":
    sys.stdout.buffer.write(export(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]) if len(sys.argv)>3 else None))
