# Page de dépense : la séance « limite512 » (31B, morceaux de préremplissage de 512 tokens, une H100)

> Écrite le 16/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md). Projet : environ 135 $ dépensés sur le plafond de 215 $ avant cette séance. Codex est en pause, à la demande d'Amir (15/11).

## 1. Ce qu'on achète (`mesures/ultime-h100-15-11.md` § 5)
`python pod/louer_vast.py --seance ultime --enchainer --preferer-hote-entier --env ULTIME_PLAN=limite512`. Une seule machine, avec la même pile que le témoin d'« ultime » (BF16, f1 à 32, place mesurée à 0,97, hôte de 400 Gio, connecteur simple, MTP à 3), plus `--max-num-batched-tokens 512 --enable-chunked-prefill --long-prefill-token-threshold 256`. Les étapes, avec coupe par la fin si le temps manque :
1. **Limite** : paliers rejoués à 197, 220, 240, 260, 280 et 300/min, avec des fenêtres de 600 s et arrêt au premier refus. Puis la **qualité au calme sur 90 conversations**.
2. **MTP à 4 contre MTP à 3** sur les morceaux de 512, en alternance (témoin, levier, témoin, levier), à 240/min.
3. **Morceaux de 256 contre 512**, en alternance, à 240/min.

La séance s'arrête et détruit la machine à la fin du plan, sans attendre la minuterie.

## 2. Les prédictions, écrites avant
- Limite des morceaux de 512 : **entre 220 et 260/min**. 240/min est le plus probable, soit environ 14 400 clients/h (le 31B valait jusqu'ici au moins 11 820). À 197/min, la marge mesurée est de 35 % au tour p95 (6,3–6,5 s) et au premier token p99 (1,30 s).
- Qualité : identique à la pile de base, aux variations près (le découpage ne change que l'ordonnancement).
- MTP 4 sur 512 : un effet de −10 à +10 % au tour, plus petit que l'écart entre les témoins.
- Morceaux de 256 : un premier token un peu plus bas, mais un tour égal ou plus lent (plus de pas par préremplissage).

## 3. Le coût, plafonné
- Carte : Vast, H100 SXM, entre 1,70 et 2,80 $/h. Le plan dure environ 6 h 30 : **environ 11 $ à 1,77 $/h, 18 $ au plus** (minuterie « ultime », plafond de 20 $).
- Robots : qualité au calme seulement, environ 0,05 $.
- **Plafond de la séance : 20 $.** Après la séance, le projet sera à environ 146 à 155 $ sur 215.

## 4. Conditions avant de louer
- [x] Répétition à sec du plan limite512 réussie (séance complète, sans étape en échec ; réglages vérifiés dans faux-args : 512/256, MTP 3 et 4, témoins à 512 ; /tmp/agent-ultime-20261116-055105).
- [x] Tests de charge et d'outils verts (186 et 172).
- [x] Réseau du Mac, secteur et crédit Vast vérifiés juste avant de louer (crédit 46,65 $ ; aucune instance ; secteur ; réseau OK).
