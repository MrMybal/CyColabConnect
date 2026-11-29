"""Snapshot publishable sources and generated web assets for a native Linux build."""
import argparse
from pathlib import Path
import subprocess
import tarfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("output", type=Path)
args = parser.parse_args()
result = subprocess.run(["git", "-c", f"safe.directory={root.as_posix()}", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=root, check=True, capture_output=True)
names = {item.decode("utf-8") for item in result.stdout.split(b"\0") if item}
names.update(path.relative_to(root).as_posix() for path in (root / "frontend/dist").rglob("*") if path.is_file())
args.output.parent.mkdir(parents=True, exist_ok=True)
with tarfile.open(args.output, "w") as archive:
    for name in sorted(names):
        source = root / name
        if not source.is_file():
            continue
        archive.add(source, arcname=name, recursive=False)
print(f"Build snapshot: {args.output}")
