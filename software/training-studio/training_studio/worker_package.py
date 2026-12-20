"""Build a portable source bundle from the Studio and installed training engine."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from .config import StudioError


def build(engine, output):
    here = Path(__file__).resolve().parents[1]
    engine = Path(engine).resolve()
    shared = here.parent / "studio/web"
    if not all((engine / name).is_file() for name in (
            "uv.lock", "pyproject.toml", "scripts/export.py", "src/mjlab_microduck/studio_train.py")):
        raise StudioError("本机未找到完整训练引擎，请配置 --training-root 或在服务器单独准备引擎")
    with ZipFile(output,"w",ZIP_DEFLATED,compresslevel=3) as package:
        def add(base, dest, names):
            for name in names:
                path = base / name
                for p in (path.rglob("*") if path.is_dir() else [path]):
                    rel = p.relative_to(base)
                    if any(part.startswith(".") or part=="__pycache__" for part in rel.parts):
                        continue
                    if p.is_symlink() or not p.resolve().is_relative_to(base) or not p.is_file():
                        continue
                    if p.name!="LICENSE" and p.suffix.lower() not in {
                        ".py",".toml",".lock",".html",".css",".js",".md",".json",".png",
                        ".svg",".stl",".xml",".bin",".gz",".sh",".webp",".wasm",".jpg",".woff2"}:
                        continue
                    package.write(p, "microduck-remote/software/"+dest+"/"+rel.as_posix())
        add(engine,"training",["src/mjlab_microduck","scripts","README.md","LICENSE","uv.lock","pyproject.toml"])
        add(here,"training-studio",["run.py","ssh-worker.sh","README.md","NOTICE.md","web","training_studio"])
        add(shared,"studio/web",["duck3d.js","model-worker.js","model","vendor"])
