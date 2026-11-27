# Plan stratégique du 22/11/2026 : dépasser ×30 au moindre coût, jusqu'à la mesure officielle v10

> Écrit le 22/11 vers 4 h 15 par la session de stratégie, sur le Mac, 0 $. Rien loué, rien poussé, aucune clé lue.
> La location 1 (SFT de LFM2, `pod/page-depense-sft-lfm2.md`, instance 61899135, échéance 10 h 07) tourne pendant l'écriture : ce plan ne connaît pas son
> résultat et se lit comme un arbre à parcourir quand il arrive.
> Il prolonge `banc/plan-22-11.md` (corrigé par Sol, `banc/relecture-plan-sol-22-11.md`) sans le remplacer.
> Relu par Sol en contradicteur le 22/11 vers 4 h 13 (`banc/relecture-plan-strategique-sol-22-11.md`) ; ses corrections
> sont intégrées et listées au § 7.
>
> Étiquettes : **mesuré** = lu dans un fichier de `mesures/` ; **simulé** = sorti d'un programme sur nos traces ;
> **projeté** = calcul écrit ici à partir de chiffres mesurés, avec son hypothèse ; **hypothèse** = sans chiffre à nous ;
> **inconnu** = rien ne le dit.
>
> Conversion : ×N = clients par minute ÷ 23,08 (référence 1 385 clients/h, `mesures/campagne26-h100-17-11.md` § 1).
> ×30 = 692 clients/min. 615 = ×26,6 ; 659 = ×28,6 ; 707 = ×30,6 ; 963 = ×41,7 ; 1 107 = ×48,0.

## 0. En une page

1. **Aujourd'hui, aucun candidat n'est sélectionnable pour la v10.** Le 26B distillé est bloqué par la règle sémantique
   adoptée le 22/11 (promesse inventée, `banc/amendement-qualite-semantique-22-11.md`), et sa meilleure configuration
   (MPS, ancien runner, épinglage) n'a jamais été notée en qualité. LFM2 n'a aucune qualité mesurée. La qualité est donc
   sur le chemin critique dans toutes les branches, pas seulement la vitesse.
2. **Le seul chemin envisagé au-delà de ×30 avec un grand écart est LFM2 entraîné, et c'est encore une hypothèse** :
   963/min vaudrait ×41,7, mais LFM2 brut a saturé à ce débit (97,1 appels/s servis pendant 52 s seulement, pas un
   palier tenu) ; la projection avec suffix va de 1 250 à 1 780/min. Le 26B plafonne à 615 tenu, 659 une fois sur deux, 707 saturé.
3. **Le 26B n'a pas de chemin identifié vers ×30.** Il faut le réparer (sémantique) et gagner 13 % (de 615 à 692). Le
   seul levier chiffré qui reste, « moins de travail par conversation », donne ×1,03 à ×1,22 au plus et ×1,05 à ×1,15
   en ordre de grandeur plausible (`banc/travail-par-conversation-19-11.md`, « En deux phrases ») : ×30 demande le haut
   de la fourchette, avec des réponses plus courtes sans perte de qualité. C'est un repli vers un officiel d'environ
   ×26, pas vers ×30.
4. **La mesure officielle coûtera plus que les « 12 à 35 $ » du plan** si on garde la forme de la v9 : les robots se
   paient à la conversation, et le débit a doublé ou triplé (projeté § 4.3 : environ 56 à 81 $ à trois paliers sur deux
   machines, 40 à 57 $ à deux paliers). Il faut choisir sa forme avant de choisir le gagnant.
5. **Prochaine dépense recommandée** : rien avant la lecture de la location 1. Ensuite une seule séance de plafond,
   enveloppe de 4 à 7 $ (pas encore un devis : nombre de paliers à écrire dans la page de dépense). Elle compare le
   plafond de LFM2 entraîné à celui du 26B (615), y compris sous 963 si 963 sature. Hors de la branche A, on y greffe
   l'essai des consignes sur le 26B (environ 0,6 $). Détail par branche au § 2.

## 1. Où on en est vraiment

### 1.1 Mesuré
| Fait | Chiffre | Source |
|---|---|---|
| Officiel v9 : 26B distillé, 2 instances, agent maxi, robots et notation, deux machines | au moins 19 680 clients/h, ×14,2, borne basse limitée par le générateur | `mesures/campagne26-h100-17-11.md` § 1 et 2 |
| Qualité au calme du 26B distillé (360 conversations) | 340/360 ; 31B 345 ; 26B d'origine 315 | `mesures/distillation-26b-17-11.md`, repris dans `REPRISE.md` |
| 26B, 2 instances FP8 sous MPS, ancien runner, MTP 3, en rejeu sans robots | 535/min tenu à chaque séance (×23,2) | `mesures/sglang-w4-20-11.md` § 3, `mesures/atelier-xn-19-11.md` § 2 |
| Même montage avec épinglage du préfixe | 615/min tenu 2 fois sur 2 (×26,6) ; 659 tenu puis saturé ; 707 saturé | `mesures/porte0-epinglage-21-11.md`, `mesures/plafond-epinglage-21-11.md` § 3 |
| Réglages vLLM du 26B | MTP 3 et MBT 4 096 à 8 192 sont les optimums ; cache FP8 planté ; MPS à 75 % saturé ; MBT 8 192 infirmé en A/B/B/A | `mesures/atelier-xn-19-11.md` § 2 et 3 |
| SGLang et 4 bits sur le 26B | aucun ne bat la référence ; la carte est limitée par le calcul (700 W) | `mesures/sglang-w4-20-11.md` § 3 |
| LFM2 brut, 3 instances MPS, graphes 512 | saturé à 963/min ; 97,1 appels/s servis pendant 52 s, carte à 640 W et 100 %, puis le routeur à un processus plafonne | `mesures/lfm2-instances-21-11.md` § 3 et 4 |
| Routeur multi-processus | 302 appels/s sans erreur sur banc local (l'ancien : 264 avec 533 erreurs) | `mesures/routeur-local-21-11.md` |
| Fautes du 26B distillé que le correcteur ne voit pas | promesse « depuis l'application » : 4 sur 4 en qualité du 17/11, 19 blocages sur 40 en campagne v9 (7 graines) ; question des codes sautée dans 21 % des fraudes W1 | `mesures/audit-semantique-26b-22-11.md` |
| Corpus LFM2 | porte passée 113/113, 2 513 conversations, 13 519 cibles, 71 conversations du 31B exclues ; `W1-plusieurs-04` réduit à une conversation | `mesures/audit-semantique-corpus-lfm2-22-11.md`, `banc/relecture-plan-sol-22-11.md` § 4 |
| Travail par conversation (v9, 116 255 conversations) | 6,8 appels, 442 jetons générés, 1 017 jetons préremplis calculés (mesurés). Les 0,18 s de carte par conversation sont un modèle calé sur le palier 328, un équivalent de capacité, pas un chronomètre. | `banc/travail-par-conversation-19-11.md`, « Comment le temps GPU est approché » |
| Robots | 51,5 $ en v9 pour 11 paliers à 285 à 328/min, deux qualités au calme et trois tests de capacité réunis (ce total ne donne pas un prix par palier) ; prix unitaire 0,43 m$ par conversation, un palier faisant arriver 25 min de trafic (chauffe 10, fenêtre 15) ; 33,12 appels/s tenus au test de capacité | `mesures/campagne26-h100-17-11.md` § 3 et 4, `pod/page-depense-campagne26-h100.md` § 3 |
| Dépense | projet environ 360,8 $ avant la location 1 ; crédit Vast 10,57 $ le 22/11 vers 2 h 56 | `pod/page-depense-sft-lfm2.md` en-tête |

### 1.2 Simulé
- Suffix sur LFM2, réponses du 31B en jetons LFM2, 3 instances, cache chaud : 3,18 jetons par pas à k = 4, 3,51 à k = 6 ;
  2,96 et 3,22 en comptant la chauffe (`banc/suffix-par-moteur-22-11.md`, conclusion et § 4).
- Suffix sur le 26B, vraies réponses du 26B distillé, 2 instances : 2,04 jetons acceptés par pas à k = 4, 2,36 à k = 6,
  contre 2,19 à 2,22 mesurés pour le MTP 3. Écart dans l'incertitude : MTP gardé (même fichier, § 5).

### 1.3 Projeté
- LFM2 brut carte pleine : environ 916 clients/min à un jeton par pas (97,1 appels/s ÷ 6,37 appels par client ;
  `banc/speculation-lfm2-22-11.md` § 4.1). Ce n'est pas un palier tenu.
- LFM2 avec suffix : ×1,35 à ×1,94 sur ces 916, soit 1 250 à 1 780/min (×54 à ×77), selon le coût de vérification d'un
  pas, inconnu (même fichier, § 4.2).
- Location 1 : environ 6,9 $ attendus, 13 $ au plus ; projet environ 367,8 $ après (`pod/page-depense-sft-lfm2.md` § 3).

### 1.4 Inconnu
- La qualité de LFM2 après SFT, son verdict sémantique, sa vitesse sur ses propres réponses, son acceptation réelle de
  suffix. La location 1 répond aux quatre, jusqu'à 1 107/min seulement.
- La qualité du 26B dans sa configuration à 615/min (MPS, ancien runner, épinglage) : jamais notée. La qualité de la v9
  a été mesurée sans MPS ni épinglage.
- Si une consigne suffit à retirer la promesse inventée du 26B distillé, ou s'il faut le réentraîner.
- Le coût réel d'une tête de spéculation entraînée pour LFM2 et son gain.
- Si les robots (clients simulés chez OpenRouter) tiennent le débit d'une mesure officielle au-delà de 600/min.

## 2. L'arbre de décision après la location 1

Trois lectures à faire dans l'ordre, sur le Mac, à 0 $, avant toute nouvelle page de dépense :
1. **Qualité** : score sur 360, puis verdict sémantique (`outils/qualite_semantique.py`, relecture écrite des alertes).
2. **Vitesse entraînée** : 963 et 1 107 tenus ou saturés, sans puis avec suffix ; CPU par processus du routeur et retard
   du générateur, pour savoir si un « saturé » vient de la carte ou de l'instrument.
3. **Suffix** : jetons par pas mesurés sur la fenêtre chaude, comparés aux 3,18 simulés ; verdict au même débit.

Deux règles de lecture :
- **La vitesse se juge par comparaison de plafonds, pas par le seuil de 963** (Sol). La location 1 ne joue que 963 et
  1 107. Un LFM2 saturé à 963 peut tenir 750 ou 900, donc dépasser nettement le 26B (615). Seul un plafond cherché sous
  963 le dit. LFM2 garde un avantage s'il dépasse le meilleur 26B de plus que le bruit d'atelier (5 %,
  `banc/protocole-atelier-v10.md` § 1) ; l'écart qui justifie de changer de modèle se fixe dans la page de dépense de la
  séance de plafond, avant ses résultats.
- **La qualité** : la porte de poursuite est 310/360 (`pod/page-depense-sft-lfm2.md` § 1). « Proche du 26B » veut dire :
  écart apparié au 26B distillé (340/360) compatible avec la règle de qualité du protocole. L'écart type apparié sur
  90 tâches × 4 passages est d'environ 1,7 point (`banc/PROTOCOLE.md` l. 310). Le seuil exact s'écrit dans le bloc v10
  avant le résultat de la séance suivante, pas ici.

Les sommes ci-dessous sont des **enveloppes, pas des devis** : les quantités qui manquent sont nommées. Chaque page de
dépense devra les reconstituer ligne à ligne, comme `pod/page-depense-sft-lfm2.md` § 3.

| Branche | Issue de la location 1 | Décision | Prochaine dépense | Ce qu'elle tranche |
|---|---|---|---|---|
| **A. LFM2 gagne net** | ≥ 310, proche du 26B, sémantique « passé », 963 tenu | LFM2 devient le candidat v10. Pas de DAgger. Pas d'essai du 26B greffé : il n'a pas d'utilité immédiate. | **Séance de plafond LFM2, enveloppe 5 à 7 $.** Repères mesurés : plafond épinglé 3,57 $ pour quatre passages (`mesures/plafond-epinglage-21-11.md`), plafond MPS 2,92 $. S'ajoutent l'endurance (45 min) et une qualité au calme sur le service du plafond. Manque au devis : le nombre de paliers de la bissection au-dessus de 1 107. | Le palier à geler pour la v10 et sa marge ; suffix dedans ou dehors (A/B/B/A). |
| **B. LFM2 rapide mais en dessous en qualité** | ≥ 310 mais écart net au 26B, ou sémantique « bloqué » sur des fautes ciblées ; 963 tenu | D'abord gratuit : fautes par famille de tâches, et ce qu'une consigne peut corriger (idée 2). Ensuite une seule correction de qualité : DAgger ciblé avec le 31B sur les familles en échec (`banc/entrainement-lfm2-21-11.md` l. 201). | **DAgger, enveloppe 8 à 12 $**, par morceaux aux prix de `pod/page-depense-sft-lfm2.md` § 3 : ouverture 0,76 $, second SFT 2,63 $, qualité 0,44 $, vitesse 1,5 $, robots 0,30 à 0,42 $ les 1 000 conversations. Manquent au devis : le nombre de conversations jouées par l'élève, le débit du 31B pour le réétiquetage, le temps des deux services. Devis ferme à écrire avant toute demande à Amir. | LFM2 atteint-il la qualité du 26B sans perdre sa vitesse ? Arrêt si les fautes ciblées ne reculent pas. |
| **C. LFM2 apprend, 963 sature** | ≥ 310, 963 saturé sans et avec suffix | **Rien n'est éliminé** : le plafond de LFM2 entraîné est inconnu entre 615 et 963. Lire d'abord gratuitement si l'instrument est en cause et si l'élève fait plus d'appels ou de jetons que le corpus. | **Séance de plafond sous 963, enveloppe 4 à 5 $** : bissection sur tout l'intervalle de 615 à 963 (un LFM2 qui tiendrait 680 serait déjà 10,6 % au-dessus de 615), témoin 26B à 615 sur la même machine (repère : 3,57 $ pour quatre passages ; nombre de paliers à écrire au devis). Essai des consignes du 26B greffé (0,6 $). | LFM2 dépasse-t-il le 26B de plus que le bruit ? Si non : arrêt de LFM2 avec ce moteur, réparation du 26B. La tête EAGLE-3 ne se rouvre que si le profil montre une carte pleine à un jeton par pas. |
| **D. LFM2 n'apprend pas** | < 310 sur un calme valide | Arrêt de LFM2 avec cette recette. Pas de DAgger (Sol : pas de correction coûteuse sans avantage). Diagnostic gratuit par famille de tâches. | **Réparation du 26B** : essai des consignes, enveloppe 1,5 à 2 $ seul (ouverture 0,76 $, un service, 360 conversations, robots 0,15 $) ; si la consigne ne suffit pas, redistillation sur le corpus propre, repère historique 6,9 $ de carte et 2 $ de robots (`banc/relecture-plan-sol-22-11.md` § 5), devis manquant. | Le 26B redevient-il sélectionnable ? Aucun ×30 n'est attendu de cette branche (§ 0, point 3). |
| **E. Panne technique** | Calme invalide, SFT refusé par la règle de durée, suffix corrompu ou refusé au démarrage, séance coupée | Lire ce qui a été mesuré ; ne rien conclure sur LFM2. SFT refusé pour lenteur : coder d'abord l'entraînement à préfixe commun (§ 5) ou réduire le corpus, ne pas relouer à l'identique. Suffix refusé : la branche se poursuit sans suffix. | Relocation seulement après correction et répétition à sec ; même ordre de prix que la location 1 (6,9 $ attendus). | Ce que la location 1 devait trancher. |

Le suffix, dans les branches A, B et C :
- **Utile** (gain au-dessus de 5 % au même débit, ou un palier de plus tenu) : il entre dans la configuration ; k = 6 se
  joue dans la séance de plafond ; la tête EAGLE-3 sort du chemin.
- **Inutile ou nuisible** : retiré. Le seul levier de spéculation restant pour LFM2 est une tête entraînée (2 à 6 $
  d'entraînement en hypothèse, 1 à 2 jours de code, `banc/speculation-lfm2-22-11.md` § 4.2, option D). Elle ne se paie
  que si LFM2 est le candidat et que la carte est pleine.

Dans toutes les branches :
- **Une seule correction de qualité financée** (Sol) : DAgger de LFM2 ou réparation lourde du 26B, pas les deux.
- **Les consignes avant tout réentraînement** : une consigne coûte un essai greffé, un entraînement coûte une location.
- **Dépense du projet** : après la location 1, environ 368 $ attendus. Chaque ligne du tableau demande un oui d'Amir,
  une page de dépense, une relecture de Sol « louable » et une répétition à sec verte.

## 3. Inventaire des idées pour dépasser ×30

Classement par rendement : gain attendu, fois la chance, divisé par le coût. Les gains ne s'additionnent pas.

### 3.1 Rang 1 : à poursuivre ou à préparer tout de suite

| # | Idée | Gain attendu et source | Coût | Risque | Test gratuit sur le Mac d'abord |
|---|---|---|---|---|---|
| **1** | **LFM2 entraîné, 3 instances MPS, suffix** | Hypothèse, aucun palier tenu : LFM2 brut a saturé à 963/min (×41,7), en servant 97,1 appels/s pendant 52 s avant que le routeur plafonne (`mesures/lfm2-instances-21-11.md` § 4.1) ; 1 250 à 1 780/min projetés avec suffix (`banc/speculation-lfm2-22-11.md` § 4.2). Face à 615 : ×1,57 à ×2,9. | Location 1 déjà engagée ; ensuite 4 à 7 $ (branches A et C) ou 8 à 12 $ (branche B), enveloppes. | Qualité inconnue ; les 3,18 jetons par pas viennent des réponses du 31B, pas de l'élève ; coût de vérification inconnu ; le rejeu garde l'historique du 26B et a 479 jetons de prompt de moins que le vrai client (`pod/page-depense-sft-lfm2.md` § 2) ; licence LFM Open à faire relire avant tout usage hors expérience (`banc/plan-moonshot-19-11.md` § 4). | Rejouer `outils/suffix_par_moteur.py` sur les vraies réponses du LFM2 entraîné dès que les journaux de la location 1 sont là ; compter appels et jetons générés par conversation de l'élève contre ceux du corpus (un élève qui fait plus d'appels perd sa vitesse). |
| **2** | **Les consignes avant le réentraînement** : (a) ne jamais promettre une action « depuis l'application » hors règlement ; (b) ne pas appeler un outil avec un identifiant pas encore reçu ; (c) réponses finales courtes (« trois phrases au plus ») | (a) pas de débit, mais rend le 26B sélectionnable si elle suffit. (b) 0,8 à 5,9 % de carte. (c) 1,1 à 8,1 % au p75, 1,8 à 13,2 % à la médiane. Non additifs, bornes basse et haute d'un modèle (`banc/travail-par-conversation-19-11.md` § 4 et pistes 1 et 2, l. 132 à 163). | Un essai greffé, environ 0,6 $ (projeté : un service du 26B et 360 conversations, 15 min à 1,75 $/h, robots 0,15 $) ; 1,5 à 2 $ seul. | (c) peut faire tomber les contrôles « informations dues » du banc, surtout sur W1. (a) peut ne pas suffire sur un modèle qui a appris la phrase. Changer le message système change la longueur du préfixe : l'épinglage (`AGENT_EPINGLER_PREFIXE=6112`) et le rejeu sont à recalculer. | Écrire les trois consignes ; recompter le préfixe ; vérifier sur les journaux v9 que le contrôle sémantique attrape bien les 19 cas ; prévoir la lecture des jetons générés par conversation avant et après. |
| **3** | **Corpus « propre et court » pour l'entraînement suivant** (DAgger de LFM2 ou redistillation du 26B) : fautes sémantiques exclues, trajectoires réussies sans reprises après erreur d'outil, export réparé | Sémantique : condition pour être sélectionnable. Vitesse : retirer reprises et doublons enlève 13,2 % des appels mais ne vaut que 0,7 à 4,8 % de carte ; le reste du gain plausible (jusqu'à ×1,15) suppose des réponses finales plus courtes sans perte de qualité (même source, § 4). | 0 $ de préparation ; l'entraînement est déjà compté dans les branches B et D. | Un élève entraîné sur des trajectoires courtes peut sauter des étapes de procédure : la question des codes est déjà sautée dans 21 % des fraudes W1. La sélection doit garder les étapes obligatoires. | Tout : sélection des trajectoires, comptage des jetons gagnés, porte du corpus, audit sémantique du corpus obtenu, trou `W1-plusieurs-04` comblé par des trajectoires vérifiées. |

### 3.2 Rang 2 : à garder sous le coude, déclenchées par une mesure

| # | Idée | Gain attendu et source | Coût | Risque | Test gratuit d'abord |
|---|---|---|---|---|---|
| 4 | Tête EAGLE-3 entraînée pour LFM2 | ×1,20 à ×1,92 en hypothèse sur les jetons par pas (`banc/speculation-lfm2-22-11.md` § 4.2, D) | 2 à 6 $ d'entraînement (hypothèse) et 1 à 2 jours de code ; essai 1,5 à 2 $ | vLLM 0.32 la refuse pour LFM2 (interface à reporter de la PR vllm#64304) ; tête à refaire après chaque changement de l'élève | Reporter l'interface et démarrer sur le vLLM CPU du Mac ; ne se lance que si suffix échoue et que LFM2 est candidat |
| 5 | Aiguilleur (R14) : LFM2 pour les demandes qu'il réussit, 26B pour le reste, sur la même carte | **Non chiffrable aujourd'hui.** Calcul d'illustration seulement : 1 / (p ÷ 963 + (1 − p) ÷ 615) donne 823/min à p = 0,7. Ce n'est pas une borne (Sol) : une part de familles de tâches n'est pas une part de travail (les tâches coûtent de 0,10 à 0,41 s dans le modèle, `banc/travail-par-conversation-19-11.md` l. 54), et 963 et 615 viennent de montages à trois instances LFM2 et deux instances 26B qui ne tiennent pas ensemble sur 80 Go. | Analyse 0 $ ; essai sur carte à chiffrer | Place mémoire ; aiguilleur qui se trompe ; deux modèles à geler et à auditer | Par famille de tâches, réussite de LFM2 entraîné contre 26B, pondérée par le travail de carte de chaque famille ; calcul de place avec une instance de chaque sur les places mesurées (`charge.x30.PLACE_MESUREE`). Ne se chiffre qu'après. |
| 6 | LFM2 en FP8 | Non mesuré. Lecture, pas mesure : un pas de décodage de LFM2 vaut à peu près le temps de relire ses 15,56 Gio de poids (`mesures/lfm2-instances-21-11.md` § 4.2) ; la moitié des octets allégerait chaque pas. Contre-exemple : le 4 bits n'a rien donné sur le 26B, limité par le calcul (`mesures/sglang-w4-20-11.md`). | Un essai de 19 min, environ 0,5 $, greffé (`banc/speculation-lfm2-22-11.md` § 4.2, H) | Qualité à remesurer ; le MoE FP8 a planté sous MPS avec le runner V2 (`mesures/debug-mps-18-11.md`) | Lire dans la source de vLLM 0.32 quelles couches de LFM2 passent en FP8 en ligne |
| 7 | LFM2 à 2 instances avec graphes 512 et lots plus gros | x4 fait moins bien que x3 : plus d'instances relisent plus de poids ; x2 avec graphes 512 jamais joué (`mesures/lfm2-instances-21-11.md` § 4.6). Gain modéré, non chiffré. | Un essai greffé, environ 0,5 $ | Peut être nul | Loi de Little sur les traces de x3, comme dans `banc/diagnostic-hybrides-21-11.md` § 1.2 |
| 8 | Suffix à k = 6, et correctif d'une ligne pour k ≥ 7 | Simulé : 3,51 jetons par pas à k = 6 contre 3,18 à k = 4 ; la borne prudente du gain ne bouge pas avec k (`banc/speculation-lfm2-22-11.md` § 4.2) | Un essai greffé, environ 0,5 $ | Pas plus large, plus cher à vérifier | Vérifier le démarrage à k = 6 et k = 7 sur le vLLM CPU du Mac |
| 9 | Entraînement accéléré par le préfixe commun (le préfixe de 7 000 jetons est recalculé dans chaque séquence, environ 90 % du calcul) | Divise le temps d'entraînement par environ 10 en hypothèse (`pod/page-depense-sft-lfm2.md` § 3, « Ce qui n'est pas acheté ») : plusieurs rondes de DAgger deviennent abordables | 0 $ de code ; change la recette (gradient tronqué au préfixe) | Qualité de l'élève à revérifier contre la recette pleine | Tests torch sur CPU avec un petit modèle |
| 10 | Chercher le palier en rejeu, ne payer les robots que pour le confirmer (§ 4.3) | Aucun gain de ×N. Réduit le nombre de paliers vivants de la mesure officielle. | 0 $ de conception | Le rejeu n'est pas le trafic vivant (historique du 26B, 479 jetons de prompt en moins) : le palier trouvé en rejeu peut tomber en vivant, comme la v8 a perdu 12 à 15 % entre repérage et direct (`pod/page-depense-campagne26-h100.md` § 2) | Écart rejeu contre vivant sur les journaux v9 : appels, jetons, tours, abandons |

### 3.3 Rang 3 : écartées ou épuisées, avec la raison

| Idée | Pourquoi elle est en bas | Source |
|---|---|---|
| Réglages vLLM du 26B (MTP 4 et 5, MNS, MBT, deux serveurs d'API, cache FP8, MPS borné) | Criblés : rien ne monte le plafond | `mesures/atelier-xn-19-11.md` § 2 et 3 |
| Quantification 4 bits du 26B, SGLang | Mesurés : plus lents ou saturés | `mesures/sglang-w4-20-11.md` § 3 |
| Suffix à la place du MTP sur le 26B | Simulé dans le bruit, pas plus large de 32 % à vérifier | `banc/suffix-par-moteur-22-11.md`, conclusion |
| Épinglage du préfixe comme levier de capacité | Levier de stabilité seulement : 659 infirmé | `mesures/plafond-epinglage-21-11.md` § 4 |
| Cache de préfixe, autres gains | Environ 155 à 163 jetons recalculés par appel pour le 26B comme pour LFM2 : il reste peu à prendre | `banc/diagnostic-hybrides-21-11.md` § 1.1 |
| Routeur | Réparé : 302 appels/s en local, soit environ 2 800 clients/min à 6,37 appels par client (projeté). À surveiller : le CPU de l'hôte loué, partagé entre 6 processus de routeur, 3 moteurs et le générateur. | `mesures/routeur-local-21-11.md` |
| Mesure officielle avec un fond de rejeu et un échantillon de robots vivants | Écartée comme mesure officielle après Sol : les robots vivants pourraient réussir au milieu d'un fond artificiellement favorable ; elle ne prouverait pas la capacité naturelle annoncée. Utilisable seulement en atelier, nommée à part. | `banc/relecture-plan-strategique-sol-22-11.md`, désaccord 2 |
| Granite 4 H-Tiny | Sature plus bas que LFM2, 670 à 705 jetons recalculés par appel | `banc/diagnostic-hybrides-21-11.md` § 1.1 |
| LFM2.5 avec DSpark, brouillon LFM2-350M, tête MTP pour LFM2 | Bloqués ou absents dans vLLM 0.32 | `banc/speculation-lfm2-22-11.md` § 1.2 et 4.2 |
| Kernels maison | Aucun gain mesuré à ce jour ; le 26B est limité par le calcul à 700 W, LFM2 (lecture, pas mesure) par la relecture des poids. À rouvrir seulement si un profil désigne un noyau précis. | `banc/kernel-plan.md`, `mesures/sglang-w4-20-11.md` |
| Autre carte | Le titre est « une seule H100 » : une autre carte change l'affirmation. En chapitre descriptif seulement : coût par 1 000 clients sur une carte moins chère (RTX 5090 à 0,21 à 0,63 $/h, relevé du 19/11). Aucune mesure. | `banc/plan-moonshot-19-11.md` § 1 |
| Autre loueur | Vast reste le moins cher relevé pour une H100 (1,59 $/h sur l'hôte 154060, sain trois séances de suite) ; Runpod Community à 2,69 $/h au relevé du 08/11. Rien à gagner. | `mesures/lfm2-instances-21-11.md` § 2, `banc/arbitrage-cloud.md` |
| Instances interruptibles pour l'entraînement | Économie d'environ 1 $ sur un SFT à 2,63 $, contre le risque de coupure | `banc/plan-moonshot-19-11.md` § 2 |
| Cache de réponses entières au routeur | Hors périmètre : il servirait des réponses sans modèle et fausserait la mesure | jugement |

## 4. Le chemin le plus court vers la mesure officielle v10

### 4.1 Les étapes, dans l'ordre
1. **Lire la location 1** (0 $) et choisir la branche du § 2.
2. **Une séance « gagnant »** (enveloppe 4 à 12 $ selon la branche) : plafond en rejeu avec A/B/B/A, endurance, qualité
   au calme et verdict sémantique sur le service exact du plafond. Elle finit avec une configuration nommée et un palier.
3. **Geler la v10** (0 $) : bloc v10 du protocole, amendement sémantique dans `PRE-ENREGISTREMENT.md`, grille, forme de
   la mesure (§ 4.3), commit et empreinte, puis graine tirée et empreinte commitée. Avant tout résultat.
4. **Répétition à sec, relecture de Sol « louable », page de dépense, oui écrit d'Amir.**
5. **La mesure officielle**, une seule fois, sur le seul gagnant, entièrement avec des robots vivants au débit
   revendiqué. Aucun chiffre au-delà du dernier palier qui passe tout.

Dans la branche A, c'est deux locations après la location 1. Dans les autres, trois au moins.

### 4.2 Ce qui doit être prêt avant, et qui ne l'est pas
| Pièce | État | Pourquoi |
|---|---|---|
| Jeu final protégé | à vérifier et à écrire | Les tâches du test ne doivent servir à choisir aucune correction (`banc/entrainement-lfm2-21-11.md` l. 203, point 4). Or la faute du 26B a été trouvée aussi dans les journaux de la campagne v9, qui joue le test : les consignes et le corpus se décident sur le développement seul. Une graine neuve ne rend pas inédites des tâches déjà vues pour choisir une correction : soit la v10 juge sur des tâches jamais utilisées, soit le compte rendu dit que la faute corrigée a été vue sur le test. À trancher dans le protocole v10. |
| Règle sémantique dans le pré-enregistrement | adoptée en provisoire, pas encore écrite au protocole | `banc/amendement-qualite-semantique-22-11.md` : à geler avant les résultats |
| Seuil de qualité du candidat face au 26B ou au 31B | à écrire | La porte 310/360 n'est pas une preuve de qualité égale (Sol, première relecture) |
| Outil de relecture des alertes à grande échelle | à construire | 57 conversations signalées sur 3 753 en v9 ; une mesure à 600/min et plus en signalera plusieurs centaines (projeté, même taux) ; toutes doivent être relues, par un relecteur qui n'a pas travaillé sur le candidat |
| Générateur de charge au débit visé | à prouver à sec | En v9, 328/min a raté trois fois sur le seul retard d'envoi du générateur (77 à 85 ms pour 50 permis), environ 13 $ perdus (`mesures/campagne26-h100-17-11.md` § 2 et 4) |
| Capacité des robots | à tester avant la grille | 33,12 appels/s tenus en v9. Besoin projeté : débit × 3,6 tours ÷ 60, soit 37 appels/s à 615/min, 58 à 963/min, 66 à 1 107/min (3,6 tours par conversation, `banc/travail-par-conversation-19-11.md` § 1) |
| Sondes de CPU par processus du routeur et du générateur | routeur fait, à lire en séance | Un « saturé » ne doit plus pouvoir venir de l'instrument sans qu'on le voie |
| Suivi de la dépense par nos journaux | à garder | La v9 a dépassé de 21 $ en suivant un compteur partagé |
| Ordonnancement des deux machines | à réécrire | En v9, la machine B a attendu 5 h le feu vert de A, environ 9 $ |
| Qualité dans le montage exact | jamais faite pour MPS, ancien runner, épinglage | La qualité v9 ne couvre pas ce montage |

### 4.3 Ce que la mesure coûtera (projeté, recalculé après Sol)
Méthode du devis v9 (`pod/page-depense-campagne26-h100.md` § 3) : un palier fait arriver 25 min de trafic (chauffe 10,
fenêtre 15), les robots coûtent 0,43 m$ par conversation, le calme et les deux rampes de capacité 1,7 $, les cartes
11,9 $ (2 paliers par machine) à 15,0 $ (3 paliers) pour deux machines, 4,8 $ pour une seule à 2 paliers. Un palier coûte donc **6,61 $ à 615/min** (15 375 conversations) et **10,75 $ à
1 000/min** (25 000). Les heures de carte du devis v9 contiennent déjà l'attente prévue de la machine B. Non comptés : rejeux d'un palier
raté par l'instrument, attente supplémentaire d'une machine, relecture sémantique. La v9 a fini à 76,5 $ pour 42 $ prévus.

| Forme, robots vivants partout | 26B vers 615/min | LFM2 vers 1 000/min |
|---|---|---|
| 3 paliers × 2 machines (le « prévu » de la v9) | 39,7 + 1,7 + 15,0 = **environ 56 $** | 64,5 + 1,7 + 15,0 = **environ 81 $** |
| 2 paliers × 2 machines (le « bas » de la v9) : le palier revendiqué et celui du dessous, le reste cherché en rejeu à la séance « gagnant » | 26,4 + 1,7 + 11,9 = **environ 40 $** | 43 + 1,7 + 11,9 = **environ 57 $** |
| 2 paliers sur une seule machine | 13,2 + 0,85 + 4,8 = **environ 19 $** | 21,5 + 0,85 + 4,8 = **environ 27 $** |

Les « 12 à 35 $ » de `banc/plan-22-11.md` ne tiennent donc que sur une seule machine. Une seule machine retire la
preuve de reproductibilité entre hôtes que la v8 et la v9 donnaient (écarts de 2,7 % et 0 %). Le choix de la forme
change ce que la mesure affirme : il se soumet à Amir, avec ces trois options, avant le gel. Il se prépare maintenant
puisqu'il ne dépend pas du gagnant. Recommandation de ce plan : la deuxième forme. La fiche de décision pour Amir,
avec ce que chaque forme permet de dire publiquement, est `banc/fiche-decision-forme-v10-22-11.md`.

## 5. Chantiers sans GPU à lancer ensuite

Par ordre de priorité. Tous à 0 $, tous sur le Mac. Les deux premiers attendent les journaux de la location 1. Le
journal de la carte du 22/11 à 4 h 05 dit que des chantiers voisins sont déjà partis (corrections du corpus,
réparation du 26B, protocole v10, routeur) : les lignes 3 à 6 disent ce qu'ils doivent contenir, pas un doublon à lancer.

1. **Lecture de la location 1** : verdict sémantique avec relecture écrite ; réussite par famille de tâches contre le
   26B distillé, mêmes graines ; appels et jetons générés par conversation de l'élève ; simulation suffix sur ses vraies
   réponses ; CPU du routeur par processus. Produit : la branche du § 2, écrite avec ses chiffres.
2. **Devis fermes** (Sol, deux fois) : séance de plafond (nombre de paliers), DAgger avec le 31B (conversations, débit
   du professeur), redistillation du 26B. Quantités et durées ligne à ligne.
3. **Les trois consignes** (idée 2), côté gratuit : textes, préfixe recompté, grille et page de l'essai greffé, lecture
   prévue des jetons par conversation. Ne dépend pas de la location 1.
4. **Corpus « propre et court »** (idée 3) : sélection, comptage du gain, porte et audit sémantique, trou
   `W1-plusieurs-04`, défauts de l'export du 17/11 réparés (consignes de variante absentes, appels enchaînés
   supervisés, `mesures/corpus-lfm2-21-11.md`). Ne dépend pas de la location 1.
5. **Protocole v10** : jeu final protégé, amendement sémantique, seuil de qualité, les trois formes de mesure avec leur
   puissance statistique et leur coût, grille autour du plafond, ordonnancement des machines. Décision de forme à
   présenter à Amir (une question, trois options, une recommandation).
6. **Instrument de la mesure officielle** : générateur et routeur à sec à 60 puis 110 appels/s avec le vrai générateur ;
   plan du test de capacité des robots à 40 puis 70 appels/s ; outil de relecture des alertes par des relecteurs
   indépendants ; écart rejeu contre vivant sur les journaux v9.
7. **Aiguilleur** (idée 5) : seulement l'analyse pondérée par le travail et le calcul de place.
8. **Entraînement à préfixe commun** (idée 9) : code et tests torch sur CPU. Devient prioritaire si la branche B ou E
   s'ouvre.
9. **Veille vLLM** : PR vllm#64304 (EAGLE-3 pour LFM2, correctif k ≥ 7), FP8 en ligne pour LFM2, MPS avec le runner V2.

## 6. Les trois idées les mieux classées

1. LFM2 entraîné avec suffix (idée 1) : le seul chemin avec un grand écart au-dessus de ×30.
2. Les consignes avant le réentraînement (idée 2) : 0,6 $ greffé pour savoir si le 26B se répare sans entraînement et
   ce que valent des réponses plus courtes.
3. Le corpus « propre et court » (idée 3) : il sert les deux élèves et porte la qualité sémantique dans l'entraînement.

## 7. Relecture par Sol (22/11, vers 4 h 13)

Fichier : `banc/relecture-plan-strategique-sol-22-11.md`. Verdict de Sol sur la première version : « le plan ne
justifie ni ses budgets v10, ni l'abandon de LFM2 sous 963/min, ni le passage du 26B à ×30 ». Les points cités ont été
vérifiés dans leurs fichiers, puis corrigés ainsi :

| Point de Sol | Vérifié | Correction |
|---|---|---|
| Le « 4,3 $ par palier » mélange paliers, calmes et tests de capacité | oui, `mesures/campagne26-h100-17-11.md` § 4 et `pod/page-depense-campagne26-h100.md` § 3 | § 4.3 recalculé par conversation : 6,61 $ et 10,75 $ par palier ; § 1.1 corrigé |
| Le facteur ×1,13 du 26B n'est pas établi | oui, `banc/travail-par-conversation-19-11.md` § 4 : reprises 0,7 à 4,8 % | § 0 point 3 : le 26B n'a pas de chemin identifié vers ×30 ; idée 3 corrigée |
| Les 0,18 s de carte sont un modèle | oui, même fichier | § 1.1 : dit comme modèle |
| La branche C éliminait LFM2 sans mesurer son plafond sous 963 ; un calme invalide est une panne | oui | Règle « comparaison de plafonds » ; branche C refaite ; calme invalide passé en E |
| Le fond de rejeu avec robots vivants ne prouve pas la capacité annoncée | oui, `pod/page-depense-sft-lfm2.md` § 2 (historique du 26B, 479 jetons en moins) | Retiré des formes officielles (§ 3.3) ; la mesure officielle reste entièrement vivante |
| L'aiguilleur était surclassé, sa formule n'est pas une borne | oui | Descendu au rang 2, dit non chiffrable |
| Devis des branches incomplets ; essai du 26B greffé inutile si LFM2 gagne | oui | Sommes dites enveloppes, quantités manquantes nommées ; pas de greffe en branche A |
| Raccourcir par consigne avant de réentraîner ; protéger le jeu final | oui, `banc/travail-par-conversation-19-11.md` l. 163, `banc/entrainement-lfm2-21-11.md` l. 203 | Idée 2 ajoutée au rang 1 ; ligne « jeu final protégé » au § 4.2 |

**Seconde relecture (22/11, vers 4 h 20, `banc/relecture2-plan-strategique-sol-22-11.md`)** : « à corriger », quatre
bloquants, tous corrigés ensuite : bissection de la branche C étendue de 615 à 963 ; 963/min dit comme hypothèse et non
comme chemin connu (§ 0 et idée 1) ; dans la fiche, la borne haute du plafond conditionnée à une saturation du candidat
avec un instrument valide, et la phrase publique ramenée à la portée du contrôle sémantique. Remarques reprises : heures
de carte du devis v9 (attente de B déjà comprise), repli de 12 à 15 % non garanti pour LFM2, graine neuve qui ne protège
pas le jeu final. **Troisième relecture (22/11, vers 4 h 21, `banc/relecture3-plan-strategique-sol-22-11.md`)** : « bon pour décision »,
aucun bloquant ; sa seule remarque (×1,94 et non ×1,9 pour arriver à 1 780) est corrigée au § 1.3.
