# Page de dépense : la mesure officielle v10 (26B réparé v2, forme 3, contrôle avant envoi)

> Préparée le 23/11/2026 vers 16 h 30 par une session de travail, **rien n'est loué**. **≈ 12,6 à 13,4 $ attendus si 615
> passe du premier coup ; 42 $ au plus tout compris** (plafond mécanique : 33 $ de robots chez OpenRouter, 9 $ de carte
> chez Vast, réserves comprises). Protocole gelé : bloc v10 de `banc/PROTOCOLE.md` (règle sémantique :
> `banc/amendement-semantique-v10-23-11.md`). Chiffrage : `python -m charge.campagne_v10 devis 26b 615 --forme 3`
> (durées et coûts mesurés, sources dans `charge/campagne_v10.py`, DUREES et COUTS). Remplace
> `pod/brouillon-page-depense-v10.md`.

**La question, en une phrase** : on mesure une fois, sur une H100, combien de clients par heure le 26B réparé v2 avec son
contrôle avant envoi sert en restant conforme au banc, en jouant 615/min d'abord (523/min seulement si 615 échoue), après
une porte automatique qui arrête tout avant les paliers si la qualité ou le contrôle sémantique ne tiennent pas ?

**Accord** : oui d'Amir du 23/11 vers 15 h 35 (v10 du 26B en forme 3, `CLAUDE.md`), sous le go permanent de la v10 du
gagnant (22/11 vers 17 h 40 : ≈ 40 $ attendus pour le 26B, ≈ 102 $ au pire) ; l'ordre descendant décidé par Amir avant le
gel. Cette page reste dedans : 42 $ au pire. **Aucun dépôt nécessaire** : crédit Vast relu **14,77 $ le 23/11 à 15 h 45**,
la part payée chez Vast est au plus 9 $ ; robots chez OpenRouter en recharge automatique.

## 1. Ce qu'on achète

Une H100 SXM chez Vast (hôte ≠ machine 154066), l'atelier de toujours (`pod/x30-26b.sh` : échéance absolue, fin par la
machine, copie continue, preuve liée), `pod/atelier/campagne-v10.sh` lancé par le pilote automatique.

| # | Phase | Ce qu'elle tranche | Arrêt |
|---|---|---|---|
| 0 | Test de chaleur en charge (200 s), installation (26B, tête MTP, **fusion de l'adaptateur `b58c11fe…` sur les poids d'origine**, comparée au `fusion.json` de la réparation v2) | la machine et les poids | carte chaude, fusion différente : refus |
| 1 | Valeurs du protocole revérifiées, graines (v10 secrète, v8 du calme), références v8 et règlement (empreintes), contrôle avant envoi forcé ; serveur MCP « maxi » sondé ; service « pe-epingle », préfixe 5 568 | l'objet mesuré | arrêt |
| 2 | **Calme** : 360 passages du test à la graine v8 ; **calme ciblé** : 90 conversations de `S1-egaree-02` | qualité, occasions | incomplet deux fois : arrêt propre |
| 3 | **Porte automatique** : qualité appariée à B2 et A4 (−3 points, planchers), au plus 3 signaux graves au calme, 0 promesse au ciblé, ≥ 60 occasions, contrôle avant envoi prouvé | le candidat mérite les paliers | fermée : arrêt propre, copie vérifiée, destruction |
| 4 | **Rampe des robots** jusqu'à 62,1 appels/s (jamais mesurés au-delà de 33,12) | ce que l'instrument peut jouer | 523 hors de portée : arrêt propre |
| 5 | **615/min** (chauffe 600 s, fenêtre 900 s, vidage ≤ 1 800 s) ; validé : fin ; rejeté : **523/min** ; instrument : 615 rejoué (le plafond des robots en paie un) | le chiffre | `charge.campagne_v10 prochain` |
| 6 | Copie vérifiée, destruction vérifiée ; sur le Mac : qualité, contrôle sémantique, plan de la relecture indépendante, résultat (« en attente ») | | sans copie vérifiée : arrêt, jamais destruction |

Puis sur le Mac, sans dépense : la relecture indépendante (lecteur Sonnet, contradicteur Opus) remplit
`<nom>-relecture-v10/relecture.tsv`, et le résultat est refait (`resultat … --relecture-v10`).

## 2. Les chemins et leur coût (1,46 $/h vu le 23/11 ; entre crochets à 1,75 et 1,97 $/h)

Préparation 39 min (ouverture 25,4, contrôles 1, calme 5,3, service 6,2, ciblé 1,3), rampe 5, un palier moyen 36,1 min
(9,26 $ de robots à 615/min, 7,87 $ à 523), fin 5, marge 10. Robots fixes : calme 0,155 $, ciblé 0,04 $, rampe 0,83 $.

| Chemin | Paliers joués | Carte | Robots | **Total** |
|---|---|---|---|---|
| **Attendu : 615 validé** | 615 | 95 min, 2,32 $ | 10,28 $ | **12,6 $** [13,1 ; 13,4] |
| 615 rejeté, puis 523 | 615, 523 | 131 min, 3,20 $ | 18,16 $ | 21,4 $ [22,0 ; 22,5] |
| 615 instrument, rejoué et validé | 615, 615 | 131 min | 19,54 $ | 22,7 $ [23,4 ; 23,9] |
| 615 instrument, puis rejeté, puis 523 | 615, 615, 523 | 168 min | 27,41 $ | 31,5 $ [32,3 ; 32,9] |
| Porte fermée (arrêt avant la rampe) | aucun | ≈ 49 min | 0,20 $ | ≈ 1,4 $ |
| **Pire permis (plafond mécanique)** | ce que les plafonds paient | 9 $ | 33 $ | **42 $** |

Un palier long (55,1 min, vu 3 fois sur 11 en v9) coûte 14,13 $ de robots à 615 : le plafond des robots arrête alors ce
qu'il ne paie plus (« grille arrêtée : budget des robots », dit), jamais une dépense au-delà.

## 3. Les plafonds mécaniques

- **Robots** : `ROBOTS_PLAFOND_V10_USD=33` (`devis` : robots fixes + deux passages moyens de 615 + l'estimation majorée de
  523, arrondi au-dessus), tenu avant chaque appel (`charge/budget_robots.py`) ; la rampe ne part que si le reste paie son
  plafond de 2,5 $ ; un palier n'est admis que si le reste paie son estimation majorée (15,54 $ à 615, 13,22 $ à 523). Il
  paie 615, un rejeu de 615, puis 523 (reste 13,46 $ après deux passages moyens) ; pas un second rejeu de 615 : la
  machine joue alors 523 directement (`prochain --sans`, ordre descendant), « grille arrêtée : budget » dit.
- **Carte** : `--plafond-seance 9` (tout compris, la réserve de trafic et de disque calculée par `louer_vast.py`, ≈ 1,65 $
  sans robots), `--plafond 1.97` $/h, `--budget-min-min 204` (le chemin à trois paliers, 168 min, plus la marge) ; l'atelier
  coupe la machine à son échéance ; un palier n'est admis que s'il finit avant la fermeture (76 min de reste).
- **Crédit** : `--credit-min 9` (la part Vast) ; relu **14,77 $** le 23/11 à 15 h 45 : tenu, aucun dépôt.
- **Projet** : ≈ 378,2 $ après la réparation v2 ; cette mesure l'amène à **≈ 391 $ attendus, ≈ 420 $ au pire**.

## 4. Les commandes exactes (dans cet ordre, depuis le dépôt à jour de master)

```
ROBOTS_PLAFOND_V10_USD=33 bash pod/campagne-v10-mac.sh --verifier --adaptateur ~/.cache/agent-sous-charge/seances/reparation-26b-v2-20261123-0506.finale/seance/atelier/reparation/entrainement
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --sans-robots --plafond-seance 9 --plafond 1.97 --budget-min-min 204 --credit-min 9 --exclure-machines 154066 --nom campagne-v10-$(date +%Y%m%d-%H%M)
ROBOTS_PLAFOND_V10_USD=33 VAST_RACINE=https://cloud.vast.ai bash pod/campagne-v10-mac.sh --nom campagne-v10-<date> --cle ~/.ssh/runpod_ed25519 --loc-a <fichier de la location> --adaptateur ~/.cache/agent-sous-charge/seances/reparation-26b-v2-20261123-0506.finale/seance/atelier/reparation/entrainement
```

Le Mac refuse (code 3) avant tout lancement : valeurs du protocole, adaptateur d'une autre empreinte, référence v8 non
identique, graine absente, d'une autre empreinte, vieille de plus de 48 h ou égale à la v8, fichiers de la séance non
commis, références ou règlement absents. Si la location part plus de 48 h après le tirage, une graine
neuve est tirée sous un autre nom (`python -m charge.calendrier tirer --nom officielle-v10-2`, une graine ne se retire
jamais), son empreinte remplace celle de `banc/graine-officielle-v10.txt` dans un nouveau commit, et le Mac est lancé avec
`--graine officielle-v10-2` (protocole inchangé).

## 5. Prédictions, écrites avant

- Porte : ouverte (probabilité 0,8) ; qualité à ± 3 points de la référence (le réparé : 347/360 au calme, 23/11) ; 0 à 2
  signaux automatiques au calme (le contrôle avant envoi retire ceux qu'il voit) ; occasions ≥ 60 sur 90.
- Rampe : tient 615 (0,6) ; sinon 523 seul (« limitée par l'instrument »).
- 615 validé (0,55) : il a été tenu en rejeu épinglé le 21/11, mais jamais avec des robots en direct ni le contrôle avant
  envoi (qui ajoute une génération à chaque déclenchement).
- Relecture indépendante : règle tenue (0,7).

## 6. Ce qui n'est pas acheté

- Une seconde machine (forme 3) : le chiffre est « mesuré sur une machine ».
- Le palier du dessous si 615 passe : « au moins 615 » ne dit rien de la marge au-dessus.
- Un taux de faute démontré sous 1 % (mesure exploratoire, seuil choisi après la réparation v2).
- La correction de `credit_provisoire_possible` (v11).

## 7. Conditions avant de louer

- [x] Protocole gelé et graine tirée, empreintes commitées (§ 8).
- [x] Suite complète des tests verte sur le code gelé (§ 8).
- [x] Répétition à sec de la forme 3 verte, contrôle avant envoi actif (§ 8).
- [x] Relecture de Sol « louable » sans bloquant (§ 8).
- [x] `--verifier` vert sur les vraies valeurs, sans location (23/11, 17 h 01).
- [ ] Branche fusionnée ; `--verifier` refait juste avant la location ; crédit Vast relu ≥ 9 $ ; location avant le 25/11 à 16 h 47.

## 8. Résultats de la préparation (gel du 23/11/2026)

- **Code gelé** : commit `6cb098c` (« Gel de la v10 … »). `banc/PROTOCOLE.md` sha256
  `f307d948641833ddb41c7a7d45fc701226bf0d623be82a1a848036c6609911c9`.
- **Graine** `officielle-v10` tirée le 23/11 à 16 h 47 (`python -m charge.calendrier tirer --nom officielle-v10`, gardée dans
  `~/.cache/agent-sous-charge/graines/officielle-v10.json`), empreinte commitée `banc/graine-officielle-v10.txt` :
  `4ceae4b80aecdc708f1804bfd9c987d5a7d6e91645bfac2d4b80eb5dad52f50d`.
- **Adaptateur** `b58c11fea712f68897b9cad86191c152eec6b67e7ac62e043a308e58b56a3138` (archive de la réparation v2 sha256
  `da5f559c203a2304eef91b971caecafa541f4415abbd7e70d533e3da5dfdfb41`, celle de la copie vérifiée) ; règlement du contrôle
  sémantique `a69b4e651ed73a28…` ; références v8 b2 `5bb0fb69b9fb9d99…`, a4 `061ffc2e2126eac1…`.
- **`charge.campagne_v10 verifier`** : vert (26b, 615, forme 3, paliers 523 et 615, 60 occasions, 90 conversations ciblées).
- **`pod/campagne-v10-mac.sh --verifier`** (vraies valeurs, rien loué) : « VÉRIFIÉ avant location » ; référence v8
  IDENTIQUE (b2 limite 1 381,752, a4 1 384,565), graine de l'empreinte commitée, dépôt commis (HEAD `6cb098c`).
- **Répétition à sec** (`/bin/bash pod/campagne-v10-a-sec.sh`, code gelé `6cb098c`) : **réussie, 18 contrôles sur 18**
  (`~/.cache/agent-sous-charge/a-sec-x30/20261123-164849`) : refus du Mac (protocole non rempli, adaptateur d'une autre
  empreinte), forme 3 sur une machine, 60/min joué en premier puis grille arrêtée (51 non joué), contrôle avant envoi
  prouvé par l'en-tête du calme, du calme ciblé et du palier (4 travailleurs attestés), porte calculée avant la rampe et
  les paliers, références et règlement envoyés, résultat « en attente de la relecture indépendante » avec le bilan du
  contrôle, plan de relecture écrit, destruction par la machine ; second passage porte fermée : arrêt propre, ni rampe ni
  palier, copie vérifiée puis destruction.
- **Suite complète** (`charge/tests/test_*.py`) : verte, 1 123 tests, 1 sauté, OK (831 s).
- **Relecture de Sol** : six passes, « louable » à la sixième (`banc/relecture-sol-v10-gel-23-11.md`).
