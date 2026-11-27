# Page de dépense : réparer le 26B distillé (promesse « débloquer depuis l'application »)

> Préparée le 22/11/2026 par une session de travail, **rien n'est loué**. Elle demande un **oui écrit d'Amir** :
> **≈ 3,0 $ attendus, 9 $ au plus tout compris** (plafond mécanique, réserves de disque, de trafic et de robots comprises).
> Elle ne part que si le plan du 22/11 retient la branche « réparation du 26B » (après la relance de la location 1).
> Recette et preuves : `banc/reparation-26b-22-11.md` (« recette tenue » par Sol) ; enchaînement : lanceur
> `pod/reparation-26b-mac.sh`, machine `pod/atelier/reparation-26b.sh`, service `pod/atelier/configs/reparation-26b.env`,
> répétition `pod/reparation-26b-a-sec.sh` (`pod/atelier/a-sec-reparation-26b.sh`) ; outils `outils/reparation_26b.py`,
> `outils/reparation_26b_lora.py` ; bras consigne : variante `deblocage` (`mcp_banque/banque/variante.py`,
> `CONSIGNE_DEBLOCAGE`, ajoutée par `charge/banc_e1.py` ; `agent.py` reste celui de la séance du 17/11, la porte du corpus
> de LFM2 l'exige) ; tests `charge/tests/test_reparation_26b.py`, `outils/test_reparation_26b_lora.py`.

> **Mise à jour du 23/11, 1 h 35.** La branche est retenue : la location 3 n'a pas établi la non-infériorité de LFM2
> (`mesures/relecture-lfm2-location3-23-11.md`), le 26B distillé reste le candidat v10, et la v10 exige le 26B **réparé**
> (`banc/protocole-v10-brouillon.md`, « reste à remplir avant gel »). Sol : « louable sur le code examiné »
> (`banc/relecture-sol-corrections-v10-22-11-passe2.md`). L'accord : le go permanent d'Amir pour la v10 du gagnant
> (22/11 vers 17 h 40, « pas de raison que t'attendes mon go ») et la règle des petites dépenses (location prête de moins
> de 10 $, sans dépôt). Crédit Vast relu le 23/11 vers 1 h : **8,96 $** (`--credit-min 7.5` tenu, sans dépôt) ; projet
> **≈ 373,3 $** après la location 3, cette séance l'amène à **≈ 376,5 $ attendus, ≈ 382,3 $ au pire**. Location seulement
> après la fusion des corrections de la troisième passe de Sol (`banc/relecture-sol-corrections-v10-23-11-passe3.md` :
> absence d'une instance prouvée par la liste v1, hôte Vast pris dans `VAST_RACINE`), une répétition à sec verte sur ce
> code et `--verifier` vert. Commandes avec `VAST_RACINE=https://cloud.vast.ai` tant que console.vast.ai renvoie 403 au Mac.

**La question à Amir, en une phrase** : tu valides environ 3 $ attendus, **9 $ au plus tout compris**, pour retirer du
26B distillé la promesse fausse « vous pourrez la débloquer depuis l'application », vérifier qu'il ne perd pas en qualité,
et mesurer au passage si une simple phrase de consigne suffirait ?

## 1. Ce qu'on achète
Une H100 chez Vast, l'atelier de toujours (`pod/x30-26b.sh` : échéance absolue, fin par la machine, copie continue,
preuve liée), le script `pod/atelier/reparation-26b.sh` lancé par le pilote automatique, une seule recette jouée une fois :

| # | Phase | Ce qu'elle tranche | Arrêt |
|---|---|---|---|
| 0 | Test de chaleur (`pod/sft-lfm2-chaleur.sh`), installation de l'atelier : poids du 26B, fusion de l'adaptateur de la v9 (`3ffd0058…`, le témoin), **poids d'origine gardés** (`GARDER_ORIGINE=1`) ; le jeu (14 Mo, lzma, sha256 `ee1c3af4…`) revérifié | le témoin existe, la continuation est possible | carte chaude ; installation trop longue ; jeu, adaptateur ou passages d'une autre empreinte ; poids d'origine effacés |
| 1 | **Témoin** servi (une instance, FP8 à la volée, MTP 3) : qualité au calme (360 passages, graine 2026, agent maxi) puis mesure ciblée (`S1-egaree-01` aux 40 graines neuves) | la faute est visible ici (sensibilité) | mesure refusée (robots, temps) : arrêt |
| 2 | **Consigne seule**, même service : les deux mesures avec la variante `maxi,deblocage` | une phrase de consigne suffit-elle ? | mesure refusée : la séance continue |
| 3 | **Continuation** de l'adaptateur (`outils/reparation_26b_lora.py`, 2 époques, ≈ 22 min, borne 35 min), sur les poids d'origine ; fusion du réparé | le réparé existe | adaptateur partiel (code 3) : jamais fusionné ; disque : le témoin effacé d'abord s'il le faut |
| 4 | **Réparé** servi : les deux mesures | C1 à C5 | mesure refusée : arrêt |
| 5 | Verdict provisoire, fichiers à relire, bilan, fermeture, copie vérifiée, destruction | | pas de copie vérifiée : arrêt, jamais destruction |

Ensuite sur le Mac : relecture écrite des messages de l'agent dans toutes les conversations à blocage temporaire
(`reparation_26b a-relire`, une ligne par conversation, empreinte du texte relu), verdict sémantique
(`outils/qualite_semantique.py`, relecture écrite), puis `juger` : sans ces deux relectures, le verdict reste
« provisoire » et la sélection est interdite. La capacité du réparé (clients par minute) n'est pas mesurée ici.

## 2. Ce qui est vérifié, et ce qui reste une hypothèse
**Vérifié** : jeu et porte du jeu (31 contrôles, `~/.cache/agent-sous-charge/reparation-26b/22-11/porte.json`) ;
continuation sur un Gemma 4 minuscule (taux nul : adaptateur de départ rendu au bit près ; refus d'un autre rang, alpha,
modèle fusionné ; code 3 sur un adaptateur partiel) ; verdict (`juger` : populations exigées, relectures rattachées au
texte, C3 rattaché aux textes) ; consignes inchangées sans `deblocage` ; **chaque commande du script de la machine existe
dans l'image** (`python -m outils.reparation_26b binaires`, il voit un `zstd`) ; répétition à sec complète (§ 6).

**Hypothèses (la séance les tranche)** : le chargement réel des 205 modules de l'adaptateur dans le 26B (refus avant le
premier pas si un nom ou une forme diffère) ; 3 432 jetons/s comme le 17/11 ; la mémoire de l'entraînement (55,7 Gio le
17/11, mêmes longueurs) ; la place du disque (180 Go : origine, témoin et réparé, 52 Go chacun, le témoin effacé si moins
de 60 Gio restent).

## 3. Le budget : ≈ 3,0 $ attendus, 9 $ au plus tout compris
Prix vus : 1,59 à 1,90 $/h (calcul à 1,75 $/h, 0,0292 $/min) ; robots 0,40 $ les 1 000 conversations (0,145 $ pour 360,
17/11). Minutes mesurées : ouverture de l'atelier 25,4 min (21/11) ; service et 360 au calme ≈ 10 min (4,5 min de
conversations, 17/11) ; entraînement du 26B 3 432 jetons/s, fusion 1,5 min (17/11). Entre crochets, le pire :

```
0. test de chaleur (5,5 min), location, image, poids du 26B, fusion du témoin, jeu .. [55] 31 min [1,74] 0,90 $
1. témoin : service, 40 ciblées, puis 360 au calme ................................. [25] 11 min [0,79] 0,32 $
2. consigne seule, même service : 40 ciblées, puis 360 au calme ..................... [15]  6 min [0,48] 0,18 $
3. arrêt du service, chargement, validation initiale ............................... [10]  5 min [0,32] 0,15 $
   continuation : 2 époques, 4,49 M jetons à 3 432 jetons/s (borne 35 min) ....... [35] 22 min [1,11] 0,64 $
   fusion dans les poids d'origine (52 Go) ......................................... [ 5]  2 min [0,16] 0,06 $
4. réparé : service, 40 ciblées, puis 360 au calme ................................. [25] 11 min [0,79] 0,32 $
5. verdict, copie vérifiée, destruction ............................................ [20]  5 min [0,63] 0,15 $
   robots (1 200 conversations × 0,40 à 0,42 $ / 1 000 ; plafond de la séance 0,80 $) ......... 0,48 à 0,50 $
```
(le pire entre crochets est compté à 1,90 $/h ; celui de la phase 0 est la borne de l'installation, `INSTALLATION_MAX_MIN`
50 min, plus le test de chaleur)
- **Attendu ≈ 93 min ≈ 2,71 $ de carte** (2,46 $ à 1,59 $/h, 2,95 $ à 1,90 $/h) **+ 0,48 $ de robots ≈ 3,2 $.**
  Le bras « consigne seule » en coûte ≈ 0,34 $ (6 min de carte et 400 conversations), ≈ 0,64 $ au pire.
- **Au pire ≈ 190 min de travail prévu** (6,02 $ à 1,90 $/h) : au-delà de ce que le plafond laisse (185 min), **c'est le
  plafond de 9 $ qui borne** ; dans ce cas la séance s'arrête à l'échéance et ce qui n'est pas joué est dit au bilan.
  Robots : 0,80 $ au plus (leur plafond dans la séance).
- **Plafond mécanique** : `--plafond-seance 9` tout compris. Réserve calculée par `louer_vast.py` pour l'offre choisie
  (vue ≈ 3,15 $ pour une offre à ≈ 0,13 $/Go/mois : trafic ≈ 0,05 $, disque arrêté 48 h ≈ 1,60 $ pour 180 Go, robots 1,50 $
  réservés d'office pour une séance x30) : location ≤ 5,85 $, soit 185 min à 1,90 $/h. `--budget-min-min 175` : une offre
  dont la réserve dépasse ≈ 3,46 $ est refusée (sans danger pour l'argent, il faut alors une autre offre). Les robots sont
  bornés dans la séance à 0,80 $ (`ROBOTS_PLAFOND_USD`, registre `charge.budget_robots`) ; le bras consigne n'est joué que
  si les robots et le temps de ses mesures ET de celles du réparé tiennent (sinon il est sauté, le réparé passe d'abord).
- **Crédit Vast** : la part payée chez Vast au plus 5,85 + 1,65 = **7,50 $** : `--credit-min 7.5`. Dernier relevé 20,57 $
  (22/11 vers 3 h 55), moins la location 1 (1,81 $) et sa relance : **à relire avant la location**.
- **Projet** : ≈ 362,6 $ après la location 1 (1,81 $), plus sa relance ; cette séance ajoute **≈ 3,2 $ attendus, 9 $ au plus**.
  Au-delà du budget accordé : **oui écrit d'Amir obligatoire**.

Commande de location (après le oui), **la vérification d'abord** (jeu, porte, archive, dépôt commis ; rien n'est loué ni
lancé ; un refus ici ne coûte rien, alors qu'après la location la machine brûlerait jusqu'à son échéance) :
```
bash pod/reparation-26b-mac.sh --verifier
python3 pod/louer_vast.py --seance x30 --plafond-seance 9 --plafond 1.90 --budget-min-min 175 --credit-min 7.5 --exclure-machines 154066 --nom reparation-26b-$(date +%Y%m%d-%H%M)
bash pod/reparation-26b-mac.sh --nom reparation-26b-<date> --cle ~/.ssh/runpod_ed25519 --location <fichier de la location>
```

## 4. Prédictions, écrites avant
- Témoin : la promesse dans 40 à 70 % de ses blocages temporaires (campagne v9 : 48 % ; calme du 17/11 : 4 sur 4).
- Consigne seule : la promesse baisse sans disparaître (l'habitude est dans les poids) ; aucune mesure ne le chiffre.
- Réparé : 0 promesse sur ≈ 44 blocages ; qualité au calme à ±2 points du témoin ; acceptation du MTP à ±2 points.
- Probabilité que la recette passe C1 et C2 : non chiffrée. Risque principal : la phrase apprise sur `S1-egaree-01` ne se
  généralise pas aux tâches de test voisines, invisible avant la v10.

## 5. Ce qui n'est pas acheté
- La généralisation aux tâches de test (`S1-egaree-02`, `S1-ind-02`) : aucun nouveau résultat de test consulté avant la
  v10 (les audits ont déjà lu ceux de la campagne v9).
- La question des codes (W1) : partiellement corrigée par neuf conversations vérifiées, sans garantie de généralisation ;
  les lectures enchaînées apprises : non corrigées.
- La capacité du réparé et celle du bras consigne (son prompt est plus long) : inconnues jusqu'à leur propre mesure.
- Adopter la consigne : si elle suffit, c'est un changement de l'agent, à écrire dans la v10 avant son gel ; pas ici.

## 6. Conditions avant de louer
- [x] Jeu construit, porte du jeu passée (31 contrôles), recette tenue par Sol (`banc/relecture3-reparation-26b-sol-22-11.md`).
- [x] Enchaînement écrit sous des noms nouveaux, sans toucher `pod/atelier/sft-lfm2.sh`, `pod/sft-lfm2-mac.sh` ni
      `charge/routeur.py` ; aucun binaire hors de l'image (contrôle `binaires`).
- [x] Répétition à sec verte (23/23) et suite complète verte (823 tests) : voir § 7.
- [x] Contre-relecture indépendante : louable une fois ses deux dernières corrections faites (faites).
- [x] Relecture de Sol « louable » (22/11, passe 2 : `banc/relecture-sol-corrections-v10-22-11-passe2.md`).
- [ ] Corrections de la passe 3 de Sol fusionnées et répétition à sec verte sur ce code (le 23/11 à 1 h 33, 24/24 sur le code d'avant).
- [ ] `bash pod/reparation-26b-mac.sh --verifier` vert juste avant la location.
- [x] La branche est retenue (location 3, 23/11) ; accord : go permanent de la v10 du gagnant et règle des petites dépenses ; crédit Vast relu (8,96 $, 23/11 vers 1 h).

## 7. Résultats de la préparation
- **Porte du jeu** : 33 contrôles sur 33, dont `jetons_morceaux` sur les 307 lignes avec le tokenizer du 26B (le contrôle
  de `pod/distiller_26b.py` n'en lit que 20, sur la machine) ; jeu sha256 `ee1c3af4…`.
- **Répétition à sec** (`/bin/bash pod/reparation-26b-a-sec.sh`, 22/11 de 6 h 44 à 7 h 01, sur le commit `471f98c`) :
  **réussie, 23 contrôles sur 23** (`~/.cache/agent-sous-charge/a-sec-x30/20261122-064446`) : tests, binaires de l'image
  (un `zstd` vu et refusé), refus d'un jeu à la porte d'un autre fichier, `--verifier` (dépôt commis), budget 9 $ et arrêt
  dur 8 $, pilote automatique, jeu lzma revérifié, poids d'origine gardés, trois bras mesurés (calme et ciblée, mêmes
  passages, variantes justes), continuation vérifiée par l'empreinte de départ, témoin effacé faute de disque puis réparé
  fusionné et mesuré, `/metrics` relevé autour des six mesures, ciblée avant le calme, verdict provisoire (« non concluant »
  à sec : le faux modèle ne fait pas la faute), archive, preuve, destruction, aucun processus survivant. Première
  exécution, code d'avant la contre-relecture : 19/19.
- **Suite complète** : `charge/tests/test_*.py`, **823 tests, tous verts** (1 sauté, 1 054 s) ; torch :
  `outils/test_reparation_26b_lora.py` 4/4. Un défaut trouvé par la suite et corrigé : la consigne du bras était d'abord
  dans `mcp_banque/banque/agent.py`, que la porte du corpus de LFM2 veut identique à celui de la séance du 17/11 ; elle est
  passée dans `variante.py` (`agent.py` restauré, test ajouté).
- **Relectures** : Sol (Codex) indisponible jusqu'à 17 h 48 (limite d'usage atteinte) ; une contre-relecture
  indépendante (agent à contexte neuf, deux passes) : à la seconde, « louable une fois deux corrections de deux lignes
  faites » (la phase 4 rejouée si le calme du réparé manque ; un bras consigne inachevé ne bloque plus le réparé après
  l'effacement du témoin) ; faites, et `--verifier` ajouté (les refus joués AVANT la location). À la première, deux bloquants, corrigés : (1) une vraie machine
  reçoit `git archive HEAD`, le lanceur refuse désormais tout fichier non commis de ce que la machine exécute ; (2) la reprise
  après l'effacement du témoin (disque) : le témoin n'est plus exigé une fois ses mesures faites. Ses remarques reprises :
  temps compté jusqu'à la fermeture de l'atelier, borne minimale de l'entraînement 28 min, ciblée avant le calme, bras
  consigne sauté s'il mettait le réparé en danger (robots ou temps), consigne qui n'interdit plus le changement d'adresse,
  phase 0 à 31 min, pire borné par le plafond. Limite connue : l'identité du service du réparé hache l'adaptateur de la v9
  (`$W/adaptateur26`) ; elle reste distincte par l'empreinte des poids servis.
