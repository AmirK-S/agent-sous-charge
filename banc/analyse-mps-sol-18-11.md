# Analyse des plantages MPS par Sol (gpt-6.1-sol, lecture seule, recherche web), 18/11/2026

**Votre hypothèse est plausible, mais les traces ne prouvent ni une course ni le tampon responsable.** Aucun changement, aucune location, aucune clé lue.

**1. Ce que montrent les sept traces**

J’ai lu les sept fichiers, chacun limité à 66 lignes :

- Six signalent l’erreur dans `AsyncOutput.get_output()` à `self.copy_event.synchronize()`.
- `hote1…101644/service-1` entre dans `execute_model → gemma4_mm → gemma4` compilé, mais l’extrait s’arrête avant l’exception finale.
- Les deux services tombent à la même seconde dans les deux paires disponibles.

`get_output()` attend un **événement CUDA**, pas la fin d’un noyau identifié. Le flux de copie attend le flux principal, copie les résultats vers le CPU, puis enregistre cet événement. L’erreur peut donc provenir d’un noyau antérieur, d’une copie ou d’un contexte déjà défaillant. Le code conserve explicitement les références aux tenseurs GPU pendant les copies : cette pile ne démontre pas leur libération prématurée. [Source](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/worker/gpu/async_utils.py).

Sous MPS, un défaut fatal peut atteindre les autres clients du GPU : **le second décès n’est pas une reproduction indépendante**. [NVIDIA](https://docs.nvidia.com/deploy/mps/595/architecture.html).

Détails utiles : connecteur présent dans les sept dumps ; trois montrent un chargement en cours ; occupation KV ≈15–62 %, donc aucune preuve d’épuisement. Tous indiquent `has_structured_output_requests=false`.

**2. Incidents connus et corrections**

- **Gemma4 MTP + CUDA graphs :** correction #53884 annoncée en **0.29.0**, donc antérieure à votre 0.32. [Version](https://github.com/vllm-project/vllm/releases/tag/v0.29.0).
- **FlashInfer + async :** #61239 décrit un workspace CPU épinglé réécrit avant sa copie H2D ; `--no-async-scheduling` supprime le défaut. Mais le chemin rapporté concerne **zéro token spéculatif**, donc correspondance faible ici ; aucune version corrective vérifiée. [Incident](https://github.com/vllm-project/vllm/issues/61239).
- **MTP3 + async :** #53726 rapporte une IMA persistante en 0.27.1, mais sur GDN/Qwen, pas Gemma. [Incident](https://github.com/vllm-project/vllm/issues/53726).
- **SimpleCPUOffload :** #59768 semble très proche. Toutefois, la PR corrective #60078 a été **fermée sans fusion** : son auteur reconnaît que la libération différée des blocs protège déjà le scénario supposé. Ne pas présenter l’absence de `wait_event` comme une preuve. [Discussion complète](https://github.com/vllm-project/vllm/pull/60078).

Je n’ai trouvé **aucun correctif publié démontré pour votre combinaison exacte**, ni de bogue vLLM spécifique à NVIDIA MPS suffisamment concordant.

**3. Hypothèses classées**

Probabilités subjectives, pour orienter les essais :

| Cause dominante | Probabilité |
|---|---:|
| Course de métadonnées/tampons entre étapes async, révélée par MPS | 40 % |
| Défaut MTP, compilation ou rejeu CUDA graph | 30 % |
| Interaction connecteur/préfixes/durée de vie KV | 20 % |
| Pilote/MPS ou autre noyau FP8/MoE | 10 % |

**4. Plan court, adaptatif**

Conserver charge, prompts et versions ; modifier **un facteur depuis la référence**, puis redémarrer les deux clients après chaque défaut. Vérifier les journaux MPS/Xid pour identifier le premier fautif. Un succès de 15 minutes renforce une piste, sans prouver la stabilité.

| Ordre | Réglage exact | Interprétation |
|---|---|---|
| 1 | `--no-async-scheduling`, MTP3 conservé | Stable : chevauchement entre étapes fortement impliqué ; ne localise pas la course. |
| 2 | Référence, mais retirer `--kv-transfer-config`, mettre `--kv-offloading-size 0`, retirer `VLLM_USE_SIMPLE_KV_OFFLOAD` | Stable : connecteur impliqué. Confirmer `kv_connector_metadata=null`. |
| 3 | Référence + `--compilation-config '{"cudagraph_mode":"NONE"}'` | Stable : rejeu/capture impliqué, éventuellement par changement de timing. |
| 4 | Selon résultat : `--enforce-eager` si 3 échoue ; sinon répéter le meilleur contournement | Eager seul stable : compilation suspecte. |
| 5 | Référence, `num_speculative_tokens:1` dans le JSON existant | Stable : profondeur spéculative impliquée, sans preuve d’erreur d’index. |

Ces options existent en [0.32](https://docs.vllm.ai/en/v0.32.0/configuration/engine_args/). Une seule instance sous MPS vient ensuite : elle teste la nécessité du second client, mais change fortement la contention.

Budget : cinq essais = 1,25 h ; prévoir 1,5 h avec démarrages, soit ≤5 $ si **coût total ≤3,33 $/h**. Ne pas promettre une attribution certaine dans ce budget.

`CUDA_LAUNCH_BLOCKING=1` : diagnostic secondaire, peut masquer la course. `compute-sanitizer --tool memcheck --target-processes all vllm serve …` : dernier recours, ralentissement potentiellement énorme ; `racecheck` ne détecte pas généralement cette course globale interflux. [NVIDIA](https://docs.nvidia.com/compute-sanitizer/ComputeSanitizer/).

**5. Débit attendu**

Ordres de grandeur à mesurer : async désactivé **−5 à −30 %** ; graphes désactivés **−10 à −40 %** ; eager **−20 à −60 %**. Sans connecteur ou MTP1 : coût impossible à chiffrer sans taux de réutilisation et d’acceptation ; il peut être faible ou dépasser 50 %. Le contournement déjà étayé reste **sans MPS**, avec votre débit observé.