# Plan de l'optimisation « impossible à battre » (E3 v21 et v22, 10/11/2026, à sec)

> Demande de l'orchestrateur (10/11) : pousser l'optimisation jusqu'à ce qu'il ne reste plus rien à trouver, avant une seule campagne officielle, à la fin, sur la meilleure configuration. Ce plan ne dépense rien. Les chiffres sont marqués [S] (mesuré ou lu à la source), [C] (calculé) ou [H] (hypothèse).
> Données relues : les `rapport.json` et `journal.jsonl` de toutes les séances H100 chargées (09 et 10/11), les quatre enregistrements `rejeu/conversations.jsonl`, `outils/modele_capacite.py` (v14) et la source de vLLM 0.32.0.

## 0. En une page

- **Où on en est** : la configuration finale (MTP, bloc gardé) vaut **10 798 clients/h** (règle corrigée du § 6). La limite physique est de **39 852** (27 %). Avec un MTP parfait, elle est de **55 831** (19 %).
- **Le bilan d'un pas** (§ 2) : à 177/min, un pas de décodage dure **47,1 ms** [S]. Une carte qui tournerait à sa bande passante et à son calcul affichés le ferait en **21,8 ms** [C]. Le reste se répartit ainsi :
  - le préremplissage recalculé pour rien (7 ms) ;
  - la lecture du cache, deux fois plus lente que l'idéal (7,6 ms) ;
  - les poids (4,8 ms) ;
  - le préremplissage utile fait à 46 % du calcul crête (5 ms).
  Trois inconnues ne se tranchent qu'au profileur : le temps hors carte, le coût du brouillon et la part du cache servie par le L2.
- **La mesure sans robots** (§ 1) : une charge rejouée et figée, faite des 200 conversations enregistrées avec leurs tokens. Les arrivées suivent le même calendrier de Poisson. Chaque appel est rejoué à ses tokens de prompt, avec sa longueur de sortie imposée. Coût : 0 $ de robots, environ 1,35 $ de carte par configuration, contre environ 10 $ avec les robots.
  - **Écart prédit avec les robots : 2 % au plus** [C].
  - **Critère de recalage : 3 % au plus sur la limite de chacune des 4 configurations déjà mesurées, et le même classement.**
- **99 % de la limite est impossible** (§ 2.4). Même un programme qui ne fait que copier la mémoire n'en tire que 93 % de la bande passante [S, STREAM]. Le plafond physique, avec les meilleurs noyaux partout et calcul et mémoire parfaitement recouverts, est de **50 248 clients/h** : 90 % de la carte parfaite avec MTP (P′ = 55 831).
- **Ce que les meilleurs atteignent** [S, § 2.4] :
  - un service complet : 50 à 72 % de son optimum (NanoFlow, 2025), et vLLM environ le tiers ;
  - un décodage seul : 78 % de la bande passante (mégakernel de Hazy Research), quand vLLM et SGLang plafonnent à 50 %.
  Avec ces rendements, composant par composant, notre forme vaudrait **33 830 clients/h** (85 % de P) [C].
- **Notre cible chiffrée** :
  - **16 000 clients/h** dans le budget (40 % de P, 47 % du plafond « meilleur publié ») ;
  - au-delà, environ 31 000 (78 % de P), c'est-à-dire les meilleurs rendements publiés partout, ce qui demande des noyaux qui n'existent pas encore pour Gemma 4 (mégakernel, préfixe partagé).
- **La recherche est conjointe** (§ 3.2) : tous les leviers à la fois, en optimisation bayésienne à plusieurs fidélités. Fidélité basse : le banc des pas, 10 min. Fidélité moyenne : le palier rejoué, 37 min. Haute fidélité : les robots, pour les 2 meilleures seulement. Le modèle de capacité sert d'a priori.
- **« Il ne reste rien » se démontre contre la part irréductible** (§ 2.4), ligne par ligne du bilan. Une ligne est fermée quand l'écart qui reste à son plancher physique est inférieur à 2 % du pas, ou quand on y atteint déjà le meilleur rendement publié pour ce type de noyau. Sinon, l'écart est écrit avec ce qu'il coûterait.
- **Coût** (§ 4) : **environ 54 $**, dans les 67 $ qui restent (200 − 98 − 35 de campagne). Le kernel de préfixe partagé, un autre moteur et les poids en 4 bits demanderaient de 30 à 45 $ de plus.
- **Prédiction écrite avant : de 13 000 à 16 000 clients/h** au bout du plan [C], soit 33 à 40 % de la limite physique.
- **Innovation spécialisée** (§ 6), mesurée gratuitement sur notre trafic :
  - le préfixe commun fait **54 %** des octets de cache lus au décodage ;
  - la moitié des 8-grammes générés ont déjà été écrits dans une autre conversation ;
  - le squelette des appels d'outils fait 24 % des tokens générés ;
  - environ 46 tokens par appel sont recalculés aux frontières des blocs, en plus de ce que les tokens imposent.

  **Le meilleur rapport gain sur coût, sans perte, est le recalcul aux frontières des blocs** (×1,12 prédit, environ 2 $). Viennent ensuite l'ordonnanceur qui connaît l'échéance de chaque tour, puis le préfixe lu une fois et la spéculation hybride (suffixes et MTP).

  **Aucune piste seule ne mène à 60 % de P.** Les pistes sans perte mènent à environ 42 %, et toutes les pistes ensemble à environ 51 %. Passer 60 % demande en plus un préremplissage à 75 % du calcul et la fin des 13 % que le modèle n'explique pas.

## 1. La mesure de débit sans robots

### 1.1 Pourquoi elle peut suivre les robots

Avec les robots, la forme du travail ne bouge presque pas d'une configuration à l'autre. Sur 29 paliers du même agent (référence, hôte, gabarit, base, moteur, FP8, MTP, option), lus dans les `rapport.json` [S]. Le 110/min des marches 3 est écarté : il a été coupé, avec 1,97 tour par client.

| Grandeur | Plage sur les 29 paliers |
|---|---|
| Appels par tour | 2,07 à 2,08 |
| Tokens générés par appel | 51,0 à 51,5 |
| Tours par client | 3,49 à 3,53 |
| Tokens d'entrée par appel | 6 283 à 6 304 |

- **Écart de forme : moins de 1 %**, quelle que soit la configuration. Ce qui change, c'est la façon dont le service traite ce travail : tokens recalculés, cache, lot. Le service le refait de lui-même sur une charge rejouée.
- **Les robots se reproduisent bien** [S] : le moteur à 104/min donne un tour p95 de 9,52 s le 09/11 au soir et de 9,49 s le 10/11, dans deux séances. Cela fait moins de 0,5 % sur la limite. Un écart plus grand entre rejeu et robots sera donc visible.
- **Les enregistrements** [S] : 4 fichiers `rejeu/conversations.jsonl` (marches 2, 3, 4 et avant gel), même gabarit (`c86277cb…`), environ 1 470 appels chacun.
  - Celui d'avant gel : 200 conversations, 1 482 appels, 6 scénarios à parts égales (33 ou 34 chacun).
  - En moyenne par appel : prompt de 6 298 tokens et 51,3 tokens générés, comme sous les robots (6 286 et 51,2 à 177/min).
  - Les quatre jouent les mêmes tâches avec la même graine. Il y a donc 200 conversations distinctes, pas 800.

### 1.2 Ce qu'on rejoue, et comment

**Une conversation rejouée** (une par arrivée du calendrier) :
1. **Arrivée** : le calendrier de Poisson de la graine, celui des robots. On prend la conversation enregistrée de la même tâche, à défaut une du même scénario.
2. **Chaque appel** : `/v1/completions`, en flux, avec :
   - le prompt donné en tokens (`prompt_token_ids` de l'enregistrement) ;
   - `max_tokens = min_tokens = len(token_ids)` et `ignore_eos = true` ;
   - température 0.
   Le travail est donc le même d'une configuration à l'autre, au token près.
3. **Le modèle génère librement** dans cette longueur. Le contenu est celui qu'il écrirait de lui-même, presque toujours celui de l'enregistrement : l'acceptation du MTP reste naturelle. C'est pourquoi on n'utilise **pas** `trace_decode_token_ids` : vLLM 0.32 le refuse avec le décodage spéculatif (`_validate_trace_replay`, `input_processor.py`), et l'API HTTP ne l'expose pas.
4. **Enchaînements** :
   - appel suivant : à la fin de l'appel, plus le délai d'outil du protocole (300 ms) ;
   - tour suivant : à la fin du tour, plus la latence du robot tirée de sa loi mesurée (médiane 1,4 à 2,0 s selon le palier [S]), plus la pause G4, calculée par `reflexion.temps` sur les textes enregistrés (`conversations-texte.jsonl`) ;
   - tout est tiré d'une graine.
5. **Un client unique** : cinq chiffres propres au client (un token chacun, 100 000 combinaisons) sont insérés juste après le préfixe commun à tous les premiers appels (5 578 tokens [S]), dans tous les appels de cette conversation.
   - Le partage du préfixe reste celui des vrais clients, et le cache de la conversation sert à ses appels suivants.
   - Deux clients qui rejouent la même conversation ne se servent jamais du cache l'un de l'autre. Le § 7.9 le contrôle.
   - `cache_salt` de vLLM ne convient pas : il casserait aussi le partage du préfixe de 5 578 tokens.
6. **Analyse** : `charge/analyse.py` telle quelle, sur le même journal (tours, appels, sondes). Les conditions du § 7 s'appliquent, sauf § 7.10, sans objet sans robots.

**Ce qui reste différent des robots, et ce que cela coûte** [C] :

| Différence | Effet attendu sur la limite |
|---|---|
| Sel de 5 tokens, prérempli une fois par conversation (0,7 token par appel, contre 214) | −0,3 % |
| Longueur imposée : si le modèle se serait arrêté plus tôt, il continue (sur les environ 25 % de conversations qui bifurquent) | ±0,5 %, dont l'effet sur l'acceptation du MTP |
| 200 conversations reprises environ 10 fois par palier, contre des conversations neuves | variance plus faible, biais nul attendu |
| Latence du robot tirée de sa loi, pas jouée | 0 sur le débit d'arrivée (elle n'allonge que la conversation) |
| **Total** | **2 % au plus** |

### 1.3 Le recalage, sur nos paliers existants

Les quatre configurations déjà mesurées avec les robots sont rejouées aux mêmes débits, avec la même chauffe (240 s) et la même fenêtre (600 s) :

| Configuration | Paliers robots (tour p95 ; premier token p99) [S] | Limite robots |
|---|---|---|
| Moteur | 95/min 9,09 s ; 104/min 9,52 s ; 114/min 10,86 s | 6 455 |
| MTP | 154/min 5,49 s ; 171/min 8,49 s (2,12 s) | 10 150 |
| MTP + option (finale) | 177/min 6,36 s (1,27 s) ; 197/min 17,24 s (6,19 s) | 10 798 |
| Agent allégé + MTP + option | 196/min 5,39 s (1,14 s) ; 218/min 8,43 s (2,63 s) | 12 523 |

- **Critères, écrits d'avance** :
  - 3 % d'écart au plus sur chaque limite ;
  - le même classement des quatre ;
  - l'acceptation du MTP à 1 point près (80,4 %) ;
  - les tokens recalculés par appel à 5 % près, palier par palier (ils montent avec la charge : 246 puis 272 pour le MTP).
- **Si le recalage échoue sur une configuration** : on publie l'écart. La recherche continue sur le rejeu, mais toute décision entre deux configurations séparées de moins de deux fois l'écart passe par les robots.
- **L'agent allégé** a besoin de son propre enregistrement : 200 conversations au calme, environ 0,10 $ de robots, 15 min de carte.
- **Bonus gratuit** : on calcule aussi chaque palier sur la seule première moitié de la fenêtre (300 s), pour valider les paliers courts de la fidélité moyenne (§ 3.2).

### 1.4 Ce qu'il faut écrire (Mac, 0 $)

- **E2** : un mode « rejeu » du générateur (`charge/moteur.py`). Un `fabrique_robot` qui rend les messages enregistrés et tire la latence ; un `jouer_tour` qui envoie les appels enregistrés en tokens. Même journal, même analyse. Tests à sec contre le faux serveur, dont :
  - le sel ;
  - l'ordre des appels ;
  - `min_tokens` et `ignore_eos` transmis ;
  - l'absence de cache au-delà du préfixe entre deux clients de la même conversation.
- **E2** : enregistrer les tokens (`return_token_ids`) dans **toutes** les séances avec robots, pas seulement dans l'enregistrement : c'est gratuit, et le réservoir de conversations grossit.
- **E3** : le banc des pas (§ 3.2) et la cascade du modèle (§ 2.3) en code, `outils/modele_capacite.py`, avec tests.

## 2. Le bilan : où va chaque milliseconde

### 2.1 Un pas de décodage à 177/min (configuration finale, palier validé)

Mesuré [S, `m3-sansdrop/p177/rapport.json`] :
- lot de 19,15 séquences ;
- 13,8 ms par token et par séquence ;
- 3,41 tokens par pas.

Un pas dure donc **47,1 ms**, préremplissages intercalés compris. Le modèle recalé (v14) en attribue **30,3 ms** au décodage (15 ms + 0,80 ms × 19,15) et **16,8 ms** au préremplissage (36 %).

Les octets et le calcul [C, `outils/modele_capacite.py`, `config.json` de Gemma 4 31B] :
- **Poids lus à chaque pas** : 29,3 milliards de paramètres linéaires en FP8, plus la tête de sortie en BF16 (262 144 × 5 376), soit **32,1 Go**, donc 9,6 ms à 3,35 To/s.
- **Cache lu par séquence** : 50 couches glissantes (819 Ko par token × 1 024) et 10 couches pleines (82 Ko par token × 6 286), soit **1,35 Go**, donc 0,40 ms par séquence.
  - **52 % de ces octets sont le préfixe partagé**, relu par chaque séquence : vLLM 0.32 a retiré l'attention en cascade (`gpu_model_runner.py`, l. 531 : « cascade attention has been removed »).
- **Préremplissage** : 21,4 appels/s × 214 tokens = 4 584 tokens/s, soit 216 tokens par pas.
  - Un token coûte 58,6 GFLOP de linéaires en FP8 et 5,8 GFLOP d'attention en BF16, soit **35,5 µs à la crête**.
  - D'après l'enregistrement [S], un appel suivant doit préremplir 139,7 tokens. Ce sont surtout les résultats d'outils et le message du client. Mais **17,5 d'entre eux sont des tokens que l'agent venait de générer, rendus autrement par le gabarit** : 58 % des appels n'en perdent aucun, les autres en perdent 20 à 120.
  - Le reste du recalcul vient des blocs (le cache ne garde que les blocs pleins, de 32 tokens) et, avec le MTP, des tokens acceptés au dernier pas.

| Poste | Aujourd'hui | Idéal (carte à 100 %) | Atteignable publié | Récupérable | Comment |
|---|---|---|---|---|---|
| Poids (32,1 Go) | 14,4 ms [C, k_dec 1,5 calé] | 9,6 ms | 10,7 ms (90 % de la bande passante [S, kernel-plan § 2.4]) | **3,7 ms** | graphes CUDA, GEMM FP8 à petit lot, poids pré-quantifiés par canal, ou poids en 4 bits (moitié d'octets) |
| Brouillon MTP (3 passes de la tête) | environ 0,6 ms [C, reste de l'ordonnée] | ? | ? | < 0,6 ms | `num_speculative_tokens`, tête à centroïdes |
| Cache et coût par séquence | 15,3 ms [C, pente 0,80 ms × 19,15] | 7,7 ms | 8,6 ms | **6,7 ms**, et jusqu'à 4 ms de plus si le préfixe est lu une fois | noyau d'attention, **kernel de préfixe partagé**, FP8 réparé |
| Préremplissage utile (environ 124 tokens par appel) | environ 9,8 ms [C] | 4,5 ms | 6,4 ms (70 % du calcul crête [H]) | **3,4 ms** | `max_num_batched_tokens`, noyau du préremplissage |
| Préremplissage recalculé (environ 90 tokens par appel) | environ 7,0 ms [C] | 0 | 0 à 2 ms | **5 à 7 ms** | gabarit qui rend l'historique comme il a été généré (17,5), blocs (environ 46), tokens du MTP (27) |
| Hors carte (ordonnanceur, lancements, Python) | inconnu, compris dans les lignes du dessus | 0 | proche de 0 | **à mesurer** | ordonnancement asynchrone, graphes complets |
| **Pas entier** | **47,1 ms** [S] | **21,8 ms** | **environ 26 ms** (22 ms avec le préfixe partagé) | **environ 21 ms (45 %)** | |

**Ce que le profileur doit trancher** (étape R1, 25 min de carte) :
- `nsys` sur un palier rejoué à 177/min : temps par noyau et par pas (GEMM, FA3 et FA4, tête MTP, échantillonnage), trous entre les noyaux, part du pas sans calcul sur la carte ;
- `ncu` sur l'attention du décodage : octets lus en HBM contre octets demandés. C'est la part du préfixe servie par le L2 (50 Mo), restée inconnue depuis la v5 (`part_prefixe_hbm`). Si elle est proche de 1, le kernel de préfixe partagé vaut jusqu'à ×1,13 [C] ; la v5 l'avait écarté (×1,00 à ×1,03) sans cette mesure.

### 2.2 Le premier token, qui cède le premier

- À la finale, le premier token p99 franchit 2 s à 180/min, avant le tour p95 (183,7/min). C'est **2 %** [S].
- Le premier token dépend de l'ordonnancement : des morceaux de 4 096 tokens partagés avec le décodage, et une file servie dans l'ordre d'arrivée. Le modèle de capacité ne le calcule pas.
- **Leviers** : `max_num_batched_tokens`, `long_prefill_token_threshold`, la priorité aux conversations commencées (`scheduling_policy = priority`, avec une priorité par requête), l'ordonnancement asynchrone.

### 2.3 La cascade en clients/h, de la mesure à la carte parfaite [C, `debit_v14`, étapes cumulées dans cet ordre]

| Étape | Clients/h | Gain | Nature |
|---|---|---|---|
| Mesuré, règle corrigée (premier token) | 10 798 | | [S] |
| Tour p95 seul | 11 021 | ×1,02 | ordonnancement (§ 2.2) |
| Le modèle à la même configuration | 12 455 | ×1,13 | **non expliqué**, l'optimisme du modèle : à expliquer par le profileur |
| Préremplissage au calcul crête (k_pre 2,55 → 1) | 17 849 | ×1,43 | noyaux et réglages, en partie seulement |
| Rien de recalculé | 20 159 | ×1,13 | gabarit, blocs, MTP |
| Poids à 100 % de la bande passante | 21 131 | ×1,05 | noyaux, poids |
| Cache à 100 % de la bande passante | 26 018 | ×1,23 | noyau d'attention |
| Préfixe lu une fois par pas | 29 468 | ×1,13 | **kernel de préfixe partagé** |
| Place du cache doublée (FP8 réparé) et lot libre | 31 532 | ×1,07 | **kernel FP8 réparé** |
| Hôte parfait (préchargement, recouvrement calcul et mémoire) | 55 831 | ×1,77 | carte parfaite avec MTP (P′) : en grande partie hors d'atteinte |

- Les gains dépendent de l'ordre ; ils ne s'additionnent pas.
- La dernière ligne regroupe trois idéaux. Le § 2.4 les sépare : les rendements de 100 %, le recouvrement du calcul et de la mémoire, et le préchargement parfait.
- **Ce qui est atteignable** : environ 45 % du pas (§ 2.1), dont le tiers par des réglages et le reste par des noyaux.

### 2.4 La cible réaliste, et ce qui est irréductible

**Ce que les meilleurs atteignent, publié** :

| Quoi | Rendement | Source |
|---|---|---|
| Lecture pure de la mémoire, H100 (STREAM Triad) | 3,13 To/s, **93 %** de 3,35 | NVIDIA, *GH200 Superchip Benchmark Guide* (tableau STREAM du DGX H100) [S] |
| Décodage complet, mégakernel, Llama-1B, lot de 1 | **78 %** de la bande passante ; vLLM et SGLang **50 % au plus** | Hazy Research, *Look Ma, No Bubbles!* (27/05/2025) [S] |
| Décodage complet, vLLM, Llama-70B FP8 sur 4 H100, lot de 32 | **32 %** de la bande passante | *RPU : a Reasoning Processing Unit*, arXiv 2602.18568 [S, préprint] |
| Décodage complet, lot de 1, Qwen-2.5-7B | **27 %** | arXiv 2605.30571 [S, préprint] |
| Attention au préremplissage (FlashAttention-3) | **75 %** du calcul BF16 (740 TFLOP/s) ; environ 1,2 PFLOP/s en FP8 (61 %) | Shah et al., arXiv 2407.08608 [S] |
| Multiplication de matrices sur H100 | **80 à 90 %** du calcul crête | même article, qui le cite [S] |
| Service complet, débit sans contrainte de latence | **50 à 72 %** de l'optimum théorique ; 1,91 fois les meilleurs services, dont vLLM et TensorRT-LLM | NanoFlow, OSDI 2025, arXiv 2408.12757 [S] |
| MLPerf Inference v4.1, Llama 2 70B, DGX H100 | 3 066 tokens/s par carte, soit environ **22 %** du calcul FP8 crête | résultat 4.1-0043, rapporté par Microsoft Azure [S, divisé par 8 cartes] ; FLOP calculés [C] |

**Où nous en sommes, mesuré de la même façon** (définition de ForgeMegakernel, arXiv 2609.12379 : octets lus par pas / temps / 3,35 To/s ; la tête de sortie liée est comptée une fois) :
- **57 %** de la bande passante sur la partie décodage du pas (58 Go en 30,3 ms) ;
- **37 %** sur le pas entier, préremplissages compris [C, données du § 2.1].
On est donc déjà au-dessus de vLLM et SGLang sur le décodage publié, mais loin du mégakernel.

**Les plafonds de notre forme** [C, `outils/modele_capacite.py`, carte parfaite modifiée une hypothèse à la fois] :

| Plafond | Clients/h | Part de P′ | Part de P |
|---|---|---|---|
| P′ : carte parfaite avec MTP (100 % partout, recouvrement et préchargement parfaits) | 55 831 | 100 % | 140 % |
| **Physique** : 93 % de la bande passante, 90 % du calcul, recouvrement parfait | **50 248** | **90 %** | 126 % |
| Le même, sans recouvrement du calcul et de la mémoire | 43 917 | 79 % | 110 % |
| Le même, sans préchargement parfait du cache depuis l'hôte | 39 752 | 71 % | 100 % |
| **Meilleur publié par composant** : 78 % de la bande passante, 75 % du calcul, sans recouvrement ni préchargement | **33 830** | 61 % | 85 % |
| Le même, avec le préfixe relu par chaque séquence (vLLM 0.32, sans attention en cascade) | 31 264 | 56 % | 78 % |
| **Nous** (configuration finale, règle corrigée) | **10 798** [S] | **19 %** | **27 %** |

- **Le préchargement ne compte que sans recouvrement** : avec le recouvrement, le plafond physique est le même avec ou sans lui (50 248).
- **P n'est pas le bon dénominateur pour une configuration avec MTP**. Le protocole la définit sans décodage spéculatif (§ 9) ; avec le MTP, une configuration peut dépasser P. On publie donc les deux.

**La part irréductible, ligne par ligne** (c'est contre elle que « il ne reste rien » se démontre) :

| Part | Irréductible ? | Plancher | Raison |
|---|---|---|---|
| Lecture des poids et du cache | en partie | **93 %** de la bande passante | STREAM [S] : rien ne lit la HBM plus vite |
| Calcul du préremplissage | en partie | **90 %** du calcul crête | meilleures multiplications de matrices [S] |
| Recouvrement du calcul et de la mémoire | **non** | 0 | NanoFlow le fait sur une seule carte [S] ; vLLM 0.32 ne le fait pas |
| Préchargement du cache | **non**, s'il y a recouvrement | 0 | voir plus haut |
| Temps hors carte (ordonnanceur, lancements, Python) | **non** | proche de 0 | le mégakernel retire les trous entre noyaux [S] ; avec vLLM, il reste ce que les graphes CUDA et l'ordonnancement asynchrone laissent (à mesurer, R1) |
| Préremplissage recalculé | **non** | 0 | une carte parfaite ne recalcule rien ; un bloc de 32 tokens arrondi est un choix de vLLM, pas de la carte |
| Tour < 10 s, délai d'outil de 300 ms, réflexion des clients, patience | **oui** | — | **déjà dans P et P′** : ces règles fixent le lot de la carte parfaite, et ne font pas partie de l'écart |
| Premier token p99 < 2 s | **oui** | aujourd'hui 2 % [S] | la seule règle du protocole qui ne soit pas dans P ; son coût à la carte parfaite est inconnu |
| Qualité (MTP exact, astérisque du FP8, −3 points au plus) | **oui** | — | elle écarte les leviers qui changent la réponse plus que le protocole ne le permet |

**La démonstration de « il ne reste rien »**. Pour chaque ligne du bilan du § 2.1, on écrit trois nombres :
- le temps mesuré au profileur ;
- le plancher irréductible, calculé avec 93 % de la bande passante et 90 % du calcul ;
- le meilleur rendement publié pour ce type de noyau.

Une ligne est **fermée** si :
- (a) l'écart à son plancher fait moins de 2 % du pas ;
- ou (b) on y atteint le meilleur rendement publié, et le dépasser demande un noyau qui n'existe pas ;
- ou (c) l'écart est écrit, avec ce qu'il coûterait (un noyau à écrire, avec sa prédiction et son prix).

La recherche s'arrête quand toutes les lignes sont fermées. Le chiffre publié dit alors : « X % de P′ ; l'écart restant se décompose ainsi, et voici ce qu'il coûterait ».

## 3. L'espace des réglages et la méthode

### 3.1 Les leviers

Notés : effet attendu, coût d'un essai, et si le levier change les nombres (donc le rejeu forcé et la qualité au calme, § 8 du protocole).

| Famille | Levier (vLLM 0.32.0 sauf mention) | Valeurs | Effet attendu | Essai | Nombres changés ? |
|---|---|---|---|---|---|
| Spéculatif | `num_speculative_tokens` | 2, 3 (aujourd'hui), 4, 5 | ±5 % [H] : l'acceptation à la 3e position est de 71 %, la 4e coûte une passe | palier rejoué | non (glouton exact) |
| | drafteur `dspark` (`gemma4_dspark.py`, brouillon en un bloc avec tête de confiance) | si un point de contrôle existe pour Gemma 4 31B | inconnu [H] | lecture à 0 $, puis palier | non |
| | `disable_eagle_block_drop` | fait (D1) | | | |
| Ordonnanceur | `max_num_batched_tokens` | 2 048, 4 096 (aujourd'hui), 8 192, 16 384 | jusqu'à ×1,11 au préremplissage [C, v14] ; joue sur le premier token | palier | non |
| | `long_prefill_token_threshold` | 0, 512, 1 024 | premier token p99 | palier | non |
| | `max_num_seqs` | 48, 64 (aujourd'hui), 96, 128 | ×1,01 sans place de plus [C] ; plus avec le FP8 réparé | palier | non |
| | ordonnancement asynchrone (`async_scheduling`) | auto, vrai | retire le temps hors carte entre deux pas | palier | non |
| | `scheduling_policy = priority` (priorité aux conversations commencées) | fcfs, priority | premier token p99 | palier, et le code de l'agent (champ `priority`) | non |
| | `stream_interval` | 1, 4 | temps CPU du serveur | banc des pas | non |
| Graphes et compilation | `cudagraph_mode` | FULL_AND_PIECEWISE (aujourd'hui), FULL_DECODE_ONLY | trous entre noyaux | banc des pas | non |
| | tailles capturées (`cudagraph_capture_sizes`) | couvrir 64 × 4 tokens du MTP | idem | banc des pas | non |
| | `flash_attn_max_num_splits_for_cuda_graph` | 8, 16, 32 (aujourd'hui) | attention à petit lot | banc des pas | à peine (bruit de découpe) |
| Attention | moteur d'attention (FA4 partout, FA3, Triton, FlashInfer) | | ±5 % [H] | banc des pas | à peine |
| Poids | FP8 en ligne par tenseur (aujourd'hui), point de contrôle FP8 par canal ou par bloc | | GEMM plus rapides [H] | banc des pas, puis palier | oui |
| | **poids en 4 bits** (W4A16, Marlin ou Machete ; la config `qat-w4a16` de `rejeu_force.py`) | | poids 32 → environ 17 Go : −6,6 ms par pas, ×1,05 [C, `debit_v14`] | palier, qualité | **oui** |
| | NVFP4 | | pas de cœurs FP4 sur H100 | écarté | |
| Cache | FP8 de vLLM | ×0,96 mesuré | écarté | | |
| | **FP8 réparé** (kernel, page de dépense prête) | | ×1,08 prédit [C, v18] | séance K0 à K4 | oui |
| | `gpu_memory_utilization` 0,92 → 0,95 | | +2,2 Gio de cache : ×1,00, la place ne limite pas à ce débit [C] | palier | non |
| | hôte : taille, connecteur simple ou natif | 400 Gio (aujourd'hui) | décidé (§ 2 du protocole) | | |
| | `kv_cache_memory_bytes` | | même effet que la ligne d'au-dessus | | |
| Recalcul | gabarit qui rend l'historique comme il a été généré | | 17,5 tokens par appel de moins : ×1,04 [C] | Mac, puis palier | **oui** (l'entrée du modèle change) |
| | bloc de 16 tokens aux couches pleines | | bloc de 32 imposé par l'égalisation des pages | lecture à 0 $ | |
| Kernels maison | FP8 réparé | voir plus haut | ×1,08 | 12,50 $ | oui |
| | **préfixe partagé** (attention en cascade réécrite pour FA4) | | jusqu'à ×1,13 [C] si le L2 ne sert pas déjà le préfixe | environ 13 $ | à peine |
| | K = V (couches pleines) | | ×1,04 [C, v10] | | à peine |
| Agent | agent allégé (D2) | | ×1,11 à ×1,16 [S, § 5 du repérage] | qualité au calme, 45 min | oui (banc) |
| Autres moteurs | SGLang, TensorRT-LLM, LMDeploy | | inconnu ; dépend de leur prise en charge de Gemma 4 et de sa tête MTP | lecture à 0 $, puis environ 4 h de carte chacun | oui |

### 3.2 La méthode : une recherche conjointe sur tous les leviers

**Pas de marches.** On ne règle pas un levier après l'autre : les leviers interagissent. Par exemple, `num_speculative_tokens` change la taille utile du lot, donc la valeur de `max_num_batched_tokens` et du plafond de séquences. On cherche donc directement la meilleure combinaison.

**L'espace** : toutes les lignes du § 3.1, ensemble.
- **Choix** : méthode spéculative et nombre de tokens (MTP de 2 à 5, `dspark` s'il existe) ; moteur d'attention ; précision des poids (FP8 en ligne, FP8 par canal, W4A16) ; cache (BF16 ou FP8 réparé) ; mode des graphes ; ordonnancement asynchrone ; politique de l'ordonnanceur ; agent (normal ou allégé) ; gabarit d'historique.
- **Nombres** : `max_num_batched_tokens` (de 2 048 à 16 384), `max_num_seqs` (de 32 à 128), `long_prefill_token_threshold`, `gpu_memory_utilization`, nombre de découpes de l'attention.
- **Contraintes écrites d'avance** : les combinaisons que vLLM refuse sont retirées sans essai (exemple : le FP8 réparé n'existe qu'avec FA4). Un levier qui change les nombres n'entre dans le chiffre qu'après le rejeu forcé (§ 8) et la qualité au calme, faits seulement pour les 2 ou 3 meilleures combinaisons.

**L'algorithme : une optimisation bayésienne à plusieurs fidélités**, de la famille BOHB ou SMAC, pour les espaces mêlant choix et nombres.
1. **A priori** : la limite prédite par `modele_capacite`, alimentée par les mesures de fidélité basse. Le modèle statistique (forêt aléatoire ou processus gaussien) apprend le rapport entre mesure et prédiction.
2. **Fidélité basse, le banc des pas** (10 min par combinaison) : 16 combinaisons tirées par hypercube latin sur les leviers de vitesse du pas (méthode spéculative, attention, poids, cache, graphes, découpes). Chaque essai rend les courbes du pas et du préremplissage, donc une limite prédite pour **toutes** les valeurs des leviers de l'ordonnanceur à la fois.
3. **Fidélité moyenne, le palier rejoué** (37 min) : l'algorithme choisit à chaque tour la combinaison complète (vitesse et ordonnanceur ensemble) d'amélioration espérée par heure de carte la plus haute. Il réduit de moitié les candidats à chaque étage (*successive halving*). 14 évaluations.
4. **Haute fidélité, les robots** : les 2 meilleures combinaisons, avec leur qualité au calme et leur rejeu forcé.

- **Les kernels entrent dans la même recherche** : le FP8 réparé devient un choix de l'espace dès qu'il a passé ses contrôles de justesse (K0 à K3 de la page de dépense). Son essai de débit (K4) est absorbé par la recherche.
- **La règle d'arrêt** est celle du § 2.4 : toutes les lignes du bilan fermées. En pratique, la recherche s'arrête aussi quand deux étages de suite n'améliorent pas le meilleur de plus de 2 %, le double du bruit mesuré.

## 4. Le coût et l'ordre

Carte à environ 2,20 $/h ; robots à environ 0,00037 $ la conversation [S, kernel-plan § 2.13].

| Étape | Quoi | Carte | Robots | Coût |
|---|---|---|---|---|
| R0 | Mac : mode rejeu (E2) ; banc des pas, cascade et plafonds en code (E3) ; espace et contraintes de la recherche ; lecture de la source (dspark, async, blocs) ; lecture de SGLang et TensorRT-LLM | 0 | 0 | **0 $** |
| R1 | Recalage : 4 configurations rejouées, 2 à 3 paliers de 600 s chacune ; enregistrement de l'agent allégé ; profileur (`nsys`, `ncu`) ; banc des pas de la finale | 4,5 h | 0,10 $ | **10 $** |
| R2 | Kernel FP8 réparé, contrôles de justesse seulement (K0 à K3 de la page de dépense de la v18) | 2,6 h | 0 | **6 $** |
| R3 | Recherche conjointe, fidélité basse : 16 combinaisons au banc des pas | 2,7 h | 0 | **6 $** |
| R4 | Recherche conjointe, fidélité moyenne : 14 paliers rejoués | 8,6 h | 0 | **19 $** |
| R5 | Rejeu forcé et qualité au calme des 2 ou 3 meilleures, si elles changent les nombres | 1,5 h | 0,30 $ | **3,50 $** |
| R6 | Confirmation des 2 meilleures par les robots (3 paliers courts chacune) | 2 h | 6,60 $ | **11 $** |
| **Total** | | **environ 22 h** | **environ 7 $** | **environ 54 $** |

- **Dans le budget** : 54 $ sur les 67 $ qui restent, soit environ 13 $ de marge. L'enveloppe kernel couvre R2.
- **Points à Amir** : tous les 25 $ (`CLAUDE.md`), donc au milieu de R4, puis après R6.
- **Ordre et raison** :
  - R1 d'abord : sans recalage, aucune mesure rejouée ne vaut rien, et le profileur ouvre ou ferme les lignes du bilan ;
  - R2 avant la recherche : le FP8 réparé doit y entrer comme un choix ;
  - R3 et R4 ensemble, en une seule recherche ;
  - R6 en dernier, et la campagne officielle (35 $) juste après, sur la combinaison confirmée.

**Ce qui demanderait plus, sur un nouvel accord écrit** :

| Quoi | Gain prédit | Coût | Condition pour le proposer |
|---|---|---|---|
| Kernel de préfixe partagé (attention en cascade pour FA4) | jusqu'à ×1,13 [C] | environ 13 $ | le profileur de R1 montre le préfixe relu depuis la HBM |
| Poids en 4 bits (W4A16) avec qualité et rejeu | ×1,05 [C] | environ 5 $ | qualité au calme à −3 points au plus |
| Un autre moteur (SGLang ou TensorRT-LLM), s'il prend en charge Gemma 4 et le MTP | inconnu | 8 à 10 $ chacun | lecture de R0 favorable |
| Recalage aux longueurs officielles (900 s) | précision | environ 5 $ | si R1 laisse un doute sur les paliers courts |
| **Total possible** | | **environ 30 à 45 $** | |

## 5. Ce que ce plan change ailleurs

- **Le protocole** : le gel est repoussé. Le protocole v7 reste la référence de la campagne. Un palier rejoué n'est jamais un chiffre officiel : il ne sert qu'à choisir.
- **Le § 14 du protocole** : la prédiction de ce plan (13 000 à 16 000 clients/h) y entre avant R1.
- **Le modèle de capacité** : il gagne le premier token (file de l'ordonnanceur), qui manque aujourd'hui et coûte 2 %. Son optimisme de 13 % se corrige avec le profileur de R1.

## 6. L'innovation spécialisée : ce que notre trafic a de particulier

### 6.1 Ce que les données montrent (Mac, 0 $)

Mesuré sur `reperage-gel-h100-20261110-1306/rejeu/conversations.jsonl` : 200 conversations, 1 482 appels, 76 016 tokens générés. Les tokens sont lus avec le tokenizer de Gemma 4 du Mac. Script : `e3-plan-innovation/specialise.py` dans les notes partagées, avec `vocab.json` tiré de `~/.cache/agent-sous-charge/tokenizers/gemma-4-31b/tokenizer.json` [S].

| Mesure | Valeur | Ce qu'elle dit |
|---|---|---|
| Préfixe commun à tous les clients | **5 578 tokens**, sur 6 298 de contexte moyen | |
| Part du préfixe commun dans les octets de cache lus au décodage | **53,7 %** (couches pleines 85,7 %, glissantes 33,3 %) | relu par chaque séquence, à chaque pas : piste (a) |
| 8-grammes générés déjà écrits dans une conversation précédente | **51 %** | réponses très répétitives : piste (b) |
| Suffixes seuls, simulés hors ligne (corpus des conversations déjà vues et prompt propre) | 2,40 / 2,73 / 2,94 / 2,98 tokens par pas pour 4 / 8 / 16 / 32 proposés | moins que le MTP (3,41 mesuré, 3,32 simulé) |
| **Suffixes et MTP, le meilleur des deux à chaque pas** | **4,53** (8 proposés) et **4,86** (16 proposés) | borne haute : elle suppose les deux indépendants |
| Tokens dans les appels d'outils | 38,7 % des tokens générés ; **squelette** (nom, clés, ponctuation) **24,1 %**, valeurs 14,6 % | piste (c) |
| Longueur des sorties | 51,3 tokens par appel en moyenne, médiane 47, 95e centile 88 ; texte 62,0, appel d'outil 41,3 | |
| Par scénario (moyenne ; 95e centile ; appels par conversation) | S1 54 ; 87 ; 7,1 · S2 45 ; 89 ; 6,3 · S3 47 ; 72 ; 6,6 · W1 59 ; **131** ; **10,2** · W2 46 ; 79 ; 7,4 · W3 51 ; 86 ; 6,9 | W1 a les réponses les plus longues et le plus d'appels |
| Canal de réflexion | vide dans les 1 482 appels | rien à gagner là |
| Tokens à préremplir par appel, au token près | **141** (dont 17,5 générés juste avant mais rendus autrement par le gabarit) ; vLLM en préremplit **187** | **environ 46 tokens par appel recalculés aux frontières des blocs** : piste (f1) |
| Part de ces 141 tokens dans un segment de 32 tokens déjà vu ailleurs | 19 % : le salut d'accueil, identique pour tous mais placé après la session du client, et des clés JSON des résultats d'outils | piste (f2) |

### 6.2 Les pistes, chiffrées

Gains prédits [C] par `debit_v14` sur la configuration finale (MTP, bloc gardé), en rapport. Rapportés au mesuré (10 798), ils donnent l'ordre de grandeur.

**Famille 1 : mêmes réponses exactes** (sans perte : le texte servi est celui du service de référence, au bruit de calcul près, contrôlé par le rejeu forcé du § 8 du protocole).

| Piste | Gain prédit | Coût | Risque | Sources |
|---|---|---|---|---|
| **(f1) Recalcul aux frontières des blocs** : 46 tokens par appel. Cause à lire dans la source à 0 $ : bloc partiel non mis en cache, égalisation des pages des couches pleines (32), fenêtre glissante. Correctif dans le gestionnaire du cache de vLLM | **×1,12** | lecture 0 $ ; correctif et un palier rejoué, environ 2 $ | moyen : code de vLLM ; la justesse se contrôle au rejeu | nos données ; `kv_cache_manager.py` |
| **(d) Ordonnanceur qui connaît l'échéance de 10 s de chaque tour** : priorité par requête = heure prévue du tour + 10 s, avec `scheduling_policy = priority` de vLLM 0.32. Le plus urgent passe d'abord (EDF) | ×1,02 à ×1,08 [H] : il retire au moins le coût du premier token (2 %) et recule le coude | Mac (l'agent pose `priority`), puis un choix de la recherche conjointe : environ 1 $ | faible | SCORPIO (arXiv 2505.23022, échéance la plus proche d'abord sur le premier token) ; FlowPrefill (arXiv 2602.16603) ; JITServe (arXiv 2504.20068) |
| **(a) Préfixe lu une fois pour tout le lot** (attention en cascade : le préfixe pour tout le lot en une passe, puis la partie propre, et fusion exacte des deux softmax) | **×1,07 à ×1,15** selon la part de la pente qui est vraiment de la lecture de cache (le profileur de R1 tranche) | kernel maison, environ 13 $ ; FlashInfer a des enveloppes en cascade, mais pas sûrement pour les têtes de 512 [H] | élevé : CuTe et FA4, comme le FP8 réparé ; justesse exacte en mathématiques | Hydragen (Juravsky et al., ICML 2024, arXiv 2402.05099 : ×3 de bout en bout avec un préfixe de 1 000 tokens et un lot de 1 000) ; ChunkAttention (arXiv 2402.15220) ; vLLM a retiré sa cascade en 0.32 |
| **(b1) Spéculation hybride, suffixes et MTP**, choisie à chaque pas | **×1,04 à ×1,10** (4,0 à 4,9 tokens par pas, 4,0 si les deux sont corrélés) ; jusqu'à ×1,12 si le surcoût de vérification reste nul | vLLM 0.32 n'a qu'une méthode à la fois (`suffix` demande Arctic Inference) ; point d'entrée : `custom_class_proposer.py`. Environ 4 $ de carte | moyen : temps CPU de l'arbre de suffixes, donc du temps hors carte | SuffixDecoding (Oliaro et al., NeurIPS 2025, arXiv 2411.04975 : ×5,3 sur AgenticSQL ; l'hybride y fait moins bien que les suffixes seuls) ; Arctic Inference (Snowflake : suffixes et spéculateur choisis à chaque pas, ×4 sur SWE-Bench) |
| (b2) Plus de tokens devinés (`num_speculative_tokens` 4 ou 5) | dans la recherche conjointe | 0 en plus | faible | |
| (b3) Tête MTP affinée sur nos conversations de développement (distillation du brouillon, pas de l'agent) | ×1,02 à ×1,04 [H] : acceptation de 80 % à 85 ou 90 % | états cachés de la cible, environ 1 h de carte, et une heure d'entraînement : environ 7 $ | faible pour les nombres (la vérification reste exacte) ; risque de sur-apprentissage aux tâches de développement | |
| (c) Saut des tokens imposés par la grammaire des appels d'outils (jump-forward) | ×1,01 à ×1,03 : le squelette fait 24 % des tokens, mais le MTP et les suffixes en devinent déjà la plupart | il faut un décodage contraint par la grammaire, absent de notre service ; SGLang l'a | faible, mais **presque sans perte seulement** : la grammaire retire les appels mal formés | LMSYS, « Fast JSON decoding with compressed finite state machine » (SGLang, 2024) [S, non relu] |

**Famille 2 : agent modifié** (le texte change : qualité au calme sur 360 conversations, rejeu forcé, et publication à part, comme le FP8 avec astérisque).

| Piste | Gain prédit | Coût | Risque | Sources |
|---|---|---|---|---|
| (e) Poids en 4 bits, W4A8 (INT4 converti en FP8 dans la multiplication, sur les cœurs FP8 de la H100) | ×1,05 : poids de 32 à 17 Go ; le décodage n'est plus le goulot avec le MTP | quantification et qualité : environ 5 $ | moyen : qualité | Cohere (noyaux W4A8 de Hopper intégrés à vLLM, 2026) ; QServe (arXiv 2405.04532, W4A8 en INT8, sur L40S) |
| (f3) Gabarit qui rend l'historique comme il a été généré (17,5 tokens par appel) | ×1,045 | Mac, puis qualité : environ 2 $ | moyen : l'entrée du modèle change | nos données |
| (f2) Salut d'accueil remonté dans le préfixe commun (environ 35 tokens par conversation) | ×1,01 | Mac et qualité | faible | nos données |
| (f4) Résultats d'outils compactés par l'agent avant le modèle (clés JSON abrégées, sans espaces) | ×1,05 à ×1,08 [H] | Mac (E1), qualité | moyen : l'agent lit moins bien | nos données (19 % de segments répétés, surtout des clés JSON) |
| (g) Distiller l'agent lui-même (un modèle plus petit) | grand, mais ce n'est plus Gemma 4 31B | hors sujet | la question du protocole change | |

### 6.3 Le classement, gain sur coût

| Rang | Piste | Famille | Gain | Coût | Gain par dollar |
|---|---|---|---|---|---|
| 1 | (f1) recalcul aux frontières des blocs | sans perte | ×1,12 | 2 $ | très haut |
| 2 | (d) ordonnanceur à échéance | sans perte | ×1,02 à ×1,08 | 1 $ | très haut |
| 3 | (b2) plus de tokens devinés | sans perte | dans la recherche | 0 | |
| 4 | (b1) hybride suffixes et MTP | sans perte | ×1,04 à ×1,10 | 4 $ | haut |
| 5 | (f3) gabarit de l'historique | agent modifié | ×1,045 | 2 $ | haut |
| 6 | (a) préfixe lu une fois | sans perte | ×1,07 à ×1,15 | 13 $ | moyen |
| 7 | (e) W4A8 | agent modifié | ×1,05 | 5 $ | moyen |
| 8 | (f4) résultats d'outils compactés | agent modifié | ×1,05 à ×1,08 | 2 $ et E1 | moyen |
| 9 | (b3) tête MTP affinée | sans perte | ×1,02 à ×1,04 | 7 $ | bas |
| 10 | (c) jump-forward | presque sans perte | ×1,01 à ×1,03 | autre moteur | bas |

- **Dans le plan à 54 $** : (f1), (d), (b2) et (b1) entrent comme choix de la recherche conjointe (§ 3.2). Coût en plus : environ 7 $, pris sur la marge de 13 $.
- **Sur un nouvel accord** : (a) (13 $), et la famille 2 avec sa qualité (environ 10 $).

### 6.4 Peut-on passer de 27 % à plus de 60 % de la limite physique ?

Cumul prédit par le modèle [C, `debit_v14`, rapporté au mesuré par le même facteur 10 798 / 12 455] :

| Ce qu'on cumule | Clients/h | Part de P (39 852) |
|---|---|---|
| Aujourd'hui | 10 798 | 27 % |
| Sans perte : (f1), (a) et (b1) à 4,5 tokens par pas | environ 14 400 | 36 % |
| + préremplissage à 1,8 fois l'idéal au lieu de 2,55 (morceaux de 8 192 tokens, FA4 au préremplissage) et plafond de 128 | environ 16 800 | **42 %** |
| + famille 2 : (f3), (e), et 19 % de tokens neufs en moins par (f2) et (f4) | environ 20 350 | **51 %** |
| + préremplissage à 75 % du calcul (le niveau de FlashAttention-3) et 4,9 tokens par pas | environ 23 400 | 59 % |
| + la fin des 13 % que le modèle n'explique pas (temps hors carte, ordonnancement : profileur de R1) | environ 26 900 | **68 %** |

**La réponse** :
- **aucune piste seule ne double le chiffre** ;
- les pistes spécialisées sans perte, avec les réglages, mènent à environ **42 %** ;
- **passer 60 % demande tout à la fois** : les pistes sans perte, la famille 2 (publiée à part), un préremplissage au niveau de FlashAttention-3, et la fin du temps que le modèle n'explique pas ;
- le **premier poste n'est pas spécialisé, c'est le préremplissage**. Avec le MTP, une carte parfaite passerait 75 % de son temps à préremplir (§ 2.4). C'est la ligne que le profileur de R1 doit ouvrir en premier.


## 7. Les clients imprévisibles : nos gains de prévisibilité sont-ils trop beaux ? (E3 v24)

Question d'Amir (10/11) : nos robots suivent un scénario ; de vrais clients sortent du sujet, se répètent, se trompent, bavardent. Les pistes qui vivent de la régularité des réponses, la spéculation hybride (b1) et la tête MTP affinée (b3), sont-elles surestimées ?

### 7.1 La régularité des réponses d'agent, même méthode pour tous les corpus [S]

Méthode, la même partout (`e3-clients-imprevisibles/repetition.py` dans les notes partagées) :
- au niveau des mots, puisque les corpus humains n'ont pas nos tokens ;
- 200 dialogues tirés au hasard, puis 800 ;
- « 8-grammes déjà vus » : part des suites de 8 mots de l'agent déjà écrites dans un dialogue précédent ;
- « mots par pas » : spéculation par suffixes simulée, 16 mots proposés au plus, à partir des réponses d'agent précédentes et du dialogue en cours.

Les corpus ont été téléchargés avec l'accord d'Amir (10/11), dans `~/.cache/agent-sous-charge/corpus/`.

| Corpus | Qui joue l'agent | Qui joue le client | 8-grammes déjà vus (200 ; 800) | Mots par pas (200 ; 800) |
|---|---|---|---|---|
| **Notre banc**, avec les appels d'outils | Gemma 4 31B | robots, sur scénario | **60 % ; 79 %** | **2,69 ; 3,56** |
| Notre banc, texte seul | Gemma 4 31B | robots | 60 % ; 76 % | 2,59 ; 3,46 |
| Notre banc, **après les 20 % de messages client les plus inattendus** (4-grammes jamais vus chez un client précédent : 94 %) | Gemma 4 31B | robots | — | **1,86** (contre 3,33 après les 20 % les plus attendus) |
| TWCS, Wells Fargo (Twitter, 2017) | **agents humains réels** | **clients réels** | 12,5 % ; 24 % | 1,37 ; 1,57 |
| TWCS, Chase | agents humains réels | clients réels | 19 % ; 35 % | 1,40 ; 1,65 |
| TWCS, Citi (300 dialogues seulement : l'API a coupé) | agents humains réels | clients réels | 20 % ; 23 % (300) | 1,45 ; 1,51 (300) |
| ABCD (ASAPP, NAACL 2021), sans les actions | agents humains formés à une politique | travailleurs du clic, sur scénario | 11 % ; 18 % | 1,22 ; 1,31 |
| Taskmaster-1, Magicien d'Oz (Google, 2019) | humains | humains | 8 % ; 18 % | 1,24 ; 1,35 |
| MultiWOZ 2.1 | humains | humains | 5 % ; 9 % | 1,21 ; 1,29 |

**Ce que ça dit** :
- **Les agents humains sont 3 à 12 fois moins répétitifs que le nôtre** (5 à 20 % de 8-grammes déjà vus, contre 60 %). Les plus réguliers sont les agents de banque de Twitter, qui ont leurs formules (« envoyez-nous un message privé »). C'est la borne basse annoncée : un agent IA est plus régulier qu'un humain.
- **Même après les messages de client les plus inattendus, notre agent reste plus régulier qu'un humain** : 1,86 mot par pas, contre 1,2 à 1,4. Il redemande l'identité, répète la politique, recadre avec les mêmes formules. Il perd quand même environ 45 % de son avance (de 2,55 à 1,86, au-dessus de 1).
- **La régularité monte avec l'historique** (de 200 à 800 dialogues, partout) : un service réel, avec des millions de conversations derrière lui, en verrait plus que nos mesures.
- **Limites** : TWCS se limite à trois banques, en anglais, en 2017 (Citi sur 300 dialogues), et un corpus humain ne dit rien de la façon dont un agent IA répond à un client réel. La mesure la plus proche de la question reste la troisième ligne, sur nos propres données.

### 7.2 La part réaliste de clients imprévisibles

**Aucune source publique ne chiffre directement la part de conversations hors scénario d'un assistant bancaire réel.** Ce qui existe :

| Source | Chiffre | Ce qu'il mesure |
|---|---|---|
| Glia, référentiel des assistants bancaires (éditeur) | « taux de compréhension » visé de **92 % et plus** | **au moins 8 %** de demandes non comprises, même chez les bons |
| Repères de « containment » en banque (éditeurs : Alhena, LiveChatAI) | **50 à 70 %** des conversations résolues sans humain | **30 à 50 %** sortent du chemin prévu, ou de ce que l'assistant sait faire |
| Klarna, février 2024 (communiqué) | l'assistant traite **deux tiers** des conversations du service client | un tiers reste aux humains |
| Étude d'un assistant bancaire (2020, citée par *Data Mining and Knowledge Discovery*, 2024) | **45 %** des clients abandonnent après un seul échange « sans progrès » | ces échanges sont fréquents |
| *Human vs. Agent in Task-Oriented Conversations* (SIGIR 2025, arXiv 2509.17619) | des clients simulés par un modèle se comportent **de façon nettement différente** de vrais clients | notre robot est un client idéalisé |

**Proposition [H]** : **20 % des tours de client hors scénario** (fourchette de 10 à 30 %) : digressions, répétitions, erreurs, bavardage.
- 8 % est le plancher de ce qu'un bon assistant ne comprend pas ;
- 30 à 50 % des conversations bancaires sortent de ce que l'assistant résout seul ;
- tous les tours d'une conversation difficile ne sont pas hors scénario.

### 7.3 Les prédictions corrigées de b1 et b3 [C, `debit_v14` ; tours hors scénario au niveau mesuré de la 3e ligne du § 7.1, ou au niveau humain dans la colonne pessimiste]

- **b1** (hybride suffixes et MTP) : le surplus sur le MTP vaut, selon l'hypothèse :
  - 1,21 token par pas, si les deux brouillons sont indépendants (optimiste) ;
  - 0,59 token par pas, s'ils sont corrélés (prudent).
  Sur les tours hors scénario, ce surplus est multiplié par 0,55 (notre agent après les messages inattendus), ou par 0,13 (niveau humain, pessimiste).
- **b3** (tête MTP affinée sur le trafic de développement) : 3,60 à 3,75 tokens par pas sur les tours dans le scénario, aucun gain sur les autres.

| Part hors scénario | b1 optimiste | b1 prudent | b1 pessimiste (prudent, niveau humain) | b3 |
|---|---|---|---|---|
| 0 % (nos robots) | ×1,10 | ×1,056 | ×1,056 | ×1,020 à ×1,034 |
| 10 % | ×1,098 | ×1,054 | ×1,052 | ×1,018 à ×1,031 |
| **20 % (proposé)** | **×1,095** | **×1,052** | **×1,048** | **×1,016 à ×1,028** |
| 30 % | ×1,091 | ×1,050 | ×1,043 | ×1,014 à ×1,025 |
| 50 % | ×1,083 | ×1,045 | ×1,034 | ×1,010 à ×1,018 |

**Les gains résistent** : à 20 % de clients hors scénario, b1 perd moins d'un point sur douze, et b3 environ 0,5 point. Avec le MTP, le décodage n'est plus le goulot (§ 2.4), donc la prévisibilité pèse peu sur le chiffre.

En revanche, **des clients imprévisibles changent tout le travail** : conversations plus longues, plus de tours, d'autres préremplissages. Cet effet-là n'est pas dans ce tableau, et il touche toutes les configurations.

### 7.4 Comment l'intégrer : la recommandation

**Recommandation : une analyse de sensibilité mesurée, sans changer la population du gel.**
1. **La population officielle reste celle du banc** (robots sur scénario, τ³-bench banking_knowledge). Raisons :
   - aucune donnée réelle ne permet de caler une part hors scénario : toute valeur serait choisie, pas mesurée ;
   - des robots hors scénario changent ce que le banc juge (réussite des tâches, actions graves), donc la qualité et la comparaison avec τ³-bench ;
   - le gel approche, et ce changement devrait passer par une relecture.
2. **Une mesure de sensibilité, pour presque rien** :
   - un prompt de robot « hors scénario » (digressions, répétitions, erreurs, bavardage), écrit par E1 ;
   - 200 conversations enregistrées au calme pendant R1 (environ 0,10 $ de robots, 15 min de carte) ;
   - le rejeu sans robots (§ 1) en tire une part p de ce réservoir à chaque arrivée.
   - La meilleure combinaison de la recherche conjointe est rejouée à **p = 0, 20 et 30 %** (deux paliers en plus, environ 1,50 $). On publie le chiffre et le gain de b1 et b3 sous chaque part.
3. **Au § 15 du protocole** (« ce qu'on n'affirme pas »), une phrase : le chiffre vaut pour des clients qui suivent leur scénario ; la sensibilité à 20 et 30 % de tours hors scénario est publiée à côté.

**L'autre option**, des robots hors scénario dans la population officielle, vaudrait si l'on disposait de journaux réels pour caler la part, ce qui n'est pas le cas. Elle coûterait une relecture du banc et du protocole avant le gel, et rendrait le chiffre incomparable avec τ³-bench.

**Coût total de la recommandation : environ 2 $**, pris sur la marge du plan (13 $).

## 8. Contre-vérification du brainstorm de Fable, sur les données brutes (E3 v26, 10/11, 0 $)

Fichiers lus : `metrics-avant.prom` et `metrics-apres.prom` (histogrammes de vLLM, par marche), `service/vllm.log` (relevés de 10 s), `journal.jsonl` des six paliers du repérage d'avant gel, `config.json` de `google/gemma-4-31B-it-assistant` (Hugging Face, révision publique). Scripts : `e3-contre-fable/hors_carte.py` et `genou.py`, dans les notes partagées.

### 8.1 Les verdicts

| # | Affirmation de Fable | Verdict | Chiffre brut [S] |
|---|---|---|---|
| 1a | 0,30 s hors de la carte par appel | **confirmé** en moyenne | MTP seul, 154 et 171/min, 48 583 appels : premier token moyen côté client **0,553 s** = file du moteur 0,110 + préremplissage 0,153 (la carte) + **0,133** (du serveur d'API au cœur du moteur, et retour) + **0,157** (avant l'arrivée au moteur : gabarit, tokenisation, HTTP). Hors carte : **0,29 s** (0,26 à 0,33 selon la marche) |
| 1b | méthode : premier token moins 90 ms de carte | **réfuté** | la carte (file et préremplissage) prend **0,26 s** en moyenne, pas 90 ms |
| 1c | le premier token p99 est fait à 85 % de ce coût hors carte | **réfuté** | file du moteur au p99 : **1,25 s**, contre un premier token p99 de 1,87 s côté client. Et les attentes de la file sont surtout des chargements depuis l'hôte (« Deferred », « KV fetch in progress » dans `vllm.log`) |
| 1d | délai d'envoi côté client | négligeable | 0,9 à 2,1 ms en moyenne |
| 2a | 0,9 Go de fenêtre glissante par conversation | **à nuancer**, proche | calcul (`config.json`) : 50 couches × 16 têtes × 256 × 2 × 2 octets = 819 Ko par token, × 1 024 = **0,84 Go**, 0,87 avec l'arrondi aux pages. Les couches pleines : 82 Ko par token propre. Une partie de la fenêtre est le préfixe partagé. Mesuré (cache occupé / séquences en cours, paliers non débordés) : **0,75 à 0,80 Gio** (0,80 à 0,86 Go) |
| 2b | 37,3 Gio de cache, une quarantaine de séquences | **à nuancer** | 37,32 Gio (`vllm.log`) ; à 0,77 Gio, environ **48 séquences** |
| 2c | à 197/min : cache plein, carte à 63 %, 2 000 tokens par appel depuis l'hôte, environ 40 Go/s | **confirmé**, un peu plus bas | cache à **82 %** en moyenne, **98 %** au plus ; carte **68 %** ; hôte **1 722 tokens par appel** ; lien demandé **23 à 37 Go/s** (40 si chaque token rechargé coûtait aussi sa fenêtre) ; 25,7 requêtes en attente en moyenne (65 au plus, pas 121) |
| 2d | le genou vient de la mémoire et du lien | **confirmé, et plus fort que dit** | le premier token p99 suit l'occupation du lien simple (10 Go/s) palier par palier : 35 % → 1,00 s ; 44 % → 1,14 s ; 51 % → 1,27 s ; **74 % → 2,12 s (rejeté)** ; 105 % → 2,63 s (rejeté) ; plus de 230 % → 6,19 s |
| 3a | roofline : plancher de 29,5 ms sans recouvrement | **confirmé** | recalculé : 62 Go et 16,9 TFLOP par pas, à 93 % et 90 % |
| 3b | pas mesuré de 44 ms | confirmé | 47,1 ms en moyenne à 177/min (13,8 ms par token × 3,41) ; 44 ms avec la médiane |
| 3c | l'écart vient de trois passes de la tête MTP qui relisent la tête de sortie de 2,8 Go | **réfuté** | la tête `-assistant` a sa propre tête de sortie, de largeur **1 024** (262 144 × 1 024 × 2 = **0,54 Go**). Elle fait 4 couches, 469,5 millions de paramètres, et `use_ordered_embeddings: false`. Les trois passes lisent environ 2,8 Go en tout : **0,84 ms** à l'idéal, pas 3,4 ms. Le levier des « centroïdes » n'existe pas : ils sont désactivés dans la configuration |
| 3d | ordonnée de 27 ms, pente de 0,6 ms | à trancher au profileur | notre calage (15 ms + 0,80 ms par séquence) et le sien rendent tous deux les paliers. À 19 séquences, le nôtre met 7,6 ms d'excès dans la pente et 4,6 dans l'ordonnée |
| 4a | ordonnanceur à échéance ×0,95 | **confirmé dans le principe** | l'échéance du tour donne la plus longue marge au premier appel d'un tour neuf, donc le plus mauvais rang, alors que c'est le premier token qui cède. **Retiré de la recherche par défaut** |
| 4b | cascade ×1,04 au plus | **confirmé dans ce régime** | elle accélère le pas, pas le lien. Mes ×1,07 à ×1,15 supposaient une limite fixée par le pas. Elle redevient utile une fois le genou repoussé ; son banc de 5 min reste en R1 |
| 4c | le simulateur remplace la recherche conjointe à 14 paliers | **à nuancer** | il voit le genou que mon modèle ne voyait pas, mais trois de ses entrées sont à corriger (1b, 2a, et le lien jamais remesuré). **Décision : il sert d'a priori, recalé avec ces chiffres, et les paliers rejoués passent de 14 à 8** |
| 5a | `--kv-cache-memory` au maximum : ×1,10 | **confirmé**, plausible | vLLM propose lui-même **42,57 Gio** (« to fully utilize gpu memory ») contre 37,32, soit +14 % de place. Modèle v16 : **×1,07 à ×1,15**. L'option exacte est `--kv-cache-memory-bytes 45708258816` |
| 5b | coût hors carte ÷ 2,5 : ×1,10 | **réfuté comme gain** | les 0,29 s sont réels, mais ils ne font ni le genou ni la queue du premier token. Gain prédit : **×1,01 à ×1,03** (tour p95 −0,6 s et premier token p99 −0,2 s, sur des pentes de 0,54 et 0,25 s par client/min au genou). Peu cher, donc gardé |
| 5c | `--max-num-seqs` de 24 à 32 : ×1,02 à ×1,05 | **non vérifiable** sur nos données | aucun palier joué avec un autre plafond ; dans la recherche |
| 5d | lien de l'hôte à 25 Go/s : ×1,43 | **à nuancer fort** | la demande mesurée double tous les 8 à 16 clients/min (de 5,1 Go/s à 177/min à 23 ou 37 à 197). À 25 Go/s, le genou recule de 180 à **191 à 205/min : ×1,06 à ×1,14**. ×1,43 suppose une demande qui ne monte plus |

### 8.2 Ce que ça change à mon modèle (v16, `outils/modele_capacite.py`)

- **Mon modèle ne voyait pas le genou.** À 197/min, il prédisait 2,4 Go/s demandés au lien et 85 % du cache gardé sur la carte, contre 23 à 37 Go/s et 68 % mesurés. Sa limite (12 455) tenait d'un régime à 40 séquences que la carte n'atteint jamais. Fable a raison sur ce point (son § 2.4).
- **v16 ajoute le genou du lien.** Il est calé sur les six paliers : demande = 5,1 Go/s × exp(pente × (λ − 177)), pente de 0,044 à 0,087, genou à 70 % du lien. La place et les octets par séquence décalent la courbe. La limite est le plus petit du pas (`debit_v15`) et du genou (`limite_v16`).
  - Il retrouve **10 838 à 11 052**, contre 10 798 à 11 021 mesurés.
  - Gains recalculés [C] :

| Levier | v15 (le pas seul) | **v16 (pas et lien)** |
|---|---|---|
| place 42,57 Gio | ×1,00 | **×1,07 à ×1,15** |
| cache en FP8 (octets / 2) | ×1,08 (v18) | **×1,15**, puis c'est le pas qui borne |
| lien à 25 Go/s | — | **×1,06 à ×1,14** |
| f1 | ×1,085 | **×1,00 à ×1,02** tant que le lien borne ; ×1,085 une fois le genou repoussé |
| place, connecteur natif, FP8 réparé et f1 ensemble | — | **environ 14 600 (×1,35)** |

### 8.3 Ce que ça change au plan

1. **R1 mesure d'abord les trois nombres du genou**, avant toute recherche :
   - le débit effectif du lien (`nvbandwidth` et compteurs du connecteur, palier par palier) ;
   - les octets par séquence (cache occupé / séquences en cours) ;
   - un palier à 177 puis 197/min avec `--kv-cache-memory-bytes 45708258816`.
2. **L'ordre des pistes s'inverse** : d'abord repousser le genou (place, FP8 du cache, lien), puis les pistes du pas (f1, cascade, spéculation, préremplissage), qui ne paient qu'une fois le genou passé.
   - Le FP8 de vLLM **tel quel, sous le MTP**, à 177 et 197/min (1,50 $), passe avant le FP8 réparé : il fallait un pas rapide, il faut maintenant de la place.
3. **La recherche conjointe** (`outils/recherche_conjointe.py`, v26) :
   - nouveaux leviers : `cache_gio`, `connecteur`, `frontal`, `ids_tokens` ;
   - son a priori a maintenant le genou ;
   - l'échéance est retirée par défaut (×0,95) ;
   - 8 paliers rejoués au lieu de 14 : environ 8 $ d'économie, gardés en marge.
4. **Cible inchangée** : 13 000 à 16 000 clients/h. Celle de Fable (18 000) suppose ×1,43 pour le lien et ×1,10 pour le hors-carte, que les données ne soutiennent pas.

## 9. Le scénario « niveau DeepSeek » (E3 v27, 11/11, 0 $)

Question d'Amir : « des ingénieurs de DeepSeek tripleraient ça ».

Méthode, sur deux outils qui ne voient pas la même chose :
- **le simulateur de Fable** (`outils/sim_ordonnanceur_fable.py`) rejoue les 3 740 conversations du palier 177 ; je l'ai recalé avec le coût hors carte mesuré (§ 8 : la carte prend 0,26 s du premier token, pas 0,09). Script : `e3-niveau-deepseek/scenarios.py` ;
- **le modèle v16**, qui prend le plus petit du pas et du genou du lien ;
- et les sources.

Le simulateur recalé donne 11 437 pour aujourd'hui (mesuré : 10 798). On lit donc ses résultats **en rapports** à cette base.

### 9.1 (A) Gemma 4 31B gardé, attaque frontale de la mémoire

**Ce qui existe vraiment sur Hopper** [S, source de vLLM 0.32.0, `config/cache.py`] :
- **FP8 du cache** : servi par FA3 et FA4. Mesuré sans MTP : −13 %, à cause de la granularité de 128 tokens. Le FP8 réparé est prêt à sec.
- **4 bits du cache** : `int4_per_token_head` (moteur d'attention Triton seulement), `turboquant_*` (FA2), `ultraquant_4bit` (son propre moteur). Tous déquantifient dans le noyau, sur des chemins plus lents que FA4.
- **NVFP4** : il n'a pas de cœurs de calcul sur Hopper (c'est Blackwell) ; vLLM l'émule.
- **La qualité attendue** :
  - FP8 : presque sans perte ;
  - 4 bits : presque sans perte dans les articles (KIVI : LongBench de Mistral-7B à 43,53 en 4 bits contre 42,43 en 2 bits ; KVQuant : moins de 0,1 de perplexité en 3 bits) ;
  - 2 bits : perd sur le raisonnement.
  - Tout passe par l'astérisque et la qualité au calme (360 conversations).

**Le lien de l'hôte** :
- PCIe Gen5 x16 : **64 Go/s par sens**, en théorie [S, NVIDIA, *Hopper Architecture In-Depth*] ;
- le connecteur simple de vLLM : environ **10 Go/s vus par une requête** [S, mesuré le 09/11] ;
- IBM Research : **50 Go/s** avec le connecteur de vLLM [S, cité par `kernel-plan.md`] ;
- LMCache : je n'ai trouvé aucun chiffre en Go/s publié pour l'hôte.
- Le connecteur natif (copies groupées, mémoire épinglée, asynchrone) est mesuré par la R1 d'E2 : la fourchette retenue est de 25 à 50 Go/s [H].

**La politique des conversations au repos** [C] :
- **recalculer est exclu** : refaire la fenêtre de 1 024 tokens coûte 68 TFLOP, soit environ 69 ms de carte par tour. À 250/min (14,6 tours/s), c'est toute la carte. Le simulateur de Fable casse dès 160/min avec le recalcul ;
- **recharger depuis l'hôte coûte peu** : la fenêtre fait 0,84 Go en BF16, 0,42 en FP8, 0,21 en 4 bits, soit 8 à 34 ms de lien, recouvrables par le calcul ;
- **règle** : sortir vers l'hôte, ne jamais recalculer, garder les couches pleines sur la carte (59 Mo par séquence), précharger dès l'arrivée du message du client.

**Ce qui est propre à Gemma** [S, `config.json`] :
- `attention_k_eq_v` sur les couches pleines : vLLM range quand même K et V. N'en ranger qu'un retire 41 Ko par token, soit environ 30 Mo par séquence et 228 Mo de préfixe (×1,04, v10) ;
- **aucun partage du cache entre couches** dans le 31B (`num_kv_shared_layers` : 0). Seuls les petits modèles E de la famille en ont ;
- réduire la fenêtre (1 024 → 512) diviserait par deux les 0,84 Go, mais c'est le modèle qui change (famille 2, qualité inconnue).

**Le cumul** :

| Ce qu'on cumule | Simulateur recalé (× sur 11 437) | Modèle v16 | Ce qui borne ensuite |
|---|---|---|---|
| Place 42,57 Gio | 12 021 (×1,05) | ×1,07 à ×1,15 | le lien |
| FP8 du cache + place | 13 742 (**×1,20**) | 13 394 (×1,24) | **le tour p95** (lot de 14, pas de 40 ms) |
| Cache en 4 bits + place (noyau 35 % plus lent par séquence [H]) | 12 640 (×1,11) | 13 860 (×1,28) | le tour p95 : le noyau plus lent coûte plus que la place ne rapporte |
| Lien à 25 Go/s seul | 13 914 (×1,22) | ×1,06 à ×1,14 | le tour p95 |
| FP8 + lien à 50 + place | 13 748 (×1,20) | 13 394 | le tour p95 |
| **FP8 + lien 50 + place + 128 séquences + τ 4,5 + pas −5 ms + hors carte ÷ 2,5** | **16 518 (×1,44)** | 18 132 (préremplissage k_pre 1,8) à 21 134 (k_pre 1,33) | **le pas, dans un tour de 4 appels en série** |
| Tout au niveau publié (pente du cache 0,40 ms, ordonnée 10,4 ms, préremplissage à 75 %) | — | 22 742 (×2,11) | le pas |

**La leçon** : la mémoire et le lien ne sont le goulot qu'**en premier**. Dès qu'on leur donne de l'air (FP8 et place, ou lien plus rapide), le simulateur bute sur **le tour p95**, à un lot de 12 à 15 et un pas de 36 à 40 ms.
- Un tour du p95 enchaîne environ 4 appels. Chacun coûte son premier token, environ 15 pas de décodage et un outil.
- Le protocole impose donc environ 85 tokens par seconde **à chaque client**, et la carte ne peut pas grossir son lot sans allonger son pas.
- C'est la différence avec DeepSeek (ci-dessous).

### 9.2 (B) Pourquoi DeepSeek va si haut

**Leurs chiffres** [S, DeepSeek, *Open Source Week, Day 6*, 27 et 28/02/2025], par nœud de 8 H800 :
- 73,7k tokens d'entrée par seconde, cache compris, et 14,8k tokens de sortie par seconde ;
- soit **1 850 tokens de sortie par seconde et par carte**, et 9 200 d'entrée.

**Les nôtres** [S, 177/min] : **1 095 tokens de sortie par seconde** et **134 500 d'entrée** (dont 97 % servis par le cache), sur **une** H100, avec un modèle dense de 31B.
- Nous sommes donc à **59 % de leur sortie par carte**.
- Mais chacun de nos clients reçoit environ **72 tokens par seconde** (13,8 ms par token). DeepSeek sert ses utilisateurs à environ 20 tokens par seconde [H : ordre de grandeur rapporté par les comptes rendus de leur billet, non vérifié dans le texte d'origine].

**Ce qui fait leur débit, et si cela se transpose** :

| Ce qu'ils font | Effet | À une H100 avec Gemma 4 31B ? |
|---|---|---|
| **MLA** (attention à latent compressé) : environ 70 Ko de cache par token pour 61 couches | des lots de centaines de séquences | **non sans changer le modèle**. Gemma range 901 Ko par token (0,84 Go de fenêtre par séquence). Des conversions MHA vers MLA existent, avec réentraînement : famille 2, travail de recherche |
| **MoE** : 37B actifs sur 671B, experts répartis sur 18 nœuds au décodage | des multiplications à gros lot par expert, peu de calcul par token | **non** : Gemma 31B est dense. C'est le scénario C |
| **Désagrégation** du préremplissage et du décodage, parallélisme d'experts | chaque carte fait un seul métier, à son rendement | **non** : une seule carte |
| **Débit par utilisateur lent** (environ 20 tokens/s) | des lots énormes | **non sous notre protocole** : 4 appels en série dans un tour de 10 s imposent environ 85 tokens/s par client |
| **MTP** (1 token deviné, environ 85 à 90 % acceptés) | ×1,8 au décodage | **déjà fait** (3 tokens, 3,41 par pas) |
| **FP8** partout, noyaux DeepGEMM et FlashMLA | rendement de calcul | en partie : poids FP8 déjà ; DeepGEMM pour les poids FP8 par blocs, à essayer dans le banc des pas |
| **Recouvrement** calcul et communication (deux micro-lots) | le pas cache ses transferts | **oui en principe** (recouvrement calcul et mémoire, comme NanoFlow) ; pas dans vLLM 0.32 |
| **Cache sur disque** (3FS, 56 % de succès) | moins de préremplissage | **déjà fait**, sur l'hôte (97 % des tokens d'entrée servis par le cache) |

**Réponse à Amir** : leur ×3 vient du modèle (MLA, MoE) et de la grappe, et d'un service plus lent par utilisateur. Rien de cela ne se transpose à Gemma 4 31B sur une H100 sous nos règles, sauf ce qui est déjà fait (MTP, FP8, cache) et le recouvrement.

### 9.3 (C) Un autre modèle ouvert, conçu pour l'inférence, non chinois

| Modèle (novembre 2026) | Architecture | Cache par token [C] | Qualité outils [S, chiffres de l'éditeur] | Gain prédit [C, coin de table] | Risque |
|---|---|---|---|---|---|
| **Gemma 4 26B-A4B** (Google) | MoE : 25,2B au total, **3,8B actifs**, 128 experts dont 8 actifs ; même motif de fenêtre glissante ; tête MTP (Google, SGLang) | **225 Ko** (25 couches glissantes × 8 têtes × 256, et 5 pleines × 2 × 512), soit **4 fois moins** ; 0,21 Go de fenêtre par séquence | τ2 **68,2 contre 76,9** pour le 31B (−8,7 points, carte du modèle) | **×1,8 à ×2,4** (19 000 à 26 000) : préremplissage 7,7 fois moins cher, cache 4 fois plus petit, mais presque tous les experts lus à chaque pas (environ 26 Go contre 32) | qualité (−8,7 points annoncés) ; noyaux MoE à petit lot sur H100 |
| gpt-oss-120b (OpenAI) | MoE : 117B, **5,1B actifs**, MXFP4, fenêtre de 128 sur une couche sur deux | environ 37 Ko par token propre : minuscule | τ-bench retail 67,8, airline 49,2 (raisonnement « high ») | **×1 à ×2** [H] : 62 Go de poids lus par pas, pas de MTP officiel, et des tokens de raisonnement qui allongent le tour | qualité en français inconnue ; format de sortie différent |
| Nemotron 3 Nano 30B-A3B (NVIDIA) | hybride Mamba-2 et MoE, **6 couches d'attention seulement** | quasi nul (états Mamba constants) | τ2 moyen **49,0** | grand sur le papier | **qualité** : 28 points sous Gemma 4 31B (chiffres d'éditeurs, harnais différents) |
| Nemotron 3 Super 120B-A12B | hybride Mamba, LatentMoE, MTP | petit | τ2 airline 56,25 | — | ne tient pas sur 80 Go en FP8 (120 Go) ; en 4 bits, de justesse |

**Les limites physiques révisées** [C, `limite_physique`] :

| Scénario | P (sans spéculation) | P′ (MTP) |
|---|---|---|
| Gemma 4 31B, cache FP8 permis (aujourd'hui) | **39 852** | 55 831 |
| Gemma 4 31B, cache en 4 bits permis | **57 999** | 55 831 (59 482 à τ 4,5) : avec le MTP, la carte parfaite n'est plus bornée par le cache |
| Gemma 4 26B-A4B | environ **95 000** [C, coin de table : décodage ×0,75 et préremplissage ÷7,7 sur la répartition de P du 31B ; notre modèle ne sait pas calculer le MoE] | environ 130 000 |

**Tripler 13 000, c'est 39 000 : la limite physique actuelle de Gemma 4 31B.** Avec le 26B-A4B, ce serait environ 40 % de sa limite : le niveau de NanoFlow (50 à 72 % de l'optimum) le permet en principe, mais rien de mesuré ne le soutient aujourd'hui.

### 9.4 La cible maximale défendable

| Configuration | Cible défendable | Part de P | Ce qui la soutient |
|---|---|---|---|
| Gemma 4 31B, mêmes réponses, avec cache FP8 (astérisque) | **16 000** (fourchette 14 000 à 18 000) | 40 % | simulateur recalé ×1,44 sur la pile du § 9.1 ; modèle v16, 18 000 avec un préremplissage meilleur |
| + agent allégé (famille 2) | **19 000** | 48 % | −27 % d'appels par conversation, donc des tours plus courts |
| **Gemma 4 26B-A4B** (famille 2, autre modèle) | **20 000 à 26 000** à prédire, **à mesurer avant de l'écrire** | 20 à 27 % de sa P (95 000) | coin de table ; −8,7 points de τ2 annoncés |
| « Tripler » (32 000 et plus) | **non défendable aujourd'hui** | | il faudrait le MoE et 35 % de sa limite, sans mesure |

**Recommandation** :
1. garder la pile A dans R1 et la recherche conjointe. C'est elle qui fait la cible de 16 000 ;
2. **ajouter un essai court du Gemma 4 26B-A4B**, environ 4 $ :
   - son propre enregistrement, 200 conversations au calme (environ 0,10 $ de robots) ;
   - sa qualité au calme, 360 conversations ;
   - 3 paliers rejoués sans robots.

   Si sa qualité sur notre banc reste à 3 points du 31B, il devient la configuration « agent modifié » publiée à part, et la seule voie vers un ×2 ou plus.

## 10. Clients/h selon la règle de latence : le vrai arbitrage (E3 v28, 11/11, 0 $)

Simulateur de Fable recalé (§ 9), conversations du palier 177, de 60 à 1 000 clients/min par pas de 10. Les chiffres sont ramenés au mesuré : le simulateur donne +5,9 % pour la finale (11 437 contre 10 798), et on divise par ce facteur. La limite est le plus petit débit de franchissement des deux règles, par interpolation, comme au § 6 du protocole. Script et sorties : `e3-niveau-deepseek/latence.py`, `croisements.py`, `latence-*.json`, dans les notes partagées.

**Clients/h selon la règle** (entre parenthèses, la règle qui cède, le lot de décodage et les tokens par seconde que reçoit chaque client) :

| Tour p95 | Premier token p99 à 1 s | **à 2 s (le protocole)** | à 4 s |
|---|---|---|---|
| **Finale d'aujourd'hui** (MTP, bloc gardé, cache BF16, lien simple) | | | |
| 5 s | 9 746 (tour ; lot de 7 ; 133 tokens/s) | 9 746 | 9 746 |
| **10 s (le protocole)** | 10 764 (premier token) | **10 797** (premier token ; lot de 9 ; 117 tokens/s) | 10 816 |
| 15 s | 10 764 | 10 797 | 10 864 |
| 20 s | 10 764 | 10 797 | 10 864 |
| 30 s | 10 764 | 10 797 | 10 864 |
| **FP8 du cache + place de 42,57 Gio** | | | |
| 5 s | 9 637 | 9 637 | 9 637 |
| **10 s** | 11 960 (premier token) | **12 974** (tour ; lot de 14 ; 85 tokens/s) | 12 974 |
| 15 s | 11 960 | 13 620 (premier token ; lot de 18 ; 70 tokens/s) | 13 902 |
| 20 s | 11 960 | 13 620 | 14 204 (premier token ; lot de 21 ; 63 tokens/s) |
| 30 s | 11 960 | 13 620 | 14 204 |
| **Pile FP8 complète** (§ 9.1 : FP8, place, lien à 50 Go/s, 128 séquences, τ 4,5, pas −5 ms, hors carte ÷ 2,5) | | | |
| 5 s | 13 062 (tour ; lot de 7 ; 191 tokens/s) | 13 062 | 13 062 |
| **10 s** | 15 588 (tour) | **15 588** (tour ; lot de 12 ; 126 tokens/s) | 15 588 |
| 15 s | 15 901 (premier token) | 16 321 (tour ; lot de 15 ; 107 tokens/s) | 16 321 |
| 20 s | 15 901 | 16 581 (premier token ; lot de 18 ; 93 tokens/s) | 16 694 |
| 30 s | 15 901 | 16 581 | 17 039 (premier token ; lot de 20 ; 84 tokens/s) |

**Ce que la courbe dit** [D] :
- **Relâcher la règle ne rapporte presque rien** : de 10 à 30 s de tour et de 2 à 4 s de premier token, on gagne **+0,6 %** sur la finale, +9,5 % avec le FP8 et la place, +9 % sur la pile complète.
- **La resserrer coûte davantage** : à 5 s de tour, on perd 10 % sur la finale, 26 % avec le FP8 et la place, 16 % sur la pile.
- **Pourquoi** : la règle à 10 s est déjà au bord de la capacité de la carte.
  - Pour la finale, c'est une **falaise** : à 190/min, le tour p95 vaut 5,6 s ; à 200/min, 53 s. Le cache et le lien de l'hôte cèdent d'un coup (§ 8), et aucune règle plus lâche ne passe ce mur.
  - Une fois le mur de la mémoire repoussé (FP8, place, lien), la dégradation devient progressive. Mais le mur suivant est **le calcul du préremplissage** : à 250/min, il prend environ 59 % du temps de la carte, et 71 % à 300/min (37 appels/s × 214 tokens × 90 µs). La file grossit dès qu'on approche de la saturation, quelle que soit la règle.
- **L'écart avec DeepSeek n'est donc pas dans la règle de latence.** Servir nos clients à 20 tokens/s, comme DeepSeek, demanderait un lot 4 à 6 fois plus gros. La carte sature bien avant, d'abord en mémoire, puis en préremplissage. DeepSeek a la place (MLA : 13 fois moins de cache par token) et le calcul (MoE : environ 37B actifs, préremplissage désagrégé sur d'autres nœuds). La latence par client est leur variable d'ajustement, pas la cause de leur débit.

**Pour un CTO** : l'arbitrage n'est pas « plus de latence contre plus de clients » : de 10 à 30 s, on achète au plus 9 %. Le vrai arbitrage :
- **la mémoire par client** : cache FP8, puis un modèle à cache compressé, comme le 26B-A4B (4 fois moins par token) ;
- **le calcul par token prérempli** : un modèle à moins de paramètres actifs, ou un préremplissage plus efficace.

C'est là que se jouent les ×2 et au-delà, et ils passent par l'astérisque (FP8) ou par la famille « agent modifié » (autre modèle).

**Limites de la mesure** :
- [D] : simulateur, pas de mesure ;
- le coût du préremplissage y est linéaire (90 µs par token). Si de gros lots de préremplissage étaient plus efficaces, le mur du calcul reculerait [H] ;
- la falaise de la finale dépend du lien simulé à 10 Go/s, que la R1 réduite mesure.

## 11. Les prédictions de la séance « folie », écrites avant (E3 v29, 11/11, 0 $)

Séance validée par Amir (11/11) : Gemma 4 26B-A4B en tête, puis la pile du 31B (place du cache, FP8 sous le MTP). E2 la scripte. Les chiffres ci-dessous sont écrits **avant** ; la séance les confirmera ou les réfutera.

Outils :
- modèle v17 (`outils/modele_capacite.py`) : le 26B-A4B entre dans `ARCHIS["gemma26"]`, avec `limite_physique_26b` et `facteur_calcul_moe` ;
- simulateur de Fable recalé (§ 9), ramené au mesuré par le même facteur (11 437 / 10 798) ;
- script et sorties : `e3-niveau-deepseek/folie.py` et `folie.out`.

### 11.1 La limite physique P du 26B-A4B, depuis son `config.json`

`config.json` lu le 11/11 [S] :
- 30 couches : 25 glissantes (8 têtes KV de 256, fenêtre de 1 024) et 5 pleines (2 têtes KV de 512, K = V) ;
- 16 têtes de requête, largeur 2 816 ;
- à chaque couche, **un MLP dense de 2 112 et 128 experts de 704, dont 8 actifs** ;
- vocabulaire de 262 144, lié aux embeddings ;
- 25 805 936 206 paramètres (API de Hugging Face, vision comprise).

Le modèle les retrouve :
- 25,22 milliards de paramètres de texte ;
- 3,8 milliards actifs : 8 experts sur 128 (1,43), plus le dense (0,54), l'attention (1,11) et la tête de sortie (0,74) ;
- **204 800 octets de cache par token** sur les glissantes, et 20 480 sur les pleines, **4 fois moins que le 31B**.

Au décodage, tous les experts sont lus : à 80 tokens par pas, 127,3 experts sur 128 sont touchés. Le calcul ne compte que les 8 actifs : `facteur_calcul_moe` vaut 0,17.

| Limite physique (carte parfaite, protocole § 9) | Gemma 4 31B | **Gemma 4 26B-A4B** |
|---|---|---|
| P, cache FP8 permis | 39 852 | **183 525** (lot de 425, pas de 22 ms) |
| P, cache en 4 bits permis | 57 999 | 367 268 |
| P′, MTP (3,41 pour le 31B, 3,3 prédits pour le 26B) | 55 831 | 318 471 |

- La v16 bornait la recherche à 20 clients/s (72 000/h). **La v17 relève la borne.**
- Effet de bord trouvé : les « 72 000 clients/h » de Mistral (`kernel-plan.md`, § 0 et 2.3) étaient cette borne. Sa vraie limite est **95 993**, corrigée dans le plan du noyau. Cela ne change rien pour Gemma.
- Mon coin de table du § 9 (95 000) sous-estimait le 26B : il ne voyait pas que, sur une carte parfaite, le lot grandit tant que le cache tient, et que le cache du 26B est 4 fois plus petit.

### 11.2 Les prédictions

Seuils du protocole (10 s et 2 s). [D] : simulateur ; [C] : modèle ; [H] : hypothèse.

| # | Ce qui est mesuré | Prédiction | Fourchette | Ce qui réfute |
|---|---|---|---|---|
| 1 | **Lien de l'hôte**, `nvbandwidth`, hôte vers carte, mémoire épinglée | **52 Go/s** [H : 64 Go/s théoriques en PCIe Gen5 x16, 80 à 88 % en pratique] | 45 à 58 | sous 40 Go/s : le PCIe du pod est bridé (Gen4, x8, ou NUMA éloigné) |
| 2 | Lien vu par une requête : connecteur simple | **9 Go/s** [S : environ 9 Go/s le 09/11] | 7 à 11 | |
| 3 | Lien vu par une requête : connecteur natif | **28 Go/s** [H] | 20 à 40 | sous 15 Go/s : le connecteur natif n'apporte rien, et seuls le FP8 ou la place restent |
| 4 | **31B, place de 42,57 Gio** | **11 600** [D] (v16 : 11 550 à 12 400) | 11 000 à 12 400 | |
| 5 | **31B, place + FP8 de vLLM tel quel, sous le MTP** | **11 400** [D] : **pas mieux que la place seule**. Les 50 tokens recalculés de plus (granularité de 128) et une lecture du cache 10 % plus lente mangent la place gagnée | 10 800 à 12 500 | au-dessus de 12 500 : le surcoût du FP8 de vLLM est plus petit que mesuré sans MTP (−13 %) |
| 6 | **Acceptation du MTP du 26B** | **76 %** par token proposé, **3,30 tokens par pas** [H : 80,4 % et 3,41 pour le 31B ; une cible plus petite se devine un peu moins bien] | 70 à 82 % ; 3,1 à 3,45 | |
| 7 | **26B, MTP, cache BF16** | **44 000** [D], si le serveur d'API, le générateur et les outils suivent | 34 000 (noyaux MoE lents) à 50 000 | sous 30 000 avec le CPU du serveur d'API à 100 % : c'est le frontal qui borne (voir 11) |
| 8 | 26B, MTP, FP8 tel quel | **40 800** [D] : un peu moins que le BF16. Le cache ne borne plus (0,05 Go rechargés par appel), donc le FP8 ne rend rien et coûte son recalcul | 32 000 à 47 000 | |
| 9 | 26B **sans** MTP, BF16 | **20 500** [D] : chaque client n'a plus que 48 tokens/s, et le tour p95 borne plus tôt | 17 000 à 23 000 | |
| 10 | 26B sans MTP, FP8 tel quel | **18 900** [D] | 16 000 à 21 000 | |
| 11 | **Le frontal à ces débits** (serveur d'API de vLLM, un processus) | il sature entre **300 et 500 clients/min** (18 000 à 30 000/h) [H : 166 % de CPU pour vLLM à 177/min ; le simulateur ne le modélise pas] | | une limite du 26B au-dessus de 30 000 avec un seul serveur d'API |
| 12 | **Qualité au calme du 26B** (360 conversations, mêmes graines que le 31B) | **305/360 (85 %)** contre 331/360 (91,9 %) [H : échecs du τ2 de 23,1 % contre 31,8 %, rapportés à nos 8,1 %, puis 1 à 2 points de plus pour le français et le règlement] | 295 à 320 | au-dessus de 320 : **le 26B passe la règle des −3 points**. Probabilité estimée : environ 20 % |
| 13 | Forme du travail du 26B (appels par tour, tokens générés par appel) | celle du 31B : 2,07 appels par tour, 51 tokens par appel [H, supposé par le simulateur] | ±15 % | au-delà, les prédictions 7 à 10 se recalent sur la forme mesurée |

**En une phrase** : le 26B-A4B est prédit à **×4 sur le 31B** (44 000 contre 10 798) s'il n'est bridé que par la carte, ou à **×2 à ×2,8** (22 000 à 30 000) si c'est le frontal qui borne. Mais sa qualité est prédite sous la règle des −3 points. Le FP8 n'aide aucun des deux tant que la place du cache suffit.

### 11.3 Ce que le banc doit relever pour départager (pour E2)

1. **Le lien** : `nvbandwidth` (hôte vers carte et retour, mémoire épinglée et paginable) en début de séance ; les compteurs du connecteur par palier (octets chargés, durée par chargement) ; le connecteur simple et le natif.
2. **Par palier, pas par marche** : un relevé de `/metrics` au début et à la fin de **chaque fenêtre** (aujourd'hui, `metrics-avant.prom` et `metrics-apres.prom` mêlent deux paliers et leurs chauffes). Les histogrammes à relever : file, préremplissage, premier token, `e2e`, décodage. C'est ce qui sépare le temps de la carte du temps hors carte (§ 8.1).
3. **Les lignes de `vllm.log`** avec « Deferred » et « KV fetch » : l'analyse doit accepter ces champs. Mon premier lecteur les manquait, et voyait 2 relevés sur 60.
4. **Le CPU par processus** : serveur d'API, cœur du moteur, générateur du Mac, serveur d'outils. Pour la prédiction 11, et pour la règle « le générateur n'est pas le goulot » (§ 7.7) au-delà de 300 clients/min : le retard d'envoi p99 doit rester sous 50 ms.
5. **L'acceptation du MTP du 26B par position** (`spec.json`, comme pour le 31B).
6. **La forme du travail du 26B** : appels par tour, tokens générés et préremplis par appel. Elle recale le simulateur.
7. **La qualité au calme, appariée** : mêmes 90 tâches et mêmes graines que les 331/360 du 31B, différences tâche par tâche.
8. **Les robots ou le rejeu, au-delà de 300/min** : une conversation de robot coûte environ 0,00037 $. Un palier de 25 minutes à 800/min, c'est 20 000 conversations, soit **7,40 $ de robots** et 1,3 fois cette capacité chez le fournisseur. **Au-delà de 300/min, le rejeu sans robots** (§ 1) devrait jouer les paliers, et les robots seulement le palier qui décide, au plus bas débit utile.

## 12. Après la séance « folie » : ce qui change, et la prochaine séance (E3 v30, 11/11, 0 $)

Mesure : `mesures/folie-h100-11-11.md`.

**Ce qui change** :
1. **Le 26B-A4B est borné par le CPU du cœur du moteur, pas par la carte.**
   - À 372/min, la carte ne calcule que 58,5 % du temps, et le moteur est à 105 % de CPU.
   - Coût mesuré : 0,9 ms par séquence et par pas, 9 fois la lecture de son cache.
   - Limite : 17 779 (borne basse), 21 510 au simulateur recalé.
2. **Sa qualité rate la règle des −3 points** (297/360 contre 331, −9,4). Il reste dans la famille 2, publié à part, et la configuration officielle reste le 31B.
3. **Le FP8 du cache n'aide pas le 26B** : 19 % de son cache est occupé. Et la place fixée en octets doit compter le pic du FP8 à la volée (m3 et m4 ont saturé la mémoire au démarrage ; E2 corrige).
4. **f1 est adopté** : « comme la référence » au rejeu forcé, environ 40 tokens recalculés de moins par appel. Son débit reste à mesurer.
5. **Le lien brut fait 54 Go/s** (prédit : 52). Le connecteur natif n'est toujours pas mesuré.

**La prochaine séance, recommandée** (environ 5 $, plafond 7 $) :
1. **Le 31B d'abord, puisque c'est lui le chiffre officiel**, sur la pile du § 9 :
   - place du cache avec la marge du pic du FP8 (environ 40 Gio) ;
   - FP8 sous le MTP ;
   - f1 ;
   - **hôte de 400 Gio** (le conteneur a 684 Gio : lire la mémoire réelle, pas l'annonce de Vast) ;
   - connecteur natif si `/dev/shm` le permet, sinon le simple ;
   - à 177, 197 et 220/min, en rejeu sans robots.
   - Prédit [D] : **12 974** à 10 s et 2 s (§ 10), contre 10 798 aujourd'hui.
2. **nsys en trace CUDA seule** sur le 31B à 177/min (15 s), pour ouvrir les lignes du bilan (§ 2).
3. **Le 26B, une heure, en étude de famille 2** : attaquer le CPU du moteur.
   - **Deux instances de vLLM sur la même carte** : le 26B tient deux fois (27 Go de poids chacune, avec environ 10 Go de cache chacune). Elles se partagent la carte inoccupée et doublent le CPU d'ordonnancement, derrière un routeur qui garde chaque conversation sur la même instance.
   - Ensuite `--stream-interval 4` et `--prefix-caching-hash-algo xxhash`.
   - Prédit : **26 000 à 31 000** si le CPU par séquence est divisé par deux [D, H].
   - Relevés : CPU par fil du cœur du moteur (`py-spy dump`, si `ptrace` est permis), occupation de la carte.

## 13. Le lien de l'hôte, lu dans le code, et tout ce qui reste à essayer (E3 v31, 11/11, 0 $)

Sources lues : vLLM 0.32.0 (`~/.cache/agent-sous-charge/src/vllm`, étiquette `v0.32.0`). Données : la séance folie 2 (`folie2-h100-20261111-2059`, marche m1 : 31B, cache BF16 de 42,57 Gio, f1, hôte de 400 Gio, connecteur simple ; et son `nsys`).

### 13.1 Pourquoi le connecteur simple « plafonne vers 10 Go/s »

Ce que fait le code [S] :
- **mémoire épinglée** : un tenseur torch ordinaire, épinglé par `cudaHostRegister` (`simple_kv_offload/cuda_mem_ops.py`, l. 24-33, et `worker.py`, l. 207-234) ;
- **copies regroupées** : **un seul appel `cuMemcpyBatchAsync`** par lot, un descripteur par couche et par page (`cuda_mem_ops.py`, l. 227-272) ;
- **asynchrone, sur deux flux dédiés** (chargement et déchargement), lancés par un fil Python d'arrière-plan (`copy_backend.py`) ;
- **mais** :
  - les flux sont **de la plus basse priorité** (`worker.py`, l. 164-167) ;
  - la fin d'une copie n'est vue qu'**au pas suivant de l'ordonnanceur**, quand `get_finished` interroge les événements (`worker.py`, l. 297-329) ;
  - en mode « eager » (le défaut), chaque page calculée est aussi recopiée vers l'hôte.

**Conclusion** : ni de petites copies, ni du synchrone, ni de la mémoire non épinglée. Le lien brut fait 54 Go/s, mesuré deux fois. Les « environ 10 Go/s vus par une requête » viennent du **temps de reprise** : une conversation dont la fenêtre (0,9 Go) revient de l'hôte attend la fin de sa copie, puis le pas où l'ordonnanceur la voit, puis le pas où elle reprend. C'est 2 pas d'environ 45 ms, contre 17 ms de copie à 54 Go/s.

**Et folie 2 dit que ce n'est pas le goulot du 31B** [S, m1, 220/min] :
- le lien sert en moyenne **13,3 Go/s**, 25 % de 54 ;
- **7,6** requêtes attendent l'hôte, sur **105** en attente ;
- le cache de la carte est plein à **84 %** en moyenne (99,8 % au plus) ;
- la carte calcule **96 %** du temps.

Ce qui cède, c'est **la place de la carte, puis le pas**. Le genou v16 (« le lien à 70 % ») est réfuté comme mécanisme ; noté dans le modèle v19.

### 13.2 Pourquoi le connecteur natif exige /dev/shm, et le correctif

- Le natif range le cache de l'hôte dans un fichier `/dev/shm/vllm_offload_<moteur>.mmap` (`kv_offload/cpu/shared_offload_region.py`, l. 70-160). Ce fichier est **partagé par tous les processus de travail** d'une instance (parallélisme de tenseurs).
- **Avec une seule carte, ce partage ne sert à rien.** vLLM a déjà le chemin d'un tenseur privé (`gpu_worker.py`, l. 815-822), mais `_uses_shared_region()` le ferme toujours sur CUDA (`spec.py`, l. 160-165).
- Ses copies sont regroupées elles aussi (C++ ou Triton, `swap_blocks_triton.py`), sur des flux de priorité normale pris dans une réserve, et la fin d'une copie est interrogée au pas, comme pour le simple.

**Le correctif** (`kernel/offload_hote/patcher.py`, 3 tests verts sur les sources de 0.32.0, `outils/test_offload_hote.py`) :
1. `AGENT_OFFLOAD_PRIVE=1` : avec une seule carte, `_uses_shared_region()` rend faux. Le natif prend alors un tenseur privé, **alloué sans `pin_memory` puis épinglé par `cudaHostRegister`**. L'allocateur épinglé de torch arrondit à la puissance de 2 suivante : 400 Gio deviendraient 512.
2. `AGENT_OFFLOAD_PRIO=normale` : les flux de chargement du simple passent en priorité normale.

Sans les variables, rien ne change. Une seconde passe est refusée. Les fichiers d'origine sont gardés en `.orig`. **Pour E2** : le contrôle de `/dev/shm ≥ 420 Gio` des scripts doit sauter quand `AGENT_OFFLOAD_PRIVE=1`.

**Micro-banc pour la carte** (`kernel/offload_hote/banc_copie.py`) :
- un chargement de conversation : 1 830 descripteurs, 0,90 Go, aux pages de 32 tokens de Gemma 4 31B ;
- par `cuMemcpyBatchAsync` (le simple) et par copie torch page à page ;
- à priorité basse et normale, à vide et sous un calcul qui occupe la carte, pour 1 puis 8 chargements à la fois.

Critère écrit d'avance : au-dessus de 40 Go/s à vide et de 25 sous calcul, la copie n'est pas le goulot.

**Les autres voies** :
- LMCache est déjà un moteur possible (`--kv-offloading-backend lmcache`). On ne connaît pas son débit d'hôte publié. Il ne change pas le temps de reprise, puisqu'il passe par la même interrogation au pas.
- Mooncake vise le transfert entre machines (RDMA) : hors sujet sur une seule carte.

### 13.3 Le 31B selon le lien effectif [D, simulateur recalé sur folie 2]

Le simulateur est recalé sur les trois paliers de folie 2. Le pas vaut 12 ms + **1,1 ms par séquence** + 90 µs par token prérempli. Il rend 6,06 s et 1,05 s à 177/min (mesuré : 5,38 et 0,82), **9,13 s et 1,88 s à 197/min (mesuré : 9,13 et 1,91)**, et l'effondrement à 220/min. Sa limite : 12 003, pour au moins 11 820 mesuré.

| Lien effectif | Seul | Avec le FP8 du cache tel quel, rétention 128 (place à 0,97) |
|---|---|---|
| 10 Go/s (aujourd'hui) | 12 003 | 11 203 (×0,93) |
| 25 Go/s | 12 221 (**×1,02**) | 11 194 |
| 40 Go/s | 12 391 (**×1,03**) | 11 185 |
| 50 Go/s | 12 378 (×1,03) | 11 171 |

**Le lien n'est pas le gros levier du 31B.** Le pas l'est. Le FP8 tel quel perd, parce qu'il ralentit l'attention (pente ×1,1) et le préremplissage (×1,1) dans un régime où la place n'est plus ce qui manque.

**Où va le pas** (nsys, 31B à 177/min, 13,8 s de temps de carte sur 15 s, soit 92 %) :

| Noyaux | Part du temps de la carte | Par pas (439 pas) |
|---|---|---|
| Multiplications FP8 (cutlass, poids) | **57,1 %** | 18,0 ms : environ 2 fois max(8,7 ms de poids, 8,9 ms de calcul) |
| Attention FA4, couches pleines (tête de 512) | 18,1 % | 5,7 ms |
| Attention FA4, couches glissantes (tête de 256) | 15,3 % | 4,8 ms |
| Multiplications BF16 (tête de sortie et tête MTP) | 5,3 % | 1,7 ms |
| Noyaux fusionnés (quantification, normes) | 2,5 % | 0,8 ms |

### 13.4 Tout ce qui n'a pas encore été essayé

Base : 11 820 pour le 31B (folie 2) et 17 779 pour le 26B (folie 1).

**Le 31B, famille 1, mêmes réponses** :

| # | Levier | Gain prédit | Source | Coût |
|---|---|---|---|---|
| 1 | **Cascade** (préfixe lu une fois, `kernel/cascade_prefixe`, prêt) | **×1,08 à ×1,15** | [C, nsys] : les couches pleines font 18,1 % du temps de la carte, et 86 % de leurs octets sont le préfixe ; les glissantes 15,3 %, dont 33 % de préfixe | banc de 5 min, puis un palier |
| 2 | **Multiplications FP8 mieux réglées** (tuiles pour 64 à 300 lignes ; DeepGEMM pour des poids FP8 pré-quantifiés par blocs) | **×1,10 à ×1,20** | [H, nsys] : 57 % du temps, à environ 2 fois l'idéal | banc des pas ; les poids par blocs changent les nombres (rejeu forcé) |
| 3 | Hybride suffixes et MTP (b1) | ×1,05 à ×1,095 | [C, § 7] | code (`custom_class_proposer.py`) |
| 4 | Connecteur natif sans `/dev/shm` (`AGENT_OFFLOAD_PRIVE`) | ×1,02 à ×1,03 | [D] | correctif prêt |
| 5 | Flux de priorité normale (`AGENT_OFFLOAD_PRIO`) | ×1,00 à ×1,02 | [H] | correctif prêt |
| 6 | `num_speculative_tokens` 2 ou 4 | ±5 % | [H] : chaque token deviné ajoute des lignes aux multiplications, déjà au bord du calcul | un palier chacun |
| 7 | `--max-num-batched-tokens` 2 048 ou 8 192 | ±3 % | [H] | un palier |
| 8 | `--max-num-seqs` 48 ou 96 | ±2 % | [D] | |
| 9 | `xxhash`, `--stream-interval 4`, `--api-server-count 2` | 0 à 1 % | [S] : la carte calcule 87 à 96 % du temps, le serveur d'API est à 48 % | gratuit |
| 10 | Tête MTP affinée (b3) | ×1,02 à ×1,03 | [C, § 7] | 7 $ |

**Le 31B, astérisque** (les nombres changent, qualité au calme) :

| # | Levier | Gain prédit |
|---|---|---|
| 11 | FP8 du cache tel quel, rétention 128 | **×0,93** [D] : à écarter |
| 12 | FP8 réparé (`kernel/fa4_fp8_pages`, prêt à sec) | ×1,00 à ×1,10 [H] : il ne paie que s'il lit l'attention plus vite (34 % du temps) |
| 13 | Tête de sortie en FP8 | ×1,02 à ×1,03 [C, nsys 5,3 %] |

**Le 31B, famille 2** (agent modifié, publié à part) :

| # | Levier | Gain prédit |
|---|---|---|
| 14 | Agent allégé | ×1,07 à ×1,16 [S, repérage du 10/11] |
| 15 | Gabarit qui rend l'historique | ×1,04 [C] |
| 16 | W4A8 | ×1,05 à ×1,10 [H] : il divise par deux les octets des poids, mais pas le calcul |
| 17 | Résultats d'outils compactés | ×1,05 à ×1,08 [H] |

**Le 26B-A4B** (tout en famille 2 : qualité de 297/360) :

| # | Levier | Gain prédit |
|---|---|---|
| A | **Deux instances sur la carte** (joué en folie 2, marche m3) | **×1,5 à ×1,8** [H] : la carte attend 42 % du temps et le CPU double |
| B | `xxhash` et `--stream-interval 4` | ×1,05 à ×1,15 [H] : CPU du cœur du moteur |
| C | Hôte de 400 Gio, connecteur natif | ×1,07 [D, § 12] |
| D | 128 séquences | ×1,03 [D] |
| E | `--api-server-count 2` | ×1,00 à ×1,03 [S] : le serveur d'API est à 66 % |
| F | FP8 du cache | ×1,00 [D] : 19 % du cache occupé |
| G | Cascade | ×1,00 à ×1,03 tant que la carte attend le CPU |

**Les cumuls, pour la séance « tout cumulé »** [C : produits des valeurs centrales, à lire comme des ordres de grandeur] :

| Pile | Gain | Clients/h |
|---|---|---|
| 31B, réglages seuls (4 à 9) | ×1,06 | environ 12 500 |
| 31B, famille 1 complète (1 à 10) | ×1,43 | environ 16 900 |
| + astérisque (12, 13) | ×1,08 | environ 18 200 |
| + famille 2 (14 à 16) | ×1,25 | environ 22 800 |
| 26B, A à E | environ ×2,0, plafonnés par la carte à environ 38 000 (à 372/min, elle ne calcule que 58,5 % du temps) | **30 000 à 36 000** [H] |

**L'ordre recommandé pour la séance** :
1. le banc de la cascade et le micro-banc de copie (10 min) ;
2. le 31B avec la cascade, puis avec le correctif du natif ;
3. le banc des pas avec les réglages des multiplications FP8 ;
4. la tête de sortie en FP8 ;
5. le 26B avec les deux instances, `xxhash` et `--stream-interval 4`.

Le FP8 du cache tel quel sort de la liste.
