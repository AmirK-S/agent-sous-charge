à corriger

Les bloquants **2, 3, 4, 6 et 7 sont levés** : ratio correctement limité, régression présentée comme statistique, décision sur suffix limitée au budget, règles officielles réutilisées, correction historique resserrée. Les **1 et 5 restent partiellement ouverts**.

1. **Bloquant 1 : la carte est encore exclue trop catégoriquement.** `mesures/phase2-sft-lfm2-22-11.md:22` et `:120`. Une utilisation moyenne de 54,8 % ne suffit pas à exclure un calcul ou une synchronisation sur la carte qui ralentit chaque pas. Remplacer « pas le facteur limitant » par « carte non occupée en continu ; contribution de la vérification au ralentissement non isolée ». La réserve sur Mamba, ligne 126, va déjà dans ce sens.

2. **Bloquant 5 : l’évolution de l’acceptation reste non démontrée.** `mesures/phase2-sft-lfm2-22-11.md:124`. Comparer la fenêtre à l’essai entier ne prouve pas que l’acceptation « ne baisse pas » après la fenêtre. Supprimer cette affirmation ou fournir des mesures par tranche. « Chauffe insuffisante rejetée, forte » reste trop certain avec cette seule comparaison.

Les sept anciens points mineurs sont traités. Il reste ces problèmes supplémentaires :

3. **Conclusion sur la faible charge sans mesure correspondante.** `mesures/phase2-sft-lfm2-22-11.md:186`. Le gain médian par jeton est mesuré à 963/min. Son intérêt pour un client seul reste une hypothèse à annoncer comme telle.

4. **« Ne dépend pas du lot » est trop large.** `mesures/phase2-sft-lfm2-22-11.md:85`. La régression du témoin comporte bien une contribution du préremplissage de 3,0 à 3,5 ms par requête-pas. Écrire « dépend peu du nombre de requêtes en décodage ». Même précision ligne 25.

5. **Ancienne qualification conservée dans le script.** `outils/analyse_phase2.py:23`. « Une borne haute » reste injustifié pour le ratio carte occupée / jetons émis. Employer « repère grossier », comme dans la note corrigée.

6. **Renvoi R incomplet pour le tableau du premier jeton.** `mesures/phase2-sft-lfm2-22-11.md:131`. Les plages citées s’arrêtent avant les deux dernières lignes du tableau. Dans `resultats-analyse.json`, les valeurs sont :
   - 23,7 et 34,71 ms : lignes **982 et 2233** ;
   - 149,25 et 268,04 ms : lignes **987 et 2238**.

Les autres renvois R/J contrôlés conduisent aux bonnes valeurs ou aux blocs correspondants.

Les deux résultats JSON ont été recalculés depuis l’archive : **identiques aux fichiers livrés**. Les latences concordent avec l’analyse officielle. Les **18 tests passent**, dont cinq avec fichiers simulés en mémoire pour respecter l’accès en lecture seule.