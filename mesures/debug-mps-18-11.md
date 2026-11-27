# Séance debug-mps du 18/11/2026 : pourquoi MPS plante (exploratoire, rejeu sans robots)

> Écrit par l'orchestrateur à partir de `~/.cache/agent-sous-charge/seances/debug-mps-20261118-1608.finale/` (archive
> copiée et vérifiée par le Mac, preuve déposée, machine détruite d'elle-même, vérifié par l'API).
> Instance Vast 61270862 (Japon, 1,74 $/h), louée à 16:08 (heure de Paris), atelier ouvert à 16:29, fermé en avance à 17:40.
> Code : branche `worktree-agent-a746c470b88e641c4` (b4fa2a7). Plan d'essais : `banc/analyse-mps-sol-18-11.md`.

## 1. Les essais (deux instances FP8 sous MPS, MTP 3, 465/min, endurance)
Un seul facteur change depuis la référence qui plante : la finale v9 sous MPS.

| Essai | Résultat | Conclusion |
|---|---|---|
| Ordonnancement asynchrone coupé (`--no-async-scheduling`) | **plante** à 4,8 min (`illegal memory access`) | l'asynchrone est hors de cause |
| Sans aucun connecteur de cache hôte (`HOTE_GIO_TOTAL 0`) | **plante** | le connecteur est hors de cause |
| (atelier, matin) FlashInfer à la place de FlashAttention | **plante** | l'attention est hors de cause |
| **`CUDA_LAUNCH_BLOCKING=1`** (lancé à la main) | **plante en ≈ 2 min et nomme l'opération** | voir § 2 |

Avant de planter, l'essai sans asynchrone tenait bien : tour p95 5,2 s, 1er token p99 0,40 s.

## 2. L'opération fautive
Pile synchrone (instance 2, `CUDA_LAUNCH_BLOCKING=1`) :

```
gemma4.forward → compilation (piecewise_backend, cuda_graph.__call__) → inductor
→ fused_moe/runner/moe_runner._moe_forward → routed_experts.forward_modular
→ quantization/online/moe_base.apply → fused_moe/modular_kernel._fused_experts
→ fused_moe/experts/triton_moe.apply → fused_moe/utils.moe_kernel_quantize_input → _fp8_quantize
→ _custom_ops.scaled_fp8_quant  ⇒  RuntimeError: CUDA error: an illegal memory access
```

- **La faute se produit dans la quantification FP8 dynamique des activations à l'entrée des experts.** C'est le chemin
  MoE Triton (`moe: TRITON`), en FP8 « en ligne » : les poids sont quantifiés au chargement.
- Elle survient dans une portion compilée par morceaux.
- Ni MPS en général, ni l'attention, ni l'asynchrone, ni le connecteur ne sont en cause.
- **Pourquoi sous MPS seulement : inconnu.** Hypothèses :
  - un tampon de travail dimensionné sans tenir compte d'un autre client MPS ;
  - une taille de lot hors des graphes capturés, avec un tampon statique.

## 3. Contournements à essayer (du moins cher au plus cher)
1. **Un autre moteur MoE FP8** pour les experts : CUTLASS, FlashInfer ou Marlin FP8 ; réglage exact à établir pour
   vLLM 0.32.
2. **Un modèle FP8 pré-quantifié**, avec échelles statiques, au lieu du FP8 en ligne. Ce n'est plus le même chemin de
   quantification des entrées.
3. **Le 4 bits W4A16** (noyaux Marlin MoE, sans quantification FP8 des activations). C'est la voie ×30 : elle pourrait
   contourner le défaut d'office.
4. Un vLLM plus récent, si un correctif de `scaled_fp8_quant` ou du MoE Triton y figure.

## 4. Coût
- Crédit Vast de 16,51 $ à 13,81 $ : **2,70 $** sur 5 $ autorisés. Robots : 0 $.
- **Projet ≈ 312,8 $** (plafond écrit ≈ 319 $).
- Cette fois, la copie finale, la preuve et l'autodestruction ont marché sans intervention (correctifs de l'atelier).

## 5. Seconde séance, « mps-marlin » (18/11, 18:28 à 20:02 heure de Paris, Vast 61293016, 2,91 $)
| Essai (MPS, 2 × FP8, MTP 3, 465/min) | Résultat |
|---|---|
| `--moe-backend marlin` (W8A16 : plus de `scaled_fp8_quant`, moteur MoE MARLIN vérifié sur les deux instances) | **plante à ≈ 1,5 min** (`illegal memory access`, `unspecified launch failure`) |
| FP8 par blocs pour les experts (`--quantization-config {"moe":"fp8_per_block"}`, Triton) | **plante** |
| Sans graphes CUDA (`--compilation-config {"cudagraph_mode":"NONE"}`) | **jamais démarré** : JSON mal échappé dans la grille écrite à la main par l'orchestrateur (`json_invalid`) ; puis « toutes les grilles sont jouées » : carte inactive ≈ 30 min (≈ 0,9 $), non vu par la surveillance (faute de l'orchestrateur) |

**Conclusion :** `scaled_fp8_quant` n'était que l'endroit où la faute éclatait. Sous MPS, vLLM 0.32 plante sur ce modèle de 1,5 à 8 min, quelles que soient ces pièces :
- le moteur MoE ;
- l'ordonnancement asynchrone ;
- le connecteur de cache hôte ;
- l'attention.

Restent non testés : sans graphes CUDA, et un vLLM plus récent. Sans MTP, on n'a pas vu de plantage, mais le régime était saturé.

**Coût cumulé du débogage MPS :** 2,70 + 2,91 = 5,61 $. **Projet ≈ 315,7 $** (plafond 319 $). Crédit Vast 10,90 $.

## 6. Relecture gratuite des journaux (18/11 au soir, aucune dépense)
- **Le tampon des jetons est corrompu AVANT l'erreur fatale.** Dans 3 plantages MPS sur 3 où l'API a eu le temps de
  lire une sortie, le détokeniseur reçoit un numéro de jeton aberrant juste avant l'accès illégal :
  - 6906239149575302124 (mps-marlin, 18:01:02, une seconde avant la mort des deux instances) ;
  - −4548001895839842367 (atelier, fp8x2-mps-mtp3, 06:32:47) ;
  - 4529704963642441284 (atelier, fp8x2-mps-hote1, 10:39:07).

  Lus comme deux float32, les deux derniers donnent (5,30 ; −7,07) et (0,73 ; 0,43) : des activations. La mémoire où
  le runner range les jetons échantillonnés (int64) contenait donc des activations. **Aucun** des ≈ 170 `vllm.log` sans
  MPS ne contient ce message.
- **Lecture (hypothèse) :**
  - un tampon de sortie est écrasé ou réutilisé trop tôt ;
  - le jeton aberrant est réinjecté au pas suivant comme entrée, d'où l'accès illégal ;
  - le noyau « fautif » (scaled_fp8_quant, Marlin…) n'est que le premier lecteur, ce qui explique qu'il change.

  MPS ne partage pas l'espace d'adressage entre clients sur Hopper : la course est interne à un processus, et MPS la
  révèle en changeant les durées relatives des noyaux.
- **Le code en jeu :** nos instances tournent sur le « V2 Model Runner » (`gpu_worker.py` l. 518, défaut de 0.32), dont
  la copie asynchrone des jetons (`v1/worker/gpu/async_utils.py`) apparaît dans 6 traces sur 7. Pistes analogues, pas
  notre défaut identifié (relecture de Sol, `banc/relecture-mps-runner-sol-18-11.md`) :
  - vLLM #35288 : sorties corrompues puis accès illégal avec le MTP sous concurrence, sans correctif fusionné, mais sur
    l'ANCIEN runner (V1) ;
  - #53520 : tampon de sortie des graphes réutilisé dans le brouillon MTP, V1 aussi, `prompt_logprobs` seulement.
- **Statut (Sol) :** la corruption du tampon des jetons est fortement étayée. Le mécanisme (écrasement précis,
  réinjection qui fait l'accès illégal) reste une hypothèse.
- **Bruit écarté :**
  - les milliers de `CUDA_ERROR_OUT_OF_MEMORY` de `cuMemAlloc_v2` du serveur MPS n'arrivent que dans la minute qui suit la
    connexion de chaque instance (démarrage), jamais pendant la charge ;
  - `cudaVersion 13041 > 13040` (14 fois, au démarrage) : appel de symbole refusé, sans suite.
- **Contournement ciblé, à essayer d'abord :** `VLLM_USE_V2_MODEL_RUNNER=0`, l'ancien runner. `v1/spec_decode/gemma4.py`
  existe en 0.32. Ensuite, sans graphes CUDA.
- **Cause de l'essai perdu de mps-marlin :** `shlex.split` mangeait les guillemets du JSON (`{cudagraph_mode:NONE}`).
  `charge/x30.py` refuse désormais, dès la validation sur le Mac, tout argument JSON invalide après `shlex`.
