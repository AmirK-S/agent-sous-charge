Relecture ciblée de `HEAD~2..HEAD`, sans modification. B1 non rouvert ; B4 reste le risque accepté par l’orchestrateur.

1. **BLOQUANT B2 : une observation partielle à code zéro reste comptée saturée.**

   `pod/atelier/banc_moteur.py:59`, `:574` ; `charge/x30.py:929`.

   **Preuve :** reproduction avec les fonctions réelles : rapport contenant `non_finie=1`, tour p95 de 12 s, instrument sain :
   
   ```
   code -9, essai_min=True → observation_interrompue
   code  0, essai_min=True → sature
   ```

   Le chemin demandé pour un générateur sorti en erreur est corrigé, y compris la saturation partielle. Le plantage reste prioritaire et le 26B conserve sa règle. Mais un vidage terminé normalement avec des conversations inachevées peut encore produire une saturation : le classement traite les latences avant `non_finies`.

   **Correction :** pour `essai_min`, rendre aussi les conversations non finies prioritaires sur `TENU` et `SATURE`, en conservant l’exception du plantage et le comportement du 26B. Ajouter ce cas à code zéro au test.

2. **BLOQUANT B3 : le délai borne l’interrogation ordinaire, mais son échec devient une fausse preuve d’absence de producteurs.**

   `charge/pod/fin_machine.sh:73`, `:83`, `:84`, `:206`, `:218`.

   **Preuve :** simulation sans fichier d’une commande bloquée, interrompue après une seconde :

   ```
   pids_carte → code=0, pids=<>
   ```

   Le pipeline renvoie le succès de `tr`. Si les autres PID sont absents, `arreter_producteurs` réussit donc malgré l’inventaire GPU inconnu. `IMMOBILE=true` peut ensuite autoriser la destruction après copie d’une archive prise alors qu’un producteur écrivait encore. La copie vérifiée ne prouve pas que les derniers journaux figurent dans l’archive.

   **Correction :** distinguer « aucun PID » de « interrogation échouée ». Sur délai ou erreur, poursuivre vers l’arrêt avec conservation du disque, mais interdire la destruction.

   **REMARQUE sur les délais :** `pod/x30-26b.sh:121`, `:122`, `:203` conserve l’ordre des opérations. Pas de `set -e` dans ces scripts ; le retour de fermeture est traité par `||`. Les deux lectures d’ouverture restent toutefois non bloquantes en cas de données absentes. Avec les valeurs par défaut, les attentes ordinaires sont bornées à environ 25 s et 310 s. Un processus GPU en sommeil noyau non interruptible peut encore garder un tube ouvert et bloquer le pipeline malgré `timeout -k`.

   `docker/Dockerfile:9` utilise Ubuntu 24.04, où `timeout` appartient aux outils système attendus ; sa présence dans l’image effectivement déployée n’a pas été vérifiée ici.

3. **À CORRIGER : la seconde lecture réduit la course sans fermer la fenêtre avant publication.**

   `pod/atelier/balayer.py:497`, `:501`, `:542` ; `pod/atelier/banc_moteur.py:471`, `:473`.

   **Preuve :** le banc peut lancer le générateur, puis recevoir TERM avant d’écrire `generateur.json`. Il meurt sans publier le groupe ; les deux lectures rendent alors `[]`. La seconde lecture corrige bien le cas « groupe publié pendant la première vague », mais pas « groupe lancé, publication empêchée ».

   **Correction :** utiliser une enceinte commune contenant les descendants, ou un protocole de lancement permettant de retrouver le générateur même si le banc meurt avant publication. Ajouter ce scénario au test.

Vérifications : test B2 et test documentaire B4 réussis, reproductions ci-dessus exécutées, syntaxe des deux scripts valide. Les tests avec fichiers temporaires, dont les tests complets du délai et de la course, n’ont pas été exécutés dans cet environnement en lecture seule.

non louable : B2 observation partielle à code zéro comptée saturée ; B3 inventaire GPU échoué assimilé à une immobilisation prouvée.