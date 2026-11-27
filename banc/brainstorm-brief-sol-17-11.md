Projet « Agent sous charge » (dépôt courant, lecture seule : tu ne modifies rien, ne loues rien). Lis CLAUDE.md, HISTORIQUE.md (§ 4 et les entrées des 16 et 17/11), mesures/campagne-h100-16-11.md, mesures/distillation-26b-17-11.md, mesures/mise-au-point-26b-17-11.md, le bloc v9 en tête de banc/PROTOCOLE.md, banc/brainstorm-sol-16-11.md (ta propre réflexion d'hier), banc/brainstorm-fable-16-11.md, banc/revue-codex-16-11.md, banc/analyses-16-11/RESULTATS.md, mcp_banque/banque/variante.py, pod/campagne26-h100.sh, pod/servir-gemma26.sh.

Résultats à date (17/11, midi) :
- Officiel v8 : Gemma 4 31B 10 495 clients/h (×7,6 sur la référence 1 382/h ; deux machines).
- Agent « maxi » (allégé + rigueur + lectures enchaînées) : −27 % d'appels ; qualité 31B 345/360 sur développement.
- Distillation LoRA du 31B dans le 26B-A4B : 340/360 (26B d'origine 315), +1,4 point sur les tâches jamais vues.
- Mise au point (rejeu sans robots) : 26B distillé ×2 instances + maxi : genou 300/min ; gabarit corrigé écarté sur une mesure de qualité faussée (serveur MCP sans variante, `mesures/audit-calmes-variante-22-11.md`).
- Officiel v9 en cours : machine A valide 285, 299 et 314/min (tour p95 5,3 à 5,5 s), joue 328 (haut de la grille, 1,15 × L) ; qualité sur le test 329 et 333/360 contre 332-333 pour la référence. Robots : 3,6 $ par palier ; capacité des robots testée jusqu'à 33 appels/s.

Questions, réponds en français simple, 100 lignes au plus :
1. Confirme ou critique ces résultats : la méthode tient-elle ? Qu'est-ce qu'un critique sérieux attaquerait encore (méthode, comparaison, distillation, agent maxi, robots, grille plafonnée) ?
2. Est-on proche du maximum pour cette question (une H100, règle de qualité) ? Où est maintenant le goulot du 26B ×2 (calcul, Python du moteur, ordonnancement, cache hôte, générateur de charge, robots) d'après les chiffres disponibles ?
3. Les « fruits mûrs » oubliés : liste classée des leviers encore non mesurés, avec gain plausible chiffré, coût de mesure (GPU ~1,9 $/h ; robots ~0,094 m$ par appel, ~4,4 appels de robot par conversation ; rejeu sans robots presque gratuit), risque, faisabilité dans vLLM 0.32 ou SGLang. Pense notamment à : plusieurs serveurs d'API par instance, trois instances, MTP 4, SGLang, vidage des paliers, cache hôte qui ne sert que 60 %, routeur, quantification, modèle plus petit distillé.
4. Le plan de fin le plus rentable : au plus 3 étapes, coût total, ce qu'on publie, et quand s'arrêter (« lumière au bout du tunnel »).
