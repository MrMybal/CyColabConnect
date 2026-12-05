---
id: quickstart
title: Exécuter votre premier notebook
description: Installer ou lancer l’application, se connecter et vérifier une petite exécution CPU.
section: Pour commencer
parent: overview
order: 10
sourceRevision: 6
previous: overview
next: notebooks
---

## Objectif et prérequis {#prerequisites}

Exécutez `print(2 + 2)` sur un runtime CPU Colab et obtenez `4` sous la cellule. Vous avez besoin d’internet et d’un compte Google ayant accès à Colab. Un CPU suffit ; ce tutoriel ne nécessite pas de GPU.

## Lancer l’application {#installation}

Pour l’édition autonome Windows x64, utilisez le setup hors ligne CyInstaller officiel depuis la release GitHub de l’application, puis lancez **CyColabConnect** depuis le menu Démarrer. Python et les dépendances sont inclus. Pour migrer une ancienne archive, choisissez un dossier vide distinct et conservez une sauvegarde de vos données. Voir la [migration](doc:cyinstaller#migrer-une-archive-existante).

Depuis les sources, installez [uv](https://docs.astral.sh/uv/) et Node.js 22.12+ (requis par la chaîne Vite actuelle), puis lancez `ColabConnect.bat` sous Windows ou `./colabconnect.sh` sous Linux/macOS. Pour un lancement manuel :

```bash
cd frontend
npm ci
npm run build
cd ../backend
uv run colabconnect serve
```

Ouvrez [127.0.0.1:8420](http://127.0.0.1:8420) si le navigateur ne s’ouvre pas automatiquement. Le serveur de l’application doit rester lancé pendant l’utilisation des notebooks ou de MCP.

## Retrouver l’interface et quitter sous Windows {#windows-tray}

L’icône orange **CyColabConnect** près de l’horloge indique que l’application tourne. Windows peut la ranger dans les icônes masquées : ouvrez la flèche **^**, puis faites glisser l’icône près de l’horloge pour la garder visible. Son infobulle affiche la version et l’état d’exécution.

Cliquez sur l’icône pour rouvrir l’interface. Son menu, accessible par clic droit ou au clavier, propose **Ouvrir CyColabConnect** et **Quitter**. Fermer l’onglet du navigateur laisse le serveur local actif pour les notebooks, MCP et CyEIP.

Pour arrêter l’application, terminez les exécutions et transferts, fermez les terminaux, puis choisissez **Quitter**. Les onglets ouverts doivent confirmer l’enregistrement des cellules. Si une opération ou un enregistrement empêche la fermeture, l’application reste active et affiche le motif dans l’interface et une notification Windows, si celles-ci sont autorisées. Corrigez le problème puis réessayez.

Une fois l’enregistrement confirmé, le tray indique **Fermeture en cours…** et ses commandes sont désactivées. Les vérifications périodiques s’arrêtent ; les connexions réseau restantes disposent de cinq secondes pour se terminer avant leur annulation. Réussite : le processus et l’icône disparaissent, et l’interface locale ne répond plus. Quitter l’application ne remplace pas la commande **Arrêter ce runtime** : libérez auparavant les VM Colab dont vous n’avez plus besoin.

Depuis un terminal Linux/macOS, utilisez **Ctrl+C** après avoir enregistré le travail et arrêté les opérations actives. Aucune icône Windows n’est ajoutée sur ces plateformes.

## Installateur Linux et éditions portables {#linux-portable}

Sous Linux x64 avec glibc 2.39 ou ultérieure (compilation sur Ubuntu 24.04), rendez le `*-linux-x64-setup.run` téléchargé exécutable avec `chmod +x`, puis lancez-le. Pour une installation utilisateur silencieuse : `./CyColabConnect-0.4.1-linux-x64-setup.run --silent --dir "$HOME/.local/opt/CyColabConnect"`. Lancez `CyColabConnect` depuis le dossier installé ou le menu des applications. L’installateur graphique nécessite un bureau X11/Wayland ; l’installation silencieuse et l’application web peuvent fonctionner sans bureau.

Pour un paquet système Debian/Ubuntu, lancez `sudo apt install ./CyColabConnect-0.4.1-linux-x64.deb`, puis `/opt/mrmybal.cycolabconnect/CyColabConnect`. Aucun dépôt APT éditeur n’est ajouté. L’updater `.deb` télécharge un paquet GitHub vérifié et appelle APT ; voir les [formats Linux](doc:cyinstaller#linux-packaging). Les préversions signées 0.3.x nécessitent d’abord la [migration de confiance explicite](doc:cyinstaller#verification-migration).

Pour une copie portable sur l’une des deux plateformes, extrayez le `*-portable.zip` entier dans un dossier accessible en écriture et lancez `CyColabConnect.exe` (Windows) ou `CyColabConnect` (Linux). Sous Linux, préservez les droits d’exécution à l’extraction ; `unzip` le fait. Déplacez le dossier entier. Réglages, notebooks et jeton du pont utilisent par défaut `UserData/config` dans cette copie ; le moteur `_cyinstall` et le lanceur `CyInstallerUpdate` restent avec elle. Aucune installation de Python, uv ou Node.js n’est nécessaire.

Une copie portable n’importe pas automatiquement `~/.colabconnect`. Pour migrer, fermez les deux copies, sauvegardez les données existantes et copiez les notebooks/réglages choisis dans le dossier portable. Les surcharges explicites `COLABCONNECT_HOME` et `COLABCONNECT_NOTEBOOKS` restent prioritaires. L’authentification Google continue d’utiliser le trousseau du système lorsqu’il est disponible ; déplacer la copie vers un autre ordinateur peut nécessiter une reconnexion.

## Se connecter et exécuter {#first-run}

```steps
{"items":[{"title":"Se connecter à Google","body":"Cliquez sur **Se connecter avec Google**. Autorisez l’accès sur la page Google, collez le code affiché dans ColabConnect et cliquez sur **Valider**.","result":"La barre des notebooks remplace l’écran de connexion.","troubleshooting":"Rouvrez la page Google pour obtenir un code récent. Vous pouvez aussi déplier la rubrique gcloud et suivre la commande affichée. Voir les [problèmes de connexion](doc:troubleshooting#authentication)."},{"title":"Créer un notebook CPU","body":"Dans **Notebooks**, choisissez **Nouveau notebook**, donnez-lui un nom, gardez **CPU**, puis cliquez sur **Créer**.","result":"Le notebook apparaît dans la barre latérale et s’ouvre au centre."},{"title":"Exécuter une petite cellule","body":"Ajoutez une cellule de code, saisissez `print(2 + 2)` et utilisez son bouton d’exécution. La première exécution alloue le runtime et applique automatiquement le setup.","result":"L’état devient prêt et `4` apparaît sous la cellule.","troubleshooting":"Lisez les erreurs d’allocation ou de setup dans **Journal**. Voir les [problèmes de runtime et de setup](doc:troubleshooting#runtime)."},{"title":"Libérer la VM","body":"Après vérification du résultat, utilisez la commande de déconnexion du notebook ou **Arrêter ce runtime** dans la barre latérale. Téléchargez auparavant les fichiers distants à conserver.","result":"Le runtime disparaît de la liste active. Le notebook local et ses sorties enregistrées restent disponibles."}]}
```

## Continuer avec votre travail {#continue}

[Importez un notebook ou réutilisez une cellule](doc:notebooks), puis [transférez un CSV pour le lire](doc:files#tutorial). Configurez GPU, paquets pip et setup selon les besoins de votre tâche. Le notebook est persistant ; ses variables et fichiers distants ne le sont pas.
