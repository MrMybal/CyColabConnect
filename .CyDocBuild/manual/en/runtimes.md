---
id: runtimes
title: Manage runtimes and read resource graphs
description: Choose an accelerator, inspect a VM and distinguish interrupt, restart and release.
section: Daily work
parent: notebooks
order: 40
revision: 1
previous: files
next: mcp
---

## Choose an accelerator {#choose}

CPU, T4/L4/G4/A100/H100 GPUs and v5e/v6e TPUs are offered by the interface. A listed accelerator is a request, not a guarantee: your account, quota and Colab availability decide whether allocation succeeds. Start on CPU to check a workflow before allocating a more expensive machine.

Notebook settings select the accelerator and High-RAM. L4, V5E1 and V6E1 force High-RAM in the UI. Reconnect after changing accelerator settings; a running VM does not change hardware in place.

## Connect or inspect an existing VM {#connect}

The first execution automatically connects a runtime and applies setup. You can also connect explicitly or attach a free existing runtime from the notebook controls.

Select a VM under **Runtimes Colab** to inspect files, resources and logs without creating a notebook or starting a kernel. **Créer un notebook lié à ce runtime** attaches a new notebook when you want to execute code. **Ouvrir dans Colab** opens Google's own runtime interface.

## Interrupt, restart or release? {#lifecycle}

| Action | Use it when | What you lose |
| --- | --- | --- |
| Interrupt | A cell is taking too long | The current execution stops; some state may already have changed |
| Restart kernel | You need a clean Python session | Variables and imports; setup runs again |
| Release / stop runtime | Work is complete or you need another VM | Kernel state and temporary VM files |

The following graph is a reading aid, not a runtime controller. Follow a node's documentation link for the related task. **Explore graph** enables pan and zoom; **Escape** leaves exploration. Its text view lists the same nodes and relationships.

```graph
{"id":"runtime-flow","title":"A runtime work cycle","nodes":[{"id":"prepare","title":"Prepare notebook","description":"Select hardware and startup packages before connecting.","x":0,"y":0,"outputs":[{"id":"next","label":"Connect","type":"exec"}],"link":"doc:notebooks#setup"},{"id":"run","title":"Execute and inspect","description":"Run cells and check the current VM’s resource measurements.","x":340,"y":0,"inputs":[{"id":"in","label":"Ready","type":"exec"}],"outputs":[{"id":"next","label":"Save results","type":"exec"}],"link":"doc:runtimes#resources"},{"id":"save","title":"Download results","description":"Keep useful remote files on your computer before releasing the VM.","x":680,"y":0,"inputs":[{"id":"in","label":"Results","type":"exec"}],"outputs":[{"id":"next","label":"Finish","type":"exec"}],"link":"doc:files#tutorial"},{"id":"stop","title":"Release the VM","description":"Stop the runtime to avoid leaving compute resources allocated.","x":1020,"y":0,"inputs":[{"id":"in","label":"Saved","type":"exec"}],"link":"doc:runtimes#auto-stop"}],"links":[{"from":["prepare","next"],"to":["run","in"]},{"from":["run","next"],"to":["save","in"]},{"from":["save","next"],"to":["stop","in"]}]}
```

## Read resource measurements and graphs {#resources}

Select the relevant notebook or VM, then **Ressources**. The bars show current CPU, RAM, GPU, VRAM and disk use when available. CPU/GPU are utilization percentages; memory and disk show used and total bytes. A CPU VM has no GPU measurements.

**Évolution dans le temps** offers 1 h, 6 h, 24 h, 7 days and 30 days. Toggle a metric in the legend to show or hide its curve and point at the graph to inspect a sample. RAM, VRAM and disk curves express used/total as percentages so they share an axis with CPU/GPU. A high RAM percentage is a memory-capacity signal, not CPU activity.

Check **Dernière mesure** before drawing conclusions. On a refresh error, the last measurements remain visible and are marked as old. Gaps or dashes mean unavailable samples, not zero consumption. Read the reported error and **Journal** if measurements stop updating.

## Automatic stop and compute units {#auto-stop}

In **Paramètres**, choose an idle timeout (default: 1 hour), or **Jamais** to disable automatic stop. A runtime is idle only when no execution, shell command, transfer or terminal is active. Automatic stop concerns runtimes created by ColabConnect; it does not stop external runtimes opened in Colab web.

Watch the compute-unit balance and release VMs when finished. Colab may reclaim a runtime independently of your timeout. Save results before that happens; [recovery guidance](doc:troubleshooting#runtime) explains what persists.
