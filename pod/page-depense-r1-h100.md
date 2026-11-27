# Page de dépense : R1, recalage du rejeu sans robots et diagnostic au profileur (deux H100 en parallèle)

> Écrite le 10/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md). Projet : environ 98 $ dépensés sur 200 $ (plafond porté à 215 $ le 10/11 au soir) avant cette séance.

## 1. Ce qu'on achète (`pod/r1-h100.sh`, séance de diagnostic revue après Fable et la contre-vérification d'E3, `banc/plan-optimisation.md` § 8)
Deux machines en même temps (`bash pod/louer-vast.sh --seance r1`, B louée de préférence sur un hôte entier, `--preferer-hote-entier`) :
- **Partout** : débit réel du lien de l'hôte (`nvbandwidth` et copies épinglées en torch, 1 et 8 flux, dans les deux sens), `/dev/shm`, RAM ; à chaque palier rejoué, débit du lien lu dans les compteurs du connecteur, octets par séquence, histogrammes de vLLM (temps hors moteur par appel).
- **A** (environ 4 h 40, minuterie à 6 h) : recalage du moteur et de la finale en rejeu sans robots ; f1 (`--prefix-cache-retention-interval 32`, accords gloutons et rejeu forcé jugé par `marges`) ; **42,57 Gio de cache** (`--kv-cache-memory-bytes 45708258816`) ; `--max-num-seqs 32` ; banc des pas, chronométrage de la cascade, `nsys` et `ncu`.
- **B** (environ 4 h 20, minuterie à 5 h 30) : **FP8 du cache tel quel sous le MTP** (recalage court et qualité au calme sur 90 conversations) ; connecteur natif si `/dev/shm` ≥ 420 Gio ; MTP seul, agent allégé et cumul ; 200 conversations du robot hors scénario ; « finale + rétention 32 » ; `--api-server-count 2` en contrôle court.

## 2. Les prédictions, écrites avant
- Écart rejeu contre robots : 2 % au plus (plan § 1).
- Lien de l'hôte : environ 10 Go/s effectifs aujourd'hui ; demande de 23 à 37 Go/s à 197/min (E3, § 8).
- 42,57 Gio de cache : ×1,07 à ×1,15 (E3) ; FP8 du cache sous le MTP : ×1,15 (modèle v16) ; lien à 25 Go/s : ×1,06 à ×1,14 ; f1 : ×1,00 à ×1,02 tant que le lien bloque.
- Temps hors moteur : environ 0,29 s par appel en moyenne (E3, histogrammes du repérage).

## 3. Le coût, plafonné
- Cartes : Vast, H100 SXM conformes (au moins 500 Gio de RAM de conteneur), plafond de 2,80 $/h chacune ; environ 9 h de carte en tout : **20 à 22,50 $ prévus, 29 $ au plus** (les deux minuteries, 11 h 30).
- Robots : environ 0,25 $.
- **Plafond de la séance : 30 $.** Crédits : Vast 21,11 $ (relevé par l'API) : **insuffisant, la séance attend les 60 $ demandés à Amir** ; OpenRouter environ 55 $. Projet après la séance : environ 120 $ sur le plafond de 215 $.

## 4. Conditions avant de louer
- [x] Séance scriptée par E2 (`claude/r1-diagnostic`, f56c94f) ; répétition à sec chez E2 : R1 104/104.
- [x] Tests et répétition relancés par l'orchestrateur (167 et 143 tests verts, R1 104/104), puis fusion sur master.
- [ ] Crédit Vast au moins égal au plafond des cartes (29 $).
- [ ] Réseau du Mac vérifié juste avant de louer.
