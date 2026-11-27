# Séance 26B : retirer le coût CPU du moteur, au plus 15 $

**Prédictions écrites le 15/11/2026, avant tout essai**, ticket E0. Plan seulement : aucun script de séance écrit, aucune location, aucun accès à une clé, aucun appel payant. La séance 31B « derniere » reste indépendante. Inventaire des alternatives : [tout-ce-qu-on-a-essaye.md](tout-ce-qu-on-a-essaye.md).

## 1. Ce que la séance doit décider

Sur **une H100 80 Go**, est-ce que SGLang avec chevauchement CPU/GPU et l'assistant MTP officiel de Gemma 4 26B-A4B sert davantage de clients que vLLM, à qualité et travail comparables ? Quelle longueur de brouillon, de **2 à 5 tokens**, gagne réellement ? Deux moteurs et **deux serveurs d'API par moteur** aident-ils encore ?

Le résultat est un **repérage par rejeu**, pas une campagne officielle. Le 26B reste en famille 2 : sa qualité historique est **297/360 contre 331/360**, soit **−9,4 points** ([folie](../mesures/folie-h100-11-11.md)). Aucun chiffre de cette séance ne devient le chiffre officiel du 31B.

### La preuve locale qui justifie la question

- Une instance : à 372/min, tour p95 **18,05 s**, moteur **105 % d'un cœur**, API seule **66 %**, GPU **58,5 %**, cache **19 %** ; limite interpolée **17 779/h**. Le CPU du moteur, pas le frontal ni la capacité KV, est le premier suspect démontré (folie § 3).
- Deux instances : [folie2](../mesures/folie2-h100-11-11.md) tient 370/min à **4,537 s**, premier token **0,611 s** ; API seules ~48 %, moteurs ~75 %, occupation nvidia-smi **99,2 %**. Deux processus, plus de RAM, xxhash et flux groupé ont changé ensemble : aucun gain individuel isolé.
- [Cumul](../mesures/cumul-h100-12-11.md) reproduit 370/min à **4,656 s**, premier token **0,693 s** ; 462/min s'effondre, 2 032 pannes sur 4 761 clients. Encadrement **[22 200 ; 27 720]/h**, sans interpolation à travers l'infini. Les deux moteurs y consomment 85,0/83,6 % d'un cœur à 462/min ; le hors moteur passe de 47,5 ms à 1,044 s/appel.
- Donc : chercher le coût CPU reste justifié, mais **deux instances peuvent maintenant rencontrer aussi la limite GPU**. Une moyenne CPU sous 100 % ne disculpe pas les pointes ou synchronisations ; 99 % nvidia-smi ne prouve pas que la mémoire ou les unités de calcul sont à leur plafond.

### La preuve externe et ses limites

Le [code SGLang de résolution spéculative](https://github.com/sgl-project/sglang/blob/main/python/sglang/srt/arg_groups/speculative_hook.py) reconnaît l'assistant Gemma 4 : NEXTN ou EAGLE est traduit en **FROZEN_KV_MTP** ; EAGLE3 avec cet assistant est refusé. La [documentation de spéculation](https://docs.sglang.io/docs/advanced_features/speculative_decoding) décrit un chemin V2 avec chevauchement et top-k=1. **Le couple Gemma 4 + cache hybride + HiCache + overlap doit encore être prouvé sur la version épinglée**. Ce plan ne déduit pas sa compatibilité de la seule présence de ces fonctions séparées.

La [CLI vLLM](https://docs.vllm.ai/en/latest/cli/serve/) distingue le nombre de processus API du nombre de moteurs. Deux API ne donnent pas deux ordonnanceurs. vLLM 0.32 active déjà l'ordonnancement asynchrone avec notre MTP (folie § 3) : « ajouter async » n'est pas un gain inédit.

Aucun chiffre d'un article sur un autre modèle ne sert de prédiction de notre capacité. Les nombres ci-dessous sont des **hypothèses H**, pas une nouvelle exécution du simulateur. Les anciennes cibles de 44 000/h supposaient à tort un coût CPU faible ; elles ne sont pas reprises.

## 2. Conditions fixées avant de louer, lors d'une éventuelle exécution autorisée

Cette page **n'autorise pas une dépense aujourd'hui**. L'exécution future devra disposer de son accord et de sa page de dépense. Rien n'est loué par cette tâche.

À préparer à 0 $ : versions épinglées des deux moteurs, mêmes révisions cible/assistant/tokenizer, options réellement acceptées et plan de copie des résultats. Garder **vLLM 0.32.0 comme témoin**. Si SGLang demande une autre pile CUDA/PyTorch, consigner la différence ; le résultat compare alors deux piles complètes, pas leurs seuls ordonnanceurs. Une mise à jour vLLM est une expérience séparée, pas un remplacement silencieux du témoin.

Machine visée : H100 80 Go, prix **tout compris ≤ 2,80 $/h** pour le calcul horaire ci-dessous, au moins 16 vCPU utilisables et **≥ 600 Gio de RAM réellement disponibles dans le conteneur**. C'est un plafond de sélection, **pas un prix de marché vérifié ni une réservation**. Compter disque, stockage et réseau facturés dans le total. Si aucune offre ne respecte le plafond, réduire les heures selon le prix réel ou ne pas exécuter ; ne pas augmenter le budget.

La RAM doit contenir 400 Gio d'hôte au total, les deux modèles au chargement et les processus. `/dev/shm` doit être relevé, pas confondu avec la RAM du conteneur. Aucun essai ne doit démarrer avec une simple promesse de mémoire de l'annonce.

### Barrière de compatibilité, 25 minutes au plus

Pour chaque moteur, garder le manifeste et le journal résolu : poids et activations réellement FP8, assistant officiel 26B, cache KV BF16, couches pleines/glissantes, backend attention/MoE, graphes, MTP, nombre de tokens proposés **et vérifiés**, chevauchement effectif, cache préfixe et cache hôte. Vérifier deux appels successifs puis le tour suivant, sans surplus inattendu de préremplissage.

**Ne pas transposer les drapeaux vLLM vers SGLang.** Les étapes spéculatives, le nombre de tokens du brouillon et celui de l'arbre peuvent compter différemment. La variable scientifique est « k tokens proposés, chaîne de largeur 1, cible qui vérifie », k ∈ {2,3,4,5}, et non un nom d'argument. Conserver les valeurs résolues et la moyenne de tokens confirmés par pas.

Dans la version SGLang retenue, fixer top-k=1 si le chemin de chevauchement le demande. Vérifier qu'il reste actif avec NEXTN/FROZEN_KV_MTP et HiCache. S'il est désactivé ou non pris en charge, **marquer la comparaison overlap impossible**, conserver l'erreur, faire au plus un repérage SGLang sans cette combinaison, puis réaffecter le temps à vLLM. Ne pas écrire « SGLang overlap perd » après un fallback synchrone.

Le cache préfixe et la réserve CPU doivent être comparables. Témoin vLLM : connecteur **simple**, 200 Gio par moteur en double instance. SGLang : HiCache avec le même total utile si compatible. CU n'a pas établi le natif privé comme meilleur ; il n'entre pas comme gain gratuit. Si HiCache + MTP manque, un bras sans offload doit avoir **son témoin vLLM sans offload** ; il n'est pas comparé comme moteur équivalent au témoin avec 400 Gio. Ce diagnostic facultatif remplace des essais, sans dépasser le temps.

## 3. Prédictions déposées avant

### Méthode de calcul

Point de travail double instance : **B = 25 000 clients/h**, proche du milieu de [22 200 ; 27 720]. Ce n'est pas une mesure. Pour des pourcentages relatifs, comparer finalement les capacités **mesurées sur cette même machine**, et non B. Une baisse du CPU ne garantit pas une hausse égale du débit : si le GPU reprend la limite, le gain s'arrête.

Acceptations cumulées du MTP 3 dans folie2 : **0,8295 ; 0,7095 ; 0,6046**. Donc tokens confirmés/pas attendus :

- k=2 : τ₂ = 1 + 0,8295 + 0,7095 = **2,539** ;
- k=3 : τ₃ = τ₂ + 0,6046 = **3,144** (mesuré environ 3,145 dans CU) ;
- k=4 : hypothèse a₄=0,51, donc **3,654** ;
- k=5 : hypothèse a₅=0,43, donc **4,084**.

À coût de pas constant, les ratios sont **0,808 / 1 / 1,162 / 1,299**. Mais le brouillon et sa vérification rallongent le pas. Hypothèse de coût relatif vLLM : **0,91 / 1 / 1,08 / 1,19** ; ratios de rendement τ/coût : **0,89 / 1 / 1,08 / 1,09**. Pour SGLang, H coût relatif **0,90 / 1 / 1,06 / 1,17**, soit **0,90 / 1 / 1,10 / 1,11**. Ces nombres rendent les prédictions réfutables ; aucune acceptation des positions 4/5 n'a été mesurée ici. Mesurer aussi le CPU par token confirmé, car un pas plus gros peut être moins fréquent mais plus cher.

### Tableau principal : capacités prédites, avant la séance

Toutes les capacités ci-dessous doivent respecter **ensemble** p95 tour 10 s, p99 premier token 2 s, pannes/stabilité/file et validité de l'instrument. Fourchettes larges : nous avons déjà observé des variations interséances importantes. « Centre » ne signifie pas palier acquis.

| ID | Configuration | Centre H clients/h | Fourchette H | Rapport au témoin pertinent / réfutation |
|---|---|---:|---:|---|
| V1 | vLLM, 1 moteur, 1 API, MTP 3, RAM totale 400 Gio | 20 000 | 17 500–23 000 | Nouveau témoin à RAM égale ; F1 à 150 Gio ne suffit pas. Au-delà de 23 000, ancienne borne CPU trop pessimiste |
| V2 | vLLM, 2 moteurs, **1 API chacun**, MTP 3 | 25 000 | 22 200–27 700 | B de travail ; 370/min attendu valide, 462/min probablement refusé |
| V2A | vLLM, 2 moteurs, **2 API chacun**, MTP 3 | 25 500 | 22 000–28 500 | Centre +2 % vs V2, H 0–5 % ; si +10 % sans baisse de file API, chercher une confusion de chauffe/cache |
| V22 | V2A, MTP 2 | 22 700 | 20 000–26 000 | Centre ×0,89 vs V2A ; baisse prévue, malgré un pas plus court |
| V24 | V2A, MTP 4 | 27 500 | 23 000–31 000 | Centre ×1,08 ; si a₄<0,35 ou coût/pas>+16 %, avantage douteux |
| V25 | V2A, MTP 5 | 27 800 | 22 000–32 000 | Centre ×1,09 ; peut perdre sur 4. Refus si p99 >2 s même avec τ accru |
| S1 | SGLang, 1 moteur, API de base, NEXTN 3, overlap vérifié | 27 500 | 22 000–33 000 | Centre ×1,375 vs V1 ; but : moins de CPU/pas et moins de trous, pas une promesse |
| S2 | SGLang, 2 moteurs, API de base, NEXTN 3, overlap vérifié | 30 000 | 24 000–36 000 | Centre ×1,20 vs V2 ; gain double instance plus faible si un moteur nourrit déjà le GPU |
| S2A | SGLang, 2 moteurs, 2 frontaux/API chacun si architecture supportée | 30 600 | 24 000–36 500 | Centre +2 % vs S2 ; **ne pas inventer l'équivalent de `api-server-count`** ; si absent, bras non applicable |
| S22 | Même topologie SGLang retenue, NEXTN 2 | 27 000 | 22 000–32 000 | Centre ×0,90 vs S2 sans API supplémentaire ; ratio identique à appliquer au témoin S2A si disponible |
| S24 | S2, NEXTN 4 | 33 000 | 26 000–38 000 | Centre ×1,10 vs S2 ; cible optimiste mais testable, pas cumulée avec un autre gain de CPU |
| S25 | S2, NEXTN 5 | 33 300 | 25 000–39 000 | Centre ×1,11 ; plus grande incertitude sur coût de vérification et p99 |
| SOFF | Même SGLang, k=3, chevauchement désactivé | 24 500 | 20 000–30 000 | Centre −18 % vs S2 ; si différence <5 %, avantage d'overlap non établi à cette charge |

**Cible de séance recommandée : 30 000/h**, fourchette utile 24 000–36 000, avec **33 000/h comme pari du MTP 4**, pas 44 000. Le scénario négatif crédible est SGLang plus lent ou incompatible, meilleur vLLM inchangé autour de 25 000. À 370/min, ordre de grandeur H pour V2 : tour 4–6 s, premier token 0,5–1 s ; pour S2 : tour 3,5–5,5 s, premier token 0,4–1 s. Ces latences sont des contrôles de cohérence, pas des capacités extrapolées.

### Autres leviers CPU : petits bras, sans changer l'agent

Ils n'entrent qu'après le balayage principal, dans son enveloppe de temps. Ils sont alternatifs, pas un produit de leurs centres. Les leviers déjà présents (async, xxhash, flux 4, prompts pré-tokenisés du rejeu) ne sont pas comptés une seconde fois.

| Levier neuf | Prédiction H relative au meilleur bras compatible | Mesure qui tranche | Place dans la séance |
|---|---|---|---|
| Affinité CPU/NUMA, moteurs sur cœurs distincts, pools torch/OMP sans surallocation | +3 %, fourchette 0–8 % ; sur B : 25 750/h | CPU secondes/pas et/token, trous CUDA ; même nombre total de cœurs | Premier choix si profil montre du temps CPU non masqué |
| Flux 8 au lieu de 4, décodage des sorties par lots | +2 %, 0–5 % ; sur B : 25 500/h | Moins de morceaux/CPU, **aucun recul du premier token au-delà de 2 s** | Choix si coût de sortie/IPC domine ; pas de non-streaming qui masquerait le premier token |
| Graphes CUDA couvrant les lots réels et k retenu | +5 %, 0–10 % ; sur B : 26 250/h | Couverture des captures, baisse lancements CPU, mémoire et fidélité | Si captures manquantes seulement, pas de réécriture du moteur |
| Préremplissage 2 048 vs 4 096, admission 32 vs 64 par moteur | +2 %, −5 à +8 % ; sur B : 25 500/h | File, longueur du pas, p99, pas seulement tokens/s | Si les gros pas ou métadonnées saturent ; un seul réglage changé à la fois |
| Entrée en IDs de tokens et rendu incrémental en vrai service | +3 %, 0–8 % en service texte | Temps rendu/tokenisation et équivalence exacte de `/tokenize` | **Pas un gain neuf du rejeu**, qui envoie déjà des IDs ; hors budget si cela exige du code agent |
| Rust / chemin API plus léger | +2 %, 0–5 % | API seule, IPC, premier token à faible et forte charge | Hors séance si paquet absent ; ne remplace pas l'ordonnanceur Python |
| Métadonnées/sampling/rejet vectorisés, moins de sync GPU→CPU | +5 %, 0–15 % si poste confirmé | Profil par pas qui nomme le poste | Constat seulement s'il faut modifier du code ; pas de patch moteur dans ces 15 $ |

Le cache FP8, la cascade, W4A8, un mégakernel et l'hybride suffixes/MTP ne sont pas prioritaires ici : les premiers visent surtout GPU/mémoire, les derniers demandent du portage et peuvent ajouter du CPU. Ils restent dans l'inventaire, sans être déclarés inutiles après le passage à deux instances.

## 4. Comparaison loyale et instrumentation

Même réservoir de **200 conversations / 1 482 appels**, empreinte historique `c48b9ba4a14bb004` à vérifier, mêmes arrivées Poisson, sels, pauses, délai d'outil, stop tokens, limite de sortie, température et population de développement. Le rejeu historique a la forme du 31B ; F1 la retrouve sur le 26B (2,08 appels/tour, ~51 tokens/appel). C'est une approximation de charge explicitée, pas une nouvelle preuve de forme sous SGLang.

Deux moteurs : répartition stable des conversations, pas requête par requête. Fixer le même algorithme et les mêmes affectations dans les deux moteurs ; comparer cache occupé, préremplis/appel et part servie par le cache sur chacun. Un moteur ne doit pas gagner parce qu'on lui donne plus de RAM, moins de requêtes ou un préfixe mieux chauffé.

Témoin double vLLM proche de F2 : poids FP8, KV BF16, MTP 3 bloc gardé si option pertinente, f1=32, 64 séquences, 4 096 tokens/lot, xxhash, flux 4, connecteur simple, hôte 200 Gio chacun ; place proche de 0,47 chacun **après vérification du pic de démarrage**. Consigner toute réduction nécessaire. SGLang doit viser la même place utile, et non recopier 0,47 comme si les allocateurs étaient identiques. Pour la comparaison une instance, RAM hôte totale toujours 400 Gio, cache GPU au maximum sûr : le résultat mesure bien la topologie complète, pas seulement un cœur CPU de plus.

Relevés par **fenêtre**, par instance et pour le routeur :

1. Côté client : tour p50/p95, premier token p50/p99, pannes/raccrochages, débit offert, conversations finies, retard d'envoi p99 <50 ms, pente de file et âge des requêtes. Le débit annoncé reste **palier visé ×60** ; pas le nombre de sorties dans une fenêtre.
2. Moteur : file, temps préremplissage/décodage, tokens neufs/cache par appel, lots, préemptions, cache GPU et hôte, copies, tokens proposés/acceptés **par position**, τ confirmé. Garder histogrammes bruts et compteurs début/fin.
3. CPU : secondes CPU et pointes par processus/fil, séparant moteurs, workers GPU, API, tokenizer/detokenizer, routeur, générateur. L'ancien `api_moyen` inclut le moteur ; ne pas le recompter.
4. GPU : mémoire/pic, puissance, fréquence, température ; courte trace CUDA/NVTX **hors fenêtre de comparaison** si elle perturbe la mesure. Mesurer l'union des intervalles des noyaux et les trous, pas la simple somme des durées. Nsight sans échantillonnage CPU si perf interdit, comme F2. Profil CPU seulement si permis ; sinon compteurs et chronométrages, sans prétendre avoir identifié une fonction Python.
5. Journaux effectifs : backend choisi, graphes, méthode MTP résolue, overlap réellement actif, versions/empreintes. Un backend demandé mais remplacé n'est pas un essai du backend demandé (leçon CUTLASS/Triton de CU).

Pas d'addition de quantiles. Pour les appels extrêmes, conserver les horodatages liés par identifiant afin de séparer file, reprise du cache, préremplissage, IPC/API et livraison du premier token. La simple différence entre deux p99 n'est pas une décomposition.

### Fidélité et qualité

Le petit contrôle de parité sur les prompts enregistrés est obligatoire avant classement : vocabulaire, prompt exact, arrêts, outils rendus correctement, absence de troncature. Comparer les sorties gloutonnes et refaire un témoin d'ordre à l'intérieur de chaque moteur ; si des sorties bifurquent, utiliser la règle de marges/rejeu du protocole **sur un chemin qui le supporte**. Notre rejeu forcé vLLM refuse la spéculation : ne pas annoncer un contrôle qui n'a pas tourné.

Les réponses enregistrées maintiennent la charge, elles ne notent pas les nouvelles réponses. Le petit contrôle de parité n'est donc **pas** un score de qualité bancaire. Si l'adaptateur de parité SGLang n'existe pas à 0 $, marquer fidélité non vérifiée et ne pas adopter le candidat, même si sa vitesse est mesurable. Les 360 conversations de qualité avec robots, la sensibilité hors scénario et la confirmation en service réel sont **hors de ces 15 $**, à planifier séparément avant publication/adoption. Aucun appel de robot payant n'est nécessaire pour ce repérage.

## 5. Déroulement borné, environ cinq heures tout compris

Un balayage complet en fenêtres de 600 s pour chaque configuration dépasserait facilement le temps à cause des démarrages et compilations. On sépare le **tri court de 5 min**, sans capacité publiée, des **confirmations de 10 min**. Tous les bras ne sont pas obligatoires si les portes échouent ; les cases non jouées restent « non mesuré », jamais « perdant ».

| Bloc | Plafond | Travail et décision |
|---|---:|---|
| 0. Préparer / démarrer | 25 min | Vérifier compatibilité, parité minimale, versions et ressources, cible/assistant locaux. Si téléchargement ou compilation déborde, supprimer des bras, pas prolonger |
| 1. Témoins k=3 | 40 min | V1, V2, S1, S2 : un point commun à 370/min (V1 peut échouer), chauffe identique et tri 5 min par bras. Débit inférieur si nécessaire pour diagnostiquer. Démarrages inclus. Une instance SGLang gagnante peut devenir la topologie retenue |
| 2. Longueur MTP | 90 min | Pour **chaque moteur**, garder sa meilleure topologie issue du bloc 1 ; k=2/3/4/5 au même débit, même sel. k=3 déjà joué sert d'ancre ; six nouveaux bras au plus, avec leurs redémarrages/graphes. Point commun 416/min (24 960/h), puis 462/min seulement pour les finalistes |
| 3. API / overlap / CPU | 40 min | V2→V2A à k=3 ; SOFF→S2 à k=3 pour isoler overlap. Si support réel et temps restant : S2A. Puis **une** petite ablation CPU choisie par le profil, avec prédiction du tableau, à la place d'un bras optionnel, pas en plus |
| 4. Confirmation | 65 min | Deux finalistes, l'un vLLM et l'autre SGLang si compatible ; fenêtres de 600 s. Témoin commun 370 puis 416 ; au meilleur candidat, 462 puis 500/min si le précédent tient. Une répétition appariée au débit décisif prime sur un nouveau débit ; redémarrages et chauffes inclus |
| 5. Copie et arrêt | 10 min | Copie vérifiée, manifeste et journal d'échecs, arrêt/suppression par l'exécutant autorisé ; garder la preuve de fin de facturation |
| **Travail prévu** | **270 min** | **4 h 30**, durée des blocs non extensible |
| Réserve de panne / arrêt anticipé | **30 min** | Aucun nouveau candidat après 270 min ; réserve pour sauver les données et terminer |
| **Maximum facturé** | **300 min** | **5 h**, arrêt dur antérieur si le coût réel l'exige |

Les fenêtres de chauffe doivent être identiques **pour chaque comparaison appariée**, avec un état initial reproductible. Si le cache n'est pas stabilisé dans le temps disponible, classer l'essai comme invalide ou écourter le programme ; ne pas comparer une chauffe pleine à une chauffe vide. Utiliser un budget préfixe/arrivées identique et publier la part de cache de chaque bras.

Le bloc 4 est une liste adaptative : il ne promet pas six fenêtres de 10 min plus une répétition dans 65 min. Exemple prioritaire : V2 et meilleur S au même 416/min, deux répétitions chacun = 40 min ; 20 min restantes pour un encadrement du gagnant, 5 min de transitions. Si SGLang est incompatible, ces quatre répétitions deviennent témoin/candidat vLLM. Si redémarrages ou chauffe consomment la marge, on retire le palier supérieur. Ne jamais remplacer une répétition décisive par un « record » sans témoin.

Débits de raffinement prédéfinis : **370, 416, 462, 500, 550/min**, soit **22 200, 24 960, 27 720, 30 000, 33 000/h**. 550 ne se joue qu'en remplaçant un point inférieur devenu inutile, après 500 tenu ; pas d'ajout de temps. Au premier effondrement durable, vidanger/réinitialiser avant l'autre candidat ; ne pas le faire hériter d'une file déjà pleine.

## 6. Budget et coupe-circuit

| Poste | Plafond |
|---|---:|
| GPU + hôte + disque horaire, **5 h × 2,80 $/h maximum** | 14,00 $ |
| Frais non horaires : téléchargement/sortie, stockage résiduel éventuel | 0,90 $ |
| Marge finale | 0,10 $ |
| **Total strict** | **15,00 $** |

À 2,50 $/h tout compris : 12,50 $ horaires, soit 13,40 $ avec réserve de frais. Aucune API d'inférence payante, aucun robot externe, aucun stockage persistant voulu. Le plafond doit inclure les frais du fournisseur et le temps de copie jusqu'à destruction réelle.

À l'exécution future, fixer l'arrêt selon **T ≤ (15 − réserve de frais) / prix horaire réel**, en réservant les 10 dernières minutes à la sortie ; prendre le plus petit de ce T et 5 h. Si frais variables inconnus ou supérieurs à 0,90 $, réduire T avant démarrage. Prévoir le filet de destruction hors machine ; un journal « copie confiée au Mac » ne prouve pas que la facturation s'est arrêtée (leçon CU). Aucun rattrapage coûteux si un démarrage échoue.

## 7. Règles de décision écrites avant

1. **Compatibilité d'abord** : aucun gain crédité à un chemin retombé sur un autre backend, sans MTP, sans cache préfixe ou sans chevauchement alors qu'on les annonce. Les bras réellement joués restent visibles.
2. **Instruments valides** : retard d'envoi p99 <50 ms et conditions du protocole tenues ; saturation du routeur ou générateur invalide la comparaison, ne condamne pas le moteur.
3. **Tri court** : sert à éliminer un échec manifeste ou choisir k ; aucun record clients/h publié sur 5 min. Classer par seuils clients, pas par τ seul. k=5 perd si sa vérification plus longue mange ses tokens acceptés.
4. **Gagnant provisoire** : capacité validée au moins **10 % supérieure** au témoin sur la même machine, avec deux fenêtres appariées au point décisif, même travail et mêmes règles. Sous 10 %, conserver les deux résultats et écrire « avantage non établi », faute de campagne plus longue. Ce seuil pratique n'est pas un test de significativité.
5. **Gain d'API seul** : +2 % prédit, peut rester invisible dans cette grille ; on ne le déclare établi qu'avec une baisse répétée du coût API et des latences au même débit, sans perte ailleurs. Il ne prouve rien sur le CPU du moteur.
6. **Attribution CPU** : exiger moins de secondes CPU/token confirmé et moins de trous CPU/GPU au même débit. Si le débit monte mais seulement grâce à un backend MoE différent, attribuer le gain à la pile moteur ; ne pas le baptiser gain d'ordonnanceur.
7. **Pas de faux chiffre de limite** : donner plus haut palier valide et premier refus. Pas d'interpolation à travers p95/p99 infinis ni à travers une panne d'instrument. Si 500/min tient et qu'aucun point au-dessus n'a été joué : **au moins 30 000/h**, pas « limite 30 000 ».
8. **Pas d'adoption sans fidélité/qualité** : l'étude reste en famille 2 et en repérage. Un gain avec qualité non vérifiée est écrit comme tel ; il ne remplace ni la qualité historique du 26B ni la référence 31B.

## 8. Sortie attendue de la séance future

Une table par bras avec config résolue, coût, durée, sels, CPU séparés, trous CUDA, τ par position, cache, tour p95 et premier token p99 ; les non-joués restent listés avec leur raison. Puis trois conclusions séparées : **vitesse de la pile**, **preuve ou absence de preuve du mécanisme CPU**, **fidélité/qualité encore à confirmer**.

Le succès minimal est de fermer les objections concrètes « pourquoi pas SGLang overlap + NEXTN ? », « pourquoi 3 et pas 2/4/5 ? » et « pourquoi deux moteurs avec un seul frontal chacun ? ». Un résultat négatif propre, compatible et répété, vaut davantage qu'un nouveau produit de gains supposés.
