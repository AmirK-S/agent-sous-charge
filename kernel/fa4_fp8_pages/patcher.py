"""Le correctif « FP8 réparé » (E3 v18, banc/kernel-plan.md section 2.16) : le noyau FA4 SM90 FP8-KV-dequant accepte
des pages plus petites que sa tuile (32 tokens pour une tuile de 64), chargées par plusieurs TMA par tuile.

Pourquoi : le producteur FP8 du noyau est « TMA seulement », une page par tuile (`interface.py` : « requires the paged-KV
page_size == tile_n »). Pour les têtes de 512, tile_n = 64, donc des pages de 64. L'égalisation des pages de vLLM en fait
128 tokens de granularité pour le cache du préfixe, d'où 50 tokens recalculés de plus par appel (section 2.12).

Ce que fait le correctif (une copie des sources CuTe de FA4, jamais les fichiers installés) :
  1. interface.py : pour fp8_kv_dequant, accepte page_size < tile_n si tile_n % page_size == 0 et page_size % 16 == 0 ;
     garde le chemin TMA (paged_kv_non_tma faux) ; met page_size dans la clé de compilation ; passe
     fp8_kv_page_size au noyau.
  2. flash_fwd_sm90.py : le producteur FP8 (load_fp8) émet tile_n / page_size copies TMA par tuile, chacune d'une
     page (boîte de page_size lignes) vers sa tranche du tampon sStage, sur la même barrière : le nombre d'octets
     attendus (tx_count = la tuile entière) ne change pas. Le consommateur (déquantification, produits) ne change pas :
     il lit la tuile entière, rangée comme avant.
  3. Les pages au-delà de la table sont bornées à la dernière colonne (le contenu est masqué par la longueur).

Le chemin d'origine (page_size == tile_n) n'est pas modifié : seule une branche `const_expr` s'ajoute. Le service par
défaut n'utilise pas cette copie : elle n'est chargée que par le greffon, sous AGENT_FA4_FP8_PAGE (greffon/).

Usage :
  python kernel/fa4_fp8_pages/patcher.py SOURCE_CUTE DEST_CUTE [--style flash_attn|vllm]
SOURCE_CUTE : le dossier `cute` d'origine (flash-attention de vLLM, commit 9cd61de, ou vllm/vllm_flash_attn/cute
installé). Toute ancre absente arrête le correctif (version différente : on ne devine pas).
"""
from __future__ import annotations

import argparse
import pathlib
import py_compile
import shutil
import sys

MARQUE = "# E3 agent-sous-charge : pages FP8 plus petites que la tuile"

# --------------------------------------------------------------------------------- interface.py
INTERFACE = [
    (  # 1. l'assertion page_size == tile_n
        """        assert page_size == tile_n, (
            f"FA4 SM90 fp8-KV-dequant requires the paged-KV page_size == tile_n ({tile_n}); "
            f"got page_size={page_size}. "
        )""",
        f"""        {MARQUE} : plusieurs TMA d'une page par tuile.
        assert page_size == tile_n or (
            page_size is not None and tile_n % page_size == 0 and page_size % 16 == 0
        ), (
            f"FA4 SM90 fp8-KV-dequant requires page_size == tile_n ({{tile_n}}) or a divisor of it "
            f"(multiple of 16); got page_size={{page_size}}. "
        )
        if page_size != tile_n:
            # La dernière tuile lit tile_n // page_size pages : la table doit en avoir un multiple (vLLM : largeur
            # cdiv(max_model_len, page_size) ; 32 768 / 32 = 1 024, pair).
            assert page_table.shape[1] % (tile_n // page_size) == 0, (
                f"page_table width {{page_table.shape[1]}} must be a multiple of {{tile_n // page_size}}"
            )""",
    ),
    (  # 2. la clé de compilation : page_size compte quand il diffère de la tuile
        """        fp8_kv_dequant,
        # fp8_kv_dequant forces compute dtype = fp16""",
        f"""        fp8_kv_dequant,
        page_size if fp8_kv_dequant else None,  {MARQUE}
        # fp8_kv_dequant forces compute dtype = fp16""",
    ),
    (  # 3. le noyau SM90 : TMA gardé pour le FP8, taille de page passée
        """                paged_kv_non_tma=page_size not in [None, tile_n],
                # SplitKV: forward writes FP32 partials, combine does the fold.""",
        f"""                paged_kv_non_tma=page_size not in [None, tile_n] and not fp8_kv_dequant,  {MARQUE}
                fp8_kv_page_size=page_size if fp8_kv_dequant else None,
                # SplitKV: forward writes FP32 partials, combine does the fold.""",
    ),
]

# --------------------------------------------------------------------------------- flash_fwd_sm90.py
NOYAU = [
    (  # 1. le constructeur
        """        kv_dtype=None,
        fp8_kv_dequant: bool = False,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)""",
        f"""        kv_dtype=None,
        fp8_kv_dequant: bool = False,
        fp8_kv_page_size=None,  {MARQUE}
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.fp8_kv_page_size = fp8_kv_page_size""",
    ),
    (  # 2. les atomes TMA : boîte d'une page, prise dans la disposition de la tuile entière (mêmes pas, même
        #    entrelacement ; une page de 32 lignes commence sur une frontière de 1 024 octets de l'entrelacement)
        """            sK_tma_box = cute.select(
                self.sStage_layout if const_expr(self.fp8_kv_dequant) else self.sK_layout,
                mode=[0, 1],
            )
            sV_tma_box = cute.select(
                self.sStage_layout if const_expr(self.fp8_kv_dequant) else self.sV_layout,
                mode=[0, 1],
            )
            tma_atom_K, tma_tensor_K = cpasync.make_tiled_tma_atom(
                gmem_tiled_copy_KV,
                mK,
                sK_tma_box,
                (self.tile_n, self.tile_hdim),
                1,  # No mcast for now
            )
            tma_atom_V, tma_tensor_V = cpasync.make_tiled_tma_atom(
                gmem_tiled_copy_KV,
                mV,
                sV_tma_box,
                (self.tile_n, self.tile_hdimv),
                1,  # No mcast for now
            )""",
        f"""            sK_tma_box = cute.select(
                self.sStage_layout if const_expr(self.fp8_kv_dequant) else self.sK_layout,
                mode=[0, 1],
            )
            sV_tma_box = cute.select(
                self.sStage_layout if const_expr(self.fp8_kv_dequant) else self.sV_layout,
                mode=[0, 1],
            )
            kv_box_rows = self.tile_n
            if const_expr(self._fp8_pages_per_tile() > 1):  {MARQUE}
                kv_box_rows = self.fp8_kv_page_size
                # Les kv_box_rows premières lignes de la tuile, avec les pas de la tuile : (i, j) -> (i, j).
                sK_tma_box = cute.composition(
                    sK_tma_box, cute.make_layout((kv_box_rows, self.tile_hdim), stride=(1, self.tile_n))
                )
                sV_tma_box = cute.composition(
                    sV_tma_box, cute.make_layout((kv_box_rows, self.tile_hdimv), stride=(1, self.tile_n))
                )
            tma_atom_K, tma_tensor_K = cpasync.make_tiled_tma_atom(
                gmem_tiled_copy_KV,
                mK,
                sK_tma_box,
                (kv_box_rows, self.tile_hdim),
                1,  # No mcast for now
            )
            tma_atom_V, tma_tensor_V = cpasync.make_tiled_tma_atom(
                gmem_tiled_copy_KV,
                mV,
                sV_tma_box,
                (kv_box_rows, self.tile_hdimv),
                1,  # No mcast for now
            )""",
    ),
    (  # 3. le producteur FP8 : une fonction de copie par tranche de page
        """            # Paged TMA tiles, keeping the page dimension indexable (page_idx).
            mK_cur = mK[None, None, head_idx_kv, None]
            mV_cur = mV[None, None, head_idx_kv, None]
            gK = cute.local_tile(mK_cur, (self.tile_n, self.tile_hdim), (0, 0, None))
            gV = cute.local_tile(mV_cur, (self.tile_n, self.tile_hdimv), (0, 0, None))

            stage_copy_K, _, _ = copy_utils.tma_get_copy_fn(
                tma_atom_K, 0, cute.make_layout(1), gK, sStage
            )
            stage_copy_V, _, _ = copy_utils.tma_get_copy_fn(
                tma_atom_V, 0, cute.make_layout(1), gV, sStage
            )""",
        f"""            # Paged TMA tiles, keeping the page dimension indexable (page_idx).
            mK_cur = mK[None, None, head_idx_kv, None]
            mV_cur = mV[None, None, head_idx_kv, None]
            ppt = self._fp8_pages_per_tile()  {MARQUE}
            rows = self.tile_n // ppt
            gK = cute.local_tile(mK_cur, (rows, self.tile_hdim), (0, 0, None))
            gV = cute.local_tile(mV_cur, (rows, self.tile_hdimv), (0, 0, None))

            stage_copy_K, _, _ = copy_utils.tma_get_copy_fn(
                tma_atom_K, 0, cute.make_layout(1), gK, sStage
            )
            stage_copy_V, _, _ = copy_utils.tma_get_copy_fn(
                tma_atom_V, 0, cute.make_layout(1), gV, sStage
            )
            stage_copies_K = [stage_copy_K]
            stage_copies_V = [stage_copy_V]
            if const_expr(ppt > 1):
                stage_copies_K, stage_copies_V = [], []
                for j in cutlass.range_constexpr(ppt):
                    sStage_j = cute.local_tile(sStage, (rows, self.tile_hdim), (j, 0, None))
                    fK, _, _ = copy_utils.tma_get_copy_fn(tma_atom_K, 0, cute.make_layout(1), gK, sStage_j)
                    fV, _, _ = copy_utils.tma_get_copy_fn(tma_atom_V, 0, cute.make_layout(1), gV, sStage_j)
                    stage_copies_K.append(fK)
                    stage_copies_V.append(fV)""",
    ),
    (  # 4. les émissions : prologue
        """                page_idx = mPageTable[batch_idx, n_block_max - 1]
                pipeline_stage.producer_acquire_w_index_phase(0, stage_producer_phase)
                stage_copy_K(src_idx=page_idx, dst_idx=0, tma_bar_ptr=stage_full_bar)
                stage_producer_phase ^= 1""",
        f"""                pipeline_stage.producer_acquire_w_index_phase(0, stage_producer_phase)
                self._stage_tile(stage_copies_K, mPageTable, batch_idx, n_block_max - 1, stage_full_bar)  {MARQUE}
                stage_producer_phase ^= 1""",
    ),
    (  # 5. boucle principale
        """                    page_idx = mPageTable[batch_idx, n_block]
                    page_idx_prev = mPageTable[batch_idx, n_block_prev]
                    # stage K[n]
                    pipeline_stage.producer_acquire_w_index_phase(0, stage_producer_phase)
                    stage_copy_K(src_idx=page_idx, dst_idx=0, tma_bar_ptr=stage_full_bar)
                    stage_producer_phase ^= 1
                    # stage V[n_prev]
                    pipeline_stage.producer_acquire_w_index_phase(0, stage_producer_phase)
                    stage_copy_V(src_idx=page_idx_prev, dst_idx=0, tma_bar_ptr=stage_full_bar)
                    stage_producer_phase ^= 1""",
        f"""                    # stage K[n]  {MARQUE}
                    pipeline_stage.producer_acquire_w_index_phase(0, stage_producer_phase)
                    self._stage_tile(stage_copies_K, mPageTable, batch_idx, n_block, stage_full_bar)
                    stage_producer_phase ^= 1
                    # stage V[n_prev]
                    pipeline_stage.producer_acquire_w_index_phase(0, stage_producer_phase)
                    self._stage_tile(stage_copies_V, mPageTable, batch_idx, n_block_prev, stage_full_bar)
                    stage_producer_phase ^= 1""",
    ),
    (  # 6. épilogue
        """                page_idx = mPageTable[batch_idx, n_block_min]
                pipeline_stage.producer_acquire_w_index_phase(0, stage_producer_phase)
                stage_copy_V(src_idx=page_idx, dst_idx=0, tma_bar_ptr=stage_full_bar)
                stage_producer_phase ^= 1""",
        f"""                pipeline_stage.producer_acquire_w_index_phase(0, stage_producer_phase)
                self._stage_tile(stage_copies_V, mPageTable, batch_idx, n_block_min, stage_full_bar)  {MARQUE}
                stage_producer_phase ^= 1""",
    ),
    (  # 7. les deux aides, avant load()
        """    @cute.jit
    def load(
        self,
        mQ: cute.Tensor,
        mK: cute.Tensor,
        mV: cute.Tensor,
        sQ: cute.Tensor,
        sK: cute.Tensor,""",
        f"""    def _fp8_pages_per_tile(self) -> int:  {MARQUE}
        ps = getattr(self, "fp8_kv_page_size", None)
        if not self.fp8_kv_dequant or ps is None or ps == self.tile_n:
            return 1
        assert self.tile_n % ps == 0 and ps % 16 == 0, (self.tile_n, ps)
        return self.tile_n // ps

    def _stage_tile(self, copies, mPageTable, batch_idx, n_block, bar):
        \"\"\"Une tuile de la file FP8 : une copie TMA par page (tranche j de sStage), sur la même barrière.
        Fonction Python ordinaire, déroulée à la trace dans load_fp8 (jamais un appel dynamique). Pas de bornage : la
        largeur de la table de pages est un multiple du nombre de pages par tuile (vérifié côté hôte, interface.py).\"\"\"
        ppt = len(copies)
        for j in cutlass.range_constexpr(ppt):
            copies[j](src_idx=mPageTable[batch_idx, n_block * ppt + j], dst_idx=0, tma_bar_ptr=bar)

    @cute.jit
    def load(
        self,
        mQ: cute.Tensor,
        mK: cute.Tensor,
        mV: cute.Tensor,
        sQ: cute.Tensor,
        sK: cute.Tensor,""",
    ),
]


def appliquer(texte: str, edits, nom: str) -> str:
    if MARQUE in texte:
        raise SystemExit(f"{nom} : déjà corrigé")
    for i, (avant, apres) in enumerate(edits, 1):
        n = texte.count(avant)
        if n != 1:
            raise SystemExit(f"{nom} : ancre {i} trouvée {n} fois (attendu : 1) ; version différente, on s'arrête")
        texte = texte.replace(avant, apres)
    return texte


def corriger(source: pathlib.Path, dest: pathlib.Path) -> list[pathlib.Path]:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(source, dest)
    faits = []
    for nom, edits in (("interface.py", INTERFACE), ("flash_fwd_sm90.py", NOYAU)):
        p = dest / nom
        p.write_text(appliquer(p.read_text(encoding="utf-8"), edits, nom), encoding="utf-8")
        py_compile.compile(str(p), doraise=True)
        faits.append(p)
    return faits


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("source")
    ap.add_argument("dest")
    a = ap.parse_args(argv)
    for p in corriger(pathlib.Path(a.source), pathlib.Path(a.dest)):
        print(f"corrigé et compilé : {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
