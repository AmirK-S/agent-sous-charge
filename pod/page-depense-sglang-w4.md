# Page de dépense : l'atelier SGLang et 4 bits (une H100, rejeu sans robots, 15 $ tout compris)

> Préparée le 19/11/2026 par une session de travail, **rien n'est loué** : la location attend la décision de
> l'orchestrateur (enveloppe d'Amir du 19/11, « perfect » à l'atelier ×N et au 4 bits ; atelier ×N dépensé : 17,25 $,
> `mesures/atelier-xn-19-11.md`). Exploratoire : développement seulement, **le rejeu ne valide jamais la qualité**.
> Rien ne se loue sans cette page relue et les répétitions à sec vertes sur le commit lancé.

## 1. Ce qu'on achète
Une H100 SXM chez Vast, la même séance que l'atelier ×N (`pod/x30-26b.sh`, sa protection, sa fin par la machine), pour
**deux paris** qui restent après l'atelier du 19/11 (plafond 535 à 615/min, carte limitée par le calcul, réglages de
vLLM épuisés) :
1. **SGLang v0.5.23** comme moteur, sur le même modèle fusionné, FP8 en ligne, MTP 3 avec la même tête ;
2. **le 4 bits W4A16** (outillage existant : `installer.sh`, `quantifier.py`, page `pod/page-depense-x30-26b.md` § 2) à
   deux puis trois instances sous MPS, MTP 3, contrôle du texte bloquant, repli MTP_K=0 ajouté d'office.
Et, juste après le témoin d'ouverture, deux paires A/A de la référence à 615/min : l'effet d'ordre vu le 19/11 a-t-il
disparu avec les corrections de master (de9a776 : état de départ vérifié, redémarrage après saturation) ?

Grille : `pod/atelier/grilles/atelier-sglang-w4.yaml` (ordre, durées et coût de chaque étape en tête du fichier, vérifiés
par `charge/tests/test_sglang_w4.py`). Mode d'emploi : `pod/atelier/LISEZMOI.md` § 8.

## 2. SGLang : ce qui est vérifié dans les sources, ce qui reste une hypothèse
Sources lues par cette session : l'archive de la version
[v0.5.23](https://github.com/sgl-project/sglang/releases/tag/v0.5.23) (2 novembre 2026, roues sur PyPI le 30 octobre,
`manylinux_2_34`, CPython 3.11 à 3.13). Chemins relatifs à
[`python/sglang/srt/`](https://github.com/sgl-project/sglang/tree/v0.5.23/python/sglang/srt).

**Vérifié**
- **Gemma 4 et son MTP** : modèles `models/gemma4_mm.py`, `gemma4_causal.py`, et l'assistant
  [`models/gemma4_mtp.py`](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/models/gemma4_mtp.py#L59)
  (`Gemma4AssistantForCausalLM`). `--speculative-algorithm NEXTN` avec cet assistant est **promu FROZEN_KV_MTP**
  ([`arg_groups/speculative_hook.py` l. 87-115](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/arg_groups/speculative_hook.py#L87-L115)) ;
  avec lui, `max_running_requests` passe à **48 d'office** et le préremplissage mêlé est coupé (l. 990-1011) : la
  configuration pose donc `--max-running-requests 64` (notre MNS). Le cookbook
  ([Gemma4.mdx](https://github.com/sgl-project/sglang/blob/v0.5.23/docs/cookbook/autoregressive/Google/Gemma4.mdx#L112))
  donne la forme : `--speculative-draft-model-path …-assistant --speculative-num-steps k --speculative-num-draft-tokens
  k+1 --speculative-eagle-topk 1` ; la révision de la tête se fixe par `--speculative-draft-model-revision`.
  Test officiel : `test/registered/spec/test_frozen_kv_mtp.py` (E4B, NEXTN, GSM8K, `/flush_cache`, acceptation lue
  dans `/server_info`).
- **Le rejeu en jetons, sans retokenisation** : `/v1/completions` accepte `prompt: List[int]`, `min_tokens`, `ignore_eos`,
  `stream_options` ([`entrypoints/openai/protocol.py` l. 372-407](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/entrypoints/openai/protocol.py#L372-L407)) ;
  une liste d'entiers part en `input_ids` tels quels ([`serving_completions.py` l. 98-103](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/entrypoints/openai/serving_completions.py#L98-L103)),
  `min_new_tokens` et `ignore_eos` transmis (l. 153-169). Le sel du rejeu passe par `/tokenize` (`prompt`,
  `add_special_tokens`, réponse `tokens`), présent ([`http_server.py` l. 1906-1920](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/entrypoints/http_server.py#L1906-L1920)).
  `prompt_tokens_details.cached_tokens` seulement avec `--enable-cache-report` (posé).
- **La remise à zéro du cache** : `/flush_cache` (GET ou POST, [`http_server.py` l. 1025-1040](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/entrypoints/http_server.py#L1025-L1040)) ;
  le planificateur ne vide **qu'au repos** et répond HTTP 400 sinon, et remet les métriques à zéro
  ([`managers/scheduler.py` l. 5518-5547](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/managers/scheduler.py#L5518-L5547)) :
  le drainage est donc vérifié par le serveur ; `charge.x30.vider_cache_sglang` réessaie jusqu'au 200.
- **Les métriques** (`--enable-metrics`, [`observability/metrics_collector.py`](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/observability/metrics_collector.py#L365)) :
  `sglang:num_running_reqs`, `num_queue_reqs`, `token_usage`, `spec_accept_length`, `spec_accept_rate` (l. 365-518),
  `prompt_tokens_total`, `generation_tokens_total` (l. 1856-1861). La sonde du générateur (`charge/sondes.py`) lit l'un
  ou l'autre moteur ; l'essai garde la longueur acceptée par pas du MTP.
- **La place mémoire** : SGLang réserve `(1 − mem_fraction_static) × mémoire libre mesurée avant son chargement` et donne
  le reste au cache, poids déduits ([`mem_cache/kv_cache_configurator.py` l. 2990-3007](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/mem_cache/kv_cache_configurator.py#L2990-L3007),
  `model_executor/model_runner.py` l. 1262) : la fraction se calcule donc **au démarrage de chaque instance**, sur la
  mémoire libre de ce moment (`pod/atelier/servir_sglang.sh`, `charge.x30.fraction_sglang`).
- **Le FP8 en ligne charge d'abord le BF16** : sans point de contrôle FP8, les experts sont créés en `params_dtype`
  ([`layers/quantization/fp8.py` l. 1545](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/layers/quantization/fp8.py#L1545)),
  tous les poids chargés puis quantifiés ([`model_loader/loader.py` l. 1028-1031](https://github.com/sgl-project/sglang/blob/v0.5.23/python/sglang/srt/model_loader/loader.py#L1028-L1031)) ;
  le chargement par couches (`--load-format layered`, l. 1103-1137) exige `load_weights_to_module`, absent du Gemma 4.
  Conséquence : ≈ 48 Gio transitoires par instance (mesure de vLLM du 11/11 pour le 26B en BF16). **Deux instances
  SGLang ne tiennent pas** (la seconde n'a que ≈ 42 Gio libres) : la place les refuse avant tout démarrage ; il faudrait
  un point de contrôle FP8 sérialisé, non outillé ici.
- **Le cache hiérarchique** existe (`--enable-hierarchical-cache`, `--hicache-size` en Go d'hôte,
  `--hicache-write-policy`, [doc des arguments](https://github.com/sgl-project/sglang/blob/v0.5.23/docs/docs/advanced_features/server_arguments.mdx)) ;
  la clé HOTE_GIO_TOTAL le pose, mais la grille le laisse à 0 (voir les hypothèses).
- **Versions** : `torch==2.14.1`, `transformers==5.19.0`, `flashinfer_python[cu13]==0.7.2`, `sglang-kernel==0.4.10`
  ([pyproject](https://github.com/sgl-project/sglang/blob/v0.5.23/python/pyproject.toml)) : CUDA 13, pilote ≥ 580
  (nos H100 Vast : 595 et 615).
- **Les erreurs fatales** : « Scheduler hit an exception » (`managers/scheduler.py` l. 6372), « Received sigquit from a
  child process » (`entrypoints/engine.py` l. 1978), ajoutées à `charge.x30.FATALE`.

**Hypothèses (non vérifiées, la séance les tranche)**
- **Le 26B-A4B avec MTP sur UNE carte** : le cookbook dit « The 26B-A4B MoE model requires `--tp 2` when MTP is
  enabled » (l. 112) sans donner la raison ; en BF16 la mémoire tient sur une H200, ce n'est donc pas seulement la
  place. Risque premier : le service refuse de démarrer ou rend du charabia. Le contrôle du texte (quatre réponses
  connues par instance, seules puis en concurrence) est bloquant ; un échec saute les configurations SGLang.
- La consommation de SGLang en FP8 égale celle de vLLM (26,34 Gio, poids, tête MTP, hors torch), et une marge de 8 Gio
  hors part statique suffit (activations, graphes de la cible et du brouillon) ; la place réelle est relue dans le
  journal (« Load weight end », « KV Cache is allocated »).
- Le FP8 en ligne de SGLang (par tenseur, dynamique) vaut celui de vLLM pour la qualité : le contrôle du texte le
  surveille, le rejeu ne le mesure pas.
- Le cache hiérarchique avec le MTP gelé et l'attention à fenêtre du Gemma 4 : non vérifié, donc laissé à 0 ; une
  instance SGLang a ≈ 40 Gio de cache sur la carte (contre 2 × 9,4 Gio pour la référence).
- MBT ↔ `--chunked-prefill-size` et MNS ↔ `--max-running-requests` : mêmes rôles, pas la même mécanique (SGLang ne mêle
  pas préremplissage et décodage avec le MTP gelé).
- Les jetons par ms de calcul ne sont **pas comparables** (pas de durée par pas comme les crochets de vLLM) : SGLang se
  classe sur le plafond, le tour p95 et le premier token p99 seulement.

## 3. Le 4 bits
Rien de nouveau dans la quantification : la page de l'atelier ×30 (`pod/page-depense-x30-26b.md` § 2) reste la
référence (GPTQ W4A16 en groupes de 32, `pack-quantized`, Marlin MoE, tête MTP en BF16, calibration sur le
développement seul, ≤ 120 min, sinon « 4 bits indisponible » et la séance continue). Le repli MTP_K=0 est ajouté d'office
quand le contrôle du texte casse avec le MTP (`balayer.py`, `ajouter_sans_mtp`), borné à 3 essais
(`X30_REPLI_MAX_ESSAIS=3`).

## 4. Le budget : 15 $ tout compris
- Location par `python3 pod/louer_vast.py --seance x30 --plafond-seance 15` : échéance absolue, arrêt dur à 14 $ de
  location. **Le plafond et l'arrêt dur viennent du fichier de la location** (`pod/x30-26b-mac.sh` le lit et refuse hors
  de 2 à 20 $ ; avant la relecture de Sol, il exigeait 20 $ et aurait refusé cette location après sa création) ; le
  chemin exact est répété à sec (`--location` d'un fichier à 15 $). Réserve déduite d'emblée : trafic au pire ≈ 0,4 $ (110 Go descendants au pire, `louer_vast.py` ; image
  30, poids 52, llm-compressor 8 et le venv de SGLang, ≈ 10 Go estimés, y tiennent : ≈ 102 Go), disque arrêté
  48 h ≈ 1,6 $, robots 1,5 $ (réservés par la séance x30, **non dépensés** : aucune qualité au calme ici). Location
  permise ≈ 11,5 $, soit ≈ 6 h 34 à 1,75 $/h.
- Prévu (tableau de la grille ; essais de ≈ 8 min avec la chauffe fixe de 240 s du 19/11 ; deux paires A/A de la
  référence à 615/min après le témoin d'ouverture, ≈ 1,9 $, pour vérifier que l'effet d'ordre a disparu avec de9a776) :
  ≈ 6 h 21, **≈ 11,1 $**, de justesse sous la location permise ; au pire ≈ 9 h 37, 16,8 $ (coupé par l'échéance absolue, rien ne dépasse 15 $) : une quantification de plus
  de ≈ 75 min ou les replis, et les plafonds du 4 bits ne sont pas joués (le balayage refuse ce qui ne finirait pas
  avant l'échéance, le témoin de clôture gardé). Projet après la séance : ≈ 339 $ + 11 $ ≈ 350 $ attendu, 354 $ au
  plus (le plafond mécanique).
- Aucun A/B/B/A (X30_ABAB_MAX=0) : un levier au-dessus de 615/min reste un meilleur provisoire ; sa confirmation
  (≈ 2,3 $) se propose à part.
- Disque (180 Go) : estimé au plus haut pendant la fusion, image 30 + origine 52 + fusion 52 + llm-compressor 8 +
  SGLang ≈ 10 et son cache ≈ 10 ≈ 162 Go (une estimation, pas une borne mesurée) ; d'où les **seuils contrôlés avant
  chaque étape** (`installer.sh`) : fusion 58 Gio libres, quantification 24, llm-compressor 12, SGLang 24 ; les deux venv
  ne s'installent en fond pendant la fusion que si 94 Gio sont libres, sinon après elle (l'origine effacée) ; sous un
  seuil, l'étape est sautée et dite ; chaque échec efface ce qu'il a laissé (fusion ou point de contrôle partiel, venv,
  cache d'installation). Avant l'archive (`charge/pod/fin_machine.sh`) : la taille de la séance plus 1 Gio, sinon les
  poids et venv reproductibles sont effacés d'abord.

## 4 bis. La fin de la machine
- **La destruction après la preuve** de la copie vérifiée (archive en flux parallèles, `charge/pod/archive_flux.py`,
  fusionnés dans master) : pas de `FIN_ARRET_CONSERVE` pour cette séance, le disque n'est donc jamais facturé au-delà.
- **Sans preuve** (copie ratée ou coupée) : l'arrêt sans destruction, disque conservé, et seulement dans ce cas. Puis
  (seconde relecture de Sol, P0) **la garde du Mac récupère d'elle-même** (`pod/louer_vast.py`, `recuperer_auto`, champ
  `recuperation_auto` des séances x30) : 5 min après l'arrêt constaté, **un seul** essai de `pod/recuperer-cloture.sh`
  (redémarrage, copie par `archive_flux.py`, taille et SHA-256 vérifiés, preuve, destruction par la machine, sinon par
  l'API, puis vérifiée par l'API), refusé au-delà de la réserve du disque. (Troisième relecture de Sol) la borne
  budgétée est la borne réelle : le script vise 40 min, la garde tue son groupe de processus à 45 min, le coût est
  compté sur 45 min ; une récupération tuée ou ratée qui laisse l'instance redémarrée est **arrêtée et vérifiée** par
  la garde (essais répétés, alerte à chaque échec), le GPU ne reste jamais facturé. Coût au plus : 45 min à
  1,75 $/h ≈ 1,3 $ (dans la réserve de 3,5 $, robots compris).
- **Si ça échoue encore** : l'instance reste arrêtée, la garde écrit une ALERTE visible (`<nom>-ALERTE.txt`, notification
  du Mac) avec le coût de son disque : **≈ 0,8 $ par jour** (180 Go à ≈ 0,133 $/Go/mois), hors des 15 $ au-delà des 48 h
  de réserve ; la suite (récupération à la main, destruction) remonte à Amir. C'est voulu : la règle d'Amir
  (« ne jamais perdre les journaux », 17/11) interdit de détruire sans copie vérifiée. Le disque arrêté est donc la
  seule dépense sans borne mécanique, connue à l'avance (≈ 0,8 $ par jour) et surveillée par l'orchestrateur.

## 5. Ce qui arrête ou saute, sans arrêter la séance
- SGLang : installation ou vérification ratée (version, modules, options, commandes complètes refusées par son analyseur,
  CUDA ; le tout borné à 25 min, venv et cache effacés) ⇒ `etapes/sglang.incompatible`, configurations refusées ; deux
  instances ⇒ refusées par la place.
- **Repli SGLang sans MTP** : si le service avec MTP ne démarre pas ou rate le contrôle du texte (le cookbook demande
  `--tp 2` pour le 26B avec MTP), la même configuration sans MTP est ajoutée d'office (`-sans-mtp`, 3 essais au plus).
- 4 bits : quantification ratée ou trop longue ⇒ configurations w4a16 refusées ; texte cassé avec MTP ⇒ repli sans MTP.
- **Contrôle du texte** : réponses EXACTES, sur chaque instance, seules puis en concurrence, tout bloquant : la réponse
  normalisée (mise en forme, espaces, ponctuation finale, amorce « la réponse est » retirées) est le seul nombre, signe
  compris, égal à l'attendu (« -5 » et « 5 du charabia » refusés) ; le code ORANGE-47 égal après normalisation.
- **Rejeu** : chaque appel doit rendre la longueur demandée dans une usage EXPLICITE (`completion_tokens`), avec une fin
  valide (`finish_reason`, puis `[DONE]`) ; au-delà de 0,2 % d'écarts, l'essai n'est pas mesuré. Le vidage du cache est
  obligatoire hors répétition à sec.
- **Paires A/A** : deux paires complètes et exploitables exigées ; sinon une reprise (≈ 1,9 $), puis, toujours
  incomplètes, ou « suspect », toutes les comparaisons de la séance sont dites indécises ; la grille continue.
- Plafonds : joués seulement après un criblage tenu avec de la marge (tour p95 ≤ 6,0 s, premier token p99 ≤ 1,2 s).
