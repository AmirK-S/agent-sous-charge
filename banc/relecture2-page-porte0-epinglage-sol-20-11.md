Commit relu : `8d89d2d`. Les cinq correctifs sont présents, mais un nouveau bloquant empêche la location.

1. **Réponses identiques : corrigé.** `controle_conversion` et `recouper_gabarit.py` exigent désormais `reponses_identiques == echantillon`. Champ absent ou zéro réponse identique : refus.
2. **Candidats avant archive : corrigé.** `fin_machine.sh` inclut `seance/etapes/candidats.pid`, arrête son arbre et vérifie sa mort avant archivage. Un survivant interdit la destruction.
3. **Témoin 26B saturé : corrigé.** Les verdicts d’échec deviennent `indecis_machine` ; un candidat tenant le seuil reste passant.
4. **Ajout de l’épinglage : corrigé au premier lancement.** Le script exige le retour zéro du balayage et toutes les configurations de porte 0 closes.
5. **Disque résiduel : engagement explicité.** Les 11,2 $ laissent 2,22 $, soit environ 2,7 jours supplémentaires à 0,8 $/jour. Cela tient dans 13,42 $ sous l’engagement de récupération manuelle annoncé, sans constituer un plafond automatique définitif.

**Nouveau bloquant : reprise avec les mauvaises durées.**
Dans [porte0-epinglage.sh:23](<DEPOT>/pod/atelier/porte0-epinglage.sh:23), le premier `B tourner` parcourt toutes les grilles déjà ajoutées.
Après interruption entre l’ajout de l’épinglage et sa clôture, une relance joue donc l’épinglage avant les variables posées lignes 35-36.
Reproduction en mémoire confirmée : grille d’épinglage appelée avec les trois variables absentes, donc chauffe adaptative 60 à 300 s et fenêtre 150 s, au lieu de 360 s et 300 s.
Le témoin peut alors manquer la falaise recherchée et arrêter prématurément l’expérience.
Il faut filtrer le premier balayage sur la porte 0 ou porter les durées dans le chemin d’exécution de l’épinglage, reprise comprise.

Aucune régression Gemma identifiée : tokenizer conservé dans la fusion, sélection du modèle et du rejeu distincte des candidats. Les gardes budgétaires restent présentes.
Validation : 20 tests sans écriture réussis, syntaxe des scripts vérifiés valide. Suite complète et trois répétitions non exécutées ici, environnement en lecture seule.

**non louable**