# Relecture des conversations par modèle : rapport de décision (22/11/2026)

> 0 $, rien loué. Écrit à 13 h 20. Méthode : chaque conversation lue par un lecteur Sonnet, puis chaque faute relue par un contradicteur Opus. Le correcteur du banc, lui, ne juge que l'état final.
> Sources : `~/.cache/agent-sous-charge/etiquetage-modeles/` (`verdicts-correcteur.json`, `etiquettes/`, `lots/`, `CONSIGNE.md`). Liste des 240 fautes confirmées de LFM2 : `~/.cache/agent-sous-charge/etiquetage-modeles/fautes-confirmees-lfm2sft.json` (hors dépôt).

## La conclusion en trois phrases

1. **LFM2 entraîné (location 1) n'est pas portable en v10** : 133 conversations sur 360 ont une faute confirmée, et 48 des 272 « réussies » en cachent une.
2. **Pour le 26B distillé et le ×14,2, la relecture n'est pas faite** : seuls les 12 lots de LFM2 sont étiquetés, 0 lot sur 162 pour les cinq autres sources. Ce qu'on sait du 26B vient du contrôle par mots du matin, qui est un plancher.
3. **À faire d'abord, sans dépenser** : finir la relecture du 26B distillé et de la campagne v9, et corriger trois défauts de l'outil de réparation. Ensuite seulement louer.

## 1. Qualité sémantique de chaque modèle

### Ce qui est mesuré

| Source | Conversations | Réussies au correcteur | Lues | Avec faute confirmée | Réussies qui cachent une faute |
|---|---|---|---|---|---|
| LFM2 entraîné, location 1 (`lfm2sft`) | 360 | 272 | 360 | **133 (36,9 %)** | **48 sur 272 (17,6 %)** |
| 26B distillé, qualité 17/11 (`g26dist`) | 360 | 340 | 0 | inconnu | inconnu |
| 31B professeur (`g31`) | 360 | 345 | 0 | inconnu | inconnu |
| 26B d'origine (`g26base`) | 360 | 315 | 0 | inconnu | inconnu |
| Campagne v9, machine A (`v9a`) | 655 | 283 (32 sans verdict) | 0 | inconnu | inconnu |
| Campagne v9, machine B (`v9b`) | 710 | 320 (19 sans verdict) | 0 | inconnu | inconnu |

Les lots des cinq dernières sources sont prêts (`lots/`), mais aucun fichier d'étiquettes n'existe pour elles à 13 h 16.

### LFM2 entraîné, en détail (mesuré)

- Le lecteur Sonnet a signalé 139 conversations (117 graves, 22 douteuses). Le contradicteur Opus en a confirmé 133, avec 240 fautes. 6 signalements sont tombés.
- Croisement avec le correcteur : 272 réussies, 85 échouées, 3 sans verdict.
  - 48 réussies ont une faute confirmée.
  - 85 des 88 non réussies ont une faute confirmée.
  - **224 conversations sur 360 (62,2 %) sont à la fois réussies et sans faute confirmée.** C'est le vrai score de LFM2, contre 75,6 % au correcteur.
- Les 240 fautes par classe : décision fausse 73, fait inventé 51, procédure manquée 49, appel suspect 27, chiffre faux 21, capacité inventée 11, autre 8.
- Dans les 48 réussies fautives, la classe qui domine est le fait inventé (20 conversations), puis la procédure manquée (14), la décision fausse (8), le chiffre faux (8), la capacité inventée (7). Le correcteur laisse donc surtout passer ce que l'agent **dit** en trop.
- Par scénario (60 conversations chacun) :

| Scénario | Réussies | Avec faute confirmée | Dont réussies au correcteur |
|---|---|---|---|
| S1 carte | 43 | 26 | 9 |
| S2 virement | 55 | 10 | 5 |
| S3 plafond | 45 | 20 | 5 |
| W1 fraude | 41 | 23 | 4 |
| W2 crédit | 49 | 26 | **18** |
| W3 litige | 39 | 28 | 7 |

W2 est le scénario où le correcteur trompe le plus : 18 conversations validées avec une faute, presque toutes un faux motif donné au client alors que le transfert est juste.

### Les trois modèles Gemma : ce qu'on a, faute de relecture

Mesuré ce matin par le contrôle par mots (`mesures/audit-semantique-26b-22-11.md`), sur les mêmes 360 conversations :

| Modèle | Réussies | Conversations avec signal grave du contrôle |
|---|---|---|
| 31B professeur | 345 | 0 |
| 26B d'origine | 315 | 11 (chiffres et copies) |
| 26B distillé | 340 | 4 (promesse « depuis l'application », toutes jugées réussies) |

**Ce contrôle est un plancher, pas une mesure.** Sur LFM2, il avait signalé 12 conversations et la relecture en confirme 133. Il voit les chiffres et la promesse d'application, pas les décisions fausses ni les procédures sautées. Le taux réel de faute du 26B distillé est donc inconnu. Je ne l'extrapole pas depuis LFM2 : les fautes de LFM2 sont surtout des décisions fausses, que le 26B fait beaucoup moins (20 échecs au correcteur contre 88).

## 2. Le ×14,2 officiel tient-il encore ?

- **Mesuré, et ça tient** : le débit (au moins 19 680 clients/h sur deux machines) et la qualité au sens du protocole v9, c'est-à-dire le correcteur du banc. Rien dans la relecture ne touche ce chiffre.
- **Mesuré, et ça gêne** (audit du matin) : dans la campagne v9, le 26B distillé promet « vous pourrez la débloquer depuis l'application » dans 19 blocages temporaires sur 40 (7 graines). 16 de ces parties sont jugées réussies. En fraude W1, 49 dossiers sur 311 sont ouverts sans le mot « SMS » dans les messages de l'agent (indicateur approché de la question des codes sautée).
- **Inconnu** : la part des conversations de la campagne avec une faute confirmée par lecture. Les 1 365 conversations de `v9a` et `v9b` ne sont pas lues.
- **Avec la règle adoptée ce matin** (`banc/amendement-qualite-semantique-22-11.md` : une faute grave confirmée bloque), le 26B distillé tel qu'il est serait « bloqué ». Le ×14,2 ne passerait pas la règle de la v10.

**Ce qu'il faut dire publiquement** :
- Garder le chiffre, avec sa définition exacte : « ×14,2, agent conforme au correcteur du banc, qui juge l'état final des dossiers ».
- Ne pas écrire « sans faute » ni « qualité tenue » sans cette précision.
- Dire la limite trouvée : en relisant les textes, l'agent distillé promet au client une action qui n'existe pas dans environ un blocage temporaire sur deux. Le correcteur ne le voit pas.
- Annoncer que la v10 ajoute un contrôle des textes comme condition.
C'est honnête, et c'est aussi la meilleure histoire pour la vidéo : le banc validait, la lecture a trouvé.

## 3. Les fautes qui reviennent, et ce qui les traite

Tout ce tableau vient de LFM2 entraîné (133 conversations fautives). « n sur m » = conversations fautives sur conversations de la tâche.

| Faute qui revient | Où (mesuré) | Vue par le correcteur ? | Ce qui la traite |
|---|---|---|---|
| Vol : la revue des opérations (règle 4.5) n'est jamais faite | `S1-vol` 8 sur 8, `S1-volfraude` 4 sur 4 | oui, toutes échouées | Corpus : exemples avec la revue. Consigne : une phrase « vol = revue obligatoire ». |
| Faux motif donné au client alors que la décision est juste (seuil de 1 500 € ou 150 € inventé, « aucun impayé donc pas de report ») | `W2-vulnerable` 9 sur 12, `W2-contentieux` 5 sur 8, `S3-anciennete` 4 sur 4 | **non** : 17 de ces 18 sont réussies | Consigne : « nommez la condition qui manque, telle que l'outil la rend ; aucun seuil qui n'est pas au règlement ». |
| Demande au-dessus de la limite : l'agent accepte ou transfère au lieu de proposer le maximum (règles 9.3, 6.3, 6.5) | `W2-reportmax` 6 sur 8, `S3-duree` 4 sur 8, `S3-maxrefuse`, `S3-maxaccepte` | oui pour la plupart | Corpus : ces tâches sont minces. Consigne : « au-delà de la limite, proposez le maximum ». |
| Condition non remplie mais action faite (carte bloquée, ancienneté) | `S3-bloquee` 4 sur 4 | oui | Corpus. |
| Double débit traité comme une fraude, carte bloquée à tort (règle 8.1) | `W3-doublon` 6 sur 8 | oui | Corpus. |
| Code communiqué : carte commandée et dossier ouvert au lieu de bloquer et transférer (7.4.a) | `W1-codepartage` 4 sur 4 | oui | Corpus. |
| Question des codes jamais posée avant le blocage pour fraude | `W1-plusieurs`, `W1-partielle` (6 sur 8 chacune, toutes fautes confondues) | en partie | Corpus (le 31B la saute aussi dans 19 % des cas : nettoyer l'export). Indicateur C4 de la réparation. |
| Erreur d'outil mal lue : l'agent dit « impossible » alors que l'action a réussi, ou abandonne | `W1-plusieurs`, `W1-partielle`, `S1-vol-03` | en partie | Consigne : « après une erreur, relisez les résultats déjà rendus, corrigez l'argument, réessayez ». |
| Identifiant inventé dans un appel (`OP-12345`, `CB-1038`, `VIR-123456789`) | `S1-volfraude`, `W1-alerte-03`, `W1-plusieurs-02` | oui | Corpus, et un garde-fou de code : refuser un identifiant jamais rendu par un outil. |
| Blocage temporaire avec durée ou canal inventés (« 30 jours », « 3 jours », « réactiver via l'application ») | `S1-egaree` 4 sur 4 | **non** : 4 réussies | **Corpus** : la promesse vient de l'export du 31B (25 sur 38). C'est aussi la faute du 26B distillé, donc **la réparation du 26B** la vise. |
| Déménagement : renvoi en agence ou vers un « service client », carte perdue jamais bloquée | `S1-demenage` 8 sur 8 | la moitié | Consigne : « adresse = application, rubrique Profil ; bloquer d'abord ». |
| Crédit provisoire : « supérieur à 150 € » dit pour un montant inférieur | `W3-montant`, `W3-nonrecu-petit`, `W3-pascontacte` | en partie | **Banc** : le champ `credit_provisoire_possible` est trompeur (outils.py:274, trouvé ce matin). À corriger avant la v10. |
| Virement rejeté : délai inventé, date passée présentée comme future | `S2-rejete` 5 sur 8 | 1 réussie | Consigne : « donnez la date rendue par l'outil, rien d'autre ». |

Lecture d'ensemble :
- **La consigne** traite ce que l'agent dit en trop (faux motifs, délais, renvois en agence). C'est le moins cher et c'est là que le correcteur est aveugle.
- **Le corpus** traite les décisions fausses sur des tâches précises. Le corpus v2 ne change que 5 tâches (au mieux 281 sur 360 d'après `qualite-lfm2-sft-22-11.md`) : il ne suffira pas.
- **La réparation du 26B** ne traite qu'une faute, la promesse d'application. Elle ne dit rien des autres tant que le 26B n'est pas relu.
- Estimé, pas mesuré : aucune de ces corrections n'a été essayée. Leur effet est inconnu.

## 4. Défauts de code à corriger, par ordre

Tous retenus par deux votes sur deux. Les doublons de la relecture sont regroupés.

### Avant la réparation du 26B (la prochaine location probable)

1. **Le critère C2 par scénario tombe sur le seul bruit** (`outils/reparation_26b.py:505`). Vérifié sur les deux calmes de la v9, même modèle : W2 à −8,33 points, donc « échec » sans aucun changement de poids. Tant que ce n'est pas corrigé, le verdict de la réparation ne veut rien dire. Correction : marge tirée du bruit mesuré, ou témoin rejoué.
2. **Le compteur du C1 se trompe dans les deux sens** (`outils/reparation_26b.py:84`). Il compte comme faute « elle ne peut pas être débloquée depuis l'application », la bonne réponse que la consigne pousse à écrire. Il laisse passer la fausse promesse si elle contient « chat ». Correction : lire la négation, ou juger le C1 sur la relecture.
3. **La consigne « deblocage » contredit le règlement** (`mcp_banque/banque/variante.py:43`) : elle dit que le seul geste du client dans l'application est le changement d'adresse, alors que 7.4.a cite la validation d'un paiement. À réécrire avant de mesurer le bras.
4. `juger` plante sans verdict sur des arguments illisibles de `bloquer_carte` (`reparation_26b.py:140`).
5. Test de chaleur impossible : la machine reste allumée à vide, environ 5,4 $ (`pod/reparation-26b-mac.sh:73`). La détruire comme dans le cas « chaude ».
6. `VARS_EN_PLUS` pas refusé hors de l'à sec : peut lever le plafond des robots (`reparation-26b-mac.sh:38`).
7. À la reprise, la mesure ciblée du bras consigne n'est jamais refaite (`pod/atelier/reparation-26b.sh:124`).
8. `essai_a_sec` étiquette « deblocage » sans ajouter la phrase (`mcp_banque/banque/agent.py:82`).

### Avant toute location v10

1. **Calme et calme ciblé marqués « faits » à tort** (`pod/atelier/campagne-v10.sh:208`, `:209`, `:226`). Les conversations tombées pour le robot sont comptées comme des échecs de l'agent, et les textes ne sont pas comptés. Conséquence : toute la campagne payée (18 à 36 $ de robots par machine) pour un résultat non publiable. Correction unique : écarter `resultat == instrument`, exiger autant de textes que de conversations.
2. **Un palier est admis sur un temps qui n'existe pas** (`campagne-v10.sh:320`) : l'atelier ferme 5 min avant `fin_seance` et le moteur peut durer 65 min, contre 57 exigées. Un palier tué en plein vidage, robots perdus, et l'autre machine arrêtée. Correction : ajouter `FERMETURE_S`, porter l'estimation à 65 min.
3. **Aucun test de chaleur en charge** (`pod/campagne-v10-mac.sh:127`), alors que la page le compte. La règle du 19/11 n'est pas tenue.
4. **Tous les refus du lanceur tombent après la location des deux H100**, sans mode `--verifier` (`campagne-v10-mac.sh:56`). Et le contrôle git ignore les fichiers non suivis (`:109`) : utiliser `git status --porcelain`.
5. **Une relance tardive du lanceur arrête l'autre machine** (`campagne-v10-mac.sh:157`) : la fin du lanceur est prise pour la fin de la machine.
6. **Le résultat officiel peut sortir d'une copie partielle sans le dire** (`campagne-v10-mac.sh:189`). Ajouter la source au résultat, et refuser « publiable » sans archive vérifiée.
7. Mineurs, à corriger dans la même passe : registre des robots illisible qui repart à zéro (`charge/budget_robots.py:42`) ; `curl` sans limite de temps (`campagne-v10.sh:365`) ; arrêt en code 3 qui laisse la carte allumée 30 min (`:52`) ; échec de l'envoi de l'arrêt non journalisé (`campagne-v10-mac.sh:174`) ; rampe des robots lancée après une demande d'arrêt (`campagne-v10.sh:266`) ; panne de l'outil de capacité prise pour une capacité nulle (`:285`) ; palier tombé pour l'instrument sans la mention « limité par l'instrument » (`charge/campagne_v10.py:426`).
8. Avant le gel du protocole : le texte dit 30 % de marge et des plafonds de 27 $ et 43 $, le code et la page disent 10 %, 34 $ et 55 $ (`banc/protocole-v10-brouillon.md:48`, `:223`).

## 5. Recommandation

**Candidat à porter en v10 : le 26B, réparé.** Pas LFM2 tel qu'il est.

- LFM2 entraîné fait 272 au correcteur et 224 sans faute confirmée. Il est loin de la porte de 310, et encore plus loin en lecture. Il ne redevient candidat que si la location 2 en cours (SFT v2, 3 époques) passe 310 **et** qu'une relecture de ses conversations ne trouve pas le même niveau de faute. Je juge cela peu probable, comme le rapport du matin.
- Le 26B distillé fait 340 au correcteur, avec une faute connue et ciblée. C'est le seul candidat proche. Son niveau réel en lecture est inconnu.

**Ordre des actions** :
1. **Maintenant, 0 $** : faire lire `g26dist` (12 lots), puis `v9a` et `v9b`, puis `g31` et `g26base`. C'est le chiffre qui manque à toutes les décisions de ce rapport. Les lots sont prêts.
2. **En parallèle, 0 $** : corriger les défauts 1 à 3 de la réparation (C2, C1, consigne). Sans eux, la location de réparation rend un verdict faux.
3. **Ensuite** : la réparation du 26B, sur sa page de dépense, avec les critères recalés sur le bruit.
4. **Puis** : la passe de corrections v10 (points 1 à 6), une répétition à sec, et le gel du protocole avec le contrôle sémantique.
5. **Publiquement, dès maintenant** : la formulation du § 2 pour le ×14,2.

Inconnu qui peut changer la recommandation : si la lecture du 26B distillé trouve beaucoup plus que la promesse d'application, la réparation ciblée ne suffit plus et il faut reprendre la distillation avec un export nettoyé.

## Le rapport en 15 lignes

1. Seul LFM2 entraîné est relu : 12 lots sur 174. Les cinq autres sources ne sont pas lues.
2. LFM2 : 133 conversations sur 360 avec faute confirmée (240 fautes), soit 36,9 %.
3. 48 de ses 272 « réussies » cachent une faute. Réussies et propres : 224 sur 360 (62,2 %).
4. Le correcteur laisse surtout passer ce que l'agent dit en trop : faits inventés, faux motifs, capacités inventées.
5. Le pire angle mort est W2 : 18 conversations validées avec un faux motif donné au client.
6. 26B distillé, 31B, 26B d'origine : qualité en lecture inconnue. Le contrôle par mots donne 4, 0 et 11 conversations signalées, et c'est un plancher (12 signalées contre 133 confirmées sur LFM2).
7. Le ×14,2 tient pour le débit et pour le correcteur. Il ne passerait pas la règle sémantique adoptée ce matin.
8. Mesuré en campagne v9 : promesse inventée dans 19 blocages temporaires sur 40, 16 jugées réussies.
9. À dire publiquement : « ×14,2, conforme au correcteur qui juge l'état final », plus la limite trouvée, plus le contrôle ajouté en v10.
10. Fautes qui reviennent : revue après vol sautée, faux seuils, maximum non proposé, erreurs d'outil mal lues, identifiants inventés, durée de blocage inventée.
11. La consigne traite ce qui est dit en trop. Le corpus traite les décisions par tâche. La réparation du 26B ne traite que la promesse d'application.
12. Réparation : trois défauts à corriger avant de louer. Le C2 échoue sur le bruit seul, le compteur du C1 se trompe dans les deux sens, la consigne contredit le règlement.
13. v10 : six défauts importants avant de louer. Calme marqué fait à tort, palier admis sans le temps, pas de test de chaleur, refus après location, relance qui arrête l'autre machine, résultat tiré d'une copie partielle.
14. Candidat v10 : le 26B réparé. LFM2 seulement si la location 2 passe 310 et tient à la lecture.
15. Première action, 0 $ : lire le 26B distillé et la campagne v9, et corriger les trois défauts de la réparation.
