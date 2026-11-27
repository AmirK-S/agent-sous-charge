**Avis : corriger les P0 avant location.** Lecture seule respectée ; aucune clé consultée.

**P0 — bloquants**

- **1. « Même trafic » est trop fort.** `balayer.py` laisse les leviers utiliser la graine par défaut de `banc_moteur.py` : même suite initiale prévue, mais chauffe adaptative ⇒ cohortes mesurées potentiellement différentes.
- `meme_trafic()` accepte un préfixe commun, même avec `fenetre_identique=False` ; le criblage ne compare pas automatiquement ses manifestes. Exiger une cohorte/fenêtre commune avant de classer les gains de 5 %.
- **4. Le contrôle du texte ne suffit pas.** Dans `servir.sh:214–219`, une seule requête via le routeur passe dès que la réponse contient « 5 » : une instance peut rester incontrôlée, et du charabia contenant 5 passer.
- Renforcer ce contrôle sur **chaque instance**, seul puis sous concurrence, avec plusieurs réponses attendues et contextes longs. Le rejeu ne vérifie pas la justesse des sorties.
- **La porte du témoin reste consultative** : `jouer_temoin()` journalise une alerte >5 %, puis `tourner()` poursuit. Un témoin absent, rejeté ou divergent doit suspendre les comparaisons conformément au protocole.

**P1 — à traiter dans la préparation**

- **2. MNS96 : report raisonnable, exclusion définitive injustifiée.** Si 43–46 est bien le maximum par moteur, 64 ne limite pas ces essais ; vérifier à nouveau au plafond et avec K4/K5.
- **Graphes1024 : même conclusion.** `4×46=184` concerne K3 en décodage ; cela ne démontre pas la couverture des pas mixtes ni des futurs lots. Décider avec les tailles réellement capturées et les métriques de graphes.
- **3. MPS75 : transmission correcte dans le code.** `ENV_EN_PLUS` passe à chaque lanceur vLLM, puis à ses descendants, moteur compris ; les répertoires MPS sont hérités. Le démon n’a pas besoin de recevoir 75. C’est une limite par client, sans réservation exclusive ([NVIDIA](https://docs.nvidia.com/deploy/topics/topic_5_2_5.html)).
- Ajouter une preuve effective par moteur : environnement et nombre de SM visible ; compter les clients `M+C` ne prouve pas le plafond de 75 %.
- **4. KV FP8 : compatibilité complète non démontrée.** La source locale v0.32.0 accepte `fp8_e4m3` côté Triton ; aucun refus systématique du montage n’est établi. Elle avertit aussi lorsque les échelles KV restent à 1 : démarrer ne garantit pas des réponses correctes. Garder ce bras expérimental jusqu’à validation de qualité.
- **5. Le lancement non debug respecte `AUTO_QUALITE=0`.** Il joue uniquement la grille, clôture et tableau. Une première commande manuelle désactive toutefois entièrement ce démarrage automatique.
- `INACTIF_MIN=45` commence après la fin des commandes : jusqu’à **1,50 $ d’attente à 2 $/h**, service encore actif.
- `FIN_ARRET_CONSERVE=1` atteint bien la fin machine ; le suivi quotidien du disque et sa destruction au seuil restent une obligation d’orchestration, sans automatisation démontrée.

**P2 — dépasser 615/min pendant cette séance**

- Le pilote actuel s’arrête au criblage à 535 : préparer la grille combinée explicite, la montée ×1,15/bissection, puis une confirmation A/B/B/A avec `X30_ABAB_MAX` réactivé.
- Réserver réellement redémarrages après saturation, endurance et dernier témoin ; 615 reste incertain après contamination. Sans robots, tout dépassement restera un **résultat exploratoire de rejeu**.