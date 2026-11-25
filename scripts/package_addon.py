"""Package the Blender_AutoSolder addon into dist/.

Run: python scripts/package_addon.py
"""
import ast
import time
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import run_regression

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "addons" / "Blender_AutoSolder"
DIST = ROOT / "dist"


def addon_version():
    tree = ast.parse((SOURCE / "__init__.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "bl_info"
            for target in node.targets
        ):
            version = ast.literal_eval(node.value)["version"]
            return ".".join(str(part) for part in version)
    raise RuntimeError("bl_info version not found in addon source")


def main():
    started = time.monotonic()
    run_regression.main()
    version = addon_version()
    name = f"Blender_AutoSolder-{version}"
    root = "Blender_AutoSolder"
    DIST.mkdir(parents=True, exist_ok=True)
    archive_path = DIST / f"{name}.zip"
    files = sorted(
        path
        for path in SOURCE.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    )
    with ZipFile(archive_path, "w", ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, Path(root) / path.relative_to(SOURCE))
    with ZipFile(archive_path) as archive:
        members = archive.namelist()
        expected = [f"{root}/__init__.py"] + [f"{root}/{name}.py" for name in ("geometry", "operator", "menu", "panel")]
        assert sorted(expected) == sorted(members), members
        assert all(
            "__pycache__" not in member and not member.endswith(".pyc")
            for member in members
        ), members
    run_regression.verify_zip(archive_path)
    print("PACKAGE:", archive_path, "root:", root, "files:", len(members), "elapsed:", f"{time.monotonic() - started:.2f}s")


if __name__ == "__main__":
    main()
