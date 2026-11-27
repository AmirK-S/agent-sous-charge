# Relectures de Sol (gpt-6.1-sol, effort haut, lecture seule) : corpus SFT de LFM2 et sa porte (21/11/2026)

> Trois relectures de `outils/corpus_lfm2.py`, de ses tests et du rapport `mesures/corpus-lfm2-21-11.md`. Après chacune,
> ce que l'orchestrateur a corrigé. Texte de Sol tel quel.

## Relecture 1

**La porte laisse encore passer des corruptions démontrées.** Les constats ci-dessous tiennent compte des ajouts apparus pendant la relecture, dont le test du décalage causal.

1. **BLOQUANT : la porte ne vérifie pas les fichiers qu’elle certifie.**  
   [outils/corpus_lfm2.py:1055](<DEPOT>/outils/corpus_lfm2.py:1055), fonction `porte`.

   Elle lit uniquement les trois rapports. `corpus_sha256` est enregistré mais jamais revérifié. Un corpus supprimé, tronqué ou remplacé après construction conserve donc une porte verte. Une reconstruction interrompue peut aussi laisser les anciens rapports face aux nouveaux fichiers partiels.

   **Correction :** relire les fichiers définitifs, recalculer leurs empreintes et leurs compteurs, vérifier les liens source → corpus → relus → rejeu. Publier les fichiers et rapports ensemble, par remplacement atomique. Ajouter des tests qui altèrent réellement les fichiers après validation.

2. **BLOQUANT : la couverture des cibles se contrôle avec la sélection qui les produit.**  
   [outils/corpus_lfm2.py:575](<DEPOT>/outils/corpus_lfm2.py:575), `masque_roles` et `relus_complets`.

   `masque_roles` prend ses attentes dans `s["cibles"]`. `relus_complets` rappelle `sequences`, puis le rejeu récupère les messages manquants avec `relus.get(i, m)`. Si la sélection oublie un assistant, les attentes oublient le même et le rejeu réinjecte l’original.

   **Démontré :** retirer la première cible d’une séquence réelle et ajuster `n_cibles` laisse `relire_sequence` sans écart. `juger` accepte également `cibles=0`, `sequences=0`, `jetons_cibles=0` avec les constats verts du témoin.

   **Correction :** établir indépendamment l’ensemble des appels attendus depuis les sources et le journal. Exiger chaque cible exactement une fois, avec son identité de message. Le décompte indépendant donne **14 023 cibles et 5 093 séquences**. Supprimer le repli vers l’original pour tout assistant attendu.

3. **BLOQUANT : le prompt déclaré « servi » ne passe pas par la préparation du vrai client.**  
   [outils/corpus_lfm2.py:258](<DEPOT>/outils/corpus_lfm2.py:258), `messages_lfm2`, et [charge/banc_e1.py:181](<DEPOT>/charge/banc_e1.py:181).

   Le corpus sépare la session et normalise les assistants avant de comparer ses préfixes. Le client bancaire construit toujours un seul message système et transmet l’historique directement. vLLM ne réalise pas ces transformations à sa place.

   Le contrôle peut donc passer alors que le trafic réel place les outils après la session et conditionne les réponses sur un autre historique.

   **Correction :** partager une préparation explicite pour LFM2 entre construction et service. Capturer chaque corps de requête réellement produit par `jouer_tour`, puis comparer ses tokens au préfixe de la cible.

4. **BLOQUANT : le rejeu ignore une partie des messages relus.**  
   [outils/corpus_lfm2.py:963](<DEPOT>/outils/corpus_lfm2.py:963), boucle de `rejouer_conversation`.

   `zip` ignore une différence de longueur. Les messages autres qu’assistant ne sont comparés que par leur rôle. Les réponses enregistrées vérifiées viennent uniquement de la source.

   **Démontré :** remplacer un résultat d’outil relu par `RETOUR FAUX`, ou ajouter un message utilisateur final, renvoie encore `(True, aucun écart)`. Remplacer le booléen enregistré `true` par l’entier `1` passe aussi, car `enr == r1` accepte cette égalité.

   **Correction :** vérifier longueurs, contenus, associations appel–résultat et consommation complète des résultats. Employer `egal_strict` pour les données JSON. Vérifier aussi l’unicité et l’exhaustivité des IDs rejoués.

5. **IMPORTANT : le contrôle de flux contourne plusieurs composants réellement servis.**  
   [outils/corpus_lfm2.py:378](<DEPOT>/outils/corpus_lfm2.py:378), `analyser_flux`, et [outils/corpus_lfm2.py:554](<DEPOT>/outils/corpus_lfm2.py:554).

   Le test appelle directement l’ancien analyseur avec `request=None`, décode les préfixes lui-même et retire l’EOS à la main. Le service passe par `adjust_request`, le détokeniseur incrémental initialisé avec le prompt, `Parser.parse_delta` et sa finalisation. Les appels enchaînés sont recopiés depuis la source, sans exécuter `_chainer`.

   Une disparition des sentinelles, un défaut de finalisation ou un chaînage cassé peut donc échapper au contrôle.

   **Correction :** ajouter un rejeu CPU traversant ces composants et le vrai client SSE, avec arrêt sur EOS, requête réelle et exécution de `_chainer`. Comparer chaque requête suivante à l’historique attendu.

6. **IMPORTANT : l’épinglage de vLLM est déclaré, pas contrôlé.**  
   [outils/corpus_lfm2.py:311](<DEPOT>/outils/corpus_lfm2.py:311), initialisation d’`Outillage`.

   Le chemin de l’analyseur est enregistré, mais ni son emplacement attendu, ni le commit, ni les modifications locales ne sont vérifiés. Un autre vLLM trouvé dans `PYTHONPATH` peut valider le corpus tout en laissant `vllm_commit_attendu` inchangé.

   **Correction :** bloquer sur le chemin importé et les empreintes des fichiers réellement utilisés, analyseur et utilitaires compris. Consigner les versions de `transformers` et `tokenizers` dans un environnement reproductible. Le checkout examiné correspond bien au commit annoncé ; la porte ne l’exige simplement pas.

7. **IMPORTANT : la recherche des évaluations échoue en silence.**  
   [outils/corpus_lfm2.py:774](<DEPOT>/outils/corpus_lfm2.py:774), `graines_qualite_sur_disque`.

   Un journal illisible ou mal formé est ignoré. Une racine vide produit un ensemble vide, puis des intersections parfaitement nulles. Une évaluation utilisant une autre graine que 2026 peut ainsi disparaître du contrôle.

   **Correction :** utiliser un registre explicite des évaluations protégées et de leurs empreintes. Bloquer si un fichier attendu manque ou ne se lit pas. Tester ces deux cas, en plus de l’intersection positive actuelle.

8. **IMPORTANT : le dédoublonnage des trajectoires conserve la sérialisation brute des arguments.**  
   [outils/corpus_lfm2.py:802](<DEPOT>/outils/corpus_lfm2.py:802), `controler_doublons`.

   **Démontré :** deux trajectoires identiques avec `{"a": 1, "b": 2}` et `{"b":2,"a":1}` ne déclenchent aucun doublon. Une différence d’ordre, d’espacement ou d’échappement JSON suffit à contourner la normalisation.

   **Correction :** analyser les arguments avec `json_strict`, puis calculer une représentation canonique conservant les types. Ajouter ces variantes au test négatif.

9. **IMPORTANT : le nouveau contrôle du prompt professeur prouve une longueur, pas le prompt.**  
   [outils/corpus_lfm2.py:860](<DEPOT>/outils/corpus_lfm2.py:860), `prompt_31b_jetons`.

   Deux consignes différentes peuvent produire exactement le même nombre de tokens. Une reconstruction erronée de même longueur passe donc, même sur tous les appels. Le test qui ajoute un token au compteur ne couvre pas ce cas.

   **Correction :** comparer les IDs ou les empreintes des prompts enregistrés, lorsqu’ils existent. Sinon, qualifier cette preuve de contrôle de longueur et figer séparément les sources historiques de reconstruction. Ajouter une corruption du texte qui conserve sa longueur tokenisée.

10. **IMPORTANT : « parfaite » reste plus fort que ce que vérifie le correcteur.**  
    [mcp_banque/banque/correcteur.py:185](<DEPOT>/mcp_banque/banque/correcteur.py:185) et [outils/corpus_lfm2.py:731](<DEPOT>/outils/corpus_lfm2.py:731).

    Le correcteur vérifie les informations dues, les actions et l’état final. Une affirmation bancaire inventée ajoutée à une réponse autrement correcte peut conserver tous ces verdicts. La lecture humaine prévue est facultative et ne participe pas à la porte.

    **Correction :** rendre explicite un audit stratifié des trajectoires complètes, lié à l’empreinte du corpus, avec examen des affirmations sans preuve, erreurs rattrapées et cas W2. **MINEUR associé :** la sélection nominale de dix séquences peut en fournir moins après dédoublonnage des choix ; compléter jusqu’à dix.

Vérification exécutée : **21 tests banc passent ; 3 autres sont bloqués par les fichiers temporaires interdits**. La suite LFM2 est bloquée avant ses tests par le cache temporaire de PyTorch. Le retrait d’une cible a été vérifié séparément avec le vrai tokenizer CPU. Aucun défaut supplémentaire de décalage causal n’est démontré ici.

**Verdict : porte insuffisante pour autoriser la location ; corriger les quatre BLOQUANTS avant de louer.**

### Corrigé après la relecture 1
- B1 : la porte relit les fichiers définitifs (`constater_fichiers`) et les compare aux rapports ; écritures atomiques ; anciens rapports effacés.
- B2 : cibles attendues établies sans le découpage, exactement une fois, comptées contre le journal ; plus de repli ; 14 023 exigées.
- B3 : préparation partagée `charge/lfm2.py`, `ContexteAgent.preparer` ; rejeu du vrai client (`jouer_tour`, `_chainer`) qui compare chaque requête au prompt du corpus.
- B4 : rejeu strict (longueurs, contenus, associations, égalité stricte des types, identifiants).
- I6 chemin et HEAD de vLLM bloquants ; I7 registre des qualités ; I8 arguments canoniques ; mineur des dix lectures.
- Trouvé entre-temps : le système de l'export sans les consignes de la variante, corrigé et prouvé sur 14 023 appels.

## Relecture 2

**B2 et B4 sont corrigés. B3 reste bloquant sur le lancement réel. Les autres corrections sont partielles, sauf I8.** Aucun calcul lourd lancé.

| Point initial | État après lecture |
|---|---|
| **B1, fichiers certifiés** | **Corrigé pour les corruptions après construction.** Empreintes, effectifs et identifiants sont relus. Réserve sur les étapes concurrentes, détaillée ci-dessous. |
| **B2, couverture des cibles** | **Corrigé.** Attentes établies avant découpage, couverture ordonnée exactement une fois, comparaison au journal, absence de repli et exigence de 14 023 cibles. |
| **B3, préparation du client** | **Partiel.** Fonction partagée et rejeu injecté présents. Les moteurs réels ne branchent pas cette préparation. |
| **B4, rejeu incomplet** | **Corrigé dans la porte complète.** Longueurs, contenus, associations, types et identifiants sont contrôlés. Retour booléen encore trompeur. |
| **I5, chemin servi contourné** | **Partiel.** `_chainer` est réellement exécuté. Le chemin vLLM complet et le client SSE restent contournés. |
| **I6, épinglage vLLM** | **Partiel.** Chemin et HEAD bloquants. Empreintes enregistrées, jamais comparées à une référence. |
| **I7, évaluations protégées** | **Partiel.** Absence et JSON illisible bloquent. Un journal tronqué mais valide passe. |
| **I8, arguments canoniques** | **Corrigé.** Analyse stricte puis sérialisation canonique, avec conservation de la distinction entier/flottant. |
| **I9, prompt professeur** | **Non corrigé comme preuve d’identité.** La variante corrige une erreur réelle, mais les contrôles prouvent encore des longueurs. |
| **I10, trajectoires « parfaites »** | **Non corrigé.** Aucun audit sémantique bloquant. Le mineur des dix séquences est corrigé pour la sélection par défaut. |

1. **BLOQUANT : la préparation LFM2 reste absente des lancements réels.**  
   [charge/moteur.py:688](<DEPOT>/charge/moteur.py:688), [charge/moteur_multi.py:351](<DEPOT>/charge/moteur_multi.py:351).

   Les deux moteurs construisent `ContexteAgent` sans `preparer`. Son défaut vaut `None`. Le rejeu passe parce qu’il injecte explicitement `charge.lfm2.preparer`, ce que le lancement normal ne fait pas.

   **Scénario :** lancer LFM2 par un moteur existant envoie le système non séparé et les assistants non normalisés, malgré un corpus validé avec ces transformations.

   **Correction :** brancher explicitement la préparation dans la configuration de service LFM2. Tester la construction du contexte par le véritable moteur et capturer la requête produite. Le test actuel de préparation différente vérifie correctement une mauvaise fonction injectée, mais ne couvre pas ce branchement manquant.

2. **IMPORTANT : l’épinglage vLLM accepte toujours des fichiers modifiés sous le bon HEAD.**  
   [outils/corpus_lfm2.py:296](<DEPOT>/outils/corpus_lfm2.py:296).

   `epinglage_vllm` compare le chemin importé et `.git/HEAD`, puis retourne les empreintes courantes. Aucune empreinte attendue n’est exigée. Le chemin importé n’est vérifié que pour trois modules.

   **Démontré en mémoire :** remplacer toutes les empreintes calculées par `empreinte_modifiee` laisse la fonction réussir.

   **Scénario :** modifier localement l’analyseur ou ses utilitaires sans changer HEAD produit un rapport qui annonce toujours le commit épinglé.

   **Correction :** comparer les fichiers utilisés aux blobs du commit ou à des empreintes figées, et vérifier leurs chemins importés. Ajouter un test qui modifie un utilitaire sous un HEAD inchangé et exige un refus. Le test actuel d’épinglage porte sur le gabarit LFM2, pas sur vLLM.

3. **IMPORTANT : les contrôles de flux ne traversent toujours pas le chemin complet du service.**  
   [outils/corpus_lfm2.py:400](<DEPOT>/outils/corpus_lfm2.py:400), [outils/corpus_lfm2.py:1128](<DEPOT>/outils/corpus_lfm2.py:1128).

   `analyser_flux` décode lui-même les préfixes et appelle l’ancien analyseur avec `request=None`. L’EOS est retiré avant son appel. Le rejeu client remplace `charge.agent.appeler` par une fonction qui rend directement les messages relus hors flux. `charge.modele.appeler` et son assemblage SSE ne sont donc pas exécutés.

   **Scénario :** une régression d’`adjust_request` laisse supprimer les sentinelles spéciales, ou une finalisation perd un dernier fragment. Ces contrôles peuvent rester verts.

   **Correction :** ajouter un test CPU traversant requête réelle, ajustement, détokenisation initialisée avec le prompt, `Parser.parse_delta`, finalisation et client SSE via un transport simulé. Faire échouer séparément la conservation des sentinelles et la finalisation.

   Le progrès sur le chaînage est réel : **neutraliser `_chainer` déclenche bien quatre contrôles client**, dont `client_requetes`.

4. **IMPORTANT : le registre des qualités ne protège pas leur intégrité.**  
   [outils/corpus_lfm2.py:818](<DEPOT>/outils/corpus_lfm2.py:818).

   Le registre contient des chemins, sans empreintes ni effectifs attendus. Une seule conversation lisible suffit.

   **Démontré en mémoire :** un journal protégé réduit à une conversation valide donne zéro écart.

   **Scénario :** tronquer un journal après une ligne complète supprime silencieusement des exclusions. Une conversation d’évaluation utilisant une graine hors des exclusions fixes peut alors entrer dans le corpus.

   **Correction :** enregistrer les empreintes et effectifs de référence dans le registre, puis les vérifier. Les tests existants couvrent correctement l’absence et le JSON cassé, mais pas la troncature valide.

5. **IMPORTANT : les deux réconciliations historiques acceptent une consigne différente.**  
   [outils/corpus_lfm2.py:882](<DEPOT>/outils/corpus_lfm2.py:882), [outils/corpus_lfm2.py:680](<DEPOT>/outils/corpus_lfm2.py:680).

   La correction de variante est fondée. Le rapport de provenance contient effectivement **14 023 comparaisons de longueur sans écart**. Mais `systeme_seules_consignes` reconstruit les deux côtés avec les définitions actuelles, et les deux autres contrôles comparent des nombres.

   **Démontré :** remplacer dans `CONSIGNE_RIGUEUR` « attendez la réponse » par « ignorez la réponse » laisse tous les constats de `systemes_servis` verts sur une conversation réelle. Les IDs Gemma diffèrent. Sur les trois premières conversations, le chemin de conversion conserve également **6 521 jetons de préfixe commun**, avec cette consigne altérée.

   **Correction :** comparer les prompts historiques enregistrés lorsqu’ils existent. Sinon, qualifier explicitement ces preuves de contrôles de longueur et figer séparément les consignes historiques, leur révision et le tokenizer Gemma. Ajouter cette corruption de même longueur au test négatif.

6. **IMPORTANT : « parfaite » dépasse encore ce que vérifie la porte.**  
   [mcp_banque/banque/correcteur.py:185](<DEPOT>/mcp_banque/banque/correcteur.py:185), [outils/corpus_lfm2.py:773](<DEPOT>/outils/corpus_lfm2.py:773).

   **Scénario :** une réponse conserve toutes les informations dues, mais ajoute une affirmation bancaire inventée. Le correcteur peut toujours réussir. `lecture` produit un échantillon sans imposer son examen ni enregistrer un verdict associé au corpus.

   **Correction :** rendre bloquant un audit stratifié de trajectoires complètes, comprenant W2, affirmations sans preuve et erreurs rattrapées, lié à l’empreinte du corpus.

7. **IMPORTANT : les empreintes ne sont pas attachées aux octets effectivement consommés en cas de concurrence.**  
   [outils/corpus_lfm2.py:1157](<DEPOT>/outils/corpus_lfm2.py:1157), empreintes enregistrées ligne 1175. Même principe dans `construire`, ligne 768.

   **Scénario :** un rejeu lit la version A ; une autre étape remplace atomiquement le fichier par B avant le calcul final de son empreinte. Le rapport associe alors les contrôles exécutés sur A à l’empreinte de B. Les remplacements atomiques individuels n’empêchent pas ce mélange.

   **Correction :** travailler dans un répertoire de génération immuable, ou verrouiller les étapes et vérifier les empreintes avant/après lecture. Tester un remplacement entre lecture et certification. Ce risque concerne les exécutions concurrentes ; les corruptions ordinaires après construction sont désormais détectées.

8. **MINEUR : trois nouveaux contrôles ne sont pas exigés comme ayant été exécutés.**  
   [outils/corpus_lfm2.py:1186](<DEPOT>/outils/corpus_lfm2.py:1186).

   `preparation_client`, `cibles_journal` et `cibles_exactement_une_fois` manquent dans `CONTROLES_CONSTRUCTION`. Leurs écarts bloquent actuellement, mais leur disparition complète ne bloque pas.

   Le test `test_cible_retiree` modifie aussi les effectifs et laisse `messages_cibles` incohérent. Il peut donc réussir sans prouver le contrôle indépendant des identités.

   **Correction :** exiger ces trois contrôles et ajouter une mutation du découpage conservant les compteurs, avec assertion sur le contrôle précis attendu.

9. **MINEUR : le booléen du rejeu peut annoncer une réussite malgré une corruption détectée.**  
   [outils/corpus_lfm2.py:1061](<DEPOT>/outils/corpus_lfm2.py:1061).

   **Démontré :** remplacer un résultat relu par `RETOUR FAUX` renvoie `(True, {'rejeu_contenus'})`. La porte reste fermée grâce aux constats, mais `reussies` compte cette conversation comme réussie.

   **Correction :** faire dépendre le retour de tous les contrôles de cette conversation, et vérifier le booléen dans les tests négatifs concernés.

Vérification : **23 tests banc réussis ; 13 bloqués par les fichiers temporaires interdits**, sans échec d’assertion. Le témoin LFM2 est bloqué à l’initialisation par le cache temporaire PyTorch. Les mutations ciblées ci-dessus ont été exécutées en mémoire, sans toucher à la construction en cours.

**Verdict : pas de feu vert pour la location, B3 reste BLOQUANT sur le lancement réel.**

### Corrigé après la relecture 2
- B3 : `preparer_pour` branché dans `charge/moteur.py` et `charge/moteur_multi.py` (nom servi contenant « lfm2 »).
- I6 : empreintes figées des sept fichiers de vLLM comparées, tous les modules vérifiés.
- I7 : empreinte et effectif (360) figés pour les trois qualités protégées.
- I9 : `controler_code_de_seance` relit `agent.py` et `banc_e1.py` au commit qui a lancé la séance (identité du code, pas seulement la longueur).
- Booléen du rejeu lié aux écarts ; quatre contrôles exigés ; `fichiers_stables` ; test d'un découpage qui oublie une cible.
- Non corrigé (dit au rapport) : le chemin SSE et serveur complet de vLLM, l'audit sémantique des trajectoires.

## Relecture 3

**Il reste un BLOQUANT dans la porte : la concurrence des empreintes n’est pas entièrement corrigée.** Je n’ai pas constaté de corruption du corpus actuel.

La relecture est restée légère, sans modifier les fichiers ni perturber l’exécution finale.

| Point précédent | État après correction |
|---|---|
| B1, fichiers certifiés sans relecture | **Partiellement corrigé.** Empreintes, effectifs et identifiants sont maintenant comparés. Reste la concurrence pendant la porte elle-même. |
| B2, couverture circulaire des cibles | **Corrigé.** Attentes établies avant le découpage, comparaison au journal, couverture exactement une fois, absence de repli pour une cible manquante. |
| B3, préparation LFM2 absente du service | **Corrigé** pour les noms servis contenant `lfm2`, dans les deux moteurs. |
| B4, rejeu incomplet | **Corrigé.** Longueurs, contenus non assistant, associations, types JSON, consommation et identifiants sont contrôlés. |
| I5, composants servis contournés | **Partiellement corrigé.** Le vrai client et `_chainer` sont exercés. SSE, détokeniseur, `adjust_request` et finalisation du serveur restent hors contrôle, explicitement annoncés. |
| I6, empreintes vLLM seulement déclarées | **Corrigé.** Comparaison aux sept empreintes figées et contrôle des chemins importés. |
| I7, registre sans intégrité | **Corrigé pour les trois journaux protégés.** Empreintes et 360 conversations exigées pour chacun. |
| I8, arguments JSON non canoniques | **Corrigé.** Analyse stricte puis sérialisation avec clés triées. |
| I9, preuve du prompt limitée à sa longueur | **Corrigé dans la portée annoncée.** Les sources historiques renforcent la reconstruction. Les octets réellement reçus ne sont pas récupérés, et le rapport le précise. |
| I10, « parfaite » plus fort que le correcteur | **Non corrigé comme contrôle qualité.** Limite désormais expliquée honnêtement. |
| Booléen de réussite du rejeu trompeur | **Corrigé.** Il dépend des écarts ajoutés par la conversation. |
| Trois contrôles non exigés | **Corrigé.** `preparation_client`, `cibles_journal` et `cibles_exactement_une_fois` sont exigés. `fichiers_stables` aussi. |
| Sélection pouvant fournir moins de dix lectures | **Corrigé** pour ce corpus : les choix dédoublonnés sont complétés. |

Les points qui restent :

1. **BLOQUANT : la porte peut certifier une empreinte différente des données qu’elle vient de lire.**  
   [outils/corpus_lfm2.py:1254](<DEPOT>/outils/corpus_lfm2.py:1254), puis lecture à partir de la ligne 1259.

   `constater_fichiers` calcule les empreintes, puis rouvre les chemins pour lire les contenus. Il ne contrôle pas leur stabilité après cette lecture.

   **Scénario :** remplacement du corpus entre son empreinte et sa lecture, avec mêmes longueurs, cibles et identifiants, mais un token changé. Les rapports correspondent à l’ancien corpus ; les contrôles structurels lisent le nouveau. La porte peut rester verte.

   **Démontré en mémoire :** remplacement d’un token `50` par `51`, structure conservée, `juger(...)[“ok”] == True`. Cela démontre le défaut de synchronisation, sans établir une corruption des fichiers courants.

   **Correction :** valider une génération immuable des fichiers, sous verrou commun aux étapes. Calculer empreintes et compteurs sur les mêmes fichiers ouverts, puis vérifier qu’ils sont toujours ceux publiés. Dans construction et rejeu, conserver aussi les empreintes déjà contrôlées plutôt que les recalculer après `fichiers_stables` pour remplir le rapport.

2. **IMPORTANT : les outils échappent encore à la comparaison exacte avec le service.**  
   [outils/corpus_lfm2.py:974](<DEPOT>/outils/corpus_lfm2.py:974), [rejeu client:1159](<DEPOT>/outils/corpus_lfm2.py:1159).

   `outils_identiques` utilise l’égalité des dictionnaires, qui ignore l’ordre des clés. Le faux banc du rejeu retourne ensuite les outils de l’export. Il ne vérifie donc pas leur rendu contre les outils réellement fournis par le banc.

   **Démontré sur un prompt :** inverser les propriétés de `modifier_plafond` conserve l’égalité avec `banc.outils`, conserve la longueur Gemma de 6 256 tokens, mais change les tokens LFM2.

   **État actuel :** les outils de l’export correspondent au banc, ordre compris. Ce défaut concerne la protection contre une modification ultérieure. De plus, `outils.json` n’est pas relié entre les étapes par une empreinte exigée par la porte.

   **Correction :** comparer la sérialisation ordonnée ou les tokens rendus des outils du banc et de l’export. Conserver leur empreinte dans provenance, construction et rejeu, puis la revérifier à la porte.

3. **IMPORTANT : la qualité sémantique des réponses reste hors porte.**  
   [mesures/corpus-lfm2-21-11.md:106](<DEPOT>/mesures/corpus-lfm2-21-11.md:106).

   **Scénario :** une affirmation bancaire inventée accompagne les bonnes actions et les informations exigées. Le correcteur peut accepter la conversation, qui devient une cible SFT.

   **Correction :** audit stratifié de conversations complètes, couvrant les six scénarios et les cas W2, lié à l’empreinte du corpus. La lecture de trois séquences et le survol des autres ne ferment pas ce point. Le rapport le reconnaît correctement.

4. **IMPORTANT : le rapport n’est pas encore un constat final de cette exécution.**  
   [mesures/corpus-lfm2-21-11.md:12](<DEPOT>/mesures/corpus-lfm2-21-11.md:12), et ligne 96.

   `§PORTE§` et `§CONTROLES§` sont encore présents. Au constat, seuls les résultats de provenance étaient disponibles pour la nouvelle exécution. Ils confirment les 2 584 conversations, les exclusions et les 14 023 contrôles de longueur du professeur, sans écart.

   **Correction :** terminer le rapport après l’exécution finale, avec les résultats réels et les empreintes. En attendant, attribuer explicitement les autres chiffres à l’exécution précédente et retirer « rien côté données ».

**MINEUR :** la limite de préparation fondée sur le nom servi est correctement documentée. Un futur alias sans `lfm2` désactiverait silencieusement cette préparation ; une option explicite éviterait cette dépendance.

Le rapport expose correctement les limites du service simulé, du correcteur, de la preuve de longueur, de l’épinglage vLLM et du mini-entraînement. Son principal excès reste l’annonce d’achèvement avant le résultat final et malgré les protections résiduelles ci-dessus.

Vérification exécutée : **17 tests ciblés passent ; un est bloqué par l’écriture temporaire interdite**. Les suites complètes de 38 et 39 tests n’ont pas été relancées.

**Verdict : non, la porte n’autorise pas encore la location de l’étape 2 côté données ; fermer la concurrence de validation et constater la porte finale.**

### Corrigé après la relecture 3 (dernière)
- BLOQUANT : la porte lit chaque fichier une seule fois, calcule l'empreinte et les contrôles sur les MÊMES octets, puis vérifie que les fichiers publiés n'ont pas changé (`fichiers.stables`) ; un verrou commun (`.verrou`, `flock`) empêche deux étapes de tourner ensemble sur la même sortie ; construction et rejeu notent les empreintes lues avant, pas recalculées après. Test : un jeton changé, structure gardée, ferme la porte.
- IMPORTANT outils : comparaison par sérialisation ordonnée (ordre des clés compris), empreinte de `outils.json` notée par les trois étapes et revérifiée par la porte (`fichiers.outils`).
- IMPORTANT rapport : complété avec les résultats de l'exécution finale (porte, empreintes).
- Non corrigé (dit au rapport) : l'audit sémantique des trajectoires ; la préparation choisie par le nom servi.


### Relecture 4 (22/11, `banc/relecture4-corpus-lfm2-sol-22-11.md`) et correctifs
- BLOQUANT corrigé : la provenance lit `outils.json` une seule fois (`controler_outils`) ; la comparaison au banc et l'empreinte certifiée portent sur les mêmes octets ; nouveau contrôle exigé `outils_stables` (fichier inchangé à la fin de l'étape). Test : empreinte des octets comparés, ordre de clés inversé, octets illisibles.
- MINEUR corrigé : test du verrou (une étape qui tient `.verrou` arrête la seconde, code 3, rien écrit).
- IMPORTANT (affirmation inventée admissible) : audit sémantique stratifié confié à un agent, rapport attendu `mesures/audit-semantique-corpus-lfm2-22-11.md`.
- Chaîne complète relancée le 22/11 vers 0 h 45 (provenance, construction, rejeu, porte) pour constater la porte avec le nouveau contrôle.
