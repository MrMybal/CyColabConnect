---
id: updates
title: Mettre à jour et migrer une ancienne copie
description: Utiliser CyInstaller, terminer le travail actif et choisir le bon parcours de migration.
section: Installation et mises à jour
order: 70
sourceRevision: 2
previous: cyeip
next: configuration
---

## Mettre à jour une installation gérée {#managed}

Dans **Paramètres → Mises à jour**, cliquez sur **Vérifier**, puis sur **Ouvrir CyInstaller**. Une installation gérée délègue les recherches, vérifications HTTPS/SHA-256, téléchargements, remplacements, relances et retours arrière à son moteur CyInstaller installé. Les recherches automatiques suivent l’intervalle de 6 heures du moteur.

```steps
{"items":[{"title":"Conserver votre travail","body":"Terminez les exécutions et transferts, téléchargez les fichiers utiles de la VM et fermez les terminaux.","result":"Aucune opération active n’empêche la fermeture de l’application."},{"title":"Choisir dans CyInstaller","body":"Ouvrez CyInstaller et examinez la version proposée. Acceptez lorsque vous êtes prêt ou choisissez **Plus tard** pour continuer à travailler.","result":"Le report laisse ColabConnect ouvert. L’acceptation demande une fermeture normale et enregistre les cellules en attente.","troubleshooting":"Une opération active ou un échec d’enregistrement annule la fermeture. Résolvez le problème et réessayez ; voir les [problèmes de mise à jour](doc:troubleshooting#updates)."},{"title":"Reprendre","body":"Après la relance, actualisez l’onglet du navigateur de l’application et vérifiez vos notebooks et réglages.","result":"L’interface indique la version en cours et vos données existantes."}]}
```

Une copie portable utilise son propre moteur et préserve `UserData` ; déplacez son dossier entier. Une installation `.deb` conserve son format Debian et laisse CyInstaller fournir un paquet GitHub vérifié à APT.

## Clone des sources ou ancienne archive {#migration}

Un clone Git désactive les recherches automatiques ; mettez les sources à jour avec `git pull`, reconstruisez l’interface et redémarrez. Préservez vos modifications locales lors de la mise à jour d’un dépôt de travail.

Une ancienne archive ou une installation privée de reçu ou de moteur nécessite le setup officiel. Sauvegardez les données, installez dans un dossier vide distinct, puis vérifiez notebooks et connexion Google avant de retirer l’ancienne copie du programme. Suivez le [guide complet de migration](doc:cyinstaller#migrer-une-archive-existante).

Les préversions locales signées 0.3.x nécessitent une réinstallation explicite avant d’adopter le mode GitHub. Leur updater refuse volontairement cette baisse de confiance. Suivez la [migration Ed25519](doc:cyinstaller#verification-migration) ou [portable](doc:cyinstaller#portable-migration) ; ne réinitialisez pas les reçus.

## Distribution privée et récupération {#recovery}

Les mises à jour en ligne nécessitent des fichiers de release accessibles publiquement. CyInstaller n’utilise pas le jeton GitHub de l’utilisateur. Pour une distribution privée, utilisez un setup hors ligne obtenu par un canal de confiance. Le mode GitHub n’a pas de signature éditeur. Le dépôt de distribution de l’application est public ; aucun jeton GitHub n’est embarqué.

Conservez le setup précédent et une sauvegarde indépendante des données. Une erreur de recherche signifie que la vérification a échoué ; elle ne signifie pas que l’installation est à jour. Le [guide de distribution](doc:cyinstaller) précise les modes de vérification, le cycle de vie et les vérifications de récupération destinées aux éditeurs.
