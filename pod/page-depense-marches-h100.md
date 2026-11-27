# Page de dépense : la référence et les deux premières marches de Gemma sur H100

> Écrite le 09/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md). La location part une fois les conditions de la section 4 cochées, sans nouvel accord, dans le budget de 200 $ (environ 20 $ dépensés avant cette séance ; elle fait passer le seuil des 25 $ : point à Amir).

## 1. Ce qu'on achète (`banc/kernel-plan.md`, section 2.6 ; script `pod/marches-h100.sh`)
1. **La référence** : santé de la machine, 20 conversations au calme, paliers à 24 et 28 clients/min, avec le réglage retenu au repérage (4 096 tokens par lot, 32 séquences).
2. **Marche « cache sur l'hôte »** : `--kv-offloading-backend native`, taille **200 Gio** au lieu des 400 prévus (la machine annonce environ 258 Go de RAM réservés ; E3 : 200 Gio donnent l'essentiel du gain, 100 Gio seulement ×1,12). Paliers à 41, 53 et 66/min.
3. **Marche « gabarit »** (bloc session sorti du message système ; astérisque, le prompt change) : contrôle du préfixe, 20 conversations au calme, paliers à 41, 49 et 60/min.
4. **Les deux ensemble** : paliers à 66, 75 et 90/min.
Une marche s'arrête d'elle-même si une fenêtre dépasse 30 s au tour p95 ou dérive.

## 2. Les prédictions, écrites avant (E3 v6, commit 0ec58eb)
Référence **1 789 clients/h** (de 1 588 à 2 032) ; cache sur l'hôte **×2,03** (de ×1,96 à ×2,09) ; gabarit **×1,91** (de ×1,86 à ×1,96) ; les deux **×2,79**. Prédiction faite pour 400 Gio : à 200 Gio, le gain de l'hôte peut être un peu plus bas (à noter dans la comparaison).

## 3. Le coût, plafonné
- Carte : Vast, H100 SXM conforme la moins chère du moment (2,37 $/h au Japon le matin), plafond de 2,80 $/h ; environ 3 h 30 prévues, **minuterie à 4 h** : 8,30 $ prévus, 11,20 $ au plus.
- Robots : environ 10 000 conversations à 0,0004 $, soit environ 4 $.
- Arrêt sans copie confirmée (Mac hors ligne) : disque gardé à environ 0,03 $/h, 48 h au plus, soit 1,60 $ au pire.
- **Plafond de la séance : 15 $.**

## 4. Conditions avant de louer
- [x] Séance scriptée et répétée à sec (`bash pod/marches-h100-a-sec.sh`, 26/26 chez E2), la relance de l'orchestrateur sur master tournait encore au moment de louer.
- [x] Séance qui survit à un Mac hors ligne (`bash pod/hors-ligne-a-sec.sh`, 9/9), relancée par l'orchestrateur ; suivi qui empêche la mise en veille.
- [x] Prédictions commitées avant la séance (section 2).
- [x] 91 tests verts sur master.
- [x] Réseau du Mac vérifié juste avant de louer (partage de connexion d'Amir, 09/11 vers 14 h ; le Mac ne transporte que les journaux et les copies, quelques dizaines de Mo).
- [x] Crédits : Vast 21,05 $, OpenRouter environ 51,9 $.
