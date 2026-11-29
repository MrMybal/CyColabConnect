---
id: notebooks
title: Work with notebooks
description: Import notebooks, edit cells, reuse snippets and prepare a repeatable runtime.
section: Daily work
order: 20
revision: 1
previous: quickstart
next: files#tutorial
---

## Create, import and export {#notebook-files}

Use **Nouveau notebook** or **Importer un .ipynb** in the left sidebar. Notebooks are local `.ipynb` files; exporting downloads a copy you can open in another notebook editor. Renaming changes the notebook identifier, so refresh identifiers in any external client after a rename.

Deleting a notebook asks for confirmation and stops its attached runtime. Export useful results and download remote files before deleting it.

## Edit and run cells {#cells}

Add code or Markdown cells from the notebook toolbar. Cell edits are saved automatically. Run a cell with its run control, or run the full notebook. Code executes on Colab; Markdown is rendered in the interface. Output arrives progressively and can include text, images, HTML, tables and Python errors.

Use interrupt to stop a running computation. Restarting the kernel clears Python variables and reruns the configured setup. It is different from releasing the VM: releasing also loses runtime files. If execution fails, read the last error and the [Journal](doc:troubleshooting#logs) before retrying the same code.

## Reuse cells {#library}

Open **Bibliothèque de cellules** from the notebook toolbar. Search examples or personal cells and click **Insérer dans le notebook**. This inserts a copy; editing that copy does not change the library entry. Use **Dupliquer** to adapt an example, or **Nouvelle cellule** to save your own code or Markdown. Personal entries are saved on local disk.

## Configure a repeatable runtime {#setup}

Open the notebook's **Configuration du runtime**. Choose an accelerator, High-RAM, pip packages, environment variables and setup code. The startup order is environment, pip installation, then setup code; it is applied on connection or kernel restart. Changing the accelerator requires reconnecting the notebook.

For a small reproducible example, add `pandas` to the pip list and put this in setup:

```python
import pandas as pd
print("pandas", pd.__version__)
```

After connecting, run `print(pd.__version__)` in a notebook cell to check the installed version. Pin package versions when your project needs repeatability. See [runtime selection](doc:runtimes#choose).

```callout
{"type":"warning","title":"Shared notebooks contain their configuration","body":"Environment values and setup code are stored in plain text in the `.ipynb`. Remove credentials before exporting or sharing a notebook."}
```

## Use the terminal {#terminal}

Open **Terminal** on a connected notebook for an interactive Bash session in `/content`. It runs on the Colab VM, not your computer. Close terminal sessions when finished: an open terminal keeps a managed runtime from being considered idle by automatic stop.
