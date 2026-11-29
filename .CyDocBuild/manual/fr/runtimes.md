---
id: runtimes
title: Gérer les runtimes et lire les courbes de ressources
description: Choisir un accélérateur, inspecter une VM et distinguer interruption, redémarrage et libération.
section: Travail quotidien
parent: notebooks
order: 40
sourceRevision: 1
previous: files
next: mcp
---

## Choisir un accélérateur {#choose}

L’interface propose CPU, GPU T4/L4/G4/A100/H100 et TPU v5e/v6e. Un accélérateur affiché représente une demande, pas une garantie : votre compte, vos quotas et la disponibilité de Colab déterminent la réussite de l’allocation. Commencez sur CPU pour vérifier un parcours avant d’allouer une machine plus coûteuse.

Les réglages du notebook choisissent l’accélérateur et High-RAM. L4, V5E1 et V6E1 imposent High-RAM dans l’interface. Reconnectez le notebook après un changement d’accélérateur ; une VM active ne change pas de matériel sur place.

## Connecter ou inspecter une VM existante {#connect}

La première exécution connecte automatiquement un runtime et applique le setup. Vous pouvez aussi le connecter explicitement ou rattacher un runtime existant libre depuis les commandes du notebook.

Sélectionnez une VM dans **Runtimes Colab** pour inspecter fichiers, ressources et journaux sans créer de notebook ni démarrer de kernel. **Créer un notebook lié à ce runtime** rattache un nouveau notebook lorsque vous souhaitez exécuter du code. **Ouvrir dans Colab** ouvre l’interface de Google pour ce runtime.

## Interrompre, redémarrer ou libérer ? {#lifecycle}

| Action | Quand l’utiliser | Ce qui est perdu |
| --- | --- | --- |
| Interrompre | Une cellule prend trop de temps | L’exécution courante s’arrête ; une partie de l’état peut déjà avoir changé |
| Redémarrer le kernel | Vous voulez une session Python propre | Variables et imports ; le setup est relancé |
| Libérer / arrêter le runtime | Le travail est terminé ou il faut une autre VM | État du kernel et fichiers temporaires de la VM |

Le graphe suivant aide à la lecture ; il ne commande pas le runtime. Suivez le lien documentaire d’un nœud pour la tâche correspondante. **Explorer le graphe** active le déplacement et le zoom ; **Échap** quitte l’exploration. Sa vue textuelle présente les mêmes nœuds et relations.

```graph
{"id":"runtime-flow","title":"Un cycle de travail du runtime","nodes":[{"id":"prepare","title":"Préparer le notebook","description":"Choisir le matériel et les paquets de démarrage avant la connexion.","x":0,"y":0,"outputs":[{"id":"next","label":"Connecter","type":"exec"}],"link":"doc:notebooks#setup"},{"id":"run","title":"Exécuter et inspecter","description":"Exécuter les cellules et vérifier les mesures de ressources de la VM courante.","x":340,"y":0,"inputs":[{"id":"in","label":"Prêt","type":"exec"}],"outputs":[{"id":"next","label":"Garder les résultats","type":"exec"}],"link":"doc:runtimes#resources"},{"id":"save","title":"Télécharger les résultats","description":"Conserver les fichiers distants utiles sur votre ordinateur avant de libérer la VM.","x":680,"y":0,"inputs":[{"id":"in","label":"Résultats","type":"exec"}],"outputs":[{"id":"next","label":"Terminer","type":"exec"}],"link":"doc:files#tutorial"},{"id":"stop","title":"Libérer la VM","description":"Arrêter le runtime pour éviter de laisser des ressources de calcul allouées.","x":1020,"y":0,"inputs":[{"id":"in","label":"Enregistré","type":"exec"}],"link":"doc:runtimes#auto-stop"}],"links":[{"from":["prepare","next"],"to":["run","in"]},{"from":["run","next"],"to":["save","in"]},{"from":["save","next"],"to":["stop","in"]}]}
```

## Lire les mesures et les courbes de ressources {#resources}

Sélectionnez le notebook ou la VM concernée, puis **Ressources**. Les barres affichent l’utilisation courante du CPU, de la RAM, du GPU, de la VRAM et du disque lorsqu’elle est disponible. CPU et GPU sont des pourcentages d’activité ; mémoire et disque indiquent les octets utilisés et totaux. Une VM CPU n’a pas de mesures GPU.

**Évolution dans le temps** propose 1 h, 6 h, 24 h, 7 jours et 30 jours. Activez ou masquez une courbe dans la légende et pointez le graphe pour examiner une mesure. Les courbes RAM, VRAM et disque expriment le rapport utilisé/total en pourcentage pour partager l’axe avec CPU et GPU. Un fort pourcentage de RAM signale une capacité mémoire occupée, pas une activité CPU.

Vérifiez **Dernière mesure** avant de conclure. Si l’actualisation échoue, les dernières mesures restent visibles et sont signalées comme anciennes. Les trous et tirets indiquent des données indisponibles, pas une consommation nulle. Consultez l’erreur et **Journal** si les mesures ne s’actualisent plus.

## Arrêt automatique et unités de calcul {#auto-stop}

Dans **Paramètres**, choisissez un délai d’inactivité (par défaut : 1 heure) ou **Jamais** pour désactiver l’arrêt automatique. Un runtime n’est inactif que si aucune exécution, commande shell, aucun transfert ni terminal n’est actif. L’arrêt automatique concerne les runtimes créés par ColabConnect ; il n’arrête pas les runtimes externes ouverts dans Colab web.

Surveillez le solde d’unités de calcul et libérez les VM à la fin du travail. Colab peut récupérer un runtime indépendamment de votre délai. Enregistrez vos résultats auparavant ; le [guide de récupération](doc:troubleshooting#runtime) explique ce qui persiste.
