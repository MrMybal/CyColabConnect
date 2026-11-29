---
id: cyeip
title: Utiliser Colab depuis une application CyEIP
description: Raccorder un client C++, appeler les contrats publics et comprendre leurs limites.
section: Intégrations
order: 60
sourceRevision: 1
previous: mcp
next: updates
---

Lancez ColabConnect et connectez votre compte Google dans l’interface. Le pont
`ws://127.0.0.1:8420/cyeip` donne aux applications locales autorisées accès aux
mêmes notebooks, kernels et runtimes. Les accélérateurs et les quotas restent
ceux du compte Google connecté. Le code s’exécute sur Colab, les projets locaux
restent dans `~/.colabconnect/notebooks`.

## Raccorder une application C++ {#raccorder-une-application-c}

Copiez `integrations/cyeip/ColabConnect.h` dans votre application et liez
`CyEIP::Peer`. Créez un runtime **dédié au pont**, avec l’identité
`mrmybal.cycolabconnect`, en parallèle du runtime propre à votre application.
Le protocole CyEIP vérifie que le client et l’hôte partagent cette identité.

```cpp
#include "ColabConnect.h"

cyeip::Runtime colab({.appId = std::string(colabconnect::bridgeAppId),
                      .appVersion = "1.0.0"});
colabconnect::connect(colab, token);
auto creation = colab.start<colabconnect::CreateNotebook>({
    .name = "Calcul de mon application", .accelerator = "T4"
}).wait();
if (!creation) throw std::runtime_error(creation.error().describe());
auto execution = colab.start<colabconnect::ExecuteCode>({
    .notebookId = creation->notebookId,
    .code = "import torch\nprint(torch.cuda.get_device_name())"
});
// Dans une interface graphique, utilisez les callbacks et colab.poll().
auto result = execution.wait();
// Vérifiez result puis result->status : une erreur Python est un résultat
// d’exécution status="error", une erreur de transport est une erreur CyEIP.
```

Le jeton se lit dans `~/.colabconnect/cyeip-token`, créé au premier lancement.
`COLABCONNECT_HOME` déplace ce fichier avec les autres données.
`COLABCONNECT_CYEIP_TOKEN` permet de fournir un secret d’au moins 24 caractères
à la place. Le jeton Google n’est jamais demandé par l’application cliente.
`GET /api/cyeip` et Paramètres indiquent le point d’accès, le chemin du jeton et
les capacités. Le point d’accès utilise le port `COLABCONNECT_PORT` configuré.

## Capacités 1.0 {#capacites-10}

| Contrat C++ | Capacité | Usage |
|---|---|---|
| `Status` | `colab.status` | Connexion Google et runtimes |
| `ListNotebooks` | `colab.notebook.list` | Notebooks disponibles, résultat JSON |
| `CreateNotebook` | `colab.notebook.create` | Nom, accélérateur, High-RAM, paquets pip, environnement et setup |
| `ExecuteCode` | `colab.code.execute` | Python/IPython ; allocation et setup automatiques au premier appel |
| `ExecuteShell` | `colab.shell.execute` | Commande shell sur le runtime |
| `ConnectRuntime` | `colab.runtime.connect` | Allouer ou retrouver le runtime du notebook |
| `DisconnectRuntime` | `colab.runtime.disconnect` | Libérer la VM ; `stopRuntime=false` pour simplement détacher |
| `RuntimeResources` | `colab.runtime.resources` | CPU, RAM, GPU et disque |
| `ReadFile` | `colab.file.read` | Lire un fichier distant en base64, 8 Mio maximum |
| `WriteFile` | `colab.file.write` | Envoyer un contenu base64, 8 Mio maximum |

Les contrats de requête et de résultat sont dans l’en-tête. Les réponses
variables utilisent `JsonResult.json`. Une exécution retourne `status`, `text`,
`executionCount` et `outputsJson` (sorties nbformat, dont images). Les chemins
de fichiers sont ceux du runtime, par exemple `content/data.csv`.

Les appels d’un même notebook sont sérialisés entre clients du pont. `job.cancel()`
interrompt le code en cours ; annuler un appel en attente n’interrompt pas celui
qui le précède. La déconnexion annule les appels pendants. Libérez les runtimes
à la fin pour économiser les unités de calcul. Les notebooks restent visibles
dans l’interface et peuvent être supprimés depuis celle-ci.

## Compiler l’exemple {#compiler-lexemple}

Avec CyEIP et ses dépendances déjà installés :

```powershell
cmake -S integrations/cyeip -B build/cyeip -DCMAKE_PREFIX_PATH="<installation-CyEIP>;<installation-dépendances>"
cmake --build build/cyeip --config Debug
.\build\cyeip\Debug\colabconnect-cyeip.exe ws://127.0.0.1:8420/cyeip "$HOME/.colabconnect/cyeip-token"
# Ajouter "smoke" crée un notebook CPU, exécute print(42), transfère un fichier et libère la VM.
```

Utilisez une version de compilateur/runtime compatible avec celle ayant construit
CyEIP. Pour tester contre le faux Colab des tests, définissez
`COLABCONNECT_CYEIP_TEST_CLIENT` au chemin de cet exécutable et lancez
`uv run pytest tests/test_cyeip_bridge.py` dans `backend`.

## Portée actuelle {#portee-actuelle}

Le pont implémente le protocole binaire CyEIP v1 et les capacités unaires ci-dessus.
Il annonce explicitement une reprise de session désactivée. Les ressources BLOB,
le relais réseau CyEIP et les flux bidirectionnels ne sont pas exposés. Les gros
fichiers utilisent l’API HTTP de ColabConnect. Le serveur reste local et rejette
les origines web externes ; son jeton autorise l’accès aux notebooks et à
l’exécution de code du compte connecté.

Un moteur IA spécifique peut être préparé par `setupCode`/`pipPackages`, puis
appelé avec `ExecuteCode`. Ce pont ne transforme pas automatiquement un contrat
propre à une autre application, tel que `image.generate`, en moteur Colab :
l’application adapte ses entrées/sorties avec les contrats fournis.
