---
id: configuration
title: Settings, storage and backups
description: Locate notebooks and settings, change the port and plan a useful backup.
section: Reference
order: 90
revision: 2
previous: updates
next: troubleshooting
---

## What persists and what to back up {#storage}

| Location | Contents | Backup advice |
| --- | --- | --- |
| `~/.colabconnect/notebooks` | Local `.ipynb` files, settings and saved outputs | Back up regularly; include external notebook folders |
| `~/.colabconnect/settings.json` | Global settings such as idle timeout | Include with application data |
| `~/.colabconnect/cell-library.json` | Personal reusable cells | Include with application data |
| System credential store | Google authentication token | Sign in again after moving computers |
| `~/.colabconnect/cyeip-token` | Local bridge secret, unless overridden | Keep private; reconnect authorized clients after changing it |
| Colab VM `/content` | Remote data, installed packages and generated files | Download results; VM release does not preserve these files |

Close the application before copying its data folder. Back up `~/.colabconnect` and any custom notebook location to a separate destination, then verify the copy. A setup migration preserves existing data but does not replace a backup.

In a managed portable edition, replace `~/.colabconnect` in the table above with the copy’s `UserData/config` folder unless explicitly overridden. Back up or move the entire portable folder.

## Environment variables {#environment}

Set these before launching the server. `COLABCONNECT_HOME` denotes the application data folder below.

| Variable | Default / purpose |
| --- | --- |
| `COLABCONNECT_PORT` | `8420`; changes web, MCP and CyEIP ports together |
| `COLABCONNECT_HOME` | `~/.colabconnect`; notebooks, runtime records and settings; Google token is in the system credential store |
| `COLABCONNECT_NOTEBOOKS` | `$COLABCONNECT_HOME/notebooks`; separate notebook storage |
| `COLABCONNECT_CELL_TIMEOUT` | `3600` seconds; execution ceiling per cell |
| `COLABCONNECT_CYEIP_TOKEN` | Optional bridge secret of at least 24 characters; otherwise generated in `$COLABCONNECT_HOME/cyeip-token` |

Do not move the service off the loopback interface: its local-origin checks and client contracts assume local access.

## Use another port {#port}

If 8420 is occupied, launch from source with:

```bash
uv run colabconnect serve --port 8421
```

In a standalone installation, use `CyColabConnect-cli.exe serve --port 8421`. Then open `http://127.0.0.1:8421` and update MCP/CyEIP clients to that same port. The stdio proxy needs `mcp-stdio --url http://127.0.0.1:8421/mcp`.

## Global and notebook settings {#settings}

**Paramètres** controls idle stop and updates and shows the CyEIP endpoint/token location. Each notebook's **Configuration du runtime** controls its hardware, packages, environment and setup. Changing one notebook does not configure the others. See [notebook setup](doc:notebooks#setup) and [updates](doc:updates).
