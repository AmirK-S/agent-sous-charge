# Relecture de la séance de clôture réduite (commit 7c1b9ae) par Sol (gpt-6.1-sol, lecture seule), 17/11/2026

**NON : pas de feu vert pour louer une H100 au commit 7c1b9ae.**

**Défauts bloquants (P0)**

- **Budget non protégé dès la location.** `pod/louer_vast.py:401` crée l’instance, mais aucune destruction automatique n’est armée à ce moment. Les transferts précèdent le lancement (`pod/essai-h100-mac.sh:199–220`), puis installation et manifeste précèdent la minuterie (`pod/seance-commune.sh:44–100`). Une coupure du Mac, un transfert bloqué ou une installation figée peut donc laisser facturer sans borne. L’heure demandée *après* `louer_vast.py` exclut aussi l’attente SSH, jusqu’à quinze minutes. **Correction :** enregistrer l’heure avant la création et armer immédiatement une surveillance indépendante du lancement, couvrant transferts, refus et reprise, avec destruction à l’échéance initiale.

- **Les 6 $ ne constituent pas une garantie tout compris.** `pod/cloture-26b.sh:104–108` réserve forfaitairement 0,20 $ aux transferts ; aucun plafond de trafic ne garantit cette somme. La destruction réessaie indéfiniment si l’API échoue (`charge/pod/minuterie.sh:220–227`). **Correction :** borner/chiffrer les transferts et prévoir une seconde surveillance côté Mac, indépendante de la minuterie distante, avec vérification et alerte avant consommation de la marge. Présenter honnêtement la limite résiduelle en cas d’indisponibilité du loueur.

- **MPS perd son environnement et peut interrompre brutalement la séance.** `pod/cloture-26b.sh:633`, `raison=$(mps_demarrer)`, exécute la fonction dans un sous-shell : les exports de la ligne 614 disparaissent. La ligne 637 lit ensuite `CUDA_MPS_PIPE_DIRECTORY` avec `set -u` : variable absente, sortie brutale ; si elle était déjà définie, les clients peuvent utiliser le mauvais répertoire. Le démon lancé peut rester actif. **Correction :** appeler la fonction directement, rediriger son diagnostic vers un fichier, conserver les exports dans le shell principal et garantir le nettoyage sur toute sortie. Le faux MPS masque ce défaut : il utilise un fichier global (`pod/a-sec-h100/faux-smi-mps:14`).

- **L’échec de libération mémoire n’interdit pas toujours le redémarrage.** Les appels à `arreter_deux` aux lignes 632, 656 et 675 de `pod/cloture-26b.sh` ignorent son retour. Pourtant il peut échouer sur des processus vivants, la mémoire GPU ou des ports occupés. **Correction :** abandonner explicitement le bras à chaque échec ; vérifier également l’arrêt effectif du démon avant U. `mps_arreter`, ligne 621, ignore actuellement son échec.

- **Une capture nsys inutilisable peut être acceptée comme profil exploitable.** `pod/cloture-26b.sh:479–485` accepte un seul export ; la ligne 597 vérifie seulement l’existence de `trous.json`. Un fichier sans noyaux, sans horloge commune ou avec une seule instance suffit donc à éviter l’arrêt prévu. **Correction :** exiger deux traces, des noyaux dans chacune, des bornes valides et une intersection commune positive ; sinon déclarer explicitement le profil inexploitable.

**Non bloquants et limites**

- Le défaut nsys précédent est **corrigé dans le principe** : bornes explicites, translation UTC et intersection (`charge/cloture.py:491–518`). Sa compatibilité avec l’export réel reste à vérifier ; les données synthétiques ne la prouvent pas.
- « Exactement un moteur actif » décrit une absence de recouvrement, sans prouver que l’absence de MPS en est la cause (`charge/cloture.py:898–902`). Garder cette attribution comme hypothèse.
- Le CPU dispose désormais d’une confirmation py-spy native ; la décomposition temporelle reste justement qualifiée d’approximation. U compare toutefois toujours `haut-*`, même après allègement : utiliser le témoin `retenu-*` (`charge/cloture.py:721`).
- Xet est désactivé, vidage à 900 s, contrôles de ports présents et adresse enfin imprimée (`pod/louer_vast.py:443`). Le contrôle des 50 minutes arrive seulement après l’installation : il n’interrompt pas un téléchargement figé.
- Les deux documents de cadrage étaient absents du worktree ; lus dans le dépôt principal. Aucun fichier modifié, aucune location, aucune clé lue ; répétition et tests non exécutés.