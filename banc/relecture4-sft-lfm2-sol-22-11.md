non louable

**BLOQUANT restant**

- **[pod/loueur_outils.py:59](<DEPOT>/pod/loueur_outils.py:59) : une liste sans identifiants peut encore confirmer une destruction.** Reproduction en mémoire : instance vide en HTTP 200, puis liste v1 `{"instances":[{}]}` en HTTP 200. Résultat : « absente ». Même résultat avec `{"instances":[{"id":null}]}`. Le contrôle exige des dictionnaires, mais aucun identifiant exploitable. Le lanceur peut donc annoncer « détruite (vérifié) » et proposer une nouvelle location alors que la première facture encore. **Correction :** exiger un identifiant valide pour chaque entrée. Sinon, renvoyer « illisible ». Ajouter ces cas à `TestEtatVast`.

**Remarques**

- Le cas HTTP 500 de la troisième relecture est corrigé. Les structures déjà couvertes par `TestEtatVast` sont correctement refusées.
- Les bornes de jetons et de proportion sont arrondies vers l’extérieur. Vérification en mémoire.
- À `pod/sft-lfm2-mac.sh:46`, l’échéance ne borne pas strictement la boucle à 120 s. Un dernier appel peut commencer juste avant, durer 30 s, puis être suivi de 5 s de pause. Borner l’appel et la pause au temps restant.
- `recuperer-cloture.sh` et `essai-h100-mac.sh` restent compatibles avec « illisible ». Ils ne le traitent pas comme une disparition. Les états normaux et l’adresse SSH restent inchangés. Ils héritent toutefois du faux « absente » décrit ci-dessus.
- Aucun autre bloquant établi sur l’enchaînement, le SFT, la fusion, les mesures, les grilles ou la conservation des journaux.
- Neuf tests sélectionnés sans écriture passent. Grilles et règle de durée vérifiées en mémoire. Suite complète, tests torch et répétition non relancés. Aucun fichier modifié.