# Audit du passé : une qualité au calme a-t-elle été jouée avec un client et un serveur MCP de variantes différentes ? (22/11)

Sans GPU, 0 $, lecture seule sur le code. Écrit le 22/11 vers 6 h 30. Sources : `~/.cache/agent-sous-charge/seances/` (journaux `seance.log`, en-têtes de `journal.jsonl`, textes de conversations), le code des scripts au commit de chaque séance, les documents du dépôt.

## Conclusion

**Une seule qualité mêlée a existé, et ce n'est pas celle de l'atelier.** C'est la qualité du « gabarit corrigé » de la mise au point du 17/11 (`mise-au-point-26b-20261117-0503`, 158/180) : 180 conversations sur 180 jouées avec un client « maxi » contre un serveur MCP sans variante. Le « −10 points » qui a fait écarter le gabarit corrigé n'est donc pas mesuré proprement : la décision `GABARIT_26 = actuel` repose sur une mesure faussée.

- **L'atelier (`qualite_calme.sh`) n'a jamais joué une seule qualité.** Aucune séance d'atelier n'a de dossier de qualité, de commande `qualite_calme.sh`, ni de ligne de qualité dans son journal ; tous les essais de l'atelier sont des rejeux sans robots (robot « scripte »). `sft-lfm2` (22/11) s'est arrêté avant l'étape de qualité. Le défaut est donc entier mais sans victime passée.
- **Les « 4 sur 4 » de l'audit sémantique du 26B et l'enquête du 31B tiennent** : leurs séances (distillation 16 et 17/11) ont un serveur MCP maxi, prouvé par les textes eux-mêmes.
- **Les chiffres officiels (v8 et v9) ne sont pas touchés.** Seule leur préparation l'est, par la décision du gabarit (voir 3).

## 1. Les qualités au calme jouées (robots en direct)

Variante du client : en-tête `journal.jsonl` (`banc.variante`). Variante du serveur : « prouvée » = lue dans les textes (les lectures portent `anciennete_au_moins_6_mois`, `hausse_possible` ou `jours_ecoules` seulement si le serveur a la variante `calcule`, et l'erreur `verifier_identite() got an unexpected keyword argument 'motif'` si le serveur n'a pas `calcule` alors que le client l'a) ; « journal » = ligne « serveur MCP relancé avec la variante » du `seance.log` ; « déduite » = lue dans le code au commit de la séance, sans trace dans les journaux.

| Date | Séance | Modèle | Score | Client | Serveur | Mêlée ? |
|---|---|---|---|---|---|---|
| 09/11 | essai-h100-20261109-0657 (gemma, mistral) | 31B, Mistral 24B | non relevé ici | aucune (en-tête sans variante) | aucune, déduite | non |
| 09/11 | marches2 (fp8), marches3 (fp8) | 31B | 81/90, 80/90 | aucune | aucune, prouvée (0 marqueur sur 414 et 743 conversations) | non |
| 10/11 | marches4 m1-moteur | 31B | 82/90 | aucune | aucune, déduite (relance seulement à 4 h 46) | non |
| 10/11 | marches4 m3-allege | 31B | 80/90 | allege | allege, journal (relance 4 h 46, avant la qualité de 4 h 54) | non |
| 10/11 | reperage-gel étape 0 (m1-moteur) | 31B | 320/360 | aucune | aucune, déduite | non |
| 10/11 | reperage-gel w3-sans / w3-avec (W3 seul) | 31B | 50/60, 54/60 | aucune / allege | aucune / allege, journal (relance 15 h 01 entre les deux) | non |
| 10/11 | reperage-gel étape 5 (sans variante) | 31B | 331/360 | aucune | « aucune », journal (relance 15 h 52, avant la qualité de 15 h 59) | non |
| 11/11 | folie-252 | 26B d'origine | 297/360 | aucune | aucune, déduite (aucun script ne pose BANQUE_VARIANTE) | non |
| 11/11 | folie2 m1-officiel-bf16-f1 | 31B | 81/90 | aucune | aucune, déduite | non |
| 12/11 | cumul m14-cumul | 31B | 83/90 | aucune | aucune, déduite | non |
| 16/11 | ultime m101 | 31B | 83/90 | aucune | aucune, déduite | non |
| 16/11 | campagne officielle v8, a4 et b2 (référence et finale) | 31B | 332 et 331/360 (a4), 333 et 327/360 (b2) | aucune (`VARIANTE_FINALE` vide) | aucune, prouvée (0 marqueur sur 610 et 642 conversations) | non |
| 16/11 | distillation 1 et 2, 31B | 31B | 344/360, 344/360 | maxi | maxi, prouvée (352 et 350 conversations sur 360 portent le marqueur) | non |
| 17/11 | distillation 3 : 31B, 26B distillé, 26B d'origine | 31B, 26B | 345, 340, 315 sur 360 | maxi | maxi, prouvée (350, 360, 347 sur 360 ; les 4 `S1-egaree-01` de chaque modèle portent le marqueur) | non |
| 17/11 | campagne officielle v9, calme v8 sur a et b | 26B distillé | 329 et 333/360 | maxi | maxi, journal (relance à 8 h 41 et 8 h 40, avant les qualités de 8 h 59) et prouvée (1 926 sur 1 973 et 1 749 sur 1 780 conversations) | non |
| 17/11 | **mise au point, gabarit corrigé (`corrige/qualite`)** | 26B distillé | **158/180** | maxi | **aucune, prouvée** : `mcp.log` relancé à 6 h 17 par `seance-commune.sh` sans variante ; 180 conversations sur 180 contiennent l'erreur `verifier_identite() got an unexpected keyword argument 'motif'` | **OUI** |
| 18/11 à 22/11 | tous les essais de l'atelier (x30, mps-marlin, mps-runner, plafond-mps, sglang-w4, atelier-xn, porte0, plafond-epinglage, lfm2-instances, sft-lfm2) | 26B, LFM2, Granite | aucune qualité | sans objet | sans objet | non (rien joué) |

Les qualités par API (`outils/qualite_api.py`, depuis le 16/11) posent la même variante au serveur (`--variante`) et à l'environnement du client (`BANQUE_VARIANTE`) : cohérentes par construction (lignes 294 à 319), sans trace d'un cas mêlé.

Ce qui reste « déduit » (aucune trace dans les journaux) : les séances du 09 au 12/11 et du 16/11 matin, dont le client est sans variante. Le serveur y est lancé par `seance-commune.sh` sans variante ; un défaut inverse (serveur avec variante, client sans) exigerait qu'une variable `BANQUE_VARIANTE` traîne dans l'environnement du lanceur, ce que ni les scripts ni les journaux montrent. Preuve directe seulement pour marches2, marches3, a4, b2 (0 marqueur).

## 2. Les chiffres et conclusions qui reposent sur une qualité mêlée

| Chiffre ou conclusion | Où | Verdict |
|---|---|---|
| « Gabarit corrigé : qualité −10 points (158/180 appariées), écarté : `GABARIT_26 = actuel` » | `mesures/mise-au-point-26b-17-11.md` l. 11 ; `HISTORIQUE.md` l. 416 ; `banc/brainstorm-brief-sol-17-11.md` l. 7 ; décision écrite dans `mise-au-point.json` et `seance.log` | **Inconnue.** L'écart ne mesure pas le gabarit. Le 158 vient d'un serveur sans variante : l'agent maxi appelle `verifier_identite` avec un `motif` que ce serveur refuse (180 erreurs sur 180) et il ne reçoit pas les faits calculés que ses consignes lui demandent d'utiliser. Le 176 de comparaison vient du trafic enregistré, joué avec un serveur maxi (relancé à 4 h 23, textes du rejeu : 400 sur 400 avec marqueur). La règle (`banc/PROTOCOLE.md` : retenu si au moins 3 % de gain au genou et pas plus d'1 point perdu) aurait peut-être donné « corrigé » : le gain au genou est de 5 % (315 contre 300/min). Ni oui ni non. |
| `L_FINALE = 285` et grille v9 (242 à 328/min) | `mesures/mise-au-point-26b-17-11.md` | **Tient comme valeur mesurée** (genou du gabarit actuel, 300/min, rejeu avec serveur maxi), mais elle découle d'un choix de gabarit non fondé : avec le corrigé, le genou aurait été 315 et `L_FINALE` environ 299. |
| « 4 sur 4 au calme » (promesse « depuis l'application », 26B distillé) | `mesures/audit-semantique-26b-22-11.md` | **Tient.** Les 12 conversations `S1-egaree-01` (3 modèles × 4 graines) portent le marqueur du serveur maxi. Client et serveur maxi. |
| « 0 sur 4 » du 31B, « 0 sur 4 » du 26B d'origine, « 5 sur 27 » et « 1 sur 29 » sur la question des codes, « 11 sur 360 » signaux graves du 26B d'origine, « 4 sur 360 » du distillé | idem | **Tiennent** : mêmes séances, mêmes textes, serveur maxi prouvé. |
| Enquête du 31B : 12 conversations au calme sur 4 graines, 4 sur 12 | `mesures/enquete-ecart-31b-22-11.md` | **Tient.** Les trois séances de distillation ont un serveur maxi prouvé (352, 350, 350 conversations sur 360 avec marqueur). Aucune des trois n'a servi à autre chose. |
| Enquête du 31B, « autres séances du 31B » (16 blocages sur 49) | idem, fin de § 3 | **Tient, à titre indicatif seulement** (déjà dit dans le texte). Les séances du 09 au 16/11 ont client et serveur de même variante : sans variante pour marches2, marches3, a4, b2 (prouvé), allege pour marches4 et le repérage (journal). Elles ne sont pas mêlées, mais leurs consignes diffèrent de celles de la distillation. |
| Qualités du 26B en atelier | n'existent pas | Rien à corriger : le dépôt n'en cite aucune. La phrase « qualité inconnue » pour le 4 bits et LFM2 en FP8 reste vraie. |
| La qualité de LFM2 entraîné (`qualite-lfm2-sft.env`) | prévue, jamais jouée | Elle aurait été mêlée (client maxi, serveur sans variante) : à ne pas jouer avant la correction. |

## 3. Les chiffres officiels

| Chiffre officiel | Client | Serveur | Touché ? |
|---|---|---|---|
| v8, 31B : 10 495 clients/h (×7,6), qualités 327 et 331/360, références 332 et 333/360 | aucune variante | aucune variante, prouvée (0 marqueur sur 1 252 conversations de a4 et b2) | **Non** |
| v9, 26B distillé en deux instances : calme 329 et 333/360 | maxi | maxi, journal et textes | **Non** |
| v9, paliers officiels (grille 242 à 328/min) | maxi | maxi, textes de campagne (97 à 98 % des conversations portent le marqueur ; les autres sont des scénarios sans lecture de ce type) | **Non** |
| Distillation : 340/360 (26B distillé), 345 (31B), 315 (26B d'origine) | maxi | maxi, prouvée | **Non** |

Seul point de contact avec le passé officiel : la décision du gabarit de la v9 (ligne 1 du tableau 2). Les chiffres de la v9 restent vrais pour ce qui a été joué (gabarit actuel, client et serveur maxi) ; ce qui est inconnu, c'est si le gabarit corrigé aurait fait mieux.

## Corrections de texte proposées (rien modifié)

1. `mesures/mise-au-point-26b-17-11.md` l. 11, colonne Mesure : remplacer « mais qualité −10 points (158/180 appariées) » par « qualité non mesurée proprement : jouée avec un serveur MCP sans variante (`mcp.log` de 6 h 17, 180 erreurs « motif » sur 180) ; le −10 points n'est pas un effet du gabarit » ; colonne Décision : « écarté » devient « écarté sur une mesure faussée, à refaire si on veut ce +5 % ». Ajouter au § 4 un incident 3 : « le serveur MCP relancé à la reprise n'avait pas la variante ».
2. `HISTORIQUE.md` l. 416 : même retouche (« −10 points de qualité » devient « qualité non mesurée proprement, voir `mesures/audit-calmes-variante-22-11.md` »).
3. `banc/brainstorm-brief-sol-17-11.md` l. 7 : « gabarit corrigé écarté (−10 points) » devient « gabarit corrigé écarté sur une mesure de qualité faussée ».
4. `mesures/audit-semantique-26b-22-11.md` et `mesures/enquete-ecart-31b-22-11.md` : ajouter une ligne en limites : « variante du serveur MCP vérifiée dans les textes des trois séances : maxi, comme le client ».
5. Règle de séance (à décider, hors de ce rapport) : pour toute séance qui reprend ou relance le serveur MCP, vérifier la variante dans les textes avant d'en tirer une conclusion (un contrôle de l'erreur « motif » ou du marqueur `anciennete_au_moins_6_mois` suffit). Le correcteur de code en cours fixera `seance-commune.sh` ; ce contrôle attrapera aussi une relance manuelle.
6. Question ouverte pour Amir, non engagée : refaire la qualité du gabarit corrigé (180 conversations sur une H100, serveur maxi) coûterait une location ; la v9 officielle est déjà jouée avec le gabarit actuel, donc seule une v10 en profiterait.
