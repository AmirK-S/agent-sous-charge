**Bloquant**

- **La relecture ne vérifie pas l’origine cible par cible.** Dans [outils/corpus_lfm2_v2.py:526](<DEPOT>/outils/corpus_lfm2_v2.py:526), `constater_origines` vérifie les valeurs autorisées, les longueurs et les totaux. La porte compare ensuite ces totaux ([ligne 574](<DEPOT>/outils/corpus_lfm2_v2.py:574)), sans comparer chaque étiquette à celle attendue depuis la source.
  
  J’ai confirmé en mémoire que permuter `correction` et `31b_contexte_corrige` entre deux cibles de même longueur produit des constats strictement identiques, avec zéro écart. L’empreinte protège contre une modification ultérieure du fichier ; elle ne détecte pas une mauvaise attribution produite pendant la construction. Le code actuel d’attribution paraît correct, mais la garantie annoncée de relecture individuelle manque.
  
  Pour fermer ce trou : recalculer l’origine attendue par conversation et indice de message, tenir compte du décalage de session, puis comparer chaque cible du fichier écrit. Ajouter un test de permutation conservant les totaux ; les tests actuels vérifient surtout les étiquettes absentes ou interdites ([charge/tests/test_corpus_lfm2_v2.py:233](<DEPOT>/charge/tests/test_corpus_lfm2_v2.py:233)).

**Remarques non bloquantes**

- **La provenance disponible est cohérente.** Les deux fichiers de corrections ont les empreintes épinglées. Les 41 corrections sont contrôlées contre leurs sources : reconstruction, appartenance, origines des appels et contrôles de l’outil rejoués. Le manifeste concorde avec la provenance : **2 548 conversations, 13 747 cibles**, réparties en **13 656 `31b`, 36 `31b_contexte_corrige`, 55 `correction`**. Aucun écart déclaré.

- **Le v1 est préservé dans l’état observé.** Aucun changement Git des fichiers suivis, notamment code, constantes, manifeste et tests. Les empreintes complètes de ses fichiers `source.jsonl` et `corpus.jsonl` correspondent aux empreintes certifiées. Le v2 réutilise ses fonctions sans modifier ses constantes et refuse son dossier de sortie dans la commande.

- **Corriger les six conversations est justifié.** Les changements sont localisés et les actions restent celles de la source. Les huit remplacements des six conversations sont conformes au [règlement, ligne 29](<DEPOT>/mcp_banque/banque/reglement.md:29). « Si vous la retrouvez, vous pourrez nous demander de la débloquer, sans commander de nouvelle carte » est juste dans ce contexte de blocage temporaire.

- **La recherche couvre les formes observées, sans être générale.** [RE_FAUSSE_PROMESSE, ligne 69](<DEPOT>/outils/corpus_lfm2_v2.py:69) manque par exemple « Vous pourrez ensuite la débloquer » ou « Vous serez en mesure de la réactiver ». Je n’ai pas identifié de variante fautive restante dans les formes examinées du corpus actuel. Élargir les tests serait utile pour les prochaines versions. D’accord pour conserver la commande après changement d’adresse : le règlement 4.4 la prévoit.

- **Le marquage suffit pour choisir les cibles à superviser.** Associé aux plages `cibles`, il permet de garder, pondérer ou masquer leur perte. Masquer une cible ne retire toutefois pas son texte du contexte des suivantes. Pour retirer aussi ce contexte, il faut exclure la conversation ou reconstruire ses séquences.

- **Construction et rejeu restent à confirmer.** Le code appelle bien la construction et le rejeu du v1 sur les conversations corrigées, et la porte exige leurs résultats. Leur absence à cette première passe n’est pas un défaut. J’ai exécuté **13 tests compatibles avec la lecture seule**, tous réussis ; les tests créant des fichiers temporaires ont seulement été relus.

VERDICT : porte non valide