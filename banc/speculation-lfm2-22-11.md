# Spéculation pour LFM2-8B-A1B : ce que vLLM 0.32 accepte, ce qui existe, ce que donne notre trafic (22/11/2026)

> Recherche et chiffrage, sans GPU, sans dépense, rien loué, rien poussé. Source de vLLM lue en local :
> `~/.cache/agent-sous-charge/src/vllm`, commit `5df63a7`, étiquette `v0.32.0` (17/10/2026). Simulation :
> `outils/ngram_lfm2.py` (tests `outils/test_ngram_lfm2.py`), résultats complets hors dépôt dans
> `~/.cache/agent-sous-charge/analyses/ngram-lfm2-22-11.json` (suffixes à k = 4 et 6 : `ngram-lfm2-suffixes-k4-k6-22-11.json`). « Mesuré » = nos fichiers ou une source citée ;
> « projection » = calcul sur nos mesures avec une hypothèse écrite ; « non mesuré » = rien ne le dit.

## 0. En bref

- **Recommandation : la spéculation par suffixes (méthode `suffix` de vLLM, index global des réponses déjà servies),
  sans entraînement, testée dans la même location que le routeur réparé.** Coût : 0 $ d'entraînement, environ
  **0,5 à 1 $** de carte en plus dans une location déjà prévue (deux essais de 19 min à 1,59 $/h). Gain simulé sur nos
  14 023 réponses : **3,04 jetons par pas à 4 proposés, 3,48 à 6** (LFM2 brut : 1,00),
  avec le proposeur par suffixes de la piste b1 rejoué sur les jetons LFM2. Projection, pas une mesure : **×1,35 à ×1,9,
  soit ≈ 1 250 à 1 780 clients/min** au lieu de ≈ 916 (la carte pleine à un jeton par pas), selon le coût de
  vérification, inconnu. Condition : le routeur multi-processus d'abord.
- **Le n-gram classique (`ngram`, prompt lookup) ne suffit pas** : 1,10 jeton par pas avec les réglages par défaut, 1,32
  au mieux (simulé). Il ne regarde que le contexte de la requête ; nos réponses se répètent d'un client à l'autre,
  pas à l'intérieur d'une conversation.
- **Une tête EAGLE-3 entraînée reste le levier le plus fort sur le papier, mais pas maintenant** : vLLM 0.32 la refuse
  pour LFM2 (interface `SupportsEagle3` absente, correctif seulement dans une PR ouverte), aucune tête publique sûre
  n'existe pour LFM2-8B-A1B, et elle doit être entraînée sur le modèle **final**, après le SFT. Chiffrage : 2 à 6 $
  d'entraînement (hypothèse), plus 1 à 2 jours de code ; gain non mesuré.
- **Bloqués dans vLLM 0.32** : un brouillon LFM2-350M (brouillon hybride refusé, issue ouverte), une tête MTP (aucune
  classe pour LFM2), DSpark (seulement LFM2.5, autre tokenizer, et pas dans vLLM 0.32).
- **Point dur commun à toutes les méthodes** : avec plus de 6 jetons proposés, LFM2-8B-A1B ne démarre probablement pas
  (taille de page de la convolution calculée sans la spéculation). Rester à 6 au plus, ou appliquer un correctif d'une
  ligne. Et rien ne se juge au-dessus de ≈ 900 clients/min tant que le routeur plafonne vers 95 à 100 appels/s.

## 1. Ce que vLLM 0.32 accepte sur LFM2 (hybride convolution + attention, cache de préfixe « align »)

### 1.1 La base : la spéculation sur `short_conv` est prise en charge et juste
- **L'état de convolution des jetons rejetés est géré.** Le correctif « Fix speculative decoding for short_conv (LFM2)
  models » ([vllm#50272](https://github.com/vllm-project/vllm/pull/50272), fusionné le 22/08/2026, avant la 0.32) décrit le
  défaut d'avant : la sortie se corrompait au premier jeton rejeté, parce que le cache d'attention reculait mais pas la
  fenêtre de la convolution. Dans la 0.32 :
  - `vllm/model_executor/layers/mamba/short_conv.py` l. 85 : la couche lit `num_speculative_tokens` ;
  - l. 307 à 323 : au pas de vérification, `causal_conv1d_update` reçoit `num_accepted_tokens` (chemin « spec-aware »,
    le même que Mamba2) ;
  - `vllm/model_executor/layers/mamba/mamba_utils.py` l. 204-213 et 262-265 : l'état de convolution est élargi à
    `conv_kernel - 1 + num_spec` colonnes ; l. 384-410 (`get_conv_copy_spec`) : on recopie la fenêtre décalée de
    `num_accepted_tokens - 1`, donc celle qui finit au dernier jeton accepté ; l. 439-441 : `short_conv` utilise ce
    seul copieur.
  - En clair : la couche garde les colonnes de tous les jetons candidats et ne retient, après vérification, que la
    fenêtre qui s'arrête au dernier jeton accepté. Les colonnes des jetons rejetés sont ignorées. Pas de calcul à refaire.
- **Le cache de préfixe « align » est prévu avec la spéculation** : le gestionnaire Mamba réserve des blocs pour les
  jetons spéculatifs (`vllm/v1/core/single_type_kv_cache_manager.py` l. 1420-1432, `num_speculative_blocks`) ; le
  planificateur en tient compte (`vllm/v1/core/sched/scheduler.py` l. 347) ; le moteur V1 recopie les états au bon
  décalage en mode « align » (`vllm/v1/worker/gpu_model_runner.py` l. 1564-1579 et 4083-4101 ;
  [docs mamba_utils](https://docs.vllm.ai/en/stable/api/vllm/v1/worker/mamba_utils/)).
- **Notre moteur est le V1** (`VLLM_USE_V2_MODEL_RUNNER=0`, imposé par MPS, `pod/atelier/grilles/lfm2-instances.yaml`
  l. 17) : `ngram`, `ngram_gpu`, `suffix`, `draft_model` et EAGLE y sont câblés (`gpu_model_runner.py` l. 592-643).

### 1.2 Ce qui bloquerait, méthode par méthode

| Méthode | État dans vLLM 0.32 pour `Lfm2MoeForCausalLM` | Source |
|---|---|---|
| **Toutes, au-delà de 6 jetons proposés** | **Démarrage probablement refusé.** La taille de page Mamba est planifiée par `get_mamba_state_shape_from_config`, qui pour LFM2 MoE n'ajoute pas `num_spec` (`lfm2_moe.py` l. 563-567), alors que la couche, elle, l'ajoute. Le même défaut sur Granite donne une `AssertionError` au démarrage ([vllm#57721](https://github.com/vllm-project/vllm/issues/57721), corrigé seulement pour Granite, Falcon-H1, Zamba2 par [vllm#59975](https://github.com/vllm-project/vllm/pull/59975)). Calcul sur nos journaux : la page d'attention fait 4 fois la page de convolution planifiée (« Padding mamba page size by 300.00% », `vllm.log` de x3 l. 38, blocs de 16) ; la page réelle vaut 4 096 × (2 + k) octets contre 32 768 de marge, donc **k ≤ 6 passe, k ≥ 7 casse** (lecture, à vérifier au démarrage). Correctif : passer `num_spec` dans cette fonction (une ligne, comme vllm#59975) ; il est inclus dans la PR ouverte [vllm#64304](https://github.com/vllm-project/vllm/pull/64304). | `vllm/platforms/interface.py` l. 1050-1055 et 1103-1120 |
| **`ngram`** (CPU) | Accepté. Désactive l'ordonnancement asynchrone (`vllm/config/vllm.py` l. 1596-1610). Défaut sans réglage : n-grammes de 5 (`config/speculative.py` l. 1197-1200). | lu |
| **`ngram_gpu`** | Accepté, même règle (première occurrence du plus long n-gramme, `ngram_proposer_gpu.py` l. 46-60), garde l'ordonnancement asynchrone. | lu |
| **`suffix`** | Accepté par la configuration ; demande le paquet `arctic-inference==0.1.1` sur la machine (`config/speculative.py` l. 1596-1601). Par défaut **24 jetons proposés au plus** (`suffix_decoding_max_tree_depth`, l. 505), donc au-delà de 6 : à borner avec `num_speculative_tokens`. Ordonnancement asynchrone coupé (même règle que `ngram`). | lu |
| **EAGLE-3** | **Refusé** : `Lfm2MoeForCausalLM` ne déclare pas `SupportsEagle3` (`lfm2_moe.py` l. 500-508) et le moteur lève « Model does not support EAGLE3 interface » (`gpu_model_runner.py` l. 5234-5238). La PR ouverte vllm#64304 ajoute cette interface à LFM2 MoE (pour DSpark). | lu |
| **EAGLE (1)** | Aucun refus trouvé dans le code (pas de contrôle `supports_eagle` côté V1) ; aucune tête publique ; non essayé. Au cache de préfixe, le brouillon n'a pas l'état caché de la cible au point de reprise : vLLM a une option dédiée, `enable_mamba_shared_prefix_checkpoint` (`config/cache.py` l. 197-202). | lu, non testé |
| **MTP** | Aucune classe MTP pour LFM2 (liste `MTPModelTypes`, `config/speculative.py` l. 39-65). Il faudrait écrire le modèle de la tête dans vLLM, puis l'entraîner. | lu |
| **Brouillon séparé (LFM2-350M)** | **Bloqué** : un brouillon lui-même hybride échoue à l'initialisation, « All drafting layers should belong to the same kv cache group » ([vllm#49112](https://github.com/vllm-project/vllm/issues/49112), ouverte) ; la remise en état de la convolution du brouillon n'existe que pour le moteur V2, en PR ouverte ([vllm#59600](https://github.com/vllm-project/vllm/pull/59600)). | issue |
| **DSpark** | Pas pour nous : seules les cibles Gemma 4, Qwen3, DeepSeek V4, K3 sont au registre (`model_executor/models/registry.py` l. 645-657) ; LFM2 MoE seulement en PR ouverte (vllm#64304, qui dépend de [vllm#61352](https://github.com/vllm-project/vllm/pull/61352)) ; DSpark vit dans le moteur V2 (`v1/worker/gpu/spec_decode/dspark/`), or MPS nous impose le V1. | lu |

## 2. Ce qui existe déjà publiquement

- **Pour LFM2-8B-A1B : rien d'officiel.** Recherche par l'API de Hugging Face (« lfm2 eagle », « eagle3 », « draft »,
  « speculator », « mtp », « dspark ») : aucune tête de Liquid AI pour LFM2. Un seul dépôt communautaire,
  `qtris123/lfm2-eagle3-head-t0025` (Eagle3LlamaForCausalLM, 1 couche, `hidden_size` 2048, vocabulaire 65 536,
  `use_aux_hidden_state: false`, sans fiche ni modèle cible déclaré, 21 téléchargements) : LFM2-1.2B et LFM2-8B-A1B ont
  tous deux `hidden_size` 2048 et ce vocabulaire, on ne sait donc pas pour lequel il a été entraîné. Inutilisable sans
  preuve, et refusé de toute façon par vLLM 0.32 (EAGLE-3).
- **Pour LFM2.5 : des brouillons DSpark officiels**, dont `LiquidAI/LFM2.5-8B-A1B-DSpark` (328 M, 5 couches d'attention,
  blocs de 9, vocabulaire 128 000). Fiche : ≈ ×2,54 en moyenne sur H100 **à un seul client à la fois** (lot de 1, glouton),
  6,95 jetons acceptés sur 10 en moyenne, 4,02 sur GSM8K ; **sous SGLang seulement, cache de préfixe désactivé**
  (`--disable-radix-cache` dans la commande de la fiche) ([fiche](https://huggingface.co/LiquidAI/LFM2.5-8B-A1B-DSpark)).
  Notre préfixe commun de 7 000 jetons rend ce mode inutilisable tel quel, et le gain à 34 conversations par pas n'est
  pas publié. Pertinent seulement si l'élève devient LFM2.5-8B-A1B (question ouverte de `banc/entrainement-lfm2-21-11.md`
  § 5).
- **Un petit LFM2 au même tokenizer existe** : LFM2-350M, LFM2-700M et LFM2-1.2B partagent le même `tokenizer.json`
  (même empreinte sur le Hub). Comparé au nôtre (révision `7ed1404`) : mêmes fusions, même normaliseur, prétokeniseur et
  décodeur, mêmes jetons de conversation et d'outils (`<|im_start|>` 6, `<|im_end|>` 7, `<|tool_call_start|>` 10,
  `<|tool_call_end|>` 11) ; seuls 110 jetons spéciaux réservés ou d'image (numéros 128 à 500) changent de nom. Il ferait
  donc un brouillon valable pour le texte, mais vLLM 0.32 refuse un brouillon hybride (§ 1.2).

## 3. La simulation n-gram sur notre trafic (gratuite)

### 3.1 Méthode
- **Données** : le corpus SFT de LFM2 du 21/11 (`~/.cache/agent-sous-charge/corpus-lfm2/21-11/corpus.jsonl`,
  `mesures/corpus-lfm2-21-11.md`) : 5 093 séquences, **14 023 réponses de l'assistant** (une par appel du 31B,
  759 944 jetons LFM2, 54 jetons en moyenne), chacune avec son prompt exact en jetons LFM2 (préfixe commun de 7 000
  jetons compris).
- **Règle** : le banc sert à température 0 (`charge/agent.py`, `temperature: float = 0.0`), donc un jeton proposé est
  gardé s'il est égal au jeton de la réponse. Chaque pas émet les jetons acceptés plus un jeton du modèle.
- **Proposeurs** :
  - `vllm` : la règle exacte de vLLM 0.32 (plus long n-gramme de fin, première occurrence, contexte de la requête
    seulement). Le test `test_meme_proposition_que_vllm` compare notre index à un portage ligne à ligne de la fonction
    de vLLM (`ngram_proposer.py`, `_find_longest_matched_ngram_and_propose_tokens`) sur 300 séquences aléatoires :
    mêmes propositions ;
  - `recent` : la dernière occurrence au lieu de la première (pas dans vLLM, pour voir si l'occurrence compte) ;
  - `vllm+global` : `vllm`, puis à défaut un index des réponses déjà servies aux autres clients (approximation grossière
    de `suffix`) ;
  - `suffixes-b1` : notre proposeur par suffixes de la piste b1 (`outils/speculation_hybride.py`, index local et
    global, compte des suivants, seuil 50 %, contextes de 3 à 12 jetons), rejoué tel quel sur les jetons LFM2. C'est
    l'approximation la plus proche de `suffix` (SuffixDecoding d'Arctic Inference), sans en être une copie.
- **Limite principale** : les réponses sont celles du 31B rendues en jetons LFM2. La simulation dit ce qu'obtiendrait
  un LFM2 qui répondrait comme elles (le but du SFT). LFM2 brut écrit autre chose (réponses 18 % plus courtes au
  rejeu) : son taux est **non mesuré**, mais vLLM l'affiche à chaque essai, gratuitement.

### 3.2 Résultats (toutes les 14 023 réponses)

« Jetons par pas » : jetons de réponse / pas (LFM2 brut : 1,00 ; le 26B avec MTP 3 : 3,2 à 3,4 dans nos mesures,
`banc/b1-speculation-hybride.md` § 2). « Vérifiés par pas » : 1 + jetons proposés en moyenne, ce que la carte calcule.

| Proposeur | n-grammes | k proposés | Jetons par pas | Acceptés par pas | Vérifiés par pas | Taux d'acceptation | Pas avec proposition |
|---|---|---|---|---|---|---|---|
| `vllm`, défaut | 5 | 3 | **1,095** | 0,095 | 1,27 | 35 % | 9 % |
| `vllm`, défaut | 5 | 5 | **1,103** | 0,103 | 1,42 | 25 % | 8 % |
| `vllm` | 3 à 5 | 3 | 1,204 | 0,208 | 1,58 | 36 % | |
| `vllm` | 3 à 5 | 5 | 1,224 | 0,227 | 1,89 | 25 % | |
| `vllm` | 2 à 4 | 3 | **1,317** | 0,322 | 2,13 | 28 % | 38 % |
| `vllm` | 2 à 4 | 5 | **1,352** | 0,356 | 2,81 | 20 % | 36 % |
| `vllm` | 2 à 4 | 8 | 1,367 | 0,371 | 3,83 | 13 % | |
| `recent` | 2 à 4 | 5 | 1,368 | 0,373 | 2,77 | 21 % | |
| `vllm+global` | 3 à 5 | 5 | 2,829 | 1,862 | 4,85 | 48 % | 77 % |
| `vllm+global` | 2 à 4 | 8 | 3,361 | 2,416 | 8,28 | 33 % | 91 % |
| `suffixes-b1` | 3 à 12 | 3 | 2,738 | | 3,25 | | |
| `suffixes-b1` | 3 à 12 | 4 | **3,044** | | 3,83 | | |
| `suffixes-b1` | 3 à 12 | 5 | 3,297 | | 4,40 | | |
| `suffixes-b1` | 3 à 12 | 6 | **3,479** | | 4,90 | | |
| `suffixes-b1` | 3 à 12 | 8 | 3,821 | | 5,94 | | |
| `suffixes-b1` | 3 à 12 | 16 | 4,354 | | 9,08 | | |

(`suffixes-b1` : le simulateur de b1 ne compte pas les acceptés à part ; ils valent à peu près jetons par pas moins 1.
Processeur : 14 à 29 µs par proposition en Python.)

Par scénario (`vllm`, 2 à 4, k = 5) : S1 1,31, S2 1,29, S3 1,27, W1 1,51, W2 1,27, W3 1,36 ; appels d'outils 1,47,
texte 1,31. Avec l'index global (`vllm+global`, 3 à 5, k = 5) : 2,77 à 2,92 selon le scénario, appels 2,70, texte 2,88.
Tableau complet (27 combinaisons, par scénario et par type) dans le JSON.

### 3.3 Lecture
- **Le n-gram local de vLLM est presque inutile chez nous** : avec le réglage par défaut, 9 % des pas seulement ont une
  proposition. Une réponse répète rarement 5 jetons déjà présents dans sa propre conversation (noms, montants, dates
  changent), et la règle prend la première occurrence, souvent dans le règlement. Prendre la dernière occurrence ne
  change presque rien (1,368 contre 1,352).
- **La répétition est entre clients** : ajouter les réponses déjà servies fait passer de 1,35 à 2,8 jetons par pas,
  et le proposeur par suffixes de b1 monte à 3,0 (4 proposés) puis 3,5 (6 proposés). C'est exactement ce que fait la méthode `suffix` de vLLM (un arbre
  global des réponses passées, 10 000 requêtes gardées par défaut, `config/speculative.py` l. 509).
- **Ce qui peut faire mentir la simulation** : le vrai `suffix` (arbre d'Arctic Inference, longueur de proposition
  variable) n'est pas notre proposeur ; l'index se remplit ici sur 2 584 conversations dans l'ordre du corpus, alors
  qu'un essai part à vide (prévoir une chauffe) ; le trafic de test (tâches réservées) peut se répéter moins que le
  développement : non mesuré.
- **Ordre de grandeur cohérent avec b1** : sur les jetons de Gemma et 1 482 appels du 26B, les suffixes seuls faisaient
  3,08 jetons par pas (8 au plus) et 3,36 (16 au plus) (`banc/b1-speculation-hybride.md` § 2).

## 4. Chiffrage des options

### 4.1 Comment on projette (projection, pas une mesure)
- **Base mesurée** : LFM2 x3, MNS 96, graphes 512, a servi **97,1 appels/s** pendant 52 s à 640 W et 100 %
  d'utilisation, puis le routeur a plafonné (`mesures/lfm2-instances-21-11.md` § 4.1). Le besoin à 963/min est de
  ≈ 102 appels/s ; 97,1 appels/s valent donc ≈ **916 clients/min**, la carte pleine à un jeton par pas. Ce n'est pas un
  verdict « tenu ».
- **Part du décodage dans le temps de carte** : x3, 41 à 42 pas par seconde et par instance, 44 % de pas mixtes ; pas de
  décodage pur 12 ms (p50), pas mixte 25 ms (p50) (même rapport, § 4.3). D'où ≈ 506 ms de décodage et ≈ 236 ms de
  préremplissage par seconde : **f ≈ 0,68** (lecture approximative sur des p50).
- **Formule** : la spéculation divise le nombre de pas de décodage par τ (jetons par pas) et rend chacun c fois plus
  cher ; le préremplissage ne change pas. Gain S = 1 / ((1 − f) + f × c / τ).
- **Le coût c d'un pas qui vérifie plus de jetons est l'inconnue principale** (déjà dit en b1). Deux bornes :
  - optimiste, c = 1 : la carte lit surtout les poids, et 34 × 4 jetons par pas ne coûtent pas plus qu'un jeton ;
  - prudente : chaque jeton vérifié en plus coûte ce que coûte un jeton de préremplissage dans nos pas mixtes,
    (25 − 12) ms / (157 − 34) jetons ≈ 0,105 ms, soit c = 1 + 0,29 × (vérifiés − 1). C'est sans doute trop cher (ces
    pas mixtes portent aussi les noyaux de convolution hors graphe), donc une borne basse du gain.
- **Garde-fous** : tout chiffre au-dessus de ≈ 900/min suppose le routeur multi-processus (aujourd'hui 95 à 100 appels/s
  au plus). La qualité n'est pas touchée : à température 0 la spéculation rend les mêmes jetons (vLLM#50272 corrige
  justement ce point pour LFM2), à vérifier par l'accord glouton comme pour le MTP du 26B.

### 4.2 Le tableau

| Option | Entraînement | Jetons par pas | Gain S (prudent à optimiste) | Projection clients/min | Risques | Test sur carte |
|---|---|---|---|---|---|---|
| **A. `ngram` par défaut** (5, k = 3) | 0 $ | 1,10 (simulé) | ×1,01 à ×1,06 | ≈ 920 à 970 | gain dans le bruit ; ordonnancement asynchrone coupé | inutile seul |
| **B. `ngram` réglé** (2 à 4, k = 3) ou `ngram_gpu` | 0 $ | 1,32 (simulé) | ×0,99 à ×1,20 | ≈ 910 à 1 100 | peut coûter plus qu'il ne rapporte si c est élevé ; lots irréguliers (des requêtes sans proposition) donc moins de graphes complets | 1 essai de 19 min, ≈ 0,5 $ dans une location existante |
| **C. `suffix`** (k ≤ 6 sans correctif) | 0 $ ; `pip install arctic-inference==0.1.1` sur la machine | 3,04 (k = 4) ; 3,48 (k = 6) (simulé, approximation) | ×1,37 à ×1,84 (k = 4) ; ×1,35 à ×1,94 (k = 6) | ≈ 1 250 à 1 690 (k = 4) ; ≈ 1 240 à 1 780 (k = 6) | processeur du moteur (36 à 47 µs par proposition en Python dans b1, Arctic est en C++) ; ordonnancement asynchrone coupé ; borne de 6 jetons ; compatibilité d'arctic-inference 0.1.1 avec notre image non vérifiée ; l'arbre se remplit pendant l'essai (prévoir une chauffe) | 2 essais de 19 min (k = 4 et 6), ≈ 1 $ dans la même location ; vLLM affiche le taux d'acceptation réel |
| **D. EAGLE-3 entraîné** | 2 à 6 $ de H100 (hypothèse : 1 à 3 h à 1,6-2 $/h, extraction des états cachés de LFM2 et tête d'une couche) **après le SFT**, plus 1 à 2 jours de code : interface `SupportsEagle3` à reporter de vllm#64304, correctif de page, chaîne d'entraînement (SpecForge passe par SGLang, support de LFM2 dans son chemin HF non vérifié) | non mesuré ; hypothèse 2,5 à 3,4 (repère : notre MTP 3 du 26B, 3,2 à 3,4) | ×1,20 à ×1,92 (hypothèse sur τ) | ≈ 1 100 à 1 760 | tête à refaire après chaque changement de l'élève ; état caché au point de reprise du cache de préfixe ; brouillon qui coûte lui aussi un passage par jeton proposé ; rien de publié pour LFM2 à lot de 34 | ≈ 1 h de carte, 1,5 à 2 $, après l'entraînement |
| **E. Tête MTP ajoutée** | modèle à écrire dans vLLM et à entraîner : plus cher que D | non mesuré | sans objet | sans objet | aucune classe LFM2 MTP dans vLLM 0.32 | écartée |
| **F. Brouillon LFM2-350M** | 0 $ | non mesuré | sans objet | sans objet | bloqué dans vLLM 0.32 (vllm#49112) | écartée |
| **G. DSpark** | 0 $ si l'élève devient LFM2.5-8B-A1B | 6,95 sur 10 à un client (fiche) ; à 34, non publié | sans objet | sans objet | autre tokenizer (128 000), SGLang sans cache de préfixe, pas dans vLLM 0.32 | à revoir seulement avec LFM2.5 |
| **H. FP8 ou 4 bits pour LFM2** (à côté de la spéculation) | 0 $ (FP8 en ligne) | sans objet | non mesuré | non projeté | qualité à mesurer ; sous MPS, le MoE FP8 Triton plantait avec le moteur V2 (`mesures/debug-mps-18-11.md`), il tient avec le V1 pour le 26B | 1 essai de 19 min, ≈ 0,5 $ |

Détail du calcul de C : k = 4, τ = 3,044, 3,83 jetons vérifiés par pas, c prudent = 1 + 0,29 × 2,83 = 1,83 ;
S = 1 / (0,32 + 0,68 × 1,83 / 3,044) = 1,37 ; optimiste 1 / (0,32 + 0,68 / 3,044) = 1,84 ; × 916 = 1 256 à 1 685. La borne
prudente reste vers ×1,35 quel que soit k (de 3 à 8) : plus de jetons proposés, plus de jetons gagnés, mais un pas plus cher.
La borne optimiste monte avec k. D'où k = 4 à 6, sous la limite de 6 de vLLM 0.32 pour LFM2 MoE.

## 5. Ce qu'il faudrait tester sur la carte (pas de location sans nouveau oui d'Amir)
Dans la location qui juge le routeur multi-processus (prochaine action de `REPRISE.md`), après le témoin LFM2 x3 :
1. **`suffix`, k = 4 puis 6** (`--speculative-config '{"method":"suffix","num_speculative_tokens":6}'`), 963/min,
   19 min chacun. Lire dans `vllm.log` le nombre moyen de jetons acceptés, le temps du pas de décodage et la part de
   pas sans graphe.
2. **`ngram_gpu`, 2 à 4, k = 3**, seulement s'il reste du temps : c'est la variante sans paquet en plus.
3. Avant la location, sur le Mac : vérifier que la configuration démarre jusqu'au calcul des pages (k = 6 et k = 7)
   avec le vLLM CPU du Mac (`~/.cache/agent-sous-charge/venv-vllm-cpu`, version à vérifier), et l'accord glouton prévu.
Coût ajouté : ≈ 1 à 1,5 $ (40 à 60 min à 1,59 $/h). L'EAGLE-3 attend la fin du SFT et un gain prouvé de `suffix`.

## Sources
- vLLM 0.32 en local (fichiers et lignes cités dans le texte).
- vLLM : [#50272](https://github.com/vllm-project/vllm/pull/50272), [#44296](https://github.com/vllm-project/vllm/pull/44296),
  [#49112](https://github.com/vllm-project/vllm/issues/49112), [#57721](https://github.com/vllm-project/vllm/issues/57721),
  [#59975](https://github.com/vllm-project/vllm/pull/59975), [#59600](https://github.com/vllm-project/vllm/pull/59600),
  [#61352](https://github.com/vllm-project/vllm/pull/61352), [#64304](https://github.com/vllm-project/vllm/pull/64304),
  [docs mamba_utils](https://docs.vllm.ai/en/stable/api/vllm/v1/worker/mamba_utils/).
- Hugging Face : [LiquidAI/LFM2.5-8B-A1B-DSpark](https://huggingface.co/LiquidAI/LFM2.5-8B-A1B-DSpark),
  [qtris123/lfm2-eagle3-head-t0025](https://huggingface.co/qtris123/lfm2-eagle3-head-t0025),
  [LiquidAI/LFM2-350M](https://huggingface.co/LiquidAI/LFM2-350M), [LiquidAI/LFM2-8B-A1B](https://huggingface.co/LiquidAI/LFM2-8B-A1B).
- SpecForge : [arXiv 2603.18567](https://arxiv.org/abs/2603.18567), [billet v0.3.0](https://lmsys.org/blog/2026-08-04-specforge-v0-3).
- Nos fichiers : `mesures/lfm2-instances-21-11.md`, `banc/diagnostic-hybrides-21-11.md`, `banc/b1-speculation-hybride.md`,
  `banc/entrainement-lfm2-21-11.md`, `mesures/corpus-lfm2-21-11.md`.
