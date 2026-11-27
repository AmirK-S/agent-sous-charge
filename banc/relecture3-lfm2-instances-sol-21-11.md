**Deux bloquants sont levés : le redémarrage est réservé et recontrôlé, et `cloture: aucune` empêche bien tout témoin de clôture sur une sortie « temps ». Le bloquant sur la durée reste partiellement ouvert.** Aucun fichier modifié.

1. **BLOQUANT : les 2 minutes de contrôles ne bornent pas la durée hors phases du banc.**  
   Fichiers : `pod/atelier/balayer.py:289`, `pod/atelier/banc_moteur.py:351`, `charge/x30.py:1821`.

   **Preuve :** `vider_cache()` traite les instances successivement, avec jusqu’à dix tentatives de remise à zéro par instance, un délai HTTP de 30 secondes et des pauses de 2 secondes. Simulation en mémoire avec les paramètres par défaut : neuf expirations puis réussite à la dixième tentative, sur quatre instances, donnent **1 152 secondes, soit 19 min 12 de contrôles préalables réussis**, contre 120 secondes réservées. La chauffe peut ensuite commencer normalement.

   Les trois phases ordinaires peuvent prendre 17 min 30. Ce chemin atteint donc déjà **36 min 42**, avant les autres contrôles, pour une admission de **19 min 30**. De plus, les sous-processus d’analyse et d’export (`banc_moteur.py:467`) n’ont aucun délai maximal.

   **Correction :** borner les contrôles par une enveloppe commune, puis revérifier le temps avant de lancer le générateur avec toutes ses phases réservées. Borner aussi les traitements finaux. Ajouter un test faisant avancer l’horloge pendant les contrôles, avec réussite tardive du vidage.

2. **À CORRIGER : le tableau des pires ne couvre pas les chemins désormais réservés.**  
   Fichiers : `pod/page-depense-lfm2-instances.md:125`, `pod/atelier/grilles/lfm2-instances.yaml:46`, `charge/tests/test_lfm2_instances.py:397`.

   **Preuve :** chaque rejeu est compté pour 26 minutes. Avec un vidage dimensionné à 1 200 secondes, le calcul actuel réserve pourtant **35,75 minutes** pour un rejeu allongé. Un rejeu après arrêt du service réserve également dix minutes de redémarrage supplémentaires. Ces chemins ne figurent pas dans les 200 minutes additionnées. Les tests vérifient essentiellement cette addition, sans reconstruire ces branches.

   **Correction :** recalculer les pires par chemin après correction de l’enveloppe temporelle. Distinguer le travail théorique complet des chemins effectivement admissibles avant l’échéance. Le budget mécanique continue de couper la séance, mais « 3 h 20 au pire » reste sous-évalué.

3. **À CORRIGER : le bilan du témoin omet encore son état et sa raison.**  
   Fichiers : `charge/porte0_close.py:52`, `pod/atelier/balayer.py:423`.

   **Preuve :** la branche `temoin_seul` ignore toujours `fin`. Si son service est refusé, la raison est enregistrée dans une ligne `type: temoin`, champ `erreur`, mais le bilan affiche seulement **« témoin non joué »**. La distinction entre refus du service et absence faute de temps reste perdue pour cette configuration.

   **Correction :** reprendre les événements `temoin`, afficher leur erreur éventuelle et compléter la ligne avec l’état et la raison. Pour les candidats, l’affichage du verdict avec état et raison est bien corrigé.

4. **REMARQUE : la couverture de la clôture reste une vérification du texte du programme.**  
   Fichier : `charge/tests/test_lfm2_instances.py:302`.

   **Preuve :** le test cherche la chaîne du `if` dans le fichier ; il n’exécute pas `tourner()` retournant de `_tourner()` avec « temps ».

   **Correction :** tester l’absence d’appel à `jouer_temoin("cloture")` sur les sorties « temps » et « fini » avec clôture demandée. Le code actuel protège correctement ces deux chemins.

Validation : **13 tests sans écriture réussis**, syntaxe Bash valide, simulation temporelle ci-dessus reproduite. Suite complète et répétition à sec non exécutées dans cet environnement en lecture seule. Script, grille et bilan sont présents dans `HEAD` ; la fusion dans master reste un préalable annoncé, non satisfait par ce commit.

**non louable : contrôles hors phases insuffisamment bornés, permettant encore d’admettre un essai qui dépasse la fermeture réelle.**