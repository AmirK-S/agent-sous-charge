# Page de dépense : les marches 5 à 7 de Gemma sur H100 (moteur, FP8, MTP)

> Écrite le 09/11/2026 au soir par l'orchestrateur, en mode automatique (CLAUDE.md). Projet : environ 31 $ dépensés sur 200 $ avant cette séance.

## 1. Ce qu'on achète (`pod/marches2-h100.sh`, `banc/kernel-plan.md` §2.7 à §2.8)
Sur la base gabarit + hôte (400 Gio si le conteneur a plus de 500 Gio, sinon 200 Gio) :
1. **Base** : santé, 200 conversations enregistrées avec leurs tokens (pour le rejeu forcé), paliers 86, 96 et 111/min.
2. **Moteur** (`"video":0`) : santé à 4 096 et 2 048 tokens par lot, palier 83/min.
3. **Cache FP8** : accord glouton, 90 conversations au calme, paliers 119, 133 et 154/min, puis **rejeu forcé** d'E3 contre la base (astérisque de qualité, protocole §8).
4. **MTP** (décodage spéculatif par la tête `gemma-4-31B-it-assistant`) : accord glouton, paliers 212, 236 et 274/min, acceptation lue dans les métriques.

## 2. Les prédictions, écrites avant (E3 v9, commit 2930939)
Base **6 041 clients/h** (de 4 803 à 6 737) ; moteur 6 346 ; FP8 **9 089** ; MTP **13 731** (au plafond de 32 séquences). E3 v10 signale un risque sur le préremplissage FP8 des têtes de 256 : ×1,31 au lieu de ×1,34 au pire.

## 3. Le coût, plafonné
- Carte : Vast, H100 SXM conforme la moins chère (2,37 $/h au Japon), plafond de 2,80 $/h ; environ 4 h 50, **minuterie à 5 h 30** : 11,50 $ prévus, 13 $ au plus.
- Robots : environ 22 000 conversations à 0,0004 $, soit environ 9 $ (capacité mesurée par E2 : 25 appels/s chez OpenAI).
- Arrêt sans copie confirmée : disque gardé à environ 0,03 $/h, 48 h au plus.
- **Plafond de la séance : 25 $.** Crédits : Vast 53,47 $, OpenRouter 39,73 $.

## 4. Conditions avant de louer
- [x] Séance scriptée par E2, répétitions à sec passées chez E2 (27/27 pour les marches), moteur protégé d'une coupure MCP, réglages persistants, rejeu d'un palier gêné par l'instrument, verrou des répétitions.
- [x] Tests relancés par l'orchestrateur (99 verts) ; sa répétition à sec tournait encore au moment de louer (E2 l'avait passée sur le même code).
- [x] Prédictions commitées avant la séance (section 2).
- [x] Réseau du Mac vérifié juste avant de louer (lent, mais joignable ; batterie à 98 %). Offre retenue : Japon, 2,30 $/h.
