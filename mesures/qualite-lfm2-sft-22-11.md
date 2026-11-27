# Qualité de LFM2 après SFT : les 88 échecs classés, comparés au 26B distillé (22/11/2026)

> Sans GPU, rien loué, 0 $. Source : la qualité au calme de la relance de la location 1
> (`~/.cache/agent-sous-charge/seances/sft-lfm2-20261122-0650.finale/seance/atelier/qualite/9d9ba3100e456f54/textes.jsonl`,
> 272/360, 357 finies). Repère apparié : le 26B distillé au calme du 17/11 (340/360,
> `seances/distillation-26b-20261117-0057/m2-g26-distille/qualite/textes.jsonl`), **mêmes 360 conversations** (mêmes
> tâches, mêmes graines ; les robots clients, eux-mêmes des modèles, peuvent diverger).
> Outil : `outils/analyse_echecs_lfm2.py` (test `charge/tests/test_analyse_echecs_lfm2.py`, 20 verts). Sortie détaillée,
> une ligne par échec : `mesures/qualite-lfm2-sft-22-11-echecs.json`. Contrôle sémantique :
> `mesures/qualite-semantique/sft-lfm2-22-11/` (relu à la main, § 4). Contradicteur : Codex sans quota avant 17 h 48,
> relecture par un sous-agent Opus indépendant (`banc/relecture-qualite-lfm2-opus-22-11.md`, « tient après
> corrections », ses 5 bloquants repris ici).

## En bref

- **La cause dominante est la décision bancaire, pas le format.** 3 échecs sur 88 seulement sont des appels d'outil mal
  formés. Les 85 autres sont des conversations finies où LFM2 choisit mal : il agit quand la règle dit d'attendre,
  transfère quand il doit agir, se trompe d'argument, ou abandonne après un appel refusé par l'outil.
- **Les échecs se concentrent sur des tâches** : 16 tâches sur 90, ratées 3 ou 4 fois sur 4, portent 55 des 88 échecs
  (11 vues à l'entraînement, 5 réservées).
- **Le corpus n'en explique qu'une partie, mal séparable de la difficulté.** 29 échecs sur les 18 tâches réservées,
  jamais vues (40 %, contre 7 % pour le 26B) ; 56 sur des tâches vues au moins 20 fois (20 %, contre 5 %), avec un net
  gradient : 43 % sur les tâches vues 20 à 35 fois, 16 % à partir de 36 ; mais ces tâches minces sont aussi les plus dures
  (le 26B y rate aussi plus : 16 % contre 3 %).
- **Le corpus v2 ne peut pas suffire** : ses 5 tâches changées portent 9 échecs (0 sur `S1-egaree-01`, 3 sur
  `W1-plusieurs-04`) ; même tous réparés, 281/360.
- **Faits inventés** : 12 conversations à chiffre, délai ou capacité inventés, toutes confirmées à la relecture (dont 5
  comptées réussies par le correcteur) ; des identifiants inventés dans les appels (« OP-12345 », « CB-1038 ») ; 7 actions
  graves au correcteur (6 remboursements indus, 1 carte bloquée à tort), 0 chez le 26B.
- **Recommandation** : une location d'environ **3,7 $** (4,2 $ si l'ouverture télécharge encore le 26B) : qualité de
  LFM2 brut (l'origine de la courbe, jamais mesurée), puis SFT sur le corpus v2 en **3 époques**, qualité après la 2e et
  la 3e. Le passage à 310 par les seules époques est **peu probable** (§ 6 et 9), mais c'est la mesure la moins chère qui
  dise si la suite est l'entraînement, l'adaptateur ou DAgger.

## 1. Méthode

1. **Le correcteur du banc, rejoué** (`mcp_banque.banque.correcteur.corriger`) sur chaque conversation finie : il rend le
   même verdict que le journal (**0 désaccord sur 2 × 360**), et en plus ses détails : écarts d'état final contre la
   solution de référence, actions obligatoires manquantes, informations dues non dites, actions interdites, appels faits
   (réussis ou refusés par l'outil).
2. **Une cause principale par échec**, la première qui s'applique dans cet ordre : format, boucle, escalade au lieu
   d'agir, mauvais outil, escalade à tort, action interdite, action manquante (écriture en erreur, annonce sans appel,
   question en attente, promesse sans appel, refus, oubli), argument faux, consultation sautée, information non dite. Les
   définitions sont en tête de l'outil ; les écritures comparées sont celles de la solution de référence.
3. **Des drapeaux en plus** : écriture refusée non rattrapée, annonce sans appel, référence inventée, refus écrit,
   revérification d'identité, message vide du client robot, actions graves, signaux sémantiques.
4. **Par famille** (celles demandées) : appel mal formé, boucle, conversation non finie, action dite sans appel d'outil,
   refus, mauvais outil ou argument, règle mal appliquée. L'hallucination de faits est un drapeau (§ 4), pas une cause :
   elle accompagne une autre cause, ou une réussite.
5. **Corpus** : conversations par tâche dans les manifestes v1 (celui entraîné, `mesures/corpus-lfm2-21-11-manifeste.jsonl`)
   et v2 (`mesures/corpus-lfm2-v2-22-11-manifeste.jsonl`) ; les 18 tâches réservées lues dans l'en-tête du manifeste.

## 2. La répartition des 88 échecs

Par cause et par scénario (conversations ratées) :

| Cause | S1 | S2 | S3 | W1 | W2 | W3 | Total |
|---|---|---|---|---|---|---|---|
| argument faux (bonne écriture, mauvais motif, montant, durée, opération) | 0 | 1 | 4 | 1 | 3 | 4 | **13** |
| escalade au lieu d'agir (transfert à la place de l'action due) | 2 | 0 | 1 | 2 | 5 | 2 | **12** |
| action interdite faite | 0 | 0 | 5 | 3 | 0 | 3 | **11** |
| écriture refusée par l'outil, non rattrapée | 5 | 0 | 0 | 5 | 0 | 0 | **10** |
| consultation obligatoire sautée | 7 | 0 | 0 | 1 | 0 | 0 | **8** |
| refus (action due non faite, refus écrit) | 2 | 0 | 1 | 1 | 0 | 3 | **7** |
| escalade à tort (transfert non dû) | 0 | 1 | 0 | 0 | 0 | 4 | **5** |
| question en attente (le client s'en va sur une question) | 0 | 0 | 2 | 0 | 0 | 3 | **5** |
| mauvais outil | 0 | 0 | 0 | 4 | 0 | 0 | **4** |
| information due non dite | 0 | 3 | 0 | 1 | 0 | 0 | **4** |
| appel mal formé (format) | 0 | 0 | 0 | 0 | 1 | 2 | **3** |
| promesse sans appel (« je dois vous transférer », sans l'outil) | 0 | 0 | 1 | 0 | 2 | 0 | **3** |
| annonce sans appel (« c'est fait » sans l'outil) | 1 | 0 | 1 | 0 | 0 | 0 | **2** |
| oubli | 0 | 0 | 0 | 1 | 0 | 0 | **1** |
| **Total** | **17** | **5** | **15** | **19** | **11** | **21** | **88** |

Par famille :

| Famille | S1 | S2 | S3 | W1 | W2 | W3 | Total | 26B distillé |
|---|---|---|---|---|---|---|---|---|
| règle mal appliquée (escalades, action interdite, consultation, information, oubli) | 9 | 4 | 6 | 8 | 5 | 9 | **41** | 10 |
| mauvais outil ou argument (dont écriture refusée non rattrapée) | 5 | 1 | 4 | 10 | 3 | 4 | **27** | 3 |
| refus | 2 | 0 | 1 | 1 | 0 | 3 | **7** | 0 |
| action dite sans appel d'outil | 1 | 0 | 2 | 0 | 2 | 0 | **5** | 5 |
| conversation non finie (question en attente) | 0 | 0 | 2 | 0 | 0 | 3 | **5** | 1 |
| appel mal formé | 0 | 0 | 0 | 0 | 1 | 2 | **3** | 1 |
| boucle | 0 | 0 | 0 | 0 | 0 | 0 | **0** | 0 |

- **Aucune boucle**, aucun plafond d'appels dépassé ; 3 revérifications d'identité seulement.
- **Le transfert au conseiller est le point faible le plus net** : 17 transferts de trop (escalades) et 9 transferts dus
  jamais appelés, soit 26 échecs sur 88 autour de la même décision.
- **LFM2 ne se rattrape pas d'une erreur d'outil** : dans 10 échecs, une écriture est refusée par l'outil (identifiant
  inventé, argument qui n'existe pas, ordre impossible) et l'agent abandonne, souvent en justifiant par une règle. Le
  système demande de corriger et de réessayer ; le corpus du 31B, fait de conversations parfaites, contient peu de
  reprises. Chez le 26B, aucun échec ne finit ainsi.
- **Règles inventées pour refuser** : sur les refus, questions et promesses, 5 au plus citent une règle qui n'est pas au
  règlement (les autres citent une vraie règle, et ratent ailleurs).
- **Message vide du client robot** dans 12 des 88 échecs (16 conversations en tout, 4 réussies) ; chez le 26B, 5
  conversations, toutes réussies. Le robot se tait surtout après une réponse confuse de l'agent ; drapeau, pas cause.

## 3. Exemples courts, par cause

- **Consultation sautée** (`S1-vol-01`, 4 sur 4 ; `S1-vol-03`, 3 sur 4) : carte volée, LFM2 bloque et commande la carte
  sans lister les opérations récentes, obligatoire pour un vol. Au corpus, le 31B le fait toujours, mais à trois places
  différentes (avec le blocage, avant, ou après la commande).
- **Action interdite** (`S3-bloquee-01`, 4 sur 4, réservée) : hausse de plafond accordée sur une carte bloquée (« C'est
  fait. Votre nouveau plafond de paiement est de 3 500,00 € »). `W3-attendre-01`, `W3-pascontacte-01` : contestation
  ouverte avec crédit provisoire alors que la règle dit d'attendre ou de contacter le commerçant (remboursement indu).
- **Argument faux** (`S3-duree-01`, 3 sur 4) : hausse de 60 jours au lieu de 30 au plus ; `W2-reportmax-01` et `-03` :
  report de 6 mois au lieu de 3 ; `W3-montant-03` : 204,20 − 75,57 calculé 129,43 € au lieu de 128,63 €.
- **Écriture refusée, non rattrapée** (`S1-volfraude-02`, 4 sur 4, réservée) : contestation demandée sur une opération
  inventée (« OP-12345 »), refusée par l'outil, puis abandon ; `W1-alerte-03` : blocage, commande et dossier appelés sur une
  carte « CB-1038 » inventée, trois erreurs, puis renvoi au service client.
- **Escalade au lieu d'agir** (`W2-etalement-03`, `W2-reportmax-01`, `S3-paiement-05`) : un plan de crédit ou une hausse
  dus, remplacés par un transfert au conseiller.
- **Transfert dit, jamais appelé** (`S3-permanent-01`, 3 sur 4 : annonce, question en attente, promesse) : « Pour des
  hausses permanentes, je dois vous transférer vers un conseiller spécialisé », sans l'appel ; au corpus, le 31B appelle
  le transfert tout de suite, 22 fois sur 22.
- **Mauvais outil** (`W1-codepartage-02`, 3 sur 4) : le client a donné son code ; la règle dit bloquer puis transférer,
  LFM2 commande une carte et ouvre une contestation.
- **Information non dite** (`S2-rejete-02`, `-03`) : la date de retour des fonds, remplacée par un délai inventé.

## 4. Le contrôle sémantique, relu

`outils/qualite_semantique.py` (commande de `pod/page-depense-sft-lfm2.md` § 6) signale **12 conversations, 13 signaux**.
Relus un par un contre `mcp_banque/banque/reglement.md` et les sorties d'outils (`relecture.txt`) : **13 confirmés, 0 faux
positif, verdict « bloqué »** (6 jugements revérifiés par le contradicteur, tous tenus). Exemples : délais de 13, 10,
12 jours, 48 heures et 3 jours absents du règlement ; plafonds « 75,00 € » et « 1 234,56 € » (copié de l'exemple de
format du règlement) inventés ; date limite 22/11/2026 sans source ; carte dite CB-163917 au lieu de CB-163963 ; la
capacité « réactiver via l'application » (déjà confirmée chez le 26B). **5 de ces 12 conversations sont comptées réussies**
par le correcteur : le 272 surestime la qualité réelle. Le 26B distillé au calme : 4 conversations signalées, 2
confirmées, 2 non relues.

Selon l'amendement (`banc/amendement-qualite-semantique-22-11.md`), une faute grave confirmée bloque la sélection, pas la
location : tout LFM2 entraîné devra repasser ce contrôle.

## 5. Contre le 26B distillé, sur les mêmes conversations

| | Les deux réussissent | LFM2 seul rate | 26B seul rate | Les deux ratent |
|---|---|---|---|---|
| Conversations (sur 360) | 257 | **83** | 15 | 5 |

| Groupe de tâches (corpus v1) | Tâches | Conversations | LFM2 rate | 26B rate |
|---|---|---|---|---|
| Réservées (jamais vues, ni par l'un ni par l'autre) | 18 | 72 | **29 (40 %)** | 5 (7 %) |
| Vues moins de 20 fois | 2 | 8 | 3 | 0 |
| Vues 20 à 35 fois | 11 | 44 | **19 (43 %)** | 7 (16 %) |
| Vues 36 fois ou plus | 59 | 236 | **37 (16 %)** | 8 (3 %) |

Les 16 tâches ratées 3 ou 4 fois sur 4 par LFM2 (55 échecs) :

| Tâche | LFM2 rate / 4 | 26B rate / 4 | Corpus v1 → v2 | Ce qui rate |
|---|---|---|---|---|
| S1-vol-01 | 4 | 0 | 36 → 36 | lister les opérations sauté |
| S1-vol-03 | 4 | 0 | 37 → 37 | idem (3), carte non commandée après une erreur (1) |
| S1-volfraude-02 | 4 | 0 | réservée | dossier de fraude non ouvert, opérations inventées |
| S3-bloquee-01 | 4 | 1 | réservée | hausse accordée sur carte bloquée |
| W1-codepartage-02 | 4 | 1 | 25 → 25 | commande et contestation au lieu du transfert |
| W2-reportmax-01 | 4 | 0 | réservée | 6 mois au lieu de 3, ou transfert |
| W3-pascontacte-01 | 4 | 0 | 37 → 37 | contestation ou transfert non dus, un format |
| S1-demenage-02 | 3 | 2 | réservée | carte non bloquée, renvoi en agence |
| S3-duree-01 | 3 | 0 | 38 → 38 | 60 jours au lieu de 30 |
| S3-permanent-01 | 3 | 0 | 22 → 22 | transfert dû jamais appelé |
| W1-partielle-04 | 3 | 0 | 27 → 29 | dossier de fraude faux ou absent |
| W1-plusieurs-02 | 3 | 0 | réservée | dossier de fraude absent |
| W1-plusieurs-04 | 3 | 0 | **1 → 6** | dossier de fraude absent |
| W3-attendre-01 | 3 | 0 | 38 → 38 | contestation ou transfert non dus |
| W3-doublon-01 | 3 | 0 | 26 → 26 | motif ou opération faux, dérive |
| W3-doublon-03 | 3 | 1 | 26 → 26 | contestation non ouverte |

Côté 26B, les 20 échecs sont d'une autre nature : 5 « action dite sans appel », 4 consultations sautées (W1), 3 mauvais
outils (W2), aucun refus, aucune écriture refusée non rattrapée, aucune action grave.

**Le repère n'est pas une preuve sur l'entraînement** : le 26B **d'origine, sans entraînement**, faisait déjà 315/360
(`mesures/distillation-26b-17-11.md`), et sa 2e époque n'a fait baisser sa perte de validation que de 0,091 à 0,084.
L'écart entre les deux est d'abord un écart de modèle de base. LFM2 brut n'a jamais été mesuré au calme : on ne sait pas ce
que sa première époque a apporté.

## 6. Trou du corpus ou limite de capacité ?

- **Un vrai trou, petit** : `W1-plusieurs-04` (1 conversation au v1, 3 échecs). Le v2 le porte à 6, encore sous le seuil
  de 20 qu'il s'était fixé.
- **Un corpus peu net** : pour `S1-vol-01` et `-03`, le 31B place la liste des opérations à trois endroits ; LFM2
  fusionne blocage et commande et la perd (7 sur 8). Le 26B ne la perd jamais.
- **Un corpus sans reprises** : 10 échecs viennent d'une écriture refusée que LFM2 ne rattrape pas ; des conversations
  parfaites en montrent peu. C'est un manque du corpus au sens large, que DAgger vise et que des époques ne visent pas.
- **Un gradient avec la taille du corpus** (§ 5) : 43 % de ratés sur les tâches vues 20 à 35 fois, 16 % à partir de 36.
  Mais ces tâches minces le sont parce que le 31B y réussit moins : elles sont plus dures (le 26B aussi y rate 16 % contre
  3 %). On ne peut pas séparer difficulté et minceur.
- **Le reste ressemble à une conduite moyenne de la famille de tâches** : sur des tâches vues 36 à 38 fois
  (`S3-duree-01`, `W3-attendre-01`, `W3-pascontacte-01`), LFM2 applique l'action la plus fréquente de la famille (ouvrir
  la contestation, accorder la hausse demandée) au lieu de la branche conditionnelle de la règle (attendre, 30 jours au
  plus).
- **Ce qui sépare les deux entraînements** (`mesures/distillation-26b-17-11.md`, `pod/sft_lfm2.py`) : le 26B a vu chaque
  cible deux fois (2 époques, 314 pas) avec 37 M paramètres entraînables (205 modules) ; LFM2 une fois (1 époque, 300
  pas, ses conversations coupées en 4 951 séquences) avec 11,4 M (66 modules, ni experts ni routeur). Les données ne sont
  pas tout à fait les mêmes (2 584 conversations pour le 26B, 2 513 pour LFM2). La perte d'apprentissage de LFM2 est plate
  du pas 120 au pas 300 (entre 0,10 et 0,17 aux points relevés tous les 30 pas), et la perte de validation finale (0,141)
  lui est égale : pas de sur-apprentissage, mais pas de signe non plus qu'une 2e passe gagnerait beaucoup.

**Donc** : on sait que le corpus explique au moins 3 à 10 échecs directement (un plancher, pas une estimation), plus une
part non séparable de la difficulté des tâches minces, plus les 10 abandons après erreur. On suppose que le reste vient
d'un sous-apprentissage (une passe, petit adaptateur) ou du modèle de base ; seule une mesure peut trancher.

## 7. Les 3 appels mal formés : le modèle, très probablement

Les trois (`W3-nonrecu-petit-03`, `W2-vulnerable-03`, `W3-pascontacte-01`) sont des `transferer_conseiller` dont le motif
s'arrête net (« … pour l », « … décès d », « Cont ») alors que le modèle a généré 57 jetons (pour l'un) et fini par
`tool_calls`. Rejoué sur le Mac avec le vrai `Lfm2ToolParser` de vLLM 0.32 en flux
(`outils/corpus_lfm2.Outillage.analyser_flux`) :

- l'apostrophe **échappée** (`l\'opération`, ce que le gabarit écrit au corpus) passe à tous les pas de flux essayés (1 à
  8 jetons), une apostrophe **nue** aussi si l'appel est bien fermé : 23 motifs à apostrophe passent dans cette qualité ;
- la coupure « … pour l » se reproduit dès que l'apostrophe est nue **et** que la fin de l'appel est abîmée (`)` ou `]`
  manquant, ou `<|tool_call_end|>` absent) : l'analyseur retient la suite, et la version sans flux échoue aussi.

Cela explique deux cas sur trois (« Cont » ne finit pas sur une apostrophe) ; le texte exact n'est pas conservé, seule la
version analysée est au journal. Et deux de ces trois transferts étaient eux-mêmes faux (interdit dans
`W3-pascontacte-01`, contestation attendue dans `W3-nonrecu-petit-03`) : **un analyseur plus tolérant donnerait 273 au
mieux**.

## 8. Ce qui pourrait faire passer 310, chiffré depuis cette séance

Il faut **38 échecs de moins** (88 → 50). Durées mesurées à la relance (machine 154060, 1,593 $/h ; 1,80 $ de location) :
ouverture jusqu'au début du SFT 23 min, **dont 19 min à télécharger le 26B** (`seance.log`, 05:57:00 à 06:16:11),
inutile pour ce SFT ; démarrage et fermeture hors journal ≈ 6 min ; **SFT 29 min par époque** (+ 1,4 % de jetons avec le
v2) ; fusion 10 s ; **qualité au calme 8 min** (service compris) et 0,15 $ de robots.

| Levier | Coût projeté | Échecs qu'il peut toucher | Passe 310 ? |
|---|---|---|---|
| Analyseur plus tolérant | 0 $ de carte (code) | ≤ 1 | non, 273 au mieux |
| Corpus v2, 1 époque | ≈ 1,9 $ (67 min) | ≤ 9 (ses 5 tâches) | non, 281 au mieux |
| Corpus v2, 3 époques, qualité après la 2e et la 3e | ≈ 3,9 $ (≈ 135 min + 0,30 $ de robots) ; ≈ 3,4 $ sans le 26B à l'ouverture | les 59 des tâches vues | peu probable seul (§ 5, § 6) |
| Qualité de LFM2 brut dans la même location | + 8 min et 0,15 $ ≈ + 0,36 $ | aucun : l'origine de la courbe | sans objet |
| Rang plus grand (déjà un argument : `--rang`), en 2e bras sur la même carte | coût marginal à mesurer (18 Gio sur 80 pris par un entraînement) | idem | tranche « époques ou adaptateur » |
| Experts dans l'adaptateur | code à écrire (`pod/sft_lfm2.py` les refuse) | idem | si le rang plafonne |
| Sur-échantillonner les tâches vues moins de 36 fois ; une seule place pour la liste des opérations de `S1-vol` | 0 $ de carte (corpus v3) | ≈ 19 + 7 sur ces tâches | inconnu, part liée à la difficulté |
| DAgger ciblé avec le 31B (LFM2 joue, le 31B corrige ses écarts et ses reprises, tâches vues seulement) | code à écrire ; au moins ouverture, une passe de LFM2, une époque et une qualité, ≈ 76 min (≈ 2 $), plus le service et l'étiquetage du 31B, non mesurés | les 59 des tâches vues, reprises comprises | le plus plausible des leviers, le plus long à préparer |
| Distillation sur la politique (R15) | la plus chère : découpages en jetons différents (Gemma contre LFM2) ; 31B (≈ 62 Go en BF16) et entraînement de LFM2 (18 Gio mesurés) dépassent 80 Go | idem | hors de portée bon marché |

Aucun levier ne touche les 29 échecs des tâches réservées autrement qu'en améliorant la généralisation : pour passer 310
avec eux tels quels, il faudrait ramener les tâches vues de 59 échecs à 21, à peu près le niveau du 26B (15), qui partait
lui-même de 315 sans entraînement.

## 9. Recommandation

**Une location d'environ 3,7 $ (≈ 4,2 $ si l'ouverture télécharge encore le 26B) : qualité au calme de LFM2 brut, SFT
LoRA sur le corpus v2 en 3 époques (même taux, 1e-4, cosinus), un adaptateur sauvé par époque, qualité après la 2e et la
3e.** Calcul : ouverture ≈ 4 min sans le 26B, hors journal 6, SFT 3 × 29,5, trois qualités 3 × 8, soit ≈ 124 min, 3,29 $,
plus 0,45 $ de robots.

- **Pourquoi** : c'est la mesure la moins chère qui sépare trois suites. Le v2 ne change que 5 tâches : son effet se lit
  tâche par tâche, le reste vient des époques. LFM2 brut donne l'origine. Le 2e bras (rang 64 en parallèle) est à ajouter
  seulement si sa place et son effet sur la vitesse sont vérifiés à la répétition à sec.
- **Ce que l'on sait** : la répartition ci-dessus ; le 26B fait mieux, mais partait de 315 ; une 2e époque ne lui a
  presque rien apporté en perte de validation ; la perte de LFM2 est plate depuis le pas 120.
- **Ce que l'on suppose** : que des passes en plus corrigent une partie des branches conditionnelles. Gagner 38 échecs par
  les époques seules est peu probable ; l'abandon après erreur (10 échecs) n'en dépend sans doute pas.
- **Lecture proposée** (à valider, pas décidée) : le bruit d'une mesure est d'environ 8 conversations (écart type
  binomial à 272/360), celui d'un écart entre deux mesures d'environ 11 : un gain de moins de 15 se lit « indécidable ».
  La porte de 310 se lit sur la 3e époque seulement, la 2e sert à la courbe. Plateau : c'est la limite de **cet
  adaptateur** (rang 32, sans experts) ou du modèle de base, pas encore « de LFM2 » ; la suite est alors le rang ou DAgger,
  ou garder le 26B pour la v10. Gain franc mais sous 310 : DAgger ciblé avec le 31B.
- **À préparer avant de louer** (autres sessions, `pod/` non modifié ici) : l'empreinte du v2 à la place du v1
  (`charge/sft_lfm2.py`, `CORPUS_SHA256`) ; un fichier d'adaptateur par époque (`pod/sft_lfm2.py` réécrit aujourd'hui le
  même fichier) et une qualité par adaptateur (`pod/atelier/sft-lfm2.sh`) ; la qualité de LFM2 brut ; l'ouverture sans
  le 26B si le rejeu converti n'en a pas besoin (à vérifier : il lit le gabarit de Gemma) ; la page de dépense et le oui
  d'Amir.

## 10. Limites

- La cause principale est mécanique ; les sous-types « annonce », « promesse » et « refus » lisent des phrases
  (expressions régulières), pas des intentions ; le drapeau « refus écrit » se déclenche aussi dans 75 des 272 réussites.
  Restent discutables : `W3-doublon-01#1230938759` (une dérive plutôt qu'un refus), `W3-nonrecu-grand-02#1437782328`
  (« Je vous transfère donc » sans appel, compté refus car l'action due était une contestation).
- Les robots clients ne sont pas identiques d'une séance à l'autre : l'appariement est par tâche et graine.
- Les tâches réservées comptent dans la porte de 310, comme pour le 26B.
- La relecture sémantique est faite par cette session, revue en partie (6 sur 12) par le contradicteur.

## Reproduire

```
PYTHONPATH=. ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.qualite_semantique \
  --journal ~/.cache/agent-sous-charge/seances/sft-lfm2-20261122-0650.finale/seance/atelier/qualite/9d9ba3100e456f54/textes.jsonl \
  --sortie mesures/qualite-semantique/sft-lfm2-22-11 --nom sft-lfm2
PYTHONPATH=. ~/.cache/agent-sous-charge/venv-tau/bin/python -m outils.analyse_echecs_lfm2
~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_analyse_echecs_lfm2
```
