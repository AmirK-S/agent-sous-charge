# Page de dépense : tout cumulé, une H100

> Préparée le 12/11/2026. Aucune location effectuée. Dépense du projet avant séance : environ 110 $ sur 215 $ (dernier état écrit, non revérifié en réseau).

## 1. Ce qu'on achète

Commande réservée à l'orchestrateur : `python3 pod/louer_vast.py --seance cumul --enchainer`.
Une seule H100 SXM, 2,80 $/h au plus, offre disponible au moins onze heures.
Mémoire mesurée dans le conteneur : hôte de 400 Gio dès 500 Gio ; sous ce seuil, 31B descriptif marqué non comparable et 26B sauté.
Ordre strict, coupé à partir de la fin si le temps manque :

0. Copie (`kernel/offload_hote/banc_copie.py`) et cascade (`kernel/cascade_prefixe/banc_cascade.py`), ensemble 15 min au plus. Cascade seulement si tous les écarts BF16 sont sous 2e-2 et les plans corrects.
1. 31B : témoin folie2 (cache BF16, f1 à 32, place mesurée à 0,97, hôte 400), puis cascade seule, natif privé seul, priorité normale seule, puis cumul. Chaque configuration à 197, 220, 240/min, arrêt au premier non validé après une répétition pour l'instrument. Cumul : qualité au calme sur 90 conversations. Natifs corrigés par `kernel/offload_hote/patcher.py`, `AGENT_OFFLOAD_PRIVE=1` ; priorité par `AGENT_OFFLOAD_PRIO=normale`. Aucun seuil /dev/shm sur le chemin privé.
2. Coût du pas avec 3 puis 8 tokens spéculatifs, mêmes prompts et lots 1, 32, 64, une répétition. Deux processus hors ligne, 15 min au total, journaux et mesures brutes conservés. Ce n'est pas le proposeur hybride.
3. Banc des pas FP8 : `kernel_config.linear_backend` CUTLASS, Triton, torch ; échecs et noyaux choisis à relire. Tête de sortie : option absente de cette pile, motif conservé dans `pas-fp8/tete-sortie.txt`. Aucun gain ni équivalence de qualité annoncé sans contrôle ultérieur.
4. 26B : deux instances à 0,47 de la même carte, 200 Gio d'hôte chacune, natif privé corrigé, xxhash obligatoire, `--stream-interval 4`, routeur par conversation ; 370/min puis ×1,25 jusqu'au premier non validé.

Tous les paliers sont des rejeux sans robots. Robots réservés aux qualités au calme.

## 2. Les prédictions avant mesure

Plan § 13 : **31B, mêmes réponses : environ 16 900 clients/h** ; **26B : 30 000 à 36 000**.
Ce sont les cumuls complets du plan, incluant des leviers non construits ici (hybride, tête affinée). Cette séance n'en garantit pas les gains.
La trace relue donne 49,51 % de noyaux explicitement FP8 ; le regroupement à 57,1 % du plan inclut d'autres noyaux.
Options lues localement dans les sources vLLM étiquetées `v0.32.0` : `config/kernel.py` (`linear_backend`), `model_executor/kernels/linear/__init__.py` (sélection selon le format), `layers/quantization/fp8.py` et `online/base.py` (types de couches), `layers/vocab_parallel_embedding.py` (`ParallelLMHead`). Triton existe mais n'est pas candidat CUDA pour le FP8 par tenseur de cette liste : son refus est une information, pas un gain. DeepGEMM requiert des poids par blocs. Le banc choisit `fp8_per_tensor` si la version installée refuse désormais le FP8 en ligne sous le nom `fp8` ; le nom effectif reste écrit dans chaque configuration et `quantification.txt`. Pas de réglage de tuiles public applicable à cette pile trouvé. La tête de sortie n'est pas un `LinearBase` : pas d'option FP8 native trouvée pour elle.

## 3. Le coût plafonné

- Durée = min(600, plancher((budget − 0,20 $) / prix × 60) − 40) minutes. Plafond refusé au-dessus de 30 $, prix réel disque compris, remplacement de la durée refusé dans le loueur.
- À 2,80 $/h : 598 min de minuterie (9 h 58), 40 min réservées au démarrage et à la copie, 0,20 $ de robots : **29,97 $ prévus au plus**. À 2,50 $/h : 26,87 $. Les étapes sautées réduisent le coût.
- **Coût maximal autorisé : 30 $**. Minuterie autonome, copie finale vérifiée et destruction vérifiée héritées de folie2. Aucun lancement depuis cette préparation. Réseau et crédit à vérifier par l'orchestrateur avant location.

## 4. Conditions avant de louer

- [x] Séance et répétition à sec écrites, sans clé ni location.
- [x] Prédictions du plan § 13 reportées avant la séance.
- [x] Tests et répétition relancés par l'orchestrateur (186 et 162 tests ; répétition complète et coupée réussie, après correction du contrôle sur les caractères tronqués).
- [x] Réseau vérifié juste avant de louer (crédit Vast 71.02 $).
