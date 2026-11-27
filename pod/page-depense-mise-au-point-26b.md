# Page de dépense : la mise au point de la v9 (L_FINALE et le gabarit corrigé, une H100, sans robots en charge)

> Écrite le 17/11/2026 par une session de travail pour l'orchestrateur (mode automatique, CLAUDE.md). Budget : plafond
> de 260 $ (16/11 au soir) ; dépensé avant : **à relever au lancement**. Rien n'est loué tant que les cases du § 5 ne
> sont pas cochées.

## 1. Ce qu'on achète
**Une** H100 SXM chez Vast (au moins 500 Gio de mémoire de conteneur, mesurés par la machine), pour une séance courte
(`pod/mise-au-point-26b.sh`, minuterie de 2 h 30) qui donne les deux valeurs que la v9 attend avant son gel :
`L_FINALE` (le centre de la grille officielle) et `GABARIT_26` (le gabarit actuel ou le gabarit corrigé). Règles écrites
avant, une fonction chacune : `charge/mise_au_point.py` (tests : `charge/tests/test_mise_au_point.py`) ; bloc v9 du
protocole (`banc/PROTOCOLE.md`).
1. **La finale v9, servie exactement comme la campagne** (`pod/campagne26-h100.sh`) : 26B-A4B en deux instances derrière
   le routeur, agent maxi ; les poids distillés si l'adaptateur est donné (voie A : refondu sur la machine, environ
   10 min), sinon le 26B d'origine.
2. **L'enregistrement du trafic naturel** : 400 conversations de **développement** (jamais de test), robots en direct,
   32 à la fois, graine neuve 7301117 (refusée par la machine si c'est 2026, la v8, la v9 ou celle de la distillation),
   textes complets, tokens de chaque appel.
3. **Le rejeu sans robots** (le coût dominant d'une montée en direct, les robots, disparaît) : paliers courts (chauffe
   120 s, fenêtre 300 s, conditions du § 7), montée 300, 360, 430, 520, 620, 740/min puis pas de 5 % jusqu'au premier
   rejet. **Genou** = le dernier palier validé ; **L_FINALE = genou × 0,95**.
4. **Le bras « gabarit corrigé »** : le même trafic réécrit comme le gabarit corrigé l'aurait rendu (après un résultat
   d'outil, le bloc de réflexion vide au lieu de `\n` : 87 % des sorties après outil reprises par le cache au lieu de 7 %,
   mesuré sur l'enregistrement du 10/11), rejoué au genou du témoin puis à + 5 %, même calendrier ; s'il gagne, le
   service redémarre avec le gabarit corrigé (`pod/tool_chat_template_gemma4_outils_figes_corrige.jinja`, empreinte
   `16fe731d…`, vérifiée), son effet est contrôlé sur le `/tokenize`, et sa **qualité au calme** est mesurée
   (développement × 2 = 180 passages, robots en direct), appariée aux mêmes 180 passages de l'enregistrement.
5. **Règle écrite d'avance** : le gabarit corrigé est retenu s'il **gagne au moins 3 % au genou** (il passe le palier à
   + 5 % que le témoin n'a pas passé) **sans perdre plus d'1 point de qualité** ; sinon le gabarit actuel. S'il est
   retenu et qu'il reste du temps, sa montée continue par pas de 5 % pour donner son propre genou ; L_FINALE est alors son
   genou × 0,95.

Commandes :
1. `python pod/louer_vast.py --seance mise-au-point --chercher-seulement`, puis sans `--chercher-seulement` (prix borné
   à 2,15 $/h pour rester sous 7 $ avec 150 + 40 min) ;
2. `bash pod/mise-au-point-26b-mac.sh --nom mise-au-point-26b-<date> --cle ~/.ssh/runpod_ed25519 --machine "vast <id> root@<ip> <port>"`
   et, si les poids distillés sont retenus, `--adaptateur ~/.cache/agent-sous-charge/seances/distillation-26b-<date>/entrainement` ;
3. à la fin, le même script inscrit `L_FINALE` et `GABARIT_26` dans le bloc v9 du protocole (sans commit, sans gel) et la
   provenance dans `banc/mise-au-point-v9.json` ; l'orchestrateur relit, puis gèle par un commit.

## 2. Les prédictions, écrites avant
- **Genou du témoin : 430 à 500/min** (26 000 à 30 000 clients/h). Appuis : le 26B en deux instances sans l'agent maxi
  a validé 370/min et s'est effondré à 462 en rejeu (11 et 12/11) ; l'agent maxi fait 27 % d'appels en moins, mais le
  26B est limité par le Python par appel et les appels du maxi sont plus longs. Donc **L_FINALE ≈ 410 à 475**.
- **Gabarit corrigé : retenu avec une chance sur trois environ.** Il retire environ 14 tokens non servis par appel
  (≈ 5 % du calcul, `banc/analyses-16-11/RESULTATS.md` § 1), mais le 26B est limité par le coût par appel, pas par les
  tokens : le gain au genou sera probablement sous 3 %. Qualité : écart attendu dans ± 1 point (+3 tokens par tour
  d'outil dans les prompts, le modèle voit enfin ce qu'il a écrit).
- Ce que cela vaut contre une montée en direct : un palier avec robots à 450/min coûte environ 4,5 $ de robots ; la
  montée ici en compte 6 à 8 : **25 à 35 $ évités**.

## 3. Le coût, chiffré (GPU 1,8 $/h ; robots 0,43 m$ par conversation, mesurés en v8)
| Poste | Bas | Prévu | Haut (minuterie) |
|---|---|---|---|
| Démarrage, installation, poids (52 Go), tête MTP | 20 min | 20 min | 25 min |
| Fusion de l'adaptateur (voie A, seulement si distillé) | 0 | 10 min | 10 min |
| Service des deux instances, préfixe | 8 min | 8 min | 10 min |
| Enregistrement (400 conversations, 32 à la fois) | 10 min | 12 min | 15 min |
| Rejeu du témoin (palier validé ≈ 7,6 min, rejeté ≈ 9,3 min) | 5 paliers, 40 min | 6 paliers, 49 min | 9 paliers, 75 min |
| Bras corrigé au genou et à + 5 % | 1 palier, 9 min | 2 paliers, 17 min | 2 paliers, 17 min |
| Redémarrage au gabarit corrigé, contrôle, qualité (180) | 0 (pas de gain) | 12 min | 15 min |
| Montée du corrigé (s'il est retenu) | 0 | 0 | coupée par la minuterie |
| Fin, copie vérifiée | 5 min | 5 min | 5 min |
| **Carte** (avec ≈ 10 min de démarrage de la machine avant le script) | **≈ 1 h 45, 3,2 $** | **≈ 2 h 25, 4,4 $** | **2 h 30 + 10 min, 4,8 $** |
| Robots : enregistrement (400 × 0,43 m$) | 0,17 $ | 0,17 $ | 0,17 $ |
| Robots : qualité du corrigé (180 × 0,43 m$) | 0 | 0,08 $ | 0,08 $ |
| **Total** | **≈ 3,4 $** | **≈ 4,6 $** | **≈ 5,1 $** |

- La minuterie (150 min) borne la carte ; chaque palier ne part que s'il tient dans le temps restant (10 min prévues
  par palier, 8 min de marge de fin), dans cet ordre : le genou du témoin, le bras corrigé, sa qualité, sa montée.
- Au pire (prix de 2,15 $/h, minuterie entière, 40 min de démarrage et d'arrêt) : 6,8 $ de carte, 0,25 $ de robots.

## 4. Le plafond et le budget
- **Plafond de la séance : 7 $** (le prix de l'offre est borné par `louer_vast.py --seance mise-au-point`).
- Prévu ≈ 4,6 $ ; avec le relevé d'avant, rester sous 260 $ ; point à Amir au passage d'un multiple de 25 $.
- Crédits nécessaires : Vast au moins 7 $ ; OpenRouter au moins 1 $.

## 5. Conditions avant de louer (l'orchestrateur coche)
- [ ] Répétition à sec passée sur le commit lancé : `bash pod/mise-au-point-26b-a-sec.sh` (code 0, tous les contrôles).
- [ ] Tests verts (`charge/tests`, `outils`).
- [ ] Distillation lue : si les poids distillés sont retenus, l'adaptateur (`entrainement/adaptateur.safetensors`,
      `adaptateur.json`) et le `fusion.json` de sa séance présents sur le Mac ; sinon, pas de `--adaptateur`.
- [ ] `L_FINALE` et `GABARIT_26` encore à `A_REMPLIR` dans le protocole (le script refuse sinon, sauf `--forcer`).
- [ ] Aucune graine officielle v9 réutilisée : la graine de l'enregistrement (7301117) n'est ni 2026, ni la v8, ni la v9
      (la machine le revérifie avec `banc/graine-officielle-v9.txt` s'il existe).
- [ ] Carte saine sur la machine louée (température au repos, ralentissement thermique).
- [ ] Crédits relevés (Vast, OpenRouter), dépense du projet relevée ; aucune autre machine louée qui tourne.
- [ ] Après la séance : la machine détruite et vérifiée (0 instance), `mise-au-point.json` relu, valeurs inscrites
      relues dans le protocole avant le gel ; ticket, carte et reprise à jour.
