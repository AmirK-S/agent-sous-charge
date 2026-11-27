# Séance du 21/11/2026 au soir : LFM2 à 3 puis 4 instances sous MPS, graphes jusqu'à 512 (saturé à 963 ; les graphes marchent, deux nouveaux plafonds apparaissent)

> **Précision du 22/11** (`mesures/phase2-sft-lfm2-22-11.md` § 8) : le même service x3 (empreinte `a570e063615f`), rejoué
> le 22/11 avec le routeur à 6 processus, **tient 963/min** (tour p95 8,671 s, premier jeton p99 0,362 s, 0 panne) : le
> routeur d'un seul processus limitait donc cet essai. La carte y est presque pleine (98,6 % d'utilisation, 670 W, plafond
> de puissance actif 72 % de la fenêtre) : le second plafond reste probable, son seuil n'est pas mesuré. Le reste de ce
> fichier est laissé tel qu'écrit le 21/11.

> Exploratoire : rejeu sans robots du trafic de développement, mode moteur ; la qualité n'est pas mesurée. Page de dépense
> `pod/page-depense-lfm2-instances.md`, grille `pod/atelier/grilles/lfm2-instances.yaml`, diagnostic d'origine
> `banc/diagnostic-hybrides-21-11.md`. Archive : `~/.cache/agent-sous-charge/seances/lfm2-instances-20261121-2129.finale/seance/`
> (notée `S/`, l'atelier `A/` = `S/atelier/`), comparée à la porte 0 du matin
> (`~/.cache/agent-sous-charge/seances/porte0-epinglage-20261121-0237.finale/seance/atelier/`, notée `M/`). Heures de Paris,
> sauf les journaux de vLLM et de MPS (UTC, Paris − 1 h). Moyennes prises dans la fenêtre de mesure de chaque essai (150 s,
> bornes de `rapport.json`). Analyse sans GPU, scripts jetables hors dépôt.

## 1. En une ligne
**Les graphes jusqu'à 512 font ce qu'on attendait (pas sans graphe de 35-39 % à 7-11 %, + 43 % d'appels servis par rapport
au matin), mais LFM2 sature quand même à 963 : la carte n'attend plus (640 W, 100 % d'utilisation quand elle tient), et le
routeur, un seul processus Python, plafonne à 100 % d'un cœur vers 95 à 100 appels par seconde, juste sous les 102 qu'il
faut.** x3 a servi 97 appels/s pendant les 52 premières secondes de la fenêtre, puis a basculé quand le routeur a saturé ;
x4 fait moins bien que x3. **2,19 $** (crédit 12,87 → 10,68 $), machine détruite d'elle-même après la preuve de copie,
vérifiée par l'API. Projet **≈ 360,8 $** (oui d'Amir : ≈ 2,4 $ attendus, 5,80 $ au plus).

## 2. La location
Vast 61855326, hôte 154060 (Japon, le même que les deux séances du 21/11), 1,5933 $/h, louée à 21 h 29, détruite d'elle-même
après la preuve de copie vérifiée vers 22 h 52 (vérifié par l'API). Test de chaleur : 62 °C, 700 W, sain. Atelier ouvert en
25 min. Témoin, x3 et x4 joués comme prévu (chemin attendu de la page : x3 saturé, donc x4 joué), sans rejeu. Le banc écrit
2,17 $ de location à la fermeture de l'atelier (`S/depense.json`) ; le crédit lu après destruction dit 2,19 $.

## 3. Les essais (fenêtre 150 s ; « matin » = porte 0, `M/`)
| Essai | Débit | Verdict | Appels servis/s | Jetons émis/s | Pas sans graphe | Puissance moy. | Plafond logiciel de puissance | CPU du routeur | Raccrochés |
|---|---|---|---|---|---|---|---|---|---|
| 26B témoin, soir | 535 | **tenu** | 56,8 | 3 818 | 8 à 11 % | 629 W | 23 s | 53 % | 0 |
| LFM2 x3, MNS 96 | 963 | saturé | **80,2** (97,1 sur 0-52 s) | 4 313 (5 264 sur 0-52 s) | 7 % | 558 W (640 W sur 0-52 s) | 43 s | 92 % (99 % après 60 s) | 1 695 / 2 467 |
| LFM2 x4, MNS 72 | 963 | saturé | 70,0 | 3 623 | 10 à 11 % | 567 W | 74 s | 100 % | 1 537 / 2 474 |
| 26B témoin, matin | 535 | tenu | 56,8 | 3 818 | 8 à 10 % | 638 W | 42 s | 53 % | 0 |
| LFM2 x2, MNS 64, matin | 963 | saturé | 55,9 | 2 658 | 35 à 39 % | 382 W | 1,6 s | 98 % | 2 132 / 2 461 |
| LFM2 x2, MNS 64, matin | 837 | saturé | 56,7 | 2 818 | 32 à 34 % | 408 W | 1,6 s | 95 % | 1 814 / 2 147 |

Sources : appels et jetons, `A/services/<service>/service-N/traces-*.jsonl` (requêtes finies dans la fenêtre) ; pas sans
graphe, somme des tableaux « CUDAGraph Stats » des `vllm.log` ; puissance et utilisation, sondes de 1 s de
`A/essais/<essai>/journal.jsonl` (`src` carte) ; plafond de puissance, écart du compteur « SW Power Capping » de
`thermique.jsonl` sur la fenêtre (≈ 145 s) ; CPU, sondes `cpu` du même journal (processus et enfants, `charge/sondes.py`
l. 331) ; raccrochés, `analyse.txt` l. 2 et `rapport.json`. Besoin à 963/min : ≈ 102 appels/s (6,37 appels par client,
diagnostic § 1.1), soit ≈ 5 400 jetons émis/s avec les réponses de LFM2 (53 à 54 jetons par appel dans les traces de x3).

## 4. Lecture

### 4.1 Le débit servi, contre le besoin
- **Par instance** : x3, 26,3 à 27,0 appels/s et 1 427 à 1 454 jetons/s ; x4, 17,3 à 17,8 appels/s et 889 à 944 jetons/s ;
  le matin, x2, 27,7 à 28,6 appels/s. Le 26B : 27,8 à 29,1 appels/s par instance, 4 jetons par conversation et par pas
  (MTP), LFM2 1,00 partout.
- **Au total** : x3 sert 80,2 appels/s, 79 % du besoin ; x4, 70,0, 69 %. Le matin, x2 en servait 55,9.
- **x3 a tenu le besoin un moment** : de 0 à 52 s dans la fenêtre, 97,1 appels/s servis, 5 264 jetons/s, file du moteur
  p90 0,00 s, temps par jeton p50 23 ms, 640 W, utilisation 100 %, routeur à 79 %. Puis, vers 55 s (21 h 26 min 15 s UTC),
  bascule : 69,6 appels/s, 504 W, routeur à 99 % jusqu'à la fin.
- **x4 fait moins bien que x3** : plus de pas au total (140/s contre 125/s) mais moins de conversations par pas (24 à 27
  contre 34), donc moins de jetons ; le cache, plus petit (194 326 jetons par instance, `vllm.log` de x4 l. 53, contre
  731 967 pour x3, l. 53), garde un peu moins de préfixes (taux de hits 95-96 % contre 97,2-97,8 %), d'où 262 jetons de
  prompt recalculés par appel contre 170 (`rapport.json`, `tokens`), et des pas mixtes deux fois plus gros (564 à 594
  jetons de préremplissage contre ≈ 280).

### 4.2 La carte : pleine quand le trafic passe
- **x3 et x4 chargent la carte comme le 26B** : 100 % d'utilisation 70 % (x3) et 81 % (x4) des secondes, 620 à 640 W en
  moyenne quand l'utilisation est ≥ 95 %, contre 629 à 638 W pour le 26B. Le matin, x2 : 53 à 62 % d'utilisation, 382 à
  408 W. La carte qui « attendait » le matin n'attend plus.
- **Le plafond de puissance mord** : compteur « SW Power Capping » 43 s sur 148 (x3) et 74 s sur 142 (x4, fréquence SM
  jusqu'à 1 500 MHz, `thermique.jsonl`), contre 1,6 s le matin ; le 26B qui tient en a 23 à 42 s. Ni ralentissement
  thermique, ni frein matériel (compteurs à 0), 61 à 65 °C au plus (`analyse.txt` l. 6).
- **Ce qui la remplit, une lecture et non une mesure** : un pas de décodage pur de LFM2 coûtait 5 à 7 ms le matin (p50 des
  écarts entre pas, `iterations-*.jsonl`), soit le temps de lire ses 15,56 Gio de poids (`vllm.log` l. 36) à ≈ 3 To/s,
  près du maximum de la mémoire d'une H100. Avec ≈ 34 conversations par pas et un MoE à 32 experts (« E=32 », l. 49 du
  journal du matin), presque tous les experts servent à chaque pas : chaque pas relit presque tout le modèle, pour un seul
  jeton par conversation. À trois instances, le même pas passe à 12 ms (p50), à quatre 12 à 14 ms : les instances se
  partagent la bande passante, elles ne l'additionnent pas, et chacune relit ses propres poids. C'est cohérent avec x4 < x3
  et avec l'utilisation mémoire de `nvidia-smi` (37-44 % le matin, 68 % ce soir, 72-73 % pour le 26B), mais une
  décomposition au profileur manque (py-spy toujours refusé, « Permission denied (os error 13) »,
  `A/essais/l2-lfm2-x3-mps-g512-01-963/pyspy-moteur_1-9537.txt`).

### 4.3 Les pas de vLLM et les graphes
- **Les graphes jusqu'à 512 sont capturés** : « PIECEWISE=51 (largest=512), FULL=15 (largest=96) » pour x3
  (`A/services/l2-lfm2-x3-mps-g512-20261121-211859/service-1/vllm.log` l. 49), FULL=12 (largest=72) pour x4 (même ligne de
  son journal), contre « PIECEWISE=19 (largest=128), FULL=11 (largest=64) » le matin
  (`M/services/p0-lfm2-x2-mps-20261121-025427/service-1/vllm.log` l. 49). Capture en 6 s, 0,27 Gio réels contre 0,19 Gio
  estimés (+ 29 %, l. 69-70).
- **Et utilisés** : pas sans graphe de 35-39 % à 7 % (x3) et 10-11 % (x4) ; tous font plus de 512 jetons (minimum 513 à 515
  dans les tableaux de la fenêtre), contre un minimum de 129 le matin. Les pas mixtes ordinaires (180 à 220 jetons) passent
  en « PIECEWISE » (37 % des pas en x3).
- **Durées, par écart entre deux pas** (horodatage du frontal, attribution approximative, diagnostic § 1.3) :

| | x2 matin (963) | x3 | x4 | 26B soir |
|---|---|---|---|---|
| Pas par seconde et par instance | 37 à 39 | 41 à 42 | 33 à 39 | 31 à 32 |
| Conversations en décodage par pas | 34 à 35 | 34 | 24 à 27 | 19 à 20 |
| Jetons par pas (préremplissage + décodage) | 150 à 159 | 157 à 159 | 184 à 201 | 211 à 232 |
| Pas mixtes (préremplissage et décodage) | 50 à 53 % | 44 % | 27 à 30 % | 52 à 54 % |
| Pas de décodage pur, p50 | 5,1 à 5,9 ms | 11,9 à 12,5 ms | 11,6 à 14,0 ms | 21,7 à 22,2 ms |
| Pas mixte, p50 | 30,2 à 30,7 ms | 24,5 à 25,7 ms | 40,8 à 41,4 ms | 38,0 à 38,4 ms |
| Temps par jeton émis, p50 (traces) | 28,7 à 29,2 ms | 24,3 à 25,7 ms | 40,8 à 41,7 ms | 10,0 à 10,3 ms |

  Les graphes ont fait baisser le pas mixte (30 → 25 ms), mais le pas de décodage pur a doublé (5-6 → 12 ms), ce que le
  partage de la carte explique (§ 4.2). Le coût fixe de ≈ 38 ms par pas mixte du diagnostic a disparu en grande partie ;
  ce n'était donc pas le seul frein.

### 4.4 Le processeur, le routeur et MPS
- **Le routeur sature, pas les instances** : un seul processus uvicorn (`charge/routeur.py` l. 219-220), parseur HTTP h11
  en Python pur (`A/services/l2-lfm2-x3-mps-g512-20261121-211859/routeur.log` l. 39, « h11_impl.py »). Son CPU monte avec la
  charge (x4 pendant la chauffe : 47 % à 42 appels/s, 66 % à 72, 75 % à 90) et se bloque à 100 % d'un cœur à partir de
  ≈ 95 à 100 appels/s, pour le reste de l'essai. Le 26B à 56,8 appels/s le tient à 53 %, ce qui donnerait ≈ 95 % à
  102 appels/s même pour son trafic.
- **Ce que ça fait** : en x3, de 0 à 52 s, les clients attendent en moyenne 12 à 18 premiers jetons, autant que le routeur
  en voit. Après 60 s, le routeur ne lit plus les requêtes qu'en rafales : ≈ 3 s à 200-400 requêtes/s, puis 6 à 8 s à
  presque 0, pendant que le générateur continue d'envoyer 50 à 150 requêtes/s à l'heure (retard d'envoi p99 6 ms,
  `analyse.txt` l. 7). Certaines secondes, les trois moteurs ne font **aucun pas** (71 s après le début de la fenêtre, puis
  82 et 94 s) alors que plusieurs centaines de clients attendent. En moyenne sur la fenêtre, 348 appels attendent leur
  premier jeton côté client, 84 côté routeur (x3) ; 565 contre 126 en x4 ; 699 contre 339 le matin (x2 963). Le premier
  jeton p50 est de 0,43 s au routeur et de 4,61 s au client (x3, appels finis) : l'essentiel de l'attente est **avant** que
  le routeur lise la requête (l'heure « recue » est prise à l'entrée du gestionnaire, `charge/routeur.py` l. 114-116).
  Le diagnostic du matin n'avait mesuré que le relais après lecture (1,3 à 4,8 ms) et ne pouvait pas le voir.
- **Les instances** : 110 % de CPU par instance (frontal et cœur moteur réunis) en x3, 90 % en x4, contre 158 % pour le
  26B : rien n'indique un cœur moteur saturé. Le générateur reste à 70-82 % sur quatre processus, chaque travailleur à
  16-20 %. Pas de détail par processus ou par fil (`CHARGE_DETAIL_PROCESSUS` réservé à la clôture).
- **MPS** : aucune ligne du serveur MPS pendant l'essai x3 (21:22 à 21:34 UTC, 0 ligne dans
  `A/mps-log/20261121-213458-avant-arret/server.log`) ; les erreurs de ce fichier (l. 3014-3032) sont l'arrêt du service.
  Au démarrage, des « User did not send valid credentials » et « No CUDA context is current » sans effet (déjà là pour le
  26B qui tient). **En x4, cinq refus de mémoire pendant l'essai** (« CUDA_ERROR_OUT_OF_MEMORY from cuMemAlloc_v2 »,
  `A/mps-log/20261121-215110-avant-arret/server.log` l. 3259-3263 ; « memory allocation failed with OOM … free: 88014848 »,
  `A/services/l2-lfm2-x4-mps-g512-20261121-213458/service-2/vllm.log` l. 5999), rattrapés par l'allocateur de PyTorch
  (avertissement, aucun plantage, 0 préemption) : la carte était pleine à 88 Mo près, comme la page le craignait.

### 4.5 Les 27 erreurs d'agent
- **Ni le format d'appel d'outil, ni le gabarit** : ce sont des erreurs HTTP du routeur. Sur tout l'essai x3, 96 appels en
  erreur (88 « HTTP 500 : Internal Server Error », 8 « ReadError » côté client, `journal.jsonl`), autant de conversations
  « erreur_agent », dont 27 dans la fenêtre. Le routeur écrit 107 exceptions, toutes la même : `httpx.ReadError` en
  envoyant la requête à l'instance (`charge/routeur.py` l. 141, `client.send`), donc un 500 au client (`routeur.log` l. 1
  à 35). Aucune erreur côté vLLM (aucun « ERROR » dans les trois `vllm.log`).
- **Partout où le trafic oscille** : 103 en x4, 95 et 99 pour LFM2 le matin, 159 pour Granite MNS 256 ; 0 et 1 pour le 26B,
  0 pour Granite MNS 64, qui restent chargés en continu. En x3 elles tombent toutes les ≈ 10,5 s, au rythme des rafales du
  routeur.
- **Cause probable, non prouvée** : une connexion inactive refermée par le frontal de vLLM au moment où le routeur la
  réutilise. Les deux côtés gardent une connexion inactive 5 s : vLLM par défaut (`VLLM_HTTP_TIMEOUT_KEEP_ALIVE` = 5,
  `vllm/envs.py` l. 111 de la 0.32), le client httpx du routeur sans réglage (`charge/routeur.py` l. 87-88 ; 5 s par défaut
  dans la documentation d'httpx). Les rafales créent justement des connexions qui restent inactives quelques secondes.
  Correctif gratuit possible : une expiration plus courte côté routeur, ou un nouvel essai sur `ReadError` avant le
  premier octet.

### 4.6 L'hypothèse du matin, et ce qui reste
**Confirmée sur le mécanisme, insuffisante sur le résultat.** Les pas mixtes sans graphe étaient bien un frein : les
graphes jusqu'à 512 les ont presque supprimés, la carte est passée de ≈ 400 à ≈ 640 W et le service de 56 à 80 appels/s
(97 avant la bascule). Mais ce frein levé, deux plafonds arrivent ensemble, juste sous la cible :
1. **le routeur**, un seul cœur, saturé vers 95-100 appels/s (§ 4.4) ; c'est un défaut de notre banc, pas du modèle, et
   il empêche de juger **n'importe quelle** configuration à 963/min, le 26B compris ;
2. **la carte elle-même** : à 97 appels/s, LFM2 x3 tire 640 W à 100 %, comme le 26B à 535/min. Un jeton par conversation
   et par pas, des poids relus en entier à chaque pas, en BF16 : le « 1B actif » ne vaut pas grand-chose à ces tailles de
   lot, c'est le poids total qui compte (§ 4.2, lecture à confirmer au profileur).

Ce qui reste, sans chiffre inventé :
| Levier | Ce que nos données en disent | Chance |
|---|---|---|
| **Routeur à plusieurs processus** (ou le générateur qui vise les instances directement, par le même hachage de la conversation, `charge/routeur.py` l. 30) | Le choix d'instance est sans état ; le routeur est le premier plafond mesuré. Gratuit, se prépare et se teste à sec sur le Mac. | Forte de lever ce plafond-là ; nécessaire avant tout nouvel essai au-dessus de ≈ 900/min. Ne dit rien de la carte. |
| **Expiration des connexions** (§ 4.5) | 95 à 159 erreurs par essai oscillant, une seule cause dans les journaux. | Forte de supprimer les erreurs d'agent ; gain de débit négligeable. |
| **Tête de spéculation (MTP ou EAGLE) entraînée** | Seul levier qui donne plusieurs jetons par lecture des poids ; c'est ce qui fait tenir le 26B (4 jetons par pas). | La plus forte sur la carte ; demande un entraînement et sa page. |
| **Moins d'octets par pas : LFM2 en FP8 ou 4 bits** | Si la lecture des poids domine (§ 4.2), la moitié des octets allège chaque pas. Qualité inconnue, rien de mesuré pour LFM2. | Modérée ; à essayer seulement avec le routeur réparé. |
| **Moins d'instances, lots plus gros** (x2 ou x3 avec graphes, MNS plus haut) | x4 < x3 : plus d'instances relisent plus de poids. x2 avec graphes 512 n'a jamais été joué. | Modérée pour retrouver un peu ; pas un changement d'ordre de grandeur. |
| **vLLM plus récent, SGLang** | Les graphes marchent ; rien ne désigne plus le moteur logiciel comme goulot. Ni l'un ni l'autre ne répare le routeur ni ne réduit la lecture des poids. | Faible. |
| **Autre élève** | Pour un MoE à petits lots, c'est le poids total relu qui compte : un modèle plus léger au total, avec une tête de spéculation, garderait les atouts du 26B. | Non estimable sans nom ni porte 0. |

## 5. Ce que ça change
- **La porte 0 reste fermée pour LFM2 brut**, mais le verdict « saturé » est en partie celui du routeur : x3 a servi 95 % du
  besoin pendant 52 s, carte pleine. Ni oui ni non sur la carte seule tant que le routeur plafonne au même endroit.
- **Le routeur passe en tête des travaux gratuits** : plusieurs processus (ou un client qui vise les instances), l'expiration
  des connexions, et une sonde du temps entre l'envoi du client et la lecture par le routeur, pour que ce plafond ne se cache
  plus. À vérifier aussi : les plafonds du 26B (615 à 707/min, soit 65 à 75 appels/s) laissaient le routeur vers 60-70 % ;
  il ne les a probablement pas limités, mais rien ne le prouve sans cette sonde.
- **Pour un petit modèle, la suite crédible n'est plus le nombre d'instances** : c'est la spéculation entraînée et moins
  d'octets par pas, à juger sur un banc dont le routeur tient. Toute nouvelle location demande un nouveau oui d'Amir.
