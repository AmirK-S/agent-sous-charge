# Corpus SFT de LFM2-8B-A1B et sa porte bloquante (étape 1, 21/11/2026)

> **Mise à jour du 22/11, 1 h 07 : corpus nettoyé, porte PASSÉE 113/113.** Après la 4e relecture de Sol
> (`banc/relecture4-corpus-lfm2-sol-22-11.md` : outils lus une seule fois, contrôle `outils_stables`) et l'audit
> sémantique (`mesures/audit-semantique-corpus-lfm2-22-11.md`), 71 conversations sont exclues par une liste épinglée
> (`mesures/exclusions-corpus-lfm2-22-11.txt`, sha256 `2b7a2603a812`). Exécution finale : **2 513 conversations,
> 4 951 séquences, 13 519 cibles, 721 981 jetons supervisés**, longueur max 9 659, rejeu à blanc 2 513/2 513,
> corpus sha256 `f4ba6191a136`. Les chiffres plus bas (2 584, 5 093, 14 023) sont ceux de l'exécution du 21/11.


> Étape 1 de `banc/entrainement-lfm2-21-11.md` (décision de l'orchestrateur) : sur le Mac, sans GPU, rien loué, aucun poids
> téléchargé. Code : `outils/corpus_lfm2.py`, `charge/lfm2.py` (préparation partagée avec le client),
> `charge/agent.py` (`ContexteAgent.preparer`, `None` par défaut : rien ne change pour les autres modèles). Tests :
> `outils/test_corpus_lfm2_lfm2.py`, `charge/tests/test_corpus_lfm2.py`. Manifeste léger :
> `mesures/corpus-lfm2-21-11-manifeste.jsonl`. Corpus et rapports des étapes : `~/.cache/agent-sous-charge/corpus-lfm2/21-11/`.
> Relectures de Sol : `banc/relecture-corpus-lfm2-sol-21-11.md`.

## En bref

- **Le corpus est construit et la porte est passée (110 contrôles sur 110)** : 2 584 conversations du 31B, 5 093 séquences, 14 023 cibles (un par
  appel du 31B), 38,8 M jetons dont 0,76 M supervisés, 9 659 jetons au plus. Rejeu à blanc : **2 584 réussites sur
  2 584**, verdict du correcteur identique à la source sur chacune, et le vrai client du banc rejoue chaque conversation
  en envoyant exactement les prompts du corpus.
- **Deux défauts silencieux de l'export du 17/11 trouvés et corrigés ici** (ils touchent aussi le 26B distillé) : le
  système sans les consignes de la variante (224 jetons Gemma de moins que ce que le 31B a reçu, sur chacun des 14 023
  appels) ; les appels enchaînés par le code mis dans la perte comme s'ils venaient du modèle.
- **Trois relectures de Sol** (`banc/relecture-corpus-lfm2-sol-21-11.md`) : 4 bloquants à la première, 1 à la deuxième,
  1 à la troisième, tous corrigés ici et testés. Restent hors de la porte, et dits au § 4 : l'audit sémantique des
  trajectoires (une affirmation inventée qui ne change aucun critère du correcteur passerait), le chemin réseau complet
  du service vLLM, le mini-entraînement, la mesure sur la machine.

## 1. Ce qui a été construit

- **Source** : les messages structurés de l'export du 17/11 (`seances/distillation-26b-20261117-0057/donnees/donnees.jsonl`,
  2 584 conversations parfaites du 31B, graine de séance 7300101), jamais le convertisseur de rejeu. Le journal et les
  textes de la séance servent à la jointure et à l'origine de chaque appel d'outil.
- **Une correction de la source, prouvée** : l'export reconstruisait le message système avec les consignes **sans
  variante** (`BancLocal.systeme` : `consignes(frozenset())`), alors que le banc l'écrit avec la variante de la séance
  (`charge/banc_e1.py`, `messages_initiaux` : `consignes(self.variante)`, ici `maxi`). Il manquait `CONSIGNE_PARALLELE` et
  `CONSIGNE_RIGUEUR`, soit 224 jetons Gemma par prompt. Le système est refait comme le banc, et le contrôle le prouve sur
  **les 14 023 appels du 31B** : jetons Gemma du prompt rendu par le gabarit servi = `tokens_entree` du journal, 14 023 sur
  14 023 (avec le système de l'export : 0 sur 201 essayés, toujours −224). **Conséquence hors de cette étape : le 26B
  distillé du 17/11 a été entraîné sur des prompts sans ces deux consignes**, puis servi avec.
- **Élève** : `LiquidAI/LFM2-8B-A1B` à la révision `7ed1404fdf502a5446c1b67d4fe1533158d6f2ad` (en-tête `x-repo-commit`
  vérifié). Six petits fichiers texte téléchargés dans `~/.cache/agent-sous-charge/tokenizers/lfm2-8b-a1b-7ed1404/`,
  empreintes SHA-256 épinglées dans le code (le gabarit `5504d163…` est celui de `charge/x30.py`). Aucun poids.
- **vLLM 0.32** : la source locale au commit `5df63a7` (étiquette v0.32.0), importée telle quelle sur CPU ; l'épinglage est
  bloquant (modules chargés depuis cette source, HEAD du clone, empreintes des sept fichiers utilisés notées).
- **Format** : `corpus.jsonl`, une ligne par séquence : `input_ids` (BOS compris, rien à ajouter), `cibles` ([a, b) en
  positions de jetons), `messages_cibles`. Étiquettes = `etiquettes(ligne)`, alignées sur `input_ids` (−100 hors cibles) :
  le décalage causal est celui de la perte de transformers, à ne pas refaire (test sur un LFM2 MoE minuscule). Pas
  d'empaquetage.

### Effectifs

| | S1 | S2 | S3 | W1 | W2 | W3 | Total |
|---|---|---|---|---|---|---|---|
| Jouées par le 31B le 17/11 | 567 | 567 | 567 | 567 | 566 | 566 | 3 400 |
| Réussies (journal) | 561 | 567 | 514 | 535 | 533 | 542 | 3 252 |
| Sur une tâche réservée (exclues) | 114 | 114 | 113 | 114 | 114 | 114 | 683 |
| **Gardées (parfaites, hors réservées)** | **450** | **453** | **436** | **420** | **397** | **428** | **2 584** |
| Jetons cibles | 124 145 | 94 411 | 106 112 | 211 729 | 102 242 | 121 305 | 759 944 |
| Longueur maximale d'une séquence | 8 630 | 7 889 | 7 956 | 9 659 | 8 008 | 8 834 | 9 659 |

- Refus de l'export (inchangés, ré-export identique) : 683 tâches réservées, 68 échecs, 35 réponses vides, 21 actions
  graves, 9 gabarits incohérents. W2 garde 397 conversations sur 452 hors réservées (88 %), le plus bas des six.
- **Séquences** : 5 093 (une par conversation, plus une à chaque cible suivie d'appels enchaînés). Histogramme des
  longueurs : 4 673 entre 7 169 et 8 192 jetons, 420 entre 8 193 et 10 240, aucune au-delà ; aucune troncature, aucun
  refus de longueur.
- **Jetons** : 38,8 M au total (contre 17,7 M pour le 26B le 17/11) parce que chaque coupure répète le préfixe de 7 000
  jetons ; 0,76 M supervisés (contre 0,97 M en jetons Gemma, qui comptaient aussi les appels enchaînés). À vitesse égale,
  une époque coûte donc environ deux fois celle du 26B ; le cache du préfixe commun ou un découpage par cible seraient à
  chiffrer à la porte 1.

## 2. Les choix, et pourquoi

1. **Syntaxe native de LFM2** : `<|tool_call_start|>[f(a='x', n=25.0)]<|tool_call_end|>`, rendue par le gabarit épinglé,
   relue par le vrai `Lfm2ToolParser`. Jamais de JSON (une liste JSON revient en texte simple : contrôle et test).
2. **Le bloc `<session>` en second message système**, comme la porte 0 : le gabarit écrit les outils à la fin du premier
   système ; sans cela le préfixe commun s'arrêterait au règlement.
3. **Contenus de l'assistant sans espaces de tête ni de fin** (2 017 messages) : reste de Gemma, le « \n » qui remplace
   le bloc de pensée vide après un résultat d'outil. Gardé, il fusionnait avec celui de `<|im_start|>assistant\n` en un
   jeton « \n\n » à cheval sur la cible (le contrôle `frontieres` l'a trouvé sur 14 des 95 premières cibles). Le rejeu
   à blanc prouve que le verdict ne change pas.
4. **Cible = ce que le modèle a généré à cet appel, `<|im_end|>` compris** (vLLM retire le jeton d'arrêt de la sortie :
   `v1/engine/detokenizer.py` l. 107 ; l'analyseur la lit donc sans lui). Hors perte : système, client, résultats
   d'outils, accueil fixe, en-tête `<|im_start|>assistant\n`, le « \n » posé après `<|im_end|>`.
5. **Les appels enchaînés par le code** (variante `calcule`, `charge/agent.py`, `_chainer` : après un `verifier_identite`
   réussi, le code ajoute `consulter_client` et la lecture du motif dans le même message, identifiants `…-suiteN`) **sont
   hors cible**. Le modèle n'a généré que `[verifier_identite(...)]` ; l'historique suivant rend la liste fusionnée. Une
   séquence s'arrête donc après une telle cible, la suivante repart du contexte servi. Sans cela, l'élève apprendrait à
   lire le dossier dans le même appel que la vérification, donc avant d'en connaître le résultat, y compris quand elle
   échoue. **L'export Gemma du 17/11 les mettait dans la perte** (« cible moins généré » de 48 à 52 jetons au contrôle
   `/tokenize`) : le 26B distillé a appris à les écrire.
6. **Préfixe commun : 7 000 jetons**, pas les 6 521 de la porte 0. Réconcilié à l'unité : le chemin de la porte 0
   (`charge.convertir_rejeu` : messages ET outils relus depuis le rendu Gemma) donne exactement 6 521 sur nos
   conversations ; il perd les champs `title` des schémas d'outils et réordonne leurs clés. Le trafic rejoué à la porte 0
   avait donc 479 jetons de prompt de moins que le vrai client (environ 7 %) : à garder en tête pour son débit.
7. **Le client prépare pareil** : `charge.lfm2.preparer` est la fonction du corpus ; `charge/moteur.py` et
   `charge/moteur_multi.py` la branchent sur `ContexteAgent` quand le nom servi contient « lfm2 » (`preparer_pour`),
   rien ne change pour Gemma. Le rejeu du vrai client (`jouer_tour`, chaînage compris) prouve que chaque requête envoyée
   est le prompt du corpus.

## 3. La porte : chaque contrôle et son résultat

Exécution finale du 21/11, 19 h 22 à 19 h 43 (provenance, construction, rejeu, porte), code de ce commit :
**PORTE PASSÉE, 110 contrôles sur 110.** Chaque contrôle doit avoir été vu au moins une fois et n'avoir aucun écart ;
un contrôle qui n'a pas tourné ferme la porte. Empreintes des fichiers certifiés (relus par la porte elle-même, sur les
mêmes octets que ses contrôles) :

- `corpus.jsonl` : `67120912b0d6d38c652e2ff159ce2278e92f849f58bca21961ae42b59e09aa0e` (identique à celui de l'exécution
  complète précédente : la construction est déterministe)
- `relus.jsonl` : `6752eef6a4dafa2c4bf7ff23410a961781bfe0a0ad5a37b5d2e1f408b02a17ea`
- `source.jsonl` (export au système corrigé) : `1ccc0557f3ddcb3dd6a2255d4549cc1935c5adac6c5df0ee88c20c723f3b37a8`
- `outils.json` : `4d178e451e7dcd7dad5c94b1b454d62f4548af98af119a811fe9a3a78e512640`

Chaque contrôle a au moins un test qui le fait échouer exprès (`outils/test_corpus_lfm2_lfm2.py`,
`charge/tests/test_corpus_lfm2.py`) : appels en JSON, booléen devenu entier, 25.0 devenu 25, zéros de tête réécrits,
antislash non échappé, apostrophe réparée, None rendu « null », texte perdu devant un appel, reste de Gemma, double BOS,
jetons du service différents, information future dans le prompt, jeton à cheval, balise écrite en texte, troncature,
masque décalé, résultat d'outil dans la perte, fin hors perte, découpage qui oublie une cible, résultats permutés,
orphelin ou manquant, fuites (tâche de test, réservée, graine de qualité, conversation de qualité), doublons (arguments
réordonnés), registre des qualités tronqué, système de l'export, jetons reçus différents, rejeu (argument ou type
changé, appel perdu, information due perdue, résultat remplacé, message ajouté, true devenu 1), vrai client (appel changé,
préparation absente), porte (fichier tronqué, remplacé, supprimé, jeton changé à structure égale, compteurs nuls,
outils changés, vLLM modifié, gabarit non épinglé).

| Contrôle | Ce qu'il vérifie | Vus | Écarts | Résultat |
|---|---|---|---|---|
| `provenance.qualites_integres` | qualités protégées du 17/11 (3 journaux) : empreinte et 360 conversations figées | 3 | 0 | passé |
| `provenance.code_de_seance_consignes` | agent.py (consignes) au commit de la séance = aujourd'hui, octet pour octet | 1 | 0 | passé |
| `provenance.code_de_seance_variante` | banc_e1.py au commit de la séance écrivait les consignes de la variante | 1 | 0 | passé |
| `provenance.qualites_lisibles` | tous les journaux de qualité du disque lus sans erreur | 13 | 0 | passé |
| `provenance.systeme_seules_consignes` | le système refait ne diffère de celui de l'export que par les consignes | 2584 | 0 | passé |
| `provenance.prompt_31b_appels` | autant d'appels au journal que de cibles | 2584 | 0 | passé |
| `provenance.prompt_31b_jetons` | jetons Gemma du prompt rendu = tokens_entree reçus par le 31B (chaque appel) | 14023 | 0 | passé |
| `provenance.empreinte_reglement_outils` | règlement et outils = ceux de l'en-tête du journal | 1 | 0 | passé |
| `provenance.outils_identiques` | outils.json de l'export = outils du banc | 1 | 0 | passé |
| `provenance.re_export_identique` | ré-export d'aujourd'hui = export du 17/11 (effectifs, refus, messages, morceaux) | 2594 | 0 | passé |
| `provenance.effectif_attendu` | 2 584 conversations | 1 | 0 | passé |
| `provenance.fuite_tache_test` | aucune tâche de test | 2584 | 0 | passé |
| `provenance.fuite_tache_dev` | tâche de dev, scénario cohérent | 2584 | 0 | passé |
| `provenance.fuite_tache_reservee` | aucune des 18 tâches réservées | 2584 | 0 | passé |
| `provenance.fuite_graine_qualite` | aucune des 50 000 graines de conversation de 2026 | 2584 | 0 | passé |
| `provenance.fuite_conversation_qualite` | aucun (tâche, graine) d'une qualité sur le disque | 2584 | 0 | passé |
| `provenance.fuite_identifiant` | identifiant = tâche#graine | 2584 | 0 | passé |
| `provenance.doublon_identifiant` | identifiants uniques | 2584 | 0 | passé |
| `provenance.doublon_exact` | messages uniques | 2584 | 0 | passé |
| `provenance.doublon_trajectoire` | trajectoires normalisées uniques (arguments canoniques) | 2584 | 0 | passé |
| `construction.jointure_cle` | export ↔ textes : même conversation, tâche, graine, numéro | 2584 | 0 | passé |
| `construction.jointure_messages` | messages de l'export = textes renumérotés | 2584 | 0 | passé |
| `construction.jointure_journal` | appels générés par message = outils_demandes du journal | 2584 | 0 | passé |
| `construction.enchaines_apres_generes` | appels enchaînés après les générés | 39148 | 0 | passé |
| `construction.roles_connus` | rôles connus | 78296 | 0 | passé |
| `construction.contenus_types` | contenus en chaîne, réponses non vides | 100792 | 0 | passé |
| `construction.special_dans_source` | aucun jeton spécial LFM2 ni reste Gemma dans un texte source | 1419138 | 0 | passé |
| `construction.texte_masque` | aucun texte masqué par le filtre des clés | 90164 | 0 | passé |
| `construction.appels_resultats` | chaque résultat suit son appel, dans l'ordre, sans orphelin (identifiants d'origine) | 100882 | 0 | passé |
| `construction.arguments_objet` | arguments = objet JSON strict (clés uniques) | 22586 | 0 | passé |
| `construction.deux_rendus` | rendu servi (vLLM + transformers) = rendu jinja2 indépendant | 19116 | 0 | passé |
| `construction.fin_de_sequence` | séquence finie par <|im_end|> | 5093 | 0 | passé |
| `construction.bos_unique` | un seul BOS, en tête | 5093 | 0 | passé |
| `construction.jetons_service` | jetons = apply_chat_template(tokenize=True) | 5093 | 0 | passé |
| `construction.speciaux_atomiques` | chaque balise = un seul jeton | 50930 | 0 | passé |
| `construction.longueur` | ≤ 32 768 jetons | 5093 | 0 | passé |
| `construction.derendu_roles` | dé-rendu : mêmes rôles que la source | 5093 | 0 | passé |
| `construction.derendu_appel_present` | dé-rendu : bloc d'appel présent | 7868 | 0 | passé |
| `construction.derendu_contenus` | dé-rendu : contenus exacts (None ≠ "null") | 59295 | 0 | passé |
| `construction.prefixes` | prompt et message rendus = préfixes exacts | 14023 | 0 | passé |
| `construction.frontieres` | aucun jeton à cheval sur une cible | 14023 | 0 | passé |
| `construction.contexte_servi` | contexte d'entraînement = prompt servi, jeton pour jeton (pas d'information future) | 14023 | 0 | passé |
| `construction.additivite` | jetons des morceaux = jetons du texte entier | 19116 | 0 | passé |
| `construction.eos_cible` | cible finie par <|im_end|>, un seul | 14023 | 0 | passé |
| `construction.speciaux_cible` | aucune autre balise dans une cible | 98161 | 0 | passé |
| `construction.residus_gemma` | aucun reste de Gemma | 154253 | 0 | passé |
| `construction.contenu_null` | aucune cible vide, null ou None | 14023 | 0 | passé |
| `construction.analyseur_appel_detecte` | Lfm2ToolParser voit un appel ssi la source en a | 14023 | 0 | passé |
| `construction.analyseur_appels` | mêmes noms, arguments, types (comparaison stricte) | 14023 | 0 | passé |
| `construction.analyseur_contenu` | même texte | 14023 | 0 | passé |
| `construction.analyseur_sans_reecriture` | aucune réécriture de secours de l'analyseur | 5359 | 0 | passé |
| `construction.pas_de_json` | jamais de JSON à la place | 5359 | 0 | passé |
| `construction.flux_appel_detecte` | en flux (paquets de 1 et 4 jetons) : appel vu | 28046 | 0 | passé |
| `construction.flux_appels` | en flux : mêmes appels | 28046 | 0 | passé |
| `construction.flux_contenu` | en flux : même texte | 28046 | 0 | passé |
| `construction.masque_jetons` | aucun jeton interdit supervisé | 5093 | 0 | passé |
| `construction.masque_fins` | une fin supervisée par cible | 5093 | 0 | passé |
| `construction.masque_roles` | supervisé = blocs assistant attendus (dé-rendu) | 5093 | 0 | passé |
| `construction.relus_complets` | un message relu par cible | 2584 | 0 | passé |
| `construction.doublons_sequences` | séquences uniques | 5093 | 0 | passé |
| `construction.prefixe_couvre_systeme` | préfixe commun = système, règlement, outils, ouverture de session | 1 | 0 | passé |
| `construction.prefixe_porte0_reconcilie` | chemin de la porte 0 = 6 521 jetons | 1 | 0 | passé |
| `construction.outils_service` | outils revalidés par vLLM (model_dump) = outils du banc | 1 | 0 | passé |
| `construction.preparation_client` | charge.lfm2.preparer = préparation du corpus | 2584 | 0 | passé |
| `construction.cibles_journal` | cibles attendues = appels du journal | 2584 | 0 | passé |
| `construction.cibles_exactement_une_fois` | chaque cible attendue supervisée une fois | 2584 | 0 | passé |
| `construction.fichiers_stables` | fichiers lus inchangés pendant l'étape | 1 | 0 | passé |
| `construction.relu_bos` | séquence écrite : BOS | 5093 | 0 | passé |
| `construction.relu_longueur` | séquence écrite : longueur | 5093 | 0 | passé |
| `construction.relu_pas_de_remplissage` | séquence écrite : pas de remplissage | 5093 | 0 | passé |
| `construction.relu_cibles_bornes` | séquence écrite : cibles croissantes dans les bornes | 14023 | 0 | passé |
| `construction.relu_cible_apres_entete` | séquence écrite : cible après l'en-tête assistant | 14023 | 0 | passé |
| `construction.relu_cible_eos` | séquence écrite : cible finie par <|im_end|> | 14023 | 0 | passé |
| `construction.relu_cible_jetons` | séquence écrite : aucun jeton interdit | 14023 | 0 | passé |
| `construction.relu_apres_cible` | séquence écrite : « \n » hors cible | 14023 | 0 | passé |
| `construction.relu_decompte` | séquence écrite : décomptes | 5093 | 0 | passé |
| `construction.relu_fin` | séquence écrite : finit sur sa cible | 5093 | 0 | passé |
| `rejeu.fichiers_stables` | fichiers lus inchangés pendant l'étape | 1 | 0 | passé |
| `rejeu.client_appels_source` | vrai client (jouer_tour, _chainer) : chaque appel demandé = celui de la source | 11293 | 0 | passé |
| `rejeu.client_rejoue` | vrai client : conversation rejouée en entier | 2584 | 0 | passé |
| `rejeu.client_requetes` | vrai client : chaque requête = prompt du corpus | 2584 | 0 | passé |
| `rejeu.client_historique` | vrai client : historique final = source | 2584 | 0 | passé |
| `rejeu.rejeu_longueurs` | rejeu : mêmes longueurs | 2584 | 0 | passé |
| `rejeu.rejeu_contenus` | rejeu : contenus non-assistant identiques | 25125 | 0 | passé |
| `rejeu.rejeu_resultats_associes` | rejeu : résultats associés et consommés | 41777 | 0 | passé |
| `rejeu.rejeu_identifiants_uniques` | rejeu : identifiants uniques | 2584 | 0 | passé |
| `rejeu.rejeu_jointure` | rejeu : 2 584 conversations, une fois chacune | 2585 | 0 | passé |
| `rejeu.rejeu_source_parfaite` | correcteur sur la source : parfaite | 2584 | 0 | passé |
| `rejeu.rejeu_relu_parfait` | correcteur sur les relus : parfaite | 2584 | 0 | passé |
| `rejeu.rejeu_verdict_identique` | verdict relu = verdict source | 2584 | 0 | passé |
| `rejeu.rejeu_roles` | rejeu : mêmes rôles | 41732 | 0 | passé |
| `rejeu.rejeu_memes_appels` | rejeu : mêmes appels (stricts) | 16607 | 0 | passé |
| `rejeu.rejeu_reponses_identiques` | rejeu différentiel : mêmes réponses d'outils | 11293 | 0 | passé |
| `rejeu.rejeu_reponses_enregistrees` | réponses = résultats enregistrés (stricts) | 11293 | 0 | passé |
| `rejeu.rejeu_etat_final` | même état final de la base | 2584 | 0 | passé |
| `effectif.provenance` | attendu 2584 | | | passé (2584) |
| `effectif.construction` | attendu 2584 | | | passé (2584) |
| `effectif.rejeu` | attendu 2584 sur 2584 | | | passé (2584 réussies sur 2584) |
| `longueur_max` | attendu ≤ 32768 | | | passé (9659) |
| `flux_exige` | attendu True | | | passé (True) |
| `effectif.cibles` | attendu 14023 (un par appel du 31B) | | | passé (14023) |
| `effectif.sequences` | attendu ≥ 2584 | | | passé (5093) |
| `fichiers.corpus` | attendu 67120912b0d6d38c652e2ff159ce2278e92f849f58bca21961ae42b59e09aa0e | | | passé (67120912b0d6d38c652e2ff159ce2278e92f849f58bca21961ae42b59e09aa0e) |
| `fichiers.relus` | attendu construction = rejeu = fichier | | | passé (6752eef6a4dafa2c4bf7ff23410a961781bfe0a0ad5a37b5d2e1f408b02a17ea) |
| `fichiers.source` | attendu provenance = construction = rejeu = fichier | | | passé (1ccc0557f3ddcb3dd6a2255d4549cc1935c5adac6c5df0ee88c20c723f3b37a8) |
| `fichiers.effectifs` | attendu ceux de la construction | | | passé (5093 séquences, 14023 cibles, 759944 jetons cibles) |
| `fichiers.identifiants` | attendu 2584 partout, les mêmes | | | passé (source 2584, corpus 2584, relus 2584) |
| `fichiers.structure` | attendu 0 | | | passé (0) |
| `fichiers.stables` | attendu fichiers inchangés pendant la porte | | | passé (True) |
| `fichiers.outils` | attendu provenance = construction = rejeu = fichier | | | passé (4d178e451e7dcd7dad5c94b1b454d62f4548af98af119a811fe9a3a78e512640) |

**Tests** (après l'exécution finale, sous `timeout`, une seule suite à la fois ; une répétition à sec d'un autre agent
tournait sur la machine) : `charge/tests/test_*.py`, **646 tests, tous verts** (1 sauté), 743 s, dont les 41 de
`charge/tests/test_corpus_lfm2.py` ; `outils/test_corpus_lfm2_lfm2.py`, **38 tests, tous verts**, 23 s.

## 4. Ce qui n'est pas couvert

- **Convergence, mémoire GPU, noyaux CUDA** : rien de tout cela ne se voit sur le Mac. La vitesse d'entraînement de LFM2
  (experts en `grouped_mm`, convolutions courtes sans `causal_conv1d` compilé ici) se lit au premier pas.
- **Le service réel** (contrôle 8 de Fable) : `/tokenize` du vrai vLLM LFM2 sur la machine contre nos jetons (30
  conversations), et la perte du modèle d'origine par catégorie de jeton. Le flux est simulé avec le vrai analyseur
  (`extract_tool_calls_streaming`, paquets de 1 et 4 jetons, caractères UTF-8 coupés retenus), pas par le serveur
  OpenAI de vLLM ni sa finalisation de fin de flux.
- **« Parfaite » au sens du correcteur** : une affirmation inventée qui ne change ni l'état final, ni les actions, ni les
  informations dues passerait. Dix séquences sont à lire à l'œil (`lecture.txt` : les trois plus longues, les cibles les plus chargées en appels,
  deux tirées au hasard). J'en ai lu trois en entier (W1-partielle-02, la plus longue ; S1-identite-02 ; S3-paiement-03,
  avec appels enchaînés) et survolé les autres : rendu, cibles et coupures justes, aucune affirmation inventée vue ; une
  conversation W1 relit la liste des opérations deux fois avant d'agir (parfaite pour le correcteur, pas optimale). Cette
  lecture n'est pas un audit stratifié ; elle n'est pas dans la porte.
- **La preuve du système reçu par le 31B est une preuve de longueur** (jetons comptés par vLLM), pas d'identifiants : un
  système différent de même longueur passerait. Le journal ne garde pas les jetons des prompts.
- **Le mini-entraînement** (LoRA sur un LFM2 minuscule, modules visés, gradients, fusion) : seul le contrat des
  étiquettes est testé.
- **Le client SSE et le serveur OpenAI de vLLM** : le rejeu du client remplace `charge.modele.appeler` (le flux réseau)
  par les sorties relues ; l'assemblage du flux par le client, `adjust_request` et la finalisation du serveur ne sont
  exercés que sur la machine.
- **L'épinglage de vLLM** compare des empreintes figées le 21/11 sur le clone au commit `5df63a7`, pas les objets git.
- **Des qualités d'autres séances** : les journaux de qualité vides de deux séances coupées (`folie2-h100`) ne disent
  rien ; l'exclusion des 50 000 graines de conversation de 2026 couvre toutes les qualités au calme.

## 5. Reproduire

```
T=~/.cache/agent-sous-charge/venv-tau/bin/python
C="env PYTHONPATH=$HOME/.cache/agent-sous-charge/src/vllm:. $HOME/.cache/agent-sous-charge/venv-vllm-cpu/bin/python"
PYTHONPATH=. $T -m outils.corpus_lfm2 provenance      # ≈ 3 min
$C -m outils.corpus_lfm2 construire                    # ≈ 25 min
PYTHONPATH=. $T -m outils.corpus_lfm2 rejeu           # ≈ 3 min
python3 -m outils.corpus_lfm2 porte
$C -m outils.corpus_lfm2 lecture
```
