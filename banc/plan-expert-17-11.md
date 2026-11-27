# Plan de fin, version « expert », 17/11/2026 (orchestrateur, avant revue de Codex)

> Demande d'Amir : « améliore encore ton plan… think about what a top expert in this field would do ». Principes
> imposés (mémoire « observabilité maximale ») : mesurer où passe le temps avant d'optimiser ; toute la donnée gardée ;
> ne réécrire (Rust, sur mesure) que la pièce que le profil accuse.

## 0. La mesure qui compte
- **Clients/h servis dans les critères** (tour p95 < 10 s, 1er token p99 < 2 s, pannes, qualité ≤ −3 points), sur une
  H100, et **coût par 1 000 conversations réussies** (carte seule, et carte + robots), comparé au prix d'une API hébergée.
- Officiel acquis : 31B ×7,6 (10 495/h) ; v9 en cours : 26B distillé ×2, au moins 314/min validés sur A (18 840/h).

## 1. Modèle analytique d'abord (gratuit) : où est le plafond physique ?
Ce qu'un expert fait avant toute séance : une « roofline » du montage réel.
- Par token du 26B-A4B : ≈ 4 Md de paramètres actifs, soit ≈ 8 GFLOP ; FP8 sur H100 ≈ 990 TFLOP/s crête dense
  → plafond calcul ≈ 100 k tokens/s ; lecture des poids des experts actifs par pas (batch) → plafond mémoire ;
  attention sur ~6 300 tokens de contexte, fenêtre glissante comprise.
- Trafic mesuré : ≈ 6,5 appels par conversation, ≈ 240 tokens neufs et ≈ 50 générés par appel (MTP 3,4 tokens/pas).
- Comparer le débit de tokens réellement atteint au genou (≈ 300/min) à ces plafonds → **l'efficacité** du montage.
  Si on est à 15–25 % du plafond calcul, le goulot est ailleurs (CPU, lancements de noyaux, ordonnancement).

## 2. Observabilité complète (séance de clôture, ≤ 6 $)
- **Traçage de bout en bout** de chaque tour (spans) : client → routeur → frontal API → file du moteur → préremplissage
  → pas de décodage → flux → outils MCP → robot ; vérification par la loi de Little.
- **CPU de chaque processus** chaque seconde (frontaux, EngineCore des deux instances, routeur, générateur, sondes).
- **Profil Python** (py-spy) des EngineCore et d'un frontal : flamegraph et top des fonctions.
- **Chronologie GPU** (nsys 20–30 s au genou) : trous entre noyaux, temps de lancement, **couverture des graphes CUDA**
  (si les tailles de lot réelles ou le MTP sortent des graphes capturés, le moteur repasse en mode « eager » et le CPU
  devient le goulot : vérification d'expert numéro un), part du MoE et de l'attention.
- **Banc du moteur seul** : rejeu du trafic enregistré directement sur une instance puis sur deux, sans routeur ni
  agent : sépare la capacité du moteur de celle de notre instrument.
- **Instrument** : retard du générateur, CPU du générateur ; s'il tarde, le dédoubler (plusieurs processus) avant de
  conclure quoi que ce soit sur le modèle.
- Export par palier (séries horodatées) → tableau de bord ; coût propre de la collecte mesuré.

## 3. Leviers, dans l'ordre que le profil décidera
| Si le profil montre… | Leviers (du moins cher au plus cher) |
|---|---|
| CPU d'un EngineCore à 100 %, GPU sous-occupé | ordonnancement asynchrone si vLLM 0.32 l'a ; tailles de graphes CUDA alignées sur les lots réels ; moins de journalisation ; 2 frontaux API ; puis 3e instance (poids 4 bits ou cache FP8 pour la place) ; SGLang (ordonnanceur à recouvrement) |
| Frontal API ou routeur à 100 % | plusieurs frontaux ; routeur réécrit (Rust/Go) ou multi-processus |
| GPU plein (calcul) | MTP 4 ; noyaux MoE adaptés ; budget de préremplissage |
| Mémoire/attention | cache FP8 réparé ; fenêtre ; moins de tokens par appel (agent) |
| Générateur en retard | générateur multi-processus ou en Rust (instrument, pas système) |

Chaque levier : A/B entrelacé sur la même machine, deux passages, intervalle sur le genou ; gagnant seulement si ≥ 15 %
sans perte de 1er token ni de qualité.

## 4. Le vrai plafond, puis la clôture
- Extension au-dessus de la grille v9 (robots au-delà de 33 appels/s, 345–400/min) sur le meilleur montage.
- Une seule confirmation officielle si un levier gagne ≥ 15 % ; sinon publication de la v9.
- Livrables : compte rendu, tableau de bord de toutes les séances, coût par 1 000 conversations, vidéo.
