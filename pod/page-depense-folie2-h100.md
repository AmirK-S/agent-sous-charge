# Page de dépense : la séance « folie 2 » (pile du 31B, nsys, 26B en deux instances, une H100)

> Écrite le 11/11/2026 par l'orchestrateur, en mode automatique (CLAUDE.md). Projet : environ 103 $ dépensés sur le plafond de 215 $ avant cette séance.

## 1. Ce qu'on achète (séance scriptée par E2, `banc/plan-optimisation.md` § 12, `mesures/folie-h100-11-11.md`)
`python pod/louer_vast.py --seance folie2 --enchainer`. Une seule machine. L'hôte est choisi d'après la mémoire réelle du conteneur, mesurée au démarrage : 400 Gio si le conteneur en a au moins 500. Par ordre de priorité, on coupe à la fin si le temps manque :
1. **Gemma 4 31B, le chiffre de la famille « mêmes réponses »** : BF16, f1 (`--prefix-cache-retention-interval 32`), place du cache mesurée par vLLM, hôte de 400 Gio. Paliers rejoués sans robots à 177, 197 et 220/min, avec la règle d'arrêt. Qualité au calme sur 90 conversations.
2. **nsys en trace CUDA seule** (`--sample=none --cpuctxsw=none --trace=cuda,nvtx`), sur ce 31B à 177/min.
3. **FP8 du cache + rétention 128**, sur la fourchette trouvée en BF16 (sous FP8, vLLM passe à des blocs de 128 : « kv lcm block sizes 128 »), plus la qualité. Joué seulement s'il reste le temps du 26B.
4. **Gemma 4 26B-A4B en deux instances** sur la même carte (0,47 de la carte et la moitié de l'hôte chacune), derrière `charge/routeur.py`, qui garde chaque conversation sur la même instance, avec `--stream-interval 4`. Paliers à partir de 296/min. Étude à part, de la famille « agent modifié ».

## 2. Les prédictions, écrites avant (E3 v30, plan § 12)
- 31B, pile BF16 + f1 + place + hôte de 400 Gio : environ **12 974 clients/h** (finale actuelle : 10 798).
- 26B en deux instances : **26 000 à 31 000 clients/h** (une seule instance : 17 779 mesurés, 21 510 au simulateur recalé).

## 3. Le coût, plafonné
- Carte : Vast, H100 SXM, plafond de 2,80 $/h ; minuterie calculée d'après le prix de l'offre, de 140 à 180 min ; aucune location si elle doit descendre sous 120 min. **Environ 5 $ prévus, 7 $ au plus.**
- Robots : qualité au calme seulement, environ 0,05 $. Les paliers se jouent en rejeu, sans robots.
- **Plafond de la séance : 7 $.** Crédits : Vast 17,04 $ (relevé par l'API) ; OpenRouter environ 55 $.

## 4. Conditions avant de louer
- [x] Séance scriptée par E2 (`claude/folie-place`, 64ce775) : folie 2 à sec 26/26, folie à sec 29/29 (non-régression), 78 tests ciblés.
- [x] Prédictions commitées avant la séance (E3 v30, fusionnées).
- [x] Tests et répétition relancés par l'orchestrateur (186 et 146 tests, folie 2 à sec 26/26), puis fusion sur master.
- [x] Réseau du Mac et crédit Vast vérifiés juste avant de louer (Vast 16,87 $ ; réseau OK ; Mac sur secteur).
