# BROUILLON de page de dépense : campagne officielle v10 (22/11/2026)

> **BROUILLON. Rien n'est loué, rien n'est accordé.** Ce n'est pas la page de dépense : elle sera écrite quand le
> gagnant, son palier revendiqué P et la forme seront connus, puis soumise au oui écrit d'Amir. Tous les montants sont
> **projetés** depuis des durées et des coûts mesurés (sources ci-dessous), calculés par `charge.campagne_v10 devis`
> (testé). Protocole : `banc/protocole-v10-brouillon.md`. Forme : `banc/fiche-decision-forme-v10-22-11.md` (option 2
> recommandée, en attente du choix d'Amir). Relu : `banc/relecture-v10-sol-22-11.md` (Sol) et
> `banc/relecture2-v10-opus-22-11.md` (contradicteur Opus indépendant).

## 1. En une ligne

**26B vers 615/min : environ 46 $ attendus en forme 2 (22 $ en forme 3, 71 $ en forme 1). LFM2 vers 1 000/min :
environ 69 $ en forme 2 (33 $ en forme 3, 107 $ en forme 1).** Les robots font 79 à 88 % de la note. Le plafond
mécanique proposé (§ 5) borne la dépense à 91 $ (26B) et 133 $ (LFM2) en forme 2, quoi qu'il arrive.

## 2. Les durées et les prix, d'où ils viennent

| Élément | Valeur | Source |
|---|---|---|
| Ouverture de l'atelier (location à « ATELIER OUVERT », test de chaleur compris) | 25,4 min | mesuré le 21/11 (plafond-epinglage) |
| LFM2 brut installé en fond ; fusion de l'adaptateur LFM2 | 3,3 min ; 5 min | mesuré le 21/11 ; **estimé** (pod/page-depense-sft-lfm2.md, la location 1 le mesure) |
| Démarrage du service : 26B (2 instances) ; LFM2 (3 instances) | 6,2 min ; 4 min | mesurés le 21/11 |
| Contrôles du service | 1 min | estimé |
| Calme de 360 conversations | 5,3 min, 0,155 $ de robots | mesuré le 17/11 (campagne v9) |
| Calme ciblé (60 occasions : 45 conversations par machine, 90 en forme 3) | 0,7 min et 0,02 $ par machine (1,3 min et 0,04 $ en forme 3) | proportionnel au calme v9 |
| Rampe de capacité des robots | 5 min ; 0,83 $ jusqu'à 1,3 × le besoin de 615/min, 1,35 $ pour 1 000, 1,56 $ pour 1 150 | 0,085 m$ par appel mesuré le 17/11 (0,448 $ pour 5 271 appels) ; inscrite au registre des robots |
| **Un palier officiel, moyenne** | **36,1 min** de carte et d'arrivées | mesuré le 17/11 sur les 11 paliers v9 : 8 de 30,4 à 31,5 min, 3 longs (46,8, 55,1 et 55,1 min ; vidage long, les arrivées de maintien continuent) |
| **Un palier officiel, le plus long** | **55,1 min** | p299 de A (16 328 conversations, 6,80 $ de robots) et p328-r1 de B (17 913, 7,48 $) |
| **Robots par conversation** | **0,417 m$** | mesuré le 17/11 : 0,408 à 0,417 m$ sur les 11 paliers v9 (champ `cout_usd` de nos journaux) |
| Copie vérifiée et destruction ; marge d'incident | 5 min ; 10 min | mesuré le 21/11 (≈ 2 min, comptées 5) ; règle des pages de l'atelier |
| Prix d'une H100 SXM | 1,75 $/h (1,59 à 1,97 vus) | v9 : 1,97 et 1,83 ; 21-22/11 : 1,59 à 1,90 ; location 1 : 1,593 |

Un palier moyen coûte donc, en robots : **9,26 $ à 615/min**, **15,05 $ à 1 000/min** ; un palier long, 14,13 $ et
22,98 $. La méthode de la fiche de décision (25 min d'arrivées à 0,43 m$ : 6,61 $ à 615/min) sous-estime : dans nos
journaux v9, les arrivées courent aussi pendant le vidage.

## 3. Le chiffrage, par gagnant et par forme (1,75 $/h ; entre crochets, à 1,59 et 1,97 $/h)

Paliers à 15 % sous P (et 15 % au-dessus en forme 1). Trois cas par machine :
- **attendu** : chaque palier joué une fois, durée moyenne (36,1 min) ;
- **deux rejeux de P** : plus deux rejeux de l'instrument au palier P ;
- **pire permis** : ce que les scripts autorisent (chaque palier joué trois fois, en durée longue). Ce cas n'est pas
  atteignable sous le plafond du § 5 : il dit seulement ce que le plafond arrête.

### 26B, P = 615/min

| Forme | Paliers | Attendu | dont cartes / robots | Minutes de carte A / B | Deux rejeux de P | Pire permis |
|---|---|---|---|---|---|---|
| 1 : 3 paliers × 2 machines | 523, 615, 707 | **70,9 $** [69,7 à 72,5] | 13,0 / 57,8 | 167 / 280 | 114,2 $ | 303,6 $ |
| **2 : 2 paliers × 2 machines** | 523, 615 | **46,2 $** [45,3 à 47,4] | 9,9 / 36,3 | 131 / 208 | 89,5 $ | 191,4 $ |
| 3 : 2 paliers × 1 machine | 523, 615 | **22,0 $** [21,6 à 22,5] | 3,8 / 18,2 | 131 / 0 | 42,6 $ | 90,8 $ |

### LFM2 entraîné, P = 1 000/min (exemple : sa vitesse n'est pas encore mesurée)

| Forme | Paliers | Attendu | dont cartes / robots | Minutes de carte A / B | Deux rejeux de P | Pire permis |
|---|---|---|---|---|---|---|
| 1 : 3 paliers × 2 machines | 850, 1 000, 1 150 | **107,2 $** [106,0 à 108,9] | 13,4 / 93,8 | 173 / 286 | 173,7 $ | 464,4 $ |
| **2 : 2 paliers × 2 machines** | 850, 1 000 | **69,0 $** [68,1 à 70,3] | 10,2 / 58,8 | 137 / 214 | 135,5 $ | 290,9 $ |
| 3 : 2 paliers × 1 machine | 850, 1 000 | **33,4 $** [33,0 à 33,9] | 4,0 / 29,4 | 138 / 0 | 65,6 $ | 140,6 $ |

Forme 2 pour LFM2 à d'autres P (attendu) : 66,8 $ à 963/min, 75,2 $ à 1 107/min. « B décalée » (B louée quand A commence
ses paliers) retire environ 1,1 à 1,3 $ de carte.

## 4. Ce que le chiffrage ne contient pas

- Une machine refusée au test de chaleur ou au manifeste, puis relouée (la v8 a demandé six locations pour une paire saine).
- Une attente de B plus longue que la grille de A (en v9 : ≈ 5 h, ≈ 9 $).
- La séance « gagnant » qui fixe P (autre page, 4 à 12 $ selon `banc/plan-strategique-22-11.md`).
- La relecture des alertes sémantiques (du temps, pas de l'argent).
- Pour LFM2 : la fusion de l'adaptateur n'est pas encore mesurée ; l'atelier installe aussi le 26B (son tokenizer sert à
  convertir le rejeu), compté dans l'ouverture ; le palier vient d'un rejeu qui n'est pas le trafic vivant.
- La capacité des robots au débit visé n'a jamais été mesurée au-delà de 33,12 appels/s (v9) : il en faut 62 à 615/min
  et 101 à 1 000/min avec la marge. Si elle manque, la machine s'arrête proprement avant tout palier.
- Le registre des robots (un fichier sous verrou, deux écritures par appel) a tenu **119,5 appels réglés par seconde** (`outils/banc_registre_robots.py`)
  sur le Mac le 22/11 (8 processus, attente du verrou p50 29 ms, p99 182 ms, Mac à une charge moyenne de 240) : assez pour
  615/min avec la marge, juste pour 1 000/min ; à relever sur la machine à la première minute du premier palier.

## 5. Le plafond mécanique proposé (à écrire dans la vraie page)

- **Robots** : `ROBOTS_PLAFOND_V10_USD` par machine (80 $ au plus, refus au-delà), tenu avant chaque appel
  (`charge/budget_robots.py`) ; la rampe ne part que si le reste paie son propre plafond de 2,5 $, et son coût est inscrit
  au registre. Un palier ne part que si le reste paie son estimation : un palier **long** au coût mesuré, plus 10 %
  (`charge.campagne_v10 admissible` : 15,54 $ à 615/min, 25,27 $ à 1 000/min). Un palier plus cher voit ses derniers
  appels refusés (pannes de l'instrument), jamais une dépense au-delà du plafond. Proposé (`plafond_robots_par_machine_usd`
  du devis : l'attendu plus l'estimation d'un passage de P, arrondi au-dessus) : **34 $ pour le 26B, 55 $ pour LFM2 à
  1 000/min** en formes 2 et 3 ; 45 $ et 73 $ en forme 1. Ce plafond paie **un** rejeu de P, pas les deux que les scripts
  permettent : un second rejeu, s'il ne tient plus, n'est pas joué (« budget des robots »), c'est dit.
- **Cartes** : `pod/louer_vast.py --seance x30 --sans-robots --plafond-seance P` (la réserve chez Vast ne compte pas les
  robots, payés chez OpenRouter). Pour deux rejeux de P à 1,97 $/h, plus la réserve de trafic et de disque (≈ 1,65 $) :
  A ≈ 203 min, **9 $** ; B ≈ 352 min, **14 $** (formes 2 et 3) ; forme 1 : 10 $ et 16 $. L'atelier coupe la machine à son
  plafond (échéance absolue) ; un palier n'est admis que s'il finit avant la fermeture (57 min de reste exigées).
- **Au pire, mécaniquement** : forme 2, 26B 2 × 34 + 9 + 14 = **91 $** ; LFM2 à 1 000/min 2 × 55 + 9 + 14 = **133 $**.
  Forme 3 : 34 + 9 = **43 $** et 55 + 9 = **64 $**. Forme 1 : 2 × 45 + 10 + 16 = **116 $** et 2 × 73 + 10 + 16 = **172 $**.

## 6. Le crédit et le dépôt

À relire le jour même par l'API. Chez Vast, il faut au moins la somme des plafonds de carte (23 $ en forme 2) ; chez
OpenRouter, au moins la somme des plafonds des robots. Les montants exacts à déposer seront dans la vraie page.

## 7. Ce qui doit être vrai avant d'écrire la vraie page

Gagnant et P connus (séance « gagnant ») ; forme et jeu final choisis par Amir ; protocole v10 gelé (empreinte), graine
tirée (empreinte commitée) ; répétition à sec verte (`pod/campagne-v10-a-sec.sh`) ; relecture « bon pour le gel » ;
capacité des robots prouvée au débit visé ou acceptée comme risque d'arrêt propre.
