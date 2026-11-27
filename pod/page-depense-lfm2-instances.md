# Page de dépense : LFM2 à 3 puis 4 instances sous MPS, graphes jusqu'à 512 (une H100, une location courte)

> Préparée le 21/11/2026 par une session de travail, **rien n'est loué**. Elle demande un **nouveau oui écrit d'Amir** :
> **≈ 2,4 $ attendus, 5,80 $ au plus tout compris** (location et réserve, tant que la copie de l'archive réussit ; au-delà,
> seul le crédit borne : § 3 et § 4), et un **dépôt chez Vast d'au moins 3,80 $** (le crédit sera d'environ 2 $ à la fin de
> la séance du plafond épinglé ; 5 $ conseillés, § 3). Projet ≈ 359 $ après la séance en cours (à relire
> à sa fin), ≈ 361,5 $ attendus après celle-ci, ≈ 365 $ au pire.
> Grille : `pod/atelier/grilles/lfm2-instances.yaml` (raisons, place mémoire, ordre, durées et coût en tête, vérifiés par
> `charge/tests/test_lfm2_instances.py`) ; enchaînement et pilote automatique : `pod/atelier/lfm2-instances.sh` ;
> diagnostic d'où vient l'essai : `banc/diagnostic-hybrides-21-11.md`. Exploratoire : rejeu sans robots, une machine, un
> essai par configuration ; ni la qualité ni une capacité.

**La question à Amir, en une phrase** : tu valides environ 2,40 $ (5,80 $ au plus, avec un dépôt d'environ 4 $ chez Vast)
pour savoir si LFM2 servi à 3 ou 4 instances tient 963 clients par minute ?

## 1. Ce qu'on achète
Une réponse par oui ou non : **LFM2-8B-A1B brut passe-t-il de « saturé à 837/min » (deux instances, la porte 0 du 21/11) à
« tenu à 963/min »** (le critère de la porte 0 : × 1,8 du 26B, `charge.x30.verdict_porte0`) quand on change ce que le
diagnostic désigne comme son goulot ?

D'où l'on part (`banc/diagnostic-hybrides-21-11.md` § 1) : LFM2 sert 57 appels par seconde quand il en faut ≈ 102 à 963/min.
Il émet un jeton par conversation et par pas (pas de MTP) ; ses 64 places par instance sont pleines en permanence
(« Running: 63, Waiting: 270 ») ; un tiers de ses pas mêlent préremplissage et décodage, dépassent 128 jetons et tournent
sans graphe CUDA, à ≈ 38 ms le pas contre 6 à 7 ms en décodage pur. La carte saturée ne tire que 396 à 407 W.

Ce qui change, une hypothèse chacun :
- **3 puis 4 instances sous MPS** : si le coût fixe des pas mixtes est du lancement de noyaux par le processeur, chaque
  instance a son cœur moteur et les lancements se font en parallèle.
- **Graphes jusqu'à 512 jetons** (`GRAPHES_MAX: 512`, soit `--max-cudagraph-capture-size 512`) : 82 % des pas aujourd'hui
  sans graphe font au plus 512 jetons (relevé sur les quatre `vllm.log` de LFM2 du 21/11, somme des colonnes « Count » des
  tableaux « CUDAGraph Stats » en mode NONE : 42 535 pas sans graphe sur les deux essais, 21 291 et 21 244, 368 jetons en
  moyenne ; 81 à 82 % sous 512, 98 % sous 1 024).
- **MNS adapté à places égales** : 3 × 96 et 4 × 72, soit 288 places dans les deux cas, pour ne comparer que le nombre
  d'instances.
- **Inchangés depuis la porte 0** : BF16, RETENTION 0, sans MTP, sans hôte, ancien runner (`VLLM_USE_V2_MODEL_RUNNER=0`),
  MBT 4096, le rejeu converti sur la machine et son contrôle bloquant (`pod/atelier/candidats.sh`), le témoin du 26B à
  535/min en ouverture.

**Arrêt dès la réponse** : x3 joue un essai à 963 (rejoué une fois s'il est ambigu : chauffe insuffisante, observation
interrompue, bridage) ; s'il tient, la réponse est oui et la séance ferme ; s'il sature, x4 joue un essai à 963 et la
séance ferme. Ni montée, ni descente, ni A/B/B/A, ni témoin de clôture ; un tenu n'est jamais promu en « base » de
l'atelier (un criblage, pas une référence). Règles écrites avant : `charge.x30.suivant_decisif`,
`charge.x30.si_echoue_decide`, testées. Le bilan écrit une ligne par configuration, jouée ou non
(`charge/porte0_close.py --bilan` : verdict, refusée, sautée ou non jouée faute de temps).

**Ce que chaque issue permet** : x3 ou x4 tenu à 963 : le levier du service existe, LFM2 redevient un candidat à la porte 1
du moonshot (qualité après distillation, `banc/plan-moonshot-19-11.md` § 3), sur un nouvel oui. Les deux saturés : le
nombre d'instances et les graphes ne suffisent pas ; il ne reste que la spéculation entraînée (diagnostic § 2), qui demande
un entraînement. Le témoin du 26B saturé à 535 : aucun échec prononcé (« indecis_machine ») ; témoin présent mais jamais
tenu (interrompu, ambigu, planté) : aucun échec non plus (« indecis_temoin », règle ajoutée après la relecture de Sol).

## 2. vLLM 0.32 : vérifié contre hypothèse
Sources lues (rien téléchargé) : vLLM `v0.32.0` (`~/.cache/agent-sous-charge/sources/vllm-v0.32.0/`), chemins relatifs à
`vllm/` ; l'archive de la porte 0 (`~/.cache/agent-sous-charge/seances/porte0-epinglage-20261121-0237.finale/`).

**Vérifié**
- **La taille des graphes** : sans réglage, `min(max_num_seqs × uniform_decode_query_len × 2, 512)` (`config/vllm.py`
  l. 2354-2365) : 64 × 1 × 2 = 128 pour LFM2, 64 × 4 × 2 = 512 pour le 26B avec MTP 3. C'est ce que disent les journaux
  (« largest=128 » pour LFM2, l. 49 de son `vllm.log`). Les tailles capturées : 1, 2, 4, puis de 8 en 8 jusqu'à 248, puis de
  16 en 16 jusqu'au maximum (l. 2470-2486).
- **Le réglage** : `--max-cudagraph-capture-size` est une option de la ligne de commande (`engine/arg_utils.py` l. 1791),
  recopiée dans `compilation_config.max_cudagraph_capture_size` (l. 2796-2803) ; elle et `--compilation-config
  '{"max_cudagraph_capture_size": 512}'` sont **exclusives et équivalentes**. La clé `GRAPHES_MAX` de l'atelier pose la
  première (`charge.x30.args_instance`) ; la seconde n'est donc pas ajoutée (le test le vérifie).
- **Le mode des graphes de LFM2** : `FULL_AND_PIECEWISE` (l. 14 et 226 du journal), `vllm::short_conv` et l'attention en
  points de découpe (`config/compilation.py` l. 767-773 ; `short_conv` est un opérateur sans compilation,
  `model_executor/layers/mamba/short_conv.py` l. 364). Un pas mixte de 129 à 512 jetons passe donc de « NONE » à
  « PIECEWISE » : les linéaires et le MoE en graphe, les 18 convolutions courtes et les 6 attentions hors graphe. Le
  décodage pur reste en graphe complet (FULL) jusqu'au MNS.
- **La place**, mesurée le 21/11 pour une instance de LFM2 (même révision, BF16, MBT 4096) : 16,08 Gio de poids et hors
  torch, 0,23 Gio de pic d'activation, 0,12 Gio de graphes jusqu'à 128, 20,93 Gio de cache pour 1 823 346 jetons ; le pic
  d'occupation du cache dans les deux essais saturés : 3,1 % (56 524 jetons, 64 conversations en cours).
- **Les graphes et le cache** : vLLM 0.32 retranche une ESTIMATION de la mémoire des graphes avant de dimensionner le
  cache (`v1/worker/gpu_worker.py` l. 735-741 ; « CUDA graph memory profiling is enabled », l. 52 du journal) ; la capture
  réelle vient après (l. 962) et la source admet une sous-estimation possible (marge de 150 Mio conseillée, l. 991). Une
  capture plus grosse que prévu peut donc manquer de place : **pas de garantie contre un manque de mémoire**, seulement le
  relevé (l'écart estimé contre réel est journalisé : « CUDA graph pool memory: … (actual), … (estimated) », 11,7 % le 21/11
  à 128). Les 0,23 Gio imprimés comme pic d'activation comprennent déjà l'estimation des graphes (l. 735) : le calcul
  ci-dessous les compte deux fois, ce qui est prudent.
- **Ailleurs dans vLLM**, la taille 1 024 est prise par défaut pour un autre modèle « pour la performance »
  (`model_executor/models/config.py` l. 471-481, GPT-OSS) : 512 n'a rien d'exotique.

**La place calculée** (`charge.x30.place_memoire` avec `charge.x30.PLACE_MESUREE`, marge × 1,5 sur l'activation et les
graphes, ceux-ci proportionnels à la plus grande capture ; le cache exigé en jetons : au moins 32 768, la longueur maximale,
et 1,5 fois le pic mesuré ramené au MNS ; la somme des parts ≤ 0,94 de la carte, la règle de toujours) :

| Configuration | Part par instance | Poids et hors torch | Activation | Graphes | Cache | Exigé | Verdict |
|---|---|---|---|---|---|---|---|
| x3, MNS 96, graphes 512 | 24,80 Gio (0,313) | 16,34 | 0,35 | 0,72 | 7,39 Gio ≈ 644 k jetons | 127 k | tient |
| x4, MNS 72, graphes 512 | 18,62 Gio (0,235) | 16,34 | 0,35 | 0,72 | 1,21 Gio ≈ 105 k jetons | 95 k | tient, juste |
| x4, MNS 80 ou 96 | 18,62 Gio | 16,34 | 0,35 | 0,72 | 1,21 Gio ≈ 105 k jetons | 106 k, 127 k | **refusé** |
| x4, graphes 1 024 | 18,62 Gio | 16,34 | 0,35 | 1,44 | 0,49 Gio ≈ 43 k jetons | 95 k | **refusé** |
| x5 | | | | | | | non permis (le code refuse N_INSTANCES 5) |

Le hors torch reste celui du 26B (16,34 Gio, au-dessus des 16,08 mesurés). Quatre instances du 26B restent refusées
(`N_INSTANCES` 4 permis pour un candidat seulement).

**Hypothèses (la séance les tranche)**
- **Le coût fixe des pas mixtes est du lancement par le processeur** (diagnostic § 1.3, non prouvé) : c'est ce que les
  instances supplémentaires et les graphes attaquent. Si c'était un calcul de la carte, ni l'un ni l'autre n'aiderait.
- **Quatre instances sous MPS** : jamais jouées ici (deux pour le 26B et les hybrides, trois pour le 4 bits le 20/11) ; le
  contrôle « M+C » de `servir.sh` exige un client MPS par instance.
- **Le cache à quatre instances est juste** (105 k jetons contre 95 k exigés, ≈ 0,1 Gio de marge dans ce calcul, extrapolé
  d'un trafic saturé) : un manque peut se voir en préemptions dans l'essai, en refus de démarrer (sous 32 768 jetons) ou en
  manque de mémoire à la capture ; chaque cas est écrit (place réelle relue dans `vllm.log`, préemptions dans l'essai, refus
  du service) et x4 reste un essai exploratoire.
- **Le démarrage** : ≈ 1 min par instance mesurée, l'une après l'autre, plus la capture de 51 tailles par morceaux au lieu
  de 19, et de 15 (MNS 96) ou 12 (MNS 72) graphes complets au lieu de 11 (4 s mesurées à 128) : ≈ 4 et 5 min comptées. Le
  coût mémoire et le temps à 512 sont extrapolés, pas mesurés.
- **Le processeur de l'hôte** : 3 ou 4 frontaux et cœurs moteurs (110 à 143 % par instance mesurés), plus le routeur et le
  générateur multi-processus : ≈ 6 à 8 cœurs occupés à quatre instances ; louer_vast.py exige au moins 16 vCPU effectifs
  (`cpu_cores_effective` de l'offre). Les sondes `cpu_modele_N` de l'essai le diront.

## 3. Le budget : ≈ 2,4 $ attendus, 5,80 $ au plus tout compris
Le tableau de la grille, à **1,60 $/h** (0,0267 $/min ; la dernière offre : 1,5933 $/h) ; minutes mesurées le 21/11
(ouverture 25,4 min comptée 26, témoin 22 min de service et d'essai, LFM2 à deux instances 14,6 à 16 min par service et
essai dont 12,3 à 13,5 min d'essai, LFM2 installé en fond en 3,3 min, copie et destruction ≈ 2 min comptées 5) ; « au
pire » entre crochets :

```
0. location, test de chaleur, image, poids du 26B, tête MTP, fusion, outils ............... [35] 26 min [0,93] 0,69 $
1. pilote automatique (1 min après l'ouverture) ......................................... [2] 1 min [0,05] 0,03 $
2. témoin d'ouverture : l2-26b-reference à 535 (service 11, essai 11) ................... [25] 22 min [0,67] 0,59 $
   LFM2 en fond (16 Go, conversion, recoupement, contrôle : 3,3 min pendant le témoin) ... [10] 0 min [0,27] 0 $
3. l2-lfm2-x3 à 963 (trois démarrages ≈ 4 min, essai ≈ 13 min mesuré, 36 au plus) ..... [40] 17 min [1,07] 0,45 $
   son rejeu s'il est ambigu (allongé : chauffe 600 s, fenêtre 225 s, vidage 600 s) ....... [42] 0 min [1,12] 0 $
4. l2-lfm2-x4 à 963, seulement si x3 n'a pas passé (quatre démarrages ≈ 5 min) ......... [41] 18 min [1,09] 0,48 $
   son rejeu s'il est ambigu (allongé) ................................................... [42] 0 min [1,12] 0 $
5. tableau et fermeture de l'atelier ...................................................... [5] 2 min [0,13] 0,05 $
6. archive, copie vérifiée par le Mac, destruction ...................................... [20] 5 min [0,53] 0,13 $
```
- **Attendu ≈ 1 h 31 ≈ 2,4 $** (x3 sature, x4 joué : le chemin le plus probable, le diagnostic donnant ≈ 1 chance sur 3
  au levier) ; **≈ 1 h 13 ≈ 1,9 $** si x3 passe ; au pire ≈ 4 h 22 ≈ 7,0 $ de travail prévu (ouverture lente, essais au
  plus long que le banc permet, deux rejeux), coupé par l'échéance de la location (≈ 155 min).
  Ce pire compte le vidage par défaut (600 s) ; des chemins plus longs restent possibles (vidage dimensionné jusqu'à
  1 200 s, rejeu après redémarrage du service, vidage du cache lent sur quatre instances) : ils ne changent pas la
  dépense, car chaque essai n'est admis que s'il finit avant la fermeture réelle, et le banc revérifie l'heure trois fois
  (`--fin-au-plus-tard`, relectures de Sol) : après le vidage du cache et l'état de départ, après les relevés et uvloop,
  et dans le générateur une fois ses travailleurs prêts (`charge.moteur_multi.arret_temps`) ; à chaque fois les phases
  restantes et la fin sont réservées (relevés après 40 s, analyse et export bornés à 120 s chacun, deux diagnostics 60 s, arrêt du générateur et résumé 60 s ; ces bornes seulement
  pour ces configurations : les grilles du 26B ne changent pas). Un refus écrit « observation interrompue (temps) ».
  Toutes les attentes du chemin sont bornées dans `charge/bornes_essai.py` (préparatifs, relevés, uvloop, démarrage des
  travailleurs, phases, attente finale du générateur 120 s, 30 s et 2 s par travailleur, relevés finaux, analyse, export,
  diagnostics, arrêt, résumé), et un **chien de garde** du banc tue le générateur à l'heure où il ne reste que l'après
  (≈ 7 min). **Au-dessus, une échéance dure tenue de l'extérieur** (huitième relecture de Sol) : le balayeur lance le
  banc avec l'heure de fermeture moins 1 min ; à l'heure, il tue le groupe du banc et celui du générateur (TERM puis KILL),
  vérifie leur disparition, et écrit lui-même la ligne. **Un essai coupé par l'heure est écrit interrompu par le balayeur,
  jamais compté ; dépense et journaux non touchés.** Un groupe qui survit arrête tout (plus aucun essai, plus aucun
  démarrage). La ligne d'essai est écrite AVANT l'arrêt du service ; cet arrêt (`servir.sh arreter`, dont le « quit » du
  démon MPS et `nvidia-smi`) est borné à 5 min, et coupé, il arrête la suite (la fermeture de l'atelier et la fin de la
  machine rendent la carte). Le but n'est pas que chaque résumé s'écrive : pas de dépense au-delà du plafond, pas de
  journaux perdus, pas de mesure fausse.
- **Le plafond mécanique** : `--plafond-seance 5.8` tout compris, `--sans-robots` (aucun robot, la réserve sans leurs
  1,50 $). Réserve ≈ 1,65 $ (trafic 0,05 $ sur une offre au trafic gratuit, disque arrêté 48 h 1,60 $) : **location ≤ 4,15 $**,
  soit la destruction au plus tard ≈ 155 min après la création à 1,61 $/h, l'atelier fermé 22 min avant (copie 10 min,
  destruction 2, incident 5, fermeture 5), vers 133 min. `--plafond 1.61` (prix réel, disque compris) et
  `--budget-min-min 150` : une offre qui paie moins de 150 min, par exemple au trafic payant (≈ 0,34 $ de réserve de plus),
  est refusée ; rien n'est loué plutôt qu'une location qui couperait x4.
- **Ce qui tient** (le test le vérifie) : le chemin attendu finit vers 86 min avant l'archive, x4 admis vers 66 min
  (il lui faut 46 min, il en reste ≈ 67). Dans le cas le plus lent (ouverture 35, pilote 2, témoin 25, attente de LFM2 10,
  x3 40), x4 n'est plus admissible à 112 min (46 min demandées, ≈ 21 restantes) : « non jouée (temps) », écrit.
  **L'admission compte jusqu'à la fermeture réelle** (`balayer.reste_avant_fermeture_s` : fin de séance moins
  les 5 min de fermeture ; relectures de Sol) avec **le plus long que le banc peut prendre** (`balayer.duree_essai_min` :
  chauffe au plus 300 s, fenêtre 150 s, vidage 600 s, 1 200 au plus selon les durées observées, et toutes les autres bornes
  du chemin plus 2 min de marge, sommées par `charge/bornes_essai.admission_s` (une seule source, sixième relecture de
  Sol), soit 35,7 min ; rejeu allongé 42 min ; + 10 min pour un service neuf, aussi quand un service arrêté doit être
  redémarré pour un rejeu, et le temps revérifié après ce démarrage) : un essai qui ne finirait pas n'est pas lancé, la
  configuration reste « non jouée (temps) » au bilan avec sa raison, et le script ferme l'atelier quand même. Avec un rejeu
  de x3, x4 est refusé par le temps, écrit. **Aucun témoin de clôture** (`cloture: aucune`), même sur une sortie « temps ».
- **Le dépôt** : le crédit sera d'environ 2 $ à la fin de la séance du plafond épinglé ; `--credit-min 5.8` fait refuser la
  location sous 5,80 $ (lu par l'API). **Il faut donc déposer au moins 3,80 $.** Le choix du dépôt fixe la vraie borne :
  - **3,80 $ tout juste** (crédit 5,80 $) : 5,80 $ est une borne absolue ; mais si la copie de l'archive ET sa récupération
    automatique échouent, le disque arrêté épuise vite ce qui reste de la réserve et Vast arrête l'instance d'elle-même :
    **les journaux sont à risque** (« ne jamais perdre les journaux ») ;
  - **5 $ conseillés** (crédit ≈ 7 $) : la dépense nominale reste 5,80 $ au plus, et dans le seul cas d'une copie et d'une
    récupération ratées, ≈ 1,2 $ de crédit en plus paient ≈ 1,5 jour de disque arrêté (≈ 0,8 $ par jour), le temps de
    récupérer l'archive à la main : **≈ 7 $ au pire extrême**, borné par le crédit.
- Projet : ≈ 359 $ après la séance en cours, **≈ 361,5 $ attendus après celle-ci, ≈ 365 $ au pire nominal** (le plafond
  entier), ≈ 366 $ dans le cas extrême ci-dessus.

**Ce qui n'est pas acheté, dit honnêtement** :
- **Le plafond de LFM2** : un seul débit, 963 ; un tenu ne dit pas jusqu'où il monte, un saturé ne dit pas s'il tient 837.
  Chaque essai de plus coûte ≈ 0,45 $.
- **Les deux leviers séparés** : x3 change à la fois le nombre d'instances, les graphes et le MNS ; un tenu ne dit pas
  lequel a compté. La décomposition (x2 avec graphes 512, x3 sans) coûte ≈ 0,45 $ par bras.
- **Les graphes à 1 024** (98 % des pas couverts au lieu de 82 %) : refusés à quatre instances par la place ; à trois, ils
  tiendraient (non joués, + 0,45 $).
- **La qualité** : aucune ; LFM2 brut n'a jamais été mesuré sur le banc (diagnostic § 3).

## 4. La fin de la machine
Inchangée (`pod/page-depense-porte0-epinglage.md` § 4 bis) : destruction après la preuve de la copie vérifiée (archive en
flux parallèles), pas de `FIN_ARRET_CONSERVE` ; sans preuve, l'arrêt sans destruction, puis la récupération automatique
bornée par la garde du Mac (5 min après l'arrêt constaté, un essai de `pod/recuperer-cloture.sh`, 45 min au plus, dans la
réserve). Le script ferme l'atelier dès que chaque configuration est close (`seance/atelier/FERMER`), au lieu de 30 min
d'attente sans commande (≈ 0,8 $).

**L'engagement résiduel** : les 1,60 $ de la réserve du disque paient SOIT 48 h de disque arrêté, SOIT la récupération
automatique (≤ 45 min de machine allumée, ≈ 1,2 $) puis le disque restant. Au pire (location à 4,15 $, copie ratée,
récupération ratée), il reste ≈ 0,4 $ de réserve, et le crédit au-delà du plafond (≈ 1,2 $ avec le dépôt de 5 $, ≈ 0 $
avec 3,80 $) : **le plafond de 5,80 $ ne borne plus alors la dépense, le crédit prépayé est la seule borne** ; Vast arrête l'instance d'elle-même, la dépense ne dépasse pas
le crédit, mais les journaux sont à risque. La récupération à la main se fait dans ce délai (l'ALERTE de la garde du Mac le
dit, avec le coût par jour), ou Amir recharge. **Risque résiduel préexistant, accepté par l'orchestrateur** comme sur les
pages précédentes (plafond épinglé, porte 0 + épinglage) : aucun code de cette séance ne le change. Avec le crédit actuel
(≈ 12,9 $ relevé par l'orchestrateur le 21/11 au soir), le disque arrêté (≈ 0,8 $ par jour) tient bien plus longtemps :
≈ 8 jours au-delà du plafond de 5,80 $, le temps large de récupérer l'archive à la main.

## 5. Ce qui saute, sans arrêter la séance
- **LFM2 indisponible** (téléchargement, dépôt non conforme, conversion ou contrôle ratés) : x3 et x4 refusés, le témoin
  seul est joué, la séance ferme (≈ 1,3 $ perdus).
- **Un service qui ne démarre pas** (place réelle, MPS, graphes, manque de mémoire à la capture, contrôle du texte) : la
  configuration est refusée ; x4 est alors jouée (la question reste ouverte, `si_echoue_decide`) ; un refus de x4 aussi :
  « non joué, service refusé » au bilan.
- **Le témoin** refusé au service : les candidats sont joués, mais sans témoin du 26B dans la séance la référence du
  20/11 sert ; un témoin joué mais jamais tenu : aucun échec prononcé (`indecis_temoin`).
- **Un essai ambigu** : rejoué une fois au même débit, puis la configuration s'arrête, indécise.
- **Le temps** : un essai qui ne finirait pas avant la fermeture réelle n'est pas lancé (« temps » et sa raison au bilan) ;
  tableau, bilan et fermeture suivent.
- Ni qualité (aucun robot), ni SGLang, ni 4 bits, ni A/B/B/A (`X30_ABAB_MAX=0`).

## 6. Les commandes exactes (orchestrateur, sur le Mac, zsh ou bash)
```
python3 pod/louer_vast.py --seance x30 --plafond-seance 5.8 --plafond 1.61 --budget-min-min 150 --credit-min 5.8 --sans-robots --exclure-machines 154066 --nom lfm2-instances-$(date +%Y%m%d-%H%M)
# elle imprime « vast <id> root@<ip> <port> », la réserve, le crédit lu, « … min de location au plus » (≥ 150), « --location <fichier> »
VARS_EN_PLUS="CANDIDATS=lfm2-8b-a1b SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 X30_ABAB_MAX=0 AUTO_SCRIPT=pod/atelier/lfm2-instances.sh AUTO_APRES_MIN=1" \
  bash pod/x30-26b-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
L=<fichier> ; sm() { bash pod/atelier/sur-machine.sh --location "$L" "$@"; }   # une fonction : zsh ne découpe pas « $SM »
sm -- 'bash pod/atelier/lfm2-instances.sh'         # témoin, LFM2 x3, x4 si besoin, tableau, puis la fermeture
sm --attendre 30 -- '$VTAU/bin/python pod/atelier/balayer.py etat'
sm --fin seance/seance.log                          # « lfm2 instances : … », « PORTE 0 : … »
```
Le pilote automatique (Mac muet 1 min après l'ouverture) lance la même commande (`AUTO_SCRIPT`) ; une seconde commande
pendant qu'il tourne ne relance rien (le verrou de la carte). Le verdict : `seance/atelier/bilan-lfm2-instances.txt` (une
ligne par configuration, jouée ou non ; aussi dans `seance.log`, « lfm2 instances : BILAN ») et `seance/resume.txt`
(partie « PORTE 0 ») ; la place réelle de chaque instance dans
`seance/atelier/services/<config>-*/service.json` (`place_reelle`), les pas sans graphe dans les `vllm.log`.

## 7. Avant de louer
- La suite complète verte (`charge/tests/test_*.py`) et la répétition à sec de l'atelier (`/bin/bash pod/x30-26b-a-sec.sh`).
  Aucune répétition à sec dédiée : le faux vLLM du Mac ne rend ni les graphes, ni MPS, ni LFM2 ; ce qui est neuf (4
  instances, place, `decisif`, `si_echoue`, script) est couvert par `charge/tests/test_lfm2_instances.py`, dont un
  balayage simulé de la vraie grille dans les trois cas (x3 passe, x3 sature, essai ambigu).
- La relecture de Sol (`banc/relecture-lfm2-instances-sol-21-11.md` et les suivantes).
- **Le code commité et fusionné dans master avant de louer** : le lancement réel envoie `git archive HEAD`
  (`pod/essai-h100-mac.sh` l. 199), pas l'arbre de travail ; vérifier que `HEAD` contient `pod/atelier/lfm2-instances.sh`,
  la grille et `charge/porte0_close.py` à jour (`git ls-tree -r HEAD --name-only | grep lfm2`).
- Le dépôt d'Amir chez Vast (≥ 3,80 $, 5 $ conseillés) et son oui écrit.

## Neuvième relecture de Sol : décision de l'orchestrateur (21/11, soir)
- **B3 bis corrigé** : `pids_carte` rend le code 2 quand `nvidia-smi` échoue ou dépasse son délai ; `arreter_producteurs` le lit comme « producteurs non vérifiables », donc DESTRUCTION INTERDITE (arrêt avec le disque gardé), jamais comme « aucun producteur ». Test dans `charge/tests/test_lfm2_instances.py`.
- **B2 bis écarté** : des conversations non finies dans la fenêtre avec un générateur sorti normalement (code 0), c'est la saturation elle-même. C'est la règle qui a jugé tous les plafonds du 26B ; la compter « interrompue » rendrait la porte incapable d'échouer. Une sortie anormale du générateur reste « interrompue » (B2, huitième relecture).
- **La course restante** (banc mort entre le lancement du générateur et l'écriture de son groupe) : non bloquante selon Sol, laissée ouverte et notée.
