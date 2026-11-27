# Pourquoi Granite et LFM2 saturent si bas (diagnostic gratuit, 21/11/2026)

> Travail sans GPU, sur l'archive de la location commune du 21/11
> (`~/.cache/agent-sous-charge/seances/porte0-epinglage-20261121-0237.finale/seance/atelier/`, notée `A/` plus bas).
> Rapport de la séance : `mesures/porte0-epinglage-21-11.md`. Rien loué, rien téléchargé. Scripts d'analyse jetables
> (hors dépôt). Heures des journaux de vLLM en UTC (Paris − 1 h).
>
> Sources lues, par essai : `A/essais/<essai>/rapport.json`, `essai.json`, `journal.jsonl` (sondes processeur),
> `thermique.jsonl` ; par service : `A/services/<service>/service-{1,2}/iterations-<pid>.jsonl` (un pas par ligne,
> horodaté à la réception par le frontal), `traces-<pid>.jsonl` (une requête par ligne, horloge du cœur moteur),
> `vllm.log` (démarrage, statistiques des graphes CUDA toutes les 10 s), `routeur-traces.jsonl`. Toutes les moyennes
> sont prises dans la fenêtre de mesure de chaque essai (150 s, bornes de `rapport.json`).

## 1. Le goulot

**En une phrase : chez les hybrides, chaque pas qui porte du préremplissage tourne sans graphe CUDA et coûte une
soixantaine de millisecondes presque fixes, alors qu'ils n'émettent qu'un jeton par conversation et par pas (pas de
MTP). Il leur faut donc environ trois fois plus de pas que le 26B pour le même texte, et ces pas sont lents. Le plafond
MNS 64 transforme ensuite ce pas lent en plafond de conversations servies.** La carte attend : 345 à 410 W.

Ce qui est établi, chiffres à l'appui, et ce qui reste une hypothèse :

### 1.1 Le débit servi, comparé au besoin
Un client du rejeu fait 6,37 appels (26B à 535/min : 56,8 appels/s reçus au routeur, `routeur-traces.jsonl`). Il faut
donc ≈ 89 appels/s à 837/min et ≈ 102 appels/s à 963/min, pour les deux instances réunies.

| Mesure (fenêtre, deux instances) | 26B témoin, 535 | Granite MNS 64, 837 | Granite MNS 256, 963 | LFM2 MNS 64, 837 |
|---|---|---|---|---|
| Appels servis par seconde (`traces`) | **56,8** (tenu) | **29,7** | **57,3** | **57,3** |
| Pas par seconde, par instance | 31 | 18 | 28 à 30 | 43 à 44 |
| Période moyenne d'un pas | 32 ms | 55 à 57 ms | 33 à 36 ms | 23 ms |
| Conversations en décodage par pas | 19 à 20 | 62 (le plafond MNS) | 57 à 63 | 31 à 33 |
| Jetons par conversation et par pas | 4 (3,21 acceptés, `mtp_tokens_par_pas`) | 1 | 1 | 1 |
| Temps par jeton émis, p50 (`traces`) | 10,0 à 10,3 ms | **54 à 56 ms** | **74 à 77 ms** | **29 à 30 ms** |
| Jetons de prompt recalculés par appel | 155 à 159 | **670 à 691** | **705** | 163 |
| Pas sans graphe CUDA (« NONE », `vllm.log`) | 9 à 10 % | **64 %** | 16 % (≈ 4 800 jetons chacun) | **34 à 37 %** |
| Attente dans la file du moteur, p50 | 0,00 s | 11,7 à 11,9 s | 1,1 s | 4,3 à 4,5 s |
| Préemptions | 0 | 0 | 0 | 0 |
| Puissance moyenne | 626 W | 344 W | 477 W | 409 W |

(Granite MNS 64 à 963/min donne les mêmes valeurs à ± 5 % : 32,6 appels/s, 52 ms par jeton, 553 à 579 jetons
recalculés par appel.)

Tous les candidats servent au mieux ≈ 57 appels/s, soit exactement ce que le 26B sert à 535/min sans forcer, quand il en
faudrait 102. L'écart à combler est de ×1,8.

### 1.2 La loi de Little retrouve le plafond mesuré
- **Granite MNS 64** : 62 places occupées en permanence (le plafond MNS), file de 12 s. Une place sert un appel en
  0,16 s (planification → 1er jeton, p50) + 72,8 jetons × 55 ms ≈ 4,2 s, donc 62 / 4,2 ≈ **15 appels/s par
  instance**. Mesuré : 15,1 et 14,6 (`traces-12611.jsonl` et service-2 de `p0-granite-x2-mps-20261121-024242`). Le
  débit est entièrement fixé par MNS × temps par jeton.
- **LFM2 MNS 64** : à pleine occupation, 63 / (0,11 s + 49 jetons × 29 ms ≈ 1,5 s) ≈ 41 appels/s par instance, soit
  ≈ 82 pour deux, moins que les 89 demandés à 837/min. La file monte, les clients raccrochent après 30 s
  (`patience_s` 30, `journal-pilote.jsonl`), la charge retombe, et le cycle reprend : `vllm.log` de LFM2 alterne
  « Running: 63 reqs, Waiting: 270 » et « Running: 0, Waiting: 0 » toutes les 20 à 30 s (03:15:17 à 03:18:37 UTC,
  `p0-lfm2-x2-mps-20261121-031022/service-1/vllm.log`). L'occupation moyenne de 33 places en est la conséquence, pas la
  cause.
- **Granite MNS 256** : la place n'est plus le plafond (jusqu'à 256 en cours), mais le temps par jeton passe à 75 ms et
  la même oscillation apparaît (« Running: 256, Waiting: 125 » puis « Running: 0 », 03:31 à 03:35 UTC). Même en
  occupant 256 places en permanence, il serait au mieux à la limite des 102 appels/s.

### 1.3 Pourquoi le temps par jeton est si long : les pas mixtes sans graphe
- **Les graphes CUDA s'arrêtent à 128 jetons chez les hybrides, à 512 chez le 26B.** `vllm.log` de Granite (ligne 14) :
  `cudagraph_capture_sizes` de 1 à 128, `max_cudagraph_capture_size` 128, graphes complets (FULL) pour le décodage seul
  jusqu'à 64 (ligne 47 : « PIECEWISE=19 (largest=128), FULL=11 (largest=64) »). Même chose pour LFM2. Le 26B capture
  jusqu'à 512 (`p0-26b-reference-20261121-020814/service-1/vllm.log`, ligne 23). L'écart suit le produit
  MNS × jetons par pas (64 × 1 contre 64 × 4 avec MTP 3) : c'est notre lecture des journaux, à vérifier dans
  `vllm/config` de la 0.32.
- **Tout pas qui mêle préremplissage et décodage dépasse donc 128 jetons et tourne sans graphe.** Tableaux
  « CUDAGraph Stats » de la fenêtre : Granite MNS 64, 64 % des pas en « NONE », 935 jetons en moyenne ; LFM2, 34 à 37 %
  en NONE (366 jetons) ; le 26B, 9 à 10 % seulement, ses pas mixtes ordinaires (264 jetons) restant en graphe
  « PIECEWISE ». Exemple, `p0-granite-x2-mps-20261121-024242/service-1/vllm.log`, lignes 2273 à 2330 (02:46:12 UTC) :
  64 pas FULL à 61-64 jetons, puis une longue liste de pas NONE de 266 à 1 993 jetons.
- **Ces pas ont un coût presque fixe.** Les horodatages sont pris par le frontal et vLLM ordonnance un pas d'avance, si
  bien qu'on ne peut pas attribuer chaque durée à son pas ; les moyennes, elles, tiennent :
  - Granite MNS 256 : 84 % de pas de décodage pur à 7,7 ms (p50), période moyenne 35 ms, donc un pas mixte (≈ 4 800
    jetons) ≈ 180 ms ;
  - Granite MNS 64 : période 56 ms avec 64 % de pas mixtes (≈ 935 jetons), donc un pas mixte ≈ 85 ms ;
  - d'où, pour Granite, **≈ 60 ms fixes par pas mixte + ≈ 24 ms par millier de jetons**. Pour LFM2 (24 couches au lieu
    de 40), ≈ 38 ms par pas mixte de ≈ 300 jetons, contre 6 à 7 ms en décodage pur. Pour le 26B, un pas mixte ne coûte
    qu'environ 11 ms de plus qu'un pas pur (38 contre 27 ms, p50).
  - Un pas de 64 décodages purs sous graphe coûte 5 à 8 ms chez Granite : le calcul du modèle n'est pas le problème,
    c'est ce qui entoure le pas sans graphe.
- **Ce que dit la documentation publique.** Le billet de l'équipe vLLM sur les hybrides explique que les noyaux Triton des
  couches Mamba ont un coût de lancement processeur qui « peut fortement nuire » aux petits lots et aux modèles à peu de
  paramètres actifs, et que les graphes complets pour le décodage, avec des graphes par morceaux pour les lots mixtes
  (`FULL_AND_PIECEWISE`), ont été nécessaires ; pour granite-4.0-h-tiny précisément, le mode par morceaux seul y est
  « nettement moins bon » ([PyTorch, « Hybrid Models as First-Class Citizens in vLLM », 2025](https://pytorch.org/blog/hybrid-models-as-first-class-citizens-in-vllm/)).
  Nos pas mixtes, eux, ne sont même pas par morceaux : ils sont entièrement sans graphe.
- **Hypothèse non prouvée** : que les ≈ 60 ms fixes soient du lancement de noyaux par le processeur (40 couches, dont 36
  Mamba2 à plusieurs noyaux Triton chacune, plus le MoE en Triton avec la configuration par défaut, « Using default MoE
  config. Performance might be sub-optimal! » pour E=64,N=512, ligne 44 du journal de Granite). La carte peu chargée
  (344 W) va dans ce sens. Mais la décomposition du pas est impossible avec ces journaux : py-spy a été refusé (« Permission
  denied (os error 13) », `A/essais/*/pyspy-moteur_*.txt`), il n'y a ni nsys ni processeur par fil, et la durée de pas
  écrite par vLLM (`ms` dans `iterations-*.jsonl`, 0,03 ms en p50) ne mesure que le lancement asynchrone, pas le calcul.

### 1.4 Deux multiplicateurs propres à Granite
- **Il recalcule ≈ 4,3 fois plus de prompt par appel que le 26B** (670 à 705 jetons contre 155 à 159). Cause lue au
  démarrage : « Setting attention block size to 400 tokens to ensure that attention page size is >= mamba page size »
  (`vllm.log` de Granite, ligne 37) et le mode de cache Mamba « align » (ligne 12). Le cache ne reprend qu'à une frontière
  de 400 jetons, et l'état de Mamba n'est pas gardé après la réponse : chaque tour recalcule jusqu'à 400 jetons de plus,
  plus la réponse précédente. LFM2 a des blocs de 16 jetons (« kv lcm block sizes 16 », ligne 51 de son journal) et
  recalcule comme le 26B (163 jetons). Plus de jetons à préremplir, c'est plus de pas mixtes (64 % contre 37 %).
  Le même défaut est signalé chez vLLM pour Qwen3.5 (blocs de 528 jetons), fermé sans correctif le 28/10/2026 comme
  « limitation de la conception actuelle » ([vllm#40696](https://github.com/vllm-project/vllm/issues/40696)).
- **Pas de MTP** : le 26B émet 3,21 jetons acceptés par conversation et par pas (`essai.json`, `mtp_tokens_par_pas`),
  les hybrides 1. Pour le même texte, il leur faut ≈ 3 fois plus de pas, donc 3 fois plus d'exposition au coût fixe.

### 1.5 Ce qui n'est pas en cause (vérifié)
- **Le routeur** : relais p99 de 1,3 à 4,8 ms dans tous les essais (`routeur-traces.jsonl`, reçue → relayée).
- **La compilation à la volée** : 2 ou 3 avertissements « Triton kernel JIT compilation during inference » par instance,
  tous pendant la chauffe (02:44 UTC pour Granite, 03:11-03:12 pour LFM2), aucun dans les fenêtres.
- **La mémoire du cache** : 10 % utilisés pour Granite, 2 % pour LFM2 ; 0 préemption partout.
- **Les hits du cache de préfixe** : 92 à 98 % (le problème de Granite est la granularité, pas le taux).
- **La carte** : 47 °C au plus, aucun ralentissement (`rapport.json`, `carte`).
- **Le processeur, en gros** : 110 à 143 % par instance (API + moteur) pour les hybrides, contre 157 % pour le 26B qui
  tient (`journal.jsonl`, sondes `cpu_modele`, `cpu_modele_2`). Pas de saturation visible au niveau du processus ; au
  niveau du fil, on ne sait pas.
- **MPS lui-même** : non séparable avec ces données (aucun essai des hybrides à une instance). Le 26B tient sous MPS.

## 2. Ce qu'il faudrait changer pour tenir 963/min

Rappel de la cible : ≈ 102 appels/s, soit ×1,8 sur le meilleur essai de chaque candidat. Aucun levier seul ne donne
×1,8 de façon démontrée. Chances estimées sans mesure, à prendre comme des ordres de grandeur.

| Levier | Ce qui le soutient | Chance d'atteindre ×1,8 |
|---|---|---|
| **Plus d'instances sous MPS (3 ou 4)** | Si le coût fixe est du lancement processeur, chaque instance a son propre processus et les lancements se font en parallèle ; la carte est à 345-410 W, il y a de la marge ; les poids tiennent (13 à 16 Go par instance, cache utilisé ≤ 10 %). Rien dans nos données ne l'a testé pour les hybrides (le « MPS 75 % » de l'atelier ×N concernait le 26B). | ≈ 1 sur 3 (le meilleur rapport gain/coût, essai de quelques minutes) |
| **Graphes pour les pas mixtes** (`max_cudagraph_capture_size` 512 ou 1024 dans `--compilation-config`) | 64 % des pas de Granite et 35 % de ceux de LFM2 sont sans graphe ; le 26B, avec des graphes jusqu'à 512, ne paie que ≈ 11 ms par pas mixte. Limite : en mode par morceaux, vLLM coupe le graphe autour de `mamba_mixer2` et `short_conv` (`splitting_ops`, ligne 14 du journal), donc la partie Mamba reste sans graphe ; et le billet vLLM note que le mode par morceaux seul est médiocre pour granite-h-tiny. | Gain partiel probable ; ≈ 1 sur 5 de suffire seul |
| **LFM2 plutôt que Granite** | LFM2 n'a pas le défaut des blocs de 400 jetons (163 jetons recalculés par appel, comme le 26B), son pas mixte coûte ≈ 38 ms contre ≈ 85 ms. Il lui manque ≈ ×1,25 à pleine occupation (82 contre 102 appels/s). | Le candidat à garder si on reprend |
| **Une brouillonne de spéculation (tête MTP ou EAGLE entraînée sur notre trafic)** | C'est l'avantage structurel du 26B : 3,21 jetons par pas. Le plan du moonshot la chiffre 3 à 5 $ sur A100 (`banc/plan-moonshot-19-11.md` § 3). La documentation de vLLM prévoit un traitement particulier pour « align » combiné à la spéculation sur un hybride ([mamba_utils, docs vLLM](https://docs.vllm.ai/en/stable/api/vllm/v1/worker/mamba_utils/)), donc le cas existe, mais rien n'est mesuré ici. | Le levier le plus fort sur le papier, ≈ 1 sur 3, mais demande un entraînement |
| **Une seule instance sans MPS, MNS 128-256** | Lit les poids une fois par pas au lieu de deux et double les graphes (capture liée au MNS). Mais si le coût fixe est du lancement processeur, on perd le parallélisme des deux processus. Outillé, non joué. | ≈ 1 sur 5 ; surtout utile comme diagnostic (isole MPS) |
| **Granite : un cache Mamba plus fin** | Le mode « align » est imposé quand le modèle ne gère pas le mode « all » ([recherche sur la configuration de vLLM, docs](https://docs.vllm.ai/en/v0.18.2/api/vllm/model_executor/models/config/)) ; vllm#40696 fermé sans correctif. La fusion vllm#45845 (juin 2026) touche la rétention des instantanés Mamba, pas la taille des blocs ([vllm#45845](https://github.com/vllm-project/vllm/pull/45845)). | Faible dans vLLM 0.32 |
| **Une version plus récente de vLLM** | Rien dans nos données ; le défaut de granularité est déclaré « limitation de conception ». Le support des hybrides évolue vite, mais aucune note publique lue ici ne vise les pas mixtes sans graphe. | Inconnue, faible à modérée |
| **SGLang** | SGLang a un cache dédié aux hybrides (`MambaRadixCache`, réservoirs Mamba et KV séparés, `--mamba-full-memory-ratio`) ([PyTorch, « Hybrid Models Meet SGLang »](https://pytorch.org/blog/hybrid-models-meet-sglang-more-than-full-attention/), [LMSYS, Unified Radix Cache, 08/2026](https://lmsys.org/blog/2026-08-11-unified-radix-cache/)), ce qui pourrait lever la contrainte des 400 jetons. Le support de Granite 4.0-H et de LFM2-8B-A1B n'est pas confirmé par une source officielle lue ici. Notre image a déjà SGLang 0.5.23 (`mesures/sglang-w4-20-11.md`), qui ne battait pas vLLM sur le 26B. | ≈ 1 sur 4, risque d'installation |
| **Régler le MoE de Granite** (`benchmark_moe.py` pour E=64,N=512 sur H100) | Avertissement de configuration par défaut au démarrage ; LFM2 avait une configuration réglée. | Quelques pour cent, ne suffit pas |
| **Un autre candidat** | Ce qui fait tenir le 26B : attention seule (pas de pas mixte sans graphe), graphes jusqu'à 512, MTP. Un petit modèle à attention pure avec une tête de spéculation disponible garderait ces trois atouts. | À chiffrer par une nouvelle porte 0 ; chance non estimable sans nom ni mesure |

Lecture d'ensemble : pour un candidat hybride, la combinaison la plus crédible serait **LFM2, 3 ou 4 instances sous
MPS, graphes jusqu'à 512**, à essayer d'abord à 837 puis 963. Si ça ne suffit pas, seule la spéculation entraînée
change l'ordre de grandeur, et elle coûte un entraînement. La reprise par une porte 0 bis demanderait un nouvel oui
d'Amir (la porte 0 a déjà consommé ≈ 3 $).

## 3. Et même à 963/min, il resterait la qualité
Le débit ne suffit pas : un candidat devrait passer les critères de qualité du banc (τ³-bench banking_knowledge), ce que
la porte 0 n'a pas mesuré (rejeu sans robots, `mesures/porte0-epinglage-21-11.md` en tête). Ce que nos données disent :
- **Le 26B lui-même n'a passé la règle qu'après distillation** : 315/360 d'origine, 340/360 distillé, contre 345 pour le
  31B sur la même machine (`mesures/distillation-26b-17-11.md` § 1 ; `HISTORIQUE.md`, 17/11, 0 h 59 → 5 h 03).
- **Ce que la distillation a coûté** : ≈ 6,9 $ de carte pour la séance réussie (4 h 04 à 1,70 $/h) et ≈ 2 $ de robots ;
  avec les deux essais ratés, **≈ 14 $ en tout** (`mesures/distillation-26b-17-11.md` § 4), puis ≈ 4,6 $ de mise au
  point (`HISTORIQUE.md`, 17/11, 5 h 04 → 7 h 28), avant même la campagne officielle.
- **Pour un élève hybride, le plan du moonshot chiffre déjà** : porte 1 (LoRA sur les 2 584 conversations existantes,
  retokenisées, puis qualité au calme sur 360 conversations) **3 à 8 $**, seuil ≥ 310/360 ; le chemin complet jusqu'à la
  confirmation **≈ 35 à 70 $** (`banc/plan-moonshot-19-11.md` § 3). Le principal risque y est écrit : un élève à 1B actif
  peut perdre la lecture de la politique et de la base de connaissances ; le seul repère publié cité est un 3B distillé
  sur τ² retail, pass^1 de 2,5 à 40 % (même fichier, risques).
- Aucune mesure de qualité de Granite ou de LFM2 n'existe dans nos données. Indice indirect seulement : sur le même
  rejeu, les réponses de LFM2 sont 18 % plus courtes que celles de Gemma (× 0,819, rapport § 3), ce qui ne dit rien de
  leur justesse.
