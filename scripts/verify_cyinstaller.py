"""Verify the pinned engine files before executing downloaded tools."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify_engine(engine: Path, platform: str) -> None:
    lock = json.loads((ROOT / ".cyinstaller/engine-lock.json").read_text(encoding="utf-8"))
    expected_name = "cyinstall.exe" if platform == "win-x64" else "cyinstall"
    if engine.name != expected_name:
        raise ValueError(f"Expected the {platform} engine named {expected_name}")
    for name, expected in lock["files"][platform].items():
        path = engine.parent / name
        with path.open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"CyInstaller SHA-256 mismatch: {name}")


def verify_policy(previous: Path | None = None) -> None:
    manifest = json.loads((ROOT / ".cyinstaller/cyinstaller.json").read_text(encoding="utf-8"))
    if manifest.get("signing") != {"mode": "github"}:
        raise ValueError("This distribution requires explicit GitHub verification without a signing key")
    if manifest["app"]["id"] != "mrmybal.cycolabconnect" or manifest["app"]["name"] != "CyColabConnect":
        raise ValueError("Keep the permanent application identity and real product name")
    install = manifest["install"]
    if install.get("allow_custom_dir") is not True:
        raise ValueError("The installer must allow a user-selected destination")
    if install.get("default_dir", {}).get("user", "{programs}/{app.name}") != "{programs}/{app.name}":
        raise ValueError("Keep the existing programs parent and use the product name as the final folder")
    if previous:
        old = json.loads(previous.read_text(encoding="utf-8"))
        if old.get("signing", {}).get("mode", "ed25519") != "github":
            raise ValueError("The previous catalog uses signed verification; migrate through a fresh installation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--platform", choices=["win-x64", "linux-x64"], required=True)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    verify_engine(args.engine.resolve(), args.platform)
    verify_policy(args.previous)
    print(f"CyInstaller {args.platform}: pinned CLI/UI hashes and GitHub policy verified")
