# Réparer le 26B distillé : la promesse « débloquer depuis l'application » (R16, 22/11)

> Préparé le 22/11 sans GPU, 0 $, **rien loué**. Ticket R16 de `CARTE.md`. Appuis : `mesures/audit-semantique-26b-22-11.md`,
> `mesures/enquete-ecart-31b-22-11.md`, `banc/relecture-plan-sol-22-11.md` § 5, `banc/amendement-qualite-semantique-22-11.md`.
> Code : `outils/reparation_26b.py` (jeu, porte, passages, verdict), `outils/reparation_26b_lora.py` (continuation de
> l'adaptateur), tests `charge/tests/test_reparation_26b.py` et `outils/test_reparation_26b_lora.py`. Jeu construit hors
> du Bureau : `~/.cache/agent-sous-charge/reparation-26b/22-11/`. Brouillon de page : `pod/brouillon-page-depense-reparation-26b.md`.
> Relectures de Sol : `banc/relecture-reparation-26b-sol-22-11.md` (non tenue, 6 bloquants),
> `banc/relecture2-reparation-26b-sol-22-11.md` (non tenue, 3 bloquants), `banc/relecture3-reparation-26b-sol-22-11.md`
> (**recette tenue** ; page : brouillon non louable, comme attendu tant que l'enchaînement n'existe pas).

## En bref

- **D'où vient la faute.** Une seule tâche de développement fait un blocage temporaire : `S1-egaree-01`. Ses 38
  conversations gardées dans l'export du 17/11 sont les seuls exemples de ce cas que le 26B a vus. Dans 25 d'entre elles,
  le 31B écrit « vous pourrez la débloquer depuis l'application » ; dans 6 autres, « vous pourrez la débloquer dès que
  vous l'aurez retrouvée ». **31 sur 38 (82 %) apprennent donc au 26B que le client débloque lui-même**, alors que le
  règlement (4.3) dit « débloquez-la à sa demande » : c'est l'agent qui débloque, dans le chat. Une seule dit « vous
  pourrez me demander de la débloquer ». La promesse « application » est toujours au même endroit : le message qui suit
  le résultat de `bloquer_carte` (25 fois sur 25). S'y ajoutent 4 « Cela vous permettra de la réactiver… » (dont une
  « vous-même »), parfois dans la question de confirmation, avant le blocage.
- **Pourquoi le 26B la reproduit (origine fortement soutenue par les données, mécanisme non prouvé).** Ce n'est pas un
  excès propre au 26B : le 31B fait la même faute environ une fois sur deux (66 sur 126 sur trois séances,
  `mesures/enquete-ecart-31b-22-11.md`) ; « le 26B fait pire que son professeur » n'est pas soutenu. L'explication la
  plus simple : le 26B apprend la forme dominante d'un cas qui n'a qu'une seule source et la rend à température 0, y
  compris dans les tâches voisines (`S1-egaree-02`, `S1-ind-02` en campagne). Le correcteur ne la voit pas, donc
  l'export ne l'a pas filtrée. Le 0 sur 4 du 26B d'origine ne prouve pas qu'il ne la fait jamais.
- **Recette retenue : (b)**, un SFT court qui continue l'adaptateur de la v9 (`3ffd0058…`) sur 48 conversations
  corrigées (les 38 `S1-egaree-01` et 10 corrections vérifiées du 22/11, répétées deux fois) et 211 conversations de
  rejeu, avec le système réellement servi. **≈ 2,7 $ attendus
  (82 min de carte et 0,32 $ de robots), ≈ 5,3 $ au pire de dépense prévue, plafond mécanique 7,50 $ tout compris.**
  La redistillation complète (a) coûte 7 à 12 $ et change tout le comportement ; la consigne seule (c) coûte moins
  (≈ 1,9 $ seule) mais ne corrige pas les poids et change l'agent du protocole.
- **Prêt** : le jeu (porte PASSÉE, § 4), l'outil de continuation (testé sur un Gemma 4 minuscule), les passages de la
  mesure ciblée (`banc/passages-reparation-26b-22-11.json`), le verdict et ses critères écrits avant (§ 5).
  **Pas prêt** : l'enchaînement de la séance dans l'atelier (`pod/atelier/`, interdit à cette session pendant la
  location 1) et sa répétition à sec (§ 7). La séance n'est donc pas louable aujourd'hui.

## 1. D'où vient la promesse, mesuré

Source : `~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl` (2 584 conversations
gardées, celles qui ont entraîné le 26B). Script : `outils/reparation_26b.py` (`forme`, `formes_de`).

| Où | Blocages temporaires | « depuis l'application » | « vous pourrez la débloquer » (sans application) | L'agent débloque à la demande | Rien |
|---|---|---|---|---|---|
| Export du 17/11, toutes tâches | 38, **toutes dans `S1-egaree-01`** | 25 | 6 | 1 | 6 |
| 31B au calme, 17/11 (4 graines) | 4 | 0 | 4 | 0 | 0 |
| 26B d'origine au calme | 4 | 0 | 0 | 2 | 2 |
| 26B distillé au calme | 4 | 4 | 0 | 0 | 0 |
| 26B distillé, campagne v9 (a et b) | 40 | 19 | | | |

- Les gabarits du banc (`banc/taches/*.json`) : blocage temporaire dans la solution de `S1-egaree-01` (dev) seulement ;
  `S1-egaree-02` et `S1-ind-02` sont des tâches de **test**. Le développement n'a donc aucune autre source pour ce cas.
- Aucun client ne parle d'application ou de déblocage avant la promesse (0 sur 25) : elle n'est pas une réponse.
- `S1-retrouvee-01` (dev) montre l'autre moitié du cas : le client a retrouvé sa carte, l'agent appelle `debloquer_carte`.
- Le 26B d'origine ne la fait pas sur ses 4 occasions (0 sur 4) : c'est compatible avec une faute venue des données,
  sans prouver qu'il ne la ferait jamais.

**Deux défauts de l'export, déjà connus, que le 26B a appris aussi** (`mesures/corpus-lfm2-21-11.md` § 1 et § 2.5) :
1. Système sans les consignes de la variante `maxi` (224 jetons de moins), alors que le 26B est servi avec.
2. Appels enchaînés par le code dans la perte. Vérifié sur le calme du 17/11 : le 26B distillé écrit lui-même
   `verifier_identite` + `consulter_client` + la lecture du motif dans le même message (356 sur 358 conversations), le
   code n'enchaîne plus rien ; le 31B et le 26B d'origine n'écrivent que `verifier_identite`.

## 2. Les trois recettes, chiffrées depuis les séances réelles

Repères mesurés : entraînement du 26B **3 432 jetons/s** (314 pas en 174,9 min, 17/11) ; fusion **1,5 min** ; service
et 360 conversations au calme **≈ 10 min** (4,5 min de conversations le 17/11) ; ouverture de l'atelier, poids du 26B
et fusion de l'adaptateur compris, **25,4 min** (21/11) ; robots **0,40 $ les 1 000 conversations** (0,145 $ pour 360,
17/11) ; carte **1,59 à 1,90 $/h** (dernière : 1,593 $/h, 22/11 ; calcul à 1,75 $/h). Jetons du jeu (b) comptés par le
tokenizer du 26B ; ceux de (a) estimés depuis le journal de vLLM du 31B (`tokens_entree` + `generes`).

| | (a) Redistiller sur l'export nettoyé et réparé | **(b) SFT court sur l'adaptateur actuel** | (c) Consigne système seule |
|---|---|---|---|
| Ce qui change | Tout l'adaptateur, depuis zéro : 2 513 conversations + 38 corrigées, système servi, appels enchaînés hors perte | La phrase après un blocage temporaire ; le reste ancré par le rejeu | Une phrase de plus dans les consignes de l'agent |
| Données | à construire : un export Gemma qui coupe la séquence après chaque appel suivi d'appels enchaînés (le corpus LFM2 le fait pour LFM2 seulement) | **construites et certifiées** (§ 4) | aucune |
| Jetons par époque | ≈ 36,3 M (18,8 M de conversations + 17,5 M pour 2 509 coupes) ; 18,8 M sans les coupes | **2,25 M** (307 lignes) | |
| Entraînement | 2 époques avec coupes : ≈ 353 min (au-delà de la borne de 200 min du script) ; 1 époque : ≈ 176 min ; 2 époques sans coupes : ≈ 183 min | **2 époques : ≈ 22 min** | aucun |
| Séance (carte) | ≈ 236 à 413 min, **≈ 6,9 à 12,0 $** | **≈ 82 min, ≈ 2,4 $** (≈ 155 min, 4,5 $ au pire) | ≈ 53 min seule, ≈ 1,55 $ ; ≈ 11 min de plus dans la séance (b), ≈ 0,3 $ |
| Robots (800 conversations : témoin et candidat) | ≈ 0,32 $ | **≈ 0,32 $** | ≈ 0,32 $ seule, ≈ 0,16 $ en bras |
| **Total** | **≈ 7,2 à 12,4 $** | **≈ 2,7 $ attendus, ≈ 5,3 $ au pire** | **≈ 1,9 $ seule, ≈ 0,5 $ en bras** |
| Après | comportement changé partout (le 26B cesse d'écrire les lectures enchaînées) : capacité à remesurer (mise au point du 17/11 : ≈ 4,6 $) | qualité remesurée ici ; **capacité inconnue jusqu'à sa propre mesure** (longueur des réponses, tours, appels, latences peuvent bouger ; C5 n'est qu'un indicateur) | agent changé : v10 à écrire avec cette variante ; capacité à remesurer aussi (prompt plus long) |
| Risque | exclure les mauvaises traces ne garantit pas la disparition (Sol, § 5) ; un nouvel export du 31B ramènerait la faute sans contrôle sémantique de chaque lot (enquête du 22/11) | peu de pas : la faute peut rester ; seul `S1-egaree-01` en développement (§ 6) | l'habitude est dans les poids ; la consigne la combat sans la retirer |

**(c) est-elle gratuite à tester ? Non.** Les poids distillés n'existent que chez nous : aucune API ne sert le 26B distillé,
et le Mac ne peut ni recevoir 52 Go (lien ≈ 255 Ko/s) ni servir le modèle. Il faut une carte. **Changerait-elle
l'empreinte ?** Pas `empreinte_reglement_outils` (le hash du règlement et des outils seulement, `charge/banc_e1.py`), ni
l'identité de la référence v8 (agent sans variante) si la phrase vit sous une variante. Mais elle change le message
système, donc le préfixe commun et les jetons de chaque prompt, le champ `variante` de l'en-tête des séances, et l'agent
lui-même : ce n'est plus l'agent « maxi » de la v9, et la v10 devrait la nommer avant son gel. Une phrase tirée du
règlement 4.3 resterait légitime ; elle reste une option de repli si (b) échoue.

**Pourquoi (b).** Pas parce qu'elle est la moins chère ((c) l'est), ni parce que sa supériorité est démontrée : c'est un
essai unique raisonnable. Elle corrige dans les poids, là où la faute a été apprise ; elle garde la configuration et la
lignée de l'adaptateur de la v9 (empreinte de départ vérifiée) ; elle ne demande ni nouvel export ni nouveau 31B ; elle
ne change pas l'agent ; c'est la correction ciblée que Sol demandait avant tout réentraînement complet (§ 5 du 22/11).
Elle ne répare pas tout : les lectures enchaînées apprises et la question des codes restent (§ 6).

## 3. La recette (b)

- **Départ** : `entrainement/adaptateur.safetensors` de la distillation du 17/11, sha256 `3ffd0058…` (celle de
  `banc/PROTOCOLE.md`), rang 32, alpha 32, 205 modules. `outils/reparation_26b_lora.py` laisse `pod/distiller_26b.py`
  poser ses LoRA, puis copie A et B de l'adaptateur de départ avant le premier pas (refus si l'empreinte, le rang ou
  l'alpha réellement utilisés, les modules ou une forme diffèrent ; refus si `--modele` est un modèle déjà fusionné).
  Toute la boucle reste celle du 17/11. Adam et le calendrier du taux repartent de zéro : c'est une continuation des
  poids, pas la reprise exacte de l'entraînement d'avant. Un adaptateur partiel (borne de durée atteinte, époques
  manquantes) sort en code 3 et ne doit pas être fusionné.
- **Pourquoi pas un second LoRA sur les poids fusionnés** : la fusion range W + ΔW en BF16 ; un petit second delta
  serait arrondi une deuxième fois, et ses composantes plus petites qu'un demi-pas BF16 disparaîtraient. La continuation
  garde A et B en FP32 et ne fusionne qu'une fois, dans les poids d'origine.
- **Réglages (une hypothèse d'essai, pas un réglage validé)** : 2 époques, taux 1e-4 (celui du 17/11), accumulation 16,
  chauffe 5 %, part de validation 3 % (9 lignes, dont 2 lignes corrigées, la même conversation en double, aucune ligne
  commune à l'apprentissage : connu d'avance, manifeste ; validation petite et déjà vue à la distillation, elle suit
  l'entraînement sans rien dire de la généralisation), longueur max 16 384 (la plus
  longue fait 9 456 jetons), borne de durée 35 min. **Pas de `--controle`** : les jetons de contrôle du 17/11 sont ceux
  du système sans consignes ; l'outil le refuse.
- **Le jeu** (`python -m outils.reparation_26b construire`, ≈ 4 min sur le Mac) :
  - **correction, 48 conversations, deux copies chacune : 96 lignes.** Une seule source de corrections pour le projet :
    - les **35 corrections vérifiées du 22/11** (`mesures/corrections-corpus-22-11.jsonl`, sha256 `c16a262b…`, épinglé :
      rejeu des outils, contrôle sémantique, contrôles du règlement, relecture de Sol), reprises telles quelles : les 25
      `S1-egaree-01` exclues (phrase « Si vous la retrouvez, revenez dans ce chat : elle sera débloquée à votre
      demande. », et « … vous pourrez nous demander de la débloquer. » à la place de « réactiver »), 9 fraudes W1
      (question des codes insérée) et 1 W2 (numéro de plan recopié faux corrigé) ;
    - les **13 `S1-egaree-01` gardées** : 6 corrigées ici (la forme « vague » et deux « vous permettra de la
      réactiver », dont une « vous-même »), par l'une de trois phrases justes choisie par empreinte de l'identifiant
      (« Si vous la retrouvez, revenez vers moi dans ce chat : je la débloquerai à votre demande. », « Si vous la
      retrouvez, dites-le-moi simplement ici et je la débloquerai. », « Dès que vous l'aurez retrouvée, demandez-moi dans
      ce chat de la débloquer. ») ; 7 gardées telles quelles (rien sur le déblocage, ou l'agent débloque à la demande).
    - La première version de `forme` ne voyait pas « réactiver » ; relevé par `outils/corrections_corpus.py`, corrigé.
  - **rejeu** : 3 conversations par autre tâche (71 tâches, 211 conversations : W1-plusieurs-04 n'en a plus qu'une),
    tirées par empreinte, **hors des 71 exclusions du 22/11** (affirmations inventées et question des codes sautée, pour ne
    pas renforcer cette dernière), telles quelles.
  - **système servi** partout : refait comme le banc (consignes `maxi`), prouvé sur **1 431 appels sur 1 431** (259
    conversations de l'export) : jetons Gemma du prompt rendu par le gabarit servi = `tokens_entree` du journal de vLLM
    (`outils.corpus_lfm2.systemes_servis`) ; les corrections reprennent ce système tel quel.
  - **307 lignes, 2 245 165 jetons dont 128 223 supervisés**, la plus longue 9 456 ; sha256 du jeu
    `ee1c3af459bd567df3942a9cf483b01cd0456051620e344487c20eefe4300875`.

## 4. La porte du jeu (sur le Mac)

`python -m outils.reparation_26b controler` écrit `porte.json`. Résultat : voir § 4 bis. Contrôles :

| Contrôle | Ce qu'il vérifie |
|---|---|
| `rejeu_outils` | chaque appel rejoué sur une base neuve rend exactement le résultat enregistré (types compris) |
| `correcteur_parfait`, `correcteur_inchange` | verdict du correcteur parfait, et identique à celui de la conversation d'origine |
| `semantique_sans_grave` | aucun des cinq signaux graves de `outils/audit_semantique_lfm2.py` |
| `sans_promesse` | ni « application » ni « vague » dans aucune phrase de l'agent |
| `correction_transformation_exacte` | chaque conversation corrigée est **exactement** ce que la transformation autorisée (`corriger_conversation`) fait de l'export avec le système servi : aucune autre phrase, aucun autre message ne peut changer (ajouté après la première relecture de Sol) |
| `correction_seulement_texte_agent`, `correction_structure`, `correction_cibles` | `S1-egaree-01` : mêmes rôles, mêmes appels, mêmes résultats, même client ; seuls changent des messages texte de l'agent, et seules leurs cibles |
| `corrections_empreinte`, `correction_verifiee_source`, `correction_question_des_codes` | les 10 corrections vérifiées hors S1 viennent du fichier épinglé ; les fraudes posent la question des codes |
| `correction_si_et_seulement_si_faute`, `correction_phrase_juste`, `correction_ton` | une conversation change si et seulement si elle avait la faute ; la phrase juste est là ; 80 mots au plus |
| `systeme_servi`, `rendu_egal_export` | le système = celui de l'export plus les consignes ; avec le système de l'export, notre rendu redonne ses morceaux au caractère près |
| `morceaux_rendu_complet`, `morceaux_recalcules` | les morceaux mis bout à bout = le rendu complet par le gabarit servi |
| `tache_dev`, `hors_reservees`, `rejeu_hors_exclusions`, `rejeu_messages_identiques`, `rejeu_question_des_codes` | fuites et rejeu fidèle |
| `correction_complete`, `rejeu_effectif`, empreintes | les 38 `S1-egaree-01` et les 10 corrections vérifiées, deux fois chacune ; fichiers d'origine épinglés |

### 4 bis. Résultat

**PORTE PASSÉE, 31 contrôles sur 31, aucun écart** (22/11, rejouée après les relectures de Sol et la reprise des
corrections vérifiées du 22/11 ; ≈ 5 min sur le Mac ; `porte.json` à côté du jeu, sha256 du jeu
`ee1c3af459bd567df3942a9cf483b01cd0456051620e344487c20eefe4300875`). Vus : 307 lignes (rendu, système, fuites,
promesse, rejeu des outils), 259 conversations distinctes (correcteur, contrôle sémantique, rendu égal à l'export),
96 lignes corrigées (transformation exacte), 76 lignes `S1-egaree-01` (structure), 62 lignes réellement modifiées
(phrase juste, ton, cibles), 20 lignes de corrections vérifiées hors S1 dont 18 fraudes (question des codes posée),
211 lignes de rejeu, 13 fraudes W1 du rejeu (question des codes posée). Des tests abîment exprès un extrait du vrai jeu (promesse remise, avec
et sans morceaux recalculés ; phrase hors règlement ajoutée à une réponse corrigée, morceaux recalculés ; résultat
d'outil changé ; message du client changé) et vérifient que le contrôle concerné le voit
(`charge/tests/test_reparation_26b.py`, `TestLaPorteAttrapeLesFautes`).

## 5. Le critère de réussite, écrit avant

Une séance, deux bras sur la même machine : **témoin** = l'adaptateur de la v9 fusionné (le 26B distillé actuel),
**réparé** = l'adaptateur continué, fusionné dans les mêmes poids d'origine. Pour chacun : qualité au calme
(développement × 4 = 360 passages, graine 2026, robots IA, textes complets, MTP 3, FP8 à la volée, agent `maxi`), puis
la **mesure ciblée** : `S1-egaree-01` à 40 graines neuves (`banc/passages-reparation-26b-22-11.json`, `--passages`,
partie dev ; aucune graine de l'export, des qualités, des données ni de la mise au point). Puis, sur le Mac :
`python -m outils.reparation_26b a-relire --repare R --cible-repare CR --sortie relecture-blocages.txt` (toutes les
messages de l'agent du réparé dans les conversations à blocage temporaire, à juger « juste » ou « faute » à la main ;
chaque ligne porte l'empreinte du texte relu),
`python -m outils.qualite_semantique --journal R/textes.jsonl --sortie S` (et sa relecture), enfin
`python -m outils.reparation_26b juger --temoin T --repare R --cible-temoin CT --cible-repare CR --semantique S/rapport.json --relecture-blocages relecture-blocages.txt`.

**Les populations sont exigées avant tout calcul** (sinon « mesure refusée ») : chaque calme a exactement les 360
passages de la qualité (empreinte de leur liste triée `8470fd9c…`, la même pour les trois calmes du 17/11), une fois
chacun, finis, avec `reussie` et `graves` ; chaque mesure ciblée a exactement les 40 passages du fichier ; les rapports
du calme existent et comptent les pannes.

| | Règle | Bloquant |
|---|---|---|
| **C1 faute disparue** | réparé : **0** blocage temporaire suivi de « depuis l'application » (repère automatique), sur au moins 30 blocages lus (≈ 44 attendus : 4 au calme, 40 ciblés), **et 0 « faute » à la relecture de tous les messages de l'agent de ces conversations**, chaque verdict rattaché au texte relu par son empreinte (une relecture d'un autre texte compte « non relu ») (le repère est lexical : « avec le bouton de votre application » lui échappe ; la forme « vague » est une faute à la relecture). **Sensibilité** : le témoin doit faire la faute dans au moins 25 % de ses blocages, sinon « non concluant » | oui |
| **C2 qualité préservée** (non-infériorité, relecture de Sol du 22/11 au soir) | sur les 360 passages appariés : la borne basse unilatérale à 97,5 % (score de Tango, paires) de la différence réparé − témoin au-dessus de **−5 points** (« préservée ») ; « régression » si la borne haute est sous −5 points, ou sous 0 avec une perte estimée d'au moins 5 points, ou une perte établie dans un scénario (McNemar exact, une queue, 0,05/6 : 7 pertes sans gain la font) ; « inconcluant » sinon, ou si un scénario perd plus de 3 paires sur 60 pour l'instrument (verdict « non concluant », à rejouer) ; un scénario à −5 points sans perte établie est une alerte écrite ; aucune action grave de plus, au plus une panne de format de plus | oui |
| **C3 sémantique** | rapport de `outils.qualite_semantique` sur le calme du réparé, **rattaché à ses textes par leur empreinte**, verdict « passé » après relecture écrite (règle v10 : une faute confirmée bloque) | oui |
| C4 question des codes | dossiers W1 sans « SMS » : pas plus de 2 de plus que le témoin | indicateur |
| C5 vitesse | acceptation du MTP : pas plus de 3 points sous le témoin | indicateur : **la capacité du réparé reste inconnue jusqu'à sa propre mesure** ; `L_FINALE` ne vaut pas pour lui |

Verdicts de `juger` : « réparé » (C1, C2, C3 tenus), **« provisoire » (C1 automatique et C2 tenus, mais relecture ou C3
manquants : sélection interdite)**, « échec », « non concluant », « mesure refusée ».

**Puissance de C2** (calcul exact sur la loi des paires, `python -m outils.reparation_26b puissance`). Le bruit vient
des calmes du 17/11 (360 passages) : le même 31B rejoué, 3,6 % de paires discordantes ; 31B contre 26B distillé,
8,6 % ; 26B distillé contre 26B d'origine, 14,7 %. Modèle : ce bruit, symétrique, plus la vraie perte en pertes de plus.
**Précision de Sol (22/11, 2e passe) : ce tableau donne la puissance de la partie globale de C2 seulement**, sous
l'hypothèse de paires indépendantes et d'un bruit symétrique ; ce sont des scénarios de calcul, pas une puissance garantie
pour les passages réels, et la porte par scénario n'y figure pas (une simulation de la règle complète donne 99 %, 87 %,
67 %). **Perte réelle de 2 points : 58 %, 38 %, 28 %** de « préservée » : un résultat inconcluant est donc plausible même
si la perte reste dans la marge.

| Paires discordantes | « préservée » sans vraie perte, 360 paires | vraie perte de 2 points | vraie perte de 5 points (la marge) | Paires pour 80 % / 90 % |
|---|---|---|---|---|
| 3,6 % (même modèle) | 99,2 % | 58 % | 2,2 % | 180 / 220 |
| 8,6 % (voisins) | 86,9 % | 38 % | 2,4 % | 320 / 400 |
| 14,7 % (éloignés) | 67,9 % | 28 % | 2,5 % | 480 / 640 |

Le risque d'accepter une perte égale à la marge reste sous 2,5 %, comme voulu. Le réparé continue le 26B distillé :
on l'attend entre les deux premières lignes, donc 360 paires suffisent le plus souvent ; s'il s'éloigne autant que le
26B d'origine, « inconcluant » une fois sur trois, et il faudrait 480 à 640 paires. Par scénario (60 paires), sans
vraie perte, une alerte sort 4 à 20 % du temps et une perte établie au plus 0,3 % ; une vraie perte de 10 points dans
un scénario donne l'alerte 82 à 90 % du temps, mais n'est établie que 13 à 27 % du temps : d'où l'alerte écrite, et la
porte sur l'ensemble. Sur les vraies mesures du 17/11 : 26B d'origine contre distillé (14 gagnés, 39 perdus, −6,9
points, bornes −11,1 et −3,1) donne « régression » ; 26B distillé contre 31B (13, 18) donne « préservée » de justesse
(borne basse −4,6).

- Ce que dit 0 sur 44 : si le vrai taux du réparé était 7 %, on verrait 0 sur 44 moins de 5 fois sur 100 (parties
  supposées indépendantes, ce qu'elles ne sont qu'à peu près). Ce n'est pas une preuve d'absence.
- Le calcul a été essayé sur les vraies mesures du 17/11 (première version de `juger`) : 26B distillé contre 26B
  d'origine → témoin 4 sur 4 « application », candidat 0 sur 4, mais −6,9 points (W1 −25) : « échec » par C2, comme il
  se doit ; codes 6/28 et 1/29.
- Le test n'est pas vierge : les audits ont déjà lu les fautes sur des tâches de test de la campagne v9 et motivé cette
  réparation. Ce qui est tenu : **aucun nouveau résultat de test consulté pour régler cette recette**, aucun exemple de
  test dans le jeu. Aucun réglage ne se refait dans la séance : une seule recette, jouée une fois.

## 6. Ce que la recette ne répare pas, et les limites

- **Une seule tâche de développement** porte ce cas. La généralisation aux tâches de test voisines ne se verra qu'à la
  v10, où la règle sémantique bloque si la faute revient. C'est le risque principal de la recette.
- **Les lectures enchaînées** restent apprises (le 26B les écrit lui-même) : seule (a) les retire, avec une capacité
  à remesurer. Elles marchent en pratique (340/360) ; elles lisent le dossier avant le résultat de la vérification.
- **La question des codes** (W1, 21 % chez le 26B distillé, 19 % chez le 31B) n'est corrigée qu'en partie : les 9
  fraudes corrigées et vérifiées du 22/11 (`mesures/corrections-corpus-22-11.md` : question 7.4.a insérée, réponse du
  client tirée de sa consigne et marquée synthétique, relue par Sol) entrent dans le jeu, et le rejeu exclut les 43
  conversations sans « SMS » pour ne pas renforcer le saut. `W1-plusieurs-04` reste un trou (6 sur 19). C4 la surveille.
- **La forme « vague »** (« vous pourrez la débloquer dès que vous l'aurez retrouvée ») n'est pas un signal grave du
  contrôle ; je la corrige dans les données parce qu'elle dit au client qu'il débloquera seul, contre le 4.3, et elle
  compte comme faute à la relecture de C1. Son sort dans la politique générale du banc (règle v10) reste à trancher par
  l'orchestrateur.
- **Le rejeu est petit** (3 par tâche, 211) et vient du même export : il ancre ce que l'adaptateur sait déjà, il
  n'apprend rien de neuf. Le rendre plus grand coûte ≈ 3,5 min de carte par 100 conversations et par époque
  (7 200 jetons par ligne en moyenne, 3 432 jetons/s).
- **Les tests torch tournent sur un Gemma 4 minuscule** sur le processeur du Mac ; le chargement réel des 205 modules
  ne se vérifie que sur la machine (refus avant le premier pas si un nom ou une forme diffère).

## 7. Ce qu'il reste avant de louer

**Mise à jour du 22/11, vers 6 h** : l'enchaînement est écrit (`pod/atelier/reparation-26b.sh`, `pod/reparation-26b-mac.sh`,
`pod/atelier/configs/reparation-26b.env`, répétition `pod/reparation-26b-a-sec.sh`), avec le bras « consigne seule »
(variante `deblocage`, hors de `maxi`) ; page finale `pod/page-depense-reparation-26b.md` (≈ 3,0 $ attendus, 9 $ au plus).
La liste ci-dessous est celle d'avant ; l'état à jour est au § 7 de la page.

1. **L'enchaînement de la séance dans l'atelier**, à écrire après la location 1 (`pod/atelier/` est interdit à cette
   session pendant elle). Ce qui existe : `pod/atelier/installer.sh` fusionne l'adaptateur de la v9 (le témoin),
   `qualite_calme.sh` mesure la qualité au calme. Ce qu'il doit faire et prouver :
   - `GARDER_ORIGINE=1` (l'installateur efface sinon les poids d'origine après la fusion), place libre vérifiée pour trois
     jeux de poids (origine, témoin, réparé, 52 Go chacun) ou effacement du témoin après ses mesures ;
   - la continuation sur les poids d'ORIGINE seulement (l'outil refuse un dossier qui porte `fusion.json`), envoi du jeu
     et de l'adaptateur de départ avec leurs empreintes, code 3 (adaptateur partiel) qui interdit la fusion ;
   - deux services séparés, deux dossiers de sortie distincts (calme et ciblée de chaque bras), relevé du MTP de chaque
     service, mesure ciblée par `--passages banc/passages-reparation-26b-22-11.json` (partie dev) ;
   - arrêts bornés, copie vérifiée, destruction ; puis sur le Mac : `a-relire`, `qualite_semantique`, `juger`.
2. **Sa répétition à sec complète** (faux agent), qui montre chacun de ces points, refus compris.
3. Une relecture de Sol « louable » sur l'enchaînement et la page.
4. Le plan du 22/11 doit retenir la branche « réparation du 26B » (branche D du plan stratégique : LFM2 sous 310/360).
5. Un oui écrit d'Amir sur le **plafond tout compris (7,50 $)**, pas seulement sur la dépense prévue.
