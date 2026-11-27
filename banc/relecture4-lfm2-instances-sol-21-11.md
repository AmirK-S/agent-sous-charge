**Le dernier bloquant est partiellement corrigé.** Simulation en mémoire : avec 19 min 12 de vidage et seulement 18 secondes restantes, la nouvelle garde refuse bien le générateur et écrit « observation interrompue ».

1. **BLOQUANT — le contrôle reste trop tôt et réserve une durée incomplète.**  
   Après la vérification de [banc_moteur.py:371](<DEPOT>/pod/atelier/banc_moteur.py:371), les quatre relevés `/metrics` peuvent prendre 40 secondes, puis le contrôle d’uvloop 30 secondes, sans nouvelle vérification.

   **Reproduction sur la fonction réelle, avec horloge et entrées-sorties simulées :** admission avec 19 min 30 disponibles ; vidage réussi en 60 secondes ; contrôle accepté avec 1 110 secondes restantes ; relevés et uvloop consomment 70 secondes ; le générateur est lancé avec **1 040 secondes disponibles pour 1 050 secondes de phases autorisées**, avant tout rapport.

   Le démarrage des travailleurs peut aussi attendre jusqu’à **300 secondes** avant la chauffe ([moteur_multi.py:665](<DEPOT>/charge/moteur_multi.py:665)). L’analyse et l’export finaux restent sans délai maximal. La fermeture peut donc encore couper un essai admis ou empêcher l’écriture du résumé et du bilan.

   **Correction attendue :** revérifier après les préparatifs et après disponibilité des travailleurs, réserver les opérations restantes, et borner les traitements finaux. Le test actuel vérifie seulement l’ordre du texte ; il faut exercer ces délais avec une horloge simulée.

Aucun autre bloquant nouveau identifié dans le diff : dépense nominale et engagement résiduel sont désormais distingués ; le bilan du témoin reprend son refus ; la clôture absente est correctement protégée. Le plafond épinglé conserve son admission dédiée, sans double soustraction. Les 18 grilles se chargent ; les 59 configurations 26B conservent validation, arguments et calcul mémoire identiques à master, à consommation fournie identique.

Validation : **13 tests sans écriture réussis**, syntaxe Bash valide, deux simulations temporelles. Suite complète et répétition à sec non exécutées dans cet environnement en lecture seule. Aucun fichier modifié, rien loué.

**non louable — 1. Admission temporelle encore insuffisante : essai accepté pouvant être coupé par la fermeture.**