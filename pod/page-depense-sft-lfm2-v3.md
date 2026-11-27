# Page de dépense : location 3 du plan du 22/11 (LFM2 entraîné 5 époques sur le corpus v3, sans LFM2 brut ni vitesse)

> Préparée le 22/11/2026 par une session de travail, **rien n'est loué**. Elle demande un **oui écrit d'Amir** :
> **≈ 4,7 $ attendus (5,6 $ à 1,75 $/h), 13,0 $ au plus tout compris**, sans dépôt : le crédit Vast relu le 22/11, **13,14 $**,
> couvre la part Vast du plafond (11,5 $). Projet ≈ 368,8 $ avant, **≈ 373,5 $ attendus après**, **≈ 380,2 $ au pire
> nominal, 381,8 $ au plafond** : c'est **au-dessus des 376,0 $ au pire** de la page de la location 2, donc un nouveau oui.
> Pièces : corpus `outils/corpus_lfm2_v3.py` (`mesures/corpus-lfm2-v3-22-11.md`) ; enchaînement `pod/atelier/sft-lfm2.sh` ;
> entraînement et fusion `pod/sft_lfm2.py` ; règles `charge/sft_lfm2.py` ; lanceur du Mac `pod/sft-lfm2-mac.sh` ;
> répétition `pod/sft-lfm2-a-sec.sh` (`A_SEC_SFT_L3=1`) ; tests `charge/tests/test_sft_lfm2.py` (classe `TestLocation3`),
> `charge/tests/test_corpus_lfm2_v3.py`. Page sœur : `pod/page-depense-sft-lfm2-v2.md` (location 2, dont celle-ci reprend les
> réglages et les mesures).

**La question à Amir, en une phrase** : tu valides environ 4,7 $ (13,0 $ au plus, sans dépôt, le crédit Vast suffit) pour
entraîner LFM2 5 époques sur le corpus v3, nettoyé de 97 conversations fautives du professeur, et voir si cela le rapproche
du 26B distillé (340/360 au calme) ?

## 1. Ce qu'on achète, et pourquoi
La location 2 a donné **317/360** au calme (corpus v2, 3 époques, porte de 310 passée), **296/360 réussies et sans faute** à la
relecture, **309 sans signal grave** au contrôle par règles, contre 340/360 au calme et 327 sans signal grave pour le 26B distillé. L'époque 3 bat l'époque 2
à la relecture (296 contre 284) : **plus d'époques aide encore**. Et le corpus v2 contient des conversations fautives du 31B
(les 97 du v3 : graves pour deux lecteurs ou pour une règle grave). Cette location mesure **les deux leviers ensemble**, sur
une seule H100, l'atelier de toujours (échéance absolue, fin par la machine, copie continue, preuve liée), phases bornées :

| # | Phase | Ce qu'elle tranche |
|---|---|---|
| 0 | Test de chaleur, ouverture **sans le 26B** (comme la location 2) | ni ses poids, ni sa tête MTP, ni sa fusion |
| 1 | ~~Qualité de LFM2 brut~~ **sautée** (`SFT_QUALITE_BRUT=0`) | déjà mesurée : 8/360 |
| 2 | SFT LoRA BF16 sur le **corpus v3** (`6da9163b5beb…`), **5 époques**, même recette (rang 32, 1e-4, cosinus), **un adaptateur par époque** | l'élève entraîné plus longtemps, sur un corpus plus propre |
| 3 | Fusion de l'époque 5 dans `$W/lfm2-8b-a1b-sft`, la carte libre, puis de l'époque 4, puis de la 3 (10 s chacune) | trois modèles servis tour à tour |
| 4 | Qualité au calme après la **5e**, puis la **4e**, puis la **3e** (la dernière d'abord : elle porte la porte, jamais refusée faute de temps derrière une autre) | la courbe ; la porte de 310/360 se lit sur la 5e |
| 5 | **Hors chemin** (`SFT_SANS_VITESSE=1`) : ni vitesse, ni grille, ni remise de la 5e époque | déjà mesurée (963 tenu, 1 107 saturé, location 2) : même architecture, mêmes poids de base |

Pas de suffix (`SFT_SANS_SUFFIX=1`), pas de contrôle technique (`SFT_SANS_CONTROLE=1`), sans le 26B (`SFT_SANS_26B=1`).

## 2. Lecture écrite d'avance
Repères : **317/360** (location 2, v2, 3 époques) ; 296 réussies sans faute (relecture) ; 309 réussies sans signal grave (règles) ;
340 / 327 pour le 26B distillé. Le bruit d'une mesure est d'environ 8 conversations, celui d'un écart entre deux d'environ 11
(`mesures/qualite-lfm2-sft-22-11.md` § 9) : **un écart de moins de 15 ne se lit pas**. Les adaptateurs des époques 3 et 4 ne sont
**pas** des entraînements de 3 ou 4 époques (le taux n'est pas descendu au bout du cosinus : `lr_a_la_sauvegarde` dans
leur `adaptateur.json`) : ce sont des points de courbe ; seule l'époque 5 est un entraînement fini.

**Règle corrigée après la relecture de Sol** (`banc/relecture-sol-sft-lfm2-v3-22-11.md`), écrite avant tout résultat :

1. **Un seul candidat : l'époque 5**, le seul entraînement fini. Les époques 3 et 4 sont mesurées pour décrire la courbe ;
   **aucune n'est jamais choisie à sa place**, quel que soit son score. Pas de bascule sur le bruit du calme.
2. **Porte de poursuite** sur l'époque 5 seule : ≥ 310/360 au correcteur. Sous 310 : on garde l'adaptateur de la location 2
   (époque 3 du v2) comme meilleur LFM2, et on ne relance pas de SFT de cette forme.
3. **Le choix LFM2 ou 26B pour la v10 ne se fait jamais sur le correcteur seul.** Critère, mêmes conditions pour les deux :
   - mêmes 360 passages (mêmes tâches, même graine de développement 2026 ; vérifié le 22/11 : le calme du 26B distillé du 17/11 et
     celui de la location 2 ont **les mêmes 360 identifiants de passage**, 360 en commun) ;
   - même mesure : « réussie au correcteur et sans faute confirmée », par la même chaîne (lecteur Sonnet puis contradicteur
     Opus, workflow de `mesures/relecture-lfm2-location2-22-11.md`), appliquée à l'époque 5 et au 26B distillé ; le contrôle
     par règles (`outils/controle_regles.py`) en appui ;
   - paires appariées par passage ; une paire tombée pour le robot sort pour les deux ;
   - **LFM2 est porté en v10 seulement s'il est non inférieur** : borne basse unilatérale à 95 % de la différence appariée
     (LFM2 moins 26B) au-dessus de **−5 points**. Sinon (inférieur ou inconcluant), le 26B distillé reste le candidat v10,
     et un DAgger ciblé de LFM2 est proposé à part, chiffré.
5. **Plan réduit** (l'échéance ne laisse pas les 5 époques : l'adaptateur final remplace une époque 5 incomplète, écrit au
   journal) : cet adaptateur **n'est pas** un entraînement fini de 5 époques. Sa qualité se mesure et s'écrit, à titre
   descriptif ; **il n'entre pas dans la comparaison avec le 26B et ne peut pas être porté en v10.** Le meilleur LFM2
   reste celui de la location 2 ; une relance du plan entier se propose à part, chiffrée.
4. **Ce que l'essai ne sépare pas**, écrit pour ne pas le surinterpréter : corpus et nombre d'époques changent ensemble ;
   W3 et la courbe 3, 4, 5 sont **descriptifs**. Ils ne prouvent ni que le nettoyage joue, ni le meilleur nombre d'époques
   (les sauvegardes 3 et 4 sont des étapes d'un cosinus prévu pour 5, pas des entraînements finis).

## 3. Le coût, phase par phase, depuis la location 2
Source : `~/.cache/agent-sous-charge/seances/sft-lfm2-v2-20261122-1214.finale/seance/seance.log` et le journal de la
carte : 2 h 31 de location à **1,46 $/h** (3,67 $ de carte), robots 0,47 $ pour trois qualités (≈ 0,157 $ chacune) ; **sans la
phase 5 (31 min) la séance a duré ≈ 120 min**. L'entraînement de la location 2 : 915 pas en 86,7 min (**5,69 s par pas** ; 7,13 s
mesurés à la location 1, 6,75 s projetés au 4e pas de la location 2).

Le corpus v3 : **4 681 séquences d'apprentissage, 293 pas par époque** (305 au v2), 35,6 M jetons par époque (37,0 M),
**1 465 pas pour 5 époques** ; le pas coûte pareil (≈ 7 600 jetons par séquence dans les deux).

| Phase | Location 2 (mesuré) | Location 3 (attendu) | « Au pire » |
|---|---|---|---|
| Location, chaleur, envois, ouverture sans le 26B (facturation → lancement), LFM2 brut prêt | 10,2 min | 10 | 45 (attente bornée) |
| Qualité de LFM2 brut | 7,7 min | **0** | 0 |
| SFT : chargement, validations | ≈ 1 min | 1,5 | 10 |
| SFT : époques | 86,7 min (915 pas, 3 époques) | 1 465 × 5,69 s = **139 min** | 190 (borne) |
| Fusions (5, puis 4, puis 3) | 3 × 10 s | 0,5 | 30 |
| Qualités des époques 5, 4, 3 | 6,2 + 5,5 (époques 3 et 2) | 6,2 + 5,5 + 5,5 = **17,2** | 60 |
| Fermeture, copie vérifiée (cinq adaptateurs), destruction | 2,2 min | 3 | 17 |
| Phase 5 (vitesse) | 30,7 min | **0 (hors chemin)** | 0 |
| **Total** | **≈ 120 min sans la phase 5** | **≈ 171 min** | |

- **Attendu ≈ 171 min de location** : **4,16 $ à 1,46 $/h** (3,67 $ pour 150,7 min à la location 2 : même prix, même machine
  possible), **4,99 $ à 1,75 $/h**, plus ≈ 2 % de disque et de trafic, plus **≈ 0,47 $ de robots** (3 qualités à ≈ 0,157 $) :
  **≈ 4,7 $ (5,6 $ à 1,75 $/h)**.
- **La règle de durée** (`pod/sft_lfm2.py plan_pas`, inchangée) : au 4e pas, la vitesse mesurée projette le plan entier :
  1 465 pas × 6,75 s ≈ **165 min** (175 min à 7,13 s). La borne `SFT_DUREE_MIN=190` laisse 25 min de marge sur la projection
  de la location 2 et 15 min sur la pire connue. Sous la borne : le plan entier ; sinon le plus de pas qui tiennent (le plan
  réduit, l'époque 5 alors incomplète : l'adaptateur final la remplace, c'est écrit au journal ; une époque intermédiaire non
  atteinte voit sa qualité sautée) ; sous une demi-époque, l'arrêt. Elle se garde ramenée à ce que l'échéance laisse après
  **95 min gardées** (`SFT_QUALITE_RESERVE_MIN=20` : par qualité 10 de fusion et 20 de qualité, trois qualités, plus 5 de marge).

## 4. Le plafond mécanique
Ce plafond tient **sous les hypothèses de `pod/louer_vast.py`** : disque arrêté au plus 48 h, trafic au plus celui estimé, registre des robots plafonné, et destruction ou arrêt effectifs. L'orchestrateur suit la séance jusqu'à la destruction vérifiée (`etat_vast` : absente) ; la garde du Mac reste active jusque-là.
- `--plafond-seance 13.0` tout compris. Réserve ≈ 3,15 $ (trafic ≈ 0,05 $, disque arrêté 48 h ≈ 1,60 $, robots 1,50 $, le
  plafond de leur registre, comme à la location 2 ; `pod/louer_vast.py` la recalcule à la location) : **location ≤ 9,85 $**,
  soit 328 min à 1,80 $/h, 337 à 1,75, 405 à 1,46 (le prix de la location 2).
- `--plafond 1.80` (prix de l'offre) et `--budget-min-min 325` : la location doit financer au moins 325 min **au prix
  plafond**. Pourquoi 325 : le plan entier tient si, à l'entrée de l'entraînement, l'échéance laisse 190 min de borne, 95 de
  qualités et 5 de chargement (290), et la fin de l'atelier vient 17 min avant la destruction ; l'entraînement commence vers
  11 min au chemin attendu : 11 + 290 + 17 = 318 ≤ 325. Au chemin le plus lent (45 min avant l'entraînement) **et** au prix
  plafond de 1,80, la borne tombe à 166 min : le plan entier (165 min projetées) tient encore de justesse ; au prix réel de
  1,46 $/h, l'échéance est à 405 min et rien ne contraint.
- `--credit-min 11.5` (9,85 $ de location, 1,65 $ de disque et de trafic chez Vast) ; crédit lu : **13,14 $**, suffisant, avec
  1,64 $ de marge : **pas de dépôt**. Si le crédit baisse d'ici la location, `louer_vast.py` refuse de louer (le
  contrôle est le sien, pas le mien).
- Au pire nominal : 9,85 $ de location et 1,50 $ de robots, soit **≈ 11,35 $** ; 13,0 $ si en plus la copie finale échoue et
  que le disque reste arrêté 48 h.
- Aucune phase 5, donc aucun essai refusé « faute de temps » : la séance ferme après la qualité de la 3e époque.

## 5. Ce qui est nouveau dans l'outillage (défauts de la location 2 inchangés)
Chaque réglage vaut, sans rien dire, ce qu'il valait à la location 2 ; la commande de l'entraînement est alors identique.
- `SFT_CORPUS=v3` : empreinte épinglée `charge.sft_lfm2.CORPUS_V3_SHA256` (`6da9163b5beb…`, 4 827 séquences, 2 451
  conversations) ; **sur le Mac**, avant tout envoi, la porte du v3 exigée entière et liée à l'empreinte (`porte_corpus` :
  `porte.json` « ok », **24 contrôles sur 24**, `construction.json` et `corpus.jsonl` à `6da9163b5beb…`) ; **sur la machine**,
  décompression et sha256 contre le v3, `--sha` passé à l'entraînement. Le v1 et le v2 sont intacts.
- `SFT_EPOQUES=5` (la borne passe de 4 à 5 : `EPOQUES_MAX`), `SFT_QUALITE_EPOQUES="3 4 5"` : contrôlés sur le Mac et sur la
  machine (la dernière toujours dans la liste). Avec plus d'une époque, `--sauver-par-epoque` : `entrainement/epoque-<n>/`
  (adaptateur, perte de validation par époque), cinq dossiers copiés sur le Mac. **Un seul dossier servi**,
  `$W/lfm2-8b-a1b-sft` : l'époque 5 y est fusionnée d'abord, puis la 4, puis la 3 (`$S/fusion-courante` dit l'époque servie ;
  elle vaudra « 3 » à la fin). Chaque qualité a sa clé, calculée sur les poids servis.
- **`SFT_SANS_VITESSE=1`** (nouveau) : la phase 5 est hors chemin même si la porte passe ; la dernière époque n'est plus
  remise dans `$FUS` (10 s et un risque en moins) ; écrit au journal (« phase 5 hors chemin ») ; validé à l'entrée de l'atelier
  (une valeur autre que 0 ou 1 arrête avant le SFT) et par le lanceur du Mac (code 3) ; ajouté aux réglages tracés
  (`pod/x30-26b.sh`, `reglages.env`). Défaut 0 : la phase 5 se joue comme à la location 2.
- `SFT_QUALITE_BRUT=0` : pas de qualité de LFM2 brut (`SFT_QUALITE_BRUT=1` reste la qualité de la location 2).
- Le bilan (`atelier/sft/bilan.txt`) a une ligne par époque (5, 4, 3) et « vitesse : non jouée ».

## 6. Ce qui saute, sans arrêter la séance
- **Une époque intermédiaire** (4 ou 3) non atteinte ou mal fusionnée : sa qualité sautée, écrite ; les autres continuent.
- **L'époque 5** non fusionnée : toutes les qualités sautées, la séance ferme (comme à la location 2).
- **La qualité de la 5e sous 310** : sans effet sur la suite (pas de phase 5), la séance ferme après les deux autres qualités.
- **Plan réduit par la règle de durée** : l'adaptateur final remplace l'époque 5, écrit ; ce n'est pas 5 époques pleines (à lire
  comme tel).

## 7. Les commandes exactes (orchestrateur, sur le Mac, après fusion dans master)
```
python3 pod/louer_vast.py --seance x30 --plafond-seance 13.0 --plafond 1.80 --budget-min-min 325 --credit-min 11.5 --exclure-machines 154066 --nom sft-lfm2-v3-$(date +%Y%m%d-%H%M)
SFT_SANS_CONTROLE=1 SFT_SANS_SUFFIX=1 SFT_CORPUS=v3 SFT_EPOQUES=5 SFT_QUALITE_EPOQUES="3 4 5" SFT_QUALITE_BRUT=0 SFT_SANS_26B=1 SFT_SANS_VITESSE=1 SFT_DUREE_MIN=190 SFT_QUALITE_RESERVE_MIN=20 bash pod/sft-lfm2-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
L=<fichier> ; sm() { bash pod/atelier/sur-machine.sh --location "$L" "$@"; }
sm --fin seance/seance.log      # « sans le 26B : tokenizer de Gemma prêt », « SFT : corpus vérifié (sha256 6da9163b5beb », « PORTE DE POURSUITE », « QUALITÉ DE L'ÉPOQUE 4 », « QUALITÉ DE L'ÉPOQUE 3 », « phase 5 hors chemin »
```
Le lanceur vérifie le corpus v3 et sa porte, le compresse en xz (`~/.cache/agent-sous-charge/corpus-lfm2/v3-22-11/corpus.jsonl.xz`),
l'envoie, et imprime ses réglages (dont `SFT_SANS_VITESSE=1`). Après la copie, sur le Mac (0 $ de GPU) : le contrôle sémantique
sur chaque qualité (`outils/qualite_semantique.py`, commande de `pod/page-depense-sft-lfm2.md` § 6, une par dossier de
`atelier/qualite/`), le contrôle par règles (`python3 -m outils.controle_regles controler --donnees <textes>`), et la relecture
des 3 × 360 conversations si la lecture du § 2 le demande.

## 8. Avant de louer
Tout ce qui se vérifie sans carte est fait (§ 9). Reste : le code fusionné dans master (le lancement envoie `git archive HEAD`),
l'archive xz du v3 refaite par le lanceur si besoin, et le oui écrit d'Amir.

## 9. Vérifications (22/11)
- **Corpus v3** : porte 24/24 (`python3 -m outils.corpus_lfm2_v3 porte`) ; 15 tests `charge/tests/test_corpus_lfm2_v3.py`, verts.
- **Tests ciblés** `charge.tests.test_sft_lfm2` (dont `TestLocation3`) et `test_corpus_lfm2_v3` : **58/58** (venv-tau). `outils/test_sft_lfm2_torch.py` : non touché, `pod/sft_lfm2.py` inchangé.
- **Suite complète** `charge/tests` : 976 tests, 4 échecs, tous de timing (`test_copie_archive`, `test_continu`, `test_atelier_v10`, `test_moteur_multi`), sans lien avec ces changements ; relancés seuls, 3 échouaient encore sous une charge machine d'environ 300. **Comparés ensuite** : sur master avant la fusion (`c33e303`), 67/67 ; sur master après la fusion (`db0b9d8`), charge redescendue à 45, `test_copie_archive`, `test_continu`, `test_atelier_v10`, `test_moteur_multi` : **75/75**. Échecs dus à la charge, pas au code.
- **Répétition à sec de la location 3** avec les réglages exacts du § 7 (`A_SEC_SFT_L3=1 /bin/bash pod/sft-lfm2-a-sec.sh`) : **23/23** (`~/.cache/agent-sous-charge/a-sec-x30/20261122-171824`) : vrai corpus v3, plan de 5 époques, cinq adaptateurs, fusions 5, 4, 3, qualités dans cet ordre, ni LFM2 brut ni phase 5.
- **Répétitions des défauts** : location 2 **24/24** (`…/20261122-174953`), relance de la location 1 **19/19** (`…/20261122-180910`).
- **Contradicteur** : Sol, deuxième passe (`banc/relecture-sol-sft-lfm2-v3-22-11-passe2.md`) : points levés sauf le cas du plan réduit, écrit au § 2 point 5 ; puis Sol, 22/11 vers 18 h 25, « non louable » sur la seule règle de lecture (`banc/relecture-sol-sft-lfm2-v3-22-11.md`) ; règle réécrite au § 2, plafond précisé au § 4, tests comparés à master. Le reste vérifié par Sol : sha du corpus et des retraits, porte 24/24, réglages transmis, défauts inchangés pour les locations 1 et 2.
