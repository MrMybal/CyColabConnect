---
id: updates
title: Install updates and migrate an old copy
description: Use CyInstaller, finish active work safely and choose the correct migration path.
section: Installation and updates
order: 70
revision: 2
previous: cyeip
next: configuration
---

## Update a managed installation {#managed}

In **Paramètres → Mises à jour**, click **Vérifier**, then **Ouvrir CyInstaller**. A managed installation delegates version checks, HTTPS/SHA-256 verification, downloads, replacement, relaunch and rollback to its installed CyInstaller engine. Automatic checks follow the engine's 6-hour interval.

```steps
{"items":[{"title":"Keep your work","body":"Finish executions and transfers, download useful VM files, and close terminals.","result":"No active operation prevents application shutdown."},{"title":"Choose in CyInstaller","body":"Open CyInstaller and review the proposed version. Choose the update when ready, or **Plus tard** to continue working.","result":"Postponing leaves ColabConnect open. Accepting requests a normal shutdown and saves pending cell edits.","troubleshooting":"An active operation or failed save cancels shutdown. Resolve it and retry; see [update problems](doc:troubleshooting#updates)."},{"title":"Resume","body":"After relaunch, refresh the application browser tab and check your notebooks and settings.","result":"The interface displays the running version and your existing data."}]}
```

A portable copy uses its own engine and preserves `UserData`; move its whole folder. A `.deb` installation keeps its Debian format and lets CyInstaller pass a verified GitHub package to APT.

## Source clone or old archive {#migration}

A Git clone disables automatic update checks; update the sources with `git pull`, rebuild the frontend and restart. Preserve your local changes when updating a working checkout.

An old archive or an installation missing its receipt/engine requires the official setup. Back up application data, install into a separate empty folder, then verify notebooks and Google connection before removing the old program copy. Follow the [complete migration guide](doc:cyinstaller#migrer-une-archive-existante).

Local signed 0.3.x previews need an explicit reinstall before adopting GitHub mode. Their updater intentionally refuses this trust downgrade. Follow the [Ed25519 migration](doc:cyinstaller#verification-migration) or [portable migration](doc:cyinstaller#portable-migration); do not reset their receipts.

## Private distribution and recovery {#recovery}

Online updates require publicly accessible release files. CyInstaller does not use a user's GitHub token. For a private distribution, use an offline setup obtained through a trusted channel. GitHub mode has no publisher signature. The application distribution repository is public; no GitHub token is embedded.

Keep the previous setup and an independent data backup. An update check error means the check failed; it does not mean the installation is current. The [distribution guide](doc:cyinstaller) explains verification modes, lifecycle and recovery checks for publishers.
