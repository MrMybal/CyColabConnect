---
id: troubleshooting
title: Résoudre un problème
description: Partir d’un symptôme, effectuer une vérification ciblée et reconnaître une récupération réussie.
section: Aide
order: 100
sourceRevision: 4
previous: configuration
next:
---

## L’application ne s’ouvre pas {#launch}

Vérifiez que le serveur tourne et ouvrez `http://127.0.0.1:8420`. Si le lanceur signale un port occupé, choisissez [un autre port](doc:configuration#port) et adaptez les URL des clients. Depuis les sources, construisez l’interface et lancez le backend selon les [instructions de lancement](doc:quickstart#installation). Réussite : l’écran de connexion ou la liste des notebooks se charge à l’adresse locale configurée.

## Je ne vois plus l’application sous Windows {#windows-tray}

Fermer le navigateur laisse le serveur actif. Cherchez l’icône orange **CyColabConnect** près de l’horloge, y compris sous la flèche **^** des icônes masquées. Cliquez dessus pour rouvrir l’interface ; son clic droit propose **Quitter**. Si la fermeture est refusée, terminez les opérations actives et vérifiez les erreurs d’enregistrement dans les onglets ouverts. Voir [les étapes de fermeture](doc:quickstart#windows-tray). Si vous testez une ancienne version sans icône, enregistrez votre travail avant de terminer son processus **CyColabConnect.exe** dans le Gestionnaire des tâches, puis installez la version 0.3.2 ou ultérieure.

Si l’interface ne répond plus après **Quitter** mais que le processus et le tray restent présents, utilisez la version **0.3.4 ou ultérieure** : elle limite l’attente des connexions réseau après l’enregistrement. Une fermeture acceptée affiche **Fermeture en cours…**, puis retire l’icône à la fin de l’arrêt.

## La connexion Google échoue {#authentication}

Relancez **Se connecter avec Google**, autorisez le bon compte et collez le code tout juste affiché. Avec ADC, suivez la commande présentée à l’écran et choisissez **Utiliser les identifiants gcloud**. Ne collez ni mot de passe ni jeton Google dans les réglages MCP ou CyEIP. Réussite : les notebooks deviennent visibles et `colab_status` indique l’authentification.

## L’allocation, le setup ou l’exécution échoue {#runtime}

| Symptôme | Vérification et remède | Récupération réussie |
| --- | --- | --- |
| GPU demandé indisponible | Lisez l’erreur d’allocation, vérifiez le quota et essayez CPU ou un autre accélérateur disponible | Le runtime devient prêt |
| Échecs répétés du setup | Consultez **Journal** ; corrigez paquets pip, environnement ou setup dans les réglages, puis reconnectez ou redémarrez selon le besoin | Le setup se termine avant la cellule de contrôle |
| Erreur dans une cellule Python | Lisez la trace et vérifiez paquets, imports et chemins ; essayez une cellule minimale | La cellule corrigée se termine sans erreur |
| VM récupérée ou déconnectée | Reconnectez, réappliquez le setup et renvoyez les entrées ; les notebooks locaux persistent, les anciennes variables et fichiers distants peuvent être perdus | Une petite cellule tourne sur le nouveau runtime |
| L’arrêt automatique n’arrive pas | Cherchez terminaux ouverts, exécutions ou transferts et vérifiez si la VM est externe | La VM gérée est inactive et le délai configuré peut s’appliquer |

Évitez de répéter une exécution coûteuse sans comprendre sa dernière erreur. Pour arrêter une longue cellule, commencez par l’interrompre ; libérer la VM supprime aussi ses fichiers temporaires.

## Un transfert échoue ou Python ne trouve pas le fichier {#transfers}

Vérifiez la VM et le dossier sélectionnés dans **Fichiers**. Ouvrez **Envois** ou **Transferts** et lisez l’état final, les octets confirmés et l’erreur. Utilisez `content/data.csv` dans les API de fichiers et `/content/data.csv` en Python. Un fichier partiel peut exister ; vérifiez-le ou renvoyez-le avant traitement. Réussite : le transfert se termine et l’[exemple CSV](doc:files#tutorial) lit le contenu attendu.

## Drive attend une autorisation {#drive}

Depuis le bandeau **Google Drive**, ouvrez la fenêtre Google et autorisez le compte utilisé par ColabConnect. Après **Please close this tab**, fermez cette fenêtre ou cliquez sur **J’ai autorisé · Vérifier** dans l’application. L’état **Transmission de l’autorisation au runtime Colab…** doit précéder la reprise de la cellule. Gardez l’application ouverte pendant cette étape.

Si le journal répète `drive_auth_required · waiting` toutes les trois secondes jusqu’à l’expiration malgré votre accord sur Google, utilisez la version **0.3.3 ou ultérieure** : les versions précédentes recréaient la demande au lieu de transmettre l’autorisation validée. Après une annulation ou une expiration, relancez la cellule pour obtenir une demande neuve. Un refus HTTP 400/403 nécessite de vérifier le compte choisi et les droits accordés avant de relancer. Réussite : la cellule affiche **Mounted at /content/drive** et `/content/drive/MyDrive` est accessible dans le runtime. Le montage et les transferts de fichiers sont des opérations distinctes.

## MCP ou CyEIP ne se connecte pas {#clients}

Vérifiez que ColabConnect est lancé, le port identique et Google connecté. MCP utilise HTTP `/mcp` ; stdio nécessite lui aussi le serveur actif. CyEIP utilise WebSocket `/cyeip`, l’identité `mrmybal.cycolabconnect` et son jeton local dédié, pas un jeton Google. Réussite : `colab_status` (MCP) ou `Status` (CyEIP) renvoie l’état. Consultez la [configuration MCP](doc:mcp) ou la [configuration CyEIP](doc:cyeip) pour le bon contrat.

## Une mise à jour est bloquée {#updates}

Terminez le travail actif et fermez les sessions de terminal. Si l’enregistrement d’une cellule échoue, corrigez l’erreur signalée et réessayez. Choisissez **Plus tard** pour continuer à travailler. Un clone Git utilise les mises à jour des sources ; une ancienne archive utilise le setup officiel dans un dossier vide distinct. Réussite : CyInstaller peut fermer et relancer l’application gérée, puis la page actualisée indique sa version. Voir les [mises à jour](doc:updates).

## Les courbes de ressources semblent figées {#resources}

Vérifiez **Dernière mesure**, la VM sélectionnée et l’erreur d’actualisation. Les anciennes mesures restent visibles après un échec ; les tirets ne signifient pas une consommation nulle. Cliquez sur **Actualiser**, puis inspectez la connexion et le journal si nécessaire. Réussite : l’heure de mesure avance. Voir la [lecture des courbes](doc:runtimes#resources).

## Recueillir des détails d’erreur utiles {#logs}

**Journal** affiche le contexte du notebook ou de la VM. **Journal de l’app** ouvre le journal complet, également accessible depuis l’écran de connexion. Notez l’action, l’heure approximative, la version et l’erreur exacte. Retirez les informations de compte, chemins et secrets avant de partager un rapport. Ces détails rendent un [signalement](https://github.com/MrMybal/CyColabConnect/issues) exploitable.

## Le manuel hors ligne est incomplet ou les notes disparaissent {#manual}

Gardez `Documentation.html` et le dossier `DocData` entier ensemble, puis rouvrez le HTML. Recherche, langues et schémas ont besoin de ces ressources locales. Aucun serveur n’est requis. Notes et favoris dépendent de la politique de stockage des fichiers locaux du navigateur ; exportez vos données depuis **Mon espace** avant de fermer si le lecteur les signale comme limitées à la session. Réussite : arbre des pages, deux langues et schémas se chargent sans accès réseau.
