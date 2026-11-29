---
id: mcp
title: Connect an agent through MCP
description: Configure HTTP or stdio clients and follow their activity in the application.
section: Integrations
order: 50
revision: 1
previous: runtimes
next: cyeip
---

## Before connecting {#prerequisites}

Launch ColabConnect and sign in to Google in its interface. The MCP endpoint is `http://127.0.0.1:8420/mcp` by default; adjust the port if configured. The client must be on the same computer. Keep ColabConnect running for HTTP and stdio connections alike.

## HTTP clients {#http}

For Claude Code:

```bash
claude mcp add --transport http colabconnect http://127.0.0.1:8420/mcp
```

For Gemini CLI, merge this entry into its `settings.json`:

```json
{"mcpServers":{"colabconnect":{"httpUrl":"http://127.0.0.1:8420/mcp"}}}
```

## Stdio clients {#stdio}

The **Agent MCP** panel provides configuration for the current installation. In the standalone package, use `CyColabConnect-cli.exe mcp-stdio`. From a clone, replace the directory below with your absolute checkout path:

```json
{"mcpServers":{"colabconnect":{"command":"uv","args":["--directory","<CyColabConnect folder>/backend","run","colabconnect","mcp-stdio"]}}}
```

The stdio command proxies the already running server; it does not start another application instance. For a nondefault port, pass `--url http://127.0.0.1:PORT/mcp` after `mcp-stdio`.

## Check the connection {#first-call}

Ask the agent to call `colab_status`, then `list_notebooks`. These checks do not require allocating a new VM. The client should return the connection state and notebook list. Look at **Agent MCP** for connected sessions and tool activity; open **Journal** for errors.

Then try a precise task: “Create a CPU notebook, add `print(42)`, run that cell and release its runtime after reporting the result.” The notebook and its outputs appear in the same UI you use manually. This execution uses your Colab quota.

## Available tasks {#tools}

The server exposes 27 tools covering notebook and cell editing, execution, shell commands, pip installation, runtime lifecycle, resources, transfers and automatic stop. Common entry points are `create_notebook`, `configure_notebook`, `run_cell`, `run_code`, `run_shell`, `runtime_resources` and `disconnect_runtime`. Let your client read their live schemas for all parameters.

For `upload_file`, `local_path` is on the ColabConnect computer and `remote_path` is a Jupyter path such as `content/data.csv`. For `download_file`, choose a local destination on that same computer. See [path examples](doc:files#paths).

An authorized agent can change notebooks, run commands and delete data. Give it clear task boundaries and ask it to release unneeded VMs. Keep Google sign-in in ColabConnect; do not copy Google tokens into an agent configuration.
