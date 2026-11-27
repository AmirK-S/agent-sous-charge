# Page de dépense : plafond relevé à 64 séquences, puis moteur, FP8 et MTP rejoués (Gemma 4 31B, H100)

> Écrite le 10/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md). Projet : environ 38 $ dépensés sur 200 $ avant cette séance.

## 1. Ce qu'on achète (`pod/marches2-h100.sh` au réglage d'E3 v11, `banc/kernel-plan.md` §2.10)
Base gabarit + hôte (400 Gio), **`--max-num-seqs 64`** : base (92, 100, 110/min) ; moteur `"video":0`, cache de compilation vidé avant (95, 104, 114) ; FP8 (93, 101, 115) puis rejeu forcé contre la base (preuve de l'astérisque) ; MTP (185, 200, 222) et preuve de son accord contre le FP8.

## 2. Les prédictions, écrites avant (E3 v11)
Base **6 545 clients/h** ; moteur 6 545 à 6 942 ; FP8 **6 738** ; MTP **13 316**.

## 3. Le coût, plafonné
- Carte : Vast, H100 SXM conforme la moins chère (2,23 à 2,37 $/h au Japon), plafond de 2,80 $/h ; environ 5 h 10, **minuterie à 5 h 40** : 12 $ prévus, 13,50 $ au plus.
- Robots : environ 18 000 conversations, soit environ 7 $.
- **Plafond de la séance : 22 $.** Crédits : Vast 48,26 $, OpenRouter environ 35 $.

## 4. Conditions avant de louer
- [x] Séance scriptée par E2 au réglage d'E3 v11, répétition à sec et tests verts chez E2 (vrai `rejeu_force.py` jusqu'au chargement de sa configuration).
- [x] Prédictions commitées avant la séance (section 2).
- [x] Tests et répétition relancés par l'orchestrateur sur master (en cours au moment de louer ; E2 les avait passés sur le même code).
- [x] Réseau du Mac vérifié juste avant de louer.
