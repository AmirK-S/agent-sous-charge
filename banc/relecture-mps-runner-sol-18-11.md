**Oui, le § 6 change ma priorité : essayer V1 d’abord est raisonnable. La causalité annoncée reste trop affirmative.**

1. **Compatibilité V1 : aucun refus trouvé pour les réglages cités.**
   - Gemma4 MTP est explicitement instancié par l’ancien runner. Son proposeur gère plusieurs groupes KV, attention glissante et complète, ainsi que leurs dimensions différentes. K=3 et `disable_eagle_block_drop` sont acceptés. [Runner, lignes 591 et suivantes](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/worker/gpu_model_runner.py#L591), [proposeur Gemma4](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/spec_decode/gemma4.py#L200).
   - `native` avec `VLLM_USE_SIMPLE_KV_OFFLOAD=1` sélectionne `SimpleCPUOffloadConnector`. V1 enregistre ses caches auprès du connecteur : pas d’exclusion V2 trouvée. [Sélection](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/vllm.py#L1023), [enregistrement V1](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/worker/gpu_model_runner.py#L6570).
   - Async auto accepte MTP avec le brouillon rembourré, sans parallélisme pipeline. `FULL_AND_PIECEWISE` passe par la résolution des capacités des moteurs d’attention. [Async](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/vllm.py#L1479), [graphes V1](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/v1/worker/gpu_model_runner.py#L6303).
   - Rétention, détails d’itération et métriques CUDA existent dans cette version. La rétention positive doit être multiple du bloc du scheduler. **Aucun réglage à retirer d’office.** Cela valide les chemins du code, pas leur stabilité. [Rétention](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/cache.py#L147), [observabilité](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/config/observability.py#L73).

2. **Jetons : corruption fortement étayée, mécanisme encore hypothétique.** Deux float32 plausibles ne prouvent pas leur provenance comme activations. Ni l’écrasement précis du tampon, ni la réinjection causant l’accès illégal ne sont démontrés.

   Attention aux rapprochements : **#35288 concerne MRV1**, avec une analyse centrée sur les compteurs acceptés et les déplacements de lignes du lot. **#53520 concerne aussi V1**, corrompt les `prompt_logprobs` et indique explicitement que la génération est préservée. Ce sont des pistes analogues, pas l’identification de notre défaut. [#35288](https://github.com/vllm-project/vllm/issues/35288), [#53520](https://github.com/vllm-project/vllm/pull/53520).

   **Ordre retenu : 1, puis 2 si tient ou 3 si plante, puis 4.** Quinze minutes propres établissent un contournement candidat, pas « la course est dans V2 ». Pas de core dump nécessaire à cette comparaison.

3. **Guetteur : oui, l’ancien défaut pouvait absorber la séance.** Dans le fichier actuel, le correctif est déjà présent : `if mort:` coupe désormais le groupe du générateur après décès **ou** remplacement. [Code actuel](<DEPOT>/pod/atelier/banc_moteur.py:283). Petit durcissement utile : après SIGTERM, délai borné puis SIGKILL si le générateur reste vivant. Actuellement, un TERM ignoré laisse la boucle attendre.

4. **Piège bloquant : le branchement ne couvre pas le refus au démarrage.** Si V1 est refusé, aucun essai d’endurance n’existe : `si_plante: mps-v1` saute donc le test sans graphes. Même problème avec un verdict interrompu. Prévoir explicitement le repli après refus, sans le classer comme plantage. [Condition](<DEPOT>/pod/atelier/balayer.py:170).

Lecture seule respectée, aucune clé consultée.