# Contournements du plantage MPS (scaled_fp8_quant, MoE Triton FP8) par Sol (gpt-6.1-sol, lecture seule, recherche web), 18/11/2026

**Le meilleur contournement ciblé est Marlin FP8 : il supprime la quantification FP8 des activations des experts. La cause exacte sous MPS reste inconnue.** Les deux fichiers ont été lus ; aucune modification, location ou clé lue.

**1. Ce que la pile établit**

`scaled_fp8_quant` est une enveloppe : elle sélectionne plusieurs noyaux CUDA. Le FP8 en ligne par tenseur utilise normalement **une échelle pour tout le lot**, pas une échelle par token. La pile seule ne distingue pas le calcul de cette échelle de la conversion FP8. [Code Python](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/_custom_ops.py#L1685), [configuration MoE](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/quantization/online/fp8.py#L470).

Dans le [noyau CUDA](https://github.com/vllm-project/vllm/blob/v0.32.0/csrc/quantization/w8a8/fp8/common.cu#L366), l’échelle est remise à zéro, puis calculée par réduction atomique, sur le même flux. Aucun tampon global partagé entre processus n’apparaît. Le nombre de SM borne seulement la grille ; la boucle parcourt les éléments restants. **Moins de SM ne démontre donc aucun débordement.**

Hypothèses restantes : pointeur ou tampon réutilisé lors du rejeu des graphes, dimensions/strides incorrects pour certaines tailles, corruption antérieure, interaction pilote/MPS. MPS modifie la concurrence et peut révéler un défaut latent. Une taille non capturée n’est pas, à elle seule, une explication.

**2. Réglages exacts en 0.32**

Utiliser `--moe-backend NOM`, ou `--kernel-config '{"moe_backend":"NOM"}'`. [Sélecteur](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/fused_moe/oracle/fp8.py#L248).

| NOM | H100 et Gemma 4 |
|---|---|
| `marlin` | Oui, FP8 **W8A16** : poids FP8, activations 16 bits. Padding prévu pour largeur incompatible, dont 704. |
| `cutlass` | Disponible sur H100 ; conserve `scaled_fp8_quant` : contournement peu ciblé. |
| `flashinfer_cutlass` | H100 : FP8 statique ou par blocs ; refuse le schéma dynamique par tenseur actuel. |
| `flashinfer_trtllm` | Non sur H100 : Blackwell uniquement. |
| `deep_gemm` | H100 avec FP8 par blocs, mais sa liste d’activations exclut le GELU_TANH de Gemma 4 ; pas un remplacement applicable ici. |

Sources : [Marlin/padding](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/quantization/utils/marlin_utils_fp8.py#L209), [CUTLASS](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/fused_moe/experts/cutlass_moe.py#L231), [FlashInfer](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/fused_moe/experts/flashinfer_cutlass_moe.py#L134), [TRT-LLM](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/fused_moe/experts/trtllm_fp8_moe.py#L153), [DeepGEMM](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/fused_moe/experts/deep_gemm_moe.py#L175).

Pour Marlin, **retirer `VLLM_MARLIN_INPUT_DTYPE`** : cette variable active des activations quantifiées.

Pour changer seulement les experts en FP8 par blocs :

```bash
--quantization fp8_per_tensor \
--quantization-config '{"moe":"fp8_per_block"}' \
--moe-backend triton
```

Le code arrondit 704 à 768 ; il emploie un autre quantificateur d’activations. Les 128 experts ne bloquent pas ce chemin. [Code](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/quantization/online/fp8.py#L606).

Les **échelles d’activations statiques** nécessitent un checkpoint calibré, avec `activation_scheme:"static"` et ses échelles enregistrées. Préquantifier les poids seul ne suffit pas ; aucune bascule sûre ne transforme automatiquement votre checkpoint BF16 en activations statiques. [Configuration](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/quantization/fp8.py#L89).

**3. MPS et versions récentes**

Essai possible : `CUDA_MPS_ACTIVE_THREAD_PERCENTAGE=50` **avant chaque lancement**, puis nouvelle capture des graphes. Cela limite les ressources et peut changer le timing ; ce n’est ni une partition exclusive ni un correctif démontré. [NVIDIA](https://docs.nvidia.com/deploy/mps/latest/appendix-environment-variables.html#cuda-mps-active-thread-percentage).

Aucun correctif MPS concordant vérifié en 0.33/0.34. La [PR #61641](https://github.com/vllm-project/vllm/pull/61641), annoncée en [0.34](https://github.com/vllm-project/vllm/releases/tag/v0.34.0), accélère la conversion FP8 ; elle ne démontre pas une réparation de cette IMA.

**4. Essais proposés, sans les lancer**

Classement qualitatif, sans pourcentages inventés :

| Priorité | Changement | Succès attendu / coût en débit |
|---|---|---|
| 1 | `--moe-backend marlin` | Fort pour éviter ce chemin ; ralentissement possible sous forte charge |
| 2 | FP8 par blocs ci-dessus | Assez fort ; surcoût du padding, débit à mesurer |
| 3 | `--enforce-eager` | Moyen ; pénalité probablement importante |
| 4 | MPS à 50 % | Faible ; plafond de calcul potentiellement pénalisant |

Arrêter au premier succès puis le répéter : **quatre passages maximum**, chacun 15 min à 465/min, environ 80 min avec démarrages. Avec 30 min d’installation et un tarif total ≤2,50 $/h : **≤4,59 $**. Quinze minutes sans défaut ne prouvent pas la stabilité durable.

**5. W4A16**

**Oui**, Marlin MoE W4A16 évite ce chemin par construction, avec `VLLM_MARLIN_INPUT_DTYPE` absent. Cela élimine cette quantification des experts, sans garantir l’absence d’autres défauts ni la qualité du modèle 4 bits. [Code](https://github.com/vllm-project/vllm/blob/v0.32.0/vllm/model_executor/layers/fused_moe/experts/marlin_moe.py#L116).