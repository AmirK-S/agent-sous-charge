# Contre-expertise de Sol (gpt-6.1-sol, Codex en lecture seule), 17/11/2026 à midi

> Demandée par Amir (« tu peux demander confirmation à Sol… »). Brief : `banc/brainstorm-brief-sol-17-11.md`. Texte rendu tel quel.

**La méthode tient pour annoncer une capacité observée sur Banque Aubépine. Elle ne démontre ni le maximum d’une H100, ni une non-dégradation statistique de la qualité.** La v9 semble déjà apporter un résultat publiable ; je limiterais fortement la dernière exploration.

Lecture seule respectée : aucune modification, location ni dépense. Les résultats v9 de midi ci-dessous viennent de ton message ; je n’ai pas consulté les machines.

**1. Ce que je confirme, et les attaques encore sérieuses**

- **31B : ×7,6 confirmé**, sur deux hôtes distincts, chacun avec une seule H100. Nuance : **10 440/h est directement validé ; 10 495/h est interpolé**. L’interpolation ne prouve pas toutes les conditions intermédiaires.
- **Distillation : amélioration convaincante**, 315 → 340/360 à service et agent comparables. Mais « le gain ne vient donc pas de tâches apprises par cœur » est trop affirmatif : **18 tâches réservées ×4 restent un petit échantillon**, proche du même univers métier. Le +1,4 point contre le professeur est encourageant, pas une supériorité établie.
- **Qualité v9 : 329 et 333 contre 332–333 passent la règle observée** ; le pire écart vaut −1,1 point. Il reste à vérifier les scénarios, actions graves, deux moitiés du test et concordance sous charge.
- **360 passages ne font pas 360 tâches indépendantes.** Les intervalles doivent respecter les regroupements par tâche. La règle « perte observée ≤3 points » reste différente d’une preuve que la perte réelle est ≤3 points.
- **Test réutilisé : faiblesse réelle mais déclarée.** La v8 a exposé ses résultats et son trafic agrégé ; la moitié des tâches sont des sœurs du développement. La v9 est une confirmation sur un test déjà exposé, pas une première évaluation entièrement indépendante.
- **Référence historique : économie défendable, comparaison moins forte.** Les contrôles d’identité sont sérieux ; ils ne remplacent pas une référence contemporaine sur les hôtes v9. Les 0,2 % entre deux anciennes machines ne garantissent pas cette précision aujourd’hui.
- **Maxi modifie le système évalué** : calculs et lectures enchaînées passent au code. C’est légitime pour optimiser un agent complet, mais le gain appartient au couple *modèle + orchestration*, pas au moteur seul. Le −27 % d’appels ne garantit pas +37 % de débit.
- **Robots : 33 appels/s suffisent à la grille actuelle.** À 328/min et 4,4 appels/conversation : **24,1/s**, ou **31,3/s avec 30 % de marge**. Avec les 4,66 conservateurs du protocole : 33,1/s ; vérifier le débit exact testé et les arrondis.
- **Grille plafonnée : aucune faute si elle est annoncée.** Si 328 passe sur les deux machines, publier **« au moins 19 680 clients/h, soit au moins ×14,2 »**. Ne pas présenter le haut de grille comme le maximum.
- Le nom du banc compte : **Banque Aubépine**, pas une mesure directe du `banking_knowledge` original. Et « une H100 » doit mentionner les CPU et **400 Gio de cache hôte** associés.

**2. Sommes-nous proches du maximum ? Quel goulot ?**

**Proches d’une bonne fin d’expérience, oui ; proches d’un maximum démontré, non.** Les tours à 5,3–5,5 s ne montrent pas un effondrement, mais le premier token, la file et la stabilité peuvent limiter avant les 10 s.

| Suspect | Ce que les chiffres permettent de dire |
|---|---|
| **Python du cœur moteur** | Premier suspect historique : une instance atteignait 105 % CPU pendant que l’occupation GPU descendait à 58,5 %. **Pas encore démontré sur le double 26B distillé actuel.** |
| **Ordonnancement** | Candidat sérieux : 315/min rejeté pour dérive malgré un tour à 5,3 s. Il faut distinguer accumulation réelle, cache qui évolue et bruit de fenêtre. |
| **Calcul GPU** | Peut devenir limitant avec deux moteurs. Aucun profil actuel fourni ne permet de l’exclure ni de le déclarer dominant. |
| **Cache hôte** | Contributeur possible ; « sert 60 % » est un taux de succès conditionnel, **pas 40 % de calcul perdu**. Le cache carte sert déjà 94 % des tokens du rejeu. |
| **Générateur de charge** | Limite observée du **rejeu vers 350/min**. Ce chiffre ne doit pas devenir artificiellement le plafond du modèle. |
| **Robots** | Pas le goulot démontré à 314/min ; bientôt une limite de validation : **environ 346/min avec 30 % de marge**, à 4,4 appels/conversation. |

Le prochain diagnostic utile est court : CPU **par processus**, temps morts GPU, files **par instance**, retard d’arrivée et tokens recalculés, au même débit. Ajouter des frontaux HTTP ne répare pas automatiquement le cœur moteur.

**3. Leviers restants, classés par rentabilité**

Estimations personnelles **supplémentaires à la pile actuelle**, non mesurées, non cumulables. Coûts : criblage en rejeu, hors installation longue et confirmation officielle.

| Rang | Levier | Gain plausible | Coût de mesure ; risque et faisabilité |
|---|---|---:|---|
| 1 | **Fiabiliser le générateur et examiner les fins de paliers** | **0 % intrinsèque** ; évite une fausse limite | Analyse gratuite ; 0,5–1,9 $ pour rejouer. Tout moteur. Ne jamais effacer les arrivées tardives ou abandons. |
| 2 | **MTP 4 contre 3** | **0–10 %**, régression possible | 1,9–3,8 $. Faisable dans votre vLLM déjà opérationnel ; vérifier acceptation, coût du pas et fidélité. |
| 3 | **Deux serveurs d’API par instance** | **0–10 %**, plutôt bas sans saturation du frontal | 1–1,9 $. Option disponible en 0.32 ; elle multiplie les frontaux, **pas les cœurs moteurs**. Faible risque métier. |
| 4 | **Routeur : équilibre et affinité des conversations** | **0–8 %** | Analyse gratuite puis 1–1,9 $. Affinité déjà corrigée : vérifier avant de réinventer. Affectation initiale selon charge, puis instance conservée ; tout moteur. |
| 5 | **Ordonnancement et budgets de préremplissage** | **0–10 %** | 1,9–3,8 $. vLLM : comparer quelques budgets pertinents, pas une grande grille. Risque : sacrifier le premier token pour le débit. |
| 6 | **Comprendre les 40 % de recherches hôte ratées** | **0–8 %** | Analyse gratuite puis 1,9–3,8 $. Évictions, blocs indisponibles, transferts et CPU à séparer ; agrandir seul peut ne rien apporter. |
| 7 | **Trois instances** | **0–20 % si elles tiennent**, sinon impossible/régression | Vérification mémoire gratuite, essai 1,9–3,8 $. Trois copies FP8 d’environ 26 Go absorbent presque toute la H100 avant MTP, caches et espaces de travail. **Pas un fruit mûr.** |
| 8 | **Moins de générations : confirmations déterministes, sorties raccourcies** | **5–20 %** | 2–5 $, qualité comprise. Tout moteur ; risque moyen d’information ou de consentement omis. Maxi en a déjà capturé une partie. |
| 9 | **SGLang** | **−20 à +25 %** | 4–8 $ minimum si démarrage simple. Compatibilité exacte à prouver ; **pas une migration garantie**. |
| 10 | **Quantification supplémentaire : poids 4 bits ou cache FP8** | **−15 à +15 % direct** | 4–10 $ + qualité. Poids déjà FP8 ; support du MoE et noyaux H100 à vérifier. Peut ouvrir une troisième instance, sans garantir son débit. |
| 11 | **Modèle plus petit distillé / automate métier** | **×1,3–2,5 potentiel système** | 15–40 $ minimum, beaucoup de travail ; risque qualité élevé. Nouvelle recherche, pas dernière optimisation de la v9. |

Deux vérifications externes changent le classement :
- [vLLM 0.32](https://docs.vllm.ai/en/v0.32.0/configuration/optimization/) distingue explicitement traitement API et cœur moteur : le multi-API mérite un essai court, pas une promesse de +30 %.
- La [recette SGLang actuelle](https://github.com/sgl-project/sglang/blob/main/docs/cookbook/autoregressive/Google/Gemma4.mdx) documente **TP=2 pour le 26B avec MTP** : elle ne fournit donc pas directement votre montage à une H100. Abandonner vite si la version épinglée ne le permet pas.
- La [recette vLLM](https://recipes.vllm.ai/Google/gemma-4-26B-A4B-it) recommande quatre tokens spéculatifs ; cela justifie l’essai MTP4, **pas son gain prédit ici**.

**Vidage :** le raccourcir ne crée aucun client/h supplémentaire. Il économise du temps entre paliers seulement si toutes les conversations sont terminées ; couper les dernières reproduirait le défaut déjà rencontré.

**4. La fin la plus rentable : trois étapes maximum**

1. **Finir la v9 gelée sans changer sa grille.** Publier le minimum des deux hôtes, qualité détaillée, concordance sous charge et tous les incidents. Si le plafond passe : « au moins ». Reste estimatif à midi : **15–25 $**, à recalculer sur les paliers réellement restants.
2. **Une seule séance de clôture, plafonnée à 6 $**, chargement compris : diagnostic actuel, puis MTP4 et multi-API seulement. Rejeu naturel ; générateur sain obligatoire. Arrêter si aucun gain reproductible **≥15 %** ou si la qualité baisse.
3. **Publier et terminer.** Si un candidat franchit ce seuil, une seule confirmation complémentaire préécrite sur deux hôtes : **20–25 $** ; sinon aucune nouvelle campagne.

**Budget restant conseillé : 21–31 $ ; exceptionnellement 41–56 $ avec un vrai gagnant à confirmer**, sous nouvel accord si le plafond actuel est dépassé.

La publication raconte deux résultats : **« même 31B : ×7,6 »**, puis **« agent spécialisé distillé : capacité v9, éventuellement borne basse »**, avec coût GPU et coût complet séparés. Mes anciennes cibles de 32–40 k/h restent des paris de recherche.

**La lumière au bout du tunnel : v9 terminée, une dernière séance bornée, puis vidéo.** Aucun besoin de prouver le maximum physique pour livrer une expérience solide et intéressante.