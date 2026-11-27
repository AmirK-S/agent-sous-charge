# Quatrième relecture de l'atelier ×30 (commit 1561e86) par Sol (gpt-6.1-sol, lecture seule), 18/11/2026

NON

- **P0 non corrigé — `pod/atelier/balayer.py:316`, `pod/atelier/balayer.py:351` — confirmation initiale attribuée à la mauvaise identité.** La recherche mélange encore les essais par nom ; la confirmation prend ensuite l’identité du dernier essai. Scénario reproduit en mémoire : 700/min tenu sous `c1`, puis 750/min saturé sous `c2` après redémarrage ⇒ base « confirmée » à 700/min sous `c2`, avec `passages: []`. Avec une qualité tenue sous `c2`, le tableau conclut « ×30 atteignable », alors qu’aucun essai sous cette identité ne justifie ce débit. **Correction :** isoler la recherche par identité complète ; construire la référence initiale exclusivement depuis des passages tenus de cette identité au débit annoncé ; refuser toute confirmation sans passage justificatif valide.
> Décision de l'orchestrateur : défaut de tenue des comptes (pas d'argent, pas de journaux) ; location lancée pendant sa correction, correctif synchronisé avant le premier essai, conclusions vérifiées à la main sur resultats.jsonl.
