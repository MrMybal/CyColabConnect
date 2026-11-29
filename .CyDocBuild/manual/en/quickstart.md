---
id: quickstart
title: Run your first notebook
description: Install or launch the application, sign in and check a small CPU execution.
section: Start here
parent: overview
order: 10
revision: 5
previous: overview
next: notebooks
---

## Goal and prerequisites {#prerequisites}

Run `print(2 + 2)` on a Colab CPU runtime and see `4` below the cell. You need internet access and a Google account with Colab access. A CPU is sufficient; a GPU is unnecessary for this tutorial.

## Launch the application {#installation}

For the standalone Windows x64 edition, use the official offline CyInstaller setup from the application’s GitHub release, then start **CyColabConnect** from the Start menu. Python and dependencies are included. When migrating an old archive, install into a separate empty folder and keep your data backup. See [migration](doc:cyinstaller#migrer-une-archive-existante).

From source, install [uv](https://docs.astral.sh/uv/) and Node.js 22.12+ (required by the current Vite toolchain), then run `ColabConnect.bat` on Windows or `./colabconnect.sh` on Linux/macOS. For manual launch:

```bash
cd frontend
npm ci
npm run build
cd ../backend
uv run colabconnect serve
```

Open [127.0.0.1:8420](http://127.0.0.1:8420) if the browser does not open automatically. The app server must keep running while you use notebooks or MCP.

## Reopen the interface and quit on Windows {#windows-tray}

The orange **CyColabConnect** icon near the clock shows that the application is running. Windows may put it in the hidden-icons area: open the **^** arrow, then drag the icon next to the clock to keep it visible. Its tooltip shows the application version and running status.

Click the icon to reopen the interface. Its menu, available by right-click or keyboard, offers **Ouvrir CyColabConnect** (Open) and **Quitter** (Quit). Closing the browser tab leaves the local server running for notebooks, MCP and CyEIP.

To stop the application, finish executions and transfers, close terminals, then choose **Quitter**. Open tabs must confirm that cell changes have been saved. If an operation or save prevents shutdown, the application stays running and explains why in the interface and a Windows notification, when notifications are allowed. Resolve the problem and try again.

Once saving is confirmed, the tray shows **Fermeture en cours…** (Closing) and disables its commands. Periodic checks stop; remaining network connections have five seconds to finish before cancellation. Success: the process and icon disappear, and the local interface stops responding. Quitting the application does not replace **Arrêter ce runtime**: release Colab VMs you no longer need before quitting.

From a Linux/macOS terminal, use **Ctrl+C** after saving your work and stopping active operations. No Windows notification icon is added on these platforms.

## Linux installer and portable editions {#linux-portable}

On Linux x64 with glibc 2.39 or later (built on Ubuntu 24.04), make the downloaded `*-linux-x64-setup.run` executable with `chmod +x`, then run it. For an unattended user installation: `./CyColabConnect-0.4.0-linux-x64-setup.run --silent --dir "$HOME/.local/opt/CyColabConnect"`. Start `CyColabConnect` from the installed directory or application menu. The graphical installer needs an X11/Wayland desktop; silent installation and the web application can run without one.

For a Debian/Ubuntu system package, run `sudo apt install ./CyColabConnect-0.4.0-linux-x64.deb`, then start `/opt/mrmybal.cycolabconnect/CyColabConnect`. No publisher APT repository is added. The `.deb` updater downloads a verified GitHub package and invokes APT; see [Linux formats](doc:cyinstaller#linux-packaging). Existing signed 0.3.x previews first need the [explicit trust migration](doc:cyinstaller#verification-migration).

For a portable copy on either platform, extract the complete `*-portable.zip` into a writable folder and run `CyColabConnect.exe` (Windows) or `CyColabConnect` (Linux). On Linux preserve executable permissions when extracting; `unzip` does this. Move the entire folder together. Settings, notebooks and the bridge token use `UserData/config` inside that copy by default; its `_cyinstall` engine and `CyInstallerUpdate` launcher stay with it. No Python, uv or Node.js installation is required.

Portable copies do not automatically import `~/.colabconnect`. To migrate, close both copies, back up your existing data and copy the chosen notebooks/settings into the portable data folder. Explicit `COLABCONNECT_HOME` and `COLABCONNECT_NOTEBOOKS` overrides take priority. Google authentication continues to use the operating-system credential store when available; moving a copy to another machine may require signing in again.

## Sign in and execute {#first-run}

```steps
{"items":[{"title":"Sign in to Google","body":"Click **Se connecter avec Google**. Authorize access on the Google page, copy the displayed code into ColabConnect and click **Valider**.","result":"The notebook sidebar replaces the sign-in screen.","troubleshooting":"Reopen the Google page and obtain a fresh code. Alternatively expand the gcloud section and follow its displayed command. See [authentication problems](doc:troubleshooting#authentication)."},{"title":"Create a CPU notebook","body":"In **Notebooks**, choose **Nouveau notebook**, give it a name, keep **CPU**, then click **Créer**.","result":"The notebook appears in the sidebar and opens in the middle."},{"title":"Run a small cell","body":"Add a code cell, enter `print(2 + 2)` and use its run button. The first execution allocates the runtime and applies setup automatically.","result":"The status becomes ready and `4` appears below the cell.","troubleshooting":"Read allocation or setup errors in **Journal**. See [runtime and setup problems](doc:troubleshooting#runtime)."},{"title":"Release the VM","body":"After checking the result, use the notebook’s disconnect control or **Arrêter ce runtime** in the sidebar. Download any remote files you want to keep first.","result":"The runtime disappears from the active list. The local notebook and its saved outputs remain."}]}
```

## Continue with your own work {#continue}

[Import a notebook or reuse a cell](doc:notebooks), then [transfer a CSV file and read it](doc:files#tutorial). Configure GPU, pip packages and setup only when your task needs them. A notebook is persistent; its remote variables and files are not.
