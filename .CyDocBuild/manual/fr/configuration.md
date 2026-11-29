---
id: configuration
title: Réglages, stockage et sauvegardes
description: Retrouver notebooks et réglages, changer de port et préparer une sauvegarde utile.
section: Référence
order: 90
sourceRevision: 2
previous: updates
next: troubleshooting
---

## Ce qui persiste et ce qu’il faut sauvegarder {#storage}

| Emplacement | Contenu | Conseil de sauvegarde |
| --- | --- | --- |
| `~/.colabconnect/notebooks` | `.ipynb` locaux, configuration et sorties enregistrées | Sauvegardez régulièrement ; incluez les dossiers de notebooks externes |
| `~/.colabconnect/settings.json` | Réglages globaux, dont le délai d’inactivité | À inclure avec les données applicatives |
| `~/.colabconnect/cell-library.json` | Cellules personnelles réutilisables | À inclure avec les données applicatives |
| Trousseau système | Jeton d’authentification Google | Reconnectez-vous après un changement d’ordinateur |
| `~/.colabconnect/cyeip-token` | Secret local du pont, sauf surcharge | Gardez-le privé ; reconnectez les clients autorisés après modification |
| VM Colab `/content` | Données distantes, paquets installés et fichiers produits | Téléchargez les résultats ; la libération de la VM ne conserve pas ces fichiers |

Fermez l’application avant de copier son dossier de données. Sauvegardez `~/.colabconnect` et tout emplacement personnalisé de notebooks dans une destination distincte, puis vérifiez la copie. Une migration par setup conserve les données existantes mais ne remplace pas une sauvegarde.

Dans une édition portable gérée, remplacez `~/.colabconnect` dans le tableau ci-dessus par le dossier `UserData/config` de la copie, sauf surcharge explicite. Sauvegardez ou déplacez le dossier portable entier.

## Variables d’environnement {#environment}

Définissez ces variables avant de lancer le serveur. `COLABCONNECT_HOME` désigne ci-dessous le dossier des données de l’application.

| Variable | Défaut / rôle |
| --- | --- |
| `COLABCONNECT_PORT` | `8420` ; change ensemble les ports web, MCP et CyEIP |
| `COLABCONNECT_HOME` | `~/.colabconnect` ; notebooks, états des runtimes et réglages ; le jeton Google est dans le trousseau système |
| `COLABCONNECT_NOTEBOOKS` | `$COLABCONNECT_HOME/notebooks` ; stockage séparé des notebooks |
| `COLABCONNECT_CELL_TIMEOUT` | `3600` secondes ; plafond d’exécution par cellule |
| `COLABCONNECT_CYEIP_TOKEN` | Secret facultatif du pont, d’au moins 24 caractères ; sinon généré dans `$COLABCONNECT_HOME/cyeip-token` |

Gardez le service sur l’interface de boucle locale : ses contrôles d’origine et ses contrats clients supposent un accès local.

## Utiliser un autre port {#port}

Si le port 8420 est occupé, lancez depuis les sources :

```bash
uv run colabconnect serve --port 8421
```

Dans une installation autonome, utilisez `CyColabConnect-cli.exe serve --port 8421`. Ouvrez ensuite `http://127.0.0.1:8421` et adaptez les clients MCP/CyEIP au même port. Le proxy stdio nécessite `mcp-stdio --url http://127.0.0.1:8421/mcp`.

## Réglages globaux et réglages du notebook {#settings}

**Paramètres** règle l’arrêt automatique et les mises à jour et indique le point d’accès CyEIP et l’emplacement de son jeton. La **Configuration du runtime** de chaque notebook règle son matériel, ses paquets, son environnement et son setup. Modifier un notebook ne configure pas les autres. Voir le [setup d’un notebook](doc:notebooks#setup) et les [mises à jour](doc:updates).
