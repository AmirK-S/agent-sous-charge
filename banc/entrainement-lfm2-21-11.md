# Entraîner LFM2-8B-A1B pour qu'il réponde comme le 26B : options et recommandation (21/11/2026)

> Question d'Amir : si LFM2-8B-A1B tient le débit voulu, quelle est la meilleure façon de l'entraîner pour qu'il réponde
> aussi bien que le 26B distillé (340/360) sur notre banque ? La distillation on-policy est-elle possible alors que LFM2
> et Gemma n'ont pas le même tokenizer ?
>
> Recherche documentaire. Rien loué, rien lancé, aucun modèle téléchargé (seuls les `config.json` et les deux
> `tokenizer.json` de LFM2, quelques Mo, ont été lus dans le dossier temporaire de la séance). « Mesuré » = vient d'une
> source citée ou de nos fichiers ; « hypothèse » = raisonnement, marquée comme telle. Prémisse non acquise : la porte 0
> a échoué sur le débit (`mesures/porte0-epinglage-21-11.md`, `banc/diagnostic-hybrides-21-11.md`).

## 0. En bref

- **Oui, l'on-policy est possible malgré les tokenizers différents, par trois voies** : (1) un professeur de même
  tokenizer, LFM2-24B-A2B, **vérifié** (même vocabulaire, mêmes fusions BPE, plus deux jetons `<think>`), qu'il faut
  d'abord spécialiser sur nos traces ; (2) une distillation entre tokenizers, en alignant les morceaux de texte (GOLD
  de TRL, et des méthodes de 2026 : BPM, CAST), testée seulement sur des maths et du code à un tour ; (3) un
  ré-étiquetage façon DAgger (le professeur écrit sa réponse aux états visités par l'élève), qui ne touche jamais aux
  jetons.
- **Recommandation** : SFT filtré d'abord (la porte 1 déjà chiffrée, 3 à 8 $), puis on-policy avec le 26B distillé
  comme professeur, servi par vLLM comme aujourd'hui, en commençant par le ré-étiquetage DAgger (le plus simple), puis
  la vraie perte on-policy par morceaux alignés si l'écart reste. RL sur le correcteur en dernier, seulement pour ce
  qui reste (crédit W2, actions graves).

## 1. Ce que les sources établissent

### 1.1 La distillation on-policy (OPD)
- **Principe** : l'élève génère ; le professeur note chaque jeton de l'élève par sa log-probabilité ; l'avantage d'un
  jeton est l'opposé de la KL inverse échantillonnée, log p_élève − log p_prof, sans actualisation (facteur 0), avec la
  perte d'échantillonnage préférentiel du RL ; 64 invites × 4 échantillons par lot ; aucun modèle de récompense
  ([Thinking Machines, « On-Policy Distillation »](https://thinkingmachines.ai/blog/on-policy-distillation/)).
- **Gains rapportés (même billet)** : Qwen3-8B-Base après SFT (400 k invites) : AIME'24 60 % → **70 % en ≈ 150 pas**
  (≈ 77 k invites). D'après le rapport Qwen3 cité : RL 67,6 % pour 17 920 h de GPU, OPD 74,4 % pour 1 800 h. Coût
  annoncé **9 à 30 fois inférieur** au SFT prolongé (≈ 18 fois en heures de GPU). Cas « assistant interne » : après un
  apprentissage sur des documents, IF-eval 79 % → 83 % (base 85 %) sans perte de connaissances (41 %).
- **Limites du billet** : professeur et élève de la même famille (Qwen3) ; aucune expérience multi-tours ni à outils.
- **Fondateurs** : GKD ([Agarwal et al., ICLR 2024](https://arxiv.org/abs/2306.13649)) entraîne l'élève sur ses
  propres sorties, avec des divergences au choix (JSD généralisée) ; MiniLLM ([Gu et al., ICLR 2024](https://arxiv.org/abs/2306.08543))
  minimise la KL inverse par gradient de politique.
- **Arbitrage KL avant / KL inverse sur les états de l'élève** ([Zhao et al., 05/2026](https://huggingface.co/papers/2605.16826)) :
  préfixes de l'élève + KL avant = SFT façon DAgger ; préfixes de l'élève + KL inverse = OPD. La KL inverse donne la
  meilleure précision seule, mais une entropie plus basse ; la KL avant prépare mieux un GRPO ensuite. Les préfixes de
  l'élève battent ceux du professeur à nombre de pas égal (Qwen3-0.6B, maths).

### 1.2 Entre tokenizers différents
- **GOLD (TRL, `trl.experimental.gold`)** : étend ULD à l'on-policy ; aligne les morceaux de texte visibles des deux
  tokenizers et fusionne les probabilités dans chaque groupe, avec une perte hybride (correspondance exacte du
  vocabulaire là où elle existe, ULD triée ailleurs) ([doc TRL](https://huggingface.co/docs/trl/main/en/gold_trainer)).
  Statut : expérimental, « APIs may change without notice ». Contraintes lues dans la doc : jeu de données de messages
  ChatML, professeur chargé dans le même processus (`teacher_model`), `max_completion_length` = 128 par défaut, vLLM
  seulement pour l'élève. **Rien sur les appels d'outils ni sur un utilisateur simulé.** La doc cite un exemple
  Qwen3-VL → LFM2.5-VL, donc LFM2 passe au moins dans le code.
- **Résultats GOLD** ([billet Hugging Face, 29/10/2025, mis à jour 06/2026](https://huggingfaceh4-on-policy-distillation.hf.space/)),
  tâche Countdown seulement : même tokenizer (Qwen3-4B → Qwen2.5-1.5B) **0,6515, ≈ 91 % du professeur (0,7145)** ;
  tokenizers différents (Qwen3-4B → Llama-3.2-1B) **0,4235, ≈ 60 % du professeur** ; ULD seule ≈ 10 %. Plus les
  tokenizers diffèrent, plus l'alignement ajoute de bruit. Le recouvrement mesuré Llama/Qwen est de 0,64 (Jaccard du
  contenu), Gemma/Qwen 0,063.
- **Méthodes de 2026 (prépublications, non relues par nous en entier)** :
  [BPM](https://arxiv.org/abs/2607.22334) projette la distribution du professeur dans l'espace des octets, puis sur le
  vocabulaire de l'élève ; exacte sur plus de 99 % des positions ; +3,7 à +6,6 points sur six bancs de maths et de code.
  [CAST](https://arxiv.org/abs/2610.13257) répartit l'avantage d'un morceau aligné entre les jetons de l'élève, et
  ancre par une KL au modèle initial les positions sans signal ; +1,3 à +2,5 points (Qwen3-8B → Mistral-7B, Llama-3.1-8B).
  [Niu et al., 06/2026](https://arxiv.org/abs/2606.09456) : OPD entre familles par correspondance de jetons, sans
  chiffres sur la page lue.
- **Ce qu'aucune source ne teste** : des conversations multi-tours avec outils, où **la syntaxe des appels diffère**
  entre élève et professeur (LFM2 : `<|tool_call_start|>[f(a=1)]<|tool_call_end|>`, en Python par défaut, JSON sur
  demande ; Gemma 4 : `<|tool_call>…<tool_call|>`). Le texte des réponses et les valeurs d'arguments s'alignent ; la
  syntaxe, non, et doit être convertie (message analysé, puis rendu au format du professeur) ou laissée sans signal.
- **La forme la plus simple pour nous (hypothèse de conception)** : la KL inverse échantillonnée de Thinking Machines
  n'a besoin que de log p_prof **du texte de l'élève**, pas de la distribution complète. Or la somme des
  log-probabilités sur un morceau de texte se compare d'un tokenizer à l'autre. Il suffit donc de demander au 26B servi
  par vLLM les `prompt_logprobs` du message de l'élève, rendu au format Gemma, puis de découper en morceaux communs par
  positions de caractères et de répartir chaque écart sur les jetons de l'élève (uniformément, ou comme CAST). On évite
  ainsi l'approximation de GOLD sur les jetons non observés, et le professeur reste notre service vLLM habituel.

### 1.3 RL à récompense vérifiable, multi-tours, avec outils
- **TRL** : `GRPOTrainer(environment_factory=…)` gère la boucle d'outils, mais elle s'arrête « until the model stops
  calling tools » ([doc TRL OpenEnv, v1.18](https://huggingface.co/docs/trl/en/openenv)). **Pas de tour du client
  simulé** : pour notre banc (robot client, puis correcteur), il faut `rollout_func` (boucle écrite par nous) ou la voie
  expérimentale `HarnessAsyncGRPOTrainer`, qui capture jetons et log-probabilités derrière un serveur vLLM. La doc
  insiste : une récompense binaire ne marche que si le modèle réussit parfois, d'où un **SFT d'abord** (Wordle : 0/30 →
  SFT 10/30 → GRPO 20/30, 150 pas en **2 h 15 sur une A100** pour un 1,7B aux épisodes courts).
- **Résultats publiés, tous sur Qwen** : MT-GRPO + GTPO, τ-bench airline avec utilisateur simulé : Qwen3.5-4B 63,8 →
  66,7 %, Qwen3-30B-A3B 58,0 → 69,5 % ; une récompense dense mal conçue fait perdre jusqu'à 14 points
  ([Modecrua et al., 04/2026](https://arxiv.org/abs/2604.02869)). Fission-GRPO, Qwen3-8B : τ-bench retail 51,3 %,
  airline 40,0 % ([2601.15625](https://arxiv.org/pdf/2601.15625), non relu en entier). Un travail τ² sur verl-agent
  cite ≈ 100 h sur 4 H200 par point de contrôle ([2608.30067](https://arxiv.org/pdf/2608.30067), relevé dans un extrait
  de recherche, taille du modèle non relevée). AReaL-SEA juge les utilisateurs simulés instables et en règle un avant le
  RL ([2601.22607](https://arxiv.org/pdf/2601.22607)).
- **Liquid lui-même** : LFM2.5-24B-A2B a eu SFT → spécialisation de professeurs → **deux étapes d'OPD multi-domaines
  (dont une agentique)** → RL agentique dans des harnais ; il a montré du **piratage de récompense** pendant la
  spécialisation ([billet Liquid, 13/10/2026](https://liquid.ai/blog/lfm2-5-24b-a2b)). C'est la recette « professeur de
  même tokenizer spécialisé, puis OPD » appliquée par le fabricant, sans détail de perte ni de coût.

### 1.4 LFM2-8B-A1B : entraînement et service
- **Modèle** (fiche et `config.json` lus) : 8,3 B au total, 1,5 B actifs, 24 couches (18 convolutions courtes, 6
  attentions GQA), 32 experts dont 4 actifs, 2 couches denses, vocabulaire 65 536, contexte 32 768, licence LFM Open
  License v1.0 ([fiche](https://huggingface.co/LiquidAI/LFM2-8B-A1B)). Carnets officiels : SFT LoRA et DPO avec TRL ;
  **ni GRPO ni Unsloth pour ce modèle** (ils existent pour LFM2.5-8B-A1B et LFM2-24B-A2B).
- **transformers 5.22** (source locale, `modeling_lfm2_moe.py`) : experts en tenseurs 3D (`gate_up_proj`, `down_proj`
  en `nn.Parameter`), comme Gemma 4 ; routeur à part ; noyaux `causal_conv1d` par le Hub, avec repli. Notre LoRA écrit
  à la main pour le 26B (attention, parties denses, ni routeur ni experts, fusion dans les copies) se transpose donc.
  Les experts se visent par `target_parameters` de PEFT ≥ 0.18 d'après un seul adaptateur communautaire
  ([LFM2.5-8B-A1B-Coder-LoRA](https://huggingface.co/josephmayo/LFM2.5-8B-A1B-Coder-LoRA)), non officiel.
- **Plein réglage** : 8,3 B × ≈ 16 octets (poids, gradients, états d'Adam) ≈ 133 Go, hors d'une H100 sans astuces
  (calcul, pas une mesure). LoRA BF16 : 16,6 Go de poids.
- **vLLM 0.32** (source locale) : `Lfm2MoeForCausalLM` déclare `SupportsLoRA`, `IsHybrid`, `SupportsQuant` ; analyseur
  d'outils `lfm2_tool_parser.py` présent ; **pas de `SupportsEagle`**, donc pas de tête de spéculation dans vLLM. C'est
  ce qui permet de recharger un adaptateur LoRA à chaud pendant l'on-policy (non testé sur les experts).

### 1.5 Un professeur de même tokenizer
- **LFM2-24B-A2B** (24 B, 2,3 B actifs, 40 couches, 64 experts dont 4, vocabulaire 65 536,
  [fiche](https://huggingface.co/LiquidAI/LFM2-24B-A2B)). **Vérifié ici** sur les `tokenizer.json` : 64 400 entrées
  identiques, fusions identiques, normaliseur, prétokeniseur et décodeur identiques ; les 507 jetons ajoutés du 8B sont
  dans le 24B au même numéro ; le 24B ajoute `<think>` et `</think>` (64 400, 64 401). Les gabarits de conversation
  diffèrent (3 099 contre 5 487 octets). Aucun score d'outils ni τ publié.
- **LFM2.5-8B-A1B et LFM2.5-24B-A2B** : `tokenizer.json` identiques (même empreinte SHA-256 sur le Hub), vocabulaire
  128 000, contexte 128 K, donc **différents de LFM2**. Repères du fabricant, non vérifiés par nous : LFM2.5-8B-A1B τ²
  retail 39,8, telecom 88,1 ([fiche](https://huggingface.co/LiquidAI/LFM2.5-8B-A1B)) ; τ³-Bench Banking : LFM2.5-24B-A2B
  8,04, Gemma-4-26B-A4B-it 4,54 (utilisateur GPT-5.2, BM25, température 0). Mais LFM2.5-8B-A1B est **« reasoning-only »**
  (une chaîne de pensée avant chaque réponse, [billet](https://www.liquid.ai/blog/lfm2-5-8b-a1b)), ce qui allonge les
  sorties, et la porte 0 ne l'a pas mesuré. Il a une brouillonne de spéculation de 328 M (« DSpark »), annoncée ≈ ×2,5
  sous SGLang.

## 2. Ce que nos données disent
- **Le SFT filtré a déjà marché** sur un élève proche : 26B 315 → 340/360 (31B : 345), +1,4 point sur les 18 tâches
  réservées, 2 584 conversations, 17,7 M jetons, 175 min à 3 430 jetons/s sur H100, ≈ 6,9 $ de carte et ≈ 2 $ de
  robots pour la séance réussie, ≈ 14 $ avec les essais ratés (`mesures/distillation-26b-17-11.md`).
- **Les traces brutes du 31B sont sur le Mac** (`~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/m1-g31/donnees/`,
  `journal.jsonl` et `textes.jsonl`), donc on peut les rendre au gabarit de LFM2 sans GPU. Au rejeu, le préfixe commun
  fait 6 521 jetons LFM2 contre 6 123 jetons Gemma (`mesures/porte0-epinglage-21-11.md` § 3).
- **L'écart de départ est inconnu** : aucune qualité de LFM2 mesurée. Le 26B partait de −30 points ; un 1,5 B actif
  partira sans doute de plus loin (le plan du moonshot cite un 3B sur τ² retail, pass^1 de 2,5 à 40 % après SFT, et
  pass^3 à 10 %).
- **Coûts de référence** : H100 1,70 à 1,90 $/h ; robots 0,30 à 0,42 $ les 1 000 conversations ; porte 1 du moonshot
  chiffrée **3 à 8 $** (`banc/plan-moonshot-19-11.md`).
- **Notre faiblesse restante est le crédit W2** (51/60 contre 60/60 pour le 31B) : c'est là qu'un petit élève risque le
  plus, et là que l'on-policy apporte le plus en principe (erreurs composées sur des conversations longues).

## 3. Les options

Heures de GPU : pour l'entraînement, borne haute tirée de notre 26B (≈ 2 s de carte par conversation et par époque :
175 min pour 2 × 2 584). LFM2 a 2,5 fois moins de paramètres actifs, mais sa vitesse d'entraînement n'est pas mesurée.
Tout chiffre de cette colonne au-delà du SFT est une **hypothèse**.

| Option | Principe en une ligne | Ce qui la soutient | Risques | Faisable sur une H100 | Ordre de grandeur |
|---|---|---|---|---|---|
| **A. SFT filtré** (notre recette) | LoRA sur les seules conversations parfaites du 31B (et du 26B distillé), rendues au gabarit LFM2, perte sur les sorties | Notre +25 points sur le 26B ; Tiny Aya et Qwen3-4B sur τ² (plan du moonshot) | Hors politique : l'élève n'apprend pas à se rattraper de ses propres erreurs ; fiabilité (pass^k) basse chez les petits | Oui (16,6 Go de poids) | 1,5 à 3 h, **3 à 8 $** avec la qualité (porte 1) |
| **B. On-policy DAgger** (ré-étiquetage) | L'élève joue avec les robots ; à chaque tour, le 26B distillé écrit sa propre réponse sur le même historique ; SFT de l'élève sur ces réponses | Théorie DAgger ; équivalence « préfixes élève + KL avant » ([2605.16826](https://huggingface.co/papers/2605.16826)) ; meilleure base pour un RL ensuite | Réponse du professeur non vérifiée tour par tour ; signal par réponse entière, pas par jeton ; deux modèles servis | Oui : 26B en FP8 sous vLLM (≈ 26 Go) + élève ; ou deux phases | 2 à 5 h pour 3 000 à 8 000 conversations, **5 à 12 $** (hypothèse) |
| **C. OPD entre tokenizers** (KL inverse échantillonnée par morceaux) | L'élève joue ; le 26B donne les `prompt_logprobs` du message de l'élève rendu au format Gemma ; écart par morceau de texte aligné, réparti sur les jetons de l'élève | Thinking Machines (×9 à ×30 moins cher que le SFT) ; GOLD 60 % du professeur entre tokenizers contre 91 % à tokenizer égal ; BPM, CAST | **Jamais testé en multi-tours à outils** ; conversion de la syntaxe des appels ; bruit d'alignement ; GOLD de TRL ne couvre pas notre boucle (code maison) | Oui, comme B (le professeur ne fait que du préremplissage, servi en cache de préfixe) | 2 à 6 h, **5 à 15 $** (hypothèse), plus 1 à 2 jours de code testé sur le Mac |
| **D. OPD à tokenizer égal** via LFM2-24B-A2B | SFT du 24B sur nos traces (même recette que le 26B), puis OPD exacte jeton par jeton 24B → 8B (GKD de TRL, `lmbda=1`, ou notre boucle) | Tokenizer vérifié identique ; la recette du fabricant (spécialisation, puis OPD) ; Thinking Machines et GOLD à tokenizer égal | Le 24B spécialisé doit d'abord égaler le 26B sur notre banque (aucun score τ ni outils publié) ; un entraînement de plus | Oui, mais serré si le professeur est en BF16 (48 Go) ; FP8 sous vLLM à vérifier | SFT du 24B ≈ 3 à 4 h (≈ 7 à 9 $, d'après le 26B), puis OPD 2 à 6 h : **15 à 30 $** (hypothèse) |
| **E. GRPO sur notre correcteur** | Groupes de 8 conversations par tâche ; récompense : 4 critères réussis, forte pénalité par action grave ; ancre KL au modèle SFT | MT-GRPO sur τ-bench (+3 à +11 points) ; LFM2.5 a eu du RL agentique ; TRL, `rollout_func` | Signal rare si l'élève échoue souvent ; piratage du correcteur (vu chez Liquid) ; 90 gabarits seulement, donc par cœur ; client simulé instable ; boucle à écrire | Oui en LoRA, vLLM colocalisé ; lent | 100 à 200 pas × 128 conversations : 13 000 à 26 000 conversations, robots 4 à 11 $, carte 7 à 15 h, **≈ 15 à 40 $** (hypothèse) |
| **F. GOLD de TRL tel quel** | `GOLDTrainer` avec `use_uld_loss=True` | Doc TRL ; exemple vers LFM2.5-VL | Un tour, pas d'outils ni de robot, professeur BF16 dans le même processus (26B : 48 Go + élève), réponses de 128 jetons par défaut | Douteux | Non chiffré : écarté tel quel, on reprend seulement son alignement |

## 4. Recommandation, en étapes

1. **Gratuit, sur le Mac, avant toute location.** Rendre les 2 584 conversations parfaites du 31B (et les parfaites du
   26B distillé, `m2-g26-distille/qualite/`) au gabarit de LFM2, appels d'outils en JSON. Vérifier l'analyseur
   `lfm2_tool_parser` de vLLM 0.32 sur ce rendu. Compter les jetons. Écrire et tester sur processeur, avec des modèles
   minuscules, l'alignement par morceaux de l'option C et la conversion des appels d'outils. Faire relire la licence LFM
   Open License v1.0.
2. **SFT filtré (option A) = la porte 1 déjà chiffrée, 3 à 8 $.** LoRA BF16 sur l'attention, les projections des
   convolutions et les couches denses, puis la même variante avec les experts (`target_parameters`) si l'écart dépasse
   20 points. Qualité au calme sur 360 conversations, 18 tâches réservées à part. Seuil : ≥ 310/360. Sinon, arrêt.
3. **On-policy avec le 26B distillé comme professeur**, servi par vLLM comme en production. D'abord l'option B
   (ré-étiquetage DAgger) : elle n'a besoin que des messages analysés, donc d'aucun alignement de jetons. Puis l'option C
   si l'écart reste supérieur à 3 points, surtout sur le crédit W2. Si C se révèle trop bruitée (écart par morceau
   incohérent au contrôle), prendre l'option D : le tokenizer de LFM2-24B-A2B est identique, mais il faut d'abord
   mesurer ce 24B une fois spécialisé.
4. **GRPO sur le correcteur (option E) en dernier**, seulement pour ce que l'OPD n'a pas pris : actions graves (pénalité
   forte), crédit W2. Garder l'ancre KL et les tâches réservées, et ne juger que sur elles.
5. Chaque étape payante garde sa page de dépense et son accord. L'ensemble 2 à 4 se situe vers **15 à 50 $**, au-dessus
   de la porte 1, et seulement si la porte 0 du débit passe.

## 5. À vérifier avant de dépenser
- **Le débit d'abord** : rien de ce qui précède ne vaut si LFM2 ne tient pas ≈ 102 appels/s (diagnostic du 21/11).
- **LFM2 ou LFM2.5** : LFM2.5-8B-A1B part de plus haut sur τ² (vendeur) et a un professeur 24B de même tokenizer, mais il
  raisonne avant chaque réponse (plus de jetons) et n'a pas été mesuré au débit. Il faut choisir avant la porte 1.
- **La vitesse d'entraînement de LFM2** (experts en `grouped_mm`, noyaux de convolution du Hub) : à lire au premier pas,
  comme pour le 26B, avec une durée bornée.
- **La mémoire de l'on-policy sur une carte** : 26B FP8 sous vLLM (≈ 26 Go) + élève sous vLLM + entraînement LoRA à
  7 000 jetons par conversation. Sinon, deux phases (sommeil de vLLM) ou deux cartes.
- **Les `prompt_logprobs` du 26B servi** : qu'ils correspondent bien aux log-probabilités du modèle (FP8 et MTP actifs),
  sur 30 conversations, comme le contrôle `/tokenize` de la distillation.
- **Le rechargement à chaud d'un LoRA LFM2 dans vLLM 0.32** (`SupportsLoRA` déclaré ; experts non prouvés), sinon une
  fusion par ronde.

## Sources
- Thinking Machines, [On-Policy Distillation](https://thinkingmachines.ai/blog/on-policy-distillation/)
- Agarwal et al., [GKD](https://arxiv.org/abs/2306.13649) ; Gu et al., [MiniLLM](https://arxiv.org/abs/2306.08543)
- TRL, [GOLD Trainer](https://huggingface.co/docs/trl/main/en/gold_trainer) ; Hugging Face, [Unlocking On-Policy Distillation for Any Model Family](https://huggingfaceh4-on-policy-distillation.hf.space/)
- [BPM, 2607.22334](https://arxiv.org/abs/2607.22334) ; [CAST, 2610.13257](https://arxiv.org/abs/2610.13257) ; [Niu et al., 2606.09456](https://arxiv.org/abs/2606.09456) ; [Zhao et al., 2605.16826](https://huggingface.co/papers/2605.16826)
- TRL, [OpenEnv et environment_factory](https://huggingface.co/docs/trl/en/openenv)
- [MT-GRPO + GTPO, 2604.02869](https://arxiv.org/abs/2604.02869) ; [Fission-GRPO, 2601.15625](https://arxiv.org/pdf/2601.15625) ; [AReaL-SEA, 2601.22607](https://arxiv.org/pdf/2601.22607) ; [2608.30067](https://arxiv.org/pdf/2608.30067)
- Liquid AI : [LFM2-8B-A1B](https://huggingface.co/LiquidAI/LFM2-8B-A1B), [LFM2-24B-A2B](https://huggingface.co/LiquidAI/LFM2-24B-A2B), [LFM2.5-8B-A1B](https://huggingface.co/LiquidAI/LFM2.5-8B-A1B), [billet LFM2.5-8B-A1B](https://www.liquid.ai/blog/lfm2-5-8b-a1b), [billet LFM2.5-24B-A2B](https://liquid.ai/blog/lfm2-5-24b-a2b)
- vLLM, [lfm2_moe](https://docs.vllm.ai/en/stable/api/vllm/model_executor/models/lfm2_moe/) ; source locale vLLM 0.32 et transformers 5.22 (`~/.cache/agent-sous-charge/`)

## Décision de l'orchestrateur après les relectures de Sol et de Fable (21/11, soir)
Relectures : `banc/relecture-entrainement-lfm2-sol-21-11.md`, `banc/relecture-entrainement-lfm2-fable-21-11.md`. Les deux convergent :
1. **SFT filtré d'abord** : gardé. **Pas d'alignement entre tokenizers** pour le SFT ni pour la suite : on convertit les messages, puis on tokenise avec l'élève.
2. **L'étape on-policy devient du DAgger** (l'élève joue, ses erreurs sont corrigées par un professeur et vérifiées par le correcteur, en repartant de l'état avant l'action), avec le **31B** comme professeur sur les points faibles (crédit W2 60/60 contre 51/60 pour le 26B distillé). L'option C (distillation jeton par jeton entre tokenizers) et le RL sortent du chemin tant qu'un besoin n'est pas prouvé.
3. **Étape 1, défauts à corriger avant tout** : syntaxe d'appel native de LFM2 (liste d'appels façon Python entre `<|tool_call_start|>` et `<|tool_call_end|>`, lue par le vrai analyseur de vLLM 0.32), jamais du JSON ; aucune donnée de qualité (graine 2026, tâches réservées) dans l'entraînement ; partir des messages structurés de l'export, pas du convertisseur de rejeu. La table de contrôles de Sol (§ 2) et les neuf contrôles de Fable deviennent une **porte bloquante sur le Mac** : zéro fuite, zéro écart sémantique, zéro appel non analysable, masques vérifiés, aucune troncature cachée, rejeu à blanc 2 584 sur 2 584.
4. **Évaluation finale protégée** : un jeu réservé, jamais utilisé pour décider pendant les itérations ; comparaison par gabarit et scénario, pas seulement le total.
5. **Le score 340/360 est sur notre banc Banque Aubépine**, pas sur τ³ public (abandonné le 04/11) : à dire ainsi partout.
6. **Pas une innovation de méthode** : de l'ingénierie connue bien faite. La revendication défendable : mesurer de façon reproductible le compromis qualité, coût et capacité d'un petit agent spécialisé sur un seul GPU.
7. **À trancher avant de dépenser** : le choix de l'élève (LFM2, LFM2.5-8B-A1B, autres) par un criblage court qualité et débit ; la licence LFM (usage commercial limité sous 10 M$ de chiffre d'affaires, dérivés compris) ; le seuil de débit (963/min ne vaut plus que × 1,57 sur la base à 615) ; le débit du modèle entraîné, à remesurer sur son propre trafic.
