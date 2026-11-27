"""Greffon « préfixe lu une fois » pour vLLM 0.32.0 (E3 v25). Chargé par Python au démarrage de chaque processus quand
ce dossier est en tête de PYTHONPATH. **Il ne fait rien** tant que AGENT_CASCADE_PREFIXE n'est pas posé.

Avec AGENT_CASCADE_PREFIXE=1, `FlashAttentionImpl.forward` des couches de tête AGENT_CASCADE_TETES (512 par défaut :
les 10 couches pleines de Gemma 4 31B) passe par `cascade_torch.attention_cascade` quand toutes ces conditions
tiennent, et sinon par le chemin d'origine :
  - attention de décodeur, sans DCP, sans alibi, sans « sinks », sans fenêtre, sans masque multimodal ni R-SWA ;
  - cache KV non quantifié (le FP8 réparé et la cascade ne se combinent pas : un seul greffon à la fois) ;
  - pas de capture de graphe CUDA en cours (le plan se lit sur la carte, avec une synchronisation) : avec les graphes
    complets du décodage, la cascade ne sert qu'aux étapes mêlées ; avec `cudagraph_mode=PIECEWISE`, à toutes ;
  - au moins 48 requêtes et au moins PREFIXE_MIN tokens communs.
Le plan est calculé une fois par étape (gardé sur l'objet des métadonnées) pour les 10 couches.
"""
import importlib.abc
import importlib.machinery
import os
import sys

BACKEND = "vllm.v1.attention.backends.flash_attn"
ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def actif():
    return os.environ.get("AGENT_CASCADE_PREFIXE", "") not in ("", "0")


class _ApresImport(importlib.abc.MetaPathFinder):
    def __init__(self):
        self.fait = False

    def find_spec(self, fullname, path=None, target=None):
        if fullname != BACKEND or self.fait:
            return None
        self.fait = True
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.loader is None:
            return None
        chargeur = spec.loader

        class _Chargeur(importlib.abc.Loader):
            def create_module(self, spec_):
                return chargeur.create_module(spec_)

            def exec_module(self, module):
                chargeur.exec_module(module)
                corriger_backend(module)

        spec.loader = _Chargeur()
        return spec


def corriger_backend(module):
    import torch
    sys.path.insert(0, ICI)
    import cascade_torch as ct

    tetes = int(os.environ.get("AGENT_CASCADE_TETES", "512"))
    prefixe_min = int(os.environ.get("AGENT_CASCADE_PREFIXE_MIN", str(ct.PREFIXE_MIN)))
    impl = module.FlashAttentionImpl
    origine = impl.forward

    def possible(self, attn_metadata):
        if attn_metadata is None or attn_metadata.seq_lens.shape[0] < 48:
            return False
        if self.head_size != tetes or getattr(self, "dcp_world_size", 1) > 1:
            return False
        if self.attn_type != module.AttentionType.DECODER or self.alibi_slopes is not None:
            return False
        if getattr(self, "sinks", None) is not None or self.sliding_window not in (None, (-1, -1)):
            return False
        if module.is_quantized_kv_cache(self.kv_cache_dtype) or not (self.logits_soft_cap in (None, 0, 0.0)):
            return False
        if attn_metadata.causal is not True or getattr(attn_metadata, "mm_prefix_query_range_tensor", None) is not None:
            return False
        if getattr(attn_metadata, "rswa_prefix_lens", None) is not None:
            return False
        return not torch.cuda.is_current_stream_capturing()

    def forward(self, layer, query, key, value, kv_cache, attn_metadata, output, output_scale=None,
                output_block_scale=None):
        if output_scale is None and output_block_scale is None and possible(self, attn_metadata):
            plan = getattr(attn_metadata, "_cascade_e3", None)
            if plan is None:
                bs = kv_cache.shape[2]
                q_lens = attn_metadata.query_start_loc[1:] - attn_metadata.query_start_loc[:-1]
                n_req = attn_metadata.seq_lens.shape[0]
                n = ct.blocs_communs(attn_metadata.block_table, attn_metadata.seq_lens, q_lens, bs, n_req)
                plan = (n, bs) if n * bs >= prefixe_min else (0, bs)
                try:
                    attn_metadata._cascade_e3 = plan
                except Exception:  # noqa: BLE001  (métadonnées gelées : on recalculera)
                    pass
            n, bs = plan
            if n > 0:
                T = attn_metadata.num_actual_tokens
                key_cache, value_cache = kv_cache.transpose(1, 2).split(self.head_size, dim=-1)
                key_cache = module.canonicalize_singleton_dim_strides(key_cache)
                value_cache = module.canonicalize_singleton_dim_strides(value_cache)
                ct.attention_cascade(
                    query=query[:T], key_cache=key_cache, value_cache=value_cache, output=output,
                    cu_seqlens_q=attn_metadata.query_start_loc, max_seqlen_q=attn_metadata.max_query_len,
                    seq_lens=attn_metadata.seq_lens, max_seq_len=attn_metadata.max_seq_len,
                    block_table=attn_metadata.block_table, n_blocs=n, taille_bloc=bs, scale=self.scale,
                    fa_version=self.vllm_flash_attn_version, noyau=module.flash_attn_varlen_func,
                    fusion=_fusion(),
                )
                return output
        return origine(self, layer, query, key, value, kv_cache, attn_metadata, output, output_scale,
                       output_block_scale)

    forward.__wrapped__ = origine
    impl.forward = forward
    impl._greffon_cascade_e3 = {"tetes": tetes, "prefixe_min": prefixe_min}


def _fusion():
    from vllm._custom_ops import merge_attn_states
    return merge_attn_states


def installer():
    if not actif():
        return False
    if BACKEND in sys.modules:
        raise RuntimeError(f"{BACKEND} déjà importé avant le greffon")
    sys.meta_path.insert(0, _ApresImport())
    print("[greffon E3] attention en cascade sur le préfixe commun (couches de tête "
          f"{os.environ.get('AGENT_CASCADE_TETES', '512')})", file=sys.stderr)
    return True


try:
    installer()
except Exception as e:  # noqa: BLE001
    # Python avale les erreurs de sitecustomize : on arrête le processus plutôt que de servir sans le greffon.
    print(f"[greffon E3] ERREUR : {e}", file=sys.stderr)
    raise SystemExit(3)
