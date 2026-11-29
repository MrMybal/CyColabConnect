"""Package an older real binary in GitHub mode for isolated updater tests only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

from verify_cyinstaller import ROOT, verify_engine, verify_policy

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--engine', type=Path, required=True)
parser.add_argument('--previous-release', type=Path, required=True)
parser.add_argument('--out', type=Path, required=True)
args = parser.parse_args()
platform = 'win-x64' if os.name == 'nt' else 'linux-x64'
verify_engine(args.engine.resolve(), platform)
verify_policy()
old = json.loads((args.previous_release / 'update.json').read_text(encoding='utf-8'))
asset = old['assets'][platform]['payload']
archive = args.previous_release / asset['file']
assert hashlib.sha256(archive.read_bytes()).hexdigest() == asset['sha256']
payload = args.out.parent / (args.out.name + '-application')
payload.mkdir(parents=True, exist_ok=False)
with zipfile.ZipFile(archive) as zipfile_handle:
    for item in zipfile_handle.infolist():
        destination = (payload / item.filename).resolve()
        assert destination.is_relative_to(payload.resolve())
        zipfile_handle.extract(item, payload)
        if os.name != 'nt' and not item.is_dir():
            destination.chmod((item.external_attr >> 16) & 0o777 or 0o644)
subprocess.run([str(args.engine.resolve()), 'release', '--manifest', str(ROOT/'.cyinstaller/cyinstaller.json'),
    '--changelog', str(ROOT/'CHANGELOG.md'), '--app-dir', str(payload.resolve()), '--version', old['version'],
    '--out', str(args.out.resolve()), '--platform', platform], check=True)
print(f'Test-only GitHub fixture {old["version"]}: {args.out}')
