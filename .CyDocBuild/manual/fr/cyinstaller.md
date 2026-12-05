---
id: cyinstaller
title: Installation et distribution CyInstaller
description: Construire les distributions en mode GitHub, migrer les données et vérifier les mises à jour installées et portables.
section: Installation et mises à jour
parent: updates
order: 80
sourceRevision: 5
previous: updates
next: configuration
---

Le manifeste `.cyinstaller/cyinstaller.json` conserve l’identité permanente `mrmybal.cycolabconnect` et le dépôt public de distribution `MrMybal/CyColabConnect`. La version 0.4.0 déclare explicitement `"signing": {"mode": "github"}`. CyInstaller consulte les releases par HTTPS et vérifie leurs empreintes SHA-256. Ce mode ne fournit pas de signature cryptographique de l’éditeur ; le contrôle du dépôt permet aussi de remplacer les empreintes publiées.

Windows x64 et Linux x64 (Ubuntu 24.04 / glibc 2.39+) disposent de binaires natifs, d’installateurs hors ligne et d’archives portables complètes. Linux propose également un paquet Debian. Les lanceurs depuis les sources restent disponibles pour macOS.

## Choisir le dossier d’installation {#installation-folder}

Le setup Windows propose `%LOCALAPPDATA%/Programs/CyColabConnect` ; le `.run` Linux propose `~/.local/opt/CyColabConnect`. Le dossier final porte le vrai nom du produit, sans suffixe d’installateur. Les deux permettent de choisir une autre destination accessible en écriture avec les droits nécessaires. Program Files n’est pas imposé. Le paquet Debian utilise son emplacement fixe géré par le paquet, `/opt/mrmybal.cycolabconnect` ; choisissez le `.run` ou le portable pour personnaliser le dossier du programme.

Changer cette valeur par défaut ne déplace pas une installation existante : les mises à jour gardent son emplacement enregistré. Ne renommez pas les dossiers installés et ne modifiez pas les reçus ou le registre. Pour déplacer une installation, sauvegardez les données, fermez l’application, utilisez son propre désinstalleur en conservant `config,data`, puis réinstallez dans un dossier disponible. Si la cible est occupée, terminez d’abord la désinstallation ou migration prise en charge ; n’ajoutez pas de suffixe pour contourner le refus. Le déplacement d’une copie portable complète reste une opération distincte prise en charge.

## Construire une release en mode GitHub {#construire-une-release-signee}

Téléchargez l’archive du moteur CyInstaller pour votre plateforme depuis la release de l’application, ou depuis la release amont si vous y avez accès. Contrôlez le téléchargement avec son `SHA256SUMS.txt` publié avant extraction. `.cyinstaller/engine-lock.json` fixe la version amont et les empreintes des fichiers CLI/UI ; le paquetage vérifie ces deux fichiers avant d’exécuter le moteur. Gardez les deux exécutables correspondants ensemble.

```powershell
.\scripts\package.ps1 -Engine <CyInstaller>/cyinstall.exe
# Pour une version GitHub suivante :
# ajouter -Previous <release-GitHub-précédente>/update.json
```

Aucune clé ni workflow de signature n’est utilisé. Le script construit l’interface, la documentation et l’application native, exécute les vérifications, puis écrit les fichiers Windows dans `out/v<version>-win-x64`. Générez les fichiers Linux avec son moteur natif, puis assemblez les deux sorties :

```bash
scripts/package-linux.sh <cyinstall-linux> [update-GitHub-précédent.json]
python scripts/assemble_release.py --engine <cyinstall> --version 0.4.1 out/v0.4.1-win-x64 out/v0.4.1-linux-x64
```

`scripts/release.ps1` coordonne aussi l’assemblage ; son option explicite `-Publish` nécessite une CLI `gh` authentifiée. Publiez tous les installateurs, archives portables complètes, payloads de mise à jour, moteurs, `cyinstaller.json`, `update.json` et `SHA256SUMS.txt` générés. Une release en mode GitHub n’a pas de `update.json.sig`. Compilation et vérification s’effectuent localement ; GitHub Actions n’est pas nécessaire.

## Migrer une archive existante {#migrer-une-archive-existante}

1. Fermez l’ancienne application, ses exécutions, transferts et terminaux.
2. Sauvegardez `~/.colabconnect` et les dossiers de notebooks externes à un autre emplacement, puis vérifiez la copie.
3. Lancez le setup hors ligne officiel téléchargé depuis la release de l’application. Pour une archive non gérée, choisissez un dossier vide distinct ; une première installation refuse une destination occupée.
4. Lancez la nouvelle application et vérifiez notebooks, réglages et connexion Google avant de retirer l’ancienne copie du programme.

Le dossier de données par défaut et les surcharges `COLABCONNECT_HOME` / `COLABCONNECT_NOTEBOOKS` restent inchangés. Un clone des sources utilise `git pull` et désactive les recherches automatiques. Ne fabriquez jamais de reçu d’installation. La désinstallation normale conserve les données ; pour nettoyer complètement le programme en gardant notebooks et réglages, utilisez `uninstall --clean --keep config,data` de CyInstaller et conservez une sauvegarde distincte.

## Migrer une préversion Ed25519 {#verification-migration}

Les préversions locales 0.3.x ont adopté Ed25519. Leur updater normal doit refuser le catalogue 0.4.0 en mode GitHub sans signature. C’est une règle de confiance voulue, et non une absence de mise à jour ou une panne réseau. Une installation sous autorité racine a la même restriction. La version 0.4.0 établit une nouvelle installation en mode GitHub ; elle ne réinitialise pas la politique d’une installation existante.

Après enregistrement et sauvegarde des données, fermez l’ancienne copie et utilisez son propre désinstalleur CyInstaller pour retirer le programme en conservant `config,data`. Installez ensuite 0.4.0 depuis le setup hors ligne officiel. Vous pouvez réutiliser le dossier du programme devenu vide. L’emplacement inchangé `~/.colabconnect` conserve notebooks et réglages. Gardez l’ancien installateur jusqu’à la vérification de la nouvelle copie. Ne supprimez pas les fichiers de confiance et ne copiez pas un nouveau reçu dans l’ancienne installation pour contourner sa politique.

## Migrer une copie portable signée {#portable-migration}

Fermez l’ancienne copie portable et sauvegardez son dossier complet. Extrayez le nouveau `*-portable.zip` dans un dossier vide, puis copiez le contenu de l’ancien `UserData` dans la nouvelle copie. Transférez les données applicatives uniquement : gardez le `_cyinstall`, le reçu et le lanceur de mise à jour de la nouvelle archive. Conservez l’ancienne copie pour la récupération. Un changement de chemin absolu ou d’ordinateur peut nécessiter une reconnexion Google.

Une copie déjà en mode GitHub se met ensuite à jour directement par son propre moteur `_cyinstall` ou son lanceur `CyInstallerUpdate` embarqué. Gardez `UserData/config` pour sa configuration et ses données ; le manifeste préserve le dossier `UserData` entier. Déplacez toujours le dossier portable complet.

## Cycle de vie {#cycle-de-vie}

Au démarrage géré, l’application appelle `startup` de son moteur local, puis `confirm` après initialisation. Le code 103 ouvre le relais de retour arrière. **Paramètres → Mises à jour → Ouvrir CyInstaller** transmet le vrai PID, `--wait-pid`, `--relaunch` et le port courant. CyInstaller ajoute `--cy-updated-from` à la relance. **Plus tard** laisse l’application ouverte.

Le moteur choisit et vérifie la mise à jour, remplace les fichiers et conserve l’état de retour arrière. L’application enregistre les cellules et refuse la fermeture pendant le travail actif. Windows reçoit `WM_CLOSE` ; Linux reçoit SIGTERM. Après l’enregistrement, les vérifications périodiques s’arrêtent et la fermeture des connexions réseau restantes est limitée dans le temps. Actualisez l’onglet du navigateur après relance. Les recherches automatiques utilisent `check --auto` ; le bouton **Vérifier** omet `--auto`.

## Vérifications avant distribution {#verifications-avant-distribution}

Testez les vrais setups et archives portables, le refus d’une empreinte altérée, une mise à jour GitHub vers une version supérieure, la relance, la confirmation de démarrage, le retour arrière, les notebooks enregistrés et les réglages conservés. Testez deux copies portables indépendantes à côté d’une installation, y compris mise à jour et retour arrière après déplacement. Testez également le refus d’une mise à jour ordinaire du mode signé vers GitHub et la réinstallation explicite. Gardez les rapports privés hors des fichiers de release.

## Formats Linux et paquetage portable {#linux-packaging}

Le setup `.run` permet une installation utilisateur. Le `.deb` installe le paquet `cycolabconnect` dans `/opt/mrmybal.cycolabconnect` :

```bash
sudo apt install ./CyColabConnect-0.4.1-linux-x64.deb
/opt/mrmybal.cycolabconnect/CyColabConnect
```

Aucun dépôt APT éditeur n’est configuré. Les mises à jour Debian passent toujours par le moteur CyInstaller local de l’application : il télécharge et vérifie le `.deb` GitHub, puis confie ce fichier local à APT avec les droits administrateur nécessaires. Les recherches et téléchargements utilisent le cache utilisateur. Gardez le format installé lors des mises à jour ; passer de `.run` à `.deb` nécessite une réinstallation explicite.

Les deux formats utilisent par défaut le `~/.colabconnect` de l’utilisateur qui lance l’application. Le reçu machine du paquet ne redirige pas les données utilisateur dans `/opt`. Les archives portables utilisent `UserData/config`. Les sorties par plateforme sont dans `out/v<version>-win-x64` et `out/v<version>-linux-x64` ; l’assemblage écrit la release commune `out/v<version>`.
