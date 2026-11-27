## BLOQUANTS

Aucun identifié. Les deux bloquants précédents sont levés : accusés par identité et nettoyage poursuivi pour toutes les ressources, avec escalade et vérification.

## À AMÉLIORER

- **Ancienneté au décès susceptible de devenir négative.** `charge/routeur.py:421,438` : un instantané relayé par un autre processus peut arriver après la détection du décès. `recu` est alors postérieur à `mort_a`. Reproduit en mémoire : `age_mort_s = -1`. Horodater la création de l’instantané et calculer son ancienneté à la détection du décès.
- **Documentation encore décalée.** `charge/routeur.py:22,296` décrit seulement les processus vivants et promet encore un dernier envoi de moins d’une seconde. `charge/cloture.py:364` conserve également cette approximation. Aligner ces commentaires sur les comptes conservés après décès et la période nominale.
- **Tests de nettoyage à pérenniser.** Ajouter la couverture du client suspendu, de l’échec d’un arrêt suivi du nettoyage des autres ressources, et du véritable `servir.sh arreter`. La validation Linux et 26B reste à réaliser à l’atelier ; l’absence des résultats dans `mesures/` ne bloque pas cet avis.

Vérification locale : huit tests sans écriture passent, ainsi que les scénarios en mémoire d’escalade SIGKILL, de CPU distincts et de fenêtres invalides. Les quatorze tests d’intégration annoncés n’ont pas été réexécutés ici. Aucun fichier modifié.

bon pour l'atelier