"""Verify offline setups and independent/movable portable copies without real accounts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import urllib.request
import uuid
import zipfile

from verify_standalone import close_process, verify_tray

parser = argparse.ArgumentParser()
parser.add_argument("release", type=Path)
args = parser.parse_args()
release = args.release.resolve()
root = Path(os.environ.get("COLABCONNECT_TEST_ROOT", Path(__file__).resolve().parents[1] / "build")) / ("release-smoke-" + uuid.uuid4().hex[:8])
root.mkdir(parents=True)
win = os.name == "nt"
platform = "win-x64" if win else "linux-x64"
exe = "CyColabConnect" + (".exe" if win else "")
catalog = json.loads((release / "update.json").read_text(encoding="utf-8"))
assets = catalog["assets"][platform]
env = {**os.environ, "CYI_SANDBOX": str(root / "sandbox")}
env.pop("COLABCONNECT_HOME", None)
env.pop("COLABCONNECT_NOTEBOOKS", None)

def run(*parts, **kwargs):
    result = subprocess.run([str(p) for p in parts], env=env, capture_output=True, timeout=600, **kwargs)
    if result.returncode != 0:
        raise RuntimeError((parts, result.returncode, result.stdout.decode(errors="replace"), result.stderr.decode(errors="replace")))
    return result.stdout

def extract(source, target):
    with zipfile.ZipFile(source) as archive:
        for item in archive.infolist():
            destination = (target / item.filename).resolve()
            assert destination.is_relative_to(target.resolve())
            archive.extract(item, target)
            if not win and not item.is_dir():
                destination.chmod((item.external_attr >> 16) & 0o777 or 0o644)

def request(port, path, body=None, method=None):
    data = json.dumps(body).encode() if body is not None else None
    call = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(call, timeout=5) as response:
        content = response.read()
        return json.loads(content) if 'application/json' in response.headers.get('Content-Type','') else content

def app(folder, expected_dir, create=False, expected_name=None, settings=60):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    log_path = root / (folder.name + "-launch.log")
    # Installed-mode storage is isolated too; portable mode must derive its own path.
    child_env = {**env, "COLABCONNECT_PORT": str(port)}
    portable = (folder / "_cyinstall/portable.json").is_file()
    if not portable:
        child_env["COLABCONNECT_HOME"] = str(expected_dir)
    with log_path.open("wb") as log:
        process = subprocess.Popen([str(folder / exe), "--no-browser"], env=child_env, stdout=log, stderr=log)
        try:
            for _ in range(200):
                if process.poll() is not None:
                    raise RuntimeError(log_path.read_text(errors="replace"))
                try:
                    info = request(port, "/api/info")
                    break
                except OSError:
                    time.sleep(.2)
            else:
                raise RuntimeError("Application did not start")
            assert info["version"] == catalog["version"]
            assert info["install_mode"] == "managed", info
            assert request(port, "/api/update")["verification_mode"] == "github"
            if win:
                verify_tray(process.pid)
            assert Path(info["notebooks_dir"]).resolve() == (expected_dir / "notebooks").resolve(), info
            assert b"DocData/viewer.js" in request(port, "/Documentation/Documentation.html")
            assert request(port, "/api/settings")["auto_stop_minutes"] == settings
            notebooks = request(port, "/api/notebooks")
            if expected_name:
                assert expected_name in [item["name"] for item in notebooks], notebooks
            if create:
                request(port, "/api/notebooks", {"name": "Portable persistence", "accelerator": "NONE"})
                request(port, "/api/settings", {"auto_stop_minutes": 30}, "PUT")
            close_process(process.pid, tray_menu=win)
            assert process.wait(20) == 0
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(10)

setup = release / assets["setup"]["file"]
if not win:
    setup.chmod(0o755)
installed = root / "installed"
run(setup, "--silent", "--dir", installed)
app(installed, (root / "installed-data").resolve())
portable_archive = release / assets["portable"]["file"]
first, second, moved = root / "portable-A", root / "portable-B", root / "Portable moved épreuve"
extract(portable_archive, first)
extract(portable_archive, second)
app(first, (first / "UserData/config").resolve(), create=True)
first.rename(moved)
app(moved, (moved / "UserData/config").resolve(), expected_name="Portable persistence", settings=30)
app(second, (second / "UserData/config").resolve())
engine = installed / "_cyinstall" / ("cyinstall.exe" if win else "cyinstall")
run(engine, "--yes", "uninstall", "--clean", "--keep", "config,data")
assert not (installed / exe).exists()
report = {"version": catalog["version"], "platform": platform, "offline_setup": True, "managed_startup": True,
          "portable_local_data": True, "portable_move_persistence": True, "independent_second_copy": True, "uninstall": True,
          "windows_tray": "verified in installed and portable editions" if win else "n/a"}
(root / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps({**report, "evidence": str(root / "result.json")}, indent=2))
