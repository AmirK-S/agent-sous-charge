# Relecture adverse du protocole v4 (session Fable, 08/11/2026)

> Relecteur : session Claude « Fable », sans dépense. Sources lues : `banc/PROTOCOLE.md`, `banc/recherche-cas-usage.md`, G4, G6, G9, R10, `PRE-ENREGISTREMENT.md` v3, ADV1 à ADV3, `outils/modele_capacite.py`, `mcp_banque/charge.py`, `serveur.py`, `traces.py`, les mesures du 22/10 (relues par script), et à la source : les règles MLPerf Inference, les tests de conformité MLPerf, le code de vLLM 0.32.0, l'article τ²-bench, le dépôt TauIndianBankBench, les prix Runpod et OpenRouter du jour.
> Chaque objection porte une preuve : **[S]** source primaire (lien), **[D]** nos données (chiffre recalculé), **[C]** calcul montré. Les objections sans preuve sont à part, marquées **intuition** (section 10). Le code des calculs est en annexe.

## 1. Résumé (10 lignes)

1. **Le seuil de délai était déjà raté au calme.** Le 22/10, avec 4 conversations seulement, le tour médian durait 13 s et le p95 98 s (62 % des tours au-dessus de 10 s) [D]. Le chiffre final dépendra d'abord du comportement de l'agent (jusqu'à 50 appels au modèle dans un tour), pas de la carte. Il faut un « palier zéro » : tenir les délais au calme avant toute charge.
2. **La v4 a perdu une protection de la v3 :** le marqueur unique placé juste après le préfixe partagé. Des tâches rejouées à l'identique seront servies en partie par le cache de vLLM, ce que MLPerf interdit et teste (TEST04) [S].
3. **Les délais seraient mal lus.** Les histogrammes de vLLM n'ont pas de borne à 2 s (1 s, puis 2,5 s) [S]. Le code actuel n'écrit que les conversations finies : 92 sur 667 le 22/10 [D].
4. **Une fenêtre de 15 minutes ne permet pas de trancher les règles telles qu'écrites.** Si le vrai taux de pannes est de 1 %, la règle « au plus 1 % » est tenue deux fois de suite dans 25 à 54 % des cas, donc au hasard. MLPerf ne valide un p99 sur 2 000 appels que s'il y a au plus 10 dépassements (0,5 %) [C].
5. **La chauffe de 5 minutes est trop courte.** À la fin de la chauffe, on n'a que 67 % des conversations ouvertes et 42 % du cache du régime stable. Il en faut 10 [C].
6. **La plus grosse marche prévue n'existe plus dans vLLM.** L'attention en cascade, qui devait doubler la capacité, a été retirée de vLLM 0.32 [S]. De plus, le modèle de capacité ignore les délais : à son point de calcul (lot de 16), un tour dure environ 13 s [C].
7. **Le test des optimisations « avec astérisque » ne marche pas sur 90 tâches.** Une optimisation sans aucun effet est rejetée 64 % du temps, et des pertes de 2,9 points peuvent s'empiler sans limite. Il faut comparer les probabilités des tokens sur des conversations enregistrées, et plafonner la perte cumulée [C].
8. **La règle de 5 % d'erreurs du robot ne tient pas.** Le meilleur domaine de τ²-bench en a 16 %, dont 6 % graves [S], et 20 conversations relues ne permettent pas de trancher [C]. Le robot doit être figé avant la référence, et seules ses erreurs graves comptent.
9. **Budget [C] :** 82 à 122 $ de H100 sans kernel maison, 14 $ de robots, et 27 à 80 $ de plus pour 10 à 30 h de kernel. Le plafond de 150 $ ne tient que sur Runpod Community, avec une enveloppe fixe pour le kernel. L'arrêt automatique de SkyPilot serait ignoré sur Runpod [S, à vérifier].
10. **Ce qui va bien :** les arrivées ouvertes, la qualité mesurée au calme puis vérifiée sous charge, la référence vLLM bien réglée, le profilage avant d'optimiser. Les corrections coûtent surtout du temps de code sur le Mac (environ 25 h), et moins de 10 $ de carte.

## 2. Les problèmes trouvés

Gravité : **bloquant** = le chiffre publié serait faux ou contestable à coup sûr ; **important** = un expert le relèverait et on ne saurait pas répondre ; **mineur** = à corriger, sans effet sur la conclusion.

| # | Gravité | Problème | Preuve | Correction la moins chère | Coût |
|---|---|---|---|---|---|
| B1 | bloquant | **Seuil de tour impossible au calme.** Le protocole cherche le palier où les délais rompent, sans vérifier qu'ils tiennent à vide. | [D] 22/10, au calme, 4 conversations à la fois : 753 tours, médiane 13,3 s, p95 98,3 s, 62 % au-dessus de 10 s ; appels au modèle par tour : médiane 2, p95 7, maximum 50. Le temps d'un appel croît de 267 ms par millier de tokens de contexte. | **Palier zéro**, condition d'entrée : sur le développement, à 2 conversations à la fois, tour p95 < 10 s. Si ce n'est pas tenu, on change de modèle ou de règlement avant de louer plus longtemps. Plafond d'appels par tour (par exemple 8, au-delà la conversation compte comme une panne), écrit dans le banc. Publier la distribution des appels par tour. | 1 h de code ; mesuré pendant l'essai rapide déjà prévu (0 $ de plus) |
| B2 | bloquant | **Cache qui connaît les tâches.** Les tâches de développement sont rejouées des centaines de fois, avec la même graine et un robot à température 0. vLLM garde en cache les blocs de tokens identiques, bien au-delà du règlement partagé. | [S] MLPerf : « Caching of any other queries, query parameters, or intermediate results is prohibited » ([règles](https://github.com/mlcommons/inference_policies/blob/master/inference_rules.adoc)) ; TEST04 vérifie qu'une requête répétée n'est pas servie plus vite, avec au plus 10 % d'écart ([TEST04](https://github.com/mlcommons/inference/tree/master/compliance/TEST04)). La v3 avait un « marqueur unique par conversation juste après » le préfixe ; la v4 l'a perdu. | Chaque conversation tire un **client unique** (nom, IBAN, montants et dates décalés, générés par graine) placé juste après le règlement. C'est aussi plus réaliste. Publier le taux de tokens servis par le cache **au-delà** du règlement : il doit être proche de zéro. | 2 h dans le générateur de tâches (E1), 0 $ |
| B3 | bloquant | **Les délais sont mal mesurés.** (a) Les histogrammes de vLLM 0.32 n'ont pas de borne à 2 s : on sait seulement si le p99 est sous 1 s ou sous 2,5 s. (b) Le « temps par token » de vLLM est l'écart entre deux tokens, alors que celui de MLPerf est la moyenne par requête. (c) τ³ appelle le modèle sans flux (streaming), donc il ne voit pas le premier token. (d) `charge.py` n'écrit que les conversations finies. | [S] `vllm/v1/metrics/buckets.py` (v0.32.0) : bornes du premier token … 0,75 ; 1,0 ; 2,5 ; 5,0 ([code](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/metrics/buckets.py)). MLPerf : « TPOT measures the average interval between generated tokens ». [D] 22/10 : 92 conversations écrites sur 667 lancées ; p99 du premier token « 40 s » identique sur tous les paliers (le bug relevé). | Mesurer **côté client**, en flux, l'heure de chaque appel : prévu, envoyé, premier token, fin. Écrire une ligne pour **chaque** conversation prévue ; une conversation non finie est un échec. Définir le temps par token comme la moyenne par requête. Garder vLLM comme contrôle croisé. | 3 à 4 h (E2), 0 $ |
| I1 | important | **Chauffe trop courte.** 5 minutes, alors qu'une conversation dure environ 7 minutes. | [C] Durées tirées des temps de réflexion réels du 22/10, et des tours par scénario supposés (S1 6, S2 4, S3 5, W1 8, W2 9, W3 7) : moyenne 7,1 min. Après 5 min, on a **67 %** des conversations ouvertes du régime stable et **42 %** du cache. Après 10 min : 98 % et 94 %. | Chauffe de **10 minutes**, ou démarrer la fenêtre quand le nombre de conversations ouvertes et l'occupation du cache sont stables depuis 2 minutes. | environ +5 min par palier officiel, soit à peu près 1 h de H100 sur la campagne (3 $) |
| I2 | important | **La règle des pannes (≤ 1 %) tient du tirage au sort.** | [C] À 170 clients, une seule panne est admise. Si le vrai taux est de 1 %, le palier passe une fois dans 50 % des cas, et deux fois de suite dans 25 %. À 0,5 %, il échoue encore 21 % du temps. | Compter les pannes **sur les deux séances réunies** (environ 340 clients, 3 pannes admises) ; publier le décompte et sa fourchette. Annoncer que le taux de 1 % est observé, pas garanti (c'était déjà la décision de la v3 après ADV3). | 0 $ ; une phrase |
| I3 | important | **Un p99 sur quelques milliers d'appels.** MLPerf suggère 270 336 requêtes pour un p99. Il accepte moins, avec une pénalité calculée (« early stopping »). | [S] Tableau des requêtes minimales et règle d'arrêt anticipé, dans les [règles MLPerf](https://github.com/mlcommons/inference_policies/blob/master/inference_rules.adoc) (confiance 0,99). [C] Avec la même règle : 0 dépassement toléré sur 600 appels, 10 sur 2 016 (0,50 %), 17 sur 3 000. | Appliquer la règle d'arrêt de MLPerf (tableau section 5.1) au premier token. Ou annoncer « p99 observé » sans prétention. Le tour p95 (1 000 tours, vrai p95 entre 93,6 % et 96,4 %) reste le seuil qui décide. | 1 h, 0 $ |
| I4 | important | **La loi de Little ne teste pas le régime stable.** C'est une identité, toujours vraie en moyenne, et la durée d'une conversation est faite surtout de réflexion. | [C] Tour moyen de 3 s à 12 s (quatre fois plus lent) : la durée d'une conversation passe de 7,15 à 8,12 min (+14 %). Une tolérance de 10 % ne voit presque rien. La v3 avait une vraie règle de dérive, validée sur une surcharge volontaire. | Comparer la **première et la seconde moitié** de la fenêtre : tour p95, requêtes en attente dans vLLM, occupation du cache, âge de la plus vieille requête en attente. Tolérance de 20 %. La règle doit **rejeter** le palier de surcharge du repérage : on vérifie qu'elle mord. | 1 h, 0 $ (le palier de surcharge est déjà dans le repérage) |
| I5 | important | **Le modèle de capacité prédit un débit, pas un palier validé, et sa plus grosse marche a disparu.** | [S] vLLM 0.32.0, `config/model.py` : « cascade attention has been removed, so this has no effect » ([code](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/model.py)). [C] H100, règlement de 36 000 tokens, facteurs reportés : au lot de 16 que le modèle suppose, un pas de décodage prend 93 ms, et un tour (2 appels de 70 tokens) environ 13 s, au-dessus du seuil de 10 s. Le seuil limite le lot actif à environ 8, soit environ 600 clients/h au mieux, avant toute file d'attente. [D] Le seul point de calage du décodage est circulaire (k_dec est tiré de la mesure qu'il « retrouve ») ; le préremplissage est supposé. Les paramètres sont ceux de Mistral, alors que le modèle n'est pas choisi. | Ajouter le délai au modèle : calculer le lot d'équilibre (Little appliquée aux requêtes en cours), puis le tour, et prédire le débit **sous le seuil**. Reparamétrer pour le modèle choisi (taille du cache par token, fenêtre glissante, nombre de paramètres actifs). Refaire la table de prédictions avant de louer. Le préfixe lu une seule fois devient un candidat naturel pour le **kernel maison** : c'est ce que vLLM a retiré, et FlashInfer en garde une version de référence. | 2 à 3 h, 0 $ |
| I6 | important | **Le robot : seuil intenable, figé trop tard, et deux robots différents.** (a) 5 % d'erreurs sur 20 conversations relues. (b) « On corrige l'instrument » en pleine campagne, ce qui casse la comparaison avec les marches précédentes. (c) La piste « scripté pour la charge, IA pour la qualité » mesure deux charges de travail différentes, et la vérification finale (qualité sous charge contre qualité au calme) devient impossible. (d) Un nom de modèle d'API peut changer de version sans prévenir. | [S] τ²-bench, tableau 2 : erreurs du client simulé de 47 % (aérien), 40 % (commerce), 16 % (télécom), dont 13 %, 12 % et 6 % graves ([article](https://arxiv.org/abs/2506.07982)). [C] 20 conversations, au plus 1 erreur : invalide 26 % du temps si le vrai taux est de 5 %, valide 15 % du temps s'il est de 16 %. | Figer et épingler le robot (modèle daté, fournisseur fixé dans OpenRouter, prompt, température) **avant la référence**, sur le développement. Ne compter que les erreurs **graves** (celles qui empêchent la tâche), sur 40 conversations triées d'abord par le juge « user only » de τ², avec relecture humaine des signalées et de 10 tirées au hasard. Seuil : 10 % d'erreurs graves (fausse alerte 9 %, laisse passer 20 % d'erreurs dans 8 % des cas). À chaque séance, rejouer 10 conversations fixes du robot pour détecter une dérive. Le même robot partout. | 2 h, moins de 1 $ |
| I7 | important | **Le test « avec astérisque » ne peut rien trancher** (« perte < 3 points avec une confiance raisonnable »), et les pertes s'additionnent. | [C] 90 tâches × 4 essais. Les tâches qui basculent entre deux passages sont calées sur TauIndianBankBench, « roughly 15–25% of episodes flip » ([dépôt](https://github.com/npci/TauIndianBankBench)). Erreur type de la différence : 2,3 points. Avec une borne à 95 %, une optimisation **neutre** est gardée 36 % du temps. Sur l'estimation seule, une perte réelle de 3 points est gardée 49 % du temps. Avec K = 8 : 57 % et 50 %. Trois marches à −2,9 points font −8,7 points, chacune acceptée. | Pour les changements de calcul (cache en FP8, quantification, décodage approché, kernel) : **comparaison sur conversations enregistrées**. On redonne au modèle 200 conversations de développement, token par token, et on compare ses probabilités à celles de la référence (divergence, accord sur le token le plus probable). C'est sans robot, très sensible, et pas cher. Le seuil est le bruit de la référence elle-même entre lot de 1 et lot de 32. Les rejeux au calme restent descriptifs. **Plafond de perte cumulée** contre la référence (et non contre la marche précédente) : 3 points au total. Même outil pour les marches « sans astérisque ». | 3 h ; environ 0,5 h de H100 par contrôle (1,5 $) |
| I8 | important | **La grille est plus grossière que les gains cherchés.** Paliers espacés de 10 %, arrêt sous 5 % de gain, tolérance de réplication de 10 %. | [C] Avec des paliers de 10 %, un gain de 5 % donne soit 0 %, soit 10 %, selon où tombe la limite. La règle d'arrêt « deux marches à moins de 5 % » se déclenche au hasard. | Pour chaque marche, mesurer **3 débits** autour de la limite et interpoler le débit où le tour p95 atteint 10 s. Ça remplace le repérage par dichotomie au même coût, et ça donne un chiffre continu. | 0 $ ; 1 h de code |
| I9 | important | **Le budget ne tient qu'à deux conditions.** | [C] Section 5.2 : 31 h de H100 avec 30 % de marge d'incidents, soit **82 $ (Community) ou 122 $ (Secure)**, plus 14 $ de robots (GPT-6 Luna, 0,10 $/M en entrée et 0,50 $/M en sortie, [OpenRouter](https://openrouter.ai/api/v1/models)). Le kernel maison ajoute 27 à 80 $ pour 10 à 30 h. Les environ 10 $ déjà dépensés comptent si le plafond vaut « pour toute l'expérience ». Prix Runpod du 08/11 : H100 SXM 2,69 $/h Community, 3,99 $/h Secure ([tarifs](https://www.runpod.io/pricing)). | (1) Runpod **Community**, avec le contrôle de santé de chaque machine (section 7). (2) **Enveloppe fixe pour le kernel** (par exemple 25 $, soit environ 9 h) : le développer d'abord en Triton sur une carte bon marché (L4 à 0,44 $/h), puis ne mesurer sa vitesse que sur H100. (3) Fusionner la réplication avec la deuxième séance officielle (section 8). | 0 $ ; économise de 30 à 80 $ |
| I10 | important | **L'arrêt automatique n'est pas garanti.** | [S, à vérifier] SkyPilot affiche « Auto-stop is not supported for Kubernetes and RunPod clusters. Skipping » ([NeMo Run, ticket 483](https://github.com/NVIDIA-NeMo/Run/issues/483)) ; le 22/10, le jeton Nebius expiré a empêché la suppression [D] (`mesures/P0-nuit-22-10.md`). | **Minuterie dans la machine** elle-même, qui supprime le pod (`runpodctl remove pod $RUNPOD_POD_ID`) après la durée maximale ou 15 minutes sans requête. Test à blanc sur un pod CPU pour quelques centimes avant la première séance. | 1 h, 0,05 $ |
| I11 | important | **Coût par client à 100 % d'occupation.** Le prix horaire est divisé par le débit maximal, comme si la banque avait du monde 24 h sur 24 au niveau de la pointe. La v3 et ADV2 (objection 12) le traitaient ; la v4 l'a perdu. | [S] ADV2, objection 12 (`tickets/ADV2-astra.md`). Formule : coût réel = prix horaire ÷ (N × occupation). | Publier le coût à 100 %, 50 % et 30 % d'occupation, et dire laquelle est réaliste pour un service client (voir section 10). | 0 $ |
| I12 | important | **Trous dans les règles de décision.** (a) Les paliers officiels sont-ils joués sur les tâches de développement ou de test ? (b) Que fait-on si la deuxième séance échoue au palier tenu par la première ? Sans réponse, on peut rejouer jusqu'à ce que ça passe. | [S] PROTOCOLE §5 (le repérage est sur le développement, l'officiel n'est pas précisé) et §9 (« test une seule fois »). La v3 avait un « repli unique ». | Écrire : le chiffre retenu est le **plus bas** des deux séances. Les paliers officiels finaux sont joués sur les tâches de **test**, et leurs résultats ne servent jamais à régler. | 0 $ |
| I13 | important | **Graine fixe.** Toutes les optimisations sont réglées sur le même calendrier d'arrivées. | [S] MLPerf : les graines sont « announced four weeks before the benchmark submission deadline », et la détection du banc est interdite. | Graine de développement connue ; graine officielle tirée et publiée (son empreinte commitée) seulement au moment des séances officielles. | 0 $ |
| I14 | important | **Générateur, serveur MCP et vLLM se disputent le CPU** sur la même machine. Le protocole ne teste le générateur qu'avant la séance. | [D] 22/10 : 370 conversations ouvertes dans un seul processus Python (des fils d'exécution, `max_concurrency=1000`) ; erreur « api_key must be set » perdue dans un fil, cause jamais trouvée. Le serveur d'API de vLLM fait la tokenisation et l'ordonnancement sur CPU. | Pendant **chaque** palier, mesurer le retard d'envoi (p99 < 50 ms) et le CPU de chaque processus. Fixer les cœurs utilisés (`taskset`), monter la limite de fichiers ouverts (`ulimit -n 65535`), vérifier la taille du réservoir de connexions du client HTTP. | 1 h, 0 $ |
| I15 | important | **Machine mal identifiée.** Ce que Runpod appelle une H100 peut être une SXM, une PCIe ou une NVL ; la limite de puissance peut être bridée ; l'image en CUDA 13 exige un pilote récent. | [S] Runpod vend les trois variantes à des prix différents ([tarifs](https://www.runpod.io/pricing)). [D] `REPRISE.md` : « CUDA 13.0 : hôte compatible requis ». | Script de manifeste au démarrage qui **arrête la séance** si le nom de la carte, la limite de 700 W, le pilote ou la mémoire ne correspondent pas. Puis 3 minutes de `vllm bench serve` sur un profil fixe, comparées à la référence à ± 5 % ; sinon on change de machine. Règle de rejet si la fréquence baisse de plus de 5 % pendant un palier (carte qui chauffe). | 1 à 2 h, environ 0,2 $ par séance |
| M1 | mineur | Le seuil de 10 s suppose un affichage de progression (G6 : « 8 s sans, 10 s avec »). Le banc n'en a pas. | [S] `tickets/G6-seuils.md` | Écrire que le banc suppose un indicateur « l'agent écrit… », ou passer à 8 s. | 0 |
| M2 | mineur | Le temps par token p99 < 200 ms ne décide jamais : pour tenir un tour de 10 s, il faut environ 60 ms par token au plus. | [C] section 5.4 | Le garder comme diagnostic, pas comme condition. | 0 |
| M3 | mineur | Le plancher de 50 % par scénario sur 15 tâches × 4 est aléatoire. | [C] Un scénario qui réussit vraiment à 55 % tombe sous 50 % dans 29 % des cas, à 60 % dans 15 %. | Annoncer la fourchette ; ne changer de modèle que si le plancher est raté sur deux mesures. | 0 |
| M4 | mineur | `charge.py` classe une erreur comme « instrument » quand son texte contient `openrouter` ou `RateLimitError`. Une erreur du système peut ainsi être rejouée. | [D] `mcp_banque/charge.py`, fonction `jouer` | Classer selon **qui** a levé l'erreur (le client du robot ou celui de l'agent), pas selon le texte. | 0,5 h |
| M5 | mineur | Les actions graves (écriture sans vérification d'identité, remboursement indu) ne sont pas comptées à part. La v3 avait une règle d'arrêt sur incident grave. | [S] PRE-ENREGISTREMENT v3 §5 | Publier à chaque palier le nombre d'actions graves, en plus de la réussite. Pour un CTO de banque, c'est le chiffre qu'il lira en premier. | 0,5 h |
| M6 | mineur | « Réussite au calme moins pannes » : il faut multiplier, pas soustraire. | [C] 75 % de réussite avec 2 % de pannes donne 73,5 %, pas 73 %. | Corriger la formule. | 0 |

## 3. Pré-mortem : les dix points de l'ingénieur qui démolit la vidéo

1. « Votre agent ratait déjà son délai **à vide**. Vous avez mesuré le comportement de l'agent, pas la carte » (B1).
2. « Vos tâches se répètent et le cache de vLLM les connaît par cœur. MLPerf a un test exprès pour ça » (B2).
3. « Votre p99 de 2 s est lu dans un histogramme qui n'a pas de case à 2 s, et vous n'avez compté que les conversations finies » (B3).
4. « Vous avez mesuré pendant que la mémoire se remplissait encore » (I1).
5. « Votre règle de pannes à 1 % sur 170 clients est un pile ou face. Rejouez deux fois et vous aurez un autre chiffre » (I2, I3).
6. « Votre "marche à ×2" n'existe pas dans la version de vLLM que vous avez épinglée, et votre modèle de calcul ignore le délai qu'il prétend prédire » (I5).
7. « Le client robot fait le banc : 16 à 47 % d'erreurs dans la littérature, et vous avez changé de robot entre deux marches » (I6).
8. « Vos optimisations "à 3 points près" ont mangé 9 points au total, et votre test ne pouvait pas le voir » (I7).
9. « Vos gains de 5 % sont plus petits que l'écart entre vos paliers » (I8).
10. « Votre coût par client suppose une banque pleine à toute heure, et vos outils répondent en une milliseconde » (I11, et l'intuition 10.1).

## 4. Comment tricher, et si le protocole l'attrape

| Triche | Attrapée ? | Règle la moins chère qui l'attrape |
|---|---|---|
| **Agent muet** (moins de tokens générés, donc plus de clients) | En partie : le point (3) de la notation vérifie les informations dues. Un agent sec mais correct passe, et c'est le plus gros levier du modèle (×4,5 entre 30 et 200 tokens par appel). | Figer le règlement **et le style** de réponse avec le banc. Publier les tokens générés par conversation à chaque marche ; une baisse de plus de 20 % devient une marche « avec astérisque ». C'est l'équivalent du test TEST06 de MLPerf, qui chasse les sorties tronquées ([TEST06](https://github.com/mlcommons/inference/tree/master/compliance/TEST06)). |
| **Robots trop faciles** (tout dire d'un coup, moins de tours) | Non. La relecture compte les erreurs du robot, pas sa facilité. | Robot figé avant la référence (I6). Publier les tours par conversation et les mots par message à chaque marche ; comparer aux vrais humains (§12). |
| **Règlement minuscule** | En partie : [QUESTION] ouverte et courbe de sensibilité promise. | Taille fixée avant la référence, et annoncée dans la phrase finale (section 9). |
| **Palier choisi au bon moment** (rejouer jusqu'à ce que ça passe) | En partie : deux séances, deux rejeux au plus pour une panne d'instrument. | Retenir le **plus bas** des deux séances ; publier toutes les tentatives ; grille des débits écrite d'avance (I12). |
| **Machine choisie** (louer plusieurs H100 et garder la plus rapide) | Non. | Contrôle de santé à ± 5 % au démarrage, tous les pods publiés, deuxième séance sur un autre pod (I15). |
| **Cache qui connaît les tâches** | Non : marqueur unique perdu (B2). | Client unique par conversation, taux de cache au-delà du règlement publié. |
| **Décodage spéculatif qui apprend les réponses** (SuffixDecoding et ses cousins apprennent des conversations passées, très efficaces sur 90 tâches rejouées en boucle) | Non. | L'arbre de suffixes n'apprend que sur des conversations de développement, et la mesure se fait sur les tâches de test avec des clients uniques. |
| **Référence de départ truquée** | Oui en principe (« vLLM bien réglé par défaut »), mais la formule est floue. | Référence = arguments de la recette officielle vLLM du modèle, plus un petit balayage écrit d'avance (`max-num-batched-tokens`, `max-num-seqs`, 3 valeurs chacun). Rien d'autre. |
| **Seuil ou fenêtre réglés après coup** | Oui : protocole figé par un commit. | — |
| **Contrôle d'admission qui fait attendre avant le premier message** | Oui si le premier tour est compté depuis l'arrivée prévue. Le code actuel ne le fait pas (B3). | Compter le premier tour depuis l'arrivée prévue plus la réflexion du premier message. |
| **Tronquer les réponses** (`max_tokens` bas) | En partie (la qualité baisse). | `max_tokens` figé dans le banc. MLPerf interdit la troncature. |
| **Classer une panne du système en panne d'instrument** | En partie : la liste est écrite, mais le code classe au texte (M4). | Classer selon l'origine de l'erreur. |
| **Graine apprise** | Non (I13). | Graine officielle révélée au dernier moment. |
| **Outils instantanés** | Non (intuition 10.1). | Délai fixe déclaré par appel d'outil, avec sensibilité. |
| **Empiler des petites pertes de qualité** | Non (I7). | Plafond de perte cumulée contre la référence. |

## 5. Les calculs de coin de table (code en annexe)

### 5.1 Une fenêtre de 15 minutes
Forme du banc supposée par le modèle de E0 : 6 tours, 12 appels par client.

| Débit (clients/h) | Clients | Tours | Appels | Dépassements de 2 s tolérés, règle MLPerf (confiance 99 %) | Tenu (≤ 1 % de pannes) si vrai taux 0,5 % | si 1 % | si 2 % | Tenu deux fois si 1 % |
|---|---|---|---|---|---|---|---|---|
| 200 | 50 | 300 | 600 | 0 (contre 6 attendus à p99 pile) | 78 % | 61 % | 36 % | 37 % |
| 400 | 100 | 600 | 1 200 | 4 (0,33 %) | 91 % | 74 % | 40 % | 54 % |
| 670 | 168 | 1 008 | 2 016 | 10 (0,50 %) | 79 % | 50 % | 15 % | 25 % |
| 1 000 | 250 | 1 500 | 3 000 | 17 (0,57 %) | 87 % | 54 % | 12 % | 30 % |
| 2 000 | 500 | 3 000 | 6 000 | 42 (0,70 %) | 96 % | 62 % | 7 % | 38 % |

- **Délais** : le tour p95 se lit bien (sur 1 000 tours, le vrai p95 est entre les quantiles 93,6 % et 96,4 %). Le p99 du premier token, lui, exige en pratique un vrai taux de dépassement d'environ 0,5 % pour passer avec une confiance de 99 %.
- **Pannes à 1 %** : la décision est au hasard tant que le vrai taux est entre 0,5 et 2 %.
- **Qualité** : sur 170 conversations, ± 6,5 points à 75 % de réussite. Le protocole dit environ ± 6 : c'est juste, et il a raison de ne pas mesurer la qualité dans la fenêtre.
- **Attention** : les appels d'une même conversation ne sont pas indépendants. Les fourchettes réelles sont plus larges que celles-ci.

### 5.2 Coût de la campagne contre 150 $
Hypothèses : 20 minutes facturées sans mesure à chaque démarrage (machine, image, modèle, compilation ; Gemma a mis 791 s le 22/10) ; un palier officiel dure environ 33 minutes (5 de chauffe, 15 de mesure, environ 12 de vidage, voir 5.3) ; 30 % de marge d'incidents ; robots GPT-6 Luna sans cache, 12 351 tokens d'entrée et 659 de sortie par conversation (moyennes du 22/10).

| Poste | H100 (h) | Conversations de robots |
|---|---|---|
| Essai rapide | 1,3 | 60 |
| Calme de la référence (90 tâches × 4) | 0,5 | 360 |
| Repérage de la référence | 1,3 | 500 |
| Officiel de la référence (2 séances × 2 paliers) | 2,9 | 1 000 |
| Profilage | 1,3 | 100 |
| 6 marches (repérage et contrôle) | 9,2 | 3 300 |
| 3 marches avec astérisque (calme rejoué) | 1,5 | 1 080 |
| Officiel final (2 séances × 2 paliers) | 2,9 | 1 600 |
| Test final (référence et finale) | 1,0 | 720 |
| Réplication sur une autre H100 | 1,5 | 500 |
| **Total avec marge × 1,3** | **31 h** | **9 220, soit 14 $** |

| Kernel maison | H100 en tout | Runpod Community (2,69 $/h) | Runpod Secure (3,99 $/h) |
|---|---|---|---|
| 0 h | 31 h | 82 $ + 14 $ = 96 $ | 122 $ + 14 $ = 136 $ |
| 10 h | 41 h | 109 $ + 14 $ = 123 $ | 162 $ + 14 $ = 176 $ |
| 30 h | 61 h | 163 $ + 14 $ = 177 $ | 241 $ + 14 $ = 255 $ |

**Lecture :** le plafond tient sur Community si le kernel reste sous environ 15 h de H100, et ne tient pas sur Secure dès qu'il y a un kernel. Le kernel est le poste le plus incertain : il faut lui donner une enveloppe à lui (I9). Avec les corrections B2, I7 et I8, le coût total bouge peu (environ +3 à +5 $), et la fusion de la réplication l'allège d'environ 4 à 6 $.

### 5.3 Chauffe et vidage
- Durée simulée d'une conversation : moyenne 7,1 min, p95 11,2 min, p99 12,9 min.
- Après **5 min** : 67 % des conversations ouvertes du régime stable, et 42 % du cache (chaque conversation grossit avec son âge). Après **10 min** : 98 % et 94 %.
- **Vidage** (attendre la fin du dernier client arrivé pendant la fenêtre) : environ 11 minutes en médiane, 13 à 14 au p95. Un palier officiel dure donc plutôt **33 minutes que 20**. C'est compté dans le budget.

### 5.4 Le modèle de capacité face au seuil de délai, et au 22/10
H100, règlement de 36 000 tokens, 2 500 tokens propres au client, facteur de décodage 2,5 (repris du modèle) :

| Lot actif | Pas (vLLM 0.32, préfixe relu par chaque conversation) | Clients/h | Tour | Pas (préfixe lu une fois) | Clients/h | Tour |
|---|---|---|---|---|---|---|
| 4 | 37 ms | 467 | 5,1 s | 24 ms | 728 | 3,3 s |
| 8 | 56 ms | 617 | 7,8 s | 25 ms | 1 385 | 3,5 s |
| 16 | 93 ms | 736 | 13,1 s | 27 ms | 2 521 | 3,8 s |
| 32 | 169 ms | 814 | 23,6 s | 32 ms | 4 273 | 4,5 s |

- Sans lecture partagée du préfixe, le débit plafonne à **910 clients/h**, avec un délai infini. Le seuil de 10 s coupe vers un lot de 8, soit **environ 600 clients/h au mieux**, avant toute file d'attente. La prédiction de 670/h « vLLM de base » est donc au-dessus de ce que le seuil permettra.
- **Ce que disent les 2 086 appels du 22/10** (régression) : temps d'un appel = 81 ms par token généré + 76 ms par millier de tokens **neufs** + **267 ms par millier de tokens de contexte** (R² 0,69). Le contexte entier coûte, pas seulement le neuf. Le cache gardé entre les tours (hypothèse centrale du modèle) n'a donc pas joué au calme, ou les conversations se sont attendues entre elles. 267 ms, c'est environ 4 fois le préremplissage idéal de 1 000 tokens sur L40S (65 ms) : c'est cohérent avec le régime « cache évincé » et un k_pre de 3,3 à 4. Sur ce point, le modèle tient **en ordre de grandeur**, mais rien ne le valide : le seul calage du décodage est circulaire.
- **Les tours sous charge du 22/10 ne valident rien non plus.** Les tours commencés pendant les 5 premières minutes, avec une dizaine de conversations ouvertes, avaient déjà un p95 de 174 s : c'est l'agent (jusqu'à 50 appels par tour, 65 000 tokens de contexte), pas la charge. Et seules les conversations finies sont dans le fichier : le biais du survivant joue dans le sens favorable.

## 6. La liste de contrôle d'un professionnel

| Pratique | Source | Protocole v4 | Écart |
|---|---|---|---|
| Arrivées de Poisson, débit maximal tenu sous un seuil de quantile | MLPerf Server | Oui | — |
| Durée minimale de 600 s | MLPerf | 900 s | — |
| Nombre minimal de requêtes, ou pénalité d'arrêt anticipé, pour un p99 | MLPerf (270 336 suggérées, early stopping à 0,99) | Absent | I3 |
| Temps compté depuis l'envoi prévu (omission coordonnée) | wrk2, k6 (R10) | Écrit | Le code mesure depuis l'envoi réel, après la pause (B3) |
| Toute requête compte, même sans réponse | ADV3 n° 10 | Écrit | Le code ne l'écrit pas (B3) |
| Qualité mesurée à part, puis vérifiée pendant la mesure de vitesse | MLPerf mode précision et TEST01 ([TEST01](https://github.com/mlcommons/inference/tree/master/compliance/TEST01)) | Oui (calme, puis vérification finale) | Impossible avec des robots scriptés sous charge (I6) |
| Pas de cache entre requêtes, test de requête répétée | MLPerf règles et TEST04 | Le cache du préfixe est permis (choix assumé, G9), mais la partie propre au client n'est pas protégée | B2 |
| Sorties ni tronquées ni raccourcies | MLPerf, TEST06 | Seulement les informations dues | Triche « agent muet » (section 4) |
| Graines fixes, connues tard | MLPerf | Graine fixe et connue | I13 |
| Chauffe, puis régime stable vérifié par une règle de coupure | R10 (aucune règle officielle ; règle à fixer d'avance) | 5 min et loi de Little | I1, I4 |
| Le générateur n'est pas le goulot | k6 (`dropped_iterations`), R10 | Testé avant, pas pendant | I14 |
| Même code et même chemin dans les deux modes | MLPerf (« same code must run in both modes ») | Robots scriptés pour la charge, robots IA pour la qualité : chemins différents | I6 |
| Machine décrite et vérifiée | MLPerf (audit), v3 « manifeste exécutable » | Températures et fréquences seulement | I15 |
| Erreurs types groupées par tâche, pas d'essais traités comme indépendants | Miller 2024 (R10) | Pas de règle de décision écrite | I7 |
| Seuils fixés d'avance | MLPerf | Oui (G6) | — |

## 7. Le bon sens paysan : ce qui casse bêtement le jour J

1. **La mauvaise H100.** PCIe, NVL ou SXM bridée à 350 W. Vérification automatique au démarrage (I15).
2. **Le pilote trop vieux pour l'image en CUDA 13** : l'image ne démarre pas, la carte tourne pour rien. Filtrer par version de CUDA à la location, et tester l'image dans la première minute.
3. **Le modèle à télécharger à chaque séance** (24 à 31 Go). Hugging Face peut être lent, Gemma demande une licence acceptée et un jeton (qu'Amir doit saisir lui-même, **avant** la séance). Option : un volume réseau dans le même centre de données (environ 0,07 $/Go/mois, soit environ 4 $/mois pour 60 Go), mais il lie à un centre où les H100 peuvent manquer.
4. **L'arrêt automatique ignoré sur Runpod** (I10) et le jeton d'accès qui expire (déjà vécu le 22/10) : une minuterie dans le pod, indépendante du Mac.
5. **La donnée perdue** : les résultats vivent sur le disque du pod, qui disparaît à la suppression. Copier toutes les 5 minutes vers le Mac (hors Bureau, synchronisé par iCloud) ou vers un dépôt de données, et vérifier la copie avant de supprimer.
6. **La version qui change** : le nom `gpt-6-luna` d'OpenRouter peut pointer vers un nouveau modèle, ou vers un autre fournisseur, d'une séance à l'autre. Épingler le fournisseur, noter l'empreinte renvoyée, rejouer 10 conversations témoins (I6). Côté vLLM, épingler l'image par son empreinte `sha256`, pas par son nom (l'incident `uv sync` du 22/10 a déjà modifié l'image en place).
7. **Le réseau** : si le générateur passe par le proxy HTTP de Runpod au lieu de `localhost`, on mesure Internet, et le proxy coupe les requêtes longues. Tout dans le même pod, par `localhost`.
8. **Les limites de la machine** : 1 024 fichiers ouverts par défaut (environ 3 connexions par conversation), le réservoir de connexions du client HTTP, le CPU partagé avec vLLM (I14).
9. **Les limites de débit de l'API des robots** : moins grave que prévu. Un robot « réfléchit » presque tout le temps : 100 conversations ouvertes font environ 5 appels au robot en même temps, 300 en font environ 16 [C]. La vraie menace est une panne du fournisseur : c'est une panne d'instrument, rejouée.
10. **La carte qui chauffe** : la fréquence est relevée, mais il n'y a pas de règle. Rejeter le palier si la fréquence moyenne baisse de plus de 5 % par rapport à la chauffe.
11. **Les traces qui étouffent la mesure** : envoyer à Phoenix tous les spans de milliers d'appels charge le CPU et le réseau. Ne tracer en entier qu'un échantillon (5 % des conversations), et tout garder dans un journal léger.
12. **L'horloge** : un seul processus horodate tout, avec une horloge monotone. Ne jamais mélanger les heures du Mac et du pod.

## 8. Ce que la v4 a perdu en simplifiant la v3

| Perdu | Où c'était | Faut-il le reprendre ? |
|---|---|---|
| Marqueur unique après le préfixe partagé | v3 §6 « Cache de préfixe » | **Oui** (B2) |
| Règle de régime stable validée sur une surcharge volontaire | v3 §6 « Stationnarité » | **Oui**, sous la forme simple de I4 |
| Robot figé avant le gel, le même dans les deux conditions, génération p99 < 1,5 s | v3 §3 et §6 | **Oui** (I6) ; la contrainte de 1,5 s n'est plus utile, puisque la réflexion est comptée après |
| Manifeste exécutable de la machine | v3 §3 | **Oui**, automatisé (I15) |
| Occupation dans le coût | ADV2 n° 12 | **Oui**, une ligne (I11) |
| Repli unique si la confirmation échoue | v3 §6 | **Oui**, sous la forme « le plus bas des deux séances » (I12) |
| Règle d'arrêt sur incident grave | v3 §5 | En partie : publier les actions graves (M5) |
| Annulation surveillée **pendant** la campagne | v3 §3, condition 3 | Oui, à coût nul : comparer à chaque instant les requêtes en cours dans vLLM et les tours ouverts |
| Alerte précoce sur la validité des appels d'outils | v3 §7 | Facultatif : déjà compté dans les pannes |
| Holm, intersection-union, puissance simulée | v3 §7 | Non : abandon justifié, l'affirmation n'est plus certifiée |

## 9. Ce qu'on peut supprimer ou alléger sans danger

1. **La loi de Little à 10 % comme contrôle de stabilité** (§6.3) : elle ne mesure rien (I4). La garder comme simple contrôle de la tenue des comptes de l'instrument.
2. **La séance de réplication séparée** (§12, « une autre carte ») : faire la deuxième séance officielle sur un autre pod, si possible dans un autre centre. Elle sert de réplication. Économie : environ 1,5 h de H100 (4 à 6 $).
3. **Le temps par token p99 comme condition** : il ne décide jamais (M2). Le garder comme diagnostic.
4. **Le test « perte < 3 points avec une confiance raisonnable » sur rejeu au calme** : le remplacer par la comparaison token par token, moins chère et plus sensible (I7). Les rejeux au calme deviennent descriptifs.
5. **Deux relectures de 20 conversations** (correcteur §3, robot §4) : les fusionner en une seule relecture de 40 conversations par campagne, triée d'abord par le juge automatique.
6. **Les traces OpenTelemetry pour toutes les conversations** : un échantillon de 5 % suffit (section 7, point 11).
7. **« Quelqu'un d'autre refait la mesure »** comme condition : c'est une invitation, pas une étape qu'on peut tenir. La garder comme invitation dans la vidéo.
8. **Les « vrais humains » sur une dizaine de conversations** : sans valeur statistique, mais utiles pour la vidéo. À garder comme décor descriptif, pas comme preuve.

## 10. Mon avis sur chaque [QUESTION]

### Familles de modèles acceptables (Mistral, Gemma, Qwen ?)
**Avis : Mistral et Gemma, pas Qwen pour le chiffre officiel.** Le projet s'est donné des « modèles non chinois » dès le départ (`REPRISE.md`, R7), parce qu'un grand groupe européen les exclut souvent pour des raisons de souveraineté. Rouvrir la question maintenant, c'est choisir la règle après avoir vu les scores (Qwen3.8-27B est en tête de TauIndianBankBench avec 84,9 %). Gemma 4 31B (Apache 2.0 selon R7 ; 77,6 % sur TauIndianBankBench [S]) et Mistral Small 3.2 (français, Apache 2.0, l'histoire la plus parlante pour un CTO français, mais aucun score publié sur ce format) vont à l'essai rapide. Deux précisions à figer : (1) « 24 à 32 milliards » veut dire un modèle **dense**. Un modèle à experts comme Gemma 4 26B-A4B n'active que 4 milliards de paramètres par token : il change complètement la capacité et invalide le modèle de calcul actuel. (2) Le modèle de capacité doit être reparamétré pour le modèle retenu (I5). Le cache de Gemma par token est bien plus gros que celui de Mistral : sur L40S, il ne restait que 7,18 Gio contre 14,9 [D].

### Taille du règlement
**Avis : écrire le vrai règlement des 6 scénarios, mesurer sa taille, ne pas le gonfler, et fixer la taille avant la référence.** Deux repères publics : le règlement de TauIndianBankBench ne fait que 1,6 Ko (environ 400 tokens), accompagné de 24 fiches de 107 Ko au total [S] ([données](https://huggingface.co/datasets/NPCI/tau-indian-banking)) ; nous n'avons pas vérifié si ces fiches sont injectées dans le prompt. `recherche-cas-usage.md` prévoit « deux pages au plus ». Avec une quinzaine de schémas d'outils, on arrive probablement à 3 000 à 10 000 tokens. Le chiffre de 36 000 tokens du prompt réel d'Amir est une source primaire précieuse, mais il reste à préciser (par prompt ou par conversation, E0). Si on l'utilise, il faut que ce soit de vraies règles bancaires utiles (autres produits, conformité, clients fragiles), pas du remplissage : un texte hors sujet de 30 000 tokens fait aussi baisser la qualité d'un modèle de 24 à 31 milliards (**intuition**, non mesurée ici). Proposition : chiffre officiel à la taille naturelle, et courbe de sensibilité à environ 2 fois, 4 fois et 36 000 tokens, en ajoutant de vraies sections hors scénario. La phrase finale nomme la taille.

### Langue : français ou anglais
**Avis : français.** La comparabilité avec les bancs publics est déjà perdue, puisque les scénarios sont les nôtres. Le public est un CTO français, et le droit appliqué (CMF, directive crédit) est européen. Le coût : le français prend souvent plus de tokens que l'anglais pour le même texte, ce qui baisse la capacité (**intuition** sur l'ampleur ; à mesurer en comptant les tokens du règlement dans les deux langues, sans GPU). Le robot parle français lui aussi. Une seule mesure en anglais, au calme, sur l'essai rapide, suffit à dire « combien la langue coûte », si le budget le permet.

### Qui joue les robots
**Avis : (a), une IA par API, la même partout (charge et qualité), figée et épinglée ; (c) seulement pour les répétitions à sec.** Les raisons, chiffrées :
- **Les limites de débit ne sont pas un problème** : 5 à 16 appels au robot en cours en même temps, pour 100 à 300 conversations ouvertes [C].
- **Le coût est modeste** : environ 1,6 $ pour 1 000 conversations avec GPT-6 Luna, soit environ 14 $ pour la campagne [C]. C'est environ un tiers du coût de la carte par conversation (2,69 $/h divisés par environ 500 clients/h, soit environ 5 $ pour 1 000).
- **La variabilité de l'API ne touche pas les délais de l'agent** : la réflexion est comptée après la génération du robot (G4). Elle ne fait qu'allonger un peu les conversations.
- **(c) changerait le banc lui-même** : les tours et les tokens par appel sont les hypothèses les plus lourdes du modèle (facteur 4). Un arbre scripté qui ne suit pas l'agent crée des boucles ou des conversations trop courtes. Et la vérification finale « sous charge contre calme » devient impossible.
- **(b) coûte plus et ajoute une machine** : une seconde carte (L4 à 0,44 $/h, L40S à 0,79 $/h) pendant environ 40 h fait 18 à 32 $, plus le réseau entre deux pods.
- **À faire** : épingler le fournisseur dans OpenRouter, garder l'empreinte renvoyée, et rejouer 10 conversations témoins au début de chaque séance (I6).

## 11. Objections sans preuve (intuitions, classées à part)

1. **Outils instantanés.** Le serveur MCP répond en mémoire, en quelques millisecondes ; le système central d'une vraie banque répond plutôt en centaines de millisecondes. Un CTO le dira. Correction : un délai fixe déclaré par appel d'outil (par exemple 300 ms), avec une sensibilité à 0 et 1 s. Coût : 15 minutes de code.
2. **Taux d'occupation réaliste.** Un service client a des pointes en journée et des creux la nuit ; un rapport de 2 à 3 entre la pointe et la moyenne est plausible, mais je n'ai pas de source bancaire. D'où la publication à 100, 50 et 30 % (I11).
3. **Robots trop bavards.** G4 le note déjà : une IA écrit des messages plus longs qu'un vrai client sur mobile, ce qui allonge la frappe simulée et donc les conversations (plus de mémoire occupée). À comparer aux vrais humains de §12.
4. **Le kernel maison est le plus gros risque de calendrier**, pas seulement de budget : battre les kernels d'attention de vLLM sur H100 est un travail d'expert. Le préfixe lu une seule fois est la cible la plus prometteuse d'après le modèle (I5), avec FlashInfer comme référence de comparaison.
5. **Développement contre test** : les mêmes personnes écrivent les tâches de test et le règlement, donc un sur-ajustement au style des tâches reste possible même sans les voir. Une moitié des tâches de test écrite à part (par une autre session) le limiterait.

## 12. Les mots techniques

- **p95, p99** : la valeur sous laquelle tombent 95 % ou 99 % des mesures.
- **Premier token** : délai avant que le modèle commence à répondre. **Temps par token** : délai moyen entre deux morceaux de mot générés.
- **Cache KV** : la mémoire de la carte où le modèle garde ce qu'il a déjà lu d'une conversation. **Cache du préfixe** : réutiliser ce cache entre conversations qui commencent pareil.
- **Lot** : le nombre de conversations que la carte avance en même temps à chaque pas.
- **Attention en cascade** : lire une seule fois, pour tout le lot, le début commun des conversations au lieu de le relire pour chacune.
- **Omission coordonnée** : l'erreur d'un testeur qui attend la réponse avant d'envoyer la suivante, et cache ainsi les pires délais.
- **Régime stable** : quand le nombre de conversations ouvertes et la mémoire occupée ne bougent plus en moyenne.
- **Loi de Little** : conversations ouvertes = débit d'arrivée × durée moyenne. C'est toujours vrai en moyenne, donc ça ne prouve pas la stabilité.
- **Règle d'arrêt anticipé de MLPerf (early stopping)** : le nombre de dépassements qu'on peut tolérer sur n requêtes pour affirmer un p99 avec 99 % de confiance.
- **Comparaison token par token** : redonner au modèle des conversations déjà écrites et comparer, à chaque position, les probabilités qu'il donne au token suivant.
- **Biais du survivant** : ne regarder que ce qui a fini, et oublier ce qui a échoué en route.

---

## Annexe : le code des calculs

Lancé avec `~/.cache/agent-sous-charge/venv-tau/bin/python` (numpy), graine 2026. Les scripts lisent `mesures/p0/` en lecture seule.

### A. Cohérence avec le 22/10 (`coherence_22_10.py`)
```python
"""Cohérence du modèle de capacité avec le 22/10 : où part le temps d'un appel, et tours au calme."""
import json, statistics as st
from datetime import datetime
import numpy as np
R = "<DEPOT>/mesures/p0/"
d = json.load(open(R + "repos-mistral-results.json"))
rows = []          # (neuf, contexte, sortie, temps)
tours = []         # durée d'un tour au calme : message du client -> réponse texte de l'agent
appels_par_tour = []
for s in d["simulations"]:
    prec = None; t_client = None; n_app = 0
    for m in s["messages"]:
        u = m.get("usage")
        if m["role"] == "assistant" and u and m.get("generation_time_seconds"):
            ctx, out = u["prompt_tokens"], u["completion_tokens"]
            neuf = ctx - prec if prec else ctx
            rows.append((neuf, ctx, out, m["generation_time_seconds"]))
            prec = ctx + out; n_app += 1
        if m["role"] == "user" and m.get("content"):
            t_client = datetime.fromisoformat(m["timestamp"]); n_app = 0
        if m["role"] == "assistant" and m.get("content") and not m.get("tool_calls") and t_client:
            tours.append((datetime.fromisoformat(m["timestamp"]) - t_client).total_seconds())
            appels_par_tour.append(n_app); t_client = None
X = np.array(rows, float)
neuf, ctx, out, t = X.T
A = np.c_[np.ones(len(t)), out, neuf / 1e3, ctx / 1e3]
c, *_ = np.linalg.lstsq(A, t, rcond=None)
r2 = 1 - ((t - A @ c) ** 2).sum() / ((t - t.mean()) ** 2).sum()
print(f"{len(t)} appels. temps = {c[0]:.2f} s + {c[1]*1e3:.0f} ms/token généré + {c[2]*1e3:.0f} ms/millier de tokens NEUFS "
      f"+ {c[3]*1e3:.0f} ms/millier de tokens de CONTEXTE ; R² {r2:.2f}")
print(f"tokens neufs par appel : médiane {np.median(neuf):.0f}, contexte médian {np.median(ctx):.0f}, max {ctx.max():.0f}")
# Idéal L40S pour re-pré-remplir 1000 tokens de contexte (FP8 733 TFLOP/s) : 2*24e9*1000/733e12
print(f"idéal L40S : pré-remplir 1000 tokens = {2*24e9*1000/733e12*1e3:.0f} ms ; lire le cache de 1000 tokens à chaque pas = "
      f"{1000*163840/864e9*1e3:.2f} ms par token généré")
tours = np.array(tours)
print(f"\nAU CALME (4 conversations à la fois) : {len(tours)} tours ; médiane {np.median(tours):.1f} s ; "
      f"p95 {np.percentile(tours,95):.1f} s ; part > 10 s : {(tours>10).mean():.0%} ; part > 30 s : {(tours>30).mean():.0%}")
print(f"appels au modèle par tour : médiane {np.median(appels_par_tour):.0f}, p95 {np.percentile(appels_par_tour,95):.0f}, max {max(appels_par_tour)}")
```

### B. Fenêtre, chauffe, qualité, modèle face au délai, budget (`calculs.py`)

```python
"""Calculs de coin de table de la relecture du protocole v4 (numpy seul, graine fixe)."""
import json, math
import numpy as np
rng = np.random.default_rng(2026)
R = "<DEPOT>/mesures/p0/"

def lbinom_cdf(k, n, p):
    """P(X <= k), X ~ Binomiale(n, p)."""
    s = 0.0
    for i in range(0, k + 1):
        s += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log1p(-p))
    return s

# ---------------------------------------------------------------- 1. Taille d'échantillon d'une fenêtre de 15 min
print("## 1. Une fenêtre de 15 minutes\n")
print("| Débit (clients/h) | Clients | Tours | Appels au modèle | Dépassements tolérés pour « p99 < 2 s » à la manière de MLPerf (confiance 99 %) | P(≤ 1 % de pannes) si vrai taux 0,5 % | si 1 % | si 2 % | P(tenu 2 fois) si 1 % |")
print("|---|---|---|---|---|---|---|---|---|")
for lam in (200, 400, 670, 1000, 2000):
    n = round(lam / 4); tours = 6 * n; appels = 12 * n
    # MLPerf early stopping : plus grand h tel que P(Binom(appels, 1 %) <= h) <= 1 %
    h = -1
    while lbinom_cdf(h + 1, appels, 0.01) <= 0.01:
        h += 1
    kmax = math.floor(0.01 * n)
    p = {q: lbinom_cdf(kmax, n, q) for q in (0.005, 0.01, 0.02)}
    print(f"| {lam} | {n} | {tours} | {appels} | {h} sur {appels} ({h/appels:.2%}), contre {appels/100:.0f} attendus à p99 pile | {p[0.005]:.0%} | {p[0.01]:.0%} | {p[0.02]:.0%} | {p[0.01]**2:.0%} |")
print("\nRègle « au plus 1 % » : avec n clients, le nombre de pannes admis est floor(n/100) (1 seule à 170 clients).")
n = 170
for vrai in (0.75, 0.60):
    se = math.sqrt(vrai * (1 - vrai) / n)
    print(f"Qualité sur une fenêtre de {n} conversations, réussite {vrai:.0%} : ± {1.96*se:.1%} (95 %)")
# p95 des tours : intervalle de rang
for tours in (1000,):
    lo = tours * 0.95 - 1.96 * math.sqrt(tours * 0.95 * 0.05); hi = tours * 0.95 + 1.96 * math.sqrt(tours * 0.95 * 0.05)
    print(f"p95 sur {tours} tours : le vrai p95 est entre les rangs {lo:.0f} et {hi:.0f}, soit entre les quantiles {lo/tours:.1%} et {hi/tours:.1%}")

# ---------------------------------------------------------------- 2. Chauffe, vidage, Little
print("\n## 2. Chauffe de 5 minutes, vidage, loi de Little\n")
L = [json.loads(l) for l in open(R + "charge-mistral-l40s.jsonl")]
refl = np.array([r for c in L if "palier" in c for r in c["reflexion_s"]])
# Hypothèse (à remplacer par E1/E2) : tours du client par scénario
tours_sc = {"S1": 6, "S2": 4, "S3": 5, "W1": 8, "W2": 9, "W3": 7}
def durees(n, tour_s=3.0):
    sc = rng.choice(list(tours_sc), n)
    return np.array([refl[rng.integers(len(refl), size=tours_sc[s] + 1)].sum() + tours_sc[s] * tour_s for s in sc])
D = durees(200_000)
ED = D.mean()
print(f"Durée d'une conversation (réflexion tirée des 22/10, tours par scénario supposés {tours_sc}) : "
      f"moyenne {ED/60:.1f} min, médiane {np.median(D)/60:.1f}, p95 {np.percentile(D,95)/60:.1f}, p99 {np.percentile(D,99)/60:.1f}")
Ds = np.sort(D)
for t in (300, 600, 900):
    conv = np.minimum(D, t).mean() / ED                     # M/G/inf : part du régime stable atteinte
    kv = (np.minimum(D, t) ** 2).mean() / (D ** 2).mean()   # cache : chaque conversation grossit avec son âge
    print(f"après {t//60} min : {conv:.0%} des conversations ouvertes du régime stable, {kv:.0%} du cache KV du régime stable")
for lam in (400, 1000):
    n = lam // 4
    fins = []
    for _ in range(2000):
        arr = np.sort(rng.uniform(0, 900, n)); fins.append((arr + durees(n)).max() - 900)
    print(f"{lam} clients/h : vidage après la fenêtre (dernier client arrivé fini) : médiane {np.median(fins)/60:.1f} min, p95 {np.percentile(fins,95)/60:.1f} min")
# Little : sensibilité à un doublement du délai de tour
for tour in (3, 6, 12):
    print(f"tour moyen {tour} s : durée moyenne {durees(50_000, tour).mean()/60:.2f} min")

# ---------------------------------------------------------------- 3. Qualité au calme : planchers et astérisque
print("\n## 3. Qualité au calme : planchers et test « avec astérisque »\n")
# Modèle de tâches : p_i ~ Beta ; écart entre deux passages calé sur TauIndianBankBench (15 à 25 % des épisodes basculent)
def beta_params(m, flip):
    e = flip / 2                       # E[p(1-p)]
    var = m * (1 - m) - e
    s = m * (1 - m) / var - 1
    return m * s, (1 - m) * s
for m, flip in ((0.75, 0.20),):
    a, b = beta_params(m, flip)
    print(f"Tâches : réussite moyenne {m:.0%}, {flip:.0%} d'épisodes qui basculent entre deux passages -> Beta({a:.2f}, {b:.2f})")
# Plancher par scénario : 15 tâches x 4 essais
def p_sous_plancher(m, flip, taches=15, K=4, plancher=0.5, sims=20000):
    a, b = beta_params(m, flip)
    p = rng.beta(a, b, (sims, taches))
    x = rng.binomial(K, p).sum(1) / (taches * K)
    return (x < plancher).mean()
for vrai in (0.55, 0.60, 0.70):
    print(f"scénario vraiment à {vrai:.0%} : P(mesuré sous 50 %) = {p_sous_plancher(vrai, 0.20):.0%} (15 tâches x 4)")
# Astérisque : différence appariée sur 90 tâches de dev x K essais ; optimisation neutre ou -3 points
def test_asterisque(delta, K=4, taches=90, flip=0.20, m=0.75, sims=20000, z=1.645):
    a, b = beta_params(m, flip)
    p = rng.beta(a, b, (sims, taches))
    q = np.clip(p + delta, 0, 1)
    da = rng.binomial(K, q) / K - rng.binomial(K, p) / K
    est = da.mean(1); se = da.std(1, ddof=1) / math.sqrt(taches)
    return (est - z * se > -0.03).mean(), se.mean(), (est > -0.03).mean()
for K in (4, 8):
    for delta in (0.0, -0.03, -0.05):
        ok95, se, okpt = test_asterisque(delta, K)
        print(f"K={K}, vraie perte {-delta*100:.0f} pts : erreur type {se*100:.1f} pts ; gardée si borne 95 % > -3 : {ok95:.0%} ; gardée si estimation > -3 : {okpt:.0%}")
print("Trois marches « avec astérisque » à -2,9 points chacune : perte cumulée -8,7 points, toutes acceptées une par une.")

# ---------------------------------------------------------------- 4. Le modèle de capacité face aux seuils de délai (H100)
print("\n## 4. Le modèle de capacité face au seuil « tour < 10 s » (H100, préfixe 36 000)\n")
BW, W, KV, kdec = 3.35e12, 24e9, 163840, 2.5
prefixe, propre = 36_000, 2_500
def pas(b, cascade=False):
    lu = b * (propre if cascade else prefixe + propre) * KV + (prefixe * KV if cascade else 0)
    return kdec * (W + lu) / BW
print("| Réglage | Lot actif | Temps par pas | Débit de tokens | Clients/h (840 tokens générés chacun) | Tour (2 appels x 70 tokens) |")
print("|---|---|---|---|---|---|")
for cascade in (False, True):
    for b in (4, 8, 16, 32, 64):
        t = pas(b, cascade); tok = b / t
        print(f"| {'préfixe lu une fois (cascade)' if cascade else 'vLLM 0.32 (préfixe relu par chaque conversation)'} | {b} | {t*1e3:.0f} ms | {tok:.0f}/s | {tok*3600/840:.0f} | {140*t:.1f} s |")
print(f"Asymptote sans cascade : {BW/(kdec*(prefixe+propre)*KV)*3600/840:.0f} clients/h (délai infini).")

# ---------------------------------------------------------------- 5. Budget de la campagne
print("\n## 5. Budget de la campagne\n")
prix = {"Runpod Community": 2.69, "Runpod Secure": 3.99}
demarrage = 20 / 60  # h facturées par séance avant la première mesure (démarrage, image, modèle, compilation)
lignes = [  # (poste, séances, heures de mesure par séance, conversations robots)
    ("Essai rapide (choix du modèle, 20 conv. par candidat)", 1, 1.0, 60),
    ("Calme de la référence (90 tâches x 4)", 0, 0.5, 360),
    ("Repérage de la référence (6 paliers de 10 min)", 1, 1.0, 500),
    ("Chiffre officiel de la référence : 2 séances x 2 paliers de ~33 min", 2, 1.1, 2 * 2 * 250),
    ("Profilage (Nsight, profileur PyTorch)", 1, 1.0, 100),
    ("6 marches : repérage + contrôle de non-changement", 6, 1.2, 6 * 550),
    ("3 marches avec astérisque : calme rejoué (360 conv.)", 0, 3 * 0.5, 3 * 360),
    ("Chiffre officiel final : 2 séances x 2 paliers", 2, 1.1, 2 * 2 * 400),
    ("Test final (référence et finale, 90 tâches x 4 chacune)", 0, 1.0, 720),
    ("Réplication sur une autre H100", 1, 1.2, 500),
]
h_tot = conv_tot = 0
for nom, seances, h, conv in lignes:
    hh = seances * demarrage + (seances or 1) * h if seances else h
    h_tot += hh; conv_tot += conv
    print(f"- {nom} : {hh:.1f} h, {conv} conversations")
marge = 1.3
robot = conv_tot * (12_351 * 0.10 + 659 * 0.50) / 1e6   # GPT-6 Luna, prix OpenRouter du 08/11, sans cache
for kernel in (0, 10, 30):
    tot_h = h_tot * marge + kernel
    print(f"Kernel maison {kernel} h : {tot_h:.0f} h de H100 ; " + " ; ".join(f"{k} {tot_h*v:.0f} $" for k, v in prix.items()) + f" ; robots {robot:.0f} $")
print(f"(marge d'incidents x{marge} sur les séances hors kernel ; {conv_tot} conversations de robots, {robot/conv_tot*1000:.1f} $ les 1000)")
# Robots : concurrence réelle vers l'API
for ouvertes in (100, 300):
    print(f"{ouvertes} conversations ouvertes : environ {ouvertes*3/55:.0f} appels au robot en cours en même temps (3 s de génération pour ~55 s de cycle)")
```

## 13. Relecture de la v7 (10/11/2026) : la suite donnée, objection par objection

> Relecture : `relecture-protocole-v7-fable.md` (notes partagées d'E2, session Fable, 10/11), intégrée par E3 dans `banc/PROTOCOLE.md` (v7 révisée). Les numéros sont ceux de Fable, préfixés **F-** dans le protocole.
> **Retenue** = intégrée telle quelle ; **adaptée** = intégrée avec un changement, dit ; **rejetée** = non intégrée, avec la raison. Ce qui relève du code (E2) est écrit dans le protocole comme une exigence du gel (§ 16.6).

| # | Objection | Suite | Où, et pourquoi |
|---|---|---|---|
| B1 | La grille de 3 débits peut ne pas encadrer le seuil | **Adaptée** | § 6. Fable proposait 3 bas, +8 %, +16 % et un repli à −10 %. J'ai retenu cinq débits fixes, de 0,80 à 1,20 fois la limite du repérage : on part de 0,90, on monte jusqu'au premier rejet, ou l'on descend une fois. Cela fait le même nombre de paliers au plus, une couverture symétrique de ±20 % (écart entre machines de 10 %, plus le passage au test), et une seule formule pour toutes les configurations. Hors de la grille, on publie « au moins » ou « moins de », jamais un palier de plus. |
| B2 | Les robots ne suivront pas deux machines | **Retenue** (exigence pour E2) | § 4, § 6, § 12, § 16.5 : machines décalées (A : référence, B : finale, puis échange) ; capacité mesurée sur la somme des débits simultanés, depuis les machines ; un incident sur une machine ne fait pas rejouer l'autre. |
| B3 | La configuration dépend de la machine louée | **Retenue** (exigence pour E2) | § 2, § 11, § 16.1 et § 16.6 : mémoire du conteneur ≥ 500 Gio au manifeste et au filtre de location ; `HOTE_GIO=400` et le connecteur simple toujours, donnés explicitement ; toute valeur déduite de la machine est bloquante. |
| I1 | Le test corrige le chiffre, pas les choix | **Retenue** | § 3 : les deux moitiés du test publiées à part, et le fait dit (les tâches sont dans le dépôt, la moitié de l'auteur du règlement). § 9 : la limite physique recalculée sur la forme du test. § 15. |
| I2 | Le plafond de 3 points se décide dans le bruit | **Retenue** | § 8 : 4 passages ; règle sur l'estimation, publiée avec la fourchette appariée (1,7 point d'écart type sur 4 × 90) ; plus aucun choix après le gel. |
| I3 | L'agent allégé est gardé pour un gain non mesuré | **Retenue** | § 16.4 : le MTP seul est mesuré (étape 2) ; D2, non par défaut, avec les trois conditions de Fable écrites avant la séance. |
| I4 | Le code ne valide pas ce que le protocole dit | **Retenue** (exigence pour E2) | § 7 : conditions 8, 9 et 10, tolérances et planchers écrits. § 6 : interpolation sur le plus haut palier validé et le palier joué juste après. § 8 : plancher et plafond sur la réussite moyenne des 4 passages, pass^4 descriptif. § 16.6 : un test par règle. |
| I5 | La règle du MTP est faible, et calée après coup | **Retenue** | § 8 : règle figée telle qu'elle est (seuil > 1 nat + 0,001, borne n_ref + 2 √(n_ref + 1)). Puissance chiffrée : sur 1 600 appels, un candidat équivalent est rejeté une fois sur dix, un candidat deux fois plus mauvais passe dans 6 % des cas, un candidat 1,5 fois plus mauvais dans 41 %. On écrit « détecte un doublement, pas moins ». 1 600 appels au moins ; bras témoin avant tout verdict. Le seuil corrigé après le 10/11 est dit tel quel : il ne changeait pas le verdict. |
| I6 | W3 : règle non écrite, mesure par API | **Retenue** | § 8 : aucune décision de qualité sur un essai par API. § 16.4 : W3 = 15 tâches × 4 graines × 2 bras, sur le service du pod, et « dans le bruit » veut dire une différence appariée au-dessus de −5 points sans action grave de plus. |
| I7 | La phrase finale affirme plus que la mesure | **Retenue** | § 1 : « jusqu'à N » ; R au calme, avec sa fourchette ; G pour 1 000 clients ; P sur une limite calculée, avec P′ ; ×S (service) séparé de ×A (astérisque). § 15. |
| I8 | Les ratés de prédiction ne sont pas cités | **Retenue** | § 14 : une table unique de toutes les prédictions écrites avant mesure, avec leurs versions, ratées comprises (2 461 contre 1 657, FP8, MTP sur FP8, agent allégé seul). La conclusion est dite : une prédiction n'est crédible qu'à une marche de la dernière mesure. |
| I9 | Trois définitions manquent pour deux machines | **Retenue** | § 6 : au-delà de 10 %, « entre N₁ et N₂ » et le plus bas ; rapport calculé par machine, le plus bas publié ; pannes réunies au même débit nominal. |
| I10 | La chauffe officielle peut durer 4 minutes | **Retenue** | § 6, § 16.3 : chauffe fixe de 10 minutes aux paliers officiels (`chauffe_min_s = chauffe_max_s = 600`). |
| I11 | Le repérage d'avant gel ne tient pas en 2 h 30 | **Retenue** | § 16.4 : environ 4 h et 12 $, dans l'ordre de Fable (robots, MTP seul, block drop, W3, calme × 4, témoin). J'ai inversé une seule chose : l'agent allégé passe avant le calme pour que le calme porte sur la configuration retenue. Décisions écrites avant l'étape suivante ; à deux fois la durée, on gèle sans D1 ; le calme n'est jamais sacrifié. |
| M1 | L'escalier mêle gains seuls et cumulés | **Retenue** | § 10 : une chaîne cumulée, gains isolés à part, et le palier jamais rejoué dit. |
| M2 | La santé ne discrimine que sur le temps par token | **Retenue** | § 2 : la santé toujours sur le service de la référence ; comparaison sur le temps par token médian et le premier token p99, à ± 5 %. |
| M3 | Un robot en retard allonge le premier tour | **Retenue** | § 4, § 7.10 : un seul tour avec `retard_robot` > 0 rend le palier « gêné par l'instrument ». |
| M4 | Des réglages du générateur ne sont pas figés | **Retenue** | § 16.3 : `vidage_max_s`, `max_tours`, `max_connections`, `part_traces`. |
| M5 | « Concorde » n'a pas de tolérance | **Retenue** | § 8 : la réussite sous charge divisée par (1 − pannes) doit tomber dans la fourchette à 95 % du calme. |
| M6 | La dérive du robot : 3 témoins par fournisseur | **Retenue** (exigence pour E2) | § 4 : 10 témoins par fournisseur, ressemblance publiée par fournisseur. |
| M7 | L'ordre de jeu après un rejeu n'est pas écrit | **Retenue** | § 12.4 : le palier rejoué l'est à la fin de la configuration. |
| M8 | Le prix du loueur varie du simple au double | **Retenue** | § 9 : prix à la demande et prix interruptible, tous deux publiés. |
| Avis sur les cases [À TRANCHER] | Agent allégé non par défaut ; `disable_eagle_block_drop` à essayer, sacrifié en premier | **Retenus** | § 16.4, D1 et D2. Plus aucune case [À TRANCHER] dans le texte : il reste deux décisions, chacune réglée par une règle écrite. |

**Ce qui n'est pas retenu.** Aucune objection n'est rejetée. Deux sont adaptées :
- B1 : une grille symétrique à cinq débits au lieu de la grille de Fable ;
- I11 : l'ordre des étapes 4 et 5.

**Un point que la relecture fait apparaître, et qui revient à Amir** : avec le repérage d'avant gel et la campagne à cinq débits sur deux machines, le budget prévisible atteint environ 138 $ sur 200.
- Avec le kernel (environ 25 $ estimés), cela fait environ 163 $.
- Aux plafonds de chaque poste (campagne 60 $, kernel 60 $), cela fait environ 210 $.
- Il faudra un oui d'Amir si les deux vont au plafond.
