"""Product paths for source checkouts and the standalone application."""

import os
import json
import sys
from pathlib import Path


def installation_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def portable_data_dir(root: Path | None = None) -> Path | None:
    """Read CyInstaller's portable layout without inventing installation state."""
    root = (root or installation_root()).resolve()
    marker = root / "_cyinstall" / "portable.json"
    if not marker.is_file():
        return None
    try:
        identity = json.loads(marker.read_text(encoding="utf-8"))
        receipt = json.loads((root / "_cyinstall/app-install.json").read_text(encoding="utf-8"))
        if (identity.get("portable_format") != 1 or identity.get("app_id") != "mrmybal.cycolabconnect"
                or receipt.get("app_id") != identity["app_id"] or receipt.get("portable") is not True
                or receipt.get("install_dir") != "."):
            raise ValueError("Invalid portable identity or receipt")
        relative = Path(receipt["paths"]["config"])
        directory = (root / relative).resolve()
        if relative.is_absolute() or directory == root or not directory.is_relative_to(root):
            raise ValueError("Portable data path escapes the application")
        if directory.is_relative_to(root / "_cyinstall"):
            raise ValueError("Portable data path overlaps the engine")
        return directory
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError("Invalid CyColabConnect portable layout; restore the portable archive.") from exc


def frontend_dist() -> Path:
    if override := os.environ.get("COLABCONNECT_FRONTEND"):
        return Path(override).resolve()
    resources = Path(getattr(sys, "_MEIPASS", installation_root()))
    return resources / "frontend" / "dist"
