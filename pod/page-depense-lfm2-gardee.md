# Page de dépense : LFM2 gardé (qualité au calme de LFM2 époque 5 avec les deux contrôles de l'agent), 23/11

> **Amendement du 26/11 (§ 10) : location interruptible (enchère) chez Vast**, plus aucune H100 bon marché au prix fixe depuis le
> 24/11 ; le protocole de mesure ne change pas ; les prix et plafonds de la location sont ceux du § 10, qui remplacent les § 3, 4 et 6
> pour une location en enchère.
> **Amendement du 26/11 au soir (§ 11) : prix fixe sur l'hôte de Washington, oui d'Amir** ; il remplace le § 10 et la
> ligne de location du § 6 ; ≈ 1,6 $ attendus, 7,2 $ au plus.
>
> Préparée le 23/11/2026 vers 17 h 40 par une session de travail, **rien n'est loué**. **≈ 1,1 $ attendus, 7,2 $ au plus tout
> compris** (plafond relevé de 6,0 à 7,2 $ après la première relecture de Sol, pour que le chemin le plus lent tienne), une H100 chez Vast, robots chez OpenRouter (recharge automatique). Pièces : machine `pod/atelier/lfm2-gardee.sh` ;
> Mac `pod/lfm2-gardee-mac.sh` ; règles `charge/lfm2_gardee.py` ; passages `banc/passages-lfm2-gardee-23-11.json` ; règle de
> lecture `banc/regle-lecture-lfm2-gardee-23-11.md` ; répétition `pod/lfm2-gardee-a-sec.sh` ; tests
> `charge/tests/test_lfm2_gardee.py`. Relecture de Sol : `banc/relecture-sol-lfm2-gardee-23-11.md`.

**Accord** : le oui d'Amir du 23/11 vers 15 h 35 (« et ensuite, on fait direct l'entrainement ou whatever it takes for the
LFM2 to work? », CLAUDE.md : « ensuite le chantier LFM2 (contrôle des actions, DAgger) ») et la règle des petites dépenses
(location prête de 10 $ au plus, sans dépôt : la lancer). Rien n'est loué avant les conditions du § 7.

## 1. Ce qu'on achète, et pourquoi
La relecture du 23/11 (`mesures/relecture-lfm2-location3-23-11.md`) a laissé LFM2 époque 5 à 306 réussies et sans faute sur 360,
contre 316 pour le 26B distillé : borne basse −6,3 points, « inconcluant ». Ses fautes sont surtout des décisions fausses (37)
que le contrôle des actions vise ; rejoué hors ligne, il arrêtait 21 des 53 conversations fautives. Seule une mesure dit si
elles deviennent **réussies** (la tâche validée par le correcteur) et sans faute. Une seule H100, l'atelier de toujours
(échéance absolue, fin par la machine, copie continue, preuve liée, destruction vérifiée) :

| # | Phase | Ce qu'elle tranche |
|---|---|---|
| 0 | Test de chaleur, ouverture **sans le 26B**, LFM2 brut installé (comme la location 3) | la machine saine, la base de la fusion |
| 1 | L'adaptateur de l'époque 5 envoyé par le Mac (46 Mo), revérifié (sha256 `f5bd0a8c…`), fusionné ; les écarts de la fusion égaux à ceux de la location 3 | les mêmes poids que les 306 |
| 2 | Service de la location 3 (`configs/qualite-lfm2-sft.env`), serveur MCP dédié « maxi » sondé | les mêmes conditions |
| 3 | **Calme gardé** : 360 passages de développement, graine 2026 (les 360 de la référence), `AGENT_CONTROLE_ENVOI=1`, `AGENT_CONTROLE_ACTIONS=1`, prouvés par l'en-tête du journal ; incomplet : rejoué une fois | la mesure qui tranche (règle de lecture § 2) |
| 4 | **Calme envoi seul** (`AGENT_CONTROLE_ACTIONS=0`), même service, si le temps et les robots le permettent | descriptif : l'effet du contrôle des actions |
| 5 | Bilan, fermeture, copie vérifiée, destruction vérifiée | |

## 2. La règle de lecture
Écrite avant tout résultat : `banc/regle-lecture-lfm2-gardee-23-11.md`. En bref : propre = réussie au correcteur et sans faute
confirmée (lecteur Sonnet puis contradicteur Opus, la chaîne de la location 3), appariée par passage au 26B distillé (316),
**non inférieur si la borne basse unilatérale à 95 % dépasse −5 points** ; une phrase sûre ou une action bloquée qui fait
échouer la tâche est un échec ; la phrase sûre est lue sans exemption. Il faut environ **311 propres sur 360** pour conclure.
La graine est celle de développement 2026 (celle des 306 et 316), pas la graine v8 (passages de test, aucun 26B relu dessus).

## 3. Le coût, recalculé depuis la location 3
Source : `~/.cache/agent-sous-charge/seances/sft-lfm2-v3-20261122-2204.finale/seance/seance.log` et le journal du Mac
`sft-lfm2-v3-20261122-2204.log` (heures UTC de la machine) ; facturation depuis 21 h 04 min 08 s (`DEBUT_FACTURATION`
1795381448), 1,46 $/h, 4,03 $ pour 166 min.

| Phase | Location 3 (mesuré) | Cette séance (attendu) | « Au pire » |
|---|---|---|---|
| Facturation → LFM2 brut prêt (chaleur, envois, ouverture sans le 26B, installation de LFM2) | 9,6 min (21:04:08 → 21:13:42) | 10 (46 Mo de plus à envoyer : ≈ 15 s, 149 Mo passés en 51 s) | 45 (attente bornée) |
| Fusion de l'époque 5 | 10 s (23:31:26 → 23:31:36) | 0,2 | 30 (borne `timeout 1800`) |
| Qualité de l'époque 5 : service, MCP, 360 passages | 7,4 min (23:31:36 → 23:38:59) | 7,4 + 25 % pour les appels des contrôles ≈ **9** | service 10 + calme 25 (borne `GARDEE_CALME_MAX_MIN`) ; rejoué une fois : + 25 |
| Qualité suivante (époque 4 : refusion et service compris) | 5,2 min (23:39:10 → 23:44:20) | **5,5** (même service, sans refusion) | 25 (sautée si le temps manque) |
| Fermeture → destruction vérifiée | 1,5 min (23:49:45 → 23:51:16) | 2 | 17 (copie finale 10, destruction 2, marge 5 : réservés hors de l'atelier) |
| **Total** | | **≈ 27 min, compté 30** | |

- **Carte** : 30 min à 1,46 $/h = **0,73 $** (0,88 $ à 1,75 $/h) ; disque et trafic ≈ 2 % de plus, ≈ 0,02 $.
- **Robots** : 0,149, 0,151 et 0,147 $ mesurés pour les trois calmes de la location 3 (registre : 0,149069, 0,299903, 0,447226 $
  cumulés) ; deux calmes ≈ **0,30 $**.
- **Attendu ≈ 1,05 $** (≈ 1,2 $ à 1,75 $/h). L'estimation de départ (≈ 4 $) comptait une séance comme la location 3 ; sans
  entraînement, il ne reste que l'ouverture et deux calmes. Sans le calme envoi seul (`GARDEE_SECOND_CALME=0`) : ≈ 0,8 $.

## 4. Le plafond mécanique
Ce plafond tient sous les hypothèses de `pod/louer_vast.py` (disque arrêté au plus 48 h, trafic au plus celui estimé,
registre des robots plafonné, destruction ou arrêt effectifs). L'orchestrateur suit la séance jusqu'à la destruction vérifiée.
- `--plafond-seance 7.2` tout compris. Réserve de `louer_vast.py --seance x30` ≈ 3,15 $ (trafic ≈ 0,05, disque arrêté 48 h
  ≈ 1,60, robots 1,50 forfaitaires ; ceux de la séance sont plafonnés plus bas, 0,60 $) : **location ≤ 4,05 $**, soit 166 min à
  1,46 $/h, 139 à 1,75, 135 à 1,80.
- `--plafond 1.80` (prix de l'offre) et `--budget-min-min 135` : la location doit financer 135 min au moins au prix réel.
  **Ce qui est garanti, et ce qui ne l'est pas** (relectures de Sol, passes 1 à 3) : chaque calme est borné (`timeout`,
  25 min, fin forcée 30 s après) et ne part que si, JUSTE avant son lancement (serveur MCP démarré et sondé), l'atelier a
  encore devant lui la borne entière du calme, 1 min pour la fin forcée et les vérifications d'après, sa fermeture (5 min) et
  2 min de marge (`tient_min` 33 min avant la fin de séance, elle-même 17 min avant l'échéance : copie finale 10, destruction 2,
  marge 5). Un calme parti n'est donc pas coupé par l'échéance. Avec 135 min de location, le calme gardé part si tout ce qui le
  précède a pris au plus 135 − 17 − 33 = **85 min** (mesuré à la location 3 : 13 min ; une seule phase à sa borne,
  installation 45 ou fusion 30 ou service 40, tient). Si les trois atteignent leur borne ensemble (45 + 30 + 40 = 115 min), le calme gardé est refusé faute de
  temps : la séance ferme proprement, « invalide », sans rien coûter au-delà du plafond, et se relance. Le rejeu d'un calme
  incomplet et le calme envoi seul obéissent à la même garde. Le chemin attendu prend 30 min.
- `--credit-min 5.7` (4,05 $ de location et 1,65 $ de disque et de trafic chez Vast). Crédit relu à 17 h 16 avant la v10 :
  14,77 $ ; la v10 en cours peut en prendre jusqu'à 9 $ de carte : à relire avant la location (`louer_vast.py` refuse sinon ;
  il faudrait alors un dépôt d'Amir).
- `ROBOTS_PLAFOND_USD=0.60` pour la séance (registre `charge.budget_robots`, guetteur) : deux calmes estimés 0,216 $ chacun au
  registre (360 × 0,0006 $), mesurés ≈ 0,15 $ ; un rejeu du gardé tient encore (0,30 $ dépensés + 0,216 $ estimés).
- **Au pire nominal** : 4,05 $ de location et 0,60 $ de robots, ≈ **4,65 $** ; **7,2 $** si en plus la copie finale échoue et
  que le disque reste arrêté 48 h. Le relèvement de 6,0 à 7,2 $ ne change pas l'attendu (≈ 1,05 $) : il paie seulement les
  bornes du chemin lent.
- Projet : ≈ 378,2 $ avant la v10 (CLAUDE.md), la v10 en cours (≈ 12,6 $ attendus, 42 $ au plus) ; cette séance ≈ 1,1 $ de plus.

## 5. Les réglages (posés par `pod/lfm2-gardee-mac.sh`, jamais à la main)
`CANDIDATS=lfm2-8b-a1b SFT_SANS_26B=1 SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 X30_ABAB_MAX=0 ROBOTS_PLAFOND_USD=0.60
GARDEE_SECOND_CALME=1 AUTO_SCRIPT=pod/atelier/lfm2-gardee.sh AUTO_APRES_MIN=1`. Les contrôles ne sont pas des réglages de la
séance : `pod/atelier/lfm2-gardee.sh` les pose lui-même pour chaque calme (`1 1` puis `1 0`), et refuse un calme dont l'en-tête
du journal (`controle_envoi`, `controle_actions`, écrits par `charge/moteur.py`) ne les prouve pas. `VARS_EN_PLUS` est refusé
hors de l'à sec.

## 6. Les commandes exactes (orchestrateur, sur le Mac, depuis le dépôt où cette branche est fusionnée)
```
bash pod/lfm2-gardee-mac.sh --verifier       # adaptateur, passages, dépôt commis ; rien n'est lancé
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --plafond-seance 7.2 --plafond 1.80 --budget-min-min 135 --credit-min 5.7 --exclure-machines 154066 --nom lfm2-gardee-$(date +%Y%m%d-%H%M)
VAST_RACINE=https://cloud.vast.ai bash pod/lfm2-gardee-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json &
L=~/.cache/agent-sous-charge/seances/<nom>-machine.json ; sm() { bash pod/atelier/sur-machine.sh --location "$L" "$@"; }
sm --fin seance/seance.log      # « adaptateur de l'époque 5 vérifié », « contrôles de l'agent vérifiés sur la machine », « LFM2 GARDÉ PRÊT », « 3. calme GARDÉ », « contrôles prouvés (1, 1) », « 4. calme ENVOI SEUL », « contrôles prouvés (1, 0) », « fini : fermeture »
```
Après la copie (0 $ de GPU), sur le Mac, la règle de lecture § 4 : les lots (`charge.lfm2_gardee lots`), le workflow de
relecture (`outils/relecture_lfm2_gardee_workflow.js`), puis `charge.lfm2_gardee juger`, écrit dans `mesures/lfm2-gardee-23-11.md`.

## 7. Avant de louer
1. Cette branche relue par Sol (« louable »), fusionnée dans master **après la fin de la v10** (la campagne en cours tourne
   sur le code de master ; rien de ce qu'elle utilise n'est touché ici, mais on ne fusionne pas pendant qu'elle tourne).
2. `bash pod/lfm2-gardee-mac.sh --verifier` vert sur le code fusionné ; répétition à sec verte sur ce code
   (`/bin/bash pod/lfm2-gardee-a-sec.sh`).
3. Le crédit Vast relu (≥ 5,7 $, sinon `louer_vast.py` refuse et il faut un dépôt d'Amir).

## 8. Ce qui saute, sans arrêter la séance
- Le calme envoi seul (temps, robots, incomplet) : écrit dans `etapes/gardee-envoi.sautee`, la séance ferme normalement.
- Le calme gardé incomplet (ou au-delà de 25 min) : rejoué une fois ; incomplet deux fois, contrôles non prouvés ou en
  erreur interne, autotest des contrôles en défaut, adaptateur ou fusion non conformes : arrêt propre (`etapes/gardee.arret`), fermeture, copie, destruction ; la règle dit alors « invalide ».

## 9. Vérifications (23/11)
- **Tests ciblés** : `charge.tests.test_lfm2_gardee` 24/24 (dont la règle qui redonne exactement le verdict du 23/11 : 306
  contre 316, borne −6,31 ; les lots refaits octet par octet ; la relecture stricte ; l'autotest sans le cache du Mac),
  `test_controle_actions` et `test_controle_envoi` verts ; le workflow de relecture joué avec de faux lecteurs et
  contradicteurs, 6 cas sur 6 (`charge/tests/relecture_workflow_essai.mjs`).
- **Suite complète** `charge/tests` sur `584ae6a` : **1 152 tests, OK** (1 sauté), 830 s.
- **Répétition à sec** (`/bin/bash pod/lfm2-gardee-a-sec.sh`) sur `584ae6a` : **23/23**
  (`~/.cache/agent-sous-charge/a-sec-x30/20261123-181349`) : refus du Mac (autre époque, autres poids, réglage faux,
  `VARS_EN_PLUS` hors à sec), `--verifier`, budget du fichier de la location, pilote automatique, vrai adaptateur envoyé et
  revérifié, autotest des contrôles, fusion, service `lfm2`, MCP maxi sondé, calme gardé puis envoi seul avec leurs contrôles
  prouvés par l'en-tête et la marque `VALIDE`, les 6 premiers passages de la référence, lots et règle sur le Mac (refus sous
  360 passages), fin par la machine, destruction. Deux défauts trouvés par elle en route et corrigés : la règle concluait sur
  6 passages ; `grep -q` sous `pipefail` faisait refuser un dépôt commis.
- **Relecture de Sol** : « louable » à la sixième passe (`banc/relecture-sol-lfm2-gardee-23-11.md`, cinq passes « non
  louable » et leurs corrections).

## 10. Amendement du 26/11 : la location interruptible (enchère) chez Vast
Écrit le 26/11 vers 11 h 15 par une session de travail, **rien n'est loué**. Pourquoi : depuis le 24/11, plus aucune H100 SXM
bon marché au prix fixe (les hôtes japonais 154060 et 154041 ont disparu) ; une H100 SXM interruptible existe (machine 149805,
République tchèque). Décision d'Amir : LFM2 passe avant la v10, et « ne sacrifions pas la qualité du protocole, la
télémétrie, et tout ce qui suit ». **Le protocole de mesure ne change pas** (passages, graine 2026, règle de lecture,
contrôles, bornes de chaque calme) ; seuls changent la location, ses plafonds et ce qui se passe quand Vast coupe la carte.

### 10.1 Ce que dit la documentation de Vast (lue le 26/11)
- Une instance interruptible se loue par enchère (`price`, en $/h pour la machine, à la création `PUT /api/v0/asks/{id}/` ;
  [create-instance](https://docs.vast.ai/api-reference/instances/create-instance)) ; la recherche `type: "bid"` donne
  `min_bid`, l'enchère minimale courante ([search-offers](https://docs.vast.ai/api-reference/search/search-offers)) ;
  l'enchère se change en cours de location (`PUT /api/v0/instances/bid_price/{id}/`,
  [change-bid](https://docs.vast.ai/api-reference/instances/change-bid)).
- Elle est coupée si une enchère plus haute ou un loueur au prix fixe arrive : « Your instance is stopped (killing running
  processes) » ([rental-types](https://docs.vast.ai/guides/reference/faq/rental-types)) ; « Data preserved when paused but
  instance not functional », « Resume automatically when priority returns », et le type ne change plus après la location
  ([instance-types](https://docs.vast.ai/guides/instances/choosing/instance-types)).
- Facturation : la carte à la seconde, seulement quand l'instance tourne ; le disque tout le temps, « typically higher for
  stopped instances » ([pricing](https://docs.vast.ai/guides/instances/pricing)) ; le script onstart « runs automatically on
  container startup », donc à chaque reprise ([FAQ instances](https://docs.vast.ai/guides/reference/faq/instances)).
- **Non documenté** : l'état exact que l'API montre pendant une pause, et si l'adresse SSH change à la reprise. D'où une
  règle prudente (nos arrêts passent tous par `{"state": "stopped"}` : une instance déjà vue en marche, voulue « running »
  mais qui ne tourne pas, est une pause qui ne vient pas de nous) et la télémétrie brute de chaque relevé.
- Relu sans louer le 26/11 vers 11 h (`type: "bid"`, `VAST_RACINE=https://cloud.vast.ai`) : machine 149805, `min_bid`
  0,653 $/h ; **stockage 0,664 $/Go/mois** (vingt fois l'hôte japonais) ; **trafic 0,0378 $/Go dans chaque sens** ; 126 Go de
  RAM, 24 vCPU, 7 920 Mbit/s, fiabilité 0,997, 1 370 Go de disque libre. Le prix fixe d'une H100 tchèque relu au même moment :
  6,67 $/h. La facturation réelle par instance se lit par `GET /api/v0/charges/` (heures de carte, heures de disque, bande
  passante) : relue sur les locations du 22 et du 23/11, elle dit par exemple « 2.021 hours at $1.427/hour » pour la carte.

### 10.2 Ce que la séance exige vraiment de l'hôte
- **Mémoire** : la séance ne sert pas le 26B (`SFT_SANS_26B=1`), donc aucun cache sur l'hôte ; `pod/lfm2-gardee-mac.sh` pose
  désormais `HOTE_REQUIS=0` (comme le DAgger) : la machine exige 64 Gio de mémoire du conteneur et 2 Gio de `/dev/shm`. La
  location passe `--ram-min-gio 64 --shm-gio 32` ; le défaut de `--seance x30` (245 Go) ne change pas.
- **Disque** : la location 3 a vu l'image hors du disque loué (`overlay 180G, 1.5G used` au départ). LFM2 brut et sa fusion
  font ≈ 34 Go ; les seuils de la machine (24 Gio libres avant le téléchargement, 20 avant la fusion) refusent proprement si la
  place manque. **80 Go** suffisent avec 40 Go de marge ; au tarif de cet hôte, chaque Go compte (le disque arrêté 48 h de
  la réserve coûte 3,54 $ à 80 Go, 7,97 $ à 180).
- **Trafic** : LFM2 brut (16,7 Go), le dépôt et l'adaptateur (≈ 0,1 Go), et l'image (≈ 30 Go) si Vast facture son
  téléchargement (non documenté : compté) : **55 Go descendants au pire** (`--volume-descendant-go 55`) ; montants comptés comme
  toujours (3 × 10 Go). Le filtre du trafic de `--seance x30` (0,60 $ au pire) refuse cet hôte (6,42 $ avec les 140 Go de
  l'atelier du 26B) ; la page le relève explicitement à 3,30 $ (`--trafic-pire-max 3.3`), le défaut ne change pas.

### 10.3 Les prix et les plafonds (enchère 0,80 $/h, relevable une fois à 1,00 $/h)
- **Enchère** `--enchere 0.80` (23 % au-dessus du `min_bid` relu, pour passer devant les enchères au minimum) ;
  `--enchere-max 1.00` : la garde la relève une fois à 1,00 $/h après 10 min de pause. **Tous les plafonds sont calculés au
  prix le plus haut qu'on puisse payer** : 1,00 $/h plus le disque (80 Go à 0,664 $/Go/mois : 0,074 $/h), soit **1,074 $/h** ;
  le prix attendu est 0,874 $/h. Une relève ne peut donc jamais faire dépasser le plafond.
- **Réserve** (calculée par `louer_vast.py`) : trafic au pire 3,21 $ (+ 0,05 d'arrondis) ; disque arrêté 48 h **compté au
  double du tarif de l'offre** (la documentation dit le tarif à l'arrêt « typically higher », sans chiffre ; relevé de Sol,
  passe 1) : 7,08 $ ; robots 1,50 $ forfaitaires (la séance les plafonne à 0,60 $) : **11,84 $**.
- `--budget-min-min 200` : la location doit financer au moins 200 min au prix budget (3,58 $). Les 135 min du § 4, plus une
  coupure à sa borne (20 min, et 2 min avant l'arrêt par la garde) et le rejeu de la phase la plus longue (service et calme :
  40 min) ; le calme gardé part si tout ce qui le précède a pris au plus 200 − 17 − 33 = 150 min.
- `--plafond-seance 15.5` tout compris : la location financée est alors de (15,5 − 11,84) / 1,074 = **204 min (3,66 $)** ;
  `--plafond 1.80` (le prix budget doit rester dessous) ; `--credit-min 14` (location 3,66 $, trafic 3,26 $, disque arrêté
  7,08 $, tous chez Vast).
- **Attendu ≈ 2 $** : carte 30 min à 0,874 $/h, 0,44 $ ; trafic 0,7 $ (18 Go) à 1,8 $ (48 Go si l'image est facturée) ; robots
  0,30 $. Avec une coupure de 20 min et le rejeu : + 0,4 $ environ, **≈ 2,5 $**.
- **Au pire, ce qui est garanti** : location 3,66 $, trafic 3,26 $, robots 0,60 $, soit **≈ 7,5 $** si la machine finit par sa
  copie et sa destruction ; **15,5 $** si en plus la copie finale échoue et que le disque reste arrêté 48 h au double du tarif.
  Les coupures ne changent pas ce plafond : l'échéance de la machine est une heure d'horloge comptée au prix budget depuis la
  location, et pendant une pause seul le disque est facturé (la location refuse un hôte dont le disque, compté double,
  coûterait plus que ce prix par heure) : chaque minute de pause est comptée plus cher qu'elle ne coûte.
- **Ce qui n'est pas garanti, dit tel quel** : (1) le plafond suppose que les protections jouent (la garde du Mac, la fin par la
  machine) : c'est le cas de toutes les locations du projet, Vast n'a pas de plafond de dépense côté fournisseur ; (2) au-delà
  de 48 h d'arrêt sans copie vérifiée, le disque coûte encore (3,54 $ par jour au double du tarif, 1,77 $ au tarif de l'offre) :
  l'alerte de la garde donne la date où la réserve est épuisée, et avant cette date l'orchestrateur demande à Amir le oui
  d'une récupération (`pod/recuperer-cloture.sh --hors-budget`, une nouvelle dépense) (la règle du projet : jamais de destruction sans copie vérifiée) ; (3) une
  reprise après l'échéance, si la garde du Mac est morte ou le Mac hors ligne, laisse la fin de la machine archiver (sans
  borne de durée propre ; pour cette séance l'archive pèse quelques centaines de Mo), attendre la preuve (au moins 10 min), puis
  s'arrêter avec ses essais d'arrêt : ce temps de carte hors de l'échéance **n'est pas borné par le code**. En pratique
  (une archive de quelques centaines de Mo, ≈ 1 min, puis 10 min d'attente) il coûte ≈ 0,2 $, que la réserve du disque
  doublée (7,08 $) couvre ; une archive ou un arrêt bloqués au-delà feraient dépasser le plafond, sans borne écrite. Second cas
  connu, plus rare : un disque qui refuse d'écrire au redémarrage (un pid ni renommable ni vidable) : l'instance ne lance
  alors ni la séance ni sa fin, et demande son propre arrêt à l'API de Vast toutes les minutes jusqu'à ce qu'il prenne ; sans
  clé du conteneur lisible et sans garde du Mac, rien ne l'arrête avant qu'Amir ou l'orchestrateur ne le fassent. Ces deux
  cas exigent chacun une panne de la garde du Mac (Mac hors ligne) en même temps.
- **C'est plus cher que les 7,2 $ du § 4** (le trafic et le disque de cet hôte, pas la carte) : **15,5 $ au plus demandent un
  oui d'Amir** (au-delà de la règle des petites dépenses, ≈ 10 $). Sans ce oui, attendre une offre en enchère au disque et au
  trafic bon marché : avec les tarifs de l'hôte japonais (0,033 $/Go/mois, trafic quasi nul), la réserve tomberait sous 2 $ et
  le plafond vers 6 $.

### 10.4 La règle de coupure, écrite avant toute location
| Ce qui arrive | Ce qui se passe |
|---|---|
| Vast coupe la carte | Tous les processus meurent ; le disque reste. La garde du Mac (relevé toutes les 45 s) écrit l'événement `PAUSE` au journal de la séance et à `<nom>-enchere.jsonl`. Le suivi du Mac ne sort pas en alerte : jusqu'à l'échéance, tout état qui n'est pas prouvé « arrêté par nous » (la garde l'écrit) ou « absente » est tenu pour incertain, et il attend. |
| Pause de 10 min | La garde relève l'enchère une fois à 1,00 $/h (`ENCHERE_RELEVEE`). |
| Reprise, trou d'activité ≤ 20 min | Au démarrage du conteneur (onstart), `pod/reprise-enchere.sh` écarte les pid périmés, écrit `COUPURE` au journal et ses décisions dans `seance/reprise/` (archivé), et **relance la séance une fois** (la commande exacte du premier lancement, écrite et relue sur la machine AVANT le premier lancement) ; la phase coupée est **rejouée depuis son début** et la coupée n'est **jamais comptée** (tableau ci-dessous). La séance relancée refuse de démarrer si la clôture a commencé. La garde écrit `REPRISE` et sa durée ; une nouvelle adresse SSH est relue par la garde et par le suivi. |
| Pas de reprise à 22 min, ou l'échéance atteinte (même si l'API ne répond plus) | La garde **arrête** l'instance (vérifié, réessayé sans fin avec alertes), jamais de destruction, et **en mode enchère, aucune récupération automatique, jamais** (un seul acteur, pas de redémarrage pendant qu'un autre loueur tient la carte) : l'instance reste arrêtée, alerte écrite avec le coût du disque par jour et la date où la réserve de 48 h est épuisée ; la récupérer (`pod/recuperer-cloture.sh --hors-budget`) est **une nouvelle dépense hors de ce plafond, sur oui écrit d'Amir** : en enchère, la réserve de 48 h paie le disque arrêté, pas un redémarrage ; chaque récupération s'inscrit au registre `<nom>-recuperations.jsonl`, sous verrou. Une préparation coupée avant le lancement ferme de même. |
| Reprise après 20 min, seconde coupure, règles illisibles, horloge incohérente ou échéance proche | Pas de relance : `FIN`, archive, copie vérifiée, preuve, destruction. Le calme gardé sans `VALIDE` : la règle dit « invalide » ; une nouvelle location se décide comme une nouvelle dépense, sur la facture réelle de celle-ci. |

La borne se mesure sur la machine : le trou entre le dernier battement (`$W/reprise/battement`, écrit toutes les 5 s dès le
début de la séance, installation comprise, avec l'heure et le temps de marche de l'hôte) et le redémarrage, compté deux fois
(horloge et temps de marche de l'hôte, avec l'identifiant de démarrage de l'hôte) ; s'ils diffèrent de plus de 2 min, l'horloge est incohérente et la séance ferme ;
si le temps de marche ou l'identifiant de démarrage sont illisibles, si l'hôte a redémarré pendant la pause (identifiant
changé) ou si le battement manque, la durée n'est pas
prouvable et la séance ferme aussi. Le trou vaut au moins la pause et au plus la pause plus ≈ 5 s. La relance n'a lieu que plus de 15 min avant la fin de séance,
et la séance relancée refuse de partir à moins de 10 min : la fin de la machine ne peut alors commencer pendant la relance
(elle ne part qu'à l'échéance, sur demande de fin, ou 5 min après la mort d'une séance dont les pid ont été écartés).

Ce que chaque phase devient si elle est coupée (une relance au plus) :

| Phase | Coupée pendant | À la relance |
|---|---|---|
| 0 | chaleur, envois, installation, téléchargement de LFM2 brut | l'installation faite est sautée (marque) ; les candidats non finis sont relancés (Hugging Face reprend le téléchargement) ; l'adaptateur et l'autotest sont revérifiés |
| 1 | fusion | la fusion partielle est effacée et refaite (aucune marque avant la fin), son journal précédent gardé à part |
| 2 | service, MCP | relancés et resondés |
| 3, 4 | un calme | le dossier sans `VALIDE` est mis à part (`calme.non-valide-*`, avec son journal), jamais compté ; le calme est rejoué en entier ; la règle du § 8 (incomplet : rejoué une fois) vaut pour ce rejeu comme avant |
| 5 | bilan, fermeture, archive | la clôture commencée n'est jamais annulée : la relance est refusée, `FIN` et la demande de fin sont reposées, la fin de la machine reprend tout de suite (archive refaite, copie du Mac, preuve, destruction) |
| 5 bis | la copie finale de l'archive vers le Mac | le chemin de toujours, choisi exprès (passe 6 de Sol : un chemin de recopie après coupure ajoutait des courses) : le suivi constate la copie incomplète et s'arrête en alerte ; la machine refait son archive, attend la preuve (au moins 10 min, plus selon la taille de l'archive et le débit mesuré), puis **s'arrête sans se détruire** ; l'archive reste sur son disque, rien n'est perdu ; la garde surveille jusqu'à l'échéance puis confirme l'arrêt ; la récupération est à la main, une nouvelle dépense sur oui d'Amir |

La copie continue vers le Mac (journaux et fichiers de la séance, toutes les 90 s) reste celle de toujours : ce qui n'a pas
encore été copié au moment de la coupure reste sur le disque de la machine et part avec la copie suivante ou l'archive finale ;
rien n'est perdu tant que la machine n'est pas détruite, et elle ne l'est jamais sans copie vérifiée.

### 10.5 La télémétrie en plus
- `<nom>-enchere.jsonl` : chaque relevé de la garde, horodaté, avec les champs bruts de Vast (`actual_status`,
  `intended_status`, `cur_state`, `next_state`, `status_msg`, `is_bid`, `min_bid`, les prix) et les événements (`PAUSE`,
  `REPRISE`, `ENCHERE_RELEVEE`, `ARRET_APRES_PAUSE`, `MIN_BID_AU_DESSUS`) ; `<nom>-enchere-etat.json` (pauses, durées) et
  `<nom>-enchere-bilan.json` à la fin. Les champs bruts disent, à la première vraie coupure, ce que la documentation ne dit pas.
- Sur la machine, archivés et copiés : `seance/reprise/demarrages.jsonl`, `decisions.jsonl`, `relances.jsonl`, les journaux de
  chaque relance, `seance/coupures.jsonl`, la ligne `COUPURE` du journal.
- Le fichier de la location : le mode, l'enchère, l'enchère maximale, le `min_bid` au moment de louer, le prix fixe de l'offre,
  le facteur du disque arrêté, l'heure d'une relève.
- **La dépense réelle relue chez Vast** après la séance (`pod/depense_reelle_vast.py`, lancé par le lanceur, puis le
  lendemain à la main) : heures de carte et de disque facturées, bande passante, comparées aux heures d'horloge, aux pauses
  et à l'enchère de chaque intervalle.
- Tout le reste de la télémétrie de l'atelier, inchangé (profil, décomposition du temps, journaux complets).

### 10.6 Les commandes exactes (remplacent le § 6 pour une location en enchère)
```
bash pod/lfm2-gardee-mac.sh --verifier
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --interruptible --enchere 0.80 --enchere-max 1.00 --disque 80 --ram-min-gio 64 --shm-gio 32 --volume-descendant-go 55 --trafic-pire-max 3.3 --plafond-seance 15.5 --plafond 1.80 --budget-min-min 200 --credit-min 14 --exclure-machines 154066 --chercher-seulement --nom lfm2-gardee-$(date +%Y%m%d-%H%M)
# la même sans --chercher-seulement, seulement après le oui d'Amir pour 15,5 $ au plus
VAST_RACINE=https://cloud.vast.ai bash pod/lfm2-gardee-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json &
tail -f ~/.cache/agent-sous-charge/seances/<nom>-enchere.jsonl     # pauses et reprises
VAST_RACINE=https://cloud.vast.ai python3 pod/depense_reelle_vast.py --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json   # le lendemain aussi
```
Le reste (suivi par `sur-machine.sh`, lots, relecture, `juger`) : le § 6 tel quel.

## 11. Amendement du 26/11 au soir : prix fixe sur l'hôte de Washington (remplace le § 10 et la ligne de location du § 6)
Oui d'Amir le 26/11 vers 22 h : « Oui, Washington », à la question « Je prépare LFM2 gardée sur la H100 de Washington à
1,79 $/h (≈ 1,2 $) ? ». Pourquoi : plus aucune H100 japonaise depuis le 24/11 ; l'enchère du § 10 a été évincée deux fois
pendant le chargement de l'image (0,04 $, `CARTE.md`). Le protocole de mesure, la règle de lecture et la télémétrie de
l'atelier ne changent pas ; la location est à prix fixe (pas d'enchère, pas de coupure).

- **L'hôte**, relu sans louer le 26/11 à 22 h 03 : machine 158166, Washington, vérifiée, offre jusqu'au 30/11, **1,809 $/h**
  avec 80 Go de disque (0,20 $/Go/mois), 32 vCPU, 126 Go de RAM, 88 Go de disque libre, **588 Mbit/s** et **fiabilité
  0,9617**. Ces deux derniers points sont sous les filtres de `louer_vast.py` (1 000 Mbit/s, 0,98).
- **Les deux filtres assouplis pour cette location seule, et la machine imposée** : `--reseau-min-mbit 550 --fiabilite-min
  0.95 --machine 158166` (filtres bornés dans le script à 300 Mbit/s et 0,90 au plus bas ; `--machine` écarte toute autre
  machine, pour que l'assouplissement ne retienne pas un autre hôte ; relevé bloquant de Sol ; test
  `test_reseau_et_fiabilite_assouplis_pour_une_location`). Ce que ça coûte, dit tel quel :
  (1) le réseau : 55 Go descendants au pire (§ 10.2) prennent au minimum théorique ≈ 12,5 min à 588 Mbit/s (≈ 7,3 min à
  1 000) ; le débit réel (registre de l'image, Hugging Face) n'est pas garanti. L'image (≈ 30 Go) se tire avant le SSH, d'où
  `--attente-max-s 1800` (30 min au lieu de 15) ; sans SSH à 30 min, l'instance est détruite (vérifié) : rien n'a encore été
  produit, rien n'est perdu. LFM2 brut (16,7 Go, ≈ 3,8 min au minimum théorique) a 20 min dans `pod/atelier/candidats.sh` ;
  au-delà, la séance ferme proprement, « invalide ». La copie finale dépend du débit montant vers le Mac, pas de ces 588 ;
  sa fenêtre et sa preuve sont bornées comme toujours, et sans preuve la machine s'arrête sans se détruire (§ 10.4, ligne 5 bis).
  (2) la fiabilité : une panne de l'hôte reste possible. La garde arrête l'instance si l'API répond, et ne la détruit jamais
  sans copie ; si l'hôte ou l'API ne répond plus, rien ne garantit l'arrêt ni la conservation du disque : la séance peut être
  perdue (pas de relance automatique), et ce qui a déjà été copié vers le Mac (copie continue toutes les 90 s) reste. La
  mesure elle-même n'en dépend pas (mêmes passages, mêmes contrôles, mêmes robots).
- **Les plafonds** : ceux du § 4, sauf `--plafond 1.85` (prix de l'offre 1,809 $/h). Réserve calculée par le script : 2,88 $
  (trafic au pire 0,31, disque arrêté 48 h 1,07, robots 1,50 forfaitaires) ; `--plafond-seance 7.2` paie donc **143 min** de
  location, au-dessus des 135 exigées (`--budget-min-min 135`). Le calme gardé part si tout ce qui le précède, attente de
  l'image comprise, a pris au plus 143 − 17 − 33 = 93 min. `--credit-min 5.7` (crédit relu 31,78 $).
- **Attendu ≈ 1,6 $** : carte ≈ 45 min (30 min de séance mesurés sur un hôte rapide, et une marge de ≈ 15 min pour le réseau, estimée, non mesurée) à 1,809 $/h, 1,36 $ ; robots
  0,30 $. **Au pire nominal** 143 min × 1,809 $/h = 4,31 $ et 0,60 $ de robots, ≈ 4,9 $ ; **7,2 $** si en plus la copie
  finale échoue et que le disque reste arrêté 48 h.
- **Projet** : ≈ 392,2 $ (0,04 $ des deux enchères comprises) ; ≈ 393,8 $ attendus après cette séance, 399,4 $ au pire.

```
bash pod/lfm2-gardee-mac.sh --verifier
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --disque 80 --ram-min-gio 64 --shm-gio 32 --volume-descendant-go 55 --trafic-pire-max 3.3 --reseau-min-mbit 550 --fiabilite-min 0.95 --machine 158166 --attente-max-s 1800 --plafond-seance 7.2 --plafond 1.85 --budget-min-min 135 --credit-min 5.7 --exclure-machines 154066 --nom lfm2-gardee-$(date +%Y%m%d-%H%M)
VAST_RACINE=https://cloud.vast.ai bash pod/lfm2-gardee-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location ~/.cache/agent-sous-charge/seances/<nom>-machine.json &
```
Le suivi, la copie, les lots, la relecture et `juger` : le § 6 tel quel.
