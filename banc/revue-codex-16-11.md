# Revue indépendante de Codex, 16/11/2026 (soir)

> Demandée par Amir (« demande à Codex quand même, au cas où »). Codex (codex-cli 0.164.0) en lecture seule, sans location ni modification. Texte rendu tel quel ; les liens pointent vers le Mac de l'orchestrateur.

**Le ×7,6 du 31B est confirmé sur B2 : 1 382 → 10 495 clients/h.** Mon avis franc : il reste probablement quelques dizaines de pourcents à gagner. Les preuves actuelles ne soutiennent pas encore un nouveau facteur ×2 à qualité et délais égaux.

La revue est restée en lecture seule : aucune modification, location ou dépense.

**1. Ce qui limite le 31B, et ce qui reste à tester**

Le premier suspect actuel est **le préremplissage et son ordonnancement** : le calcul nécessaire pour lire les nouveaux éléments du contexte concurrence la production des réponses.

En B2 :
- environ **6 000 tokens préremplis/s** ;
- **241 tokens recalculés par appel**, contre 216 lors du repérage : **+12 %** ;
- seulement **22–41 requêtes actives sur 64**, avec 80–150 en attente.

Augmenter simplement le plafond de 64 séquences ne traite donc pas le premier obstacle. [Mesure de campagne](<DEPOT>/mesures/campagne-h100-16-11.md:48)

**Attention ou GEMM ? On ne sait pas encore précisément pour la finale.** Le seul profil CUDA détaillé porte sur l’ancien budget de 4 096 tokens : environ **49,5 % de multiplications de matrices FP8**, **33,4 % d’attention**, 5,5 % de multiplications BF16 et 10 % d’autres noyaux. Ces proportions ne peuvent pas être attribuées telles quelles à la pile finale en 512. [Profil disponible](<DEPOT>/mesures/folie2-h100-11-11.md:64)

Le cache occupé à 58 %, sans préemption, écarte une saturation de sa **capacité**. Il n’écarte pas une limite de **bande passante mémoire**. De même, « GPU utilisé à 99 % » ne prouve pas que les unités de calcul travaillent efficacement. [Limite512](<DEPOT>/mesures/limite512-h100-16-11.md:40)

Voici mon classement. **Les gains sont des estimations supplémentaires à B2, pas des mesures ; ils ne s’additionnent pas.** Les coûts couvrent la mesure GPU, hors développement, chargement et reprises.

| Priorité | Piste restant à prouver | Gain plausible | Coût de mesure | Risque et preuve |
|---|---|---:|---:|---|
| 1 | **GEMM FP8 adaptés aux tailles de lots réelles** : autre noyau, tuiles adaptées | **+5 à +15 %** | **0,45 $** de microbanc, puis **1,80–3,60 $** | Moyen. Les cinq essais prévus n’ont produit aucune mesure utilisable : `ninja` absent ; un essai annoncé Triton utilisait CUTLASS. Poste important de l’ancien profil. [Cumul](<DEPOT>/mesures/cumul-h100-12-11.md:68) |
| 2 | **Spéculation hybride : suffixes déjà vus prolongés par MTP** | **0 à +9 %** | **0,45 $** de microbanc ; **3,60–7,20 $** pour validation GPU après intégration | Moyen à élevé. L’analyse CPU trouve des propositions plus longues ; le coût de vérifier huit tokens au lieu de trois reste inconnu. [Analyse existante](<DEPOT>/banc/b1-speculation-hybride.md:1) |
| 3 | **Réglage conjoint de l’ordonnanceur et des graphes** : budgets 768/1 024, seuil long indépendant, tailles de lots et reprises prioritaires | **0 à +5 %** | **3,60–5,40 $** | Faible à moyen. Pas de recherche conjointe pertinente sur la finale ; bénéfice possible surtout sur les longues attentes. [Analyse de file](<DEPOT>/banc/analyse-queue-premier-token.md:1) |
| 4 | **Cache KV FP8 avec chemin d’attention réparé** | **0 à +10 %**, régression possible | **5–13 $**, plus qualité | Élevé. Le FP8 KV ordinaire a déjà perdu 13 %. La variante réparée reste non mesurée sur GPU. [Plan](<DEPOT>/banc/plan-optimisation.md:916) |
| 5 | **Attention cascade déclenchée seulement aux lots favorables** | **0 à +3 %** au régime actuel | **0,15–0,45 $** de microbanc, puis **1,80–3,60 $** | Moyen. −24 % de temps d’attention à 48/64 requêtes, mais **+35 % à 32** ; la finale travaille surtout à 22–41. [Cumul](<DEPOT>/mesures/cumul-h100-12-11.md:11) |

Deux pistes secondaires : **poids quatre bits**, gain estimé 0–10 % avec risque qualité élevé ; **tête de sortie FP8**, 0–2 %. Les poids sont déjà FP8 : leur passage en FP8 n’est plus une optimisation à proposer.

Il faut distinguer les nouveautés des validations manquantes :

- **Agent allégé : déjà testé**, gain de 11–16 % à méthode égale ; sa qualité complète sur quatre passages reste à établir. C’est probablement une validation moins chère qu’un nouveau noyau. [Repérage avant gel](<DEPOT>/mesures/reperage-gel-h100-10-11.md:51)
- **MTP4 et budget 256 : encore indécis.** Leurs derniers essais à 240/min étaient saturés ; ils ne mesurent pas proprement leur effet.
- **512, rétention32 et graphes CUDA : déjà présents.**
- **Deux instances du 31B : faible priorité.** Deux copies représentent environ 63 Gio avant caches et espaces de travail, avec un moteur déjà occupé. Le succès du double 26B ne se transpose pas automatiquement.

La documentation vLLM confirme le compromis entre budget de préremplissage, débit et latence. Elle ne donne pas de réglage universel ; toute option doit être vérifiée dans la version 0.32 réellement installée. [Documentation officielle](https://docs.vllm.ai/en/stable/configuration/optimization/)

**2. Récupérer la qualité du 26B**

Il suffit de monter à **321/360** pour respecter la marge observée face à 331/360. Il faut donc récupérer **24 réussites nettes**, plutôt que nécessairement les 34 perdues.

| Scénario | 31B /60 | 26B /60 | Perte nette |
|---|---:|---:|---:|
| S1 | 59 | 56 | 3 |
| S2 | 60 | 59 | 1 |
| S3 | 49 | 44 | 5 |
| **W1 — fraude** | **60** | **41** | **19** |
| W2 | 52 | 50 | 2 |
| W3 | 51 | 47 | 4 |

**W1 représente 56 % de la perte nette.** Le corriger entièrement ne donnerait pourtant que 316/360 : il faudrait encore cinq réussites ailleurs.

Les données gratuites sont ici :

- [Résultats détaillés par tâche](~/.cache/agent-sous-charge/seances/folie-252-h100-20261111-1249/qualite-g26.json).
- [Journal 26B](~/.cache/agent-sous-charge/seances/folie-252-h100-20261111-1249/m1-g26/qualite/journal.jsonl).
- [Journal de référence 31B](~/.cache/agent-sous-charge/seances/folie-252-h100-20261111-1249/reference-qualite/journal.jsonl).
- Attendus dans `banc/taches/`, règles dans [le règlement](<DEPOT>/mcp_banque/banque/reglement.md:66), évaluation dans `mcp_banque/banque/correcteur.py`.

Les 360 conversations appariées donnent **50 pertes et 16 gains**. Elles appartiennent au développement : on peut les exploiter pour améliorer l’agent.

**Limite importante : les textes et arguments des outils n’ont pas été conservés.** Les journaux permettent de comparer suites d’outils, refus et verdicts, mais pas d’expliquer intégralement chaque échec.

Un cas est déjà probant : `W1-codepartage-02`, trois échecs sur quatre, dont deux graves. Certaines trajectoires commandent une carte et ouvrent un dossier de fraude sans transfert au conseiller, contrairement au règlement. C’est un mauvais choix métier, pas une mauvaise syntaxe. Au total : **11 fautes graves contre quatre**, sans panne de format.

Je testerais les leviers dans cet ordre :

1. **Consignes métier plus explicites et courtes**, surtout les embranchements W1 et les actions incompatibles. Remplacer une formulation ambiguë coûte moins que rajouter du raisonnement à chaque appel.
2. **Quelques exemples génériques sur développement**, montrant décisions et contre-exemples. Leur préfixe peut être partagé, mais leur coût d’attention reste à mesurer.
3. **Température** : comparer zéro, une valeur intermédiaire et un. Google recommande température 1, `top_p=.95`, `top_k=64` ; cela justifie un essai, pas une promesse de gain bancaire. [Fiche officielle](https://huggingface.co/google/gemma-4-26B-A4B-it)
4. **Réflexion**, éventuellement ciblée sur les décisions difficiles. Avant cela, traiter un défaut : le code collecte le raisonnement puis l’omet du message retourné. Google demande de le conserver entre appels d’outils du même tour. Activer seulement un drapeau serait insuffisant. [Code concerné](<DEPOT>/charge/modele.py:126), [documentation Google](https://ai.google.dev/gemma/docs/capabilities/thinking)

Changer arbitrairement le format des outils passe derrière : aucune panne de format observée. Enfin, le classement Google montre déjà un écart Tau2 de 8,7 points entre ces modèles ; un handicap intrinsèque est plausible. [Carte officielle](https://ai.google.dev/gemma/docs/core/model_card_4)

**Je ne peux pas promettre de récupérer les points sans perdre de débit.** Réflexion, nouvelles vérifications et meilleurs parcours modifient les tokens et les appels. Il faudra mesurer le trafic naturel du 26B amélioré ; le rejeu des anciennes trajectoires du 31B ne chiffre pas ce coût.

**3. Erreurs de méthode et angles morts**

Le défaut le plus concret : **le résumé des gains/pertes écrase les quatre répétitions**, car sa clé ne contient que tâche et scénario. Les scores globaux restent corrects ; les petits comptes de tâches gagnées/perdues sont incomplets. [Code](<DEPOT>/charge/marches_outils.py:475)

Autres points importants :

- **Règle observée ≠ preuve statistique.** En B2, 333 → 327/360 fait −1,67 point : la règle actuelle passe. L’appariement réel donne huit gains et quatorze pertes ; un intervalle naïf vaut environ **[−4,22 ; +0,88] points**, avant traitement des dépendances. Cela ne démontre pas statistiquement une perte inférieure à trois points.
- **10 495/h est interpolé.** Le palier directement validé est **10 440/h** ; le suivant, 11 100/h, échoue aussi sur pannes et stabilité. L’interpolation de latence ne prouve pas tous les autres critères entre les deux. L’écart avec le chiffre conventionnel reste seulement de 0,5 %.
- **B2 est acquis ; le résultat final à deux hôtes reste distinct.** Le protocole demande le minimum des deux machines, encore incomplet dans le compte rendu disponible.
- **Un essai saturé ou non exécuté reste inconnu.** Les erreurs `ninja`, les options ignorées et les comparaisons à 240/min ont consommé du temps sans répondre aux questions.
- **Le profil ancien ne diagnostique pas la finale.** La variabilité entre hôtes, proche de certains gains espérés, impose des alternances témoin/candidat sur le même hôte.
- **Le banc actuel est Banque Aubépine**, construit dans le moule de τ² ; il ne faut pas présenter ce résultat comme une mesure directe sur les tâches originales `banking_knowledge`.
- **Le test doit rester indépendant.** Utiliser ses erreurs pour régler le prochain agent transforme ces données en développement.
- Les budgets ont sous-estimé plusieurs fois chargements, compilation, chauffe et reprises. Les coûts de mesure pure doivent être séparés du coût total.

**4. Mon avis sur le maximum**

**12 000–16 000 clients/h pour le 31B** me paraît une cible de recherche crédible, soit environ **+15 à +50 %**. C’est une appréciation, pas une borne démontrée. Le haut exige de vrais gains de calcul ou d’attention encore non prouvés.

**20 000/h avec ce 31B, à qualité et délais égaux, n’est pas soutenu actuellement.** Les plafonds analytiques de 39–56 k/h décrivent des conditions idéales ; ils ne mesurent pas la distance au maximum accessible.

Le 26B pourrait changer davantage l’ordre de grandeur, mais ses **22 200/h restent un débit de rejeu hors règle de qualité**.

Je terminerais par ces cinq actions, dans cet ordre :

| Ordre | Action proposée | Coût estimé |
|---|---|---:|
| **1** | Recalculer les appariements ; analyser les pertes W1/S3/W3 ; expliquer les 241 tokens recalculés ; vérifier les microbancs et options à sec | **0 $** |
| **2** | Profiler la pile finale 512, puis choisir le poste réellement limitant | **1 h GPU : 1,80 $**, hors démarrage |
| **3** | Comparer deux leviers 31B préchoisis, au débit pertinent et sur le même hôte | **2 h GPU : 3,60 $**, sans robots par rejeu |
| **4** | Comparer deux variantes qualité sur développement, avec traces complètes ; 26B consignes/exemples en priorité, agent allégé 31B également candidat | Pour **720 conversations** : **0,216 $ robots + 1,80–3,60 $ GPU**, soit **environ 2–4 $** |
| **5** | Confirmer seulement le meilleur candidat en conversations naturelles, avec réplication | **Environ 19–25 $** pour deux bras, deux débits et deux hôtes ; supplément possible pour démarrages et reprises |

**La meilleure prochaine dépense est un profil de la finale, précédé de l’analyse gratuite des erreurs — pas une nouvelle campagne générale de réglages.**