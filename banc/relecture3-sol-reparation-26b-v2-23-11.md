**Verdict : louable.**

**Bloquants :** aucun relevé. Le bloquant de la deuxième passe est levé.

**Remarques :**

- La porte réelle correspond au jeu épinglé et ses 57 comptes correspondent à `COMPTES_PORTE`. En mémoire, j’ai augmenté puis diminué chacun des 57 comptes : aucune variation n’a été acceptée. Un autre SHA cohérent entre porte et manifeste est également refusé.
- Le lanceur v2 appelle bien `porte-lancable` avant la compression et le lancement. La page laisse désormais la répétition à sec sur le code commis parmi les conditions à remplir.
- Les tests ajoutés dépendent de la présence du jeu local et ne vérifient pas explicitement le cas d’un autre SHA cohérent. Les vérifications ciblées ci-dessus couvrent ces cas sur ce poste.
- Relecture effectuée en lecture seule. Je n’ai pas relancé la suite complète ni la répétition à sec.