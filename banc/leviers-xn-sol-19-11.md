**Je privilégierais MTP 4/5, puis l’ordonnancement et les graphes, avant le 4 bits ou un changement de moteur.** Ce sont les essais les moins chers pour exploiter le montage qui fonctionne désormais.

Deux limites à garder visibles :

- **615/min est un palier tenu, pas le plafond.** Les gains doivent se mesurer contre le résultat de la séance plafond en cours.
- **×26,6 est actuellement un résultat de rejeu.** La qualité conservée sous charge reste à démontrer pour parler de clients servis correctement.

Lecture seule respectée : aucun fichier modifié, aucune clé lue, aucun accès au pod. Le code local inspecté correspond exactement au tag **v0.32.0**.

**1. Ce que nos chiffres permettent de prévoir**

Le multiplicateur est :

\[
×N = \frac{\text{conversations/minute}}{1385/60}
\]

| Débit | Multiplicateur |
|---:|---:|
| 615/min | ×26,6 |
| 707/min | ×30,6 |
| 814/min | ×35,3 |

Les mesures donnent quatre indications fortes :

1. MPS a déjà porté le débit tenu de 465 à 615/min, soit **au moins +32 %**.
2. Le premier token conserve une grosse marge à 615/min : 0,62 s contre une limite de 2 s.
3. Le cache KV occupé à environ 30 % ne signale pas un manque immédiat de mémoire.
4. Les 645 à 690 W signalent une carte très sollicitée, mais **ne prouvent ni une saturation du calcul ni une saturation de la bande passante mémoire**.

Sources du projet : [MPS du 19/11](mesures/mps-runner-19-11.md), [atelier du 18/11](mesures/atelier-x30-18-11.md), [diagnostic](mesures/diagnostic-26b-18-11.md).

Les fourchettes ci-dessous sont des **hypothèses de criblage**, pas des gains mesurés ni des intervalles statistiques. Elles portent sur le **plafond du montage actuel**, encore inconnu. Une hausse de 10 % représenterait environ 62/min si ce plafond était 615/min. **Les gains ne s’additionnent pas.**

Coût GPU indicatif à 1,94 $/h :

- **Petit essai** : 10 à 16 min avec redémarrage, soit 0,32 à 0,52 $.
- **Recherche d’un candidat** : 18 à 28 min, soit 0,58 à 0,91 $.
- **Changement de pile** : installation et validation en plus.

**2. Leviers classés par intérêt pour le prochain atelier**

**Priorité A : optimiser les deux FP8 sous MPS**

| Levier | Mécanisme et gain plausible | Réglage exact v0.32.0 | Coût et risque |
|---|---|---|---|
| **MTP 4** | Plus de tokens émis par vérification. **−10 à +20 %** envisagés. Sans MPS, le précédent essai donnait seulement 0 à 7 %, indécis. | Dans `--speculative-config`, conserver la configuration actuelle et mettre `"num_speculative_tokens":4`. | Petit essai. Pas plus longs, graphes différents. |
| **MTP 5** | Même mécanisme. **−20 à +25 %** envisagés, plus incertains. | `"num_speculative_tokens":5` | Petit essai après K4. Coût supplémentaire du brouillonneur et acceptation tardive plus faible. |
| **MNS 96 puis 128** | Davantage de requêtes avancent ensemble. **0 à +15 %** si 64 limite les lots ; régression possible sinon. | `--max-num-seqs 96`, puis `128` | Petit essai. Augmente aussi les tampons, les graphes et les activations. |
| **Séparer capacité et admission** | Évite de confondre effet des graphes et effet du nombre de requêtes actives. **0 à +10 %**, surtout utile pour comprendre le plafond. | `--max-num-seqs 128 --max-num-active-seqs 64`, puis `96`, puis `128` | Un ou deux essais ciblés. Plus d’actives peut dégrader la durée du pas. |
| **MBT plus grand** | Absorbe davantage de préremplissage par pas, éventuellement moins de file. **−15 à +15 %**. | `--max-num-batched-tokens 8192`, puis `16384` seulement si 8192 aide. | Petit essai. Peut ralentir tous les décodages et dégrader le p99. |
| **MBT plus petit** | Réduit les gros pas mixtes préremplissage/décodage. Peut relever le plafond limité par la latence. **−15 à +15 %**. | `--max-num-batched-tokens 2048`, puis éventuellement `1024`. | Petit essai. Risque de laisser grossir la file de préremplissage. |
| **Morceaux de préremplissage** | Empêche une longue requête de monopoliser le budget d’un pas. **0 à +10 %** envisagés avec notre forte réutilisation du préfixe. | Garder `--enable-chunked-prefill`, tester `--long-prefill-token-threshold 512`, `1024`, `2048`. | Petit essai. Un seuil trop petit multiplie les passages. |
| **Morceaux adaptatifs** | Relève le seuil quand peu de requêtes pourraient utiliser le budget. | Ajouter `--long-prefill-token-threshold-adaptive` à un seuil non nul. | Après le meilleur seuil fixe. Gain inconnu, probablement faible. |
| **Graphes jusqu’à 1024** | Évite les chemins moins rapides quand la taille de vérification dépasse les graphes capturés. **0 à +10 %**, seulement si couverture insuffisante. | Atelier : `GRAPHES_MAX: 1024`, soit `--max-cudagraph-capture-size 1024`. | Petit essai, compilation plus longue et mémoire supplémentaire. |
| **Part de calcul MPS** | Modifie les ressources disponibles à chaque contexte et leur recouvrement. **−30 à +10 %**. | `CUDA_MPS_ACTIVE_THREAD_PERCENTAGE=75`, puis `50`, référence 100. | Petit essai. Ce n’est pas une réservation exclusive de 75 ou 50 % de la carte. |
| **CPU et NUMA** | Évite qu’API, moteurs, collecte et MPS se disputent les mêmes cœurs ou une mémoire distante. **0 à +15 % si attente CPU prouvée**, sinon presque rien. | `taskset` / `numactl`, après lecture de la topologie. Aucun argument vLLM équivalent. | Peu coûteux si préparé. Mauvais placement ou quota CPU : régression possible. |
| **Deux frontaux API** | Parallélise tokenisation, préparation et traitement HTTP. **0 à +10 %** si le frontal limite. | `--api-server-count 2`, puis éventuellement `4`. Atelier : `API_SERVEURS`. | Petit essai. Ne dédouble pas le cœur moteur. |
| **Une instance à u 0,94** | Supprime duplication des poids, des moteurs et une partie de la concurrence. **−40 à +10 %** envisagés. | `--gpu-memory-utilization 0.94`, une instance, sans MPS. | Petit essai instructif. Risque de retrouver le plafond CPU d’un seul moteur. |

Les paramètres d’ordonnancement, dont les nouveaux `max_num_active_seqs` et `long_prefill_token_threshold`, sont vérifiés dans [scheduler.py du tag 0.32.0](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/scheduler.py). Le seuil par requête s’applique lorsque plusieurs requêtes sont présentes ; `0` désactive ce cap. Les réglages des graphes figurent dans [compilation.py](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/compilation.py).

**Pourquoi MTP 4/5 mérite le premier essai**

Avec 73,6 % d’acceptation et exactement trois propositions par pas :

```text
K3 : 1 + 3 × 0,736 = 3,208 tokens émis par pas
K4 : 1 + 4 × 0,736 = 3,944, soit +23 % à durée constante
K5 : 1 + 5 × 0,736 = 4,680, soit +46 % à durée constante
```

Les deux dernières lignes sont des scénarios optimistes, **pas des prévisions**. Le Gemma 4 assistant exécute du travail supplémentaire pour chaque proposition ; les propositions tardives sont moins souvent acceptées. Le bon indicateur est donc **tokens émis par milliseconde**, pas le taux d’acceptation seul. La définition des compteurs est vérifiée dans [les métriques spéculatives](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/spec_decode/metrics.py#L107).

**Priorité B : leviers à déclencher selon le diagnostic**

| Levier | Mécanisme et gain plausible | Réglage exact ou action | Coût et risque |
|---|---|---|---|
| **KV en FP8** | Réduit la mémoire et les octets lus pour l’attention. **0 à +10 %** envisagés ici ; aucune raison d’attendre ×2 avec 30 % d’occupation. | `--kv-cache-dtype fp8_e4m3` | Chargement, test du texte et qualité obligatoires. Compatibilité complète Gemma4 + assistant + ancien runner à vérifier au démarrage. |
| **KV FP8 partiel** | Garde certaines couches dans leur précision normale. | `--kv-cache-dtype-skip-layers ...` existe ; choix des couches à déterminer, pas de liste universelle à recopier. | Deuxième phase si le FP8 global dégrade la qualité. |
| **Autre moteur d’attention** | Change les noyaux utilisés pour préremplissage et décodage. **−15 à +10 %** envisagés. | `--attention-backend FLASH_ATTN` ou `FLASHINFER` | Petit essai après prévol. Le précédent essai FlashInfer ne prouvait pas un gain sous l’ancien runner. |
| **Autre moteur MoE** | Change le traitement des experts et de leur quantification. **−20 à +15 %**, très dépendant des formes réelles. | `--moe-backend triton`, `deep_gemm`, `cutlass`, `flashinfer_cutlass`, `flashinfer_trtllm`… | Seuls les chemins acceptés au démarrage comptent. Un nom disponible ne signifie pas un noyau compatible avec notre modèle. |
| **Cache hôte 400 → 0** | Supprime le connecteur et ses copies, mais peut forcer beaucoup de recalcul. Gain faible possible, **perte importante possible**. | Atelier : `HOTE_GIO_TOTAL: 0`. | Bas rang. Notre historique montre qu’une baisse des hits hôte a déjà accru le préremplissage de 52 %. |
| **Connexions CUDA sous MPS** | Change les files d’envoi et leur partage. **−10 à +5 %**. | `CUDA_DEVICE_MAX_CONNECTIONS=2`, `8`, `16`, `32`. | Seulement si les traces montrent des trous ou une contention d’envoi. |
| **Priorités MPS** | Favorise un client lorsque les services ont des rôles différents. **0 % attendu pour deux instances identiques**. | `CUDA_MPS_CLIENT_PRIORITY=0` normal, `1` priorité inférieure. | Pas encore autorisé par la liste blanche de l’atelier. Risque de mauvais p99 pour le client défavorisé. |
| **Intervalle de streaming** | Réduit détokenisation et sérialisation des fragments. **0 à +5 %**. | `--stream-interval 8`, référence actuelle 4. | Contrôler le premier fragment reçu par le client et les réponses courtes. |
| **Hash du préfixe** | Réduit un coût CPU de calcul des identifiants de blocs. **0 à +3 %** envisagés. | `--prefix-caching-hash-algo xxhash` ou `xxhash_cbor`. | Paquet `xxhash` requis ; hash non cryptographique. Faible priorité. |
| **Logs et instrumentation** | Réduit le travail CPU et les écritures. Gain probablement faible, à mesurer. | `--disable-uvicorn-access-log`. Garder `--enable-log-requests` et `--enable-log-outputs` désactivés. | Ne pas retirer les statistiques nécessaires au verdict. Mesurer le coût propre de la collecte. |

**Piège important du KV FP8 :** `--calculate-kv-scales` **n’existe plus dans v0.32.0**. Sans échelles présentes dans le checkpoint, le code utilise des échelles de 1,0 et avertit du risque de qualité. Le support du type FP8 ne suffit donc pas à déclarer notre montage validé. Sources : [cache.py](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/cache.py), [gestion des échelles KV](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/quantization/kv_cache.py#L115), [backend FlashAttention](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/attention/backends/flash_attn.py#L479).

Les réglages MPS et leurs limites sont documentés par [NVIDIA](https://docs.nvidia.com/deploy/mps/latest/appendix-environment-variables.html). L’atelier permet déjà le pourcentage de threads et le nombre de connexions. Une valeur différente par instance demanderait une modification du lanceur.

**Priorité C : modifier le nombre d’instances, l’agent ou la pile**

| Levier | Mécanisme et potentiel | Réglage ou action | Coût et risque |
|---|---|---|---|
| **Deux instances W4A16** | Réduit les lectures de poids ; vérifie si le noyau 4 bits bat réellement le FP8. **−30 à +20 %** envisagés. | Atelier : `POIDS: w4a16`, deux instances. | Quantification 45 à 120 min si absente, puis qualité. Le calcul et la déquantification peuvent annuler le gain mémoire. |
| **Trois instances W4A16** | Ajoute un moteur et davantage de recouvrement, avec poids plus petits. **−30 à +30 %** envisagés. | `POIDS: w4a16`, `N_INSTANCES: 3`, MPS, ancien runner. | Comparer aux deux W4A16. La troisième instance ne crée pas 50 % de puissance GPU. |
| **Trois FP8 “plus petites”** | Réduire seulement leur cache ne suffit pas. | **Impossible avec les copies actuelles** : 3 × 26,34 = 79,02 Gio avant cache, activations et graphes, sur 79,22 Gio. | Exigerait une autre architecture : partage physique des poids, poids déportés ou quantification. |
| **Routage préfixe + charge** | Préserve les historiques chauds tout en évitant une instance surchargée. **0 à +10 %** si déséquilibre mesuré. | Modification du routeur : affinité de conversation, puis charge estimée. | Le routage conversationnel existe déjà. Ne jamais envoyer tout le préfixe commun sur une seule instance. |
| **Raccourcir les 6 300 tokens** | Réduit tokenisation, attention et place occupée par les historiques. **0 à +10 %** pour le seul préfixe commun ; davantage reste à démontrer. | Modifier le prompt sur le développement, garder les outils figés et le préfixe stable. | Qualité obligatoire. La majorité du préfixe est déjà réutilisée. |
| **Réduire sorties et appels de l’agent** | Supprime directement du décodage ou des appels complets. Potentiel éventuellement supérieur aux micro réglages. | Réponses moins verbeuses, résultats d’outils moins redondants, historique mieux construit. | Gain impossible à chiffrer sans essais de qualité. Ne pas raccourcir artificiellement les réponses au prix d’échecs métier. |
| **EAGLE3** | Remplace le MTP par un autre brouillonneur. **−40 à +10 %** envisagés, confiance faible. | `--speculative-config '{"method":"eagle3","model":"RedHatAI/gemma-4-26B-A4B-it-speculator.eagle3","num_speculative_tokens":3}'` | 20 à 40 min estimées. Compatibilité avec la cible distillée à contrôler. |
| **DFlash** | Propose plusieurs tokens en parallèle, plutôt que par étapes successives. Potentiel inconnu sur notre charge. | Le type `dflash` existe en 0.32, mais la recette Gemma4 + ancien runner + MPS n’est pas entièrement vérifiée. | Prévol plafonné. Ne pas présenter une commande de développement comme recette v0.32 validée. |
| **SGLang** | Autres ordonnanceur, cache et noyaux. Gain **inconnu**, régression comprise. | Prévol du FP8 distillé avec `NEXTN` et le checkpoint assistant. | Installation, contrôle des outils, qualité et stabilité. À isoler du balayage vLLM. |
| **vLLM plus récent** | Peut améliorer les noyaux et le runner. Gain **inconnu**, panne comprise. | Environnement distinct, version épinglée. | Aucun correctif établi de notre panne MPS. La 0.34 supprime l’ancien runner. |
| **Brouillonneur entraîné pour notre distillation** | Peut améliorer l’acceptation sur les trajectoires bancaires. | Entraînement et nouvelle évaluation. | Hors atelier rapide à 20 $. À envisager après épuisement des réglages simples. |

Pourquoi ne pas commencer par les prompts : l’analyse v9 trouvait environ **151 tokens réellement préremplis par appel**, avec une forte réutilisation du préfixe. Supprimer 20 % des tokens affichés ne retire donc pas 20 % du travail GPU. En revanche, les tours lents comportaient 3,63 appels contre 1,90 en moyenne : réduire les appels inutiles peut compter davantage. Source : [analyse v9](mesures/analyse-v9-17-11.md).

Pour EAGLE3, le [checkpoint existe](https://huggingface.co/RedHatAI/gemma-4-26B-A4B-it-speculator.eagle3). Sa carte rapporte des longueurs acceptées d’environ 2 tokens en QA/RAG, ce qui ne soutient pas une attente de gros gain face à nos quelque 3,2 tokens par pas. Les tâches et mesures diffèrent toutefois. Le [support EAGLE3 de Gemma4 est présent dans v0.32](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/models/gemma4.py#L1403).

Le [brouillonneur DFlash](https://huggingface.co/z-lab/gemma-4-26B-A4B-it-DFlash) mérite une place dans l’inventaire, mais ses résultats sur B300 contre une base sans spéculation ne prédisent pas son gain contre notre MTP sur H100.

**Ce que je garderais hors des premiers essais**

- **Forcer l’asynchrone à oui** : MTP l’active déjà par défaut, sauf incompatibilité. Vérifier le journal avant de tester un réglage sans effet.
- **K dynamique** : `num_speculative_tokens_per_batch_size` existe, mais avec l’ancien runner il fait abandonner les graphes complets au profit de `PIECEWISE`. Son gain net est inconnu.
- **Sans graphes** : `--enforce-eager` reste un diagnostic, pas une amélioration présumée.
- **Détokenisation désactivée** : `SamplingParams.detokenize=false` existe, mais ne préserve pas directement notre API texte, les arrêts par chaînes et les outils parsés. `--skip-tokenizer-init` déplace aussi le travail ailleurs ; il ne le supprime pas.
- **Multi-step** : anciens arguments retirés de ce tag.
- **MIG** : partitionne les ressources et conserve les copies de poids ; peu adapté à ce montage qui bénéficie du partage souple de MPS.
- **Déport des poids vers le CPU** : peut faire tenir trois FP8, mais ajoute des transferts sur le chemin critique. Faible intérêt face au 4 bits.
- **Fréquences et puissance** : relever les limites réelles et les raisons de ralentissement. Aucun gain établi à demander 700 W quand la carte est déjà configurée ainsi. Le rapport watts restants ne donne pas une borne de débit.
- **Parallélisme tensoriel ou pipeline entre GPU** : ne répond pas à l’objectif d’une seule H100.
- **Séparation préremplissage/décodage sur la même H100** : transferts et partitionnement supplémentaires, alors que le préremplissage est déjà fortement caché. Pas de preuve justifiant cet investissement maintenant.

Les pièges de K dynamique et d’asynchrone sont vérifiés dans [vllm.py v0.32.0](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/vllm.py#L1040). Pour les moteurs alternatifs, le [cookbook SGLang](https://github.com/sgl-project/sglang/blob/main/docs/cookbook/autoregressive/Google/Gemma4.mdx) documente une recette Gemma4 MTP standard en TP2 ; cela ne démontre ni le fonctionnement ni l’impossibilité de notre FP8 distillé sur une H100. Les [notes vLLM](https://github.com/vllm-project/vllm/releases) annoncent la suppression du runner V1 en 0.34. **Je ne considère aucune mise à jour comme un correctif MPS acquis.**

**3. Plan d’atelier rapide, une location, plafond 20 $**

**Je consacrerais environ cinq heures au FP8 et à sa validation, puis le temps restant à un seul pari coûteux.** Chercher le plafond de chaque variante serait beaucoup trop lent.

Le schéma à retenir :

```text
Plafond actuel → référence commune
MTP → meilleur nombre de tokens par milliseconde
Lots et morceaux → meilleur compromis débit / latence
Graphes et CPU → supprimer les temps perdus
Combinaison → A/B/A/B → qualité → endurance
```

**Ordre proposé**

| Phase | Contenu | Temps prévu |
|---|---|---:|
| Installation et contrôle | Installation existante, mémoire, versions, garde de fin | 35 à 45 min |
| Référence | Reprendre le résultat de la séance plafond ; un contrôle comparable | 10 à 20 min |
| Criblage MTP | K4, K5 si justifié | 25 à 40 min |
| Ordonnancement | MNS96 ; MBT8192 et 2048 ; seuil de préremplissage selon les traces | 45 à 70 min |
| Graphes et goulot CPU | Graphes1024 ; API2 ou placement CPU seulement si indiqué | 20 à 35 min |
| Combinaison | Réunir les gagnants, chercher son plafond à ±3 % | 25 à 40 min |
| Confirmation technique | Une A/B/A/B finale | 40 à 65 min |
| Qualité | Référence et gagnant, mêmes tâches et identité complète | Environ 50 min |
| Endurance | Meilleur palier avec marge, collecte légère | 45 à 60 min |

Soit environ **5 à 7 heures**, selon les branches et les vidages. À 1,94 $/h, cela représente **9,70 à 13,58 $ de GPU**. Avec la réserve publiée de **3,43 $**, on obtient **13,13 à 17,01 $**. Le reste couvre les imprévus ou quelques essais supplémentaires.

Le 4 bits ne rentre que si les premières phases sont rapides ou si les poids sont déjà préparés. **Je ne budgéterais pas simultanément quantification, SGLang et migration vLLM.**

La réserve de 3,43 $ et sa condition de récupération du disque sous 48 h sont détaillées dans [la page de dépense existante](pod/page-depense-x30-26b.md). Le taux horaire doit être celui de l’offre réellement choisie, pas ce tarif indicatif.

**Grille de premier criblage, compatible avec l’atelier actuel**

À copier seulement lors d’une future séance autorisée. **Remplacer 707 par le débit de comparaison issu de la séance plafond.** Toutes les variantes doivent être jugées au même débit. Un seul essai sert à éliminer les mauvaises pistes, pas à proclamer un gain.

```yaml
nom: hyper-fp8-criblage
mode: moteur
depart: base
configs:
  - NOM: hf-reference
    MPS: 1
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    depart: 707
    max_essais: 1

  - NOM: hf-k4
    MPS: 1
    MTP_K: 4
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    max_essais: 1

  - NOM: hf-k5
    MPS: 1
    MTP_K: 5
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    max_essais: 1

  - NOM: hf-mns96
    MPS: 1
    MNS: 96
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    max_essais: 1

  - NOM: hf-mbt8192
    MPS: 1
    MBT: 8192
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    max_essais: 1

  - NOM: hf-mbt2048
    MPS: 1
    MBT: 2048
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    max_essais: 1

  - NOM: hf-chunk1024
    MPS: 1
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    ARGS_EN_PLUS: "--long-prefill-token-threshold 1024"
    max_essais: 1

  - NOM: hf-graph1024
    MPS: 1
    GRAPHES_MAX: 1024
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    max_essais: 1
```

Les défauts actuels sont deux FP8, MTP3, MNS64, MBT4096, hôte400 et u0,47. **Il n’y a aucun héritage du meilleur candidat entre les configurations.** La grille combinée devra reprendre explicitement les valeurs gagnantes.

Pendant le criblage, `X30_ABAB_MAX=0` évite de dépenser une confirmation après chaque petit progrès. Cela laisse les résultats **provisoires**. Réactiver ensuite la confirmation prévue par l’atelier pour le candidat final.

Source du format et des limites : [charge/x30.py](charge/x30.py), [balayer.py](pod/atelier/balayer.py).

**Grille conditionnelle, à ne lancer que si le diagnostic la justifie**

```yaml
nom: hyper-fp8-diagnostic
mode: moteur
depart: base
configs:
  - NOM: hf-api2
    MPS: 1
    API_SERVEURS: 2
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    max_essais: 1

  - NOM: hf-mps75
    MPS: 1
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0 CUDA_MPS_ACTIVE_THREAD_PERCENTAGE=75"
    max_essais: 1

  - NOM: hf-solo
    N_INSTANCES: 1
    U_INSTANCE: 0.94
    MPS: 0
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    max_essais: 1

  - NOM: hf-kvfp8
    MPS: 1
    ENV_EN_PLUS: "VLLM_USE_V2_MODEL_RUNNER=0"
    ARGS_EN_PLUS: "--kv-cache-dtype fp8_e4m3"
    max_essais: 1
```

Ces bras repartent eux aussi des défauts actuels. Pour les comparer au gagnant combiné, recopier ses paramètres dans chaque entrée.

Deux erreurs à éviter :

- `MBT: 512` est refusé par le validateur actuel, même si vLLM permet d’autres configurations. Pour tester des morceaux de 512 sans ce changement, utiliser le **seuil de préremplissage**, qui n’est pas la même chose.
- À deux instances, `HOTE_GIO_TOTAL: 1` donne zéro Gio par instance par division entière, tout en gardant le connecteur. Comparer proprement **0 contre 400**, ou utiliser 2 pour un Gio par instance.

**Portes d’arrêt**

- Accès mémoire illégal, tokens corrompus, panne : arrêter le bras et repartir d’un service propre.
- Générateur hors critères : tentative instrumentale, une reprise selon la règle existante.
- File qui croît, absence de régime stable : ne pas appeler cela un gain.
- K5 produit moins de tokens par milliseconde que K4 sans meilleure latence : arrêter K5.
- MNS64 jamais atteint : ne pas balayer aveuglément 96/128/192.
- Graphes couvrant déjà les lots observés : sauter 1024.
- API loin de sa limite et attente avant moteur négligeable : sauter API2.
- Installation alternative bloquée après 20 à 30 min : retour au montage fonctionnel.
- Gain inférieur au bruit historique d’environ 5 % : conserver la variante la plus simple, sauf bénéfice net de stabilité.
- Garder du temps pour **confirmation, qualité et fermeture**, au lieu de remplir la séance de candidats non validés.

**Ce qui se combine**

- MTP + MNS + MBT + seuil de préremplissage + graphes : oui, avec interactions fortes.
- API2 + placement CPU + les réglages GPU : oui.
- MPS + FP8 KV + quantification des poids : possible en principe, mais chaque combinaison doit passer chargement et qualité.
- EAGLE3 ou DFlash : **remplacent** le MTP.
- SGLang ou nouvelle version vLLM : nouvelle référence technique, pas un simple réglage ajouté au gagnant.

Le budget permet une exploration solide et un contrôle de qualité sur le développement. **Il ne garantit pas une confirmation statistique complète de qualité sous charge**, dont l’effectif et le coût doivent suivre le protocole. La qualité au calme ne suffit pas à fermer cette question.

**4. Collecter le temps perdu, sans ptrace ni dcgmi**

L’atelier possède déjà une bonne partie de l’instrumentation. Le travail utile consiste surtout à **joindre les traces et combler les zones aveugles**, pas à tout remplacer.

| À collecter par essai | Ce que cela permet de décider |
|---|---|
| Débit offert, réellement envoyé, terminé et correctement réussi ; retard d’injection p99 | Distinguer capacité du service et saturation du générateur |
| Latences client complètes, depuis avant toute file | Vérifier les critères réels, y compris HTTP et routeur |
| Horodatages routeur, API, entrée moteur, planification, premier et dernier token | Localiser l’attente avant GPU, dans la file ou pendant le calcul |
| **Temps gabarit et tokenisation séparés** | Décider API2, optimisation du prompt ou chemin à tokens |
| Durée de calcul et période entre pas, p50/p95/p99 | Séparer travail GPU et trous entre les pas |
| Nombre de requêtes actives, tokens par pas et longueur des contextes | Décider MNS, MBT et graphes |
| Pas de décodage pur séparés des pas mixtes | Mesurer le coût réel du préremplissage sur les autres clients |
| Propositions MTP, acceptations par position, tokens réellement émis | Choisir K sur le rendement, pas sur le taux d’acceptation |
| Couverture des graphes, tailles capturées, remplissage inutile | Décider du plafond 512/1024 |
| Hits de préfixe locaux et hôte, tokens recalculés, évictions et préemptions | Décider KV FP8, taille de cache et cache hôte |
| Octets H2D/D2H, durée et attente des copies | Identifier le coût du cache hôte et des synchronisations |
| CPU par fil, quota et bridage cgroup, topologie NUMA | Décider placement CPU et nombre de frontaux |
| Fréquences SM **et mémoire**, puissance, température, causes de limitation | Identifier throttling et variations matérielles |
| Erreurs ECC, Xid et journaux MPS accessibles | Documenter stabilité et cause des incidents |
| Appels d’outils, tokens de sortie, annulations, générations orphelines | Vérifier qu’un débit supérieur ne vient pas d’un agent dégradé |
| Temps facturé, redémarrages, installation, joules | Calculer le coût du résultat, pas seulement du test |

**Déjà présents** : métriques par instance, traces par requête, routeur, pas moteur, CPU par fil, collecte `nvidia-smi`, journaux MPS et capture nsys courte. Sources : [collecte.py](charge/collecte.py), [crochets_vllm.py](charge/crochets_vllm.py), [servir.sh](pod/atelier/servir.sh), [banc_moteur.py](pod/atelier/banc_moteur.py).

**À ajouter en premier** : temps avant entrée moteur, acceptation MTP par position, détails des copies KV et fréquences mémoire/causes de limitation.

Les options suivantes sont vérifiées en v0.32.0 :

```text
--cudagraph-metrics
--kv-cache-metrics
--kv-cache-metrics-sample 0.01
--enable-logging-iteration-details
--per-request-spec-decode-metrics summary
```

Elles figurent dans [les arguments v0.32](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/engine/arg_utils.py#L1650). Garder les métriques **par instance** : l’agrégation du routeur peut masquer un moteur saturé et l’autre sous-utilisé.

Pour MTP, calculer sur la même fenêtre :

```text
tokens émis par pas
tokens émis par seconde
acceptation à chaque position
durée du pas à taille de lot comparable
temps de proposition / vérification / traitement des sorties
```

**Profil profond sur le témoin et le gagnant, pas sur tous les essais**

Deux chemins sans ptrace :

1. **nsys CUDA**, déjà prévu : `NSYS: 1`, capture courte avec `--nsys-s 10`, sans échantillonnage CPU ni changements de contexte.
2. **Profiler PyTorch dans le moteur**, présent en v0.32 :

```text
--profiler-config '{
  "profiler":"torch",
  "torch_profiler_dir":"/workspace/profils/essai",
  "torch_profiler_with_stack":false,
  "torch_profiler_record_shapes":false,
  "torch_profiler_with_memory":false,
  "ignore_frontend":true,
  "delay_iterations":20,
  "max_iterations":200
}'
```

Le démarrage se fait par `/start_profile`, avec arrêt par `/stop_profile` si nécessaire. Source : [profiler.py](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/profiler.py).

Les traces OTLP détaillées existent aussi, mais peuvent être coûteuses. Les marqueurs NVTX couche par couche ne fonctionnent pas avec les graphes CUDA activés. Ne pas désactiver les graphes du test principal simplement pour obtenir un beau profil.

Enfin :

- `utilization.memory` de `nvidia-smi` **n’est pas le pourcentage de bande passante HBM consommée**.
- Éviter une synchronisation CUDA ajoutée à chaque pas pour chronométrer : elle pourrait détruire le recouvrement que nous cherchons à améliorer.
- Mesurer une fenêtre avec et sans instrumentation lourde.
- Ne pas utiliser `--disable-log-stats` dans le test principal : il retire une partie de l’observation moteur.

**Ma proposition non actée :** finir le plafond en cours, cribler MTP4/5 et l’ordonnancement, combiner les seuls gagnants, puis consacrer le budget à leur confirmation et à leur qualité. Le 4 bits devient le pari suivant si ces réglages plafonnent ; SGLang et la migration vLLM restent des branches séparées.