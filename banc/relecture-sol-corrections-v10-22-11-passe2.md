**Réparation du 26B : louable sur le code examiné**, sous réserve de l’accord écrit d’Amir sur la page de dépense. C2 corrige mon blocage : une absence de preuve de perte ne suffit plus, et une mesure insuffisante devient « non concluante ».

La **puissance annoncée est correcte pour la partie globale de C2**, sous le modèle de calcul choisi. J’ai retrouvé environ 99 %, 87 % et 68 % à 360 paires sans perte réelle. Mais ce calcul suppose des paires indépendantes et un bruit symétrique : ce sont des scénarios de calcul, pas une puissance garantie pour les passages réels. Il ne comprend pas non plus la porte par scénario. Une simulation de la règle avec cette porte donne environ 99 %, 87 % et 67 % : l’écart est faible ici, mais il faut présenter le tableau comme la puissance de la **partie globale**, pas de toute la décision. Enfin, à une perte réelle de 2 points, elle tombe à 58 %, 38 % ou 28 % : un résultat inconcluant est donc plausible même si la perte reste dans la marge.

**Campagne v10 : pas encore prête à geler, même après le choix du gagnant.** Deux points de code restent à corriger :

- Si le plus petit palier tombe à cause de l’instrument, le résultat peut encore annoncer « moins de … clients/h ». Ce palier ne démontre pourtant aucune limite de capacité. Voir [campagne_v10.py](<DEPOT>/charge/campagne_v10.py:453).
- Si le test thermique d’une H100 échoue, l’autre peut rester louée et facturée en attendant une intervention ; le message affirme aussi la destruction sans que sa vérification ait nécessairement réussi. Voir [campagne-v10-mac.sh](<DEPOT>/pod/campagne-v10-mac.sh:148).

Mes points sur C1, les paires perdues, la complétude par identifiant et la durée d’admission des paliers sont levés pour le code relu. Avant le gel restent aussi les choix et contrôles déjà inscrits au protocole : configuration du gagnant, variante `deblocage`, jeu final et sa limite, capacité des robots et du générateur, empreintes et page de dépense.

## Suite (22/11, 0 $, rien loué)

- **Plus petit palier tombé pour l'instrument** : `limite_machine` (`charge/campagne_v10.py`) n'écrit « moins de … clients/h » que si le plus petit palier a été rejeté par le candidat lui-même. Tombé pour l'instrument, ou jamais joué faute de robots (plafond d'instrument), le résultat est « aucune conclusion, instrument » : l'instrument a empêché de juger, chiffre non publiable, `limite_h` vide. Tests : `LimiteInstrument` de `charge/tests/test_revue_v10_22_11.py` (trois cas, dont le rejet réel qui garde « moins de »).
- **Test de chaleur et autre H100** : `pod/campagne-v10-mac.sh` appelle `pod/detruire-machine-verifiee.sh` pour la machine saine quand l'autre échoue (rien n'y a tourné : destruction permise). Le message affirme « détruite (vérifié) » seulement si Vast rend l'état « absente » ; sinon « destruction non vérifiée » et ALERTE, le lanceur le répète. bash 3.2. Test : script exécuté avec un faux loueur (vérifiée, puis non vérifiée) ; la répétition à sec saute le test de chaleur, il n'a pas de mode d'échec.
- **Puissance de C2** : la précision de Sol et la ligne « perte réelle de 2 points : 58 %, 38 %, 28 % » sont dans `banc/reparation-26b-22-11.md` et dans la sortie de `python -m outils.reparation_26b puissance` (clé `_precision`).
- `charge/x30.py` et les fichiers de la location 3 inchangés.
