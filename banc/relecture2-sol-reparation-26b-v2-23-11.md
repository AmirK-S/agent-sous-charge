**Verdict : à corriger.**

**Bloquant**

- [outils/reparation_26b_v2.py:380](<DEPOT>/outils/reparation_26b_v2.py:380) : les comptes exigés ne couvrent pas tous les contrôles effectués par ligne. Par exemple, `cible_non_vide` est exécuté sur chaque ligne et `v1.correction_transformation_exacte` sur chaque ligne de correction, mais leurs comptes ne sont pas vérifiés par `porte_lancable`. Sur une copie en mémoire de la porte réelle, j’ai réduit chacun de ces deux comptes à 1 : la fonction renvoie encore « porte v2 lançable ». Un contrôle incomplet peut donc encore être accepté. **Correction** : vérifier les comptes attendus pour tous les contrôles dont la population est déterminable, notamment ceux par ligne et par ligne de correction, puis ajouter des tests de réduction pour ces catégories.

**Remarques**

- Le bloquant de la première passe est levé dans son cas précis : le contrôle sans v1 écrit une porte « partielle » distincte, et le lanceur v2 exige les 57 noms de contrôles ainsi que la concordance des empreintes.
- Le diagnostic de reprise distingue désormais le témoin effacé avant sa mesure de dérive. Le test ajouté vérifie toutefois l’ordre de chaînes dans le script, pas l’exécution de cette reprise.
- Le diff ne modifie aucun fichier de la campagne v10 ni les outils de réparation v1. Les défauts déclarés du lanceur et du script machine restent ceux de la v1 à la lecture du code.
- [pod/page-depense-reparation-26b-v2.md:41](<DEPOT>/pod/page-depense-reparation-26b-v2.md:41) présente la répétition à sec comme complète, alors que la ligne 91 la laisse à faire sur le code commis. Harmoniser ces deux indications.
- Relecture et vérification ciblée effectuées en lecture seule. Je n’ai pas relancé les suites de tests ni la répétition à sec, qui peuvent écrire des fichiers.