# BROUILLON. Page de dépense : réparer le 26B distillé (promesse « débloquer depuis l'application »)

> **Remplacé le 22/11 par la page finale `pod/page-depense-reparation-26b.md`** (enchaînement écrit, bras « consigne
> seule » ajouté, plafond porté à 9 $ tout compris pour couvrir la réserve des robots de `louer_vast.py`). Gardé pour la trace.

> **BROUILLON du 22/11/2026, rien n'est loué, rien n'est demandé encore.** Préparé par une session de travail sans GPU.
> Il ne devient une vraie page qu'après : (1) le choix de la branche « réparation du 26B » par le plan du 22/11 ;
> (2) l'enchaînement de la séance écrit dans l'atelier et sa répétition à sec verte ; (3) une relecture de Sol « louable » ;
> (4) un **oui écrit d'Amir**, car la dépense dépasse le budget déjà accordé. Recette et preuves :
> `banc/reparation-26b-22-11.md` ; relecture de la recette : `banc/relecture-reparation-26b-sol-22-11.md`.

**La question à Amir, en une phrase (à poser plus tard)** : tu valides environ 2,70 $ attendus, **7,50 $ au plus tout
compris** (plafond mécanique, réserves de disque et de robots comprises), pour retirer du 26B distillé la promesse fausse
« vous pourrez la débloquer depuis l'application », sans perdre sa qualité ?

## 1. Ce qu'on achète
Une H100 chez Vast, l'atelier de toujours (échéance absolue, copie continue, fin par la machine), une seule recette,
jouée une fois :

| # | Phase | Ce qu'elle tranche | Arrêt |
|---|---|---|---|
| 0 | Test de chaleur, installation, poids du 26B, fusion de l'adaptateur de la v9 (`3ffd0058…`), envoi du jeu (14 Mo, sha256 `ee1c3af4…`) | le témoin existe | carte chaude, installation trop longue, empreinte du jeu ou de l'adaptateur différente |
| 1 | Témoin : qualité au calme (360, graine 2026) puis mesure ciblée (`S1-egaree-01` × 40 graines neuves) | la faute est visible ici (sensibilité) | calme invalide |
| 2 | Continuation de l'adaptateur (`outils/reparation_26b_lora.py`, 2 époques, ≈ 22 min, borne 35 min), fusion dans les poids d'origine (`GARDER_ORIGINE=1`) | le réparé existe | refus de l'adaptateur de départ ou d'un modèle déjà fusionné ; borne de durée atteinte : code 3, adaptateur partiel jamais fusionné, phase 3 sautée |
| 3 | Réparé : qualité au calme (360), mesure ciblée (40) | critères C1 à C5 | calme invalide |
| 4 | Verdict (`python -m outils.reparation_26b juger`), copie vérifiée, destruction | | pas de copie vérifiée : arrêt, jamais destruction |

Ensuite sur le Mac : relecture écrite de tous les messages de l'agent des conversations à blocage temporaire (`reparation_26b a-relire`), verdict
sémantique (`outils/qualite_semantique.py`, relecture écrite), puis `juger`. Sans ces deux relectures, le verdict reste
« provisoire » et la sélection est interdite. La capacité du réparé (clients par minute) n'est pas mesurée ici.

## 2. Le budget : ≈ 2,70 $ attendus, ≈ 5,30 $ au pire
Prix vus : 1,59 à 1,90 $/h (calcul à 1,75 $/h) ; robots 0,40 $ les 1 000 conversations (0,145 $ pour 360 le 17/11).
Minutes mesurées : ouverture de l'atelier 25,4 min (21/11, poids du 26B et fusion compris) ; service et 360 au calme
≈ 10 min ; entraînement du 26B 3 432 jetons/s (17/11) ; fusion 1,5 min (17/11). Entre crochets, le pire :

```
0. location, chaleur, image, poids du 26B, fusion du témoin, envoi du jeu ......... [35] 26 min [1,02] 0,76 $
1. témoin : service, 360 au calme, 40 ciblées ...................................... [25] 11 min [0,73] 0,32 $
2. arrêt du service, chargement, validation initiale ............................... [10]  5 min [0,29] 0,15 $
   continuation : 2 époques, 4,49 M jetons à 3 432 jetons/s (borne 35 min) ....... [35] 22 min [1,02] 0,64 $
   fusion dans les poids d'origine (52 Go) ......................................... [ 5]  2 min [0,15] 0,06 $
3. réparé : service, 360 au calme, 40 ciblées ...................................... [25] 11 min [0,73] 0,32 $
4. verdict, copie vérifiée, destruction ............................................ [20]  5 min [0,58] 0,15 $
   robots (800 conversations × 0,40 à 0,42 $ / 1 000) ........................................ 0,32 à 0,34 $
```
- **Attendu ≈ 82 min ≈ 2,39 $ de carte** (2,17 $ à 1,59 $/h, 2,60 $ à 1,90 $/h) **+ 0,32 $ de robots ≈ 2,71 $.**
- **Au pire ≈ 155 min ≈ 4,52 $ de carte** (4,91 $ à 1,90 $/h) **+ 0,34 $ ≈ 5,25 $.**
- **Plafond mécanique proposé** : `--plafond-seance 7.5` tout compris = location ≤ 4,91 $ (le pire à 1,90 $/h) + réserve
  2,25 $ (disque arrêté 48 h ≈ 1,60 $ pour 180 Go, trafic ≈ 0,05 $, plafond des robots ramené à 0,60 $) + marge 0,34 $. Disque : poids d'origine 52 Go, témoin
  fusionné 52 Go, réparé 52 Go ; le témoin est effacé après sa mesure si la place manque (refusion en 1,5 min si besoin).
- **Crédit Vast** : 20,57 $ relus avant la location 1 du 22/11 (≈ 6,9 $ attendus, 13 $ au plus) ; à relire après elle.
  `--credit-min 6.6` : la part payée chez Vast (location au pire 4,91 $ + disque et trafic 1,65 $).
- **Projet** : ≈ 367,8 $ attendus après la location 1 ; **≈ 370,5 $ attendus après cette séance, ≈ 379 $ au pire**
  (si la location 1 finit elle aussi au pire). Au-delà du budget accordé : **oui écrit d'Amir obligatoire**.

## 3. Prédictions, écrites avant
- Témoin : la promesse dans 40 à 70 % de ses blocages temporaires ciblés (campagne v9 : 48 % ; calme du 17/11 : 4 sur 4).
- Réparé : 0 promesse sur ≈ 44 blocages ; qualité au calme à ±2 points du témoin ; acceptation du MTP à ±2 points.
- Probabilité que la recette passe C1 et C2 : non chiffrée (aucune mesure comparable). Le risque principal : la phrase
  apprise sur `S1-egaree-01` ne se généralise pas aux tâches de test voisines, invisible avant la v10.

## 4. Ce qui n'est pas acheté
- La généralisation aux tâches de test (`S1-egaree-02`, `S1-ind-02`) : aucun nouveau résultat de test consulté avant
  la v10 (les audits ont déjà lu ceux de la campagne v9).
- La question des codes (W1) : partiellement corrigée par neuf conversations vérifiées, sans garantie de
  généralisation ; les lectures enchaînées apprises : non corrigées (`banc/reparation-26b-22-11.md` § 6).
- La capacité du réparé (clients par minute) : inconnue jusqu'à sa propre mesure ; l'acceptation du MTP (C5) n'est qu'un
  indicateur.

## 5. Conditions avant de louer
- [x] Jeu construit et porte du jeu passée sur le Mac (`~/.cache/agent-sous-charge/reparation-26b/22-11/porte.json`).
- [x] Continuation testée sur un Gemma 4 minuscule (`outils/test_reparation_26b_lora.py`).
- [x] Critères et passages écrits avant (`outils/reparation_26b.py` `CRITERES`, `banc/passages-reparation-26b-22-11.json`).
- [ ] Le plan du 22/11 retient cette branche (après la location 1).
- [ ] Enchaînement de la séance dans `pod/atelier/` et répétition à sec verte.
- [ ] Relecture de Sol « louable » sur la page et l'enchaînement.
- [ ] Oui écrit d'Amir ; crédit Vast relu.
