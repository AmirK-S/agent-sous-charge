# Page de dépense : le repérage de la référence de Gemma sur H100

> Écrite le 09/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md). La location part une fois les conditions de la section 4 cochées, sans nouvel accord, dans le budget de 200 $ (environ 15 $ dépensés avant cette séance).

## 1. Ce qu'on achète
La capacité de référence de Gemma 4 31B sur une H100 SXM, avant toute optimisation (protocole v6 §6 et §10) :
1. **Le petit balayage écrit d'avance** : `--max-num-batched-tokens` ∈ {2 048, 4 096, 8 192} × `--max-num-seqs` ∈ {16, 32, 64} (valeurs d'E3, `banc/kernel-plan.md`), chacun mesuré par `vllm bench serve` sur notre profil réel ; règle de choix écrite d'avance : le plus grand débit parmi ceux dont le premier token p99 reste sous 2 s.
2. **L'escalier de paliers** sur le développement, avec les robots IA, à **33, 41 et 49 clients par minute**, et le débit interpolé où le tour p95 atteint 10 s.
3. Les relevés de la carte chaque seconde, et une trace Nsight Systems de 30 s au palier le plus haut, si l'image et le loueur le permettent.

## 2. La prédiction, écrite avant la séance (E3, commit bcb0d12)
**2 461 clients par heure** (fourchette de 2 277 à 3 024), soit 6,6 % de la limite physique (37 451 clients/h). Le balayage : aucun effet prédit pour `max-num-seqs` (la mémoire limite à environ 38 séquences actives), ±5 % au plus pour `max-num-batched-tokens`.

## 3. Le coût, plafonné
- Carte : Vast, H100 SXM conforme la moins chère au moment de louer (Japon à 2,37 $/h au relevé du matin), plafond de 2,80 $/h ; séance prévue de 2 h 15 à 2 h 45, **minuterie à 3 h** ; soit 5,50 à 6,50 $ prévus, 8,40 $ au plus.
- Robots : environ 2 500 conversations à 0,0004 $, soit environ 1 $, 1,50 $ au plus.
- **Plafond de la séance : 10 $.**

## 4. Conditions avant de louer
- [x] Séance scriptée et répétée à sec (`pod/reperage-h100.sh`, `bash pod/reperage-h100-a-sec.sh`, 17/17 chez E2), relancée par l'orchestrateur sur master.
- [x] Prédiction écrite et commitée avant la séance (section 2).
- [x] Clé Vast et crédit (26,13 $) ; crédit OpenRouter (environ 52,6 $).
- [x] Minuterie, manifeste, suivi minute par minute et destruction vérifiée, tous éprouvés sur une vraie H100 le 09/11.

## 5. La commande
`DEBITS`, `BALAYAGE_MBT`, `BALAYAGE_MNS` et `DUREE_MAX_MIN=180`, passés par `pod/louer-vast.sh --seance reperage --enchainer --env "…"`.
