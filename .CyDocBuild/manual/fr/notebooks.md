---
id: notebooks
title: Travailler avec les notebooks
description: Importer des notebooks, modifier les cellules, réutiliser du code et préparer un runtime reproductible.
section: Travail quotidien
order: 20
sourceRevision: 1
previous: quickstart
next: files#tutorial
---

## Créer, importer et exporter {#notebook-files}

Utilisez **Nouveau notebook** ou **Importer un .ipynb** dans la barre de gauche. Les notebooks sont des fichiers `.ipynb` locaux ; l’export télécharge une copie utilisable dans un autre éditeur de notebooks. Le renommage change l’identifiant du notebook : actualisez les identifiants employés par vos clients externes après un renommage.

La suppression d’un notebook demande confirmation et arrête son runtime rattaché. Exportez les résultats utiles et téléchargez les fichiers distants avant de le supprimer.

## Modifier et exécuter les cellules {#cells}

Ajoutez des cellules de code ou de Markdown depuis la barre d’outils du notebook. Les modifications sont enregistrées automatiquement. Exécutez une cellule avec sa commande dédiée ou lancez le notebook entier. Le code tourne sur Colab ; le Markdown est rendu dans l’interface. Les sorties arrivent progressivement : texte, images, HTML, tableaux et erreurs Python.

Utilisez l’interruption pour arrêter un calcul en cours. Le redémarrage du kernel efface les variables Python et réapplique le setup configuré. Il diffère de la libération de la VM, qui supprime également les fichiers du runtime. Si une exécution échoue, lisez la dernière erreur et le [Journal](doc:troubleshooting#logs) avant de relancer le même code.

## Réutiliser des cellules {#library}

Ouvrez **Bibliothèque de cellules** depuis la barre d’outils du notebook. Recherchez un exemple ou une cellule personnelle, puis cliquez sur **Insérer dans le notebook**. L’insertion crée une copie : sa modification ne change pas l’entrée de bibliothèque. Utilisez **Dupliquer** pour adapter un exemple ou **Nouvelle cellule** pour conserver votre code ou votre Markdown. Les entrées personnelles sont enregistrées sur le disque local.

## Configurer un runtime reproductible {#setup}

Ouvrez la **Configuration du runtime** du notebook. Choisissez l’accélérateur, High-RAM, les paquets pip, les variables d’environnement et le code de setup. L’ordre au démarrage est : environnement, installation pip, puis setup ; il s’applique à la connexion ou au redémarrage du kernel. Un changement d’accélérateur nécessite de reconnecter le notebook.

Pour un petit exemple reproductible, ajoutez `pandas` à la liste pip et placez ceci dans le setup :

```python
import pandas as pd
print("pandas", pd.__version__)
```

Après connexion, exécutez `print(pd.__version__)` dans une cellule du notebook pour vérifier la version installée. Fixez les versions des paquets lorsque votre projet exige de la reproductibilité. Voir le [choix du runtime](doc:runtimes#choose).

```callout
{"type":"warning","title":"Un notebook partagé contient sa configuration","body":"Les valeurs d’environnement et le code de setup sont stockés en clair dans le `.ipynb`. Retirez les identifiants secrets avant d’exporter ou de partager un notebook."}
```

## Utiliser le terminal {#terminal}

Ouvrez **Terminal** sur un notebook connecté pour obtenir une session Bash interactive dans `/content`. Elle s’exécute sur la VM Colab, pas sur votre ordinateur. Fermez les sessions terminées : un terminal ouvert empêche l’arrêt automatique de considérer un runtime géré comme inactif.
