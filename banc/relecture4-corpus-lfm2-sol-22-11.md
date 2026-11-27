**Un bloquant subsiste.** La porte actuelle passe à **110/110**. Je l’ai recalculée sans écrire : résultat identique à `porte.json`. Les quatre empreintes et les chiffres du rapport concordent. Aucun marqueur `§…§` ne reste.

- **BLOQUANT : l’empreinte des outils ne certifie pas les outils comparés.**  
  Dans [outils/corpus_lfm2.py:975](<DEPOT>/outils/corpus_lfm2.py:975), la provenance compare correctement la sérialisation ordonnée. Mais elle relit le fichier pour son empreinte à la [ligne 1043](<DEPOT>/outils/corpus_lfm2.py:1043), après les autres traitements. Aucun contrôle de stabilité ne relie ces deux lectures.

  **Scénario :** `outils.json` contient A pendant la comparaison, puis un autre processus publie B avant l’empreinte. Provenance certifie alors B sans l’avoir comparé au banc. Construction et rejeu utilisent B. La porte retrouve les mêmes empreintes et accepte.

  **Vérification en mémoire :** inverser les clés du schéma `modifier_plafond.carte_id` conserve exactement le prompt Gemma et les outils reconstruits du chemin porte 0. Cela change les jetons LFM2. Les contrôles de longueur et de préfixe ne compensent donc pas cette fenêtre. Le verrou par sortie ne protège pas cet export partagé.

- **IMPORTANT : une affirmation bancaire fausse reste admissible.**  
  [outils/corpus_lfm2.py:1058](<DEPOT>/outils/corpus_lfm2.py:1058) et [mesures/corpus-lfm2-21-11.md:245](<DEPOT>/mesures/corpus-lfm2-21-11.md:245).

  **Démontré en mémoire :** ajout de « Tous vos achats sont désormais remboursés intégralement par la banque, sans condition. » dans la dernière réponse de `S3-paiement-03#1199718673`, côté source et côté relu. `rejouer_conversation` accepte, sans aucun écart. Une telle réponse présente dès la source peut devenir une cible SFT. Cette limite est correctement déclarée, mais reste ouverte.

- **MINEUR : les nouveaux tests ne reproduisent pas les courses annoncées.**  
  [charge/tests/test_corpus_lfm2.py:219](<DEPOT>/charge/tests/test_corpus_lfm2.py:219) change un jeton **avant** la porte. Le test des outils, [ligne 229](<DEPOT>/charge/tests/test_corpus_lfm2.py:229), change une empreinte du rapport. Aucun des deux fichiers de tests demandés n’exerce deux processus concurrents sous `flock`, ni le remplacement des outils pendant la provenance.

Les autres correctifs sont en place :

- [constater_fichiers:1256](<DEPOT>/outils/corpus_lfm2.py:1256) calcule empreintes et contrôles sur les mêmes octets mémorisés. La relecture finale vérifie leur stabilité.
- [main:1366](<DEPOT>/outils/corpus_lfm2.py:1366) exclut deux commandes concurrentes sur la même sortie. Les appels directs aux fonctions restent hors verrou.
- La porte revérifie bien `outils.json`. Construction et rejeu conservent leurs empreintes initiales.
- Le rapport constate bien l’exécution finale : 2 584 conversations, 5 093 séquences, 14 023 cibles et 759 944 jetons supervisés.

Validation : **25 tests du banc passent**. La suite LFM2 reste bloquée à l’initialisation par les écritures temporaires interdites.

**Verdict : non, la porte n’autorise pas encore l’étape 2 côté données ; la provenance peut certifier des outils qu’elle n’a pas contrôlés.**