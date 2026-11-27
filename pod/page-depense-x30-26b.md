# Page de dépense : l'atelier EXPLORATOIRE ×30 (une H100, rejeu sans robots, 20 $ tout compris)

> Écrite le 18/11/2026 par une session de travail pour l'orchestrateur (mode automatique, CLAUDE.md). Règle qui la
> déclenche : `banc/regle-x30-18-11.md` (oui écrit d'Amir le 18/11, 20 $ au plus ; amendée le 18/11 : l'atelier part
> quel que soit le gain de MPS). **Rien d'officiel** : développement seulement, le protocole gelé n'est pas touché, et
> **le rejeu ne valide jamais la qualité** (elle se mesure au calme, avec robots). Rien n'est loué sans cette page relue
> et la répétition à sec verte (`bash pod/x30-26b-a-sec.sh`) sur le commit lancé.

## 1. Ce qu'on achète
**Une** H100 SXM chez Vast (≥ 500 Gio de mémoire de conteneur, ≤ 2,0 $/h, offre tenue 10 h) pour l'**atelier**
`pod/x30-26b.sh` : la protection de la clôture (échéance absolue, fin par la machine, copie bornée, destruction sur
preuve liée sinon arrêt, contrôle thermique), et une boîte à outils pilotée en direct par l'orchestrateur
(`pod/atelier/LISEZMOI.md`) :

| Outil | Ce qu'il fait |
|---|---|
| `installer.sh` | tête MTP, fusion de l'adaptateur distillé `3ffd0058…` (comparée à celle de la distillation), outils, la carte avant tout ; puis, sur commande, la **quantification W4A16** (§ 2) calibrée sur le développement seul |
| `servir.sh <config.env>` | 1 à 3 instances, MPS oui/non, FP8 ou 4 bits, MTP k, lots, graphes, frontaux ; place mémoire calculée et journalisée avant ; arrêt vérifié ; refus sur carte non libérée |
| `banc_moteur.py` | un essai : le trafic de développement de la mise au point (400 conversations, vraies requêtes en tokens) rejoué sans robots à débit fixé ; chauffe 60 s, fenêtre 150 s, vidage jusqu’à la fin des conversations de la fenêtre (≈ 4 à 6 min par essai) ; verdict ; variante « agent » (3 min) pour confirmer |
| `balayer.py <grille>` | la grille, la recherche du plus haut débit tenu (× 1,15 puis bissection à 3 %), la **base** remplacée dès qu'un essai la bat, des grilles ajoutées en cours, reprise |
| `qualite_calme.sh` | qualité au calme (développement × 4, graine 2026, robots en direct, ≤ 1,50 $), le 4 bits contre le FP8 |

Grille initiale (`pod/atelier/grilles/x30-initiale.yaml`, dans cet ordre) : témoin 2 × FP8 sans MPS (la finale v9), 2 × FP8
MPS, 3 × 4 bits MPS, 2 × 4 bits MPS, 3 × 4 bits sans MPS ; MTP 4 sur les quatre piles ; puis les leviers sans MPS sur le
témoin : 96 séquences et 8 192 tokens par pas, graphes CUDA jusqu'à 1 024, deux frontaux d'API, ordonnancement asynchrone
forcé. Critères : tour p95 < 10 s, premier token p99 < 2 s, aucune panne, générateur sain (p99 ≤ 50 ms).

## 2. Le 4 bits : support vérifié (sources)
**Verdict : pris en charge par le code de vLLM 0.32.0 ; personne n'a publié exactement notre montage** (GPTQ W4A16 du
26B-A4B, Marlin MoE, MTP en BF16). D'où le contrôle du texte au démarrage, l'acceptation du MTP surveillée, et un repli.

Lu dans la source de vLLM 0.32.0 (`~/.cache/agent-sous-charge/sources/vllm-v0.32.0`) par cette session :
- `vllm/model_executor/layers/quantization/compressed_tensors/compressed_tensors_moe/compressed_tensors_moe.py` l. 89-140 :
  les MoE en compressed-tensors W4A16 passent par `CompressedTensorsWNA16MoEMethod`, **format `pack-quantized` seulement** ;
- `…/compressed_tensors_moe_wna16.py` l. 82-123 : groupes de 32 reconnus (`kInt4Static32GroupScale`), backend choisi par
  l'oracle, **Marlin** avec `allow_tile_padding=True` ;
- `vllm/model_executor/layers/quantization/utils/marlin_utils.py` l. 356-386 : Marlin MoE exige hidden % 128 = 0 et
  intermediate % groupe = 0, groupes {−1, 32, 64, 128} : pour le 26B-A4B (moe_intermediate_size 704, config publique),
  **groupes de 32 ou 64, jamais 128** (704 n'est pas divisible par 128) ; nous prenons 32 ;
- `vllm/model_executor/models/gemma4.py` l. 646-653 : les experts du Gemma 4 sont un `FusedMoE` qui reçoit la configuration de
  quantification ;
- `tests/models/quantization/test_awq.py` l. 108-110 : vLLM teste le chargement de `cyankiwi/gemma-4-26B-A4B-it-AWQ-4bit`
  (compressed-tensors, int4) ;
- `docs/features/speculative_decoding/mtp.md` l. 27 : « The E2B, E4B, 12B, 26B-A4B, and 31B Gemma 4 IT assistant
  checkpoints are supported » ; `vllm/model_executor/models/utils.py` l. 985 (`get_draft_quant_config`) : la tête MTP prend
  sa propre précision, pas celle de la cible ;
- `vllm/config/vllm.py` l. 1585-1644 : l'ordonnancement asynchrone s'allume seul avec le MTP (« mtp » est un type EAGLE).

Rapporté par une recherche web du 18/11 (sous-agent ; liens à relire avant de citer publiquement) :
- llm-compressor gère Gemma 4 à partir de **0.12.0** (issue llm-compressor #2562 : Gemma 4 exige transformers ≥ 5.5) ;
  module de calibration des experts du Gemma 4, `moe_calibrate_all_experts` vrai par défaut ; exemple officiel du
  26B-A4B (NVFP4) qui ignore `lm_head`, plongements, **routeurs**, vision ; un routeur quantifié casse le chargement
  (llm-compressor #2714). Version épinglée ici : **0.13.0** (transformers 5.9–5.14, compressed-tensors 0.18.0), dans un
  venv à part (vLLM 0.32 épingle compressed-tensors 0.17.0 ; un point de contrôle écrit en 0.18 et servi en 0.17 est
  rapporté sur Hugging Face).
- vLLM #40247 (corrigé par #40708, vLLM ≥ 0.20) : le 26B-A4B AWQ int4 cassé en 0.19.1 ; vLLM #41745 : correction « cible
  quantifiée + tête MTP non quantifiée », 67-69 % d'acceptation sur le 26B NVFP4 ; **vLLM #46088** (fermée, non
  reproduite) : un Gemma 4 31B W4A16 avec MTP a rendu du charabia dès le premier token avec le cache en BF16 ;
  llm-compressor #2522 : sur Gemma 3, AWQ perd 16 points là où GPTQ en perd 2 (d'où GPTQ).
- Aucun W4A16 du 26B-A4B publié par Google (QAT W4A16 seulement pour E2B, E4B, 12B, 31B) ; des W4A16 communautaires en
  groupes de 32 ou 64.

**Si le 4 bits n'est pas disponible** (quantification en échec ou au-delà de 120 min, contrôle du point de contrôle raté,
chargement refusé, contrôle du texte raté) : l'atelier continue en FP8 (les configurations w4a16 sont refusées). Les
replis, sans support inventé : (a) **3 instances FP8 : impossible** (la place calculée : 24,8 Gio par instance pour 26,34
consommés, cache négatif) ; (b) **2 instances FP8 sous MPS** et les leviers sans MPS : c'est la grille, attendu
≈ 330–420/min (×14 à ×18) ; (c) le 4 bits **sans MTP** (MTP_K=0) si seul le MTP casse : attendu sous le FP8 avec MTP
(le MTP donne 3,2 tokens par pas), donc seulement pour la place d'une troisième instance.

## 2 bis. Les profils Python : ptrace (constat du diagnostic, Vast 61151711)
py-spy s'installe, mais il est **refusé sur le cœur moteur** (« Permission denied (os error 13) ») : le conteneur n'a pas
ptrace ; dcgmi est absent de l'image (nvidia-smi seul).
- **Demandé à la création** (`louer_vast.py --seance x30`, champ des options Docker) : `--cap-add=SYS_PTRACE --security-opt
  seccomp=unconfined`, à côté de `--shm-size`, refait sans si Vast refuse ; la clôture n'est pas touchée. **Sans y croire** :
  la doc de Vast dit du champ « will only accept ports and environment variables. Other docker run options will be
  ignored » ([réglages des gabarits](https://docs.vast.ai/guides/templates/template-settings)) ; ptrace n'est annoncé
  que pour les machines virtuelles ([machines virtuelles](https://docs.vast.ai/guides/instances/virtual-machines)),
  qui exigent les images `vastai/kvm` : pas notre image épinglée ([environnement Docker](https://docs.vast.ai/guides/instances/docker-environment)).
- **Vérifié au démarrage** (`installer.sh`, `atelier/ptrace.json`, journal « PTRACE : ») : py-spy sur un processus
  étranger (ce que fait la collecte) et py-spy **parent** (`py-spy record -- python …`), plus `ptrace_scope` et
  `CAP_SYS_PTRACE`.
- **Repli** : `PYSPY_PARENT=1` dans une configuration : py-spy lance lui-même chaque instance (`record --subprocesses
  --native`, 10 Hz) ; le cœur moteur est lancé par le frontal de vLLM, donc il est son descendant, et sous Yama
  `ptrace_scope = 1` un parent trace ses descendants sans `CAP_SYS_PTRACE`. Échantillons écrits à l'arrêt (SIGINT, l'arbre
  relevé avant). Si le contrôle « parent » est lui aussi refusé (`ptrace_scope` ≥ 2 ou seccomp), aucune pile Python :
  restent nsys, la durée de chaque pas (crochets de vLLM), le CPU par fil et nvidia-smi. Le coût du mode parent se mesure
  contre la même configuration sans lui.

## 3. La place mémoire (calculée avant chaque démarrage, `charge.x30.place_memoire`)
Mesuré le 17/11 (campagne v9, `vllm.log`) : carte 79,22 Gio ; une instance FP8 consomme 26,34 Gio (poids, tête MTP, hors
torch), pic d'activation 0,96, graphes 0,37 ; à 0,47 de la carte, 9,41 Gio de cache (32 % occupés à 328/min).

| Pile | Part par instance | Consommé | Cache par instance | Hôte par instance |
|---|---|---|---|---|
| 2 × FP8 (témoin) | 0,47 → 37,2 Gio | 26,34 | ≈ 9,6 Gio | 200 Gio |
| 3 × FP8 | 0,313 → 24,8 Gio | 26,34 | **négatif : refusé** | 133 Gio |
| 3 × W4A16 (estimé) | 0,313 → 24,8 Gio | ≈ 17 (≈ 16 Gio de point de contrôle, int4 en groupes de 32 ≈ 4,5 bits pour 22,8 G paramètres d'experts, plus la tête MTP et le hors-torch) | ≈ 6 Gio (besoin estimé ≈ 4 Gio à 230/min par instance) | 133 Gio |
| 2 × W4A16 | 0,47 → 37,2 Gio | ≈ 17 | ≈ 19 Gio | 200 Gio |

Le consommé du 4 bits est relu sur le vrai point de contrôle (taille des fichiers) avant de démarrer, puis la place réelle
dans `vllm.log` (`place_reelle`), journalisées toutes les deux.

## 4. Le budget : 20 $ tout compris
- **Réserve déduite dès la location** (`louer_vast.py --seance x30`, heure notée avant la création) : trafic au pire
  (110 Go descendants dont le venv de llm-compressor, 30 Go montants ; offre écartée au-delà de 0,60 $) ≈ 0,33 $ ; disque
  arrêté 48 h (180 Go à 0,133 $/Go/mois) ≈ 1,60 $ ; **robots de la qualité au calme : 1,50 $** (plafond). ≈ 3,43 $.
- **Location** : 20 − 3,43 ≈ 16,57 $, soit ≈ 8 h 30 à 1,94 $/h ; l'atelier se ferme ≈ 17 min avant (copie finale,
  destruction, incident) ; **arrêt dur à 19 $ de location** (budget − 1 $, jamais atteint avec cette réserve).
- **Prévu** (à 1,94 $/h) : installation ≈ 35 min (1,1 $) ; témoin et FP8 MPS ≈ 75 min (2,4 $) ; qualité FP8 ≈ 25 min
  (0,8 $ + ≈ 0,16 $ de robots) ; quantification 45–120 min (1,5–3,9 $) ; trois piles 4 bits ≈ 110 min (3,6 $) ; qualité 4
  bits ≈ 25 min (0,8 $ + 0,16 $) ; MTP 4 et leviers : le reste (≈ 3 h). **La grille ne sera pas finie** si la
  quantification est longue : elle est rangée par valeur de l'information ; le reste est publié « non joué faute de temps ».
- Avec la clôture (≤ 8 $), le projet passe à ≈ 319 $ au plus (`banc/regle-x30-18-11.md`).
- **Ce que la borne de 20 $ suppose (relecture de Sol du 18/11, P0-1, écrit honnêtement)** : sans preuve de copie, la
  machine s'ARRÊTE et garde son disque ; la réserve paie 48 h de ce disque, pas plus. **La borne tient seulement si
  l'orchestrateur récupère l'archive (`pod/recuperer-cloture.sh`) et fait détruire la machine sous 48 h** ; il s'y
  engage. Il n'y a pas de sauvegarde externe (elle demanderait une nouvelle clé, qu'on ne crée pas). Au-delà, le disque
  coûte ≈ 0,8 $ par jour (180 Go à 0,133 $/Go/mois). Les essais d'arrêt par l'API ne s'arrêtent jamais (20 rapides, puis à intervalle croissant jusqu'à 10 min, une alerte à chaque échec :
  `charge/pod/fin_machine.sh`) ; la garde du Mac fait de même.
- **Robots (P0-2)** : chaque appel RÉSERVE son coût maximal avant de partir (`charge/budget_robots.py` : tokens d'entrée
  majorés × 0,50 $/M + 200 × 2,00 $/M, cinq fois les tarifs relevés), un appel sans réponse compte au maximum, un appel
  qui ferait dépasser 1,50 $ est refusé avant de partir ; un appel borné à 150 s, essais compris.

- **La copie de l'archive finale (défaut vu en vrai au diagnostic, Vast 61151711)** : 26 s supposés (20 Mo/s) pour
  127 Mo, la copie coupée à 8 Mo, aucune preuve (l'orchestrateur l'a faite à la main). Désormais
  (`charge/pod/copie_archive.py`, appelé par `pod/essai-h100-mac.sh`) : chaque tentative dimensionnée sur le débit
  MESURÉ pendant la séance (médiane des copies continues ; T = 3 × restant / débit + 60 s, B = 1,5 × débit, B × T réservé
  au compteur avant), reprise au décalage reçu, 3 tentatives au plus ; la machine publie sa fenêtre de preuve
  (`preuve_jusqu_a`), calculée depuis la taille de l'archive et le même débit (écrit par le Mac), jamais au-delà de
  l'échéance absolue. Testé sur un lien lent simulé (1 Mo/s et 200 Ko/s).

## 4 bis. Les décisions (relecture de Sol du 18/11, P0-3 à P0-5)
- **Un verrou unique** de la carte (`carte.verrou` ; flock noyau depuis la deuxième relecture, § 4 ter) : servir, banc, qualité, quantification ; chaque
  essai porte l'empreinte du service mesuré (configuration, pids, modèle, commit) et devient « observation interrompue »
  si le service change pendant lui.
- **Quatre classes d'essai** (`charge.x30.classer_essai`) : tenu ; saturé (un critère du serveur raté, ou la file et le
  cache qui croissent ET le tour qui monte de plus de 10 %) ; chauffe insuffisante (régime non stable sans tour qui
  monte) ; observation interrompue (générateur, conversations non finies au bout du vidage, service changé). Chauffe
  adaptative (stabilité des conversations ouvertes et du cache, 5 min au plus), vidage dimensionné sur les durées
  observées. Seuls tenu et saturé guident la recherche ; les deux autres se rejouent une fois plus long. Le 378/min de
  cette nuit (cache 28 → 35 %, file 1,4 → 1,9, tour p95 5,6 s, tour stable) est classé **chauffe insuffisante** (test).
- **Base confirmée ≠ meilleur provisoire** : un essai tenu au-dessus de la base n'est qu'un provisoire ; à +5 % ou plus, le
  candidat passe en **A/B/A/B** apparié (une graine par paire, un service relancé à chaque passage) ; seul « confirmé »
  (le candidat tient deux fois, la base échoue au moins une fois) remplace la base ; la conclusion « ×30 atteignable »
  l'exige. Criblage : une configuration part au débit de la base et s'arrête si elle y sature ; le saturé proche du tenu
  se rejoue avant la bissection.
- **Qualité** : « tenue » seulement avec les 360 passages identiques des deux côtés, l'écart apparié ≥ −3 points, aucun
  scénario sous −10 points et la borne basse de l'intervalle à 95 % ≥ −6 ; « perdue » si l'écart < −3 avec un intervalle
  entièrement négatif ; sinon « indécis » (360 passages éliminent un 4 bits franchement mauvais, ils ne prouvent pas ≤ 3).
- **4 bits sans MTP ajouté d'office** si le 4 bits avec MTP rate le contrôle du texte.

## 4 ter. Deuxième relecture de Sol (commit 20ca9ee) : ce qui a changé
- **Disque au-delà de 48 h (tranché par l'orchestrateur)** : risque résiduel accepté et écrit (≈ 0,8 $ par jour, seulement
  si personne ne récupère ; l'orchestrateur s'engage à récupérer). L'arrêt par l'API n'abandonne JAMAIS : intervalle
  croissant borné (1, 2, 5, puis 10 min) et une alerte écrite à chaque échec, sur la machine (`fin_machine.sh`) comme par
  la garde du Mac (×2, 10 min au plus).
- **Verrou noyau** : `flock` sur un seul fichier (`carte.verrou`), en bash (`flock`, ou fcntl par `pod/atelier/verrou.py`
  sur le Mac) et en Python (fcntl.flock), tenu pendant toute l'opération ; les appels imbriqués héritent du descripteur ;
  les processus détachés ne le reçoivent jamais ; le noyau le rend à la mort du détenteur.
- **Qualité absolue** (écrite avant) : tenue seulement si réussite ≥ référence − 3 points ET ≥ 85 % sur le développement ;
  « invalide » (jamais « tenue ») si la couverture est incomplète, si moins de 95 % des passages finissent, si un côté ne
  réussit rien, ou si la référence est sous 85 %.
- **Qualité par configuration** : un rapport par clé d'empreinte complète du service (configuration, modèle servi,
  commit) ; une configuration n'est validée que par SA clé ; la qualité du meilleur candidat se mesure avec lui
  (`balayer.py meilleure`).
- **Conclusion sur le débit confirmé** : le tableau donne le débit confirmé (référence initiale ou A/B/A/B gagné, lié à
  l'empreinte) et, à part, le provisoire ; les passages A/B/A/B ne comptent jamais dans la recherche ; « ×N » et « ×30
  atteignable » ne portent que sur le confirmé.

## 4 quater. Troisième relecture de Sol (commit bc8d5b3)
- **L'arrêt n'est fini que constaté** : après chaque demande, la machine (`fin_machine.sh`) et la garde du Mac relisent
  l'état RÉEL (actual_status stopped ou exited, ou l'instance absente) ; un « success » de l'API ou intended_status=stopped
  ne termine rien ; la destruction n'est finie que l'instance disparue.
- **L'identité complète du service** (configuration, modèle servi et son empreinte, commit du code) est portée par chaque
  essai, chaque confirmation (avec la liste de ses passages) et chaque rapport de qualité ; le tableau a une ligne par
  configuration ET identité ; la conclusion ne prend que la qualité de la même identité que la confirmation. Le code
  changé en séance : une nouvelle identité, qui repart sans qualité ni confirmation.

## 5. Prédictions (écrites avant)
- Témoin 2 × FP8 sans MPS : 330–400/min (×14,3 à ×17,3) ; la v9 a validé 328 sans trouver le plafond.
- 2 × FP8 sous MPS : de 0 à +30 % sur le témoin (l'alternance est déduite, pas prouvée).
- 3 × W4A16 sous MPS : 380–520/min (×16,5 à ×22,5). **×30 (692/min) : moins de 15 % de chances** (Sol et Fable : < 25 %).
  Le 4 bits lit moitié moins d'octets d'experts par pas (≈ 21 → 12 Go), mais Marlin déquantifie et le préremplissage passe
  en BF16 (deux fois plus lent que le FP8 : `banc/kernel-plan.md` § 2.11 (4)).
- Qualité au calme du 4 bits : −1 à −4 points contre le FP8 (GPTQ en groupes de 32 ; un W4A16 communautaire rapporte
  +11 % de perplexité). Acceptation du MTP du 4 bits : 60–75 % (75 % au FP8).
- Coût de carte par 1 000 conversations : 0,099 $ au témoin (328/min), 0,047 $ si ×30 était tenu.

## 6. Cases à cocher avant de louer
- [ ] `python -m unittest charge.tests.test_x30 charge.tests.test_louer_vast charge.tests.test_fin_machine` verts
- [ ] `bash pod/x30-26b-a-sec.sh` vert sur le commit lancé
- [ ] crédit Vast ≥ 20 $ (relevé, nos instances par étiquette seulement)
- [ ] la règle ×30 déclenchée par l'orchestrateur (`banc/regle-x30-18-11.md`, amendée : quel que soit le gain de MPS)

## Relevé avant location (orchestrateur, 18/11/2026 04:40)
- Dépensé avant : **≈ 293,9 $** (projet) ; atelier 20 $ tout compris (règle ×30 amendée, oui d'Amir) ⇒ projet ≈ 314 $ au plus.
- Crédit Vast 32,80 $ ; aucune de nos instances (liste v1). Offre : 59903921 (Japon, 1,83 $/h, machine 154066), 551 min au plus.
- Commit lancé : 1561e86 ; dernier P0 de Sol (identité dans la recherche) corrigé pendant l'installation et synchronisé avant le premier essai.
