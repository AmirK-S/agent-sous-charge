# Piste (b1) : la spéculation hybride, suffixes et MTP (11/11/2026, Mac, 0 $)

Source : vLLM v0.32.0, `~/.cache/agent-sous-charge/src/vllm`. Données : les 1 482 appels enregistrés du repérage
d'avant gel (`reperage-gel-h100-20261110-1306/rejeu/conversations.jsonl`, 200 conversations, 76 016 tokens générés).
Code : `outils/speculation_hybride.py` ; tests : `outils/test_speculation_hybride.py`.

## 1. Le point d'entrée dans vLLM 0.32, et le MTP

- **Un seul proposeur par configuration.** `speculative_config.method` choisit un proposeur unique :
  - `custom_class` (`v1/spec_decode/custom_class_proposer.py`) charge une classe maison (`model` = « module.Classe »,
    une méthode `propose`) ;
  - `suffix` (`v1/spec_decode/suffix_decoding.py`) est SuffixDecoding d'Arctic Inference ;
  - **aucun ne se combine au MTP** ; il n'y a pas de proposeur composite.
- **Les deux ne vivent que dans le Model Runner V1** (`v1/worker/gpu_model_runner.py`, l. 603-642 et 4778-4832).
  - Le V2, celui qui sert notre MTP de Gemma 4 (`v1/worker/gpu/spec_decode/__init__.py`, `Gemma4Speculator`) et
    qu'exige le rejeu forcé, les déclare non pris en charge (`config/vllm.py`, l. 2928-2934). Demander `suffix` ou
    `custom_class` fait retomber vLLM sur le V1 ;
  - la classe maison du V1 ne reçoit que les lignes de tokens du lot (`propose(sampled_token_ids, num_tokens_no_spec,
    token_ids_cpu)`), sans identifiant de requête : elle ne sait pas quand une requête finit.
- **Donc l'hybride exige un spéculateur V2 maison** qui enveloppe `Gemma4Speculator` :
  1. le MTP propose ses 3 tokens (GPU) ;
  2. on les copie sur le CPU, et l'index de suffixes prolonge la chaîne à partir d'eux ;
  3. le tout est vérifié en un pas.

  Points durs, à faire sur la carte :
  - la longueur fixe du brouillon (`num_speculative_tokens`), avec les graphes CUDA : 8 positions, dont 3 du MTP ;
  - la synchronisation GPU vers CPU des 3 tokens à chaque pas ;
  - le MTP qui ne doit dérouler que 3 de ces positions.

  C'est un greffon de 1 à 2 jours, pas un réglage.

## 2. Le proposeur et la simulation (Mac)

- **Le proposeur** (`ProposeurSuffixes`, bibliothèque standard) :
  - un index global des requêtes finies, mis à jour à leur fin et borné (les plus anciennes sortent, retrait exact) ;
  - un index local de la requête en cours (prompt propre, puis tokens confirmés) ;
  - contextes de 3 à 12 tokens, le plus long d'abord ; token suivant gardé s'il a au moins 50 % de probabilité. C'est
    la règle d'E3, et chaque token porte sa probabilité.
- **Ce qu'on simule** :
  - le MTP est tiré comme E3 (acceptation cumulée 90,3 / 79,6 / 71,3 %), **indépendant des suffixes** ;
  - l'acceptation des suffixes est exacte : comparée aux tokens réellement générés ;
  - le hasard est le même pour toutes les politiques.

| Politique (16 tokens au plus ; 8 au plus) | Tokens par pas | Brouillon vérifié moyen | Réalisable ? |
|---|---|---|---|
| MTP seul | 3,31 (mesuré au service : 3,41) | 3 | oui |
| Suffixes seuls | 3,36 ; 3,08 | 8,2 ; 4,6 | oui |
| Le meilleur des deux après coup (borne d'E3) | 5,30 ; 4,81 | 10,7 ; 6,3 | **non** : on ne sait qu'après vérification |
| Choix par la confiance des suffixes avant vérification | 4,66 ; 4,23 | 10,6 ; 6,2 | oui |
| **Chaîne : le MTP, prolongé par les suffixes** | **5,69 ; 4,96** | **9,1 ; 5,6** | oui (spéculateur V2) |
| Confiance, puis chaîne | 5,16 ; 4,58 | 11,9 ; 6,8 | oui |

- **CPU** : 36 à 47 µs par proposition en Python. Pour un lot de 40 séquences, cela fait 1,5 à 3 ms par pas de
  106 ms. À sortir du chemin critique, ou à porter en C++ (Arctic Inference l'est).
- **Mémoire** : 113 Mo pour l'index de 1 482 requêtes (1,5 ko par token généré, en Python). Avec 10 000 requêtes
  gardées, la valeur par défaut de vLLM, environ 0,8 Go de RAM.
- **Justesse** : le décodage spéculatif glouton rend **exactement** les tokens du décodage glouton, quel que soit le
  brouillon. Le test `TestJustesse` le vérifie sur un modèle jouet, avec des brouillons faux, justes, mélangés, vides
  et ceux de l'index. L'index ne change que le nombre de pas.

## 3. Le gain prédit

Par le modèle d'E3 (`debit_v14`, MTP au plafond de 64, base 10 781 clients/h) ; tau recalé sur le MTP mesuré (3,41) :

| Chaîne | Pas mesuré, coût par séquence inchangé (optimiste) | **Modèle analytique, le calcul des tokens vérifiés compté** | Coût par séquence proportionnel aux tokens vérifiés (prudent) |
|---|---|---|---|
| 8 tokens au plus | ×1,12 | **×1,086** (lot 40, pas de 152 ms) | ×1,00 |
| 16 tokens au plus | ×1,16 | ×1,084 | ×0,93 |
| Confiance, 16 au plus | ×1,11 | ×1,006 | ×0,81 |

- **Avec l'agent allégé**, on obtient les mêmes rapports : ×1,087 pour la chaîne à 8, au modèle analytique.
- **Recommandation** : la chaîne à 8 tokens au plus, environ **×1,09** (de ×1,00 à ×1,12 selon le coût de
  vérification). Au-delà de 8, le pas plus long mange le gain. Le choix par la confiance ne gagne rien une fois la
  vérification comptée.
- **Ce qui peut le réduire** :
  - l'indépendance supposée du MTP et des suffixes. Sur un texte répétitif, les deux réussissent ensemble ; la chaîne
    y gagne, mais le surplus mesuré d'E3 (« prudent ») le divise par deux ;
  - les clients hors scénario. Sur 20 % des tours, E3 compte le surplus ×0,55 ; le gain devient environ ×1,07.
- **Le coût d'un pas qui vérifie 6 à 9 tokens par séquence** est l'inconnue n° 1. Il se mesure en 15 minutes sur la
  carte, au banc de santé, avec `num_speculative_tokens` 3 puis 8, sans changer de proposeur.

## 4. La justesse sur la carte

- **Le rejeu forcé refuse le décodage spéculatif** (`_validate_trace_replay`). On reprend la méthode de la marche
  MTP :
  - l'accord glouton, token par token, contre le moteur sans spéculation (`charge/accord_glouton.py`) ;
  - puis le rejeu forcé des tokens du candidat sous la configuration de référence (`outils/rejeu_force.py marges`),
    avec la règle des trois bruits.
  La chaîne ne doit pas faire plus de désaccords francs que le MTP seul.
- **Avant tout** : le banc de santé du pas à 8 tokens vérifiés (§ 3).
