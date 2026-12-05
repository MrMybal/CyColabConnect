<table width="100%">
  <tr>
    <td width="300" align="left" valign="top">
      <a href="Documentation/Documentation.html#/en/overview">Manual</a><br>
      <a href="Documentation/Documentation.html#/en/quickstart">Getting started</a><br>
      <a href="https://github.com/MrMybal/CyColabConnect">Repository</a><br><br>
      <a href="README.md">English</a> · <a href="README.fr.md">Français</a>
    </td>
    <td width="400" align="center" valign="middle">
      <img src="Documentation/DocData/assets/colabconnect.svg" alt="CyColabConnect" width="96">
    </td>
    <td width="300" align="right" valign="top">
      <sub>Application license</sub><br><a href="LICENSE"><strong>GPL-3.0-or-later</strong></a><br><br>
      <sub>Source version</sub><br><a href="CHANGELOG.md"><strong>0.4.1</strong></a><br>
      <sub>Windows x64 · Linux x64</sub>
    </td>
  </tr>
</table>

# CyColabConnect

A local application for **creating, configuring and running Google Colab notebooks**
(CPU, T4/L4/G4/A100/H100 GPUs, v5e/v6e TPUs), with a **built-in MCP server**. An AI
agent (Claude Code, Gemini CLI…) controls the same notebooks and runtimes while
you follow its actions in the interface. The **CyEIP bridge** also lets your own
applications control Colab runtimes through the supplied C++ contracts.

```text
Browser ──HTTP/WS──┐
                  ├── ColabConnect (FastAPI, 127.0.0.1:8420) ──► Colab VM allocation
AI agent ──MCP────┘                                         └──► Jupyter runtime (kernel, files)
```

The [English manual](Documentation/Documentation.html#/en/overview) and
[French manual](Documentation/Documentation.html#/fr/overview) cover the same topics.
Copy the entire `Documentation` folder and open `Documentation.html` to read
offline. In the application, **Aide** or **F1** opens the current panel's topic,
including before Google sign-in.

Source version: **0.4.1**; see the [changes](CHANGELOG.md) and
[known limitations](Documentation/Documentation.html#/en/overview/limits).

---

<a id="démarrage"></a>

## Getting started

| Platform | Installer | Portable |
| --- | --- | --- |
| Windows x64 | [Offline setup](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-win-x64-setup.exe) | [Complete portable ZIP](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-win-x64-portable.zip) |
| Linux x64 | [Offline .run](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-linux-x64-setup.run) · [Debian .deb](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-linux-x64.deb) | [Complete portable ZIP](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-linux-x64-portable.zip) |

Downloads use GitHub over HTTPS and published SHA-256 hashes, without a publisher cryptographic signature. Local signed 0.3.x previews require an [explicit reinstall](Documentation/Documentation.html#/en/cyinstaller/verification-migration); their normal updater must refuse a trust downgrade. Keep your data backup.

On Windows x64, use the official **CyInstaller offline setup** from the GitHub release. Python
and dependencies are included. Start **CyColabConnect** from the Start menu.
To migrate an old archive, choose a separate empty folder; `~/.colabconnect` is preserved.

From a Git clone, install [uv](https://docs.astral.sh/uv/) and Node.js 22.12+, then:

```bash
ColabConnect.bat
```

Use `./colabconnect.sh` on Linux/macOS. Or launch manually:

```bash
cd frontend && npm ci && npm run build
cd ../backend && uv run colabconnect serve
```

The interface opens at [127.0.0.1:8420](http://127.0.0.1:8420). Click
**Se connecter avec Google**, authorize access and paste the code displayed by
Google (the same flow as `google-colab-cli`). Alternatively use gcloud Application
Default Credentials (ADC).


On Windows, the **CyColabConnect** icon near the clock shows that the server is running (also check under **^**). Click it to reopen the interface; right-click for **Quitter** (Quit). Closing the browser leaves the server running. Finish active operations and save your work before quitting; shutdown is cancelled if a tab cannot confirm its save. See [open and quit](Documentation/Documentation.html#/en/quickstart/windows-tray).

Google Drive mounting: approve access in the Google window, then close it or click **J’ai autorisé · Vérifier** (I authorized · Check). Wait for **Mounted at /content/drive** in the notebook. See [Drive help](Documentation/Documentation.html#/en/files/drive).

During shutdown, the tray shows **Fermeture en cours…** (Closing) and disables its commands. After editor saves, remaining network connections have five seconds to finish before cancellation.

The setup keeps the folder name **CyColabConnect** and lets you choose its location. Defaults: `%LOCALAPPDATA%/Programs/CyColabConnect` on Windows and `~/.local/opt/CyColabConnect` for Linux `.run`. Existing installations keep their recorded path. The `.deb` has a fixed package-managed location; use `.run` or portable for a custom folder. See [installation folders](Documentation/Documentation.html#/en/cyinstaller/installation-folder).

### Linux and portable editions

Linux x64 builds target Ubuntu 24.04 / glibc 2.39+. Use the `*-linux-x64-setup.run` installer or extract the complete `*-linux-x64-portable.zip`. Windows also has a `*-win-x64-portable.zip`. Portable data stays in `UserData/config` inside each extracted copy by default. Keep `_cyinstall` and the complete directory together. See [installation and portable migration](Documentation/Documentation.html#/en/quickstart/linux-portable).

<a id="fonctionnalités"></a>

## Features

- **Local `.ipynb` notebooks** in `~/.colabconnect/notebooks`: create, import/export,
  edit code/Markdown cells, run cells or the whole notebook, and stream text,
  images, HTML, pandas tables and errors.
- **Per-notebook configuration**: accelerator, High-RAM, pip packages, environment
  and setup code, applied automatically when starting its runtime.
- **Runtimes**: allocate/release, attach an existing VM, interrupt/restart the kernel,
  inspect CPU/RAM/GPU/VRAM/disk, view compute-unit balance and open in Colab web.
- **Runtime files**: browse, upload by drag and drop, download and delete.
- **Terminal**: interactive Bash in `/content` through Jupyter terminals.
- **Automatic stop**: release managed idle VMs after a configurable timeout
  (default: 1 hour); detect runtimes reclaimed by Colab.
- **Google Drive**: `drive.mount()` displays an authorization link.
- **MCP**: 27 tools for notebooks, cells, execution, shell, pip, runtimes, files
  and automatic stop, with activity visible in the UI.
- **CyMCPSDK 0.8.0, enabled in distributed builds**: discover those operations on demand, browse categories,
  filter retained results with native paginated grep, index documentation and
  chain APIs with embedded Code Mode. See [configuration and examples](integrations/cymcp/README.md).

Follow the [guided first CPU execution](Documentation/Documentation.html#/en/quickstart),
then the [CSV tutorial](Documentation/Documentation.html#/en/files/tutorial).
The [cell library](Documentation/Documentation.html#/en/notebooks/library) reuses
examples and personal cells. **Ressources** shows current measurements and history;
[reading the graphs](Documentation/Documentation.html#/en/runtimes/resources)
explains activity, capacity use and old samples.

<a id="envoyer-des-fichiers-à-colab"></a>

## Send files to Colab

- **Interface**: select a connected notebook, open **Fichiers**, then drop files
  into the panel or click **Envoyer des fichiers**. Files go to the displayed folder.
- **MCP**: call `upload_file` with `notebook_id`, `local_path` on the ColabConnect
  computer and `remote_path` on the runtime, such as `content/data.csv`.
- **Python cell**: run this example and respond to the picker above the notebook.
  The cell resumes after uploading with the confirmed paths.

```python
from google.colab import _message

upload = _message.blocking_request(
    "colabconnect_upload", {"directory": "content"}, timeout_sec=3600
)
print(upload)
```

The result contains `files`, `errors` and `cancelled`. **Envois** in **Fichiers**
shows bytes received by Colab, transfer status and error details. Large files use
4 MiB chunks. The upload journal remains available while ColabConnect runs.

<a id="connecter-un-agent-mcp"></a>

## Connect an agent through MCP

Claude Code:

```bash
claude mcp add --transport http colabconnect http://127.0.0.1:8420/mcp
```

Gemini CLI `settings.json`:
`{"mcpServers":{"colabconnect":{"httpUrl":"http://127.0.0.1:8420/mcp"}}}`.

For stdio clients, ColabConnect must already be running. In the standalone
package use `CyColabConnect-cli.exe mcp-stdio`; **Agent MCP** provides configuration
for the current installation. From a clone:

```json
{"mcpServers":{"colabconnect":{"command":"uv","args":["--directory","<CyColabConnect folder>/backend","run","colabconnect","mcp-stdio"]}}}
```

<a id="mises-à-jour"></a>

## Updates

A managed installation uses **CyInstaller** for checks, HTTPS/SHA-256 verification, downloads,
replacement, relaunch and rollback. **Paramètres → Mises à jour → Ouvrir CyInstaller**
opens its UI. **Plus tard** leaves ColabConnect open. Finish executions, transfers
and terminals before accepting; refresh the page after relaunch. Automatic checks
follow the engine's 6-hour interval.

A Git clone disables automatic checks: use `git pull`. An old archive or damaged
installation needs the official setup. Online updates need a public distribution;
for a private repository use a trusted offline setup. CyInstaller does not use a
user's GitHub token.

<a id="publier-une-version"></a>

### Publish a release

Download the current native CyInstaller engine and verify its archive and file hashes. Packaging checks `.cyinstaller/engine-lock.json` before executing it:

```powershell
.\scripts\package.ps1 -Engine <path>/cyinstall.exe
```

Build Linux with `scripts/package-linux.sh <linux-engine>`, then combine platform outputs using `scripts/assemble_release.py`. The manifest explicitly uses `signing.mode: github`; no signing key or publisher signature is used. Publish installers, complete portable archives, portable updater payloads, engines, `cyinstaller.json`, `update.json` and `SHA256SUMS.txt` together. Later GitHub-mode releases accept `-Previous <previous-release>/update.json`. See the [distribution and migration guide](docs/CYINSTALLER.en.md). Build, test and publish locally without GitHub Actions.

<a id="connecter-vos-applications-via-cyeip"></a>

## Connect your applications through CyEIP

The local endpoint is `ws://127.0.0.1:8420/cyeip`. Its dedicated token is created
in `~/.colabconnect/cyeip-token`. C++ contracts in `integrations/cyeip/ColabConnect.h`
create notebooks, choose accelerators, execute Python/shell commands, transfer
files and release runtimes.

Each application uses a dedicated CyEIP runtime with bridge identity
`mrmybal.cycolabconnect`. See the [CyEIP guide](docs/CYEIP.en.md) and buildable
example in `integrations/cyeip`. **Paramètres** shows the endpoint and token path.
Google sign-in takes place only in ColabConnect.

## Configuration

| Variable | Default |
| --- | --- |
| `COLABCONNECT_PORT` | `8420` |
| `COLABCONNECT_HOME` | `~/.colabconnect` (runtimes, notebooks, settings; Google token in Windows Credential Manager / system keyring) |
| `COLABCONNECT_NOTEBOOKS` | `$COLABCONNECT_HOME/notebooks` |
| `COLABCONNECT_CELL_TIMEOUT` | `3600` seconds |
| `COLABCONNECT_CYEIP_TOKEN` | Bridge secret; otherwise generated in `$COLABCONNECT_HOME/cyeip-token` |

<a id="développement"></a>

## Development

```bash
cd backend && uv run pytest          # end-to-end tests: fake Colab + real local Jupyter
cd frontend && npm run dev           # UI on :5173, proxy to :8420
```

<a id="limites"></a>

## Limits

- `/tun/m/*` endpoints belong to Colab's web UI and are unofficial, as reverse
  engineered by `google-colab-cli`; they can change. The official
  `colaboratory.googleapis.com` API is in an allowlisted beta.
- The server listens on `127.0.0.1` and rejects other origins. It can execute
  code on Colab with your Google credentials.
- GPUs consume compute units. Release runtimes when finished.

---

<a id="licence"></a>

## License

[GPL-3.0-or-later](LICENSE). Part of the Colab client is adapted from
[google-colab-cli](https://github.com/googlecolab/google-colab-cli)
(Apache-2.0, © Google LLC); see [NOTICE](NOTICE). Not affiliated with Google.

### Main third-party components

| Library · source | License · terms | Use / scope |
| --- | --- | --- |
| [google-colab-cli](https://github.com/googlecolab/google-colab-cli) | Apache-2.0 · [NOTICE](NOTICE) | Adapted Colab client |
| [React](https://github.com/facebook/react) | MIT · [text](https://github.com/facebook/react/blob/main/LICENSE) | Application UI |
| [FastAPI](https://github.com/fastapi/fastapi) | MIT · [text](https://github.com/fastapi/fastapi/blob/master/LICENSE) | Local HTTP server |
| [CyDoc 0.2.0](https://github.com/MrMybal/CyDoc/tree/9837f815cdaa67e3206f68e15d04f4700f040dbf) | MIT · [local text](Documentation/DocData/notices/CyDoc-MIT.txt) | Documentation reader, graph module only |
| [marked](https://github.com/markedjs/marked), [PrismJS](https://github.com/PrismJS/prism), [esbuild](https://github.com/evanw/esbuild) | MIT · [marked](Documentation/DocData/notices/marked-MIT.txt), [PrismJS](Documentation/DocData/notices/PrismJS-MIT.txt), [esbuild](Documentation/DocData/notices/esbuild-MIT.txt) | Documentation generation; esbuild is also part of the frontend toolchain |

This main-component index does not replace full notices. Keep the license texts
supplied with the distribution.

## Help and references

- [Manual](Documentation/Documentation.html#/en/overview) · [Troubleshooting](Documentation/Documentation.html#/en/troubleshooting).
- [CyEIP guide](docs/CYEIP.en.md) · [CyInstaller distribution](docs/CYINSTALLER.en.md).
- [Repository](https://github.com/MrMybal/CyColabConnect) · [Report a problem](https://github.com/MrMybal/CyColabConnect/issues).

<details>
<summary>AI Usage</summary>

[Separate agent guide](Documentation/DocAI.md): manual sources, integration
contracts and generation instructions.

</details>
