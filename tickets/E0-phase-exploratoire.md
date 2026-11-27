# E0 · recherche · Phase exploratoire : figer le banc, puis prédire avant de louer

**Statut :** lancée le 04/11 à 19 h, pilotée par la session coordinatrice ; trois sessions de recherche proposées (E1, E2, E3) ; le modèle de calcul se fait dans la session coordinatrice · **Né de :** G11 et des échanges avec Amir du 04/11

## Recentrage du 04/11 (consigne d'Amir)
- **D'abord figer le banc** : outils MCP, fonctionnalités, comportement du client type, notation. Ensuite, on optimise contre ce banc sans plus le changer.
- **Comme dans la vidéo du serveur à 12 dollars** : des utilisateurs synthétiques au comportement connu et reproductible. Le réalisme sert à choisir les paramètres ; il ne bloque pas l'avancée.
- **Un prompt métier réaliste** sur un cas d'usage couvert pèse environ 36 000 tokens (à préciser : par prompt ou par conversation). Le banc doit porter un préfixe partagé de cet ordre.
- **PRET-A-LANCER.md (01/11) est caduc** : il relance la recette P0 sur banking_knowledge. Ne pas la jouer.
- Pilotage : Claude pilote de A à Z en sessions ; les règles de dépense de CLAUDE.md restent valables tant qu'Amir n'a pas écrit de plafond.

## Décisions actées le 08/11 (oui écrit d'Amir)

- **Les 6 scénarios sont figés**, à parts égales (un sixième chacun) : S1 carte perdue ou volée ; S2 virement non arrivé ; S3 plafond relevé 30 jours ; W1 alerte fraude, « ce n'est pas moi » ; W2 difficulté de paiement d'un crédit (report ou étalement) ; W3 contestation d'un paiement chez un commerçant, sans bloquer la carte. W1 et W3 s'ouvrent par la même phrase, « je ne reconnais pas ce paiement ». Détail et sources : `banc/recherche-cas-usage.md`. À vérifier pendant E1 : les seuils déduits (S2, S3, W2) et les articles de loi.
- **Budget** : 150 $ au plus, le moins possible ; écrit dans `CLAUDE.md`.
- **Observabilité poussée** exigée par Amir : chaque requête, chaque outil, chaque tour du client, la mémoire de la carte, visibles en direct et rejouables (ticket E2).
- **Accès Runpod** : le connecteur MCP Runpod est refusé (clé rejetée), mais SkyPilot accède à Runpod avec la clé enregistrée (`sky check runpod` vert le 08/11). On passe par SkyPilot.
- **Mesure d'un palier** : repérage en paliers de 10 minutes, chiffre officiel sur des paliers de 20 minutes dont on compte les 15 dernières.

## Consignes d'Amir du 08/11 (provisoires jusqu'au vendredi 13/11)

- **Scénarios** : des demandes que les banques veulent vraiment automatiser, pas seulement du service client de base. Piste : 3 simples (carte perdue, virement non reçu, plafond) et 3 « waouh » (alerte fraude, difficulté de paiement d'un crédit, contestation d'un paiement). Recherche sourcée en cours : `banc/recherche-cas-usage.md`.
- **Mélange équitable et figé** : chaque scénario a la même part dans la charge, pour qu'on ne puisse pas gonfler le chiffre avec des conversations faciles. Le mélange ne change pas d'une optimisation à l'autre.
- **Charge tenue dans la durée** : un palier ne compte que s'il est tenu longtemps (la vidéo de référence dit 5 minutes). Chez nous une conversation dure environ 5 minutes, donc 5 minutes ne voient passer qu'une génération de clients et la mémoire n'est pas encore pleine. Proposition : tenir 20 minutes et ne compter que les 15 dernières.
- **Carte** : H100 recommandée plutôt que L40S. Elle est connue du public, et les kernels les plus poussés sont écrits pour elle. Elle coûte environ 2,9 $/h au lieu de 1,1 $/h, à vérifier avant location.

## Ce que « banc figé » veut dire (livrable de la phase)
Un fichier versionné `banc/SPEC.md`, avec ses graines, qui fixe :
1. Les intentions des clients et leur mélange : bloquer une carte, contester une opération, virement non reçu, plafond, frais, transfert à un conseiller, par exemple.
2. Les outils MCP : noms, entrées, sorties, effets sur la base.
3. Le prompt métier : structure, taille du préfixe partagé, taille propre à chaque client.
4. Le client synthétique : sa façon de parler (modèle par API, script ou rejeu), son nombre de tours, son temps de réflexion par tour (loi et paramètres), sa patience, ses abandons.
5. L'arrivée des clients : processus et profil de la journée.
6. La notation : état final de la base et actions requises ; réussite attendue d'un modèle qui tient sur une carte.
7. Le modèle et la carte de référence.

## Organisation
| Ticket | Qui | Objet | Rend |
|---|---|---|---|
| E0, étape 1 | session coordinatrice | Modèle de calcul calé sur le 22/10, sensibilité, coût API contre GPU | section « Modèle de calcul » ci-dessous |
| [E1](E1-banc-fige.md) | session « Banc : domaine, outils, prompt » | Points 1, 2, 3, 6 et 7 | `tickets/E1-banc-fige.md` |
| [E2](E2-client-synthetique.md) | session « Client synthétique et charge » | Points 4 et 5, et la méthode de mesure | `tickets/E2-client-synthetique.md` |
| [E3](E3-optimisations-service.md) | session « Optimisations de service » | L'escalier des optimisations, état de l'art vérifié | `tickets/E3-optimisations-service.md` |
| E4 | session coordinatrice | Synthèse : `banc/SPEC.md` proposé à Amir, escalier prédit, critères d'arrêt, pré-mortem, budget | à venir |

## Modèle de calcul (04/11, session coordinatrice)
Script : `outils/modele_capacite.py` (`python3`, sans dépendance). Données : `mesures/p0/repos-mistral-results.json`, 2 086 appels réels du 22/10.

### Profil réel d'une conversation du 22/10 (banking_knowledge, Mistral, médianes sur 154)
| Mesure | Valeur |
|---|---|
| Prompt système et outils | 3 588 tokens |
| Appels au modèle | 12 |
| Contexte final | 17 240 tokens |
| Tokens d'entrée cumulés | 142 706 (moyenne 240 850) |
| Tokens générés | 662 |
| Tours du client | 5 |

### Calage
- **Premier essai faux, et instructif.** Un facteur d'efficacité unique demandait 0,9 d'après la saturation et 11,5 d'après le repos. Cause : « saturation entre 2 et 4 par minute » est un débit d'arrivée auquel les délais explosent, pas un débit de conversations terminées (92 finies sur 667). Leçon pour E2 : mesurer les conversations terminées dans le délai, jamais le débit d'arrivée.
- **Mesuré** : au repos, 72 conversations par heure à 4 à la fois ; 0,099 s par token généré (régression sur 2 086 appels, R² 0,70), contre 0,039 s idéal au même lot et au même contexte. Facteur de décodage k_dec = 2,5.
- **Hypothèse** : pré-remplissage à 30 % du calcul crête de la carte (k_pre = 3,3). Nos données mêlent cache du préfixe et évictions : non séparable.
- **Contrôle** : le modèle donne 120 conversations par heure pour la charge du 22/10, dans la fourchette attendue (72 mesuré au repos, environ 150 au plus). Contrôle faible : k_pre est choisi, pas mesuré.

### Prédictions
Conversations terminées par heure, à saturation, avant le taux de réussite. Banc type : 6 tours du client, 12 appels au modèle, 200 tokens entrants et 70 générés par appel, 49 s de réflexion. Facteurs de calage reportés.

| Carte | Préfixe partagé | vLLM de base | + cache KV en FP8 | + attention en cascade |
|---|---|---|---|---|
| L40S | 20 000 | 265 | 394 | 659 |
| L40S | 36 000 | 177 | 285 | 606 |
| H100 | 36 000 | 670 | 1 059 | 2 070 |

Sensibilité (L40S, préfixe 36 000, tous les réglages ; référence 606) :

| Hypothèse | Bas | Haut | Capacité basse | Capacité haute |
|---|---|---|---|---|
| Tokens générés par appel | 30 | 200 | 1 090 | 242 |
| Appels au modèle par tour du client | 1 | 4 | 1 209 | 288 |
| Tours du client | 3 | 10 | 1 209 | 352 |
| Tokens entrants par appel | 80 | 1 000 | 705 | 304 |
| Temps de réflexion | 10 s | 90 s | 606 | 606 |

### Ce que le modèle dit
1. **Avec un long préfixe partagé, le goulot n'est pas la mémoire.** C'est la relecture du cache du préfixe à chaque pas de décodage, une fois par conversation du lot. Lire le préfixe une seule fois par lot (attention en cascade) double la capacité ; décharger le cache vers l'hôte n'apporte rien tant que la mémoire suffit. Prédiction falsifiable : E3 vérifie si vLLM l'active dans ce régime, la mesure tranchera.
2. **Le temps de réflexion ne change pas la capacité.** Il change le nombre de conversations ouvertes (loi de Little), donc la mémoire. Il ne pèse que si la mémoire manque. Correction de ce qui avait été dit à Amir le 04/11.
3. **La forme du banc pèse plus que toute optimisation** : tokens générés par appel (facteur 4,5), appels par tour et tours du client (facteur 4). E1 et E2 fixent donc le chiffre de la vidéo : il faut les figer et les justifier avant d'optimiser, et ne plus y toucher ensuite.
4. **Ordre de grandeur, L40S, préfixe 36 000, réussite de 70 % (hypothèse)** : environ 125 conversations réussies par heure en vLLM de base, environ 425 avec cache en FP8 et attention en cascade. Sous un délai visé, la capacité utilisable sera plus basse (file d'attente) : 70 à 80 % de la saturation, à mesurer.
5. **Coût, prix à vérifier en E4** : L40S à 1,09 dollar de l'heure, soit environ 0,006 dollar par conversation en base et 0,002 au mieux. Une conversation consomme environ 460 000 tokens d'entrée, dont 95 % de préfixe en cache, et 840 tokens générés. Côté API, le prix des tokens en cache décide donc du seuil de rentabilité.

### Limites
- Modèle de débit : ni latence, ni file d'attente, ni surcoût de planification.
- Lot de décodage fixé à 16 ; un seul point de calage pour le décodage ; pré-remplissage supposé.
- Chiffres des cartes tirés des fiches techniques, non revérifiés ; H100 : mémoire de cache estimée, pas mesurée.
- Ce qui le validerait : une heure de profilage sur la carte retenue (débit de pré-remplissage et de décodage par lot et par contexte), puis la courbe complète. À proposer avec sa page de dépense en E4.

## Prompt d'origine (04/11, 18 h 30)
Phase exploratoire du projet Agent sous charge. Zéro dollar de GPU. Appels d'API de moins de 2 dollars au total, et seulement si un calcul l'exige. Trois sessions au plus. Lis d'abord REPRISE.md, CARTE.md, tickets/G11-qualite-au-repos.md et mesures/P0-nuit-22-10.md.

But : savoir, avant toute location, quel résultat on attend, à quel point on en est sûr, et ce qui le ferait tomber. On n'explore pas tout. On classe les inconnues selon leur poids sur le résultat, et on creuse les plus lourdes à partir de la donnée brute.

### Étape 1. Le modèle de calcul (une session)
- Écris le modèle. Conversations réussies par heure = capacité × taux de réussite. La capacité se déduit de la bande passante et du calcul de la carte (modèle roofline), de la taille du préfixe partagé, de la part propre à chaque client, du nombre de tours, du temps de réflexion et de la mémoire de cache disponible.
- Cale-le sur nos traces du 22/10, tour par tour : il doit retrouver 2 à 4 départs par minute.
- Fais l'analyse de sensibilité : classe les hypothèses selon l'écart qu'elles produisent sur le résultat. Les trois premières pilotent l'étape 2.
- Calcule le coût par conversation réussie sur GPU loué contre API, en comptant le prix réduit des tokens en cache chez les API. Donne le seuil de rentabilité en taux d'utilisation.

### Étape 2. Les recherches en parallèle
Un agent par piste. Chacune finit en ticket, avec ses sources, ses chiffres et une recommandation.

- **A. La charge réelle d'un service client bancaire.** Temps de réflexion, nombre de tours, rythme d'arrivée dans la journée, rapport entre le pic et la moyenne. Sources brutes : conversations de service client horodatées publiques, traces Azure, BurstGPT et Mooncake, chiffres publiés par les banques. Applique la formule d'Erlang C à un GPU.
- **B. Le prompt métier réaliste.** Taille et structure des prompts d'agents en production : chiffres publiés, prompts système connus, et un gabarit réaliste. Conclus sur la taille du préfixe partagé et sur la part propre à chaque client.
- **C. Le cas d'usage et le banc.** Compare trois voies.
  - TauIndianBankBench : son code, son harnais, sa compatibilité avec notre serveur MCP, et dix tâches lues.
  - τ² retail.
  - Un domaine bancaire construit dans le moule de τ², avec une politique tirée de documents bancaires publics français.

  Critères : réalisme pour une banque, notation par état final, réussite au-dessus de 50 % pour un modèle qui tient sur une carte, coût de mise en place.
- **D. Les optimisations de service.** Fais l'état de l'art à jour sur sept pistes.
  - Le cache gardé entre les tours : Pensieve, CachedAttention, LMCache, Continuum.
  - Le préfixe partagé : attention en cascade, Hydragen.
  - Le décodage spéculatif pour agents : SuffixDecoding, EAGLE-3.
  - La planification agentique : Autellix.
  - Le contrôle d'admission.
  - Le cache en FP8.
  - Le non-déterminisme sous charge.

  Pour chacune, donne le gain mesuré par d'autres, sa disponibilité dans vLLM et son risque sur la qualité. Vérifie chaque référence et écarte ce qui n'existe pas.
- **E. La méthode de mesure.** Un simulateur (Vidur, ou un simulateur maison) calé sur une heure de profilage. Un générateur de charge en boucle ouverte, avec temps de réflexion. Des métriques de débit utile. La chaîne de mesure validée avec un faux modèle.

### Étape 3. La synthèse (une session)
- Une recommandation unique : cas d'usage, banc, modèle et carte.
- L'escalier des optimisations, chacune avec sa prédiction chiffrée et sa source.
- L'objectif chiffré de la boucle d'optimisation, et les critères d'arrêt écrits.
- Le pré-mortem : trois raisons pour lesquelles la vidéo raterait.
- Le budget de la phase suivante, ligne par ligne.
- Les questions qui restent pour Amir, une phrase chacune.

### Règles
- Toute affirmation a une source ou un calcul. Sinon, elle est marquée comme hypothèse.
- Tout chiffre de référence est revérifié à la source, jamais repris d'un résumé.
- Les trois tickets les plus lourds passent une revue adverse, par un agent qui n'a pas vu la conclusion.
- La carte, la reprise et les tickets sont mis à jour à chaque fin de session.
- Aucune dépense, aucune location.

### Preuve attendue
- Le modèle retrouve nos mesures du 22/10.
- Il ne dépasse jamais la borne physique de la carte.
- Il retrouve à 20 % près une mesure publiée indépendante, pour le même modèle et la même carte.

## Essai rapide sur H100 (09/11)
Fait le 09/11 (`mesures/essai-h100-09-11.md`). Décision de l'orchestrateur, en mode automatique : **Gemma 4 31B est le modèle du banc** (19/20 au calme, IC 95 % de 76 à 99 %, 0 action grave ; Mistral Small 3.2 : 13/20, 3 graves ; Fisher p = 0,022). Palier zéro tenu pour les deux. Robot : 0,0004 $ par conversation sur le vrai banc. Gemma décode 2,5 fois plus lentement (40 ms par token) et vLLM lui donne le moteur Triton : c'est la première cible de l'escalier. Prochaine étape : repérage de la limite de référence de Gemma, avec k_dec et k_pre mesurés.

## Préparation de la séance cumulée (12/11/2026, sans dépense)

`pod/cumul-h100-mac.sh` et ROLE=cumul réutilisent le rejeu, les mesures de cache/CPU et le routeur de folie2. Ordre : micro-bancs (15 min), témoin 31B puis trois leviers isolés et cumul avec qualité au calme (90), coût des pas à 3/8 tokens (15 min), noyaux FP8 disponibles, deux instances du 26B dès 370/min ×1,25. La priorité normale est isolée sur le connecteur simple, seul chemin qu'elle modifie ; le cumul active aussi la variable avec le natif privé. La cascade exige son banc BF16 juste. L'hôte vient de la mémoire du conteneur ; 26B sauté si 400 Gio au total ne sont pas disponibles.

Choix : aucune tête FP8 improvisée. Les sources locales de vLLM 0.32.0 n'offrent pas de méthode FP8 pour ParallelLMHead ; les options de GEMM sont consignées dans la page de dépense. La sélection réelle des noyaux et les refus de compatibilité seront conservés au banc. Aucun gain FP8 n'est retenu comme « mêmes réponses » sans vérification de fidélité.

Budget : 30 $ au plus, minuterie de 598 min à 2,80 $/h, réserve démarrage/copie de 40 min et robots de 0,20 $. Répétition complète impossible dans ce bac à sable (écoute locale interdite), idem pour 53 contrôles de charge sur 177 ; 156 tests d'outils initiaux et 6 contrôles d'orchestration passent, banc des pas et 14 cas FP8 aux valeurs attendues. Tests et répétition à relancer par l'orchestrateur, cases de la page non cochées. Aucun secret lu, aucun appel payant, aucune location.

## Lecture de la séance cumulée (12/11/2026, sans dépense nouvelle)

Résolution : `mesures/cumul-h100-12-11.md`. Le 31B cumul tient le tour à 8,295 s mais rate le premier token p99 à 2,991 s ; qualité 83/90. Le natif seul accumule la file (1,6539 s en moyenne) et rate à 28,406 s. Aucune synergie prouvée : la priorité modifie seulement le simple. Cascade numériquement juste mais refusée au contrôle du plan à une séquence ; gain uniquement à 48/64 dans le micro-banc. Vérification 3/8 et les trois GEMM échouent sur ninja absent du PATH : zéro mesure utilisable. 26B deux instances : borne [22 200 ; 27 720]/h, famille 2. Décision : préparer les corrections et les répétitions à 0 $, sans nouvelle location. Contrôle local : 162 tests d'outils réussis. Aucun changement de production, aucune clé, aucun réseau payant, push ou fusion.


## 15/11/2026 : préparation de la séance ultime, sans dépense

Demande d'Amir : une H100, 20 $ au plus, sans location ni clé pendant ce travail.
Sources lues : cumul du 12/11 § 6, scripts cumul/R1/location ; bancs réparés de
codex/seance-derniere ; analyse de la queue et plan 26B des deux branches citées.
Livraison : lanceur ROLE=ultime, minuterie depuis le prix et fraction d'hôte,
comparaisons alternées à sels identiques, statistiques appariées, qualité 90,
bancs sous 15 min, puis 26B deux instances et SGLang si compatible.
Le 26B reste famille 2 ; IC sur deux paires exploratoire. Les réserves pour les
reprises n'ont pas d'option validée ; saut explicite. La séance sera tronquée en
partant de la fin si son budget ne contient pas les derniers groupes complets.
Contrôles : 166 tests outils passent, puis 11 ciblés passent ; syntaxe shell et
diff vérifiés. Répétition complète et réseau à relancer par l'orchestrateur,
cases non cochées dans pod/page-depense-ultime-h100.md. Aucun gain GPU mesuré.
0 $, aucune clé lue, aucune location, aucun push ni fusion. Copie Git inscriptible :
/tmp/agent-sous-charge-ultime, branche codex/seance-ultime.


## 15/11/2026 : correction de la libération GPU entre bras ultime

Les PID des deux moteurs et du routeur sont arrêtés ensemble avant toute attente
mémoire. La fonction commune attend la fin de chaque processus, puis moins de
2 048 Mio utilisés sur la carte. Les délais de 60 s échouent explicitement,
y compris si la mesure GPU est impossible. Le service unique utilise la même
fonction. api26, mtp26, SGLang et limite26 passent tous par cet arrêt ; le repli
SGLang refuse de continuer si le nettoyage échoue. La limite31 propage aussi
l'échec de son arrêt. Un test simulé couvre la libération retardée et les trois
échecs (processus vivant, mémoire occupée, lecture impossible).
Aucune exécution GPU, aucune clé réelle, aucune location, aucun commit ici.
Contrôles : 168 tests outils réussis ; 6 tests ultime ciblés réussis ; syntaxe
shell et diff propres. Avec le Python du projet, la suite charge exécute 177
tests mais relève 53 erreurs d'écoute locale interdite (PermissionError).
La répétition complète à sec et la validation GPU ne sont donc pas acquises.
CARTE.md et REPRISE.md sont modifiés ensemble, sans préparer l'index ni commiter.

## 15/11/2026 : ports encore occupés entre bras ultime

La fin de l’arbre et la mémoire GPU libérée ne suffisent pas : le faux serveur
peut encore répondre à /health ou garder son port. Une attente commune de
60 secondes par port contrôle la réponse HTTP, la connexion TCP et la possibilité
de réserver le port. Elle s’applique après l’arrêt et avant chaque démarrage.
Le 26B garde son attente GPU après l’arrêt groupé des deux moteurs et du routeur,
puis contrôle les trois ports. `marche` renvoie explicitement zéro si l’arrêt
réussit ; un arrêt incomplet retire sa marque de réussite et renvoie un échec.
Les nouveaux tests couvrent un port réservé sans /health, le délai dépassé,
les trois ports du 26B et les retours de marche. Dix tests ciblés et 172 tests
outils passent. Suite charge : 160 tests, aucun échec, 1 ignoré ; modules de location
exclus par consigne. Répétition complète en cours ; bilan dans REPRISE.md.
Premier essai interrompu pour conflit avec un ancien processus non lancé par
cette session ; ses PID n’ont pas été touchés. Deuxième essai sur ports distincts,
après arrêt par PID des seuls processus de notre premier essai.

## 22/11/2026 : location 1 du plan (SFT de LFM2) préparée, rien loué, 0 $

Étape 4 de `banc/plan-22-11.md`, prête à louer sur un oui d'Amir. Page : `pod/page-depense-sft-lfm2.md`.
Une H100, l'atelier de toujours (échéance absolue, fin par la machine, copie continue, jamais de destruction sans copie
vérifiée). Cinq phases : test de chaleur (`pod/sft-lfm2-chaleur.sh`, versé au dépôt, avant toute installation) ; contrôle
technique de LFM2 brut (témoin sans spéculation puis suffix k = 4, 963/min, diagnostic seulement) ; SFT LoRA BF16 sur le
corpus certifié (`pod/sft_lfm2.py` : 66 modules, perte sur les cibles seules, règle de durée au 4e pas) et fusion ; qualité
au calme (360, robots), porte de poursuite ≥ 310/360 ; vitesse du LFM2 entraîné sans puis avec suffix, 963 puis 1 107.
Décisions prises ici, et pourquoi :
- l'ouverture du 26B est gardée telle quelle (≈ 0,5 $ de plus) : le chemin éprouvé de l'atelier ne change pas, et le
  rejeu converti pour LFM2 en a besoin (tokenizer de Gemma) ;
- une époque (≈ 300 pas) au lieu de deux : autant de pas que les deux époques du 26B (314), le corpus ayant deux fois plus
  de séquences ; la borne de 120 min coupe ou réduit, règle écrite et testée ;
- fusion plutôt que LoRA servi : la vitesse se mesure sans les noyaux du LoRA ; fusion testée exacte sur un LFM2 minuscule ;
- chauffe d'au moins 300 s pour tous les essais (retard de chauffe de suffix par instance, demande de l'orchestrateur) ;
- acceptation de suffix sur la fenêtre chaude seulement, refusée si une instance manque à un relevé ; « jetons par pas, tous
  les pas » rendu encadré (la coupe aux jetons d'arrêt), jamais un point unique (relectures de Sol) ;
- le verdict sémantique se calcule sur le Mac après la copie, avec sa relecture : il bloque la sélection, pas la phase 5 ;
- l'entraînement accéléré par le préfixe commun (≈ 10 fois moins de calcul) est écarté pour cette location : gradient
  tronqué, code non testé.
Chiffrage : ≈ 6,9 $ attendus (3 h 55), 13 $ au plus ; le crédit Vast (10,68 $) ne couvre pas les 11,50 $ de location et de
réserve chez Vast : dépôt d'au moins 0,82 $, 5 $ conseillés.
