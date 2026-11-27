# Référence et premières marches de Gemma 4 31B sur H100, 09/11/2026

> Séance `marches-h100-20261109-1405`, instance Vast 59891019 (Japon, H100 SXM, 2,367 $/h), de 14:05 à 17:15, détruite après une copie finale vérifiée (destruction vérifiée par l'API). Coût : 7,47 $ de Vast, environ 3,50 $ de robots. Données : `~/.cache/agent-sous-charge/seances/marches-h100-20261109-1405/` (dont `resume.txt`, et les journaux de chaque marche). Réglage commun : 4 096 tokens par lot, 32 séquences, délai d'outil de 300 ms, robots IA, développement. Chiffres recomptés par l'orchestrateur sur les journaux bruts, à la définition du protocole (clients arrivés pendant la fenêtre) : identiques à l'analyse de la séance.
> **Repérage, pas mesure officielle** : une seule séance, et le protocole n'est pas encore gelé.

## Résultats

| Marche | Débits joués (clients/min), tour p95 | Limite à 10 s | Gain sur la référence | Prédiction écrite avant (E3 v6) |
|---|---|---|---|---|
| **1. Référence** | 24 : 9,14 s (validé) ; 28 : 10,09 s (rejeté) | **1 657 clients/h** | 1 | 1 789 (1 588 à 2 032) : dans la fourchette, 7 % sous le centre |
| **2. Conversations gardées sur l'hôte**, connecteur simple, 200 Gio | 41 : 8,31 s (validé) ; 53 : 11,47 s ; 66 : 18,74 s | **2 845 clients/h** | **×1,72** | ×2,03 (pour 400 Gio et le connecteur natif) : plus bas que prévu |
| **3. Préfixe plus long** (gabarit, outils figés) | 41 : 7,16 s ; 49 : 7,96 s ; 60 : 8,72 s (rejeté pour une panne de l'instrument, à rejouer ; toutes les autres conditions tenues) | **au-delà de 3 600 clients/h** (non atteinte) | **au moins ×2,17** | ×1,91 : dépassé |
| **4. Les deux** (gabarit + hôte, **400 Gio**, voir plus bas) | 66 : 7,82 s (validé) ; puis le moteur de charge a planté au palier 75 | **au-delà de 3 960 clients/h** (non atteinte) | **au moins ×2,39** | ×2,79 |

Qualité :
- **Au calme** : référence 18/20, gabarit **20/20** (deux tâches gagnées, aucune perdue sur les 20 communes : l'astérisque du gabarit est levé pour la qualité).
- **Sous charge** : 90 à 92 % de dossiers bien traités à tous les paliers validés, 0 raccroché, 3 à 7 actions graves par palier.
- **Préfixe partagé** : 3 545 tokens à la référence, **5 578** avec le gabarit (préremplis par conversation : 2 954, puis 920).

## Incidents de la séance
1. **Gabarit inactif au premier passage de la marche 3** (trouvé par E2 sur `prefixe.json`) : vLLM passait en format de contenu « openai » à cause d'une boucle du gabarit, et la coupe au marqueur `<session>` n'était jamais faite. Correction en direct par l'orchestrateur (`--chat-template-content-format string`), puis relance de la séance à partir de la marche 3 ; les marches 1 et 2 sont gardées.
2. **Taille de l'hôte** : à la relance manuelle, les réglages d'environnement (`HOTE_GIO=200` et les seuils) n'ont pas été repris. La marche 4 a servi avec **400 Gio** au lieu de 200, et ne se compare donc pas strictement à la marche 2. Cause à trouver (E2).
3. **`/dev/shm` de 125 Gio** seulement : connecteur simple au lieu du natif, aux deux marches avec hôte.
4. **Moteur de charge planté** au palier 75 de la marche 4 (`asyncio.CancelledError`, « Cancelled via cancel scope », dans `_vidange`) : les paliers 75 et 90 n'ont pas été mesurés.
5. Le partage de connexion du Mac a coupé vers 14:40 : les flux continus ont tout rattrapé, et aucune donnée n'a été perdue.

## Ce que ça dit
- Le recalcul du contexte était bien le premier poste : chaque marche qui l'attaque fait gagner gros. Le préfixe plus long, sur cette carte, fait mieux que le cache sur l'hôte (au moins ×2,17 contre ×1,72).
- Avec les deux marches, la carte tient au moins 66 clients par minute, à un tour p95 de 7,8 s : la vraie limite est plus haute, à mesurer en tête de la séance suivante (base des marches 5 à 7, débits 79/min et au-dessus).
