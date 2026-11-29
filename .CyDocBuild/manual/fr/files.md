---
id: files
title: Transférer des fichiers et utiliser Google Drive
description: Envoyer des données locales à Colab, vérifier les transferts et conserver les sorties distantes.
section: Travail quotidien
parent: notebooks
order: 30
sourceRevision: 2
previous: notebooks
next: runtimes
---

## Tutoriel : lire un CSV local sur Colab {#tutorial}

Objectif : envoyer un petit CSV depuis votre ordinateur et afficher ses lignes dans un notebook. Réalisez d’abord le [premier notebook](doc:quickstart). Enregistrez un fichier local nommé `data.csv` avec ce contenu :

```text
name,value
sample,42
```

```steps
{"items":[{"title":"Choisir la destination","body":"Sélectionnez votre notebook connecté. Ouvrez **Fichiers** et placez-vous dans `content`, qui correspond à `/content` en Python.","result":"Le panneau de fichiers indique le runtime sélectionné et le dossier courant."},{"title":"Envoyer data.csv","body":"Glissez le fichier local dans le panneau ou cliquez sur **Envoyer des fichiers** pour le sélectionner.","result":"Le transfert atteint un état final réussi et `data.csv` apparaît dans le dossier.","troubleshooting":"Consultez **Envois** ou **Transferts** pour lire les octets confirmés et l’erreur éventuelle. Voir les [problèmes de transfert](doc:troubleshooting#transfers)."},{"title":"Lire le fichier en Python","body":"Exécutez l’exemple Python ci-dessous dans une cellule de code.","result":"La sortie contient `['name', 'value']` et `['sample', '42']`."},{"title":"Conserver vos résultats","body":"Téléchargez les sorties créées avec l’action du panneau de fichiers. Libérez le runtime après avoir vérifié les fichiers téléchargés.","result":"Vos résultats existent sur votre ordinateur indépendamment de la VM Colab."}]}
```

```python
import csv
with open("/content/data.csv", newline="", encoding="utf-8") as data:
    print(list(csv.reader(data)))
```

## Comprendre les chemins et l’état des transferts {#paths}

| Utilisation du chemin | Exemple | Signification |
| --- | --- | --- |
| Python ou terminal sur Colab | `/content/data.csv` | Chemin absolu sur la VM |
| API de fichiers ColabConnect, MCP ou CyEIP | `content/data.csv` | Chemin relatif à la racine des fichiers Jupyter |
| `local_path` de MCP | Chemin absolu sur l’ordinateur du serveur | Fichier lu ou écrit par ColabConnect, pas par l’hôte d’un agent distant |

Les gros envois utilisent des blocs de 4 Mio. **Envois**, dans le panneau de fichiers, et **Transferts** affichent la progression, les octets confirmés et les erreurs. Le journal des envois reste disponible pendant la session de l’application. La sélection d’un fichier ou une barre partiellement remplie ne prouve pas la réussite : vérifiez l’état final et le dossier distant.

## Demander un fichier depuis une cellule Python {#python-upload}

Cette demande propre à l’application affiche un sélecteur au-dessus du notebook et attend votre réponse :

```python
from google.colab import _message

upload = _message.blocking_request(
    "colabconnect_upload", {"directory": "content"}, timeout_sec=3600
)
print(upload)
```

Choisissez les fichiers ou annulez dans l’application. La cellule reprend avec `files`, `errors` et `cancelled`. Vérifiez les trois champs avant de traiter les fichiers envoyés. Il s’agit du protocole d’envoi ColabConnect : utilisez cet exemple sans supposer que tous les sélecteurs web sont pris en charge.

## Monter Google Drive {#drive}

```python
from google.colab import drive
drive.mount("/content/drive")
```

Dans le bandeau **Google Drive** au-dessus du notebook, choisissez **Ouvrir la fenêtre Google** et autorisez le même compte que celui de ColabConnect. Google peut afficher le nom **Google Drive for desktop** pour cette autorisation. Lorsque Google affiche **Please close this tab**, fermez cette fenêtre : ColabConnect transmet alors l’autorisation à la VM. Vous pouvez aussi cliquer sur **J’ai autorisé · Vérifier**, notamment si le navigateur ne signale pas la fermeture de la fenêtre.

Attendez la fin de la cellule : **Mounted at /content/drive** confirme le montage. Le chemin `/content/drive/MyDrive` doit ensuite être accessible dans le runtime. La page Google confirme le consentement, puis le montage s’effectue dans Colab ; le montage ne copie pas votre Drive entier en local. Vérifiez le chemin avant d’y écrire vos résultats. Le [dépannage Drive](doc:troubleshooting#drive) couvre annulation, expiration et refus de transmission.
