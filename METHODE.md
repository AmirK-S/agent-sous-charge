# Méthode du projet

La méthode de travail du banc, en bref :

1. **Un seul ticket par séance**, pris dans `CARTE.md` ; résolution écrite dans le ticket, puis une ligne dans le journal de la carte.
2. **La preuve avant la recommandation** : ce que d'autres ont mesuré et ce que nos données disent, écrits avant toute dépense.
3. **Une page de dépense avant chaque location** de GPU, avec son plafond mécanique et son coût attendu.
4. **Une relecture contradictoire** (un autre modèle) avant toute dépense ou décision qui coûte, et une répétition à sec verte.
5. **Les règles de lecture écrites avant les résultats** (seuils, prédictions), jamais ajustées après coup.
6. **La fin de séance** : ticket, carte et reprise à jour ; un garde-fou (`outils/verifier_suivi.py`) bloque le commit sinon.
