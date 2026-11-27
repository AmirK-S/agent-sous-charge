# Page de dépense : location 1 du plan du 22/11 (contrôle technique de LFM2, SFT, qualité, vitesse de LFM2 entraîné)

> Préparée le 22/11/2026 par une session de travail, **rien n'est loué**. Elle demande un **oui écrit d'Amir** :
> **≈ 6,9 $ attendus (6,2 à 7,4 $ selon le prix), 13 $ au plus tout compris**, et un **dépôt chez Vast d'au moins 1 $**
> (5 $ conseillés) : le crédit relu par l'orchestrateur le 22/11 vers 2 h 56, **10,57 $ (aucune instance active), ne couvre pas le plafond** (11,50 $ de location et de
> réserve chez Vast, § 3). Projet ≈ 360,8 $ avant, **≈ 367,8 $ attendus après**, ≈ 373,8 $ au pire nominal.
> Élève : `LiquidAI/LFM2-8B-A1B` à la révision `7ed1404fdf502a5446c1b67d4fe1533158d6f2ad` (épinglée dans `outils/corpus_lfm2.py`
> et `charge/x30.py`) : le corpus est construit pour lui et son débit est mesuré ; LFM2.5 raisonne avant de répondre et
> n'est pas mesuré (`banc/entrainement-lfm2-21-11.md` § 5).
> Pièces : enchaînement `pod/atelier/sft-lfm2.sh` ; entraînement et fusion `pod/sft_lfm2.py` ; règles `charge/sft_lfm2.py` ;
> grilles `pod/atelier/grilles/sft-lfm2-controle.yaml` et `sft-lfm2-vitesse.yaml` ; qualité
> `pod/atelier/configs/qualite-lfm2-sft.env` ; lanceur du Mac `pod/sft-lfm2-mac.sh` ; répétition `pod/sft-lfm2-a-sec.sh` ;
> tests `charge/tests/test_sft_lfm2.py`, `outils/test_sft_lfm2_torch.py`.

**La question à Amir, en une phrase** : tu valides environ 7 $ (13 $ au plus, avec un dépôt d'environ 5 $ chez Vast) pour
savoir si LFM2 apprend notre banque après un SFT, et à quelle vitesse il sert une fois entraîné ?

## 0. Relance du 22/11 (dans le plafond de 13 $ déjà accepté)
**La première location** (`sft-lfm2-20261122-0356`, Vast 61899135, machine 154060, 1,5933 $/h) : facturée de 3 h 56 à 5 h 04
(≈ 68 min), détruite d'elle-même après la preuve de copie vérifiée (5 h 03 min 57 s), journaux dans
`~/.cache/agent-sous-charge/seances/sft-lfm2-20261122-0356.finale/`. **Dépensé : 1,81 $** (crédit Vast 20,57 $ avant, 18,76 $
après ; robots 0 $). Minutes mesurées : ouverture 26,3 min (chaleur saine, installation, LFM2 prêt 1,8 min après le pilote) ;
phase 2 38,0 min ; fermeture, copie et destruction 3,4 min.
- **Phase 2 faite** : témoin brut x3 **tenu à 963/min** (tour p95 8,671 s, 1er jeton p99 0,362 s) ; suffix k = 4 **saturé à
  963** (tour p95 10,889 s, 1er jeton p99 1,89 s), acceptation 0,6377, 2,57 à 3,16 jetons par pas ; contrôle du texte 36/36
  sur les deux.
- **Puis l'arrêt** : `SFT : ARRÊT : corpus : décompression en échec`. Cause confirmée par le journal de la commande
  (`atelier/commandes/auto-1795317768.log` l. 21) : `pod/atelier/sft-lfm2.sh: line 102: zstd: command not found`. L'image
  (`docker/Dockerfile` l. 23-24) n'a ni zstd ni xz ; la répétition à sec tournait sur le Mac, où zstd existe.
- **Le correctif** : le corpus voyage en **xz écrit et relu par le module `lzma` de Python** des deux côtés (Mac :
  `charge.sft_lfm2 compresser`, 224 Mo → **1,4 Mo**, preset 6, relu avant le renommage ; machine : `charge.sft_lfm2
  decompresser` par le Python du venv de τ³, Python 3.12 géré par uv, sinon le python3 d'apt ; sha256 vérifié avant le
  renommage, puis revérifié comme avant). Le `.zst` n'est plus lu que si `zstd` existe. La répétition à sec fait tourner la
  « machine » avec un **PATH sans les binaires absents de l'image** (zstd, xz, jq, bc, wget, pigz, pv, parallel, gawk…) et
  vérifie qu'aucun n'est appelé ; un test (`TestCorpusXz.test_scripts_de_la_machine`) relit chaque script de la machine et
  refuse un tel appel hors d'un `command -v`.
- **`SFT_SANS_CONTROLE=1`** (`pod/sft-lfm2-mac.sh`, défaut 0 inchangé) saute la phase 2 : le script attend seulement LFM2 brut
  (30 min au plus), puis SFT, qualité, vitesse comme avant.
- **`SFT_SANS_SUFFIX=1`** (défaut 0 inchangé ; décision de l'orchestrateur sur `mesures/phase2-sft-lfm2-22-11.md` : suffix
  k = 4 coupe l'ordonnancement asynchrone de vLLM 0.32, carte à 55 % contre 99 %, pas de 22 à 60 ms) : la phase 5 joue le LFM2
  entraîné **sans spéculation seulement** (`pod/atelier/grilles/sft-lfm2-vitesse-brut.yaml`, la configuration sans suffix de
  `sft-lfm2-vitesse.yaml` à l'identique, même empreinte), à 963/min puis 1 107 si 963 tient ; arctic-inference n'est **pas
  installé** (`suffix.incompatible` « non demandé » : une configuration suffix serait refusée, jamais attendue). Le routeur
  reste celui de master (`charge/routeur.py` non touché), pour comparer au témoin de la phase 2.
- **La qualité au calme parle à un serveur MCP de la variante du client** (bloquant trouvé par l'agent v10, confirmé par
  l'orchestrateur) : le serveur de l'atelier (`pod/seance-commune.sh` l. 115) tourne sans variante, alors que le client du
  calme joue « maxi » ; la variante change côté serveur les sorties des outils (`court`, `calcule`, `parallele`) et leurs
  descriptions (`rigueur`). `pod/atelier/qualite_calme.sh` lance donc un **serveur dédié `--variante maxi`** sur son port
  (`PORT_MCP + 10`), le **sonde** avant le calme (`charge/sonde_mcp.py` : la précision « rigueur » dans les descriptions ;
  refus sinon), l'arrête après et écrit la sonde dans `mcp-variante.json` du dossier de la qualité. Sondé sur le Mac : le
  serveur par défaut n'a pas « rigueur », le serveur `--variante maxi` l'a. **Le corpus de LFM2 est bien construit sur des
  sorties « maxi »** : l'en-tête du journal du professeur (`distillation-26b-20261117-0057/m1-g31/donnees/journal.jsonl`)
  porte la variante `calcule, court, parallele, rigueur`, et `pod/distiller-26b.sh` l. 60 exporte `BANQUE_VARIANTE=maxi`
  avant de lancer son serveur MCP (l. 91). La porte 310/360 se joue donc sur le banc de son corpus et des mesures
  officielles (`pod/campagne-h100.sh` l. 264).

**Reste dans le plafond de 13 $ : 13 − 1,81 = 11,19 $.** Coût attendu de la relance sans phase 2 et sans suffix (minutes de
la première location, sinon celles du § 3 ; « au pire » entre crochets) :
```
0. location, test de chaleur, image, poids du 26B, fusion, outils (mesuré : 26,3) ............ [35] 26 min
   LFM2 brut prêt (mesuré : 1,8 min après le pilote) ............................................ [10]  2 min
2. SFT : chargement 5 [10], entraînement 90 [120], fusion 5 [10] ................................ [140] 100 min
3. qualité au calme, 360 conversations .......................................................... [25] 10 min  + robots 0,11 à 0,15 $
4. vitesse du LFM2 entraîné, si ≥ 310/360 : sans spéculation, 963 puis 1 107 s'il tient ......... [45] 34 min
5. fermeture, archive, copie vérifiée, destruction (mesuré : 3,4) ................................. [20]  5 min
```
- **Attendu ≈ 177 min ≈ 5,2 $** à 1,75 $/h (4,7 $ au prix de la première, 1,5933 $/h ; 5,6 $ à 1,90), plus ≈ 0,15 $ de
  robots ; le bras suffix retiré (19 min) fait ≈ 0,55 $ de moins ; **≈ 143 min ≈ 4,2 $** si la qualité n'atteint pas
  310/360 (phase 5 sautée). Au pire ≈ 275 min : sous le plafond à 1,75 $/h (276 min), au-dessus à 1,90 $/h (254 min), où
  le plafond mécanique et la fermeture de l'atelier coupent la phase 5 (un essai non lancé est écrit « non jouée (temps) »).
- **Le plafond mécanique** : `--plafond-seance 11.19`. Réserve ≈ 3,15 $ (une estimation qui dépend de l'offre : disque et
  trafic, plus 1,50 $ de robots) : **location ≤ 8,04 $**, soit 303 min à 1,5933 $/h, 276 min à 1,75, 254 min à 1,90.
  `--budget-min-min 240` : un chemin lent sans phase 2 (ouverture 35, attente 10, SFT 140, qualité 25, fermeture 17) fait
  ≈ 227 min ; ce n'est pas une borne (l'attente de LFM2 brut peut aller à 30 min, l'atelier ferme avant la fin de séance) :
  à 240 min, l'entraînement est ramené à ce que l'échéance laisse (règle du § 3) et la phase 5 joue ce qui tient. `--credit-min 9.7` (8,04 $ de
  location et 1,65 $ de disque et de trafic chez Vast) ; crédit lu par l'orchestrateur : 18,76 $, suffisant.
- La machine 154060 a été saine (chaleur) : elle n'est pas exclue.
- **Projet** : ≈ 360,8 $ avant la location 1, ≈ 362,6 $ après, **≈ 367,9 $ attendus après la relance**, **≈ 373,8 $ au pire**
  (le plafond de 13 $ tout compris, inchangé).

**Avant de relouer, fait** : répétition à sec sur le commit 64a18fd, chemin de la relance (PATH de la machine sans 20
binaires hors image, phase 2 sautée, sans suffix, serveur MCP dédié « maxi ») : **19/19**
(`~/.cache/agent-sous-charge/a-sec-x30/20261122-063021`, 14 min) ; `charge.tests.test_sft_lfm2` 28/28 ; suite complète
798 tests sur le premier correctif, 3 échecs de minutage sous une charge de 400 du Mac (`test_copie_archive`,
`test_moteur_multi`), verts au second passage seuls ; relectures : Sol « louable » (xz), Opus « louable » (suffix),
contradicteur Opus (`banc/relecture6-sft-lfm2-contradicteur-22-11.md`).

Les commandes exactes de la relance (orchestrateur, sur le Mac, après fusion dans master) :
```
python3 pod/louer_vast.py --seance x30 --plafond-seance 11.19 --plafond 1.90 --budget-min-min 240 --credit-min 9.7 --exclure-machines 154066 --nom sft-lfm2-$(date +%Y%m%d-%H%M)
SFT_SANS_CONTROLE=1 SFT_SANS_SUFFIX=1 bash pod/sft-lfm2-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
L=<fichier> ; sm() { bash pod/atelier/sur-machine.sh --location "$L" "$@"; }
sm --fin seance/seance.log      # « arctic-inference NON installé », « contrôle technique SAUTÉ », « SFT : corpus décompressé par Python (lzma) », « SFT : corpus vérifié »
```
L'archive `~/.cache/agent-sous-charge/corpus-lfm2/21-11/corpus.jsonl.xz` est déjà faite (1,4 Mo, contenu sha256
`f4ba6191a136…` relu) ; le lanceur la relit et la refait seulement si elle ne redonne pas le corpus certifié.

## 1. Ce qu'on achète (étape 4 de `banc/plan-22-11.md`)
Une seule H100 chez Vast, l'atelier de toujours (`pod/x30-26b.sh` : échéance absolue, fin par la machine, copie continue,
preuve liée, `charge/pod/fin_machine.sh`, récupération par `pod/recuperer-cloture.sh`), cinq phases dans cet ordre, chacune
bornée en temps (l'échéance de l'atelier) et en dollars (le plafond) :

| # | Phase | Ce qu'elle tranche | Arrêt |
|---|---|---|---|
| 1 | Test de chaleur (3 min de charge pleine) puis installation | une carte saine ; poids, outils | carte chaude ou installation au-delà de 50 min : arrêt de la séance |
| 2 | Contrôle technique de LFM2 brut : 3 instances MPS, routeur à 6 processus, **témoin sans spéculation**, puis **suffix k = 4**, 963/min | démarrage de suffix, justesse (sorties non corrompues), acceptation, jetons par pas, débit | **aucune porte sur la vitesse** : diagnostic seulement (Sol, `banc/relecture-plan-sol-22-11.md` § 2) ; une configuration refusée au service est écrite, la séance continue |
| 3 | SFT LoRA BF16 de LFM2 sur le corpus certifié, puis fusion | l'élève entraîné existe | corpus d'une autre empreinte, noms de poids absents, durée projetée trop longue (règle § 3) : SFT refusé, phases 4 et 5 sautées |
| 4 | Qualité au calme du LFM2 entraîné : 360 conversations, robots IA | **porte de poursuite ≥ 310/360** ; le verdict sémantique se calcule ensuite sur le Mac | sous 310 ou calme invalide : phase 5 sautée. Ce n'est **pas** une preuve de qualité égale au 26B |
| 5 | Vitesse du LFM2 entraîné, 3 instances MPS, sans puis avec suffix k = 4 ; 963/min puis 1 107 si 963 tient | sa capacité sur ses propres réponses | mêmes critères de saturation que l'atelier (`charge.x30.classer_essai`) |

La justesse (phase 2 et 5) : le contrôle du texte de `servir.sh`, **bloquant**, sur chaque instance (quatre réponses
connues, une à une puis ensemble, comme l'essai LFM2 du 21/11). Une sortie corrompue par suffix refuse son service. Le
rejeu se fait à température 0 ; vLLM#50272 (dans la 0.32) corrige justement la corruption de l'état de convolution des
jetons rejetés (`banc/speculation-lfm2-22-11.md` § 1.1).

L'acceptation et les jetons par pas se lisent **sur la fenêtre de mesure seule** (relevés `/metrics` du routeur, somme des
instances, au début et à la fin de la fenêtre : `charge.sft_lfm2.spec_fenetre`), après une chauffe d'**au moins 300 s pour
tous les essais de la séance** (`X30_MOTEUR_CHAUFFE_S=300`, témoin compris). La mesure est **invalide, sans ratio**, si
une instance manque à l'un des deux relevés (le routeur écrit désormais « instances lues n/m ») ou si un compteur recule.
Le routeur ne compte une instance « lue » que sur une réponse 200 qui porte des compteurs de vLLM. Deux moyennes, nommées
pour ce qu'elles sont (relectures de Sol) : « par pas avec brouillon » = 1 + acceptés / brouillons (vLLM ne compte que les
pas qui ont un brouillon) ; « jetons par pas, tous les pas » **encadré** : vLLM compte les acceptés avant la coupe aux
jetons d'arrêt et les générés après (`v1/core/sched/scheduler.py` l. 2121 et 2508), la coupe retire au plus k jetons par
requête finie, donc pas ∈ [générés − acceptés ; générés − acceptés + k × requêtes finies], et les deux bornes sont rendues
(de même pour la part des pas avec brouillon). Aucun point unique n'est publié. Suffix a un retard de chauffe par instance
(simulation par moteur, `banc/suffix-par-moteur-22-11.md`). Repère simulé au chaud à 3 instances : **3,18 jetons par pas à
k = 4**, sur les réponses du 31B, donc plutôt pour le LFM2 entraîné que pour le brut. Le suffix sur le 26B est écarté
(MTP 3 gardé) : il n'est pas dans cette location.

## 2. Vérifié dans la source, et ce qui reste une hypothèse
Source lue : vLLM 0.32 en local (`~/.cache/agent-sous-charge/src/vllm`, étiquette v0.32.0), transformers 5.22.2 du venv de
vLLM du Mac.

**Vérifié**
- **suffix** : `vllm/v1/spec_decode/suffix_decoding.py` l. 25-32 importe `arctic_inference.suffix_decoding.SuffixDecodingCache`
  et le construit avec `max_tree_depth` et `max_cached_requests` ; `config/speculative.py` l. 1597-1600 refuse sans le paquet
  (« Install via `pip install arctic-inference==0.1.1` ») ; la version 0.1.1 est celle des requirements de test de vLLM 0.32
  (`requirements/test/cuda.txt` l. 54). k ≤ 6 à cause de la page Mamba de LFM2 MoE (`banc/speculation-lfm2-22-11.md` § 1.2).
- **Le greffon** : vLLM charge les greffons de ses points d'entrée `vllm.general_plugins` (`vllm/plugins/__init__.py`) ;
  arctic-inference en déclare peut-être un. Il est donc **neutralisé** : installé sans dépendances (`--no-deps`, rien ne
  remplace vllm ni torch), son `entry_points.txt` retiré, puis vérifié que la liste des greffons et les versions de vllm,
  torch et transformers sont celles d'avant, que `SuffixDecodingCache` se construit, et que `has_arctic_inference()` de vLLM
  répond oui. Sinon `suffix.incompatible` : les configurations suffix sont refusées, le reste se joue.
- **Les cibles LoRA** : `transformers/models/lfm2_moe/modeling_lfm2_moe.py` : `self_attn.{q,k,v,out}_proj` (6 couches
  d'attention), `conv.{in,out}_proj` (18 couches à convolution courte), `feed_forward.{w1,w2,w3}` pour les
  `num_dense_layers` = 2 premières couches ; les experts sont des tenseurs 3D (`gate_up_proj`, `down_proj`), le routeur
  `feed_forward.gate`, le noyau `conv.conv` un Conv1d : jamais visés. **66 modules** pour la vraie configuration (test). La
  tête est liée aux plongements (`_tied_weights_keys`), non visée. Les mêmes noms sont ceux du checkpoint que lit vLLM
  (`lfm2_moe.py` l. 395-406 : `.conv.` → `.short_conv.`, `q/k/v_proj` → `qkv_proj`, `feed_forward.w1/w3` → `w13`) : la fusion
  réécrit ces tenseurs sous leurs noms d'origine, vLLM les charge comme le modèle d'origine.
- **Fusion plutôt que LoRA servi** : `Lfm2MoeForCausalLM` déclare `SupportsLoRA` dans vLLM 0.32, mais un LoRA servi ajoute
  ses noyaux à chaque pas et fausserait la mesure de vitesse ; la fusion (`W + (α/r)·B·A` en FP32, rangé en BF16, dans des
  copies, liens durs pour le reste) est celle du 26B (`pod/distiller_26b.py`), déjà éprouvée. **Testée exacte** sur un LFM2
  MoE minuscule (`outils/test_sft_lfm2_torch.py` : le modèle fusionné rend les logits du modèle avec LoRA, à 1e-3 près).
- **La perte** : la position t − 1 prédit le jeton t, pour t dans une cible ; égale à la perte de transformers avec les
  étiquettes du corpus (test) ; tête vérifiée au premier pas contre les logits du modèle (arrêt sinon).
- **Le service du LFM2 entraîné** : `servir_candidat.sh` sert le dossier fusionné ($W/lfm2-8b-a1b-sft) sous le nom
  `lfm2-8b-a1b-sft`, avec son gabarit (`chat_template.jinja` copié, empreinte vérifiée après la fusion) ; le client applique la
  préparation du corpus (`charge.lfm2.preparer_pour` : le nom contient « lfm2 »). La qualité ajoute l'analyseur d'appels
  `lfm2` (`vllm/tool_parsers/__init__.py`), celui qui a relu chaque cible du corpus.
- **Les empreintes d'avant ne changent pas** : la clé `SUFFIX_K` à 0 est hors empreinte ; le témoin de la phase 2 a
  l'empreinte du service x3 de l'essai du 21/11 (`a570e063615f`) : comparable.

**Hypothèses (la séance les tranche)**
- **transformers 5.19 de l'image** contre 5.22 testé sur le Mac : si les noms des modules ou le chargement diffèrent, le
  contrôle des cibles et celui des noms de poids arrêtent le SFT **avant** l'entraînement (≈ 3 min perdues, pas plus).
- **La vitesse d'entraînement** de LFM2 (experts en `grouped_mm`, convolutions sans `causal_conv1d` compilé) : non mesurée.
  Repère : le 26B a fait 3 432 jetons/s (314 pas en 174,9 min, 17/11). LFM2 a 2,5 fois moins de paramètres actifs.
- **arctic-inference 0.1.1** sur notre image (roue disponible ou compilation, compatibilité avec torch) : non vérifié.
- **La place** : celle mesurée pour LFM2 le 21/11 (`charge.x30.PLACE_MESUREE`), appliquée au modèle entraîné (même taille).
  suffix ajoute k colonnes à l'état de convolution (quelques Mo) : sans effet sur la place calculée.
- **Le rejeu** : trafic de développement converti pour LFM2 ; l'élève écrit ses réponses, mais l'historique reste celui du
  26B, et ce rejeu a 479 jetons de prompt de moins que le vrai client (≈ 7 %, `mesures/corpus-lfm2-21-11.md` § 2 point 6).

## 3. Le budget : ≈ 6,9 $ attendus, 13 $ au plus tout compris
Prix vus : 1,59 à 1,90 $/h (calcul à 1,75 $/h, 0,0292 $/min) ; robots 0,30 à 0,42 $ les 1 000 conversations. Minutes mesurées
le 21/11 (ouverture 25,4 min ; LFM2 installé en 3,3 min ; trois démarrages ≈ 4 min ; essai 12,3 à 13,5 min avec la chauffe
adaptative, ≈ 15 min avec la chauffe fixe de 300 s) et le 17/11 (360 conversations au calme en 4,5 min ; entraînement du 26B
3 432 jetons/s). « Au pire » entre crochets :

```
0. location, test de chaleur, image, poids du 26B, fusion, outils (inchangé) ............ [35] 26 min [1,02] 0,76 $
   LFM2 en fond (16 Go, rejeu converti, contrôle) ; arctic-inference en fond (≤ 15 min) ... [10]  3 min [0,29] 0,09 $
1. contrôle technique : LFM2 brut x3 sans spéculation à 963 ............................... [40] 19 min [1,17] 0,55 $
   puis suffix k = 4 à 963 (service neuf) .................................................... [40] 19 min [1,17] 0,55 $
2. SFT : arrêt du service, chargement, validation initiale ................................ [10]  5 min [0,29] 0,15 $
   entraînement (une époque ≈ 300 pas ; 88 min à 6 900 jetons/s ; borne 120) .............. [120] 90 min [3,50] 2,63 $
   fusion (16 Go) ........................................................................... [10]  5 min [0,29] 0,15 $
3. qualité au calme : service, 360 conversations ........................................... [25] 10 min [0,73] 0,29 $
   robots (360 × 0,30 à 0,42 $ / 1 000, chez OpenRouter) ......................................... 0,11 à 0,15 $
4. vitesse du LFM2 entraîné, si ≥ 310/360 : x3 à 963, puis 1 107 s'il tient ................ [~45] 34 min [1,31] 0,99 $
   suffix k = 4 à 963, puis 1 107 s'il tient ................................................. [~45] 19 min [1,31] 0,55 $
5. bilan, fermeture, archive, copie vérifiée par le Mac, destruction ........................ [20]  5 min [0,58] 0,15 $
```
- **Attendu ≈ 235 min ≈ 3 h 55 ≈ 6,9 $** de location à 1,75 $/h (6,2 $ à 1,59, 7,4 $ à 1,90), plus ≈ 0,15 $ de robots ;
  **≈ 182 min ≈ 5,3 $** si la qualité n'atteint pas 310/360 (phase 5 sautée). Phase 5 : un seul des deux bras monte à 1 107
  dans ce chiffrage (aucune mesure ne dit lequel).
- **La règle de durée de l'entraînement**, écrite avant (`pod/sft_lfm2.py` `plan_pas`, testée) : la vitesse est mesurée
  sur les pas 2 à 4 ; une époque (≈ 300 pas d accumulation 16, ≈ 4 800 séquences, comme les 2 époques du 26B : 314 pas mesurés) si elle finit sous la
  borne ; sinon le plus de pas qui tiennent, s'ils font au moins une demi-époque (≈ 150 pas), calendrier du taux refait ;
  sinon **arrêt, aucun adaptateur**. La borne : 120 min, ramenée à ce que l'échéance laisse après la fusion et la qualité
  (65 min gardées). À la vitesse du 26B (3 432 jetons/s, 177 min pour une époque), l'entraînement serait réduit à ≈ 68 %
  d'une époque ; à moins de 2 600 jetons/s environ (une demi-époque, 18,3 M jetons, en 118 min), il serait refusé.
- **Le plafond mécanique** : `--plafond-seance 13` tout compris. Réserve ≈ 3,15 $ = trafic ≈ 0,05 $ + disque arrêté 48 h
  ≈ 1,60 $ (180 Go) + robots 1,50 $ (le plafond des robots de l'atelier, réservé d'emblée ; ≈ 0,15 $ attendus) : **location ≤
  9,85 $**, soit 338 min à 1,75 $/h, 311 min à 1,90 $/h. `--budget-min-min 300` : une offre qui paie moins de 300 min est
  refusée. L'atelier se ferme assez tôt pour la copie finale, la destruction et un incident (17 min) ; chaque essai n'est
  admis que s'il finit avant la fermeture réelle (`balayer.reste_avant_fermeture_s`) ; un essai refusé par le temps est
  écrit « non jouée (temps) ». Le chemin le plus lent (ouverture 35, contrôle 80, SFT 140, qualité 25) laisse ≈ 30 min
  pour la phase 5 : un essai au plus, le reste écrit non joué.
- **Le crédit Vast : il ne suffit pas.** Dernier relevé : **10,57 $** (22/11 vers 2 h 56, lu par l'API, aucune instance active ; 10,68 $ le 21/11 au soir). Chez Vast, la
  location et la réserve du disque et du trafic font au plus 9,85 + 1,65 = **11,50 $** (les robots se paient chez
  OpenRouter). `--credit-min 11.5` fait refuser la location sous 11,50 $ (lu par l'API). **Il faut donc déposer au moins
  0,93 $** ; **5 $ conseillés** (crédit ≈ 15,6 $) : si la copie de l'archive et sa récupération automatique échouent, le
  disque arrêté (≈ 0,8 $ par jour) tient ≈ 5 jours au-delà du plafond, le temps de récupérer les journaux à la main.
- Projet : ≈ 360,8 $ avant, **≈ 367,8 $ attendus après** (6,9 $ de carte, 0,15 $ de robots), **≈ 373,8 $ au pire nominal**.

**Ce qui n'est pas acheté, dit honnêtement** :
- **Le plafond de LFM2 entraîné** : 963 puis 1 107 seulement ; un tenu à 1 107 ne dit pas jusqu'où il monte.
- **La qualité égale au 26B** : 310/360 n'est qu'une porte de poursuite ; la comparaison appariée au 26B (340/360) se lit
  dans les chiffres, sans règle de sélection ici. Le verdict sémantique est calculé après, sur le Mac (§ 6).
- **k = 6 et `ngram_gpu`** : non joués (Sol : pas de deuxième réglage sans résultat utile du premier).
- **L'entraînement accéléré par le préfixe commun** (le préfixe de 7 000 jetons est recalculé dans chaque séquence : ≈ 90 %
  du calcul) : un calcul unique du préfixe par pas, sans gradient au travers, couperait l'entraînement par ≈ 10, mais change
  la recette (gradient tronqué) et demande un code non testé ; écarté pour cette location, à chiffrer si le SFT marche.
- **Les tâches réservées** : jamais vues à l'entraînement (le corpus les exclut : porte, `fuite_tache_reservee` 0) ; elles ne
  sont pas jouées à part ici (la qualité est celle du développement × 4, graine 2026, comme le 26B).

## 4. La fin de la machine
Inchangée (`pod/page-depense-lfm2-instances.md` § 4, `pod/page-depense-porte0-epinglage.md` § 4 bis) : destruction après la
preuve de la copie vérifiée ; sans preuve, l'arrêt sans destruction (jamais détruire sans copie finale vérifiée), puis la
récupération automatique bornée par la garde du Mac (`pod/recuperer-cloture.sh`, 45 min au plus, dans la réserve). Le
script ferme l'atelier dès que tout est joué (`seance/atelier/FERMER`). Pendant la séance, l'adaptateur, son journal, la
fusion, la porte et le bilan sont mis en tête de la copie continue (`a-copier.txt`) : **l'adaptateur LoRA final (≈ 50 Mo)
arrive sur le Mac dans `~/.cache/agent-sous-charge/seances/<nom>/atelier/sft/entrainement/`**, jamais sur le Bureau ; les
poids (LFM2 et sa fusion, 16 Go chacun) restent sur la machine.

## 5. Ce qui saute, sans arrêter la séance
- **LFM2 brut indisponible** (téléchargement, conversion, contrôle) : phases 2 à 5 refusées (le SFT a besoin des poids), la
  séance ferme (≈ 1 $ perdu).
- **arctic-inference indisponible** (installation, greffon, versions changées) : les deux configurations suffix refusées ;
  témoin, SFT, qualité et vitesse sans suffix se jouent.
- **Un service qui ne démarre pas** (place, MPS, graphes, contrôle du texte) : la configuration est refusée et écrite, la
  suivante se joue.
- **Le SFT refusé** (corpus, carte non libérée, disque, noms, règle de durée, échec) : la raison dans
  `candidat-lfm2-8b-a1b-sft.incompatible`, qualité et vitesse sautées, la séance ferme.
- **La qualité invalide ou sous 310/360** : phase 5 sautée, la séance ferme.
- **Le temps** : un essai qui ne finirait pas avant la fermeture n'est pas lancé, et c'est écrit.

## 6. Les commandes exactes (orchestrateur, sur le Mac)
```
python3 pod/louer_vast.py --seance x30 --plafond-seance 13 --plafond 1.90 --budget-min-min 300 --credit-min 11.5 --exclure-machines 154066 --nom sft-lfm2-$(date +%Y%m%d-%H%M)
# elle imprime « vast <id> root@<ip> <port> », la réserve, le crédit lu, « … min de location au plus » (≥ 300), « --location <fichier> »
bash pod/sft-lfm2-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
L=<fichier> ; sm() { bash pod/atelier/sur-machine.sh --location "$L" "$@"; }
sm --fin seance/seance.log                          # « sft-lfm2 : … », « SFT : … », « PORTE DE POURSUITE », « BILAN … »
```
`pod/sft-lfm2-mac.sh` vérifie le corpus (sha256 `f4ba6191a136…`, porte passée), le compresse (≈ 1,4 Mo), l'envoie et pose
les réglages : `CANDIDATS=lfm2-8b-a1b SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 X30_ABAB_MAX=0
AUTO_SCRIPT=pod/atelier/sft-lfm2.sh AUTO_APRES_MIN=1 X30_MOTEUR_CHAUFFE_S=300`. **Pas de `--sans-robots`** : la qualité a
besoin des robots. Le pilote automatique lance tout 1 min après l'ouverture ; une commande de plus ne relance rien (verrou de
la carte). Le Mac peut se taire des heures : rien n'en dépend.

Après la copie, sur le Mac, le verdict sémantique et sa relecture (`banc/amendement-qualite-semantique-22-11.md`) :
```
PYTHONPATH=. ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.qualite_semantique \
  --journal ~/.cache/agent-sous-charge/seances/<nom>.finale/seance/atelier/qualite/<clé>/textes.jsonl \
  --sortie mesures/qualite-semantique/sft-lfm2-<date> --nom sft-lfm2
```
puis `relecture.txt` rempli à la main (confirmé ou faux positif) ; une faute grave confirmée bloque la **sélection**, pas
cette location.

## 7. Avant de louer
- La suite complète verte (`charge/tests/test_*.py`), `outils/test_sft_lfm2_torch.py` vert (venv de vLLM du Mac) et la
  répétition à sec `/bin/bash pod/sft-lfm2-a-sec.sh` verte (§ 8).
- La relecture de Sol (`banc/relecture-sft-lfm2-sol-22-11.md` et suivantes) jusqu'à « louable ».
- **Le code commité et fusionné dans master** : le lancement envoie `git archive HEAD` ; vérifier
  `git ls-tree -r HEAD --name-only | grep sft`.
- Le dépôt d'Amir chez Vast (≥ 0,93 $, 5 $ conseillés) et son oui écrit.

## 8. Répétition à sec, tests et relectures
- **Répétition à sec** `/bin/bash pod/sft-lfm2-a-sec.sh`, jouée seule (ports libres vérifiés), sur le dernier code :
  **17/17** (`~/.cache/agent-sous-charge/a-sec-x30/20261122-022355`). Le chemin réel : `pod/sft-lfm2-mac.sh` (corpus vérifié,
  compressé à 1,3 Mo, envoyé ; un corpus d'une autre empreinte refusé, code 3), puis le pilote automatique qui lance
  `pod/atelier/sft-lfm2.sh` sans commande du Mac ; les deux configurations de la phase 2 jouées, suffix k = 4 passé à vLLM
  et absent du témoin ; le vrai corpus (4 951 séquences) relu et revérifié sur la « machine », la règle de durée appliquée ;
  la fusion marquée, le gabarit vérifié ; la qualité servie avec l'analyseur lfm2 ; la phase 5 jouée sur le modèle
  entraîné ; l'adaptateur et son journal dans l'archive copiée sur le Mac ; destruction après la preuve ; aucun processus
  survivant. Simulés, et seulement eux : arctic-inference, l'entraînement et la fusion (`--simuler`), les débits (60/min),
  la qualité (6 passages, robots scriptés, porte à 0/6). Le faux vLLM sature à 60/min : `palier_dessus` n'est donc
  prouvé que par ses tests (`charge/tests/test_sft_lfm2.py`, `TestPalierDessus`).
- **Tests** : la suite `charge/tests/test_*.py` **755 tests, tous verts** (1 sauté, 775 s, sur le dernier code), `outils/test_sft_lfm2_torch.py`
  5/5 (LFM2 MoE minuscule : cibles, perte, entraînement qui fait baisser la perte, corpus refusé, fusion exacte).
- **Relectures de Sol** : `banc/relecture{,2,3,4,5}-sft-lfm2-sol-22-11.md`. Première : code non commité (git archive HEAD),
  mesure suffix sur une somme partielle, moyenne conditionnelle ; deuxième : réponse 500 comptée comme lue, jetons par pas
  faussés par la coupe aux jetons d'arrêt ; troisième et quatrième : destruction confirmée sans preuve (`etat_vast`,
  corrigé aussi pour `pod/recuperer-cloture.sh`) ; chaque bloquant corrigé et testé. **Cinquième : « louable »**, aucun
  bloquant.
