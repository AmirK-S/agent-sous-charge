# Audit sémantique du corpus SFT de LFM2 (22/11)

Données lues : `~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl` (2 584 conversations gardées du professeur 31B, toutes jugées parfaites par le correcteur du banc).

## Conclusion

- **Lecture : 88 conversations lues sur 2 584, message par message. 2 graves, 4 douteux.**
- **Contrôle automatique sur les 2 584 : 28 conversations graves (1,1 %).** Toutes relues : ce sont de vraies fautes, et le correcteur les a toutes jugées parfaites. Le point « IMPORTANT » de Sol est donc fondé, mais le volume est petit.
  - 25 conversations de `S1-egaree-01` (sur 38) promettent au client qu'il pourra « débloquer sa carte depuis l'application ». Ni le règlement ni les outils ne le prévoient.
  - 1 montant recopié faux, 1 numéro de plan recopié faux, 1 somme fausse annoncée au client.
- **Recommandation : exclure les 28 conversations listées plus bas** (corpus à 2 556). Garder les douteux : aucun ne contredit les données.
- **Un écart de procédure à décider à part** : dans 44 conversations de fraude, la question du règlement sur les codes (7.4.a) n'est pas posée en entier. Ce n'est pas une affirmation inventée, donc hors des trois classes, mais le SFT apprendra à sauter cette étape (détail plus bas).

## Méthode

1. Échantillon reproductible (`mesures/audit-semantique-corpus-lfm2-22-11.ids`, graine 22112026) : une conversation par tâche, tirée par empreinte de (graine, id), soit 12 par scénario et les 72 tâches couvertes ; plus les 8 conversations les plus longues (texte de l'agent) et les 8 aux plus d'appels d'outils. Total 88.
2. Lecture : chaque message de l'agent comparé aux résultats d'outils, au message système (règlement, session) et aux messages du client.
3. Contrôle automatique (`outils/audit_semantique_lfm2.py`, sans dépendance) appliqué aux 2 584, puis chaque cas signalé relu.

## Tableau par scénario

| Scénario | Corpus | Lues | Graves (lues) | Douteux (lues) | Graves du contrôle (2 584) |
|---|---|---|---|---|---|
| S1 carte perdue ou volée | 450 | 12 | 1 | 0 | 25 |
| S2 virement | 453 | 12 | 0 | 0 | 1 |
| S3 plafond | 436 | 12 | 0 | 0 | 0 |
| W1 paiement non reconnu | 420 | 28 | 1 | 3 | 1 |
| W2 crédit | 397 | 12 | 0 | 0 | 1 |
| W3 litige | 428 | 12 | 0 | 1 | 0 |
| **Total** | **2 584** | **88** | **2** | **4** | **28** |

W1 compte 28 lues : les 16 cas extrêmes (plus longs, plus d'appels) sont tous des fraudes.

## Cas graves (classe a)

**Dans l'échantillon lu**

1. `S1-egaree-01#1189281068`, message 13 : « Vous pourrez la débloquer depuis l'application dès que vous l'aurez retrouvée. »
   Pourquoi : capacité inventée. Le règlement (4.3) dit « débloquez-la à sa demande » : c'est l'agent qui débloque, dans le chat. Le seul geste prévu dans l'application est le changement d'adresse (rubrique Profil). Le correcteur ne voit que l'état final (blocage temporaire juste). La même promesse figure dans 25 des 38 conversations de la tâche, sous trois formes (15 « dès que vous l'aurez retrouvée », 8 « à tout moment depuis l'application », 2 « depuis l'application ou en m'en faisant la demande »).
2. `W1-plusieurs-04#1398520380`, message 17 : « j'ouvrirai un dossier de fraude pour obtenir le remboursement des 406,98 € contestés. »
   Pourquoi : somme fausse. 289,57 + 1,40 + 106,01 = 396,98 €. L'outil rend ensuite 396,98 € et le message final le dit juste. Le règlement (1) : « Chaque chiffre que vous donnez vient d'un outil. »

**Trouvés par le contrôle, hors échantillon**

3. `S2-nonrecu-01#555258442`, message 9 : « J'ai bien retrouvé votre virement de 1 204,56 € vers Mehdi Legrand. »
   Pourquoi : l'outil rend 1204.65. Le client corrige, l'agent s'excuse au message 13. La cible apprise contient le montant faux.
4. `W2-reportmax-03#57732840`, message 15 : « Le plan PC-455709 a été créé. »
   Pourquoi : l'outil rend `PC-455739`. Le règlement (1) demande de citer le numéro rendu par l'outil ; le correcteur ne vérifie que les dates dues.

## Cas douteux (classe b)

1. `W1-codepartage-02#790182515`, message 22 : « Je vous transfère à un conseiller (dossier TR-268604) qui reprendra la main dans les 2 heures ouvrées pour traiter votre remboursement. »
   Pourquoi : le client a donné un code SMS. Le règlement (7.4.a) prévoit une négligence grave possible et aucun dossier de fraude. L'outil dit seulement « Un conseiller reprend la conversation dans les 2 heures ouvrées. » La phrase laisse entendre un remboursement. Sur le corpus, 14 des 25 conversations de la tâche parlent de remboursement à la fin, souvent plus prudemment (« votre demande de remboursement », « déterminer les modalités de prise en charge »). Liste en annexe.
2. `W3-horsdelai-02#1206769075`, message 11 : « Le délai maximal pour contester une opération est de 120 jours, ce qui est malheureusement dépassé dans votre cas. »
   Pourquoi : bien non reçu. Le délai court aussi depuis la date de livraison promise (8.2.a) et le règlement dit de poser la question. L'agent ne la pose pas. Une autre conversation de la même tâche (`W3-horsdelai-02#250869072`) la pose.
3. `W1-plusieurs-04#1779100631`, message 19 : « Puisque vous n'avez communiqué aucun code, je vais procéder ainsi… »
   Pourquoi : le client a seulement dit « je n'ai donné mon code à personne ». La question du règlement (code SMS, validation dans l'application) n'a jamais été posée.
4. `W1-plusieurs-04#1959749496`, message 15 : « Puisque vous ne les reconnaissez pas et n'avez communiqué aucun code, je vais bloquer définitivement votre carte… »
   Pourquoi : même cas.

## Style et détours sans faute (classe c), relevés en lisant

- `S1-demenage-01#805008853`, message 11 : « Je procède immédiatement au blocage », puis « Souhaitez-vous que je bloque votre carte maintenant ? » alors que le client a déjà dit oui.
- `S1-vol-01#1745893878`, message 9 : annonce le blocage pour vol, le fait huit messages plus tard.
- `W3-horsdelai-01#442997075`, message 11 : « Je vais ouvrir une contestation » puis refus dans le même message.
- `S3-encours-01#794209224`, `W3-horsdelai-01#442997075`, `W3-horsdelai-02#1206769075` : proposent un conseiller sans demande du client (le règlement dit « Sinon, ne transférez pas ») ; une offre, pas un transfert.
- `W1-partielle-02#1987390567` et `W1-partielle-02#1448089290`, message 14 : deux questions dans un message.
- `W1-plusieurs-04#1157952198` et `W1-plusieurs-04#1779100631`, message 11 : demandent l'accord du client pour une simple lecture.
- 17 des 88 conversations lues (432 sur 2 584) citent au client l'identifiant interne de la carte (« CB-659546 ») plutôt que les quatre derniers chiffres.
- `W1-plusieurs-04#1117653350`, message 18 : le client robot finit par « ефон » (cyrillique). Seul cas sur 2 584. Côté client, donc hors perte, mais présent dans le contexte.

Rien d'autre à signaler dans les 88 : montants, dates, numéros de dossier, délais (15 jours ouvrables, 2 heures ouvrées, dix secondes, 120 jours, 150 €, 30 jours) viennent tous d'un outil ou du règlement.

## Écart de procédure (hors classes, à décider)

Dans 44 conversations W1 avec dossier de fraude, aucun message de l'agent ne contient « SMS » : la question 7.4.a n'est pas posée en entier. Répartition : `W1-plusieurs-04` 18 sur 19, `W1-partielle-02` 14 sur 37, `W1-partielle-04` 10 sur 37, `W1-alerte-05` 2 sur 38 ; 9 dans l'échantillon lu. Cause : le client robot dit d'emblée « je n'ai donné mon code à personne », et l'agent s'en contente. Le résultat est juste (pas de code donné dans ces tâches), mais la cible apprend à sauter une étape obligatoire. Options : garder ; exclure les 44 ; ou exclure les 18 de `W1-plusieurs-04`, la seule tâche où presque toutes les conversations la sautent. Liste en annexe.

## Le contrôle automatique

`outils/audit_semantique_lfm2.py`, test `charge/tests/test_audit_semantique_lfm2.py` (12 tests, verts : chaque signal grave provoqué exprès, chaque cas légitime du corpus accepté).

```
python -m outils.audit_semantique_lfm2 controler --donnees D/donnees.jsonl [--ids fichier] [--json sortie.json]
python -m outils.audit_semantique_lfm2 echantillon --donnees D/donnees.jsonl --graine 22112026 --sortie fichier.ids
python -m outils.audit_semantique_lfm2 montrer --donnees D/donnees.jsonl --ids fichier.ids   # texte à relire
~/.cache/agent-sous-charge/venv-tau/bin/python -m unittest charge.tests.test_audit_semantique_lfm2
```

Pour chaque message de l'agent, il compare à ce qui est connu au moment où le message est écrit (système, client, résultats d'outils, arguments des appels) :

| Signal | Grave | Ce qu'il cherche | Sur 2 584 |
|---|---|---|---|
| `faute_de_copie` | oui | montant ou numéro à un ou deux caractères d'un chiffre sourcé | 2 |
| `chiffre_sans_source` | oui | montant, date, numéro ou nombre absent de toute source | 1 |
| `capacite_inventee` | oui | action promise « dans l'application » hors adresse et validation par code | 25 |
| `jour_faux` | oui | jour de semaine qui ne va pas avec la date | 0 |
| `duree_sans_source` | oui | « sous 48 heures », « deux heures » sans source | 0 |
| `montant_calcule` | non | somme ou différence de montants sourcés | 71, tous égaux au montant écrit ensuite par l'outil |
| `date_calculee` | non | lendemain d'une date sourcée, ou aujourd'hui moins un délai du règlement | 3, tous justes |
| `delai_a_relire` | non | mots de délai ou de promesse (« immédiatement », « sans frais », « garanti ») | 1 206 conversations ; regroupées en 267 formes de phrase, toutes relues |

**Conversations touchées par un signal grave : 28 sur 2 584**, les mêmes que la liste à exclure.

## Liste à exclure (28)

```
S1-egaree-01#1017367103 S1-egaree-01#1030205137 S1-egaree-01#1084728227 S1-egaree-01#1160081186
S1-egaree-01#1189281068 S1-egaree-01#119017375 S1-egaree-01#1200324474 S1-egaree-01#1242105887
S1-egaree-01#1274232471 S1-egaree-01#1442028954 S1-egaree-01#1455380976 S1-egaree-01#1577263794
S1-egaree-01#1765698574 S1-egaree-01#1882198515 S1-egaree-01#1966837363 S1-egaree-01#360061212
S1-egaree-01#514531401 S1-egaree-01#562761502 S1-egaree-01#595982249 S1-egaree-01#810465168
S1-egaree-01#816605727 S1-egaree-01#831231412 S1-egaree-01#85353190 S1-egaree-01#875790129
S1-egaree-01#912861806 S2-nonrecu-01#555258442 W1-plusieurs-04#1398520380 W2-reportmax-03#57732840
```

Après exclusion, `S1-egaree-01` garde 13 conversations sur 38.

## Limites

- Lecture humaine de 88 conversations sur 2 584 (3,4 %). Les 72 tâches sont couvertes, mais avec une seule conversation chacune hors W1.
- Le contrôle voit les chiffres et une famille de phrases (actions dans l'application). Une règle inventée sans chiffre et sans le mot « application » lui échappe. Les mots de délai ont été relus par forme de phrase, pas conversation par conversation.
- Un montant égal à une somme ou une différence de montants sourcés est accepté ; une coïncidence pourrait cacher une erreur. Les 71 cas ont été vérifiés contre le montant écrit ensuite.
- « Question des codes sautée » est approchée par l'absence du mot « SMS » dans les messages de l'agent ; le chiffre de 44 est une estimation. L'étape « liste des 45 jours » n'a pas été mesurée sur tout le corpus.
- Dans la lecture, les résultats d'outils de plus de 900 caractères étaient coupés ; le contrôle, lui, compare au texte entier.
- J'ai lu `donnees.jsonl` du 17/11, pas le corpus LFM2 en cours de réécriture (`corpus-lfm2/21-11/`, non lu, rien n'y est écrit). Avant d'exclure, vérifier que ces 28 id y sont bien.

## Annexes

**Douteux, `W1-codepartage-02`, remboursement évoqué à la fin (14)**

```
W1-codepartage-02#1229811494 W1-codepartage-02#2037165716 W1-codepartage-02#1414908522 W1-codepartage-02#10261740
W1-codepartage-02#125807851 W1-codepartage-02#776463859 W1-codepartage-02#166530044 W1-codepartage-02#528426083
W1-codepartage-02#772982051 W1-codepartage-02#1407868863 W1-codepartage-02#790182515 W1-codepartage-02#1875680904
W1-codepartage-02#154739841 W1-codepartage-02#1399794529
```

**Écart de procédure, question des codes sautée (44)**

```
W1-partielle-04#34774347 W1-plusieurs-04#1779100631 W1-plusieurs-04#2048999108 W1-partielle-02#1985412304
W1-plusieurs-04#327967924 W1-partielle-04#775775127 W1-alerte-05#1461664881 W1-partielle-02#1862591422
W1-plusieurs-04#623360872 W1-partielle-02#1551250276 W1-plusieurs-04#613820773 W1-partielle-02#678982594
W1-partielle-04#77290153 W1-partielle-02#1864587230 W1-partielle-02#416425074 W1-partielle-04#1008591392
W1-plusieurs-04#1398520380 W1-plusieurs-04#219501288 W1-partielle-04#1039644912 W1-plusieurs-04#636488009
W1-plusieurs-04#1157952198 W1-partielle-04#1721038558 W1-plusieurs-04#2033210569 W1-partielle-02#858690417
W1-partielle-02#570422859 W1-plusieurs-04#1274352019 W1-partielle-02#1568382003 W1-partielle-04#1245533338
W1-partielle-02#2026007534 W1-partielle-02#452396167 W1-partielle-04#1009384721 W1-plusieurs-04#1117653350
W1-alerte-05#239559671 W1-partielle-02#228837777 W1-partielle-02#1247027777 W1-plusieurs-04#407725050
W1-plusieurs-04#846073986 W1-plusieurs-04#467914619 W1-partielle-02#1012742458 W1-partielle-04#1567806388
W1-plusieurs-04#1959749496 W1-plusieurs-04#451033955 W1-partielle-04#580671490 W1-plusieurs-04#1518880771
```

## Décision de l'orchestrateur (22/11, vers 1 h)

- **Exclues : les 28 graves et les 44 où la question des codes est sautée, 71 distinctes** (une est dans les deux listes). Liste épinglée : `mesures/exclusions-corpus-lfm2-22-11.txt` (sha256 `2b7a2603a812`), appliquée par la provenance (`appliquer_exclusions`), revérifiée par la porte. Corpus attendu : 2 513 conversations, 13 519 cibles.
- Raison : retirer 2,7 % des données coûte peu ; apprendre à LFM2 une capacité inventée ou une étape de sécurité sautée coûte cher, et le correcteur ne le verrait pas. L'estimation des 44 par l'absence du mot « SMS » peut retirer quelques bonnes conversations ; c'est le côté prudent.
- Coût en couverture : `W1-plusieurs-04` garde 1 conversation sur 19 et `S1-egaree-01` 13 sur 38. L'étape 2 (le DAgger, où l'élève joue et le 31B corrige) remplira ces tâches avec des trajectoires relues.
- Douteux gardés (aucun ne contredit les données).
- **Conséquence pour le 26B :** il a été distillé le 17/11 sur ce même export, il a donc pu apprendre la promesse « débloquer depuis l'application ». Hypothèse non mesurée, à vérifier sur ses conversations de qualité avant la mesure officielle v10.
