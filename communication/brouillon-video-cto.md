# BROUILLON : le récit de la vidéo pour les CTO (écrit le 22/11/2026)

> **Brouillon pour Amir. Rien n'est publié.** Les phrases « à dire » sont écrites à la première personne, pour sa voix face caméra : c'est lui qui a construit le banc, le protocole et les séances (avec des agents IA qu'il pilote), donc c'est « j'ai construit ».
> Chaque chiffre est suivi de son fichier source entre parenthèses. Un chiffre qui dépend d'une séance en cours ou d'une mesure pas refaite porte la marque **[PROVISOIRE]** et figure dans la liste de fin.
> Vocabulaire à tenir : **officiel** = mesuré par la campagne du protocole gelé, sur deux machines. **Exploratoire** = rejeu du trafic de développement, hors protocole gelé, qualité non mesurée. **Repérage** = séance de développement sur une machine. Les robots et le banc se disent « notre banc Banque Aubépine », **jamais τ³** : les 340/360 et les 360 conversations de qualité sont des mesures de notre banc.
> Graphiques : `communication/graphiques/` (script `communication/graphiques.py`). Le fil du récit existe déjà dans `video/SCENARIO.md` (version 2 du 10/11) ; ce brouillon le met à jour avec la suite, jusqu'au 22/11.

## Les deux chiffres à ne jamais confondre
- **Officiel : au moins ×14,2** (19 680 clients/h, 26B distillé, deux instances, une H100) (`mesures/campagne26-h100-17-11.md` § 1).
- **Exploratoire : ×26,6** (615 clients/min, soit 36 900/h, MPS et ancien runner V1 de vLLM) (`mesures/mps-runner-19-11.md` § 1). Qualité non mesurée, confirmation officielle jamais jouée.
- Dans la vidéo, le second ne se dit jamais sans le mot « exploratoire » et sans le premier à côté.

---

## Séquence 1. Le problème : combien de clients sur un seul GPU ?
**À dire.** Votre agent bancaire tourne chez vous, sur votre GPU. Combien de clients peut-il servir avant de cesser d'être fiable, et à quel coût par conversation réussie ? Personne ne publie ça : on trouve des tests de débit, on trouve des scores de qualité au calme, à notre connaissance, au 18/10, personne ne publie la qualité par niveau de charge pour un agent qui agit avec des outils (`CARTE.md`, ligne « Angle libre confirmé », R3). J'ai donc construit l'expérience, sur une seule H100 louée (`HISTORIQUE.md` § 1, « La question »).
**À l'écran.** Un compteur de clients qui monte, une jauge de qualité qui s'effondre au bout.

## Séquence 2. Le banc : une fausse banque que j'ai construite
**À dire.** Le banc public de départ était hors de portée : même un gros modèle comme Mistral Large n'y fait que 6,4 % (`CARTE.md`, journal du 23/10, G11). J'ai donc construit le mien, la Banque Aubépine : 17 outils (7 lectures, 10 écritures), 180 tâches, six scénarios à parts égales (carte perdue, virement non arrivé, plafond, fraude, difficulté de paiement, contestation) (`banc/SPEC.md`). L'agent agit pour de vrai : il écrit dans la base, et on note l'état final de la base. Le règlement que l'agent doit appliquer fait 3 436 tokens (`banc/PROTOCOLE.md`, ligne « Règlement et outils »).
**À l'écran.** Les six scénarios, un exemple d'écriture dans la base.

## Séquence 3. La règle du jeu : des paliers, trois seuils, une prédiction écrite avant
**À dire.** On joue des paliers de débit fixe, dix minutes chacun. Un palier est validé si le tour du client reste sous 10 secondes au 95e centile, le premier token sous 2 secondes au 99e, sans panne, et en régime stable (`HISTORIQUE.md` § 1, « Les mots à connaître »). Le chiffre, c'est le plus haut débit validé. Et avant chaque séance payante, j'écris ce que je prédis, je le commite, puis je mesure. Sur 15 prédictions écrites avant mesure, 7 étaient fausses et 4 bornes sont restées ouvertes ; les justes tombent à 4 à 10 % près (`video/GRAPHIQUES.md`, graphique 12 ; `banc/PROTOCOLE.md` § 14).
**À l'écran.** Graphique 12 de la vidéo (`video/images/12-predictions-contre-mesures.png`) : prédit contre mesuré.

## Séquence 4. Le premier chiffre : 1 657 clients par heure
**À dire.** Le modèle d'abord. Sur la même H100, Gemma 4 31B réussit 19 conversations sur 20 au calme, Mistral Small 3.2 en réussit 13 sur 20 : Gemma est le modèle du banc (`mesures/essai-h100-09-11.md`, p = 0,022 au test de Fisher). Puis vLLM, bien réglé : **1 657 clients par heure** (`mesures/marches-h100-09-11.md`). C'est le point de départ de l'escalier.
**À l'écran.** `video/images/03-premier-chiffre.png` (le tour p95 qui franchit 10 s).

## Séquence 5. L'escalier : chaque optimisation doit prouver qu'elle sert
**À dire.** Chaque levier se joue contre un témoin, sur le même trafic. Le gabarit (les outils figés au début du prompt, pour partager un long préfixe) et un cache de 400 Gio sur la mémoire de l'hôte : 5 945 clients par heure, ×3,59 (`mesures/marches2-h100-09-11.md`). Le moteur réparé : 6 455 (`mesures/marches3-h100-10-11.md`). Le décodage spéculatif MTP avec un agent allégé : 11 667, ×7,0 (`mesures/marches4-h100-10-11.md`). Et un levier qui avait l'air bon, le cache en FP8, a fait −13 % : rejeté (`mesures/marches3-h100-10-11.md`). Tout cela est du repérage, pas le chiffre officiel.
**À l'écran.** Graphique 1 (`communication/graphiques/01-progression.png`), barres grises.
**Piste de montage.** Montrer une prédiction ratée à l'écran, en rouge, avec le mot « raté » : ça fait la crédibilité de la méthode.

## Séquence 6. Le premier chiffre officiel : ×7,6 avec le 31B
**À dire.** Le protocole est gelé, la graine est tirée, on joue sur deux machines et on garde la plus basse : **10 495 clients par heure, ×7,6** sur la référence de 1 382 (`mesures/campagne-h100-16-11.md` § 1, machine B2, ×7,60). La qualité tient dans la règle des 3 points : 327 contre 333 sur 360 conversations de notre banc Banque Aubépine (même fichier).
**À l'écran.** Graphique 1, première barre bleue.

## Séquence 7. Plus petit, aussi bon : le 26B distillé, au moins ×14,2 en officiel
**À dire.** Le 31B décode lentement. J'ai pris un modèle plus petit, Gemma 4 26B-A4B (un modèle à experts), et je lui ai fait imiter le 31B : le 31B joue 3 400 conversations de développement, on garde 2 584 bonnes, on entraîne un adaptateur LoRA (`mesures/distillation-26b-17-11.md` § 2). Résultat sur notre banc Banque Aubépine : **340 conversations réussies sur 360, contre 345 pour le 31B et 315 pour le 26B d'origine** (même fichier, § 1). Sur deux instances, sur une seule H100, la campagne officielle valide toute la grille sur les deux machines : **au moins 19 680 clients par heure, au moins ×14,2** (`mesures/campagne26-h100-17-11.md` § 1). C'est une borne basse : c'est le générateur de charge qui empêche de mesurer plus haut, pas la carte.
**À l'écran.** Graphique 1, seconde barre bleue ; tableau 315, 340, 345.

## Séquence 8. Où va le temps ? Deux instances qui se disputent la carte
**À dire.** La carte affiche 100 % d'occupation et pourtant on plafonne. Je mesure. Un pas de calcul dure 12,96 ms fixes plus 0,0436 ms par token : à 328 clients par minute, 65 % du pas ne dépend pas de la charge (`mesures/analyse-v9-17-11.md` § 1). Mieux : chaque instance calcule 17,4 ms sur une période de 35,1 ms, donc elle attend la moitié du temps ; les deux moteurs ne sont actifs ensemble que 16 % du temps. Seule sur la carte, une instance a un pas 2,13 fois plus court : le partage double la durée du pas (`mesures/diagnostic-26b-18-11.md` § 2). La solution connue s'appelle MPS, le partage de la carte géré par NVIDIA.
**À l'écran.** Graphique 3 (`communication/graphiques/03-ou-va-le-temps.png`).

## Séquence 9. L'échec instructif : MPS fait planter vLLM, et la cause n'est pas là où on la cherchait
**À dire.** J'active MPS : au bout de 1,5 à 8 minutes, les deux serveurs meurent avec une erreur d'accès mémoire illégal (`mesures/debug-mps-18-11.md` §§ 1 et 5). J'écarte les suspects un par un : l'ordonnancement asynchrone, le connecteur de cache, l'attention, le moteur d'experts, et même un moteur d'experts qui n'utilise plus la fonction fautive. Ça plante quand même. La relecture des journaux donne l'indice : juste avant chaque plantage, le détokeniseur reçoit un numéro de jeton absurde, qui se lit comme deux nombres d'activations. Un tampon de jetons est écrasé avant l'erreur ; le noyau « fautif » n'est que le premier à le lire (`mesures/debug-mps-18-11.md` § 6). Jamais vu dans les 170 journaux environ sans MPS. Contournement : une variable d'environnement, `VLLM_USE_V2_MODEL_RUNNER=0`, qui rend l'ancien runner. Résultat en rejeu, **exploratoire** : 615 clients par minute tenus, **×26,6**, tour p95 5,31 s, premier token p99 0,62 s, environ 50 minutes de charge sans plantage (`mesures/mps-runner-19-11.md` §§ 1 et 2). Le rapport de bug est écrit pour vLLM (`communication/brouillon-bug-vllm-mps-v2.md`).
**À dire aussi, sans l'enjoliver.** Cette séance de débogage a coûté 5,61 $ pour deux locations, dont environ 0,9 $ de carte inactive pendant 30 minutes, faute de surveillance de l'orchestrateur (`mesures/debug-mps-18-11.md` § 5 et § 4 ; le 5,61 est la somme de 2,70 et 2,91).
**À l'écran.** Graphique 4 (`communication/graphiques/04-mps-et-runner.png`).

## Séquence 10. L'autre échec : le modèle distillé invente une promesse, et le correcteur la laisse passer
**À dire.** Le correcteur du banc note l'état final de la base. Il ne lit pas ce que l'agent promet au client. Quand j'ai relu les textes, j'ai trouvé que le 26B distillé écrit « vous pourrez débloquer la carte depuis l'application » : une capacité qui n'existe pas. Sur les 4 conversations de la tâche concernée à la séance de qualité, il le fait 4 fois sur 4, contre 0 sur 4 pour le 26B d'origine (`mesures/audit-semantique-26b-22-11.md`, tableau de conclusion). Dans la campagne officielle, 19 des 40 blocages temporaires contiennent cette promesse, sur 7 graines différentes. Le correcteur du banc les laisse passer. Les 340/360 sont donc une mesure honnête de ce que notre banc sait voir, pas une preuve que l'agent ne ment jamais. Le professeur 31B avait la même faute dans son propre jeu d'entraînement : 25 blocages sur 38 (même fichier). La leçon : un score automatique ne remplace pas la relecture des textes.
**À l'écran.** Les deux phrases côte à côte, le 31B sans l'application, le 26B distillé avec.

## Séquence 11. Les murs : ce qui n'a pas marché après, et ce que ça borne
**À dire.** Après ×26,6, tout ce qui devait monter plus haut a échoué, et ces échecs sont des résultats. SGLang et un modèle compressé en 4 bits font moins bien que vLLM en FP8 à deux instances : le plafond reste 535 clients par minute tenus (`mesures/sglang-w4-20-11.md` § 1). Deux petits modèles hybrides, Granite et LFM2, saturent dès 837 par minute alors qu'il en fallait 963 (`mesures/porte0-epinglage-21-11.md` § 1). Avec LFM2 sur trois et quatre instances, la carte n'attend plus mais notre propre routeur, un seul processus Python, plafonne vers 95 à 100 appels par seconde (`mesures/lfm2-instances-21-11.md` § 1) : j'ai donc réécrit le routeur en multi-processus (`mesures/routeur-local-21-11.md`). Le plafond lui-même est un nuage de plus ou moins 5 à 10 %, pas un point : 615 tient un soir, échoue le lendemain (`mesures/plafond-mps-19-11.md` §§ 1 et 2). Une trouvaille utile : épingler le préfixe commun en mémoire supprime la chute du cache (436 secondes de chute à 659 par minute sans épinglage, 0 et 22 avec) mais ne monte pas le plafond (`mesures/plafond-epinglage-21-11.md` §§ 1 et 3). **[PROVISOIRE]** : l'épinglage à 615 par minute est un criblage (deux passages sur deux, `mesures/porte0-epinglage-21-11.md`), pas une confirmation.
**À l'écran.** Un mur par échec, avec le chiffre qui le dit.

## Séquence 12. Le coût, puis les leçons pour un CTO
**Le coût.** Au 21/11, le projet a coûté environ 361 $ (360,8 $, GPU et clients simulés compris) (`HISTORIQUE.md` § 3, dernière ligne). Le plafond de départ était de 200 $ : Amir l'a relevé par étapes écrites, jusqu'à environ 364,4 $ au pire avant la location en cours (`CLAUDE.md`, section « Budget »). À titre de détail, 91,23 $ de H100 chez Vast (relevé du 16/11) et 39,01 $ de clients simulés chez OpenRouter (relevé du 10/11) (`HISTORIQUE.md` § 3, « L'addition »). Le coût d'exploitation, lui, est faible : environ 0,10 $ de carte pour 1 000 conversations réussies (0,109 et 0,102 $ sur les deux machines, à 1,97 et 1,83 $/h de H100 louée), contre environ 0,19 $ pour le 31B (`mesures/analyse-v9-17-11.md` § 7). Mesurer coûte beaucoup plus cher que servir : les clients simulés de la campagne v9 ont coûté 51,5 $, la carte environ 25 $ (`mesures/campagne26-h100-17-11.md` § 4). **[PROVISOIRE]** : la location en cours ajoute environ 6,9 $ attendus (13 $ au plus), soit un projet vers 367,8 $ (`CLAUDE.md`, budget du 22/11).
**À l'écran.** Graphique 2 (`communication/graphiques/02-cout-cumule.png`).

**Les leçons, une par ligne, à dire.**
1. **Mesurez la qualité sous charge, pas seulement le débit.** Un débit sans critère de qualité ne dit rien (séquences 3 et 10).
2. **Écrivez votre prédiction avant de mesurer.** Sur 15, 7 fausses : c'est ça qui apprend (séquence 3, `video/GRAPHIQUES.md`).
3. **Un modèle plus petit et bien distillé vaut mieux qu'un réglage de plus.** Le 26B distillé presque double le chiffre officiel (×7,6 puis au moins ×14,2) (séquences 6 et 7).
4. **Cherchez où va le temps avant d'optimiser.** Deux tiers du pas étaient fixes et la carte se partageait mal (séquence 8).
5. **Le plafond est un nuage, pas un point.** Gardez les bornes basses et dites « au moins » (séquences 7 et 11).
6. **Un score automatique ne voit pas tout.** Relisez les textes (séquence 10).
7. **Séparez officiel et exploratoire, à voix haute.** Le ×26,6 n'est pas le ×14,2 (en tête de ce document).
8. **Servir coûte quelques centimes ; mesurer coûte cher.** Prévoyez le budget de la mesure (séquence 12).

---

## Chiffres encore provisoires (à relire avant tout montage)
1. **La location en cours (location 1, SFT de LFM2, instance 61899135, louée le 22/11 à 3 h 56 selon `REPRISE.md`)** : tout ce qui en dépend n'est pas mesuré. Le coût attendu (≈ 6,9 $, 13 $ au plus) et le projet vers 367,8 $ (`CLAUDE.md`) ; la qualité de LFM2 entraîné (porte de poursuite ≥ 310/360, `pod/page-depense-sft-lfm2.md`) ; sa vitesse (963 puis 1 107 clients/min visés, même page). Ces valeurs sont des **buts ou des attentes**, jamais des résultats. Le coût total du projet est à relire après la fermeture de la location.
2. **×26,6 (615/min)** : exploratoire, qualité non mesurée, plafond entre 535 et 615 selon la séance (×23,2 à ×26,6), 615 tient un soir et échoue le suivant (`mesures/plafond-mps-19-11.md`). La confirmation officielle n'est pas jouée.
3. **615/min avec épinglage** : criblage, deux passages sur deux (`mesures/porte0-epinglage-21-11.md`) ; à 659, un passage tenu puis un saturé, A/B/B/A infirmé (`mesures/plafond-epinglage-21-11.md`).
4. **Au moins 19 680 et au moins ×14,2** : une borne basse (le vrai plafond est au-dessus, l'instrument empêche de le voir) (`mesures/campagne26-h100-17-11.md` § 1).
5. **La promesse inventée** : 4 sur 4 est un échantillon de 4 ; 19 sur 40 en campagne ne couvre que 7 graines ; l'écart du 31B (66 % dans l'export, 0 sur 4 en qualité) est inexpliqué (`mesures/audit-semantique-26b-22-11.md`, « Limites »).
6. **L'argent** : tous les cumuls avec « ≈ » sont des estimations ; `HISTORIQUE.md` § 3 dit 141 $ ou 143 $ au 16/11 selon la source et relève des écarts non expliqués ; le ≈ 195 $ du 16/11 vient de `REPRISE.md`, pas d'une addition refaite. Le total « 361 $ » est celui du 21/11 au soir.
7. **Les ×N du repérage** (1 657, 5 945, 11 667) se calculent sur la référence de 1 657, pas sur celle du protocole officiel (1 382 puis 1 385) ; ils ne se comparent pas aux ×7,6 et ×14,2.
8. **La plus-value des optimisations en repérage** vient d'une seule machine à chaque fois ; l'écart d'une machine à l'autre a été mesuré à +15 % sur un même témoin (`HISTORIQUE.md` § 4.2, ligne « Témoin de cette même pile, autre machine »).
9. **Le coût d'exploitation de 0,10 $ pour 1 000 conversations** vaut pour la carte à 1,83 à 1,97 $/h et 328 clients par minute, sans robots (`mesures/analyse-v9-17-11.md` § 7) ; il ne tient pas compte du temps de l'ingénieur ni du stockage.

## À faire avant le montage (pour Amir)
- Valider le vocabulaire « notre banc Banque Aubépine » et le refus de citer τ³ pour nos chiffres.
- Décider si le dépassement du budget (200 $ de départ, environ 361 $) se dit à l'écran. Je le recommande : il fait partie de la méthode (chaque relèvement est un oui écrit d'Amir, `CLAUDE.md`).
- Dire s'il faut attendre le résultat de la location en cours avant de tourner les séquences 11 et 12.
