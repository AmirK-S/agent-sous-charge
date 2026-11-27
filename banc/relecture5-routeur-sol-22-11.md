**Bon pour l’atelier : les blocages de la première relecture sont levés.**

- `_echeance` empêche le compte-gouttes de prolonger l’en-tête ; le pipeline partiel reçoit bien le délai court.
- `/tokenize` renvoie désormais 408 sur corps incomplet ; la vérification du dossier Unix part bien d’avant le lancement.
- Aucun nouveau bloquant identifié côté course, comportement par défaut, keepalive ou SSE.

Vérifications ciblées en mémoire réussies avec uvicorn 0.38.0 : échéance fixe, pipelines partiel et complet, connexion réutilisée, réponse active sans minuteur.

Limites non bloquantes : suite complète et Linux à six processus non exécutés ici ; le test du client qui ne lit pas ne vérifie toujours pas une véritable contre-pression.