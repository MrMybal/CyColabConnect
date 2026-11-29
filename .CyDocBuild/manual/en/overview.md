---
id: overview
title: CyColabConnect at a glance
description: Understand what stays on your computer, what runs on Colab and where to begin.
section: Start here
order: 0
revision: 3
previous:
next: quickstart
---

CyColabConnect is a local application for creating, configuring and running notebooks on Google Colab. Use it from your browser, connect an AI agent through MCP, or call Colab from your own application through the CyEIP bridge. All three work with the same notebooks and runtimes.

## Choose your starting point {#getting-started}

| Your goal | Start here |
| --- | --- |
| Run your first Python cell | [First notebook](doc:quickstart) |
| Bring an existing `.ipynb` and reuse cells | [Work with notebooks](doc:notebooks) |
| Process a local data file | [Transfer a file and read it](doc:files#tutorial) |
| Choose a GPU and understand resource graphs | [Runtimes and resources](doc:runtimes) |
| Connect an agent | [MCP connection](doc:mcp) |
| Integrate a C++ application | [CyEIP guide](doc:cyeip) |
| Recover from an error | [Troubleshooting](doc:troubleshooting) |

## Your computer and the Colab runtime {#architecture}

The application server, notebook files and settings are local. Python, shell commands, installed packages and working files run on a remote Colab VM. Closing a browser tab does not release that VM.

```diagram
{"type":"flow","title":"From local controls to remote execution","description":"The browser, MCP agent and CyEIP application all use the local server. The server saves notebooks locally and sends execution to Colab.","nodes":[{"id":"browser","label":"Browser","x":0,"y":0},{"id":"agent","label":"MCP agent","x":0,"y":130},{"id":"client","label":"CyEIP application","x":0,"y":260},{"id":"server","label":"Local server · 127.0.0.1:8420","x":280,"y":130},{"id":"notebooks","label":"Local .ipynb files","x":580,"y":0},{"id":"runtime","label":"Colab VM · Python and files","x":580,"y":260}],"edges":[{"from":"browser","to":"server"},{"from":"agent","to":"server"},{"from":"client","to":"server"},{"from":"server","to":"notebooks","label":"Save"},{"from":"server","to":"runtime","label":"Execute / transfer"}]}
```

Local notebooks default to `~/.colabconnect/notebooks`. Runtime files such as `/content/data.csv` are temporary: download results before stopping or losing the VM. [Storage and configuration](doc:configuration#storage) explains what to back up.

## Find your way around {#navigation}

The left sidebar lists **Notebooks** and **Runtimes Colab**. The middle shows the selected notebook or VM. The right panel offers **Fichiers** (files), **Ressources** (resources), **Agent MCP**, **Journal** (logs) and **Transferts** (transfers). The application currently uses French labels; this manual keeps those labels where you need to find a control.

Open **Aide** or press **F1** for the topic associated with the current panel. In this manual, use the page tree, the outline or **Ctrl+K** to search. Switch between English and French without changing topic. Diagrams have an enlarge control and a text alternative; the runtime graph also offers a text view.

## Availability and limits {#limits}

Standalone packages target Windows x64 and Linux x64 (Ubuntu 24.04 / glibc 2.39 or later). Both have an installer and an autonomous portable edition; Linux also provides a `.deb`. Releases use GitHub over HTTPS and SHA-256 hashes, without a publisher signature. Source launchers are also provided for macOS. Google authentication and an internet connection are required to execute on Colab; reading this exported manual requires neither.

Accelerator availability, quotas and compute-unit costs depend on your Google account and Colab capacity. ColabConnect uses unofficial Colab endpoints also used by `google-colab-cli`; upstream changes can interrupt access. The local server rejects external web origins. Connect only clients you trust to execute code with your account.

CyColabConnect uses GPL-3.0-or-later. CyDoc's MIT license applies to the documentation reader, not to the application. Full texts are supplied with the application and in the manual's `DocData/notices` folder.
