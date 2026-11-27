# Page de dépense : la campagne officielle v9 (26B-A4B ×2 + agent maxi, deux H100)

> Écrite le 17/11/2026 par une session de travail pour l'orchestrateur (mode automatique, CLAUDE.md). Budget : plafond
> de 260 $ (16/11 au soir). Dépensé avant : environ 195 $ à la fin de la campagne v8, plus la séance de distillation en
> cours (15 $ au plus) : **à relever au lancement**. Rien n'est loué tant que les cases du § 5 ne sont pas cochées.

## 1. Ce qu'on achète (`banc/PROTOCOLE.md`, bloc v9 en tête)
Deux H100 SXM chez Vast, sur **deux machines différentes**, lancées ensemble et **décalées sans chevauchement des
grilles** : A joue sa grille dès qu'elle est prête ; B prépare tout puis attend le feu vert que le Mac pose quand A a fini.
Tâches de **test**, robots en direct (GPT-6 Luna par OpenRouter, fournisseurs figés), graine officielle v9 tirée au
dernier moment pour les paliers, graine v8 (révélée) pour le calme. Sur chaque machine (`pod/campagne26-h100.sh`) :
- poids du 26B (52 Go, HTTP simple), tête MTP ; si le protocole les retient, **les poids distillés** refondus sur place
  depuis l'adaptateur de la séance de distillation (voie A, environ 10 min) ;
- **deux instances** de vLLM sur la carte derrière le routeur (FP8 à la volée, MTP 3, gabarit figé, rétention 32,
  4 096 × 64, 0,47 de la carte et 200 Gio d'hôte chacune), **agent maxi** ;
- qualité au calme : 90 tâches de test × 4 passages (360), appariée sur le Mac aux deux calmes v8 de la référence ;
- capacité des robots juste avant la grille : rampe jusqu'à 1,3 × le besoin du plus haut débit, arrêtée au premier palier
  raté ; puis la grille v9 (7 débits de 0,85 à 1,15 L, départ au centre), paliers officiels de 37 min.

**La référence n'est pas rejouée** (1 382 et 1 385/h en v8) : le Mac vérifie avant tout lancement qu'elle est encore
celle que rend le code (`charge.campagne_v9 identite`) ; c'est environ 8 $ de carte et 2 $ de robots évités.

Commandes :
1. `python -m charge.calendrier tirer --nom officielle-v9`, empreinte dans `banc/graine-officielle-v9.txt`, commit ;
2. `python pod/louer_vast.py --seance campagne` (A), puis `--seance campagne --exclure-machines <machine de A>` (B) ;
3. `bash pod/campagne26-h100-mac.sh --nom campagne26-h100-<date> --cle ~/.ssh/runpod_ed25519 --a "vast …" --b "vast …"`
   et, si les poids distillés sont retenus, `--adaptateur ~/.cache/agent-sous-charge/seances/distillation-26b-<date>/entrainement`.

## 2. Les prédictions, écrites avant
- **Finale, par machine : 20 000 à 25 000 clients/h** (333 à 417/min), soit **×14 à ×18** sur 1 385/h. Appuis : au moins
  22 200/h en rejeu pour le 26B ×2 sans l'agent maxi (370/min validés, 462 effondré) ; l'agent maxi fait 27 % d'appels
  en moins ; mais la v8 a perdu 12 à 15 % entre le repérage et le test en direct.
- **L'instrument peut plafonner** : 40 à 60 appels de robot par seconde sont nécessaires, la v8 n'en a mesuré que 30 (tenus).
  Probabilité d'un chiffre « au moins X, limitée par l'instrument » : environ 1 sur 3.
- **Qualité au calme** : 26B d'origine avec l'agent maxi 310 à 325/360 sur le test (la règle des 3 points contre 332-333
  peut tomber, surtout sur la moitié indépendante) ; distillé 320 à 335/360.
- Écart entre les deux machines : sous 10 %.

## 3. Le coût, chiffré (GPU 1,8 $/h ; robots 0,43 m$ par conversation, mesurés en v8)
Un palier officiel fait arriver environ 25 min × le débit en conversations (chauffe 10 min et fenêtre 15 min), soit 8 300
à 10 400 conversations au centre, **3,6 à 4,5 $ de robots par palier**.

| Poste | Bas (2 paliers par machine) | Prévu (3 paliers, L = 375) | Haut (4 paliers, L = 417) |
|---|---|---|---|
| Carte A (préparation 1 h 10, grille, fin 15 min) | 2 h 40 | 3 h 15 | 4 h 15 |
| Carte B (attend la grille de A, puis la sienne) | 3 h 55 | 5 h 05 | 6 h 45 |
| **Cartes** (1,8 $/h) | **11,9 $** | **15,0 $** | **19,8 $** |
| Robots des paliers (deux machines) | 14,7 à 18,4 $ | 25,4 $ | 38,6 $ |
| Robots du calme (720) et des deux rampes de capacité | 1,7 $ | 1,7 $ | 1,7 $ |
| **Total** | **≈ 28 $** | **≈ 42 $** | **≈ 60 $** |

- Au pire théorique (minuteries de 6 h et 8 h plus 40 min chacune à 2,05 $/h, 4 paliers et 2 rejeux de l'instrument
  par machine) : environ 31 $ de cartes et 61 $ de robots. Ce pire n'est pas couvert par le budget (voir § 4).
- La voie B de la distillation (adaptateur perdu : nouvelle distillation sur une machine) ajouterait 3 h à 4 h 45 et
  environ 7 à 11 $, avant le gel.

## 4. Le plafond et le budget
- **Plafond proposé de la campagne : 55 $.** Avec environ 204 $ dépensés avant (195 $ + la distillation, à relever) :
  **environ 246 $ prévus, 264 $ au haut de la fourchette**, au-dessus du plafond de 260 $ de 4 $.
- Donc, avant de louer : si le relevé dépasse 205 $, ou si L_FINALE dépasse 400/min (paliers plus chers), **demander à
  Amir un montant précis** (règle du budget : au-delà de 260 $, nouveau oui écrit), par exemple 20 $ de plus.
- Point à Amir au passage de 250 $ (règle des 25 $).
- Crédits nécessaires : Vast au moins 32 $ (le pire des cartes) ; OpenRouter au moins 45 $ sur le compte.

## 5. Conditions avant de louer (l'orchestrateur coche)
- [x] Répétition à sec relancée sur le commit du gel (47/47, 17/11, 8 h 27 ; `~/.cache/agent-sous-charge/a-sec-campagne26/20261117-082732`) : `bash pod/campagne26-h100-a-sec.sh`, tous les contrôles passés.
- [x] Tests verts (`charge/tests`, `outils`).
- [x] `L_FINALE` fixé (285 ; `mesures/mise-au-point-26b-17-11.md`) par la mesure de rejeu du trafic naturel (genou × 0,95) et `GABARIT_26` (actuel ou corrigé)
      tranché, tous deux inscrits dans le protocole par la mise au point (`pod/mise-au-point-26b-mac.sh`,
      `pod/page-depense-mise-au-point-26b.md`).
- [x] Distillation lue (3ffd0058… ; `mesures/distillation-26b-17-11.md`) : `ADAPTATEUR_26_SHA256` écrit dans le protocole (« aucun », ou l'empreinte de l'adaptateur retenu
      par la règle du point 1) ; l'adaptateur et le `fusion.json` de la séance présents sur le Mac.
- [x] Gel (commit 3df87de, sha256 af21be23… dans `banc/empreinte-protocole-v9.txt`, 5c7ce32) : le commit qui porte la v9 remplie, et son empreinte (`shasum -a 256 banc/PROTOCOLE.md`) dans
      `banc/empreinte-protocole-v9.txt`, publiés avant la première mesure.
- [ ] Graine officielle v9 tirée au dernier moment (48 h au plus), empreinte commitée dans `banc/graine-officielle-v9.txt`.
- [x] Identité de la référence v8 (IDENTIQUE au 17/11, 8 h 50) : « IDENTIQUE » (le Mac la vérifie ; les journaux v8 doivent être dans `~/.cache`).
- [ ] Carte saine sur chaque machine louée, contrôlée avant le lancement (température au repos, ralentissement thermique
      cumulé : la leçon d'A3).
- [ ] Crédits relevés (Vast, OpenRouter), dépense du projet relevée, montant demandé à Amir si le § 4 l'exige ; séance de
      distillation finie, sa machine détruite et vérifiée (0 instance).
