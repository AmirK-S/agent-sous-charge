# L'effet d'ordre à 615/min (analyse du 20/11/2026, sans location)

> Analyse sur les seules données enregistrées : `~/.cache/agent-sous-charge/seances/sglang-w4-20261120-0008.finale/`
> (paires A/A de la référence), `atelier-xn-20261119-0545-recuperation/` (A/B/B/A du 19/11), `plafond-mps-20261119-0106.finale/`
> et `mps-runner-20261118-2313.finale/`. Sources lues par essai : `essai.json`, `export.jsonl.gz` (secondes, instances,
> appels), `thermique.jsonl`, `trafic.json`, `journal.jsonl`, `etat-depart.json`, `metrics-i{1,2}-{avant,apres}.prom`,
> `metrics-fenetre-0-{debut,fin}.prom` ; par service : `service.json` (place réelle), `service-*/iterations-*.jsonl` (chaque
> pas du moteur) ; par séance : `collecte/instances.jsonl` (compteurs de chaque instance toutes les 2 s), `collecte/cgroup.jsonl`.
> Aucun fichier du dépôt modifié hormis ce rapport ; scripts d'analyse jetables dans le bloc-notes de la session.


> **Relecture de Sol (20/11, `banc/relecture-effet-ordre-sol-20-11.md`) : la falaise du cache KV est confirmée sur les données
> brutes ; « pas d'effet d'ordre » n'est pas démontré.** Conclusion retenue : décrochages liés au cache et aux rechargements
> depuis l'hôte, effet d'ordre encore indéterminé. Corrections de Sol : départs des épisodes à 3,4 s près (pas la même
> seconde), un épisode en plus en 09 sans équivalent en 08, plafonnement électrique logiciel 94 à 118 s par fenêtre de 150 s,
> p ≈ 0,125 en bilatéral, U_INSTANCE 0,49 refusé par le code (somme ≤ 0,94), « aucune chute » trop strict comme critère.

## 1. En une ligne
**Rien ne passe d'un passage au suivant : l'« effet d'ordre » n'en est pas un.** À 615/min, la référence est au bord d'une
falaise du cache KV de la carte. Des épisodes de chute du cache arrivent **à la même seconde du trafic dans les deux
passages** d'une paire, et seule leur **durée** varie, de façon chaotique (8 s contre 34 s, 24 s contre 100 s, 18 s contre
96 s). Quand un épisode qui ne se referme pas tombe dans les dernières secondes de la fenêtre de 150 s, le verdict bascule.
Le « second presque toujours pire » (4 paires discordantes sur 4) reste compatible avec le hasard (p ≈ 0,06, et ≈ 0,12 en
retirant la paire où la configuration B a 42 % de cache en moins).

## 2. Le mécanisme : la falaise du cache KV
Chaque instance a **136 713 et 136 286 jetons** de cache sur la carte (9,95 Gio, `U_INSTANCE` 0,47). Il y a environ 1 450
conversations en vol, soit ≈ 725 par instance, et chaque appel porte ≈ 6 860 jetons d'entrée (dont 6 123 de préfixe commun). Le
cache de la carte ne garde donc que la partie chaude ; le reste vit dans le déchargement vers l'hôte (200 Go par instance,
`SimpleCPUOffloadConnector`).

En régime normal, par instance et par seconde (essai 07, instance 2, de 330 à 372 s) : ≈ 220 k jetons d'entrée, dont ≈ 205 à
220 k trouvés sur la carte, ≈ 8 k tirés de l'hôte, ≈ 5 k calculés ; cache occupé à 0,35 à 0,55 ; file de 0 à 3.

Un épisode de chute (même instance, de 374 à 395 s) se lit en quatre temps :
1. une grappe de tours arrive : 33 puis 47 requêtes en cours ;
2. le cache de la carte monte à 0,73, puis 0,89, puis 0,95 ;
3. les jetons trouvés sur la carte s'effondrent de 220 k à 40 k par seconde, et ceux tirés de l'hôte passent de 8 k à
   120 k par seconde ;
4. la file monte à 65 requêtes « différées » (`num_requests_waiting_by_reason{reason="deferred"}`, chargement depuis l'hôte
   en cours).

Pendant un épisode, le chemin hôte vers carte plafonne vers 120 à 160 k jetons par seconde. C'est sous la demande de
≈ 220 k : la file diverge tant que les arrivées ne faiblissent pas. Que 50 à 75 % des jetons d'entrée viennent alors de
l'hôte indique que le préfixe commun lui-même est sorti de la carte. Lecture probable, non vérifiée dans la source : avec
les couches à fenêtre glissante de Gemma 4, ses blocs ne sont pas tenus par les requêtes en cours. Aucune préemption
(0 partout).

Recensement des épisodes (plus de 30 k jetons par seconde tirés de l'hôte sur une instance), en secondes depuis le début de
l'essai ; fenêtre de mesure 245 à 395 s ; w = file maximale :

| Paire (graine) | 1er passage | 2nd passage | Verdicts |
|---|---|---|---|
| 20/11, 7310214 | i1 407-415 (w13) ; i2 271-273, 433-455 (w47) | i1 407-427 (w35) ; i2 271, 435-437 | tenu 6,18 s / tenu 5,80 s : les gros épisodes tombent **après** la fenêtre, d'où « égaux » |
| 20/11, 7310311 | i1 300-304 ; **i2 380-388 (w12)** | i1 300-304, 346 ; **i2 376-410 (w65)** | tenu 5,43 s / saturé 5,92 s |
| 20/11, 7310312 | **i1 340-348 (w21)** ; i2 332-334 | **i1 339-347 (w19), 385-421 (w37)** ; i2 331-333 | chauffe insuffisante 5,33 s / saturé 5,85 s |
| 19/11, 7306214 (A puis B) | **i1 336-360 (w33)** ; i2 376-388, 412-456 | **i1 335-435 (w99)** ; i2 375-389, 397-435 (w111) | saturé 6,39 s / saturé 21,9 s |
| 19/11, 7306215 (B puis A) | **i1 349-367 (w33)** ; i2 335-345 | **i1 346-442 (w97)** ; i2 368-414 (w48) | saturé 5,79 s / saturé 20,2 s |
| 535/min (témoins, 10-535) | 0 à 1 épisode de 0 à 2 s | | tenus |

Ce que dit le tableau :
- les épisodes démarrent à la même seconde, à 1 à 4 s près, sur la même instance : ils sont fixés par le trafic ;
- leur durée, elle, n'est pas reproductible ;
- à 535/min il n'y en a presque pas : 615 est sur la falaise, 535 en dessous.

## 3. Ce qui ne dérive pas d'un passage au suivant (hypothèses écartées)
| Hypothèse | Chiffres | Verdict |
|---|---|---|
| Trafic différent | Mêmes conversations dans le même ordre, arrivées identiques à 0,1 ms près (7 476 contre 7 482, 0 différence sur la partie commune) ; latences des robots rejouées 29 792 sur 29 792 identiques ; longueurs d'entrée et de sortie identiques (22 appels sur 42 355 diffèrent, coupés en fin d'essai) ; fenêtre différente d'une seule conversation au bord | écartée |
| Routage | Clé de hachage de la conversation, déterministe : appels par instance dans la fenêtre 5 093 et 4 843 (06) contre 5 093 et 4 821 (07) | écartée |
| Service, cache de préfixe ou MPS hérités | Chaque passage a son service neuf (06 : `…-010049`, 07 : `…-011958`, etc.), son démon MPS relancé (`servir.sh`), son déchargement vers l'hôte neuf ; au départ 0 requête en cours et 0 en file, vidage réussi (HTTP 200) | écartée |
| Taille du cache KV | 136 713 et 136 286 jetons dans tous les services de référence (sauf l'instance 1 du tout premier service de chaque séance : 123 686) | écartée |
| Chaleur et fréquence | SM dans la fenêtre 1 953 à 1 966 MHz partout ; aucun compteur de bridage thermique ou matériel ; températures de 61 à 68 °C sans lien avec l'ordre (07 chaud et saturé, 09 frais et saturé, 08 chaud et non saturé) ; plafond électrique logiciel actif 66 à 90 % du temps, sans lien non plus | écartée |
| Compilation, graphes CUDA, vitesse propre du service | Même capture (17 s, 0,41 Gio) ; période du pas à taille de lot égale de 34 à 36 ms à 615/min dans tous les services, écart de 1 ms au plus entre premier et second passage | écartée |
| Mémoire de l'hôte, chemin vers l'hôte | La « dérive » de l'hôte (−18 à +8 Gio) est celle des autres locataires. Pendant les épisodes, le débit depuis l'hôte est le même dans les épisodes courts et longs : pic 120 à 166 k contre 120 à 150 k jetons par seconde, moyenne 75 à 106 k contre 81 à 98 k | écartée comme cause de l'ordre ; c'est le goulot pendant l'épisode |
| Processeur du conteneur | 3,9 cœurs utilisés sur 26,9 ; 0 période bridée sur 3 800 dans chaque essai | écartée |
| MTP, préemptions | 3,20 à 3,22 jetons acceptés par pas partout ; 0 préemption | écartée |
| Asymétrie MPS entre instances | L'instance qui décroche change (i2 en 07, i1 en 09 et au 19/11). C'est toujours celle qui a eu l'épisode au même moment dans le premier passage | écartée comme cause ; les chutes touchent une instance à la fois |
| État de départ avant l'épisode | Avant l'épisode, sur l'instance concernée (06 contre 07, de 240 à 360 s) : cache 0,39 / 0,40 / 0,40 / 0,46 contre 0,38 / 0,44 / 0,41 / 0,47 ; file 1,2 / 0,9 / 1,1 / 1,2 contre 1,2 / 1,7 / 1,0 / 1,1 | identique : la divergence naît dans l'épisode |

Reste ouvert : rien dans les données n'explique pourquoi un épisode dure 8 s une fois et 34 s l'autre, pour un départ
identique. C'est le comportement attendu d'une boucle de rétroaction au bord de la saturation : l'ordre exact des pas sous MPS
et des chargements change la sortie. Le « second pire » 4 fois sur 4 a 1 chance sur 16 au hasard. Ce n'est pas décisif, et
aucun support d'état entre passages n'a été trouvé.

## 4. Trois défauts du protocole que ce cas révèle
1. **Un seul essai de 150 s ne juge pas un débit sur la falaise.** À 615/min, la fenêtre « tombe » dans 4 essais sur 9
   (07, 09 et les deux A du 19/11, sur les 9 essais de la référence à 615 sur services neufs). Le verdict est un tirage à pile
   ou face, et deux passages identiques sont en désaccord environ une fois sur deux.
2. **La chauffe de 240 s est trop courte.**
   - Les conversations durent 122 s en médiane et 292 s au p99. Le nombre en vol monte encore pendant la fenêtre : 1 349 à
     240 s, 1 458 à 390 s (+8 %), avec un palier vers 300 à 420 s.
   - Les épisodes se concentrent entre 300 et 455 s, autour de la fin de la fenêtre (395 s). Un épisode à 380 s finit dans la
     seconde moitié et déclenche le critère « régime stable » ; le même épisode à 400 s est invisible (paire 7310214).
3. **`effet_ordre` conclut sur une seule paire et sur la classe.**
   - Le 20/11, la paire 2 était « chauffe insuffisante » (rang illisible, donc inexploitable). « Suspect » reposait donc sur la
     seule paire 1, qui avait une chance sur deux de sortir ainsi au hasard.
   - Le passage de tenu à saturé compte comme « second pire » même pour +9 % de tour p95 (5,43 contre 5,92 s).

À côté, une explication du 19/11 : **MBT 8192 n'a que 78 822 jetons de cache par instance contre 136 713 à MBT 4096 (−42 %)**
pour la même mémoire (9,5 Gio). Cela suffit à expliquer que MBT 8192 n'élève pas le plafond malgré +24 % de jetons par ms
à 535/min : le plafond est fixé par le cache KV, pas par le calcul. Cela retire aussi la paire 1 de l'A/B/B/A (B second et
pire) des preuves d'un effet d'ordre.

## 5. La correction proposée
**Protocole (gratuit, à écrire avant la prochaine séance) :**
- chauffe de 360 s au moins, au-delà du p99 de la durée des conversations ; fenêtre de 300 s ;
- un débit « tient » sur la falaise s'il ne fait **aucune chute** sur la durée de l'endurance officielle. Le verdict sur 150 s
  ne sert qu'au tri ;
- les comparaisons à 615/min se lisent sur une grandeur continue (temps passé en chute, part des jetons d'entrée tirés de
  l'hôte, file maximale), pas sur la classe ;
- pour tester l'ordre lui-même, jouer les graines en X, Y, X, Y (les deux passages d'une graine séparés) plutôt qu'en X, X,
  Y, Y.

**Code (gratuit, `charge/x30.py` et l'analyse) :**
- un détecteur d'« épisodes de chute » par instance, lu dans `collecte/instances.jsonl` : plus de 30 k jetons par seconde tirés
  de l'hôte, avec début, durée et file maximale, écrit dans `essai.json` et dans le tableau ;
- `effet_ordre` : au moins 3 paires exploitables, la comparaison sur le temps en chute ou le tour p95 plutôt que la classe, et
  « suspect » seulement si toutes les paires vont dans le même sens avec au moins 4 paires (au hasard, 1 chance sur 16) ;
- la paire « chauffe insuffisante » relue sur le tour p95 au lieu d'être déclarée inexploitable.

**Moteur (le levier qui découle de la cause, à tester) :**
- donner plus de cache KV à chaque instance. La carte a 78,65 Gio libres pour 2 × 37,23 Gio demandés : `U_INSTANCE` 0,49
  ajoute ≈ 1,6 Gio par instance, soit ≈ +16 % de jetons ;
- vérifier dans la source de vLLM 0.32 si les blocs du préfixe commun des couches à fenêtre glissante peuvent rester sur la
  carte : c'est le point de bascule de la falaise.

## 6. Ce que coûterait la vérification (prochaine séance, H100 ≈ 1,75 $/h)
Le plan :
- quatre passages de la référence à 615/min en X, Y, X, Y, chauffe 360 s, fenêtre 300 s, services neufs : ≈ 25 min chacun,
  ≈ 100 min, **≈ 2,9 $** ;
- puis deux passages à `U_INSTANCE` 0,49 : ≈ 50 min, **≈ 1,5 $** ;
- en tout ≈ 4,4 $ dans une séance déjà ouverte, ≈ 5 à 6 $ en séance seule (installation et téléchargement compris).

C'est une dépense nouvelle : il lui faut une page de dépense et le oui d'Amir (projet ≈ 348 $ sur 354 $ accordés).

Prédictions écrites avant :
1. les épisodes démarrent à la même seconde pour une même graine, quel que soit le rang du passage ;
2. les passages qui tombent ne sont pas concentrés en 3e et 4e position ;
3. avec plus de cache, moins d'épisodes et plus courts à 615/min. Si les passages 3 et 4 tombent seuls, l'effet d'ordre
   redevient l'hypothèse à creuser : chercher alors ce qui survit à l'arrêt d'un service (hôte, disque, pilote).
