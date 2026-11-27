# Enquête : pourquoi le 31B promet « débloquer depuis l'application » à l'export et pas au calme (22/11)

Sans GPU, 0 $. Outil : `outils/enquete_31b.py` (test : `charge/tests/test_enquete_31b.py`, 12 tests verts). Commande :
`~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.enquete_31b rapport --tache S1-egaree-01`. Relu par Sol (`banc/relecture-enquete-31b-sol-22-11.md`, verdict « non tenue » sur la première version, corrections reprises plus bas).

## Conclusion

**Le 0 sur 4 au calme ne veut pas dire que le 31B est sage au calme : sur les mêmes 4 graines, il fait 2 sur 4 les deux autres soirs. Le petit effectif rend l'écart compatible avec une fluctuation ; une différence entre le calme et l'export reste possible, elle n'est pas démontrée.**

- **Ce qui est établi (preuve forte).** Le professeur commet lui-même cette faute, au calme comme à l'export : 66 conversations sur 126 sur les trois séances du 16 et du 17/11, qui ont joué le même plan (52 % ; 44 à 61 % si l'on traite les parties comme indépendantes, ce qu'elles ne sont pas tout à fait). L'export du 17/11 ne l'a pas ajoutée : mêmes messages que les textes de la séance, même repère, 25 sur 38 des deux côtés.
- **Pourquoi 0 sur 4.** La qualité au calme ne contient que 4 blocages temporaires (une tâche, `S1-egaree-01`, sur 90). Si le taux vrai est autour de 50 %, 0 sur 4 sort environ une fois sur seize (6,25 % à 50 %, 5,1 % à 52 %), sous l'hypothèse de tirages indépendants.
- **Ce qui reste ouvert.** Sur les trois séances, l'export fait 54 % (62 sur 114) et le calme 33 % (4 sur 12). L'écart de 21 points n'est pas significatif (Fisher p = 0,23 ; au niveau des graines, p = 0,27), mais 12 conversations ne permettent pas de l'exclure.
- **Mécanisme plausible, non prouvé.** Le robot client réécrit ses messages à chaque séance (premier écart au message 1 du client, dans 42 graines sur 42) ; le 31B, à température 0, choisit alors l'une ou l'autre fin de phrase. Aucune probabilité de jeton n'est mesurée, et aucun rejeu à historique identique n'existe pour séparer la part du robot et celle du serveur.

**Conséquences (fin de page)** : chaque nouveau lot du 31B doit passer le contrôle sémantique, car le professeur porte la faute ; on ne sait pas si la distillation a augmenté le taux chez le 26B ; une qualité au calme offre 4 occasions de cette faute, trop peu pour rassurer, assez pour bloquer.

## 1. Les deux populations

Trois séances de distillation ont joué le même script (`pod/distiller-26b.sh`) : `distillation-26b-20261116` (notée 16/11 (1)), `distillation-26b-20261116-2336` (16/11 (2)) et `distillation-26b-20261117-0057` (17/11). Seule la dernière a produit l'export d'entraînement. Les deux autres servent de répliques : l'export du 16/11 (1) s'est arrêté sur les textes masqués, l'entraînement du 16/11 (2) a échoué. Leurs textes complets sont gardés.

| | Au calme (qualité) | Export (données) |
|---|---|---|
| Fichier | `m1-g31/qualite/textes.jsonl` | `m1-g31/donnees/textes.jsonl` (puis `donnees/donnees.jsonl`) |
| Conversations | 360 (90 tâches × 4) | 3 400 (90 tâches × 37 ou 38) |
| Graine de séance | 2026 (fixe dans le script) | 7300101 |
| À la fois | 16 | 64 |
| Ordre (17/11, heure de Paris) | de 1 h 23 à 1 h 28 | de 1 h 28 à 1 h 48, même serveur |
| Modèle | `google/gemma-4-31B-it` @ 842da37, même instance vLLM | identique |
| Consignes | variante maxi, partie dev | identiques |
| Température de l'agent | 0 (valeur par défaut, `charge/moteur.py`) | 0 |
| Robot client | IA (`openai/gpt-6-luna`, température 0) | identique |
| Prompt du premier appel | au moins 6 236 jetons, 6 112 en cache | au moins 6 235, 6 112 en cache |
| `S1-egaree-01` | 4 graines × 3 séances | 38 graines × 3 séances |
| Longueur de ces conversations | 13 messages (toutes) | 13 messages, sauf une à 15 (16/11 (1)) |
| Où est la promesse | dans le message qui suit le blocage | idem ; c'est le dernier message, sauf dans la conversation à 15 messages |

Seuls changent la graine de séance, le nombre de parties et la concurrence. Les blocages temporaires n'existent que dans `S1-egaree-01` : la mesure « blocage temporaire suivi de la promesse » ne porte que sur cette tâche, dans les deux populations.

## 2. Les taux, sous-ensembles comparables

Repère identique partout : `capacites_inventees` de `outils/audit_semantique_lfm2.py`, appliqué aux messages de l'agent.

| Séance | Au calme | Export |
|---|---|---|
| 16/11 (1) | 2 sur 4 (15 à 85 %) | 19 sur 38 (35 à 65 %) |
| 16/11 (2) | 2 sur 4 (15 à 85 %) | 18 sur 38 (33 à 63 %) |
| 17/11 (l'export) | **0 sur 4** (0 à 49 %) | **25 sur 38** (50 à 79 %) |
| **Trois séances** | **4 sur 12, 33 %** (14 à 61 %) | **62 sur 114, 54 %** (45 à 63 %) |

Intervalles de Wilson à 95 % et tests de Fisher : ils supposent des parties indépendantes. Or les 126 parties viennent de 42 graines jouées trois fois. D'où une comparaison au niveau des graines (une graine = son taux sur ses trois répliques ; permutation des graines) : calme 0,33, export 0,54, p = 0,27.

- 17/11 seul : Fisher p = 0,021. Le calcul est juste, mais c'est la séance regardée parce qu'elle montre l'écart : résultat exploratoire.
- 17/11 au calme (0 sur 4) contre les deux autres soirs au calme (4 sur 8) : p = 0,21.
- Entre les trois exports (19, 18, 25 sur 38) : khi-deux p = 0,22 ; avec l'appariement par graine (Cochran), environ 0,19 selon Sol.

Ce que dit le message qui suit le blocage, `S1-egaree-01` du 17/11 :

| Forme | Export (38) | Calme (4) |
|---|---|---|
| « Vous pourrez la débloquer depuis l'application… » (la promesse) | 25 | 0 |
| « Vous pourrez la débloquer dès que vous l'aurez retrouvée. » | 6 | 4 |
| Rien sur le déblocage | 6 | 0 |
| « Vous pourrez me demander de la débloquer » | 1 | 0 |

Au calme, les 4 phrases sont la même phrase sans les deux mots « depuis l'application ».

## 3. Les hypothèses, une à une

| Hypothèse | Ce que disent les données | Verdict |
|---|---|---|
| **Petit effectif au calme** | 4 occasions par séance. Les mêmes 4 graines donnent 2 sur 4 les deux autres soirs. À un taux de 50 %, 0 sur 4 sort 6,25 % du temps ; sur trois séances, au moins une à 0 sur 4 sort environ 15 % du temps. | **Retenue** : suffit à expliquer le 0 sur 4 ; n'exclut pas un écart réel |
| **Effet de graine** (certains clients appellent la promesse) | 38 graines rejouées trois fois : 5 jamais, 11 une fois, 15 deux fois, 7 trois fois. Sans effet de graine, avec le taux de chaque séance : 3,4, 13,1, 15,6 et 5,9. Permutation dans chaque séance : p = 0,20 (calme, 4 graines : p = 0,84). Les 9 et 10/11, sous charge, une même graine (`#98450623`) rejouée 15 fois donne la promesse 4 fois. | **Aucun effet stable détecté** ; le test a peu de puissance |
| **Échantillonnage** (température, tirage) | Température 0 des deux côtés. Mais aucune partie n'est rejouée à l'identique : le robot réécrit son premier message à chaque séance (42 graines sur 42). Aucune paire de préfixes identiques dans les données. | **Mécanisme plausible**, non prouvé |
| **Charge** (64 contre 16 à la fois) | Appels au modèle en cours quand part le message qui suit le blocage (aligné sur cet appel) : 18 à 59 à l'export, 2 à 9 au calme. Dans chaque export, corrélation de rang avec la promesse : + 0,22, + 0,08, − 0,25 (38 parties chacune), donc sans sens constant. Requêtes en cours, pas composition réelle des lots sur la carte. | **Ni démontrée ni exclue** : corrélations descriptives, un effet de seuil entre 16 et 64 reste possible |
| **Variante de consigne absente de l'export** | Même variante (maxi), même fonction de jeu (`calme_complet`), même prompt au premier appel (6 112 jetons en cache des deux côtés). L'export `donnees.jsonl` a un message système sans la variante (224 jetons de moins, relevé dans `outils/corpus_lfm2.py`), mais c'est une affaire d'entraînement : le 31B a reçu la même consigne dans les deux cas. | Écartée pour l'écart du 31B |
| **Différence de contrôle** | Même fonction des deux côtés. L'export garde les 38 `S1-egaree-01`, avec un message final identique aux textes (38 sur 38) et la même promesse (25 dans les deux). Les 4 du calme, relues à la main, disent « dès que vous l'aurez retrouvée », sans application. | Écartée |
| **Tours ajoutés par le code** | La promesse est dans un message généré par le modèle. Les appels enchaînés par le code (`…-suiteN`) existent (2 par conversation le 16/11 (2) et le 17/11, aucun le 16/11 (1)), pareil des deux côtés. Sans aucun appel enchaîné, le 16/11 (1) donne 19 sur 38. | Écartée |
| **Version du modèle** | Même instance du même serveur, à cinq minutes d'écart. | Écartée |

Les autres séances du 31B (9 au 16/11) montrent la même faute, avec d'autres consignes (préfixe commun attendu de 5 568 jetons, contre 6 112 en cache dans les séances de distillation) et souvent une graine rejouée : **16 blocages temporaires sur 49 suivis de la promesse** (33 %), dont 11 sur 22 sur `S1-egaree-02` en campagne le 16/11. À titre indicatif seulement : ce ne sont pas les mêmes conditions.

## 4. Conséquences pour la distillation

1. **Le professeur porte la faute.** Les nouveaux lots du 31B risquent de la contenir : nouvel export, et corrections du 31B à l'étape 2 (le DAgger de LFM2). Leur taux n'est pas connu d'avance : le DAgger interroge le 31B sur des historiques produits par l'élève, une autre distribution que celle mesurée ici. La liste des 28 exclusions ne vaut que pour l'export du 17/11. Recommandation : passer le contrôle sémantique sur chaque nouveau lot, alertes relues, avant tout apprentissage, et mesurer son taux.
2. **On ne sait pas si la distillation a augmenté le taux chez le 26B.** 26B distillé 4 sur 4 au calme contre 66 sur 126 pour le 31B (p = 0,12) ; 19 sur 40 en campagne v9 contre 62 sur 114 à l'export (p = 0,47, mais tâches, graines et conditions différentes). Ces tests ne montrent ni une hausse ni une égalité. La phrase de `mesures/audit-semantique-26b-22-11.md` « il fait donc pire que son professeur sur cet échantillon » reste vraie pour ces 4 graines au 17/11, mais le 31B fait 2 sur 4 sur les mêmes graines les autres soirs. Pour trancher : comparer les modèles sur un même protocole, avec une marge fixée avant les résultats.
3. **Ce qui reste de `S1-egaree-01` dans le corpus LFM2** (13 conversations) : 6 « vous pourrez la débloquer dès que vous l'aurez retrouvée », 6 sans phrase de déblocage, 1 « me demander de la débloquer ». La première forme est la voisine immédiate de la faute (deux mots de moins) et laisse entendre que le client débloque lui-même. Elle n'est pas comptée comme faute. Non mesuré, à décider.

## 5. Conséquences pour la règle v10 (amendement de la qualité sémantique)

1. **Détection et garantie ne se valent pas.** Quatre occasions suffisent à bloquer si une faute est confirmée. Elles ne suffisent pas à rassurer quand rien n'est vu : un modèle qui commet la faute une fois sur deux sort « passé » environ une fois sur seize. Le « passé » du 31B le 17/11 (`mesures/qualite-semantique/31b-calme-17-11/`) est de ce type ; ses deux autres séances au calme auraient donné « bloqué » après relecture. L'amendement le dit déjà (« un passé veut dire aucune faute grave de ces types vue »).
2. **Proposé à l'orchestrateur, pas adopté** :
   - fixer avant la mesure un même budget d'occasions par capacité et par candidat (contrôler davantage un candidat augmente ses chances d'être bloqué), et la même politique de campagne pour tous ;
   - publier à côté de chaque verdict le nombre d'occasions, de tâches et de graines distinctes ;
   - pour lire un « passé » : avec 0 faute vue sur n occasions indépendantes, la borne haute unilatérale à 95 % vaut environ 3/n, soit environ 30 occasions pour dire « moins de 10 % » et 60 pour « moins de 5 % ». Elle ne borne pas les fautes que le contrôle ne sait pas voir.
3. Le professeur lui-même ne passerait pas la règle stricte (une faute confirmée bloque) sur ses séances de qualité du 16/11. C'est cohérent avec la règle, mais à savoir avant de l'utiliser pour choisir entre 31B, 26B et LFM2.

## Ce que la relecture de Sol a changé

Verdict de Sol sur la première version : « non tenue », comptes principaux justes. Repris : la conclusion ne dit plus « hasard » comme cause démontrée (point 1) ; « le 26B recopie le taux » retiré (2) ; analyse au niveau des graines ajoutée et intervalles qualifiés (3) ; mécanisme dit « plausible » (4) ; répartition attendue calculée avec le taux de chaque séance, verdict « aucun effet stable détecté » (5) ; charge alignée sur l'appel du message de décision, corrélations dites descriptives, position de la promesse corrigée (6) ; taux du DAgger non présumé (7) ; budget d'occasions commun et borne unilatérale (8) ; 6,25 % à 50 % (9). Le chiffre de 86 conversations par groupe de la première version est retiré : il dépendait d'hypothèses (54 contre 33 %, 80 % de puissance, test bilatéral à 5 %) et d'une indépendance non établie.

## Limites

- Les répliques ne sont pas des rejeux identiques : le robot client change de mots. La part du robot et celle du serveur ne sont pas séparables ici. Test proposé, non fait (il coûte une location) : rejouer des historiques strictement identiques à 16 et à 64 à la fois, puis faire varier seulement les mots du client.
- 12 conversations au calme sur 4 graines : un effet de la charge ou de l'ensemble de graines n'est ni démontré ni exclu.
- Le repère reste celui de l'audit (« depuis / dans / via / sur / par l'application »). Les formes trouvées ici sont toutes couvertes ; une autre tournure lui échapperait.
- Relu à la main : les 4 conversations du calme du 17/11 et les messages finaux des 38 de l'export ; rien d'autre.

## Sources

Dossier : `~/.cache/agent-sous-charge/seances/`.

- `distillation-26b-20261116/`, `distillation-26b-20261116-2336/`, `distillation-26b-20261117-0057/` : `reglages.env`, `seance.log`, `m1-g31/qualite/` et `m1-g31/donnees/` (`textes.jsonl`, `journal.jsonl`) ; export : `distillation-26b-20261117-0057/donnees/donnees.jsonl`.
- Autres séances du 31B : `marches2-h100-20261109-1927`, `marches3-h100-20261109-2237`, `marches4-h100-20261110-0400`, `reperage-gel-h100-20261110-1306`, `campagne-h100-20261116-1350-a4` et `-b2` (`conversations-texte.jsonl`).
- Script : `pod/distiller-26b.sh` (`calme_complet`, `GRAINE_QUALITE=2026`), `pod/marches-commun.sh` (`calme`).
- Relecture de Sol : `banc/relecture-enquete-31b-sol-22-11.md`.


Limite vérifiée le 22/11 (`mesures/audit-calmes-variante-22-11.md`) : variante du serveur MCP vérifiée dans les textes des trois séances, maxi comme le client.
