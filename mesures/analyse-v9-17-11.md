# Où va le temps : analyse des données v9 déjà collectées (étape 1 du plan, 17/11/2026, 0 $)

> Écrit à partir des journaux bruts, lus sans rien modifier :
> `~/.cache/agent-sous-charge/seances/campagne26-h100-20261117-0903-a/m2-finale/` et `-b/` (v9, 26B-A4B distillé ×2,
> agent « maxi ») ; `campagne-h100-20261116-1350-b2/m2-finale/` et `-a4/` (v8, 31B, une instance).
> Calculs : `outils/analyse_v9.py` (lecture seule, test `outils/test_analyse_v9.py`, 9 tests). Résumé complet, avec
> tous les seaux d'histogramme : `~/.cache/agent-sous-charge/analyses/analyse-v9-17-11.json` (hors dépôt).
> Commande : `python3 outils/analyse_v9.py A=…-a/m2-finale B=…-b/m2-finale V8B2=… V8A4=… --sortie <fichier>`.
> Rien n'a été loué ; aucune clé lue ; aucun appel réseau.
>
> Étiquettes : **prouvé** (lu dans nos fichiers ou dans le code), **déduit** (calcul ou raisonnement sur ces fichiers),
> **inconnu** (les données ne le disent pas).

Fenêtre mesurée = 900 s après 600 s de chauffe ; tous les chiffres « moteur » sont des différences entre les deux
relevés `/metrics` de début et de fin de fenêtre. **Attention : à deux instances, le `/metrics` lu par la charge est
celui du routeur, qui additionne les deux instances** (`charge/routeur.py`, `reunir_metriques` ; les taux `_perc` sont
moyennés). Les lignes périodiques de `vllm.log` (toutes les 10 s) sont, elles, **séparées par instance**.

## 1. La droite « durée d'un pas = fixe + variable × tokens »

« Durée d'un pas » = durée de la fenêtre ÷ nombre de pas de calcul comptés dans `/metrics`
(`vllm:iteration_tokens_total`), deux instances additionnées. C'est la définition de Fable. Ajustement par moindres
carrés sur les paliers de chaque machine.

| Séance | Fixe | Variable | R² | Résidu max | Plage (tokens/pas) |
|---|---|---|---|---|---|
| **v9 A** (6 paliers) | **12,96 ± 0,04 ms** | **0,0436 ± 0,0002 ms/token** | 0,9999 | 0,010 ms | 128 → 159 |
| **v9 B** (5 paliers) | **12,85 ± 0,08 ms** | **0,0437 ± 0,0005 ms/token** | 0,9996 | 0,018 ms | 127 → 157 |
| v8 31B B2 (4 paliers) | 13,9 ± 2,4 ms | 0,115 ± 0,006 ms/token | 0,9955 | 0,86 ms | 306 → 469 |
| v8 31B A4 (4 paliers) | 14,9 ± 6,5 ms | 0,112 ± 0,015 ms/token | 0,963 | 2,8 ms | 288 → 471 |

**Prouvé : la droite de Fable est juste** (12,9 ms + 0,044 ms/token sur A), et **B donne la même à 1 % près** :
c'est reproductible d'une machine à l'autre. Les trois passages à 328/min de A tombent au même point (19,89 ; 19,89 ;
19,83 ms).

| Palier (A) | Pas/s (2 instances) | Tokens/pas | Durée d'un pas | Part du fixe | Période par instance | ITL moyen (vLLM) | Pas > 512 tokens |
|---|---|---|---|---|---|---|---|
| 285 | 53,9 | 128,3 | 18,54 ms | **70 %** | 37,1 ms | 37,9 ms | 3,2 % |
| 299 | 52,8 | 137,3 | 18,94 ms | **68 %** | 37,9 ms | 38,6 ms | 3,7 % |
| 314 | 51,5 | 147,9 | 19,41 ms | **67 %** | 38,8 ms | 39,5 ms | 4,2 % |
| 328 (×3) | 50,3–50,4 | 157,9–159,1 | 19,83–19,89 ms | **65 %** | 39,7–39,8 ms | 40,3–40,5 ms | 4,9–5,1 % |

B : 70, 68, 67, 65, 65 % aux mêmes paliers. 31B v8 : 28 à 32 % de fixe à 174/min (le 31B est surtout variable).

**Trois réserves (déduit) :**
1. **La plage est étroite** (128 à 159 tokens par pas, +24 %). Le « fixe » est l'ordonnée à l'origine d'une droite
   prolongée 130 tokens plus loin que la dernière mesure. Il veut dire « ne bouge pas avec la charge dans la plage
   mesurée », pas « coût d'un pas vide ». Preuve : **au calme, un appel seul sur la carte avance d'un pas toutes les
   ≈ 9 ms** (médiane 9,3 ms sur A, 9,2 ms sur B, 24 appels ; § 2), moins que les 12,96 ms de la droite à 4 tokens.
   Le coût n'est donc pas une droite jusqu'à zéro. C'est attendu pour un modèle à experts (`E=128` dans `vllm.log`) :
   plus il y a de tokens par pas, plus d'experts sont lus, jusqu'à les lire tous.
2. **Ce que contient le fixe est inconnu.** Une borne, déduite : une instance charge 25,5 Gio de poids
   (`vllm.log`) ; si tous les experts sont lus à chaque pas, les lire une fois coûte au moins **≈ 8,2 ms** au débit
   théorique de la mémoire de la H100 (3,35 To/s). Les poids pourraient donc expliquer une bonne part des 12,96 ms. Le
   reste (passes du MTP, échantillonnage, lancements, CPU) n'est pas mesuré. Seul un profil le dira.
3. **La moyenne cache une distribution large** (histogramme ci-dessous) : 45 % des pas font 64 tokens ou moins (pas de
   décodage pur : ≈ 15 requêtes × 4 tokens), 20 % en font plus de 256 (pas avec un préremplissage). La droite décrit la
   moyenne, pas le coût de chaque type de pas.

`vllm:iteration_tokens_total` à 328/min (A, 3e passage, 45 392 pas) : ≤ 16 : 0,9 % · 17–32 : 9,7 % · 33–64 : 34,5 % ·
65–128 : 18,0 % · 129–256 : 16,5 % · 257–512 : 15,4 % · 513–1 024 : 4,6 % · 1 025–2 048 : 0,4 %.

## 2. « Les deux instances alternent sur la carte (pas de MPS) »

**Prouvé :**
- **Aucun de nos scripts ne démarre MPS** : zéro occurrence de `nvidia-cuda-mps-control`, `CUDA_MPS` ni « MPS » dans
  `pod/`, `charge/`, `outils/` (la seule occurrence de « mps » dans `seance.log` est l'unité « ms »).
- **La carte exécute un noyau presque tout le temps** : `nvidia-smi` donne 99,4 à 99,8 % d'occupation en moyenne sur
  chaque fenêtre de A et de B (900 relevés par palier), à 440–470 W pour 700 W permis, horloge à 1 980 MHz fixe,
  activité mémoire 53 %.
- **Les deux instances avancent au même rythme** : d'après leurs `vllm.log` séparés, une requête avance d'un pas toutes
  les 37 à 45 ms sur chaque instance (estimation : tokens par pas × requêtes en cours ÷ débit de génération). Lots
  moyens 16,2 et 14,8 requêtes à 328/min ; cache de la carte 34 et 26 % ; le routeur a réparti 210 126 et 208 423
  requêtes (A).

**Ce que l'argument de Fable ne prouve pas** : « chaque requête avance toutes les ≈ 40 ms, soit deux pas » est une
**identité** et non une observation. Le `/metrics` additionne les pas des deux instances ; si chacune fait 25 pas/s,
le total vaut 50/s, la « durée d'un pas » 20 ms et la période de chaque instance 40 ms, que les instances se
recouvrent ou non.

**Déduit (fort) :** sans MPS, la documentation de NVIDIA dit que les noyaux de deux processus ne s'exécutent jamais en
même temps : la carte passe de l'un à l'autre par tranches de temps. Avec une carte occupée à 99,5 %, les calculs des
deux moteurs se succèdent donc sur la carte. La période de 40 ms d'une instance contient son propre passage sur la
carte (≈ 20 ms en moyenne) et le passage de l'autre (≈ 20 ms). Le travail CPU d'une instance se cache derrière le
calcul de l'autre. Au calme, la présence d'un autre appel ne ralentit presque pas (période médiane 9,3 ms seul, 8,9 ms
avec un autre appel en vol, toutes instances confondues) : le partage ne coûte que quand la carte est pleine.

Le rythme d'un appel au calme selon le nombre d'autres appels en vol (A ; B est identique à ±1 ms) : 0 → 9,3 ms ·
1 → 8,9 · 2 → 11,9 · 3 → 12,8 · 4 → 14,3 · 5 → 17,1 · 6 → 19,9 · 7 → 22,3 · 8 et plus → 25,5 ms.

**Inconnu :**
- **ce que coûte l'alternance**, et donc **ce que MPS ferait gagner**. La carte n'est qu'à 65 % de sa puissance
  (le 31B seul tire 626–667 W et son horloge descend à 1 770–1 850 MHz en moyenne) : il reste peut-être de la place pour
  exécuter les deux moteurs en même temps, mais rien ne le mesure ;
- si l'hébergeur (Vast) avait activé MPS au niveau de l'hôte : non relevé (très improbable, à vérifier) ;
- le partage fin : qui attend qui, et combien de temps se perd à chaque changement de contexte.

## 3. Le premier token et le tour

### Premier token (A, 328/min, 3e passage ; les autres paliers et B à ±5 %)
| Morceau | Temps moyen | Part | Source |
|---|---|---|---|
| File du moteur | 0,048 s | 13 % | `request_queue_time` (prouvé) |
| Préremplissage | 0,092 s | 25 % | `request_prefill_time` (prouvé) |
| Dans vLLM, hors file et préremplissage | 0,125 s | 33 % | premier token vLLM − file − préremplissage (prouvé) |
| Avant vLLM (et retour du flux) | 0,110 s | 29 % | premier token client − premier token vLLM (prouvé) |
| **Premier token vu du client** | **0,374 s** | 100 % | journal (p99 0,74 s pour 2 s permis) |

**Prouvé : 62 % du premier token se passe hors de la file et du calcul du préremplissage.** Ce n'est pas seulement
« 0,12 s avant le moteur » (Fable) : il y a ≈ 0,12 s **dans** vLLM, entre l'heure d'arrivée posée par le frontal et
l'entrée dans la file du moteur, plus le retour du premier token au frontal ; et ≈ 0,11 s **avant** vLLM.

**Déduit :**
- **Le routeur n'explique pas les 0,11 s « avant vLLM »** : la v8, sans routeur, en a 0,13 s à 174/min (B2 et A4).
  Restent la réception HTTP, le gabarit et le découpage en tokens de ≈ 6 900 tokens par appel, et la livraison du flux.
- Dans les 0,125 s « dans vLLM » : une requête qui arrive attend le prochain tour de boucle du moteur pour entrer dans
  sa file, soit ≈ une demi-période (≈ 20 ms) en moyenne. Le reste (passage frontal → moteur → frontal) est inconnu.

**Inconnu :** la part du gabarit, du découpage, du HTTP, du routeur et du flux. vLLM n'en donne pas le détail ; il
faudrait ses traces par requête.

Ce qui attend dans la file n'attend pas faute de place : 0 requête « capacity », 0 à 3 « deferred » (rechargement du
cache depuis l'hôte) en fin de fenêtre. Cache servi : 93 % de préfixe trouvé ; 151 tokens neufs par appel en moyenne.

### Le tour (A, 328/min, 3e passage, 17 345 tours ; p95 recalculé 5,682 s, officiel 5,685 s)
| Morceau | Tour moyen (2,49 s) | Tours au-delà du p95 (6,58 s) |
|---|---|---|
| Génération des réponses (premier token → fin, tous appels) | **1,451 s (58 %)** | **4,18 s (64 %)** |
| Premier token (tous appels du tour) | 0,712 s (29 %) | 1,53 s (23 %) |
| Outils (union des appels d'outil) | 0,318 s (13 %) | 0,86 s (13 %) |
| Retard d'envoi du générateur | 0,004 s (0,2 %) | 0,005 s |
| Reste | 0,001 s | 0,002 s |
| Appels de modèle par tour | 1,90 | 3,63 |

**Prouvé : le tour lent est un tour à beaucoup d'appels.** Par nombre d'appels : 1 appel 1,03 s (44 % des tours),
2 → 2,59 s (30 %), 3 → 4,59 s (19 %), 4 → 5,27 s (7 %), 5 et plus → 7,5 s (0,6 %). Les outils valent ≈ 0,3 s par
tour d'outil : c'est le délai fixe du banc (`delai_outil_s = 0,3`), pas un coût du serveur. Une réponse fait en
moyenne 65,7 tokens, soit ≈ 20 pas à ≈ 37 ms.

### Histogrammes complets (A, 328/min, 3e passage ; tous les seaux de tous les paliers dans le JSON)
- Premier token vLLM (33 129) : ≤ 0,1 s : 0,1 % · 0,1–0,25 : 48,0 % · 0,25–0,5 : 50,1 % · 0,5–0,75 : 1,8 %.
- File (33 121) : ≤ 0,3 s : 99,9 % · 0,3–0,5 : 0,1 %. Préremplissage : ≤ 0,3 s : 100 %. **Les seaux de vLLM commencent à
  0,3 s : trop grossiers pour en tirer des quantiles** ; seules les moyennes servent.
- Intervalle entre deux sorties d'une requête, ITL (676 219) : ≤ 10 ms : 0,4 % · 10–25 : 5,7 % · **25–50 : 83,8 %** ·
  50–75 : 5,9 % · 75–100 : 3,1 % · 100–150 : 1,2 %.
- Temps par token produit (33 121) : ≤ 10 ms : 9,6 % · 10–25 ms : 90,4 % (moyenne 12,9 ms, MTP compris).
- Décodage d'une requête : ≤ 0,3 s : 8,4 % · 0,3–0,5 : 23,9 · 0,5–0,8 : 27,8 · 0,8–1 : 9,7 · 1–1,5 : 23,4 · 1,5–2 : 4,1 ·
  2–2,5 : 0,5 · 2,5–5 : 2,3 %.
- Requête de bout en bout (vLLM) : ≤ 0,5 s : 6,5 % · 0,5–0,8 : 31,7 · 0,8–1 : 17,6 · 1–1,5 : 23,7 · 1,5–2 : 16,3 · 2–2,5 :
  1,6 · 2,5–5 : 2,6 · 5–10 : 0,1 % (moyenne 1,09 s).
- Tokens recalculés au préremplissage : ≤ 50 : 14,3 % · 50–100 : 25,5 · 100–200 : 31,6 · 200–500 : 28,1 · 500–1 000 : 0,5 %.
- Tokens générés : ≤ 50 : 51,0 % · 50–100 : 28,4 · 100–200 : 17,9 · 200–500 : 2,6 %. Prompt : 6 901 tokens en moyenne.

## 4. `vllm.log` : graphes CUDA, mode sans graphe, avertissements

**Prouvé (les quatre instances v9 et les deux v8, mêmes réglages) :**
- Mode `FULL_AND_PIECEWISE`, `enforce_eager=False`. 51 tailles capturées de 1 à **512 tokens** (pas de 8 jusqu'à 256,
  puis de 16) ; capturés : 51 graphes partiels, 33 complets, 51 et 33 pour le préremplissage, 11 complets pour le
  décodage ; deux captures par instance (26–31 s et 0,59 Gio, puis 8–9 s et 0,37 Gio).
- **Pas au-delà de 512 tokens, donc exécutés sans graphe CUDA : 3,2 % des pas à 285/min, 5,0 % à 328/min** (A ; B
  identique). Ce sont les pas qui portent un préremplissage. Leur part du *temps* est inconnue : ils sont plus longs que
  la moyenne. Remplissage des tailles : les tailles vont de 8 en 8, le gaspillage par arrondi est faible (déduit).
- Huit compilations JIT pendant le service (FlashAttention, MoE, échantillonnage, rejet du MTP) : **toutes avant le
  premier palier**, pendant le test de santé (08:51–08:54 sur A, A commence à 09:04). Aucune dans une fenêtre mesurée.
- 645 et 2 042 avertissements « allocation failed with OOM » : **tous au chargement des poids** (08:42 et 08:48 sur A),
  quand la seconde instance charge pendant que la première tient sa place ; récupérés par l'allocateur, sans effet sur la
  mesure.
- Avertissements permanents, sans effet mesuré : `max_num_scheduled_tokens` fixé à 4 096 par le MTP (« peut être sous
  optimal ») ; `--quantization fp8` déprécié ; noyaux FlashInfer précompilés absents (compilés au démarrage) ;
  paramètres d'échantillonnage du modèle (`top_k 64`, `top_p 0,95`) pris par défaut.
- `observability_config` imprimé au démarrage : `cudagraph_metrics=False`, `enable_logging_iteration_details=False`,
  `otlp_traces_endpoint=None`. Ces trois options auraient donné la part des pas par type de graphe, la durée de chaque
  pas par instance, et le détail du premier token.

## 5. CPU par processus

Relevé `psutil` chaque seconde, **par famille** (le processus et tous ses enfants, additionnés), en % d'un cœur, moyenne
sur la fenêtre de A (B à ±3 points) :

| Processus | 285/min | 328/min (3e) | p95 à 328 |
|---|---|---|---|
| Instance 1 (frontal + moteur + enfants) | 156 % | 167 % | 194 % |
| Instance 2 (idem) | 154 % | 162 % | 187 % |
| Routeur | 34 % | 39 % | 46 % |
| Générateur (et robots) | 54 % | 56 % | 71 % |
| v8 31B, instance seule | — | 173–189 % (174–205/min) | |

**On peut conclure :** la machine est loin de son quota (26,9 vCPU ; ≈ 4,2 cœurs utilisés, plus le serveur d'outils
qui n'est pas relevé) ; le routeur, un seul processus, reste en moyenne à 40 % d'un cœur ; le CPU des instances monte
de 7 % quand la charge monte de 15 %.

**On ne peut pas conclure :**
- si un fil est à 100 %. 160 % peut être un fil du moteur à 100 % plus un frontal à 60 %, ou deux fils à 80 % : la
  somme par famille ne le dit pas ;
- et même un fil du moteur à 100 % ne prouverait rien seul : la boucle du moteur peut tourner en attendant la carte ;
- donc si le frontal (gabarit, découpage, flux, analyse des appels d'outil) est saturé, alors que c'est le premier
  suspect des 0,23 s hors moteur du premier token (§ 3).

Défaut de la sonde (prouvé) : la liste des enfants est refaite toutes les 30 s et le compteur repart de zéro ; d'où 22 à
27 relevés à 0 % sur 900 pour le routeur, soit une moyenne sous-estimée de ≈ 3 %.

## 6. Les 55 minutes du palier 299 de A, et le coût réel des robots

**Prouvé : un appel de robot n'est jamais revenu.** Conversation `W1-codepartage-03#848585182`, arrivée dans la
fenêtre (t = 1 076 s) : son agent a fini le tour 2 à t = 1 183,8 s. L'appel du robot pour le tour 3 n'a jamais été
journalisé (ni réponse, ni erreur, ni nouvel essai). Le vidage attend que tous les clients de la fenêtre aient fini,
jusqu'à `vidage_max_s` = 1 800 s ; il est allé au bout (fin du vidage à 3 303,9 s, « 1 client non fini »). **Pendant ces
30 minutes, les arrivées continuent à 299/min** : `charge/moteur.py` n'arrête les arrivées qu'après le vidage. D'où
72 665 appels de robots au lieu de ≈ 40 000.

**C'est arrivé trois fois sur onze paliers officiels**, pas une :
- A 299 : appel jamais revenu, vidage de 1 800 s ;
- B 314 : un appel Amazon Bedrock revenu après **1 196 s** (un seul essai, coût normal), vidage de 1 304 s ;
- B 328, 2e passage : appel jamais revenu (`W2-reportrefuse-01#1470726607`), vidage de 1 800 s.

Les deux paliers de 55 minutes et celui de 47 minutes, ce sont ces trois appels.

**Déduit :** le délai de 60 s de `charge/robots.py` (`timeout=60` d'httpx) borne chaque étape (connexion, lecture d'un
morceau), pas la durée totale de l'appel. Un fournisseur qui garde la connexion ouverte en envoyant des octets de temps
en temps n'est jamais coupé. Pourquoi ces trois appels ont traîné : **inconnu** (côté OpenRouter ou fournisseur). Le
remède serait une échéance totale par appel et l'arrêt des arrivées en fin de fenêtre ; ce document ne change pas le code.

### Coût réel des robots par palier (nos journaux : somme de `cout_usd` des lignes `type == "robot"` ; aucun appel sans coût)
| Palier | Durée | Total | Chauffe | Fenêtre | Après la fenêtre | Hors fenêtre |
|---|---|---|---|---|---|---|
| A 285 | 31,4 min | 3,61 $ | 1,02 | 1,81 | 0,77 | 50 % |
| **A 299** | **55,0 min** | **6,80 $** | 1,06 | 1,90 | **3,84** | **72 %** |
| A 314 | 30,6 min | 3,89 $ | 1,12 | 2,02 | 0,75 | 48 % |
| A 328 (1er) | 31,0 min | 4,00 $ | 1,17 | 2,10 | 0,74 | 48 % |
| A 328 (2e) | 30,9 min | 4,09 $ | 1,17 | 2,11 | 0,82 | 48 % |
| A 328 (3e) | 30,6 min | 4,05 $ | 1,18 | 2,10 | 0,78 | 48 % |
| B 285 | 30,4 min | 3,49 $ | 1,03 | 1,82 | 0,65 | 48 % |
| B 299 | 30,6 min | 3,67 $ | 1,07 | 1,90 | 0,71 | 48 % |
| **B 314** | **46,7 min** | **6,05 $** | 1,12 | 2,00 | **2,93** | **67 %** |
| B 328 (1er) | 30,8 min | 4,06 $ | 1,17 | 2,10 | 0,79 | 48 % |
| **B 328 (2e)** | **55,0 min** | **7,48 $** | 1,18 | 2,10 | **4,20** | **72 %** |
| **Total** | | **51,20 $** (A 26,44 · B 24,75) | 12,28 | 21,96 | 16,97 | **57 %** |

- **Les trois appels bloqués ont coûté ≈ 8,8 $** (le « après la fenêtre » au-delà de la médiane normale, 0,77 $ sur A et
  0,71 $ sur B).
- **En régime normal, 48 à 50 % du coût des robots est payé hors de la fenêtre mesurée** : ≈ 29 % pendant les 10 min de
  chauffe, ≈ 19 % pendant le vidage (5 à 6 min). On paie ≈ 31 min de robots pour 15 min mesurées, comme l'a vu Fable.
- Sur toute la campagne : 57 % des 51,20 $ hors fenêtre. S'y ajoutent les qualités au calme et les tests de capacité
  (≈ 0,3 $ ; total des robots de la campagne ≈ 51,5 $, comme dans `mesures/campagne26-h100-17-11.md`).

## 7. Coût par 1 000 conversations réussies

**Carte seule** (le coût d'exploitation : en production, il n'y a pas de robots). Réussies : le compte des rapports
officiels (`rapport.json`, conversations finies et réussies) :

| Machine, palier validé à 328/min | Réussies dans la fenêtre | Réussies par heure | Prix de la carte | **$ pour 1 000 réussies** |
|---|---|---|---|---|
| A, 3e passage | 4 530 / 4 875 (92,9 %) | 18 120 | 1,97 $/h | **0,109 $** |
| B, 2e passage | 4 494 / 4 873 (92,2 %) | 17 980 | 1,83 $/h | **0,102 $** |

C'est **≈ 0,10 $ de carte pour 1 000 conversations réussies**, comme l'a estimé Fable. Pour comparer : le 31B v8 à
174/min (B2) fait 2 382 réussies par fenêtre, soit ≈ 9 530/h ; au prix de 1,767 $/h relevé le 16/11, ≈ 0,19 $.

**Robots de test, à part** (aucun sens en production ; c'est le prix de la mesure) :
- pendant la fenêtre seulement : 2,10 $ pour 4 530 réussies, **≈ 0,46 $ pour 1 000** (A ; B 0,47 $) ;
- pour un palier complet (chauffe et vidage compris) : 4,05 $, ≈ 0,89 $ pour 1 000 ;
- pour toute la campagne : 51,20 $ pour 47 450 réussies dans les fenêtres des onze paliers, ≈ 1,08 $ pour 1 000.

## 8. Où va le temps à 328/min (machine A, 3e passage ; B identique à ±3 %)

Un tour moyen dure 2,49 s (p95 5,68 s pour 10 s permis). Parts du tour moyen :

| Poste | Temps par tour | Part | Statut | Ce qu'on ne sait pas |
|---|---|---|---|---|
| **Génération : le pas de la requête sur son instance** | ≈ 0,73 s | ≈ 29 % | déduit (moitié de la période) | |
| — dont la partie fixe du pas (12,96 ms sur 19,8) | ≈ 0,47 s | ≈ 19 % | prouvé (droite), contenu **inconnu** | poids (≥ 8,2 ms si tous les experts sont lus, déduit) / MTP / échantillonnage / lancements / CPU |
| — dont la partie variable (0,0436 ms × 158 tokens) | ≈ 0,25 s | ≈ 10 % | prouvé (droite) | répartition entre attention, MoE, pas sans graphe |
| **Génération : attente du passage de l'autre instance** | ≈ 0,73 s | ≈ 29 % | **déduit** (pas de MPS, carte occupée à 99,5 %) | **inconnu** : gain possible de MPS ; temps perdu aux changements de contexte |
| Premier token : file du moteur | 0,091 s | 3,7 % | prouvé | |
| Premier token : préremplissage | 0,176 s | 7,1 % | prouvé | part du rechargement depuis l'hôte |
| Premier token : dans vLLM hors file et préremplissage | 0,238 s | 9,6 % | prouvé | **inconnu** : frontal → moteur, attente du tour de boucle (≈ 20 ms par appel, déduit), retour |
| Premier token : avant vLLM et flux | 0,209 s | 8,4 % | prouvé | **inconnu** : HTTP, gabarit, découpage en tokens, routeur (petit, déduit de la v8) |
| Outils (délai fixe du banc, 0,3 s par tour d'outil) | 0,318 s | 12,8 % | prouvé | — (choix du banc, pas du serveur) |
| Retard d'envoi du générateur | 0,004 s | 0,2 % | prouvé | |
| CPU des moteurs, des frontaux, du routeur | (sous les lignes ci-dessus) | — | | **inconnu** : relevé par fil absent |

Le tour p95 (6,58 s au-delà du p95) a la même forme avec 3,6 appels : génération 64 %, premier token 23 %, outils 13 %.

**En une phrase :** à 328/min, un peu plus de la moitié du tour est le décodage. Dans ce décodage, la moitié est
probablement l'attente de l'autre instance, et les deux tiers du pas propre ne dépendent pas de la charge. Près d'un
tiers du tour est le premier token, dont les deux tiers se passent hors de la file et du préremplissage.

### Ce qu'une séance de diagnostic devrait mesurer pour combler les trous
1. **nsys sur les deux instances en même temps**, à 328/min, 30 à 60 s, avec une horloge commune : la frise des noyaux
   par processus (les deux moteurs se succèdent-ils, et avec quels trous ?), le temps par pas en multiplications et
   experts, attention, MTP, échantillonnage, et les pas sans graphe CUDA.
2. **La durée de chaque pas par instance** : `enable_logging_iteration_details` et `cudagraph_metrics` de vLLM (tous deux
   à `False` dans nos `vllm.log`), sur les deux instances, horodatés. C'est la mesure directe de l'alternance et de la
   droite par instance, et la part des pas par type de graphe.
3. **Une instance seule à la même charge par instance** (164/min, même place mémoire par instance), sans rien changer
   d'autre : sa durée de pas à ≈ 158 tokens dit ce que coûte le partage de la carte.
4. **Le bras MPS** prévu au plan : même 328/min, même montée, service MPS allumé ; et l'état de la carte avant tout
   (`nvidia-smi -q` : mode de calcul, type de processus « C » ou « M+C »), pour exclure un MPS de l'hôte.
5. **CPU par fil** chaque seconde (frontaux, moteurs, routeur, générateur, serveur d'outils), et une pile Python
   (`py-spy dump`) du frontal et du moteur à 328/min : un fil est-il à 100 % ?
6. **Le détail du premier token** : traces par requête de vLLM (arrivée, découpage fini, entrée en file, planifiée,
   premier token, envoyé) et horodatage du routeur (reçu, relayé, premier octet rendu), pour couper les 0,45 s par tour
   passées hors de la file et du préremplissage.
7. **Les compteurs DCGM** (SM actifs, cœurs tenseurs, activité mémoire) : la sonde sait les lire (`dcgmi`), mais aucun
   relevé n'existe dans nos journaux. Ils diraient s'il reste de la place sur la carte pour deux moteurs simultanés.
