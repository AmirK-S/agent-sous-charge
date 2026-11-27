# Page de dépense : la relance de la v10 (26B réparé v2, forme 3), après l'incident de l'instrument du 23/11

> Préparée le 23/11/2026 au soir par une session de travail, **rien n'est loué**. **≈ 12,6 $ attendus si 615 passe du
> premier coup ; 42 $ au plus tout compris** (plafond mécanique : 33 $ de robots chez OpenRouter, 9 $ de carte chez Vast,
> réserves comprises). Protocole : bloc v10 de `banc/PROTOCOLE.md`, **§ 8 amendé** (`banc/amendement-v10-relance-23-11.md`).
> Rapport de la première séance : `mesures/v10-23-11.md`. Chiffrage : celui de `pod/page-depense-v10.md`
> (`python -m charge.campagne_v10 devis 26b 615 --forme 3`), recoupé par la séance du 23/11.

**La question, en une phrase** : on rejoue la v10 telle quelle (même candidat, mêmes paliers, même porte), avec une
nouvelle graine, un instrument qui ne peut plus mesurer à vide quand la clé des robots est refusée, et la marge de cette
clé lue avant de louer ?

**Accord** : le go permanent de la v10 du gagnant (22/11 vers 17 h 40 : « la v10 du gagnant part sans nouveau go », ≈ 102 $
au pire) et le oui du 23/11 vers 15 h 35 (v10 du 26B en forme 3). Dépensé sur la v10 jusqu'ici : **13,93 $** (2,85 $ de
carte, 11,08 $ de robots facturés) ; avec cette relance, **≈ 26,5 $ attendus, ≈ 56 $ au pire**, dans les 102 $. **Aucun
dépôt nécessaire** : crédit Vast relu **11,91 $ le 23/11 à 19 h 20**, la part payée chez Vast est au plus 9 $.

## 1. Ce qu'on achète

Exactement la page v10 (`pod/page-depense-v10.md` § 1) : une H100 SXM chez Vast (hôte ≠ machine 154066), test de chaleur,
installation et fusion de l'adaptateur `b58c11fe…`, valeurs revérifiées, calme (graine v8), calme ciblé, porte
automatique, rampe des robots, 615/min puis 523/min si 615 est rejeté, copie et destruction vérifiées. Ce qui change :

| Ajout (amendement § 8) | Ce qu'il évite | Coût |
|---|---|---|
| Graine `officielle-v10-2` | rejouer des clients déjà écrits dans les journaux du 23/11 | 0 |
| Marge de la clé lue (Mac : avant et juste après la location ; machine : avant le calme, la rampe, chaque palier) | partir avec une clé qui ne paie pas le plafond (le 23/11 : ≈ 7,2 $ de marge au départ) | 0 |
| Garde des robots refusés (60 s) | 20 min de carte à vide | 0 |
| Classement « instrument » au-delà de 1 % de clients tombés | un palier tombé pour l'instrument écrit « rejete » | 0 |
| Refus de la clé (401, 402, 403) réglés à 0 $ au registre (un 429 reste au maximum) | 14,4 $ fantômes, 523/min non admis | 0 |

## 2. Les chemins et leur coût (1,46 $/h vu le 23/11 ; entre crochets à 1,75 et 1,97 $/h)

Durées et robots de la page v10, recoupés le 23/11 : préparation mesurée 47 min de la location au départ de p615 (39 +
5 de rampe prévus, plus l'attente du pilote) ; robots de p615 facturés 6,20 $ pour 16 182 conversations (0,38 m$ par
conversation, la page prévoit 0,41).

| Chemin | Paliers joués | Carte | Robots | **Total** |
|---|---|---|---|---|
| **Attendu : 615 validé** | 615 | 95 min, 2,32 $ | 10,28 $ | **12,6 $** [13,1 ; 13,4] |
| 615 rejeté, puis 523 | 615, 523 | 131 min, 3,20 $ | 18,16 $ | 21,4 $ [22,0 ; 22,5] |
| 615 instrument, rejoué et validé | 615, 615 | 131 min | 19,54 $ | 22,7 $ [23,4 ; 23,9] |
| 615 instrument, puis rejeté, puis 523 | 615, 615, 523 | 168 min | 27,41 $ | 31,5 $ [32,3 ; 32,9] |
| Robots refusés dès le départ du premier palier, clé épuisée (estimation) | 615 coupé après une série admissible d'au moins 60 s (5 refus, trous de 15 s au plus), à la ronde suivante de la garde (1 s) | ≈ 55 min, 1,34 $ | ≈ 1,0 $ | ≈ 2,4 $ |
| Robots refusés plus tard dans un palier (estimation) | ce palier coupé de la même façon ; des refus trop espacés ne le coupent pas (il finit, classé instrument au-delà de 1 % de clients tombés) | au plus le chemin joué jusque-là | ce qui a été joué | ≤ le chemin correspondant ci-dessus |
| Un travailleur du générateur muet 30 s | ce palier invalidé et arrêté, instrument | au plus le chemin joué jusque-là | ce qui a été joué | ≤ le chemin correspondant ci-dessus |
| Clé insuffisante au lancement (Mac) | aucun : machine détruite | ≈ 5 min | 0 | ≈ 0,2 $ |
| Porte fermée (arrêt avant la rampe) | aucun | ≈ 49 min | 0,20 $ | ≈ 1,4 $ |
| **Pire permis (plafond mécanique)** | ce que les plafonds paient | 9 $ | 33 $ | **42 $** |

## 3. Les plafonds mécaniques

- **Robots** : `ROBOTS_PLAFOND_V10_USD=33`, **remis à son plafond** (registre neuf sur la machine neuve), tenu avant chaque
  appel (`charge/budget_robots.py`) ; un refus de la clé (401, 402, 403) n'y compte plus (0 $), un 429 si. Admission des paliers inchangée
  (15,54 $ à 615, 13,22 $ à 523).
- **Clé OpenRouter** : `limit_remaining` ≥ reste du plafond + max(5 $, 20 %), soit **39,60 $ au départ**. Lue le 23/11 à
  19 h 28 : limite 200 $, **153,89 $ dépensés, 46,11 $ restants : tenu**.
- **Carte** : `--plafond-seance 9`, `--plafond 1.97` $/h, `--budget-min-min 204`, échéance de l'atelier ; inchangés.
- **Crédit Vast** : `--credit-min 9` ; relu 11,91 $ : tenu, aucun dépôt.
- **Projet** : ≈ 378,2 $ avant la v10, ≈ 392,1 $ après la séance du 23/11 ; cette relance l'amène à **≈ 404,7 $ attendus,
  ≈ 434,1 $ au pire**.

## 4. La limite de la clé à demander à Amir

**Aucune hausse n'est nécessaire au 23/11 à 19 h 28** : 46,11 $ restants pour 39,60 $ exigés ; la limite de 200 $ suffit
tant que la clé a dépensé moins de 160,40 $. Si la clé sert ailleurs d'ici la location, `--verifier` refuse et écrit la
limite à demander (dépense + 39,60 $, arrondie aux 5 $ du dessus ; par exemple **215 $** si la clé atteignait 175 $).
Pour garder la place d'une seconde relance sans revenir vers Amir : **235 $** (153,89 + 2 × 39,60, arrondi aux 5 $ du dessus).

## 5. Les commandes exactes (dans cet ordre, depuis master à jour, branche fusionnée)

```
python -m charge.calendrier tirer --nom officielle-v10-2     # au gel de la relance (déjà fait si banc/graine-officielle-v10.txt porte son empreinte)
ROBOTS_PLAFOND_V10_USD=33 bash pod/campagne-v10-mac.sh --verifier --graine officielle-v10-2 --adaptateur ~/.cache/agent-sous-charge/seances/reparation-26b-v2-20261123-0506.finale/seance/atelier/reparation/entrainement
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --sans-robots --plafond-seance 9 --plafond 1.97 --budget-min-min 204 --credit-min 9 --exclure-machines 154066 --nom campagne-v10-$(date +%Y%m%d-%H%M)
ROBOTS_PLAFOND_V10_USD=33 VAST_RACINE=https://cloud.vast.ai bash pod/campagne-v10-mac.sh --nom campagne-v10-<date> --graine officielle-v10-2 --cle ~/.ssh/runpod_ed25519 --loc-a <fichier de la location> --adaptateur ~/.cache/agent-sous-charge/seances/reparation-26b-v2-20261123-0506.finale/seance/atelier/reparation/entrainement
```

`--verifier` refuse maintenant aussi (code 3) une clé dont la marge ne paie pas le plafond, et écrit
`<nom>-marge-cle.json` (limite, dépense, reste ; jamais la clé). Au lancement, la même lecture refusée détruit la machine
louée (vérifié) avant tout test de chaleur.

## 6. Prédictions, écrites avant

- Porte : ouverte (0,8 ; le 23/11 : 335/360, 0 signal, 90/90 occasions).
- Rampe : tient 615 (0,8 ; le 23/11 : 62,1 appels/s, 9 606 appels tous réussis).
- 615 validé (0,6) : le 23/11, sa fenêtre complète a tenu tous les critères sur ce qui a été observé (tour p95 6,6 s,
  0 dépassement du premier token, 24 pannes sur 9 156), mais 17,5 % des conversations manquaient.
- Garde déclenchée (0,05) ; clé refusée par `--verifier` (0,1).

## 7. Ce qui n'est pas acheté

Comme la page v10 : pas de seconde machine, pas le palier du dessous si 615 passe, pas un taux de faute démontré sous 1 %.
Pas de nouvelle mesure de la tentative du 23/11 : elle reste « instrument, aucune conclusion ».

## 8. Conditions avant de louer

- [x] Amendement écrit (`banc/amendement-v10-relance-23-11.md`, § 8 du bloc v10).
- [x] Graine `officielle-v10-2` tirée, empreinte commitée dans `banc/graine-officielle-v10.txt` (§ 9).
- [x] Suite complète des tests verte sur le code de la relance (§ 9).
- [x] Répétition à sec verte, robots refusés simulés compris (§ 9).
- [x] Relecture de Sol « louable » (`banc/relecture-sol-v10-relance-23-11.md`, passe 7).
- [x] `--verifier` vert sur les vraies valeurs, clé comprise, sans location (23/11, 20 h 14).
- [ ] Branche fusionnée ; `--verifier` refait juste avant la location ; crédit Vast relu ≥ 9 $ ; location avant le 25/11 à
  19 h 50 (48 h après le tirage de la graine).

## 9. Résultats de la préparation (gel de la relance, 23/11/2026)

- **Code** : dernier changement de code au commit `5c15737` (passe 6 de Sol) ; `7b675fd` ne touche qu'une fixture de test.
  `banc/PROTOCOLE.md` sha256 `2f3143b4f9ea7742674f35221d680bc2905ac30c1a106e18e2fdb3696ff821a8`.
- **Graine** `officielle-v10-2` tirée le 23/11 à 19 h 50 (`~/.cache/agent-sous-charge/graines/officielle-v10-2.json`),
  empreinte commitée `1fe516aab1eb257c20d1884afaf435a7c3c849af977254a9219432a31b2f6f8c` ; `officielle-v10` (`4ceae4b8…`)
  gardée, jamais retirée.
- **`--verifier`** (vraies valeurs, rien loué, 20 h 14, HEAD `5c15737`) : « VÉRIFIÉ avant location » ; référence v8
  IDENTIQUE (b2 1 381,752, a4 1 384,565) ; graine de l'empreinte commitée ; **clé des robots : 46,11 $ restants pour
  39,60 $ exigés (limite 200 $, dépensé 153,89 $)**.
- **Répétition à sec** (`/bin/bash pod/campagne-v10-a-sec.sh`, code `5c15737`) : **réussie, 24 contrôles sur 24**
  (`~/.cache/agent-sous-charge/a-sec-x30/20261123-201305`) : les 18 d'avant, plus le refus d'une clé dont la marge ne paie
  pas le plafond (code 3, limite à demander écrite, clé jamais écrite), les robots refusés simulés au premier palier
  (HTTP 403 dès 20 s, garde de 15 s à sec : p60 interrompu à 36,7 s, classé instrument), le rejeu immédiat (p60-2
  validé), la marge relue avant le calme, la rampe, chaque palier et après les refus, la marge lue par le Mac.
- **Suite complète** (`charge/tests/test_*.py`, commit `7b675fd`) : **verte, 1 160 tests, 1 sauté, OK** (833 s, 23/11 de 20 h 28 à 20 h 42), dont les 37 de `charge/tests/test_relance_v10.py`.
- **Relecture de Sol** : sept passes, « louable » à la septième (`banc/relecture-sol-v10-relance-23-11.md`).
