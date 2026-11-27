# Revue du plan expert par Codex (gpt-6.1-sol, lecture seule), 17/11/2026

> Demandée par Amir (« demande à Codex de l'améliorer… what would a top expert do »). Plan revu : `banc/plan-expert-17-11.md`. Texte rendu tel quel.

**Le plan vise juste, mais son plafond analytique est faux et son diagnostic reste trop dépendant d’un ancien montage.** Je remplacerais la recherche générale d’optimisations par un diagnostic court, puis deux candidats au maximum. Lecture seule respectée : aucun fichier modifié, aucune location.

**1. Ce qui manque ou doit changer d’ordre**

- **Finir la v9 gelée avant toute modification.** La suite est exploratoire ; elle ne doit pas modifier rétrospectivement son protocole.
- **Ne plus présumer un goulot CPU.** « Folie 1 » montre un moteur à 105 % CPU et un GPU occupé à 58,5 %. Mais « folie 2 », avec deux moteurs, montre 99 % d’occupation GPU, des moteurs à 74–76 % et 370/min accepté. Aucun de ces profils ne décrit exactement le distillé + maxi actuel.
- **315/min n’est pas un plafond physique établi** : rejet pour stabilité, avec tour p95 à 5,3 s. Il faut examiner la dérive, les files et l’évolution du cache.
- Le 370/min historique et le 300/min actuel portent sur des trafics différents : leur comparaison brute n’isole aucune régression.
- **Une faible efficacité théorique ne prouve jamais un goulot CPU.** Petites matrices MoE, attention, mouvements mémoire et spéculation peuvent occuper le GPU tout en utilisant peu sa crête.
- Le script actuel conserve **4 096 tokens par lot et 64 séquences par instance**. Le succès de 512 sur le 31B ne se transpose pas automatiquement au 26B.
- L’ancien profil CUDA détaillé concerne le **31B**, pas les experts du 26B : il ne permet pas de choisir ses noyaux.

**2. Observabilité : mesures exactes et arbre de diagnostic**

Les seuils suivants sont des **déclencheurs d’enquête proposés**, pas des lois universelles.

| Poste | Mesure et outil | Signal à examiner |
|---|---|---|
| Instrument | Horodatages prévus/réels, retard d’injection p50/p95/p99, retard de boucle, débit effectivement offert, CPU par processus | p99 >50 ms ou débit offert inférieur de >1 % : réparer avant d’estimer une capacité |
| Robots | Débit soutenu, p99, erreurs et quotas ; essai indépendant au débit requis ×1,3 | 33 appels/s ne suffisent pas nécessairement à une extension de grille |
| Chaque moteur | `/metrics` brut à 1 s : running/waiting, préemptions, tokens, cache ; histogrammes complets, différences de compteurs par fenêtre | File ou âge d’attente croissant ; moteur déséquilibré ; cache qui ne se stabilise pas |
| CPU | `pidstat -t -u -w -r 1`, arbre PID/TID, quota et `cpu.stat`, affinités ; `py-spy --gil` si autorisé | Un fil >90 %, throttling ou attente d’exécution ; distinguer Python, natif et attente GPU |
| GPU | DCGM SM actifs, tenseurs, DRAM ; fréquences, puissance, bridage | `nvidia-smi utilization.gpu` seul ne distingue aucun de ces goulots |
| Chronologie | Nsight Systems, deux captures de 20–30 s : sous le genou et près du genou | Union des intervalles GPU, trous >10 % du temps, synchronisations, copies bloquantes |
| Noyaux | Nsight Compute sur quelques noyaux représentatifs, hors mesure de capacité | Bande passante atteinte, efficacité des matrices, occupation, stalls ; profilage potentiellement très perturbateur |

- Pour Nsight Systems : partir de `--sample=none --cpuctxsw=none --trace=cuda,nvtx`, déjà identifié après l’échec de `perf`. Vérifier les options installées ; ne pas relancer une collecte CPU interdite.
- **Graphes CUDA** : relever les modes effectifs, tailles capturées, tailles exécutées, padding et replays. Une taille non exacte peut être arrondie ; une exécution peut conserver des graphes partiels. « Hors taille ⇒ tout eager » est faux.
- Avec MTP3, la vérification peut traiter quatre positions par séquence ; la configuration v0.32 ajuste les tailles aux multiples de `num_speculative_tokens + 1`. Compter les tokens exécutés, pas seulement les séquences. [Code des graphes](https://raw.githubusercontent.com/vllm-project/vllm/v0.32.0/vllm/config/compilation.py)
- **MTP** : mesurer propositions, acceptations par position, tokens réellement émis par cycle, durée du draft, vérification et rejet. Un taux d’acceptation élevé peut accompagner une régression de débit.
- **MoE** : relever tokens par expert et par couche, dispersion des affectations, padding, tailles des GEMM, temps routage/tri/dispatch/combine/quantification. À petit lot, les experts exécutent de minuscules matrices.
- **CPU/GIL** : 100 % d’un processus ne prouve pas une contention GIL ; un seul fil natif peut suffire. Ajouter les délais de soumission CUDA et les synchronisations à la pile Python.
- **NUMA** : `nvidia-smi topo -m`, `numactl -H`, affinités CPU, localisation mémoire, défauts de page et swap. Placer moteurs et mémoire épinglée près du GPU ; vérifier les limites réelles du conteneur.
- **Cache hôte** : octets H2D/D2H, taille et nombre des transferts, p50/p95/p99, attente des blocs, recouvrement avec calcul, évictions et tokens effectivement recalculés.
- Les 54 Go/s mesurés concernent de grosses copies épinglées ; 4 Go/s moyens n’excluent pas des petites copies synchrones sur le chemin critique.
- **Frontal/routeur** : temps tokenisation/gabarit, JSON/analyse des outils, connexions, attente IPC, émission SSE et contre-pression ; files et latences par instance.
- Identifiants conversation/appel communs aux couches ; temps monotones locaux et corrélation des horloges. Little s’applique à une même population : appels/s × durée d’appel, pas clients/min × durée d’un tour.
- Dans `sondes.py`, les CPU additionnent les descendants et peuvent se chevaucher ; l’amorçage toutes les 30 s perturbe un échantillon. Publier aussi les PID individuels.
- Le parseur supprime les buckets et additionne les labels : conserver les exports bruts **par instance**, vérifier le statut HTTP et ne jamais transformer une métrique absente en zéro.
- Vérifier que DCGM produit réellement des données ; comparer collecte activée/désactivée. Si l’instrumentation change le débit de >2 %, alléger et profiler séparément.

**3. Plafond analytique recalculé**

J’interprète **240 tokens neufs +50 générés par appel**, conformément au plan ; si 50 désigne toute la conversation, le calcul change.

- À 300 clients/min : **5 conversations/s ; 32,5 appels/s ; 7 800 tokens neufs/s ; 1 625 tokens générés/s**.
- Travail linéaire utile simplifié : `2 × 4·10⁹ × (7 800 + 1 625)` = **75,4 TFLOP/s**, hors attention et spéculation.
- Une H100 **SXM 80 Go/700 W** atteint environ **1 979 TFLOP/s FP8 dense**, pas 990 ; les 3 958 annoncés incluent la sparsité matérielle, différente du MoE. [Spécifications NVIDIA](https://www.nvidia.com/en-us/data-center/h100/)
- Plafond calcul simplifié : `1 979·10¹² / [8·10⁹ × 6,5 ×290]` = **131 conversations/s**, soit **≈7 875/min**.
- Votre débit représente donc **≈3,8 % de cette crête utile simplifiée** ; avec 3,8 milliards actifs, ≈3,6 %. Ce n’est **ni une efficacité matérielle mesurée, ni une réserve de gain ×26**.
- Avec quatre positions vérifiées pour 3,4 tokens émis, la cible exécute approximativement `1 625 ×4/3,4 ≈1 912` positions/s : **≈77,7 TFLOP/s**, avant draft, rejets particuliers et padding.
- Il faut ajouter l’attention : `≈4 × couches × tokens-requêtes × contexte effectivement parcouru × largeur Q`, séparément pour attention globale et glissante.
- **MoE mémoire** : lire 4 Go actifs par token indépendamment est faux en lot. Avec 128 experts et 8 choisis, un lot de 16 tokens indépendants touche en moyenne `128×[1−(120/128)^16] ≈82` experts.
- Les poids parcourus par couche tendent donc vers une grande fraction des experts, avec réutilisation variable. Mesurer les octets HBM et les tailles réelles avant de convertir 3,35 To/s en clients/min.
- Le plafond défendable devient `min(calcul mesuré, HBM, copies critiques, CPU, instrument)`, sous contraintes de latence. **Nous connaissons ≈3,8 % de crête utile ; nous ne connaissons pas encore le pourcentage du plafond atteignable.**

**4. Leviers réellement disponibles et ordre de priorité**

Options vérifiées dans la documentation et le code **v0.32.0** ; vérifier aussi le commit et les correctifs du wheel installé.

- **Asynchrone** : `--async-scheduling` existe et s’active par défaut lorsque compatible, notamment avec MTP. Déjà actif dans « folie 1 » : contrôler sa valeur effective, pas le vendre comme nouveauté. [Configuration](https://raw.githubusercontent.com/vllm-project/vllm/v0.32.0/vllm/config/vllm.py)
- **Multi-frontal** : `--api-server-count 2` existe ; il multiplie les processus API, pas les EngineCore.
- **Graphes** : `--cudagraph-capture-sizes`, `--max-cudagraph-capture-size` et `--compilation-config` existent.
- **MoE** : `--moe-backend` existe ; disponibilité d’une option ne garantit pas sa compatibilité avec notre quantification. DeepGEMM exige notamment le FP8 par blocs. [Options v0.32](https://docs.vllm.ai/en/v0.32.0/cli/serve/)
- **DP sur une carte** : ne pas remplacer les deux services par un simple `--data-parallel-size 2` en supposant une colocation automatique. Le DP documenté organise des rangs et des périphériques ; conserver la colocation explicite déjà éprouvée. [Déploiement DP](https://docs.vllm.ai/en/v0.32.0/serving/data_parallel_deployment/)

Gains ci-dessous : **hypothèses supplémentaires, non cumulables**, à sélectionner selon le profil.

| Priorité conditionnelle | Essai | Gain plausible | Coût GPU indicatif ; risque |
|---|---|---:|---|
| 1 | Affinités NUMA, suppression du throttling, limitation des threads natifs excessifs | 0–15 % | 0,5–1 $ ; faible |
| 2 | Graphes adaptés, réduction du padding et des synchronisations | 0–20 % | 1–2 $ ; mémoire/capture |
| 3 | Budget 512/1 024 contre 4 096, puis nombre de séquences utile | 0–15 % | 1–2 $ ; premier token |
| 4 | MTP **sans/2/3/4**, criblage court puis deux valeurs seulement | −20 à +15 % | 1–2 $ ; graphes et fidélité |
| 5 | Backend MoE compatible, réglé sur les formes réellement observées | 0–20 % | 1–3 $ ; compatibilité numérique |
| 6 | Un contre deux moteurs, budgets mémoire asymétriques, équilibre initial puis affinité | 0–10 % | 1–2 $ ; cache/équité |
| 7 | Multi-API, workers de rendu ou intervalle SSE, seulement si frontal accusé | 0–10 % | 0,5–1 $ ; latence visible |
| 8 | Coalescer/précharger les copies hôte réellement bloquantes | 0–10 % | 1–3 $ ; complexité du cache |

Je sortirais de cette clôture : troisième copie FP8, quantification 4 bits, nouveau moteur, Rust et noyau maison. Trois copies mesurées à 25,53 Gio feraient déjà **76,6 Gio avant caches et espaces de travail**.

**5. Minimum statistique pour un gain de 15 % crédible**

- Deux passages ne suffisent pas à construire un intervalle sérieux sur le genou.
- Criblage sur développement ; **un candidat figé**, puis données fraîches. Même trafic, mêmes graines appariées, arrivées ouvertes et cache préparé de façon identique.
- Minimum pratique : **six paires A/B**, ordre équilibré et randomisé ; fenêtres utiles de 10 min après chauffe/stabilisation, vidage complet. Augmenter si la variabilité l’exige.
- Tester les capacités sur une grille préécrite : publier `[dernier débit accepté ; premier rejeté]`, sans interpoler une capacité certifiée.
- Analyser le logarithme du rapport des capacités par paire ; intervalle apparié à 95 %. Les unités indépendantes sont les passages/blocs, pas les milliers d’appels.
- **Gain positif crédible** : estimation ≥15 %, borne basse >0 %. **Gain d’au moins 15 % établi** : borne basse >15 % ; exigence nettement plus coûteuse.
- Qualité : différences appariées, regroupées par tâche, borne de non-infériorité à −3 points ; latences, abandons et stabilité doivent aussi passer.
- Si les répétitions ou la puissance manquent : résultat exploratoire avec incertitude, aucune promesse de « +15 % prouvé ».

**6. Plan final, plafond supplémentaire de 20 $**

1. **Gratuit** : figer les hypothèses, analyser les fenêtres actuelles et préparer les exports ; aucune modification de v9.
2. **Diagnostic, ≤3 $** : installation comprise, deux niveaux de charge, profils courts, contrôle du générateur et témoin sans profilage.
3. **Criblage, ≤3 $** : deux candidats au maximum, choisis par le profil ; arrêter si incompatibilité, perte qualité, ou aucun signal reproductible proche de 15 %.
4. **Comparaison du seul gagnant, ≤6 $** : six paires en rejeu, cache contrôlé ; arrêter si le budget ne permet plus une conclusion utile.
5. **Validation avec robots, ≤6 $** : seulement si gagnant ; conserver **2 $ de réserve**. Ce budget ne garantit pas une nouvelle campagne officielle complète sur deux hôtes.
6. À 0,094 m$/appel : robots = **0,611 $/1 000 conversations** à 6,5 appels ; à 300/min, **≈11 $/h**, contre 1,90 $/h GPU. Employer le rejeu pour explorer.
7. À ce débit, coût variable théorique : **0,106 $ GPU +0,611 $ robots par 1 000 conversations**, à diviser par le taux de réussite ; ajouter démarrage et temps hors charge.
8. Arrêt ferme : **20 $ tout compris**, instrument invalide, qualité dégradée, ou deux candidats sans gain. Sauvegarder et éteindre ; publier la capacité observée ou sa borne basse.

**La meilleure amélioration du plan est de remplacer « trouver le maximum » par « expliquer le plafond observé, tester deux causes, puis conclure dans le budget ».**