---
id: files
title: Transfer files and use Google Drive
description: Send local data to Colab, check transfer results and keep remote outputs.
section: Daily work
parent: notebooks
order: 30
revision: 2
previous: notebooks
next: runtimes
---

## Tutorial: read a local CSV on Colab {#tutorial}

Goal: send a small CSV from your computer and print its rows in a notebook. First complete the [first notebook](doc:quickstart). Save a local file named `data.csv` with these contents:

```text
name,value
sample,42
```

```steps
{"items":[{"title":"Choose the destination","body":"Select your connected notebook. Open **Fichiers** and browse to `content`, which corresponds to `/content` in Python.","result":"The file panel shows the selected runtime and current directory."},{"title":"Send data.csv","body":"Drop the local file into the panel or click **Envoyer des fichiers** and select it.","result":"The transfer reaches a successful final state and `data.csv` appears in the directory.","troubleshooting":"Check **Envois** or **Transferts** for confirmed bytes and any error. See [transfer problems](doc:troubleshooting#transfers)."},{"title":"Read it in Python","body":"Run the Python example below in a code cell.","result":"The output contains `['name', 'value']` and `['sample', '42']`."},{"title":"Keep your results","body":"Use the file panel's download action for any outputs you create. Release the runtime only after checking the downloaded files.","result":"Your results exist on your computer independently of the Colab VM."}]}
```

```python
import csv
with open("/content/data.csv", newline="", encoding="utf-8") as data:
    print(list(csv.reader(data)))
```

## Understand paths and transfer status {#paths}

| Where you use the path | Example | Meaning |
| --- | --- | --- |
| Python or terminal on Colab | `/content/data.csv` | Absolute VM path |
| ColabConnect file API, MCP or CyEIP | `content/data.csv` | Path relative to the Jupyter file root |
| MCP `local_path` | Absolute path on the server computer | File read or written by ColabConnect, not by a remote agent host |

Large uploads use 4 MiB chunks. **Envois** in the file panel and **Transferts** show progress, confirmed bytes and errors. The upload journal remains available during the application session. A selected file or a partly filled progress bar does not establish success; check the final status and remote directory.

## Request a file from a Python cell {#python-upload}

This application-specific request displays a picker above the notebook and waits for your response:

```python
from google.colab import _message

upload = _message.blocking_request(
    "colabconnect_upload", {"directory": "content"}, timeout_sec=3600
)
print(upload)
```

Choose files or cancel in the application. The cell resumes with `files`, `errors` and `cancelled`. Inspect all three before processing the uploaded files. This is the ColabConnect upload protocol; use this example rather than assuming every browser upload widget is supported.

## Mount Google Drive {#drive}

```python
from google.colab import drive
drive.mount("/content/drive")
```

In the **Google Drive** banner above the notebook, choose **Ouvrir la fenêtre Google** (Open Google window) and authorize the same account used by ColabConnect. Google may call this authorization **Google Drive for desktop**. When Google displays **Please close this tab**, close that window: ColabConnect then passes the authorization to the VM. Alternatively click **J’ai autorisé · Vérifier** (I authorized · Check), particularly if the browser does not report that the popup closed.

Wait for the cell to finish: **Mounted at /content/drive** confirms the mount. The runtime should then be able to access `/content/drive/MyDrive`. The Google page confirms consent, then mounting takes place in Colab; this does not copy your whole Drive locally. Verify the path before writing results. [Drive troubleshooting](doc:troubleshooting#drive) covers cancellation, expiry and propagation failures.
