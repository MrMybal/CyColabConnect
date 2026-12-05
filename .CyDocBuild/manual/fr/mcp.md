---
id: mcp
title: Connecter un agent en MCP
description: Configurer les clients HTTP ou stdio et suivre leur activité dans l’application.
section: Intégrations
order: 50
sourceRevision: 3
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

Demandez à l’agent de découvrir les catégories du compte et des notebooks, puis d’appeler `account.colab_status` et `notebooks.list_notebooks` avec `cy_tools_call`. Ces vérifications ne nécessitent pas d’allouer une nouvelle VM. Le client doit renvoyer l’état de connexion et la liste des notebooks. Consultez **Agent MCP** pour les sessions connectées et l’activité des outils ; ouvrez **Journal** pour les erreurs.

Essayez ensuite une tâche précise : « Crée un notebook CPU, ajoute `print(42)`, exécute cette cellule et libère son runtime après avoir rapporté le résultat. » Le notebook et ses sorties apparaissent dans la même interface que vos actions manuelles. Cette exécution utilise votre quota Colab.

## Tâches disponibles {#tools}

Le serveur fournit 27 opérations couvrant notebooks, cellules, exécution, commandes shell, installation pip, cycle de vie des runtimes, ressources, transferts et arrêt automatique. Les points d’entrée courants sont `create_notebook`, `configure_notebook`, `run_cell`, `run_code`, `run_shell`, `runtime_resources` et `disconnect_runtime`. Laissez votre client lire leurs schémas courants pour connaître tous les paramètres.

Pour `upload_file`, `local_path` se trouve sur l’ordinateur de ColabConnect et `remote_path` est un chemin Jupyter tel que `content/data.csv`. Pour `download_file`, choisissez une destination locale sur ce même ordinateur. Voir les [exemples de chemins](doc:files#paths).

Un agent autorisé peut modifier les notebooks, exécuter des commandes et supprimer des données. Donnez-lui un périmètre précis et demandez-lui de libérer les VM inutiles. Gardez la connexion Google dans ColabConnect ; ne copiez pas les jetons Google dans la configuration d’un agent.

## Découvrir les opérations à la demande {#gateway}

L’application distribuée inclut CyMCPSDK 0.8.0. Le mode `auto` par défaut active Code Mode embarqué et expose six outils de gateway ; une compilation native sans Code Mode en expose cinq. Commencez par `cy_tools_search({view:"categories"})` : les 27 opérations sont réparties entre `account` (1), `notebooks` (5), `cells` (4), `execution` (7), `runtimes` (7) et `files` (3). Cherchez dans un groupe avec `cy_tools_search({category:"notebooks",query:"create"})`, chargez le schéma complet avec `cy_tools_describe({name:"notebooks.create_notebook"})`, puis appelez `cy_tools_call({name:"notebooks.create_notebook",arguments:{name:"Analyse CPU"}})`.

Définissez `COLABCONNECT_MCP_MODE` dans l’environnement du serveur : `gateway` exige la bibliothèque, `code` exige aussi JavaScript embarqué, et `legacy` conserve les 27 outils et noms d’origine. Le mode `auto` utilise les outils d’origine en l’absence de bibliothèque. Redémarrez ColabConnect après un changement de configuration. Les clients HTTP et stdio utilisent leur configuration MCP native habituelle ; aucun service JavaScript supplémentaire n’est nécessaire.

Pour une connexion HTTP au gateway, utilisez la négociation avec état par `initialize` (clients FastMCP : `Client(url, mode="legacy")`). HTTP sans session ne permet pas d’identifier le propriétaire des résultats privés conservés et reçoit `SessionRequired`. Le proxy fourni `mcp-stdio` choisit automatiquement une connexion avec état vers le serveur.

## Filtrer un résultat et poursuivre sa lecture {#result-grep}

Ajoutez `grep:{text:"error",ignore_case:true,limit:2,context_lines:1}` à `cy_tools_call`. La commande s’exécute une seule fois et le SDK renvoie les lignes correspondantes, leur contexte et l’URI d’un résultat privé conservé. Pour la page suivante, appelez `cy_resources_grep` avec les mêmes options, `uri` provenant de `resource.uri` et `cursor` provenant de `nextCursor`. Ne répétez pas la commande. Lisez les résultats complets volumineux avec `cy_resources_read` en suivant les liens du manifeste et de ses morceaux.

La recherche est littérale ; le repli de casse couvre les lettres ASCII. Les résultats structurés sont recherchés comme du JSON indenté, dont les sauts de ligne dans les chaînes restent échappés. Les résultats expirent après cinq minutes et les curseurs après soixante secondes ; conservez la même session et les mêmes options. Un échec du filtre n’annule pas une commande terminée et ne la relance pas.

## Enchaîner des opérations avec Code Mode {#code-mode}

Avec une compilation incluant Code Mode et `COLABCONNECT_MCP_MODE=code`, `cy_tools_execute` accepte le corps d’une fonction JavaScript asynchrone. Par exemple :

```js
const nb = await tools.call('notebooks.create_notebook', {name: 'Analyse CPU'});
const cell = await tools.call('cells.add_cell', {
  notebook_id: nb.id, source: 'print(42)'
});
return {notebook_id: nb.id, cell_id: cell.cell_id};
```

L’agent reçoit uniquement la valeur retournée et le nombre d’appels terminés. Les scripts s’exécutent dans ColabConnect avec des limites de mémoire et de temps, les mêmes schémas et contrôles d’accès, ainsi que l’annulation. Les changements terminés restent appliqués après une erreur du script. Le mode sans JavaScript reste disponible avec `gateway` ou `legacy`.

## Trouver le manuel depuis un agent {#documentation}

L’index documentaire est actif par défaut, avec le guide IA, les lecteurs français et anglais et le contenu lisible du manuel. Pour le personnaliser, définissez `COLABCONNECT_MCP_DOCUMENTATION` avec le chemin absolu d’une configuration JSON suivant `integrations/cymcp/documentation.example.json`. `cy_tools_search({view:"documentation"})` liste alors les liens, les formats et la disponibilité de leur lecture par MCP. L’index ne télécharge pas les liens. `kind:"ai"` sélectionne le guide IA ; `kind:"app"` sélectionne la documentation de l’application. Les étiquettes CyDoc, Markdown, HTML, PDF, OpenAPI et les formats personnalisés sont acceptés.

L’exemple rend explicitement `colabconnect://documentation/ai` et `colabconnect://documentation/manual` lisibles avec `cy_resources_read`. Le second contient le manifeste CyDoc bilingue complet, avec le texte des pages, et peut nécessiter une lecture par morceaux. Le lien distinct du lecteur CyDoc ouvre ce manuel. Les documents ne sont chargés qu’à la demande. Adaptez l’URL du lecteur pour un port différent ; utilisez une configuration avec `enabled:false` pour désactiver l’index.
