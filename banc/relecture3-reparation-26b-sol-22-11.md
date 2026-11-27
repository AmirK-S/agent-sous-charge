**Les bloquants des deux relectures sont fermés dans le périmètre de la recette. Je n’en ai pas trouvé de nouveau.**

1. **C3 sans relecture : fermé.** Dès qu’une conversation est signalée, « passé » exige une empreinte de relecture et aucune erreur de lecture. J’ai vérifié que l’absence de relecture, une relecture erronée et un rapport portant sur d’autres textes donnent `tenu: None`, donc interdisent « réparé ». L’exception sans conversation signalée est explicite.

2. **Populations et histogramme vide : fermé.** Les listes imposées et les doublons restent contrôlés. Un histogramme vide ou différent des textes est refusé. C2 compte désormais les pannes directement dans les textes, pour toute fin autre que `finie`.

3. **Relecture C1 périmée : fermé.** L’empreinte couvre aussi les messages précédant le blocage, notamment la confirmation. J’ai modifié seulement cette question après une relecture « juste » : la conversation devient bien « non relue ».

4. **Transformation trop permissive : fermé.** J’ai recalculé les transformations attendues des **96 lignes corrigées : 96 identiques**. La porte enregistrée correspond à l’empreinte du jeu actuel et porte bien **31 contrôles sans écart**.

5. **Continuation LoRA : fermé pour les défauts signalés.** `--alpha=64` est correctement analysé, puis les valeurs réellement utilisées sont revérifiées avant chargement. L’arrêt de durée ou les époques manquantes entraînent le refus avec code 3. Le refus d’un modèle portant `fusion.json` demeure présent.

6. **Capacité et plafond : fermés.** La capacité du réparé reste annoncée inconnue ; C5 est un indicateur. Le plafond demandé est bien 7,50 $ tout compris.

7. **Enchaînement : toujours à réaliser, conformément au périmètre.** Son absence volontaire ne constitue pas ici un défaut de la recette. Elle interdit toujours de louer.

**Reprise des corrections vérifiées : aucun bogue trouvé.** Les 35 conversations reprises sont identiques, hors système ajouté, au fichier épinglé : 25 S1, 9 W1 et 1 W2. Aucun remplacement supplémentaire ne les altère. Les 13 autres S1 passent par la transformation locale ; « vous permettra de la réactiver » est désormais reconnu. Le rejeu correspond au tirage attendu.

Deux petites incohérences documentaires restent à corriger :

- La page, § 4, dit que la question des codes est « non corrigée ». Écrire « partiellement corrigée par neuf conversations vérifiées, sans garantie de généralisation ».
- L’en-tête produit par `a-relire` décrit encore les réponses « après » blocage et omet l’empreinte dans son exemple, alors que le contenu généré couvre bien l’amont et fournit cette empreinte.

Vérification : huit tests sans écriture passent, plus les contre-exemples exécutés en mémoire. Je n’ai pas relancé la porte complète ni les tests torch dans cet environnement en lecture seule.

**recette tenue**

Page : **brouillon non louable**, comme attendu.