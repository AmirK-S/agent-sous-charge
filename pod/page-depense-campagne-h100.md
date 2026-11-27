# Page de dépense : la campagne officielle (protocole v8, deux H100)

> Écrite le 16/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md : « tu es en full autonomie… avance au
> maximum » ; 16/11 : « ok go, tiens-moi au courant »). Projet : environ 143 $ dépensés sur le plafond de 215 $ avant
> cette séance (`HISTORIQUE.md` § 3 : 141 à 143 $ selon les sources). Codex est en pause, à la demande d'Amir (15/11).

## 1. Ce qu'on achète (`banc/PROTOCOLE.md`, v8 en tête du fichier, § 16.5)
Deux H100 SXM chez Vast, sur **deux machines différentes**. Elles tournent en même temps, **décalées** : A joue la
référence puis la finale, B la finale puis la référence. On utilise les tâches de **test**, la **graine officielle** tirée
au dernier moment (empreinte commitée avant), et les robots en direct (GPT-6 Luna par OpenRouter, fournisseurs figés).
Sur chaque machine et pour chaque configuration :
- la qualité au calme sur 90 tâches × 4 passages (360 conversations) ;
- des paliers officiels (chauffe fixe de 10 min, fenêtre de 15 min, vidage), avec la règle v8 : départ au centre,
  montée jusqu'au premier refus ou descente jusqu'au premier validé.

Les deux configurations :
- **Référence** : la recette seule (4 096 × 32, sans gabarit ni hôte ni MTP). Grille de 22, 25, 28, 30 et 33/min.
- **Finale v8** : la pile mesurée (poids FP8, cache BF16, place 0,97, rétention 32, hôte de 400 Gio en connecteur simple
  avec le correctif de priorité, MTP 3 avec `disable_eagle_block_drop`), plus les **morceaux de préremplissage de 512**.
  Grille de 174, 185, 195, 205, 215, 226 et 236/min.

Commandes :
1. `python pod/louer_vast.py --seance campagne` (A) ;
2. `python pod/louer_vast.py --seance campagne --exclure-machines <machine de A>` (B) ;
3. `bash pod/campagne-h100-mac.sh --nom campagne-h100-<date> --cle ~/.ssh/runpod_ed25519 --a "vast …" --b "vast …"`.

Le chiffre publié est le plus bas des deux machines (§ 6), le rapport ×N/N₀ est calculé par machine, et toutes les
tentatives sont publiées.

## 2. Les prédictions, écrites avant
- **Finale v8, par machine : entre 195 et 215/min**, soit 11 700 à 12 900 clients/h ; 205/min est le plus probable. Deux
  choses peuvent faire baisser la limite par rapport au rejeu des séances de repérage :
  - les tâches de test sont plus longues de 4 à 17 % en mots ;
  - les robots en direct réfléchissent avec leur propre rythme.
  Écart entre les deux machines : sous 10 %.
- **Référence : entre 25 et 30/min** (1 657 clients/h mesurés le 09/11, soit 27,6/min).
- **Rapport ×N/N₀ : entre ×6,8 et ×8,0**, avec ×7,4 le plus probable.
- **Qualité au calme de la finale, sur les tâches de test : entre 88 et 93 %** (331/360 en développement le 10/11).
  Tous les scénarios restent au-dessus de 50 %, et l'écart contre la référence est dans ± 3 points.

## 3. Le coût, plafonné
- **Cartes** : Vast, H100 SXM, 1,767 $/h au Japon (deux offres sur deux machines, 154066 et 154060, trouvées le 16/11
  à 13 h 24). Le prix est borné à 2,05 $/h par `louer_vast.py --seance campagne`. Environ 7 h par machine, soit
  **environ 25 $ pour les deux**. Au pire, la minuterie de 540 min plus 40 min de démarrage et d'arrêt fait
  17,1 $ par machine, **34,2 $ pour les deux**. Crédit Vast : 38,77 $, ce qui suffit au pire.
- **Robots** : environ 42 000 conversations, **environ 16 $, 25 $ au pire**. Crédit OpenRouter au 16/11 : 42 $ sur le
  compte, partagé avec les autres usages d'Amir.
- **Plafond de la campagne : 60 $.** Après : environ 184 $ attendus, **202 $ au pire**, sous le plafond de 215 $.
- Point à Amir au passage de 150 $ et de 175 $ (règle des 25 $).

## 4. Conditions avant de louer
- [x] Répétition à sec de la campagne v8 réussie (`pod/campagne-h100-a-sec.sh`, 54 contrôles sur 54 ; `~/.cache/agent-sous-charge/a-sec-campagne/20261116-132153`).
- [x] Tests de charge et d'outils verts (190 et 172, plus 21 de location après les changements de `louer_vast.py`).
- [x] Protocole v8 gelé par le commit 841fc3b ; sha256 `d5f681f92e98ddf0d83eb80e115b001edc0cdd9bcb2778fd56b3443578296dfc` (`banc/empreinte-protocole-v8.txt`).
- [x] Graine officielle tirée le 16/11 à 13 h 50, empreinte `134072538d27d3de…` commitée dans `banc/graine-officielle.txt` ; la graine reste hors dépôt jusqu'après la séance.
- [x] Réseau du Mac (0,4 s), secteur (100 %), crédits Vast 38,69 $ et OpenRouter 42 $ vérifiés à 13 h 51 ; aucune instance ; 4 offres retenues.
