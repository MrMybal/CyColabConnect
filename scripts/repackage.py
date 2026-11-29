"""Refresh CyInstaller packaging and manuals using a validated release's binaries.

Run on the target platform. No application compilation or dependency resolution
is performed. Every application file outside the manuals must remain identical.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import zipfile

from verify_cyinstaller import ROOT, verify_engine, verify_policy

DOCUMENT_FILES = {"README.md", "README.fr.md", "CHANGELOG.md", "LICENSE", "NOTICE"}
DOCUMENT_DIRS = {"Documentation", "docs"}


def application_file(name: str) -> bool:
    path = PurePosixPath(name)
    return path.parts[0] not in DOCUMENT_DIRS | {"_cyinstall"} and name not in DOCUMENT_FILES


def inventory(archive: zipfile.ZipFile) -> dict[str, str]:
    return {item.filename: hashlib.sha256(archive.read(item)).hexdigest()
            for item in archive.infolist() if not item.is_dir() and application_file(item.filename)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--platform", choices=["win-x64", "linux-x64"], required=True)
    parser.add_argument("--previous-release", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    expected_platform = "win-x64" if os.name == "nt" else "linux-x64"
    if args.platform != expected_platform:
        raise ValueError("Repackage natively on the target platform (WSL is supported)")
    engine, previous, output = args.engine.resolve(), args.previous_release.resolve(), args.out.resolve()
    if output.exists():
        raise FileExistsError(output)
    verify_engine(engine, args.platform)
    verify_policy(previous / "update.json")
    old = json.loads((previous / "update.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / ".cyinstaller/cyinstaller.json").read_text(encoding="utf-8"))
    # Read version without importing application dependencies or executing its code.
    import tomllib
    version = tomllib.loads((ROOT / "backend/pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if old["version"] != version or old["app_id"] != manifest["app"]["id"]:
        raise ValueError("Repackaging must preserve the released version and permanent identity")
    asset = old["assets"][args.platform]["payload"]
    source = previous / asset["file"]
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != asset["sha256"]:
            raise ValueError("The previously validated payload's SHA-256 does not match its catalog")
    with tempfile.TemporaryDirectory(prefix="CyColabConnect-repackage-") as temporary:
        app_dir = Path(temporary).resolve() / "application"
        app_dir.mkdir()
        with zipfile.ZipFile(source) as archive:
            before = inventory(archive)
            for item in archive.infolist():
                if item.is_dir() or not application_file(item.filename):
                    continue
                target = (app_dir / item.filename).resolve()
                if not target.is_relative_to(app_dir):
                    raise ValueError("Unsafe payload path")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(item))
                if os.name != "nt":
                    target.chmod((item.external_attr >> 16) & 0o777 or 0o644)
        for name in DOCUMENT_FILES:
            shutil.copy2(ROOT / name, app_dir / name)
        for name in DOCUMENT_DIRS:
            shutil.copytree(ROOT / name, app_dir / name)
        subprocess.run([str(engine), "release", "--manifest", str(ROOT / ".cyinstaller/cyinstaller.json"),
                        "--changelog", str(ROOT / "CHANGELOG.md"), "--app-dir", str(app_dir),
                        "--version", version, "--out", str(output), "--platform", args.platform], check=True)
    new = json.loads((output / "update.json").read_text(encoding="utf-8"))
    assert new["version"] == version and new["signing"] == old["signing"]
    with zipfile.ZipFile(output / new["assets"][args.platform]["payload"]["file"]) as archive:
        after = inventory(archive)
    if before != after:
        raise ValueError("Application files changed during packaging; do not publish these artifacts")
    print(json.dumps({"version": version, "platform": args.platform,
                      "application_files_unchanged": len(before), "compilation": False,
                      "output": str(output)}, indent=2))


if __name__ == "__main__":
    main()
