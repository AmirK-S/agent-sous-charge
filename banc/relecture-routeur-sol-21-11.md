**BLOQUANTS**

1. **Compteurs remis à zéro après relance, mesures de fenêtre faussées.** [charge/routeur.py:487](<DEPOT>/charge/routeur.py:487), également ligne 309 pour les processus muets exclus du total. `/routeur` additionne seulement les compteurs des processus actuellement joignables. Après un décès, requêtes, erreurs et mesures antérieures disparaissent. Or `charge/cloture.py:367` soustrait deux relevés supposés cumulatifs : cela peut produire des nombres négatifs ou des moyennes plausibles mais fausses. Le journal de relance ne protège pas cette analyse.
   **Correctif proposé :** conserver les cumuls par génération de processus dans le superviseur ; signaler explicitement toute perte ou tout relevé incomplet et faire invalider les fenêtres concernées par les lecteurs.

2. **Conversations perdues définitivement si leur transfert échoue.** [charge/routeur.py:277](<DEPOT>/charge/routeur.py:277), puis lignes 335 et 369. `etat_local()` vide les conversations neuves avant leur transmission. Une connexion Unix interrompue, un dépassement du délai ou la mort du processus chargé du rapport suffit à les perdre. Leur présence dans `etat["conversations"]` empêche ensuite de les remettre en attente. Reproduit en mémoire : le second relevé est vide sans aucun accusé de réception du premier.
   **Correctif proposé :** conserver les lots jusqu’à confirmation du superviseur, avec identifiant de lot et remise idempotente. Faire confirmer directement chaque processus simplifierait cette garantie.

3. **Les bancs laissent des processus orphelins sur leurs chemins d’échec.** [charge/banc_routeur_reel.py:111](<DEPOT>/charge/banc_routeur_reel.py:111) et [charge/banc_routeur.py:224](<DEPOT>/charge/banc_routeur.py:224). Dans le banc réel, un `TimeoutExpired` du générateur ou un échec d’attente HTTP contourne entièrement le nettoyage des faux agents et du routeur, tous détachés. Dans le banc simple, un échec après lancement du routeur contourne également son arrêt. Son superviseur restant vivant, la surveillance du parent par ses enfants ne résout rien.
   **Correctif proposé :** entourer toute la vie des processus d’un `try/finally`, enregistrer chaque lancement immédiatement, puis arrêter et attendre tous les groupes et enfants, avec escalade vers SIGKILL et vérification finale.

**À AMÉLIORER**

- **Validation Linux et 26B manquante dans les éléments fournis.** Les six tests sans écriture exécutés passent. Ils ne démontrent ni 300 appels/s sous Linux ni l’absence de régression à 57 à 75 appels/s. Le fichier `mesures/routeur-local-21-11.md`, cité par `servir.sh`, est absent. Ajouter les résultats avec mesures, traces, collecte périodique et comparaison avant/après sur le même trafic.
- **Tests de panne incomplets.** Ajouter les transferts Unix interrompus, les relevés simultanés, les compteurs après relance et l’arrêt par le véritable `servir.sh arreter`. Le test actuel arrête directement le superviseur.
- **Nouvel essai de connexion insuffisamment testé.** Le test vérifie une erreur finale `ConnectError`, sans compter les tentatives d’établissement. En revanche, la lecture du code httpcore installé confirme que `retries=1` reste limité à `ConnectError` et `ConnectTimeout` pendant la connexion : aucun double envoi identifié dans ce chemin.
- **Nettoyage du superviseur à renforcer.** `superviser()` devrait protéger lancement et surveillance par un `finally` arrêtant les enfants déjà créés, notamment si un `p.start()` échoue.

pas bon pour l'atelier