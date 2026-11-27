Verdict : le plan ne justifie ni ses budgets v10, ni l’abandon de LFM2 sous 963/min, ni le passage du 26B à ×30.

**Erreurs factuelles**

1. **Le coût v10 repose sur un coût par palier mal attribué.** Les 51,5 $ comprennent 11 paliers, deux calmes et trois tests de capacité. Ce total ne mesure donc pas « 4,3 $ par palier ». L’erreur vient déjà de la [source, lignes 48 et 49](mesures/campagne26-h100-17-11.md:48). Le devis v9 utilise plutôt 25 minutes d’arrivées et 0,00043 $ par conversation : cela donne **6,61 $ à 615/min et 10,75 $ à 1 000/min**, contre 8,6 et 14 $. Pour six paliers, avec les 10 à 15 $ de cartes supposés, cela ferait environ **50 à 55 $ et 75 à 80 $**, avant les postes annexes. Voir le [calcul source](pod/page-depense-campagne26-h100.md:39).

2. **« 615 × 1,13 = 695 » est juste, mais le facteur 1,13 n’est pas établi.** Retirer reprises et doublons enlève 13,2 % des appels, mais le gain de capacité calculé n’est que **×1,007 à ×1,050**. Atteindre davantage suppose aussi de raccourcir les réponses finales, sans perte de qualité. Voir le [tableau source](banc/travail-par-conversation-19-11.md:132). Le plan transforme un scénario plausible en moyen identifié d’atteindre ×30.

3. **Les 0,18 seconde de carte ne sont pas mesurées directement.** Elles viennent d’un modèle calibré sur p328 et représentent un « équivalent de capacité ». Leur classement parmi les faits mesurés gomme cette réserve. Voir la [méthode](banc/travail-par-conversation-19-11.md:17).

**Désaccords de fond, par importance**

1. **La branche C élimine sans mesurer.** Saturer à 963/min reste compatible avec tenir 750 ou 900/min, donc dépasser nettement 615. Il manque une recherche du plafond inférieur à 963. De même, un calme invalide relève de la panne technique, pas de « LFM2 n’apprend pas ».

2. **Le mélange rejeu et robots ne prouve pas la capacité naturelle annoncée.** Le rejeu conserve l’historique du 26B et retire 479 jetons de prompt au vrai client : c’est déjà déclaré dans la [page de dépense](pod/page-depense-sft-lfm2.md:92). Égaliser les moyennes d’appels et de jetons ne suffit pas : enchaînement des tours, cache, outils, abandons et longues conversations changent aussi la charge. Les robots vivants pourraient réussir au milieu d’un fond artificiellement favorable. Il faut nommer cette mesure séparément et conserver une confirmation entièrement vivante au débit revendiqué.

3. **L’aiguilleur est surclassé.** La formule donne bien environ 823/min, mais suppose des coûts par conversation transférables au trafic sélectionné. Or les tâches coûtent de 0,10 à 0,41 seconde dans le [modèle disponible](banc/travail-par-conversation-19-11.md:54). Une part de familles n’est pas une part de travail. Les débits utilisés viennent aussi de montages à trois instances LFM2 et deux instances 26B, impossibles à conserver ensemble sur 80 Go avec leurs poids et caches. Ce calcul n’est pas une borne oracle démontrée.

4. **Les devis des branches restent incomplets.** Pour DAgger, aucun effectif ni débit du 31B ne chiffre le réétiquetage. Pour A, le nombre de paliers de bissection manque. Les 8 à 12 $ et 5 à 7 $ sont des enveloppes, pas des devis reconstituables. Greffer systématiquement la réparation du 26B ajoute aussi une dépense sans utilité immédiate lorsque LFM2 gagne.

5. **Le classement oublie un essai moins cher : raccourcir par consigne avant de réentraîner.** Cette piste est explicitement proposée dans la [source](banc/travail-par-conversation-19-11.md:163). Enfin, le chemin v10 doit protéger un jeu final jamais utilisé pour choisir les corrections, exigence déjà écrite dans le [plan d’entraînement](banc/entrainement-lfm2-21-11.md:203).

**Ce que je changerais**

Remplacer le seuil éliminatoire de 963 par une comparaison de plafonds ; tester d’abord les corrections par consigne ; rétrograder l’aiguilleur ; exiger des devis avec quantités et durées ; réserver le test final avant les corrections ; recalculer la v10 par conversation et garder une confirmation entièrement vivante.