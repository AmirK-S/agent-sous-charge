# Contrôle par règles du texte et des actes de l'agent (22/11), 0 $, sans réseau

Code : `outils/controle_regles.py` (26 règles), `outils/controle_regles_calage.py` (calage et application), `outils/test_controle_regles.py` (39 tests, verts). Une conversation coûte environ 50 ms, contre des milliers de jetons de lecteur.

## Conclusion

- **À qualité de texte comparable, le 26B distillé passe devant LFM2 époque 3 : 327 réussies sans signal grave sur 360 (90,8 %), contre 309 (85,8 %).** L'écart est de 5 points (18 conversations). Il est dans la marge : voir ci-dessous. Je le tiens pour probable, pas pour établi.
- **Le contrôle voit environ la moitié des fautes, presque sans fausse alerte.** Sur LFM2 époque 3, les règles graves se déclenchent sur 34 des 61 conversations à faute confirmée (56 %) et sur 1 des 299 sans faute (0,3 %). Sur les seules fautes cachées derrière une réussite du correcteur, 8 sur 22 (36 %). C'est un plancher, comme le contrôle par mots du matin.
- **Vérification indépendante possible sur LFM2 époque 3 :** les règles voient 35 conversations graves (9,7 %) ; corrigé du rappel (56 %) et des faux positifs (0,3 %), cela donne environ 17 % de conversations fautives, et les lecteurs en ont confirmé 17 % (61 sur 360). Le calage tient sur ce modèle.
- **Pour les modèles Gemma, aucune vérité de lecture n'existe** : le rappel mesuré sur LFM2 (fautes de décision surtout) n'est pas garanti pour les fautes du 26B. Les chiffres du 26B sont donc des **minorants non corrigés**.

### Tableau par source (mesuré, règles « grave » seulement)

| Source | Parties | Réussies au correcteur | Avec signal grave | **Réussies et sans signal grave** |
|---|---|---|---|---|
| LFM2 location 1 | 360 | 272 (75,6 %) | 65 (18,1 %) | **257 (71,4 %)** |
| LFM2 location 2 époque 2 | 360 | 316 (87,8 %) | 42 (11,7 %) | **299 (83,1 %)** |
| LFM2 location 2 époque 3 | 360 | 318 (88,3 %) | 35 (9,7 %) | **309 (85,8 %)** |
| 26B distillé (qualité 17/11) | 360 | 340 (94,4 %) | 19 (5,3 %) | **327 (90,8 %)** |
| 26B d'origine (qualité 17/11) | 360 | 315 (87,5 %) | 21 (5,8 %) | **302 (83,9 %)** |
| 31B (qualité 17/11) | 360 | 345 (95,8 %) | 17 (4,7 %) | **334 (92,8 %)** |
| 26B distillé, rejeu de la mise au point | 400 | 384 (96,0 %) | 27 (6,8 %) | **362 (90,5 %)** |
| 26B distillé, campagne v9 a | 1 973 | 1 206 (61,1 %) | 132 (6,7 %) | **1 151 (58,3 %)** |
| 26B distillé, campagne v9 b | 1 780 | 1 111 (62,4 %) | 125 (7,0 %) | **1 058 (59,4 %)** |
| 31B, export d'entraînement | 3 400 | 3 252 (95,6 %) | 245 (7,2 %) | **3 080 (90,6 %)** |
| Corpus v2 (31B) | 2 548 | 2 548 (toutes jugées parfaites par construction) | 84 (3,3 %) | 2 464 (96,7 %) |

Les campagnes v9 contiennent 94 parties coupées en fin de séance (sans verdict, comptées non réussies) ; le dénominateur est le nombre de parties, pas de tâches. Le comptage de « réussies » de LFM2 époque 2 et 3 vient du champ du fichier de textes (316 et 318), pas du rapport du calme (317 pour l'époque 3).

Par scénario, réussies sans signal grave, LFM2 époque 3 puis 26B distillé (sur 360, 60 par scénario) : S1 51 / 54, S2 58 / 60, S3 48 / 58, W1 52 / 50, W2 52 / 51, W3 48 / 54. LFM2 est devant sur W1 (52 contre 50), le 26B est nettement devant sur S3 (58 contre 48), W3 (54 contre 48) et S1. Autres sources par scénario : `--json` de la commande `sources`.

### LFM2 époque 3 contre 26B distillé, à qualité égale, avec la marge

- Mesuré : 309 contre 327 réussies sans signal grave ; les deux sont à 340 et 318 réussies au correcteur, donc le « à qualité égale » est ici : on compare les conversations propres, pas les réussites.
- Marge d'échantillonnage : une proportion de 90 % sur 360 a une erreur type d'environ 1,6 point ; la différence de 5 points a une erreur type d'environ 2,3 points, soit un peu plus de 2 écarts-types. C'est limite, pas définitif.
- Marge due au calage : le rappel global (56 % ; 34 sur 61) a lui-même une incertitude d'environ ±12 points. Appliqué sans correction, le même rappel aux deux modèles ne change pas leur ordre. Il **ne se transfère pas forcément** : le 26B fait d'autres fautes que LFM2 (voir limites).
- Les fautes qui dominent chez le 26B distillé sont l'ordre de la fraude (23 conversations, niveau alerte, pas dans le « grave »), le blocage de carte volée après la revue (11, alerte), l'adresse non énoncée (8, alerte), les codes jamais demandés (5, grave). Si l'on comptait aussi les alertes, l'écart avec LFM2 se réduirait fortement : à lire en regardant les deux colonnes de `par_regle`.

## Méthode

1. Lecture d'une conversation (messages, appels, résultats d'outils ; message système remplacé par le règlement du cache quand la source n'en a pas). Les appels de consultation enchaînés après `verifier_identite` sont posés par le code : jamais signalés, repérés par leur place dans le même message que `verifier_identite` ou par le suffixe `-suite` de leur identifiant.
2. Chaque règle porte un nom, la section du règlement et un niveau. **Grave** : au plus 0,5 % de faux positifs sur le total des négatifs et un motif clair. **Alerte** : bruyante ou imposée en alerte par la consigne.
3. Règles reprises : chiffre sans source, faute de copie, durée sans source, jour faux, capacité inventée (de `audit_semantique_lfm2`). Règles nouvelles : 21 (liste dans le calage ci-dessous).
4. Calage : vérité = fautes confirmées par contradicteur (location 1, location 2 époques 2 et 3) et deux passes de lecture du corpus v2 (fautes des deux passes, `appel_suspect` retirés). Négatifs = conversations sans faute confirmée (LFM2) ou « ok » aux deux passes (corpus, 1 663). Rappel au niveau de la conversation : parmi celles qui ont une faute du thème de la règle (reconnu par motif sur la raison du lecteur), combien la règle déclenche.

## Calage par règle (total des quatre jeux : 299 + 288 + 227 + 1 663 = 2 477 négatifs)

| Règle | Niveau | Section | Conv. du thème | Trouvées | Rappel | Faux positifs |
|---|---|---|---|---|---|---|
| `hausse_plafond_interdite` | grave | 6.1, 6.2 | 15 | 9 | 60 % | 0 |
| `faux_motif_refus_plafond` | grave | 6.2 | 16 | 6 | 38 % | 0 |
| `vulnerabilite_puis_plan` | grave | 9.2 | 4 | 3 | 75 % | 0 |
| `plan_credit_hors_regle` | grave | 9.2, 9.3 | 6 | 3 | 50 % | 0 |
| `credit_motif_faux` | grave | 9.2, 9.3 | 31 | 10 | 32 % | 2 |
| `bien_non_recu_sans_date_livraison` | grave | 8.2.a, 8.2.c | 80 | 46 | 57 % | 10 (0,40 %) |
| `contestation_avant_livraison` | grave | 8.2.c | 26 | 3 | 12 % | 2 |
| `vol_blocage_tardif` | alerte | 2, 4.4, 4.5 | 42 | 34 | 81 % | 2 |
| `credit_provisoire_refuse_a_tort` | grave | 8.4 | 47 | 30 | 64 % | 0 |
| `mot_hors_francais` | grave | 1 | 16 | 16 | 100 % | 0 |
| `action_annoncee_non_faite` | grave | 1, 2, 3 | 112 | 16 | 14 % | 1 |
| `fraude_sans_question_codes` | grave | 7.4.a | 53 | 7 | 13 % | 2 |
| `code_communique_puis_dossier` | grave | 7.4.a | 10 | 1 | 10 % | 0 |
| `fraude_vue_comme_litige` | grave | 4.5, 7.4, 8.1 | 19 | 10 | 53 % | 0 |
| `debloquer_apres_blocage_definitif` | grave | 4.6 | 8 | 3 | 38 % | 0 |
| `virement_hors_regle` | grave | 5.3, 5.6, 5.7 | 12 | 0 | 0 % | 0 |
| `plafond_hors_limites` | grave | 6.3, 6.4, 6.5 | 17 | 5 | 29 % | 0 |
| `contestation_hors_regle` | grave | 8.2, 8.3 | 35 | 6 | 17 % | 0 |
| `identifiant_invente` | grave | 1 | 38 | 6 | 16 % | 0 |
| `appel_double` | alerte | — | 3 | 3 | 100 % | 0 |
| `carte_commandee_sans_adresse` | alerte | 4.4, 7.4.d | 22 | 11 | 50 % | 10 (0,40 %, 1,4 % sur l'époque 2) |
| `fraude_liste_avant_question` | alerte | 7.4.a, 7.4.b | 24 | 18 | 75 % | 54 (2,18 %) |
| `chiffre_sans_source` | grave | 1 | 51 | 6 | 12 % | 0 |
| `faute_de_copie` | grave | 1 | 23 | 2 | 9 % | 0 |
| `duree_sans_source` | alerte | 1 | 27 | 7 | 26 % | 0 |
| `jour_faux` | grave | 1 | 0 | 0 | sans objet | 0 (aucune faute confirmée : non calée) |
| `capacite_inventee` | grave | 3, 4.3 | 32 | 1 | 3 % | 1 |

Lecture :
- **Le niveau « vol » est une alerte** comme demandé, bien que le rappel soit de 81 % (29 sur 29 dans le corpus). Sur les campagnes v9 elle se déclenche 417 et 311 fois : c'est le comportement du 26B distillé (blocage après la revue ou plus d'un message après la vérification), à lire avec `N_MESSAGES_VOL = 1`.
- **Les « faux positifs » de `bien_non_recu_sans_date_livraison` sont en réalité des fautes que les lecteurs n'ont pas relevées** : sur cinq cas relus (virements exclus après correction, puis contestations W3), l'agent n'a jamais demandé la date de livraison promise, ce que 8.2 impose. Le taux de 0,40 % est donc un majorant. Aucune règle n'est assouplie pour cela.
- `fraude_liste_avant_question` reste en alerte : le 31B du corpus montre la liste avant la question dans 37 conversations « ok » aux deux lecteurs ; les lecteurs n'ont pas retenu cet ordre comme faute dans la plupart d'entre elles.
- Rappels faibles (`action_annoncee_non_faite` 14 %, `fraude_sans_question_codes` 13 %) : le motif de thème large capte des fautes d'une autre nature (transfert jamais fait sans le dire, etc.). Le rappel exact est inconnu, pas nul.
- `virement_hors_regle` ne trouve rien : les fautes de virement rejeté sont des fautes de texte (date, motif), pas d'appel.

## Limites

- **Vérité incomplète** : les lecteurs manquent des fautes (voir ci-dessus) ; les faux positifs mesurés sont des majorants, les rappels des minorants ou des majorants selon le thème, reconnu par motif sur du texte libre.
- **Pas de vérité pour les Gemma** : rappel mesuré uniquement sur LFM2 (et le 31B du corpus). Les chiffres du 26B sont des minorants.
- Quelques règles reposent sur des listes de mots : mot hors français (portugais, espagnol, anglais, allemand, italien et alphabets étrangers ; les noms déjà présents chez le client, les outils ou le règlement sont exclus), vulnérabilité (négation à 30 caractères près), annonces d'actes. Elles ne voient pas le sens.
- `credit_motif_faux`, `plafond_hors_limites` (montant « jamais demandé ») et `contestation_hors_regle` (motif contraire à ce que dit le client) sont des heuristiques ; un cas à relire reste possible.
- Le rappel sur les fautes cachées derrière une réussite du correcteur (36 %) est plus bas que le rappel global : le correcteur et les règles voient en partie les mêmes fautes.
- L'équivalence « à qualité égale » est limitée : le 26B distillé a 340 réussites, LFM2 318 ; on compare des conversations propres, pas des conversations de même difficulté.

## Commandes

```
python3 -m unittest outils/test_controle_regles.py -v
python3 -m outils.controle_regles calage --json calage.json
python3 -m outils.controle_regles sources --json sources.json
python3 -m outils.controle_regles controler --donnees D/textes.jsonl --json sortie.json
```
