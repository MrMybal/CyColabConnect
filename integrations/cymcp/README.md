# CyMCPSDK 0.8.0 in CyColabConnect

ColabConnect uses FastMCP for its existing local HTTP and stdio transports.
The optional C++20 library runs ToolGateway, native result grep and optionally
CodeModeGateway **inside the application process**. There is no JavaScript
subprocess, Node.js runtime, shell, implicit filesystem or network access.
The SDK is pinned to commit `721df76c33e49d7d7b05bb55dc388e2b2207184b` (0.8.0).

## Build

Use CMake 3.25+, C++20 and, for Code Mode, a C11 compiler (recent VS 2022 on
Windows). Run in a developer terminal on Windows or a normal Linux terminal:

```sh
cmake -S integrations/cymcp -B build/native-on -DCMAKE_BUILD_TYPE=Release -DCYMCP_BUILD_CODE_MODE=ON
cmake --build build/native-on --config Release --parallel
ctest --test-dir build/native-on -C Release --output-on-failure -j 6
cmake --install build/native-on --config Release --prefix build/native-install
```

For a separate build without JavaScript, use `build/native-off` and
`-DCYMCP_BUILD_CODE_MODE=OFF`. No QuickJS source is needed for that build.
Offline overrides: `COLABCONNECT_CYMCP_SOURCE_DIR` for the SDK checkout,
`CYMCP_QUICKJS_SOURCE_DIR` for QuickJS-NG 0.18.0, pinned upstream at
`d7215b0ad3fc2c562e8317fd9bca058fd4863804`.

The native library uses Core and optional CodeMode only. HTTP, CLI supervision,
AI connectors and UI modules are disabled: the Python host retains transport
ownership. Linux shared libraries use the loader paths emitted by CMake.
For Android ARM64, use NDK 26+ with the standard Android toolchain,
`ANDROID_ABI=arm64-v8a` and `ANDROID_PLATFORM=android-26`; this builds the native
C ABI, not a complete Android port of the Python/web application.

## Runtime configuration

| Environment variable | Behavior |
| --- | --- |
| `COLABCONNECT_CYMCP_LIBRARY` | Absolute application DLL/SO path, loaded in process. Keep a shared CyInsight runtime beside it when enabled. |
| `COLABCONNECT_MCP_MODE=auto` | Default: Code Mode when compiled in, otherwise ToolGateway; the original 27 tools remain available when no library is present. |
| `COLABCONNECT_MCP_MODE=gateway` | Require the library; five gateway tools, no JavaScript. |
| `COLABCONNECT_MCP_MODE=code` | Require a build with Code Mode; six gateway tools including `cy_tools_execute`. Unsupported builds fail explicitly. |
| `COLABCONNECT_MCP_MODE=legacy` | Original names and schemas, without the native dependency. |
| `COLABCONNECT_MCP_DOCUMENTATION` | Absolute JSON configuration path, following `documentation.example.json`. Overrides the built-in enabled index; `enabled:false` disables it. |
| `COLABCONNECT_MCP_TRACE_FILE` | Explicit capture path, parent directory must exist; requires `CYMCP_ENABLE_INSIGHT=ON`. Omit to avoid creating a trace. |
| `COLABCONNECT_CYMCP_BUNDLE` | Packaging only: `build/native-install` directory, whose library, shared runtime and licenses are included by PyInstaller. |

The bundled library is found in `native/` under the application resources.
For source use, set `COLABCONNECT_CYMCP_LIBRARY` to the build output, or install
under `backend/src/colabconnect/native`. Release packaging requires a Code Mode bundle and builds one when none is supplied. Set the desired mode in the **application server's** environment,
not only in the stdio proxy's environment. Restart the server after changing it.

## Discover and call

The gateway exposes all 27 operations, retaining their descriptions and schemas:
`account` (1), `notebooks` (5), `cells` (4), `execution` (7), `runtimes` (7),
`files` (3). Names use `category.original_name`; legacy mode uses original names.

```json
{"view":"categories"}
```

Pass that to `cy_tools_search`. Then search
`{"category":"notebooks","query":"create"}`, load only the needed schema with
`cy_tools_describe({"name":"notebooks.create_notebook"})`, and call:

```json
{"name":"notebooks.create_notebook","arguments":{"name":"CPU analysis","accelerator":"NONE"}}
```

Search cursors require identical filters. Schema and host authorization checks
remain active through both gateways; FastMCP dispatch still invokes the original
operations and their middleware on the application's event loop.

## Native result grep

```json
{"name":"execution.run_shell","arguments":{"notebook_id":"RETURNED_ID","command":"nvidia-smi"},"grep":{"text":"memory","ignore_case":true,"limit":2,"context_lines":1}}
```

`cy_tools_call` runs once and retains the complete result privately. Continue
with `cy_resources_grep`, copying all grep options plus `uri: result.resource.uri`
and `cursor: result.nextCursor`. Never rerun a mutation to recover a page.
`cy_resources_read` follows manifests/chunk URIs when the full result is needed.
Text strings are searched as raw text; structured results use pretty JSON,
so embedded newlines inside JSON string fields remain escaped.

The SDK performs literal matching with ASCII case folding, 1–100 matches per
page and 0–5 context lines. No external grep executable is used. Retained
results use SDK defaults: 5-minute TTL, 64 MiB total, 128 results, 32 KiB chunks;
pagination cursors expire after 60 seconds. A failed result filter never retries
an executed operation. Private handles belong to the transport session.

## Code Mode

Pass an async function body to `cy_tools_execute`:

```js
const nb = await tools.call('notebooks.create_notebook', {name: 'CPU analysis'});
const cell = await tools.call('cells.add_cell', {
  notebook_id: nb.id, source: 'print(42)'
});
return {notebook_id: nb.id, cell_id: cell.cell_id};
```

Only `{result, calls}` is returned. Native handlers run sequentially by default;
independent invocations use isolated VMs. The SDK bounds memory, source, CPU time
and pending calls. Cancellation propagates to the original asynchronous operation;
shutdown drains native workers and handler cleanup before destroying the gateway.
Failures do not undo or replay completed mutations.

CLI clients use their **native MCP** connection to `/mcp`, or the existing
`colabconnect mcp-stdio` proxy. This application does not implement a Codex
app-server dynamic-tool attachment. An unsupported route is not auto-selected.
HTTP gateway clients must use the stateful initialize handshake (FastMCP
`Client(url, mode="legacy")`). The sessionless 2026 HTTP protocol has no client
identity for retained private results and receives `SessionRequired`; do not
identify clients by IP address or client name. The stdio proxy selects the
stateful backend explicitly. Modern duplex/in-memory clients are identified by
their persistent outbound channel, separately for each pipe.

## Documentation and privacy

The index is enabled by default and preserves CyDoc, Markdown, HTML, PDF, OpenAPI and custom
format labels; it never downloads or interprets documents. Query it with
`cy_tools_search({view:'documentation', kind:'ai'})`. Metadata stays out of
bootstrap definitions. The application explicitly registers two lazy resources
when their URI appears in the index: `colabconnect://documentation/ai` (DocAI.md)
and `colabconnect://documentation/manual` (the complete generated CyDoc manifest).
They are read only after authorization, snapshotted for the gateway lifetime,
bounded to 8 MiB each, and served through normal SDK chunks. Reader/web links
remain `readable:false`. Arbitrary configured paths are never opened.

CyInsight is disabled by default. When enabled the SDK requires shared
CyInsightLib 0.1.1, pinned to `bc844721f2c1be0d037cc506be4f7d0d921329a4`.
Use `FETCHCONTENT_SOURCE_DIR_CYINSIGHTLIB` for offline sources or supply its
shared package and `CYMCP_INSIGHT_FETCH=OFF`. The application gateway owns the
single capture session, constructed before producers and destroyed after them.
All trace labels are static; no arguments, scripts, URIs, results or dynamic
errors are recorded. The Python activity journal retains its existing redaction
for business operations and omits gateway payloads entirely.

## Verification

Build the two directories above, then run:

```sh
backend/.venv/bin/python -m pytest backend/tests/test_mcp_gateway.py -q
```

On Windows use `backend/.venv/Scripts/python.exe`. The tests cover the actual C
ABI and MCP adapter, discovery/counts, schemas/policies, context and grep cursors,
private ownership, lazy documentation, calls/chains, concurrent VMs and
cancellation. Missing native builds are reported as skips. Existing application
tests continue to exercise legacy mode when no native library is configured.
