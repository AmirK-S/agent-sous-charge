# Page de dépense : le repérage avant le gel du protocole v7 (Gemma 4 31B, H100)

> Écrite le 10/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md). Projet : environ 78 $ dépensés sur 200 $ avant cette séance.

## 1. Ce qu'on achète (`pod/reperage-gel-h100.sh`, protocole v7 § 16.4 et § 16.4 bis)
Sur la configuration retenue (gabarit, hôte à 400 Gio, connecteur simple, 4 096 tokens par lot, 64 séquences, moteur `"video":0`, MTP), dans l'ordre fixé : (1) moteur de contrôle ; (2) **MTP seul**, grille 137 à 205/min ; (3) **`disable_eagle_block_drop`**, acceptation, rejeu sur 1 600 appels, grille 158 à 237 ; décision D1 ; (4) **agent allégé** : W3 sur 15 tâches × 4 graines × 2 bras, puis la grille du cumul ; décision D2 ; (5) **qualité au calme en 4 passages** (360 conversations contre 360 au moteur sans MTP) ; (6) **bras témoin** du rejeu. Règle d'arrêt des grilles : on joue d2, on monte tant que c'est validé, sinon on descend à d1.

## 2. Les prédictions, écrites avant (E3 v17)
MTP seul **10 243 clients/h** ; avec `disable_eagle_block_drop` **11 833** ; agent allégé + MTP **11 667** (mesuré le 10/11) ; les trois **13 077**.

## 3. Le coût, plafonné
- Carte : Vast, H100 SXM conforme (au moins 500 Gio de RAM de conteneur, protocole v7 B3), plafond de 2,80 $/h ; environ 4 h, **minuterie à 5 h** : 9 $ prévus, 14 $ au plus.
- Robots : environ 15 000 conversations, soit environ 6 $.
- **Plafond de la séance : 20 $.** Crédits : Vast 30,11 $ ; OpenRouter 15,81 $ sur le compte, recharge automatique de 50 $ sous 20 $ réglée par Amir, clé à 150 $ de limite.

## 4. Conditions avant de louer
- [x] Séance scriptée par E2 (grilles, D1 et D2 appliquées par le script), répétitions à sec et tests verts chez E2.
- [x] Protocole v7 relu par Fable, corrections intégrées (E3 v16) ; prédictions et grilles commitées (E3 v17).
- [x] Tests relancés par l'orchestrateur sur master (126 et 112 verts).
- [x] Réseau du Mac vérifié juste avant de louer (Mac sur batterie à 61 %, environ 7 h).
