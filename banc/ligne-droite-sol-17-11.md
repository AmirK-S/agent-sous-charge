# Dernière ligne droite : avis de Sol (gpt-6.1-sol, lecture seule), 17/11/2026

> Brief : `banc/brief-ligne-droite-17-11.md`. Texte rendu tel quel.

**Je recommande d’arrêter la course au ×30 et de terminer le projet.** D’abord à 0 $ avec les données acquises ; éventuellement avec une unique séance de diagnostic plafonnée à **6 $ supplémentaires**, si Amir veut acheter cette explication. Aucune nouvelle campagne officielle dans ce plan.

**1. Diagnostic en cinq lignes**

- **Au moins 19 680 clients/h, ×14,2**, répétés sur deux machines : c’est un résultat solide selon les règles observées de Banque Aubépine, pas une certification bancaire.
- Le gain appartient au système complet : modèle distillé, agent « maxi », deux moteurs, CPU et **400 Gio de mémoire hôte** associés à une H100.
- La qualité passe la règle observée des −3 points ; cela ne démontre pas statistiquement que toute perte réelle reste inférieure à trois points.
- Nous ignorons le plafond et sa cause : petite file et cache peu rempli n’excluent pas une limite de calcul ; les **3,8 % de crête théorique ne représentent pas une réserve exploitable de ×26**.
- Les **76,5 $ ont confirmé la v9**, mais sans expliquer son plafond ; le dépassement d’environ 21 $ et les attentes facturées constituent un échec du pilotage budgétaire.

Source principale : [résultat v9](mesures/campagne26-h100-17-11.md).

**2. Les chemins possibles**

Probabilités ci-dessous : **mon jugement**, pas des fréquences mesurées. Coûts supplémentaires, hors travail humain.

| Chemin | Coût | Gain attendu et probabilité | Risque ; apport vidéo |
|---|---:|---|---|
| **Clore maintenant, analyser et raconter** | **0 $** | Aucun débit supplémentaire ; ×14,2 conservé | Faible. Une histoire complète, avec réussite technique et erreur économique expliquée. |
| **Diagnostic puis deux réglages maximum** | **≤6 $** | Aucun gain garanti ; j’estime **30–50 %** de chances de trouver un signal exploratoire ≥15 % | Diagnostic incomplet possible. Apporte une chronologie objective du fonctionnement, même sans accélération. |
| **Chercher une borne officielle plus haute** | **20–35 $ estimés**, à redétailler | Si le rejeu tient auparavant : **50–70 %** de chances de valider au moins un palier supérieur ; cible raisonnable **+5–20 %**, soit 20 664–23 616/h | Robots et hôtes à nouveau coûteux. Une meilleure borne, sans garantie d’expliquer davantage. |
| **Relancer une recherche vers ×30** | **40–100 $ d’exploration**, confirmation en plus | ×30 exige **41 550/h**, donc **+111 %** sur la borne actuelle. J’estime **<25 %** de chances dans cette enveloppe | Nouveau modèle, troisième instance ou automate métier : nouveau projet. Vidéo repoussée, qualité à réétablir. |

Les petits leviers restants ne s’additionnent pas mécaniquement. La documentation [vLLM sur l’optimisation](https://docs.vllm.ai/en/v0.32.0/configuration/optimization/) décrit notamment les compromis entre délai et débit et les besoins CPU ; elle ne promet aucun gain pour notre montage.

**3. Ce qu’on peut apprendre à 0 $**

Je n’ai pas recalculé ici les 650 Mo : voici les analyses à terminer **avant d’acheter une nouvelle mesure**.

1. **Réconcilier chaque palier.** Clients prévus, effectivement envoyés, terminés, réussis, abandonnés ; fenêtres exactes ; contrôle de toutes les conditions. Vérifier notamment la concordance entre qualité au calme et sous charge, exigée par le protocole.
2. **Expliquer les retards du générateur.** Corréler les pauses du ramasse-miettes — mécanisme qui libère la mémoire Python — avec les retards d’envoi. La préparation documente déjà **148 retards sur 149** associés à ces pauses dans la mise au point ; vérifier séparément la v9.
3. **Construire une chronologie commune.** Retards, files, cache, tokens produits, CPU, fréquence et puissance GPU ; séparer les deux moteurs quand les données le permettent. Mesurer déséquilibre et dérives.
4. **Décomposer le travail par conversation.** Nombre d’appels, longueurs, outils, scénarios difficiles, nouvelles lectures malgré le cache. Comparer développement et test : leurs trafics diffèrent.
5. **Reconstituer l’argent.** Coût par palier, reprises, attente, installation et conversation réussie. Utiliser nos journaux, jamais le compteur partagé comme dépense du projet.
6. **Préparer tableau de bord et scénario vidéo.** Chaque séance : hypothèse, coût prévu/réel, résultat, décision, limite.

**Limite irréparable à 0 $ :** aucun journal ne recréera les traces fines CPU/GPU non enregistrées. Une corrélation temporelle peut désigner un suspect ; elle ne prouve pas sa responsabilité.

**4. Les robots : économiser sans travestir la mesure**

**Le meilleur levier est de payer moins de paliers, avant de changer de robot.**

- **Même robot, un seul débit candidat par hôte**, choisi auparavant en rejeu ; un repli unique prévu d’avance. À 4,3 $ par palier actuel, deux confirmations coûtent environ **8,6 $ de robots**, quatre avec repli environ **17,2 $**, hors autres contrôles. Plus haut débit signifie potentiellement plus d’appels : recalcul obligatoire.
- **Paliers courts pour explorer ; durée complète pour confirmer.** Les essais précédents ont montré qu’une dérive apparaît tardivement. Raccourcir après avoir vu les résultats fabriquerait une comparaison favorable.
- **Qualité au calme une fois par configuration :** c’est déjà le principe du protocole. Elle ne remplace pas la vérification sous charge au débit retenu. Changer modèle, consignes ou calcul numérique peut exiger une nouvelle évaluation.
- **Robot moins cher :** nouvelle version de protocole. Sur développement, comparer ses réactions à l’ancien robot, y compris face aux mauvaises réponses : respect des scénarios, réussites/échecs, erreurs graves, nombre et longueur des échanges, latence. Arbitrer humainement les désaccords. Un bon accord global seul ne suffit pas ; il peut rendre les conversations plus faciles. Le raccord à l’historique exige une comparaison commune, donc coûte aussi.
- **Rejeu sans robots :** excellent pour diagnostiquer ; il impose des trajectoires et ne vérifie pas leur adaptation aux nouvelles réponses. Publication honnête : « X conversations/h en rejeu exploratoire ; qualité à ce débit non validée ». Aucun remplacement du chiffre officiel.

« Officiel » signifie ici **conforme au protocole du projet**, pas certifié par un organisme extérieur. Toute extension doit être écrite avant mesure ; la v9 reste intacte.

**5. Mon seul plan de dernière ligne droite**

**Étape 1 — Clôture gratuite, une séance de travail bornée.**  
Produire les six analyses ci-dessus et le scénario vidéo. Arrêt si les traces manquent : écrire « inconnu », sans prolonger l’enquête indéfiniment. Le projet peut finir ici avec ×14,2.

**Étape 2 — Porte technique gratuite avant toute éventuelle location.**  
Relire le commit exact `9ede152` et ses chemins d’échec. **Je ne lui donne pas encore de feu vert.** Un défaut demeure visible : `nsys_trous()` commence la fenêtre au premier noyau GPU, puis ajoute la durée capturée. Cela ne rétablit pas le silence initial réel ; il faut les véritables bornes de capture et une horloge commune aux deux moteurs. Les corrections annoncées ne valent pas validation indépendante.

**Étape 3 — Seulement sur nouveau oui écrit : diagnostic ≤3,5 $, puis criblage jusqu’à 6 $ cumulés.**  
Une machine ; aucun robot ; démarrage, copie et destruction compris. Vérifier d’abord le générateur et l’effet de la collecte. Tracer les deux moteurs avec **Nsight Systems**, outil qui montre quand calculs et transferts s’exécutent ; **py-spy** échantillonne les fonctions Python actives.

Arrêt immédiat si instrument invalide, installation trop longue, profils inexploitables ou délai budgétaire atteint. Deux candidats au maximum, choisis par le profil. Aucun Rust ni remplacement de moteur : si une pièce mérite une réécriture, le diagnostic devient la conclusion et le prochain projet.

**Étape 4 — Terminer, même avec un gagnant.**  
Supprimer la comparaison A à deux paires : elle ne justifie pas les 6 $ supplémentaires. Conserver tout signal comme exploratoire ; aucune rallonge automatique.

**Plafond proposé : 6 $ nouveaux, projet ≈297 $ maximum**, uniquement après accord ; sinon 0 $ nouveau.

La vidéo montre : **×1 → ×7,6 avec le 31B → au moins ×14,2 après spécialisation**, puis la limite du générateur et la facture complète. À 1,90 $/h, le coût GPU théorique à 19 680/h vaut **0,097 $ par 1 000 conversations**, avant correction par le taux de réussite. Présenter séparément coût d’exploitation, coût des robots de test et coût total de recherche. Comparer l’API hébergée avec les volumes réels de tokens, son tarif daté et une qualité comparable ; sans mesure, appeler cela une estimation.

**Points où je ne suis pas sûr :**

- Les probabilités et budgets futurs : estimations, disponibilité et incidents inconnus.
- Le véritable goulot et le gain accessible au-delà de 328/min.
- La concordance sous charge et les intervalles de qualité, non recalculés ici.
- La sûreté complète du commit corrigé, qui demande encore une revue.
- L’équivalence d’un robot moins cher et l’économie réelle face à une API hébergée.