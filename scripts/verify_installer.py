"""Exercise real GitHub-mode application releases using CyInstaller's sandbox.

No real Colab account is used. All installation receipts, files and integrations
are isolated by CYI_SANDBOX; the test uninstalls its application at the end.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time
import urllib.request
import uuid

import psutil

from verify_standalone import close_process
from verify_cyinstaller import verify_engine

APP_ID = "mrmybal.cycolabconnect"
PLATFORM = "win-x64" if os.name == "nt" else "linux-x64"
SUFFIX = ".exe" if os.name == "nt" else ""
PROCESS_OPTIONS = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", required=True, type=Path)
    parser.add_argument("--old-release", required=True, type=Path)
    parser.add_argument("--new-release", required=True, type=Path)
    parser.add_argument("--work", type=Path, help="Parent directory for isolated installation tests")
    args = parser.parse_args()
    verify_engine(args.engine.resolve(), PLATFORM)
    task_root = Path(__file__).resolve().parents[1]
    root = (args.work or task_root / "build") / ("installer-check-" + uuid.uuid4().hex[:8])
    install = root / "installed"
    sandbox = root / "sandbox"
    data = sandbox / "home" / ".colabconnect"
    data.mkdir(parents=True)
    (data / "notebooks").mkdir()
    markers = {
        data / "settings.json": b'{"auto_stop_minutes":30}',
        data / "notebooks" / "preserved.ipynb": b'{"nbformat":4,"nbformat_minor":5,"metadata":{},"cells":[]}',
    }
    for path, content in markers.items():
        path.write_bytes(content)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {**os.environ, "CYI_SANDBOX": str(sandbox), "CYI_RELEASES_DIR": str(root / "releases"),
           "COLABCONNECT_HOME": str(data), "COLABCONNECT_PORT": str(port)}
    releases = root / "releases" / "MrMybal" / "CyColabConnect"
    old = json.loads((args.old_release / "update.json").read_text(encoding="utf-8"))
    new = json.loads((args.new_release / "update.json").read_text(encoding="utf-8"))
    assert old.get("signing") == new.get("signing") == {"mode": "github"}
    for source, version in ((args.old_release, old["version"]), (args.new_release, new["version"])):
        shutil.copytree(source, releases / ("v" + version))
    receipt = install / "_cyinstall" / "app-install.json"
    engine = install / "_cyinstall" / ("cyinstall" + SUFFIX)
    process = None
    relaunched_pid = None
    report = {}

    def cli(*arguments, allowed=(0,), executable=None):
        result = subprocess.run([str(executable or engine), "--json", "--yes", *arguments],
                                env=env, capture_output=True, timeout=600, **PROCESS_OPTIONS)
        output = result.stdout.decode("utf-8", errors="replace")
        if result.returncode not in allowed:
            raise AssertionError((arguments, result.returncode, output, result.stderr.decode(errors="replace")))
        events = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
        final = next((event for event in reversed(events) if event.get("type") == "result"), {})
        return result.returncode, final

    def wait_app(version):
        for _ in range(120):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=1) as response:
                    info = json.load(response)
                if info["version"] == version:
                    assert info["install_mode"] == "managed", info
                    assert Path(info["notebooks_dir"]).resolve() == data / "notebooks", info
                    return info
            except OSError:
                pass
            time.sleep(0.2)
        log = data / "application.log"
        raise AssertionError(log.read_text(encoding="utf-8", errors="replace") if log.exists() else "Application failed to start")

    def assert_data():
        for path, content in markers.items():
            assert path.read_bytes() == content, str(path)

    try:
        setup = args.old_release / old["assets"][PLATFORM]["setup"]["file"]
        if os.name != "nt":
            setup.chmod(0o755)
        occupied = root / "occupied"
        occupied.mkdir()
        marker = occupied / "keep.txt"
        marker.write_text("preserve")
        refusal = subprocess.run([str(setup.resolve()), "--silent", "--dir", str(occupied)], env=env, timeout=120)
        assert refusal.returncode != 0 and marker.read_text() == "preserve"
        report["occupied_destination_refused"] = True
        first = subprocess.run([str(setup.resolve()), "--silent", "--dir", str(install)], env=env, timeout=120)
        assert first.returncode == 0
        assert json.loads(receipt.read_text(encoding="utf-8"))["version"] == old["version"]
        report["offline_setup"] = old["version"]
        assert_data()

        altered = releases / ("v" + new["version"]) / new["assets"][PLATFORM]["payload"]["file"]
        original = altered.read_bytes()
        altered.write_bytes(original + b"altered-payload")
        failed = subprocess.run([str(engine), "--json", "update", "--download-only"], env=env, capture_output=True, timeout=120,
                                **PROCESS_OPTIONS)
        assert failed.returncode not in (0, 100, 102)
        altered.write_bytes(original)
        assert json.loads(receipt.read_text(encoding="utf-8"))["version"] == old["version"]
        assert_data()
        report["altered_payload_rejected"] = True
        _, checked = cli("check", allowed=(100, 102))
        assert checked["latest_version"] == new["version"]
        cli("update", "--download-only", allowed=(102,))
        report["github_hash_verified_download"] = True

        process = subprocess.Popen([str(install / ("CyColabConnect" + SUFFIX)), "--no-browser"], env=env)
        wait_app(old["version"])
        # A relaunched process may inherit native pipe handles. Wait for the
        # updater itself and keep its output in a file rather than awaiting EOF.
        with (root / "update.log").open("wb") as update_log:
            update = subprocess.Popen([str(engine), "--json", "--yes", "update", "--apply", "--wait-pid", str(process.pid),
                                       "--relaunch", "--relaunch-args=--no-browser"], env=env,
                                      stdout=update_log, stderr=update_log, **PROCESS_OPTIONS)
            close_process(process.pid)
            assert process.wait(20) == 0
            assert update.wait(600) == 0
        wait_app(new["version"])
        executable = (install / ("CyColabConnect" + SUFFIX)).resolve()
        matches = [candidate.pid for candidate in psutil.process_iter(["exe"])
                   if candidate.info["exe"] and Path(candidate.info["exe"]).resolve() == executable]
        assert len(matches) == 1, matches
        relaunched_pid = matches[0]
        command = psutil.Process(relaunched_pid).cmdline()
        assert "--cy-updated-from" in command and old["version"] in command, command
        _, startup = cli("startup")
        assert startup["status"] == "ok"
        report["github_update_and_relaunch"] = f"{old['version']} -> {new['version']}"
        report["startup_confirmed"] = True
        assert_data()
        close_process(relaunched_pid)
        for _ in range(100):
            if not psutil.pid_exists(relaunched_pid) or psutil.Process(relaunched_pid).status() == psutil.STATUS_ZOMBIE:
                break
            time.sleep(.2)
        else:
            raise TimeoutError("Relaunched application did not close")
        relaunched_pid = None

        cli("rollback")
        assert json.loads(receipt.read_text(encoding="utf-8"))["version"] == old["version"]
        report["rollback"] = True
        cli("update", "--apply")
        for attempt in range(4):
            code, _ = cli("startup", allowed=(0, 103))
            assert code == (103 if attempt == 3 else 0)
        report["startup_103"] = True
        cli("rollback")
        cli("uninstall", "--clean", "--keep", "config,data")
        assert_data()
        assert not (install / ("CyColabConnect" + SUFFIX)).exists()
        report["uninstall_kept_configuration_and_notebooks"] = True
        report["data_sha256"] = {str(p.relative_to(data)): hashlib.sha256(content).hexdigest() for p, content in markers.items()}
        (root / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps({"result": report, "evidence": str(root / "result.json")}, indent=2), flush=True)
    finally:
        for pid in (relaunched_pid, process.pid if process else None):
            if pid and psutil.pid_exists(pid):
                close_process(pid)
                try:
                    psutil.Process(pid).wait(15)
                except psutil.TimeoutExpired:
                    psutil.Process(pid).terminate()



if __name__ == "__main__":
    main()
