# Épingler la jonction du préfixe commun : simulateur, crochet, essai proposé (20/11/2026, Mac, 0 $)

> Suite de `banc/cache-kv-prefixe-vllm-20-11.md` (levier 0 puis levier 1) et de la relecture de Sol
> (`banc/relecture-cache-kv-sol-20-11.md`). Rien loué, rien poussé, aucun poids. Données relues :
> `~/.cache/agent-sous-charge/seances/sglang-w4-20261120-0008.finale/` (essais `sw-reference-06` à `10`, collecte,
> pas mesurés des services). Résultats bruts des simulations : bloc-notes de la session (`sim/*.json`, séries par seconde).

## 1. En une ligne
**Le simulateur du vrai ordonnanceur de vLLM 0.32 refait la falaise mesurée à 615/min (6 instances sur 8 passent le critère
écrit avant, les épisodes tombent à la même seconde que mesuré) et, avec la jonction épinglée, le temps passé en chute tombe
de 222 s à 19 s sur les 8 instances (−91 %), 31 épisodes à 4, aucune perte de jonction ; rien ne change à 535/min.** Le
crochet qui fait cela est écrit, désactivé par défaut, vérifié contre le vrai gestionnaire de cache (5 points sur 5) et par
23 tests. Relu par Sol : le simulateur est une reconstruction conditionnelle (il reprend le ralentissement mesuré des
mêmes essais), pas une prédiction indépendante ; contrôles durcis et essai corrigé aux § 7 et 8 : T E E T puis T E si le
mécanisme est observable, exploratoire, ≈ 1 h 50 à 2 h 40 dans la location de la porte 0.

## 2. Le simulateur (`outils/rejouer_cache_vllm.py charge <essai>`)
**Ce qui vient de vLLM, sans réécriture.** L'ordonnanceur asynchrone, le gestionnaire de cache hybride, le réservoir LRU et
le côté ordonnanceur du connecteur de déchargement simple sont ceux de vLLM **0.32.0** (source locale
`~/.cache/agent-sous-charge/src/vllm`, commit `5df63a7`), importés dans le venv CPU (`venv-vllm-cpu`). L'admission
(`scheduler_reserve_full_isl`, réservations des chargements, arrêt au premier refus), la recherche des hits, la troncature
hybride, la copie privée des blocs pleins rechargés, les écritures vers l'hôte qui tiennent leurs blocs jusqu'à la fin de la
copie et l'éviction sont donc exactement celles du moteur. Deux contournements pour tourner sans GPU ni poids : un config.json
local de 32 768 jetons sert de modèle à l'ordonnanceur (la géométrie du cache est donnée à part), et l'inspection de
l'architecture se fait dans le processus avec un module `einops` vide (l'ordonnanceur n'en a pas besoin).

**La forme du 26B.** 5 groupes glissants (fenêtre 1 024, blocs de 16) et 1 groupe plein (blocs de 32), pages de 640 Kio,
**16 309 blocs**, hôte 200 Gio (**327 680 blocs**), rétention 32, MNS 64, MBT 4 096, 3 jetons spéculatifs sans chute EAGLE,
deux lots en vol. Contrôle : la géométrie redonne **136 713 jetons** affichés, le chiffre exact du journal de vLLM.

**Ce qui est simulé.**
- Les pas : aucun calcul ; chaque pas dure la médiane des pas mesurés du même service à contenu égal (jetons de
  préremplissage, requêtes en décodage), multipliée par le facteur mesuré de la même fenêtre de 2 s de l'essai (somme des pas
  mesurés sur somme des durées prédites). Ce facteur porte ce que le contenu n'explique pas : l'autre instance sous MPS, le
  plafond électrique. Une part est due à l'épisode lui-même ; l'imposer au bras épinglé lui serait défavorable si ces
  ralentissements étaient causés par la chute, ce qui reste une hypothèse (contention MPS, copies et taille des lots
  changent ensemble ; relecture de Sol).
- Le MTP : chaque jeton proposé accepté avec la probabilité 0,86 (3,24 jetons par pas ; mesuré 3,20 à 3,22).
- Les copies hôte ↔ carte : un flux de chargement et un flux d'écriture à 25 Gio/s chacun, rendus au pas qui suit leur fin.
- Les clients : les appels enregistrés de l'essai, en boucle fermée (premier appel à son heure ; chaque suivant à la fin
  simulée du précédent plus l'écart enregistré). Jetons synthétiques : 6 123 de préfixe commun, puis l'historique propre ;
  un appel reprend le prompt précédent et sa sortie moins 15 jetons (mesuré : hit − (entrée + sortie) ≈ −31, arrondi compris).

## 3. Le critère de réalisme, écrit avant, et ce qu'il donne
Sans épinglage, le simulateur doit retrouver : (a) des épisodes (plus de 30 k jetons par seconde tirés de l'hôte) à 615/min
et aucun à 535/min ; (b) ≈ 265 blocs par requête hors épisode (220 à 320) et une montée au-delà de 450 pendant ; (c) des
évictions qui passent de ≈ 5 000 à au moins 10 000 blocs/s ; (d) la part de la carte qui tombe sous 0,5. Le point (d) a été
précisé avant la première comparaison sur un essai complet : minimum sur les secondes d'au moins 20 k jetons repris (la
médiane de l'épisode mesuré vaut 0,73, le creux 0,25).

Essais de la séance `sglang-w4` (référence, 2 instances sous MPS), chaque instance simulée seule, pas imposés par l'heure :

| Essai, instance | Mesuré : chute (s), épisodes | Simulé : chute, épisodes | Blocs/req. hors → max (simulé ; mesuré) | Évictions hors → max /s (simulé ; mesuré) | Critère |
|---|---|---|---|---|---|
| 06 (615), i1 | 38, 3 | 29, 4 | 271 → 555 ; 271 → 658 | 5 148 → 14 649 ; 5 189 → 14 516 | oui |
| 06 (615), i2 | 30, 5 | 29, 6 | 267 → 559 ; 270 → 559 | 5 005 → 14 559 ; 4 952 → 12 882 | oui |
| 07 (615), i1 | 32, 4 | 23, 3 | 272 → 619 ; 268 → 588 | 5 120 → 15 612 ; 5 187 → 15 075 | oui |
| 07 (615), i2 | 70, 6 | 52, 4 | 269 → 573 ; 269 → 560 | 5 012 → 14 652 ; 4 933 → 13 379 | oui |
| 08 (615), i1 | 44, 4 | 24, 4 | 269 → 496 ; 271 → 589 | 5 084 → 13 154 ; 5 182 → 15 076 | oui |
| 08 (615), i2 | 10, 3 | 8, 3 | 270 → 390 ; 272 → 398 | 5 004 → 9 275 ; 5 031 → 8 969 | **non** (b, c, d) |
| 09 (615), i1 | 64, 7 | 49, 5 | 270 → 567 ; 272 → 593 | 5 085 → 15 460 ; 4 999 → 14 761 | oui |
| 09 (615), i2 | 22, 4 | 8, 2 | 270 → 507 ; 271 → 495 | 4 998 → 11 154 ; 5 025 → 13 927 | **non** (d) |
| 10 (535), i1 et i2 | 0, 0 | 0, 0 | 270 et 274 ; 278 et 272 | 4 438 et 4 349 ; 4 417 et 4 320 | oui |

- Les épisodes simulés démarrent à la même seconde que les mesurés, à 1 ou 2 s près (07 i2 : 376-405 contre 374-410 ;
  467-483 contre 468-486 ; 713-718 contre 712-718 ; 09 i1 : 387-419 contre 383-421).
- La part de la carte hors épisode est 0,964 à 0,965 dans les deux ; pendant, elle tombe à 0,0 à 0,30 (mesuré 0,25 à 0,30).
- Le simulateur sous-estime un peu : 222 s de chute contre 310 s mesurées sur les 8 instances. Les deux échecs du critère
  sont les instances qui chutent peu : en 08 i2 le mesuré lui-même reste sous les seuils (398 blocs, 8 969 évictions/s) et le
  simulé le suit de près (390, 9 275) ; en 09 i2 seule la part de la carte au plus bas manque (épisodes simulés plus courts,
  8 s contre 22).
- Jetons affichés : 136 713, comme le journal de vLLM.

**Ce que le réalisme ne couvre pas.** Avec les pas par le contenu seul (sans le facteur de l'heure), le simulateur ne fait
qu'un épisode de 4 s sur l'essai 07, instance 2 (mesuré : 70 s en 6 épisodes) : les blocs par requête n'y dépassent pas
414, le critère échoue (b).
La falaise naît donc de la mécanique du cache **déclenchée par un ralentissement du pas** (de ≈ 35 à 50-70 ms pendant 2 à 4 s,
par exemple à 372-376 s dans l'essai 07, instance 2) : plus de requêtes en cours, l'usage passe 0,9, la jonction tombe, et la
boucle décrite le 20/11 s'entretient. Le simulateur impose ces ralentissements, il ne les prédit pas.

## 4. Avec l'épinglage (même trafic, mêmes pas imposés)
| Essai, instance | Chute témoin → épinglé (s) | Épisodes | Blocs/req. max | File « capacity » max | Bout en bout p95 (s) | Premiers tours à 6 112 |
|---|---|---|---|---|---|---|
| 06, i1 | 29 → 0 | 4 → 0 | 555 → 273 | 27 → 9 | 1,81 → 1,82 | 98,8 % → 99,97 % |
| 06, i2 | 29 → 2 | 6 → 1 | 559 → 298 | 16 → 1 | 1,75 → 1,74 | 98,6 % → 99,97 % |
| 07, i1 | 23 → 4 | 3 → 1 | 619 → 323 | 16 → 0 | 1,85 → 1,84 | 98,9 % → 99,97 % |
| 07, i2 | 52 → 6 | 4 → 1 | 573 → 328 | 54 → 27 | 2,19 → 1,93 | 98,0 % → 99,97 % |
| 08, i1 | 24 → 0 | 4 → 0 | 496 → 272 | 15 → 0 | 1,85 → 1,83 | 99,0 % → 99,97 % |
| 08, i2 | 8 → 0 | 3 → 0 | 390 → 272 | 0 → 0 | 1,68 → 1,69 | 99,7 % → 99,97 % |
| 09, i1 | 49 → 7 | 5 → 1 | 567 → 313 | 35 → 4 | 2,11 → 1,90 | 97,4 % → 99,97 % |
| 09, i2 | 8 → 0 | 2 → 0 | 507 → 270 | 0 → 0 | 1,70 → 1,70 | 99,4 % → 99,97 % |
| 10 (535), i1 et i2 | 0 → 0 | 0 → 0 | 270 → 272 ; 274 → 276 | 0 | 1,50 et 1,52, inchangés | 99,97 % |

- **Épisodes restants : 4 sur 31**, de 2 à 7 s, contre 23 à 52 s pour les plus longs du témoin. Pendant ces restes, la part de
  la carte ne descend pas sous 0,9 : c'est de l'historique propre aux conversations rechargé de l'hôte, pas le préfixe.
- **Requêtes tenues** : le nombre de requêtes en cours au plus ne bouge presque pas (46 à 64 dans les deux bras), mais chacune
  coûte ≈ 270 à 330 blocs au lieu de 560 à 620 dans les pointes : la carte garde de quoi en tenir ≈ 58 au lieu de ≈ 29 au
  bord de la falaise ((16 309 − 511) / 270 contre 16 309 / 560). Pertes de jonction : 2 264 sur ≈ 167 000 premiers appels et
  suivants au préfixe dans le témoin, 0 épinglé ; chaque moteur a acquis ses 511 blocs une fois.
- Ce que cela ne dit pas : les pas restent imposés, y compris les ralentissements mesurés pendant les épisodes ; le gain de débit n'est pas simulé (même trafic, même nombre d'appels). Ce qu'on attend sur la carte :
  615/min sans chute, pas un plafond plus haut prouvé.

## 5. Le crochet (`charge/crochets_vllm.py`, point 3 ; désactivé par défaut)
- `AGENT_EPINGLER_PREFIXE=6112` (compteurs et épinglage) ou `AGENT_JONCTION=6112` (compteurs seuls, pour le témoin), passées
  par `ENV_EN_PLUS` (liste blanche de `charge/x30.py`, seul changement hors du crochet). Le `sitecustomize` des instances
  le pose sur `vllm.v1.core.kv_cache_manager.KVCacheManager`, dans le cœur moteur : un crochet et un fichier par moteur sous MPS.
- Spécification de Sol, point par point : préfixe exact (hachage chaîné du bloc qui finit à 6 112, contexte LoRA et sel
  compris, vu dans deux requêtes distinctes sans adaptateur) ; blocs relus dans l'index par groupe (plein 0 à 190, glissants
  les 64 blocs qui finissent à 6 112, nombre tiré de `_contiguous_blocks_for_hit` donc 65 si la chute EAGLE revenait) ; aucun
  bloc nul ni manquant ; une référence par bloc, une seule fois, relue après coup ; acquisition seulement quand la requête
  porteuse a ses 6 112 premiers jetons **confirmés** (`num_computed_tokens − num_in_flight_tokens`) et tourne ; références
  rendues avant `reset_prefix_cache`, puis désarmé et réidentifié à la première admission qui suit (la chauffe suivante) ; le
  drainage et le vidage de l'hôte restent ceux de `vider_cache`.
- Compteurs (`service-<k>/jonction-<pid>.json` et `.jsonl`, une ligne par seconde au plus) : état, acquisitions, libérations,
  blocs par groupe, requêtes au préfixe, hits et pertes de jonction, épisodes de perte. `charge/x30.py` : `lire_jonctions`,
  `jonctions_verifiees` (chaque moteur attendu épinglé, libérations ≤ vidages).
- Vérifié contre le **vrai** gestionnaire (`rejouer_cache_vllm.py verifier-jonction`, 5 points sur 5) : rien d'épinglé au
  premier `schedule`, acquis après le premier pas rendu (6 323 jetons confirmés) ; 511 blocs (64 × 5 + 191), une référence
  chacun, aucun nul ; après un flot de 60 requêtes étrangères, jonction présente 511/511 épinglée, 0/511 sans ; vidage carte et
  hôte réussi, réservoir revenu à 5 999 blocs libres sur 6 000 ; réarmé et réépinglé à la chauffe suivante. 23 tests contre des
  objets factices (`charge/tests/test_jonction.py`).

## 6. Le détecteur d'épisodes et l'effet d'ordre (`charge/x30.py`, en ajout)
- `taux_compteur` : différences de deux relevés sur leur écart d'horodatage réel ; un compteur qui redescend est une remise
  à zéro (intervalle ignoré). `episodes_chute` : entrée au-dessus de 30 k/s, sortie sous 15 k/s (hystérésis 0,5), durée
  minimale 2 s, fusion sous 4 s d'écart, file maximale par épisode. `chutes_instances` : par instance, temps en chute total et
  dans la fenêtre, sensibilité aux seuils 20 k, 30 k et 45 k.
- Sensibilité sur les données mesurées : sur les essais 02 à 11 de la séance `sglang-w4`, le temps en chute par instance varie peu entre 20 k,
30 k et 45 k (07 i2 : 78, 68 et 60 s ; 09 i1 : 76, 62 et 58 s ; 535/min : 0 partout sauf un épisode de 6 s à 20 k au témoin
de clôture) : le seuil de 30 k ne décide pas du verdict. Relu avec `effet_ordre_continu` sur les trois paires A/A complètes
(02/03, 06/07, 08/09 ; temps en chute dans la fenêtre 4,0/2,1, 16,0/31,1, 14,0/25,7 s) : « mixte » (une égale, deux
« second pire »), p = 0,5 au test des signes ; rien qui ressemble à un effet d'ordre.
- `effet_ordre_continu` : grandeur choisie d'avance, le temps en chute dans la fenêtre (toutes instances) ; égalité sous 5 s ;
  « insuffisant » sous 3 paires ; « suspect » seulement à 4 paires au moins toutes dans le même sens ; test des signes rendu.
  L'ancien `effet_ordre` est inchangé.

## 7. L'essai proposé, corrigé après la relecture de Sol (pas de page de dépense pour l'instant)
> Relecture : `banc/relecture-epinglage-sol-20-11.md`. Ancienne version de cette section : « T E E T T E, chaque bras
> aussi souvent premier que second » ; c'était faux (T premier dans deux paires, E dans une) et le résultat n'est
> qu'exploratoire.

**Grille** `pod/atelier/grilles/epinglage-jonction.yaml`, jouée par `balayer.py` (champ « alterne », déroulé dans
`charge/jonction_essai.py`). La référence à 615/min (2 instances sous MPS, ancien runner, MTP 3), une seule graine
(7310311, celle des essais 06 et 07), service neuf à chaque passage, chauffe 360 s, fenêtre 300 s. Deux bras identiques hors
de la variable de la jonction (refusé sinon) : T `AGENT_JONCTION=6112` (compteurs seuls), E `AGENT_EPINGLER_PREFIXE=6112`.

**Ordre et arrêts, écrits avant.** T E E T, puis T E seulement si le mécanisme est observable :
- panne du crochet ou contrôle raté à un passage (avant ou après l'essai) : arrêt ;
- premier témoin sans falaise (moins de 5 s en chute dans la fenêtre et aucune perte de jonction) : arrêt ;
- après T E E T : pertes de jonction en E au-dessus de 1 % des requêtes au préfixe, ou aucun témoin avec une falaise : arrêt.

**Contrôles bloquants à chaque passage** (`jonctions_verifiees`, durcie : les quatre défauts de Sol sont des tests) :
- avant l'essai, une **chauffe connue** : deux premiers appels de conversations distinctes du rejeu, puis le premier à
  nouveau, à chaque instance ; puis les deux moteurs attendus (pid du cœur moteur lu dans son journal, distincts, vivants),
  relevés de moins de 15 s, aucune erreur ni panne de vidage, **empreinte du préfixe épinglé égale à celle du préfixe
  bancaire du rejeu**, et en E : 511 blocs répartis 64 × 5 + 191, acquisition confirmée ; en T : rien d'épinglé ;
- après l'essai : relevés postérieurs à la fin de la fenêtre moins 10 s, et en E une acquisition antérieure au début de la
  fenêtre (épinglé pendant toute la mesure).

**Au verdict**, par passage : temps en chute dans la fenêtre (et sa sensibilité à 20, 30 et 45 k), pertes de jonction,
classe, tour p95, premier token p50 et p99, expirations (appels annulés et tours en erreur dans la fenêtre), stabilité
(dérives du palier). Bilan : paires (T, E) dans l'ordre joué, gains sur la grandeur continue, test des signes unilatéral ;
**exploratoire** : deux paires puis trois ; trois gains sur trois donnent p = 0,125 ; ni capacité ni qualité confirmées.

**Minutes par passage**, mesurées sur la séance du 20/11 (essais 06 à 09 : 12,6 min d'essai à 240 + 150 s, 6,6 min de
relance entre deux essais) et ramenées à 360 + 300 s : relance du service 6,6 ; chauffe connue et contrôles 0,5 ; vidage et
état de départ 0,5 ; chauffe et fenêtre 11,0 ; fin d'essai (conversations en cours, vidage, export, analyse) 6,0 : **≈ 24,6,
compté 25 min**. Au-delà des 360 + 300 s, ≈ 13,6 min par passage.

**Coût à 1,75 $/h**, dans la même location que la porte 0 (en séquence : moteurs arrêtés et vérifiés, carte libre et
refroidie avant le premier passage, état de départ et garde thermique à chaque essai ; installation et poids mutualisés) :
T E E T 100 min (2,92 $) ; T E si observable 50 min (1,46 $) ; arrêt de la porte 0 et carte au repos 1 à 6 min ; tableau 5
min : **≈ 1 h 50 à 2 h 40, ≈ 3,2 à 4,7 $ de calcul**, plus la copie de l'archive (≈ 0,3 $), le disque arrêté pendant la
vérification (≈ 1,6 $ sur 48 h) et la marge d'arrêt de la location. Page de dépense commune avec la porte 0 et nouveau oui
écrit d'Amir avant toute location.

**Ce qui serait un gain du mécanisme** (exploratoire, toutes ensemble) : contrôles verts à chaque passage ; pertes de
jonction en E ≤ 1 % et des pertes en T ; temps en chute plus bas en E dans chaque paire jouée, somme E au plus 30 % de la
somme T ; tour p95 et premier token p99 de E pas plus hauts que T de plus de 5 % ; pas plus d'expirations ; aucun plantage.
**Ce qui n'en serait pas un** : une seule paire ; un changement de classe seul ; un T sans falaise ; moins de chute en E sans
compteurs qui montrent la jonction tenue ; un gain à 535/min ; la prédiction du simulateur.

## 8. Les corrections de la relecture de Sol (20/11)
1. **`jonctions_verifiees` stricte** (charge/x30.py) : services et pids attendus, distincts, vivants, relevés récents, 511
   blocs et répartition exacte, acquisition confirmée (et antérieure à la fenêtre après l'essai), aucune erreur, aucune
   panne de vidage, empreinte du préfixe ; branchée dans l'essai (avant et après chaque passage, bloquante).
2. **Vidage et réarmement** : désarmé seulement en connaissant l'issue ; échec de la carte ou de l'hôte, ou vidage sans
   l'hôte : « panne_vidage », définitive ; réarmé à la chauffe seulement après « vide » (carte ET hôte réussis, lus sur
   `Scheduler.reset_prefix_cache`) ; `vider_cache` ne tente plus la remise à zéro après l'expiration du drainage.
3. **Restitution garantie** : après `touch`, refus ou exception rendent les références (testé : panne pendant la relecture).
4. **Préfixe attendu** : empreinte des 6 112 premiers jetons (crochet) comparée à celle du préfixe commun des premiers
   appels du rejeu (`empreinte_prefixe_rejeu`), après une chauffe connue.

Vérifié contre le vrai gestionnaire de vLLM 0.32 (`verifier-jonction`, 6 points) : en plus des 5 d'avant, un vidage refusé
(une requête tient encore des blocs) rend les références, met en panne, et un vidage réussi ensuite ne réarme pas.

**Les contrôles gratuits du contrefactuel demandés par Sol** (simulateur, essai 07 instance 2 sauf mention ; témoin puis
épinglé, temps en chute en secondes sur l'essai) :

| Contrôle | Témoin : chute (s), épisodes | Épinglé : chute (s), épisodes | Bout en bout p95 (s) |
|---|---|---|---|
| Référence (facteurs de l'heure, 25 Gio/s) | 52, 4 | 6, 1 | 2,19 → 1,93 |
| Facteurs décalés de 60 s | 32, 5 (441, 466, 513, 592, 713 s) | 0, 0 | 2,02 → 1,90 |
| Facteurs mélangés entre fenêtres (graine 1) | 14, 5 | 0, 0 | 1,76 → 1,76 |
| Facteurs de l'essai 09 (autre graine) sur le trafic de 07 | 25, 5 | 0, 0 | 1,79 → 1,79 |
| Facteurs de l'essai 07 sur le trafic de 09, instance 1 | 4, 1 | 0, 0 | 1,79 → 1,79 |
| Copies hôte ↔ carte à 6 Gio/s au lieu de 25 | 375, 1 (dès 372 s, jamais refermé) | 2, 1 | 6,00 → 1,92 |

Ce que cela dit : la **taille** de la falaise du témoin n'est pas prédite (de 4 à 375 s selon la perturbation imposée, et
l'heure des épisodes suit celle des ralentissements : décalés de 60 s, ils tombent ailleurs) ; le simulateur ne vaut donc
pas comme prévision du témoin. En revanche, **dans les six contrôles, l'épinglé reste entre 0 et 6 s**, quelles que soient
l'heure, la forme et l'origine des ralentissements et le débit des copies : le mécanisme ne dépend pas du facteur repris.
C'est encore une reconstruction sous perturbation imposée, pas le gain réel ; seul l'essai sur la carte le dira.
