Le bloquant est partiellement corrigé, mais la fin de l’essai reste insuffisamment réservée.

1. **BLOQUANT : la réserve finale omet des opérations précédant le résumé.**  
   [banc_moteur.py:55](<DEPOT>/pod/atelier/banc_moteur.py:55) réserve 40 s de relevés, 240 s d’analyse et d’export, puis 20 s pour le reste. Or [banc_moteur.py:544](<DEPOT>/pod/atelier/banc_moteur.py:544) appelle deux diagnostics autorisés à prendre **30 s chacun**, avant l’écriture d’`essai.json`.

   **Preuve :** simulation de la fonction réelle `essai`, avec horloge et entrées-sorties en mémoire. Sur 1 560 s disponibles : préparatifs 110 s, relevés 40 s, uvloop 30 s, travailleurs 30 s, phases 1 050 s, relevés finaux 40 s, analyse et export 240 s, diagnostics 60 s. Les trois gardes acceptent. À **1 600 s**, le résumé manque encore : dépassement de **40 s**, même sans délai de nettoyage.

   **Correction :** réserver et borner toute la fin, y compris l’arrêt du générateur, les diagnostics et les calculs du résumé. Ajouter un test traversant réellement `essai` jusqu’à l’écriture finale. Les tests actuels des gardes seules ne couvrent pas ce dépassement.

Vérifications positives :

- Les **18 grilles** se chargent ; les **59 configurations 26B** et leurs admissions normales ou allongées restent identiques au commit précédent. Sans échéance, les nouvelles bornes restent désactivées.
- Le refus après démarrage des travailleurs écrit bien `observation_interrompue` avec la raison temporelle. La simulation confirme le passage par le nettoyage du groupe avant ce résumé ; le contrôle est placé avant l’envoi des arrivées.
- **13 tests sans écriture réussis**, syntaxe Python valide. Suite complète et répétition à sec non relancées ici. Aucun fichier modifié.

non louable : un bloquant, réserve finale insuffisante permettant encore la fermeture avant l’écriture du résumé.