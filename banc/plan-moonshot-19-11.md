# Plan du moonshot : un élève MoE minuscule, au moindre coût (19/11/2026)

> Corrigé après la relecture de Sol (`banc/relecture-plan-moonshot-sol-19-11.md`). Remplace le chiffrage de `banc/moonshot-eleve-moe-19-11.md` § 4 (52 à 150 $). Rien n'est loué. **Mesuré** : vient de nos
> séances ou de l'API de Vast. **Hypothèse** : à recalibrer au premier essai.

## 1. Les prix vérifiés
- **Robots (clients simulés, OpenRouter, GPT-6 Luna)**, recomptés par Sol sur les journaux (champ `cout_usd`) :
  1,775 $ pour 4 480 conversations pendant la distillation, 0,238 $ pour 580 pendant la mise au point. **≈ 0,04 centime
  par conversation, soit ≈ 4 $ pour 10 000** (5 $ avec la marge des reprises).
- **Cartes chez Vast (API, 19/11 vers 16 h, fiabilité ≥ 0,98)**, au moins cher puis en médiane :

  | Carte | À la demande | Interruptible |
  |---|---|---|
  | RTX 4090 (24 Go) | 0,36 / 0,46 $/h | 0,20 / 0,34 $/h |
  | RTX 5090 (32 Go) | 0,21 / 0,63 $/h | 0,10 / 0,51 $/h |
  | A100 SXM4 (80 Go) | 0,48 / 0,99 $/h | 0,20 / 0,41 $/h |
  | H100 SXM (80 Go) | 1,71 / 3,18 $/h | 1,47 $/h |
- **Nos traces existantes** : 2 584 conversations gardées du 31B (14 023 réponses, 17,7 M jetons), déjà payées.

## 2. Les astuces
1. **Mesurer la capacité AVANT d'entraîner.** La vitesse d'un modèle ne dépend presque pas de son entraînement. On sert les
   candidats bruts (Granite 4 H-Tiny, LFM2-8B-A1B ; tous deux pris en charge par le registre de vLLM 0.32, d'après Sol) et
   on rejoue notre trafic. **Il faut d'abord un convertisseur** (0 $, sur le Mac) : notre rejeu envoie des identifiants de
   jetons Gemma ; on reconstruit les messages et les outils avec le gabarit du candidat, on retokenise entrées et
   réponses, on recalcule le préfixe commun. La porte compare deux **plafonds** (mêmes seuils, répétitions), pas deux
   essais au même débit. Elle peut éliminer un candidat lent, pas valider la capacité finale : un élève entraîné peut faire
   plus de tours ou d'outils que le professeur.
2. **Entraîner sur une A100 80 Go ou une 5090**, pas une H100 : de 0,2 à 1 $/h au lieu de 1,75 $. Une LoRA d'un modèle de
   7 à 8B au total tient sur 80 Go ; sur 32 Go, c'est à vérifier. Seul débit mesuré : 3 430 jetons/s pour notre LoRA du 26B
   sur H100 ; celui des petits candidats sur A100 se mesure dans les premières minutes, avant d'extrapoler.
3. **Les données d'abord gratuites** : le premier entraînement réutilise les 2 584 conversations du 31B.
4. **Les tâches neuves écrites par nos sessions sur le Mac** (abonnement, 0 $ de GPU), validées en les faisant jouer.
5. **Les instances interruptibles** pour l'entraînement (point de contrôle toutes les 15 min) : environ deux fois moins
   cher.
6. **Les criblages en rejeu**, sans robots. La confirmation finale, elle, se fait avec des robots en direct au débit revendiqué.

## 3. Le plan, porte par porte
| Étape | Ce qu'on fait | Carte | Coût (hypothèse) | On continue si |
|---|---|---|---|---|
| **Porte 0** | Convertisseur de rejeu (Mac, 0 $), puis plafond des candidats bruts contre celui du 26B, même trafic converti | H100, 30 à 60 min | **≈ 1 à 2 $** | un candidat ≥ ×1,8 de plafond, contrôle du texte passé |
| **Porte 1** | LoRA des 1 ou 2 candidats retenus sur les 2 584 conversations existantes (17,7 M jetons Gemma, à retokeniser), débit mesuré d'abord ; qualité au calme sur le développement × 4 (360 conversations, robots ≈ 0,15 $) | A100 80 Go | **3 à 8 $** | ≥ 310/360, crédit W2 compris (26B distillé : 340) |
| Tâches neuves | 500 à 2 000 tâches bancaires écrites sur le Mac, validées en les jouant, test mis à part | Mac, puis H100 | ≈ 0 à 2 $ | tâches jouables par le 31B |
| Traces | 20 000 conversations du 31B (166/min mesuré, soit ≈ 2 h) | H100 | **≈ 4 $ de carte + ≈ 8 $ de robots** | traces gardées seulement si réussies |
| Entraînement | ≈ 140 M jetons par ronde, deux rondes, une époque | A100 interruptible | **5 à 25 $** (selon le débit mesuré à la porte 1) | qualité au calme ≥ 331/360 |
| Brouillonneur (facultatif) | tête MTP ou EAGLE sur notre trafic | A100 | 3 à 5 $ | gain d'acceptation mesuré |
| Confirmation | plafond en rejeu, A/B/B/A contre le 26B, puis qualité sous charge avec robots en direct au débit revendiqué | H100 | **15 à 25 $** (dont ≈ 10 $ de robots) | — |
| **Total** | | | **≈ 35 à 70 $** (dont 4 à 10 $ pour les deux portes) | |

Si la porte 0 échoue : 1 à 2 $ dépensés. Si la porte 1 échoue : 4 à 10 $. Hors de ces sommes, non chiffrés : téléchargements,
compilations, reprises d'instances interruptibles, filtrage des traces.

## 4. Risques
- **La qualité** (le principal) : un élève à 1B actif peut perdre la lecture de la politique et de la base de connaissances.
  Le seul repère publié est un 3B distillé sur τ² retail : pass^1 de 2,5 à 40 %, pass^3 à 10 %. La porte 1 joue d'abord
  W2 et W1.
- **Le support dans vLLM 0.32** : les deux architectures sont au registre (`GraniteMoeHybridForCausalLM`, `Lfm2MoeForCausalLM`).
  Granite 4 H est un hybride Mamba ; LFM2 mêle attention et convolutions courtes (1,5B actifs, pas 1B). Lanceur, gabarit,
  cache et MTP restent à essayer.
- **Le gain réel de capacité** : ×1,5 à ×3 attendu (hypothèse, `banc/moonshot-eleve-moe-19-11.md` § 3) ; la porte 0 le
  mesure.
- **La licence de LFM2** (LFM Open License v1.0) : à faire relire avant tout usage hors expérience.
