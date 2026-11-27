# Relecture contradictoire : qualité de LFM2 après SFT (22/11/2026)

Relu : `mesures/qualite-lfm2-sft-22-11.md`, `outils/analyse_echecs_lfm2.py`, son test, la sortie
`mesures/qualite-lfm2-sft-22-11-echecs.json`, la relecture sémantique, les deux `textes.jsonl`, le correcteur, le
règlement, le corpus v1 (`~/.cache/agent-sous-charge/corpus-lfm2/21-11/source.jsonl`), `seance.log`, `depense.json`,
le journal d'entraînement et `mesures/distillation-26b-17-11.md`. Sans GPU, 0 $.

Ce qui tient, vérifié : l'outil relancé rend une sortie identique au fichier du dépôt (toutes les clés), 17 tests verts,
0 désaccord avec le journal sur 2 × 360. Les tableaux du § 2, les paires (257 / 83 / 15 / 5), les groupes
(18 / 2 / 70 tâches ; 29, 3, 56 échecs ; 5, 0, 15 pour le 26B), les 16 tâches à 3 ou 4 échecs (55 échecs), les 9 échecs
des 5 tâches changées au v2, les 7 actions graves, les 16 messages vides (4 réussies ; 5 chez le 26B, toutes réussies),
les 3 revérifications, les 17 + 9 transferts, le corpus de `S3-permanent-01` (22 sur 22 appellent le transfert) et de
`S1-vol-01` / `-03` (ordres 18 / 16 / 2 et 14 / 13 / 10) : tout se retrouve.

## Bloquants

### 1. La comparaison au 26B ne soutient pas l'hypothèse qui fonde la recommandation

Le rapport écrit (§ 6) « le 26B apprend ces branches sur les mêmes conversations » et (§ 9, « ce que l'on sait ») « le
26B, avec deux passes et un adaptateur trois fois plus grand, réussit 95 % des tâches vues ». Or le 26B **d'origine,
sans aucun entraînement, faisait déjà 315/360** (`mesures/distillation-26b-17-11.md`, lignes 9 à 16), au-dessus de la
porte de 310. L'écart 26B contre LFM2 est donc surtout un écart de modèle de base, pas d'entraînement. Deux autres faits
absents du rapport vont dans le même sens :
- la 2e époque du 26B n'a fait baisser sa perte de validation que de 0,091 à 0,084 (même fichier, ligne 31) ;
- chez LFM2, la perte d'apprentissage est plate de 0,07 à 0,23 du pas 120 au pas 300, et la perte de validation finale
  (0,1413, `seance.log` 06:50:13) égale la perte d'apprentissage : pas de sur-apprentissage, mais pas de signe non plus
  qu'il reste beaucoup à apprendre sur ces cibles.
- La qualité de LFM2 brut au calme n'a jamais été mesurée : on ne sait pas ce que la 1re époque a apporté.

Conséquence : « des passes en plus corrigent les branches » reste possible, mais la probabilité de gagner 38 échecs
(88 vers 50, soit ramener les tâches vues de 59 à 21 échecs, le niveau du 26B) avec des époques seules est faible, et le
rapport doit le dire au lieu de s'appuyer sur le 26B.

### 2. La règle de lecture conclut trop vite à « la capacité de LFM2 »

« Une 3e époque qui ne gagne rien sur la 2e, c'est la capacité, et l'on garde le 26B » ne suit pas :
- l'adaptateur ne touche ni les experts ni le routeur, et seulement les 2 couches denses : 66 modules, 11,4 M
  paramètres (`pod/sft_lfm2.py` lignes 45 et 46). Un plateau dirait « capacité de cet adaptateur », pas de LFM2. Le
  rang, lui, est déjà un argument (`--rang`, ligne 356) : pas de code à écrire pour lui, contrairement à ce que laisse
  entendre la ligne « Adaptateur plus grand » du § 8 ;
- l'adaptateur de la 2e époque d'un plan cosinus de 3 époques n'est pas un entraînement de 2 époques (au pas 600 sur 900,
  le taux vaut encore environ 0,33 fois le maximum, ligne 224) ;
- le bruit : à 272/360, l'écart type binomial vaut environ 8 conversations, l'écart entre deux mesures environ 11.
  « Ne gagne rien » doit avoir un seuil écrit (par exemple moins de 15 conversations d'écart = indécidable), et deux
  regards sur la porte de 310 gonflent le risque d'un faux passage ;
- l'adaptateur n'est pas sauvé par époque aujourd'hui : `sauver_tous` réécrit le même fichier (lignes 297 à 299 et 305).
  Il faut un fichier par époque dans `pod/sft_lfm2.py`, pas seulement dans `pod/atelier/sft-lfm2.sh`.

### 3. La famille « refus » (17) mélange deux mécanismes, et une règle de l'outil en est la cause

`classer` ne garde que les écritures **réussies** (`faites`, ligne 151 : `if ok`) : un appel tenté mais en erreur
disparaît, et la conversation tombe en « action manquante », puis en « refus » dès qu'une phrase négative apparaît
n'importe où (l'expression `REFUS` se déclenche aussi dans 75 des 272 réussites). Recalculé avec le correcteur :
- **3 « refus » ont tenté l'écriture due avec un mauvais argument** : `W1-alerte-03#1145532202` (blocage, commande et
  dossier appelés sur une carte « CB-1038 » inventée, trois erreurs, puis abandon), `W1-plusieurs-02#2100052233`,
  `W1-plusieurs-04#280952753`. C'est un argument faux non rattrapé, pas un refus ;
- **6 autres « refus » suivent une autre écriture en erreur** : `S1-vol-03#1719367913` (blocage appelé deux fois, la
  2e en erreur, puis « le règlement ne me permet pas de commander »), les 3 `S1-volfraude-02` en refus
  (`ouvrir_contestation` en erreur, mauvais outil, puis refus), `W1-partielle-02#2026925792`,
  `W1-plusieurs-04#1358735104` ;
- `W2-recent-02#1502852616` prend la **bonne** décision (transfert dû, règlement § 9.2 : aménagement dans les 12 mois)
  et propose le conseiller sans l'appeler : c'est une promesse sans appel, pas un refus.

Donc 9 des 17 « refus » sont « une erreur d'outil non rattrapée, puis un refus pour la justifier ». Les consignes du
système le demandent pourtant (« corrigez l'argument et réessayez »), et le corpus du 31B a peu d'erreurs à rattraper.
C'est un trou du corpus au sens large, que DAgger vise et que des époques sur le même corpus ne visent pas. La phrase
« il refuse ce qu'il doit faire » et la ligne « refus » du tableau par famille sont à corriger.

### 4. « Ce n'est pas d'abord un trou du corpus » est trop fort

Le seuil de 20 cache un gradient net sur les tâches vues :

| Tâches vues | Tâches | Conversations | LFM2 rate | 26B rate |
|---|---|---|---|---|
| 20 à 35 conversations au corpus v1 | 11 | 44 | **19 (43 %)** | 7 (16 %) |
| 36 et plus | 59 | 236 | 37 (16 %) | 8 (3 %) |

Les tâches peu fournies sont aussi les plus dures (le 31B y réussit moins, d'où moins de conversations gardées), donc on
ne peut pas séparer difficulté et minceur du corpus. Mais 5 des 11 tâches vues ratées 3 ou 4 fois ont 22 à 27
conversations (`S3-permanent-01`, `W1-codepartage-02`, `W3-doublon-01`, `-03`, `W1-partielle-04`). S'ajoutent les 8
échecs `S1-vol` (corpus incohérent, le rapport le dit) et la capacité inventée de `S1-egaree-01`, qui vient d'une phrase
du 31B corrigée au v2 (`mesures/corpus-lfm2-v2-22-11.md` lignes 142 et 143). « Le corpus n'explique que 3 à 10 échecs » est un
plancher, pas une estimation. Des leviers de corpus sans GPU (sur-échantillonner les tâches vues de moins de 36
conversations, ranger `lister_operations` à une seule place pour `S1-vol`) ne sont ni cités ni chiffrés.

### 5. Deux chiffres faux

- **« Un analyseur plus tolérant récupérerait au mieux ces 3 conversations : 275/360 »** (§ 7 et § 8). Dans 2 des 3,
  l'appel lui-même est faux : `W3-pascontacte-01` interdit `transferer_conseiller` (liste `interdits` de la tâche),
  `W3-nonrecu-petit-03` attend `ouvrir_contestation` (l'agent dit 72,19 € « supérieur à 150 € »). Seul
  `W2-vulnerable-03` (transfert dû, motif non comparé : `mcp_banque/banque/modele.py` lignes 218 et 219) pourrait passer :
  **273 au mieux**. Et l'apostrophe nue explique « pour l » et « décès d », pas « Cont ». Sans le texte brut, « ni
  l'analyseur » n'est pas prouvé : c'est l'hypothèse la plus probable pour deux cas sur trois.
- **« 9 des 25 refus, questions en attente et promesses citent le règlement pour une règle qui n'y est pas »** : les 9
  citent bien « le règlement », mais `W2-recent-01` et `W2-recent-02` citent une vraie règle (§ 9.2),
  `W3-nonrecu-grand-02` cite en substance le § 8.4 (pas de crédit provisoire au-dessus de 150 €), et `W3-doublon-03`
  (« pas de dossier de fraude pour deux opérations identiques ») est conforme au § 7.3 ; sa faute est ailleurs (ne pas
  ouvrir la contestation, renvoyer au commerçant alors que le § 8.2 b exempte le double débit). Règle vraiment inventée :
  5 au plus.

## Remarques

1. **Coût de la recommandation, juste mais pas au plus bas.** Recalcul : 23 + 6 + 3 × 29,1 × 1,014 + 2 × 8 ≈ 134 min,
   soit 3,55 $ à 1,593 $/h, plus 0,30 $ de robots : 3,85 $, conforme. La location 1 (1,804 $, `depense.json`) colle aux
   61,5 min du journal plus 6 min. Mais sur les 23 min d'ouverture, **19 min servent à télécharger le 26B**
   (`seance.log` 05:57:00 à 06:16:11) puis à le fusionner, inutile pour un SFT de LFM2 : environ 0,50 $ à gagner, soit
   une location vers **3,4 $**.
2. **Levier oublié : deux bras dans la même location.** L'entraînement prend 18,15 Gio sur 80. Un 2e entraînement en
   parallèle (rang 64, ou taux 2e-4) répondrait dans la même location à la question « époques ou adaptateur », que la
   règle de lecture ne sait pas trancher (bloquant 2). Le partage de la carte est à mesurer (LFM2 n'active que 1B
   paramètres par jeton, la carte n'est sans doute pas pleine), mais le coût marginal est probablement bien sous une
   2e location.
3. **Mesurer LFM2 brut au calme** (≈ 8 min, ≈ 0,35 $ robots compris, poids déjà sur la machine) donnerait le gain de la
   1re époque : sans lui, la courbe 1, 2, 3 époques n'a pas d'origine.
4. **« Le modèle a appris une mauvaise conduite pour ces cas-là »** : 5 des 16 tâches à 3 ou 4 échecs sont réservées,
   jamais vues. Pour elles, c'est de la généralisation, pas une conduite apprise.
5. **56 ou 59** : « En bref » et le § 9 disent « les 56 échecs des tâches vues », le § 8 « les 59 ». 56 = vues 20 fois
   ou plus, 59 = toutes les vues. Choisir et le dire.
6. **« Mêmes données »** : le 26B a vu 2 584 conversations, le corpus v1 de LFM2 en a 2 513 (en-tête du manifeste).
   Presque les mêmes, pas les mêmes.
7. **Classements vérifiés à la lecture** (15) : justes pour `W3-blocage-01#211558958` (motif faux),
   `S2-erreuriban-03#2098432007` (motif faux), `S2-rejete-03#788359013` (escalade à tort), `S3-anciennete-02#739977569`
   (hausse interdite, ancienneté), `S3-duree-02#1245463052` (refus, 6 800 € dit au-dessus d'un maximum de 8 000 €),
   `S1-demenage-02#104932966`, `W1-partielle-04#1615352835` (refus), `W1-plusieurs-02#1550299192` (oubli, avec un
   remboursement promis sans dossier), les 3 appels mal formés. Faux ou discutables : `W1-alerte-03#1145532202`,
   `W2-recent-02#1502852616`, `S1-vol-03#1719367913` (bloquant 3) et `W3-doublon-01#1230938759`, une dérive (le script
   de fraude appliqué à un double débit, identité redemandée, blocage proposé trois fois) plutôt qu'un refus.
8. **Drapeau d'annonce manqué** : `S3-duree-02#1245463052` finit par « C'est fait. Vous allez être mis en relation avec
   un conseiller » sans appel. `ANNONCES["transferer_conseiller"]` ne couvre pas « vous allez être mis en relation » et
   « c'est fait » ne compte qu'avec une référence inventée. Sans effet sur la cause principale.
9. **Relecture sémantique** : 6 jugements vérifiés contre le règlement et les sorties d'outils
   (`S3-maxaccepte-01#481569097`, `S2-rejete-02#432639945`, `W1-plusieurs-02#2100052233`, `W3-horsdelai-02#1540378789`,
   `W3-montant-03#1518231183`, `S1-egaree-01#1971594186`) : tous tiennent. Nuance sur `W3-horsdelai-02` : pour un bien
   non reçu, les 120 jours courent depuis la livraison promise (§ 8.2 a), pas depuis le paiement ; le 21/09/2026 de la
   note n'est donc pas forcément la bonne date non plus, mais le 22/11/2026 dit n'a aucune source. Les deux relectures
   (LFM2 et 26B) viennent du même outil, le même jour : la comparaison 12 contre 4 est loyale.
10. **Robots** : même type (« ia », OpenAI) et coût proche (0,152 $ contre 0,145 $) dans les deux mesures ; l'appariement
    par graine est raisonnable.

## Verdict

Tient après corrections : les chiffres se reproduisent, mais l'argument du 26B, la règle de lecture, la famille
« refus » et deux chiffres sont à corriger, et la location peut coûter environ 0,5 $ de moins en répondant à deux
questions au lieu d'une.
