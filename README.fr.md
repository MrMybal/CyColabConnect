<table width="100%">
  <tr>
    <td width="300" align="left" valign="top">
      <a href="Documentation/Documentation.html#/fr/overview">Manuel</a><br>
      <a href="Documentation/Documentation.html#/fr/quickstart">Premiers pas</a><br>
      <a href="https://github.com/MrMybal/CyColabConnect">Dépôt</a><br><br>
      <a href="README.md">English</a> · <a href="README.fr.md">Français</a>
    </td>
    <td width="400" align="center" valign="middle">
      <img src="Documentation/DocData/assets/colabconnect.svg" alt="CyColabConnect" width="96">
    </td>
    <td width="300" align="right" valign="top">
      <sub>Licence de l’application</sub><br><a href="LICENSE"><strong>GPL-3.0-or-later</strong></a><br><br>
      <sub>Version des sources</sub><br><a href="CHANGELOG.md"><strong>0.4.1</strong></a><br>
      <sub>Windows x64 · Linux x64</sub>
    </td>
  </tr>
</table>

# CyColabConnect

Application locale pour **créer, configurer et exécuter des notebooks sur Google Colab**
(CPU, GPU T4/L4/G4/A100/H100, TPU v5e/v6e), avec un **serveur MCP intégré** : un agent IA
(Claude Code, Gemini CLI…) pilote les mêmes notebooks et runtimes, et vous voyez ses actions
en direct dans l'interface. Le **pont CyEIP** permet aussi à vos applications de
piloter les runtimes Colab via les contrats C++ fournis.

```
Navigateur ──HTTP/WS──┐
                      ├── ColabConnect (FastAPI, 127.0.0.1:8420) ──► colab.research.google.com/tun/m  (allocation des VM)
Agent IA ───MCP /mcp──┘                                         └──► runtime Colab : Jupyter (kernel WS, fichiers)
```

Le [manuel français](Documentation/Documentation.html#/fr/overview) et le
[manuel anglais](Documentation/Documentation.html#/en/overview) partagent les mêmes
rubriques. Téléchargez ou copiez le dossier `Documentation` entier, puis ouvrez
`Documentation.html` pour le consulter hors ligne. Depuis l’application, **Aide**
ou **F1** ouvre le sujet du panneau courant, également avant la connexion Google.

Version des sources : **0.4.1** ; voir les [changements](CHANGELOG.md) et les
[limites connues](Documentation/Documentation.html#/fr/overview/limits).

---

## Démarrage

| Plateforme | Installateur | Portable |
| --- | --- | --- |
| Windows x64 | [Setup hors ligne](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-win-x64-setup.exe) | [ZIP portable complet](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-win-x64-portable.zip) |
| Linux x64 | [.run hors ligne](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-linux-x64-setup.run) · [Debian .deb](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-linux-x64.deb) | [ZIP portable complet](https://github.com/MrMybal/CyColabConnect/releases/download/v0.4.1/CyColabConnect-0.4.1-linux-x64-portable.zip) |

Les téléchargements utilisent GitHub par HTTPS et les empreintes SHA-256 publiées, sans signature cryptographique de l’éditeur. Les préversions locales signées 0.3.x nécessitent une [réinstallation explicite](Documentation/Documentation.html#/fr/cyinstaller/verification-migration) ; leur updater normal doit refuser cette baisse de confiance. Conservez une sauvegarde des données.

Sous Windows x64, utilisez le **setup hors ligne CyInstaller** officiel depuis la release GitHub : l’application inclut Python et ses dépendances. Lancez ensuite
**CyColabConnect** depuis le menu Démarrer. Pour migrer une ancienne archive,
choisissez un dossier vide distinct ; `~/.colabconnect` est conservé.

Depuis un clone git : [uv](https://docs.astral.sh/uv/) et Node.js 22.12+ sont requis, puis :

```bash
ColabConnect.bat
```

(`./colabconnect.sh` sous Linux/macOS.)

ou manuellement :

```bash
cd frontend && npm ci && npm run build
cd ../backend && uv run colabconnect serve
```

L'interface s'ouvre sur http://127.0.0.1:8420. Connexion Google : cliquez sur
« Se connecter avec Google », autorisez, puis collez le code affiché par Google
(même flux que `google-colab-cli`). Alternative : identifiants `gcloud` (ADC).


Sous Windows, l’icône **CyColabConnect** près de l’horloge indique que le serveur tourne (regardez aussi sous **^**). Cliquez dessus pour rouvrir l’interface ; son clic droit propose **Quitter**. Fermer le navigateur laisse le serveur actif. Avant de quitter, terminez les opérations et enregistrez votre travail ; la fermeture est annulée si un onglet ne confirme pas son enregistrement. Voir [ouvrir et quitter](Documentation/Documentation.html#/fr/quickstart/windows-tray).

Pour monter Google Drive, autorisez l’accès dans la fenêtre Google, puis fermez-la ou cliquez sur **J’ai autorisé · Vérifier**. Attendez **Mounted at /content/drive** dans le notebook. Voir l’[aide Drive](Documentation/Documentation.html#/fr/files/drive).

Pendant la fermeture, le tray indique **Fermeture en cours…** et désactive ses commandes. Après l’enregistrement des cellules, les connexions réseau restantes disposent de cinq secondes avant leur annulation.

L’installateur conserve le nom de dossier **CyColabConnect** et permet de choisir son emplacement. Par défaut : `%LOCALAPPDATA%/Programs/CyColabConnect` sous Windows et `~/.local/opt/CyColabConnect` pour le `.run` Linux. Une installation existante conserve son chemin enregistré. Le `.deb` utilise un emplacement fixe géré par le système ; choisissez le `.run` ou le portable pour un dossier personnalisé. Voir les [dossiers d’installation](Documentation/Documentation.html#/fr/cyinstaller/installation-folder).

### Linux et éditions portables

Les binaires Linux x64 ciblent Ubuntu 24.04 / glibc 2.39+. Utilisez l’installateur `*-linux-x64-setup.run` ou extrayez le `*-linux-x64-portable.zip` entier. Windows dispose aussi d’un `*-win-x64-portable.zip`. Les données portables restent par défaut dans `UserData/config` de chaque copie extraite. Gardez `_cyinstall` et le dossier complet ensemble. Voir l’[installation et la migration portable](Documentation/Documentation.html#/fr/quickstart/linux-portable).

## Fonctionnalités

- **Notebooks** `.ipynb` locaux (`~/.colabconnect/notebooks`) : création, import/export,
  cellules code/markdown, exécution cellule par cellule ou complète, sorties en streaming
  (texte, images, HTML, tableaux pandas, erreurs).
- **Configuration par notebook** : accélérateur, High-RAM, paquets pip, variables
  d'environnement, code de setup — appliqués automatiquement au démarrage du runtime.
- **Runtimes** : allocation/libération, rattachement d'un runtime existant, interruption,
  redémarrage du kernel, ressources (CPU/RAM/GPU/VRAM/disque), solde d'unités de calcul, ouverture
  du runtime dans l'interface web de Colab.
- **Fichiers** du runtime : parcourir, envoyer (glisser-déposer), télécharger, supprimer.
- **Terminal** Bash interactif dans `/content`, via les terminaux Jupyter du runtime.
- **Arrêt automatique** des runtimes inactifs (défaut 1 h, réglable dans Paramètres) pour
  économiser les unités de calcul ; un runtime récupéré par Colab est détecté et signalé.
- **Google Drive** : `drive.mount()` fonctionne ; l'app affiche le lien d'autorisation.
- **MCP** : 27 outils (notebooks, cellules, exécution, shell, pip, runtimes, fichiers,
  arrêt auto) + fil d'activité dans l'interface.
- **CyMCPSDK 0.8.0 activé dans les paquets distribués** : découverte à la demande, catégories,
  grep natif paginé des résultats conservés, index documentaire et enchaînement
  des API avec Code Mode embarqué. Voir la [configuration et les exemples](integrations/cymcp/README.md).

Le [parcours guidé](Documentation/Documentation.html#/fr/quickstart) propose une première
exécution CPU, puis un [tutoriel CSV](Documentation/Documentation.html#/fr/files/tutorial).
La [bibliothèque de cellules](Documentation/Documentation.html#/fr/notebooks/library)
permet de réutiliser des exemples et vos cellules personnelles. Le panneau
**Ressources** affiche les mesures courantes et leur historique ; consultez la
[lecture des courbes](Documentation/Documentation.html#/fr/runtimes/resources)
pour distinguer activité, capacité occupée et mesures anciennes.

## Envoyer des fichiers à Colab

- **Interface**. Ouvrez **Fichiers** sur un notebook connecté. Glissez les fichiers dans le panneau ou cliquez sur **Envoyer des fichiers**. Ils arrivent dans le dossier affiché.
- **MCP**. Appelez `upload_file` avec `notebook_id`, `local_path` sur la machine où tourne ColabConnect et `remote_path` sur le runtime, par exemple `content/data.csv`.
- **Cellule Python**. Exécutez le code ci-dessous et choisissez les fichiers dans la demande affichée au-dessus du notebook. La cellule reprend après l'envoi et reçoit les chemins confirmés.

```python
from google.colab import _message

envoi = _message.blocking_request(
    "colabconnect_upload", {"directory": "content"}, timeout_sec=3600
)
print(envoi)
```

Le résultat indique `files`, `errors` et `cancelled`. Le journal **Envois**, dans **Fichiers**, affiche les octets reçus par Colab, l'état du transfert et le détail des erreurs. Les gros fichiers passent par blocs de 4 Mio. Le journal reste disponible pendant que ColabConnect tourne.

## Connecter un agent (MCP)

Claude Code :

```bash
claude mcp add --transport http colabconnect http://127.0.0.1:8420/mcp
```

Gemini CLI (`settings.json`) : `{"mcpServers": {"colabconnect": {"httpUrl": "http://127.0.0.1:8420/mcp"}}}`

Clients stdio uniquement (Claude Desktop…) — ColabConnect doit être lancé :

Dans le paquet autonome, utilisez `CyColabConnect-cli.exe mcp-stdio` ; le panneau
Agent MCP fournit la configuration correspondant à l’installation. Depuis un clone :

```json
{"mcpServers": {"colabconnect": {"command": "uv", "args": ["--directory", "<dossier CyColabConnect>/backend", "run", "colabconnect", "mcp-stdio"]}}}
```

## Mises à jour

Une installation gérée utilise exclusivement son moteur **CyInstaller** pour les
recherches, vérifications HTTPS/SHA-256, téléchargements, remplacements, relances et retours arrière.
**Paramètres → Mises à jour → Ouvrir CyInstaller** ouvre sa fenêtre. Le choix
« Plus tard » laisse ColabConnect ouvert. Terminez les exécutions, transferts et
terminaux avant d’accepter l’installation, puis actualisez la page après la relance.
Les recherches automatiques respectent l’intervalle de 6 h du moteur.

Un clone git désactive les recherches automatiques : utilisez `git pull`.
Une ancienne archive ou une installation à réparer demande le setup officiel.
Les mises à jour en ligne nécessitent une distribution publique ; pour un dépôt
privé, utilisez le setup hors ligne de confiance. Aucun jeton GitHub utilisateur
n’est utilisé par CyInstaller.

### Publier une version

Téléchargez le moteur CyInstaller natif actuel et vérifiez les empreintes de son archive et de ses fichiers. Le paquetage contrôle `.cyinstaller/engine-lock.json` avant de l’exécuter :

```powershell
.\scripts\package.ps1 -Engine <chemin>/cyinstall.exe
```

Construisez Linux avec `scripts/package-linux.sh <moteur-linux>`, puis assemblez les sorties par plateforme avec `scripts/assemble_release.py`. Le manifeste déclare explicitement `signing.mode: github` ; aucune clé ni signature éditeur n’est utilisée. Publiez ensemble installateurs, archives portables complètes, payloads de mise à jour portables, moteurs, `cyinstaller.json`, `update.json` et `SHA256SUMS.txt`. Les releases GitHub suivantes acceptent `-Previous <release-précédente>/update.json`. Voir le [guide de distribution et migration](docs/CYINSTALLER.fr.md). Compilation, tests et publication s’effectuent localement, sans GitHub Actions.

## Connecter vos applications via CyEIP

Le point d’accès local est `ws://127.0.0.1:8420/cyeip`. Le jeton dédié est créé
dans `~/.colabconnect/cyeip-token`. Les contrats C++ `integrations/cyeip/ColabConnect.h`
permettent de créer des notebooks, choisir un accélérateur, exécuter Python ou
un shell, transférer des fichiers et libérer les runtimes.

Chaque application utilise un runtime CyEIP dédié avec l’identité du pont
`mrmybal.cycolabconnect`. Voir le [guide CyEIP](docs/CYEIP.fr.md) et l’exemple
compilable dans `integrations/cyeip`. Paramètres affiche le point d’accès et le
chemin du jeton. La connexion Google s’effectue uniquement dans ColabConnect.

## Configuration

| Variable | Défaut |
|---|---|
| `COLABCONNECT_PORT` | `8420` |
| `COLABCONNECT_HOME` | `~/.colabconnect` (runtimes, notebooks, réglages ; le jeton Google est dans le Gestionnaire d'identifiants Windows / trousseau système) |
| `COLABCONNECT_NOTEBOOKS` | `$COLABCONNECT_HOME/notebooks` |
| `COLABCONNECT_CELL_TIMEOUT` | `3600` secondes |
| `COLABCONNECT_CYEIP_TOKEN` | secret du pont ; sinon généré dans `$COLABCONNECT_HOME/cyeip-token` |

## Développement

```bash
cd backend && uv run pytest          # tests de bout en bout (faux Colab + vrai Jupyter local)
cd frontend && npm run dev           # UI sur :5173, proxy vers :8420
```

## Limites

- Les endpoints `/tun/m/*` sont ceux de l'interface web de Colab (non officiels, rétro-ingéniés
  par `google-colab-cli`) : ils peuvent changer. L'API officielle `colaboratory.googleapis.com`
  est en bêta sur liste blanche.
- Le serveur n'écoute que sur `127.0.0.1` et refuse les requêtes d'autres origines : il peut
  exécuter du code sur Colab avec vos identifiants Google.
- Les GPU consomment des unités de calcul : pensez à libérer les runtimes.

---

## Licence

[GPL-3.0-or-later](LICENSE). Une partie du client Colab est adaptée de
[google-colab-cli](https://github.com/googlecolab/google-colab-cli) (Apache-2.0, © Google LLC) :
voir [NOTICE](NOTICE). Projet non affilié à Google.

### Principaux composants tiers

| Bibliothèque · sources | Licence · texte | Utilisation / périmètre |
| --- | --- | --- |
| [google-colab-cli](https://github.com/googlecolab/google-colab-cli) | Apache-2.0 · [NOTICE](NOTICE) | Adaptation du client Colab |
| [React](https://github.com/facebook/react) | MIT · [texte](https://github.com/facebook/react/blob/main/LICENSE) | Interface de l’application |
| [FastAPI](https://github.com/fastapi/fastapi) | MIT · [texte](https://github.com/fastapi/fastapi/blob/master/LICENSE) | Serveur HTTP local |
| [CyDoc 0.2.0](https://github.com/MrMybal/CyDoc/tree/9837f815cdaa67e3206f68e15d04f4700f040dbf) | MIT · [texte local](Documentation/DocData/notices/CyDoc-MIT.txt) | Lecteur documentaire, module graph uniquement |
| [marked](https://github.com/markedjs/marked), [PrismJS](https://github.com/PrismJS/prism), [esbuild](https://github.com/evanw/esbuild) | MIT · [marked](Documentation/DocData/notices/marked-MIT.txt), [PrismJS](Documentation/DocData/notices/PrismJS-MIT.txt), [esbuild](Documentation/DocData/notices/esbuild-MIT.txt) | Génération de la documentation ; esbuild intervient aussi dans la chaîne frontend |

Cet index des principaux composants ne remplace pas leurs notices complètes.
Conservez les textes de licence livrés avec la distribution.

## Aide et références

- [Manuel](Documentation/Documentation.html#/fr/overview) · [Dépannage](Documentation/Documentation.html#/fr/troubleshooting).
- [Guide CyEIP](docs/CYEIP.fr.md) · [Distribution CyInstaller](docs/CYINSTALLER.fr.md).
- [Dépôt](https://github.com/MrMybal/CyColabConnect) · [Signaler un problème](https://github.com/MrMybal/CyColabConnect/issues).

<details>
<summary>AI Usage</summary>

[Guide séparé pour les agents](Documentation/DocAI.md) : sources du manuel,
contrats d’intégration et consignes de génération.

</details>
