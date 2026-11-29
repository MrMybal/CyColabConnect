"""Combine native platform releases into one GitHub-mode catalog."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import json

from verify_cyinstaller import verify_engine, verify_policy

parser = argparse.ArgumentParser()
parser.add_argument("--engine", required=True, type=Path)
parser.add_argument("--version", required=True)
parser.add_argument("--previous", type=Path)
parser.add_argument("--out", type=Path, help="Separate candidate directory (default: out/vVERSION)")
parser.add_argument("platforms", nargs=2, type=Path)
args = parser.parse_args()
verify_engine(args.engine.resolve(), "win-x64" if args.engine.suffix == ".exe" else "linux-x64")
verify_policy(args.previous)
root = Path(__file__).resolve().parents[1]
output = (args.out or root / "out" / ("v" + args.version)).resolve()
if output.exists():
    raise SystemExit(f"Release output already exists: {output}")
manifest = (root / ".cyinstaller/cyinstaller.json").read_bytes()
for folder in args.platforms:
    if (folder / "cyinstaller.json").read_bytes() != manifest:
        raise SystemExit(f"Platform manifest differs: {folder}")
    if (folder / "update.json.sig").exists():
        raise SystemExit(f"Unexpected signature in GitHub-mode assets: {folder}")
output.mkdir(parents=True)
for folder in args.platforms:
    for source in folder.iterdir():
        if source.name in {"update.json", "update.json.sig", "SHA256SUMS.txt", "cyinstaller.json"}:
            continue
        target = output / source.name
        if target.exists():
            raise SystemExit(f"Duplicate release asset: {source.name}")
        shutil.copy2(source, target)
(output / "cyinstaller.json").write_bytes(manifest)
command = [str(args.engine), "release-manifest", "--manifest", str(root / ".cyinstaller/cyinstaller.json"),
    "--changelog", str(root / "CHANGELOG.md"), "--version", args.version, "--assets", str(output),
    "--out", str(output / "update.json")]
if args.previous:
    command.extend(["--previous", str(args.previous.resolve())])
subprocess.run(command, check=True)
catalog = json.loads((output / "update.json").read_text(encoding="utf-8"))
if catalog.get("signing") != {"mode": "github"}:
    raise SystemExit("Generated catalog does not declare GitHub verification")
lines = [f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}" for path in sorted(output.iterdir()) if path.is_file()]
(output / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"Combined GitHub-mode release: {output}")
