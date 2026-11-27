# Corpus SFT v3 de LFM2-8B-A1B (22/11/2026)

> Sans GPU, rien loué, 0 $. Le v3 est le v2 **moins** ses conversations fautives : aucune conversation n'est écrite,
> réécrite ni corrigée (jamais avec Claude : conditions d'Anthropic). Outil `outils/corpus_lfm2_v3.py` (reprend la chaîne
> du v2 : provenance, construction, rejeu hérité, porte, empreintes, manifeste), tests `charge/tests/test_corpus_lfm2_v3.py`.
> Sorties lourdes : `~/.cache/agent-sous-charge/corpus-lfm2/v3-22-11/`. Dans le dépôt : la liste des retraits
> `mesures/corpus-lfm2-v3-22-11-retraits.jsonl` (empreinte épinglée `6693cee035d2…`) et le manifeste léger
> `mesures/corpus-lfm2-v3-22-11-manifeste.jsonl`.

## En bref

- **2 451 conversations, 4 827 séquences, 13 197 cibles, 707 602 jetons supervisés**, 9 852 jetons au plus ; porte du v3
  **24 contrôles sur 24**. Corpus sha256 `6da9163b5beb…`. Contre le v2 : **−97 conversations (−3,8 %)**, −194 séquences, −550
  cibles, −29 460 jetons supervisés (−4,0 %), −1,49 M jetons en tout (−3,9 %).
- **Retiré : 97 conversations** = graves aux deux passes de lecture (62) ∪ signalées « grave » par `outils/controle_regles.py`
  sur le v2 (84). Détail : 49 dans les deux ensembles, **13 aux deux passes seulement**, **35 aux règles seulement**.
  Parmi les 45 conversations graves pour une seule passe, **26 sont retirées** (les règles les signalent aussi, elles sont dans
  les 84) et **19 restent** (les règles ne les signalent pas).
- **Presque tout est W3** : 76 des 97 (litiges), puis S1 16 (mot portugais, carte volée), S3 4, W2 1, S2 et W1 0.
- **Aucune tâche ne passe sous 6** : la garde de couverture n'a rien dû faire (aucune conversation gardée pour la tenir).
  Le plus bas est `W1-plusieurs-04` à **6, déjà 6 au v2** (aucun retrait), puis `W3-nonrecu-petit-01` à 12 (38 au v2).
- **Les règles graves ne voient plus rien dans le v3** (0 conversation gardée avec un signal grave, recalculé par la
  porte), et aucune phrase fausse de déblocage n'y reste.

## 1. Ce qui est retiré, et pourquoi

Sources : `mesures/etiquetage-corpus-v2-22-11.md` (deux passes de lecture sur 2 548 conversations : A Sonnet, B Opus,
`croisement.json` épinglé `4803b5f0f25f…`) et `mesures/controle-regles-22-11.md` (26 règles déterministes, appliquées à
`source.jsonl` du v2 : 84 conversations avec au moins un signal grave).

| Motif | Conversations |
|---|---|
| Graves aux deux passes **et** signalées par les règles | 49 |
| Graves aux deux passes seulement | 13 |
| Signalées par les règles seulement (35 sans l'avis des deux lecteurs, dont 26 jugées graves par une seule passe) | 35 |
| **Retraits** | **97** |

Règles graves qui ont déclenché un retrait (une conversation peut en porter plusieurs) : `bien_non_recu_sans_date_livraison`
39, `credit_provisoire_refuse_a_tort` 24, `mot_hors_francais` 16, `hausse_plafond_interdite` 3, `contestation_avant_livraison` 3,
`credit_motif_faux` 1. Les deux premières sont les défauts du règlement 8.2 (date de livraison jamais demandée) et 8.4 (champ
`credit_provisoire_possible` calculé sur le montant entier : défaut du banc).

Ce que le v3 **ne retire pas** : les conversations seulement « douteuses », les 19 jugées graves par une seule passe que les
règles ne voient pas, et tout ce qu'aucun des deux contrôles ne voit. Les règles voient à peu près la moitié des
fautes (rappel mesuré 56 % sur LFM2) : le v3 est plus propre, pas sans faute.

## 2. Effectifs, par scénario

| | S1 | S2 | S3 | W1 | W2 | W3 | Total |
|---|---|---|---|---|---|---|---|
| Conversations v2 | 450 | 452 | 436 | 385 | 397 | 428 | 2 548 |
| Retraits | 16 | 0 | 4 | 0 | 1 | 76 | **97** |
| **Conversations v3** | **434** | **452** | **432** | **385** | **396** | **352** | **2 451** |
| Jetons supervisés v3 | 115 755 | 94 143 | 105 277 | 189 073 | 101 981 | 101 373 | 707 602 |
| Jetons supervisés v2 | 124 174 | 94 143 | 106 112 | 189 073 | 102 255 | 121 305 | 737 062 |

W3 perd 18 % de ses conversations et 16 % de ses jetons supervisés (le pire scénario de LFM2 entraîné, 39/60 à la
location 1, était aussi celui qui concentrait les fautes du professeur).

## 3. Couverture par tâche (72 tâches, 12 touchées)

Règle : une tâche ne descend jamais sous 6 conversations ; si un retrait l'y faisait tomber, les moins fautives auraient été
gardées (`choisir_retraits`, testé). **Aucune ne l'a été**, aucune tâche n'est perdue, le minimum du v3 est 6.

| Tâche | v2 | v3 | Retraits |
|---|---|---|---|
| W3-nonrecu-petit-01 | 38 | **12** | 26 |
| W3-horsdelai-01 | 37 | 22 | 15 |
| W3-horsdelai-02 | 37 | 23 | 14 |
| W3-montant-03 | 38 | 25 | 13 |
| S1-vol-03 | 37 | 26 | 11 |
| S1-vol-01 | 36 | 31 | 5 |
| W3-montant-01 | 38 | 33 | 5 |
| S3-encours-01 | 38 | 35 | 3 |
| W3-doublon-03 | 26 | 24 | 2 |
| S3-duree-02, W2-report-03, W3-doublon-01 | 37, 38, 26 | 36, 37, 25 | 1 chacune |

À noter : `W3-nonrecu-petit-01` (bien non reçu, petit montant) tombe à 12 conversations, au-dessus du plancher de 6 mais bien
sous les 38 du v2 : c'est la tâche qui perd le plus de conversations (bien non reçu : date de livraison jamais demandée, règle 8.2). Le risque est que LFM2 voie moins
d'exemples justes de ce cas ; la relecture de l'époque 5 le dira.

## 4. Ce qui est vérifié, et par quoi

La porte du v3 (`python3 -m outils.corpus_lfm2_v3 porte`, 24 contrôles, ≈ 90 s) relit tout elle-même :
1. la base : porte du v2 passée en entier (137/137), corpus, source et relus du v2 aux empreintes épinglées ;
2. les retraits : fichier à son empreinte, 97 retraits, tous dans le v2, chacun avec un motif connu ;
3. **les trois fichiers du v3 sont, ligne à ligne et octet pour octet, ceux du v2 sans les retraits**, dans l'ordre, sans
   aucune ligne en trop ; mêmes identifiants dans source, corpus et relus ;
4. effectifs (conversations, séquences, cibles, jetons, par tâche, par scénario, par origine) recalculés depuis les fichiers
   et égaux à `construction.json` ; empreintes liées entre provenance, construction, rejeu et fichiers ;
5. couverture : toute tâche à 6 conversations ou plus, aucune tâche perdue, effectif par tâche = v2 moins ses retraits ;
6. contenu : **aucun signal grave** des 26 règles sur les 2 451 gardées, aucune phrase fausse de déblocage, longueur maximale
   sous 32 768 ;
7. rejeu à blanc : **hérité du v2** (2 548 sur 2 548 réussies), valable parce que chaque ligne du v3 est une ligne du v2
   inchangée ; écrit comme tel dans `rejeu.json` (`herite_du_v2`), jamais refait ici ;
8. fichiers inchangés pendant la porte.

Chaque défaut ferme la porte (tests : ligne modifiée, ligne en trop, retrait sans motif ou hors du v2, tâche sous 6, base du
v2 ou retraits d'une autre empreinte, signal grave ou phrase restants).

## 5. Pour l'entraînement

- Empreinte épinglée dans `charge/sft_lfm2.py` : `CORPUS_V3_SHA256`, 4 827 séquences, 2 451 conversations, porte de 24
  contrôles ; `SFT_CORPUS=v3`. Le v1 et le v2 ne changent pas.
- Au même partage apprentissage et validation que le v2 (3 %, graine 0) : **4 681 séquences d'apprentissage, 293 pas par
  époque** (305 au v2), 35,6 M jetons par époque (37,0 M au v2) ; 5 époques = **1 465 pas**.

## 6. Limites

- Le v3 retire 97 conversations : on ne mesure pas à part l'effet du corpus et celui des époques en plus (5 au lieu de 3).
  Une seule location les mélange ; la page de dépense écrit comment le lire.
- Les deux contrôles ne voient qu'une partie des fautes (lecteurs : sévérité inégale, Opus plus que Sonnet ; règles : rappel
  56 %). Un retrait n'est pas une preuve de faute, c'est « grave pour deux lecteurs » ou « grave pour une règle précise ».
- S2 n'a été lu que partiellement par la passe B (3 lots sur 12) : ses fautes éventuelles hors règles ne sont pas retirées.
