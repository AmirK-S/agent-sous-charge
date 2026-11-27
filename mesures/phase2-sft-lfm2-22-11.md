# Phase 2 du 22/11 : pourquoi suffix k = 4 ralentit LFM2 brut à 963 clients/min, et ce que change le témoin tenu

> Analyse sans GPU, 0 $, rien loué, rien poussé. Archive de la location 1 du 22/11 :
> `~/.cache/agent-sous-charge/seances/sft-lfm2-20261122-0356.finale/seance/` (notée `S/`, l'atelier `A/` = `S/atelier/`).
> Les deux essais : `A/essais/s2-lfm2-x3-brut-01-963/` (le témoin, sans spéculation) et `A/essais/s2-lfm2-x3-suffix4-01-963/`
> (suffix, k = 4), même grille, même trafic (graine 7301117, R l. 7), 3 instances sous MPS, routeur à 6 processus.
> Outil : `outils/analyse_phase2.py` (test `charge/tests/test_analyse_phase2.py`, 18 verts). Tous les chiffres sont pris
> **sur la fenêtre de mesure seule** (150 s, de 305,7 à 455,7 s du journal pour le témoin, de 306,1 à 456,1 s pour suffix),
> sauf les séries dans le temps (§ 6), dites telles. Résultat complet et petits extraits copiés dans le dépôt :
> `mesures/phase2-sft-lfm2-22-11/` : `resultats-analyse.json` (noté **R**, cité par numéro de ligne), `extraits-journaux.txt`
> (noté **J**), `extraits-vllm.txt` (code de vLLM 0.32, noté **V**), `analyse-brut.txt`, `analyse-suffix4.txt`.
> « Mesuré » = nos fichiers ; « projeté » = calcul sur ces mesures avec une hypothèse écrite ; « non mesuré » = rien ne le dit.

## 1. En bref

**Hypothèse principale : avec suffix, le temps se perd dans le cœur moteur, pas sur la carte.** Ce qui est démontré :
dans vLLM 0.32, suffix coupe l'ordonnancement asynchrone (« Async scheduling not supported with suffix-based speculative
decoding and will be disabled », J l. 60, `vllm.log` l. 13 ; la règle : V `config/vllm.py` l. 1597-1610). Le travail
processeur d'un pas ne se recouvre donc plus avec le calcul du pas précédent. Ce qui est mesuré ensuite :

- **la carte attend** : 54,8 % d'utilisation et 453 W avec suffix, contre 98,6 % et 670 W pour le témoin (R l. 2138 et
  2141 ; R l. 887 et 890). La carte n'est pas occupée en continu ; la part de la vérification dans le ralentissement n'est pas isolée ;
- **le pas s'allonge** : 60 à 63 ms au lieu de 22 à 23 ms (période p50, R l. 1278 à 1426 et l. 39 à 187), et sa durée
  croît avec le lot (droite : +0,27 à +0,43 ms par requête en décodage, +7,5 à +7,8 ms par requête en préremplissage,
  R² 0,59 à 0,64), alors que celle du témoin dépend peu du nombre de requêtes en décodage (§ 3) ;
- **la boucle s'emballe** : un pas plus long garde plus de requêtes en cours, ce qui rallonge le pas. Après la fenêtre, deux
  instances sur trois restent collées à 85 ou 86 requêtes en décodage, pas de 130 à 175 ms, et des milliers d'appels
  attendent leur premier jeton plus de 2 s (§ 6). Pour les clients de la fenêtre (tous leurs appels, même après les 150 s),
  le premier jeton p99 passe de 0,362 à 1,89 s et le tour p95 de 8,671 à 10,889 s (`analyse-brut.txt` l. 2-3,
  `analyse-suffix4.txt` l. 2-3, reproduits par l'outil, R l. 1017 et 2286).

**Force de preuve.** Forte : l'asynchrone est coupé (code et journal), la carte est à moitié libre, le pas suffix grandit
avec le lot et pas celui du témoin. **Non isolé** : la part de l'asynchrone coupé contre celle du travail ajouté par suffix
(aucun témoin sans spéculation joué en synchrone), et dans ce travail, la part d'Arctic (l'arbre de suffixes) contre celle
du rejet, des graphes perdus et des noyaux Mamba de la spéculation : py-spy est toujours refusé (« Permission denied (os
error 13) », J l. 87). Les parts du § 3 viennent d'une régression sur les pas, pas d'un chronomètre.

**Recommandation pour la relance : retirer suffix de la phase 5.** C'est une décision prudente de budget, pas une preuve
qu'aucun k ne peut convenir : seul k = 4 est mesuré. L'asynchrone reste coupé pour tout k et le coût par requête-pas ne
baisse pas avec l'acceptation (§ 7.1) ; un k plus petit pourrait réduire les pas au-delà de 512 jetons, non mesuré. La phase
5 sert à mesurer la capacité du LFM2 entraîné : elle se joue sans spéculation, 963 puis 1 107 si 963 tient, et les ≈ 19 min
d'essai suffix (≈ 0,55 $ dans la page) sont rendues.

**Le témoin tenu précise le 21/11** : avec le routeur à 6 processus, le même service (empreinte `a570e063615f`) tient
963/min ; le routeur limitait donc bien l'essai du 21/11 (§ 8). Le prochain goulot probable du brut est la carte (§ 7.3).

## 2. Les deux essais côte à côte (fenêtre, somme ou moyenne des 3 instances)

| | Témoin (brut) | suffix k = 4 | Source |
|---|---|---|---|
| Verdict | **tenu** | **saturé** (tour p95 ≥ 10 s, 1er jeton p99) | `analyse-*.txt` l. 9 ; J l. 48-49 |
| Tour p95 / 1er jeton p99 | 8,671 s / 0,362 s | 10,889 s / 1,89 s (143 appels > 2 s, 129 tolérés) | `analyse-*.txt` l. 2-3 |
| Jetons émis par seconde (requêtes finies dans la fenêtre) | 5 839 | 5 791 | R l. 1218 et 2493 |
| Pas par seconde et par instance | 37,5 à 40,3 | 14,6 à 15,2 | R `pas` |
| Période d'un pas, p50 (p95) | 21,7 à 23,0 ms (59 à 63) | 59,8 à 62,5 ms (136 à 142) | R `pas.*.periode_ms` |
| Attente du résultat du pas (« ms » de vLLM), p50 | 0,05 à 1,5 ms | 27,0 à 28,9 ms | R `pas.*.attente_ms` |
| Requêtes en décodage par pas, moyenne | 46 à 51 | 41 | R `pas.*.requetes_en_decodage` |
| Jetons programmés par requête en décodage | 1,00 | 4,34 à 4,36 | R `pas.*.jetons_programmes_par_requete_en_decodage` |
| Jetons par pas avec brouillon (vLLM, fenêtre) | sans objet | 3,141 ; tous les pas : entre 2,57 et 3,16 ; acceptation 0,6377 | R l. 2244 |
| Pas en graphe FULL / PIECEWISE / sans graphe | 29-33 % / 55-58 % / 12-13 % | 0 % / 49-53 % / 48-51 % | R `graphes` (l. 704, 1961) |
| Carte : utilisation, puissance | 98,6 %, 670 W (relevés ≥ 99 % : 83,5 %) | 54,8 %, 453 W (aucun relevé ≥ 99 %) | R l. 887-890, 2138-2141 |
| Plafond logiciel de puissance actif | 72,4 % de la fenêtre | 48,3 % | J l. 48-49 (`thermique.sw_power_cap.part_active`) |
| Fil principal du cœur moteur (s de CPU par s) | 0,72 à 0,76 | 0,85 à 0,90 | R l. 778-810, 2029-2061 |
| Fil principal du frontal (API) | 0,49 à 0,50 | 0,45 à 0,46 | R `processeur` |
| Routeur, par processus (6) | 18 à 21 % d'un cœur | 18 à 21 % | R l. 840, 2091 |
| Cgroupe (26,88 cœurs) : cœurs consommés, périodes bridées | 6,54, 0 | 6,78, 0 | R l. 878-882, 2129-2133 |
| Cache KV : place, usage moyen, préemptions | 731 967 jetons, 6 %, 0 | 713 663 jetons, 7,5 %, 0 | J l. 54 et 64 ; R `files` |
| Temps par jeton émis p50 (p95), client | 26,0 ms (32,0) | 24,3 ms (50,7) | R l. 1024 et 2293 |

Lecture : à la médiane, suffix décode même un peu plus vite par jeton (24,3 contre 26,0 ms ; durée du décodage d'une
requête 1,25 à 1,31 s contre 1,33 à 1,47 s, R l. 2159-2195 et 908-944). Ce qu'il perd, c'est le premier jeton et la
queue : tout ce qui attend le pas suivant attend un pas 2,6 fois plus long.

## 3. Le temps d'un pas, décomposé

**Ce que mesure « ms »** (V, `v1/engine/core.py` l. 578-626, fin du chronomètre l. 622 ; chemin synchrone l. 657-696 ; chemin asynchrone l. 698-787) : vLLM chronomètre le temps pendant lequel le cœur
moteur **attend** le résultat d'un pas (`future.result()` puis, en mode synchrone, `sample_tokens`, où se font
l'échantillonnage, le rejet des brouillons et la proposition de suffix : V, `v1/spec_decode/suffix_decoding.py`). Tout le
reste du pas (planifier, préparer les entrées, lancer les noyaux, rendre les sorties au frontal) est hors de « ms ». La
période (écart entre deux pas) est donc « travail hors attente + attente ».

- **Témoin, ordonnancement asynchrone** : période p50 22 ms, attente p50 0,05 à 1,5 ms, part du temps en attente 0,17 à
  0,20 (R l. 39-187). Le processeur prépare le pas suivant pendant que la carte calcule ; il ne l'attend presque jamais.
  Droite : période ≈ 22 ms **+ (−0,03 à −0,06) ms par requête en décodage** + 3,0 à 3,5 ms par requête en préremplissage,
  R² 0,15 à 0,19 (R l. 64, 113, 162). La durée d'un pas dépend peu du nombre de requêtes en décodage (le préremplissage ajoute 3,0 à 3,5 ms par requête-pas) : elle est fixée ailleurs (§ 7.3).
- **suffix, ordonnancement synchrone** : période p50 60 à 63 ms, attente p50 27 à 29 ms, part en attente 0,45 à 0,48
  (R l. 1278-1426). Droite : période ≈ 14 à 18 ms **+ 0,27 à 0,43 ms par requête en décodage + 7,5 à 7,8 ms par requête
  en préremplissage**, R² 0,59 à 0,64 (R l. 1303, 1352, 1401). Pas de décodage pur (sans préremplissage, 168 à 189 pas
  par instance) : 15 à 20 ms + 0,25 à 0,28 ms par requête (R l. 1321, 1370, 1419).
- **Où passe chaque seconde d'une instance suffix** (contributions du modèle statistique, pas des temps chronométrés :
  les coefficients de la droite multipliés par les moyennes de la fenêtre) : partie fixe
  0,21 à 0,28 s ; requêtes en décodage 0,17 à 0,26 s ; requêtes en préremplissage 0,53 à 0,57 s (4,7 à 4,9 requêtes en
  préremplissage par pas, 15,2 pas par seconde). Les préremplissages pèsent plus de la moitié. Une requête passe environ
  deux pas en préremplissage (73 requêtes-pas par seconde pour 36 requêtes nouvelles par seconde et par instance, R
  `pas.*.requetes_en_prefill_par_pas`, `jetons_emis.*.requetes`).
- **Ce qui est processeur et ce qui est carte : indices, pas une mesure.** (a) La carte est occupée 55 % du temps avec
  suffix (§ 2) alors que les moteurs passent 45 à 48 % du temps à attendre leur pas et qu'au moins un attend 85 % du
  temps (ci-dessous) : une partie de « l'attente » de suffix n'est pas du calcul sur la carte. (b) Dans l'attente, où
  tournent l'échantillonnage, le rejet et la proposition de suffix, chaque requête en décodage coûte +0,25 à +0,33 ms par
  pas avec suffix, ≈ 0 sans (R l. 1309, 1358, 1407 contre 70, 119, 168), et chaque requête-pas de préremplissage +2,6 ms
  contre −0,9 ms. Le second écart (≈ 3,5 ms) est compatible avec la construction de l'arbre local de la requête sur tout
  son prompt (`start_request`, V `suffix_decoding.py` ; 7 142 jetons de prompt par appel en moyenne, R l. 2298), mais il
  ne lui est pas attribuable directement : `start_request` n'a lieu qu'au pas qui termine le préremplissage (V, même
  fichier : rien pour un préremplissage partiel), alors qu'une requête compte environ deux requêtes-pas. (c) Étalon
  écarté : la droite du témoin contre les jetons de préremplissage (9 à 14 ms pour 1 000 jetons, R `droite_periode_jetons_ms`,
  l. 76, 125, 174) a un R² de 0,04 à 0,09 ; elle ne permet pas de chiffrer le coût de carte de la vérification.
- **Le fil du cœur moteur** : 0,85 à 0,90 s de CPU par seconde avec suffix, 0,72 à 0,76 sans (R l. 2029-2061, 778-810).
  Ce chiffre compte aussi l'attente si le pilote CUDA attend en tournant (non vérifié) : le travail réel est entre
  « mesuré moins la part en attente » et « mesuré ». Le cgroupe n'a bridé aucune période (R l. 882, 2133) ; la machine
  est à 6 % (224 cœurs, R l. 763).

**Recoupement des trois moteurs** : avec suffix, au moins un moteur attend son pas 85 % du temps et au moins deux 45 %
(R l. 1958) ; pourtant la carte n'est occupée que 55 % du temps. Ces parts sont approchées : l'heure d'un pas est celle du
frontal, prise après le transport des sorties, et l'intervalle d'attente « [heure − ms, heure] » est un peu décalé.

## 4. Les hypothèses, une par une

| Hypothèse | Ce que disent les données | Verdict |
|---|---|---|
| **Coût de vérification des k jetons sur la carte** | Carte à 54,8 % contre 98,6 %, 453 contre 670 W (R l. 2138, 887). 4,35 jetons programmés par requête en décodage. Repère grossier : utilisation × durée / jetons émis, 0,095 contre 0,169 ms par jeton (R l. 2492, 1217) ; ce ratio mêle préremplissage, décodage et recouvrement des instances, il ne mesure pas le coût de la vérification. | **Carte non occupée en continu** (forte) ; **contribution de la vérification au ralentissement non isolée** : un calcul ou une synchronisation sur la carte qui allonge chaque pas reste possible. Réserve : sous MPS, l'utilisation compte le temps où au moins un noyau tourne, pas l'occupation des cœurs. |
| **Ordonnancement asynchrone coupé** | Avertissement de vLLM (J l. 60) ; règle dans le code : seuls EAGLE/MTP, `ngram_gpu`, `draft_model`, DSpark et DFlash le gardent (V `config/vllm.py` l. 1597-1610). Attente p50 de 1 ms à 28 ms, part en attente de 0,19 à 0,47. | **Démontré** (code et journal) ; vaut pour tout k. Sa part dans le ralentissement : non isolée (aucun témoin sans spéculation joué en synchrone). |
| **Coût processeur d'Arctic (arbres de suffixes)** | Dans l'attente : +0,25 à +0,33 ms par requête en décodage et par pas (le témoin : ≈ 0), +3,5 ms par requête-pas de préremplissage (§ 3). | **Plausible, non isolé** (moyenne). Les coûts grandissent avec les requêtes, mais sans profil on ne sépare pas Arctic du rejet, du planificateur et des noyaux Mamba ; la croissance et l'éviction de l'arbre global (10 000 requêtes) restent une piste ouverte. |
| **Graphes CUDA perdus avec la spéculation** | Capturés (« PIECEWISE=48 (largest=500), FULL=47 (largest=480) », J l. 62). **Presque jamais utilisés en FULL** : 0 à 1 pas sur 2 028 à 2 140 dans la fenêtre, contre 29 à 33 % pour le témoin ; 48 à 51 % des pas sans graphe (1 114 à 1 161 jetons en moyenne, au-delà de 512), contre 12 à 13 % (R l. 704, 1961). | **Mesuré comme facteur ; son poids n'est pas mesuré.** Les brouillons de longueur variable cassent les lots uniformes du mode FULL, et 4,35 jetons par requête poussent les pas mixtes au-delà de 512. Un k plus petit en réduirait une partie (non mesuré). |
| **Chauffe insuffisante** | Acceptation sur la fenêtre 0,6377 (R l. 2244), au moins égale à celle de tout l'essai, 0,6175 à 0,6212 (R l. 1237, 1250, 1263) ; 3,141 jetons par pas **avec brouillon** (tous les pas : entre 2,57 et 3,16), du même ordre que les 3,18 simulés au chaud (`banc/suffix-par-moteur-22-11.md` § 0) . L'évolution de l'acceptation par tranche n'est pas mesurée. | **Peu probable** (moyenne) : une acceptation de fenêtre au niveau de celle de l'essai entier ne montre pas de chauffe ratée, sans exclure une dérive après la fenêtre. |
| **Lot réduit par la place mémoire** (8,24 contre 8,4 Gio) | 713 663 jetons de cache contre 731 967 (−2,5 %, J l. 54 et 64) ; usage moyen 7,5 à 7,7 %, 0 préemption, file vide sauf l'instance 3 (0,92 en moyenne, 22 au plus) (R `files`). | **Rejetée** (forte). |
| **Désalignement avec Mamba** (mode « align ») | Deux noyaux de plus avec la spéculation (`precopy_mamba_align_fused_kernel`, `postprocess_mamba_fused_kernel`, compilés à 03:46:17 UTC, avant l'essai, J l. 67-69) ; contrôle du texte 36/36 justes (J l. 93). | **Pas de sortie corrompue** ; un coût de vitesse sur le chemin critique (synchronisations, noyaux à chaque pas) reste possible et n'est pas isolé. |
| **Le routeur ou le générateur** | Relais du routeur 2,2 ms p50, 3,0 à 3,1 ms p95, identique dans les deux essais ; 6 processus à 18-21 % ; générateur : retard d'envoi p99 3,5 à 4,1 ms sur tout le palier (R l. 955, 2206 ; `analyse-*.txt` l. 7). | **Rejetée** (forte). |

## 5. Le premier jeton et les tours lents

Décomposition du premier jeton vu par le routeur (requêtes du routeur jointes aux traces de vLLM, p50, R l. 955-987 et
2206-2238) :

| Poste, p50 | Témoin | suffix |
|---|---|---|
| Routeur : réception → relais | 2,2 ms | 2,2 ms |
| Vers vLLM (HTTP, gabarit, découpage) | 6,8 ms | 7,0 ms |
| Frontal → file du moteur | 23,0 ms | 45,8 ms |
| Préremplissage (jusqu'au premier jeton) | 84,1 ms | 167,2 ms |
| Premier jeton → premier octet au routeur | 23,7 ms | 34,7 ms |
| **Premier octet vu par le routeur** | **149 ms** | **268 ms** |

Les deux postes qui doublent sont ceux qui attendent un pas : le moteur ne prend une requête nouvelle qu'entre deux pas
(la moitié d'un pas en moyenne), puis le préremplissage dure au moins un pas complet.

Tours lents (les 5 % les plus longs, clients de la fenêtre, R l. 1038 et 2307) : 10,2 s en moyenne pour le témoin (0,57 s
de premiers jetons, 9,06 s de décodage, 340 jetons émis), 14,2 s pour suffix (2,42 s de premiers jetons, 11,26 s de
décodage, 274 jetons émis). Avec suffix, les tours lents ne sont plus seulement les longs tours : ce sont aussi ceux qui
tombent sur une instance engorgée.

## 6. La dérive au fil de l'essai (tout l'essai, tranches de 30 s, période p50 / requêtes en décodage)

Mesuré, R `pas_par_tranche_de_30_s_tout_l_essai` (l. 188 et 1427) et `premiers_jetons_par_tranche_de_30_s` (l. 1047 et 2316).
La fenêtre va de 306 à 456 s ; après elle, le trafic continue au même débit jusqu'à la fin des clients de la fenêtre.

| Début de tranche (s) | 120 | 270 | 390 | 450 | 540 | 660 | 750 |
|---|---|---|---|---|---|---|---|
| Témoin, instance 1 | 19 ms / 30 | 22 / 50 | 23 / 52 | 22 / 47 | 22 / 46 | 22 / 53 | 22 / 49 |
| suffix, instance 1 | 24 ms / 16 | 43 / 29 | 77 / 56 | 56 / 35 | 56 / 38 | 75 / 49 | 66 / 45 |
| suffix, instance 2 | 34 ms / 23 | 55 / 40 | 108 / 63 | 105 / 64 | 67 / 40 | 154 / 86 | 168 / 85 |
| suffix, instance 3 | 27 ms / 18 | 54 / 37 | 50 / 33 | 112 / 62 | 137 / 86 | 175 / 85 | 166 / 85 |
| suffix : appels au 1er jeton > 2 s | 0 | 0 | 0 | 0 | 0 | 1 533 | 1 440 |

Le témoin est plat de 210 à 810 s (21 à 24 ms). Avec suffix, le rapport « période p50 / lot moyen » reste voisin de
1,5 ms sur l'instance 1 à 120, 300 et 750 s (un rapport, pas une pente marginale), pendant que le lot grossit : c'est la boucle « pas plus
long → plus de requêtes en cours → pas plus long ». Elle ne converge plus sur les instances 2 et 3, qui restent au plafond
de 85 à 86 requêtes en décodage à partir de 540 à 660 s. Le motif ressemble à une instabilité de charge ; l'acceptation
par tranche n'est pas mesurée (§ 4).

## 7. Ce que ça implique

### 7.1 Suffix pour le LFM2 entraîné ?
Le LFM2 entraîné répondra sans doute de façon plus répétitive (réponses du 31B : 3,18 jetons par pas simulés au chaud à
3 instances, `banc/suffix-par-moteur-22-11.md` § 0, contre 3,141 mesurés ici sur le brut, aux pas avec brouillon).
Projection, avec les limites du § 3 (contributions d'une régression, pas des temps chronométrés) : si les jetons par pas
passent de 3,14 à 4 (hypothèse haute), la contribution « requêtes en décodage » baisse d'environ un cinquième (mêmes jetons,
moins de requêtes-pas), soit 0,04 à 0,06 s par seconde. **La contribution des préremplissages (0,53 à 0,57 s par seconde)
ne dépend pas de l'acceptation** : elle suit le nombre d'appels. À 1 107/min (+15 % d'appels), elle monterait vers 0,61 à
0,66 s par seconde (projeté, linéaire). Et l'ordonnancement reste synchrone pour tout k.

- **À 963 et 1 107/min, dans vLLM 0.32 : pas d'essai suffix en phase 5.** Seul k = 4 est mesuré. Un k plus grand ajoute
  des jetons vérifiés (déjà 48 à 51 % de pas sans graphe à k = 4) pour 0,33 jeton de plus par pas au mieux (k = 6 simulé :
  3,51 contre 3,18, même source). Un k plus petit (2 ou 3) réduirait les pas au-delà de 512 et le travail de proposition ;
  il garderait l'ordonnancement synchrone et donnerait moins de jetons par pas. Son bilan n'est pas mesuré : c'est le seul
  essai suffix qui aurait encore un sens, plus tard et hors de la phase 5.
- **À plus faible charge** (hypothèse, non mesurée) : le gain médian par jeton mesuré à 963/min (§ 2) laisse penser que
  suffix aiderait la latence d'un client seul ; ce n'est pas la capacité, qui est notre question.
- **Ce qui rendrait la spéculation utile ici** : une méthode qui garde l'ordonnancement asynchrone (tête EAGLE ou MTP
  entraînée, bloquée pour LFM2 dans vLLM 0.32, `banc/speculation-lfm2-22-11.md` § 1.2 ; `ngram_gpu`, gardée mais simulée à
  1,10 à 1,32 jeton par pas seulement, même fichier § 0), ou une version de vLLM où suffix la garde.

### 7.2 Le routeur suffit-il à 963 ?
**Oui, avec de la marge.** Six processus à 18-21 % d'un cœur chacun en moyenne, relais 2,2 ms p50 et
3,0 ms p95, les mêmes avec et sans suffix (R l. 840, 955, 2091, 2206). Le 21/11, un seul processus était à 100 % d'un cœur
vers 95 à 100 appels/s ; ici les instances finissent 105 à 106 requêtes par seconde au total (R `jetons_emis`).

### 7.3 Le prochain goulot du brut
**Probablement la carte.** Elle est occupée 98,6 % du temps (83,5 % des relevés à 99 % ou plus), tire 670 W pour un plafond de 700 W (R l. 892), et le plafond
logiciel de puissance est actif 72,4 % de la fenêtre (R l. 887-890 ; J l. 48). La durée d'un pas ne dépend pas du nombre de
requêtes en décodage (pente −0,03 à −0,06 ms, R l. 64, 113, 162) et les moteurs n'attendent presque pas leur résultat :
c'est la carte partagée par trois instances, sous plafond de puissance, qui rythme le service (lecture, sans profileur).
Le fil du cœur moteur suit de près (0,72 à 0,76 s de CPU par seconde, attente comprise si elle tourne), le frontal à 0,5.
Projeté : 1 107/min demande 15 % de jetons en plus à une carte déjà presque pleine ; le seuil où elle sature n'est pas
mesuré (l'utilisation à 98,6 % ne dit pas l'occupation réelle des cœurs) et seul un essai le dira.

## 8. Le récit corrigé

1. **21/11, « LFM2 x3 saturé à 963 »** (`mesures/lfm2-instances-21-11.md` § 1 et § 4.6, `CARTE.md` journal du 21/11 à
   22 h 52) : ce qui est établi, c'est que **cette configuration tient 963/min avec le routeur corrigé**. Le même service
   (empreinte `a570e063615f`, la même que l'essai x3 du 21/11 dans
   `lfm2-instances-20261121-2129.finale/seance/atelier/resultats.jsonl`, et J l. 48) fait tour p95 8,671 s, premier jeton
   p99 0,362 s, 0 panne sur 2 445 clients (`analyse-brut.txt`). Le routeur d'un seul processus limitait donc l'essai du
   21/11. Le 21/11, x3 servait 97,1 appels/s pendant 52 s, environ 95 % du besoin annoncé, pas sa totalité : on ne sait pas
   s'il aurait tenu ces 52 s-là. Le « second plafond, la carte » reste probable (§ 7.3), son seuil n'est pas mesuré. Une note
   est ajoutée en tête du fichier du 21/11.
2. **22/11, journal de la carte à 5 h 06** : « sur le brut, la vérification coûte plus qu'elle ne rapporte à cette charge »
   n'est pas soutenu : la carte était à moitié libre pendant l'essai suffix. Ce qui est démontré, c'est l'ordonnancement
   synchrone imposé par suffix ; ce qui est mesuré, c'est un pas qui grandit avec le lot. Le coût de la vérification sur la
   carte n'est pas mesuré.
3. **La projection de `banc/speculation-lfm2-22-11.md` (×1,35 à ×1,9, 1 250 à 1 780 clients/min)** ne tient pas dans
   vLLM 0.32 : elle supposait un pas au coût de la carte. Les deux études l'avaient dit comme inconnu (« si couper
   l'ordonnancement asynchrone ne coûte rien sur un moteur déjà limité par son processeur », `banc/suffix-par-moteur-22-11.md`
   § 5 ; « Le coût processeur d'Arctic (C++) n'est pas simulé », § 6). Leurs chiffres d'acceptation sont du même ordre que
   la mesure (3,18 simulés tous pas de décodage, 3,141 mesurés aux pas avec brouillon, entre 2,57 et 3,16 tous pas), ce qui
   ne suffit pas à valider la simulation.
4. **La porte 0 du moonshot pour LFM2 brut** : ouverte en exploratoire (rejeu sans robots, trajectoires du 26B imposées),
   × 1,8 du 26B (J l. 95-98, `A/tableau.txt` l. 6-9). Cela ne dit rien de la qualité ni de la capacité du LFM2 entraîné.

## 9. Limites

- Un seul essai par bras, une seule charge (963/min), rejeu sans robots du trafic de développement, modèle brut.
- py-spy refusé : aucun profil par fonction. Les parts du § 3 viennent d'une régression sur 2 182 à 2 278 pas par instance,
  observationnelle (les requêtes en décodage et en préremplissage varient ensemble ; R² 0,59 à 0,64) : ce sont des
  contributions d'un modèle, pas des temps mesurés.
- Pas de témoin sans spéculation en ordonnancement synchrone : la part de l'asynchrone coupé et celle du travail ajouté par
  suffix ne se séparent pas.
- Le CPU par fil est relevé une fois par seconde, divisé par le nombre de relevés (pas par leur durée exacte), et compte
  peut-être l'attente du pilote CUDA (attente active, non vérifiée).
- Les heures de `nvidia-smi` et de `vllm.log` sont lues comme UTC (heure de la machine louée) ; l'accord avec les séries de
  pas (montée et chute de la charge aux mêmes instants, R `pas_par_tranche…`) le confirme sans le prouver.
- L'utilisation de la carte (`nvidia-smi`) compte le temps où au moins un noyau tourne, pas l'occupation des cœurs ; sous
  MPS les noyaux des trois instances se recouvrent. « Carte occupée par jeton émis » mêle préremplissage, décodage et
  recouvrement : un repère grossier, pas un coût de vérification.
- Les tableaux de graphes CUDA sont supposés couvrir 10 s chacun (non contrôlé) ; seuls ceux entièrement dans la fenêtre
  sont comptés (2 028 à 2 140 pas sur 2 182 à 2 278).
- Les latences des clients de la fenêtre comprennent leurs appels après les 150 s (règle du verdict) ; le retard d'envoi du
  générateur porte sur tout le palier.

## 10. Pour la suite (gratuit, idée hors carte notée au brouillard)

- Mesurer Arctic sans py-spy : un crochet dans `charge/crochets_vllm.py` qui chronomètre `SuffixDecodingProposer.propose`
  et `SuffixDecodingCache.start_request` (`time.perf_counter`, une ligne par pas), comme celui des itérations. Utile
  seulement si suffix revient (autre version de vLLM).
- Pour le brut au-dessus de 963 : ce qui allège la carte (moins d'octets par pas, spéculation qui garde l'asynchrone).

## Reproduire

```
python3 -m unittest charge.tests.test_analyse_phase2
python3 outils/analyse_phase2.py ~/.cache/agent-sous-charge/seances/sft-lfm2-20261122-0356.finale/seance \
    --essai s2-lfm2-x3-brut-01-963 --essai s2-lfm2-x3-suffix4-01-963 \
    --sortie mesures/phase2-sft-lfm2-22-11/resultats-analyse.json      # ≈ 75 s sur le Mac
```
