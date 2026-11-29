---
id: mcp
title: Connecter un agent en MCP
description: Configurer les clients HTTP ou stdio et suivre leur activité dans l’application.
section: Intégrations
order: 50
sourceRevision: 1
previous: runtimes
next: cyeip
---

## Avant la connexion {#prerequisites}

Lancez ColabConnect et connectez Google dans son interface. Le point d’accès MCP est par défaut `http://127.0.0.1:8420/mcp` ; adaptez le port s’il est configuré autrement. Le client doit se trouver sur le même ordinateur. Gardez ColabConnect lancé pour les connexions HTTP comme stdio.

## Clients HTTP {#http}

Pour Claude Code :

```bash
claude mcp add --transport http colabconnect http://127.0.0.1:8420/mcp
```

Pour Gemini CLI, fusionnez cette entrée dans son `settings.json` :

```json
{"mcpServers":{"colabconnect":{"httpUrl":"http://127.0.0.1:8420/mcp"}}}
```

## Clients stdio {#stdio}

Le panneau **Agent MCP** fournit la configuration de l’installation courante. Dans le paquet autonome, utilisez `CyColabConnect-cli.exe mcp-stdio`. Depuis un clone, remplacez le dossier ci-dessous par le chemin absolu du dépôt :

```json
{"mcpServers":{"colabconnect":{"command":"uv","args":["--directory","<dossier CyColabConnect>/backend","run","colabconnect","mcp-stdio"]}}}
```

La commande stdio relaie le serveur déjà lancé ; elle ne démarre pas une autre instance de l’application. Pour un port personnalisé, ajoutez `--url http://127.0.0.1:PORT/mcp` après `mcp-stdio`.

## Vérifier la connexion {#first-call}

Demandez à l’agent d’appeler `colab_status`, puis `list_notebooks`. Ces vérifications ne nécessitent pas d’allouer une nouvelle VM. Le client doit renvoyer l’état de connexion et la liste des notebooks. Consultez **Agent MCP** pour les sessions connectées et l’activité des outils ; ouvrez **Journal** pour les erreurs.

Essayez ensuite une tâche précise : « Crée un notebook CPU, ajoute `print(42)`, exécute cette cellule et libère son runtime après avoir rapporté le résultat. » Le notebook et ses sorties apparaissent dans la même interface que vos actions manuelles. Cette exécution utilise votre quota Colab.

## Tâches disponibles {#tools}

Le serveur expose 27 outils couvrant notebooks, cellules, exécution, commandes shell, installation pip, cycle de vie des runtimes, ressources, transferts et arrêt automatique. Les points d’entrée courants sont `create_notebook`, `configure_notebook`, `run_cell`, `run_code`, `run_shell`, `runtime_resources` et `disconnect_runtime`. Laissez votre client lire leurs schémas courants pour connaître tous les paramètres.

Pour `upload_file`, `local_path` se trouve sur l’ordinateur de ColabConnect et `remote_path` est un chemin Jupyter tel que `content/data.csv`. Pour `download_file`, choisissez une destination locale sur ce même ordinateur. Voir les [exemples de chemins](doc:files#paths).

Un agent autorisé peut modifier les notebooks, exécuter des commandes et supprimer des données. Donnez-lui un périmètre précis et demandez-lui de libérer les VM inutiles. Gardez la connexion Google dans ColabConnect ; ne copiez pas les jetons Google dans la configuration d’un agent.
