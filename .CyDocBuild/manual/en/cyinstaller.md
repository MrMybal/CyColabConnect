---
id: cyinstaller
title: CyInstaller installation and distribution
description: Build GitHub-mode distributions, migrate data and verify installed and portable updates.
section: Installation and updates
parent: updates
order: 80
revision: 4
previous: updates
next: configuration
---

The manifest `.cyinstaller/cyinstaller.json` keeps the permanent identity `mrmybal.cycolabconnect` and the public distribution repository `MrMybal/CyColabConnect`. Version 0.4.0 explicitly uses `"signing": {"mode": "github"}`. CyInstaller obtains releases over HTTPS and checks their SHA-256 hashes. This mode provides no publisher cryptographic signature; control of the repository also controls the published hashes.

Windows x64 and Linux x64 (Ubuntu 24.04 / glibc 2.39+) have native binaries, offline installers and complete portable archives. Linux also has a Debian package. Source launchers remain available for macOS.

## Choose the installation folder {#installation-folder}

The Windows setup proposes `%LOCALAPPDATA%/Programs/CyColabConnect`; the Linux `.run` proposes `~/.local/opt/CyColabConnect`. The final folder is the real product name, without an installer suffix. Both let you choose another permitted, writable destination. Program Files is not mandatory. The Debian package uses its fixed package-managed `/opt/mrmybal.cycolabconnect` location; choose `.run` or the portable edition for a custom program folder.

Changing this default does not move an existing installation: updates keep its recorded location. Do not rename installed folders or edit receipts/registry entries. To relocate one, back up the data, close the application, use its own uninstaller while keeping `config,data`, and reinstall into an available folder. If the target is occupied, finish the supported uninstall/migration first; do not add a suffix to bypass the refusal. Moving a complete portable copy remains a separate supported operation.

## Build a release in GitHub mode {#construire-une-release-signee}

Download the platform's CyInstaller engine archive from the application release, or from the upstream release when you have access. Check the download against its published `SHA256SUMS.txt` before extracting it. `.cyinstaller/engine-lock.json` pins the upstream version and CLI/UI file hashes; packaging verifies both files before executing the engine. Keep the matching CLI and UI together.

```powershell
.\scripts\package.ps1 -Engine <CyInstaller>/cyinstall.exe
# For a later GitHub-mode version:
# add -Previous <previous-GitHub-release>/update.json
```

No signing key or signing workflow is used. The script builds the interface, documentation and native application, runs its checks, then writes Windows files to `out/v<version>-win-x64`. Generate Linux files with its native engine, then combine both outputs:

```bash
scripts/package-linux.sh <linux-cyinstall> [previous-GitHub-update.json]
python scripts/assemble_release.py --engine <cyinstall> --version 0.4.0 out/v0.4.0-win-x64 out/v0.4.0-linux-x64
```

`scripts/release.ps1` also coordinates assembly; its explicit `-Publish` option requires an authenticated `gh` CLI. Publish every generated installer, complete portable archive, updater payload, engine archive, `cyinstaller.json`, `update.json` and `SHA256SUMS.txt`. A GitHub-mode release has no `update.json.sig`. All compilation and verification run locally; GitHub Actions is unnecessary.

## Migrate an existing archive {#migrer-une-archive-existante}

1. Close the old application, executions, transfers and terminals.
2. Back up `~/.colabconnect` and any external notebook folders to a separate location and verify the copy.
3. Run the official offline setup downloaded from the application release. Use a separate empty folder for an unmanaged archive; a first installation refuses an occupied destination.
4. Launch the new application and verify notebooks, settings and Google sign-in before removing the old program copy.

The default data folder and `COLABCONNECT_HOME` / `COLABCONNECT_NOTEBOOKS` overrides remain unchanged. A source checkout uses `git pull` and disables automatic checks. Never manufacture an installation receipt. Normal uninstall keeps user data; for full program cleanup while keeping notebooks and settings, use CyInstaller's `uninstall --clean --keep config,data` and retain a separate backup.

## Migrate an Ed25519 preview {#verification-migration}

Local 0.3.x previews adopted Ed25519. Their normal updater must reject the unsigned GitHub-mode 0.4.0 catalog. This is an intentional trust rule, not an unavailable-update or network error. A root-authority installation has the same restriction. Version 0.4.0 starts a new GitHub-mode installation; it does not reset the verification policy of an existing installation.

After saving and backing up your data, close the old copy and use its own CyInstaller uninstaller to remove the program while keeping `config,data`. Then install 0.4.0 from the official offline setup. Reuse the now-empty program folder if desired. The unchanged `~/.colabconnect` location preserves notebooks and settings. Keep the previous installer until the new copy is verified. Do not delete trust files or copy a new receipt into an old installation to bypass its policy.

## Migrate a signed portable copy {#portable-migration}

Close the old portable copy and back up its entire folder. Extract the new `*-portable.zip` into an empty folder, then copy the old `UserData` contents into the new copy. Transfer application data only: keep the new archive's `_cyinstall`, receipt and updater launcher. Retain the old copy for recovery. A different absolute data path or computer may require Google sign-in again.

Once a copy already uses GitHub mode, update it directly through its own `_cyinstall` engine or bundled `CyInstallerUpdate` launcher. Keep `UserData/config` as its configuration and data directory; the manifest preserves the entire `UserData` folder. Move the whole portable directory together.

## Lifecycle {#cycle-de-vie}

At managed startup, the application calls its local engine's `startup`, then `confirm` after initialization. Code 103 opens the rollback relay. **Paramètres → Mises à jour → Ouvrir CyInstaller** passes the actual PID, `--wait-pid`, `--relaunch` and the current port. CyInstaller appends `--cy-updated-from` on relaunch. **Plus tard** leaves the application running.

The engine selects and verifies the update, handles replacement and preserves rollback state. The application saves editor changes and refuses closure during active work. Windows receives `WM_CLOSE`; Linux receives SIGTERM. After saves, polling stops and remaining network connections have a bounded shutdown period. Refresh the browser tab after relaunch. Automatic checks use `check --auto`; the **Vérifier** button omits `--auto`.

## Checks before distribution {#verifications-avant-distribution}

Test actual setup and portable files, hash-mismatch refusal, a higher-version GitHub-mode update, relaunch, startup confirmation, rollback, saved notebooks and unchanged settings. Test two independent portable copies beside an installed version, including updating and rolling back after moving a copy. Also test rejection of a signed-to-GitHub ordinary update and the explicit reinstall procedure. Keep private reports outside release assets.

## Linux formats and portable packaging {#linux-packaging}

The `.run` setup supports a user installation. The `.deb` installs package `cycolabconnect` under `/opt/mrmybal.cycolabconnect`:

```bash
sudo apt install ./CyColabConnect-0.4.0-linux-x64.deb
/opt/mrmybal.cycolabconnect/CyColabConnect
```

No publisher APT repository is configured. Debian updates still start through the application's local CyInstaller engine: it downloads and verifies the GitHub `.deb`, then asks APT to install that local file with the required administrator privileges. Checks and downloads use the user's cache. Keep the installed format when updating; switching between `.run` and `.deb` requires an explicit reinstall.

Both formats continue using the launching user's `~/.colabconnect` by default. The package's machine receipt does not redirect user data into `/opt`. Portable archives use `UserData/config` instead. Platform outputs go to `out/v<version>-win-x64` and `out/v<version>-linux-x64`; assembly writes the common `out/v<version>` release.
