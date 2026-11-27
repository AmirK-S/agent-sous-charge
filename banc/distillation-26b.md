# Distiller le 31B dans le 26B-A4B : recherche, méthode, séance prête (16/11/2026)

> But : que Gemma 4 26B-A4B (MoE, 128 experts dont 8 actifs, 3,8 milliards de paramètres actifs) applique le règlement
> bancaire comme le 31B, pour passer la règle de qualité (au plus 3 points perdus). Aujourd'hui : **297/360 contre
> 331/360**, soit −9,4 points ([folie](../mesures/folie-h100-11-11.md)). Idée A1 de Fable
> ([brainstorm](brainstorm-fable-16-11.md)), idée 14 de Sol ([brainstorm](brainstorm-sol-16-11.md)).
> Rien n'est loué ici. La séance est prête : `pod/distiller-26b.sh`, répétée à sec par `pod/distiller-26b-a-sec.sh`.

## 1. Ce que d'autres ont mesuré (novembre 2026)

| Question | Ce que disent les sources | Ce que nous en tirons |
|---|---|---|
| Mémoire, BF16 ou 4 bits | Unsloth : « 26B-A4B LoRA needs >40GB » ; pour ce MoE, chargement en 16 bits, avec ce commentaire : « MoE QLoRA not recommended, dense 31B is fine » ([guide Unsloth](https://unsloth.ai/docs/models/gemma-4/train)). Les experts sont des tenseurs 3D (`nn.Parameter`) que bitsandbytes ne quantifie pas ([pièges LoRA Gemma 4](https://huggingface.co/SubMaroon/gemma4-lora-traps)) : le « QLoRA » ne réduirait que l'attention et la MLP dense. | **LoRA en BF16**, pas de QLoRA. Poids de 48 Gio sur 80, il reste ≥ 25 Gio pour les activations. |
| Outils | Unsloth (rapide, mais : manque de mémoire dans Unsloth Studio, et format des experts fusionnés que vLLM ne charge pas, [fil NVIDIA](https://forums.developer.nvidia.com/t/anyone-have-a-solution-for-lora-training-of-recent-moe-models-like-qwen3-5-35b-a3b-or-gemma-4-26b-a4b-and-successfully-running-in-vllm/366223)) ; NeMo AutoModel (recette `gemma4_26b_a4b_moe_peft.yaml`, lancée sur 8 cartes, même fil) ; Axolotl (experts par `lora_target_parameters`, [doc Axolotl](https://docs.axolotl.ai/docs/agents/model_architectures.html)) ; TRL + PEFT. | Aucun n'est prouvé sur « une H100, outils d'agent, fusion, vLLM 0.32 ». Le plus simple qui tienne : **transformers et torch de l'image**, LoRA écrit à la main. |
| Couches MoE, routeur | `gate/up/down_proj` désignent la **MLP dense partagée**, pas les 128 experts ; une expression régulière lâche (`.*proj$`) attrape **le routeur** (`router.proj`) ; `v_proj` manque sur les 5 couches globales (`attention_k_eq_v`) et PEFT ne prévient pas ; les noms de la vision et de l'audio sont les mêmes que ceux du texte (pièges LoRA Gemma 4). Vérifié sur un Gemma 4 minuscule avec transformers 5.22 : mêmes noms, experts en `experts.gate_up_proj` et `experts.down_proj` 3D. | Cibles **ancrées** sur `model.language_model.layers.N.` : q, k, v, o et la MLP dense ; ni routeur, ni experts, ni plongements, ni vision. Leur nombre est recalculé depuis la configuration et vérifié avant d'entraîner (115 + 90 = 205 modules). |
| LoRA dans vLLM ou fusion | Le fil NVIDIA : l'adaptateur Unsloth sur experts fusionnés « did not load » ; en juillet, la seule voie proposée sert l'adaptateur non fusionné (`--enable-lora`), non confirmée. vLLM 0.32 déclare `SupportsLoRA` pour Gemma 4 (source locale, `models/gemma4.py`), sans preuve sur les experts. | **Fusionner.** Avec un LoRA non fusionné, chaque pas paie des noyaux en plus : or le 26B est déjà borné par le cœur Python du moteur (9 ms + 0,9 ms par séquence et par pas, [folie](../mesures/folie-h100-11-11.md)). |
| Service du fusionné, FP8 à la volée | vLLM charge Gemma 4 par les noms du checkpoint Hugging Face (`_gemma4_layer_weights_mapper`, `models/gemma4.py` l. 86-125 de vLLM 0.32). Un checkpoint fusionné garde la même taille totale que l'original (pièges LoRA Gemma 4 : 51 611 872 412 octets). | Fusion **dans des copies des fichiers d'origine** : mêmes clés, formes, types, métadonnées ; seuls les 205 poids visés changent. `--quantization fp8` s'applique comme au 26B d'origine. |
| MTP du 26B après réglage | La tête « assistant » (`gemma-4-26B-A4B-it-assistant`) n'est pas un modèle de brouillon générique ([doc vLLM MTP](https://docs.vllm.ai/en/latest/features/speculative_decoding/mtp/)) ; dans vLLM 0.32 elle lit le cache K/V du modèle cible et partage ses plongements (`models/gemma4_mtp.py`). Un Gemma 4 26B **modifié** (abliteration) avec la tête d'origine : 46 % d'acceptation à 3 tokens ([ai-muninn](https://ai-muninn.com/en/blog/dgx-spark-huihui-gemma4-fp8-mtp-34pct)), contre 74,4 % mesurés chez nous sur le 26B d'origine. | **Compatible** (le MTP ne change jamais les réponses : le modèle vérifie chaque token), mais **l'acceptation peut baisser** : elle est relevée à chaque service (spec.json). Plongements non touchés, donc le partage tient. |

## 2. Ce que nos données disent, mesuré sur le Mac avant toute dépense

- **Le gabarit servi range les résultats d'outils dans le tour du modèle** : `<|tool_call>…<tool_call|><|tool_response>response:…<tool_response|>`. Le masque d'Unsloth (`train_on_responses_only` sur `<|turn>model\n`) mettrait donc **les résultats d'outils dans la perte**. Il faut nos propres masques.
- **Ce que le 31B génère vraiment** (enregistrement en tokens du 10/11, `seances/reperage-gel-…/rejeu/conversations.jsonl`, 150 conversations) : un appel finit par `<|tool_response>` (573 fois), une réponse par `<turn|>`. Le premier appel d'un tour est exactement ce que l'historique garde (517 sur 518). **Après un résultat d'outil**, le 31B commence presque toujours par un bloc de pensée vide `<|channel>thought\n<channel|>` (401 sur 465), que l'historique remplace par `\n`. Ce `\n` reste hors de la perte.
- **Découpage sur 808 vrais textes du 31B** (même repérage) : 790 conversations découpées, 18 refusées (17 sans message du client, 1 réponse vide) ; et 1 seule incohérente du gabarit. **Tokens des morceaux mis bout à bout = tokens du texte entier : 790 sur 790** (tokenizer de Gemma 4, `tokenizers` 0.22).
- **Taille** : 6 457 tokens par conversation en moyenne (8 417 au plus), dont **260 de sorties du modèle (4 %)**. La tête n'est donc appliquée qu'à ces positions.

## 3. Les données (`outils/distillation_donnees.py`)

- **Entrée** : le journal et les textes complets d'un calme du 31B (`charge.calme … --textes … --part-textes 1`).
- **Système reconstruit** comme le banc le construit (consignes, règlement, bloc session de la tâche et de la graine). L'empreinte du règlement et des outils doit être celle de l'en-tête du journal.
- **Rendu** par le gabarit servi, comme vLLM 0.32 : bac à sable Jinja `trim_blocks` et `lstrip_blocks`, arguments en dictionnaire, contenu vide en chaîne vide.
- **Sortie** : des morceaux de texte, chacun « avec perte » (ce que le 31B a généré : appels d'outils, arguments, réponses) ou « sans perte » (système, outils, client, résultats d'outils, accueil fixe, balises du gabarit).
- **Ce qui est gardé** : réussite dans le journal et dans le texte, 0 action grave, verdict détaillé entièrement vrai, plafond non dépassé. Aucun appel coupé par la longueur ni en erreur. Aucun texte masqué.
- **Vérification sur le serveur** (`verifier`, bloquante) : sur 30 conversations, les tokens du `/tokenize` de vLLM (le vrai gabarit servi) doivent être identiques à ceux de chaque prompt rendu. Les tokens des morceaux doivent valoir ceux du texte entier. L'entraînement revérifie avec son propre tokenizer.

**Seulement le développement, graines nouvelles : comment c'est garanti.**

1. L'en-tête doit dire `partie = dev`. Chaque tâche doit être un gabarit `dev` et aucun gabarit `test`.
2. La graine de la séance ne peut être ni 2026 (toutes les qualités au calme), ni l'officielle (empreinte comparée à `banc/graine-officielle.txt`), ni « officielle:… ». Le script de la machine le vérifie avant toute installation.
3. Chaque conversation doit porter la graine que le calendrier de cette séance donne à son numéro. Un texte venu d'une autre séance est donc refusé.
4. Aucune graine de conversation ne peut appartenir aux 50 000 premières graines de conversation de 2026.
5. **3 tâches par scénario (18 sur 90) restent hors de l'entraînement.** Elles sont choisies par empreinte de leur nom. Leur qualité se lit à part : ce sont les seules jamais vues.

Tests : `outils/test_distillation.py` (13 tests : découpage, masques, refus un par un, graines, tâches réservées, vrai banc). Et `outils/test_distillation_lora.py` (4 tests torch sur un Gemma 4 MoE minuscule : cibles exactes, perte qui baisse, fusion au même format, fusionné = base + adaptateur).

## 4. La méthode choisie, et pourquoi

**LoRA en BF16, rang 32, alpha 32, sur l'attention et la MLP dense du modèle de langue (205 modules, ≈ 37 M paramètres) ; 2 époques ; taux 1e-4 (montée 5 %, cosinus) ; lots de 16 conversations ; perte sur les seules sorties du 31B ; puis fusion dans des copies des fichiers d'origine.**

- **La plus sûre** :
  - rien à installer : torch et transformers de l'image, aucun conflit avec vLLM ;
  - un format d'adaptateur qu'on écrit nous-mêmes, donc une fusion exacte (testée bit à bit) ;
  - aucune modification des experts ni du routeur : le routage, le FP8 du MoE et la tête MTP restent ceux qui ont été mesurés ;
  - le fusionné se sert comme l'original.
- **La moins chère** :
  - une seule carte, aucune location en plus ;
  - pas de QLoRA (il ne gagnerait rien sur les experts et coûterait en qualité) ;
  - pas de LoRA servi à chaque pas sur un moteur déjà borné par son CPU.
- **Ce qu'on laisse pour plus tard** :
  - le LoRA sur les experts (`target_parameters`) ;
  - Unsloth (plus rapide, mais masques et format des experts à refaire) ;
  - la réutilisation du préfixe de 5 568 tokens partagé : environ ×3 en vitesse, mais un risque de biais sur les gradients.

## 5. La séance (`pod/distiller-26b.sh`)

Elle se lance depuis le Mac : `bash pod/essai-h100-mac.sh --script pod/distiller-26b.sh --loueur … --id … --hote … --nom distillation-26b-<date>`. Ses étapes sont reprenables.

| Étape | Ce qui tourne | Défauts |
|---|---|---|
| (a) | Le 31B, pile des 331/360 sans l'hôte : gabarit figé, MTP à 3 avec le bloc gardé, 4 096 × 64. Contrôle du préfixe, puis **sa qualité de référence sur cette machine** (360, graine 2026, textes complets), puis les données. | `N_DONNEES=3400`, `CONCURRENCE_DONNEES=64`, `GRAINE_DONNEES=7300101`, `HOTE_31=0` |
| (b) | Export, puis vérification du gabarit sur le `/tokenize` du 31B encore servi. | `RESERVER=3`, `MIN_DONNEES=1000` |
| (c) | Entraînement, la carte libérée ; durée bornée, adaptateur sauvé à chaque époque. | `EPOQUES=2`, `RANG=32`, `ALPHA=32`, `LR=1e-4`, `ACCUMULATION=16`, `DUREE_ENTRAINEMENT_MIN=200` |
| (d) | Fusion hors du dossier de la séance (52 Go, jamais copiés vers le Mac). Le 31B est effacé si le disque manque. | |
| (e), (f) | Le 26B fusionné, servi comme le 26B des 297 (MTP du 26B à 3, rétention 32, FP8 à la volée), avec sa qualité (360, graine 2026) et son acceptation du MTP. Puis **le témoin** : le 26B d'origine sur la même machine. Si la règle est ratée, le distillé en BF16, pour savoir si le FP8 mange le gain. | `TEMOIN_26=1`, `QUALITE_BF16_SI_ECHEC=1`, `SEUIL_POINTS=-3` |
| (g) | `resume.json` et `resume.txt` : écart apparié avec le 31B sur tout, sur les tâches vues et sur les 18 réservées ; gain sur le témoin ; données ; pertes ; MTP. | |

**Répétition à sec** (`bash pod/distiller-26b-a-sec.sh`, environ 3 min) : faux vLLM, vrai banc d'E1, robot scripté (aucune API payante), entraînement et fusion simulés. Résultat dans la section 8.

## 6. Durée et coût estimés

| Poste | Estimation |
|---|---|
| Installation, poids du 31B (62 Go ; le 26B se télécharge en fond) | 15 à 30 min |
| 31B : démarrage, préfixe, qualité de 360 | 15 min |
| 31B : 3 400 conversations à 64 à la fois (≈ 2,5 conversations/s, hypothèse) | 20 à 30 min |
| Export et vérification | 5 min |
| Entraînement : ≈ 2 350 conversations × 6 500 tokens × 2 époques ≈ 31 M tokens, à 4 000 à 8 000 tokens/s (hypothèse ; le journal le donne dès le premier pas) | 65 à 130 min, plafonné à 200 |
| Fusion | 5 à 10 min |
| 26B distillé et témoin : deux démarrages et deux qualités de 360 | 25 min (+ 12 min si le BF16 est joué) |
| Résumé et copie | 10 min |
| **Total** | **3 h à 4 h 45 ; minuterie à 7 h** |

- **Carte** : 1,9 $/h × 3 h à 4 h 45, soit **5,70 à 9,00 $** (13,30 $ au pire, à la minuterie).
- **Robots** : 3 400 + 3 × 360 conversations (+ 360 en BF16), soit 4 500 à 4 850, à 0,30 à 0,42 $ les 1 000 (0,42 $ relevé au calme du 11/11) : **1,35 à 2,05 $**.
- **Total : environ 7 à 11 $.** Fable estimait 9 à 12 $.

## 7. Les risques

1. **Risque principal : le gain ne vient pas, ou ne vient que sur les gabarits vus.**
   - La qualité se juge sur les 90 tâches de développement. Ce sont les mêmes gabarits que ceux de l'entraînement, avec d'autres clients : le score sur « tout » est donc optimiste.
   - Le seul chiffre jamais vu porte sur les 18 tâches réservées (72 conversations), donc il est bruité, à ±5 points environ.
   - Règle à écrire d'avance (Fable, § 3.3 et 3.4) : viser −1 point, pas −3. Si l'écart sur les réservées est nettement pire que sur les vues, c'est du par cœur.
   - Le test se joue une seule fois, plus tard. C'est le repli A4 de Fable (la fraude au 31B) si A1 échoue.
2. **Vitesse de l'entraînement inconnue.** Les experts de transformers passent par `grouped_mm` sans noyau dédié. Si c'est plus lent que prévu, la borne de 200 min coupe l'entraînement, et l'adaptateur est sauvé quand même. Les données restent dans la séance et repartent pour une autre séance.
3. **Le FP8 à la volée peut effacer une partie du delta du LoRA**, qui est petit devant le pas du FP8. Le passage en BF16, automatique si la règle est ratée, le dira.
4. **Acceptation du MTP en baisse** après réglage : les réponses ne changent pas, seulement le débit. Elle est relevée.
5. **Version de transformers de l'image** différente de celle testée (5.22). Les contrôles s'arrêtent tout de suite et clairement : cibles comptées, logits recalculés comparés au modèle, tokens comparés au serveur.

## 8. Compte rendu de la préparation (16/11)

- **Répétition à sec : 29 contrôles sur 29 passent** (sortie `~/.cache/agent-sous-charge/a-sec-distillation/20261116-210540`). Elle couvre trois cas.
  - **Refus** : `GRAINE_DONNEES=2026` arrête la séance avant toute installation et tout service, et pose FIN.
  - **Échec simulé de l'entraînement** : (a) et (b) sont faits, rien d'autre ne démarre.
  - **Relance par la commande du Mac** : la marche du 31B n'est pas rejouée. Suivent l'entraînement, la fusion, le distillé (FP8, puis BF16), le témoin, le résumé, la copie vérifiée et la destruction simulée. Les arguments de chaque service et les révisions téléchargées sont vérifiés.
- **Défaut trouvé par la première répétition, corrigé** : la variable `D` du script masquait la variable locale de `marche()`, et l'export effaçait le dossier de la marche. Elle s'appelle maintenant `DONNEES`. Autre correction : une marche marquée faite sans son action indispensable est rouverte à la reprise (`rouvrir`).
- **Tests unitaires** :
  - `outils/test_distillation.py` : 14 sur 14 (venv du banc) ;
  - `outils/test_distillation_lora.py` : 4 sur 4 (torch 2.15 et transformers 5.22 sur le processeur ; Gemma 4 MoE minuscule).
- **Changement hors des nouveaux fichiers** : `pod/servir-gemma26.sh` accepte `MODELE_26=<dossier>`, servi sous `NOM_SERVI_26`. Sans cette variable, rien ne change, et la ligne de la révision reste lisible par `seance-commune.sh`.
