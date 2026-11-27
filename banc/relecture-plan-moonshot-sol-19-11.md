**Verdict : le plan permet un criblage exploratoire, mais ne justifie ni une capacité officielle ni un plafond de dépense garanti.**

**P0 : corrections bloquantes**

- **Porte 0 non exécutable telle quelle.** `banc_moteur.py` appelle un rejeu qui transmet les `prompt_token_ids` Gemma et impose `min_tokens = max_tokens`, avec `ignore_eos`. Ces identifiants désignent d’autres textes chez Granite/LFM2, voire dépassent leur vocabulaire. Changer le nom du modèle ne suffit pas.
- **Conversion nécessaire :** reconstruire les messages et outils avec le gabarit du candidat, retokeniser les entrées et les réponses enregistrées, puis recalculer le préfixe partagé et le marqueur unique par conversation. Imposer le nombre de jetons Gemma compare des volumes de texte différents.
- **Portée limitée :** ce rejeu mesure une capacité sur trajectoires imposées du professeur. L’élève peut réellement produire davantage de tours, d’outils ou de texte après entraînement. La porte 0 peut éliminer un candidat lent ; elle ne valide pas sa capacité bancaire finale.
- **« Capacité officielle en rejeu, comme l’atelier » est incorrect.** L’atelier se déclare exploratoire. Une qualité au calme puis un plafond sans robots ne prouvent pas la qualité sous charge. Il faut confirmer le candidat final avec des conversations interactives au débit revendiqué.
- **Le critère ×1,8 doit comparer deux plafonds**, avec mêmes seuils et répétitions, pas deux essais « au même débit ». L’atelier montre précisément qu’un gain de jetons/ms ne prédit pas le plafond ; son effet d’ordre reste à résoudre.

**P1 : chiffres et faisabilité**

- **Robots recalculés depuis les journaux :** distillation réussie, **1,774958 $ / 4 480 conversations = 0,000396 $/conversation** ; mise au point, **0,237712 $ / 580 = 0,000410 $/conversation**. Aucun coût manquant parmi les appels journalisés de ces lots.
- Donc **0,0396 à 0,0410 centime de dollar/conversation**, soit **3,96 à 4,10 $/10 000**, **7,92 à 8,20 $/20 000**, et **0,143 à 0,148 $/360**. Les 5 $/10 000 constituent une marge raisonnable, pas la mesure exacte. Compter séparément reprises et conversations supplémentaires de validation.
- **vLLM 0.32 : support natif présent pour les deux architectures**, `GraniteMoeHybridForCausalLM` et `Lfm2MoeForCausalLM`, dans le [registre versionné](https://raw.githubusercontent.com/vllm-project/vllm/v0.32.0/vllm/model_executor/models/registry.py). Cela ne garantit pas les réglages actuels Gemma : lanceur, gabarit, cache hybride, quantification et MTP doivent être adaptés et essayés.
- **LFM2 n’est pas un Mamba** : il combine attention et convolutions courtes ; il active **1,5B**, et non 1B, sur 8,3B paramètres. [Fiche LiquidAI](https://huggingface.co/LiquidAI/LFM2-8B-A1B)
- **LoRA A100 : les 1 à 2 h ne sont pas établies.** Pour 17,7 M jetons et deux époques, elles exigent **4 917 à 9 833 jetons/s**. Notre seule mesure est **3 430 jetons/s sur H100**, avec une architecture et une recette différentes. Mesurer le débit après chauffe et la mémoire avant extrapolation.
- **Les 5 à 12 $ d’entraînement restent indémontrés.** Préciser jetons retokenisés, nombre de candidats, rondes et époques. Exemple de sensibilité, pas prévision : 140 M par ronde × deux rondes × une époque, à 3 430 jetons/s, donnent **22,7 h**, soit **4,5 à 22,4 $** aux tarifs A100 annoncés de 0,20 à 0,99 $/h ; deux époques doublent cela.
- **Production des traces :** notre journal mesure **3 400 conversations en 20 min 28 s = 166/min**, pas 200/min. À débit identique, 20 000 demandent **2,01 h**, soit **3,51 $ à 1,75 $/h**, avant installation et démarrage.
- **Total arithmétique actuel : 31 à 48 $ sans brouillonneur, 34 à 53 $ avec.** En remplaçant seulement les robots par leur coût recalculé : **28,9 à 46,2 $**, ou **31,9 à 51,2 $ avec brouillonneur**. Ces sommes excluent les postes insuffisamment chiffrés ci-dessus.

**P2 : précision et présentation**

- « Écart de départ de 30 points » doit devenir **30 réussites sur 360, soit 8,3 points**. Les 6 800 jetons/conversation sont une moyenne du corpus d’entraînement Gemma, pas une longueur universelle de requête.
- Chiffrer la validation GPU des tâches neuves, le filtrage des traces, téléchargements, compilations, sauvegardes, reprises interruptibles et confirmation finale. **30 à 40 min pour deux modèles et leurs plafonds est une hypothèse**, même si leur location seule coûte environ 0,86 à 1,14 $.