# Page de dépense : MTP sans FP8 et agent allégé (Gemma 4 31B, H100)

> Écrite le 10/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md). Projet : environ 60 $ dépensés sur 200 $ avant cette séance (GPU environ 42 $, robots par OpenRouter 18,14 $).

## 1. Ce qu'on achète (`pod/marches4-h100.sh`, `banc/kernel-plan.md` §2.12)
Base de toutes les marches : gabarit, hôte à 400 Gio, 4 096 tokens par lot, 64 séquences, moteur `"video":0` (cache de compilation vidé), sans FP8.
1. Moteur : contrôle court (santé, palier à 104/min) et accords.
2. **MTP** : rejeu forcé contre le moteur (avec `ninja`), jugé par `marges` ; paliers 130, 145 et 160/min.
3. **Agent allégé** (`BANQUE_VARIANTE=allege`) : 90 conversations au calme comparées au moteur (astérisque), puis 135, 150 et 165/min.
4. **Les deux** : 175, 190 et 210/min.
Robots répartis entre OpenAI, Azure et Amazon Bedrock au-dessus de 100/min.

## 2. Les prédictions, écrites avant (E3 v13)
Moteur 6 454 (mesuré 6 455 la nuit précédente) ; **MTP 9 674** (×1,50) ; **agent allégé 9 737** (×1,51) ; **les deux 12 706** (×1,97).

## 3. Le coût, plafonné
- Carte : Vast, H100 SXM conforme la moins chère, plafond de 2,80 $/h ; environ 5 h, **minuterie à 5 h 30** : 12 $ prévus, 13 $ au plus.
- Robots : environ 25 000 conversations, soit environ 10 $.
- **Plafond de la séance : 23 $.** Crédits : Vast 37,81 $ ; OpenRouter 26,22 $ sur le compte (clé : 18,14 $ sur une limite de 50 $).

## 4. Conditions avant de louer
- [x] Séance scriptée par E2, répétition à sec 30/30 et tests verts chez E2 (rejeu forcé réel jusqu'au chargement, variante de l'agent par notre moteur de charge).
- [x] Prédictions commitées avant la séance (section 2).
- [x] Tests et répétition relancés par l'orchestrateur sur master (en cours au moment de louer).
- [x] Réseau du Mac et crédit OpenRouter vérifiés juste avant de louer.
