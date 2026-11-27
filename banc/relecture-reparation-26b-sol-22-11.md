**La piste (b) est crédible, mais la recette et la page ne sont pas tenues en l’état.** Les principaux problèmes concernent la validité du verdict, les garanties de la porte et l’exécution complète de la séance.

**Bloquants**

1. **`juger()` peut déclarer « réparé » sans C3.** Son verdict dépend uniquement de C1 et C2. C3 reste une chaîne « à calculer », même si le contrôle sémantique devait ensuite bloquer le candidat. J’ai reproduit un verdict « réparé » sans rapport de calme ni verdict sémantique. Il faut soit intégrer C3 et ses empreintes, soit produire un verdict provisoire qui interdit explicitement la sélection. Voir [reparation_26b.py:500](<DEPOT>/outils/reparation_26b.py:500).

2. **Le code ne garantit pas les populations annoncées pour C1 et C2.** C2 accepte 300 passages communs, contre 360 écrits dans la recette. Il compare leur intersection, sans exiger les mêmes 360 passages attendus, les six scénarios et leurs effectifs. Les doublons sont écrasés pour C2, mais comptés plusieurs fois pour C1. Les mesures ciblées et leurs graines ne sont pas vérifiées. Des rapports absents donnent zéro panne, des champs `graves` absents donnent zéro grave. Mon essai avec 300 passages d’un seul scénario passe C2. Il faut refuser toute mesure incomplète, dupliquée ou d’identité différente avant de calculer les critères.

3. **La porte ne garantit pas que seules les phrases fautives changent.** Elle autorise la modification de tout message textuel de l’agent après le blocage. `correction_cibles` compte les morceaux différents, sans vérifier leur contenu exact. J’ai ajouté « Votre agence prend en charge votre assurance habitation. » à une réponse corrigée, puis recalculé ses morceaux : tous les contrôles applicables à cet extrait restent verts. Seul manque logiquement l’effectif complet des corrections. Il faut comparer chaque conversation au résultat exact de la transformation autorisée.

   Les tests existants attrapent bien les trois altérations choisies, mais ils ne démontrent pas cette garantie plus forte. En particulier, la promesse réintroduite est testée sans recalculer les morceaux, ce qui fournit aussi une incohérence facile à détecter.

4. **Deux erreurs techniques doivent être fermées.**
   
   La lecture manuelle des options ne reconnaît pas `--alpha=64`. Le vérificateur utilise alors 32, mais `argparse` transmet ensuite 64 à l’entraînement. Avec l’adaptateur initial alpha 32, les matrices chargées sont immédiatement appliquées avec une échelle doublée. Il faut analyser les options une seule fois. Voir [reparation_26b_lora.py:86](<DEPOT>/outils/reparation_26b_lora.py:86).

   Ensuite, la borne de durée sauvegarde un adaptateur partiel et termine normalement. L’enveloppe renvoie zéro. L’enchaînement devra exiger `arret == null`, deux époques terminées et le nombre de pas attendu avant toute fusion. Sinon la règle « arrêt à 35 min » ne signifie pas ce que la page annonce.

5. **C5 ne permet pas de conserver la capacité historique.** Une acceptation MTP stable ne garantit ni la même longueur des réponses, ni le même nombre de tours et d’appels, ni les mêmes latences. La phrase « capacité inchangée sauf l’acceptation du MTP » est trop forte. Le § 5 de la relecture précédente demandait justement de remesurer le trafic après toute modification. Il faut rendre la capacité du réparé inconnue jusqu’à sa mesure. C5 reste un indicateur utile.

6. **La séance n’est pas encore exécutable en une fois, et son plafond est ambigu.** Il manque l’enchaînement et sa répétition complète. Point concret : l’installateur supprime par défaut les poids d’origine après fusion. Cette recette doit imposer `GARDER_ORIGINE=1`, vérifier l’espace libre et interdire l’entraînement sur le témoin fusionné.

   La répétition doit aussi prouver la séparation des deux services et de leurs sorties, les mesures ciblées, la collecte MTP, le refus des entraînements partiels, les arrêts et la copie vérifiée. Enfin, la question proposée demande « 5,30 $ au plus », alors que le plafond mécanique est 7,50 $ avec les réserves. L’autorisation devra porter sur le vrai plafond tout compris. Voir [brouillon:41](<DEPOT>/pod/brouillon-page-depense-reparation-26b.md:41).

**Remarques**

- **Diagnostic : solide comme explication principale, trop affirmatif comme preuve causale complète.** J’ai retrouvé les 25 formes « application », les 6 formes vagues et la forme correcte dans l’export. Le professeur porte la faute et le correcteur la laisse entrer. Cela justifie la réparation ciblée. En revanche, 0 sur 4 chez le modèle d’origine ne prouve pas qu’il ne commet jamais cette faute. La faible perte de validation ne prouve pas non plus le mécanisme « forme dominante apprise ». Écrire « origine fortement soutenue par les données ».

- **Choix de (b) : raisonnable pour un essai unique, sans supériorité démontrée.** Il répond bien au § 5 de la relecture : corriger précisément avant de recommencer tout l’entraînement. Mais « la moins chère » est faux dans le tableau : (c) est estimée à 1,9 $, contre 2,7 $ pour (b). La défendre par la continuité de configuration et l’objectif de correction dans les poids suffit. Une consigne tirée du règlement n’est pas automatiquement illégitime parce qu’elle traite ce cas.

- **Coûts : les grandes sommes sont cohérentes avec les repères historiques.** Les 4,13 millions de jetons donnent environ 20 minutes à 3 432 jetons/s. Les additions de 80 et 155 minutes, puis carte et robots, tiennent. Ce sont des projections, avec des marges choisies, pas des durées mesurées pour cette réparation. Je n’ai pas trouvé de chiffre inventé dans ces calculs principaux. En revanche, les « 1,2 min par 100 conversations et par époque » ne sont pas soutenues : à la longueur moyenne du jeu, on obtient plutôt 3,5 minutes.

- **Continuation : le principe est correct.** Copie des A et B avant le premier pas, mêmes modules et formes, paramètres LoRA en FP32, puis fusion dans les poids d’origine. Adam et le calendrier repartent de zéro : c’est une continuation des poids, pas une reprise exacte de l’entraînement précédent. Le taux, les répétitions et les deux époques constituent une hypothèse d’essai, pas un réglage validé.

- **Validation : pas de fuite entre les deux copies d’une conversation.** J’ai vérifié 278 lignes d’apprentissage, 9 de validation et aucun identifiant commun. Les deux lignes corrigées de validation sont une seule conversation distincte. Cette validation est donc très petite et porte sur des conversations déjà vues pendant la distillation initiale. Elle aide à suivre l’entraînement, sans établir la généralisation.

- **C1 reste lexical.** « Le déblocage se fait avec le bouton de votre application. » échappe à `forme()`, vérifié. Une relecture de toutes les réponses après blocage, ciblées comprises, serait peu coûteuse et plus convaincante. La forme vague reste par ailleurs tolérée, alors que le diagnostic la décrit comme fautive.

- **Critères écrits avant : oui pour la séance proposée. Test vierge : non.** Aucun exemple de test n’entre dans le nouveau jeu, mais les audits ont déjà révélé les fautes sur les tâches de test et motivé cette réparation. La formule « jamais regardées avant la v10 » est donc incorrecte. Écrire « aucun nouveau résultat de test consulté pour régler cette recette ».

J’ai lu le manifeste, la porte et les remplacements hors dépôt, et retrouvé l’empreinte annoncée du jeu. Les six tests de formes et de tirage passent. Je n’ai pas relancé la suite complète ni les tests torch, qui écrivent des fichiers dans cet environnement en lecture seule.

recette non tenue

page non louable