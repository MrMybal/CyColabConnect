---
id: cyeip
title: Use Colab from a CyEIP application
description: Connect a C++ client, call the public contracts and understand their limits.
section: Integrations
order: 60
revision: 1
previous: mcp
next: updates
---

Start ColabConnect and sign in to Google in its interface. The bridge at
`ws://127.0.0.1:8420/cyeip` gives authorized local applications access to the same
notebooks, kernels and runtimes. Accelerators and quotas belong to the connected
Google account. Code runs on Colab; local projects stay in `~/.colabconnect/notebooks`.

## Connect a C++ application {#raccorder-une-application-c}

Copy `integrations/cyeip/ColabConnect.h` into your application and link
`CyEIP::Peer`. Create a runtime **dedicated to the bridge**, with identity
`mrmybal.cycolabconnect`, alongside your application's own runtime. The CyEIP
protocol checks that client and host share this identity.

```cpp
#include "ColabConnect.h"

cyeip::Runtime colab({.appId = std::string(colabconnect::bridgeAppId),
                      .appVersion = "1.0.0"});
colabconnect::connect(colab, token);

auto creation = colab.start<colabconnect::CreateNotebook>({
    .name = "Application computation", .accelerator = "T4"
}).wait();
if (!creation) throw std::runtime_error(creation.error().describe());

auto execution = colab.start<colabconnect::ExecuteCode>({
    .notebookId = creation->notebookId,
    .code = "import torch\nprint(torch.cuda.get_device_name())"
});
// In a graphical UI, use callbacks and colab.poll().
auto result = execution.wait();
// Check result, then result->status: a Python error is an execution result
// with status="error"; a transport failure is a CyEIP error.
```

The token is in `~/.colabconnect/cyeip-token`, created on first launch.
`COLABCONNECT_HOME` moves this file with other application data.
`COLABCONNECT_CYEIP_TOKEN` can supply a secret of at least 24 characters instead.
The client application never asks for the Google token. `GET /api/cyeip` and
**Paramètres** show the endpoint, token path and capabilities. The endpoint uses
the configured `COLABCONNECT_PORT`.

## Capabilities 1.0 {#capacites-10}

| C++ contract | Capability | Purpose |
| --- | --- | --- |
| `Status` | `colab.status` | Google connection and runtimes |
| `ListNotebooks` | `colab.notebook.list` | Available notebooks, JSON result |
| `CreateNotebook` | `colab.notebook.create` | Name, accelerator, High-RAM, pip packages, environment and setup |
| `ExecuteCode` | `colab.code.execute` | Python/IPython; automatic allocation and setup on first call |
| `ExecuteShell` | `colab.shell.execute` | Shell command on the runtime |
| `ConnectRuntime` | `colab.runtime.connect` | Allocate or retrieve the notebook runtime |
| `DisconnectRuntime` | `colab.runtime.disconnect` | Release the VM; `stopRuntime=false` only detaches |
| `RuntimeResources` | `colab.runtime.resources` | CPU, RAM, GPU and disk |
| `ReadFile` | `colab.file.read` | Read a remote file as base64, maximum 8 MiB |
| `WriteFile` | `colab.file.write` | Send base64 contents, maximum 8 MiB |

Request and result contracts are in the header. Variable responses use
`JsonResult.json`. Execution returns `status`, `text`, `executionCount` and
`outputsJson` (nbformat outputs, including images). File paths refer to the
runtime, for example `content/data.csv`.

Calls for the same notebook are serialized between bridge clients.
`job.cancel()` interrupts running code; cancelling a waiting call does not
interrupt its predecessor. Disconnection cancels pending calls. Release runtimes
after use to save compute units. Notebooks remain visible in the interface and
can be deleted there.

## Build the example {#compiler-lexemple}

With CyEIP and its dependencies already installed:

```powershell
cmake -S integrations/cyeip -B build/cyeip -DCMAKE_PREFIX_PATH="<CyEIP-installation>;<dependency-installation>"
cmake --build build/cyeip --config Debug
.\build\cyeip\Debug\colabconnect-cyeip.exe ws://127.0.0.1:8420/cyeip "$HOME/.colabconnect/cyeip-token"
# Adding "smoke" creates a CPU notebook, runs print(42), transfers a file and releases the VM.
```

Use a compiler/runtime compatible with the one used to build CyEIP. To test
against the test suite's fake Colab, set `COLABCONNECT_CYEIP_TEST_CLIENT` to this
executable's path and run `uv run pytest tests/test_cyeip_bridge.py` in `backend`.

## Current scope {#portee-actuelle}

The bridge implements the CyEIP v1 binary protocol and the unary capabilities
above. Session resumption is explicitly disabled. BLOB resources, CyEIP network
relay and bidirectional streams are not exposed. Large files use ColabConnect's
HTTP API. The server stays local and rejects external web origins; its token
authorizes notebook access and execution under the connected account.

Prepare a specific AI engine with `setupCode`/`pipPackages`, then call it with
`ExecuteCode`. The bridge does not automatically turn another application's
contract, such as `image.generate`, into a Colab engine: adapt that application's
inputs/outputs through the supplied contracts.
