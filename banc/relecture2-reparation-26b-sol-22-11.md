**Trois bloquants sont fermés, deux restent partiellement ouverts. Le sixième relève désormais de la page, conformément au périmètre demandé.**

1. **C3 intégré : partiellement fermé.** Son absence interdit bien « réparé », et le rattachement aux textes est contrôlé. Mais `semantique()` accepte « passé » avec `empreinte_relecture: null`. J’ai reproduit « réparé » sans relecture C3. Cela contredit les deux relectures promises par la page. Il faut exiger cette preuve, ou écrire explicitement l’exception lorsqu’aucun signal n’est à relire. Voir [reparation_26b.py:536](<DEPOT>/outils/reparation_26b.py:536).

2. **Populations : presque fermé, mais validation des rapports encore insuffisante.** Les listes exactes et les doublons sont bien contrôlés. En revanche, `{"pannes": {}}` passe : la condition ligne 470 accepte toute présence de la clé `pannes`, puis C2 transforme l’absence de compte `format` en zéro. J’ai reproduit cette acceptation. Il faut vérifier un histogramme valide et cohérent avec la population. Une absence de `format` peut signifier zéro dans un histogramme complet, pas dans un rapport vide. Voir [reparation_26b.py:470](<DEPOT>/outils/reparation_26b.py:470).

3. **Transformation autorisée : fermé.** La comparaison exacte retire la latitude qui permettait mon ajout hors règlement. J’ai recalculé les transformations des 76 lignes de correction : aucun écart. L’empreinte du jeu correspond à celle annoncée ; la porte enregistrée contient bien 28 contrôles sans écart.

4. **Continuation LoRA : fermé pour les deux bogues signalés.** `--alpha=64` est correctement lu, avec une seconde vérification sur les valeurs réellement utilisées. Le contrôle final refuse un arrêt de durée ou des époques manquantes, et l’enveloppe renvoie alors 3. Le refus par `fusion.json` est présent. Je n’ai pas relancé l’entraînement torch dans cet environnement en lecture seule.

5. **Capacité : fermé.** C5 est bien un indicateur. Les deux textes disent que la capacité du réparé reste inconnue.

6. **Enchaînement et plafond : plafond fermé, exécution encore à faire.** La question porte maintenant sur 7,50 $ tout compris. Conservation des poids d’origine, espace, séparation des sorties et refus de fusionner un partiel sont explicitement demandés. L’enchaînement et sa répétition restent à prouver avant location. Leur absence volontaire ne motive pas mon refus de la recette ici.

**Nouveau bloquant : la relecture C1 peut être périmée.** Elle ne porte que sur `tâche#graine`, sans empreinte des textes relus. J’ai conservé une relecture « juste », puis remplacé une réponse ciblée par « Le déblocage se fait avec le bouton de votre application. » : le verdict reste **« réparé »**. C3 ne couvre que le calme, donc ne protège pas cette mesure ciblée. Il faut rattacher la relecture C1 aux deux fichiers du réparé, ou aux réponses elles-mêmes. Voir [reparation_26b.py:485](<DEPOT>/outils/reparation_26b.py:485).

Les sept tests sélectionnés sans écriture passent. Les contre-exemples ci-dessus ont été exécutés en mémoire, sans modifier les fichiers. Les corrections de formulation demandées sont présentes.

recette non tenue

Page : brouillon non louable, comme attendu.