---
id: overview
title: Découvrir CyColabConnect
description: Comprendre ce qui reste sur votre ordinateur, ce qui tourne sur Colab et par où commencer.
section: Pour commencer
order: 0
sourceRevision: 3
previous:
next: quickstart
---

CyColabConnect est une application locale pour créer, configurer et exécuter des notebooks sur Google Colab. Utilisez son interface dans le navigateur, connectez un agent IA en MCP ou appelez Colab depuis votre application avec le pont CyEIP. Ces trois accès partagent les mêmes notebooks et runtimes.

## Choisir votre point de départ {#getting-started}

| Votre objectif | Commencer ici |
| --- | --- |
| Exécuter une première cellule Python | [Premier notebook](doc:quickstart) |
| Importer un `.ipynb` et réutiliser des cellules | [Travailler avec les notebooks](doc:notebooks) |
| Traiter un fichier local | [Transférer un fichier et le lire](doc:files#tutorial) |
| Choisir un GPU et comprendre les courbes de ressources | [Runtimes et ressources](doc:runtimes) |
| Connecter un agent | [Connexion MCP](doc:mcp) |
| Intégrer une application C++ | [Guide CyEIP](doc:cyeip) |
| Résoudre une erreur | [Dépannage](doc:troubleshooting) |

## Votre ordinateur et le runtime Colab {#architecture}

Le serveur de l’application, les notebooks et les réglages sont locaux. Python, les commandes shell, les paquets installés et les fichiers de travail se trouvent sur une VM Colab distante. Fermer un onglet du navigateur ne libère pas cette VM.

```diagram
{"type":"flow","title":"Des commandes locales à l’exécution distante","description":"Le navigateur, l’agent MCP et l’application CyEIP utilisent le serveur local. Celui-ci enregistre les notebooks sur votre ordinateur et transmet les exécutions à Colab.","nodes":[{"id":"browser","label":"Navigateur","x":0,"y":0},{"id":"agent","label":"Agent MCP","x":0,"y":130},{"id":"client","label":"Application CyEIP","x":0,"y":260},{"id":"server","label":"Serveur local · 127.0.0.1:8420","x":280,"y":130},{"id":"notebooks","label":"Fichiers .ipynb locaux","x":580,"y":0},{"id":"runtime","label":"VM Colab · Python et fichiers","x":580,"y":260}],"edges":[{"from":"browser","to":"server"},{"from":"agent","to":"server"},{"from":"client","to":"server"},{"from":"server","to":"notebooks","label":"Enregistrer"},{"from":"server","to":"runtime","label":"Exécuter / transférer"}]}
```

Les notebooks locaux se trouvent par défaut dans `~/.colabconnect/notebooks`. Les fichiers du runtime, tels que `/content/data.csv`, sont temporaires : téléchargez vos résultats avant d’arrêter ou de perdre la VM. [Stockage et configuration](doc:configuration#storage) précise ce qu’il faut sauvegarder.

## Se repérer dans l’interface {#navigation}

La barre de gauche liste les **Notebooks** et les **Runtimes Colab**. Le centre affiche le notebook ou la VM sélectionnée. Le panneau de droite propose **Fichiers**, **Ressources**, **Agent MCP**, **Journal** et **Transferts**.

Ouvrez **Aide** ou appuyez sur **F1** pour lire le sujet associé au panneau courant. Dans ce manuel, utilisez l’arbre des pages, le sommaire ou **Ctrl+K** pour rechercher. Passez du français à l’anglais sans changer de sujet. Les schémas proposent un agrandissement et une alternative textuelle ; le graphe des runtimes possède aussi une vue textuelle.

## Disponibilité et limites {#limits}

Les paquets autonomes ciblent Windows x64 et Linux x64 (Ubuntu 24.04 / glibc 2.39 ou ultérieure). Les deux proposent un installateur et une édition portable autonome. Un lanceur depuis les sources est également fourni pour macOS. Un compte Google connecté et internet sont nécessaires pour exécuter du code sur Colab ; la lecture de ce manuel exporté ne les nécessite pas. Linux propose aussi un paquet `.deb`. Les releases utilisent GitHub par HTTPS et des empreintes SHA-256, sans signature éditeur.

La disponibilité des accélérateurs, les quotas et le coût en unités de calcul dépendent de votre compte Google et de la capacité de Colab. ColabConnect utilise les endpoints non officiels également employés par `google-colab-cli` ; leur évolution peut interrompre l’accès. Le serveur local refuse les origines web externes. Ne connectez que des clients auxquels vous confiez l’exécution de code avec votre compte.

CyColabConnect est sous GPL-3.0-or-later. La licence MIT de CyDoc concerne le lecteur documentaire, pas l’application. Les textes complets accompagnent l’application et figurent dans le dossier `DocData/notices` du manuel.
