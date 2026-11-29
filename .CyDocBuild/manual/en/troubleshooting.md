---
id: troubleshooting
title: Troubleshoot a problem
description: Start from a symptom, perform a focused check and recognize a successful recovery.
section: Help
order: 100
revision: 4
previous: configuration
next:
---

## The application does not open {#launch}

Check that the server is running and open `http://127.0.0.1:8420`. If the launcher reports an occupied port, choose [another port](doc:configuration#port) and update client URLs. In a source checkout, build the frontend and run the backend as described in [launch instructions](doc:quickstart#installation). Success: the sign-in screen or notebook list loads at the configured local address.

## I cannot find the application on Windows {#windows-tray}

Closing the browser leaves the server running. Look for the orange **CyColabConnect** icon near the clock, including under the **^** hidden-icons arrow. Click it to reopen the interface; right-click it for **Quitter** (Quit). If shutdown is refused, finish active operations and check save errors in open tabs. See [shutdown instructions](doc:quickstart#windows-tray). If you are testing an older version without an icon, save your work before ending its **CyColabConnect.exe** process in Task Manager, then install version 0.3.2 or later.

If the interface stops responding after **Quitter** but the process and tray remain, use version **0.3.4 or later**: it limits the wait for network connections after saving. An accepted shutdown shows **Fermeture en cours…** (Closing), then removes the icon when shutdown finishes.

## Google sign-in fails {#authentication}

Restart **Se connecter avec Google**, authorize the intended account and paste the freshly displayed code. If using ADC, follow the command shown in the sign-in screen and choose **Utiliser les identifiants gcloud**. Do not paste your password or a Google token into MCP or CyEIP settings. Success: notebooks become visible and `colab_status` reports authentication.

## Allocation, setup or execution fails {#runtime}

| Symptom | Check and remedy | Successful recovery |
| --- | --- | --- |
| Requested GPU unavailable | Read the allocation error, check quota and try CPU or another available accelerator | Runtime becomes ready |
| Setup fails repeatedly | Inspect **Journal**; correct pip packages, environment or setup in notebook settings, then reconnect/restart as appropriate | Setup completes before the test cell |
| Python cell errors | Read the traceback and verify package/import/file paths; test a minimal cell | The corrected cell finishes successfully |
| VM reclaimed or disconnected | Reconnect, rerun setup and re-upload inputs; local notebooks persist, old VM variables/files may be gone | A small cell runs on the new runtime |
| Auto-stop does not occur | Check for open terminals, executions or transfers, and whether the VM is external | Managed VM is idle and the configured timeout can apply |

Avoid repeating an expensive execution before understanding its last error. To stop a long cell, interrupt first; releasing the VM also discards temporary files.

## A transfer fails or Python cannot find a file {#transfers}

Check the selected VM and directory in **Fichiers**. Open **Envois** or **Transferts** and read the final status, confirmed bytes and error. Use `content/data.csv` in file APIs and `/content/data.csv` in Python. A partly uploaded file may exist; verify or resend it before processing. Success: the transfer completes and the [CSV example](doc:files#tutorial) reads the expected contents.

## Drive waits for authorization {#drive}

From the **Google Drive** banner, open the Google window and authorize the account used by ColabConnect. After **Please close this tab**, close that window or click **J’ai autorisé · Vérifier** (I authorized · Check) in the application. **Transmission de l’autorisation au runtime Colab…** (Passing authorization to the Colab runtime) should appear before the cell resumes. Keep the application running during this step.

If the log repeats `drive_auth_required · waiting` every three seconds until expiry despite approving on Google, use version **0.3.3 or later**: earlier versions recreated the request instead of passing the approved authorization to the VM. After cancellation or expiry, rerun the cell for a fresh request. For an HTTP 400/403 refusal, check the chosen account and granted permissions before retrying. Success: the cell prints **Mounted at /content/drive** and the runtime can access `/content/drive/MyDrive`. Mounting and file transfers are separate operations.

## MCP or CyEIP cannot connect {#clients}

Verify that ColabConnect is running, the port matches and Google is connected. MCP uses HTTP `/mcp`; stdio needs the running server too. CyEIP uses WebSocket `/cyeip`, bridge identity `mrmybal.cycolabconnect` and its dedicated local token, not a Google token. Success: `colab_status` (MCP) or `Status` (CyEIP) returns state. Read [MCP setup](doc:mcp) or [CyEIP setup](doc:cyeip) for the correct contract.

## An update is blocked {#updates}

Finish active work and close terminal sessions. If saving a cell fails, resolve the reported error and retry. Choose **Plus tard** to keep working. A Git clone uses source updates; an old archive uses the official setup in a separate empty folder. Success: CyInstaller can close and relaunch the managed application and the refreshed page shows its version. See [updates](doc:updates).

## Resource curves look frozen {#resources}

Check **Dernière mesure**, the selected VM and the refresh error. Old measurements stay visible after a failed refresh; dashes do not mean zero use. Click **Actualiser**, then inspect the runtime connection and journal if needed. Success: the sample time advances. See [how to read the graphs](doc:runtimes#resources).

## Collect useful error details {#logs}

**Journal** shows the current notebook/VM context. **Journal de l’app** opens the complete application log, including from the sign-in screen. Record the action, approximate time, application version and exact error. Remove account details, paths and secrets before sharing a report. These details make a [problem report](https://github.com/MrMybal/CyColabConnect/issues) useful.

## The offline manual is incomplete or personal notes disappear {#manual}

Keep `Documentation.html` and the entire `DocData` folder together and reopen the HTML. Search, language selection and diagrams need those local resources. No server is required. Notes/bookmarks depend on the browser's file-origin storage policy; export personal data from **My space** before closing if the reader says it is session-only. Success: the page tree, both languages and diagrams load without network access.
