# Protocole v10 : brouillon du 22/11/2026, rempli au gel du 23/11

> **Gelé le 23/11/2026 : le bloc v10 en tête de `banc/PROTOCOLE.md` fait foi** (valeurs, forme 3 en ordre descendant, porte de la machine, règle sémantique amendée, cas d'échec). Ce brouillon garde l'historique des choix ; ses valeurs sont celles du bloc gelé (test `charge.tests.test_gel_v10`).

> **Brouillon, rien n'est gelé ni loué.** Écrit sans GPU, avant de connaître le gagnant (location 1 du SFT de LFM2 en
> cours). Il dit ce que la v10 change par rapport au protocole joué en v9 (bloc v9 en tête de `banc/PROTOCOLE.md`, qui
> garde les v8 et v7 en dessous) et par rapport au pré-enregistrement d'origine (`PRE-ENREGISTREMENT.md`, v3 du 18/10).
> Ni l'un ni l'autre n'est modifié ici : le bloc v10 sera écrit en tête de `banc/PROTOCOLE.md` au gel, et
> `PRE-ENREGISTREMENT.md` sera amendé au même moment, sur décision, avant tout résultat.
> Code : `charge/campagne_v10.py` (une fonction par règle, tests `charge/tests/test_campagne_v10.py`),
> `pod/atelier/campagne-v10.sh` (une machine), `pod/campagne-v10-mac.sh` (le Mac), `pod/campagne-v10-a-sec.sh`
> (répétition à sec). Chiffrage : `pod/brouillon-page-depense-v10.md`. Décisions d'Amir attendues : la forme
> (`banc/fiche-decision-forme-v10-22-11.md`), le jeu final (§ 4 ci-dessous).

## Les valeurs à fixer au gel

Le Mac et la machine refusent de partir tant qu'une valeur vaut `A_REMPLIR` ou qu'elles se contredisent
(`charge.campagne_v10 verifier`) :

- `V10_GAGNANT = 26b` (26b ou lfm2 : la branche choisie après la location 1, `banc/plan-strategique-22-11.md` § 2) ;
- `P_V10 = 615` (le palier revendiqué, en clients par minute, sorti de la séance « gagnant » en rejeu) ;
- `FORME_V10 = 3` (1, 2 ou 3 ; **2 proposée**, choix d'Amir) ;
- `ECART_BAS_V10 = 0.15` (le palier du dessous à P × (1 − écart) ; **0,15 proposé** : la v8 a perdu 12 à 15 % entre
  le repérage et le trafic vivant) ;
- `ECART_HAUT_V10 = sans` (forme 1 seulement, palier haut à P × (1 + écart), **0,15 proposé** comme le
  `palier_dessus` de l'atelier ; « sans » pour les formes 2 et 3) ;
- `JEU_FINAL_V10 = test` (« test » : le seul outillé, § 4) ;
- `ADAPTATEUR_V10_SHA256 = b58c11fea712f68897b9cad86191c152eec6b67e7ac62e043a308e58b56a3138` (l'adaptateur LoRA du gagnant ; le 26B distillé tel qu'il est serait bloqué par la
  règle sémantique, § 7, donc une empreinte neuve s'il est réparé) ;
- `SUFFIX_K_V10 = 0` (0 à 6 ; 0 pour le 26B) ;
- `PREFIXE_V10 = 5568` (5568 pour le 26B ; pour LFM2, le préfixe partagé lu par `/tokenize` sur le service exact
  de la séance « gagnant », jamais mesuré à ce jour) ;
- `OCCASIONS_V10 = 60` (les occasions de la faute « capacité inventée » exigées, au moins 30 ; **60 proposées**,
  § 7).

## 1. Ce qui change par rapport à la v9, point par point (bloc v9 de `banc/PROTOCOLE.md`)

| Point v9 | v9 | v10 |
|---|---|---|
| Valeurs avant gel | `L_FINALE`, `ADAPTATEUR_26_SHA256`, `GABARIT_26` | les dix valeurs ci-dessus ; le gabarit du 26B reste « actuel » (`c86277cb…`), celui de LFM2 est celui de son dépôt, vérifié à la refonte |
| 1. La finale | 26B distillé, 2 instances sans MPS, routeur à un processus, agent maxi | **le seul gagnant**, servi par `pod/atelier/servir.sh` avec la configuration de `charge.campagne_v10 config` : 26B = « pe-epingle » (2 × FP8, MPS, `VLLM_USE_V2_MODEL_RUNNER=0`, MTP 3, `AGENT_EPINGLER_PREFIXE=6112`), même empreinte d'atelier que la séance du 21/11 (testé) ; LFM2 = « s5-lfm2-sft-x3 » de la location 1 (3 × BF16, MPS, MNS 96, graphes 512, ancien runner) plus l'analyseur d'appels `lfm2`, suffix k si fixé. Routeur à 6 processus (`ROUTEUR_PROCESSUS`, `mesures/routeur-local-21-11.md`). Serveur MCP relancé avec la variante maxi (§ 9 point 3) |
| 1. Les poids | voie A : l'adaptateur refondu sur chaque machine | inchangé pour le 26B ; pour LFM2, l'adaptateur de la location du SFT (≈ 50 Mo) envoyé et refondu sur chaque machine par `pod/sft_lfm2.py fusionner`, empreinte et `fusion.json` comparés à ceux de la location, gabarit vérifié ; jamais un entraînement par machine de campagne |
| 2. La référence | v8 non rejouée, identité vérifiée | inchangé : même contrôle `charge.campagne_v9 identite`, même N₀ (1 385/h, la plus grande) |
| 3. La qualité | calme test × 4 à la graine v8, paire la plus défavorable à −3 points, planchers, moitiés | inchangé, **plus** la règle sémantique bloquante (§ 7) et le seuil d'occasions ; la qualité est mesurée sur le service exact de la mesure (MPS, ancien runner, épinglage), ce que la v9 ne couvrait pas |
| 4. La grille | 7 débits de 0,85 L à 1,15 L, départ au centre | **2 ou 3 paliers écrits d'avance** (§ 6), joués du plus bas au plus haut, tous |
| 5. Les robots | rampe jusqu'à 1,3 × le besoin du haut, plafond de l'instrument | inchangé, sur le plus haut palier de la forme ; si même le plus bas est hors de portée, arrêt propre avant tout palier ; plafond de la rampe 2,5 $ (au lieu de 1,5 : une rampe à 1 107/min coûte ≈ 1,5 $ projetés) |
| 6. Deux machines décalées | B attend le feu vert de A | inchangé pour les formes 1 et 2 ; **forme 3 : la machine A seule** ; « B louée quand A commence ses paliers » est une option de l'orchestrateur (« GRILLE COMMENCE » au journal), pas une règle |
| 7. Les graines | graine v9 neuve, calme à la graine v8 | graine `officielle-v10` neuve (empreinte commitée dans `banc/graine-officielle-v10.txt`, 48 h au plus) ; calme à la graine v8 ; **calme ciblé** à des graines dérivées de la graine v10 (§ 7) |
| 8. Le chiffre | le plus bas des deux, forme publiée, gain sur 1 385/h | « au moins X » par machine (§ 6), le plus bas des deux (formes 1 et 2), « mesuré sur une machine » (forme 3) ; gain sur 1 385/h |
| 9. Durée et coût | 42 $ prévus, 76,5 $ réels | `pod/brouillon-page-depense-v10.md` ; plafond des robots **tenu avant chaque appel** (`charge/budget_robots.py`, `ROBOTS_PLAFOND_V10_USD` par machine) et un palier lancé seulement si le reste paie son estimation majorée de 10 % (`MARGE_ROBOTS` = 1,1 dans `charge/campagne_v10.py`, comme le § 11) |

Inchangé : tâches de test, robots en direct (GPT-6 Luna, prompt `b69bce3d35d12704`, trois fournisseurs), paliers
officiels (chauffe fixe 600 s, fenêtre 900 s, vidage 1 800 s au plus), conditions du § 7 de la v7, rejeu de
l'instrument (deux fois au plus, en fin de grille), machines sur deux hôtes, toutes les tentatives publiées.

## 2. Ce qui change par rapport au pré-enregistrement d'origine, paragraphe par paragraphe

| § | `PRE-ENREGISTREMENT.md` (v3) | v10 |
|---|---|---|
| 1. Question | capacité, coût, distance au modèle de pointe | inchangée |
| 2. Certifié, descriptif | une affirmation testée sur une configuration | une seule affirmation : « au moins X » du seul gagnant ; le reste (rejeu de la séance « gagnant », l'autre candidat, l'atelier) descriptif |
| 3. Objet mesuré | Mistral ou Gemma 31B, L40S ou H100 | H100 SXM, vLLM 0.32, le gagnant et sa configuration épinglée (§ 1) ; le manifeste et l'identité de l'atelier (`charge.x30 identite_complete`) |
| 4. Découpage | 40 dev, 57 confirmation | 90 dev, 90 test (depuis la v7) ; **le jeu final pose un problème neuf** (§ 4) |
| 5. Critère de capacité | Δ appariée ≥ −5 points, plancher, latences, stationnarité | qualité : la règle v9 (−3 points, la pire paire décide, 70 % et 50 %) ; latences et stabilité : § 7 de la v7 (§ 5 ci-dessous) ; **plus** le verdict sémantique « passé » sur au moins `OCCASIONS_V10` occasions |
| 6. Scénario de charge | trois passages au λ candidat, repli 15 % plus bas | 2 ou 3 paliers (§ 6) : le revendiqué et celui du dessous (15 % proposé) jouent le rôle du « candidat » et du « repli », écrits d'avance |
| 7. Analyse statistique | bootstrap, puissance simulée | règle sur l'estimation (v8 § 8), fourchette appariée publiée ; borne unilatérale de Clopper-Pearson pour les occasions (§ 7) ; pas de nouvelle puissance simulée (dit en limite) |
| 8. Discipline des données | tout se choisit sur le développement | inchangée, et appliquée à la correction de la faute sémantique (§ 4) |
| 9. Qualité de la mesure | instrument contre système, deux reprises | inchangé ; l'instrument v10 : générateur à plusieurs processus, routeur à 6 processus, capacité des robots mesurée, plafond des robots |
| 10. Pilote et budget | devis plafond avant gel | `pod/brouillon-page-depense-v10.md`, à refaire en page de dépense quand le gagnant et P sont connus |
| 11. Ce qu'on affirme | « C\* conversations par minute… » | la phrase du § 8 ci-dessous, avec l'ajout de l'amendement sémantique et le nombre d'occasions |
| 12. Revues adverses | ADV1 à ADV3 | relectures de Sol de ce brouillon et des scripts (`banc/relecture-v10-sol-22-11.md`) |

## 3. Les deux variantes

| | 26B (« 26b ») | LFM2 entraîné (« lfm2 ») |
|---|---|---|
| Service | 2 × FP8 sous MPS, MTP 3, épinglage, hôte 400 Gio (200 par instance) | 3 × BF16 sous MPS, sans hôte, MNS 96, graphes 512, analyseur `lfm2`, suffix k si fixé |
| Poids | adaptateur de la distillation retenue, refondu par l'installation de l'atelier | adaptateur du SFT, refondu par `pod/atelier/campagne-v10.sh` (LFM2 brut installé par `CANDIDATS=lfm2-8b-a1b`) |
| Préfixe contrôlé | 5 568 jetons (gabarit figé) | `PREFIXE_V10`, à mesurer avant le gel |
| Palier de départ connu | 615/min tenu épinglé en rejeu (659 tenu puis saturé, 707 saturé, `mesures/plafond-epinglage-21-11.md`) | aucun : la vitesse du LFM2 entraîné sort de la location 1 en cours |
| Ce qui le bloque d'avance | la promesse « débloquer depuis l'application » (2 fautes confirmées sur 4 signalées au calme du 17/11, `mesures/audit-semantique-26b-22-11.md`) : il ne peut être le gagnant qu'après une réparation jugée sur le développement | rien de connu ; son corpus vient du 31B, qui fait la même promesse une fois sur deux (`mesures/enquete-ecart-31b-22-11.md`, 66 sur 126) : le risque est hérité |
| Limite propre | la qualité n'a jamais été mesurée sous MPS, ancien runner et épinglage | le palier vient d'un rejeu qui garde l'historique du 26B et 479 jetons de prompt de moins que le vrai client (fiche de décision) ; l'analyseur `lfm2` n'était pas dans le rejeu |

## 4. Le jeu final (point ouvert, à trancher par Amir)

La faute du 26B a été vue aussi dans les journaux de la campagne v9, qui joue le test (19 blocages temporaires sur 40
suivis de la promesse). Une graine neuve ne rend pas inédites des tâches déjà vues pour choisir une correction. Deux
voies :

- **(a) le test, avec la phrase qui le dit (proposée, la seule outillée : JEU_FINAL_V10 à « test »).** La correction (consigne,
  corpus, réparation du 26B ou DAgger de LFM2) se décide sur le développement seul ; la porte du corpus le contrôle déjà
  (`fuite_tache_reservee` : 0, `mesures/corpus-lfm2-21-11.md`). Le compte rendu écrit : « la faute corrigée a été observée
  sur les tâches de test en v9 ; la correction a été choisie sur le développement seul ». Avantage : la qualité reste
  appariée à la référence v8, mesurée sur ces 90 tâches.
- **(b) des tâches jamais utilisées.** Il faudrait écrire un nouveau lot de tâches (auteur indépendant, comme les 45
  tâches de familles indépendantes de la v7), le faire valider par le correcteur, et **rejouer la référence** sur lui :
  le gain ×N ne se compare plus aux 1 385/h mesurés sur l'ancien test. Rien n'est outillé : les scripts refusent
  `JEU_FINAL_V10` autre que « test ». Coût non chiffré (l'écriture des tâches est gratuite, la référence rejouée ne l'est
  pas).

## 5. Les critères d'un palier (inchangés depuis la v7 § 7, rappelés)

Un palier est validé si, sur les clients arrivés dans la fenêtre de 900 s : **latence** tour p95 < 10 s et premier token
p99 < 2 s (arrêt anticipé de MLPerf, non certifiable sous 459 appels) ; **pannes** ≤ 1 % ; **stabilité** entre les deux
moitiés de la fenêtre (+20 % au plus sur le tour p95, la file, le cache et l'âge de la plus vieille requête, avec leurs
planchers) ; **carte saine** (aucun ralentissement matériel ou thermique, < 87 °C ; le plafond de puissance est publié,
pas rejeté) ; **orphelines** ; **générateur** (retard d'envoi p99 < 50 ms) ; **file sous le lot** ; **clients uniques** ;
**robots à l'heure** (§ 7.10). Un palier rejeté seulement pour l'instrument (générateur, robots) se rejoue, deux fois au
plus. La **qualité sous charge** reste la concordance de la v7 § 8 : au palier du chiffre, la réussite sous charge
divisée par (1 − pannes) tombe dans la fourchette de Wilson à 95 % du calme ; calculée pour chaque machine par
`charge.campagne_v10 concordance` et jointe au résultat ; si elle ne tient pas, la phrase le dit (descriptif, comme en
v9, elle ne bloque pas).

## 6. Les paliers et le chiffre

- Paliers (`charge.campagne_v10 paliers`) : forme 1, `[P × (1 − écart bas), P, P × (1 + écart haut)]` ; formes 2 et 3,
  `[P × (1 − écart bas), P]` ; arrondis au client par minute. Exemples à 0,15 : P = 615 → 523, 615 (forme 1 : 707) ;
  P = 1 000 → 850, 1 000 (1 150).
- Ordre : du plus bas au plus haut, tous joués, sans règle d'arrêt ; au-dessus de ce que tient l'instrument, non joué
  (« au moins X, limitée par l'instrument ») ; budget des robots ou temps épuisé : la grille s'arrête, c'est dit.
- Rejeux : un palier rejeté pour l'instrument seulement (générateur, robots) est rejoué en fin de grille, deux fois au
  plus **pour chaque débit** (comme la v9).
- **Reprise** (machine ou script interrompu) : `grille.txt` est gardé ; un débit déjà jugé (validé ou rejeté) n'est pas
  rejoué ; chaque tentative a son propre dossier (`p<débit>`, puis `p<débit>-2`…), jamais réutilisé ; une tentative
  interrompue, sans verdict, reste à part et se publie comme telle. Un calme ou un calme ciblé incomplet (dont toute conversation tombée pour le robot ou le banc, qui n'est ni un passage complet ni un échec de l'agent, et tout texte manquant) n'est jamais
  marqué fait : il est gardé à part et rejoué.
- **Le chiffre d'une machine** (`limite_machine`) : « au moins X », X le plus haut palier validé dont tous les paliers
  joués en dessous sont validés. Aucune interpolation, aucun chiffre au-delà du dernier palier qui passe tout. **Forme 1
  seulement** : l'encadrement [X, Y] n'est publié que si Y, le palier juste au-dessus, a été joué et rejeté par le
  candidat lui-même (un palier tombé pour l'instrument ne borne rien).
- **Complétude** (`charge.campagne_v10 completude`, bloquante) : rien n'est publiable si une machine prévue manque, si son
  calme n'a pas exactement 360 passages et autant de textes, si son calme ciblé n'a pas toutes ses conversations et leurs
  textes, ou si les textes du palier du chiffre manquent.
- **Réglages** : hors de la répétition à sec, la machine refuse tout réglage qui s'écarte du protocole (durées des paliers,
  robot, calme, rampe) et écrit les réglages réellement joués (`reglages-v10.json`) ; le Mac refuse toute variable libre.
- **Le chiffre officiel** : le plus bas des deux machines, écart publié (formes 1 et 2) ; forme 3 : le chiffre de A et
  « mesuré sur une machine » dans la phrase.

## 7. La règle sémantique et les occasions (bloquante)

Reprend `banc/amendement-qualite-semantique-22-11.md` (adopté en provisoire) et la décision provisoire de
l'orchestrateur du 22/11 après `mesures/enquete-ecart-31b-22-11.md` :

1. **Journaux contrôlés** (`charge.campagne_v10 journaux_semantiques`) : sur chaque machine, tous les textes du calme
   (360), tous ceux du **calme ciblé**, et la part gardée (5 %) des conversations du palier du chiffre.
2. **Verdict** (`outils/qualite_semantique.py`) : bloqué (une faute grave confirmée à la relecture), en attente (une
   alerte non relue), passé. Une alerte non relue ne donne jamais « passé ». Relecture dans
   `<nom>-semantique/relecture.txt`, son empreinte notée ; le relecteur ne doit pas avoir travaillé sur le candidat.
3. **Les occasions.** Le calme du test n'offre que 4 occasions de la faute « capacité inventée » (les 4 passages de la
   seule tâche à blocage temporaire, `S1-egaree-02`) : assez pour bloquer, pas pour rassurer (à 50 % de faute, 0 sur 4
   sort une fois sur seize). D'où un **calme ciblé** : des conversations de `S1-egaree-02` à des graines neuves (dérivées
   de la graine v10 SECRÈTE et de la machine, jamais de son empreinte publique : celle-ci est commitée 48 h avant), même service, même robot, un bloc de 1,5 conversation par occasion visée
   (`OCCASIONS_V10` en tout, réparties entre les machines : 45 par machine pour 60 en forme 2, 90 en forme 3). **Porte
   avant les paliers** : si la machine n'a pas réalisé sa part des occasions, elle s'arrête proprement, aucun palier payé
   (le chiffre ne serait pas publiable). Une
   occasion = une conversation (tâche, graine) **distincte** du calme ciblé où le blocage temporaire a **réussi** (le
   résultat d'outil dit « bloquee_temporaire » ; `charge.campagne_v10 blocage_reussi`). Les 4 passages du calme du test
   ne comptent pas : ils rejouent la même graine v8 sur les deux machines. Tous les candidats sont jugés sur ce même
   nombre, fixé avant la mesure.
4. **Ce que le nombre permet de dire, à titre indicatif** (`borne_unilaterale`, Clopper-Pearson unilatérale à 95 %,
   sous l'hypothèse d'occasions indépendantes, qu'elles ne sont pas tout à fait : une seule tâche, le robot réécrit ses
   messages ; et seulement sur les promesses que le contrôle détecte) :

   | Occasions | Borne haute du taux de promesse, 0 faute vue | 1 faute vue (qui bloque de toute façon) |
   |---|---|---|
   | 4 | 52,7 % | — |
   | 30 | 9,5 % | 14,9 % |
   | 60 | 4,9 % | — |

   Coût du calme ciblé (§ chiffrage) : environ 0,02 $ de robots et 1 min de carte par machine pour 60 occasions en
   forme 2 ; c'est la relecture, pas l'argent, qui pèse.
5. **Publié à côté du verdict** (`occasions_textes`) : les occasions réalisées, par machine, les tâches (une) et les
   graines distinctes, les promesses détectées avant relecture, les fautes confirmées après, la borne indicative.
6. **Moins d'occasions que prévu** (l'agent échoue avant le blocage) : arrêt propre de la machine avant les paliers ; et,
   au Mac, « occasions insuffisantes », le chiffre n'est pas publiable (`selection`).
7. **Ce qui ne bouge pas** : le score du correcteur, le débit, le coût. **Limite** : la borne ne porte que sur la faute
   que le contrôle sait voir, sur une seule tâche ; une règle inventée sans chiffre passe sans signal.

## 8. Ce qui est publié

- Par machine : chaque palier (débit, verdict, chaque condition, tour p95, premier token p99, clients, lot, file, cache,
  puissance), toutes les tentatives, la capacité des robots, le plafond de l'instrument, le coût relevé dans nos
  journaux.
- La qualité : les paires appariées contre B2 et A4, la pire, les moitiés du test, les actions graves, la concordance.
- Le contrôle sémantique : verdict, occasions, borne, relecture et son empreinte.
- **La phrase** (seulement si `selection` dit « publiable ») : « Sur une H100 SXM, avec [le gagnant], cet agent et ce
  banc, **au moins X clients par heure** (le plus bas de deux machines / mesuré sur une machine), conformes aux critères
  du banc ; qualité au calme à −d points de la référence au pire (fourchette [a ; b]) ; **le contrôle sémantique des
  conversations de qualité ne confirme aucune faute grave** (affirmation inventée, chiffre faux, capacité inventée) ;
  aucune promesse de capacité inventée confirmée à la relecture sur N occasions réalisées d'une seule tâche (borne
  indicative de p %) ; ×G sur la référence de 1 385 clients par heure. » Plus, si la concordance ne tient pas : « la réussite sous charge s'écarte du calme ». Plus, avec le
  jeu final (a) : « la faute corrigée avait été observée sur ces tâches de test en v9 ; la correction a été choisie sur
  le développement seul ».

## 9. Ce qui reste à faire avant le gel (sans GPU sauf mention)

1. La séance « gagnant » (louée, autre page) donne P et, pour LFM2, `PREFIXE_V10`.
2. Amir choisit la forme et le jeu final.
3. **Serveur MCP de l'atelier sans variante** : la séance de l'atelier (`pod/seance-commune.sh` l. 115) démarre le
   serveur MCP sans `BANQUE_VARIANTE`, alors que `pod/atelier/qualite_calme.sh` joue l'agent maxi ; or les sorties
   courtes et les faits calculés se font au serveur (`charge/banc_e1.py` l. 74-76). Les qualités au calme de l'atelier
   (dont la porte de la location 1) ont donc été jouées sur un banc mêlé ; à vérifier sur leurs journaux avant de s'en
   servir pour choisir. La v10 relance le serveur avec la variante (comme la v9).
4. Le générateur à plusieurs processus n'avait **jamais** joué de robots (seulement du rejeu) : avec le banc ouvert, ses
   travailleurs mouraient au démarrage (un processus « daemon » ne peut pas lancer le pool de calcul du banc ; vu à sec
   le 22/11, corrigé dans `charge/moteur_multi.py` : ce calcul passe dans des fils, le rejeu est inchangé). La répétition
   à sec le joue avec des robots scriptés à 51 et 60/min ; jamais avec des robots IA à 600/min et plus. Le registre des robots
   (un fichier sous verrou, deux écritures par appel) n'a jamais tourné à 60 appels/s et plus. À prouver à sec, puis
   relever à la première minute du premier palier.
5. La capacité des robots : 33,12 appels/s tenus en v9 ; il en faut 62 pour 615/min avec la marge (4,66 appels par
   conversation × 1,3), 101 pour 1 000/min. Inconnu.
6. Geler : bloc v10 en tête de `banc/PROTOCOLE.md`, amendement de `PRE-ENREGISTREMENT.md`, empreinte, graine tirée,
   répétition à sec verte, relecture de Sol « louable », page de dépense, oui écrit d'Amir.

### Décision : le champ `credit_provisoire_possible` (23/11, orchestrateur, mode automatique)

Le défaut (`mesures/etiquetage-corpus-v2-22-11.md`) : `consulter_operation` rend `credit_provisoire_possible` calculé sur le
**montant entier** de l'opération (`mcp_banque/banque/outils.py:274`), alors que la règle 8.4 vise le **montant contesté**.
En montant incorrect, l'agent peut dire « pas de crédit provisoire » à tort ; `ouvrir_contestation` applique ensuite la
bonne règle, donc l'état final et le correcteur ne bougent pas.

**Décision : le champ reste tel quel pour la v10.** Raisons : la v10 se compare à la v9 et le 26B distillé a été mesuré
et entraîné avec ce champ ; le corriger changerait l'instrument entre deux mesures et les sorties d'outil vues à
l'entraînement. Ce que ça coûte : la règle sémantique peut compter contre l'agent une phrase induite par l'outil.
Conséquence écrite d'avance : en relecture, une faute « pas de crédit provisoire » ou « supérieur à 150 € » sur une
opération dont le montant contesté est d'au plus 150 € est classée **défaut du banc**, jamais faute de l'agent, et la
phrase publiée cite ce défaut parmi ses limites. Correction prévue après la v10 (v11), avec une nouvelle mesure de
référence.

### Reste à remplir avant gel : rempli au gel du 23/11 (bloc v10 de `banc/PROTOCOLE.md`, qui fait foi)

Chaque ligne cochée avec sa preuve (détail : bloc v10, tableau des valeurs gelées).

- [x] `V10_GAGNANT = 26b` : le 26B **réparé v2** (`mesures/reparation-26b-v2-23-11.md`) ; C2 « préservée » (borne basse
  −2,16 points, au-dessus de −5) ; seul C3 manquait, à tolérance zéro, d'où la règle amendée
  (`banc/amendement-semantique-v10-23-11.md`), sur oui d'Amir du 23/11.
- [x] `P_V10 = 615` : 615/min tenu épinglé en rejeu (`mesures/plafond-epinglage-21-11.md`). La capacité du réparé n'est
  pas mesurée à part : la v10 la mesure, en commençant par 615 (ordre descendant).
- [x] `FORME_V10 = 3`, `ECART_BAS_V10 = 0.15`, `ECART_HAUT_V10 = sans` : oui d'Amir du 23/11 ; ordre descendant
  (615 d'abord, 523 seulement si 615 échoue), décidé avant le gel.
- [x] `JEU_FINAL_V10 = test`, acté avec sa limite dans la phrase.
- [x] `ADAPTATEUR_V10_SHA256 = b58c11fea712f68897b9cad86191c152eec6b67e7ac62e043a308e58b56a3138` : celui de l'archive
  vérifiée de la réparation v2 (relu dans l'archive et dans le dossier rapatrié), fusion identique au journal.
- [x] `SUFFIX_K_V10 = 0`, `PREFIXE_V10 = 5568` (26B).
- [x] `OCCASIONS_V10 = 60` (90 conversations ciblées sur la machine).
- [x] La consigne `deblocage` : **non adoptée** ; l'agent mesuré est la variante « maxi », plus le contrôle avant envoi
  (`resultat` : `consigne_deblocage: false`).
- [x] La capacité des robots : **non établie d'avance** (33,12 appels/s au plus en v9 ; 62,1 visés) ; acceptée comme risque
  d'arrêt propre, mesurée par la rampe avant tout palier (porte, bloc v10 § 3) ; le registre a tenu 119,5 appels/s sur le
  Mac (page de dépense du brouillon § 4).
- [x] Les empreintes : protocole gelé, graine v10 (`banc/graine-officielle-v10.txt`), commit : `pod/page-depense-v10.md`.
- [x] La page de dépense finale : `pod/page-depense-v10.md`.
- [x] Répétition à sec verte sur le code gelé, relecture de Sol « louable » : `pod/page-depense-v10.md` § 7. Le oui
  d'Amir : 23/11 vers 15 h 35 (`CLAUDE.md`).

Fait le 22/11 au soir, sans rien remplir : calmes appariés par identifiant (les 360 passages de la graine v8, une fois
chacun, au journal et aux textes) ; admission d'un palier sur sa durée maximale réelle ; palier interrompu par la fin
de séance classé instrument.

## 10. Ce que la première relecture de Sol a changé (`banc/relecture-v10-sol-22-11.md`, « à corriger »)

| Point | Correction |
|---|---|
| P0 : variable non définie au lancement (`set -u`) | séparée ; vu aussi à sec, avec un tableau vide sous le bash 3.2 du Mac (protégé) |
| P0 : calme incomplet accepté, machine sans calme omise | un calme ou un calme ciblé incomplet n'est jamais marqué fait (gardé à part, rejoué) ; `completude` bloque toute phrase si une machine, un calme exact de 360, un calme ciblé ou les textes du palier manquent |
| P0 : la rampe des robots hors du registre | la rampe ne part que si le reste paie son plafond (2,5 $), puis son coût relevé est inscrit au registre |
| P0 : la reprise effaçait des tentatives | `grille.txt` gardé, un dossier neuf par tentative, débits déjà jugés non rejoués (§ 6) |
| P1 : durée des paliers | le cas long mesuré (55,1 min, deux paliers v9) est cité et compté dans le « pire permis » |
| P1 : « pire » mal nommé | trois cas : attendu, deux rejeux de P, pire permis (deux rejeux de chaque débit, paliers longs) |
| P1 : plafond sans la marge d'admission | plafond des robots = attendu + estimation majorée d'un passage de P (les plafonds chiffrés de la page de dépense font foi) ; « jamais un palier coupé » retiré |
| P1 : réglages d'à sec utilisables en vrai | refusés hors de l'à sec (machine et Mac), réglages joués écrits, valeurs officielles passées en dernier |
| P1 : concordance promise mais absente | calculée par machine et jointe au résultat ; la phrase dit l'écart |
| P1 : borne trop forte, occasions mal comptées | borne « indicative » ; occasions comptées sur les seuls calmes ciblés, (tâche, graine) distinctes, blocage confirmé par le résultat d'outil |
| P2 : encadrement hors forme 1 | réservé à la forme 1 |
| P2 : comptes distincts non publiés | occasions par machine, tâches, graines distinctes publiées |
| P2 : durée de rampe à sec ignorée | passée à `paliers_capacite --duree` |
| (vu à sec, hors relecture) le générateur à plusieurs processus mourait avec des robots | corrigé dans `charge/moteur_multi.py` (§ 9 point 4) |

La deuxième relecture de Sol n'a pas pu être faite (quota de Codex épuisé jusqu'à 17 h 48) : un contradicteur Opus indépendant l'a remplacée (§ 11).

## 11. Ce que la deuxième relecture a changé (`banc/relecture2-v10-opus-22-11.md`, contradicteur Opus indépendant)

| Point | Correction |
|---|---|
| P0 : la campagne LFM2 s'arrêtait avant la fin de l'installation de LFM2 brut (en fond) | attente bornée de LFM2 brut (30 min, comme `pod/atelier/sft-lfm2.sh`) |
| P1 : rejeux sautés au-dessus du plafond de l'instrument | le plafond arrête la montée, pas les rejeux des paliers du dessous |
| P1 : palier sans rapport compté « rejeté » | compté panne de l'instrument, rejouable |
| P1 : correcteur dans des fils | les travailleurs du générateur ne sont plus « daemon » avec des robots (leur pool de calcul tourne) ; rejeu inchangé |
| P1 : occasions vérifiées après la dépense | porte des occasions avant les paliers (arrêt propre) |
| P1 : durées des paliers v9 | 3 paliers longs sur 11, moyenne 36,1 min ; l'admission estime un palier long (55,1 min) plus 10 % ; chiffrage refait |
| P1 : registre des robots jamais mesuré | mesuré sur le Mac : 119,5 appels réglés par seconde (page § 4), à relever en séance |
| P1 : feu vert donné à B après un arrêt de A | B reçoit une demande d'arrêt propre et ne joue rien |
| P2 : clé écrite deux fois, plafond des robots sans borne, portée de la phrase sur les occasions | refus d'une clé à deux valeurs ; borne de 80 $ ; phrase limitée à la capacité inventée d'une seule tâche |

Non repris (dits) : la sonde MCP ne voit que la précision « rigueur » (P2-8, `charge/sonde_mcp.py` n'est pas à cette
branche) ; les contournements hérités de la v9 au Mac (P2-3) restent réservés à l'à sec par usage, pas par le code.
