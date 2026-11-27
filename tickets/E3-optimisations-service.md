# E3 · recherche · L'escalier des optimisations et le kernel maison, préparés à fond

**Statut :** à lancer (réécrit le 08/11) · **Né de :** E0, demande d'Amir du 08/11 (« le kernel, c'est hyper critique : recherches profondes, travail hyper minutieux ») · **Coût :** 0 $ (lecture, calcul, petits essais sur le Mac) · **Durée estimée :** deux séances

## But
Avant d'écrire une ligne de kernel ou de louer une carte pour ça, savoir exactement : quoi construire, pourquoi ça gagnera sur **notre** forme de conversations, ce que d'autres ont déjà mesuré, et comment on saura que c'est juste. Préparer aussi les autres marches de l'escalier (`banc/PROTOCOLE.md`, section 10).

## Questions
1. **Préfixe partagé lu une seule fois** (la marche que le calcul de Fable donne comme la plus grosse) :
   - pourquoi vLLM a retiré son attention en cascade (lire la PR et la discussion, à la source) ;
   - l'état de l'art à vérifier à la source, sans se fier aux noms cités de mémoire : Hydragen, la cascade de FlashInfer, RelayAttention, ChunkAttention, et tout ce qui est plus récent ;
   - les gains mesurés et dans quelles conditions (taille du préfixe, du lot, de la partie propre à chaque client) ;
   - comment brancher un moteur d'attention maison dans vLLM 0.32.
2. **Les kernels propres à la H100** : FlashAttention-3 (wgmma, TMA, spécialisation des warps), FlashMLA, ThunderKittens, CUTLASS et CuTe DSL, l'état du support TMA dans Triton. Qu'est-ce qui se développe sans H100 (correction sur L4) et qu'est-ce qui exige une H100 ?
3. **Le kernel géant** : les « megakernels » et kernels persistants publiés pour le décodage (Hazy Research, Mirage, et d'autres), leurs gains réels, leur faisabilité pour un modèle dense de 24 à 31B en FP8 sur une seule carte.
4. **Les autres marches**, avec ce qu'elles ont donné ailleurs :
   - décodage spéculatif (arbre de suffixes, EAGLE, n-grammes) sur des dialogues à outils ;
   - cache KV en FP8 ;
   - garder ou précharger la mémoire des conversations pendant la réflexion du client ;
   - ordonnancement par programme (Autellix et d'autres) ;
   - réduction des appels de l'agent.
5. **La limite physique** de la section 9 du protocole : la formule exacte, le code dans `outils/modele_capacite.py` (reparamétré pour Mistral Small 3.2 et Gemma 4 31B, délai compris, comme demandé en I5 de `banc/RELECTURE-FABLE.md`), et ce que les meilleurs atteignent en part de la limite (MLPerf, articles).
6. **Équivalence numérique** : comment prouver qu'un kernel maison donne les mêmes sorties (tolérances, invariance au lot, outils de comparaison token par token).

## Livrables
- `banc/kernel-plan.md` : pour chaque marche, la prédiction chiffrée sur notre forme de conversations, les sources, le risque, la durée et le coût en heures de carte, ce qui se fait sur L4 et ce qui exige une H100. Pour le kernel, un plan pas à pas avec des points d'arrêt (on continue ou on arrête) et l'enveloppe de 60 $ de `CLAUDE.md`.
- Le modèle de capacité reparamétré, avec le délai.

## Contrôle technique
Chaque chiffre a sa source primaire ou son calcul montré ; ce qui est déduit est marqué comme tel. Un relecteur adverse (une autre session) cherche ce qui ferait échouer le plan du kernel.

## Résolution

### Résolution (08/11/2026, session E3 ; plan complet, en attente de la relecture adverse de Fable)

**Fait** (0 $, rien loué) :
- `banc/kernel-plan.md` : les huit marches de l'escalier, chacune avec sa prédiction chiffrée, ce que d'autres ont mesuré et dans quelles conditions, le risque, la durée et le coût en heures de carte, ce qui se fait sur L4 et ce qui exige une H100. Il contient aussi le plan pas à pas du kernel de préfixe partagé (étapes K0 à K5, cinq points d'arrêt, 6 $ jusqu'à la marche faite, 54 $ au pire), la méthode d'équivalence numérique en trois niveaux, la faisabilité du kernel géant, et la liste de ce que la lecture contredit dans le protocole v5.
- `outils/modele_capacite.py`, partie B :
  - les deux modèles décrits depuis leur `config.json` (dont les 50 couches à fenêtre glissante de Gemma 4 31B) ;
  - le délai compté (loi de Little sur le lot actif, tour avec préremplissage et 300 ms d'outil, débit sous le seuil de 10 s) ;
  - la mémoire de la carte comme contrainte ;
  - la limite physique de la section 9 en code (`limite_physique`) et le rendement.
  La partie A (E0) est gardée telle quelle.
- `outils/test_modele_capacite.py` : 26 tests (bibliothèque standard). Ils retrouvent k_dec = 2,52 et le contrôle à 120 conversations/h du 22/10, le tableau 5.4 de Fable (pas de 37 à 169 ms, asymptote de 910 clients/h), les octets tirés des configs, et chaque chiffre cité dans le plan. Commande : `python3 -m unittest outils/test_modele_capacite.py -v`.
- Sources lues à la source : code de vLLM 0.32.0 (`5df63a7`), PR #61126 et sa discussion, code d'avant le retrait (`03091e28b8`), configs Hugging Face. Plus plusieurs dizaines d'articles, de dépôts et de fiches lus par cinq sous-agents de recherche. Notes brutes : `~/.cache/agent-sous-charge/sources/e3-notes/`.

**Chiffres clés** [C, H100 SXM, k_dec 2,5, k_pre 3,3, forme de conversations de E0] :
- Référence Mistral : 609 clients/h à 36 000 tokens de règlement (les « 600 » de Fable), 1 474 à 12 000 ; avec k_dec 1,5 : 1 082 et 1 965. Le facteur k_dec sur H100 reste l'inconnue n°1 de tout le modèle.
- Plus grosse marche, Mistral à 36 000 tokens : kernel de préfixe partagé, ×3,08 (fourchette ×1,4 à ×4,4). À 12 000 tokens : cache en FP8 ×1,8, kernel ×1,6. Gemma : la mémoire d'abord (hôte ×1,2 à ×2,0, FP8 ×1,3 à ×1,7), le kernel seulement ×1,1 à ×1,9.
- Limite physique : 20 000 à 30 000 clients/h pour Mistral (imposée par le calcul), 15 500 à 16 000 pour Gemma (imposée par la mémoire de la carte). La référence est à 3 à 9 % de la limite.
- Préchargement avant le retour du client : 3 à 20 ms de rechargement pour 10 s de budget, donc ×1,00.
- Kernel géant : gain réaliste de 3 à 10 % du pas, rien de faisable dans l'enveloppe.

**Écarté, et pourquoi** :
- Le kernel géant : aucun n'existe pour un dense de 24 à 31B en FP8 sur H100 ; il faudrait des mois, pour 2 à 8 % de clients.
- Le préchargement : inutile par le calcul.
- FlashMLA : spécifique à l'attention MLA.
- ThunderKittens, CUTLASS 88 et CuTe DSL : pas de décodage, pas de GQA pour Hopper.
- Gluon : expérimental, Blackwell seulement.
- PAT : greffon pour vLLM 0.9.0.
- FlashInfer `MultiLevelCascadeAttentionWrapper` comme référence de vitesse : mesuré 2,3 à 7,9 fois plus lent que le décodage normal sur H100 ; on le garde comme oracle de justesse.
- La transposition des gains de Hydragen (×32), du blog FlashInfer (×31) et de ChunkAttention : mesurés à des lots de 128 à 4 096, souvent sans GQA, sur A100.

**Ce que la lecture contredit dans le protocole v5** (détail en section 7 du plan) :
1. « FP8 natif » (§2) : les deux modèles sont en BF16, quantifiés à la volée, et la tête de sortie reste en BF16.
2. La limite physique (§9) oublie la mémoire de la carte et la précision du cache ; elle est imposée par le calcul chez Mistral.
3. La marche 6 (§10) n'est « le plus gros gain » que pour Mistral avec un règlement d'environ 20 000 tokens ou plus. Elle saute l'étape gratuite (assemblage de kernels existants), prend FlashInfer comme référence de vitesse à tort, et ignore le cache L2.
4. Le cache FP8 (§10, marche 2) quantifie aussi la requête avec FA3.
5. Le préchargement (§10, marche 3) est inutile par le calcul.
6. Le kernel géant (§10, marche 7) n'est pas faisable.
7. La comparaison token par token (§8) doit forcer le décodage (`trace_decode_token_ids`), sinon elle ne teste pas le kernel.
8. Nsight Compute (§10, §13) est probablement indisponible sur Runpod.
9. Gemma (§2) : ses couches pleines passent par FA4, pas FA3.
10. Les « vers 600 clients/h » (I5) sont incertains d'un facteur 2 tant que k_dec n'est pas mesuré sur H100.

**Propositions de changement du protocole** (pour l'orchestrateur, avant le gel ; réversibles) :
- §9 : la carte parfaite a droit à la mémoire du CPU au débit du PCIe et au cache en FP8. Une seule limite par modèle et par forme, publiée avec ses deux fractions (mémoire et calcul).
- §10, marche 6 : « d'abord l'assemblage de kernels existants en greffon (`register_backend`), avec le point d'arrêt n°1 sur la part du L2 ; Triton, puis CUDA, seulement sur chiffre ».
- §10, marche 7 : remplacer le kernel géant par « mesure des trous entre kernels (Nsight Systems) ; fusion ciblée du MLP seulement si les trous dépassent 10 % du pas ».
- §10, marche 3 : retirer le préchargement ; garder « cache sur l'hôte » pour Gemma.
- §8 : rejeu token par token par `trace_decode_token_ids` (`enable_trace_replay`), avec `num_splits` fixé.
- §13 : plan B sans compteurs de Nsight Compute (Nsight Systems, événements CUDA, variante « règlement recopié »), et test des compteurs dans la première minute de chaque pod.
- §2 : écrire « BF16 quantifié en FP8 par vLLM (`--quantization fp8`), tête de sortie en BF16 », ou choisir un point de contrôle FP8 publié et épinglé.
- Mesures à ajouter à la première séance H100 (gratuites car greffées) : k_dec et k_pre sur H100, bande passante atteinte, test des compteurs, l'étape K1 du plan (0,3 h), le facteur p95/moyenne du tour.

**Pour le brouillard** (idées hors ticket, non traitées) :
- Une fusion ciblée du MLP (90 % des octets lus), seulement si les trous entre kernels dépassent 10 % du pas.
- Un point de contrôle FP8 publié (`RedHatAI/Mistral-Small-3.2-24B-Instruct-2506-FP8`) contre la quantification à la volée : qualité et vitesse.
- Une politique d'éviction de l'`OffloadingConnector` qui tient compte du temps de réflexion du client : personne ne l'a publiée, mais le calcul dit qu'elle ne paie pas sur H100.

**Micro-leçon proposée pour Amir** (10 minutes) : « pourquoi un bon kernel peut ne rien gagner ».
- Prédiction à écrire avant : « lire le règlement une fois au lieu de 16 fois, ça accélère le pas de combien ? »
- Le calcul : à 36 000 tokens et 16 conversations, l'attention lit 99,9 Go au lieu de 11,5 Go (×8,7), mais le pas entier ne gagne que ×3,5, parce que les 23,6 Go de poids sont lus de toute façon. Et si le cache L2 de 50 Mo sert déjà la moitié des relectures, le gain en clients tombe de ×3,1 à ×1,9.
- La leçon : on mesure la part du L2 avant d'écrire le kernel. C'est la loi d'Amdahl, plus « mesurer avant d'optimiser ».

**Carte d'entretien proposée** :
- Recto : « Vous voulez écrire un kernel maison pour votre prompt système partagé. Pourquoi vLLM l'a-t-il retiré, et comment savez-vous que le vôtre gagnera ? »
- Verso, en quatre temps :
  - *Contexte* : 36 000 tokens de règlement relus par chaque conversation à chaque token produit.
  - *Choix* : d'abord réassembler les kernels existants (FA3 rend le log-sum-exp), et mesurer la part servie par le cache L2 ; option écartée : écrire tout de suite du CUDA.
  - *Coût* : 1 $ de H100 pour le verdict, 6 $ jusqu'à la marche, deux kernels et une fusion par couche (environ 2 % du pas).
  - *Chiffre* : ×3,1 de clients prédit à 36 000 tokens, ×1,9 si le L2 sert déjà la moitié des relectures ; vLLM l'a retiré parce qu'il était désactivé par défaut et coûtait en maintenance, pas parce que l'idée était fausse.

### Version 2 (08/11/2026 au soir) : reparamétrée sur le banc mesuré par E1

Demande de l'orchestrateur : refaire les prédictions sur la vraie forme (banc E1 fusionné sur master, `b5c94a3`).

**Ce qui a été mesuré** [S, nos données] :
- Préfixe partagé : 3 279 tokens chez Mistral, 3 361 chez Gemma (consignes et règlement ; le bloc client vient juste après, et les outils encore après).
- Rendu à deux tours fait en E3 avec les tokenizers des dépôts (mistral_common 1.13.1, tekken v11) : Mistral garde 3 345 tokens d'un tour à l'autre et doit en recalculer 2 728 au tour 2, pour 45 neufs ; Gemma n'en recalcule que 54.
- Sur les 64 conversations de l'essai à sec :
  - 3,33 tours, 2,29 appels par tour (médiane 2, p95 4, maximum 5) ;
  - 132,9 tokens neufs et 43,3 générés par appel ;
  - **2 957 tokens recalculés par tour** chez Mistral ;
  - 31,7 s de réflexion entre deux tours (formule de G4 sur les vrais messages).

**Chiffres clés** [C, k_dec 2,5, k_pre 3,3] :
- Référence au règlement naturel : Mistral 2 474 clients/h, Gemma 2 529 (fourchettes jusqu'à 5 447 et 4 982). La carte passe 40 à 75 % de son temps à **préremplir**.
- **La plus grosse marche devient le gabarit qui fige les outils dans le préfixe** :
  - Mistral ×3,26 (×2,2 à ×4,2) : arrêter de déplacer les outils vaut ×1,59, les partager entre conversations fait le reste ;
  - Gemma ×1,75 ;
  - préremplis par conversation : 10 479 → 1 017 tokens chez Mistral.
  - Elle reste la plus grosse chez Mistral sur toute la sensibilité (×2,78 à 2×, ×2,33 à 4×, ×1,87 à 36 000 tokens). Chez Gemma à 36 000 tokens, le FP8 la dépasse (×1,67 contre ×1,38).
- Kernel de préfixe partagé : ×1,12 seul au naturel. Il vaut ×2,10 **après** le gabarit, mais le préfixe de 5 852 tokens (24 Mo par couche) tient dans le L2. Il redevient la marche n°2 aux règlements longs (×3,96 à 4×, ×7,29 à 36 000 tokens, après le gabarit). Le point d'arrêt n°1 décide, avec un arrêt probable au règlement naturel, écrit d'avance.
- Limite physique : 72 000 clients/h pour Mistral, 45 400 pour Gemma (naturel). La référence est à 3,4 % et 5,6 % de la limite ; l'escalier cumulé mène à 40 % et 46 %.
- Inconnue n°1 : l'efficacité du préremplissage sur H100 (k_pre). La référence varie du simple au double avec elle.

**Changements de code** : `Forme` mesurée (`FORMES_BANC`, `mesurer_forme()`, `gabarit_fige()`, `avec_reglement()`) ; recalcul par tour compté dans le préremplissage et le tour ; durée de séjour = tours + réflexions entre tours ; la limite physique partage les outils et ne recalcule rien. Tests : 26 (dont un qui remesure la forme dans l'essai à sec), `python3 -m unittest outils/test_modele_capacite.py -v`.

**Propositions de plus pour le protocole** :
- §10 : ajouter la marche « gabarit qui fige les outils dans le préfixe » en tête de l'escalier, avec astérisque (le prompt change).
  - Chez Mistral, elle exige de rendre le prompt côté client et de passer par `/v1/completions`, car vLLM refuse un gabarit personnalisé pour les tokenizers Mistral.
  - Chez Gemma, il suffit de sortir le bloc session du message système.
- §3 (B2) : « client unique juste après le préfixe partagé », pour couvrir les outils figés.
- Première séance H100 : mesurer k_pre (préremplissage par tranches à environ 6 000 tokens de contexte) avant tout le reste.

**Micro-leçon, version 2** : « pourquoi la plus grosse optimisation est un changement de gabarit ».
- Prédiction à écrire avant : « sur 7 600 tokens lus par conversation, combien la carte en recalcule-t-elle ? »
- Réponse : 10 479 préremplis pour 330 générés, à cause des outils que le gabarit déplace à chaque tour.

**Carte d'entretien, version 2** :
- Recto : « Votre GPU passe son temps à faire quoi, au juste ? »
- Verso :
  - *Contexte* : agent à outils, 3,3 tours, règlement de 3 000 tokens.
  - *Choix* : compter les tokens recalculés avant d'optimiser le décodage ; option écartée : écrire un kernel d'attention d'abord.
  - *Coût* : un gabarit hors de la distribution d'entraînement du modèle, donc un astérisque et un rejeu de qualité.
  - *Chiffre* : 2 957 tokens recalculés par tour, ×3,3 de clients prédit en les supprimant.

### Version 3 (08/11/2026 au soir) : la relecture adverse de Fable intégrée

Rapport de Fable (`relecture-kernel-fable.md`, dossier de notes partagé) : 1 bloquante, 8 importantes, 6 mineures, une annexe de recalculs. Fable a relu la version 1 (hypothèses de E0). Chaque objection est traitée sur la vraie forme du banc, dans `banc/kernel-plan.md`, section 10.
- **Retenues** : KB1, KI1 à KI6, KM1, KM2, KM4, KM5, KM6. **Adaptées** : KI7, KI8, KM3 (en partie). **Rejetées** : aucune.
- **KB1** : trois efficacités séparées dans le code (lecture des poids k_dec de 1,25 à 2,5 ; lecture du cache k_att de 1,2 à 2,5 ; préremplissage k_pre de 1,5 à 3,3, toutes sourcées), un centre (2,5 ; 1,6 ; 3,3) et 8 coins.
  - L'annexe de Fable est retrouvée à l'identique avec la forme de E0 (`forme_e0`) : 609 et ×3,08 ; k_att 1,3 → 1 068 et ×1,87 ; etc.
  - Sur le vrai banc, le gabarit qui fige les outils reste la plus grosse marche chez Mistral (×4,07 au centre, ×2,22 à ×4,57) ; son pire coin bat le meilleur coin de toutes les autres marches. Chez Gemma, ×1,95 au centre, mais les fourchettes du gabarit, du cache sur l'hôte et du FP8 se recouvrent.
- **Le kernel à 3 000 tokens de règlement** : seul, pas de place (×1,08). Après le gabarit, ×1,61 si le L2 n'aide pas, ×1,27 s'il sert la moitié des relectures. Or le préfixe d'une couche (24 Mo) tient dans le L2 : on prédit, écrit d'avance, que le point d'arrêt n°1 l'arrête.
- **Il retrouve une place solide** à partir d'environ 9 500 tokens de règlement (3 fois le naturel) avec un cache BF16, et d'environ 20 000 tokens avec un cache FP8. Chez Gemma, nulle part dans la sensibilité.
- **Plan du kernel corrigé** :
  - K1a (répétition à sec sur L4) ; K1 à 0,5 h, avec 4 096 tokens comme point de contrôle, le cas FP8/FP8 et `num_splits` d'au moins 17 ;
  - stratégie des graphes CUDA écrite ; K2 avec les poids en FP8 ;
  - K5 hors de l'enveloppe ;
  - équivalence : plancher à trois bruits, accord glouton pour le spéculatif.
  - Budget : 8,30 $ jusqu'à la marche, 21,70 $ avec Triton (28 $ avec marge).
- **Tests** : 38, en 36 s environ (`python3 -m unittest outils/test_modele_capacite.py -v`). Classe I : l'annexe de Fable. Classe J : KB1 sur le banc.

### Version 4 (08/11/2026, tard) : la marche n°1 « outils figés dans le préfixe » préparée à sec

Demande de l'orchestrateur : préparer à sec la marche n°1 du plan, pour la jouer sur H100 juste après l'essai rapide. Branche `claude/e3-gabarit-outils`, partie de master. 0 $.
- **Lu dans le code de vLLM 0.32.0 et de mistral_common** :
  - chez Mistral, `[AVAILABLE_TOOLS]` est rangé devant le dernier message du client par mistral_common v11 ;
  - aucune option ne le fige, car vLLM refuse tout gabarit pour les tokenizers Mistral et le dépôt n'en a pas ;
  - chez Gemma, le gabarit Jinja range les outils après tout le message système, donc après le bloc client, mais sans les déplacer d'un tour à l'autre.
- **Construit** :
  - le greffon vLLM `pod/gabarit_outils/` (Mistral, actif avec `GABARIT_OUTILS_FIGES=1`) ;
  - le gabarit `pod/tool_chat_template_gemma4_outils_figes.jinja` ;
  - les scripts `pod/servir-modele-outils-figes.sh` et `pod/servir-gemma-outils-figes.sh` ;
  - `pod/verifier_gabarit.py` (preuve avec les vrais tokenizers, en local ou par `/tokenize` sur le pod) ;
  - `pod/exporter_conversations.py`, `pod/proxy_capture.py`, `pod/mesurer_k_pre.py` ;
  - la répétition `pod/a-sec-gabarit.sh`.
  - `mcp_banque/` n'est pas touché : la coupure se fait au marqueur `<session>` que l'agent pose déjà.
- **Preuve à sec** [S, nos données, 10 conversations de développement, règlement actuel] :
  - Mistral recalcule 2 972 tokens au premier appel d'un tour suivant avant (dont 2 943 en plus du neuf), 29 après (le neuf seul) ;
  - préfixe partagé de 3 452 → 6 044 tokens ; préremplis par conversation de 10 568 → 915 ;
  - Gemma : rien en plus du neuf avant comme après ; préfixe partagé de 3 545 → 5 578 ; préremplis de 2 980 → 947.
  - Sur les 73 requêtes réellement envoyées par l'agent à travers le proxy : Mistral passe de 2 656 tokens en plus du neuf par tour à 0.
- **Répétition** : `bash pod/a-sec-gabarit.sh`, 7 contrôles, réussie (environ 1 minute).
- **Modèle** : `FORMES_BANC` version 4 (règlement de 3 354 tokens depuis le commit `c2fde04` d'E1). Prédiction au centre : Mistral de 2 677 à 10 792 clients/h (×4,03, de ×2,19 à ×4,57) ; Gemma ×1,95. Au débit de la référence, le tour moyen de Mistral passe de 10 s à 2,6 s. Les formes des versions 2 et 3 restent dans `FORMES_BANC_V2`. Tests : 40.
- **Plan de mesure sur H100** (section 3.2 du plan), environ 1,2 h et 4,40 $ pour le modèle retenu :
  1. k_pre d'abord ;
  2. relance de vLLM avec le script de la marche ;
  3. contrôle par `/tokenize` ;
  4. rejeu au calme sur 90 tâches pour l'astérisque (3 points au plus, descriptif) ;
  5. trois débits et un profil.
- **Proposition pour le protocole** : B2, « client unique juste après le préfixe partagé (consignes, règlement et, avec la marche n°1, schémas d'outils) ».

### Version 5 (09/11/2026) : les mesures H100 de l'essai rapide, Gemma 4 31B retenu

Branche `claude/e3-gemma-mesures`, partie de master. 0 $. Détail dans `banc/kernel-plan.md`, sections 2.5 et 3.0.
- **k_dec** (palier zéro, lot de 1,4) : Gemma **1,72** (17,3 ms par token pour 9,98 ms idéaux), Mistral 1,31.
- **k_pre** (banc de santé, Little et ρ) : Gemma **2,07** pour k_att = 1,6 (de 1,47 à 2,34 selon k_att, que ces mesures ne séparent pas), Mistral 2,43.
- **Deux faits nouveaux** :
  - une latence fixe d'environ 0,23 s par appel hors de la carte (serveur d'API) ;
  - un tour p95 de 2,0 fois le tour moyen, au lieu de 1 dans le modèle.
- **Mémoire mesurée** : 37,64 Gio de cache pour Gemma. Chaque séquence active occupe environ 1 Go (fenêtre glissante), soit 38 au plus.
- **Le modèle retrouve le palier zéro** : 2,93 s de tour pour 3,00 s mesurées.
- **Moteur d'attention** :
  - TRITON_FLASH_ATTN est un composite, qui envoie nos requêtes texte à FA4 ;
  - vLLM le choisit parce que la vidéo reste permise (`--limit-mm-per-prompt` sans `"video":0`) ;
  - son seul coût prévu : pas de graphes CUDA complets pour les lots de décodage spéculatif. On peut le changer par `"video":0` ou `--attention-backend FLASH_ATTN` ; il n'y a pas de variable d'environnement.
- **Prédiction de la référence de Gemma, avant la séance** : 2 461 clients/h (de 2 277 à 3 024), à jouer à 33, 41 et 49 clients par minute. Cela fait 6,6 % de la limite physique (37 451). Le balayage proposé :
  - `--max-num-seqs` ∈ {16, 32, 64} : aucun effet prédit ;
  - `--max-num-batched-tokens` ∈ {2 048, 4 096, 8 192} : ±5 % au plus [H].
- **Escalier de Gemma** :
  1. gabarit ×1,60 ;
  2. moteur ×1,04 [H] ;
  3. hôte ×1,47 ;
  4. FP8 ×1,47 ;
  5. MTP ×1,61 (acceptation supposée) ;
  6. kernel ×1,05.
  - Cumul : 19 732 clients/h, 53 % de la limite.
- **Code** : `MESURES_H100`, `k_pre_depuis_sante`, `k_dec_depuis_palier_zero`, `FORMES_H100`, `reglage_h100`, `debit_h100`, `fourchette_h100` ; contrainte mémoire du lot (`memoire_lot`), `lot_max`, `t_appel_fixe_s`. Tests : 46 (classe K).
- **Proposition pour le protocole et pour `pod/servir-gemma.sh`** (que l'orchestrateur tient) : décider si la vidéo reste permise. Si non, ajouter `"video":0`, ce qui donne FLASH_ATTN ; c'est une marche de réglage, à mesurer comme telle, et pas un changement silencieux de la référence.


### Version 6 (09/11/2026) : le modèle recalé sur le repérage de Gemma

Branche `claude/e3-recalage-gemma`, partie de master. 0 $. Détail dans `banc/kernel-plan.md`, section 2.6.
- **Le journal de l'escalier n'est pas perdu.** La copie de 09:08 contient les fenêtres complètes de 33 et 41/min (1 095 et 1 143 tours) ; `lire_escalier()` le relit.
- **L'erreur de la v5 (2 461 prévus, environ 1 790 en vrai)** :
  - −30 % viennent de la survie du cache entre deux tours : 71 % supposés à 33/min, ~0 % mesuré (99,6 % des tours suivants recalculés). vLLM réécrit ses blocs libres du plus ancien au plus récent ; à 33/min, 31,8 Go libres partent en 5,5 s, alors que l'écart médian entre deux tours est de 31,6 s ;
  - +10 % viennent de k_pre en charge (1,8 au lieu de 2,07) ;
  - −5 % viennent du facteur p95 (2,1 au lieu de 2,0).
  - La place n'est pas en cause : le cache n'est occupé qu'à 25 %.
- **Décision : modèle de rotation LRU** (`cache_lru`), plutôt qu'un simple facteur de recalcul ajusté. Raison : il explique la survie par l'écart (11 % sous 15 s, 0 % après 50 s, 0 perte au calme), et il prédit l'hôte et le FP8 sans nouveau paramètre.
- **Tolérance : 10 %** sur le tour moyen et le p95 au palier tenu, « instable » au palier qui dérive. Résultat à 33/min : 5,33 s et 11,2 s (5,36 et 11,55 mesurées) ; 41/min instable. Écart restant noté : tokens neufs +20 %.
- **Référence recalée : 1 789 clients/h (1 588 à 2 032)**. Paliers à jouer : 24 et 28/min (p95 prédit 8,8 et 9,6 s).
- **Marches** :
  - hôte (`--kv-offloading-size 400 --kv-offloading-backend native`) **×2,03** (×1,96 à ×2,09) ;
  - gabarit ×1,91 (×1,86 à ×1,96) ;
  - les deux ×2,79.
  - L'hôte est la plus forte, de peu. Il faut au moins 200 Gio (100 Gio : ×1,12).
  - Piège lu à la source : la mémoire du connecteur est un fichier de `/dev/shm`, à mesurer avant (repli : `VLLM_USE_SIMPLE_KV_OFFLOAD=1`).
- **Séance pour E2** : référence (24, 28), puis hôte (41, 53, 66), puis gabarit (41, 49, 60), puis les deux (66, 75, 90), avec `--max-num-batched-tokens 4096 --max-num-seqs 32`. Environ 3 h 25, 11,50 $ (plafond 13 $).
- **Code** : `RECALAGE_V6`, `FORMES_V6`, `reglage_v6`, `regime_v6`, `debit_v6`, `fourchette_v6`, `gain_v6`, `lire_escalier`. Tests : 52 (classe L).


### Version 7 (09/11/2026) : les marches suivantes de Gemma, préparées à sec

Branche `claude/e3-marches-suivantes`, partie de master pendant la séance des marches 1 à 4. 0 $. Détail dans `banc/kernel-plan.md`, section 2.7.
- **Base** : le cumul attendu (gabarit + hôte à 200 Gio, `--max-num-seqs 32`), 4 991 clients/h, 12 % de préremplissage. **Décision** : prédictions recalables sur la base mesurée (`predire_v7(..., clients_h_mesures=…)`, qui recale k_pre). Raison : le seul paramètre que la séance en cours ne fixe pas, c'est l'efficacité réelle du préremplissage.
- **Moteur, `"video":0`** :
  - mode texte seul, FLASH_ATTN en FA4 ;
  - la limite de 2 496 tokens par lot disparaît (budget de l'encodeur nul) ;
  - ×1,05 [H], mesuré au banc de santé, puisqu'il est sous le bruit d'un palier.
- **Cache FP8** :
  - FA3 pour les couches glissantes (requête quantifiée), FA4 SM90 à pages de 64 pour les pleines ;
  - échelles à 1,0, puisque le point de contrôle n'en porte pas ;
  - `attention_k_eq_v` ne réduit rien dans vLLM ;
  - **×1,60**.
  - Repli : `--kv-cache-dtype-skip-layers` sur les 10 couches pleines (−45 % d'octets au lieu de −50 %).
  - Astérisque : rejeu forcé contre la base, puis rejeu au calme sur 90 tâches.
- **MTP** : `--speculative-config '{"method":"mtp","model":"google/gemma-4-31B-it-assistant","revision":"627c5ec…","num_speculative_tokens":3}'`.
  - Acceptation supposée [H] : 2,5 tokens par pas. Elle n'est pas estimable sur le Mac (il faudrait les états cachés de la cible).
  - **×1,78 après le FP8** (×1,40 à ×1,93).
  - Sans FP8, la rotation des 200 Gio du CPU fait perdre 59 % des caches.
  - Graphes complets seulement hors du composite, d'où le moteur avant.
- **Ordre retenu : moteur, FP8, MTP.** De 4 991 à 14 930 clients/h (×2,99), 40 % de la limite physique.
- **Séance pour E2** : base (79/min, 200 conversations enregistrées) ; moteur (santé, 83/min) ; FP8 (119, 133, 154/min) ; MTP (212, 236, 274/min). Environ 4 h 30 et 18 $ (plafond 21 $).
  - Prérequis hors de mes droits : enregistrer les conversations avec leurs tokens, écrire l'outil de rejeu forcé, vérifier la capacité des robots à 250 conversations par minute.
- **Code** : `BASES_V7`, `MARCHES_V7`, `predire_v7`, `k_pre_pour`, `paliers_v7`. Tests : 56 (classe M).


### Version 8 (09/11/2026) : l'outil de rejeu forcé

Branche `claude/e3-rejeu-force`, partie de master. 0 $. Détail dans `banc/kernel-plan.md`, section 5.
- **`outils/rejeu_force.py`** :
  - `rejouer` : sur la machine, moteur hors ligne `vllm.LLM`, `enable_trace_replay`, `VLLM_USE_V2_MODEL_RUNNER=1`, `trace_decode_token_ids`, 20 log-probabilités, borne des découpes à 1 ;
  - `juger` : partout, bibliothèque standard.
  - Configurations nommées : `base`, `base-decoupe`, `fp8`, `moteur`.
- **Décision : moteur hors ligne plutôt que l'API HTTP.** Raison : l'API n'expose pas `trace_decode_token_ids` (lu à la source). Conséquence : le service HTTP est arrêté pendant le rejeu.
- **Décision : `num_splits` borné à 1 en graphes complets, sans `VLLM_BATCH_INVARIANT`.** Raison : vLLM n'a pas d'option qui le fixe partout ; le mode d'invariance au lot annulerait le bruit « lot de 1 contre 32 » que le protocole exige.
- **Règle** : seuil = le plus grand des trois bruits de la base. Équivalent si le 95e centile de R ≤ 1,5 sur les cinq statistiques ; écart si le 5e centile dépasse 1,5 sur au moins une ; indécis sinon. Désaccords francs et extrêmes listés.
- **Format d'entrée** convenu avec E2 dans `format-rejeu.md` (notes partagées d'E2) : `"return_token_ids": true` dans les requêtes de l'agent, JSONL avec un en-tête puis une ligne par appel.
- **Tests à sec** : 11, sur un faux moteur. Ils couvrent :
  - le bruit accepté ;
  - un écart de 2 à 5 fois le bruit rejeté ;
  - le cas intermédiaire jamais rejeté à tort ;
  - les fichiers mal formés refusés ;
  - les traces perdues comptées à part.
- **Non vérifié** : le chemin réel de vLLM (pas de vLLM sur le Mac). Il faudra un essai de 2 conversations sur la machine avant le rejeu complet (environ 25 min de carte pour les cinq rejeux).

### Version 9 (09/11/2026 au soir) : le modèle recalé sur les marches 1 à 4

Branche `claude/e3-recalage-marches`, partie de master. 0 $. Détail dans `banc/kernel-plan.md`, section 2.8 ; code dans `outils/modele_capacite.py` (`debit_v9`, `predire_v9`, `lire_marches`) ; 7 tests de plus (classe N, 63 en tout).
- **Écart de l'hôte (×1,72 contre ×2,03)** : la rotation du cache de l'hôte à 200 Gio (−15 % pour la taille, −16 % pour les pertes et les succès partiels) ; le connecteur simple ne coûte que ~7 % (1,5 ms par pas, 0,1 s par rechargement) ; le PCIe n'est pas en cause (6 Go/s dans chaque sens à 66/min).
- **Écart du gabarit (au moins ×2,17 contre ×1,91)** : lire le cache coûte moitié moins que supposé (k_att 0,8 au lieu de 1,6, calé sur 7 paliers à 2,4 %), et l'historique d'un tour suivant fait 800 tokens, pas 1 066.
- **Décision : on recale la forme et trois coefficients (k_pre, k_dec, k_att) ensemble, plus la survie sur la carte et sur l'hôte**, au lieu du seul k_pre de la v7. Raison : k_pre seul retrouvait la référence mais ratait la pente du gabarit de 14 % à 60/min.
- **Décision : les nouveaux champs du réglage gardent leurs valeurs par défaut** (fenêtre, double compte du rechargement, rotation, part utile de l'hôte). Raison : les versions 2 à 8 rendent leurs chiffres écrits, et les 56 tests d'avant passent.
- **Prédictions des marches 5 à 7** (cumulées, gabarit + hôte 200 Gio, connecteur simple) :
  - base 6 041 clients/h (4 803 à 6 737), soit 101/min ; débits 86, 96, 111 (E2 a prévu 79, sûr mais trop bas pour trouver la limite) ;
  - moteur 6 346 ;
  - FP8 9 089 ;
  - MTP 13 731, au plafond de 32 séquences (15 427 avec 64).
- **Connecteur natif** : pas une marche (+9 % [H], dans la fourchette du modèle). `/dev/shm` est attribué automatiquement par Vast, au prorata du GPU ; essayer `--shm-size` dans les options Docker et le vérifier au démarrage, sans en dépendre.
- **Proposé à l'orchestrateur, hors de mes droits** : `HOTE_GIO=400` si la mémoire du conteneur le permet (+8 % sur la base, comparable à la marche 4).

### Version 10 (10/11/2026) : compresser le cache au-delà du FP8

Branche `claude/e3-compression-kv`, partie de master. 0 $. Détail dans `banc/kernel-plan.md`, section 2.9. Code : `COMPRESSIONS_V10` et `gain_v10` dans `outils/modele_capacite.py`, 5 tests de plus (classe O, 68 en tout) ; configurations `int4` et `nvfp4` de `outils/rejeu_force.py` (vérifiées par ses 11 tests).
- **Lu dans vLLM 0.32.0** :
  - `int4_per_token_head` (Hadamard, TRITON_ATTN, graphes CUDA toujours) et `nvfp4` (FlashInfer, chemin FA2 sur SM90, sans graphes complets pour les lots de plusieurs tokens) servent Gemma sans code ;
  - TurboQuant force FA2 partout, qui ne sait pas les têtes de 512 ;
  - K et V des couches `k_eq_v` ne sont pas égaux une fois rangés (K = RoPE(γ_k ⊙ V), RoPE sur 25 % des dimensions) : le stockage unique est exact, mais il demande un kernel.
- **Recherche** : par un sous-agent, aux sources primaires, recoupée avec la source de vLLM.
- **Décision : on classe sur 18 901 clients/h (plafond de lot levé), pas sur 15 270.** Raison : le plafond de 32 séquences limite tout après le MTP, et le lever ne coûte qu'un argument (×1,24).
- **Décision : l'enveloppe kernel va à la marche 10** (INT4 sur les glissantes, FP8 sur les pleines, ×1,18), pas au kernel K = V (×1,04). Raison : quatre fois le gain pour moins de travail, et un risque plus faible sur les couches qui relisent le règlement.
- **Écartés par la preuve** : l'éviction de tokens (SCBench, AgentKV sur τ²-retail, « Pitfalls » sur les consignes), le partage entre couches et la compression apprise (entraînement), TurboQuant (plus lent que le FP8 sur H100 selon vLLM, sans fenêtre glissante).
- **Correction de la v9** : vLLM égalise les pages en doublant le bloc des couches pleines, sans remplissage. L'hôte de 200 Gio tient environ 238 000 tokens, pas 218 000 ; la conclusion ne change pas.
- **Correction du modèle** : l'itération du lot est amortie après 500 pas (une oscillation près de la saturation passait pour une instabilité) ; les versions écrites ne changent pas, les 63 tests d'avant passent.
- **Signalé à l'orchestrateur** : la mise en garde du blog FP8 de vLLM sur le préremplissage, pour les têtes de 256 sous 7 000 tokens, touche la marche FP8 de la séance suivante (×1,31 au lieu de ×1,34 si +8 %). Ne pas sauter les couches glissantes.

### Version 11 (10/11/2026) : recalage sur les marches 5 à 7, plafond relevé, accord du MTP

Branche `claude/e3-plafond-mtp`, partie de master. 0 $. Détail dans `banc/kernel-plan.md`, section 2.10. Code : `regime_v11`, `debit_v11`, `fourchette_v11`, `paliers_v11` (classe P, 73 tests) ; `rejeu_force.py` : `resoudre_config`, `vers-rejeu`, `marges` (classe D, 14 tests).
- **Mesuré contre prédit** : base 5 945 contre 6 549 (la v9 à 400 Gio), soit −9 %. Le modèle retrouve 86 et 96/min ; l'écart à 111/min est la file d'attente du lot.
- **Décision : on modélise l'attente d'une place dans le lot** (0,85 s × u^7,3 / (1 − u), calée sur 96 et 111/min). Raison : la file part bien avant le plafond, et c'est elle qui a fait rejeter le FP8 et le MTP.
- **Décision : le FP8 garde le temps de lecture du BF16** (k_att × 2). Raison : 35,8 ms par token à 30,9 séquences, la loi du BF16 à 2 % près, sur un seul palier (fourchette k_att × 1,5 à × 2,2).
- **Décision : le MTP est calé sur la mesure** (3,47 tokens par pas, pas à 1,9 fois un pas simple, fourchette 1,8 à 2,0).
- **Prédictions, plafond 64, en visant bas** :

  | Marche | Limite prédite (clients/h) | Débits à jouer (/min) |
  |---|---|---|
  | base | 6 545 | 92, 100, 110 |
  | moteur | 6 545 à 6 942 | 95, 104, 114 |
  | FP8 | 6 738 | 93, 101, 115 |
  | MTP | 13 316 | 185, 200, 222 |

  Aller à 128 séquences ne rapporte que 3,5 % ; à 256, les graphes CUDA ne couvrent plus les pas.
- **MTP** : la vérification gloutonne de vLLM est exacte (argmax, méthode `standard`), et la tête ne fait que lire le cache. Les 66,5 % viennent des arrondis : le FP8 seul fait 64,2 % contre le BF16. La preuve : `vers-rejeu`, puis `rejouer --config fp8`, puis `marges`.
- **Moteur** : la panne vient d'un graphe AOT périmé, rechargé depuis le cache de compilation (même empreinte que celle de la base), pas de Gemma. Le FP8 et le MTP ont tourné avec `"video":0`. Marche de remplacement abandonnée ; rejouer avec le cache vidé.
- **Réparé** : le rejeu forcé accepte `outils/rejeu/<nom>.json` absent (nom pris dans CONFIGS).
- **Séance suivante** : environ 5 h 10, environ 19 $ (plafond 22 $).

### Version 12 (10/11/2026) : l'agent qui travaille moins, les poids en 4 bits

Branche `claude/e3-agent-poids4`, partie de master. 0 $. Détail et spécification pour E1 dans `banc/kernel-plan.md`, section 2.11. Code : `forme_agent_v12`, `debit_v12`, `gain_v12` (classe Q, 78 tests) ; configuration `qat-w4a16` dans `outils/rejeu_force.py`.
- **Mesuré** :
  - 7,25 appels par conversation, dont 3,79 appels d'outil ;
  - 16 messages sur 776 portent plusieurs outils ;
  - seul `consulter_client` après `verifier_identite` ne dépend pas du résultat précédent ;
  - 367 tokens de résultats d'outils par conversation (`lister_operations` 38 %, `consulter_client` 34 %).
- **Prédit après le FP8 et le MTP, plafond 64** :
  - parallèle ×1,05 ;
  - réponses raccourcies ×1,11 ;
  - le code décide ×1,17 ;
  - **les deux derniers ensemble ×1,30**.
- **Décision : on classe l'agent en premier.** Raison : c'est le plus gros gain, sans carte pour le préparer, et il raccourcit le tour de 27 %. Il passe avec astérisque, au contrôle de qualité de la marche 4.
- **Poids en 4 bits** :
  - le QAT W4A16 de Google (révision `52f3f65`) perd ×0,80 après le MTP, parce que le préremplissage passe en BF16 ;
  - le W4A8 FP8 (CUTLASS, groupes de 128) ferait ×1,10 [H], mais aucun point de contrôle n'est publié.
  - Décision : on n'en loue aucun avant d'avoir fabriqué et rejoué un W4A8.
- **Révisé** : l'INT4 du cache de la v10 passe de ×1,16 à ×1,00–×1,19. Raison : la marche FP8 n'a pas fait gagner de temps.
- **Correction du modèle** : le nombre d'appels n'est plus arrondi dans le préremplissage (`appels_fractionnaires`, pour la v12 seulement ; les versions écrites ne changent pas).

### Version 13 (10/11/2026) : recalage sur la séance « plafond 64 »

Branche `claude/e3-v13`, partie de master. 0 $. Détail dans `banc/kernel-plan.md`, section 2.12. Code : `RECALAGE_V13`, `FP8_V13`, `MTP_V13`, `debit_v13`, `fourchette_v13`, et l'option `pas_empirique` du réglage (classe R, 82 tests).
- **FP8 −13 %, expliqué** :
  - blocs de 64 et granularité du cache du préfixe à 128 tokens : 236 tokens préremplis par appel contre 186, soit −7 % ;
  - mélange FA3/FA4 : 1,1 fois le temps du BF16 pour deux fois moins d'octets ;
  - préremplissage × 1,05.

  Le modèle donne 5 571, mesuré 5 615.
- **Décision : recaler k_dec, k_att et k_pre ensemble sur les paliers à 64** (1,5 ; 1,1 ; 2,55). Raison : les lots y montent à 29 et contraignent la pente que la v9 laissait libre. Moteur prédit 6 454, mesuré 6 455.
- **Décision : le pas du MTP devient empirique**, (15,5 ms + 0,86 ms × lot) / (1 − préremplissage), avec 121 tokens recalculés en plus par appel. Raison : le pas mesuré croît de 2,5 ms par séquence, ce que la formule de mémoire ne rend pas. Le modèle rend la saturation de 185/min.
- **Prédit (moteur, 64, sans FP8)** :

  | Marche | Limite (clients/h) | Gain | Débits à jouer (/min) |
  |---|---|---|---|
  | MTP | 9 674 | ×1,50 | 130, 145, 160 |
  | agent allégé | 9 737 | ×1,51 | 135, 150, 165 |
  | les deux | 12 706 | ×1,97 | 175, 190, 210 |
- **Séance suivante** : moteur (contrôle et accords), MTP avec rejeu forcé jugé par `marges`, agent allégé au calme et en charge, puis les deux. Environ 5 h, environ 20 $ (plafond 23 $).
- **À chercher** : la cause des 121 tokens recalculés par le MTP. Sans eux, le MTP ferait 12 504 au lieu de 9 674 (×1,29).

### Version 14 (10/11/2026) : MTP et agent allégé mesurés, ce qui reste, le plan de fin

Branche `claude/e3-v14`, partie de master. 0 $. Détail dans `banc/kernel-plan.md`, section 2.13. Code : `MTP_V14`, `forme_allegee_v14`, `debit_v14` (classe S) ; `marges` juge contre le bras de référence (classe E) ; 100 tests.
- **Désaccords francs du MTP** : 7 pour le MTP contre 6 pour le moteur servi, sous le même rejeu. Les trois « francs » à 1,0 nat exactement venaient d'un arrondi de flottant (pas de 1/8 de nat en BF16). Le seul fait changé est un identifiant que le MTP écrit juste et que la référence fausse.
- **Décision : la règle d'acceptation juge le candidat contre le bras de référence** (francs ≤ francs de la référence + 2 √(francs + 1)). Raison : la référence servie s'écarte elle-même du rejeu hors ligne. Verdict sur les fichiers : « comme la référence ».
- **Agent allégé** : 1,57 appel par tour au lieu de 2,07, mais 62,7 tokens générés par appel au lieu de 51,2, donc autant de décodage. Seul, il bute sur le décodage vers 800 tokens/s ; le cache à 96 % est la conséquence du débordement. Avec le MTP, il passe.
- **Recalage** : pas du MTP en BF16 (15 ms + 0,80 ms par séquence) et 75 tokens recalculés en plus. Le modèle rend les 5 paliers validés à 4 % près ; cumul 12 280, mesuré 11 667.
- **Ce qui reste** : 29 % de la limite physique (39 852).

  | Levier | Gain |
  |---|---|
  | cause du recalcul du MTP | ×1,14 |
  | FP8 réparé (kernel de l'enveloppe) | ×1,10 |
  | préremplissage | ×1,11 |
  | tout ensemble | ×1,45 |

  Écartés : INT4 du cache, NVFP4, FP8 de vLLM, kernel de préfixe partagé.
- **Plan de fin** :
  - repérage avant gel (qualité du MTP au calme, bras témoin, W3 avec l'agent allégé, robots) ;
  - liste de ce qui se fige ;
  - campagne officielle sur deux machines (référence 24, 26, 28/min ; finale 170, 185, 195/min ; tâches de test ; graine officielle), environ 5 h et 35 $ (plafond 45 $).

### Version 15 (10/11/2026) : protocole v7 proposé, cause des tokens recalculés par le MTP, voie du kernel

Branche `claude/e3-v15`, partie de master. 0 $. Droit d'écrire `banc/PROTOCOLE.md`, donné pour cette fois par l'orchestrateur.
- **Protocole v7** (`banc/PROTOCOLE.md`), proposé au gel. Il intègre :
  - l'escalier mesuré, marches retenues et écartées ;
  - le rejeu contre le bras de référence ;
  - le rejeu d'un palier gêné par l'instrument ;
  - les robots répartis ;
  - les réglages persistants ;
  - le cache de compilation vidé ;
  - la file inférieure au lot comme condition de palier ;
  - les débits qui visent bas.

  Ce qui se fige est au § 16 : image, révisions, gabarit, empreintes, service final, seuils, campagne. Restent quatre cases **[À TRANCHER]**, à trancher au repérage d'avant gel (§ 16.4).
- **Cause des tokens recalculés par le MTP** : vLLM jette le dernier bloc trouvé pour les brouillons « à la EAGLE » (`use_eagle`, `_contiguous_blocks_for_hit`). La tête MTP de Gemma n'en a pas besoin.
- **Décision : proposer `disable_eagle_block_drop` comme marche de réglage, à trancher avant le gel.** Raison : prédit ×1,12, sans kernel ; le risque se limite à l'acceptation, que l'on mesure.
- **Voie du kernel** : le noyau FA4 SM90 FP8 à pages de 32 pour les têtes de 512.
  - Gain prédit : ×1,11 à ×1,13 sur la configuration finale.
  - Plan K0 à K4, environ 19 $, tout sur H100.
  - Point d'arrêt n°1 : si Triton en FP8 suit FA4 à 10 % près, la granularité se règle sans kernel.
- **Décision : l'enveloppe kernel va au FP8 réparé**, pas au kernel de préfixe partagé ni au kernel K = V. Raison : c'est le seul kernel dont le gain reste sur la configuration finale.

### Version 16 (10/11/2026) : la relecture de Fable sur le protocole v7, intégrée

Branche `claude/e3-v16`, partie de master. 0 $. Droit d'écrire `banc/PROTOCOLE.md`, maintenu pour cette tâche.
- **`banc/PROTOCOLE.md`** (v7 révisée) :
  - grille officielle à cinq débits (0,80 à 1,20 L) et règle d'arrêt, écrites avant la graine ;
  - mémoire du conteneur ≥ 500 Gio, hôte à 400 Gio et connecteur simple toujours ;
  - machines décalées, et capacité des robots sur la somme ;
  - le MTP seul et 4 passages au calme au repérage d'avant gel ;
  - D1 et D2 réglées par des règles écrites (agent allégé non par défaut, trois conditions) ;
  - règle du rejeu figée avec sa puissance ;
  - « W3 dans le bruit » défini, et aucune décision de qualité par API ;
  - phrase finale réduite ;
  - table de toutes les prédictions ;
  - exigences de code pour E2 (§ 16.6).
- **`banc/RELECTURE-FABLE.md`**, section 13 : sur 22 objections, 20 retenues, 2 adaptées (B1, I11), aucune rejetée.
- **Décision : une grille symétrique de ±20 % autour de la limite du repérage, au lieu de 3 bas + 2 hauts + 1 repli.** Raison : même nombre de paliers au plus, une seule formule, et une couverture qui inclut l'écart entre machines et le passage au test.
- **Décision : la règle du MTP reste telle qu'écrite le 10/11, mais sur 1 600 appels.** Raison : sa puissance devient connue (un doublement passe dans 6 % des cas) et la règle n'est pas recalée après coup.
- **Repérage d'avant gel** : environ 4 h et 12 $, dans l'ordre robots, MTP seul, block drop, agent allégé et W3, calme × 4, témoin.
- **Budget, pour Amir** : environ 138 $ prévus sans le kernel, environ 163 $ avec ; environ 210 $ si tout va au plafond.

### Version 17 (10/11/2026) : les débits du repérage d'avant gel et de la campagne

Branche `claude/e3-v17`, partie de master. 0 $. `banc/kernel-plan.md` section 2.15, protocole § 16.4 bis.
- **Prédit** (v14, ancré × 0,950 sur le cumul du 10/11) :
  - MTP seul 10 243 ;
  - avec `disable_eagle_block_drop` 11 833 ;
  - agent allégé + MTP + option 13 077 ;
  - référence 1 657.
- **Grilles** (0,80 à 1,20 L ; d2 d'abord, montée jusqu'au premier rejet, sinon d1) :

  | Marche | Débits (/min) |
  |---|---|
  | MTP seul | 137, 154, 171, 188, 205 |
  | avec l'option | 158, 177, 197, 217, 237 |
  | allégé + MTP | 156, 175, 194, 214, 233 |
  | allégé + MTP + option | 174, 196, 218, 240, 262 |
  | référence | 22, 25, 28, 30, 33 |
- **Décision : une seule ancre (× 0,950) pour toutes les lignes.** Raison : c'est la seule marche voisine mesurée à sa limite ; le MTP seul n'a jamais atteint la sienne.
- **Signalé à E2** :
  - arrêt au premier palier rejeté ;
  - robots à 1,3 × 262/min ;
  - la décision 2 (a) doit comparer à service égal si l'option est gardée.

### Version 18 (10/11/2026) : la voie du kernel « FP8 réparé », préparée à sec

Branche `claude/e3-kernel-fp8`, partie de master. 0 $. Détail dans `banc/kernel-plan.md`, section 2.16.
- **Code** :
  - `kernel/fa4_fp8_pages/` : le correctif du noyau FA4 SM90 FP8 (deux TMA d'une page de 32 par tuile de 64), le greffon vLLM (inactif sans `AGENT_FA4_FP8_PAGE`), le banc de l'attention et de comparaison au bit près, et les règles de décision ;
  - `outils/rejeu_force.py` : configurations `fp8-pages32` et `fp8-triton`, avec `env_requis` ;
  - `outils/test_kernel_fp8.py` : 12 tests sur le Mac ;
  - `pod/kernel-fp8-h100.sh` et sa page de dépense.
- **Source** : la source du noyau a été récupérée au commit épinglé par vLLM 0.32.0 (`9cd61de`). Le correctif s'y applique et compile.
- **Décision : une copie corrigée des noyaux, chargée par un greffon sous une variable**, et non une modification des fichiers installés. Raison : le service par défaut reste intact, et le K0 refuse toute version différente.
- **Décision : deux copies TMA par tuile**, plutôt qu'un chargement sans TMA. Raison : le consommateur et l'ordre de réduction ne changent pas, d'où un test au bit près contre l'original.
- **Prédiction revue : ×1,08** (×1,04 à ×1,11). La v15 disait ×1,11 à ×1,13 en supposant le préremplissage neutre.
- **Seuil écrit d'avance : plus de 5 %**, sinon le FP8 reste écarté.
- **Point d'arrêt n°1** : Triton FP8 à 10 % de FA4 au décodage et au préremplissage, et la voie Triton remplace le noyau.
- **Trouvé par les tests** : une erreur de `sitecustomize` est avalée par Python ; le greffon arrête désormais le processus.
- **Non vérifié** : le noyau lui-même. CuTe DSL ne compile que pour SM90, et la L4 ne sert pas. C'est le K2 sur H100.

### Version 19 (10/11/2026) : le repérage d'avant gel dans le protocole, et ce qui bloque encore le gel

Branche `claude/e3-gel`, partie de master. 0 $. `mesures/reperage-gel-h100-10-11.md` (nouveau) ; `banc/PROTOCOLE.md` (§ 1, 6, 7.5, 10, 14, 16).
- **Décisions inscrites** : D1 retenue (`disable_eagle_block_drop`) ; D2 non retenue. Configuration finale exacte au § 16.2 : MTP, 3 tokens, bloc final gardé, sans agent allégé. Plus aucune case [À TRANCHER].
- **Grilles du gel** : finale 147, 165, 184, 202, 220/min (L = 11 021) ; référence 22, 25, 28, 30, 33/min.
- **§ 14** :

  | Marche | Prédit (v17) | Mesuré |
  |---|---|---|
  | MTP seul | 10 243 | 9 240 |
  | option | 11 833 | 11 021 |
  | agent allégé + option | 13 077 | au moins 11 760 |
- **Trouvé à la relecture des données** :
  1. Le chiffre ne regardait que le tour p95. Le premier token p99 franchit 2 s plus tôt (180,0 contre 183,7/min), donc la finale vaut 10 798 avec la règle corrigée du § 6.
  2. D2 comparait une borne basse à une interpolation. À méthode égale, l'agent allégé gagne ×1,11 à ×1,16. La règle dit quand même non, parce que sa qualité sur 4 passages n'est pas mesurée.
  3. « Carte saine » rejetait la baisse de fréquence normale sous le plafond de puissance : règle corrigée au § 7.5.
- **Décision : corriger la règle du chiffre maintenant, avant le gel.** Raison : sans cela, le chiffre officiel pourrait être un débit où la condition du premier token ne tient pas, et comparer deux limites dépendrait de la méthode.
- **Ce qui bloque encore le gel** : le code des ajouts du § 16.6 (6) chez E2, et une décision de l'orchestrateur, geler sans l'agent allégé ou mesurer d'abord sa qualité (environ 45 min de carte).

**Reste à faire** : mettre à jour la carte et la reprise (l'orchestrateur), et l'oral d'Amir. La relecture de Fable est intégrée (version 3).

### Version 20 (10/11/2026) : « robots à l'heure » révisé avant le gel, sur les journaux

Branche `claude/e3-robots-heure`, partie de master. 0 $. `banc/PROTOCOLE.md` (en-tête, § 4, § 7.10, § 16.6) ; `mesures/reperage-gel-h100-10-11.md` (§ 8, nouveau).
- **Mesuré** sur 43 paliers chargés (49 180 premiers tours) : 11 premiers tours en retard, au plus 2 par palier (0,26 % au plus), de 14,9 s au plus. Effet sur le débit offert : 0,009 % au plus.
- **Origine** : le robot (premier message de 3,2 à 58,7 s, plus long que la pause de réflexion). Le générateur du Mac a pris au plus 0,08 s. Seul le premier tour peut être en retard.
- **Règle d'avant** : 9 paliers sur 43 gênés, dont le palier validé de la finale (177/min) et le gabarit du 09/11.
- **Décision : palier gêné si plus de 1 % des premiers tours sont en retard, ou si un retard dépasse 20 s, ou si la somme des retards dépasse 1 % du temps des conversations.** Raisons :
  - un retard décale le travail sans le retirer, donc la somme des retards borne ce qui sort de la fenêtre ;
  - 20 s, c'est la patience moins le seuil du tour ;
  - avec cette règle, aucun palier mesuré n'est gêné.
- **Pour E2** : `SEUILS["robot_retard_part_max"] = 0.01`, `SEUILS["robot_retard_max_s"] = 20.0`, `SEUILS["robot_retard_effet_max"] = 0.01` (§ 16.6).
- **Hors de la règle** : la réponse du robot aux tours suivants a parfois duré plusieurs minutes (656 s au plus). Elle ne change pas le débit d'arrivée, mais elle peut faire couper une conversation au vidage.

### Version 21 (10/11/2026) : le plan de l'optimisation « impossible à battre »

Branche `claude/e3-plan-optimisation`, partie de master. 0 $. `banc/plan-optimisation.md` (nouveau).
- **Mesure sans robots** : les 200 conversations enregistrées, rejouées en tokens (`/v1/completions`, longueur de sortie imposée, `ignore_eos`), sur le calendrier de Poisson des robots, avec un sel de 5 chiffres par client après le préfixe commun (5 578 tokens).
  - **Décision : pas de `trace_decode_token_ids`.** Raison : vLLM 0.32 le refuse avec le décodage spéculatif, et l'API HTTP ne l'expose pas.
  - Écart prédit avec les robots : 2 % au plus. Critère de recalage : 3 % au plus sur les 4 limites déjà mesurées, et le même classement.
  - Raison de croire au rejeu : la forme du travail sous les robots varie de moins de 1 % sur 29 paliers ; le même palier, rejoué dans deux séances, diffère de moins de 0,5 %.
- **Bilan d'un pas à 177/min** : 47,1 ms mesurés, contre 21,8 ms à 100 % de la carte, et environ 26 ms atteignables (22 ms avec un kernel de préfixe partagé).
  - **Trouvé à l'enregistrement** : 17,5 tokens par appel sont des tokens que l'agent venait de générer, rendus autrement par le gabarit, donc recalculés.
  - **Trouvé à la source** : vLLM 0.32 a retiré l'attention en cascade. Le préfixe partagé fait 52 % des octets de cache lus par séquence : le kernel de préfixe partagé est à rouvrir si le profileur le confirme.
- **Recherche** en trois étages (banc des pas, palier rejoué, robots), optimisation bayésienne avec le modèle de capacité en a priori. Règle d'arrêt : moins de 3 % de gain maximal encore ouvert dans le bilan.
- **Coût** : environ 57 $ (23 h de carte, 7 $ de robots), dans les 67 $ restants. Hors budget : préfixe partagé, poids en 4 bits, autre moteur, de 30 à 45 $ de plus.
- **Prédiction écrite avant** : de 13 000 à 16 000 clients/h au bout du plan.

### Version 22 (10/11/2026) : recherche conjointe, cible chiffrée et part irréductible

Même branche. 0 $. `banc/plan-optimisation.md` (§ 0, § 2.3, § 2.4 nouveau, § 3.2, § 4).
- **Précision d'Amir** : plus de marches ; la meilleure combinaison directement, au plus près de la limite (« 99 % »).
- **99 % est impossible** : la mémoire de la H100 ne se lit qu'à 93 % au mieux (STREAM, NVIDIA). Le plafond physique de notre forme, avec les meilleurs noyaux et un recouvrement parfait, est de 50 248 clients/h, soit 90 % de P′.
- **Publié** :
  - service complet : 50 à 72 % de l'optimum (NanoFlow, OSDI 2025) ;
  - décodage : 78 % de la bande passante (mégakernel de Hazy Research), contre 50 % au plus pour vLLM et SGLang ;
  - FlashAttention-3 : 75 % du calcul.
  Avec ces rendements partout, notre forme vaudrait 33 830 clients/h (85 % de P). Nous sommes à 57 % de la bande passante sur la partie décodage du pas, 37 % sur le pas entier.
- **Cible** : 16 000 clients/h dans le budget (40 % de P) ; environ 31 000 au-delà, avec des noyaux qui n'existent pas encore pour Gemma 4.
- **Décision : une recherche conjointe**, optimisation bayésienne à plusieurs fidélités (banc des pas, palier rejoué, robots), le FP8 réparé entrant comme un choix après ses contrôles de justesse. Raison : les leviers interagissent (tokens spéculatifs, lot, morceaux de préremplissage).
- **Part irréductible** : 93 % de la bande passante, 90 % du calcul, la règle du premier token (2 % aujourd'hui) et la qualité. Le tour à 10 s, le délai d'outil et la réflexion sont déjà dans P. Le recouvrement, le temps hors carte et le recalcul ne sont pas irréductibles.
- **Coût** : environ 54 $ (22 h de carte), dans les 67 $ restants.

### Version 23 (10/11/2026) : l'innovation spécialisée, mesurée sur notre trafic

Même branche. 0 $. `banc/plan-optimisation.md` (§ 0, § 6 nouveau). Mesures sur le Mac, sur les 200 conversations enregistrées, avec le tokenizer de Gemma 4.
- **Mesuré** :
  - le préfixe commun (5 578 tokens) fait 53,7 % des octets de cache lus au décodage ;
  - 51 % des 8-grammes générés sont déjà apparus dans une conversation précédente ;
  - suffixes seuls : 2,9 tokens par pas, contre 3,41 pour le MTP ; hybride suffixes et MTP : 4,5 à 4,9 (borne haute) ;
  - le squelette des appels d'outils fait 24 % des tokens générés ;
  - sorties de 51 tokens en moyenne ; W1 est le plus long (95e centile 131, 10,2 appels) ;
  - **vLLM préremplit 187 tokens par appel quand 141 suffiraient au token près** : environ 46 tokens recalculés aux frontières des blocs.
- **Classement, gain sur coût** :
  1. recalcul aux frontières des blocs (×1,12, sans perte, environ 2 $) ;
  2. ordonnanceur à échéance de 10 s (×1,02 à ×1,08, environ 1 $) ;
  3. plus de tokens devinés ;
  4. hybride suffixes et MTP (×1,04 à ×1,10) ;
  5. le reste plus bas (préfixe lu une fois ×1,07 à ×1,15 pour 13 $ ; W4A8 ×1,05 ; jump-forward ×1,01 à ×1,03).
- **Décision : distiller la tête MTP compte comme « sans perte »** (la vérification gloutonne reste exacte). Seule la distillation de l'agent change les réponses.
- **60 % de P** : aucune piste seule. Sans perte, on arrive à environ 42 % ; avec la famille « agent modifié », environ 51 %. Plus de 60 % demande en plus un préremplissage au niveau de FlashAttention-3 et la fin des 13 % que le modèle n'explique pas. Le premier poste est le préremplissage.

### Version 24 (10/11/2026) : les clients imprévisibles, et ce qu'ils retirent aux gains de prévisibilité

Branche `claude/e3-clients-imprevisibles`, partie de `claude/e3-plan-optimisation`. 0 $. `banc/plan-optimisation.md` (§ 7 nouveau). Corpus publics téléchargés avec l'accord d'Amir, dans `~/.cache/agent-sous-charge/corpus/` : ABCD, Taskmaster-1, MultiWOZ 2.1, et TWCS (Wells Fargo, Chase et Citi, par l'API de Hugging Face).
- **Mesuré, même méthode partout** (mots, 200 dialogues) :
  - notre agent : 60 % de 8-grammes déjà vus et 2,69 mots par pas ;
  - agents humains : 5 à 20 % et 1,21 à 1,45 ;
  - notre agent après les 20 % de messages client les plus inattendus : 1,86 mot par pas, encore au-dessus des humains.
- **Part réaliste** : aucune source ne la chiffre directement pour un assistant bancaire. **Proposition : 20 % des tours hors scénario** (10 à 30 %), à partir de 8 % de demandes non comprises au mieux (Glia), de 30 à 50 % de conversations non résolues par l'assistant (repères d'éditeurs) et du tiers resté aux humains chez Klarna.
- **Prédictions corrigées à 20 %** : b1 ×1,048 à ×1,095, contre ×1,056 à ×1,10 ; b3 ×1,016 à ×1,028, contre ×1,020 à ×1,034. Les gains résistent, parce que le décodage n'est plus le goulot.
- **Décision recommandée : une sensibilité mesurée, sans changer la population du gel.** Un prompt de robot « hors scénario », 200 conversations enregistrées en R1, le rejeu mêlé à 0, 20 et 30 %, et une phrase au § 15 du protocole. Environ 2 $. Raison : aucune donnée réelle pour caler la part, et l'option inverse rend le banc incomparable avec τ³-bench.

### Version 25 (10/11/2026) : R0, la part d'E3

Branche `claude/e3-r0`, partie de master (8ee6654). 0 $. Note : `banc/r0-e3.md`.
- **Modèle v15** : f1 mesuré par E1 (−32,5 tokens par appel avec le MTP) vaut ×1,085 sur la configuration finale, bloc gardé (E1 : ×1,07 sur le MTP qui lâche son bloc). `debit_v15` accepte les mesures du banc des pas.
- **Banc des pas** (`outils/banc_des_pas.py`) : pas de décodage selon le lot, tokens par pas, préremplissage à contexte réel, calage, puis limite prédite. À sec, il retrouve une carte simulée (pas à 0,1 % près, `k_pre` à 2 % près).
- **Kernel du préfixe lu une fois** (`kernel/cascade_prefixe/`) : deux appels à FA4 et la fusion de vLLM par la log-somme-exp, sur les 10 couches pleines, branchés par greffon. **Égalité exacte prouvée sur le Mac** contre l'attention causale habituelle (1e-12 près ; GQA, MTP, lot mêlé, pages partagées).
  - **Décision : couches pleines seules.** Raison : 85,7 % de leurs octets sont le préfixe, contre 33 % sur les glissantes, et il n'y a pas de fenêtre à gérer.
  - Limite : hors des graphes complets.
- **Recherche conjointe** (`outils/recherche_conjointe.py`) : 16 leviers, contraintes écrites, familles 1 et 2, f1 et ordonnanceur à échéance compris, hypercube latin, a priori du modèle, borne haute de confiance par heure de carte, règle d'arrêt.
- **Autres moteurs** :
  - **TensorRT-LLM écarté** : pas de cache du préfixe pour Gemma 4 ;
  - **SGLang** : il a le MTP de Gemma 4, mais n'est documenté ni sur H100 seule ni pour son cache avec la fenêtre glissante. À essayer seulement si R1 montre l'ordonnancement comme goulot.
- **Tests** : 87 + 5 + 9 + 11, verts.

### Version 26 (10/11/2026) : contre-vérification de Fable sur les données brutes

Branche `claude/e3-contre-fable`, partie de master (7af531b). 0 $. `banc/plan-optimisation.md` (§ 8), `outils/modele_capacite.py` (v16), `outils/recherche_conjointe.py`.
- **Confirmé** :
  - 0,29 s hors carte par appel en moyenne (histogrammes de vLLM sur 48 583 appels) ;
  - le genou de 197/min vient du cache et du lien de l'hôte (cache plein à 98 %, carte à 68 %, 1 722 tokens par appel depuis l'hôte, 23 à 37 Go/s demandés) ;
  - plancher du pas à 29,5 ms ;
  - écarter l'ordonnanceur à échéance ;
  - la cascade à ×1,04 tant que le lien borne ;
  - la place du cache au maximum (×1,07 à ×1,15).
- **Réfuté** :
  - le premier token p99 n'est pas fait du temps hors carte : la file du moteur fait 1,25 s au p99, et elle attend l'hôte ;
  - la tête MTP ne relit pas la tête de sortie de 2,8 Go : la sienne fait 1 024 de large (0,54 Go), soit 0,84 ms pour trois passes, et les centroïdes sont désactivés ;
  - le coût hors carte ÷ 2,5 vaut ×1,01 à ×1,03, pas ×1,10.
- **Nuancé** : 0,80 à 0,86 Go par séquence mesurés (pas 0,9), soit environ 48 séquences ; le lien à 25 Go/s vaut ×1,06 à ×1,14, pas ×1,43.
- **Trouvé** : le premier token p99 suit l'occupation du lien palier par palier (74 % : 2,12 s, rejeté ; 51 % : 1,27 s, validé).
- **Décision : modèle v16 avec le genou du lien.** Raison : sans lui, le modèle prédisait des gains dans un régime que la carte n'atteint pas. Il retrouve 10 838 à 11 052 (mesuré 10 798 à 11 021).
- **Décision : R1 mesure d'abord le lien, les octets par séquence et la place ; puis le FP8 de vLLM tel quel sous le MTP ; ensuite seulement les pistes du pas.** Recherche réduite à 8 paliers ; cible inchangée (13 000 à 16 000).
- Tests : 92 (modèle) + 12 (recherche) + 14, verts.

### Version 27 (11/11/2026) : le scénario « niveau DeepSeek »

Branche `claude/e3-niveau-deepseek`, partie de master (a8e04cc). 0 $. `banc/plan-optimisation.md` (§ 9).
- **A, Gemma 4 31B, mémoire attaquée de front** (simulateur de Fable recalé, et modèle v16) :
  - FP8 du cache avec la place : ×1,20 ;
  - lien à 25 Go/s : ×1,22 ;
  - 4 bits du cache : ×1,11 seulement, à cause de noyaux plus lents ;
  - toute la pile : **×1,44**, soit environ 16 000.
  - **Ensuite, c'est le tour p95 qui borne** : 4 appels en série en 10 s imposent environ 85 tokens/s par client, donc un lot de 12 à 15.
- **B, DeepSeek** : 1 850 tokens de sortie par seconde et par H800, contre 1 095 pour nous (59 %). Mais leurs utilisateurs reçoivent environ 20 tokens/s, les nôtres 72. Leur ×3 vient de MLA, du MoE, de la grappe et d'un service plus lent par utilisateur : rien de transposable à une H100 avec Gemma 31B sous nos règles, sauf le recouvrement.
- **C, autre modèle** : **Gemma 4 26B-A4B** (MoE à 3,8B actifs, cache 4 fois plus petit, τ2 68,2 contre 76,9), prédit ×1,8 à ×2,4 en coin de table. Ensuite gpt-oss-120b et Nemotron 3, avec plus de risque sur la qualité.
- **Limites physiques** : 39 852 (cache FP8), 57 999 (cache en 4 bits), environ 95 000 pour le 26B-A4B.
- **Cibles défendables** : 16 000 (31B), 19 000 (avec l'agent allégé), 20 000 à 26 000 à mesurer (26B-A4B). Tripler n'est pas défendable aujourd'hui.
- **Proposition** : un essai court du 26B-A4B, environ 4 $ (enregistrement, qualité au calme, 3 paliers rejoués).

### Version 28 (11/11/2026) : clients/h selon la règle de latence

Branche `claude/e3-latence`, partie de master (6e2171d). 0 $. `banc/plan-optimisation.md` (§ 10). Simulateur de Fable recalé, ramené au mesuré.
- **Finale** : 10 797 clients/h à 10 s et 2 s ; 10 864 à 30 s et 4 s (+0,6 %) ; 9 746 à 5 s (−10 %). Une falaise entre 190 et 200/min (tour p95 de 5,6 s à 53 s), celle de la mémoire et du lien.
- **FP8 du cache et place** : 12 974 à 10 s ; 14 204 à 20 ou 30 s et 4 s (+9,5 %) ; 9 637 à 5 s (−26 %).
- **Pile FP8 complète** : 15 588 à 10 s ; 17 039 à 30 s et 4 s (+9 %) ; 13 062 à 5 s (−16 %).
- **Décision : l'écart avec DeepSeek n'est pas dans la règle de latence.** Raison : relâcher de 10 à 30 s rapporte au plus 9 %, parce que la carte sature d'abord en mémoire, puis en préremplissage (59 % du temps de la carte à 250/min). Le levier, c'est la mémoire et le calcul par client (FP8, modèle à cache compressé et à peu de paramètres actifs).

### Version 29 (11/11/2026) : les prédictions de la séance « folie », écrites avant

Branche `claude/e3-predictions-folie`, partie de master (87ed048). 0 $. `banc/plan-optimisation.md` (§ 11), `outils/modele_capacite.py` (v17, le 26B-A4B), `banc/kernel-plan.md` (correction de Mistral).
- **P du 26B-A4B depuis son `config.json`** : 183 525 clients/h, cache FP8 permis (4,6 fois le 31B) ; 318 471 avec le MTP. Le coin de table du § 9 (95 000) le sous-estimait.
- **Trouvé** : la recherche du modèle s'arrêtait à 20 clients/s. Les « 72 000 » de Mistral étaient cette borne : sa vraie limite est **95 993**. Rien ne change pour Gemma.
- **Prédictions** :

  | Mesure | Prédit |
  |---|---|
  | Lien `nvbandwidth` | 52 Go/s |
  | Connecteur simple | 9 Go/s |
  | Connecteur natif | 28 Go/s |
  | 31B, place | 11 600 |
  | 31B, place + FP8 tel quel | 11 400, pas mieux |
  | MTP du 26B | 76 %, 3,30 tokens par pas |
  | **26B, MTP, BF16** | **44 000** (34 000 à 50 000) si le frontal suit ; 18 000 à 30 000 s'il sature |
  | 26B, MTP, FP8 | 40 800 |
  | 26B sans MTP | 20 500 (18 900 en FP8) |
  | Qualité au calme du 26B | 305/360 (295 à 320), contre 331 ; passer les −3 points : environ 20 % |
- **Pour E2** : `/metrics` relevé par fenêtre, pas par marche ; CPU par processus ; lignes « Deferred » et « KV fetch » ; forme du travail du 26B ; qualité appariée ; rejeu sans robots au-delà de 300/min (un palier à 800/min coûterait 7,40 $ de robots).

### Version 30 (11/11/2026) : la séance « folie » relue

Branche `claude/e3-folie`, partie de master (009810d). 0 $. `mesures/folie-h100-11-11.md` (nouveau), `banc/plan-optimisation.md` (§ 12), `outils/modele_capacite.py` (v18).
- **Prédit contre mesuré** :
  - lien 52 Go/s → **54,1** ;
  - MTP du 26B 76 % → **74,4 %** au calme, 71,3 % sous charge ;
  - qualité du 26B 305/360 → **297/360** (−9,4 points : il rate la règle des −3 points) ;
  - limite du 26B 44 000 si la carte bride → **17 779** : réfuté. Dans la branche « le frontal sature » (18 000 à 30 000), c'est confirmé, mais c'est **le cœur du moteur** qui sature (105 % de CPU), pas le serveur d'API (66 %).
- **Cause** : à 372/min, la carte ne calcule que 58,5 % du temps (le 31B : 94 à 96 %), son cache est rempli à 19 % et le lien sert 0,85 Go/s.
  - L'hôte de 150 Gio y ajoute du recalcul (la part servie par l'hôte tombe de 0,52 à 0,25, et les tokens préremplis montent de 52 %), sans borner.
  - Calage du simulateur : 9 ms + 0,9 ms par séquence + 30 µs par token prérempli ; il rend les trois paliers.
- **f1** : « comme la référence » au rejeu forcé (28 désaccords francs contre 31) ; environ 40 tokens recalculés de moins par appel. **Adopté.** Débit à mesurer.
- **nsys** en échec : `perf_event_open` interdit. Il faut la trace CUDA seule.
- **26B recalé** : hôte de 400 Gio et connecteur natif, 19 100 à 23 100 ; avec le FP8, 18 000 à 21 700 ; un moteur deux fois plus léger, 26 000 à 31 400.
- **Décision recommandée** : la prochaine séance joue d'abord la pile du 31B (place avec la marge du FP8, FP8 sous le MTP, f1, hôte de 400 Gio, prédit 12 974), puis nsys en trace CUDA, puis le 26B en deux instances sur la carte, en famille 2.

### Version 31 (11/11/2026) : le lien de l'hôte lu dans le code, et tout ce qui reste

Branche `claude/e3-lien-hote`, partie de master (a853bc2). 0 $. `banc/plan-optimisation.md` (§ 13), `kernel/offload_hote/` (nouveau : correctif et micro-banc), `outils/test_offload_hote.py`, `outils/modele_capacite.py` (v19).
- **Le simple ne plafonne ni par de petites copies, ni par du synchrone, ni par de la mémoire non épinglée.** Il fait un seul `cuMemcpyBatchAsync` vers de la mémoire épinglée. Les « 10 Go/s vus par une requête » viennent du temps de reprise : la fin d'une copie n'est vue qu'au pas suivant, sur un flux de basse priorité.
- **Folie 2 réfute le lien comme goulot du 31B.** À 220/min, il sert 13,3 Go/s en moyenne (25 % de 54) et seules 7,6 requêtes sur 105 attendent l'hôte, alors que le cache de la carte est plein à 84 %. Le genou v16 est réfuté comme mécanisme.
- **Le natif exige `/dev/shm` pour partager sa zone entre plusieurs processus de travail**, inutile sur une seule carte. **Correctif** : `AGENT_OFFLOAD_PRIVE=1` (tenseur privé épinglé par `cudaHostRegister`) et `AGENT_OFFLOAD_PRIO=normale`. Il s'applique aux sources de 0.32.0, avec 3 tests verts. Micro-banc de copie prêt.
- **Le 31B selon le lien** (simulateur recalé sur folie 2, 197/min rendu à 9,13 s) : ×1,02 à 25 Go/s, ×1,03 à 40 et 50 ; le FP8 tel quel ×0,93.
- **nsys** : multiplications FP8 57 %, attention 34 % (couches pleines 18 %), têtes BF16 5 %. Le pas est le goulot.
- **Liste de tout ce qui reste** : 17 leviers pour le 31B, 7 pour le 26B. Cumuls : 31B famille 1 environ ×1,43 (16 900), avec l'astérisque environ 18 200, avec la famille 2 environ 22 800 ; 26B 30 000 à 36 000.
- **Décision recommandée** : la cascade et le réglage des multiplications FP8 passent en tête. Le FP8 du cache tel quel sort de la liste.
