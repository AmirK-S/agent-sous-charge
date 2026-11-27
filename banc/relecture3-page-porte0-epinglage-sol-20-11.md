Commit `3ea7c97` relu : le bloquant de reprise est corrigé.

- Premier lancement et reprise par `balayer.py tourner` passent par `jonction_essai.jouer()`.
- La chauffe minimale et maximale valent 360 s, la fenêtre 300 s, pour tous les passages T et E. Ces valeurs sont transmises au sous-processus du banc, qui les applique.
- Le `finally` restaure les valeurs antérieures ou leur absence après retour normal, arrêt, manque de temps et exception du déroulé.
- La porte 0 et les autres grilles ordinaires conservent leurs durées. Seule la grille d’épinglage utilise actuellement `alterne`.
- Les variables de répétition à sec sont renommées de manière cohérente.

Validation : 24 tests réussis, contrôles en mémoire des six passages T/E, de la reprise et de huit cas de restauration réussis ; syntaxe des deux scripts valide.
Le nouveau test sur fichiers et la suite complète restent non exécutés dans cet environnement en lecture seule.
Aucun nouveau défaut bloquant identifié dans ce commit.

louable