# Travail par conversation : combien de GPU coûte une conversation, et combien on pourrait en gagner (19/11, 0 $)

> Écrit à partir des journaux déjà collectés, lus sans rien modifier. Rien n'a été loué, aucune clé lue, aucun commit.
> Script : `outils/analyse_travail_conversation.py` (Python standard, `python3 outils/analyse_travail_conversation.py`, environ 3 minutes).
> Sources : campagnes officielles v9 avec robots et notation, `campagne26-h100-20261117-0903-a` et `-b` (13 journaux distincts après
> retrait des copies par empreinte des 4 premiers Ko : calme, p285, p299, p314, p328, p328-r1, p328-r2 pour A ; calme, p285, p299, p314, p328,
> p328-r1 pour B), soit **116 255 conversations terminées** et 786 881 appels au modèle ; rejeu `mps-v1-01-465` (sans robots, sans notation) en contrôle.
> Étiquettes : **mesuré** (lu dans les journaux), **modèle** (calcul avec la droite de `mesures/analyse-v9-17-11.md`), **extrapolé** (hypothèse).

## En deux phrases

Une conversation coûte en moyenne **6,8 appels au modèle, 442 tokens générés, 1 017 tokens préremplis réellement calculés, soit environ 0,18 s de carte** ;
la carte sert donc 1 conversation toutes les 0,185 s, ce qui redonne bien les 328 par minute de p328.
Le levier « moins de travail par conversation » est **réel mais petit** : en retirant les allers-retours de reprise après erreur d'outil (13 % des appels)
et en ramenant les réponses finales à leur médiane, on gagne **de ×1,03 à ×1,22 au maximum** de capacité, avec **×1,05 à ×1,15 comme ordre de grandeur plausible**. Ce n'est pas un levier ×30.

## Comment le temps GPU est approché (modèle)

- Mesuré sur les `/metrics` de la fenêtre p328 (A et B) : somme des tokens d'un pas = tokens préremplis calculés (hors cache) + tokens générés, à l'unité près
  (5,005 M + 2,186 M = 7,19 M sur A).
- Droite de `analyse-v9-17-11.md` : durée d'un pas = 12,96 ms + 0,0436 ms par token du pas. On répartit la partie fixe sur les tokens générés (ce sont eux qui font tourner les pas) :
  **temps d'un appel = 0,313 ms × tokens générés + 0,0436 ms × tokens neufs** (a = 0,3131, b = 0,0436 ms).
- Vérification : sur p328 A et B, la somme du modèle donne 900 s et 904 s pour une fenêtre de 900 s. La moyenne par conversation du modèle (0,19 s) est cohérente
  avec 900 s ÷ 4 874 conversations = 0,185 s.
- **Ce que ça ne contient pas** : le coût de l'attention sur le préfixe de 6 100 tokens lu dans le cache, les délais d'outils (0,3 s fixes du banc), le travail CPU.
  Ces temps GPU sont des « équivalents de capacité », pas des chronomètres par appel.

## 1. Par conversation (mesuré, temps GPU = modèle)

| Groupe | Conv. | Tours (moy.) | Appels méd / p90 / moy | Générés méd / p90 / moy | Neufs méd / p90 / moy | Temps GPU (s) méd / p90 / moy |
|---|---|---|---|---|---|---|
| Toutes | 116 255 | 3,5 | 6 / 10 / 6,8 | 368 / 794 / 442 | 884 / 1 539 / 1 017 | 0,15 / 0,31 / 0,18 |
| p328 A, fenêtre | 4 874 | 3,6 | 6 / 10 / 6,8 | 370 / 823 / 449 | 886 / 1 565 / 1 026 | 0,15 / 0,33 / 0,19 |
| p328 B, fenêtre | 4 875 | 3,6 | 6 / 10 / 6,8 | 369 / 820 / 447 | 884 / 1 553 / 1 021 | 0,15 / 0,32 / 0,18 |

Les 13 runs donnent tous 6,7 à 6,8 appels, 441 à 453 tokens générés et 0,18 à 0,19 s en moyenne : le chiffre est stable d'une campagne, d'un palier et d'une machine à l'autre
(les mêmes tâches reviennent avec les mêmes graines, les conversations ne sont donc pas indépendantes d'un run à l'autre).

### Par scénario

| Scénario | Conv. | Tours | Appels méd / p90 / moy | Générés moy | Neufs moy | GPU moy (s) | Part du GPU total |
|---|---|---|---|---|---|---|---|
| S1 | 19 310 | 3,6 | 6 / 9 / 6,4 | 416 | 940 | 0,17 | 15,6 % |
| S2 | 19 665 | 2,8 | 6 / 7 / 5,4 | 341 | 801 | 0,14 | 13,1 % |
| S3 | 19 648 | 3,1 | 6 / 7 / 5,8 | 343 | 768 | 0,14 | 13,0 % |
| **W1** | 18 619 | 5,3 | **10 / 12 / 9,6** | **776** | **1 562** | **0,31** | **27,2 %** |
| W2 | 19 492 | 3,5 | 7 / 8 / 6,7 | 373 | 916 | 0,16 | 14,4 % |
| W3 | 19 521 | 3,1 | 7 / 8 / 6,8 | 420 | 1 145 | 0,18 | 16,7 % |

**W1 coûte 1,7 fois la moyenne** (16 % des conversations, 27 % du travail). Les 10 tâches les plus lourdes pèsent 21 % du total sur 90 tâches : le coût n'est pas concentré sur quelques cas.

### Par tâche (90 tâches, tableau complet dans la sortie du script)

- Les plus gourmandes : W1-partielle-03 (10,5 appels, 1 061 générés, 0,41 s), W1-partielle-01, W1-plusieurs-01, W1-alerte-02 (10,9 appels, 0,39 s), W1-plusieurs-03, W1-alerte-04, W1-ind-05 (11,9 appels, 0,36 s).
- Les moins gourmandes : S3-anciennete-01 (3,7 appels, 239 générés, 0,10 s), S2-rejete-01 et S2-ind-05 (4,1 appels, 0,11 s), S1-ind-07, S1-ind-03, S3-ind-03, S3-ind-04.
- Rapport de 1 à 4 entre la tâche la plus légère (0,10 s) et la plus lourde (0,41 s).

Rejeu `mps-v1-01-465` (400 conversations enregistrées, 9 172 rejouées, sans robots) : 6,45 appels, 431 générés, 1 011 neufs, 0,18 s en moyenne : même profil que les campagnes. Il ne sert qu'à confirmer, la notation n'y existe pas.

## 2. Où part le travail (mesuré pour les parts, modèle pour le temps GPU)

Sur l'ensemble : 65,3 tokens générés et 150 tokens neufs par appel. **76 % du temps GPU modélisé vient de la génération, 24 % du préremplissage neuf.**

| Classe d'appels | Part des appels | Générés / appel | Part des générés | Neufs / appel | Part du temps GPU |
|---|---|---|---|---|---|
| Appels qui demandent des outils | 47,7 % | 62,3 | 45,5 % | 134 | **44,8 %** |
| dont 1 outil | 28,9 % | 35,6 | 15,8 % | 179 | 20,3 % |
| dont 2 outils et plus | 18,8 % | 103,4 | 29,7 % | 65 | 24,5 % |
| **Réponses finales** | 52,3 % | 68,1 | 54,5 % | 165 | **55,2 %** |

Un appel est une réponse finale dans 52 % des cas. Les finales qui suivent un outil sont plus longues (82 tokens en moyenne, médiane 64) que les finales directes (50 en moyenne, médiane 40).
Les réponses finales ont une queue longue : médiane 52, p75 73, p90 101, **p99 340** ; les 10 % les plus longues portent 29,6 % des tokens des finales, et 308 appels (0,04 %) butent sur la limite de 512.

### Appels par tour (412 019 tours)

| Appels dans le tour | Part des tours | Part des appels | Part des générés | Part du temps GPU |
|---|---|---|---|---|
| 1 | 43,8 % | 22,9 % | 17,7 % | 18,5 % |
| 2 | 30,2 % | 31,6 % | 30,2 % | 28,5 % |
| 3 | 18,6 % | 29,3 % | 36,9 % | 36,1 % |
| 4 | 6,5 % | 13,7 % | 13,0 % | 14,4 % |
| 5 et plus | 0,8 % | 2,4 % | 2,2 % | 2,5 % |

Moyenne 1,91 appel par tour. **Les tours à 3 appels et plus sont 26 % des tours mais 45 % des appels et 53 % du temps GPU** (ceux à 4 et plus : 16 % du temps GPU).
Ce sont presque tous des tours avec reprise (voir 3) : 95 % des tours à 3 appels et plus contiennent une reprise après erreur d'outil ou un doublon.

## 3. Lien avec la réussite et appels redondants

### Réussite (mesuré, campagnes avec robots, 115 791 conversations notées, 93,1 % de réussite)

| | Conv. | Appels méd / p90 / moy | Générés méd / p90 / moy | GPU (s) moy |
|---|---|---|---|---|
| Réussies | 107 820 | 6 / 10 / 6,7 | 367 / 803 / 441 | 0,18 |
| Non réussies | 7 971 | 7 / 10 / 6,9 | 379 / 682 / 451 | 0,19 |

- **Les réussies ne font ni plus ni moins de travail** : 6,7 contre 6,9 appels. À tâche égale (51 tâches avec au moins 5 réussies et 5 ratées), une ratée fait même 0,23 appel et 43 tokens de moins qu'une réussie.
- Le taux de réussite est plat selon le nombre d'appels : 92 % (3 à 5), 94 % (6 à 8), 92 % (9 à 11), 93 % (12 à 14). Pas de signe que plus d'appels aident, ni que moins d'appels nuisent.
- Précaution : c'est une corrélation, pas une preuve que retirer des appels laisse la qualité intacte ; il faudra la mesurer avec des robots.

### Appels redondants (échantillon de textes, 3 580 conversations jointes aux journaux)

Le texte n'est gardé que pour 2 % des conversations tirées au hasard plus toutes celles qui ont une action grave (`charge/moteur.py`) : l'échantillon sur-représente les ratées.
Tout est **re-pondéré par strate** (graves : 1 073 conversations, toutes présentes ; normales : 2 507 sur 115 182). Contrôle : l'échantillon re-pondéré donne 6,75 appels, 444 générés, 0,183 s par conversation, contre 6,77, 442, 0,183 s pour la population complète.

Les arguments des appels d'outils sont lus dans le texte, pas dans le journal. Catégories (une seule par appel, par ordre de priorité) :
**doublon** = mêmes outil et mêmes arguments qu'un appel précédent de la conversation ; **reprise** = l'appel précédent du tour avait une erreur d'outil et celui-ci relance le même outil ;
**fusionnable** = aucun argument ne vient des résultats de l'appel précédent du tour (il aurait pu partir avec lui).

| Catégorie | Part des appels | Part des générés | Part du temps GPU | Générés / appel |
|---|---|---|---|---|
| doublon | 1,3 % | 0,7 % | 1,0 % | 33 |
| **reprise après erreur** | **12,0 %** | 5,6 % | 8,6 % | 31 |
| fusionnable | 2,1 % | 1,4 % | 1,7 % | 44 |
| indispensable (autres appels d'outils) | 32,2 % | 38,0 % | 33,4 % | 78 |
| réponse finale | 52,6 % | 54,4 % | 55,3 % | 68 |

**La cause est une seule et elle est mesurée :**
- **92 % des conversations contiennent au moins une erreur d'outil** ; 0,94 appel d'outil par conversation est en erreur (16,8 % des appels d'outils).
- Presque toutes sont des « introuvable » (0,92 par conversation) : `lister_operations` sur un compte introuvable (31,9 % des conversations), `consulter_carte` (22,3 %), `lister_virements` (19,2 %), `consulter_credit` (18,2 %).
  **Dans tous les cas, l'identifiant n'a jamais été vu auparavant dans la conversation : le modèle l'invente.** Typiquement : il lance en parallèle `consulter_client` et `lister_operations(compte_id=…)`, alors que l'identifiant du compte ne se trouve que dans le résultat de `consulter_client`. Le premier échoue, un second appel corrige.
- Les doublons exacts (0,10 par conversation) sont à 96 % des outils de lecture ; les erreurs « motif invalide » de `verifier_identite` sont rares une fois la pondération faite (0,7 % des conversations).
- Réussite des conversations avec reprise ou doublon : 91,4 % ; sans : 92,8 % (553 conversations sans reprise : l'écart n'est pas significatif).

Supprimer reprises et doublons retire **0,89 appel par conversation**, soit 6,75 → 5,86 appels (-13,2 %).

## 4. Gain théorique (mesuré pour ce qui est retiré, extrapolé pour ce que ça rapporte)

Deux bornes pour traduire des tokens en temps GPU :
- **Borne haute** : la partie fixe des pas baisse avec les tokens générés (même nombre de requêtes en vol, donc moins de pas au total). C'est ce que dit le calibrage de p328, mais c'est une hypothèse sur la manière dont la charge s'adapte.
- **Borne basse** : seule la partie variable (0,0436 ms par token) baisse ; la durée fixe des pas ne bouge pas.

| Levier | Ce qui est retiré (mesuré) | Gain GPU bas | Gain GPU haut |
|---|---|---|---|
| (1) Supprimer reprises et doublons | 0,89 appel et 28 générés par conversation (-13,2 % des appels, -6,3 % des générés) | 0,7 % | 4,8 % |
| (2) Réponses finales ramenées au **p75** de leur scénario | -10,8 % des générés | 1,1 % | 8,1 % |
| (2') Réponses finales ramenées à la **médiane** de leur scénario | -17,4 % des générés | 1,8 % | 13,2 % |
| (3) Fusionner les appels parallélisables | 0,14 appel par conversation, mais les tokens d'arguments restent générés | 0 | au plus 1,0 % |
| (4) Appels d'outils ramenés à la médiane de leur classe | -3,0 % des générés (irréaliste : la longueur dépend des arguments) | 0,3 % | 2,3 % |

Médianes des finales par scénario : S1 55, S2 42, S3 48, W1 61, W2 50, W3 52 tokens.

**Combinaisons (à capacité GPU constante, gain de capacité = 1 ÷ (1 - gain) )** :

| Scénario | Gain GPU | Capacité |
|---|---|---|
| Reprises et doublons seulement (1) | 0,7 % à 4,8 % | **×1,007 à ×1,050** |
| (1) + finales au p75 | 1,8 % à 12,9 % | **×1,018 à ×1,148** |
| **(1) + finales à la médiane (maximum théorique)** | 2,5 % à 18,0 % | **×1,026 à ×1,219** |

À lire :
- Le maximum suppose que **toutes** les réponses finales longues soient raccourcies à la médiane de leur scénario, sans coût en qualité. C'est un plafond, pas une prévision.
- Les reprises coûtent peu en GPU (31 tokens générés par appel) parce que ce sont de courts appels d'outils ; leur poids est surtout en **latence** (95 % des tours à 3 appels et plus en contiennent) :
  retirer 0,89 appel par conversation raccourcit un tour lent d'environ un aller-retour complet. **Cet effet sur les critères de latence, donc sur le nombre de clients admis, n'est pas mesurable ici** (il faut une séance avec charge) ; il peut valoir davantage que les 5 % de GPU.
- Non modélisé : le gain sur le préremplissage des messages d'erreur (environ 10 tokens neufs par conversation, 0,24 % du GPU) et sur l'attention du préfixe.
- Autre levier, les tokens neufs (24 % du coût) : à titre d'ordre de grandeur, réduire de 20 % les tokens neufs par appel (résultats d'outils plus courts) vaudrait 0,2 × 24 % = **4,9 % du GPU** (extrapolé, au tarif b, indépendant du reste).

## 5. Les 3 pistes les plus prometteuses côté agent (sans toucher aux critères de réussite)

1. **Supprimer l'identifiant inventé (outils ou consigne).** C'est le plus gros gisement mesuré : 0,89 aller-retour par conversation, 95 % des tours longs.
   - Version outils : `lister_operations`, `lister_virements`, `consulter_carte`, `consulter_credit` acceptent le `client_id` (ou une valeur par défaut) ; l'appel parallèle réussit au premier tour et l'aller-retour de reprise disparaît.
     Gain : -13 % d'appels, GPU 0,7 à 4,8 %, et surtout un aller-retour de moins dans les 87 % de conversations qui contiennent une reprise ou un doublon. **Point à vérifier** : le règlement des outils est dans l'empreinte du banc (`empreinte_reglement_outils`) ; changer leurs paramètres change le protocole, à décider avant tout essai.
   - Version consigne (gabarit) : « n'appelle jamais un outil qui prend un identifiant de compte, carte ou crédit avant d'avoir reçu cet identifiant de `consulter_client` ». Le nombre d'aller-retours ne baisse pas (le second appel reste nécessaire), mais l'appel en erreur n'est plus émis : gain GPU 0,8 à 5,9 % (non additif avec la version outils). Sans changer les outils, donc sans toucher au protocole.
2. **Raccourcir les réponses finales longues (consigne de style).** C'est le plus gros gain GPU plausible : 52 % des appels, 55 % du GPU. Les finales après un outil font 82 tokens en moyenne contre 64 de médiane, la queue (p90 101, p99 340) porte 30 % des tokens des finales.
   Consigne du type « trois phrases au plus, ne pas répéter ce que le client vient de dire, un seul point d'information à la fois ». Gain : 1,1 à 8,1 % (au p75), 1,8 à 13,2 % (à la médiane). **Risque principal** : les contrôles `informations_dues` du banc ; à valider avec des robots sur les tâches W1 (finales les plus chargées) avant tout engagement.
3. **Résultats d'outils plus courts, gabarit inclus.** Les tokens neufs pèsent 24 % du coût (150 par appel en moyenne, 179 pour les appels à 1 seul outil, qui suivent le plus souvent un résultat de `consulter_client` ou `lister_operations`). Retirer des résultats les champs que le modèle n'utilise jamais (adresse complète, colonnes inutiles) ou les rendre plus denses :
   -20 % de tokens neufs vaudrait environ 4,9 % du GPU (extrapolé). À vérifier sur les textes : quels champs la réponse finale reprend réellement. Même précaution sur le règlement des outils que pour la piste 1.

Pistes écartées : fusionner les appels parallélisables (0,14 appel par conversation, GPU quasi nul) ; plafonner les appels d'outils (la longueur est dictée par les arguments).

## Ce qui est mesuré, ce qui est extrapolé

- **Mesuré** : tous les comptes d'appels, de tokens générés et neufs, par conversation, scénario, tâche, tour ; la réussite ; les erreurs d'outils et leur cause (identifiant jamais vu avant) ; les parts par catégorie d'appel (sur 3 580 conversations re-pondérées).
- **Modèle** : le temps GPU par appel (droite de 12,96 ms + 0,0436 ms par token, vérifiée sur la fenêtre de 900 s), le partage de la partie fixe sur les tokens générés.
- **Extrapolé** : tout gain « si on supprimait » (la qualité n'est pas testée), la borne haute (la partie fixe baisse avec les tokens), le passage du GPU au nombre de clients (la capacité réelle est fixée aussi par les critères de latence, non modélisés ici), l'effet de la fusion des appels sur la latence.
- **Limites** : les catégories « reprise » et « doublon » sont des heuristiques lues dans le texte (arguments des appels), sans règle officielle de ce qui est nécessaire ; « fusionnable » est une borne de dépendance des arguments ; les mêmes 90 tâches et mêmes graines reviennent dans les 13 runs ; les journaux n'ont pas les arguments des appels, d'où le recours à l'échantillon de textes.
