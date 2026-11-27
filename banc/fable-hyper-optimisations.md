# Hyper-optimisations : diagnostic depuis les données brutes, remise en cause du moteur, solution finale (Fable, 10/11/2026, Mac, 0 $)

> Session de brainstorm « élite » demandée par Amir, puis **approfondie** à sa demande (message du 10/11 : « a deeper version of this task, not a bigger one »). La partie 0 répond à ce message ; les parties 1 à 7 exécutent la consigne réécrite (§ 0.5). Rien n'a été loué, rien n'a été dépensé. Tout ce qui est écrit [S] est lu dans un fichier brut ou une source primaire ; [C] est calculé sur le Mac (scripts cités) ; [D] vient du simulateur à événements discrets `outils/sim_ordonnanceur_fable.py`, calé sur le palier 177/min ; [H] est une hypothèse.

## 0. Réponse au message d'Amir

### 0.1 Ce qu'un professionnel de haut niveau ferait ici, et qu'on ne me demandait pas

Un ingénieur de systèmes d'inférence (ceux qui écrivent FlashAttention, SGLang, les mégakernels de Hazy Research, ou qui tiennent les résultats MLPerf d'un constructeur) ne commencerait pas par une liste d'idées. Il ferait, dans cet ordre :

1. **Décomposer la queue, pas la moyenne.** Le chiffre est fixé par le tour p95 et le premier token p99. Il irait chercher dans le journal brut **quels tours** font le p95 (combien d'appels, combien de tokens, quelle part d'attente dans la file, quelle part de préremplissage, quelle part de décodage, quelle part hors carte) et il optimiserait **ce tour-là**, pas le tour moyen. Le plan actuel raisonne sur des moyennes (pas de 47,1 ms, 2,07 appels par tour) et un facteur p95 constant de 2,15.
2. **Écrire un simulateur à événements discrets de l'ordonnanceur**, nourri par les appels enregistrés (tokens réels, longueurs réelles, enchaînements réels) et par le calendrier de Poisson, calé sur un palier mesuré et vérifié sur l'autre, **avant** de prédire l'effet d'une politique d'ordonnancement ou d'un pas plus court. Le modèle de capacité actuel est un modèle de régime moyen (loi de Little) : il ne sait pas calculer un p95 ni un premier token p99, et c'est le premier token p99 qui cède le premier.
3. **Faire la « roofline » de chaque noyau aux formes réelles** (les vraies dimensions des multiplications de matrices à un lot de 14 séquences × 4 tokens plus 200 tokens de préremplissage, les vraies formes d'attention : 10 couches à têtes de 512 sur 6 300 tokens, 50 couches à fenêtre de 1 024), et non une roofline globale « 32 Go de poids à 3,35 To/s ». C'est ce qui dit si un noyau est à sa limite ou non, et donc si un kernel maison a une place.
4. **Remettre en cause le moteur par les chiffres, pas par la réputation** : compter ce que coûte, par pas et par appel, le fait d'être un serveur généraliste en Python (ordonnanceur, hachage SHA-256 des blocs, API, gabarit Jinja, tokenisation), et ce qu'un moteur écrit pour **ce seul modèle et ce seul trafic** économiserait, en s'appuyant sur ce que les mégakernels publiés mesurent réellement (les dépôts et articles sont déjà dans `~/.cache/agent-sous-charge/sources/`).
5. **Pré-enregistrer chaque prédiction avec son incertitude et sa contre-épreuve** (ce qui, mesuré, la réfuterait), et ne garder que les idées dont la validation ne dépend ni de lui ni du demandeur.
6. **Utiliser l'observabilité gratuite déjà dans vLLM 0.32.0** avant de parler de profileur payant : `--collect-detailed-traces`, `enable_logging_iteration_details`, `cudagraph_metrics`, `enable_mfu_metrics`, les histogrammes Prometheus (file, préremplissage, décodage, tokens par itération), et le journal de service (débits, requêtes en cours, cache). Une partie est déjà dans nos `metrics-*.prom` et `vllm.log`, jamais exploitée.

### 0.2 La matière la plus brute, à la place de ce qui a été digéré pour moi

| Brut | Où | Ce qu'il contient que les comptes rendus n'ont pas |
|---|---|---|
| `journal.jsonl` des paliers 177 et 197/min | `seances/reperage-gel-h100-20261110-1306/m3-sansdrop/p177/`, `p197/` | 26 153 lignes `appel` (envoi, premier token, fin, tokens d'entrée, tokens servis par le cache, générés, morceaux), 12 565 `tour`, 14 209 `outil`, 16 449 `robot`, 5 266 `sonde` : de quoi décomposer **chaque** tour |
| `service/vllm.log` | `m3-sansdrop/service/`, `m2-mtp/service/` | toutes les 10 s : débit de préremplissage et de génération, requêtes en cours et en attente, occupation du cache, taux de succès du cache de la carte et de l'hôte ; et la configuration réellement servie (FA4, graphes CUDA, 37,32 Gio de cache, `kv lcm block sizes 32`, hachage `sha256`) |
| `metrics-avant.prom`, `metrics-apres.prom` | `m3-sansdrop/` | histogrammes complets de vLLM : temps de file, de préremplissage, de décodage, premier token, tokens par itération, succès du cache GPU et hôte, préemptions |
| `rejeu/conversations.jsonl` | `reperage-gel-h100-20261110-1306/rejeu/` | 1 482 appels avec `prompt_token_ids` et tokens générés : la forme exacte du travail |
| Source de vLLM 0.32.0 | `~/.cache/agent-sous-charge/src/vllm` | l'ordonnanceur, le proposeur MTP de Gemma 4 (`gemma4.py`, `gemma4_mtp.py`), la file à priorité, l'ordonnanceur asynchrone, le connecteur simple de l'hôte (`simple_kv_offload/`), les noyaux CuTe de FA4 |
| `config.json` de Gemma 4 31B | `~/.cache/agent-sous-charge/sources/e3-notes/` | formes exactes des couches (60 couches, 50 glissantes à fenêtre 1 024 et 16 têtes KV de 256, 10 pleines à 4 têtes de 512, K = V) |
| Dépôts et articles primaires | `~/.cache/agent-sous-charge/sources/` (`mk-main`, `cohere-megakernel`, `mpk-paper`, `papers/`) | les mesures des mégakernels (MPK, ForgeMegakernel, DeepFusionKernel, Ada-MK) et de FA3/FA4, pas leurs billets de blog |
| Documentation Hopper | livre blanc H100, guide CUDA (L2 de 50 Mo, TMA) | les plafonds physiques |

### 0.3 Les méthodes et les outils qu'il emploierait

- **Décomposition du tour depuis le journal** : pour chaque appel, `premier − envoi` (file + préremplissage + hors carte), `fin − premier` (décodage), et pour chaque tour la somme des délais d'outil ; puis tri par tour, et la décomposition **des tours au-dessus du p95**.
- **Simulation à événements discrets** (Python pur, 300 lignes) de l'ordonnanceur de vLLM : file FCFS ou à priorité, plafond de séquences, budget de tokens par pas, durée du pas = a + b × lot + c × tokens préremplis, cache de la carte en LRU avec rechargement depuis l'hôte par un lien partagé, calée sur le palier 177 et vérifiée sur 154 et 197 ; puis chaque levier seul et combiné. C'est la méthode de SCORPIO, de Sarathi-Serve et de DistServe pour comparer des politiques.
- **Roofline par noyau aux formes réelles** : octets et FLOP de chaque multiplication de matrices et de chaque attention du pas, comparés aux rendements publiés aux mêmes formes (FA3, CUTLASS, FlashInfer).
- **Les compteurs de vLLM** comme contrôle croisé (file moyenne, lot moyen, succès du cache GPU contre hôte, préemptions).
- **Lecture du code source** pour chaque mécanisme avant d'en prédire l'effet (déjà la règle de la méthode du projet).
- Sur carte, plus tard : `nvbandwidth` (le vrai débit du lien hôte), `nsys` (temps par noyau, trous), `ncu` (octets HBM contre octets demandés), `vllm bench serve`.

### 0.4 Ce qui, en dehors de lui et de moi, montrerait que le résultat est juste

1. **Le simulateur retrouve les paliers mesurés** (tour p95, premier token p50 et p99, pas, et le point de rupture) **avant** de servir à prédire : calé sur 177/min, il doit rendre 154 et 197/min sans retouche. Il le fait (§ 3.1) ; là où il s'écarte, c'est écrit.
2. **Les plafonds physiques** (bande passante STREAM, calcul crête, PCIe) : une prédiction qui les dépasse est fausse, quelle que soit la source.
3. **Les rendements publiés par des tiers aux mêmes formes** (FA3, FlashInfer, MLPerf par carte, NanoFlow, MPK, ForgeMegakernel) : une prédiction qui suppose un rendement jamais atteint par personne est marquée [H] et classée comme telle.
4. **La table des prédictions écrites avant mesure** du protocole (§ 14) : chaque chiffre de ce document y entre, et c'est la carte, à la séance R1, qui tranche.
5. **La règle figée du rejeu forcé** (§ 8) et la qualité au calme sur 360 conversations, pour la famille « mêmes réponses » : le juge est un programme écrit avant, pas une lecture.
6. **Une deuxième machine** et un dépôt public rejouable (déjà dans le protocole).

### 0.5 La consigne réécrite (plus profonde, pas plus large)

> **Mission.** Sur les données brutes du projet (journaux des paliers 154, 177 et 197/min, journal de service, compteurs Prometheus, 1 482 appels enregistrés avec leurs tokens, source de vLLM 0.32.0), sans louer ni dépenser :
> 1. **Décompose les tours qui font le p95 et les appels qui font le premier token p99**, depuis le journal brut, en file, préremplissage, décodage, délais d'outil et coût hors carte. Dis où partent les secondes de **ces** tours, pas du tour moyen.
> 2. **Construis la roofline d'un pas aux formes réelles** (multiplications de matrices et attentions, poids et cache, tête MTP et tête de sortie) et dis, ligne par ligne, ce qui est à son plancher physique, ce qui est au meilleur rendement publié, et ce qui ne l'est pas.
> 3. **Écris un simulateur à événements discrets de l'ordonnanceur**, nourri par les conversations enregistrées et le calendrier de Poisson, calé sur le palier 177 et vérifié sur les paliers 154 et 197 (critère écrit avant : tour p95 et premier token p99 à 15 % près, et le point de rupture entre 177 et 197). Sers-t'en pour chiffrer, avec son incertitude, l'ordonnancement, les tokens par pas, un pas plus court, un coût fixe plus bas, la place du cache, le lien de l'hôte, et leurs combinaisons.
> 4. **Remets en cause le moteur par les chiffres** : ce que coûte vLLM par pas et par appel (ordonnanceur, hachage, API, gabarit, tokenisation), ce qu'un autre moteur (SGLang, TensorRT-LLM, LMDeploy, MLC) ou un moteur sur mesure (mégakernel, runtime minimal) économiserait **sur notre forme et sous nos règles de latence**, d'après leurs mesures publiées et nos planchers ; conclus par un verdict chiffré et une condition de bascule.
> 5. **Ne garde que les idées que la roofline ou le simulateur savent chiffrer**, chacune avec : gain prédit et fourchette, famille (mêmes réponses exactes ou agent modifié), coût en heures de carte et en travail, risque, **ce qui la réfuterait à la mesure**, et sources primaires lues.
> 6. **Classe, et recommande une solution finale** : combinaison, ordre, cible en clients/h et en part de la limite, budget ; puis ce qui est hors de portée et pourquoi.
>
> **Contraintes inchangées** : aucune location, aucune dépense, aucune clé, données lourdes hors du Bureau ; tout dans `banc/fable-hyper-optimisations.md`, commité sur la branche, ni fusion ni push ; en français, phrases claires. Le rapport final met en tête les quatre réponses et cette consigne, puis le reste.

---

## 1. En une page

- **Le chiffre d'aujourd'hui (10 798 clients/h) n'est pas fixé par la carte.** À 177/min, la H100 lit sa mémoire à environ 40 % de sa bande passante pendant un pas et calcule à moins de 20 % de son crête ; la place du cache est occupée à 40 %. Le pas de 44 ms vaut 1,5 fois son plancher physique sans recouvrement (29,5 ms) et 2,2 fois avec (20 ms) [C, § 2.3].
- **Il est fixé par trois choses qui ne sont pas des noyaux** [S, § 2.1, § 2.2] :
  1. **le coût hors carte de chaque appel** : 0,30 s en médiane et 0,9 s au 99e centile, à charge faible comme à 177/min (rendu Jinja de 6 300 tokens et 17 outils, tokenisation, serveur d'API Python, ordonnanceur, flux HTTP). Le premier token p99, qui cède le premier dans le protocole, est fait à 85 % de ce coût, pas de la carte ;
  2. **la structure du tour p95** : 227 des 310 tours au-dessus du p95 ont **4 appels en série** (identité → fiche client → opération → réponse), donc 4 fois le coût hors carte, 3 délais d'outil, 4 décodages ;
  3. **le genou entre 187 et 197/min, qui est une rupture de la mémoire et du lien de l'hôte, pas du calcul** : la fenêtre glissante de Gemma 4 coûte environ 0,9 Go par conversation active, le cache de la carte (37,3 Gio) ne tient qu'une quarantaine de séquences et ne garde les blocs d'une conversation au repos qu'environ 4 s ; à 197/min, le cache est plein à 97 %, la carte ne sert plus que 63 % des tokens (moins que le préfixe partagé), l'hôte en sert 2 000 par appel, soit **environ 40 Go/s** demandés à un lien que E3 a mesuré à **10 Go/s**, et les requêtes s'empilent (35 à 121 en attente).
- **Le simulateur calé reproduit tout cela** (§ 3.1) et dit où sont les gains [D] : lien de l'hôte 2,5 fois plus rapide **×1,43** ; cache en FP8 **×1,55** (la place, pas la vitesse) ; coût hors carte divisé par 2,5 **×1,10** ; 4,5 tokens par pas **×1,13** ; pas raccourci de 5 ms **×1,075** ; `--max-num-seqs 24` **×1,05** ; `--kv-cache-memory` au maximum **×1,10** ; f1 **×1,075**. Et il **tue deux idées du plan** : l'ordonnanceur à échéance (**×0,95**, il sacrifie le premier token), le recalcul à la place de l'hôte (casse dès 160/min).
- **Le moteur** (§ 4) : vLLM n'est pas le goulot au sens des noyaux ; les goulots sont le lien de l'hôte, la place du cache et le chemin Python hors carte, que SGLang partage et qu'un mégakernel ne touche pas. Un runtime sur mesure gagnerait environ 9 ms par pas (**×1,13** [D]) pour des mois de travail d'expert : hors de portée. **Le hors des sentiers battus accessible, c'est de contourner le serveur** : l'agent rend le gabarit et envoie des identifiants de tokens, le serveur d'API passe en Rust ou se dédouble, et l'on traite le lien de l'hôte comme la ressource rare qu'il est.
- **Solution finale recommandée** (§ 6) : une pile « mêmes réponses » (lien de l'hôte, coût hors carte, pas plus court, f1, plafond de séquences, spéculation hybride) prédite à **×1,96 [D]**, soit environ 20 900 clients/h, que je ramène à une **cible prudente de 18 000 clients/h (45 % de P, ×10,9 sur la référence), fourchette 15 000 à 21 000**, parce que le simulateur ne modélise pas la saturation du serveur d'API au-delà de 300/min. Le FP8 réparé n'est plus la pièce maîtresse : c'est le **remplaçant** du lien si le lien ne peut pas aller plus vite. Budget : environ 60 $ de recherche et 48 $ de campagne, dans les 200 $ si la recherche conjointe à 14 paliers (25 $) est abandonnée au profit de ces essais ciblés.

## 2. Le diagnostic depuis les données brutes

### 2.1 Où partent les secondes des tours qui font le p95 (palier 177/min, fenêtre, 6 178 tours) [S, `p177/journal.jsonl`]

Méthode : pour chaque appel, `premier − envoi` est le temps jusqu'au premier token (file, préremplissage et coût hors carte) et `fin − premier` le décodage ; le reste du tour est fait des délais d'outil (0,31 s mesurés par appel d'outil) et de l'enchaînement de l'agent.

| Tours | Nombre | Appels | Premier token cumulé | Décodage cumulé | Outils et enchaînement | Tokens générés | Tokens préremplis |
|---|---|---|---|---|---|---|---|
| tous | 6 178 | 2,08 | 1,02 s (36 %) | 1,49 s (52 %) | 0,36 s (12 %) | 106 | 443 |
| autour du p50 (2,43 s) | 763 | 1,9 | 0,92 s | 1,21 s | 0,29 s | 90 | 274 |
| **au-dessus du p95 (6,11 s)** | 310 | **3,51** | **2,58 s (36 %)** | **3,76 s (52 %)** | 0,85 s (12 %) | 214 | 876 |

- **227 des 310 tours du p95 ont 4 appels**, toujours le même motif : trois appels d'outils puis une réponse (2 783 des 2 787 tours à 4 appels du palier). Les chaînes : `verifier_identite → consulter_client → consulter_credit | lister_virements | consulter_carte | lister_operations`, ou `consulter_client → lister_operations → consulter_operation`. Tous les scénarios sauf S1. Tokens générés par rang : 48, 29, 33, puis 71 pour la réponse.
- **Le tour p95 est donc une chaîne série de 4 × (coût hors carte + file + préremplissage + décodage) + 3 outils.** Le p95/moyenne de 2,15 n'est pas un bruit, c'est la forme du banc : tout ce qui raccourcit un appel (coût fixe, premier token) compte **quatre fois** dans le tour qui fait le chiffre.
- **Le premier token par appel** : min 0,117 s, p10 0,264, **p50 0,449**, p90 0,762, **p99 1,217**. Il ne dépend pas de la taille du préremplissage (rang 2, 379 tokens : 0,50 s ; rang 3, 302 tokens : 0,40 s). La part de la carte est petite : un pas (44 ms), l'attente du pas en cours (22 ms en moyenne), la file (1,68 requête en moyenne, soit environ 80 ms par la loi de Little) : **environ 0,15 s**. Les **0,30 s médians et environ 1 s au 99e centile qui restent sont hors de la carte**. La preuve que ce n'est pas la charge : à 154/min (file de 1,06), le premier token vaut 0,419 s en médiane et 0,997 s au p99, presque les mêmes.
- **Le temps par token** : 12,8 ms en médiane, soit un pas d'environ 44 ms à 3,41 tokens par pas.
- **À 197/min** (palier rejeté) : premier token p50 1,52 s, p99 3,9 s (6,19 s dans le rapport, qui compte depuis l'heure prévue) ; les tours du p95 (13,9 s) passent **11,5 s** à attendre leur premier token : la rupture est toute dans la file, avant la carte.

### 2.2 Ce que disent le journal de service et les compteurs [S, `m3-sansdrop/service/vllm.log`, `metrics-*.prom`, `m2-mtp/service/vllm.log`]

Toutes les 10 secondes, vLLM écrit ses débits, ses requêtes et son cache. Lu palier par palier :

| Palier | Préremplissage (tok/s) | Génération (tok/s) | En cours | En attente | Cache de la carte | Succès du cache de la carte | Succès de l'hôte sur le reste |
|---|---|---|---|---|---|---|---|
| 177/min (14:01 à 14:20) | 4 200 à 5 500 | 1 000 à 1 270 | 17 à 35 | 1 à 6 | 35 à 64 % | **93 %** | 50 % |
| **197/min** (14:29 à 14:46) | 4 400 à 5 900 | 1 100 à 1 250 | 25 à 45 | **35 à 121, en hausse** | **85 à 97 %** | **62 à 67 %** | **90 %** |
| 171/min, MTP seul (m2) | 5 600 à 6 400 | 1 000 à 1 150 | 36 à 44 | 6 à 7 | **80 à 93 %** | 76 à 86 % | 70 à 81 % |

Ce que ça dit :
- **La génération ne dépasse jamais environ 1 250 tokens/s**, et le préremplissage environ 6 000 tokens/s, quel que soit le palier. Au-delà, la file grossit. C'est le débit de saturation du service, et il est très bas pour une H100 : 1 250 tokens/s générés, c'est 1 250 × 32 Go de poids relus par pas / 3,41 tokens par pas… soit environ **12 Go/s de poids lus par seconde sur 3 350** quand le lot vaut 1 ; au lot réel de 14 à 30, la carte lit en tout 20 à 25 % de sa bande passante et calcule à 15 à 20 % de son crête (§ 2.3).
- **À 197/min, le cache de la carte est plein et la carte ne sert plus que 63 % des tokens d'un appel (3 960 sur 6 283), moins que le préfixe partagé (5 568).** Tout le reste vient de l'hôte : environ **2 000 tokens par appel, soit 1,9 Go**, pour 23 appels par seconde : **environ 40 Go/s** demandés au lien. Le PCIe Gen5 x16 fait 50 à 64 Go/s dans un sens en théorie, et le connecteur simple a été mesuré par E3 à **environ 10 Go/s vus par une requête** (09/11). Le journal montre les requêtes bloquées sur ce chemin : « KV fetch : waiting to start / in progress », « Deferred : 3 à 9 ».
- **Pourquoi la mémoire** : une conversation active garde, pour les 50 couches glissantes, 1 024 tokens × 16 têtes × 256 × 2 (K et V) × 2 octets × 50 = **839 Mo**, plus 82 Ko par token pour les 10 couches pleines (le préfixe partagé y est en commun). Soit environ **0,9 Go par conversation**. Dans 37,32 Gio, la carte tient **une quarantaine de séquences actives** (le journal plafonne à 45), et les blocs d'une conversation au repos survivent (place libre) / (débit d'allocation) ≈ (37 − 17 Go) / (21 appels/s × 265 tokens × 0,9 Mo) ≈ **4 s** à 177/min : assez pour l'appel suivant du même tour (0,3 à 1 s), pas pour le tour suivant (environ 30 s de réflexion du client). D'où les 50 % de succès de l'hôte à 177/min, et l'effondrement quand les séquences actives remplissent tout.
- **La boucle qui casse** : plus de requêtes → plus de séquences actives → cache plein → les conversations au repos sont évincées → chaque appel recharge 2 000 tokens → le lien sature → les requêtes attendent leur cache → encore plus de requêtes en cours. C'est un genou de mémoire et de lien, pas de calcul. Le MTP seul (m2) casse au même endroit, pour la même raison.
- Sur toute la marche (Prometheus) : temps de file moyen 1,05 s, de préremplissage 0,17 s, de décodage 1,02 s ; 2 préemptions seulement ; 256 tokens par itération en médiane ; hachage des blocs en `sha256`.

### 2.3 La roofline d'un pas aux formes réelles (177/min : 14 séquences en décodage × 4 tokens + 200 tokens de préremplissage = 256 tokens par pas) [C, `config.json` de Gemma 4 31B, `outils/modele_capacite.py`]

| Noyau ou lecture | Octets | FLOP | Temps idéal (3,35 To/s ; 1 979 TFLOP/s FP8, 989 BF16) | Rendement publié aux mêmes formes | Ce qui en reste à gagner |
|---|---|---|---|---|---|
| Poids linéaires FP8 (60 couches : 479 Mo par couche glissante, 534 par couche pleine) | 29,3 Go | 15,7 TFLOP pour 256 tokens | 8,7 ms (mémoire) ; 7,9 ms (calcul) | GEMM FP8 à M = 256 : liés à la mémoire (intensité 490 FLOP/o < 591, le seuil de la H100) ; 70 à 85 % de la bande passante atteignables (CUTLASS, ForgeMegakernel) | 1 à 3 ms |
| Tête de sortie BF16 (262 144 × 5 376), lue par la cible | 2,8 Go | | 0,85 ms | idem | FP8 de la tête : 0,4 ms (change les nombres : astérisque) |
| Cache des couches glissantes (14 × 839 Mo) | 11,7 Go | | 3,5 ms | FlashInfer 73 à 85 % ; notre pente mesurée 0,6 ms/seq pour 0,40 idéal : 67 % | environ 1 ms |
| Cache des couches pleines (14 × 515 Mo, dont 456 Mo de préfixe partagé, relu 14 fois) | 7,2 Go (dont 6,4 de préfixe) | | 2,2 ms (dont 1,9 de préfixe) | la cascade (préfixe lu une fois) rend au plus 1,9 ms ; une partie est déjà servie par le L2 (45 Mo de préfixe par couche, L2 de 50 Mo) | **0,5 à 1,9 ms : ×1,02 à ×1,04 au plus** |
| Tête MTP, 3 passes (469 M paramètres BF16 + tête de sortie 2,8 Go à chaque passe) | 2,8 + 8,5 Go | | **3,4 ms** | les trois passes sont séquentielles ; le masque par centroïdes de la tête (`gemma4_mtp.py`, `num_centroids`, `centroid_intermediate_top_k`) n'apparaît **pas** dans notre journal de démarrage : la tête de sortie entière est relue trois fois [H, à vérifier] | **jusqu'à 2 ms** si les centroïdes s'activent ou si la tête passe en FP8 |
| Attention du préremplissage (200 tokens face à 6 286) | | 1,2 TFLOP | 1,2 ms | FA3 : 75 % | 0,3 ms |
| **Total** | **62,3 Go** | **16,9 TFLOP** | **18,6 ms mémoire ; 9,1 ms calcul** | plancher à 93 % et 90 % : **29,5 ms sans recouvrement, 20,0 ms avec** | **mesuré : 44 ms** |

Le calage du simulateur (§ 3.1) répartit les 44 ms en : **ordonnée 27 ms** (poids 8,7 + tête 0,85 + tête MTP 3,4 = 13 ms idéaux ; les 14 ms d'écart sont le rendement des GEMM à petit M, les trois passes séquentielles de la tête, l'échantillonnage et le rejet, les lancements et le temps CPU non recouvert), **pente 0,6 ms par séquence** (idéal 0,40), **0,06 ms par token prérempli** (idéal 0,035 : les tokens de préremplissage voyagent dans les mêmes GEMM que le décodage et ne coûtent presque que leur calcul).

**Ce qui est au plancher et ce qui ne l'est pas** :
- au plancher ou au meilleur publié : la lecture du cache des couches glissantes (67 % contre 73 à 85 %), le préremplissage marginal (58 % du crête) ;
- pas au plancher : **l'ordonnée** (27 ms pour 13 idéaux : c'est là que vivent les 3 passes de la tête MTP, les trous entre noyaux et le CPU), et **tout ce qui est hors du pas** (le coût fixe par appel, le lien de l'hôte) ;
- hors de la carte, donc hors de la roofline : 0,30 s par appel, 4 fois par tour p95.

### 2.4 Les hypothèses du plan qui ne tiennent pas devant le brut

| Hypothèse du plan (`plan-optimisation.md`, `kernel-plan.md`) | Ce que disent les données | Conséquence |
|---|---|---|
| Le modèle de capacité trouve la limite à un lot de 40 séquences, un pas de 105 ms et 55 % de préremplissage (`debit_v15`) | Le palier validé tourne à un lot de 14 à 19, un pas de 44 ms, 27 % de préremplissage ; à 40 séquences le cache est plein et le lien sature | les gains marginaux du modèle (k_pre ×1,43, pente ×1,14) sont calculés dans un régime que la carte n'atteint jamais ; le modèle ignore le genou |
| « Le premier poste n'est pas spécialisé, c'est le préremplissage » (§ 6.4) | 12 des 44 ms ; les tokens de préremplissage sont presque gratuits (GEMM liés à la mémoire à M = 256) | `--max-num-batched-tokens 8192` : ×1,02 [D], pas ×1,11 |
| L'ordonnanceur à échéance (d) : ×1,02 à ×1,08 | **×0,95** [D] : servir d'abord les tours les plus vieux retarde les premiers tokens des tours neufs, et c'est le premier token p99 qui cède | écarté ; toute politique doit protéger le premier token (FCFS à l'admission le fait déjà) |
| Le kernel de préfixe lu une fois (a) : ×1,07 à ×1,15 | le préfixe relu vaut 1,9 ms par pas si tout vient de la HBM, moins avec le L2 | **×1,02 à ×1,04 au plus** |
| Le FP8 réparé : ×1,08, « tout le gain vient de la place » | juste sur la cause, faux sur l'ordre de grandeur : la place est le genou | **×1,55** [D], mais un lien plus rapide fait la même chose pour 0 $ de kernel (§ 3.3) |
| facteur p95 constant de 2,15 | il vient des tours à 4 appels en série | les leviers sur le coût par appel pèsent quatre fois sur le chiffre |
| Le préchargement depuis l'hôte « inutile par le calcul » (kernel-plan § 7.5) | l'hôte sert 220 tokens par appel à 177/min et 2 000 à 197/min ; c'est lui qui casse | le lien de l'hôte est la première ressource à mesurer |

## 3. Le simulateur, son calage et ce qu'il dit

### 3.1 Ce qu'il simule et ce qu'il retrouve [D, `outils/sim_ordonnanceur_fable.py`]

Il rejoue les **3 740 conversations du journal du palier 177** (tours, appels, tokens préremplis et générés, délais d'outil, écarts entre tours, tout mesuré), avec des arrivées de Poisson au débit voulu, et simule le service : coût hors carte par appel tiré de la distribution mesurée à 154/min (premier token moins 90 ms de carte : p50 0,31 s, p99 0,88 s), file FCFS, admission dans la limite de `--max-num-seqs` et d'un budget de 4 096 tokens par pas, pas = **27 ms + 0,6 ms × séquences en décodage + 0,06 ms × tokens préremplis**, acceptation du MTP par position (90,4 / 79,6 / 71,3 %), cache de la carte de 37,32 Gio en LRU avec 0,9 Go par conversation, rechargement depuis l'hôte par un lien FIFO de **10 Go/s** quand les blocs ont été évincés.

| | Mesuré | Simulé |
|---|---|---|
| **177/min** : tour p50 / p95 | 2,43 / 6,11 s (6,36 dans le rapport) | 2,72 / **6,40 s** |
| premier token p50 / p99 | 0,449 / 1,217 s | **0,47 / 1,14 s** |
| pas | 44 ms | 43 ms |
| 154/min : tour p95 ; premier token p50 / p99 ; pas | 5,49 s ; 0,42 / 1,00 s ; 40,6 ms | 5,91 s ; 0,46 / 1,11 s ; 39,7 ms |
| 187/min | non joué | tour p95 6,57 s, premier token p99 1,23 s : tient |
| **197/min** | tour p95 13,9 s (17,2), premier token p99 3,9 s (6,19), 35 à 121 requêtes en attente | **casse** : tour p95 47 s, premier token p99 16,7 s, lien saturé |
| Agent allégé à 196/min (conversations du palier 196, même calage) | tour p95 5,39 s ; premier token p99 1,03 à 1,14 s | 4,95 s ; 1,19 s |
| Limite de la base (règle du § 6 : plus petit franchissement) | 10 798 | **10 622** (graine 2 : 10 827) |

Le critère écrit d'avance (15 % sur le p95 et le p99, le genou entre 177 et 197) est tenu, sauf que le simulateur **casse plus fort** que la carte à 197 (la carte s'est dégradée en 10 minutes de fenêtre, le simulateur diverge). Deux écarts connus : le lot simulé (12) est sous le lot déclaré par vLLM (19), qui compte aussi les requêtes en attente de leur cache ; et le coût hors carte est supposé indépendant de la charge, ce qui est vrai jusqu'à 200/min (0,42 s à 154, 0,45 à 177) mais **inconnu au-delà** : le serveur d'API Python est un seul processus.

### 3.2 Chaque levier seul [D ; limite de la base 10 622 ; incertitude d'une graine à l'autre : 2 %]

| Levier | Ce qu'il change dans le simulateur | Limite | Gain | Famille | Ce qui le réfuterait à la mesure |
|---|---|---|---|---|---|
| **Cache en FP8** (FP8 réparé, ou FP8 tel quel si son surcoût est petit) | octets par conversation ÷ 2 | 16 468 | **×1,55** | astérisque (nombres changés) | palier à 240/min avec le cache en FP8 qui casse quand même ; K4 |
| **Lien de l'hôte 25 Go/s** (connecteur natif à copies groupées, ou réglage du simple) | lien 10 → 25 Go/s | 15 160 | **×1,43** | mêmes réponses | `nvbandwidth` ou `simple_kv_offload_load_blocks` par palier sous 15 Go/s atteignables ; palier 220 qui casse |
| Lien 50 Go/s | | 15 412 | ×1,45 | | le lien n'est plus le genou au-delà de 25 |
| FP8 de vLLM **tel quel** (place ×2, +50 tokens recalculés, pas +3 ms) | | 14 483 | ×1,36 | astérisque | le pas réel avec FP8 à 64 séquences coûte plus de 3 ms de plus (mesuré −13 % sur le moteur sans MTP, mais le genou y était ailleurs) |
| **Coût hors carte ÷ 2,5** (ids de tokens envoyés par l'agent, serveur Rust, 2 serveurs d'API) | 0,31 → 0,12 s en médiane | 11 724 | **×1,10** | mêmes réponses (mêmes tokens) | premier token au palier zéro qui reste au-dessus de 0,2 s |
| **`--kv-cache-memory` 42,57 Gio** (ce que propose `vllm.log` au lieu de 0,92) | place +14 % | 12 012 | **×1,10** | mêmes réponses | dépassement de mémoire au pic d'activations (le journal dit 3,7 Gio de pic) ; à 0,95 : ×1,10 aussi dans le simulateur |
| **4,5 tokens par pas** (suffixes + MTP) | τ 3,41 → 4,5 | 12 012 | **×1,13** | mêmes réponses (vérification gloutonne exacte) | acceptation mesurée sous 4,0 |
| **Pas − 5 ms** (ordonnancement asynchrone, `xxhash`, graphes complets, centroïdes de la tête) | ordonnée 27 → 22 ms | 11 414 | ×1,075 | mêmes réponses | banc des pas : ordonnée inchangée |
| **f1** (`--prefix-cache-retention-interval 32`) | 32 tokens préremplis de moins par appel | 11 419 | ×1,075 | mêmes réponses (rejeu forcé) | tokens recalculés par appel inchangés |
| **`--max-num-seqs 24`** | plafond 64 → 24 | 11 109 | ×1,046 | mêmes réponses | palier rejoué : la file explose avant le genou |
| `--max-num-seqs 32` | | 10 845 | ×1,02 | | |
| `--max-num-batched-tokens 8192` | | 10 831 | ×1,02 | | |
| Préremplissage 2 fois plus rapide (c ÷ 2) | | 12 010 | ×1,13 | — | **aucun levier connu** : les GEMM à M = 256 sont liés à la mémoire ; c'est un plafond, pas une idée |
| **Ordonnanceur à échéance (EDF)** | priorité = prévu + 10 s | 10 058 | **×0,95** | | **écarté** |
| Recalculer la partie propre au lieu de recharger depuis l'hôte | plus de lien, préremplissage + partie propre | casse dès 160/min | **—** | | **écarté** : l'hôte est indispensable |
| Agent allégé (conversations du palier 196) | forme d'E1 | 13 680 | ×1,29 | agent modifié | déjà mesuré ×1,11 à ×1,16 : le simulateur est optimiste ici (ses conversations viennent d'un palier plus chargé) |

Sensibilité aux hypothèses les moins sûres : lien à 7 Go/s, base ×0,99 ; lien à 15, ×1,22 ; octets par conversation × 1,3, ×0,88 ; × 0,8, ×1,20 ; cache de 42,6 Gio, ×1,10. **Le genou est gouverné par trois nombres, à mesurer en R1 avant tout** : le débit effectif du lien, les octets réellement gardés par conversation, la place du cache.

### 3.3 Les combinaisons [D]

| Pile | Limite | Gain | Au dernier débit tenu |
|---|---|---|---|
| Pile gratuite (Mac, 0 $) : coût hors carte ÷ 2,5 + cache 42,6 Gio + `max-num-seqs 24` + f1 + pas − 5 ms | 13 512 | **×1,27** | |
| Pile gratuite + lien 25 Go/s | 14 478 | ×1,36 | |
| Lien 25 + FP8 | 17 129 | ×1,61 | |
| Lien 25 + FP8 + coût hors carte ÷ 2,5 | 17 632 | ×1,66 | |
| **Mêmes réponses, tout** : lien 25 + coût hors carte ÷ 2,5 + pas − 5 + τ 4,5 (+ EDF, sans effet ici) | **20 865** | **×1,96** | pas 60 ms, lot 25, premier token p50 0,45 s, p99 1,31 s, tour p95 8,5 s |
| Avec FP8 en plus (sans EDF) | 21 292 | ×2,00 | pas 64 ms, lot 27 |
| FP8 + coût hors carte + pas − 5 + τ 4,5, **lien à 10 Go/s** | 21 028 | ×1,98 | **le FP8 remplace le lien** : les deux attaquent le même genou |
| Lien 50 au lieu de 25, avec tout | 21 047 | ×1,98 | au-delà de 25 Go/s le lien n'est plus le genou |
| Tout, et préremplissage 2 fois plus rapide (plafond, pas de levier) | 29 659 | ×2,79 | le genou suivant est le pas lui-même |

Lecture : **lien de l'hôte et cache FP8 sont substituables**, et le premier ne coûte pas de kernel ; une fois le genou de l'hôte levé, le chiffre est de nouveau fixé par le pas (60 ms à un lot de 25) et par le coût hors carte, où jouent la spéculation, l'ordonnée et le serveur. Au-delà de 300/min (36 appels par seconde), **le serveur d'API Python saturera** (il consomme déjà la plus grande part d'un cœur à 177/min : `cpu_modele_moyen` 166 %) : les piles à ×1,9 et plus ne tiennent que si le chemin hors carte est refait (Rust, plusieurs serveurs, identifiants de tokens). C'est la raison de la cible prudente du § 6.

## 4. Pourquoi vLLM ? Le moteur, remis en cause par les chiffres

### 4.1 Ce que coûte vLLM, mesuré sur nos données

| Poste | Mesure | Part du chiffre |
|---|---|---|
| Hors carte, par appel (serveur d'API Python : gabarit Jinja de 6 300 tokens et 17 outils, tokenisation, HTTP, flux ; cœur du moteur : ordonnanceur, hachage `sha256` des blocs, connecteur) | 0,30 s médian, 0,9 s au p99 [S] | 4 appels par tour p95 : 1,2 s sur 6,1 ; **85 % du premier token p99**, la règle qui cède en premier |
| Ordonnée du pas au-dessus des noyaux idéaux (lancements, 3 passes séquentielles de la tête MTP, échantillonnage, CPU non recouvert) | 27 − 13 = 14 ms par pas [C, D] | 15 pas par appel : 0,2 s par appel |
| Connecteur simple de l'hôte (`simple_kv_offload`, `cuMemcpyBatchAsync` sur un flux de basse priorité, un thread Python) | 10 Go/s vus par la requête [S, E3] contre 50 Go/s de PCIe | **le genou** |
| Place du cache : blocs de 32 tokens, pages égalisées, FP8 à pages de 64 et 128 | 37,3 Gio pour ~40 séquences actives [S] | le genou |

Les deux premiers postes sont des **coûts d'architecture** (serveur généraliste en Python, un noyau par opérateur). Les deux derniers sont des **choix de réglage et de code dans vLLM**, pas des limites du moteur.

### 4.2 Les autres moteurs, sur notre forme et sous nos règles

| Moteur | Gemma 4 31B + tête MTP + cache du préfixe + hôte | Ce qu'il changerait aux quatre postes | Verdict |
|---|---|---|---|
| **SGLang** | oui (NEXTN), RadixAttention, HiCache pour l'hôte ; attention Triton pour Gemma 4 (plus lente que FA4 [H]) | même classe : ordonnanceur Python à recouvrement (comme `--async-scheduling`), serveur d'API Python, hôte par HiCache au débit inconnu ; saut des tokens de grammaire | **±15 %, incertain** ; à essayer (8 à 10 $) seulement si, après la pile gratuite, le profil montre plus de 20 % du pas hors noyaux |
| **TensorRT-LLM** | pas de réutilisation du cache pour Gemma 4 (matrice de prise en charge) | recalcule 5 568 tokens par appel : annule le gabarit | **écarté** [S] |
| **LMDeploy (TurboMind, C++)** | Gemma 4 à fenêtre glissante et tête MTP : non documenté ; pas de MTP | perd ×1,7 de spéculation | écarté tant que la prise en charge n'existe pas |
| **MLC-LLM / TVM, llama.cpp** | pas de MTP de Gemma 4, cache du préfixe et lot continu limités | | écartés |
| **Runtime sur mesure (mégakernel, ordonnanceur sur la carte)** : MPK (OSDI 2026), Hazy Research, ForgeMegakernel, Cohere | n'existe pour aucun modèle à fenêtre glissante + têtes de 512 + poids FP8 + tête MTP + cache paginé + hôte | mesuré par les auteurs [S] : MPK ×1,0 à ×1,7 sur vLLM/SGLang en BF16, lots de 1 à 16, **×1,1 à ×1,3 sur H100** ; ForgeMegakernel ×1,21 sur SGLang (SGLang à 50 à 86 % de la bande passante, le mégakernel à 74 à 78 %) ; DeepFusionKernel +13 % sur H100 ; Ada-MK : 14,6 % du décodage en lancements. Pour nous : l'ordonnée passerait de 27 à environ 18 ms → **×1,13 [D]** ; il ne touche ni au lien de l'hôte, ni à la place, ni au serveur | **hors de portée** : des mois d'expert (MPK : 96 000 lignes ; Hazy : « a couple months » pour Llama-1B) pour ×1,13 ; condition de bascule : un commanditaire qui finance 3 à 6 mois, ou un générateur automatique (ForgeMegakernel) qui prenne Gemma 4 |

### 4.3 Le verdict, et le « hors des sentiers battus » qui est à portée

**On garde vLLM, mais on arrête de l'utiliser comme un serveur généraliste.** Les trois goulots mesurés (lien de l'hôte, place du cache, chemin hors carte) sont des goulots de **système**, que SGLang partage et qu'un mégakernel ne voit pas. Ce qu'un moteur sur mesure ferait de mieux (l'ordonnée du pas) vaut ×1,13 ; ce que la pile « mêmes réponses » du § 3.3 fait avec vLLM vaut ×1,96. Les trois gestes qui sortent des sentiers battus :

1. **Contourner le serveur** : l'agent rend lui-même le gabarit (il le fait déjà pour le rejeu : `prompt_token_ids`), ne tokenise que le neuf, et appelle `/v1/completions` en identifiants de tokens ; le serveur d'API passe en Rust (`VLLM_USE_RUST_FRONTEND=1`, dans 0.32.0) ou se dédouble (`--api-server-count 2`) ; `--stream-interval` monte. Les tokens du prompt sont identiques : **famille « mêmes réponses »**.
2. **Traiter le lien de l'hôte comme la ressource rare** : le mesurer (`nvbandwidth`, compteurs du connecteur par palier), choisir une machine dont `/dev/shm` permet le connecteur natif à copies groupées (la séance du 10/11 n'avait que 125 Gio de `/dev/shm`, d'où le connecteur simple), ou régler le simple ; et **plafonner les séquences actives** (`--max-num-seqs 24 à 32`) pour que la file reste dans l'ordonnanceur, où elle est gratuite, et non dans le cache, où elle coûte 2 000 tokens de rechargement par appel.
3. **Donner de la place** : `--kv-cache-memory` au maximum (×1,10 pour un argument), puis le FP8 du cache **comme remplaçant du lien** si le lien ne peut pas monter.

**Condition de bascule vers un autre moteur** : après la pile gratuite et la mesure du lien, si `nsys` montre plus de 20 % du pas hors noyaux ou si le serveur d'API sature avant 300/min malgré Rust et les identifiants de tokens, alors SGLang (8 à 10 $). Un runtime sur mesure ne se justifie qu'avec un commanditaire.

## 5. Les idées retenues, une par une

Toutes chiffrées par le simulateur [D] ou la roofline [C] ; les gains s'entendent seuls sur la base (10 622 simulés, 10 798 mesurés) et ne s'additionnent pas.

| # | Idée | Gain | Famille | Carte | Travail | Risque | Réfutation à la mesure | Sources lues |
|---|---|---|---|---|---|---|---|---|
| 1 | **Lien de l'hôte à 25 Go/s** : mesurer le lien, connecteur natif (`kv_offload/cpu`, copies groupées, mémoire épinglée) sur une machine à `/dev/shm` ≥ 420 Gio, ou réglage du simple | ×1,43 (×1,22 à 15 Go/s) | mêmes réponses | 1 h (2,50 $) | Mac : filtre de location, script | le vrai lien effectif est peut-être borné par le PCIe du pod (50 Go/s brut) ou par la mémoire hôte ; le protocole § 2 fige « connecteur simple » : une version avant le gel | `simple_kv_offload/worker.py`, `kv_offload/cpu/gpu_worker.py` [S] ; IBM Research 50 Go/s mesurés avec le connecteur de vLLM (billet du 08/01/2026, cité dans kernel-plan) | `nvbandwidth` < 15 Go/s ; palier 220 qui casse |
| 2 | **Coût hors carte ÷ 2,5** : identifiants de tokens depuis l'agent, serveur Rust, `--api-server-count 2`, `--stream-interval 4` | ×1,10 (et condition des piles au-delà de 300/min) | mêmes réponses | 0,5 h | Mac : `agent.py` rend le gabarit (comme `rejeu_force.py`), `/v1/completions` | le gabarit rendu côté agent doit être identique au token près (contrôle `/tokenize` déjà dans le protocole) | `vllm/entrypoints/cli/serve.py` (Rust, `api_server_count`) [S] ; nos premiers tokens à 154 et 177/min [S] | premier token p50 au palier zéro > 0,2 s |
| 3 | **`--kv-cache-memory` 40 à 42,6 Gio** | ×1,10 | mêmes réponses | 0 | un argument | dépassement de mémoire au pic (3,7 Gio d'activations) : prendre 40 Gio | `vllm.log` : « Replace gpu_memory_utilization config with --kv-cache-memory=45708258816 » [S] | occupation du cache à 97 % au même palier |
| 4 | **`--max-num-seqs 24 à 32`** | ×1,02 à ×1,05 | mêmes réponses | 0 | un argument | la file au repos monte (visible dans la règle « file < lot ») | § 2.2 [S] | palier rejoué : file > lot |
| 5 | **f1** `--prefix-cache-retention-interval 32` | ×1,075 | mêmes réponses (rejeu forcé) | déjà prévu | fait (E1) | aucun | `banc/f1-recalcul-frontieres.md` [S] | tokens recalculés inchangés |
| 6 | **Pas − 5 ms** : `--async-scheduling`, `--prefix-caching-hash-algo xxhash`, graphes complets pour les lots mêlés, **centroïdes de la tête MTP** (la tête de sortie de 2,8 Go relue 3 fois par pas : 2,5 ms) | ×1,075 | mêmes réponses | dans le banc des pas | 0 | les centroïdes dépendent de la configuration de la tête `-assistant` (non lue : pas de copie locale) [H] | `scheduler.py`, `async_scheduler.py`, `gemma4_mtp.py` (`Gemma4MTPMaskedEmbedder`), `cache.py` (`PrefixCachingHashAlgo`) [S] | banc des pas : ordonnée inchangée |
| 7 | **Spéculation hybride suffixes + MTP** (proposeur maison, `custom_class_proposer.py`) | ×1,13 à τ 4,5 (×1,06 à τ 4,0) | mêmes réponses | 2 h (4 $) | 2 jours : arbre de suffixes sur les 200 conversations et le prompt, choix par pas | temps CPU de l'arbre (s'ajoute au coût hors carte !) ; acceptation réelle | SuffixDecoding (NeurIPS 2025), Arctic Inference ; `suffix_decoding.py` de vLLM exige Arctic [S] | τ mesuré < 4,0 |
| 8 | **Cache FP8 réparé** (kernel K0 à K4) | ×1,55 seul ; **×1,0 à ×1,05 si le lien est déjà à 25 Go/s** | astérisque | 5 h 25 (19 à 25 $) | fait à sec (`kernel/fa4_fp8_pages/`) | FA4 FP8 à têtes de 256 à vérifier ; qualité (−3 points au plus) | `kernel-plan.md` § 2.16 [S] | K4 : gain < 5 % |
| 8 bis | **FP8 de vLLM tel quel**, rejoué **avec le MTP à 177 et 197/min** | ×1,36 si son surcoût reste à +3 ms par pas | astérisque | 1 palier (1,50 $) | 0 | mesuré −13 % sur le moteur sans MTP, mais le genou y était ailleurs ; ici c'est la place qui compte | § 2.2 [S] ; `marches3` [S] | palier 240 qui casse |
| 9 | **Agent allégé** (D2 rouverte : 360 conversations au calme, 45 min) | ×1,11 à ×1,16 mesurés | agent modifié (astérisque) | 45 min (1,70 $) | fait (E1) | qualité sur 4 passages non mesurée | `reperage-gel-h100-10-11.md` § 5 [S] | perte > 3 points au calme |
| 10 | Tête de sortie en FP8 (0,4 ms par pas, 1,7 ms avec les 3 passes de la tête MTP) | ×1,02 à ×1,03 | astérisque | banc des pas | point de contrôle FP8 avec `lm_head` quantifié | nombres changés | roofline § 2.3 [C] | |
| 11 | Préfixe lu une fois (cascade, `kernel/cascade_prefixe/`) | ×1,02 à ×1,04 | mêmes réponses | 5 min en R1 | fait à sec | les graphes CUDA | roofline § 2.3 [C] | `ncu` : préfixe servi par le L2 |

**Écartés par le simulateur ou la roofline** : l'ordonnanceur à échéance (×0,95) ; le recalcul au lieu de l'hôte (casse à 160/min) ; `--max-num-batched-tokens 8192` (×1,02) ; le préremplissage « plus rapide » (plafond sans levier : GEMM liés à la mémoire à M = 256) ; le mégakernel (×1,13 pour des mois) ; la désagrégation préremplissage/décodage sur une carte (le préremplissage marginal est presque gratuit dans le même GEMM) ; MIG ou deux processus (deux copies des poids, 64 Go, et 0,9 Go par séquence : rien ne tient) ; la compression INT4/NVFP4 du cache (noyaux Triton/FA2 plus lents que FA4 sur H100, qualité non publiée pour ce format) ; l'éviction de tokens (τ²-retail : 53,5 → 8,8 à 50,9 dans AgentKV) ; la distillation ou un modèle plus petit (change la question du protocole ; à publier à part comme « ce qu'une banque ferait ensuite »).

## 6. Le classement et la solution finale

### 6.1 Classement (gain par dollar, puis par certitude)

| Rang | Idée | Gain | Coût | Famille |
|---|---|---|---|---|
| 1 | `--kv-cache-memory` au maximum sûr (3) | ×1,10 | 0 $ | mêmes réponses |
| 2 | Coût hors carte ÷ 2,5 : ids de tokens, Rust, 2 API (2) | ×1,10, et prérequis de tout le reste | 0 $ | mêmes réponses |
| 3 | f1 (5) | ×1,075 | 0 $ | mêmes réponses |
| 4 | `--max-num-seqs 24 à 32` (4) | ×1,02 à ×1,05 | 0 $ | mêmes réponses |
| 5 | Pas − 5 ms : async, xxhash, graphes, centroïdes (6) | ×1,075 | 0 $ | mêmes réponses |
| 6 | **Lien de l'hôte à 25 Go/s** (1) | **×1,43** | 2,50 $ + machine à grand `/dev/shm` | mêmes réponses |
| 7 | Spéculation hybride (7) | ×1,13 | 4 $ | mêmes réponses |
| 8 | Agent allégé, D2 rouverte (9) | ×1,11 à ×1,16 | 1,70 $ | agent modifié |
| 9 | FP8 tel quel rejoué sous le MTP (8 bis), puis FP8 réparé (8) **si le lien ne monte pas** | ×1,36 à ×1,55 ; ~×1,0 si le lien est levé | 1,50 $ puis 19 à 25 $ | astérisque |
| 10 | Tête de sortie FP8, cascade du préfixe (10, 11) | ×1,02 à ×1,04 chacun | 0 à 1 $ | astérisque / mêmes réponses |

### 6.2 La solution finale recommandée

**L'ordre** (une mesure tranche à chaque étape ; chaque prédiction entre au § 14 du protocole avant la séance) :

1. **Mac, 0 $ (E2, E1)** : l'agent rend le gabarit et envoie des identifiants de tokens ; serveur Rust ou `--api-server-count 2` ; `--kv-cache-memory 40Gi` ; `--max-num-seqs 32` ; `--prefix-cache-retention-interval 32` ; `--async-scheduling` ; `--prefix-caching-hash-algo xxhash` ; le filtre de location exige `/dev/shm` ≥ 420 Gio pour permettre le connecteur natif. **Prédit : ×1,27 [D] (13 500).**
2. **R1, environ 10 $** : `nvbandwidth` et compteurs du connecteur par palier ; le pas au profileur (`nsys`, dont la tête MTP et ses centroïdes) ; le palier rejoué avec la pile gratuite ; puis le connecteur natif (ou le simple réglé) : **prédit ×1,43 seul, ×1,36 sur la pile gratuite [D]**. **Décision écrite d'avance** : si le lien effectif mesuré dépasse 20 Go/s, on continue sans FP8 ; sinon, on joue le FP8 tel quel sous le MTP (8 bis, 1,50 $) et, s'il casse encore, le FP8 réparé (K0 à K4, 25 $).
3. **Spéculation hybride, 4 $** : prédit ×1,13.
4. **D2 rouverte, 1,70 $** : l'agent allégé entre dans le chiffre avec astérisque si la qualité tient sur 4 passages.
5. **Confirmation par les robots (2 paliers courts, 6 $) puis campagne officielle (48 $).**

**La cible** : la pile « mêmes réponses » complète est prédite à **×1,96 [D], soit 20 900 clients/h (52 % de P = 39 852)**. Parce que le simulateur ne modélise pas la saturation du serveur d'API au-delà de 300/min, ni le lien réel, et parce que le modèle s'est toujours trompé de 5 à 20 % hors de la marche voisine (§ 14 du protocole), **je recommande d'écrire 18 000 clients/h (45 % de P, ×10,9 sur la référence), fourchette 15 000 à 21 000**. Avec l'agent allégé (astérisque) : 20 000 à 23 000. Sans aucun kernel maison.

**Le budget** : pile gratuite 0 $ ; R1 10 $ ; hybride 4 $ ; D2 1,70 $ ; FP8 tel quel 1,50 $ (et FP8 réparé 25 $ seulement si le lien ne monte pas) ; confirmation 6 $ ; campagne 48 $. **Soit 71 $ dans le cas favorable, 96 $ avec le kernel**, sur les 102 $ qui restent (200 − 98). Cela demande d'**abandonner la recherche conjointe à 14 paliers (R3-R4, 25 $)** : le simulateur fait son travail d'exploration pour 0 $, et la carte ne sert plus qu'à trancher les trois nombres qu'il ne connaît pas (lien, octets par conversation, saturation du serveur).

**Ce que la vidéo y gagne** : l'escalier a maintenant une histoire physique vérifiable : « la carte était à 20 % ; ce qui la bridait, c'était 0,3 s de Python par appel, un lien de 10 Go/s et 0,9 Go de fenêtre glissante par client ; voilà ce que chacun valait, prédit avant, mesuré après ».

## 7. Ce qui est hors de portée, et pourquoi

| Idée | Pourquoi |
|---|---|
| Mégakernel ou runtime sur mesure pour Gemma 4 | ×1,13 prédit sur l'ordonnée du pas [D], pour des mois d'expert (MPK 96 000 lignes, Hazy « a couple months » sur Llama-1B) ; aucun n'existe pour fenêtre glissante + têtes de 512 + FP8 + MTP + cache paginé + hôte ; ne touche à aucun des trois goulots mesurés |
| Désagrégation préremplissage/décodage sur une seule carte, MIG, deux processus | une seule carte ; les poids font 32 Go et une séquence active 0,9 Go : deux copies ne tiennent pas ; et le préremplissage marginal est presque gratuit dans le même GEMM que le décodage (M = 256 < 591) |
| Préremplissage « plus rapide » | les GEMM à M = 256 sont liés à la mémoire : la seule façon d'aller plus vite est de grossir M, ce qui allonge le pas et le tour ; ×1,02 pour 8 192 tokens [D] |
| Ordonnanceur à échéance | ×0,95 [D] : le premier token p99 est la règle qui cède en premier, et toute priorité aux vieux tours le sacrifie |
| Recalcul au lieu de l'hôte | casse dès 160/min [D] : 700 tokens à repréremplir par appel de tour suivant doublent le préremplissage |
| Compression INT4/NVFP4 du cache, éviction de tokens, partage entre couches | noyaux Triton/FA2 plus lents que FA4 sur H100 ; qualité non publiée pour le format ou prouvée mauvaise sur notre famille de banc (AgentKV, SCBench) ; Gemma 4 31B n'a pas de partage appris (`num_kv_shared_layers` = 0) |
| TensorRT-LLM | pas de réutilisation du cache pour Gemma 4 : annule le gabarit |
| Distillation, élagage, modèle plus petit | change le modèle, donc la question ; à publier à part |
| Préchargement du cache quand « le client tape » | le banc n'a pas de signal de frappe ; l'utiliser serait tricher avec le robot ; vrai en production, pas ici |
| 99 % de la limite physique | STREAM plafonne à 93 % ; les meilleurs services publiés sont à 50 à 72 % de leur optimum (NanoFlow) ; notre cible de 45 à 52 % de P est du niveau des meilleurs systèmes sous contrainte de latence |

## 8. Fichiers

- `outils/sim_ordonnanceur_fable.py` : le simulateur (calage : `--a 0.027 --b 0.0006 --c 0.00006 --fixe-journal .../m2-mtp/p154/journal.jsonl`) ; `limite()` applique la règle du § 6 du protocole. Exemple : `python3 outils/sim_ordonnanceur_fable.py ~/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306/m3-sansdrop/p177/journal.jsonl --debits 154,177,187,197 --a 0.027 --b 0.0006 --c 0.00006 --fixe-journal ~/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306/m2-mtp/p154/journal.jsonl`.
- Les balayages de ce document : scripts dans le bloc-notes de la session, résultats recopiés ici ; à refaire en une commande si on les veut dans le dépôt.
- Ce que R1 doit mesurer en premier, dans l'ordre : le lien (`nvbandwidth`, compteurs `simple_kv_offload_load_blocks_total` et `external_prefix_cache_hits_total` relevés **par palier**), les octets gardés par conversation (`kv_cache_usage_perc` contre requêtes en cours), le pas au profileur (tête MTP, trous), le coût hors carte avec et sans identifiants de tokens.
