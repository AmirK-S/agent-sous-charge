# Page de dépense : location 2 du plan du 22/11 (LFM2 brut, puis SFT sur le corpus v2 en 3 époques)

> Préparée le 22/11/2026 par une session de travail, **rien n'est loué**. Elle demande un **oui écrit d'Amir** :
> **≈ 3,9 $ attendus (4,2 $ à 1,75 $/h), 11,30 $ au plus tout compris**, sans dépôt : le crédit Vast relu par l'API le 22/11
> à 9 h 02, **16,81 $**, couvre la part Vast du plafond (9,80 $). Projet ≈ 364,7 $ avant, **≈ 368,6 $ attendus après**
> (≈ 369,5 $ si la porte de 310 passe et que la vitesse se mesure), **≈ 376,0 $ au pire**.
> Pièces : enchaînement `pod/atelier/sft-lfm2.sh` ; entraînement et fusion `pod/sft_lfm2.py` ; règles `charge/sft_lfm2.py` ;
> candidats par époque `charge/x30.py` ; qualité de LFM2 brut `pod/atelier/configs/qualite-lfm2-brut.env` ; ouverture sans
> le 26B `pod/x30-26b.sh`, `pod/marches-commun.sh`, `pod/atelier/installer.sh` ; lanceur du Mac `pod/sft-lfm2-mac.sh` ;
> répétition `pod/sft-lfm2-a-sec.sh` ; tests `charge/tests/test_sft_lfm2.py` (classe `TestLocation2`),
> `outils/test_sft_lfm2_torch.py`. Analyse qui la recommande : `mesures/qualite-lfm2-sft-22-11.md` § 9.

**La question à Amir, en une phrase** : tu valides environ 4 $ (11,30 $ au plus, sans dépôt, le crédit Vast suffit) pour
mesurer LFM2 brut puis LFM2 entraîné 3 époques sur le corpus v2, et savoir si plus d'entraînement le rapproche des 310/360 ?

## 1. Ce qu'on achète, et pourquoi
La location 1 (`sft-lfm2-20261122-0650`) a donné **272/360** après une époque sur le corpus v1 ; 85 des 88 échecs sont des
décisions bancaires. On ne sait pas ce que cette époque a apporté (LFM2 brut jamais mesuré), ni si d'autres passes aident.
Une seule H100 chez Vast, l'atelier de toujours (échéance absolue, fin par la machine, copie continue, preuve liée), dans cet
ordre, chaque phase bornée :

| # | Phase | Ce qu'elle tranche |
|---|---|---|
| 0 | Test de chaleur, ouverture **sans le 26B** | ni ses poids (19 min perdues à la location 1), ni sa tête MTP, ni sa fusion |
| 1 | Qualité au calme de **LFM2 brut**, 360 conversations, robots | l'origine de la courbe ; **aucune porte** |
| 2 | SFT LoRA BF16 sur le **corpus v2** (`723d017a89f1…`), **3 époques**, même recette (rang 32, 1e-4, cosinus), **un adaptateur sauvé à la fin de chaque époque** | l'élève entraîné plus longtemps |
| 3 | Fusion de l'époque 3 dans `$W/lfm2-8b-a1b-sft`, la carte libre ; l'époque 2 y est refusionnée pour sa qualité, puis la 3 remise avant la phase 5 (10 s chaque fois) | deux modèles servis tour à tour |
| 4 | Qualité au calme après la **3e** puis la **2e** époque (la 3e d'abord : elle porte la porte, jamais refusée faute de temps derrière l'autre) | la courbe ; **la porte de 310/360 se lit sur la 3e seule** |
| 5 | Seulement si ≥ 310/360 : vitesse du LFM2 entraîné, sans suffix, 963 puis 1 107 | sa capacité, si le temps le permet |

## 2. Lecture écrite d'avance (reprise telle quelle)
« un gain de moins de 15 conversations ne se lit pas ; un gain franc mais sous 310 mène à DAgger avec le 31B ; ≥ 310 mène à la
mesure de vitesse (963 puis 1 107, sans suffix) dans la même location si le temps le permet. »

Repères pour la lire : 272/360 (v1, une époque) ; LFM2 brut, mesuré ici ; le bruit d'une mesure est d'environ 8 conversations,
celui d'un écart entre deux d'environ 11 (`mesures/qualite-lfm2-sft-22-11.md` § 9). L'adaptateur de la fin de l'époque 2
n'est **pas** un entraînement de 2 époques : son taux n'est pas descendu au bout du cosinus (il est noté dans son
`adaptateur.json`, `lr_a_la_sauvegarde`) ; c'est un point de la courbe, pas un candidat.

## 3. Le coût, phase par phase, depuis la location 1
Source : `~/.cache/agent-sous-charge/seances/sft-lfm2-20261122-0650.finale/seance/` (`seance.log`, `echeance.json`,
`atelier/sft/entrainement/entrainement.jsonl`) et le journal du Mac `sft-lfm2-20261122-0650.log`. Facturée de 5 h 50 min 24 s
à 7 h 00 min 22 s UTC (70,0 min à 1,5933 $/h, soit 1,86 $ de location ; **1,90 $ relevés** au journal de la carte, disque et trafic compris), robots
0,152 $. Les montants ci-dessous sont au prix de la location seule : compter ≈ 2 % de plus pour le disque et le trafic.

| Phase | Mesuré à la location 1 | Location 2 | « Au pire » |
|---|---|---|---|
| Location, chaleur, envois (facturation → lancement) | 6,5 min | 6,5 min | 10 |
| Poids du 26B | 19,2 min | **0** (fichiers de Gemma sans poids : quelques secondes) | 5 |
| Installation de l'atelier, LFM2 brut prêt (téléchargement, rejeu converti) | 1 min, puis 182 s | 3,5 min | 30 (attente bornée) |
| Qualité de LFM2 brut (service 3,4 + calme 4,4) | 7,8 min (sur le LFM2 entraîné) | 7,8 min | 25 |
| SFT : chargement 19 s, validations 9 s chacune | 0,6 min | 0,9 min | 10 |
| SFT : époques | **29,1 min pour 1 époque** (300 pas, 36,5 M jetons, ≈ 20 900 jetons/s en moyenne) | 3 × 29,5 = **88,6 min** (+ 1,4 % de jetons au v2) | 150 (borne) |
| Fusions (3, puis 2, puis 3 si la phase 5 se joue) | 10 s | 2 à 3 × 10 s | 30 |
| Qualités après les époques 3 et 2 | 7,8 min | 15,6 min | 50 |
| Fermeture, copie vérifiée, destruction | 2,2 min | 2,2 min | 17 |
| **Total sans la phase 5** | 70,0 min | **≈ 125,5 min** | |
| Phase 5, si ≥ 310 : 963 puis 1 107 | non jouée | ≈ 34 min | 45 |

Note : 21 539 jetons/s est le débit du **dernier pas** journalisé ; la moyenne de l'époque est 36,5 M jetons en 29,1 min. Une
époque dure donc 29 min, pas moins.

- **Attendu ≈ 125,5 min de location** : **3,35 $ à 1,60 $/h**, **3,66 $ à 1,75 $/h**, plus ≈ 0,46 $ de robots (3 qualités à
  0,152 $ mesurés ; 0,216 $ estimés chacune par `qualite_calme.sh`), et ≈ 2 % de disque et de trafic : **≈ 3,9 $ (4,2 $ à 1,75 $/h)**.
- **Si la porte passe** (peu probable, analyse § 6 et 9) : + 34 min, ≈ 4,8 $ (5,2 $ à 1,75 $/h).
- **La règle de durée** (`pod/sft_lfm2.py plan_pas`, inchangée) : au 4e pas, la vitesse mesurée (7,13 s par pas à la location 1,
  plus lente que la moyenne réelle de 5,8 s) projette ≈ 108,7 min pour 915 pas (3 × ≈ 305) ; sous la borne, le plan entier ;
  sinon le plus de pas qui tiennent (le calendrier refait, l'époque 3 alors incomplète : l'adaptateur final la remplace, c'est
  écrit au journal ; une époque intermédiaire non atteinte voit sa qualité sautée ; un plan réduit pile à la fin de l'époque 2
  la mesure une seule fois, sous l'époque 3 : `charge.sft_lfm2.adaptateur_pour_epoque`, testé) ; sous une demi-époque,
  l'arrêt. La borne :
  `SFT_DUREE_MIN=150`, ramenée à ce que l'échéance laisse après **65 min gardées** (`SFT_QUALITE_RESERVE_MIN=20` : par qualité,
  10 de fusion et 20 de qualité, plus 5 de marge ; la location 1 gardait 65 min pour une seule).

## 4. Le plafond mécanique
- `--plafond-seance 11.3` tout compris. Réserve ≈ 3,15 $ (trafic ≈ 0,05 $, disque arrêté 48 h ≈ 1,60 $, robots 1,50 $, le
  plafond de leur registre) : **location ≤ 8,15 $**, soit 306 min à 1,60 $/h, 279 min à 1,75, 272 min à 1,80.
- `--plafond 1.80` (prix de l'offre) et `--budget-min-min 270`. Pourquoi 270 : l'entraînement n'a son plan entier que si, à
  son début, l'échéance laisse la projection (≈ 109 min) plus 65 et 5 ; il commence vers 18 min au chemin attendu, 70 au
  chemin le plus lent du tableau (10 + 5 + 30 + 25) ; la fin de l'atelier vient 17 min avant la destruction. À 272 min, la
  borne vaut 150 min au chemin attendu et 115 au chemin le plus lent : le plan de 3 époques tient dans les deux cas
  (relecture du contradicteur : à 245 min, le chemin lent n'en laissait que 88).
- `--credit-min 9.8` (8,15 $ de location, 1,65 $ de disque et de trafic chez Vast) ; crédit lu : **16,81 $**, suffisant.
- La phase 5 ne joue que ce qui finit avant la fermeture (un essai refusé par le temps est écrit « non jouée (temps) ») ;
  une qualité n'est lancée que s'il reste 35 min (`EST_QUALITE_MIN`).
- **Au pire nominal** : 8,15 $ de location et 1,50 $ de robots, soit ≈ 9,7 $ ; 11,30 $ si en plus la copie finale échoue et
  que le disque reste arrêté 48 h.

## 5. Ce qui est nouveau dans l'outillage (défauts de la location 1 inchangés)
Chaque réglage vaut, sans rien dire, ce qu'il valait à la location 1 ; la commande de l'entraînement est alors identique.
- `SFT_CORPUS=v2` : empreinte épinglée `charge.sft_lfm2.CORPUS_V2_SHA256` ; **sur le Mac**, avant tout envoi, la porte du v2
  exigée entière et liée à l'empreinte (`porte_corpus` : `porte.json` « ok », 137 contrôles sur 137, `construction.json` et
  `corpus.jsonl` à `723d017a89f1…`) ; **sur la machine**, décompression et sha256 contre le v2, `--sha` passé à l'entraînement.
- `SFT_EPOQUES=3`, `SFT_QUALITE_EPOQUES="2 3"` : contrôlés sur le Mac et sur la machine (1 à 4 époques, la dernière toujours
  dans la liste). Avec plus d'une époque ou d'une qualité, `--sauver-par-epoque` : `entrainement/epoque-<n>/` (adaptateur,
  perte de validation par époque), tous copiés sur le Mac. **Un seul dossier servi**, `$W/lfm2-8b-a1b-sft` (le candidat de
  la location 1 : grille de vitesse, configuration de qualité, campagne v10 et `charge/x30.py` inchangés ; un garde-fou de la
  v10, `test_rien_ne_change_dans_la_v9_ni_le_routeur`, interdit de toucher `charge/x30.py`) : la dernière époque y est fusionnée
  d'abord ; une intermédiaire y est refusionnée pour sa qualité, la carte libérée avant ; la dernière y est remise avant la
  phase 5 (`$S/fusion-courante` dit l'époque servie). Chaque qualité a sa clé, calculée sur les poids servis (empreintes par
  taille et date des fichiers, refaites après chaque fusion).
- Les qualités se jouent la dernière époque d'abord. Celle d'une intermédiaire s'appelle `q-lfm2-sft-e2` (la configuration de
  la location 1, seul le nom change), sa porte `porte-qualite-e2.json` (lecture seule).
- `SFT_QUALITE_BRUT=1` : la qualité de LFM2 brut avant l'entraînement (`q-lfm2-brut`, même configuration que celle du LFM2
  entraîné, nom et modèle changés), sa porte écrite pour lecture seulement (`porte-qualite-brut.json`).
- `SFT_SANS_26B=1` : `pod/x30-26b.sh` ne télécharge aucun poids de séance (`MODELES` vide, gardé dans `reglages.env`) ;
  `pod/atelier/installer.sh` saute la tête MTP et la fusion de l'adaptateur distillé, et télécharge **les fichiers de
  `google/gemma-4-26B-A4B-it` à sa révision épinglée sans les poids** (`--exclude "*.safetensors"`, 600 s au plus) : ce sont
  ceux que la fusion recopiait tels quels, dont le tokenizer que `candidats.sh` utilise pour convertir le rejeu pour LFM2.
  **Ce qui avait besoin du 26B** : seulement ce tokenizer (le rejeu converti sert la mesure de vitesse ; la qualité et le SFT
  n'en ont pas besoin). Échec du téléchargement : la conversion échoue, LFM2 brut est déclaré indisponible et la séance ferme
  (≈ 0,35 $ perdus, à relouer avec `SFT_SANS_26B=0`).
- Le bilan (`atelier/sft/bilan.txt`) a la qualité de LFM2 brut et une ligne par époque.

## 6. Ce qui saute, sans arrêter la séance
- **Qualité de LFM2 brut refusée ou incomplète** : écrit, le SFT continue.
- **Une époque intermédiaire** non atteinte ou mal fusionnée : sa qualité sautée, écrite ; la 3e continue.
- **L'époque 3** non fusionnée : qualité et vitesse sautées, la séance ferme (comme à la location 1).
- **La qualité de la 3e sous 310** : phase 5 sautée, la séance ferme.

## 7. Les commandes exactes (orchestrateur, sur le Mac, après fusion dans master)
```
python3 pod/louer_vast.py --seance x30 --plafond-seance 11.3 --plafond 1.80 --budget-min-min 270 --credit-min 9.8 --exclure-machines 154066 --nom sft-lfm2-v2-$(date +%Y%m%d-%H%M)
SFT_SANS_CONTROLE=1 SFT_SANS_SUFFIX=1 SFT_CORPUS=v2 SFT_EPOQUES=3 SFT_QUALITE_EPOQUES="2 3" SFT_QUALITE_BRUT=1 SFT_SANS_26B=1 SFT_DUREE_MIN=150 SFT_QUALITE_RESERVE_MIN=20 bash pod/sft-lfm2-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
L=<fichier> ; sm() { bash pod/atelier/sur-machine.sh --location "$L" "$@"; }
sm --fin seance/seance.log      # « sans le 26B : tokenizer de Gemma prêt », « QUALITÉ DE LFM2 BRUT », « SFT : corpus vérifié (sha256 723d017a89f1 », « PORTE DE POURSUITE », « QUALITÉ DE L'ÉPOQUE 2 »
```
Le lanceur vérifie le corpus v2 et sa porte, le compresse en xz (`~/.cache/agent-sous-charge/corpus-lfm2/v2-22-11/corpus.jsonl.xz`),
l'envoie, et imprime ses réglages. Après la copie, le contrôle sémantique sur chaque qualité (`outils/qualite_semantique.py`,
commande de `pod/page-depense-sft-lfm2.md` § 6, une par dossier de `atelier/qualite/`), relu à la main.

## 8. Avant de louer
Tout ce qui se vérifie sans carte est fait (§ 9). Reste : le code fusionné dans master (le lancement envoie `git archive HEAD`),
l'archive xz du v2 refaite par le lanceur si besoin, et le oui écrit d'Amir.

## 9. Vérifications (22/11, sur le commit `32c8d9a`)
- **Suite complète** `charge/tests/test_*.py` : **956 tests, tous verts** (1 sauté, 1 031 s). Un premier passage avait attrapé
  le garde-fou de la v10 (`charge/x30.py` ne doit pas différer de master) : d'où le dossier unique du § 5.
- **Tests torch** `outils/test_sft_lfm2_torch.py` : **6/6** (dont `test_un_adaptateur_par_epoque` : epoque-1 à 3, chacun
  fusionnable, le dernier égal au final, une perte de validation par époque ; sans l'option, aucun dossier par époque).
- **Répétition à sec de la location 2** `/bin/bash pod/sft-lfm2-a-sec.sh`, avec les réglages exacts du § 7 : **24/24**
  (`~/.cache/agent-sous-charge/a-sec-x30/20261122-095255`) : vrai corpus v2 (5 021 séquences) envoyé en xz et revérifié ;
  ouverture sans le 26B (seul « hf download google/gemma-4-26B-A4B-it --revision 4d7ae49… --exclude *.safetensors », ni MTP
  ni fusion) et rejeu converti avec ce tokenizer ; qualité de LFM2 brut avant le SFT ; plan de 915 pas au 4e pas ; un
  adaptateur par époque ; fusions dans l'ordre 3, 2, 3 ; qualités 3 puis 2, chacune sous sa clé, avant la phase 5 ; adaptateurs
  rapatriés ; destruction après la preuve ; aucun binaire hors image appelé.
- **Répétition à sec du chemin de la relance** (`A_SEC_SFT_L2=0`, les défauts) : **19/19**
  (`~/.cache/agent-sous-charge/a-sec-x30/20261122-101217`) : la location 1 se rejoue à l'identique.
- **Contradicteur** : Codex sans quota avant 17 h 48 ; un sous-agent Opus indépendant, trois passes, **« louable »** à chacune,
  ses remarques corrigées (`banc/relecture-sft-lfm2-v2-opus-22-11.md`).
