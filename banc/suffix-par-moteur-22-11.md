# Suffix avec un cache par moteur (22/11, Mac, 0 $)

> Étape 3 de `banc/plan-22-11.md`, demandée par Sol (`banc/relecture-plan-sol-22-11.md` § 4). Sans GPU, sans dépense,
> rien poussé. Code : `outils/suffix_par_moteur.py`, tests `outils/test_suffix_par_moteur.py` (13 tests, unittest).
> Résultats complets hors dépôt : `~/.cache/agent-sous-charge/analyses/suffix-par-moteur-*-22-11.json`.
> « Mesuré » = nos fichiers de séance ; « simulé » = ce programme ; « projeté » = raisonnement sur ces chiffres.

## Conclusion

**26B : suffix n'a pas de chance crédible de battre nettement le MTP 3.** Simulé sur les vraies réponses du 26B
distillé, à 2 instances, cache chaud : **2,04 jetons acceptés par pas à k = 4 et 2,36 à k = 6**. Le MTP 3 mesuré fait
**2,19 à 2,22** (3,19 à 3,22 jetons par pas). À k = 4, suffix est un peu en dessous. À k = 6, il passe devant de
0,14 jeton par pas (+4 % de jetons par pas), mais il fait vérifier 5,3 jetons par pas au lieu de 4 (+32 %), il coupe
l'ordonnancement asynchrone, et ses brouillons viennent des tâches de développement, qui se répètent sans doute plus
que le test. Le seul argument pour lui est qu'il ne calcule pas de tête sur la carte. Ce gain-là est réel mais
non mesuré, et le pas plus large le mange en partie. Verdict : garder le MTP ; un essai suffix sur le 26B ne se
justifie que pour mesurer ce coût de tête, pas pour gagner du débit.

**LFM2 à 3 instances : on perd peu, et seulement pendant la chauffe.** Sur tout le corpus (13 519 appels, départ à
vide), 3 caches au lieu d'un font passer de 2,11 à 1,96 jeton accepté par pas à k = 4 (−4,8 % de jetons par pas) et
de 2,41 à 2,22 à k = 6 (−5,8 %). Au chaud (dernier tiers), l'écart tombe à 2,28 contre 2,18 (k = 4, −3,0 %) et 2,64
contre 2,51 (k = 6, −3,6 %). À taille de cache égale, il n'y a plus d'écart : la perte est un retard de chauffe.
Les jetons par pas de l'étude précédente (3,04 à k = 4, 3,48 à k = 6, index global approché) restent le bon ordre
de grandeur : 3,18 et 3,51 au chaud à 3 instances, 2,96 et 3,22 en comptant la chauffe depuis un cache vide.

**Le vrai coût du partage est la chauffe, pas le régime établi (projeté).** Chaque moteur garde 10 000 requêtes. À
97 appels par seconde (LFM2 x3, mesuré) ou environ 33 par seconde et par instance (26B x2 à 615 clients/min, avec les
6,5 appels par conversation du rejeu : projeté), chaque cache est plein en 5 minutes environ. Ensuite, un cache par moteur contient autant de réponses qu'un cache unique, tirées des
mêmes tâches. Nos corpus sont trop petits pour atteindre ce plein (2 609 et 13 519 requêtes) : les chiffres « chaud »
ci-dessous sont donc des bornes basses pour un essai long.

## 1. Fidélité au code

Source vLLM 0.32 en local (`~/.cache/agent-sous-charge/src/vllm`, commit `5df63a7`). Le cœur est dans le paquet
`arctic-inference==0.1.1`, absent du Mac : lu sur GitHub au commit `db565372` (« Bump version from 0.1.0 to 0.1.1 »),
fichiers `arctic_inference/suffix_decoding/cache.py` et `csrc/suffix_decoding/suffix_tree.cc`. Aucun fichier de
suffix ne change entre v0.1.0 et v0.1.2 (comparaison GitHub), donc c'est bien le code de la 0.1.1.

| Point | Ce que fait le code | Où | Dans la simulation |
|---|---|---|---|
| Un cache par moteur | `SuffixDecodingProposer` est créé dans le runner du moteur, et crée son propre `SuffixDecodingCache` | `vllm/v1/worker/gpu_model_runner.py` l. 641-642 ; `vllm/v1/spec_decode/suffix_decoding.py` l. 29-32 | un `CacheSuffixes` par moteur |
| Profondeur de l'arbre | 24 par défaut ; borne la somme correspondance + proposition | `vllm/config/speculative.py` l. 505-507 | 24 |
| Taille du cache | 10 000 requêtes par défaut ; 0 coupe l'arbre global | `config/speculative.py` l. 509-513 | 10 000 |
| Éviction | FIFO dans l'ordre d'arrivée des requêtes, jamais celle qu'on vient d'ajouter ; une requête déjà en cache est évincée si elle revient | `cache.py` l. 155-161, 335-347 | idem |
| Longueur proposée | au plus min(k, facteur × m) jetons, facteur 1,0 par défaut, m = longueur de correspondance | `config/speculative.py` l. 515-518 ; `suffix_tree.cc` l. 600-608 ; `suffix_decoding.py` l. 83-86 | idem |
| Seuil de probabilité | 0,1 ; probabilité cumulée = produit des comptes enfant / parent, on suit l'enfant de tête | `config/speculative.py` l. 520-523 ; `suffix_tree.cc` l. 825-851 | idem |
| Choix de m | m de 1 à 23 (longueur du contexte − 1), arrêt au premier m absent, meilleur score (somme des probabilités), égalité : le m le plus long (`>=`) | `suffix_tree.cc` l. 593-622 | idem |
| Contexte | les 24 derniers jetons de la requête (prompt et sortie) | `suffix_decoding.py` l. 76-79 ; `cache.py` l. 287-288 | idem |
| Le prompt de la requête est-il indexé ? | **Oui, en entier**, dans un arbre local propre à la requête, avec sa sortie au fil de l'eau. Il n'entre **jamais** dans l'arbre global | `suffix_decoding.py` l. 64-71 ; `cache.py` l. 153-154, 208-215 | arbre local = tout le prompt (préfixe commun compris) + la réponse |
| Arbre global | les réponses seulement, **y compris celles en cours**, mises à jour à chaque pas | `cache.py` l. 211-215 ; `suffix_decoding.py` l. 74 | idem, dans l'ordre du lot |
| Local ou global | les deux proposent, le local gagne à score égal | `cache.py` l. 290-308 | idem |
| Préremplissage partiel, fin de requête | pas de brouillon sans jeton échantillonné ; requête absente du lot = arrêtée | `suffix_decoding.py` l. 51-54, 93-96 | le premier jeton vient du préremplissage ; arrêt à la fin |
| Acceptation | température 0 : brouillon gardé jusqu'au premier écart avec l'argmax, puis le jeton du modèle | `vllm/v1/sample/rejection_sampler.py` l. 451-483, 726 | jeton égal au jeton enregistré |
| Ce qu'affiche vLLM | « Mean acceptance length » = 1 + acceptés / brouillons ; les pas sans brouillon ne sont pas comptés | `vllm/v1/spec_decode/metrics.py` l. 114 ; `vllm/v1/core/sched/scheduler.py` l. 2969-2970 | colonne « vLLM affichera » |
| Répartition | affinité par conversation : blake2b de l'en-tête `X-Conversation` modulo le nombre d'instances | `charge/routeur.py` l. 30-47 | même fonction (test `TestRouteur`) |

Écarts connus avec le binaire :
- l'arbre est simulé sans compression de chemin. Les comptes sont les mêmes (test : comptes = occurrences sur 20
  jeux tirés au hasard ; retrait = arbre sans la séquence) ;
- l'ordre des enfants à égalité de compte suit les règles de `_increment_count` et `_decrement_count`
  (`suffix_tree.cc` l. 188-285), relues et testées sur un cas, pas comparées au binaire ;
- probabilités en double précision, le C++ est en `float` : seules des égalités de score très rares peuvent changer.

## 2. Méthode

- **Moteur de simulation** : tous les moteurs font un pas par tic. À chaque pas, chaque requête du lot reçoit ses
  jetons émis (acceptés + 1), les ajoute à son arbre local et à l'arbre global de SON moteur, puis demande un
  brouillon de k jetons au plus. Au premier pas (préremplissage) : construction de l'arbre local sur tout le prompt.
- **Arrivée** : `places` clients en boucle fermée (64 pour le 26B, 128 pour LFM2), conversations dans un ordre mélangé
  (graine 0), appels d'une conversation séparés de 3 tics après un appel d'outil et 31 tics après une réponse au
  client. Les conversations sont donc entrelacées dans le temps. Caches vides au départ.
- **Mesure** : acceptés par pas = jetons acceptés / pas de décodage (le jeton du préremplissage n'est pas compté,
  comme pour le MTP). « Chaud » = le dernier tiers des requêtes, dans l'ordre d'arrivée.
- **Données 26B** : rejeu de la mise au point v9 du 26B distillé (17/11), servi avec MTP 3 et 2 instances,
  `seances/mise-au-point-26b-20261117-0503/rejeu/conversations.jsonl` : 400 conversations, 2 609 appels,
  176 376 jetons Gemma générés, prompts exacts du service (sha256 `da184db3…`). Pas besoin de tokenizer : le fichier
  porte les jetons. La campagne v9 n'a gardé que du texte (`conversations-texte.jsonl`), d'où ce choix.
- **Données LFM2** : le corpus SFT de LFM2 (`corpus-lfm2/21-11/corpus.jsonl`, lu sans écrire, sha256 `f4ba6191…`).
  C'est l'export du 17/11 (`distillation-26b-20261117-0057/donnees/donnees.jsonl`) déjà rendu par le gabarit LFM2 et
  tokenisé par le tokenizer épinglé (révision `7ed1404`) par `outils/corpus_lfm2.py`, contrôles passés. Le
  retokeniser à part aurait refait le même travail avec moins de contrôles. État lu : 2 513 conversations, 13 519
  appels, 721 981 jetons de réponse (exclusions du 22/11 appliquées, donc un peu moins que les 14 023 de l'étude
  précédente).
- **MTP mesuré du 26B distillé** : 74 % d'acceptation, **3,22 jetons par pas** en campagne v9
  (`mesures/campagne26-h100-17-11.md` l. 32) ; compteurs vLLM de la mise au point
  (`seances/mise-au-point-26b-20261117-0503/corrige/p315/metrics-*.prom`) : 2,192 acceptés par brouillon sur la
  fenêtre de p315, 2,196 sur p300, soit **3,19 à 3,20 jetons par pas**. Le MTP propose à chaque pas, donc sa
  « Mean acceptance length » est bien un nombre de jetons par pas de décodage.

## 3. Résultats du 26B distillé (simulé)

Acceptés par pas de décodage. « Vérifiés » = 1 + jetons proposés par pas : ce que la carte calcule par séquence.

| Instances | k | Tout le rejeu | Chaud (dernier tiers) | Vérifiés par pas (chaud) | vLLM affichera (chaud) | 500 premières requêtes |
|---|---|---|---|---|---|---|
| 1 (index unique) | 3 | 1,63 | 1,84 | 3,79 | 2,85 | 1,15 |
| 1 | 4 | 1,88 | 2,16 | 4,49 | 3,16 | 1,26 |
| 1 | 6 | 2,14 | **2,51** | 5,48 | 3,52 | 1,36 |
| **2 (le service)** | 3 | 1,54 | 1,75 | 3,74 | 2,76 | 1,07 |
| **2** | 4 | 1,75 | **2,04** | 4,38 | 3,05 | 1,16 |
| **2** | 6 | 1,98 | **2,36** | 5,28 | 3,37 | 1,24 |
| MTP 3 mesuré | 3 | | **2,19 à 2,22** | 4,00 | 3,19 à 3,22 | |

- **Robustesse** (k = 6, chaud) : graines 0, 1, 2 : 2,51 / 2,50 / 2,51 à 1 instance, 2,36 / 2,37 / 2,36 à 2 instances.
  16 ou 128 clients au lieu de 64 : 2,52 et 2,46 (1 instance), 2,36 et 2,32 (2 instances). L'entrelacement compte peu.
- **Chauffe** (k = 6, 1 instance, par dixième des requêtes, cache moyen au début) : 1,05 (113 requêtes en cache),
  1,96 (389), 2,14 (650), 2,33 (911), 2,36 (1 172), 2,42 (1 433), 2,46 (1 694), 2,53 (1 955), 2,54 (2 216), 2,47
  (2 477). La courbe monte encore lentement à 2 500 requêtes : un cache plein (10 000) ferait sans doute un peu mieux,
  non mesuré.
- **2 instances contre 1, à cache égal** : à 2 instances, le dernier dixième (1 294 requêtes par cache) fait 2,27 ;
  à 1 instance, les dixièmes autour de 1 172 à 1 433 requêtes font 2,36 à 2,42. La perte du partage est donc surtout
  un retard de chauffe.
- **Part des brouillons locaux** (le prompt et la réponse de la requête) : 21 % au chaud. L'essentiel vient des
  réponses déjà servies.

## 4. Résultats de LFM2 (simulé, réponses du 31B en jetons LFM2)

| Instances | k | Tout le corpus | Chaud (dernier tiers) | Vérifiés par pas (chaud) | vLLM affichera (chaud) | 500 premières requêtes |
|---|---|---|---|---|---|---|
| 1 (index unique) | 3 | 1,89 | 2,02 | 3,68 | 3,02 | 0,75 |
| 1 | 4 | 2,11 | 2,28 | 4,29 | 3,29 | 0,78 |
| 1 | 6 | 2,41 | **2,64** | 5,21 | 3,64 | 0,79 |
| **3 (le service)** | 3 | 1,77 | 1,95 | 3,63 | 2,95 | 0,67 |
| **3** | 4 | 1,96 | **2,18** | 4,21 | 3,19 | 0,69 |
| **3** | 6 | 2,22 | **2,51** | 5,01 | 3,51 | 0,70 |

- **Perte du partage** (acceptés par pas, 3 instances moins 1) : tout le corpus −0,12 (k = 3), −0,15 (k = 4), −0,20
  (k = 6) ; au chaud −0,08, −0,10, −0,13.
- **Chauffe à k = 6**, par dixième des requêtes (cache moyen au début entre parenthèses). 1 instance : 1,43 (660),
  2,34 (2 024), 2,49 (3 377), 2,57 (4 728), 2,56 (6 080), 2,62 (7 432), 2,62 (8 784), 2,64 (9 892), 2,62 (10 000),
  2,66 (10 000). 3 instances : 1,22 (224), 2,03 (681), 2,27 (1 119), 2,36 (1 576), 2,36 (2 025), 2,46 (2 478),
  2,46 (2 938), 2,50 (3 382), 2,49 (3 820), 2,53 (4 282).
- **À cache égal** : vers 2 025 requêtes en cache, 2,34 (1 instance) contre 2,36 (3 instances) ; vers 4 300 à 4 700,
  2,57 contre 2,53. Le cache unique atteint ses 10 000 requêtes (éviction FIFO active) et plafonne vers 2,62 à 2,66 :
  au-delà de 5 000 requêtes, il ne gagne plus que 0,05 à 0,1. Projeté : dans un essai long, où chaque cache se remplit
  en quelques minutes, 3 instances rejoindraient ce plafond.
- **Part des brouillons locaux** : 15 à 18 % au chaud. Le prompt de la requête aide peu, comme le n-gram local de
  l'étude précédente.
- Durée : 15 min par configuration en Python, 6 en parallèle.

## 5. Ce que cela veut dire pour le choix

- **26B** : en jetons par pas, suffix à k = 6 bat le MTP 3 de 0,14 jeton accepté par pas au chaud (2,36 contre 2,19 à
  2,22), suffix à k = 4 perd de 0,15 à 0,18. Ces écarts sont dans l'ordre de l'incertitude de la simulation (ordre
  des égalités, trafic de développement contre trafic de test, cache non plein). Le pas de k = 6 vérifie 5,3 jetons
  par séquence au lieu de 4 : à 40 séquences par pas, 210 jetons au lieu de 160. D'après la droite mesurée du 17/11
  (« durée d'un pas ≈ 12,9 ms + 0,044 ms par token », `banc/ligne-droite-fable-17-11.md` l. 29), ces 50 jetons
  coûtent environ 2 ms par pas (projeté). Le MTP, lui, coûte le calcul de sa tête, que nous n'avons jamais isolé.
  Suffix gagne seulement si cette tête coûte nettement plus que 2 ms par pas, et si couper l'ordonnancement
  asynchrone ne coûte rien sur un moteur déjà limité par son processeur (`mesures/folie-h100-11-11.md`). Rien de cela
  n'est mesuré. Pas d'essai de débit sur carte pour cette seule raison.
- **LFM2** : le partage en 3 caches ne change pas la recommandation de `banc/speculation-lfm2-22-11.md` (suffix,
  k = 4 à 6). Il retire 3 à 6 % des jetons par pas, surtout au début. Pour l'essai sur carte : laisser 5 minutes de
  chauffe avant la fenêtre de mesure, et lire le taux de vLLM en sachant qu'il compte seulement les pas avec
  brouillon (presque tous ici : 99,8 %). Les jetons par pas au chaud, à 3 instances (3,18 à k = 4, 3,51 à k = 6),
  remplacent les 3,04 et 3,48 dans la projection de débit ; ils restent des réponses du 31B.

## 6. Limites

- Les réponses rejouées sont fixes. Avec suffix, le modèle rendrait les mêmes jetons en glouton, au bruit de lot près
  (accord glouton mesuré de 66 % avec MTP, 74 % pour le témoin, `mesures/marches3-h100-10-11.md` l. 17) : les réponses servies sous suffix ne
  seraient pas tout à fait celles-ci.
- Le 26B : 2 609 appels seulement, tous du développement (`partie: dev`). Un trafic de test, aux tâches réservées, se
  répète peut-être moins : non mesuré.
- LFM2 : les réponses sont celles du 31B. Un LFM2 entraîné n'écrira pas exactement cela (limite déjà dite dans
  `banc/speculation-lfm2-22-11.md`).
- Tous les moteurs avancent au même rythme, un préremplissage tient en un pas, pas de préemption (0 mesurée dans
  `mesures/effet-ordre-analyse-20-11.md`). Une requête préemptée perdrait son arbre local et sa réponse en cache
  (`suffix_decoding.py` l. 64-67).
- Le coût processeur d'Arctic (C++) n'est pas simulé ; notre Python ne dit rien de lui.
- Les tâches du corpus sont jouées une seule fois chacune. Un essai long rejoue les mêmes tâches avec d'autres
  graines : le cache y trouverait sans doute plus de répétitions, non mesuré.

## Commandes

```
python3 -m unittest outils/test_suffix_par_moteur.py -v
python3 outils/suffix_par_moteur.py 26b --moteurs 1 2 --k 3 4 6 --places 64          # ≈ 2 min, 6 processus
python3 outils/suffix_par_moteur.py 26b --moteurs 1 2 --k 6 --places 16 128
python3 outils/suffix_par_moteur.py 26b --moteurs 1 2 --k 6 --graines 1 2
python3 outils/suffix_par_moteur.py lfm2 --moteurs 1 3 --k 3 4 6 --places 128        # ≈ 15 min, 6 processus, 1,2 Go chacun
```
