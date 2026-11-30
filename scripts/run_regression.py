"""One-key regression: syntax check plus Blender end-to-end verification.

Run: python scripts/run_regression.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BLENDER = "E:/Program Files/Blender Foundation/Blender-5.3.0/blender.exe"


def blender_binary():
    override = os.environ.get("BLENDER_BIN")
    if override:
        return override
    found = shutil.which("blender")
    if found:
        return found
    if Path(DEFAULT_BLENDER).exists():
        return DEFAULT_BLENDER
    raise RuntimeError("Set BLENDER_BIN to a Blender 5.3 executable")


def compile_sources():
    targets = []
    for folder in ("addons", "tests", "scripts"):
        targets.extend(ROOT.joinpath(folder).rglob("*.py"))
    for path in sorted(targets):
        result = subprocess.run(
            [sys.executable, "-m", "py_compile", str(path)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(f"py_compile failed for {path}:\n{result.stderr}")
    print(f"REGRESSION: syntax OK ({len(targets)} files)")


def run_blender_verification():
    binary = blender_binary()
    with tempfile.TemporaryDirectory(prefix="blender_autosolder_regression_") as temp:
        config = Path(temp) / "config"
        scripts = Path(temp) / "scripts"
        config.mkdir()
        scripts.mkdir()
        env = os.environ.copy()
        env["BLENDER_USER_CONFIG"] = str(config)
        env["BLENDER_USER_SCRIPTS"] = str(scripts)
        verify = ROOT / "tests" / "verify_addon.py"
        result = subprocess.run(
            [binary, "--background", "--python", str(verify)],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        output = (result.stdout or "") + (result.stderr or "")
        if result.returncode != 0 or "VERIFY: ALL PASS" not in output:
            raise RuntimeError(f"Blender verification failed:\n{output}")
        for line in output.splitlines():
            if line.startswith("VERIFY:"):
                print(line)
    print("REGRESSION: blender verification OK")


def verify_zip(archive):
    binary = blender_binary()
    script = ROOT / "scripts" / "verify_zip_install.py"
    with tempfile.TemporaryDirectory(prefix="blender_autosolder_zip_") as temp:
        config = Path(temp) / "config"
        scripts = Path(temp) / "scripts"
        config.mkdir()
        scripts.mkdir()
        env = os.environ.copy()
        env["BLENDER_USER_CONFIG"] = str(config)
        env["BLENDER_USER_SCRIPTS"] = str(scripts)
        result = subprocess.run(
            [binary, "--background", "--python", str(script), "--", str(archive)],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        output = (result.stdout or "") + (result.stderr or "")
        if result.returncode != 0 or "ZIP_VERIFY: ALL PASS" not in output:
            raise RuntimeError(f"Zip installation verification failed:\n{output}")
    print("REGRESSION: installed zip exposes the solder operator")


def main():
    started = time.monotonic()
    compile_sources()
    run_blender_verification()
    print(f"REGRESSION: ALL PASS in {time.monotonic() - started:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
