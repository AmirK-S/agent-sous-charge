# Page de dépense : DAgger ciblé de LFM2 avec le 31B, puis son retest (24/11)

> Préparée le 24/11/2026 vers 10 h par une session de travail, **rien n'est loué**, rien n'est fusionné dans master (aucun code
> LFM2 avant la fin de la v10 du 26B). Recette et règle de lecture, écrites avant tout résultat : `banc/dagger-lfm2-24-11.md`.
> **Deux locations, une porte gratuite entre elles** : **A, la collecte ≈ 1,3 $ attendus, 7,7 $ au plus** ; **B, le SFT et le
> retest ≈ 4,6 $ attendus, 8,0 $ au plus** (seulement si la porte du § 3.4 de la recette passe). **Ensemble ≈ 5,9 $ attendus,
> 15,7 $ au plafond mécanique.** Cartes chez Vast (H100, machine 154060 à 1,46 $/h quand elle est libre), robots chez OpenRouter
> (recharge automatique, limite propre de la clé à relire avant chaque location).

**La question à Amir, en une phrase** (si l'orchestrateur la pose) : tu valides environ 6 $ (16 $ au plus, en deux locations)
pour corriger les décisions fausses de LFM2 avec le 31B comme professeur sur les états où LFM2 se trompe, puis remesurer LFM2
contre le 26B distillé sur les mêmes 360 passages ?

**Accord existant** : le oui du 23/11 vers 15 h 35 (« ensuite, on fait direct l'entrainement ou whatever it takes for the LFM2 to
work? », CLAUDE.md : « ensuite le chantier LFM2 (contrôle des actions, DAgger) »), la branche B du plan du 22/11 (enveloppe 8 à
12 $), et la règle des petites dépenses (une location prête de 10 $ au plus, sans dépôt : la lancer). Chacune des deux
locations est sous 10 $ au plafond. Rien ne se loue avant les conditions du § 8.

## 1. Ce qu'on achète
| Location | Ce qu'elle fait | Ce qu'elle tranche |
|---|---|---|
| **A, collecte** | LFM2 époque 5 joue 176 passages de 22 tâches ciblées (graines neuves) ; au plus 352 reprises par le 31B depuis ses états, préfixe rejoué et vérifié, robot qui continue, correcteur | le professeur fournit-il assez de corrections sûres (≥ 150 dans ≥ 12 lots) ? |
| Mac, 0 $ | porte de chaque lot du 31B (correcteur, rejeu, audit, règlement, règles), corpus v4d = v3 + DAgger, sa porte, empreinte épinglée par un commit, Sol | les données d'entraînement, sans un mot écrit par Claude |
| **B, SFT et retest** | la location 3 à l'identique sur le corpus v4d : LoRA 5 époques depuis LFM2 brut, fusion, qualité au calme de la 5e époque sur les 360 passages | LFM2 DAgger devient-il non inférieur au 26B distillé (règle du § 4.2 de la recette) ? |

## 2. La règle de lecture
Écrite avant tout résultat : `banc/dagger-lfm2-24-11.md` § 3 (portes) et § 4 (règle du retest, fautes ciblées, prédictions).
En bref : candidat unique, l'époque 5 d'un plan entier ; porte de 310 au correcteur ; non inférieur au 26B distillé si la borne
basse unilatérale à 95 % de la différence appariée des « propres » dépasse −5 points (≈ 311 propres sur 360) ; DAgger efficace
sur sa cible s'il reste au plus 25 décisions fausses (37 à l'époque 5).

## 3. Le coût de A, recalculé depuis le réalisé
Sources : location 3 (`sft-lfm2-v3-20261122-2204.finale`, facturation → LFM2 brut prêt 9,6 min ; calme de 360 avec son service
7,4 min ; fermeture → destruction vérifiée 1,5 min ; robots 0,149 $ pour 360 conversations) ; distillation du 17/11
(`distillation-26b-20261117-0057/seance.log` : 31B et tête MTP téléchargés en 18 min 29 s, 62 Go ; service prêt en 4 min 32 s ;
3 400 conversations du 31B en 20 min 28 s à 64 à la fois, soit 166 par minute ; 360 en 5 min à 16 à la fois).

| Phase | Mesuré ailleurs | Attendu | Au pire (borne) |
|---|---|---|---|
| Facturation → LFM2 brut prêt (chaleur, envois, ouverture sans le 26B) | 9,6 min | 10 | 45 |
| Le 31B se télécharge **en fond dès le début** du script | 18,5 min pour 62 Go | (en parallèle) | 45 (borne `DAGGER_TELECHARGEMENT_MAX_MIN`) |
| Adaptateur revérifié, fusion de l'époque 5 | 10 s | 0,5 | 30 |
| Service de LFM2, MCP dédié, calme de l'élève (176 à 16 à la fois) | 7,4 min pour 360 | 5 | 10 + 20 ; rejoué une fois : + 20 |
| Points de reprise, arrêt de LFM2 | | 1 | 5 |
| Attente de la fin du téléchargement | | ≈ 11 (le téléchargement finit vers la 29e minute) | (borne ci-dessus) |
| Service du 31B (outils figés, FP8, MTP 3) | 4,5 min | 5 | 20 |
| Reprises par le 31B (≤ 352, 32 à la fois ; préfixe rejoué à 0,3 s par appel d'outil) | 166 conversations entières par minute à 64 | 6 | 30 |
| Arrêt du 31B, porte sur la machine, bilan | | 2 | 10 |
| Fermeture → destruction vérifiée | 1,5 min | 2 | 17 (réservés hors de l'atelier) |
| **Total** | | **≈ 43 min, compté 45** | |

- **Carte** : 45 min à 1,46 $/h = **1,10 $** (1,31 $ à 1,75 $/h) ; disque et trafic ≈ 2 % de plus.
- **Robots** : l'élève 176 × 0,00041 $ ≈ 0,07 $ ; le professeur, au plus 352 conversations dont le robot a déjà la moitié de
  l'historique, ≈ 0,10 à 0,15 $ ; **≈ 0,2 $** (le registre réserve 0,0006 $ par conversation : 0,32 $ pour 528).
- **Attendu ≈ 1,3 $** (≈ 1,5 $ à 1,75 $/h).

## 4. La RAM de l'hôte : 64 Go suffisent, et pourquoi
Aujourd'hui `louer_vast.py --seance x30` exige 245 Go à l'offre et `pod/x30-26b.sh` refuse sous **500 Gio** de mémoire du
conteneur (« machine non conforme »). Ces deux chiffres viennent d'**une seule chose : le cache KV du 26B sur l'hôte**
(`HOTE_GIO=400`, connecteur simple, mémoire épinglée ; `pod/marches-commun.sh`, place de l'hôte). Cette séance ne sert **jamais
le 26B** (`SFT_SANS_26B=1`) ni aucun cache sur l'hôte : LFM2 a `HOTE_GIO_TOTAL=0` (`configs/qualite-lfm2-sft.env`), et le 31B
est servi comme à la distillation du 17/11, `HOTE_31=0`, sans `--kv-offloading`. Ce que la séance demande vraiment à l'hôte :

| Processus | Mémoire de l'hôte | Pourquoi |
|---|---|---|
| vLLM du 31B (serveur, moteur, compilation) | ≈ 10 à 20 Go résidents | les poids vont sur la carte ; les safetensors sont lus par projection mémoire (cache de pages, récupérable) |
| vLLM de LFM2 (une instance) | ≈ 5 à 10 Go | idem, 16,6 Go de poids lus de même |
| Fusion de l'époque 5 (`distiller_26b.fusionner`) | un fichier de poids à la fois, ≤ 5 Go, plus l'adaptateur (46 Mo) | `load_file` fichier par fichier, liens durs pour les fichiers sans cible |
| Moteur du calme et des reprises, robots, serveur MCP, deux processus du correcteur | ≈ 3 à 5 Go | mesuré nulle part, ordre de grandeur des processus Python du banc |
| **Total au pire, deux services jamais en même temps** | **≈ 30 Go** | |

- **Exigé : 64 Go de mémoire du conteneur**, deux fois le total au pire estimé ; c'est aussi le filtre de base de
  `louer_vast.py`. C'est une **hypothèse argumentée, pas une mesure** (Sol, passe 1) : rien de ce que la séance fait n'a besoin
  des 245 ou 500 Go, qui ne servaient que le cache du 26B sur l'hôte ; une H100 avec 64 à 245 Go **devrait suffire**, ce qui
  ouvre bien plus que les deux H100 japonaises de 245 Go et plus. La séance relève la mémoire du conteneur et `/dev/shm` toutes
  les 10 s (`atelier/dagger/memoire.jsonl`, copié) : la location B se louera sur le pic **mesuré** à la location A, avec une
  marge de 50 %.
- **Mis en œuvre** (défaut inchangé pour toutes les autres séances) : `pod/x30-26b.sh` prend `HOTE_REQUIS=0`, permis seulement
  avec `SFT_SANS_26B=1` (sinon arrêt avant toute dépense) ; l'exigence devient alors « mémoire du conteneur ≥
  `MEMOIRE_MIN_SANS_HOTE_GIO` » (64 par défaut), lue et écrite au journal avec la place de `/dev/shm`, et `/dev/shm` doit avoir
  au moins 2 Gio libres (`louer_vast.py` peut retenter la création sans `--shm-size`, `/dev/shm` resterait à 64 Mio). Le lanceur pose
  `HOTE_REQUIS=0` ; la location passe `--ram-min-gio 64` et `--shm-gio 32` (au lieu de 440 : sans cache sur l'hôte, `/dev/shm`
  ne sert qu'aux échanges entre processus de vLLM sur une seule carte).
- **Ce qui n'est pas mesuré** : la mémoire résidente réelle (aucune séance n'a relevé la mémoire de l'hôte : `collecte/cgroup.jsonl`
  ne garde que le processeur). Si une phase manque de mémoire, le noyau tue le processus : la phase échoue, est écrite, la séance
  ferme ; rien ne coûte au-delà du plafond.
- **Ce que la RAM débloque, relu le 24/11 à 10 h 50** (`louer_vast.py --chercher-seulement`, filtres de la page, rien loué) :
  aucune H100 sous 1,80 $/h ne passe aujourd'hui **les autres** filtres (la moins chère, 1,84 $/h à Washington, est écartée pour
  572 Mbit/s, une fiabilité de 0,89 et 149 Go de disque) ; les deux offres conformes sont à 4,89 et 4,93 $/h (République
  tchèque, 106 Go de RAM). Baisser la RAM exigée ne suffit donc pas à trouver une machine ce matin : c'est le prix qui manque.
  La page garde le plafond de 1,80 $/h ; la location attend une offre conforme (comme la relance de la v10).
- **Disque** : 180 Go comme toujours. Image et venvs, LFM2 brut 16,7 Go, sa fusion 16,7 Go, le 31B 62 Go, sa tête MTP : la
  distillation du 17/11 avait 141 Go libres près des poids avec le même disque ; il en reste ≈ 40 Go.

## 5. Le plafond mécanique de A
Ce plafond tient sous les hypothèses de `pod/louer_vast.py` (disque arrêté au plus 48 h, trafic au plus celui estimé, registre
des robots plafonné, destruction ou arrêt effectifs). L'orchestrateur suit la séance jusqu'à la destruction vérifiée.
- `--plafond-seance 7.7` tout compris. Réserve de `louer_vast.py --seance x30` ≈ 3,15 $ (trafic 0,05, disque arrêté 48 h 1,60,
  robots 1,50 forfaitaires ; ceux de la séance sont plafonnés plus bas, 0,90 $) : **location ≤ 4,55 $**, soit 187 min à
  1,46 $/h, 156 à 1,75, 152 à 1,80.
- `--plafond 1.80` et `--budget-min-min 150` : la location doit financer 150 min au prix réel. Le chemin attendu prend 45 min ;
  chaque phase est bornée et ne part que si l'atelier a encore devant lui sa borne entière, sa fermeture et une marge
  (`tient_min`, comme LFM2 gardé) : un professeur refusé faute de temps est écrit, la séance ferme proprement, la collecte de
  l'élève est gardée.
- `--credit-min 6.2` (4,55 $ de location, 1,65 $ de disque et de trafic chez Vast).
- `ROBOTS_PLAFOND_USD=0.90` pour la séance (registre `charge.budget_robots`, guetteur) : 528 conversations estimées 0,32 $ au
  registre ; un rejeu du calme de l'élève tient encore.
- **Au pire nominal** : 4,55 $ de location et 0,90 $ de robots, ≈ **5,45 $** ; **7,7 $** si en plus la copie finale échoue et que
  le disque reste arrêté 48 h.

## 6. Le coût et le plafond de B (la location 3 à l'identique, sur le v4d)
Source : la page de la location 3 (`pod/page-depense-sft-lfm2-v3.md` § 3) et son réalisé (4,03 $ de carte pour 166 min, 5,69 s par
pas, 293 pas par époque, 0,149 $ de robots par qualité).
- **Le corpus** : 4 827 séquences du v3 plus ≈ 300 à 450 séquences DAgger (≈ 250 conversations acceptées, cibles d'après la
  coupure seulement) : **+ 6 à 9 %**, soit 1 550 à 1 600 pas pour 5 époques, **147 à 152 min** d'entraînement.
- **Une seule qualité** (l'époque 5 : `SFT_QUALITE_EPOQUES="5"`), pas de vitesse (`SFT_SANS_VITESSE=1`), pas de LFM2 brut.
- Attendu : 10 (ouverture) + 1,5 (chargement) + 150 (SFT) + 0,5 (fusion) + 6,2 (qualité) + 3 (fermeture) ≈ **171 min** :
  **4,16 $ à 1,46 $/h**, ≈ 0,08 $ de disque et de trafic, **0,16 $ de robots** : **≈ 4,4 à 4,6 $**.
- Bornes : `SFT_DUREE_MIN=200` (25 % au-dessus de la projection) ; `SFT_QUALITE_RESERVE_MIN=20`, soit 35 min gardées après
  l'entraînement pour une qualité ; `--budget-min-min 270` (11 + 5 + 200 + 35 + 17 = 268) ; `--plafond-seance 8.0` (location ≤
  4,85 $ à 1,80 $/h et réserve 3,15 $) ; `--credit-min 6.5`. Au pire nominal ≈ 6,35 $ ; 8,0 $ avec le disque arrêté 48 h.
- **B ne se loue qu'après** : la porte du § 3.4 de la recette passée sur le Mac, le corpus v4d construit, sa porte verte, son
  sha256 épinglé dans `charge.sft_lfm2.CORPUS["v4d"]` par un commit (aujourd'hui `None` : `sft-lfm2-mac.sh` et la machine
  refusent), la répétition à sec de la location 3 rejouée sur ce corpus (`A_SEC_SFT_L3=1` avec `SFT_CORPUS=v4d`), Sol
  « louable » sur ce commit.

## 7. Projet, et la relecture du retest
La relecture du retest (lecteur Sonnet par lot de 30, contradicteur Opus, ≈ 24 agents comme le 23/11) se paie en **jetons
Claude d'Amir**, pas en dollars : elle n'est pas dans les sommes de cette page. Les robots et les cartes, si.

≈ 392,1 $ au 23/11 au soir (REPRISE : robots du 23/11 corrigés à 11,08 $), avant la relance de la v10 (≈ 12,6 $ attendus,
42 $ au plus) : **+ 5,9 $ attendus** pour A et B (≈ 410,6 $ si la relance de la v10 coûte ce qu'elle prévoit), **+ 15,7 $ au
plafond**.

## 8. Avant de louer A
1. La v10 du 26B finie ; cette branche relue par Sol (« louable »), puis fusionnée dans master (le lancement envoie
   `git archive HEAD`).
2. `bash pod/dagger-lfm2-mac.sh --verifier` vert sur le code fusionné ; répétition à sec verte sur ce code
   (`/bin/bash pod/dagger-lfm2-a-sec.sh`).
3. Le crédit Vast relu (≥ 6,2 $ après la v10 ; dernier relevé 31,82 $ le 23/11 au soir, avant la relance de la v10) ; la limite
   propre de la clé OpenRouter « test de charge » relue (≥ 1 $ de reste).

## 9. Les commandes exactes de A (orchestrateur, sur le Mac, depuis master après la fusion)
```
bash pod/dagger-lfm2-mac.sh --verifier       # adaptateur, règlement, passages, dépôt commis ; rien n'est lancé
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --plafond-seance 7.7 --plafond 1.80 --budget-min-min 150 --credit-min 6.2 --ram-min-gio 64 --shm-gio 32 --exclure-machines 154066 --nom dagger-lfm2-$(date +%Y%m%d-%H%M)
VAST_RACINE=https://cloud.vast.ai bash pod/dagger-lfm2-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json &
L=~/.cache/agent-sous-charge/seances/<nom>-machine.json ; sm() { bash pod/atelier/sur-machine.sh --location "$L" "$@"; }
sm --fin seance/seance.log      # « sans hôte (HOTE_REQUIS=0) », « adaptateur de l'époque 5 vérifié », « calme de l'élève », « reprises », « 31B servi », « porte », « fermeture »
```
Après la copie, sur le Mac (0 $), avec `D=~/.cache/agent-sous-charge/seances/<nom>.finale/seance/atelier/dagger` :
```
T=~/.cache/agent-sous-charge/venv-tau/bin/python
$T -m charge.dagger_lfm2 porte --textes $D/professeur/textes.jsonl --reprises $D/reprises.json --journal $D/professeur/journal.jsonl --eleve $D/eleve/textes.jsonl --n 176 --json $D/porte-mac.json
V=~/.cache/agent-sous-charge; PYTHONPATH=$V/src/vllm $V/venv-vllm-cpu/bin/python -m outils.corpus_lfm2_dagger construire --textes $D/professeur/textes.jsonl --journal $D/professeur/journal.jsonl --reprises $D/reprises.json --eleve $D/eleve/textes.jsonl
PYTHONPATH=$V/src/vllm $V/venv-vllm-cpu/bin/python -m outils.corpus_lfm2_dagger porte     # 17 contrôles ; puis épingler le sha256 du v4d (commit), Sol
```
La première porte fait foi (provenance et reprises recalculées exigées) ; la construction la rejoue, la porte du corpus aussi.

## 10. Les commandes de B (après le § 6, sur le Mac)
```
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --plafond-seance 8.0 --plafond 1.80 --budget-min-min 270 --credit-min 6.5 --ram-min-gio 64 --shm-gio 32 --exclure-machines 154066 --nom sft-lfm2-v4d-$(date +%Y%m%d-%H%M)
SFT_SANS_CONTROLE=1 SFT_SANS_SUFFIX=1 SFT_CORPUS=v4d SFT_EPOQUES=5 SFT_QUALITE_EPOQUES="5" SFT_QUALITE_BRUT=0 SFT_SANS_26B=1 SFT_SANS_VITESSE=1 SFT_DUREE_MIN=200 SFT_QUALITE_RESERVE_MIN=20 HOTE_REQUIS=0 VAST_RACINE=https://cloud.vast.ai bash pod/sft-lfm2-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
```
`HOTE_REQUIS=0` atteint la machine par les réglages du lanceur de la location 3 (`pod/sft-lfm2-mac.sh`, 24/11 : seulement avec
`SFT_SANS_26B=1`) ; à prouver par la répétition à sec de B sur le vrai v4d (§ 11). Puis, sur le Mac : les lots de relecture (`charge.lfm2_gardee lots`), le workflow de
relecture de la location 3, et `charge.lfm2_gardee juger` sans contrôle attendu, écrit dans `mesures/dagger-lfm2-<date>.md`.

## 11. Ce qui reste ouvert
- B : la répétition à sec sur le vrai v4d (impossible avant A), la relecture de Sol sur le commit qui épingle le v4d, la RAM
  de B fixée sur le pic mesuré à A.
- La mémoire résidente réelle de l'hôte n'a jamais été relevée avant A (§ 4).

## 12. Vérifications (24/11)
- **Suite complète** `charge/tests` (60 modules, `venv-tau`) sur `1cf3a82` : **1 209 tests, OK** (2 sautés), 843 s. Dont la garde
  de la v10 : `outils/corpus_lfm2.py`, `charge/x30.py`, `charge/routeur.py` identiques à master.
- **Tests du corpus v4d** avec le tokenizer de LFM2 et la source de vLLM (`venv-vllm-cpu` + banc) : 7/7, dont le rendu de dix
  vraies conversations du 31B coupées au deuxième message du client (aucune cible avant la coupure, contexte hors perte,
  séquences du v1 redonnées avec `debut_cibles=None`).
- **Répétition à sec de A** (`/bin/bash pod/dagger-lfm2-a-sec.sh`) sur `1cf3a82` : **28/28**
  (`~/.cache/agent-sous-charge/a-sec-x30/20261124-104353`) : refus du Mac (autre époque, autres poids, autre règlement,
  `VARS_EN_PLUS` hors à sec, `HOTE_REQUIS=0` sans `SFT_SANS_26B=1`), machine de 128 Gio acceptée sans hôte, pilote
  automatique, vrai adaptateur et vrai règlement envoyés et revérifiés, fusion, élève servi (analyseur `lfm2`), MCP maxi sondé,
  6 premiers passages de l'élève, reprises écrites, **préfixes rejoués identiques sur le vrai serveur MCP** (appels d'outils
  compris), 31B servi après l'arrêt de LFM2 (outils figés, FP8, MTP), une ligne par reprise, contrôles 0 0 prouvés,
  **provenance par les empreintes des réponses**, porte sur la machine, archive finale, fin par la machine, destruction.
- `bash pod/dagger-lfm2-mac.sh --verifier` sur `1cf3a82` (dépôt commis) : « VÉRIFIÉ ».
- **Sol** : « louable » à la troisième passe (`banc/relecture-sol-dagger-lfm2-24-11.md`).

## 13. Amendement du 26/11 : A et B en location interruptible (enchère)
Écrit le 26/11 par une session de travail, **rien n'est loué**. Le mécanisme, la documentation de Vast et la règle de coupure
sont ceux de `pod/page-depense-lfm2-gardee.md` § 10 (mêmes outils : `louer_vast.py --interruptible`, garde du Mac en mode
enchère, `pod/reprise-enchere.sh` au démarrage du conteneur, une relance au plus, la phase coupée rejouée depuis son début,
jamais comptée si elle n'est pas finie d'un seul tenant ; le disque arrêté 48 h compté au double du tarif). **La recette, les
portes et la règle de lecture ne changent pas.** Chiffres au tarif relu le 26/11 sur la machine 149805 (enchère 0,80 $/h
relevable à 1,00 $/h ; disque 0,664 $/Go/mois ; trafic 0,0378 $/Go dans chaque sens) :

| | A, collecte | B, SFT et retest |
|---|---|---|
| Disque | 150 Go (31B 62 Go, LFM2 et sa fusion 34 Go, marge) | 100 Go |
| Descendant au pire | 115 Go (31B, LFM2, image si facturée) | 55 Go |
| Prix budget (enchère max + disque) | 1,138 $/h | 1,092 $/h |
| Trafic au pire | 5,48 $ | 3,21 $ |
| Disque arrêté 48 h, au double | 13,28 $ | 8,85 $ |
| Réserve (avec les robots, 1,50 $) | 20,31 $ | 13,61 $ |
| Location minimale (`--budget-min-min`) | 210 min, 3,98 $ | 330 min, 6,01 $ |
| `--plafond-seance` nécessaire | **24,3 $ : au-delà du plafond de l'atelier (20 $), refusé** | **19,7 $** |
| Attendu | ≈ 4 à 5 $ (carte 0,7 $, trafic 3 à 4,2 $) | ≈ 3,4 à 4,5 $ |

- **Sur cet hôte, A ne peut pas se louer** (le disque de 150 Go et le 31B à télécharger) ; **B tient à 19,7 $ au plus pour
  ≈ 4 $ attendus : déconseillé**. Les deux attendent un hôte en enchère au disque et au trafic bon marché (aux tarifs de
  l'hôte japonais, les réserves tomberaient sous 3 $) ; chaque plafond au-delà de ≈ 10 $ demande un oui d'Amir.
- **Avant de louer A ou B en enchère, à faire** : la répétition à sec du DAgger avec une coupure (celle de LFM2 gardé en a
  trois : `gc`, `gl`, `gd`) ; pour B, vérifier ce que devient l'entraînement coupé (non vérifié que `pod/sft_lfm2.py` reprenne
  au milieu d'une époque ; sinon la règle est : relance une fois, l'entraînement repart de zéro si les gardes de temps
  `SFT_DUREE_MIN` et `SFT_QUALITE_RESERVE_MIN` le permettent, sinon fermeture propre, location « invalide »).
- Commandes : celles des § 9 et 10, avec en plus `--interruptible --enchere 0.80 --enchere-max 1.00 --disque <disque>
  --volume-descendant-go <descendant> --trafic-pire-max <trafic + 0,1> --plafond-seance <plafond> --budget-min-min <minutes>
  --credit-min <location + trafic + disque arrêté>`, toujours avec `--chercher-seulement` d'abord.

## 14. Amendement du 27/11 : A à prix fixe sur l'hôte de Washington 159116 (remplace les lignes de location des § 5 et 9 pour A)
Oui d'Amir le 27/11 vers 9 h 30 : « Oui, prépare-le », à la question chiffrée « Je prépare le DAgger de LFM2 (environ 7,5 $,
30 $ au pire) ? », posée avec le plan écrit (préparer, Sol, à sec, puis louer A, la porte du Mac, puis B). L'accord porte
donc sur la dépense chiffrée, dans le cadre de ses ordres permanents (« ok go, lance dès que c'est prêt » du 26/11 pour LFM2
avant la v10 ; « pas de raison que t'attendes mon go » du 22/11) ; A et B restent sous les 7,5 $ et 30 $ annoncés. L'ordre d'Amir du 26/11 (LFM2 avant la v10, sur une machine bon marché ; la v10 attend une H100 japonaise)
remplace la condition 1 du § 8 (« la v10 du 26B finie »). **La recette, les portes, la règle de lecture et la télémétrie ne
changent pas** ; location à prix fixe (pas d'enchère : le § 13 ne s'applique pas).

- **L'hôte**, relu sans louer le 27/11 à 9 h 32 : offre 62573045, **machine 159116**, Washington (même centre que la machine
  158166 de LFM2 gardé, mêmes tarifs), vérifiée, offre jusqu'au 30/11 17 h ; **1,772 $/h** avec 140 Go de disque
  (1,736 $/h de carte, 0,20 $/Go/mois de disque), 64 vCPU, 126 Go de RAM, **142,75 Go de disque libre**, **579 Mbit/s**,
  **fiabilité 0,963**, trafic 0,0026 $/Go descendant. Les seules H100 conformes ce matin : Tchéquie à 2,33 $/h (au-dessus du
  plafond horaire de 2,00 $/h de l'atelier, trafic dix fois plus cher) et 3,6 à 4,3 $/h.
- **Le disque : 140 Go au lieu de 150** (l'offre n'en a que 142,75). Budget en octets : le 31B à la révision épinglée
  **58,28 Gio** et sa tête MTP **0,90 Gio** (API de Hugging Face, somme des fichiers, relue le 27/11) ; la fusion de LFM2
  ≈ 15,6 Gio (16,7 Go) ; LFM2 brut ≈ 15,6 Gio. Les venvs de llm-compressor et de SGLang **ne sont pas installés** dans
  cette séance (`pod/dagger-lfm2-mac.sh` pose `SANS_VENV_LC=1` et `SANS_SGLANG=1`, relevé de Sol). L'archive finale de LFM2
  gardé pesait 24 Mo, celle de la location 3 298 Mo. Mesuré le 26/11 sur ce centre : 79 Gio libres dans `/workspace` pour
  80 Go demandés (l'image n'y compte pas), à transposer sans preuve à 140 Go : d'où les gardes.
- **Les gardes de disque** (27/11, `pod/atelier/dagger-lfm2.sh`, après les passes 1 et 2 de Sol sur ce §) :
  1. au démarrage de la collecte, avant de lancer le téléchargement du 31B, le libre de `/workspace` est lu et écrit au
     journal ; le 31B ne se télécharge que s'il reste **60 Gio pour lui et sa tête, 16 Gio pour LFM2 brut s'il n'est pas encore
     marqué installé, 16 Gio pour la fusion si sa marque n'est pas posée, et 15 Gio de réserve** (journaux, caches de vLLM,
     fermeture, archive), soit 91 à 107 Gio. Sinon le téléchargement est refusé d'emblée et écrit (`etapes/poids-31b.echec`) ;
     l'élève est collecté si la place le permet, puis la séance ferme (le professeur n'est jamais servi) ;
  2. après le téléchargement et la fusion, **avant de servir le 31B**, le libre est relu : sous 15 Gio, arrêt (élève et
     `reprises.json` gardés) ;
  3. à tout arrêt, si le disque a moins de 2 Gio libres, les poids du 31B (reproductibles) sont effacés **avant** d'écrire le
     bilan et `FERMER` ; à l'archive, `charge/pod/fin_machine.sh` efface en plus les poids téléchargés du 31B quand la place
     manque (il ne le faisait que pour le 26B ; la fusion de LFM2 n'y est pas touchée, passe 3 de Sol).
  Le libre est aussi relevé toutes les 10 s avec la mémoire (`atelier/dagger/memoire.jsonl`, champ `disque_libre_octets`) :
  c'est de la télémétrie, pas une protection ; B se dimensionnera sur la mesure. Prouvé à sec en simulant le libre (50 Gio au
  départ ; 10 Gio avant le 31B puis 1 Gio à l'arrêt). **Ce qui n'est pas prouvé** : un vrai système de fichiers plein (les caches
  réels de vLLM du 31B n'ont jamais été mesurés ; la réserve de 15 Gio est une borne choisie, pas une mesure). En reprise
  d'enchère, la garde redemande les 60 Gio entiers (prudent, refus possible) ; sans objet ici, location à prix fixe. **Le pire
  si tout cela échoue** : pas d'archive, donc pas de preuve, donc machine arrêtée sans destruction (règle des journaux) : c'est
  le disque arrêté 48 h déjà compté dans le plafond de 8,4 $ ; ce qui a été copié vers le Mac toutes les 90 s reste.
- **Décision de l'orchestrateur sur le dernier relevé bloquant de Sol (passe 3, 27/11)** : Sol demande une borne du disque
  arrêté indépendante du Mac et de l'API. Elle n'existe chez Vast pour aucune location : le plafond de 8,4 $ est, comme dans
  toutes les pages depuis le 08/11 (§ 5 : « sous les hypothèses de `pod/louer_vast.py`, disque arrêté au plus 48 h »), un
  plafond **conditionnel** à la destruction dans les 48 h, que l'orchestrateur suit jusqu'à la destruction vérifiée. Au-delà,
  chaque jour coûte 0,93 $ de plus. Le même relevé n'avait pas bloqué LFM2 gardé (Sol « louable », 26/11). Gardé tel quel.
- **Les deux filtres assouplis pour cette location seule, et la machine imposée**, comme LFM2 gardé (§ 11 de
  `pod/page-depense-lfm2-gardee.md`, relu par Sol) : `--reseau-min-mbit 550 --fiabilite-min 0.95 --machine 159116`. Le réseau :
  115 Go descendants au pire prennent au minimum théorique ≈ 26 min à 579 Mbit/s ; le 26/11, LFM2 brut (16,7 Go) est arrivé en
  4 min sur ce centre (≈ 70 Mo/s), soit ≈ 15 min pour le 31B, en fond, sous sa borne de 45 min
  (`DAGGER_TELECHARGEMENT_MAX_MIN`). L'image se tire avant le SSH : `--attente-max-s 1800`. La fiabilité : une panne de l'hôte
  reste possible ; la garde arrête l'instance si l'API répond et ne la détruit jamais sans copie ; ce qui est déjà copié vers
  le Mac (toutes les 90 s) reste.
- **Les plafonds**, calculés par le script le 27/11 à 9 h 32 : réserve **3,83 $** (trafic au pire 0,47, disque arrêté 48 h
  1,87, robots 1,50 forfaitaires). `--budget-min-min 150` (inchangé) demande 4,43 $ de location : **`--plafond-seance 8.4`**
  (7,7 au § 5 ne paie que 131 min), qui paie **155 min**. `--plafond 1.80` (inchangé). `--credit-min 7.0` (location 4,57,
  disque 1,87, trafic 0,47 ; crédit relu 31,08 $). Robots de la séance plafonnés à 0,90 $ (inchangé) ; clé des robots relue
  le 27/11 : 85,83 $ de reste.
- **Attendu ≈ 2,3 $** : carte ≈ 60 min (les 45 du § 3 et ≈ 15 min de marge réseau, estimée) à 1,772 $/h, 1,77 $ ; trafic
  ≈ 0,3 $ ; robots ≈ 0,2 $. **Au pire nominal** 155 min × 1,772 $/h = 4,58 $, 0,90 $ de robots et 0,47 $ de trafic au pire, ≈ **5,95 $** ; **8,4 $**
  si en plus la copie finale échoue et que le disque reste arrêté 48 h (au-delà de 48 h, le disque arrêté coûterait encore
  0,93 $ par jour : la garde du Mac le surveille). Tarifs de l'offre : trafic descendant 0,0026 $/Go, montant 0,0039 $/Go.
- **B** se chiffrera après A (§ 6 et 11 : le pic de mémoire mesuré à A, le v4d épinglé) ; à ce même tarif, ≈ 171 min, soit
  ≈ 5,3 $ attendus et ≈ 11 $ au plafond. A et B ensemble : **≈ 7,6 $ attendus, ≈ 20 $ au plafond**, dans l'accord du jour
  (7,5 $, 30 $ au pire).
- **Projet** : ≈ 393,2 $ ; ≈ 395,5 $ attendus après A, 401,6 $ au pire.

```
bash pod/dagger-lfm2-mac.sh --verifier
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --disque 140 --ram-min-gio 64 --shm-gio 32 --volume-descendant-go 115 --reseau-min-mbit 550 --fiabilite-min 0.95 --machine 159116 --attente-max-s 1800 --plafond-seance 8.4 --plafond 1.80 --budget-min-min 150 --credit-min 7.0 --exclure-machines 154066 --nom dagger-lfm2-$(date +%Y%m%d-%H%M)
VAST_RACINE=https://cloud.vast.ai bash pod/dagger-lfm2-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json &
```
Le suivi, la copie et les portes du Mac : les § 9 et 10 tels quels.

**Vérifications du § 14 (27/11)** : répétition à sec `/bin/bash pod/dagger-lfm2-a-sec.sh` **34/34**
(`~/.cache/agent-sous-charge/a-sec-x30/20261127-095902`, puis `20261127-101347` après la passe 3 de Sol), dont les 6 nouvelles : libre du disque au journal avant le 31B et
relevé toutes les 10 s ; à 50 Gio libres simulés, 31B jamais téléchargé, élève collecté, professeur jamais servi, fermeture,
élève dans l'archive finale, destruction ; à 10 Gio avant le 31B, arrêt avant son service, puis à 1 Gio à l'arrêt, poids du
31B effacés avant la fermeture, élève archivé, destruction. Tests de l'atelier (dont `test_fin_machine`) verts dans la même
répétition. Clé des robots : 85,83 $ de reste. Offre relue à 9 h 33 (même machine 159116).

## 15. Amendement du 27/11 à 11 h : A sur l'hôte de Washington 158166 (85 Go), le 31B téléchargé après l'élève
La machine 159116 du § 14 a été louée par un autre client à 10 h 26, avant notre location (rien loué). Amir, 27/11 vers
10 h 45 : « ok, continue en full auto ». Les seules H100 sous 2 $/h ce matin : **158166 à Washington** (celle de LFM2 gardé
le 26/11, 1,81 $/h avec 84 Go, 85,99 Go de disque libre, 608 Mbit/s, fiabilité 0,966, offre jusqu'au 30/11 17 h) et l'Inde à
2,16 $/h (230 Mbit/s, au-dessus du plafond horaire). **Le § 14 vaut pour tout le reste** (gardes, filtres assouplis,
recette, portes, règle de lecture, télémétrie), sauf ce qui suit.

- **Le disque : 84 Go, donc le 31B ne peut pas coexister avec LFM2.** Mesuré le 26/11 sur cette même machine : 79 Gio libres
  dans `/workspace` pour 80 Go demandés, au début de l'installation, après les environnements de la séance et avant LFM2
  brut (`pod/atelier/installer.sh` passe après les étapes communes ; LFM2 brut s'installe ensuite) : ≈ 83 Gio attendus pour
  84 Go. LFM2 brut et sa fusion (≈ 31 Gio) tiennent ; le 31B et sa tête (59,2 Gio) avec eux, non.
- **Le nouveau réglage `DAGGER_31B_APRES_ELEVE=1`** (posé par `pod/dagger-lfm2-mac.sh` depuis l'environnement du Mac, 0 ou 1,
  sinon refus ; défaut 0, inchangé pour le § 14) : le téléchargement ne part plus au début ; après le calme de l'élève, les
  reprises écrites et LFM2 arrêté (carte libre vérifiée), le script vérifie que l'atelier tient encore **le téléchargement
  entier (45 min), le service du 31B (20), les reprises (30) et la fermeture** (`tient_min`), efface LFM2 brut et sa fusion
  (chemins vérifiés sous `$W`, marques retirées), relit le libre, puis télécharge le 31B s'il reste **60 Gio pour lui et
  15 Gio de réserve** ; sinon refus écrit, l'élève et `reprises.json` gardés, fermeture. La garde avant le service du 31B
  (15 Gio) et le nettoyage à l'arrêt du § 14 restent. Marge attendue : ≈ 82 Gio libres après l'effacement, 75 exigés.
- **Pas de reprise dans ce mode** (passe 4 de Sol) : LFM2 effacé ne se reprend pas, donc `DAGGER_31B_APRES_ELEVE=1` est
  refusé en enchère (la reprise au démarrage n'existe qu'en enchère ; cette location est à prix fixe). L'effacement est vérifié
  (sinon arrêt) ; les marques de LFM2 brut et de la fusion sont retirées d'abord ; une ancienne marque d'échec du
  téléchargement est retirée avant le lancement.
- **Ce que ça coûte** : le téléchargement (≈ 15 min à ≈ 70 Mo/s, mesuré sur cette machine le 26/11 pour LFM2 brut) ne se fait
  plus pendant l'élève : ≈ 15 min de carte de plus, ≈ 0,45 $.
- **Les plafonds**, calculés par le script le 27/11 à 10 h 51 : réserve **3,09 $** (trafic au pire 0,47, disque arrêté 48 h
  1,12, robots 1,50 forfaitaires) ; `--plafond-seance 8.4` paie **176 min** à 1,81 $/h ; `--budget-min-min 170` (le chemin
  au pire : ouverture et élève ≈ 25 min, puis 103 min exigées par `tient_min` avant le téléchargement, puis 17 min de
  fermeture : 145) ; `--plafond 1.85` ; `--credit-min 7.0` (location 5,31, disque 1,12, trafic 0,47, soit 6,90 $ ; crédit 31,08 $).
- **Attendu ≈ 2,4 $** : ≈ 62 min de carte à 1,81 $/h, 1,87 $ ; trafic ≈ 0,3 $ ; robots ≈ 0,2 $. **Au pire nominal**
  176 min × 1,81 $/h = 5,31 $, 0,90 $ de robots, 0,47 $ de trafic, ≈ **6,7 $** ; **8,4 $** avec le disque arrêté 48 h
  (conditionnel, § 14).
- **Projet** : ≈ 393,2 $ ; ≈ 395,6 $ attendus après A, 401,6 $ au pire.

```
bash pod/dagger-lfm2-mac.sh --verifier
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --disque 84 --ram-min-gio 64 --shm-gio 32 --volume-descendant-go 115 --reseau-min-mbit 550 --fiabilite-min 0.95 --machine 158166 --attente-max-s 1800 --plafond-seance 8.4 --plafond 1.85 --budget-min-min 170 --credit-min 7.0 --exclure-machines 154066 --nom dagger-lfm2-$(date +%Y%m%d-%H%M)
DAGGER_31B_APRES_ELEVE=1 VAST_RACINE=https://cloud.vast.ai bash pod/dagger-lfm2-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json &
```

**Vérifications du § 15 (27/11, 11 h 25)** : répétition à sec **37/37** (`~/.cache/agent-sous-charge/a-sec-x30/20261127-110955`),
dont le scénario du 31B après l'élève (ordre, effacement de LFM2, téléchargement, service, élève et professeur validés,
archive, destruction) et le refus d'une valeur hors de 0 et 1. Sol, passe 4 sur 1d0fe8a : « non louable » pour la seule
reprise après effacement ; corrigé comme il le proposait (mode refusé en enchère, effacement vérifié, marques retirées,
ancien échec effacé, crédit minimal à 7,0 $). Décision de l'orchestrateur : louer sans cinquième passe, le relevé bloquant
étant traité par la correction même que Sol demandait, et l'offre pouvant partir comme celle du § 14.
- **11 h 26 : `--disque 82` au lieu de 84** : l'offre ne garde plus que 83 Go libres (autre client sur la machine). Marge
  attendue après l'effacement de LFM2 : ≈ 80 Gio pour 75 exigés ; sinon refus écrit et fermeture (élève gardé). Réserve
  recalculée par le script à la location ; plafonds inchangés.
