# Historique : Agent sous charge, du 18/10 au 16/11/2026

> La trace complète de l'expérience, à relire d'un bout à l'autre. Elle est écrite le 16/11/2026 à partir des seules sources du dépôt et des journaux locaux :
> - les 298 commits (`git log`) ;
> - `CARTE.md` (journal de la carte), `REPRISE.md`, `METHODE.md`, `PRE-ENREGISTREMENT.md`, `banc/PROTOCOLE.md` ;
> - les tickets de `tickets/`, les mesures de `mesures/`, les pages de dépense `pod/page-depense-*.md` ;
> - les journaux de l'orchestrateur et des chaînes (`~/.cache/agent-sous-charge/seances/*-orchestrateur.log`, `~/.cache/agent-sous-charge/chaines/*.log`).
>
> Chaque chiffre renvoie à son fichier. Quand une source manque ou que deux sources se contredisent, c'est écrit. Les heures sont celles des sources (heure du Mac, sauf mention « UTC »).

---

## 1. En une page

### La question
« Votre agent bancaire tourne chez vous, sur votre GPU : combien de clients avant de cesser d'être fiable, à quel coût par conversation réussie ? » (Amir, 18/10, `CARTE.md`). Depuis le 08/11, elle se lit ainsi : combien de clients par heure un agent de service client qui **agit** (il écrit dans le système de la banque par 17 outils) sert-il correctement sur **une seule H100** louée, et de combien chaque optimisation fait-elle monter ce chiffre (`banc/PROTOCOLE.md` § 1).

### La méthode
- **Le banc** : la « Banque Aubépine », une fausse banque bâtie dans le moule de τ² (`banc/SPEC.md`, ticket E1). 17 outils servis par MCP (7 lectures, 10 écritures), un règlement de 3 436 tokens pour Gemma, 180 tâches, six scénarios à parts égales (S1 carte perdue, S2 virement non arrivé, S3 plafond, W1 fraude, W2 difficulté de paiement, W3 contestation). La notation se fait sur l'état final de la base.
- **Les clients** : des robots (GPT-6 Luna par OpenRouter) qui jouent le client. À partir du 11/11, les paliers sont joués **sans robots**, en rejouant 200 conversations enregistrées (le « rejeu »). Les robots ne servent plus qu'à la qualité au calme.
- **Le modèle** : Gemma 4 31B (retenu le 09/11, 19/20 contre 13/20 pour Mistral Small 3.2). Un second modèle, Gemma 4 26B-A4B, est étudié à part (« famille 2 », parce qu'il perd 9,4 points de qualité).
- **La mesure** : des paliers de débit fixe (clients par minute), tenus 10 minutes. Un palier est **validé** si le tour p95 reste sous 10 s, le premier token p99 sous 2 s, sans pannes, avec un régime stable. Le chiffre est le plus haut débit validé.
- **La discipline** : une prédiction écrite et commitée avant chaque séance payante, une page de dépense, une répétition à sec, une minuterie qui détruit la machine, une copie vérifiée.

### Les mots à connaître
- **Tour p95** : le temps entre le message du client et la réponse finale de l'agent, que 95 % des tours ne dépassent pas. Seuil : 10 s.
- **Premier token p99** : le temps avant le premier mot de chaque appel au modèle, que 99 % des appels ne dépassent pas. Seuil : 2 s.
- **Palier** : 10 minutes à un débit d'arrivée fixe (par exemple 197 clients par minute). **Genou** : le débit où tout s'effondre.
- **Cache KV** : la mémoire où le modèle garde ce qu'il a déjà lu. **Hôte** : ce cache recopié dans la mémoire du processeur (400 Gio) quand la carte n'a plus de place.
- **Gabarit** : les outils figés au début du prompt, pour que tous les clients partagent un long début commun, déjà calculé.
- **Préremplissage** : la lecture du prompt par le modèle avant d'écrire. **Morceaux de 512** : on le découpe en morceaux de 512 tokens au plus, pour qu'il ne bloque pas les autres clients.
- **MTP** : le modèle propose plusieurs tokens d'un coup, puis les vérifie (décodage spéculatif). **FP8** : des nombres sur 8 bits au lieu de 16.
- **Témoin et levier** : on joue la configuration de base (témoin), puis la même avec un seul changement (levier), en alternance, sur la même machine.

### Le meilleur résultat au 16/11
- **Gemma 4 31B : au moins 11 820 clients par heure**, avec la qualité au calme de 81 à 83 sur 90 (`mesures/folie2-h100-11-11.md`). C'est **×7,1 sur la référence** de 1 657 clients/h du 09/11 (`mesures/marches-h100-09-11.md`).
- **Le meilleur réglage connu** est la pile « cumul sans natif privé » (cache BF16, f1 à 32, place à 0,97, hôte de 400 Gio, MTP à 3) avec les **morceaux de préremplissage de 512 tokens**. À 197/min, sur 3 passages et 2 machines : tour p95 de 6,0 à 6,5 s et premier token p99 de 1,30 à 1,38 s, 2 passages validés sur 3, qualité 83/90 (`mesures/ultime-h100-15-11.md`, `mesures/limite512-h100-16-11.md`). Le genou est entre 197 et 240/min, soit 11 820 à 14 400 clients/h ; l'estimation de 12 000 à 13 200 n'est pas mesurée.
- **Gemma 4 26B-A4B, en deux instances sur la même carte** : entre 22 200 et 27 720 clients/h, mais qualité 297/360 contre 331/360 pour le 31B (`mesures/cumul-h100-12-11.md`, `mesures/folie-h100-11-11.md`).
- **Rien n'est officiel** : toutes les séances sont des repérages. Le protocole v7 n'est pas gelé, et la campagne officielle n'est pas jouée.

### L'argent
- **Environ 141 $ selon l'addition des sources, 143 $ selon `REPRISE.md`**, sur un plafond de 215 $ (détail et écarts au § 3).
- Répartition : environ 91 $ de H100 chez Vast, environ 10 à 12 $ de L40S avant le 08/11, environ 40 $ de robots par OpenRouter.
- Le reste du budget est d'environ 72 $ (`mesures/limite512-h100-16-11.md` § 7). Crédit Vast restant : 38,77 $ (`chaines/chaine-ultime.log`).

### Ce qui reste à faire (`REPRISE.md`, `mesures/limite512-h100-16-11.md` § 7)
1. Corriger la recherche de limite : ne s'arrêter qu'en cas d'effondrement, et lire le débit des alternances sur la limite mesurée, jamais l'écrire d'avance.
2. Corriger la règle de sélection des leviers (l'IC à deux paires ne peut pas filtrer).
3. Geler le protocole v7 sur les morceaux de 512, avec une grille serrée (197, 205, 210, 215, 220, 230/min) et des répétitions sur plusieurs machines.
4. Tirer la graine officielle, puis jouer la campagne officielle (deux machines).
5. La vidéo (`video/`, scénario en version 2 du 10/11).
Codex est en pause depuis le 15/11, à la demande d'Amir.

---

## 2. Chronologie jour par jour

### Samedi 18/10 : le cadrage
**Décidé** (`CARTE.md`, « Ce qui est déjà tranché » ; tickets R1 à R10, G1, G9) :
- La question, posée par Amir.
- Le cas d'usage bancaire : le domaine banking_knowledge de τ³-bench (97 tâches, 698 documents), notation par état final de la base.
- Deux modèles non chinois : Mistral Small 3.2 (européen) et Gemma 4 31B. Ni Qwen, ni DeepSeek, ni Llama 4 (R7).
- Un seul GPU, tout en réel, aucun simulateur (Amir).
- L'angle est libre : personne ne publie la qualité par palier de charge sur un agent à outils (R3).
- La L40S est d'abord confirmée (R2). Le ticket G2 recommande la L40S à environ 0,79 $/h.

**Construit** :
- Le pré-enregistrement passe de v0 à v3 en une soirée, après trois revues adverses :
  - Gemini (ADV1, 11 objections, 7 retenues) ;
  - GPT-6 Astra en fusion de trois modèles (ADV2, 13 objections retenues) ;
  - Astra seul par API (ADV3, 0,21 $, 12 objections retenues, 3 exigences supprimées).
  La v3 ne certifie qu'une seule affirmation : un modèle, une carte, un site, 57 tâches (`PRE-ENREGISTREMENT.md`).
- `METHODE.md` : la porte du tableau blanc (une tranche n'est close que si Amir l'explique à l'oral), les décisions prêtes à posséder, les micro-leçons (commit 84ada94).

**Séance GPU, P1.1** (`tickets/P1-prototype.md`) :
- RunPod Secure, pod L40S à 1,09 $/h, EU-NL-1, de 19 h 09 à 19 h 45 UTC.
- vLLM 0.32.0 sert Mistral Small 3.2 en FP8 : 97 712 tokens de cache, et `curl` renvoie un appel d'outil propre.
- Coût de la séance non écrit à part (inclus dans les 4,50 $ de P1). Un premier essai a été refusé faute de solde, puis recrédité par Amir.

**Erreurs et corrections** :
- Le volume de 100 Go ne tient pas les poids en double.
- vLLM bascule seul sur le format mistral et télécharge 48 Go en douce. Corrigé par `--config-format hf --load-format safetensors`.
- `pip` est refusé par Ubuntu 24.04 : on passe à uv.

### Dimanche 19/10 : la taille d'une conversation
**Décidé** : le partage des 97 tâches en 40 de développement et 57 de confirmation, graine 20261019 (`donnees/partage-taches.json`). Reformulation d'Amir : « on garde des tâches jamais vues, parce que réussir sur des cas inconnus vaut plus qu'un score sur des cas appris » (`tickets/P1-prototype.md`).

**Erreurs** :
- L'hôte RunPod tombe en panne (« Driver/library version mismatch »). Leçon : le disque est lié à une machine.
- Il n'y a plus aucune L40S libre dans le monde ce soir-là.

**Construit** : SkyPilot sur cinq loueurs (D2, a46ec52) : Lambda, Nebius, RunPod, Shadeform, Vast. Le connecteur Vast de SkyPilot est en échec.

**Séances GPU** :
- **P1.2** : Nebius eu-north1, L40S spot, 0,75 $/h, 31 Go de mémoire vive (chargement du modèle en 600 s). Une tâche jouée de bout en bout, `task_004`, note 0 (`mesures/p1-2/`).
- **P1.3** : Nebius, L40S spot, 0,85 $/h, 64 Go de mémoire vive (chargement en 16 s), de 22 h à 22 h 40 UTC.
  - 12 tâches, 4 à la fois.
  - **Contexte maximal médian : 14 822 tokens.** La prédiction d'Amir (15 000) est juste.
  - Le cache des débuts de conversation est réutilisé à 74,5 %.
  - `task_022` boucle : 86 appels d'outils (`mesures/P1.3.md`).
- Coût de chaque séance non écrit à part (dans les 4,50 $ de P1).

### Lundi 20/10
- La feuille de route et le budget estimé sont écrits (100 à 170 $ sur L40S, 180 à 300 $ sur H100 ; `CARTE.md`).
- Piste d'Amir pour la vidéo (G7) : une courbe qui part du bas, d'Ollama jusqu'à « et si on achète une H100 ? ».
- L'ancien pod RunPod est supprimé (il restait facturé environ 0,65 $ par jour à l'arrêt).
- **P1.4, décision d'Amir** : « la base vit côté serveur, accessible par MCP, c'est réaliste », une base par conversation. Le serveur MCP de la banque est écrit, avec zéro écart en re-notation (351d379).

### Mardi 21/10 : fin du prototype
- **P1.5** : la fuite de mémoire du serveur MCP est réparée. Résultat : **0 écart sur 1 246 appels et 194 empreintes**, en série et à 8 en parallèle. MCP coûte 1,8 ms par appel en médiane (`mesures/P1.5.json`).
- **Exception à la porte, décidée par Amir** : P1.6 et P1.7 sont enchaînées dans une seule séance, budget de 3 $ (« un peu plus si besoin »).
- **Séance GPU P1.6–P1.7**, trois lancements :
  1. RunPod Australie : `apt` absent de l'image.
  2. RunPod Australie : `nvcc` introuvable.
  3. Nebius Finlande en spot : réussi.
  Coût : environ 1,10 $.
- Résultats :
  - les traces OpenTelemetry vont jusqu'à l'intérieur de vLLM ;
  - aucune écriture n'est exécutée après un abandon (sur 1 563 appels) ;
  - les générations sont arrêtées en 0,22 s.
- **Erreur notable** : τ³ fixe la graine de `random`, et OpenTelemetry y tirait ses identifiants de trace. Chaque essai reprenait donc les identifiants du précédent. Corrigé par `os.urandom`.
- **Décisions d'Amir** (2e3e669) :
  - G5 : le client simulé passe par API ;
  - G2 : le choix du GPU est tranché au pilote ;
  - P0 : pilote accordé, plafond de 80 $ ;
  - D1 : image Docker publique.
- **D1** : l'image (vLLM 0.32.0, τ³ épinglé) est construite par GitHub Actions. Trouvaille : vLLM 0.32.0 embarque PyTorch pour CUDA 13.0, alors que nos recettes visaient 12.8 et marchaient par chance.
- **Séance GPU D1** : vérification sur une L40S Nebius en spot. 24 min 48 s de la location au modèle, dominées par les téléchargements. Environ 0,30 $ estimés avant la séance ; le coût réel n'est pas écrit (`tickets/D1-image-docker.md`).
- **P1 terminé** : sept tranches, environ 4,50 $ de GPU et 0,05 $ d'OpenRouter (`tickets/P1-prototype.md`).

### Mercredi 22/10 : la nuit du pilote
**Décidé par Amir** (`tickets/G4-utilisateur.md`, `tickets/G6-seuils.md`) :
- G4 : un temps de réflexion réaliste (environ une minute par tour) et un escalier continu, « escalier continu jusqu'à ce que le temps de réponse ne soit plus adéquat ».
- G6 : premier token à 2 s, 200 ms entre deux tokens, tour à 10 s, patience de 30 s. Question d'Amir : « peut-on être plus relax ensuite ? » Réponse : pas après avoir vu les résultats ; la courbe capacité contre seuil sera publiée en descriptif.

**Séance GPU P0, partie 1** (`mesures/P0-nuit-22-10.md`) :
- Nebius, L40S spot, environ 0,85 $/h, de 00 h 31 à 08 h 24 UTC en travail, puis à vide jusqu'à 09 h 09 UTC. Coût : **7,60 $** (dont 0,60 $ à vide).
- Repos de Mistral : 4,5 % (7/154).
- Paliers de Mistral : saturation entre 2 et 4 conversations par minute, puis effondrement.
- Repos de Gemma : 6 % (3/50), avec seulement 7,18 Gio de cache sur la L40S.

**Erreurs** :
- Les tours étaient rangés par palier de départ, pas par instant.
- Les quantiles de vLLM étaient identiques pour tous les paliers (défaut du relevé).
- `pkill -f "vllm serve"` a tué son propre script.
- `uv sync` retirait le SDK MCP de l'image.
- Le jeton Nebius a expiré : la machine est restée allumée jusqu'à la reconnexion d'Amir.
- La clé OpenRouter a été « perdue » dans 9 conversations, cause non trouvée.

### Jeudi 23/10 : la remise en cause
- Constat : les deux modèles réussissent trop peu au repos pour que la règle « pas plus de 5 points de baisse sous charge » mesure quoi que ce soit (G11).
- Reformulation d'Amir : « soit le modèle change, soit le benchmark change ». L'option « changer le critère » est écartée (« ça sert à rien »). Oui écrit de 15 $ pour un criblage par API, **jamais utilisé** (`tickets/G11-qualite-au-repos.md`).
- **Erreur de méthode** : ces 15 $ ont été proposés sans lire le classement officiel du banc, qui donnait déjà la réponse (Mistral Large à 6,4 %). D'où les **règles 8 et 9 de `METHODE.md`** (la preuve avant la recommandation, la fin de séance) et le garde-fou `outils/verifier_suivi.py`, lancé avant chaque commit. À son premier passage, il trouve 10 tickets absents de la carte.

### Du 24/10 au 03/11
- **01/11** : `PRET-A-LANCER.md` et `pod/a-sec.sh` (97 tâches, fidélité MCP sans écart). Ce fichier est déclaré caduc le 04/11.

### Mardi 04/11 : on change de banc
- **Amir confie le pilotage du projet à Claude, en sessions, jusqu'au bout.**
- G11 est clos par délégation : banking_knowledge est abandonné comme banc de mesure.
- Consigne d'Amir : « figer le banc, puis optimiser », avec des utilisateurs synthétiques au comportement connu, comme dans la vidéo du serveur à 12 $ (`tickets/E0-phase-exploratoire.md`).
- E0 est lancé à 19 h. Le modèle de capacité est calé sur le 22/10 (`outils/modele_capacite.py`).
- **Leçon** : le premier calage était faux, parce qu'il confondait le débit d'arrivée et les conversations terminées dans le délai.

### Du 05/11 au 07/11
Aucun commit, aucune entrée de journal.

### Samedi 08/11 : construction, budget, autonomie
**Décidé par Amir** (oui écrit ; `tickets/E0-phase-exploratoire.md`, `CLAUDE.md`) :
- Six scénarios figés à parts égales.
- Budget de 150 $, relevé le même jour à **200 $** « pour aller jusqu'au kernel », dont 60 $ réservés aux kernels maison, et un point à Amir tous les 25 $.
- Une observabilité poussée.
- E3 doit chercher en profondeur : « le kernel, c'est hyper critique : recherches profondes, travail hyper minutieux ».
- **Pleine autonomie** : « tu es en full autonomie à partir de maintenant, avance au maximum, et tu me diras s'il y a besoin de mettre mon argent à d'autres endroits » (b77419f).
- **Mode automatique**, vers 23 h 21 : « je ne vais pas réexpliquer quoi que ce soit… avance continuellement ; tant que tout va bien, ne me pose pas de questions ». Oraux, micro-leçons et questions de décision sont suspendus (5125822).
- Amir dépose 30 $ chez Vast avec une clé neuve. La clé OpenRouter est remplacée, l'ancienne étant à son plafond de 50 $. Amir y dépose 50 $ (crédit de 52,75 $).

**Construit**, en sessions parallèles E1, E2 et E3 :
- **E1** : la Banque Aubépine (b5c94a3). Contrôle : 900/900 références, 5 320/5 320 fautes détectées. Essai à sec par API : 40/60 (0,28 $).
- **E2** : les robots, le moteur de charge, la mesure côté client, l'observabilité, la minuterie et le manifeste (5f3b901). Un robot coûte 0,00018 $ par conversation sur le faux banc.
- **E3** : le plan de l'escalier et du kernel, relu par Fable (68f70ce).
- Le protocole passe de v4 (relu par Fable : 3 bloquants, 15 importants) à v5, puis à v6.

**Séance payante** : un pod CPU Runpod, 0,06 $/h, pour tester la minuterie. Il est supprimé seul en 3 minutes : **0,005 $** (`pod/page-depense-essai-h100.md`).

**Erreurs trouvées au contrôle** :
- La clé Runpod était mal lue à la suppression : la machine n'aurait pas été détruite.
- sshd n'était jamais démarré dans notre image chez Runpod.

**Arbitrage de minuit** : plus aucune offre Vast assez longue sous 2,80 $/h. L'essai se fera donc chez Runpod.

### Dimanche 09/11 : la journée H100
**Nuit** (`REPRISE.md`, `CARTE.md`, `tickets/E2-client-synthetique.md`) :
- Runpod : aucune H100 n'est créée, malgré le stock affiché.
- Vast, instance 59798760, US, 4,097 $/h, créée à 00 h 07 : la clé SSH est refusée, et l'instance est supprimée au bout de 8 minutes (environ 0,55 $).
- Vast, instance 59799632, New Jersey, 2,917 $/h, créée à 00 h 15 : SSH prêt à 00 h 17, séance lancée seulement à 00 h 38, et l'instance disparaît vers 00 h 55 pendant le téléchargement des poids, sans journal.
- **Enquête d'E2** sur deux petites instances Vast (RTX 3060, environ 0,08 $/h) : **0,0504 $**. Elle trouve trois causes :
  - le lancement gardait SSH ouvert 20 minutes ;
  - la minuterie était lancée en double ;
  - la copie n'avait pas de délai de garde.
  Corrigé (a61c6da).
- Coût de la nuit : **2,70 $ chez Vast** (`CARTE.md`). Vast a aussi retiré sa liste d'instances en v0 (réponse 410), remplacée par la v1.

**Matin** :
- 06 h 41, instance 59842798 (Japon, 2,367 $/h) : le manifeste la rend à tort, parce que CUDA était illisible avec le pilote 615. Elle est détruite à 06 h 52 (coût non écrit à part). Manifeste corrigé (4eecec0).
- **06 h 57, essai rapide**, instance 59844382 (Japon, 2,367 $/h, 24 min, environ **1,15 $** et 0,015 $ de robots) (`mesures/essai-h100-09-11.md`) :
  - **Gemma 4 31B est retenu** : 19/20 au calme, 0 action grave ; Mistral fait 13/20 avec 3 actions graves (Fisher p = 0,022).
  - Gemma décode à 40 ms par token, avec le moteur d'attention Triton.
  - Nuit et matin compris : environ 4,40 $ chez Vast (`pod/page-depense-essai-h100.md`).

**Fin de matinée, repérage de la référence**, instance 59851383 (Japon, 2,367 $/h, de 08 h 07 à environ 11 h 07, supprimée par sa minuterie à 3 h ; environ **5 $** et 0,7 $ de robots) (`mesures/reperage-h100-09-11.md`, `pod/page-depense-reperage-h100.md`) :
- Balayage du lot : le réglage de **4 096 tokens par lot et 32 séquences** est retenu (9,78 requêtes/s). À 2 048 tokens par lot, le service ne démarre pas.
- La **référence est sous 33 clients/min** : tour p95 de 12,1 s à 33/min, 30 s à 41/min.
- La carte est saturée par le préremplissage (calcul à 98 %).
- La prédiction d'E3 (2 461 clients/h) était trop haute d'au moins 25 %.
- **Erreur** : le Mac perd le réseau (le Mac hors réseau). Le journal est d'abord cru perdu, sur un inventaire tronqué, puis retrouvé pour les paliers 33 et 41 ; le palier 49 est perdu. **Leçon** : une séance doit survivre à un Mac hors ligne. Depuis 01dad3b, la minuterie arrête la machine au lieu de la détruire, puis le Mac copie et détruit à son retour.

**Après-midi, marches 1 à 4**, instance 59891019 (Japon, 2,367 $/h, de 14 h 05 à 17 h 15 ; **7,47 $** et environ 3,50 $ de robots ; plafond de 15 $) (`mesures/marches-h100-09-11.md`, `pod/page-depense-marches-h100.md`) :
- Référence : **1 657 clients/h** (prédit : 1 789).
- Hôte à 200 Gio : ×1,72.
- Gabarit : au moins ×2,17, et 20/20 au calme.
- Les deux, avec 400 Gio : au moins ×2,39.
- Incidents :
  - le gabarit était inactif au premier passage (format de contenu « openai »), réparé en direct ;
  - `HOTE_GIO` n'a pas été repris à la relance (cause : `xargs` avec `env -i`) ;
  - le moteur de charge a planté au palier 75 (`CancelledError`).
- Amir remet 40 $ chez Vast (crédit de 53,47 $).
- Aussi fusionnés ce jour : le scénario de la vidéo (15 chapitres, 9 graphiques), les règlements longs (6 595, 13 123 et 36 475 tokens) et l'outil de rejeu forcé (E3 v8).

**Soir, marches 5 à 7**, instance 59930945 (Japon, 2,233 $/h, de 19 h 27 à 21 h 55 ; **5,21 $** de carte, robots non écrits à part ; plafond de 25 $) (`mesures/marches2-h100-09-11.md`) :
- Base gabarit + hôte de 400 Gio : **5 945 clients/h, ×3,6** (prédit à 1,6 % près).
- Moteur `"video":0` : le service ne démarre pas (défaut de vLLM).
- FP8 et MTP : non mesurés, parce que le **plafond de 32 séquences** sature.
- MTP : 82,5 % d'acceptation, mais seulement 66,5 % d'accord glouton, à expliquer.
- Le rejeu forcé n'a pas été joué (raté d'interface entre E2 et E3).

**Nuit du 09 au 10/11, plafond de 64 séquences**, instance 59960580 (2,30 $/h, de 22 h 37 à 03 h 17 ; **10,45 $** de carte ; plafond de 22 $) (`mesures/marches3-h100-10-11.md`) :
- Base : au moins 6 000 clients/h.
- **Moteur : 6 455 clients/h** (prédit : 6 454).
- **FP8 du cache : 5 615, soit −13 %, écarté.**
- MTP sur FP8 : débordé à 185/min.
- Le témoin du regroupement donne 74 % de réponses identiques : l'accord de 66 % du MTP est donc de l'ordre du bruit.
- Le rejeu forcé est tombé faute de `ninja` (corrigé).
- Les robots deviennent limitants au-delà de 110/min avec OpenAI seul.

### Lundi 10/11 : la meilleure configuration avec robots, puis le virage
**Matin, MTP et agent allégé**, instance 60004164 (2,167 $/h, de 04 h 00 à 07 h 28 ; **7,70 $** de carte et **10,21 $** de robots ; plafond de 23 $) (`mesures/marches4-h100-10-11.md`) :
- MTP sans FP8 : au-delà de 9 600 clients/h.
- Agent allégé seul : sous 8 100 (cache de la carte à 96 %).
- **MTP + agent allégé : 11 667 clients/h, ×7,0** (prédit : 12 706).
- Rejeu forcé : 10 désaccords francs sur 400.
- Agent allégé : −2,2 points au calme.
- Projet : environ 78 $.

**Journée** :
- E3 v14 : les désaccords du MTP sont « comme la référence », et on est à 29 % de la limite physique.
- E3 v15 : protocole v7 proposé au gel.
- Relecture adverse de Fable du v7 : 3 bloquants, corrigés en v16.
- E1 corrige W3 dans l'agent allégé (15/15 par API).

**Après-midi, repérage d'avant gel**, instance 60065136 (2,233 $/h, de 13 h 06 à 17 h 07 ; plafond de 20 $ ; **coût non écrit** dans la mesure ni dans la page ; déduit des crédits : 8,95 $ de carte et environ 10,7 $ de robots, voir § 3) (`mesures/reperage-gel-h100-10-11.md`) :
- **D1, `disable_eagle_block_drop`, retenue** : le MTP passe de 9 240 à **11 021 clients/h**. Le rejeu donne 16 désaccords francs contre 47 au bras de référence.
- **D2, agent allégé, non retenue** : ×1,067 seulement, et sa qualité sur 4 passages n'est pas mesurée.
- Qualité de la finale : **331/360 (91,9 %)** contre 320/360 au moteur.
- **Erreur de méthode trouvée par E3** : le chiffre ne regardait que le tour p95. Avec la règle corrigée (chaque condition chiffrée), la finale vaut **10 798 clients/h (×6,52)**. D2 comparait aussi une borne basse à une interpolation : à méthode égale, l'agent allégé gagnerait 11 à 16 %.

**Soir** :
- E3 v19 : protocole v7 complet. **Gel sans l'agent allégé**, décidé par l'orchestrateur.
- Dépenses relevées par les API vers 20 h : **environ 98 $ sur 200 $** (`REPRISE.md`).
- **Virage demandé par Amir** : « il faut direct aller chercher… hyper optimized to the death », puis « juste fais, tkt, avance jusqu'à ce qu'on arrive à la session brainstorm fable ». Conséquences :
  - le gel et la campagne sont repoussés à la toute fin, sur la meilleure configuration ;
  - la mesure se fait sans robots (rejeu figé, environ 1,35 $ par configuration au lieu de 10 $) ;
  - **le plafond passe à 215 $**.
  Précision d'Amir dans `tickets/E3-optimisations-service.md` : la meilleure combinaison directement, au plus près de la limite (« 99 % »).
- Amir accepte le téléchargement de corpus publics de conversations de service client (E3 v24 : clients imprévisibles).
- Question d'Amir : « des ingénieurs de DeepSeek tripleraient ça » (`banc/plan-optimisation.md` § 9).

**Nuit** :
- f1 trouvé par E1 : vLLM 0.32 ne garde l'état de la fenêtre glissante qu'aux frontières du prompt ; `--prefix-cache-retention-interval 32` prédit ×1,07.
- R0 d'E3 : banc des pas, kernel du préfixe lu une fois (inactif), recherche conjointe sur 16 leviers.
- **Brainstorm Fable** (`banc/fable-hyper-optimisations.md`) : le genou viendrait du lien de l'hôte, à 10 Go/s. Cible de 18 000 clients/h sans kernel.
- E3 v26 : la contre-vérification confirme le genou du lien et réfute le gain du lien à 25 Go/s.
- La séance R1 (deux machines) est écrite, mais attend des crédits Vast (21,11 $) : **jamais louée** (`pod/page-depense-r1-h100.md`, cases décochées).

### Mardi 11/11 : la « folie » et le 26B
**Nuit** :
- E3 v27, scénario « niveau DeepSeek » : avec Gemma 4 31B, la cible défendable est de 16 000 clients/h ; le 26B-A4B pourrait faire 20 000 à 26 000.
- E3 v28 : la courbe de latence (passer de 10 à 30 s de tour rapporte 9 % au plus).
- E3 v29 : les prédictions de la séance « folie », écrites avant (26B à 44 000 si le frontal suit).

**Décision d'Amir** :
- La page de dépense cite : « go try the insanity routine, I want to reach craziness » (`pod/page-depense-folie-h100.md`).
- Séance validée par Amir : le 26B-A4B en tête, puis la pile du 31B (`banc/plan-optimisation.md`, l. 730).

**Matin** : une course sur le battement est trouvée à la répétition à sec. La garde du Mac aurait coupé la séance sans copie finale ; E2 l'a corrigée.

**Midi** : aucune H100 de Vast à 500 Go de mémoire en 2 h de surveillance. On passe au plan B (machine de 252 Go, hôte réduit à 150 Gio).

**Séance « folie »**, instance 60203510 (Japon, 2,167 $/h, de 12 h 49 à 14 h 51 ; environ **4,10 $** ; plafond de 17 $) (`mesures/folie-h100-11-11.md`) :
- Lien brut de l'hôte : 54 Go/s.
- **Gemma 4 26B-A4B : 17 779 clients/h** (prédit : 44 000), qualité **297/360 (−9,4 points)**.
- Le 26B est borné par le CPU du cœur du moteur de vLLM (0,9 ms par séquence et par pas), pas par la carte.
- f1 est adopté au rejeu forcé (« comme la référence »).
- **Erreurs** :
  - le conteneur avait en fait 684 Gio : l'hôte a été réduit à 150 Gio pour rien ;
  - FP8 et place fixée en octets : mémoire saturée au démarrage ;
  - nsys en échec (`perf_event_open` interdit).

**Soir, séance « folie 2 »**, instance 60254573 (Japon, 2,367 $/h, de 20 h 59 à 23 h 28 ; environ **5,85 $** ; plafond de 7 $) (`mesures/folie2-h100-11-11.md`) :
- **31B : au moins 11 820 clients/h** (197/min validé : tour p95 9,13 s, premier token p99 1,913 s ; 220/min effondré). Qualité 81/90.
- nsys en trace CUDA : 49,5 % du temps dans les multiplications FP8, 33 % dans l'attention.
- **26B en deux instances : au moins 22 200 clients/h** (370/min à 4,54 s ; 462/min non joué faute de temps).
- FP8 du cache sauté.
- Amir ajoute 60 $ chez Vast (71,78 $ relevés).
- **Pause demandée** : l'usage hebdomadaire de Claude est à 98 % (`CARTE.md`).

### Mercredi 12/11 : Codex prend le relais, séance « tout cumulé »
- Les commits portent désormais « Fusion de Codex » : Codex construit, l'orchestrateur contrôle et fusionne (7481270, 7d42e27).

**Séance « tout cumulé »**, instance 60291316 (Japon, 2,367 $/h, de 02 h 43 à 05 h 56 ; environ **7,55 $** ; plafond de 30 $) (`mesures/cumul-h100-12-11.md`, `pod/page-depense-cumul-h100.md`) :
- **31B à 197/min : aucun palier validé.**
  - Témoin : 10,48 s et 2,90 s.
  - Natif privé : effondré, 28,4 s.
  - Priorité normale : 9,95 s, mais premier token à 2,30 s.
  - Cumul : 8,30 s, mais premier token à 2,99 s.
- Le seuil qui bloque désormais, c'est le premier token.
- Qualité du cumul : 83/90.
- Cascade : numériquement juste, mais refusée par un contrôle du plan à une séquence.
- Bancs du pas (3 et 8 tokens) et GEMM FP8 : 0 mesure, `ninja` absent du PATH.
- **26B en deux instances : entre 22 200 et 27 720 clients/h** (462/min effondré).
- **Variabilité** : le même témoin donnait 9,13 s la veille sur une autre machine, et 10,48 s ici (+14,8 %).

### Jeudi 13/11 et vendredi 14/11
Aucun commit, aucune entrée de journal, aucune location.

### Samedi 15/11 : la séance « ultime »
- **13 h 03 à 14 h 04, séance « derniere » préparée par Codex, arrêtée volontairement avant toute location** : « le bruit entre machines (+15 % au tour) rend les variantes d'un seul passage indistinguables ; séance refondue » (`chaines/chaine-derniere.log`). D'où le principe des alternances témoin, levier, témoin, levier sur la même machine.
- **Demande d'Amir** : une H100, 20 $ au plus (`tickets/E0-phase-exploratoire.md`).
- **14 h 05 à 20 h 12, construction et contrôle de la séance « ultime »** (`chaines/chaine-ultime.log`) :
  - 16 h 20 : 1re répétition à sec en échec (le 26B était arrêté sans attendre que la carte rende sa mémoire). Corrigé par Codex (5368972).
  - 17 h 22 : 2e échec (le Mac s'est mis en veille et la garde a tué la répétition). La suite tourne sous `caffeinate`.
  - 17 h 46 : 3e échec (port 8000 encore pris, l'attente de /health ayant disparu).
  - **19 h 11 : « ARRÊT VOLONTAIRE de la reprise 3 (Amir : arrêter Codex) »**. L'orchestrateur reprend lui-même la correction : attente de /health et du port (60 s par port), fin des processus et mémoire de la carte.
  - Répétition réussie, 186 et 172 tests verts (f7359f2). Fusion (e9160ca).
- **20 h 13, 1re location ultime**, instance 60826194 (Japon, 1,70 $/h) : elle est arrêtée au contrôle des options en 5 minutes, parce que vLLM 0.32 n'a plus `--max-num-partial-prefills`. Coût : **0,12 $** (crédit de 63,47 à 63,35 $). L'option est remplacée par `--long-prefill-token-threshold`, et les 8 options sont vérifiées contre l'aide réelle (91a1e19).
- **20 h 20, 2e location ultime**, instance 60826913 (Japon, 1,767 $/h, 1/8 d'hôte ; jusqu'au 16/11 à 05 h 48 ; crédit de 63,31 à 46,69 $, soit **16,62 $**) (`mesures/ultime-h100-15-11.md`) :
  - 20 bras du 31B à 197/min, en alternance.
  - **Morceaux de 512 : validés 2/2** (6,46 et 6,29 s ; premier token 1,31 et 1,30 s), contre 0/2 au témoin. Tour −37 % en moyenne, IC95 [−6,34 ; −1,22].
  - Morceaux de 1 024 : 1/2. MTP 2 : effondrement. MTP 4 : 1/2.
  - La « combinaison » a rejoué le témoin, à cause de la règle de sélection.
  - Le témoin ne valide qu'un passage sur dix (tour p95 de 9,06 à 13,60 s).
  - Limite du 31B, bancs, SGLang et 26B : sautés faute de temps (27 min par bras contre 15 prévues).

### Dimanche 16/11 : la séance « limite512 »
- 05 h 50 : mesure de la séance ultime commitée (8872ee8).
- 06 h 45 : plan et page de dépense de « limite512 » (2f230e6). Prédiction : limite entre 220 et 260/min, 240 le plus probable.
- **06 h 45 à 11 h 14, séance « limite512 »**, instance 60886070 (Japon, 1,767 $/h, 1/8 d'hôte ; crédit de 46,65 à 38,77 $, soit **7,88 $** ; plafond de 20 $) (`mesures/limite512-h100-16-11.md`) :
  - Morceaux de 512 à 197/min : **rejeté sur la seule stabilité** (tour p95 6,01 s, premier token p99 1,38 s, 0 panne). La deuxième moitié de la fenêtre était un peu plus lente que la première.
  - Avec la veille : 2 validés sur 3.
  - L'« arrêt au premier refus » a empêché de jouer 220/min.
  - Qualité au calme : **83/90**, comme le cumul.
  - Les alternances MTP 4 contre 3 et 256 contre 512 ont été jouées à **240/min, un débit fixé d'avance** : 8 bras saturés (36 à 47 % de raccrochés), inexploitables. 3 h 45 et environ 6,6 $ sans mesure utile.
  - À 240/min, le cache de la carte n'est qu'à 58 % : **le genou du 31B est une limite de calcul**.
- 11 h 17 : mesure commitée (992414b). Projet : **environ 143 $ sur 215** (`REPRISE.md`).
- **11 h 20 à 12 h 50 : rien ne tourne.** L'orchestrateur a fini son tour sur le compte rendu au lieu d'enchaîner. Amir : « J'ai l'impression que là tu as arrêté de faire tourner le programme. Gros problème ça. » Leçon écrite en mémoire : ne finir un tour que sur un vrai blocage ou sous une surveillance.
- 12 h 50 à 13 h 10 : **historisation**, demandée par Amir (« il faut que tout soit sauvegardé… une trace à visiter de zinzin »).
  - Ce fichier.
  - `outils/archiver_seances.py` : archive légère `archives/seances/` (4ffb559) et archive complète `~/agent-sous-charge-archives/` (vérifiée).
  - Le dépôt GitHub est public et n'a jamais été poussé : la décision de pousser revient à Amir.
- 13 h 10 à 13 h 49 : **protocole v8** et code de la campagne.
  - Finale à morceaux de 512 ; grille de 7 débits (174 à 236/min, pas de 5 %), départ au centre.
  - `louer_vast.py` : 245 Gio affichés, prix ≤ 2,05 $/h, deux machines différentes.
  - Règle de sélection et arrêt de limite corrigés ; tests verts ; répétition à sec 54/54 (841fc3b).
- 13 h 50 : **gel du protocole v8** (sha256 `d5f681f9…`) et **graine officielle** tirée, empreinte `13407253…` commitée (33ecbac). Page de dépense `pod/page-depense-campagne-h100.md` : environ 41 $, plafond 60 $.
- 13 h 50 : **campagne officielle lancée** (`~/.cache/agent-sous-charge/chaines/chaine-campagne.sh`, séance `campagne-h100-20261116-1350`). Prédiction : finale entre 195 et 215/min par machine, référence entre 25 et 30/min, rapport ×7,4.
- 15 h 00 : **incident**. Sur A, le téléchargement du modèle a été lent, environ 13 Mo/s, soit 49 Go en une heure. Le délai d'attente du verdict de capacité des robots (`CAPACITE_ATTENTE_MIN=60`) a donc expiré, et le script a détruit B, louée à 14 h 00, sans rien y avoir lancé. Destruction vérifiée par l'API, environ 1,8 $ perdus.
- 15 h 02 : **B relancée sous le nom B2** (`chaines/chaine-campagne-b2.sh`), avec le même commit 33ecbac, la même graine, les mêmes variables et une autre machine que A. B2 part avant le verdict de A, car elle télécharge environ une heure avant de solliciter les robots. Si A s'arrête sur la capacité, la chaîne détruit B2. Le chiffre se calcule sur A et B2 (`…-resultat-a-b2.json`). Leçon : ce délai doit couvrir le téléchargement, ou bien B doit partir avant le verdict.
- 15 h 13 : B2 (machine 154060) a téléchargé les poids en 10 min. Elle sert la finale dès 15 h 15.
- 15 h 25 : **A abandonnée**. Son téléchargement était bloqué, et non lent : le fichier de 38,3 Go n'avait plus bougé depuis 14 h 15, alors qu'une connexion neuve de A vers Hugging Face allait à 43 Mo/s. Rien n'avait été mesuré sur A. Les chaînes et le suivi de A sont arrêtés par pid, A est détruite (vérifiée par la liste de l'API), et ses journaux sont gardés dans `…-a/`. Coût perdu : environ 2,6 $.
- 15 h 30 : **A remplacée par A2** (`chaines/chaine-campagne-a2.sh`). A2 a le même commit, la même graine et le même rôle que A : la référence puis la finale, et la mesure de la capacité des robots pour les deux machines. Elle est louée sur une autre machine que 155838 et 154060. Le chiffre retenu sera le plus bas de A2 et B2. Leçon : le suivi doit repérer un téléchargement immobile, par exemple aucune croissance pendant 10 min, et relancer `hf download`.
- 16 h 00 : A2 (machine 154066) **bloque de la même façon**, à 32,9 Go sur le même fichier. Le défaut vient donc du téléchargement par défaut de Hugging Face (Xet), et non d'une machine : une connexion HTTP neuve allait à 43–49 Mo/s.
- 16 h 02 : **reprise à chaud** sur A2 (`/workspace/reprise-hf.sh`) : la séance est suspendue (SIGSTOP), le `hf` bloqué arrêté, puis le téléchargement relancé en HTTP simple (`HF_HUB_DISABLE_XET=1`), avec arrêt et nouvel essai après 3 min immobiles. Les poids sont complets en 17 min.
- 16 h 20 : **mon erreur**. La séance a été relancée (SIGCONT) 10 s *avant* que la reprise marque l'étape `poids-gemma` faite. La séance a vu l'échec de son `hf` arrêté, conclu « poids absents » dans la même seconde, puis fait sa copie finale et s'est détruite proprement. Coût perdu : environ 1,5 $. Leçon : marquer l'étape faite **avant** de relancer un processus suspendu.
- 16 h 40 : **A remplacée une deuxième fois, par A3** (`chaines/chaine-campagne-a3.sh`). A3 télécharge en HTTP simple dès le départ (`HF_HUB_DISABLE_XET=1` dans l'environnement de la séance). Ce réglage ne change que la façon de télécharger : la configuration mesurée reste celle du commit 33ecbac. B2 tourne toujours, sans interruption.
- 16 h 58 : A3 télécharge en 17 min. 17 h 00 : **capacité des robots suffisante** (30 appels/s tenus, 25,1 nécessaires pour 1,3 × 269/min).
- 17 h 39 : **B2, finale : 174/min validé** (tour p95 6,28 s). 205, 195 et 185 sont rejetés : à 205 et 195, la file du serveur monte jusqu'à l'effondrement ; à 185, le tour p95 vaut 26,7 s. **Limite de la finale sur B2 : 10 495 clients/h**, soit environ 175/min, franchie au premier token p99. Ma prédiction était de 195 à 215/min.
- 17 h 18 : A3, qualité au calme de la référence : 325/360.
- 17 h 49 : **A3, référence : 28/min rejeté**, 410 raccrochés sur 439. La cause est la **carte** : ralentissement thermique (*SW thermal slowdown*) pendant 898 relevés, jusqu'à 91 °C. Au repos, la carte est à 84–87 °C, contre 49 °C pour celle de B2 à 500 W. Le compteur cumulé de la carte affiche environ 28 jours de ralentissement thermique. Le protocole (§ 7.5) exige une carte sans ralentissement thermique, donc la machine 154066 ne peut pas mesurer.
- 17 h 55 : **A3 abandonnée**. Ses données sont dans `…-a3/abandon/`. Elle est remplacée par **A4** (`chaines/chaine-campagne-a4.sh`), qui contrôle la carte avant tout lancement : moins d'une heure de ralentissement thermique cumulé et moins de 60 °C au repos, sinon destruction et autre machine (3 essais). Le dépôt envoyé est HEAD : il ne diffère du commit gelé 33ecbac que par `HISTORIQUE.md`, ce qui est vérifié par la chaîne.
- 17 h 51 à 17 h 53 : le marché est presque vide. Deux offres seulement passent les filtres : une autre carte de 154066, et une offre fantôme sur 154041 (`no_such_ask` au premier essai). Pendant que je modifiais la chaîne, le deuxième essai a créé l'instance 60949983 sur 154041 à 1,967 $/h. Je l'ai reprise au lieu de la détruire : la carte, contrôlée à la main, est à 29 °C, avec 2,5 s de ralentissement thermique cumulé et 2 To de mémoire.
- 17 h 53 : **A4 lancée** (`chaines/chaine-campagne-a4b.sh`, instance 60949983, machine 154041). Elle a le rôle de A : référence puis finale, et mesure de la capacité.
- 19 h 26 : **B2 finie**. Finale 10 495, référence 1 382, ×7,60. Machine détruite et vérifiée.
- 19 h 30 à 21 h 40, en parallèle et sans GPU, à la demande d'Amir (« demande à Codex… », « demande à Fable et à Sol en parallèle », « je veux être en hyper-optimisation ») :
  - **Revue Codex** (`banc/revue-codex-16-11.md`) : le 31B plafonne vers 12 000–16 000/h. Le décompte des passages écrasait les répétitions (corrigé).
  - **Analyse des pertes du 26B** (`banc/analyse-26b/`) : il applique mal le règlement (refus d'outil sans nouvel essai, lectures obligatoires sautées). Le format n'est pas en cause.
  - **Brainstorms de Fable et de Sol** (`banc/brainstorm-*-16-11.md`) : le saut vient d'un modèle léger qui applique bien le règlement, avec moins d'appels. Cible de 24 000 à 55 000/h.
  - **Analyses gratuites** (`banc/analyses-16-11/RESULTATS.md`) : un défaut du gabarit casse le cache après chaque outil (−14 tokens par appel à gagner) ; l'éviction du cache sous charge coûte jusqu'à 63 tokens par appel ; 25 % d'appels sont évitables ; la moitié du test a des sœurs dans le développement ; les robots tiennent environ 23 200 clients/h.
  - **Variante « rigueur » et banc de qualité par API** (`outils/qualite_api.py`), sur le développement × 2 (180 conversations par série, environ 0,004 $ par conversation) :
    - 26B : 79,4 % avec l'agent d'origine ; avec l'agent « maxi » (allégé + rigueur), environ 90 % après deux corrections de la fraude (consigne explicite, lecture de l'opération en alerte enchaînée), avec 27 % d'appels en moins ;
    - 31B : 93,3 %, et environ 96 % en « maxi » ;
    - morceau « garde » (l'outil refuse sans la lecture obligatoire) : **écarté**, il fait baisser les deux modèles.
  - **Distillation du 31B dans le 26B prête** (`banc/distillation-26b.md`, `pod/distiller-26b.sh`, LoRA BF16 fusionné, agent « maxi »), répétition à sec 29/29. Page de dépense : 15 $ au plus.
- 22 h 22 : **A4 finie ; campagne close**. Finale 10 775, référence 1 385, ×7,78. **Chiffre officiel : 10 495 clients/h, ×7,6** (`mesures/campagne-h100-16-11.md`). 0 instance, archive vérifiée (78 fichiers). Campagne : 25,28 $ de cartes et environ 22,4 $ de robots. **Projet : environ 195 $.** Graine officielle révélée (`banc/graine-officielle.json`, empreinte conforme).
- 22 h 23 : la chaîne de distillation loue l'instance 60975733 (machine 155838, 1,70 $/h), mais ne voit pas la location : `louer_vast` n'imprime l'adresse que pour les séances de campagne. Arrêtée avant un deuxième essai, elle est reprise à la main sur cette instance (carte : 38 °C, 0 µs de ralentissement thermique) par `chaines/chaine-distillation-b.sh`.
- 23 h 14 : **1re distillation arrêtée à l'export** : 75 conversations gardées sur 3 400, pour un minimum de 1 000. Cause, notre propre filtre : le masque des clés d'API (`charge/moteur.py`, toute chaîne de 32 caractères et plus) masquait aussi les identifiants d'appels de vLLM (`chatcmpl-tool-…`) et le nom de champ `amenagement_dans_les_12_derniers_mois` ; l'export rejette tout texte masqué. La machine s'est arrêtée seule ; destruction vérifiée ; environ 1,6 $ de carte.
- 23 h 30 : correctifs (f0c50fe). Le masque épargne les identifiants de vLLM et les noms de champs, tout en masquant toujours les vraies clés, vérifié sur des exemples. L'export renumérote les identifiants et restaure la clé. Rejoué sur les 3 400 conversations copiées : **2 589 gardées, sur les six scénarios**.
- Amir a déposé environ 45 $ chez Vast (crédit 56,91 $). Le plafond écrit reste 215 $ tant qu'il n'a pas répondu à la demande (260 $).
- 23 h 36 : **2e distillation lancée** (instance 60983277, machine 155838, carte 28 °C, 0 µs de ralentissement thermique).

### Mardi 17/11 : la distillation du 26B réussit
- 0 h 33 : 2e distillation arrêtée à l'entraînement par un contrôle des logits trop strict pour le BF16 (écart 0,121 pour 0,05 permis) ; corrigé (1193480). Le 31B avec l'agent maxi y avait fait 344/360 sur H100.
- 0 h 30 à 2 h : en parallèle, deux agents préparent la campagne officielle v9 (26B ×2 + maxi, référence v8 non rejouée ; le routeur des deux instances perdait le cache avec des robots en direct, corrigé) et la mise au point (genou en rejeu → L_FINALE, gabarit corrigé). Fusionnées (3332a1a, 4e82993).
- 0 h 59 → 5 h 03 : **3e distillation, réussie** (`mesures/distillation-26b-17-11.md`) : **26B distillé 340/360, à −1,4 point du 31B (345/360) sur la même machine**, contre 315/360 pour le 26B d'origine (+6,9 points ; fraude 40 → 55/60) ; +1,4 point sur les 18 tâches jamais vues. Environ 6,9 $ de carte. Une instance d'Amir partage le compte Vast (crédit 15,32 $ à la fin).
- 5 h 05 : mise au point lancée (`chaines/chaine-mise-au-point.sh`).
- 5 h 04 → 7 h 28 : **mise au point** (`mesures/mise-au-point-26b-17-11.md`) : genou du 26B distillé ×2 + maxi en rejeu de son trafic réel : **300 clients/min (18 000/h, ≈ ×13)** → `L_FINALE = 285` ; **gabarit corrigé écarté** (+5 % de débit mais qualité non mesurée proprement, serveur MCP sans variante, voir `mesures/audit-calmes-variante-22-11.md`). Deux incidents corrigés en cours de séance : vidage de 120 s qui comptait des conversations saines en pannes (porté à 900 s) ; routeur et serveur MCP orphelins après la reprise, qui tenaient les ports. ≈ 4,6 $.
- 7 h 30 : `ADAPTATEUR_26_SHA256` inscrit (3ffd0058…) ; répétition à sec v9 relancée avant le gel. Dépensé : **≈ 215 $** (cartes 143 + 25,3 + 14,8 ; robots ≈ 31,9 depuis le 16/11 à 13 h 50). Crédit Vast 11,06 $ : dépôt de 20 $ demandé à Amir pour la campagne officielle.
- 8 h 27 à 9 h 03 : répétition à sec v9 47/47 (deux défauts de l'outil de répétition corrigés), **gel de la v9** (sha256 af21be23…, 5c7ce32), chaîne en attente du dépôt d'Amir.
- 9 h 15 : dépôt reçu ; graine v9 tirée (ca764b9f…, 6ff9b61) ; A louée (154041) ; B introuvable sous le plafond, puis louée sur 154066 (autre carte que celle d'hier, 0 µs de ralentissement thermique) ; campagne lancée à 9 h 21.
- Qualité sur le test : 329 et 333/360 (référence 332-333). **A : 285, 299, 314 validés ; 328 « instrument » deux fois (générateur à un processus : retard d'envoi p99 77-85 ms pour 50 permis), validé au 3e passage.** Garde de B (`chaines/garde-feu-b.sh`) : suspendue avant l'expiration de son délai de feu vert, relancée au feu vert.
- Fausse alerte budget de l'orchestrateur à midi (compteur global de la clé OpenRouter, partagé) ; plafond porté à 270 $ par Amir. Contre-expertise de Sol, plan « expert » revu par Codex (`banc/plan-expert-17-11.md`, `banc/revue-plan-expert-codex-17-11.md`) ; règle « observabilité maximale » posée par Amir.
- B : test de capacité figé 85 min, relancé à l'identique ; 285, 299, 314 validés, 328 validé au 2e passage.
- 18 h 22 : **campagne v9 close** (`mesures/campagne26-h100-17-11.md`) : **au moins 19 680 clients/h, au moins ×14,2**, sur les deux machines (haut de la grille ; plafond fixé par l'instrument), qualité appariée tenue (−1,11 point au pire). 0 instance, archive faite. **Coût v9 ≈ 76,5 $ (cartes 25, robots 51,5) contre 42 $ prévus ; projet ≈ 291 $, au-delà du plafond de 270 $ (≈ +21 $).** Séance de clôture préparée (branche de l'agent) mais refusée par la relecture de Sol tant que ses défauts ne sont pas corrigés ; rien d'autre n'est loué.

### Dimanche 22/11 : LFM2 passe la porte de qualité
- 3 h 56 → 8 h 05 : location 1 (deux machines, 3,71 $) : routeur réparé, LFM2 brut ×3 à 963/min ; suffix rejeté ; SFT sur le corpus v1 : 272/360, sous la porte.
- Matin : analyse des 88 échecs, corpus v2 (2 548 conversations), v10 et réparation du 26B préparées et relues.
- 12 h 14 → 14 h 45 : location 2, lancée après son accord (« tu aurais du le faire ») : LFM2 brut 8/360, puis **317/360 après 3 époques sur le corpus v2** (26B d'origine 315, distillé 340) ; même débit que le brut (963 tenu, 1 107 saturé). 3,67 $ de carte, 0,47 $ de robots.
- En parallèle, sans GPU : corpus v2 relu deux fois en entier (200 conversations signalées, 62 graves aux deux ; champ `credit_provisoire_possible` trompeur dans le banc), LFM2 de la location 1 relu (224/360 réussies et sans faute), 34 défauts relevés dans le code v10 et la réparation du 26B.

---

## 3. Toutes les séances payantes

Durée : de la création à la destruction vérifiée (journaux de l'orchestrateur), sinon celle des mesures. « Carte » : le loueur du GPU. « Robots » : OpenRouter. Le cumul additionne carte et robots connus, en partant des 10 $ de GPU avant le 08/11 retenus par `REPRISE.md`.

| # | Date | Séance | Loueur, machine, prix/h | Durée | Carte | Robots | Cumul | Résultat principal | Fichier |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 18/10 | P1.1 | RunPod Secure, L40S, 1,09 $ | 36 min + disque à l'arrêt jusqu'au 20/10 | non écrit à part | 0 | | vLLM sert Mistral en FP8, 97 712 tokens de cache | `tickets/P1-prototype.md` |
| 2 | 19/10 | P1.2 | Nebius spot, L40S, 0,75 $ | non écrite | non écrit à part | ≈ 0 | | une tâche de bout en bout, note 0 | `mesures/p1-2/` |
| 3 | 19/10 | P1.3 | Nebius spot, L40S, 0,85 $ | 40 min | non écrit à part | 0,009 $ | | 14 822 tokens par conversation | `mesures/P1.3.md` |
| 4 | 21/10 | P1.6–P1.7 | RunPod Australie ×2 (échecs), puis Nebius spot, L40S | non écrite | ≈ 1,10 $ | quelques centimes | ≈ 4,50 $ (P1 entier) | traces jusqu'à vLLM, abandons sans écriture | `tickets/P1-prototype.md` |
| 5 | 21/10 | D1, vérification de l'image | Nebius spot, L40S | non écrite (24 min 48 s jusqu'au modèle) | ≈ 0,30 $ prévu, réel non écrit | 0 | | 24 min 48 s de la location au modèle | `tickets/D1-image-docker.md` |
| 6 | 22/10 | P0, nuit du pilote | Nebius spot, L40S, ≈ 0,85 $ | 8 h 38 (dont 45 min à vide) | **7,60 $** | quelques dizaines de centimes | **≈ 10 $** (`REPRISE.md`) ou 12,10 $ (tickets) | repos 4,5 % et 6 % ; Mistral sature entre 2 et 4 conv./min | `mesures/P0-nuit-22-10.md` |
| 7 | 08/11 | test de la minuterie | Runpod Community, pod CPU, 0,06 $ | non écrite (supprimé 3 min après sa dernière requête) | **0,005 $** | 0 | 10,0 $ | le pod se supprime seul | `pod/page-depense-essai-h100.md` |
| 8 | 09/11, 00 h 07 | essai, 1re tentative | Vast 59798760, US, 4,097 $ | 8 min | ≈ 0,55 $ | 0 | | clé SSH refusée | `REPRISE.md` |
| 9 | 09/11, 00 h 15 | essai, 2e tentative | Vast 59799632, New Jersey, 2,917 $ | ≈ 40 min | non écrit à part | 0 | | instance disparue sans journal | `REPRISE.md` |
| 10 | 09/11, ≈ 02 h 30 | enquête E2 | Vast, 2 × RTX 3060, ≈ 0,08 $ | non écrite | **0,0504 $** | 0 | | trois causes trouvées | `tickets/E2-client-synthetique.md` |
| 11 | 09/11, 06 h 41 | essai, 3e tentative | Vast 59842798, Japon, 2,367 $ | 11 min | non écrit à part | 0 | | rendue à tort par le manifeste | `seances/essai-h100-orchestrateur-2.log` |
| 12 | 09/11, 06 h 57 | **essai rapide** | Vast 59844382, Japon, 2,367 $ | 24 min | ≈ 1,15 $ ; lignes 8 à 12 : ≈ 4,40 $ (page) ou 3,87 $ (crédits) | 0,015 $ | ≈ 13,9 $ | Gemma 19/20, Mistral 13/20 : Gemma retenu | `mesures/essai-h100-09-11.md` |
| 13 | 09/11 | **repérage** | Vast 59851383, Japon, 2,367 $ | ≈ 3 h | ≈ 5 $ (5,08 $ aux crédits) | ≈ 0,7 $ | ≈ 19,7 $ | référence sous 33/min ; lot 4 096 × 32 | `mesures/reperage-h100-09-11.md` |
| 14 | 09/11 | **marches 1 à 4** | Vast 59891019, Japon, 2,367 $ | 3 h 10 | **7,47 $** (7,58 $ aux crédits) | ≈ 3,50 $ | ≈ 30,8 $ | référence 1 657/h ; gabarit ×2,17 | `mesures/marches-h100-09-11.md` |
| 15 | 09/11 | **marches 5 à 7** | Vast 59930945, Japon, 2,233 $ | 2 h 28 | **5,21 $** | non écrit à part | ≈ 36,0 $ | base 5 945/h (×3,6) ; plafond de 32 séquences | `mesures/marches2-h100-09-11.md` |
| 16 | 09-10/11 | **plafond 64** | Vast 59960580, 2,30 $ | 4 h 40 | **10,45 $** | lignes 15 et 16 : ≈ 13,9 $, déduits | ≈ 60,4 $ (page : « environ 60 $ ») | moteur 6 455/h ; FP8 −13 % écarté | `mesures/marches3-h100-10-11.md` |
| 17 | 10/11 | **MTP et agent allégé** | Vast 60004164, 2,167 $ | 3 h 28 | **7,70 $** | **10,21 $** | ≈ 78,3 $ (carte : 78 $) | MTP + agent allégé 11 667/h (×7,0) | `mesures/marches4-h100-10-11.md` |
| 18 | 10/11 | **repérage avant gel** | Vast 60065136, 2,233 $ | 4 h 01 | **non écrit** ; 8,95 $ déduits des crédits | ≈ 10,7 $, déduits | ≈ 97,9 $ (relevé des API : 98 $) | finale 11 021/h, 10 798 avec la règle corrigée ; qualité 331/360 | `mesures/reperage-gel-h100-10-11.md` |
| 19 | 11/11 | **folie** (plan B) | Vast 60203510, Japon, 2,167 $ | 2 h 02 | ≈ 4,10 $ (4,07 $ aux crédits) | ≈ 0,20 $ prévus | ≈ 102,2 $ (page suivante : 103 $) | 26B 17 779/h, qualité 297/360 | `mesures/folie-h100-11-11.md` |
| 20 | 11/11 | **folie 2** | Vast 60254573, Japon, 2,367 $ | 2 h 29 | ≈ 5,85 $ | ≈ 0,05 $ prévus | ≈ 108,3 $ (page suivante : 110 $) | 31B au moins 11 820/h ; 26B ×2 au moins 22 200 | `mesures/folie2-h100-11-11.md` |
| 21 | 12/11 | **tout cumulé** | Vast 60291316, Japon, 2,367 $ | 3 h 13 | ≈ 7,55 $ | ≈ 0,20 $ prévus | ≈ 116,0 $ (page suivante : 118 $) | 31B : rien de validé à 197 ; 26B entre 22 200 et 27 720 | `mesures/cumul-h100-12-11.md` |
| 22 | 15/11, 20 h 13 | ultime, 1re location | Vast 60826194, Japon, 1,70 $ | 5 min | **0,12 $** | 0 | ≈ 116,1 $ | option absente de vLLM 0.32 | `mesures/ultime-h100-15-11.md` § 1 |
| 23 | 15-16/11 | **ultime** | Vast 60826913, Japon, 1,767 $, 1/8 d'hôte | 9 h 28 | **16,62 $** | ≈ 0,20 $ prévus | ≈ 133,0 $ (`REPRISE.md` : 135 $) | morceaux de 512 validés 2/2 à 197/min | `mesures/ultime-h100-15-11.md` |
| 24 | 16/11 | **limite512** | Vast 60886070, Japon, 1,767 $, 1/8 d'hôte | 4 h 29 | **7,88 $** | ≈ 0,05 $ prévus | **≈ 141,0 $** (`REPRISE.md` : 143 $) | 197/min rejeté sur la stabilité ; genou entre 197 et 240/min | `mesures/limite512-h100-16-11.md` |
| — | 16-17/11 | campagnes officielles, distillation et mise au point du 26B | voir `CARTE.md` (journal) | | | | | lignes à reprendre depuis la carte (non recopiées ici) | `mesures/campagne26-h100-17-11.md` |
| — | 18/11, 00 h 25 | **diagnostic** 26B ×2 | Vast 61151711, Japon, 1,77 $ | ≈ 1 h 36 | **≈ 2,83 $** | 0 | ≈ 293,8 $ | le partage de la carte double le pas | `mesures/diagnostic-26b-18-11.md` |
| — | 18/11, 04 h 40 | **atelier ×30** | Vast 61175174, Japon, 1,83 $ | ≈ 8 h 50 | **≈ 16,2 $** | 0 | ≈ 310 $ | témoin v9 465/min (×20,1) ; MPS plante | `mesures/atelier-x30-18-11.md` |
| — | 18/11, 16 h 08 | **debug-mps** | Vast 61270862, Japon, 1,74 $ | ≈ 1 h 35 | **2,70 $** | 0 | ≈ 312,8 $ | async, connecteur, attention innocentés | `mesures/debug-mps-18-11.md` |
| — | 18/11, 18 h 28 | **mps-marlin** | Vast 61293016, Japon, 1,83 $ | ≈ 1 h 34 | **2,91 $** | 0 | ≈ 315,7 $ | MPS plante aussi avec Marlin | `mesures/debug-mps-18-11.md` § 5 |
| — | 18-19/11, 23 h 13 | **mps-runner** | Vast 61329220, Japon, 1,763 $ | 1 h 40 | **3,08 $** | 0 | **≈ 318,8 $** | ancien runner de vLLM : MPS tient, 615/min (×26,6) en rejeu | `mesures/mps-runner-19-11.md` |
| — | 19/11, 01 h 07 | **plafond-mps** | Vast 61343238, Japon, 1,763 $ | 1 h 40 | **≈ 2,92 $** | 0 | **≈ 321,7 $** | plafond entre 535 et 615/min (×23,2 à ×26,6) ; 707 saturé | `mesures/plafond-mps-19-11.md` |
| — | 19/11, 04 h 58 | **atelier ×N, 1re machine** | Vast 61371830, Japon, 1,753 $ | 47 min | **1,37 $** | 0 | **≈ 323,1 $** | hôte mal refroidi (87 °C, SW Thermal Slowdown, SM 465 MHz) : vu au témoin d'ouverture, détruite | `mesures/atelier-xn-19-11.md` |
| — | 19/11, 05 h 45 | **atelier ×N** | Vast 61378385, Japon, 1,753 $ | ≈ 9 h (récupération comprise) | **≈ 15,9 $** | 0 | **≈ 339 $** | criblage de 11 leviers à 535/min, même trafic ; MBT 8192 +24 % de jetons/ms mais **A/B/B/A infirmé** à 615 ; plafond inchangé 535-615 (×23,2 à ×26,6) ; copie finale coupée, récupérée en flux parallèles | `mesures/atelier-xn-19-11.md` |
| — | 20/11, 00 h 08 | **sglang-w4** | Vast 61532213, Japon, 1,753 $ | 5 h 15 | **9,21 $** | 0 | **≈ 348 $** | SGLang (1 instance) et 4 bits (2 et 3 instances) moins bons que vLLM FP8 ×2 à 535/min ; plafond inchangé ×23,2 ; effet d'ordre suspect à 615 | `mesures/sglang-w4-20-11.md` |
| — | 21/11, 02 h 37 | **porte0-epinglage** | Vast 61733524, Japon, 1,593 $ | 4 h 21 | **6,90 $** | 0 | **≈ 355 $** | porte 0 du moonshot échouée (Granite et LFM2 saturés dès 837/min, service des hybrides limitant, 345-450 W) ; épinglage de la jonction : chute du cache 246 s (3 T) contre 0 (2 E) à 615/min, E tenus | `mesures/porte0-epinglage-21-11.md` |
| — | 21/11, 14 h 48 | **plafond-epinglage** | Vast 61808640, Japon, 1,593 $ | 2 h 15 | **3,57 $** | 0 | **≈ 358,6 $** | plafond avec l'épinglage : 707 saturé, 659 tenu puis saturé (A/B/B/A infirmé) ; chute du cache à 659 : 436 s sans épinglage, 0 et 22 s avec ; pas de gain de capacité au-dessus de 615 | `mesures/plafond-epinglage-21-11.md` |
| — | 21/11, 21 h 29 | **lfm2-instances** | Vast 61855326, Japon, 1,593 $ | 1 h 23 | **2,19 $** | 0 | **≈ 360,8 $** | LFM2-8B-A1B à 3 puis 4 instances sous MPS, graphes jusqu'à 512 : saturé à 963/min dans les deux cas (x3 : 1 695 raccrochés sur 2 467) ; témoin 26B tenu à 535 | `mesures/lfm2-instances-21-11.md` |
| — | 22/11, 03 h 56 | **sft-lfm2**, 1re location | Vast 61899135, Japon, 1,593 $ | ≈ 1 h 08 | **1,81 $** | ligne suivante | ≈ 362,5 $ | routeur réparé : LFM2 brut ×3 tient 963/min ; suffix k=4 sature (asynchrone coupé) ; arrêt après la phase 2, `zstd` absent de l'image | `mesures/phase2-sft-lfm2-22-11.md` |
| — | 22/11, 06 h 50 | **sft-lfm2**, relance | Vast 61919749, Japon, 1,593 $ | ≈ 1 h 12 | **1,90 $** | 0,15 $ (les deux lignes) | ≈ 364,7 $ | SFT de LFM2 (corpus v1, 1 époque) : 272/360 au calme, porte 310 non passée ; 224/360 réussies et sans faute à la relecture | `mesures/qualite-lfm2-sft-22-11.md`, `mesures/etiquetage-modeles-22-11.md` |
| — | 22/11, 12 h 14 | **sft-lfm2-v2** (location 2) | Vast 61959260, Japon, 1,46 $ | 2 h 31 | **3,67 $** | 0,47 $ | **≈ 368,8 $** | LFM2 brut 8/360 ; SFT corpus v2, 3 époques : **317/360** (époque 2 : 316), porte 310 passée ; vitesse ×3 MPS : 963/min tenu, 1 107 saturé | `archives/seances/sft-lfm2-v2-20261122-1214.finale/` |
| — | 22/11, 22 h 04 | **sft-lfm2-v3** (location 3) | Vast 62038999, Japon, 1,46 $ | 2 h 47 | **4,03 $** | 0,45 $ | **≈ 373,3 $** | SFT corpus v3 (nettoyé), 5 époques : **324/360** à l'époque 5 (époque 4 : 329, époque 3 : 324), porte 310 passée ; règles : 317 réussies sans signal grave (26B 327) ; louée par cloud.vast.ai, la console bloquant le Mac en 403 | `archives/seances/sft-lfm2-v3-20261122-2204.finale/` |
| — | 23/11, 2 h 47 | **reparation-26b** | Vast 62074787, Japon, 1,46 $ | 1 h 23 | **2,04 $** | 0,47 $ | **≈ 375,8 $** | promesse « application » 37/44 → 0/44, mais 5 actions graves et 337/360 au calme (témoin 346, borne −5,22) : échec ; consigne seule 34/44, 346/360 : échec C1 | `archives/seances/reparation-26b-20261123-0247.finale/` |
| — | 23/11, 5 h 06 | **reparation-26b-v2** | Vast 62092758, Japon, 1,46 $ | 1 h 25 | **2,05 $** | 0,36 $ | **≈ 378,2 $** | promesse 42/44 → 0/44 ; calme 347/360 (témoin 346, borne −2,16, préservée) ; dérives non revenues ; C3 non tenu à tolérance zéro (2 fautes confirmées sur 360, témoin 4) | `archives/seances/reparation-26b-v2-20261123-0506.finale/` |
| — | 23/11, 17 h 16 | **campagne-v10** (26B réparé v2, forme 3) | Vast 62200370, Japon, 1,46 $ | 1 h 59 | **2,86 $** | 25,53 $ | **≈ 406,6 $** | porte ouverte (calme 335/360, 0 promesse au ciblé) ; rampe 62,1 appels/s tenue ; p615 tenu côté serveur mais tombé pour l'instrument (clé OpenRouter à sa limite de 150 $, HTTP 403) ; rejeu contaminé par les 403 puis classé « rejeté » à tort ; 523 non admis par le budget des robots : **aucune conclusion, chiffre non publiable** ; relance préparée |

Pages de dépense : lignes 12 à 24, dans l'ordre : `pod/page-depense-essai-h100.md`, `-reperage-`, `-marches-`, `-marches2-`, `-marches3-`, `-marches4-`, `-reperage-gel-`, `-folie-`, `-folie2-`, `-cumul-`, `-ultime-` (lignes 22 et 23), `-limite512-`. Deux pages n'ont jamais servi : `page-depense-r1-h100.md` (crédit insuffisant le 10/11, remplacée par folie) et `page-depense-kernel-fp8-h100.md` (cases décochées).

**Comptes** : 24 locations payantes, dont 12 séances de mesure sur H100, 4 locations de H100 avortées (lignes 8, 9, 11 et 22), 6 séances sur L40S et 2 petits tests (lignes 7 et 10).

### L'addition, et ce qui ne colle pas
- **Vast, par les crédits** : Amir a déposé 30 $ (08/11), 40 $ (09/11) et 60 $ (11/11), soit 130 $. Il en reste 38,77 $ (`chaines/chaine-ultime.log`). **Dépensé : 91,23 $.** La somme séance par séance (aux crédits) retombe exactement sur ce total, y compris 0,30 $ de petites baisses entre deux séances (stockage, probablement) : 21,16 à 21,11 $, 17,04 à 16,87 $, 63,35 à 63,31 $, 46,69 à 46,65 $.
- **OpenRouter** : 39,01 $ depuis la clé neuve, au relevé du 10/11 à 20 h (`REPRISE.md`). Ensuite, environ 0,70 $ de robots prévus pour les qualités au calme, jamais relevés.
- **GPU avant le 08/11** : « environ 10 $ » dans `REPRISE.md`, mais **12,10 $ d'après les tickets** (P1 : 4,50 $, P0 : 7,60 $). Écart non expliqué ; D1 est peut-être compté dans P1.
- **Runpod** : 0,005 $.
- **Total** : 10 + 0,005 + 91,23 + 39,01 + 0,70 ≈ **141 $**, ou **143 $** avec les 12,10 $ des tickets. `REPRISE.md` dit 143 $ : la chaîne des « dépensé avant cette séance » arrondit vers le haut (103 $ et 110 $ au lieu de 102,2 et 108,3 $).

Autres incohérences relevées :
1. **Repérage du 09/11** : 3 h à 2,367 $/h feraient 7,10 $. La mesure dit « environ 5 $ », et les crédits donnent 5,08 $ (26,13 $ avant, 21,05 $ avant les marches).
2. **Essai du 09/11** : « environ 4,40 $ » pour la nuit et le matin (page), mais les crédits donnent 3,87 $ (30 $ déposés, 26,13 $ avant le repérage).
3. **Repérage avant gel** : aucun coût écrit nulle part. Les 8,95 $ de carte sont déduits des crédits (30,11 $ avant, 21,16 $ au relevé de 20 h). Les 10,7 $ de robots sont déduits d'OpenRouter (39,01 − 18,14 − 10,21 $).
4. **Ultime** : `REPRISE.md` dit « 16,74 $ en tout », la carte dit « 16,62 $ + 0,12 $ ». C'est la même chose : les deux locations.
5. **L'ancienne clé OpenRouter** était « au plafond de 50 $ » le 08/11 (`CARTE.md`), mais aucune source ne dit ce que le projet y a dépensé. Seuls quelques centimes sont tracés (P1 : 0,048 $ ; ADV3 : 0,21 $ ; P0 : « quelques dizaines de centimes »).
6. **Heures** : la carte et les journaux du Mac sont à l'heure de Paris (UTC+1), certaines mesures en UTC. Exemple, folie : location de 12 h 49 à 14 h 51 (Paris), séance de 11:59 à 13:50 UTC. Les deux concordent : la séance commence 10 minutes après la location, le temps de mettre la machine en route.

---

## 4. L'escalier des réglages

### 4.1 Gemma 4 31B, avec robots (du 09 au 10/11)
Débit en clients/h (le débit par minute × 60). Qualité au calme sur 90 conversations, sauf mention contraire.

| Levier | Séance | Effet mesuré | Tour p95 | Premier token p99 | Qualité | Décision |
|---|---|---|---|---|---|---|
| Lot de 4 096 tokens, 32 séquences | repérage | 9,78 req/s au banc (meilleur des 9 réglages) ; 2 048 ne démarre pas | | 2,47 s au banc | | gardé |
| Référence vLLM bien réglée | marches | **1 657/h** (24/min validé, 28 rejeté) | 9,14 s à 24/min | | 18/20 | point de départ |
| Cache sur l'hôte, 200 Gio, connecteur simple | marches | 2 845/h, ×1,72 | 8,31 s à 41/min | | | gardé |
| Gabarit (outils figés en tête) | marches | au moins 3 600/h, au moins ×2,17 | 8,72 s à 60/min | | 20/20 | gardé |
| Gabarit + hôte de 400 Gio | marches | au moins 3 960/h, au moins ×2,39 | 7,82 s à 66/min | | | gardé |
| Base gabarit + hôte de 400 Gio, 32 séquences | marches2 | **5 945/h, ×3,6** | 9,50 s à 96/min | | 185/200 | base |
| Moteur `"video":0`, 32 séquences | marches2 | ne démarre pas (défaut de vLLM) | | | | réparé ensuite |
| FP8 du cache, 32 séquences | marches2 | non mesuré (lot saturé) | 22,8 s à 119/min | | 81/90 | |
| Plafond de 64 séquences | marches3 | base au moins 6 000/h (environ +8 %) | 9,62 s à 100/min | | 181/200 | gardé |
| Moteur `"video":0`, cache de compilation vidé | marches3 | **6 455/h** | 9,52 s à 104/min | | 82/90 (marches4) | gardé |
| FP8 du cache, 64 séquences | marches3 | 5 615/h, **−13 %** | 9,93 s à 93/min | | 80/90 | **rejeté** |
| MTP sur FP8 | marches3 | effondré à 185/min | infini | | | rejeté (rejoué sans FP8) |
| MTP sans FP8 | marches4 | au-delà de 9 600/h | 6,76 s à 160/min | | | gardé |
| Agent allégé seul | marches4 | sous 8 100/h (cache de la carte à 96 %) | 27,6 s à 150/min | | 80/90 (−2,2 points) | rejeté seul |
| MTP + agent allégé | marches4 | **11 667/h, ×7,0** | 6,67 s à 190/min | | | voir D2 |
| MTP seul, grille v7 | repérage gel | 9 240/h (borne basse) ; 10 150 avec la règle du premier token | 5,49 s à 154/min | 1,00 s à 154 ; 2,12 s à 171 | | gardé |
| D1 : `disable_eagle_block_drop` | repérage gel | **11 021/h** au tour ; **10 798/h** avec la règle corrigée | 6,36 s à 177/min | 1,27 s à 177 | **331/360** contre 320/360 | **gardé** (finale du gel) |
| D2 : agent allégé + MTP + D1 | repérage gel | au moins 11 760/h ; ×1,067 pour la séance ; ×1,11 à ×1,16 à méthode égale (E3) | 5,39 s à 196/min | 1,14 s à 196 ; 2,63 s à 218 | W3 54/60 contre 50/60 ; 4 passages non mesurés | **non retenu** (incertain) |

### 4.2 Gemma 4 31B, en rejeu sans robots (du 11 au 16/11)

| Levier | Séance | Effet mesuré | Tour p95 | Premier token p99 | Qualité | Décision |
|---|---|---|---|---|---|---|
| f1 (`--prefix-cache-retention-interval 32`) | folie | rejeu forcé « comme la référence » (28 désaccords contre 31) ; environ 40 tokens recalculés de moins par appel ; gain en débit non isolé | | | | **gardé** |
| Place de 42,57 Gio, et FP8 du cache | folie | mémoire saturée au démarrage | | | | non mesuré |
| Pile BF16 + f1 + place à 0,97 + hôte de 400 Gio | folie2 | **au moins 11 820/h** (197 validé, 220 effondré) | 9,13 s à 197/min | 1,913 s | 81/90 | **gardé** (meilleur chiffre validé) |
| Témoin de cette même pile, autre machine | cumul | 197/min **rejeté** | 10,48 s | 2,90 s | | variabilité de +15 % entre machines |
| Cascade du préfixe | cumul | non jouée (refusée par le contrôle du plan) ; −24 % au micro-banc à 48 et 64 séquences, +35 % à 32 | | | | incertain (seulement dès 48 séquences) |
| Connecteur natif privé | cumul | effondré à 197/min (file ×9,5) | 28,4 s | 18,9 s | | **rejeté** |
| Priorité normale des copies | cumul | 197 rejeté sur le premier token | 9,95 s | 2,30 s | | incertain |
| Cumul natif + priorité, sans cascade | cumul | 197 rejeté sur le premier token | 8,30 s | 2,99 s | 83/90 | rejeté |
| Bancs du pas à 3 et 8 tokens, GEMM FP8 (CUTLASS, Triton, torch) | cumul | 0 mesure (`ninja` absent du PATH) | | | | non mesuré |
| Morceaux de préremplissage de 1 024 | ultime | 1/2 validé (témoin 0/2) | 7,11 et 8,22 s | 1,40 et 2,59 s | | incertain |
| **Morceaux de 512** (`--max-num-batched-tokens 512 --long-prefill-token-threshold 256`) | ultime | **2/2 validés** (témoin 0/2) ; tour −37 %, IC95 [−6,34 ; −1,22] | 6,46 et 6,29 s | 1,31 et 1,30 s | | **gardé** |
| MTP à 2 tokens | ultime | effondrement | infini et 28,9 s | 7,0 à 7,7 s | | **rejeté** |
| MTP à 4 tokens | ultime | 1/2 validé ; gain de l'ordre de l'écart entre témoins | 8,74 et 7,95 s | 2,32 et 1,80 s | | incertain |
| « Combinaison » | ultime | a rejoué le témoin (règle de sélection) | 10,31 et 10,09 s | 2,19 et 2,61 s | | sans objet |
| Morceaux de 512, limite | limite512 | 197 rejeté sur la seule stabilité ; 2/3 validés en tout | 6,01 s | 1,38 s | **83/90** | **gardé** (meilleur réglage connu) |
| MTP 4 contre 3, sur 512 | limite512 | joué à 240/min, saturé : inexploitable (944 raccrochés contre 902) | infini | infini | | **abandonné** |
| Morceaux de 256 contre 512 | limite512 | joué à 240/min, saturé : inexploitable (1 095 raccrochés contre 962) | infini | infini | | non retenu |

### 4.3 Gemma 4 26B-A4B (famille 2, qualité 297/360, −9,4 points)

| Levier | Séance | Effet mesuré | Tour p95 | Premier token p99 | Décision |
|---|---|---|---|---|---|
| Une instance, MTP 3, BF16, f1, hôte de 150 Gio | folie | **17 779/h** (266 validé, 372 rejeté) ; borné par le CPU du moteur | 3,55 s à 266/min | 0,70 s | point de départ |
| FP8 du cache | folie | mémoire saturée au démarrage | | | non mesuré |
| Deux instances sur la même carte, routeur, 200 Gio d'hôte chacune | folie2 | **au moins 22 200/h** (370 validé, 462 non joué) | 4,54 s à 370/min | 0,611 s | gardé |
| Deux instances + natif privé | cumul | **entre 22 200 et 27 720/h** (462 effondré) | 4,66 s à 370/min | 0,693 s | limite bornée |
| SGLang, MTP 4, deux serveurs d'API | ultime | sautés faute de temps | | | non mesuré |

---

## 5. Les décisions d'Amir

| Date | Décision | Ses mots, quand une source les cite | Source |
|---|---|---|---|
| 18/10 | La question, le cas bancaire, des modèles non chinois, un seul GPU, tout en réel | « votre agent bancaire tourne chez vous, sur votre GPU : combien de clients avant de cesser d'être fiable… » | `CARTE.md` |
| 18/10 | La méthode de travail (porte du tableau blanc, micro-leçons) | | `METHODE.md` |
| 19/10 | Le partage en 40 et 57 tâches | « on garde des tâches jamais vues, parce que réussir sur des cas inconnus vaut plus qu'un score sur des cas appris » | `tickets/P1-prototype.md` |
| 20/10 | La base vit côté serveur, par MCP | « la base vit côté serveur, accessible par MCP, c'est réaliste » | `tickets/P1-prototype.md` |
| 20/10 | La progression de la vidéo en courbe, d'Ollama à la H100 | | `CARTE.md` (G7) |
| 21/10 | P1.6 et P1.7 d'affilée, 3 $ | « un peu plus si besoin » | `tickets/P1-prototype.md` |
| 21/10 | G5 : client par API ; G2 : au pilote ; P0 : 80 $ ; D1 : image publique | | `CARTE.md` |
| 22/10 | G4 : réflexion réaliste, escalier continu | « escalier continu jusqu'à ce que le temps de réponse ne soit plus adéquat » | `tickets/G4-utilisateur.md` |
| 22/10 | G6 : 2 s, 200 ms, 10 s, 30 s | « peut-on être plus relax ensuite ? » | `tickets/G6-seuils.md` |
| 23/10 | Changer de modèle ou de banc, pas de critère ; 15 $ de criblage (jamais dépensés) | « soit le modèle change, soit le benchmark change » ; « ça sert à rien » | `tickets/G11-qualite-au-repos.md` |
| 04/11 | Pilotage confié à Claude ; banking_knowledge abandonné ; figer le banc puis optimiser | | `tickets/E0-phase-exploratoire.md`, `tickets/G11-qualite-au-repos.md` |
| 08/11 | Six scénarios figés à parts égales ; observabilité poussée | | `tickets/E0-phase-exploratoire.md` |
| 08/11 | E3 en profondeur sur le kernel | « le kernel, c'est hyper critique : recherches profondes, travail hyper minutieux » | `tickets/E3-optimisations-service.md` |
| 08/11 | Budget de 150 $, puis 200 $ le même jour, dont 60 $ pour les kernels | « pour aller jusqu'au kernel » | `CLAUDE.md` |
| 08/11 | Pleine autonomie de l'orchestrateur | « tu es en full autonomie à partir de maintenant, avance au maximum, et tu me diras s'il y a besoin de mettre mon argent à d'autres endroits » | `CLAUDE.md` |
| 08/11 | Mode automatique : ni oraux ni questions | « je ne vais pas réexpliquer quoi que ce soit… avance continuellement ; tant que tout va bien, ne me pose pas de questions » | `CLAUDE.md` |
| 08/11 | 30 $ chez Vast, 50 $ chez OpenRouter | | `pod/page-depense-essai-h100.md` |
| 09/11 | 40 $ de plus chez Vast | | `CARTE.md` |
| 10/11 | Aller droit à la meilleure combinaison | « il faut direct aller chercher… hyper optimized to the death » ; « 99 % » | `REPRISE.md`, `tickets/E3-optimisations-service.md` |
| 10/11 | Gel et campagne repoussés ; plafond porté à 215 $ | « juste fais, tkt, avance jusqu'à ce qu'on arrive à la session brainstorm fable » | `CLAUDE.md` |
| 10/11 | Téléchargement de corpus publics ; question des clients imprévisibles | | `banc/plan-optimisation.md` § 7 |
| 10/11 | Recharge automatique OpenRouter de 50 $ sous 20 $, clé limitée à 150 $ | | `pod/page-depense-reperage-gel-h100.md` |
| 10/11 | Question sur DeepSeek | « des ingénieurs de DeepSeek tripleraient ça » | `banc/plan-optimisation.md` § 9 |
| 11/11 | La séance « folie », le 26B en tête | « go try the insanity routine, I want to reach craziness » | `pod/page-depense-folie-h100.md`, `banc/plan-optimisation.md` |
| 11/11 | 60 $ de plus chez Vast | | `CARTE.md` |
| 11/11 | Pause : usage hebdomadaire de Claude à 98 % (qui l'a demandée n'est pas écrit) | | `CARTE.md` |
| 15/11 | Une H100, 20 $ au plus pour l'ultime | | `tickets/E0-phase-exploratoire.md` |
| 15/11 | Arrêter Codex | « Amir : arrêter Codex » (journal de la chaîne, 19 h 11) | `chaines/chaine-ultime.log`, `REPRISE.md` |

---

## 6. Erreurs de méthode et leçons

| Date | Erreur | Leçon ou correction | Source |
|---|---|---|---|
| 18/10 | Poids en double, et format mistral téléchargé en douce (48 Go) | épingler le format de chargement | `tickets/P1-prototype.md` |
| 19/10 | Disque lié à une machine en panne, plus aucune L40S libre | plusieurs loueurs (SkyPilot), puis l'image Docker | `tickets/P1-prototype.md` |
| 19/10 | 31 Go de mémoire vive : 600 s de chargement | 64 Go au moins | `tickets/P1-prototype.md` |
| 21/10 | Les identifiants de trace tirés du `random` fixé par τ³ | `os.urandom` | `tickets/P1-prototype.md` |
| 21/10 | CUDA 12.8 visé, CUDA 13.0 réel | image et hôtes en CUDA 13.0 | `tickets/D1-image-docker.md` |
| 22/10 | Tours rangés par palier de départ, quantiles faux, `pkill -f` qui tue son script, jeton Nebius expiré (machine à vide 45 min) | tours horodatés, motif `[v]llm`, tuer par PID | `mesures/P0-nuit-22-10.md` |
| 23/10 | 15 $ proposés sans lire le classement officiel | règle 8 : la preuve avant la recommandation | `METHODE.md` |
| 23/10 | Suivi périmé, numéro de ticket réutilisé | règle 9 et garde-fou avant commit | `METHODE.md`, `CARTE.md` |
| 04/11 | Débit d'arrivée confondu avec les conversations finies | mesurer ce qui finit dans le délai | `tickets/E0-phase-exploratoire.md` |
| 08/11 | Clé Runpod mal lue à la destruction ; sshd jamais lancé | trouvés au contrôle, avant toute location | `CARTE.md` |
| 09/11 | Clé SSH refusée, lancement qui tenait SSH, minuterie en double, copie sans garde | lancement détaché, copie vérifiée | `tickets/E2-client-synthetique.md` |
| 09/11 | Une H100 conforme rendue à tort (pilote 615) | lecture de CUDA en trois temps | 4eecec0 |
| 09/11 | Mac hors ligne, journal d'abord cru perdu sur un inventaire tronqué | la séance survit au Mac (arrêt, puis copie au retour) ; journal en continu | `mesures/reperage-h100-09-11.md`, 01dad3b |
| 09/11 | Raccrochés comptés par tour au lieu de par conversation | recompté | `mesures/reperage-h100-09-11.md` |
| 09/11 | Gabarit inactif (format de contenu) ; réglages perdus à la relance (`env -i`) ; moteur de charge planté | `--chat-template-content-format string` ; réglages persistants | `mesures/marches-h100-09-11.md` |
| 09/11 | FP8 et MTP joués sous un plafond de 32 séquences qui sature | regarder le lot et la file avant de juger un levier | `mesures/marches2-h100-09-11.md` |
| 09-10/11 | Rejeu forcé raté deux fois (interface, puis `ninja`) | test à sec avec le vrai outil | `mesures/marches3-h100-10-11.md` |
| 10/11 | Robots limitants à haut débit | robots répartis, puis rejeu sans robots | `mesures/marches3-h100-10-11.md` |
| 10/11 | Chiffre lu sur le seul tour p95 (11 021 au lieu de 10 798) ; D2 jugée à méthodes mêlées ; « carte saine » trop stricte | règle sur chaque condition chiffrée | `mesures/reperage-gel-h100-10-11.md` § 5 |
| 11/11 | Course sur le battement : la garde aurait coupé sans copie | battement écrit d'un coup | `CARTE.md`, dd53622 |
| 11/11 | `--env` qui s'écrasaient (ROLE=folie perdu) | `--env` cumulés | ba1a592 |
| 11/11 | Hôte réduit à 150 Gio pour rien (684 Gio réels) | lire la mémoire réelle au démarrage | `mesures/folie-h100-11-11.md` |
| 11/11 | 44 000 prédits pour le 26B (0,2 ms par séquence supposés, 0,9 mesurés) | le CPU du moteur borne le 26B | `mesures/folie-h100-11-11.md` § 3 |
| 11/11 | Deux modules `patcher` homonymes en découverte groupée | test isolé | 7481270 |
| 12/11 | `ninja` absent du PATH pour 5 bancs ; marqueur `etape-3.fait` trompeur ; contrôle de cascade exigé au lot 1 | PATH explicite, échecs propagés | `mesures/cumul-h100-12-11.md` § 4 |
| 12/11 | Même témoin, +15 % entre deux machines | alternances témoin/levier sur la même machine | `mesures/cumul-h100-12-11.md`, `chaines/chaine-derniere.log` |
| 15/11 | Trois répétitions à sec en échec (carte non libérée, veille du Mac, port pris) | attente de /health, du port et de la mémoire, sous `caffeinate` | `chaines/chaine-ultime.log` |
| 15/11 | Option de vLLM absente, vue seulement à la location (0,12 $) | vérifier chaque option contre l'aide réelle | 91a1e19 |
| 16/11 | Règle « deux IC strictement négatifs » impossible avec deux paires (t = 12,7) : 1 h 50 gaspillées | publier l'IC sans en faire un filtre | `mesures/ultime-h100-15-11.md` § 3 |
| 16/11 | 27 min par bras au lieu de 15 : limite non jouée | compter la chauffe | `mesures/ultime-h100-15-11.md` § 3 |
| 16/11 | Débit des alternances fixé d'avance à 240/min : 3 h 45 et environ 6,6 $ inexploitables | lire le débit sur la limite mesurée dans la séance | `mesures/limite512-h100-16-11.md` § 5 |
| 16/11 | « Arrêt au premier refus » trop brutal pour chercher un genou | s'arrêter seulement sur effondrement, avec des paliers serrés | `mesures/limite512-h100-16-11.md` § 5 |

---

## 7. Où sont les données brutes

### 7.1 Sur le Mac : `~/.cache/agent-sous-charge/seances/`
Une ligne par séance. Les dossiers compagnons `.direct` (journaux tirés en direct) et `.flux` (flux continus) ont le même nom, avec ce suffixe. Les fichiers `-machine.json` (machine louée), `.log` (journal du Mac), `-copies.jsonl` et `-copie-verifiee.json` (copie vérifiée) les accompagnent.

| Dossier | Taille | Contenu |
|---|---|---|
| `essai1/`, `gc1/`, `gc2/`, `calme1/` | moins de 2 Mo | essais du moteur de charge sur le faux banc, 08/11, sans GPU loué |
| `e1-essai/`, `e1-essai2/`, `e1-essai3/` | moins de 1 Mo | essais du banc d'E1 par API, 08/11 |
| `essai-h100-20261109-0015/` | vide | 2e tentative de la nuit (instance disparue, rien copié) |
| `essai-h100-20261109-0122/`, `-0123/`, `-0725/` | vides | dossiers créés pendant la nuit et le matin du 09/11, sans données |
| `enquete-0909-b/` | 40 Ko | enquête d'E2 sur la petite instance |
| `essai-h100-20261109-0641/` | 16 Ko | 3e tentative, rendue par le manifeste |
| `essai-h100-20261109-0657/` | 1 Mo | **essai rapide** réussi |
| `reperage-h100-20261109-0759/` | 8,8 Mo | **repérage** de la référence (balayage, escalier) |
| `marches-h100-20261109-1405/` | 55 Mo (+ 43 Mo de flux) | **marches 1 à 4** |
| `marches2-h100-20261109-1927/` | 135 Mo (+ 60 Mo) | **marches 5 à 7**, enregistrement des 200 conversations |
| `marches3-h100-20261109-2237/` | 281 Mo (+ 103 Mo) | **plafond 64** |
| `marches4-h100-20261110-0400/` | 241 Mo (+ 124 Mo) | **MTP et agent allégé** |
| `refus-3/`, `refus-4/` | moins de 120 Ko | répétitions à sec de la campagne du 10/11 (`a-sec-campagne`), sans location |
| `reperage-gel-h100-20261110-1306/` | 413 Mo (+ 127 Mo) | **repérage avant gel** (`decisions.json`, rejeu) |
| `folie-252-h100-20261111-1249/` | 248 Mo | **folie** (26B, lien de l'hôte, f1) |
| `folie2-h100-20261111-2059/` | 263 Mo (+ 111 Mo) | **folie 2** (31B, nsys, 26B ×2) |
| `cumul-h100-20261112-0243/` | 239 Mo | **tout cumulé** |
| `ultime-h100-20261115-2013/` | 61 Mo | 1re location ultime, arrêtée au contrôle des options |
| `ultime-h100-20261115-2020/` | 502 Mo | **ultime** (`alternances/` : prefill1024, prefill512, mtp2, mtp4, combinaison) |
| `ultime-h100-20261116-0645/` | 295 Mo | **limite512** (même rôle « ultime », plan `limite512`) |

S'y ajoutent les journaux de l'orchestrateur (`*-orchestrateur.log`, un par séance), `folie-attente.log` et `suiveur-0657.log`. Les journaux des chaînes de location et de Codex du 15 et 16/11 sont dans `~/.cache/agent-sous-charge/chaines/`.

### 7.2 L'archive légère du dépôt : `archives/seances/`
Environ 4 Mo, produite par `outils/archiver_seances.py` le 16/11. Elle contient un dossier par séance (mêmes noms qu'au § 7.1) et un `INDEX.md` qui donne, pour chacune, le nombre de fichiers et la première ligne du résumé. Les clés, jetons, adresses IP et e-mails y sont masqués.

### 7.3 L'archive complète : `~/agent-sous-charge-archives/`
Environ 301 Mo, hors du Bureau synchronisé par iCloud :
- `seances/<séance>.tar.zst` : une archive par dossier du § 7.1, avec tous les journaux de requêtes, les traces nsys et les rejeux ;
- `MANIFESTE.sha256` : les empreintes ;
- `etat.json` : l'inventaire ;
- `journaux/` : les journaux ;
- `depot.bundle` : une copie complète du dépôt Git (12 Mo).
