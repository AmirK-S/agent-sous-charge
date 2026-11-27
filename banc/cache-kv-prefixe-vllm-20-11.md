# Le préfixe commun et le cache KV de vLLM 0.32 (20/11/2026, Mac, 0 $)

> Source lue : vLLM **v0.32.0** (étiquette git), fichiers cités avec leurs lignes (liens en fin de page). Métadonnées du
> modèle : `config.json` de `google/gemma-4-26B-A4B-it` (aucun poids). Données relues, sans location :
> `~/.cache/agent-sous-charge/seances/sglang-w4-20261120-0008.finale/` (`collecte/instances.jsonl`,
> `collecte/metrics-brut-i{1,2}.prom.gz`, `atelier/essais/sw-reference-0{6,7,9}-*/export.jsonl.gz`, `vllm.log` des services
> `010049` et `011958`) et `atelier-xn-20261119-0545-recuperation/` (cache KV FP8). Scripts d'analyse jetables dans le
> bloc-notes de la session. Aucun fichier du dépôt modifié hormis ce rapport.
>
> Marques : **[V]** lu dans la source ; **[M]** mesuré dans nos données ; **[D]** déduit par le calcul de [V] et [M] ;
> **[H]** hypothèse non vérifiée.

## 1. En une ligne

**Le préfixe commun n'est jamais évincé des couches pleines ; ce qui sort de la carte, c'est sa « jonction » dans les couches
à fenêtre glissante (les 64 derniers blocs de 16 jetons avant la position 6 112, dans chacun des 5 groupes glissants, soit
320 blocs).** Aucune requête en cours ne les tient au-delà de sa propre fenêtre. Quand ils sont perdus, la règle « le hit
vaut le plus court des groupes » ramène le hit de la carte à presque rien. Chaque appel recharge alors depuis l'hôte des
milliers de jetons et refait une copie privée des 191 blocs pleins du préfixe. **Les blocs tenus par requête passent de
≈ 265 à ≈ 535** : la carte tient deux fois moins de requêtes, et la boucle s'entretient. Ce n'est pas le lien PCIe
(6,3 Gio/s utilisés sur 54).

Levier recommandé : **épingler la jonction du préfixe commun sur la carte** par un crochet de quelques dizaines de lignes
(vLLM 0.32 n'a pas d'option pour cela), vérifié d'abord au simulateur CPU du vrai gestionnaire de cache (0 $), puis deux
passages à 615/min (≈ 55 min, ≈ 1,6 $). Le cache KV FP8 vient ensuite : c'est le plus gros gain de place (≈ ×1,8 requêtes
tenues), mais il a planté par manque de mémoire le 19/11 et sa qualité n'est pas mesurée.

## 2. La géométrie du cache de Gemma 4 26B-A4B

### 2.1 Le modèle et les groupes
- **[V, config.json]** 30 couches : **25 à fenêtre glissante** (fenêtre 1 024, 8 têtes KV de 256) et **5 pleines**
  (couches 5, 11, 17, 23, 29 ; 2 têtes KV de 512 ; `attention_k_eq_v` vrai). En BF16, par jeton et par couche :
  8 192 octets pour une glissante, 4 096 pour une pleine (K et V gardés tous deux, vérifié par l'égalité des pages
  ci-dessous).
- **[M, vllm.log]** « kv cache group sizes (16, 16, 16, 16, 16, 32) », « kv lcm block sizes 32 », et côté hôte
  « 5 tensors, 327680 CPU blocks (200.00 GB) ». Le gestionnaire hybride fait **6 groupes de 5 couches** : 5 groupes
  glissants à blocs de 16 jetons, 1 groupe plein à blocs de 32. Les pages sont égales (16 × 8 192 = 32 × 4 096 = 128 Kio par
  couche). Un bloc du réservoir commun vaut donc **5 × 128 Kio = 640 Kio**, et sert soit 16 jetons d'un groupe glissant,
  soit 32 jetons du groupe plein. Les 200 Gio de l'hôte font bien 327 680 blocs de 640 Kio.
- **[V]** Les hits tombent sur des multiples de 32 (le bloc de l'ordonnanceur). **[M]** Le premier appel de chaque
  conversation reprend exactement **6 112 = 191 × 32** jetons (615 appels sur 3 814 dans la fenêtre de l'essai 07, i2) :
  c'est la jonction du préfixe commun de 6 123 jetons.
- **[V]** Le MTP n'ajoute aucun groupe : ses trois passes réutilisent le cache de la couche 28
  (« draft layer 0 (sliding_attention) -> layers.28 »). Notre `disable_eagle_block_drop: true` coupe la chute du dernier
  bloc ([speculative.py l. 452][spec-drop], [l. 1950][spec-use] ; [scheduler.py l. 333][sched-eagle]) : un hit glissant
  exige 64 blocs contigus, pas 65 ([l. 943-954][swa-need]).

### 2.2 Ce que veut dire « 136 713 jetons »
Ce n'est pas une capacité en jetons. vLLM divise le nombre de blocs par le coût d'une requête **de 32 768 jetons au pire**
([kv_cache_utils.py l. 1195-1227][maxconc], [l. 2300][capa]) :
- groupe plein : 32 768 / 32 = 1 024 blocs ;
- chaque groupe glissant : la borne d'admission `cdiv(fenêtre − 1 + retenus + jetons en vol, 16) + 1`
  ([kv_cache_interface.py l. 859-885][swa-adm]), avec « jetons en vol » = 2 lots × MBT ([config/vllm.py l. 590-598][inflight]),
  soit cdiv(1 023 + 8 192, 16) + 1 = **577** ;
- par requête : 1 024 + 5 × 577 = **3 909 blocs**.

**[D]** 136 713 / 32 768 × 3 909 = **16 309 blocs** × 640 Kio = 9,95 Gio, exactement la place annoncée. Même calcul à
MBT 8192 : 1 024 + 5 × 1 089 = 6 469 blocs par requête, et 78 822 jetons donnent **15 561 blocs** = 9,50 Gio, là encore la
place annoncée. Les deux vérifications tombent juste au bloc près.

**Correction pour l'analyse du 20/11 (§ 4) : MBT 8192 n'a pas 42 % de cache en moins, il en a 4,6 % de moins** (15 561
contre 16 309 blocs). La chute du chiffre affiché vient de la borne d'admission des couches glissantes, qui grossit avec
les jetons en vol et ne mord pas sur nos appels (429 blocs au plus par groupe pour 6 860 jetons, sous les 577 ou 1 089).
L'argument « le plafond de MBT 8192 est fixé par le cache » ne tient donc plus tel quel.

### 2.3 La place réelle d'un appel de ≈ 6 860 jetons

| Ce que tient une requête en cours (BF16) | Groupe plein (blocs de 32) | 5 groupes glissants (blocs de 16) | Total propre |
|---|---|---|---|
| Préfixe commun, partagé par toutes les requêtes en cours | 191 blocs (6 112 jetons) | jonction : 5 × 64 = 320, partagée seulement tant qu'une requête l'a dans sa fenêtre | (511 au plus, une fois pour toutes) |
| Partie propre, jonction présente | ≈ 24 (+ sortie / 32) | ≈ 5 × 47 = 235 (la fenêtre de 1 023 jetons, moins sa partie dans le préfixe) | **≈ 260 blocs, 163 Mio** |
| Partie propre, jonction perdue (rechargée depuis l'hôte) | ≈ 215 (copie privée des 191 du préfixe + 24) | 5 × 64 = 320 (toute la fenêtre est privée) | **≈ 535 blocs, 334 Mio** |
| Admission d'un appel recalculé depuis 0 (sans hôte) | 215 | 5 × 429 = 2 145 | 2 360 (14,5 % du réservoir) |

**[M]** Blocs occupés par requête en cours, `(kv × 16 309 − 191) / en_cours`, toutes les 2 s :

| Essai, instance | Hors épisode : médiane (min à max) | Pendant l'épisode : médiane (min à max) |
|---|---|---|
| 07, i2 (378 à 410 s) | 264 (220 à 323) | 385 (267 à **560**) |
| 09, i1 (385 à 420 s) | 273 (228 à 497) | 413 (327 à **593**) |
| 06, i2 (380 à 388 s) | 270 (192 à 376) | 358 (323 à 429) |

Le calcul de la table précédente (≈ 260 et ≈ 535) encadre ce qui est mesuré. Les couches glissantes font **≈ 90 % des blocs
propres** d'une requête : la fenêtre de 1 024 jetons sur 25 couches pèse plus que tout le contexte des 5 couches pleines.

### 2.4 Et les ≈ 725 conversations par instance ?
**[D]** La carte ne garde jamais les conversations : 725 × 260 = 188 000 blocs, 11,6 fois le réservoir. Elle tient les
requêtes **en cours** et, pour quelques secondes, les blocs libérés encore indexés. La vraie borne est en requêtes en cours :
- jonction présente : (16 309 − 511) / 265 ≈ **60 requêtes** ;
- jonction perdue : 16 309 / 535 ≈ **30 requêtes**.

MNS 64 n'est jamais atteint (47 au plus mesuré) : il ne protège rien. La falaise ne se lit pas en conversations, elle se
lit dans le passage d'un régime à l'autre (§ 3.4).

## 3. Pourquoi la jonction sort de la carte

### 3.1 La règle d'éviction [V]
- Un bloc tenu par au moins une requête (compteur de références > 0) n'est **jamais** dans la file des blocs libres, donc
  jamais évincé ([block_pool.py l. 752-768][touch], [l. 666-700][getnew]).
- Un bloc rendu avec un hachage part **en queue** de la file (LRU) ; un bloc rendu sans hachage part **en tête** et sert
  le premier ([l. 774-805][free], commentaires l. 794 et 797).
- Une allocation prend la tête de la file et efface au passage l'index du bloc pris ([l. 681-700][getnew]).
- « Usage du cache » = 1 − libres / total ; les blocs libres indexés comptent comme libres ([l. 877-888][usage]). À 0,95,
  il reste ≈ 815 blocs libres, cache indexé compris.

### 3.2 Les couches pleines tiennent le préfixe [V]
Toute requête qui reprend le préfixe touche ses 191 blocs pleins et les garde jusqu'à sa fin
([single_type_kv_cache_manager.py l. 267-324][addlocal]). Pas de fenêtre pour une couche pleine
([l. 712-723][skip0]). Tant qu'une requête tourne, ces blocs ne peuvent pas sortir.

### 3.3 Les couches glissantes le lâchent [V]
- Hors de la fenêtre, une requête rend ses blocs glissants : `get_num_skipped_tokens = calculés − 1 024 + 1`
  ([l. 1135-1170][skipswa]), libérés par `remove_skipped_blocks` ([l. 672-710][rmskip], [l. 645-670][rmrange]) avant
  chaque allocation ([kv_cache_manager.py l. 546-559][alloc]).
- Un hit glissant ne touche que les 64 blocs de la fenêtre qui finit au point de reprise ; tout ce qui précède est un bloc
  nul ([l. 956-1052][swahit], recherche de droite à gauche l. 1002-1026). Une requête qui reprend son propre historique
  (6 300 à 6 900 jetons) ne touche donc **pas** la jonction (blocs 318 à 381).
- Un bloc glissant ne compte comme trouvé que s'il l'est **dans les 5 groupes à la fois** ([block_pool.py l. 198-224][getcached]).
  La jonction exige donc que **320 blocs précis** survivent ensemble.
- **[M]** Seuls les premiers tours la touchent : ≈ 5,1 par seconde et par instance à 615/min. Un premier tour de 6 400
  jetons garde les blocs 336 à 381 jusqu'à sa fin, mais rend les blocs 318 à 335 (90 blocs sur les 5 groupes) dès la fin
  de son préremplissage. Ces 90 blocs vivent dans la file libre, à la merci de l'âge LRU, entre deux premiers tours
  (0,2 s en moyenne).

### 3.4 Le hit vaut le plus court des groupes, et la perte se paie double [V]
- Le coordinateur hybride prend la longueur du groupe plein, la fait valider par le groupe glissant, puis **tronque le
  groupe plein au hit commun** ([kv_cache_coordinator.py l. 796-931][hyb], « simple hybride » l. 828, troncature
  l. 909-922). Sans jonction ni fenêtre propre, le hit de la carte tombe vers 0 alors que les 191 blocs pleins du préfixe
  sont là.
- Le connecteur ne cherche à l'hôte **que la suite** du hit de la carte ([simple_kv_offload/manager.py l. 338-391][match],
  l. 367). Il recharge donc le préfixe et l'historique. Pour le groupe plein, ces jetons reçoivent **des blocs neufs**
  ([single_type_kv_cache_manager.py l. 326-367][extalloc], l. 361-364) : une copie privée des 191 blocs du préfixe par
  appel. Pour les groupes glissants, seule la fenêtre est chargée (les blocs nuls sont sautés,
  [manager.py l. 395-506][afteralloc]).
- **[M]** Pendant un épisode, par appel (essai 07 i2, 378 à 410 s ; essai 09 i1, 385 à 420 s) : 1 700 à 5 000 jetons trouvés
  sur la carte, 1 500 à 5 000 rechargés de l'hôte, ≈ 150 recalculés comme hors épisode. Si seule la fenêtre propre était
  perdue, l'hôte ne servirait que ≈ 700 jetons par appel (6 860 − 6 112). **[D]** Entre 25 et 70 % des appels perdent
  donc la jonction. Les blocs par requête mesurés au § 2.3 (jusqu'à 560 à 593) sont ceux de la copie privée.

### 3.5 La boucle, chiffrée [M] et [D]
Les évictions (blocs repris en tête de file, échantillonnés à 1 % par `--kv-cache-metrics`, [kv_cache_metrics.py
l. 62-87][kvm]) passent de **≈ 5 000 à 13 000 à 14 500 blocs par seconde**. L'âge moyen depuis le dernier accès au moment de
l'éviction tombe de **2,3 à 1,1 s**. Le temps de séjour d'un bloc libre vaut libres / allocations :
- usage 0,45 : ≈ 9 000 / 5 000 = 1,8 s, bien plus que les 0,2 s entre deux premiers tours : la jonction survit ;
- usage 0,90 : ≈ 1 600 / 13 000 = 0,13 s ;
- usage 0,95 : ≈ 800 / 13 000 = 0,06 s, la jonction est perdue la plupart du temps.

D'où les deux régimes. Une grappe porte l'usage vers 0,85 à 0,9. La jonction tombe. Chaque appel coûte 535 blocs au lieu de
265, l'usage reste au-dessus de 0,9, et la jonction ne tient plus que par éclairs : un premier tour la recharge de l'hôte,
puis elle est reprise dans les 0,1 s. On en sort quand les arrivées faiblissent. Cela rend compte des départs fixés par le
trafic et des durées chaotiques constatés le 20/11, sans état passé d'un passage à l'autre.

### 3.6 La rétention 32 est dense et encrasse la file [V]
Avec la fenêtre de 1 024 et des blocs de 16, `need` = 64 ≥ 32 / 16 = 2 : le masque rend `None` et **tout** bloc glissant est
indexé ([l. 1054-1133][mask], l. 1104-1106 ; [block_pool.py l. 277][maskskip]). Chaque bloc glissant qui sort de la fenêtre
part en queue de LRU (et part aussi vers l'hôte, en mode eager). Il pousse vers la tête des blocs utiles : jonction,
fenêtres de fin d'appel. Avec la rétention 0 (défaut de vLLM, [config/cache.py l. 159][ret]), seuls la borne de reprise et la
jonction détectée (`shared_prefix_boundary`, [kv_cache_manager.py l. 264-321][getcomp]) restent indexés ; le reste repart
en tête et ne déloge rien. En contrepartie, la piste f1 perd ≈ 33 jetons repris par appel.

### 3.7 Ce n'est ni le lien ni le connecteur [M] et [V]
- **Débit réel depuis l'hôte pendant l'épisode** (`simple_kv_offload_load_blocks_total`, par 10 s, service `011958` i2) :
  85 000 à 103 000 blocs de 640 Kio, soit **5,2 à 6,3 Gio/s**. Le lien mesuré le 11/11 et le 12/11 fait **54 Go/s**
  (`mesures/folie-h100-11-11.md`, `mesures/cumul-h100-12-11.md`). Il est occupé à ≈ 12 %.
- **La file est « capacity », pas « deferred »** (`num_requests_waiting_by_reason`, collecte brute, essai 07 i2) : à 378,
  384 et 390 s, 35, 62 et 20 requêtes « capacity » contre 2, 3 et 10 « deferred » ; chargements en cours 1 à 5
  (`num_requests_kv_fetch_by_stage`). Il faut corriger le § 2 de l'analyse sur ce point.
- **[V]** Une requête n'entre que si toute sa séquence tient dans les blocs libres (`scheduler_reserve_full_isl`, vrai par
  défaut, [config/scheduler.py l. 190][rfi] ; [kv_cache_manager.py l. 522-539][fullfit]). Un chargement doit en plus tenir
  hors des réservations en vol ([scheduler.py l. 1242-1251][resv]). Au premier refus, la boucle d'admission s'arrête
  (`break`, [l. 1275-1282][break]) et toute la file attend derrière.
- **[D]** Avec ≈ 800 blocs libres et ≈ 450 blocs par chargement, un ou deux chargements passent par pas. Le plafond de
  120 à 160 k jetons par seconde depuis l'hôte est un plafond de **blocs libres**, pas d'octets.
- **[V]** Le connecteur simple copie par `cuMemcpyBatchAsync`, un seul appel par transfert, un fil, un flux de chargement
  et un flux d'écriture ([copy_backend.py l. 25-130][dma], [cuda_mem_ops.py l. 227-272][copy]). Ses seuls réglages sont
  `cpu_bytes_to_use`, `lazy_offload` et le disque ([simple_cpu_offload_connector.py l. 84-122][conn]) ; il n'y a ni taille
  de bloc ni nombre de flux à régler. `VLLM_KV_OFFLOAD_MAX_BATCH_DESCRIPTORS` ne découpe que sous ROCm
  ([cuda_mem_ops.py l. 73-90][desc]).

### 3.8 Ce qui reste hypothèse
- La perte de la jonction est **déduite**, pas observée bloc par bloc. Les compteurs ne séparent pas, appel par appel, la
  carte de l'hôte (`cache` de l'export compte les deux). La preuve directe viendra du simulateur (§ 5.0) ou d'un compteur
  ajouté au crochet.
- La part des appels qui perdent la jonction (25 à 70 %) suppose deux modes de hit seulement (≈ 6 112 ou ≈ 0).
- L'admission comme cause du plafond de l'hôte : cohérent avec 1 à 5 chargements en vol, non chronométré.

## 4. Le cache KV FP8 : ce que la grille du 19/11 a donné [M]
- `hf-kvfp8` (rétention 32) : refusé au démarrage. En FP8, vLLM passe aux blocs de 64 et 128 (« kv cache group sizes
  (64, 64, 64, 64, 64, 128) », « kv lcm block sizes 128 »), et la rétention doit être un multiple de 128
  ([kv_cache_coordinator.py l. 33-62][valret]).
- `hf-kvfp8-r128` : démarré, **262 845 jetons** affichés (9,61 Gio). Par le calcul du § 2.2 : 7 873 blocs de 1,25 Mio
  (1 024 → 256 blocs pleins, 577 → 145 glissants). Contrôles du texte 24 sur 24. Puis l'essai `hf-kvfp8-r128-01-535`
  **plante** au bout de ≈ 5 min : `torch.OutOfMemoryError` (500 Mio demandés par `out_partial` de FlashAttention 4, dans le
  pas du MTP, avec 155 Mio libres sur la carte). L'instance 1 tenait alors 40,44 Gio pour 37,23 prévus (39,03 au démarrage),
  avec un pic d'activation profilé à 2,19 Gio contre 0,96 en BF16 et des couches mêlant FA3 et FA4. Résultat dans
  `atelier-xn-20261119-0545-recuperation/seance/atelier/essais/hf-kvfp8-r128-01-535/` et
  `services/hf-kvfp8-r128-20261119-091355/service-2/vllm.log`. **Aucune mesure de débit ni de qualité.**
- **[D]** En FP8, une requête tient ≈ 7 blocs pleins propres et ≈ 5 × 13 glissants, soit ≈ 72 blocs de 1,25 Mio = 90 Mio
  contre 163 Mio : **×1,8 requêtes tenues**. À u 0,46 (7 225 blocs), MNS 64 devient la borne avec ≈ 35 % du réservoir
  toujours libre : la jonction et les fenêtres de fin d'appel survivraient. Coûts : alignement des hits à 128 (≈ +45 jetons
  recalculés par appel, [H] par proportion avec les 14,4 jetons de l'arrondi à 32 de f1) ; échelles KV à 1,0 sans
  calibration (risque de qualité relevé par Sol, `banc/leviers-xn-sol-19-11.md`).
- **[H]** Variante : FP8 sur les seules couches glissantes, pleines en BF16
  (`--kv-cache-dtype-skip-layers 5 11 17 23 29`). Les pages par jeton sont alors égales (4 096 octets des deux côtés), ce
  qui garderait des blocs de 64 pour tous, et les couches qui relisent le règlement resteraient exactes. Gain ≈ ×1,8. Le
  code d'égalisation lit les dimensions de tête globales du modèle ([platforms/interface.py l. 789-793][het],
  [attention.py l. 299-316][skipl]) : il peut refuser le mélange ou bourrer les pages. À tester au démarrage seulement.
  Le contraire, sauter `sliding_window`, n'apporterait rien (les glissantes font 90 % de la place).

## 5. Les leviers, classés par gain attendu et risque

Coût H100 à 1,75 $/h. Un passage de la référence à 615/min sur service neuf ≈ 25 min (chauffe 360 s, fenêtre 300 s,
analyse du 20/11 § 6). Hors installation de la séance.

| # | Levier | Option exacte de vLLM 0.32, ou correctif | Gain attendu | Risque | Vérification H100 |
|---|---|---|---|---|---|
| 0 | **Simulateur du vrai gestionnaire, 26B** | étendre `outils/rejouer_cache_vllm.py` : géométrie 5 × 16 + 32, réservoir de 16 309 blocs, arrivées et durées des appels de `export.jsonl.gz` | refait la falaise sur CPU, puis juge chaque levier sans carte | aucun | **0 min** (Mac) |
| 1 | **Épingler la jonction** | crochet (§ 5.1) : une référence de plus sur les 191 blocs pleins et les 320 blocs glissants de la jonction, rendue avant `/reset_prefix_cache` | supprime le passage de 265 à 535 blocs par requête et la boucle ; le plafond reste ≈ 60 requêtes en cours ; gain de débit **non chiffré** [H] | faible : aucun calcul changé, +320 blocs tenus (2 %) ; le vidage entre essais doit être enveloppé | 5 min de service + 2 passages à 615 = **≈ 55 min, ≈ 1,6 $** |
| 2 | **Cache KV FP8** | `--kv-cache-dtype fp8_e4m3 --prefix-cache-retention-interval 128 --gpu-memory-utilization 0.46` (+ `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, déjà permise) | ≈ ×1,8 requêtes tenues ; MNS 64 devient la borne | **élevé** : manque de mémoire vu le 19/11, qualité non mesurée, alignement 128 | démarrage 6 min + 1 passage de stabilité à 535 + 2 à 615 + qualité au calme : **≈ 2 h, ≈ 3,5 $ + robots ≤ 1,50 $** |
| 2b | FP8 glissantes seulement | idem + `--kv-cache-dtype-skip-layers 5 11 17 23 29` | ≈ ×1,8, pleines exactes [H] | inconnu (égalisation des pages) | **≈ 10 min** (démarrage et place affichée), puis comme 2 |
| 3 | Garder une marge libre à l'admission | `--watermark 0.1` (ou `--max-num-seqs 48`) | ≥ 1 630 blocs libres, séjour ≥ 0,13 s à 13 000 allocations/s ; moins d'épisodes [H] ; au prix d'attente en file | faible | 2 passages : **≈ 50 min, ≈ 1,5 $** |
| 4 | Rétention 0 | `--prefix-cache-retention-interval 0` | moins de blocs inutiles en queue de LRU et moins d'écritures vers l'hôte ; −33 jetons repris par appel (f1) | faible | 2 passages : **≈ 50 min** (au simulateur d'abord) |
| 5 | Un peu plus de cache | `--gpu-memory-utilization 0.48` (et `UTIL_TOTALE_MAX` à 0,96 dans `charge/x30.py`) | +7,9 % de blocs (≈ +4 requêtes en cours) | manque de mémoire : marge de la carte prête 2,96 Gio → 1,38 | 1 passage avec relevé mémoire : **≈ 25 min** |
| 6 | Connecteur | `--kv-transfer-config` avec `"lazy_offload": true` dans `kv_connector_extra_config` ([manager.py l. 314-331][lazy]) | faible : le lien n'est pas le goulot | moyen (écriture au dernier moment sous pression) | ≈ 25 min |
| 7 | MBT | garder 4 096 | aucun effet direct sur la place (§ 2.2) ; 2 048 réduirait la fenêtre tenue pendant un préremplissage, rare chez nous | | |

`U_INSTANCE` 0,49 reste exclu : il faudrait 2 × 1,58 = 3,17 Gio, plus que les 2,96 Gio libres sur la carte prête
(`smi-q.txt` du service `010049` : 2 × 38 646 Mio utilisés).

### 5.1 Le crochet d'épinglage (correctif minime, à écrire et tester sur le Mac)
Même mécanisme que `charge/crochets_vllm.py` (un `sitecustomize` qui modifie un module de vLLM juste après son chargement),
sur `vllm.v1.core.kv_cache_manager`, actif seulement si `AGENT_EPINGLER_PREFIXE=6112` :
1. après chaque `allocate_slots`, tant que rien n'est épinglé : pour la première requête d'au moins 6 112 jetons, relire
   dans `block_pool` les blocs indexés de la jonction : groupe plein, blocs 0 à 190 ; chaque groupe glissant, blocs 318 à
   381 (`get_cached_block`, avec les hachages de `request.block_hashes` ramenés au bloc du groupe comme le fait vLLM).
   Si les 511 sont présents, `block_pool.touch(...)` une fois, et garder la liste ;
2. envelopper `KVCacheManager.reset_prefix_cache` : `block_pool.free_blocks(liste)` d'abord, oublier l'épinglage, puis
   l'original. Sans cela le vidage échoue (« some blocks are not freed yet », [block_pool.py l. 827-866][reset]) et
   `banc_moteur.py` refuse de mesurer ;
3. un compteur écrit dans le dossier des crochets : appels dont le hit de la carte est d'au moins 6 112, par seconde. C'est
   la preuve directe qui manque au § 3.8.

Prédictions écrites avant : sur les mêmes graines à 615/min, (a) hit de la carte ≥ 6 112 sur tout appel, épisodes compris ;
(b) blocs par requête en épisode ≈ hors épisode (≈ 265) ; (c) moins de temps passé en chute et une file « capacity » plus
courte. Si (a) tient sans (c), la falaise vient de la seule place des fenêtres glissantes, et le levier suivant est le FP8.

## 6. Ce qui coûte 0 $ et passe avant toute location
1. Le simulateur (levier 0). Il doit retrouver ≈ 265 et ≈ 535 blocs par requête et la perte de la jonction autour de
   0,85 à 0,9 d'usage. Il juge ensuite les leviers 1, 3, 4 et la géométrie du FP8 sur la place seule.
2. Le crochet du § 5.1, testé sur CPU avec le vrai `KVCacheManager` (comme `rejouer_cache_vllm.py --verifier`), vidage
   compris.
3. Dans `charge/x30.py` et l'analyse : lire `num_requests_waiting_by_reason` par raison et `num_requests_kv_fetch_by_stage`,
   et les blocs par requête `(kv × blocs − 191) / en_cours`, dans le détecteur d'épisodes proposé le 20/11.

## 7. Corrections à porter dans `mesures/effet-ordre-analyse-20-11.md`
- § 2 : la file de l'épisode est « capacity » (35 à 62), pas « deferred » (2 à 10) ; les chargements en cours sont 1 à 5.
- § 2 : le préfixe commun n'est pas évincé des couches pleines ; c'est sa jonction glissante (320 blocs) qui l'est.
- § 4 : MBT 8192 a 4,6 % de blocs en moins, pas 42 % ; « 136 713 jetons » est un nombre de requêtes de 32 768 jetons au pire,
  pas une capacité.
- § 5 : `U_INSTANCE` 0,49 ne tient pas sur la carte (§ 5, dernier paragraphe).

## Liens vers la source (vLLM v0.32.0)
Les renvois entre crochets du texte pointent vers `https://github.com/vllm-project/vllm/blob/v0.32.0/<fichier>#L<début>-L<fin>`
(définitions ci-dessous, visibles dans le source de cette page).

[spec-drop]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/speculative.py#L452-L456
[spec-use]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/speculative.py#L1950-L1952
[sched-eagle]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/sched/scheduler.py#L333
[swa-need]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/single_type_kv_cache_manager.py#L943-L954
[maxconc]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_utils.py#L1195-L1227
[capa]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_utils.py#L2300-L2307
[swa-adm]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/kv_cache_interface.py#L859-L885
[inflight]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/vllm.py#L590-L598
[touch]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/block_pool.py#L752-L768
[getnew]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/block_pool.py#L666-L700
[free]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/block_pool.py#L774-L805
[usage]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/block_pool.py#L877-L888
[getcached]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/block_pool.py#L198-L224
[maskskip]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/block_pool.py#L277
[reset]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/block_pool.py#L827-L866
[addlocal]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/single_type_kv_cache_manager.py#L267-L324
[extalloc]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/single_type_kv_cache_manager.py#L326-L367
[rmrange]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/single_type_kv_cache_manager.py#L645-L670
[rmskip]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/single_type_kv_cache_manager.py#L672-L710
[skip0]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/single_type_kv_cache_manager.py#L712-L723
[swahit]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/single_type_kv_cache_manager.py#L956-L1052
[mask]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/single_type_kv_cache_manager.py#L1054-L1133
[skipswa]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/single_type_kv_cache_manager.py#L1135-L1170
[valret]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_coordinator.py#L33-L62
[hyb]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_coordinator.py#L796-L931
[getcomp]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_manager.py#L264-L321
[fullfit]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_manager.py#L522-L539
[alloc]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_manager.py#L546-L559
[resv]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/sched/scheduler.py#L1242-L1251
[break]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/sched/scheduler.py#L1275-L1282
[match]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/simple_kv_offload/manager.py#L338-L391
[afteralloc]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/simple_kv_offload/manager.py#L395-L506
[lazy]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/simple_kv_offload/manager.py#L314-L331
[dma]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/simple_kv_offload/copy_backend.py#L25-L130
[copy]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/simple_kv_offload/cuda_mem_ops.py#L227-L272
[desc]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/simple_kv_offload/cuda_mem_ops.py#L73-L90
[conn]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/distributed/kv_transfer/kv_connector/v1/simple_cpu_offload_connector.py#L84-L122
[kvm]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_metrics.py#L62-L87
[ret]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/cache.py#L159-L165
[rfi]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/scheduler.py#L190-L194
[het]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/platforms/interface.py#L789-L793
[skipl]: https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/attention/attention.py#L299-L316

Autres lignes citées sans renvoi : option `--watermark` ([config/scheduler.py l. 196](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/scheduler.py#L196-L201),
[kv_cache_manager.py l. 208](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_manager.py#L208)) ;
connecteur simple choisi par `VLLM_USE_SIMPLE_KV_OFFLOAD` ([config/vllm.py l. 1115-1123](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/vllm.py#L1115-L1123)) ;
jetons retenus du MTP ([kv_cache_utils.py l. 2585](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/core/kv_cache_utils.py#L2585-L2591)).
