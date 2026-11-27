"""L'attention en cascade pour vLLM 0.32.0, en torch (E3 v25). Sur la machine seulement : torch, CUDA, vLLM.

Deux appels au noyau d'attention de vLLM (`flash_attn_varlen_func`, FA4 pour les têtes de 512) et une fusion par
`merge_attn_states` (le noyau CUDA de vLLM, celui du chemin DCP de `flash_attn.py`, l. 1576-1640). Aucun nouveau
noyau CUDA : la cascade est une composition, comme dans l'ancien vLLM et dans Hydragen. Le plan (quels blocs sont
communs) est le même que celui de `plan.py`, calculé sur la carte.

Les fonctions reçoivent le noyau et la fusion en argument : `banc_cascade.py` les chronomètre, le greffon les
branche dans vLLM.
"""
from __future__ import annotations

import torch

PREFIXE_MIN = 1_024


def blocs_communs(block_table: torch.Tensor, seq_lens: torch.Tensor, query_lens: torch.Tensor, taille_bloc: int,
                  n_req: int) -> int:
    """Comme `plan.blocs_communs`, sur la carte. Une synchronisation (`.item()`) par étape : le greffon garde le
    résultat pour les 10 couches pleines de l'étape."""
    if n_req < 2:
        return 0
    bt = block_table[:n_req]
    n_max = int(((seq_lens[:n_req] - query_lens[:n_req]).min() // taille_bloc).item())
    if n_max <= 0:
        return 0
    egal = (bt[:, :n_max] == bt[0:1, :n_max]).all(dim=0)
    # premier bloc où une requête diffère
    differe = (~egal).nonzero()
    return int(differe[0].item()) if differe.numel() else n_max


def attention_cascade(*, query, key_cache, value_cache, output, cu_seqlens_q, max_seqlen_q, seq_lens, max_seq_len,
                      block_table, n_blocs, taille_bloc, scale, fa_version, noyau, fusion, num_splits=0):
    """Écrit dans `output[:T]` l'attention causale habituelle, calculée en cascade.

    query : [T, H, D] ; key_cache, value_cache : [blocs, taille_bloc, Hkv, D] ; block_table : [R, max_blocs] ;
    cu_seqlens_q : [R + 1] ; seq_lens : [R] (requête comprise). Les blocs [0, n_blocs) sont communs à toutes les
    requêtes et finissent avant leur premier token de requête.
    """
    T = query.shape[0]
    p = n_blocs * taille_bloc
    dev = query.device
    # 1. le préfixe, une fois : tous les tokens de requête du lot comme une seule séquence, sans masque causal
    out_p = torch.empty_like(output[:T])
    _, lse_p = noyau(
        q=query, k=key_cache, v=value_cache, out=out_p,
        cu_seqlens_q=torch.tensor([0, T], dtype=torch.int32, device=dev), max_seqlen_q=T,
        seqused_k=torch.tensor([p], dtype=torch.int32, device=dev), max_seqlen_k=p,
        softmax_scale=scale, causal=False, block_table=block_table[0:1, :n_blocs],
        return_softmax_lse=True, fa_version=fa_version, num_splits=num_splits,
    )
    # 2. la partie propre de chaque requête, causale (l'alignement en bas à droite tient : on retire p des deux côtés)
    out_s = torch.empty_like(output[:T])
    _, lse_s = noyau(
        q=query, k=key_cache, v=value_cache, out=out_s,
        cu_seqlens_q=cu_seqlens_q, max_seqlen_q=max_seqlen_q,
        seqused_k=(seq_lens - p).to(torch.int32), max_seqlen_k=max_seq_len - p,
        softmax_scale=scale, causal=True, block_table=block_table[:, n_blocs:],
        return_softmax_lse=True, fa_version=fa_version, num_splits=num_splits,
    )
    # 3. la fusion exacte par la LSE ([H, T] des deux côtés, comme le chemin DCP de vLLM)
    fusion(output[:T], out_p, lse_p, out_s, lse_s)
    return output
