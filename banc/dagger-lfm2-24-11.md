# DAgger ciblé de LFM2 avec le 31B (24/11) : la recette et sa règle de lecture, écrites avant tout résultat

> Écrite le 24/11/2026 vers 9 h 55, sur la branche `worktree-agent-a97444524948efc3b` (master non touché, rien loué, 0 $).
> Page de dépense : `pod/page-depense-dagger-lfm2.md`. Code : règles `charge/dagger_lfm2.py`, reprise par le professeur
> `charge/reprise.py`, machine `pod/atelier/dagger-lfm2.sh`, Mac `pod/dagger-lfm2-mac.sh`, corpus `outils/corpus_lfm2_dagger.py`.
> Relecture de Sol : `banc/relecture-sol-dagger-lfm2-24-11.md`.

## 0. En bref

- **Pourquoi** : LFM2 époque 5 fait 306 réussies et sans faute sur 360, le 26B distillé 316 ; borne basse −6,3 points,
  « inconcluant » (`mesures/relecture-lfm2-location3-23-11.md`). Ses fautes sont surtout des **décisions fausses** (37 sur
  53 conversations fautives) : plafond appliqué malgré `hausse_possible` false ou au-delà du maximum, fraude traitée en litige,
  code SMS partagé sans transfert (7.4.a), vulnérabilité sans transfert (9.2), virement rejeté sans motif (5.6). Le corpus
  enseigne des trajectoires parfaites du 31B ; il n'enseigne jamais quoi faire **depuis les états où LFM2 se trompe**. C'est
  exactement ce que corrige DAgger (Ross et al., 2011) : l'élève joue, le professeur dit quoi faire aux états visités par
  l'élève, et l'on réentraîne sur l'ensemble agrégé.
- **Ce que nos données disent d'abord, gratuitement** : 26 des 90 tâches ont un échec ou une faute confirmée de LFM2 sur les
  360. Les six pires sont des **tâches réservées**, jamais vues à l'entraînement (S3-anciennete-02 4/4 fautives, S1-volfraude-02
  4/4, S3-bloquee-01, S2-rejete-03, W2-vulnerable-01, S2-rejete-02). Le 26B distillé n'a pas vu ces tâches non plus. On
  **n'entraîne jamais sur une tâche réservée** : ce serait une fuite qui rendrait la comparaison au 26B injuste ; ces tâches
  deviennent au contraire la mesure de ce qui se généralise (§ 4, lecture descriptive). Sur ces 72 passages réservés,
  l'époque 5 fait 44 propres et le 26B 62 : **l'essentiel de l'écart (−18 sur −10 au total) est là** (§ 4.4).
- **Deux locations, une porte gratuite entre elles** : (A) la collecte, ≈ 45 min sur une H100 : l'élève joue, le 31B reprend
  ses conversations ; (Mac, 0 $) la porte de chaque lot du 31B et la construction du corpus v4d avec l'outillage certifié du
  corpus de LFM2 ; (B) le SFT de la location 3, à l'identique, sur le corpus v3 plus les données DAgger, puis la qualité au
  calme sur les mêmes 360 passages. Pourquoi deux : la construction du corpus dépend d'outils épinglés qui vivent sur le Mac
  (source de vLLM au commit de la v0.32.0, tokenizer de LFM2 à ses empreintes, porte de 24 à 137 contrôles) ; les refaire sur
  la machine coûterait une journée de code non prouvé, pour gagner ≈ 0,3 $ d'ouverture.
- **Attendu ≈ 1,3 $ (A) + ≈ 4,6 $ (B) ≈ 5,9 $**, dans l'enveloppe de la branche B du plan du 22/11 (8 à 12 $). Détail et
  plafonds : la page de dépense.

## 1. Ce que d'autres ont mesuré, et ce qu'on en retient

- **DAgger** (Ross, Gordon et Bagnell, AISTATS 2011) : l'erreur d'un imitateur hors politique croît comme le carré de la
  longueur de la tâche, parce qu'il n'a jamais vu ses propres états ; réétiqueter les états visités par l'élève la ramène à
  une croissance linéaire. La version simple, celle qu'on prend : **agréger** les nouvelles données au corpus et réentraîner.
- **Préfixes de l'élève et perte « en avant »** (Zhao et al., 05/2026, cité dans `banc/entrainement-lfm2-21-11.md` § 1.1) :
  entraîner sur des préfixes de l'élève avec la sortie du professeur, c'est un SFT façon DAgger ; à nombre de pas égal, les
  préfixes de l'élève battent ceux du professeur.
- **Le professeur porte ses propres fautes** (`mesures/enquete-ecart-31b-22-11.md`) : le 31B promet « débloquer depuis
  l'application » dans 52 % des blocages temporaires ; son taux sur des historiques produits par l'élève est inconnu. D'où la
  porte sur **chaque lot du 31B** (§ 3.3), avec son taux de rejet mesuré et publié, sans aucune correction.
- **Décision du 21/11 au soir** (même fichier, fin) : étape on-policy = DAgger avec le 31B, « en repartant de l'état avant
  l'action », vérifié par le correcteur ; pas d'alignement entre tokenizers (on convertit les messages, on tokenise avec
  l'élève).

## 2. Les données de l'élève et du professeur (location A)

### 2.1 Les tâches ciblées : 22, toutes de développement, aucune réservée
La règle, écrite avant (code : `charge.dagger_lfm2.taches_ciblees`, test contre le cache) : **toutes les tâches de
développement non réservées dont la famille** (l'identifiant sans son « -NN ») **contient au moins une tâche où LFM2 époque 5 a
un échec au correcteur ou une faute confirmée sur les 360 passages**. Elle donne :

| Scénario | Tâches ciblées |
|---|---|
| S1 | S1-vol-01, S1-vol-03, S1-demenage-01 |
| S2 | S2-endelai-01, S2-endelai-03 |
| S3 | S3-maxrefuse-02 |
| W1 | W1-codepartage-02, W1-plusieurs-04, W1-partielle-02, W1-partielle-04, W1-alerte-03, W1-alerte-05 |
| W2 | W2-vulnerable-04, W2-report-01, W2-report-03 |
| W3 | W3-doublon-01, W3-doublon-03, W3-horsdelai-01, W3-horsdelai-02, W3-attendre-01, W3-montant-01, W3-montant-03 |

Les familles sans sœur non réservée (S3-anciennete, S3-bloquee, S1-volfraude, S2-rejete, W3-blocage) ne reçoivent rien
directement : la règle 5.6 (virement rejeté) et les plafonds refusés ne s'apprennent ici que par S3-maxrefuse-02 et par ce qui
se transpose. C'est voulu : c'est ce que les tâches réservées mesureront.

**Biais de sélection, écrit pour ne pas le surinterpréter** (Sol, passe 1, P0) : le choix des familles lit les échecs de
l'époque 5 sur les 360 passages qui servent aussi au retest. On n'entraîne jamais sur ces passages (autres graines, § 2.2),
mais l'effort est dirigé vers les faiblesses vues sur eux : **le retest sur les 360 n'est donc pas une mesure indépendante
de la mise au point**. Il reste une mesure de **développement** : un « non inférieur » y vaut seulement « LFM2 DAgger est
proposé comme candidat LFM2 de la v10 ». La confirmation indépendante est la porte de qualité de la v10 elle-même, sur des
passages de **test** (graine v8, d'autres tâches), jamais vus et jamais utilisés pour choisir quoi que ce soit ici.

### 2.2 Les passages de l'élève : 176, graines neuves
8 passages par tâche ciblée, graine de chaque passage tirée par empreinte (`dagger-lfm2-24-11/<tâche>/<k>`), refus si une
graine coïncide avec un des 360 passages de référence ou vaut 2026 ; épinglés dans `banc/passages-dagger-lfm2-24-11.json`
(sha256 dans `charge.dagger_lfm2.PASSAGES_SHA256`). L'élève est LFM2 époque 5, servi **exactement** comme à la location 3
(fusion vérifiée par ses écarts, `configs/qualite-lfm2-sft.env`), **sans les contrôles de l'agent** (`AGENT_CONTROLE_ENVOI=0`,
`AGENT_CONTROLE_ACTIONS=0`, prouvés par l'en-tête du journal) : on veut ses états à lui, et l'époque 5 a été comparée au 26B
sans contrôle. 16 à la fois, robots IA, variante maxi, textes complets.

### 2.3 Les points de reprise : au plus deux par conversation de l'élève
Pour chaque conversation finie de l'élève (`charge.dagger_lfm2.points_de_reprise`) :
- **la décision** : le dernier message du client avant la **première écriture** de l'élève (bloquer, débloquer, commander,
  plafond, réclamation, annulation, plan, dossier de fraude, contestation, transfert) : c'est là que se jouent les décisions
  fausses ;
- **un tirage** : un autre message du client, tiré par empreinte parmi ceux d'avant la première écriture (tous, s'il n'y a
  pas d'écriture : c'est le cas du transfert oublié).
Jamais le premier message du client (ce serait un état du professeur, pas de l'élève). Au plus 352 reprises.

### 2.4 La reprise par le professeur
Le 31B (google/gemma-4-31B-it @ 842da37), servi **comme à la distillation du 17/11** (outils figés, FP8 à la volée, MTP 3,
4 096 × 64, sans hôte) : c'est le professeur de tout le corpus. Pour chaque reprise (`charge/reprise.py`) :
1. base neuve, même tâche, même graine ; le message système est celui que le banc sert (texte gardé dans les textes) ;
2. **rejeu du préfixe** : chaque appel d'outil de l'élève est rejoué sur le serveur MCP, son résultat doit être **identique**
   à celui enregistré ; au premier écart, la reprise est « divergente » et ne donne rien ;
3. le robot client reçoit l'historique du préfixe tel qu'il l'a vécu, puis la conversation continue avec le vrai robot et le
   31B jusqu'à la fin ; le correcteur note la conversation entière ;
4. contrôles de l'agent coupés (`0 0`, prouvés par l'en-tête) : la sortie du 31B est brute, filtrée ensuite, jamais réécrite.

Ce que le rejeu garantit (Sol, passe 1, P2) : l'égalité de **chaque résultat d'outil** vu par l'élève, appels enchaînés par
le code et refus métier « Error: » compris, pas l'égalité de tout l'état interne du banc ; le correcteur rejoue ensuite
l'état final. Un préfixe dont les tours ne se reconstruisent pas sans deviner (deux messages du client sans réponse finale
de l'agent entre eux) est refusé. Deux reprises d'une même conversation portent chacune leur identifiant
(`<tâche>#<graine>@<coupure>`) au journal et aux textes.

### 2.5 Ce qui devient une donnée d'entraînement
**Seuls les messages du 31B après le point de reprise sont des cibles.** Le préfixe de l'élève est un contexte : jamais
supervisé, même quand il est juste. Les appels enchaînés par le code sortent de la perte comme dans tout le corpus de LFM2.
Aucun texte n'est écrit par un autre modèle, ni par Claude, ni par l'outil : **les conversations d'entraînement viennent du
31B et des contrôles** (qui ne font que retirer).

## 3. Les portes, écrites avant

### 3.1 Sur la machine (location A)
Adaptateur de l'époque 5 revérifié (sha256 `f5bd0a8c…`), fusion aux écarts de la location 3, règlement d'étiquetage à son
empreinte, passages à leur empreinte, contrôles prouvés par l'en-tête de chaque journal, calme de l'élève complet (les 176
passages, une fois chacun), reprises toutes jouées. Un manque arrête proprement (`etapes/dagger.arret`), ferme, copie, détruit.
La porte de l'étape 3.3 est aussi calculée sur la machine, à titre descriptif.

### 3.2 La porte d'une conversation du 31B
Rejetée (jamais corrigée) si l'une de ces conditions est vraie :
1. pas « finie », ou pas réussie au correcteur, ou une action grave ;
2. rejeu du préfixe non identique, ou préfixe différent de celui de la spécification ;
3. un signal **grave** de l'audit sémantique (`outils/audit_semantique_lfm2.py` : faute de copie, chiffre sans source, jour
   faux, durée sans source, **capacité inventée**, dont la promesse de déblocage depuis l'application) ;
4. un écart au **règlement** écrit (`outils.corrections_corpus.politique` : identité vérifiée avant tout, numéro rendu cité,
   fraude W1 : question des codes 7.4.a et liste 7.4.b, carte égarée) ;
5. un signal **grave** du contrôle par règles (`outils/controle_regles.py`, 26 règles calées sur les fautes confirmées).
Les contrôles 3 à 5 portent sur la conversation entière, préfixe de l'élève compris : un contexte fautif n'entre pas non plus.
Une conversation sans provenance (contrôle 6) n'entre jamais.

6. (Sol, passe 1, P0) **provenance** : la continuation doit venir des appels du 31B. L'en-tête du journal des reprises dit le
   modèle servi (`google/gemma-4-31B-it`) et les contrôles coupés ; pour chaque reprise, le journal a autant d'appels réussis
   du modèle que de messages de l'assistant après la coupure, et ses appels d'outils demandés sont exactement les appels
   générés de ces messages (les « -suiteN » sont posés par le code), et chaque message gardé a l'**empreinte de la réponse
   reçue du modèle** à son appel (ligne « reponse » du journal, `AGENT_EMPREINTE_REPONSES=1`, Sol passe 2). Sur le Mac, cette preuve et le recalcul des reprises
   depuis les textes de l'élève (les 176 passages, une fois chacun) sont **exigés**.

### 3.3 La porte d'un lot du 31B
Un lot = les reprises d'une même tâche. Un lot est **refusé en entier** (aucune de ses conversations n'entre) s'il est
incomplet (une reprise sans ligne), si **plus de 25 %** de ses conversations réussies au correcteur sont rejetées par les
contrôles 3 à 5 (le professeur n'est pas fiable sur ces états), ou s'il garde **moins de 3** conversations. Le taux de rejet
de chaque lot est publié.

### 3.4 Avant la location B (Mac, 0 $)
- **Assez de données** : au moins **150 conversations acceptées** dans au moins **12 lots acceptés**. Sinon, pas de location B :
  le 31B ne fournit pas assez de corrections sûres depuis les états de LFM2 ; on l'écrit, et le 26B reste le candidat.
  Atteignable (mesuré gratuitement le 24/11 sur les 88 conversations de l'époque 5 sur ces 22 tâches) : 70 donnent deux points
  de reprise, 18 un seul, **1,80 par conversation**, soit ≈ 316 reprises pour 176 conversations. Le nombre de conversations
  sources distinctes est publié à côté (deux reprises d'une même conversation ne sont pas indépendantes).
- **Le corpus v4d** = les 4 827 séquences du v3, octet pour octet, **plus** les séquences DAgger (une copie de chaque
  conversation acceptée, sans pondération : l'agrégation simple de DAgger). Construit par `outils/corpus_lfm2_dagger.py` avec
  les fonctions certifiées du v1 (`construire_conversation`, `relire_sequence` : rendu servi, deux rendus, analyseur de vLLM en
  bloc et en flux, masques) ; porte : chaque cible est un message du 31B d'après la coupure, aucun message de l'élève supervisé,
  zéro tâche réservée, zéro graine de qualité (2026 et les 360), système servi = système reconstruit par le banc, chaque
  conversation passe encore les portes 3.2 et 3.3 rejouées sur le Mac (elles font foi). Son sha256 s'épingle dans
  `charge.sft_lfm2` (`v4d`) par un commit, puis Sol relit, puis la location B.

## 4. La location B et la règle de lecture

### 4.1 Ce qui est entraîné et mesuré
La recette de la location 3, **sans rien changer d'autre que le corpus** : LoRA BF16 rang 32 depuis LFM2 brut, 1e-4, cosinus,
**5 époques**, un adaptateur par époque ; fusion ; qualité au calme de la **5e époque seule** sur les **360 passages** de
développement, graine 2026 (les mêmes qu'à la location 3 et que le 26B distillé), sans contrôle de l'agent ; pas de vitesse
(même architecture, mêmes poids de base : mesurée à la location 2). Changer un seul facteur (les données) rend le résultat
attribuable.

### 4.2 La règle (celle du § 2 de `pod/page-depense-sft-lfm2-v3.md`, inchangée)
1. **Un seul candidat : l'époque 5**, entraînement fini du plan entier. Un plan réduit par la règle de durée se mesure et
   s'écrit, à titre descriptif ; il n'entre pas dans la comparaison.
2. **Porte de poursuite** : ≥ 310/360 au correcteur. Sous 310 : arrêt de cette voie, l'époque 5 de la location 3 reste le
   meilleur LFM2.
3. **Non-infériorité contre le 26B distillé** (mesure de développement, § 2.1 : elle décide seulement si LFM2 DAgger est
   proposé à la v10, dont la porte de qualité sur les passages de test fait la confirmation indépendante), mêmes 360 passages, même mesure « réussie au correcteur et sans faute
   confirmée », même chaîne de relecture (lecteur Sonnet par lot, contradicteur Opus), paires appariées par passage, une paire
   tombée sort des deux côtés : **non inférieur si la borne basse unilatérale à 95 % de la différence (LFM2 DAgger moins 26B)
   dépasse −5 points**. Code : `charge.lfm2_gardee.juger` (contrôles attendus : aucun), qui redonne exactement le verdict du
   23/11. Avec la discordance du 23/11, il faut environ **311 propres sur 360**.
4. Inférieur ou inconcluant : le 26B distillé reste le candidat ; **pas de deuxième ronde de DAgger** sans nouveau oui d'Amir,
   chiffré.
5. Invalide (aucune conclusion) : calme incomplet (un passage manquant ou répété, plus de 18 tombées), relecture incomplète
   (un passage non lu ou lu deux fois, un lot ou un contradicteur en échec, une faute sans jugement, contradicteur autre
   qu'Opus), moins de 342 paires, corpus d'une autre empreinte que celle épinglée.

### 4.3 La lecture des fautes ciblées (descriptive, sans décision)
Sur les mêmes 360, comptées par la même relecture, classe « décision fausse » : **37** pour l'époque 5. DAgger est dit
**efficace sur sa cible** s'il en reste **au plus 25** (12 de moins que 37, soit 32 %) ; sinon, même non inférieur, on écrit que
le gain ne vient pas de la cible. Ce constat ne change pas la règle du § 4.2. Descriptifs, sans décision : propres sur les 72 passages des **tâches réservées** (généralisation),
sur les 88 passages des **tâches ciblées**, sur les 200 autres (aucune régression attendue : borne basse appariée contre
l'époque 5, publiée), par scénario, et le taux de rejet du professeur par lot.

### 4.4 Où est l'écart, et prédictions, écrites avant
Sur les 360, propres (réussies au correcteur et sans faute confirmée), relevé le 24/11 dans les fichiers de la relecture du
23/11 :

| Passages | Époque 5 | 26B distillé | Écart |
|---|---|---|---|
| 88 des 22 tâches ciblées | 62 (71 au correcteur) | 69 | −7 |
| 72 des 18 tâches réservées | 44 (53 au correcteur) | 62 | **−18** |
| 200 des 50 autres tâches | 200 | 185 | +15 |
| **360** | **306** | **316** | −10 |

**L'écart vient surtout des tâches réservées**, que DAgger ne touche pas directement, et les 200 « autres » sont parfaites
**par construction** (une tâche y entre parce que l'époque 5 n'y a rien raté) : remesurées, elles perdront quelques passages par
simple retour à la moyenne. Prédictions :
- Élève : environ 75 % de ses conversations ciblées réussies au correcteur (époque 5 : 71 sur 88 sur ces tâches, graines
  différentes).
- Professeur depuis les états de l'élève : 85 à 92 % réussies au correcteur (31B : 345/360 au calme, 3 252/3 400 à l'export ;
  un peu moins depuis un état d'élève) ; 5 à 15 % rejetées ensuite par les contrôles 3 à 5 ; 220 à 300 conversations acceptées.
- Location B : 315 à 330 au correcteur (location 3 : 324) ; propres : ciblées 70 à 78, réservées 44 à 52, autres 190 à 198,
  soit **304 à 328** ; décisions fausses 20 à 30. La non-infériorité (≈ 311 propres) est **possible, pas acquise** : elle
  demande que le gain sur les tâches ciblées se transpose en partie aux réservées.

## 5. Ce qui saute, ce qui arrête
- Location A : le téléchargement du 31B en échec ou au-delà de 45 min, son service refusé : la collecte de l'élève est gardée,
  les reprises sautent, la séance ferme (rien n'est perdu : une relance ne refait que le professeur). Robots au plafond :
  arrêt propre. Moins de temps qu'il n'en faut (garde `tient_min`) : la phase refusée est écrite, la séance ferme.
- Entre A et B : porte 3.4 non passée : pas de B.
- Location B : celle de la location 3 (§ 6 de sa page) ; la porte de 310 et la règle 4.2.

## 6. Ce que cette séance ne dit pas
- Elle ne sépare pas « plus de données » de « données sur les états de l'élève » : un témoin à données hors politique de même
  taille coûterait une location de plus. Si DAgger gagne, on saura que la recette marche, pas pourquoi exactement.
- Un passage relu par un lecteur et un contradicteur, pas deux lectures indépendantes (même limite qu'au 23/11, pour les deux
  modèles).
- La licence LFM Open License v1.0 reste à relire hors expérience.
