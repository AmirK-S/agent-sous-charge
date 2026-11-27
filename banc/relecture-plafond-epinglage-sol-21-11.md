**Je retiens six bloquants avant dépense.**

1. **Panne de service : le bilan plante.** `passage()` renvoie une erreur sans `debit`, puis `plafond_epinglage.py:293` lit `p["debit"]`. Reproduit : `KeyError 'debit'`, aucun verdict final, donc aucune fermeture immédiate. Compléter le passage d’erreur et tester sa clôture.

2. **Une mesure invalidée reste affichée « tenue ».** Le bilan construit `rc` avec les mesures présentes, même après contrôle raté ou pertes excessives. Reproduit : contrôle après rouge, mais plafond rendu « tenu 707 ». Exclure ces passages des bornes, du tableau et du résumé.

3. **A/B/B ne constitue pas l’A/B/B/A annoncé.** `suite_abab()` confirme avec `[saturé, tenu, tenu]` et une seconde paire absente. L’équivalence ne vaut qu’en supposant A2 exploitable ; elle ne vérifie ni son trafic ni le retour au témoin. Financer A2 ou rendre explicitement un signal exploratoire A/B/B, sans confirmation A/B/B/A ni contrôle complet de l’ordre.

4. **B2 n’est pas garanti par les 175 minutes.** Avec ouverture 35 min, attente automatique 5 min, repos 1 min et quatre passages de 23,5 min, B2 démarre à **135 min**. Il doit démarrer avant **128 min** pour une location de 175 min, ou **131,1 min** à 1,60 $/h. Les tests omettent l’attente automatique et combinent des hypothèses différentes. Recalculer le plancher et corriger la garantie de la page.

5. **La réserve est promise deux fois.** La récupération peut consommer 1,20 $ sur les 1,60 $ réservés au disque. Si elle échoue après une location ayant atteint 4,75 $, il reste environ **15 heures de disque dans les 6,50 $**, pas 48 heures plus trois. Aucun arrêt du GPU ne supprime cet engagement. Séparer récupération et rétention, chiffrer l’échéance résiduelle. Par ailleurs, `louer_vast.py` ne vérifie pas le crédit disponible malgré « rien ne se loue » sous 6,40 $.

6. **Une seconde commande peut fermer une reprise active.** `tourner()` renvoie **0** lorsqu’un balayage tourne déjà ; le script accepte ensuite **n’importe quelle ancienne ligne** `plafond_epingle` comme preuve de fin. Après reprise avec bilan antérieur, une seconde invocation peut écrire `FERMER` et couper la mesure. Distinguer « déjà actif » et « terminé », puis rattacher la clôture au résultat courant.

Points mineurs :

- La recherche 707 puis 813 ou 659, les graines, les durées imposées et l’interdiction de `si_tient` sont cohérentes.
- « Plafond à ≈ 7 % » est excessif : 707 tenu puis 813 saturé laisse **15 %** ; deux tenus ne donnent aucune borne haute. Le 615 reste une hypothèse transférée d’une autre séance.
- Les contrôles avant/après sont bien branchés à chaque passage. Les suffixes `-pe` évitent la promotion en base et l’A/B/B/A ordinaire.
- Aucun bris manifeste de l’essai alterné, de porte 0 ou du lanceur dans les diffs. **11 tests ciblés passent** ; suite complète et répétitions à sec non exécutées dans cet environnement en lecture seule.

**pas louable : bloquants à corriger 1, 2, 3, 4, 5 et 6.**

---

## Seconde relecture (après corrections)

Les points 1, 2, 3, 5 et 6 sont corrigés dans le code. Aucun nouveau bloquant trouvé. Les 11 tests de grille, règles et budget passent ; répétition complète non relancée en lecture seule.

1. **B2 reste insuffisamment financé dans le cas annoncé.** Avec ouverture à 35 min, pilote et carte à 2 min, quatre passages de **23,6 min**, durée mesurée citée dans la grille, B2 arrive à **131,4 min**, après la limite de 131 min. Reproduit dans `_jouer` avec passages simulés : seulement quatre passages, B2 refusé, verdict **« indecis »**. Le test `Budget` masque ce cas en choisissant 23,5 min, et ajoute même 0,2 min de tolérance dans une assertion. La page promet donc encore davantage que le budget ne garantit. Prévoir une marge réelle ou réduire la recherche, puis tester cette borne.

Mineurs : le tableau dit encore « A2 seulement si A1 tient » et le texte initial du module décrit l’ancien raccourci « confirmé ».

pas louable

---

## Troisième relecture (plafond 6,50 $, marge de B2)

Le dernier bloquant est levé. Reproduit dans `_jouer`, avec horloge simulée en mémoire : B2 part à 131,4 min, finit à 155 min et rend `signal_abb`. La limite de départ à 134 min laisse bien 2,6 min de marge.

Page, grille, répétition à sec et lanceur transmettent correctement 6,50 $. `louer_vast.py` contrôle le crédit avant création et refuse les offres finançant moins de 181 min. Le résiduel annoncé à ≈ 12 h est cohérent avec les hypothèses retenues. Les deux mineurs sont corrigés.

Les 11 tests de grille, budget et règles passent. Répétition complète et tests de location non relancés en lecture seule. Aucun nouveau bloquant trouvé.

1. Aucun bloquant restant.

louable