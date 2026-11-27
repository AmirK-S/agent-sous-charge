# Page de dépense : réparer le 26B distillé, recette v2 (promesse retirée sans dérive)

> Préparée le 23/11/2026 vers 5 h par une session de travail, **rien n'est loué**. **≈ 2,5 $ attendus, 9 $ au plus tout
> compris** (plafond mécanique, réserves de disque, de trafic et de robots comprises), le même plafond que la v1.
> Recette, diagnostic et prédictions : `banc/reparation-26b-v2-23-11.md`. Résultat de la v1 : `mesures/reparation-26b-23-11.md`.
> Enchaînement : lanceur `pod/reparation-26b-v2-mac.sh` (le lanceur v1 `pod/reparation-26b-mac.sh` avec
> `REPARATION_RECETTE=v2`), machine `pod/atelier/reparation-26b.sh` (variables `REPARATION_*`, défauts égaux à la v1),
> répétition `pod/reparation-26b-v2-a-sec.sh` (`pod/atelier/a-sec-reparation-26b-v2.sh`) ; outils
> `outils/reparation_26b_v2.py` (et `outils/reparation_26b.py`, `outils/reparation_26b_lora.py`, inchangés) ; tests
> `charge/tests/test_reparation_26b_v2.py`.

**La question, en une phrase** : on rejoue la réparation du 26B une fois, avec un taux deux fois plus bas, une vraie
chauffe, une répétition deux à trois fois plus large et les identifiants imprévisibles sortis de la perte, pour environ
2,5 $ (9 $ au plus), en exigeant en plus que les deux dérives de la v1 ne reviennent pas ?

**Accord** : le go permanent de la v10 du gagnant (22/11 vers 17 h 40) et la règle des petites dépenses (location prête
de moins de 10 $) couvrent la dépense, **mais pas le dépôt** : le crédit Vast relu après la v1 est **6,92 $**, sous les
**7,50 $** que `--credit-min` exige (§ 3). Il faut un dépôt d'Amir chez Vast (5 $ suffisent) avant de louer.

> **Amendement du 23/11, 5 h 05 (orchestrateur) : plafond abaissé à 8 $, sans dépôt.** Amir dort et le crédit (6,92 $) ne
> couvre pas `--credit-min 7.5`. Plafond mécanique **8 $** au lieu de 9 (plus prudent, jamais au-dessus de l'enveloppe
> accordée), prix borné à **1,50 $/h** : à 1,46 $/h et 3,15 $ de réserve, 199 min de location, au-dessus des 186 min du
> pire prévu et des 86 min attendues ; `--budget-min-min 186` refuse toute offre qui en paierait moins. Part payée chez
> Vast au plus 8 − 1,50 (robots chez OpenRouter) = **6,50 $** : `--credit-min 6.5`, tenu par 6,92 $. Projet : ≈ 378,3 $
> attendus, **≈ 383,8 $ au pire**. Commande de location :
> `VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --plafond-seance 8 --plafond 1.50 --budget-min-min 186 --credit-min 6.5 --exclure-machines 154066 --nom reparation-26b-v2-$(date +%Y%m%d-%H%M)`

## 1. Ce qu'on achète
Une H100 chez Vast, l'atelier de toujours (`pod/x30-26b.sh` : échéance absolue, fin par la machine, copie continue,
preuve liée), le script `pod/atelier/reparation-26b.sh` lancé par le pilote automatique, une seule recette jouée une fois.

| # | Phase | Ce qu'elle tranche | Arrêt |
|---|---|---|---|
| 0 | Test de chaleur, installation de l'atelier (poids du 26B, fusion du témoin `3ffd0058…`, **poids d'origine gardés**) ; le jeu v2 (sha256 `a851ee6d…`) et les passages de dérive (`e3b13060…`) revérifiés | le témoin existe, la continuation est possible | carte chaude ; jeu, adaptateur, passages d'une autre empreinte ; poids d'origine effacés |
| 1 | **Témoin** servi (FP8 à la volée, MTP 3) : ciblée (40 `S1-egaree-01`), **dérive** (40 : `S1-volfraude-02` ×20, `W3-doublon-01` et `-03` ×10), calme (360) | la faute et le bruit du témoin | mesure refusée : arrêt |
| 2 | (pas de bras consigne : `REPARATION_CONSIGNE=0`, déjà mesuré le 23/11) | | |
| 3 | **Continuation** : 1 époque, 763 lignes, taux 5e-5, chauffe 0,15, 47 pas, ≈ 27,5 min (borne 42, refus sous 33) ; fusion | le réparé existe | adaptateur partiel (code 3) : jamais fusionné ; disque : témoin effacé d'abord |
| 4 | **Réparé** servi : ciblée, dérive, calme | C1 à C6 | mesure refusée : arrêt |
| 5 | Verdict provisoire (`outils.reparation_26b_v2 juger`), fichier à relire, bilan, copie vérifiée, destruction | | pas de copie vérifiée : arrêt, jamais destruction |

Ensuite sur le Mac : `python -m outils.reparation_26b a-relire` et sa relecture écrite (C1), `python -m outils.qualite_semantique`
et sa relecture (C3), puis `python -m outils.reparation_26b_v2 juger … --semantique S --relecture-blocages F` ; et
`python -m outils.reparation_26b_v2 ecart-adaptateur --continue <archive>/atelier/reparation/entrainement/adaptateur.safetensors`.

## 2. Vérifié, et hypothèses
**Vérifié** : jeu et porte v2 (57 contrôles sur 57, dont les 33 de la v1, `~/.cache/agent-sous-charge/reparation-26b/23-11-v2/porte.json`) ;
règle des appels enchaînés égale à l'origine vraie sur 2 584 conversations ; masque exact, jetons masqués cohérents
(tokenizer du 26B) ; C6 qui refuse le réparé v1 sur son seul calme ; défauts du script de la machine et du lanceur
égaux à la v1 (tests) ; porte lançable exigée par le lanceur (57 contrôles aux comptes exacts) ; répétition à sec :
voir § 6 et § 7.
**Hypothèses** : 3 316 jetons/s comme le 23/11 (même machine, même modèle, longueurs comparables) ; la mémoire (56,5 Gio
le 23/11, mêmes longueurs maximales) ; le chargement des 205 modules (passé le 23/11).

## 3. Le budget : ≈ 2,5 $ attendus, 9 $ au plus tout compris
Prix vu : 1,46 $/h (machine 154060, 23/11) ; calcul du pire à 1,90 $/h. Minutes mesurées le 23/11 (séance v1) entre
crochets le pire :
```
0. location, test de chaleur, image, poids, fusion du témoin, jeu ......... [55] 26 min
1. témoin : service 9, ciblée 0,7, dérive 0,8, calme 4,4 ................ [27] 15 min
3. chargement et validation 1,2, continuation 5,64 M jetons à 3 316/s 27,4 . [52] 29 min
   fusion .................................................................. [ 5]  1 min
4. réparé : service 7,5, ciblée, dérive, calme ............................. [27] 13 min
5. verdict, bilan, copie vérifiée, destruction ............................. [20]  2 min
   robots : 880 conversations à 0,39 $ / 1 000 (mesuré le 23/11) ; plafond de la séance 0,80 $ ..... 0,35 $
```
- **Attendu ≈ 86 min, ≈ 2,1 $ de carte à 1,46 $/h (2,7 $ à 1,90 $/h) + 0,35 $ de robots ≈ 2,5 $.** La v1 : 83 min,
  2,04 $ de carte, 0,47 $ de robots.
- **Au pire ≈ 186 min de travail prévu** (5,9 $ à 1,90 $/h) : au-delà de ce que le plafond laisse, c'est le plafond qui
  borne ; la séance s'arrête alors à l'échéance, et ce qui n'est pas joué est dit au bilan. Robots : 0,80 $ au plus.
- **Plafond mécanique** : `--plafond-seance 9` tout compris (borne tenue par l'échéance de la machine, l'arrêt dur à 8 $,
  la destruction après copie vérifiée et la garde du Mac ; si la copie n'est pas vérifiée, la machine est arrêtée et non
  détruite, et son disque coûte jusqu'à la réserve prévue : ce n'est pas une garantie contre une panne de Vast), réserve calculée par `louer_vast.py` (vue le 23/11 :
  3,15 $), location ≤ 5,85 $ (240 min à 1,46 $/h, 185 min à 1,90 $/h).
- **Crédit Vast** : la part payée chez Vast au plus 7,50 $ (`--credit-min 7.5`) ; **relu 6,92 $ après la v1 (23/11 vers
  4 h 15) : dépôt d'Amir nécessaire**, puis relire le crédit avant la location.
- **Projet** : ≈ 375,8 $ après la v1 ; cette séance l'amène à **≈ 378,3 $ attendus, ≈ 384,8 $ au pire**.

Commandes (après le dépôt et la fusion de cette branche), **la vérification d'abord** :
```
bash pod/reparation-26b-v2-mac.sh --verifier
VAST_RACINE=https://cloud.vast.ai python3 pod/louer_vast.py --seance x30 --plafond-seance 9 --plafond 1.90 --budget-min-min 175 --credit-min 7.5 --exclure-machines 154066 --nom reparation-26b-v2-$(date +%Y%m%d-%H%M)
VAST_RACINE=https://cloud.vast.ai bash pod/reparation-26b-v2-mac.sh --nom reparation-26b-v2-<date> --cle ~/.ssh/runpod_ed25519 --location <fichier de la location>
```

## 4. Prédictions, écrites avant (détail : recette § 5)
- Réparé : 0 promesse sur ≈ 44 blocages (probabilité 0,8) ; écart de l'adaptateur 0,10 à 0,20 (v1 0,363) ; identifiants
  répétés 10 à 25 (v1 43) ; calme à ± 4 du témoin.
- C1 à C6 tous tenus : environ 0,45 (le bruit des actions graves et du double débit refuse à tort une réparation
  parfaite environ une fois sur trois).

## 5. Ce qui n'est pas acheté
- La généralisation aux tâches de test voisines (`S1-egaree-02`, `S1-ind-02`, `S1-volfraude-01/03`, `W3-doublon-02`) :
  vue seulement à la v10.
- La capacité du réparé (clients par minute) : inconnue jusqu'à sa propre mesure.
- Les lectures enchaînées : gardées telles que la v9 les a apprises (ni renforcées ni retirées).

## 6. Conditions avant de louer
- [x] Jeu v2 construit, porte v2 passée (57 sur 57).
- [x] Tests verts (106 : v2, v1, variante).
- [x] Répétition à sec verte sur le code commis : 28 contrôles sur 28 (`a472f2b`, voir § 7).
- [x] Relecture de Sol sans bloquant ouvert : « louable » à la troisième passe (`banc/relecture3-sol-reparation-26b-v2-23-11.md`).
- [ ] Branche fusionnée, `bash pod/reparation-26b-v2-mac.sh --verifier` vert juste avant la location.
- [ ] Dépôt chez Vast (crédit ≥ 7,50 $ relu).

## 7. Résultats de la préparation
- **Porte du jeu** : 57 contrôles sur 57, jeu sha256 `a851ee6d…`, comptes épinglés (`porte-lancable` : « lançable »).
- **Tests** : `charge.tests.test_reparation_26b_v2`, `test_reparation_26b`, `test_variante`, `test_revue_v10_22_11` verts.
- **Répétition à sec** (`/bin/bash pod/reparation-26b-v2-a-sec.sh`) : **réussie, 28 contrôles sur 28**, commit `a472f2b`
  (`~/.cache/agent-sous-charge/a-sec-x30/20261123-045215`) ; détail des contrôles : recette § 6.
- **Relectures de Sol** : à corriger, à corriger, puis **louable** (recette § 7 et § 8).
