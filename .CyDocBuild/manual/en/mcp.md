---
id: mcp
title: Connect an agent through MCP
description: Configure HTTP or stdio clients and follow their activity in the application.
section: Integrations
order: 50
revision: 3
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

Ask the agent to discover the account and notebook categories, then call `account.colab_status` and `notebooks.list_notebooks` through `cy_tools_call`. These checks do not require allocating a new VM. The client should return the connection state and notebook list. Look at **Agent MCP** for connected sessions and tool activity; open **Journal** for errors.

Then try a precise task: “Create a CPU notebook, add `print(42)`, run that cell and release its runtime after reporting the result.” The notebook and its outputs appear in the same UI you use manually. This execution uses your Colab quota.

## Available tasks {#tools}

The server provides 27 operations covering notebook and cell editing, execution, shell commands, pip installation, runtime lifecycle, resources, transfers and automatic stop. Common entry points are `create_notebook`, `configure_notebook`, `run_cell`, `run_code`, `run_shell`, `runtime_resources` and `disconnect_runtime`. Let your client read their live schemas for all parameters.

For `upload_file`, `local_path` is on the ColabConnect computer and `remote_path` is a Jupyter path such as `content/data.csv`. For `download_file`, choose a local destination on that same computer. See [path examples](doc:files#paths).

An authorized agent can change notebooks, run commands and delete data. Give it clear task boundaries and ask it to release unneeded VMs. Keep Google sign-in in ColabConnect; do not copy Google tokens into an agent configuration.

## Discover operations on demand {#gateway}

The distributed application includes CyMCPSDK 0.8.0. The default `auto` mode enables embedded Code Mode and exposes six gateway tools; a native build without Code Mode exposes five. Start with `cy_tools_search({view:"categories"})`: the 27 operations are grouped under `account` (1), `notebooks` (5), `cells` (4), `execution` (7), `runtimes` (7) and `files` (3). Search a group with `cy_tools_search({category:"notebooks",query:"create"})`, load its full schema with `cy_tools_describe({name:"notebooks.create_notebook"})`, then invoke `cy_tools_call({name:"notebooks.create_notebook",arguments:{name:"CPU analysis"}})`.

Set `COLABCONNECT_MCP_MODE` in the server's environment: `gateway` requires the library, `code` also requires embedded JavaScript, and `legacy` keeps the original 27 tools and names. The default `auto` uses the original tools when the library is absent. Restart ColabConnect after changing configuration. HTTP and stdio clients connect through their usual native MCP configuration; no extra JavaScript service is needed.

For gateway HTTP connections, use the stateful initialize handshake (FastMCP clients: `Client(url, mode="legacy")`). Sessionless HTTP cannot identify the owner of retained private results and receives `SessionRequired`. The supplied `mcp-stdio` proxy selects a stateful backend automatically.

## Filter a result and continue reading {#result-grep}

Add `grep:{text:"error",ignore_case:true,limit:2,context_lines:1}` to `cy_tools_call`. The command runs once and the SDK returns matching lines, context and a private retained result URI. For another page call `cy_resources_grep` with the same options, `uri` from `resource.uri`, and `cursor` from `nextCursor`. Do not repeat the command. Read larger complete results with `cy_resources_read` and follow its manifest/chunk links.

Matching is literal; case folding covers ASCII. Structured results are searched as indented JSON, whose string newlines remain escaped. Results expire after five minutes, and cursors after sixty seconds; keep the same session and options. A filter failure does not undo a completed command or retry it.

## Chain operations with Code Mode {#code-mode}

With a Code Mode build and `COLABCONNECT_MCP_MODE=code`, `cy_tools_execute` accepts the body of an async JavaScript function. For example:

```js
const nb = await tools.call('notebooks.create_notebook', {name: 'CPU analysis'});
const cell = await tools.call('cells.add_cell', {
  notebook_id: nb.id, source: 'print(42)'
});
return {notebook_id: nb.id, cell_id: cell.cell_id};
```

The agent receives only the returned value and completed call count. Scripts run inside ColabConnect with memory/time limits, the same operation schemas and access checks, and cancellation. Completed changes remain after a script error. The mode without JavaScript remains available through `gateway` or `legacy`.

## Find the manual from an agent {#documentation}

The documentation index is enabled by default, with the AI guide, English/French readers and readable manual content. To customize it, set `COLABCONNECT_MCP_DOCUMENTATION` to an absolute JSON configuration file following `integrations/cymcp/documentation.example.json`. Then `cy_tools_search({view:"documentation"})` lists links, formats and whether each document can be read through MCP. The index does not download the links. `kind:"ai"` selects the AI guide; `kind:"app"` selects application documentation. CyDoc, Markdown, HTML, PDF, OpenAPI and custom format labels are supported.

The example explicitly makes `colabconnect://documentation/ai` and `colabconnect://documentation/manual` readable with `cy_resources_read`. The latter contains the complete bilingual CyDoc manifest, including page text, and may require chunked reading. The separate CyDoc reader link opens this manual. Documents load only when requested. Adjust the reader URL for a nondefault port; use a configuration with `enabled:false` to disable the index.
