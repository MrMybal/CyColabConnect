"""Exercise default/custom setup destinations and preserve existing install paths.

Only the engine writes installation receipts, integration records and registry.
All test installations use CYI_SANDBOX; no personal installation is touched.
"""
from __future__ import annotations

import argparse
import atexit
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import urllib.request
import uuid

from verify_standalone import close_process, verify_tray


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", required=True, type=Path)
    parser.add_argument("--old-release", required=True, type=Path)
    parser.add_argument("--work", type=Path, default=Path(tempfile.gettempdir()))
    args = parser.parse_args()
    release, old_release = args.release.resolve(), args.old_release.resolve()
    root = args.work.resolve() / ("CyColabConnect-paths-" + uuid.uuid4().hex[:8])
    root.mkdir(parents=True)
    win = os.name == "nt"
    platform, suffix = ("win-x64", ".exe") if win else ("linux-x64", "")
    catalog = json.loads((release / "update.json").read_text(encoding="utf-8"))
    old = json.loads((old_release / "update.json").read_text(encoding="utf-8"))
    assert old["signing"] == catalog["signing"] == {"mode": "github"}
    assert old["version"] != catalog["version"], "Use a real earlier release for the update test"
    report = {"platform": platform, "version": catalog["version"], "scenarios": []}
    cleanups = []

    def cleanup():
        for executable, environment in cleanups:
            if executable.exists():
                subprocess.run([str(executable), "--yes", "uninstall", "--clean", "--keep", "config,data"],
                               env=environment, capture_output=True, timeout=120)

    atexit.register(cleanup)
    scenarios = [(custom, phase) for custom in (False, True) for phase in ("existing-update", "fresh")]
    for custom, phase in scenarios:
        group = root / ("custom" if custom else "default") / phase
        sandbox = group / "sandbox"
        data = sandbox / "home/.colabconnect"
        (data / "notebooks").mkdir(parents=True)
        markers = {data / "settings.json": b'{"auto_stop_minutes":30}',
                   data / "notebooks/preserved.ipynb": b'{"nbformat":4,"nbformat_minor":5,"metadata":{},"cells":[]}'}
        for path, content in markers.items():
            path.write_bytes(content)
        default = sandbox / ("LocalAppData/Programs" if win else "home/.local/opt") / "CyColabConnect"
        install = group / "Dossier choisi épreuve/CyColabConnect" if custom else default
        engine = install / ("_cyinstall/cyinstall" + suffix)
        env = {**os.environ, "CYI_SANDBOX": str(sandbox), "CYI_RELEASES_DIR": str(root / "releases"),
               "COLABCONNECT_HOME": str(data)}
        env.pop("COLABCONNECT_NOTEBOOKS", None)
        cleanups.append((engine, env))
        # FolderSource reads only this version; no GitHub credentials or accounts.
        import shutil
        repository = root / "releases/MrMybal/CyColabConnect" / ("v" + catalog["version"])
        if not repository.exists():
            shutil.copytree(release, repository)

        def run(*parts):
            result = subprocess.run([str(p) for p in parts], env=env, capture_output=True, timeout=600)
            assert result.returncode == 0, (parts, result.returncode, result.stdout[-2000:], result.stderr[-2000:])

        def receipt():
            value = json.loads((install / "_cyinstall/app-install.json").read_text(encoding="utf-8"))
            assert value["app_id"] == "mrmybal.cycolabconnect"
            installed_manifest = json.loads((install / "_cyinstall/cyinstaller.json").read_text(encoding="utf-8"))
            assert installed_manifest["app"]["name"] == "CyColabConnect"
            assert Path(value["install_dir"]).resolve() == install.resolve(), value
            assert value["scope"] == "user"
            return value

        def preserved():
            for path, content in markers.items():
                assert path.read_bytes() == content, path

        def integrations():
            if win:
                import winreg
                key = r"Software\CyInstaller-Sandbox\HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\mrmybal.cycolabconnect"
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, access=winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as registered:
                    assert winreg.QueryValueEx(registered, "DisplayName")[0] == "CyColabConnect"
                    assert Path(winreg.QueryValueEx(registered, "InstallLocation")[0]).resolve() == install.resolve()
                links = list(sandbox.rglob("CyColabConnect.lnk"))
                assert len(links) == 1, links
                # Read the link created by the installer; never modify it ourselves.
                code = "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); $s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:CYI_TEST_LINK); $s.TargetPath"
                target = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", code],
                    env={**env, "CYI_TEST_LINK": str(links[0])}, encoding="utf-8-sig").strip()
                assert Path(target).samefile(install / "CyColabConnect.exe"), target
            else:
                links = list(sandbox.rglob("CyColabConnect.desktop"))
                assert len(links) == 1, links
                text = links[0].read_text()
                assert "Name=CyColabConnect\n" in text and str(install / "CyColabConnect") in text

        def launch():
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            with (group / "application.log").open("wb") as log:
                process = subprocess.Popen([str(install / ("CyColabConnect" + suffix)), "--no-browser"],
                    env={**env, "COLABCONNECT_PORT": str(port)}, stdout=log, stderr=log)
                try:
                    for _ in range(250):
                        assert process.poll() is None, "Application exited; inspect the private test log"
                        try:
                            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=1) as response:
                                info = json.load(response)
                            break
                        except OSError:
                            time.sleep(.2)
                    else:
                        raise TimeoutError("Application did not start")
                    assert info["version"] == catalog["version"] and info["install_mode"] == "managed"
                    assert Path(info["notebooks_dir"]).resolve() == (data / "notebooks").resolve()
                    if win:
                        verify_tray(process.pid)
                    close_process(process.pid, tray_menu=win)
                    assert process.wait(30) == 0
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(10)

        source, source_catalog = (old_release, old) if phase == "existing-update" else (release, catalog)
        setup = source / source_catalog["assets"][platform]["setup"]["file"]
        if not win:
            setup.chmod(0o755)
        options = ["--silent"] + (["--dir", str(install)] if custom else [])
        run(setup, *options)
        before = receipt()
        if phase == "existing-update":
            assert before["version"] == old["version"]
            run(engine, "--json", "--yes", "update", "--apply")
        assert receipt()["version"] == catalog["version"]
        assert not custom or not default.exists(), "Custom setup must not create a second default install"
        integrations()
        launch()
        preserved()
        # Repair the same version from the refreshed payload; no version bump
        # or invented relocation record is needed for packaging corrections.
        asset = catalog["assets"][platform]["payload"]
        run(engine, "--json", "--yes", "repair", "--full", "--payload", release / asset["file"], "--sha256", asset["sha256"])
        assert receipt()["version"] == catalog["version"]
        integrations()
        preserved()
        run(engine, "--json", "--yes", "uninstall", "--clean", "--keep", "config,data")
        for _ in range(300):
            if not (install / ("CyColabConnect" + suffix)).exists():
                break
            time.sleep(.1)
        assert not (install / ("CyColabConnect" + suffix)).exists()
        # Windows cleans its running engine asynchronously; the next scenario
        # has its own sandbox rather than overwriting an occupied destination.
        preserved()
        report["scenarios"].append({"destination": "custom" if custom else "default", "phase": phase,
            "installation_name": install.name, "integrations": True, "startup_and_shutdown": True,
            "path_preserved": True, "same_version_repair": True, "uninstall_kept_data": True})
        (root / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report["scenarios"][-1]), flush=True)
    (root / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"passed": len(report["scenarios"]), "evidence": str(root / "result.json")}, indent=2))


if __name__ == "__main__":
    main()
