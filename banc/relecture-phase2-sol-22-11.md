à corriger

Les verdicts officiels, les principales latences, les consommations et le tableau des tranches concordent avec les extraits. Les blocages concernent surtout la portée des conclusions.

**Points bloquants**

1. **La cause retenue est trop certaine.** `mesures/phase2-sft-lfm2-22-11.md:16`, `:32`, `:115`  
   La désactivation de l’asynchrone est démontrée par J et V. Sa contribution au ralentissement, et celle du travail processeur, ne sont pas isolées : aucun témoin sans suffix avec asynchrone coupé, aucun profil par fonction. Les données soutiennent fortement un problème de recouvrement et de travail côté moteur, mais pas une attribution exclusive. Remplacer « cause retenue » et « forte » par une hypothèse principale clairement délimitée.

2. **Le ratio de carte occupée ne mesure pas le coût de vérification.** `mesures/phase2-sft-lfm2-22-11.md:21`, `:114`, `:183`, `:209` ; `outils/analyse_phase2.py:382`  
   Les **0,095 et 0,169 ms sont correctement calculés**, mais divisent l’utilisation globale par les jetons de requêtes finies dans la fenêtre. Ils mêlent préremplissage, décodage, recouvrement entre instances et effets de bord des requêtes. Ils ne démontrent donc ni que « la vérification coûte moins qu’elle ne rapporte », ni un gain intrinsèque de carte de 44 %. La réserve de la ligne 227 contredit ces formulations.

3. **La régression devient abusivement une mesure du travail processeur.** `mesures/phase2-sft-lfm2-22-11.md:87`, `:92`, `:228`  
   Les coefficients et les R² concordent avec R. En revanche :
   
   - Les **0,53 à 0,57 s** sont une contribution du modèle statistique, pas du temps processeur chronométré.
   - Les **9 à 14 ms pour 1 000 jetons** viennent d’une régression de période, avec R² seulement **0,044 à 0,086**. Mélanger processeur et carte ne garantit pas une majoration du coût de carte lorsque les travaux se recouvrent.
   - Transférer cette pente du préremplissage témoin à la vérification suffix ne justifie pas les **0,04 à 0,06 ms**, ni l’attribution « 5 à 10 fois plus, donc processeur ».
   
   Enfin, V montre que `start_request` est sauté pendant les préremplissages partiels. Les **+3,5 ms par requête-pas de préremplissage** ne peuvent pas être assimilés directement à la construction de l’arbre.

4. **L’exclusion de tous les k dépasse la preuve disponible.** `mesures/phase2-sft-lfm2-22-11.md:37`, `:169`, `:175`  
   Seul k = 4 sur le brut est mesuré. L’asynchrone reste coupé pour les autres k, mais le coût total dépend de k : longueur de recherche, jetons ajoutés, vérification, nombre de pas et passage hors graphes. Un k inférieur pourrait notamment réduire les lots dépassant 512. Retirer suffix de la phase 5 peut être une décision prudente de budget ; « aucun k ne peut convenir » n’est pas démontré. La projection sur le modèle entraîné hérite aussi des limites du point 3.

5. **Des explications concurrentes sont écartées trop vite.** `mesures/phase2-sft-lfm2-22-11.md:117`, `:118`, `:120`, `:158`  
   La perte des graphes est mesurée, mais son rang « secondaire » ne l’est pas. Une carte partiellement inactive n’exclut pas des synchronisations coûteuses ou des noyaux Mamba sur le chemin critique ; des sorties correctes n’excluent pas une régression de vitesse. Autre piste à conserver : le coût de croissance et d’éviction du cache global Arctic. Comparer l’acceptation de la fenêtre à celle de l’essai entier ne démontre pas qu’elle monte continuellement avec le temps.

6. **Le script ne reproduit pas entièrement le calcul officiel.** `outils/analyse_phase2.py:337`, `:353`, `:373` ; `charge/analyse.py:84`, `:134`  
   La sélection des clients par `fenetre == 0` est correcte. Mais le script omet les appels annulés sans premier jeton après 2 s, que l’analyse officielle compte comme dépassements. Cas reproduit : zéro dépassement dans l’outil, contre un dans la règle officielle. Il utilise aussi des quantiles interpolés, contre le rang supérieur officiel. Cela explique déjà les écarts **8,665 contre 8,671 s**, **10,888 contre 10,889 s**, et **1,881 contre 1,89 s**. Réutiliser les fonctions officielles et ajouter un test des annulations.

7. **La correction historique doit rester plus étroite.** `mesures/phase2-sft-lfm2-22-11.md:205` ; `mesures/lfm2-instances-21-11.md:3`  
   Le nouveau témoin justifie : « cette configuration tient désormais 963 avec le routeur corrigé ». Il ne prouve pas que x3 tenait déjà le besoin pendant les 52 premières secondes du 21/11 : **97,1 appels/s représentaient environ 95 % du besoin annoncé**, pas sa totalité. Le prochain plafond de carte reste probable ; son seuil « au-dessus de 963 » n’a pas été mesuré.

**Points mineurs**

1. **« ms » est bien lu, mais sa localisation temporelle reste approximative.** `mesures/phase2-sft-lfm2-22-11.md:73`, `:106` ; `outils/analyse_phase2.py:185`  
   Le chronomètre couvre bien `future.result()` et, dans le chemin synchrone, `sample_tokens`. Ce n’est pas du temps de carte. Toutefois, `t` est l’heure du journal du frontal, après traitement et transport des sorties : `[t − ms, t]` décale donc l’intervalle réel. Les **85 % et 45 %** sont des estimations. Ajouter dans V la fin du chronomètre et le chemin asynchrone actuellement absents.

2. **Bord droit oublié dans le recoupement.** `outils/analyse_phase2.py:190`  
   Un intervalle commençant avant `t1` et finissant après est entièrement exclu. Reproduit avec une attente sur `[9, 11]` et une fenêtre `[0, 10]` : résultat zéro au lieu de 10 %. Garder tous les intervalles qui croisent la fenêtre, puis couper aux deux bornes.

3. **Mauvais service possible lors d’une reproduction.** `outils/analyse_phase2.py:392`  
   `service_de` annonce le dernier service antérieur à l’essai, mais renvoie simplement le dernier dossier. `pret` est inutilisé. Une relance ultérieure de la même configuration pourrait faire analyser le mauvais service.

4. **Deux durées de fenêtre sont mélangées dans le récit.** `mesures/phase2-sft-lfm2-22-11.md:8`, `:121`  
   Les latences des clients de la fenêtre incluent leurs appels ultérieurs ; elles ne sont pas limitées aux 150 s. Le retard d’envoi du générateur cité ligne 121 porte, lui, sur tout le palier selon `charge/analyse.py:182`. L’annoncer explicitement.

5. **Sources manquantes dans les extraits livrés.** `mesures/phase2-sft-lfm2-22-11.md:6`, `:99`, `:104`, `:114`, `:118`, `:120`, `:191`, `:217`  
   Je ne trouve pas dans R/J/V ou les deux analyses : la graine **7301117**, les prompts moyens de **7 126 jetons**, les **224 cœurs**, les **1,5 B actifs**, l’acceptation entière **0,6175 à 0,6212**, le contrôle **36/36**, le plafond **700 W** et le rapport **×1,8**. Certains ont une source hors dépôt annoncée, mais restent invérifiables avec le dossier fourni. Ajouter les extraits correspondants.

6. **Deux comparaisons numériques à nuancer.** `mesures/phase2-sft-lfm2-22-11.md:159`, `:215`  
   Le rapport période p50 / lot moyen, voisin de **1,5 ms**, n’est pas une pente marginale par requête. Et **3,141** est conditionné aux pas avec brouillon, tandis que le rendement réel tous pas est seulement encadré entre **2,57 et 3,16**. La proximité avec **3,18 simulés** ne valide pas à elle seule la simulation.

7. **Garanties techniques insuffisamment vérifiées.** `outils/analyse_phase2.py:211`, `:237`, `:277`  
   L’UTC est imposé aux heures sans fuseau ; aucun décalage faux n’est établi ici, mais les extraits ne permettent pas de confirmer cette convention. Les tableaux de graphes sont supposés couvrir exactement 10 s, et les secondes de CPU sont divisées par le nombre de relevés plutôt que leur durée réelle. Documenter ces approximations ou contrôler les intervalles.

Vérification exécutée : **8 tests sans écriture passent**. Les 7 autres nécessitent des fichiers temporaires, interdits dans cet environnement. Les 15 tests actuels ne couvrent pas les annulations ni l’accord avec le verdict officiel.