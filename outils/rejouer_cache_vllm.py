"""Rejeu hors ligne du cache de préfixe de vLLM 0.32.0 sur nos appels enregistrés (piste f1 du plan d'optimisation).

Le **vrai** gestionnaire de cache de vLLM (`vllm/v1/core/kv_cache_manager.py`, tag v0.32.0), sur CPU, sans modèle ni
GPU : chaque appel enregistré (prompt et tokens générés) passe par `get_computed_blocks`, `allocate_slots` (prompt,
puis un pas par token généré, sauf le dernier, jamais calculé) et `free`, comme dans l'ordonnanceur. On compte les
tokens servis par le cache et les tokens à préremplir, selon `prefix_cache_retention_interval`.

Forme de Gemma 4 31B servie (§ 16.2 de banc/PROTOCOLE.md) : couches pleines et couches à fenêtre glissante de 1 024
tokens, blocs égalisés à 32, hachage par 32. Pas d'éviction (pool très grand) : on mesure la logique, pas la place.

Cause trouvée (vLLM 0.32.0) : par défaut `prefix_cache_retention_interval = 0` (`vllm/config/cache.py`, l. 159). Les
couches glissantes ne gardent alors leur état qu'aux « bornes de rejeu » calculées sur la longueur du **prompt**
(`replay_boundaries`, `vllm/v1/core/kv_cache_coordinator.py`, l. 65-87, appelée par `cache_blocks`, l. 364-377 ;
masque de `SlidingWindowManager.reachable_block_mask`, `vllm/v1/core/single_type_kv_cache_manager.py`,
l. 1092-1129). Les blocs des tokens générés sont mis en cache pour les couches pleines, pas pour les glissantes : un
appel suivant ne peut jamais reprendre au-delà du prompt de l'appel précédent, même quand son prompt recopie la
réponse mot pour mot. Avec `--prefix-cache-retention-interval 32` (un multiple du bloc de l'ordonnanceur), le masque
devient dense (`need >= per_segment`, l. 1103) : chaque bloc reste joignable.

Usage (venv CPU avec torch et les dépendances de vLLM ; source de vLLM sur PYTHONPATH, jamais sur le Bureau) :
  PYTHONPATH=~/.cache/agent-sous-charge/src/vllm VLLM_TARGET_DEVICE=cpu \\
    ~/.cache/agent-sous-charge/venv-vllm-cpu/bin/python outils/rejouer_cache_vllm.py --verifier [--eagle]
`--verifier` : rejoue avec 0 (défaut de vLLM) puis 32, contrôle que le rejeu à 0 retrouve exactement le cache mesuré
sur la H100 pour chaque appel suivant, et que 32 ne sert jamais moins de cache que 0 ; code de retour 0 si tout passe.

(20/11) Le simulateur de charge du 26B (section plus bas, banc/epinglage-jonction-20-11.md) :
  PYTHONPATH=~/.cache/agent-sous-charge/src/vllm ~/.cache/agent-sous-charge/venv-vllm-cpu/bin/python \\
    outils/rejouer_cache_vllm.py charge <archive>/seance/atelier/essais/<essai> [--instance 2] [--epingler] [--sortie D]
  … outils/rejouer_cache_vllm.py verifier-jonction    # le crochet d'épinglage contre le vrai gestionnaire, code 0 si tout passe
"""
import argparse
import json
import os
import statistics as st
import sys
from dataclasses import replace

ENREGISTREMENT = os.path.expanduser(
    "~/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306/rejeu/conversations.jsonl")
BLOC, FENETRE = 32, 1024


def rejouer(appels, retention, eagle=False, blocs=400_000):
    """Rend, pour chaque appel : (tokens du prompt, tokens servis par le cache, cache mesuré, premier appel ?)."""
    import torch
    from vllm.sampling_params import SamplingParams
    from vllm.utils.hashing import sha256
    from vllm.v1.core.kv_cache_manager import KVCacheManager
    from vllm.v1.core.kv_cache_utils import get_request_block_hasher, init_none_hash
    from vllm.v1.kv_cache_interface import FullAttentionSpec, KVCacheConfig, KVCacheGroupSpec, SlidingWindowSpec
    from vllm.v1.request import Request

    init_none_hash(sha256)
    spec = dict(num_kv_heads=1, head_size=1, dtype=torch.float32)
    cfg = KVCacheConfig(num_blocks=blocs, kv_cache_tensors=[], kv_cache_groups=[
        KVCacheGroupSpec(["pleines"], FullAttentionSpec(block_size=BLOC, **spec)),
        KVCacheGroupSpec(["glissantes"], SlidingWindowSpec(block_size=BLOC, sliding_window=FENETRE, **spec))])
    cfg = replace(cfg, prefix_cache_retention_interval=retention)
    m = KVCacheManager(cfg, max_model_len=32768, scheduler_block_size=BLOC, hash_block_size=BLOC,
                       enable_caching=True, use_eagle=eagle)
    hasher = get_request_block_hasher(BLOC, sha256)
    res = []
    for n, l in enumerate(appels):
        sp = SamplingParams(max_tokens=10_000)
        sp.update_from_generation_config({}, eos_token_id=-1)
        r = Request(request_id=str(n), prompt_token_ids=l["prompt_token_ids"], sampling_params=sp,
                    pooling_params=None, block_hasher=hasher)
        blocs_caches, deja, _ = m.get_computed_blocks(r)
        p = len(l["prompt_token_ids"])
        assert m.allocate_slots(r, p - deja, num_new_computed_tokens=deja, new_computed_blocks=blocs_caches) is not None
        r.num_computed_tokens = p
        sortie = l["token_ids"]
        for i, t in enumerate(sortie):
            r.append_output_token_ids(t)
            if i < len(sortie) - 1:  # le dernier token généré n'est jamais calculé
                assert m.allocate_slots(r, 1) is not None
                r.num_computed_tokens += 1
        m.free(r)
        res.append((p, deja, l["tokens_cache"], l["appel"] == 0))
    return res


def bilan(res):
    suiv = [x for x in res if not x[3]]
    return {"appels_suivants": len(suiv),
            "prerempli_par_appel_suivant": round(st.mean(p - d for p, d, _, _ in suiv), 1),
            "mesure_h100": round(st.mean(p - c for p, _, c, _ in suiv), 1),
            "egaux_au_mesure": sum(d == c for _, d, c, _ in suiv),
            "prerempli_par_appel_tous": round(st.mean(p - d for p, d, _, _ in res), 1)}


# =====================================================================================================================
# Le simulateur de charge du 26B (20/11/2026, banc/cache-kv-prefixe-vllm-20-11.md § 5 levier 0, relecture de Sol point 7)
#
# Le VRAI ordonnanceur de vLLM 0.32.0 (source locale ~/.cache/agent-sous-charge/src/vllm, commit 5df63a7, étiquette
# v0.32.0), importé tel quel : `AsyncScheduler` (vllm/v1/core/sched/async_scheduler.py), son `KVCacheManager` hybride
# (`HybridKVCacheCoordinator`, kv_cache_coordinator.py l. 796-931), son `BlockPool` (LRU, block_pool.py l. 666-805) et le
# côté ordonnanceur du connecteur de déchargement simple (`SimpleCPUOffloadConnector` → `SimpleCPUOffloadScheduler`,
# simple_kv_offload/manager.py), avec son propre réservoir de 327 680 blocs sur l'hôte. Rien n'est réécrit de la logique
# du cache : admission (`scheduler_reserve_full_isl`, réservations des chargements, `break` au premier refus,
# scheduler.py l. 1242-1282), recherche des hits, troncature hybride, copie privée des blocs pleins rechargés, écritures
# vers l'hôte (eager) qui tiennent leurs blocs jusqu'à la fin de la copie, éviction LRU : tout est le code de vLLM.
#
# Ce qui est simulé (et seulement cela) :
# - la géométrie du 26B : 5 groupes glissants (fenêtre 1 024, blocs de 16) et 1 groupe plein (blocs de 32), pages de
#   128 Kio par couche (5 couches par groupe : un bloc du réservoir vaut 640 Kio), 16 309 blocs, hôte 200 Gio,
#   rétention 32, MNS 64, MBT 4 096, MTP à 3 jetons (proposeur « ngram » : même nombre de jetons spéculatifs et pas de
#   chute EAGLE, comme notre `disable_eagle_block_drop: true`), ordonnancement asynchrone à deux lots en vol
#   (max_in_flight_tokens 8 192, la borne d'admission des couches glissantes : 577 blocs) ;
# - le modèle : aucun calcul. Chaque pas dure ce que durent les pas MESURÉS du même service à contenu égal (jetons de
#   préremplissage, requêtes en décodage : `iterations-<pid>.jsonl`, médiane par case) ; le MTP accepte chaque jeton
#   proposé avec la probabilité a (0,86 : 3,24 jetons par pas, mesuré 3,20 à 3,22) ;
# - l'ouvrier du connecteur : un flux de chargement et un flux d'écriture (copy_backend.py l. 25-130), débit fixé
#   (par défaut 25 Gio/s chacun, sous les 54 Go/s du lien mesuré), terminés rendus au pas qui suit leur fin ;
# - les clients : les appels ENREGISTRÉS de l'essai (`export.jsonl.gz` : conversation, tour, rang, instance, envoi, fin,
#   jetons d'entrée et de sortie), en boucle fermée : le premier appel de chaque conversation part à son heure
#   enregistrée, chaque appel suivant part à la fin SIMULÉE du précédent plus l'écart enregistré (0,3 s d'outil dans un
#   tour, la réflexion du client entre deux tours). Les jetons : un préfixe commun de 6 123 jetons, puis l'historique
#   propre de la conversation ; un appel reprend le prompt du précédent et sa sortie sauf ses D = 15 derniers jetons
#   (mesuré : hit − (entrée + sortie) précédentes ≈ −31, arrondi au bloc de 32 compris), puis des jetons neufs.
#
# Les vérifications de réalisme sont celles du rapport : sans épinglage, retrouver les épisodes mesurés (hit de la carte
# qui s'effondre, blocs par requête de ≈ 265 à 560-593, évictions de ≈ 5 000 à 14 000 blocs/s). Le module `mesure`
# relit les mêmes grandeurs dans la collecte de la séance pour la comparaison.
# =====================================================================================================================
import collections
import glob
import gzip
import heapq
import random
import time

SEANCES = os.path.expanduser("~/.cache/agent-sous-charge/seances")
BLOCS_26B = 16309                 # 136 713 jetons affichés = 16 309 blocs de 640 Kio (rapport § 2.2)
PAGE_COUCHE = 128 * 1024
COUCHES_PAR_GROUPE = 5
PAGE_BLOC = COUCHES_PAR_GROUPE * PAGE_COUCHE
HOTE_OCTETS = 200 << 30           # « 5 tensors, 327680 CPU blocks (200.00 GB) »
PREFIXE_COMMUN = 6123
JONCTION = 6112                   # 191 × 32
BLOCS_PLEINS_PREFIXE = JONCTION // 32
DECALAGE_SORTIE = 15
ACCEPTATION = 0.86
DEBIT_GIO_S = 25.0
LATENCE_COPIE_S = 0.0005
SEUIL_HOTE_TOK_S = 30_000         # le seuil des épisodes de l'analyse du 20/11 (§ 2)


def preparer_vllm() -> None:
    """vLLM 0.32 sur le Mac sans GPU ni poids : hors ligne, runner V1 (celui de nos instances sous MPS), et l'inspection
    de l'architecture du modèle de configuration faite dans le processus (elle importe einops, absent du venv CPU, et
    l'ordonnanceur n'en a pas besoin : un module vide le remplace)."""
    import types
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("VLLM_USE_V2_MODEL_RUNNER", "0")
    os.environ.setdefault("VLLM_TARGET_DEVICE", "cpu")
    sys.modules.setdefault("einops", types.ModuleType("einops"))
    import vllm.model_executor.models.registry as reg
    reg._run_in_subprocess = lambda fn: fn()


def config_modele() -> str:
    """Un config.json local de 32 768 jetons de contexte, sans poids (seuls la longueur maximale et le type de modèle
    servent à l'ordonnanceur ; la géométrie du cache est celle du 26B, donnée à part)."""
    v = os.environ.get("AGENT_CONFIG_MODELE")
    if v:
        return v
    c = sorted(glob.glob(os.path.expanduser("~/.cache/huggingface/hub/models--Qwen--Qwen2.5-0.5B/snapshots/*")))
    if not c or not os.path.exists(os.path.join(c[0], "config.json")):
        raise SystemExit("aucun config.json local (AGENT_CONFIG_MODELE=<dossier> ; aucun poids n'est lu ni téléchargé)")
    return c[0]


def construire(blocs: int = BLOCS_26B, mbt: int = 4096, mns: int = 64, retention: int = 32, hote_octets: int = HOTE_OCTETS,
               k_spec: int = 3, fenetre: int = 1024, watermark: float = 0.0, lazy: bool = False):
    """L'ordonnanceur asynchrone de vLLM 0.32 à la forme du 26B, avec son connecteur de déchargement simple."""
    preparer_vllm()
    import torch
    from vllm.config import (CacheConfig, DeviceConfig, KVTransferConfig, ModelConfig, SchedulerConfig,
                             SpeculativeConfig, VllmConfig)
    from vllm.utils.hashing import sha256
    from vllm.v1.core.kv_cache_utils import init_none_hash, resolve_kv_cache_block_sizes
    from vllm.v1.core.sched.async_scheduler import AsyncScheduler
    from vllm.v1.core.single_type_kv_cache_manager import register_all_kvcache_specs
    from vllm.v1.kv_cache_interface import (FullAttentionSpec, KVCacheConfig, KVCacheGroupSpec, KVCacheTensor,
                                            SlidingWindowSpec)
    from vllm.v1.structured_output import StructuredOutputManager

    mc = ModelConfig(model=config_modele(), max_model_len=32768, dtype="float16", seed=0, skip_tokenizer_init=True)
    sc = SchedulerConfig(max_num_seqs=mns, max_num_batched_tokens=mbt, max_model_len=32768, enable_chunked_prefill=True,
                         is_encoder_decoder=False, watermark=watermark, async_scheduling=False)
    cc = CacheConfig(block_size=16, gpu_memory_utilization=0.9, enable_prefix_caching=True,
                     prefix_cache_retention_interval=retention)
    extra = {"cpu_bytes_to_use": int(hote_octets)}
    if lazy:
        extra["lazy_offload"] = True
    kt = KVTransferConfig(kv_connector="SimpleCPUOffloadConnector", kv_role="kv_both", kv_connector_extra_config=extra)
    sp = SpeculativeConfig(model="ngram", num_speculative_tokens=k_spec) if k_spec else None
    vc = VllmConfig(model_config=mc, scheduler_config=sc, cache_config=cc, kv_transfer_config=kt, speculative_config=sp,
                    device_config=DeviceConfig("cpu"))
    # (config/vllm.py l. 581-598) nos instances : asynchrone, deux lots en vol, max_in_flight_tokens = 2 × MBT
    vc.scheduler_config.async_scheduling = True
    groupes, noms = [], []
    for g in range(5):
        L = [f"glissante.{g}.{j}" for j in range(COUCHES_PAR_GROUPE)]
        noms += L
        groupes.append(KVCacheGroupSpec(L, SlidingWindowSpec(block_size=16, num_kv_heads=8, head_size=256,
                                                             dtype=torch.bfloat16, sliding_window=fenetre)))
    L = [f"pleine.{j}" for j in range(COUCHES_PAR_GROUPE)]
    noms += L
    groupes.append(KVCacheGroupSpec(L, FullAttentionSpec(block_size=32, num_kv_heads=2, head_size=512, dtype=torch.bfloat16)))
    kcfg = KVCacheConfig(num_blocks=blocs, kv_cache_groups=groupes, kv_cache_tensors=[
        KVCacheTensor(size=blocs * PAGE_BLOC, layers=noms, layer_stride=blocs * PAGE_BLOC, block_stride=PAGE_BLOC)])
    kcfg.prefix_cache_retention_interval = retention
    register_all_kvcache_specs(vc)
    sbs, hbs = resolve_kv_cache_block_sizes(kcfg, vc)          # (32, 16), comme « kv lcm block sizes 32 »
    kcfg.hash_block_size = hbs
    cc.num_gpu_blocks = blocs
    init_none_hash(sha256)
    s = AsyncScheduler(vllm_config=vc, kv_cache_config=kcfg, structured_output_manager=StructuredOutputManager(vc),
                       block_size=sbs, hash_block_size=hbs, log_stats=True)
    s.use_v2_model_runner = False
    return s


def jetons_affiches(s) -> int:
    """Le « GPU KV cache size: N tokens » que vLLM afficherait pour cette géométrie (kv_cache_utils.py l. 1195-1227)."""
    from vllm.v1.core.kv_cache_utils import get_max_concurrency_for_kv_cache_config
    cfg = s.kv_cache_config
    return int(get_max_concurrency_for_kv_cache_config(s.vllm_config, cfg) * s.vllm_config.model_config.max_model_len)


class ModelePas:
    """La durée d'un pas, imposée par les pas mesurés du même service.

    - Par le contenu : médiane des pas mesurés de la même case (jetons de préremplissage du pas, requêtes en décodage),
      repli sur un ajustement linéaire hors des cases peuplées.
    - Par l'heure (`t0` donné, mode « heure ») : multipliée par le facteur mesuré de la même fenêtre de 2 s de l'essai,
      somme des pas mesurés / somme des durées que la case leur prédit. Il porte ce que le contenu n'explique pas : l'autre
      instance sous MPS, le plafond électrique, les copies. Pendant un épisode mesuré, une part de ce facteur est due à
      l'épisode lui-même : l'imposer au bras épinglé est prudent (défavorable à l'épinglage)."""
    BORNES_CTX = (0, 1, 129, 257, 513, 1025, 2049, 4097, 10 ** 9)
    LARGEUR_GEN = 4
    FENETRE_S = 2.0

    def __init__(self, iterations: list[dict] | None = None, medianes: dict | None = None, lineaire=None,
                 t0: float | None = None, bornes_facteur=(0.5, 3.0)):
        self.medianes, self.lineaire = medianes or {}, lineaire or (0.0185, 2.0e-6, 3.0e-4, 0.008)
        self.facteurs: dict[int, float] = {}
        self.bornes = bornes_facteur
        if iterations:
            self._ajuster(iterations)
            if t0 is not None:
                self._facteurs(iterations, t0)

    def _case(self, ctx, gen):
        k = 0
        while k + 1 < len(self.BORNES_CTX) and ctx >= self.BORNES_CTX[k + 1]:
            k += 1
        return k, min(gen // self.LARGEUR_GEN, 16)

    @staticmethod
    def _pas(it):
        it = sorted(it, key=lambda x: x["t"])
        return [(b, b["t"] - a["t"]) for a, b in zip(it, it[1:]) if 0 < b["t"] - a["t"] < 0.5]

    def _ajuster(self, it):
        par = collections.defaultdict(list)
        X, Y = [], []
        for b, dt in self._pas(it):
            par[self._case(b["ctx_tok"], b["gen_req"])].append(dt)
            X.append((1.0, b["ctx_tok"], b["gen_req"], 1.0 if b["ctx_tok"] else 0.0))
            Y.append(dt)
        self.medianes = {k: st.median(v) for k, v in par.items() if len(v) >= 15}
        if len(X) > 50:
            import numpy as np
            coef, *_ = np.linalg.lstsq(np.array(X), np.array(Y), rcond=None)
            self.lineaire = tuple(float(c) for c in coef)

    def _facteurs(self, it, t0):
        mes, pred = collections.Counter(), collections.Counter()
        for b, dt in self._pas(it):
            k = int((b["t"] - t0) // self.FENETRE_S)
            mes[k] += dt
            pred[k] += self.base(b["ctx_tok"], b["gen_req"])
        lo, hi = self.bornes
        self.facteurs = {k: min(hi, max(lo, mes[k] / pred[k])) for k in mes if pred[k] > 0}

    def transformer(self, decalage_s: float = 0.0, melanger: int | None = None) -> None:
        """Facteurs décalés de decalage_s (la fenêtre k reçoit le facteur mesuré à k − décalage), ou permutés au hasard
        entre fenêtres (graine melanger) : la même distribution de ralentissements, sans lien avec l'heure du trafic."""
        if not self.facteurs:
            return
        if decalage_s:
            d = int(round(decalage_s / self.FENETRE_S))
            self.facteurs = {k + d: v for k, v in self.facteurs.items()}
        if melanger is not None:
            ks = sorted(self.facteurs)
            vs = [self.facteurs[k] for k in ks]
            random.Random(melanger).shuffle(vs)
            self.facteurs = dict(zip(ks, vs))

    def base(self, ctx_tok: int, gen_req: int) -> float:
        m = self.medianes.get(self._case(ctx_tok, gen_req))
        if m is not None:
            return m
        a, b, c, d = self.lineaire
        return max(0.004, a + b * ctx_tok + c * gen_req + (d if ctx_tok else 0.0))

    def duree(self, ctx_tok: int, gen_req: int, t: float | None = None) -> float:
        f = self.facteurs.get(int(t // self.FENETRE_S), 1.0) if (t is not None and self.facteurs) else 1.0
        return self.base(ctx_tok, gen_req) * f


class Ouvrier:
    """Le côté ouvrier du connecteur simple, en temps simulé : un flux de chargement (hôte → carte) et un flux d'écriture
    (carte → hôte), chacun en série, au débit fixé ; un transfert fini est rendu au premier pas qui finit après lui
    (`get_finished` en fin de pas), comme `KVConnectorOutput` (chargements : identifiants des requêtes ; écritures :
    `SimpleCPUOffloadWorkerMetadata.completed_store_events`)."""

    def __init__(self, debit_charge_gio_s: float = DEBIT_GIO_S, debit_ecrit_gio_s: float = DEBIT_GIO_S,
                 latence_s: float = LATENCE_COPIE_S):
        self.bc, self.be, self.lat = debit_charge_gio_s * (1 << 30), debit_ecrit_gio_s * (1 << 30), latence_s
        self.libre_c = self.libre_e = 0.0
        self.charges, self.ecritures = [], []
        self.blocs_charges = self.blocs_ecrits = 0

    def lancer(self, meta, t0: float) -> None:
        if meta is None:
            return
        if getattr(meta, "load_event", -1) >= 0:
            n = len(meta.load_gpu_blocks)
            self.libre_c = max(t0, self.libre_c) + self.lat + n * PAGE_BLOC / self.bc
            self.charges.append((self.libre_c, list(meta.load_event_to_reqs.get(meta.load_event, ()))))
            self.blocs_charges += n
        if getattr(meta, "store_event", -1) >= 0:
            n = len(meta.store_gpu_blocks)
            self.libre_e = max(t0, self.libre_e) + self.lat + n * PAGE_BLOC / self.be
            self.ecritures.append((self.libre_e, meta.store_event))
            self.blocs_ecrits += n

    def prochain(self) -> float | None:
        x = [t for t, _ in self.charges] + [t for t, _ in self.ecritures]
        return min(x) if x else None

    def rendre(self, t: float):
        from vllm.v1.outputs import KVConnectorOutput
        from vllm.v1.simple_kv_offload.metadata import SimpleCPUOffloadWorkerMetadata
        recus = {r for d, ids in self.charges if d <= t for r in ids}
        self.charges = [x for x in self.charges if x[0] > t]
        faits = {e: 1 for d, e in self.ecritures if d <= t}
        self.ecritures = [x for x in self.ecritures if x[0] > t]
        if not recus and not faits:
            return None
        return KVConnectorOutput(finished_recving=recus or None,
                                 kv_connector_worker_meta=SimpleCPUOffloadWorkerMetadata(completed_store_events=faits) if faits else None)


def lire_export(chemin: str) -> tuple[dict, list[dict]]:
    """(méta, appels « ok ») d'un export.jsonl.gz d'essai."""
    meta, appels = {}, []
    with gzip.open(chemin, "rt") as f:
        for l in f:
            d = json.loads(l)
            if d.get("type") == "meta":
                meta = d
            elif d.get("type") == "appel" and d.get("statut") == "ok" and d.get("entree") and d.get("generes") is not None:
                appels.append(d)
    return meta, appels


class Conversations:
    """Les appels enregistrés d'une instance, rejoués en boucle fermée, avec leurs jetons synthétiques."""

    def __init__(self, appels: list[dict], boucle: bool = True, decalage: int = DECALAGE_SORTIE,
                 prefixe: int = PREFIXE_COMMUN, horizon: float | None = None):
        par = collections.defaultdict(list)
        for a in appels:
            if horizon is None or a["envoi"] < horizon:
                par[a["conv"]].append(a)
        self.par = {c: sorted(v, key=lambda a: (a["tour"], a["rang"], a["envoi"])) for c, v in par.items()}
        self.boucle, self.D, self.horizon = boucle, decalage, horizon
        self.commun = list(range(1, prefixe + 1))
        self._neuf = 10_000_000
        self.flux: dict[str, list[int]] = {}      # conversation -> prompt + sortie du dernier appel construit
        self.dernier_prompt: dict[str, int] = {}
        self.sorties: dict[str, list[int]] = {}

    def neufs(self, n: int) -> list[int]:
        x = list(range(self._neuf, self._neuf + n))
        self._neuf += n
        return x

    def premiers(self) -> list[tuple[float, str, int]]:
        return [(v[0]["envoi"], c, 0) for c, v in self.par.items()]

    def suivant(self, conv: str, k: int, fin_sim: float) -> tuple[float, str, int] | None:
        v = self.par[conv]
        if k + 1 >= len(v):
            return None
        a, b = v[k], v[k + 1]
        t = (fin_sim + max(0.0, b["envoi"] - a["fin"])) if self.boucle else b["envoi"]
        if self.horizon is not None and t >= self.horizon:
            return None
        return (t, conv, k + 1)

    def construire(self, conv: str, k: int) -> tuple[list[int], list[int]]:
        """(prompt, sortie) de l'appel k ; libère le flux de l'appel précédent."""
        a = self.par[conv][k]
        e, g = int(a["entree"]), int(a["generes"])
        if k == 0 or conv not in self.flux:
            base = self.commun[:min(e, len(self.commun))]
            prompt = base + self.neufs(e - len(base))
        else:
            flux, p = self.flux[conv], self.dernier_prompt[conv]
            g0 = len(flux) - p
            commun = min(p + max(0, g0 - self.D), e, len(flux))
            prompt = flux[:commun] + self.neufs(e - commun)
        sortie = self.neufs(max(1, g))
        self.flux[conv], self.dernier_prompt[conv] = prompt + sortie, len(prompt)
        return prompt, sortie


class Simulation:
    """Une instance : l'ordonnanceur de vLLM, l'ouvrier simulé, les pas mesurés, les clients enregistrés."""

    def __init__(self, sched, convs: Conversations, modele: ModelePas, ouvrier: Ouvrier, acceptation: float = ACCEPTATION,
                 graine: int = 0, etiquette: str = ""):
        from vllm.sampling_params import SamplingParams  # noqa: F401  (import au plus tôt : l'erreur sort ici)
        from vllm.utils.hashing import sha256
        from vllm.v1.core.kv_cache_utils import get_request_block_hasher
        self.s, self.c, self.m, self.o = sched, convs, modele, ouvrier
        self.acc, self.rng, self.etiquette = acceptation, random.Random(graine), etiquette
        self.hasher = get_request_block_hasher(sched.hash_block_size, sha256)
        self.now = 0.0
        self.actifs: dict[str, tuple[str, int]] = {}
        self.sorties: dict[str, list[int]] = {}
        self.appels: dict[str, dict] = {}
        self.secondes: dict[int, dict] = collections.defaultdict(lambda: collections.Counter())
        self.etats: list[dict] = []
        self._seconde_vue = -1
        self.pas = 0
        bp = sched.kv_cache_manager.block_pool
        self.bp = bp
        self._instrumenter()
        self._sonde = self._preparer_sonde()

    # ---------------------------------------------------------------- instrumentation (sur les instances, pas les classes)
    def _instrumenter(self):
        sim, bp, km, cn = self, self.bp, self.s.kv_cache_manager, self.s.connector
        nouveaux, evincer = bp.get_new_blocks, bp._maybe_evict_cached_block
        rec = km.record_prefix_cache_stats
        apres = cn.update_state_after_alloc

        def get_new_blocks(n):
            sim.secondes[int(sim.now)]["allocations"] += n
            return nouveaux(n)

        def _maybe_evict_cached_block(b):
            r = evincer(b)
            if r:
                sim.secondes[int(sim.now)]["evictions"] += 1
            return r

        def record_prefix_cache_stats(request, num_hits):
            a = sim.appels.get(request.request_id)
            if a is not None and a.get("local") is None:
                a["local"], a["admission"] = num_hits, sim.now
                sec = sim.secondes[int(sim.now)]
                sec["tokens_carte"] += num_hits
                sec["admissions"] += 1
                if request.num_tokens > JONCTION and a["k"] == 0:
                    sec["premiers"] += 1
                    sec["premiers_jonction"] += int(num_hits >= JONCTION)
            return rec(request, num_hits)

        def update_state_after_alloc(request, blocks, num_external_tokens):
            a = sim.appels.get(request.request_id)
            if a is not None and a.get("hote") is None:
                a["hote"] = num_external_tokens
                sim.secondes[int(sim.now)]["tokens_hote"] += num_external_tokens
            return apres(request, blocks, num_external_tokens)

        bp.get_new_blocks, bp._maybe_evict_cached_block = get_new_blocks, _maybe_evict_cached_block
        km.record_prefix_cache_stats, cn.update_state_after_alloc = record_prefix_cache_stats, update_state_after_alloc

    def _preparer_sonde(self):
        """Les hachages de la jonction du préfixe commun (pour savoir, chaque seconde, si elle est sur la carte)."""
        from vllm.sampling_params import SamplingParams
        from vllm.v1.core.kv_cache_utils import resolve_block_hashes
        from vllm.v1.request import Request
        sp = SamplingParams(max_tokens=1)
        r = Request("sonde", self.c.commun + [0], sp, None, block_hasher=self.hasher)
        km = self.s.kv_cache_manager
        hbs = self.s.hash_block_size
        plan = []
        for g, man in enumerate(km.coordinator.single_type_managers):
            bs = man.block_size
            vue = r.block_hashes if bs == hbs else resolve_block_hashes(r.block_hashes, hbs, bs)
            fin = JONCTION // bs
            debut = max(0, fin - (-(-(man.sliding_window - 1) // bs))) if hasattr(man, "sliding_window") else 0
            plan.append((g, [vue[j] for j in range(debut, fin)]))
        return plan

    def jonction_presente(self) -> tuple[int, int]:
        n = tot = 0
        for g, hs in self._sonde:
            for h in hs:
                tot += 1
                n += self.bp.get_cached_block(h, [g]) is not None
        return n, tot

    # ---------------------------------------------------------------- les requêtes
    def _ajouter(self, conv: str, k: int, t: float) -> None:
        from vllm.sampling_params import SamplingParams
        from vllm.v1.request import Request
        prompt, sortie = self.c.construire(conv, k)
        rid = f"{conv}|{k}"
        sp = SamplingParams(max_tokens=len(sortie), ignore_eos=True)
        sp.update_from_generation_config({}, eos_token_id=-1)
        r = Request(rid, prompt, sp, None, arrival_time=t, block_hasher=self.hasher)
        self.s.add_request(r)
        self.actifs[rid] = (conv, k)
        self.sorties[rid] = sortie
        self.appels[rid] = {"conv": conv, "k": k, "arrivee": round(t, 4), "entree": len(prompt), "generes": len(sortie),
                            "local": None, "hote": None}

    def _accepter(self, n_spec: int) -> int:
        k = 0
        while k < n_spec and self.rng.random() < self.acc:
            k += 1
        return k

    def _decrire(self, so) -> dict:
        prefill, spec, ctx, gen = {}, {}, 0, 0
        for rid, n in so.num_scheduled_tokens.items():
            r = self.s.requests.get(rid)
            if r is None:
                continue
            p = bool(r.is_prefill_chunk)
            nspec = len(so.scheduled_spec_decode_tokens.get(rid, ()))
            avant = r.num_computed_tokens - n
            en_prefill = avant < r.num_prompt_tokens
            prefill[rid], spec[rid] = p, nspec
            if en_prefill:
                ctx += n
            else:
                gen += 1
        return {"prefill": prefill, "spec": spec, "ctx": ctx, "gen": gen}

    def _sortie(self, so, info, t):
        from vllm.v1.outputs import ModelRunnerOutput
        ids, echant = [], []
        for rid in so.num_scheduled_tokens:
            ids.append(rid)
            r = self.s.requests.get(rid)
            if r is None or r.is_finished() or info["prefill"].get(rid, True):
                echant.append([])
                continue
            n = 1 + self._accepter(info["spec"].get(rid, 0))
            i = r.num_output_tokens
            out = self.sorties.get(rid, [])[i:i + n]
            out += [7] * (n - len(out))
            echant.append(out)
        return ModelRunnerOutput(req_ids=ids, req_id_to_index={r: i for i, r in enumerate(ids)}, sampled_token_ids=echant,
                                 kv_connector_output=self.o.rendre(t))

    def _apres(self, so, t: float, arrivees: list) -> None:
        for rid in list(so.num_scheduled_tokens) + [x for x in (so.finished_req_ids or ())]:
            if rid not in self.actifs:
                continue
            r = self.s.requests.get(rid)
            a = self.appels[rid]
            if r is not None and a.get("premier") is None and r.num_output_tokens > 0:
                a["premier"] = round(t, 4)
            if r is None or r.is_finished():
                conv, k = self.actifs.pop(rid)
                self.sorties.pop(rid, None)
                a["fin"] = round(t, 4)
                self.secondes[int(t)]["fins"] += 1
                nx = self.c.suivant(conv, k, t)
                if nx is not None:
                    heapq.heappush(arrivees, nx)

    def _etat(self, t: float) -> None:
        s = int(t)
        if s <= self._seconde_vue:
            return
        self._seconde_vue = s
        libres = self.bp.get_num_free_blocks()
        utilises = self.bp.num_gpu_blocks - libres
        attente_cap = attente_hote = 0
        for q in (self.s.waiting, getattr(self.s, "kv_holding_waiting", ())):
            for r in q:
                if getattr(r.status, "name", "") == "WAITING_FOR_REMOTE_KVS":
                    attente_hote += 1
                else:
                    attente_cap += 1
        en_cours = len(self.s.running)
        jp, jt = self.jonction_presente()
        self.etats.append({"s": s, "kv": round(self.bp.get_usage(), 4), "libres": libres, "en_cours": en_cours,
                           "attente_capacite": attente_cap, "attente_hote": attente_hote,
                           "blocs_par_requete": round((utilises - 1 - BLOCS_PLEINS_PREFIXE) / en_cours, 1) if en_cours else None,
                           "jonction": round(jp / jt, 3) if jt else None,
                           "blocs_hote": self.s.connector.scheduler_manager.num_cpu_blocks - self.s.connector.scheduler_manager.cpu_block_pool.get_num_free_blocks()})

    # ---------------------------------------------------------------- la boucle de l'EngineCore (core.py l. 698-812)
    def jouer(self, fin_s: float | None = None, journal=None) -> dict:
        arrivees = self.c.premiers()
        heapq.heapify(arrivees)
        file = collections.deque()
        libre_gpu = 0.0
        t_mur = time.time()
        while True:
            while arrivees and arrivees[0][0] <= self.now:
                t, conv, k = heapq.heappop(arrivees)
                self._ajouter(conv, k, t)
            if fin_s is not None and self.now >= fin_s:
                break
            if len(file) < 2 and self.s.has_requests():
                so = self.s.schedule()
                info = self._decrire(so)
                if so.total_num_scheduled_tokens > 0:
                    d = self.m.duree(info["ctx"], info["gen"], max(self.now, libre_gpu))
                else:      # lot vide : le moteur ne calcule rien mais l'ouvrier rend ses transferts
                    prochains = [x for x in (self.o.prochain(), arrivees[0][0] if arrivees else None) if x is not None]
                    d = min(0.005, max(0.0005, (min(prochains) - max(self.now, libre_gpu)) if prochains else 0.005))
                debut = max(self.now, libre_gpu)
                libre_gpu = debut + d
                self.o.lancer(so.kv_connector_metadata, debut)
                file.appendleft((so, info, libre_gpu))
                self.pas += 1
                sec = self.secondes[int(debut)]
                sec["pas"] += 1
                sec["jetons_calcules"] += info["ctx"]
                if len(file) < 2 and (so.total_num_scheduled_tokens > 0 or self.s.has_requests()):
                    continue
            if file:
                so, info, fin = file.pop()
                self.now = max(self.now, fin)
                sortie = self._sortie(so, info, self.now)
                self.s.update_from_output(so, sortie)
                self._apres(so, self.now, arrivees)
                self._etat(self.now)
                continue
            if not arrivees:
                break
            self.now = max(self.now, arrivees[0][0])
        return self.bilan(time.time() - t_mur)

    def bilan(self, mur_s: float) -> dict:
        return {"etiquette": self.etiquette, "pas": self.pas, "duree_simulee_s": round(self.now, 1),
                "duree_mur_s": round(mur_s, 1), "appels": len(self.appels),
                "appels_finis": sum(1 for a in self.appels.values() if a.get("fin") is not None),
                "blocs_charges": self.o.blocs_charges, "blocs_ecrits": self.o.blocs_ecrits}

    def series(self) -> list[dict]:
        """Par seconde : jetons de la carte et de l'hôte à l'admission, allocations, évictions, état du cache."""
        etats = {e["s"]: e for e in self.etats}
        out = []
        for s in range(0, int(self.now) + 1):
            c = self.secondes.get(s, {})
            e = etats.get(s, {})
            out.append({"s": s, "tokens_carte": c.get("tokens_carte", 0), "tokens_hote": c.get("tokens_hote", 0),
                        "jetons_calcules": c.get("jetons_calcules", 0), "allocations": c.get("allocations", 0),
                        "evictions": c.get("evictions", 0), "admissions": c.get("admissions", 0),
                        "premiers": c.get("premiers", 0), "premiers_jonction": c.get("premiers_jonction", 0),
                        "fins": c.get("fins", 0), **{k: v for k, v in e.items() if k != "s"}})
        return out


# ---------------------------------------------------------------- les mêmes grandeurs, mesurées (collecte de la séance)
def _seance_de(essai: str) -> str:
    return essai.split("/atelier/essais/")[0]


def _local(chemin: str, essai: str) -> str:
    """Un chemin du pod (/workspace/seance/…) ramené à l'archive locale de la séance."""
    if chemin and chemin.startswith("/workspace/seance"):
        return _seance_de(essai) + chemin[len("/workspace/seance"):]
    return chemin


def decalage_essai(meta: dict) -> float:
    """Heure murale de la seconde 0 de l'essai."""
    return float(meta["fenetre_mur"][0]) - float(meta["fenetre_s"][0])


def mesures(essai: str, instance: int) -> dict:
    """Pour une instance d'un essai : par 2 s (collecte/instances.jsonl) les jetons de la carte et de l'hôte par seconde,
    l'usage, les requêtes en cours et en file, les blocs par requête ; par ≈ 6 s (metrics-brut) les évictions (compteur
    échantillonné à 1 % : ×100), la file par raison et les blocs chargés de l'hôte par seconde."""
    meta = None
    with gzip.open(os.path.join(essai, "export.jsonl.gz"), "rt") as f:
        for l in f:
            d = json.loads(l)
            if d.get("type") == "meta":
                meta = d
                break
    t0 = decalage_essai(meta)
    duree = float(json.load(open(os.path.join(essai, "essai.json"))).get("duree_totale_s") or 800)
    seance = _seance_de(essai)
    pts = []
    for l in open(os.path.join(seance, "collecte", "instances.jsonl")):
        d = json.loads(l)
        if d.get("i") != instance or not (t0 - 5 <= d["t"] <= t0 + duree + 5):
            continue
        pts.append(d)
    serie, cumul = [], [(round(d["t"] - t0, 2), d["g"].get("hote_trouves")) for d in pts]
    for a, b in zip(pts, pts[1:]):
        dt = b["t"] - a["t"]
        if dt <= 0:
            continue
        ga, gb = a["g"], b["g"]
        en_cours = gb.get("en_cours") or 0
        kv = gb.get("kv") or 0.0
        serie.append({"s": round(b["t"] - t0, 2), "tokens_carte": (gb["prefixe_trouves"] - ga["prefixe_trouves"]) / dt,
                      "tokens_hote": (gb["hote_trouves"] - ga["hote_trouves"]) / dt, "kv": kv, "en_cours": en_cours,
                      "en_attente": gb.get("en_attente"),
                      "blocs_par_requete": round((kv * BLOCS_26B - BLOCS_PLEINS_PREFIXE) / en_cours, 1) if en_cours else None})
    brut = []
    chemin = os.path.join(seance, "collecte", f"metrics-brut-i{instance}.prom.gz")
    if os.path.exists(chemin):
        cur = None
        with gzip.open(chemin, "rt") as f:
            for l in f:
                if l.startswith("# t="):
                    if cur:
                        brut.append(cur)
                    t = float(l.split()[1][2:])
                    cur = {"t": t} if t0 - 10 <= t <= t0 + duree + 10 else None
                elif cur is not None and l.startswith("vllm:"):
                    nom = l.split("{")[0].split(" ")[0]
                    v = float(l.rsplit(" ", 1)[1])
                    if nom == "vllm:kv_block_lifetime_seconds_count":
                        cur["evict_ech"] = v
                    elif nom == "vllm:simple_kv_offload_load_blocks_total":
                        cur["charges"] = v
                    elif nom == "vllm:num_requests_waiting_by_reason":
                        cur["attente_" + l.split('reason="')[1].split('"')[0]] = v
        if cur:
            brut.append(cur)
    lent = []
    for a, b in zip(brut, brut[1:]):
        dt = b["t"] - a["t"]
        if dt <= 0:
            continue
        x = {"s": round(b["t"] - t0, 1)}
        if "evict_ech" in a and "evict_ech" in b:
            x["evictions"] = round((b["evict_ech"] - a["evict_ech"]) * 100 / dt)
        if "charges" in a and "charges" in b:
            x["blocs_hote_s"] = round((b["charges"] - a["charges"]) / dt)
        for k in ("attente_capacity", "attente_deferred"):
            if k in b:
                x[k] = b[k]
        lent.append(x)
    return {"instance": instance, "fenetre_s": meta["fenetre_s"], "serie": serie, "lent": lent, "cumul_hote": cumul}


def episodes(serie: list[dict] | None = None, seuil: float = SEUIL_HOTE_TOK_S, cumul=None) -> list[dict]:
    """Les épisodes de chute, par le détecteur de charge/x30.py (même code pour le mesuré et le simulé) : une série par
    seconde (simulé) ou des relevés cumulés horodatés (mesuré : collecte/instances.jsonl)."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from charge.x30 import episodes_chute, taux_compteur
    if cumul is not None:
        return episodes_chute(taux_compteur(cumul), seuil=seuil)["episodes"]
    return episodes_chute([(x["s"], x["tokens_hote"]) for x in serie], seuil=seuil)["episodes"]


def resume_phases(serie: list[dict], eps: list[dict], cle: str = "tokens_hote") -> dict:
    """Médianes hors épisode et pendant les épisodes : blocs par requête, évictions, part de la carte, usage."""
    dedans = lambda s: any(e["debut_s"] <= s <= e["fin_s"] for e in eps)  # noqa: E731
    out = {}
    for nom, garder in (("hors", lambda x: not dedans(x["s"])), ("episode", lambda x: dedans(x["s"]))):
        xs = [x for x in serie if garder(x) and x["s"] > 60]
        def med(k, xs=xs):
            v = [x[k] for x in xs if x.get(k) is not None]
            return round(st.median(v), 3) if v else None
        def mx(k, xs=xs):
            v = [x[k] for x in xs if x.get(k) is not None]
            return round(max(v), 1) if v else None
        part = [x["tokens_carte"] / (x["tokens_carte"] + x["tokens_hote"]) for x in xs
                if (x.get("tokens_carte") or 0) + (x.get("tokens_hote") or 0) > 20_000]
        out[nom] = {"secondes": len(xs), "blocs_par_requete_med": med("blocs_par_requete"),
                    "blocs_par_requete_max": mx("blocs_par_requete"), "kv_med": med("kv"), "kv_max": mx("kv"),
                    "en_cours_max": mx("en_cours"), "tokens_carte_med": med("tokens_carte"), "tokens_hote_med": med("tokens_hote"),
                    "part_carte_med": round(st.median(part), 3) if part else None,
                    "part_carte_min": round(min(part), 3) if part else None,
                    "evictions_med": med("evictions"), "evictions_max": mx("evictions"),
                    "jonction_med": med("jonction")}
    return out


def realisme(sim: dict, mes: dict) -> dict:
    """Le critère écrit avant (rapport du 20/11, § 2.3, 3.4, 3.5) : sans épinglage, le simulateur doit retrouver
    (a) des épisodes (jetons de l'hôte > 30 k/s) à 615/min et presque aucun à 535/min ;
    (b) hors épisode, ≈ 265 blocs par requête (220 à 320) ; pendant, une montée au-delà de 450 (mesuré 560 à 593 au plus) ;
    (c) des évictions qui passent de ≈ 5 000 à ≥ 10 000 blocs/s (mesuré 13 000 à 14 500) ;
    (d) le hit de la carte qui s'effondre pendant l'épisode (part de la carte au plus bas < 0,5, sur les secondes d'au
        moins 20 k jetons repris ; mesuré 40 k sur 220 k).
    Rend chaque point vérifié ou non, sur les nombres mesurés et simulés côte à côte."""
    s, m = sim["phases"], mes["phases"]
    pts = {}
    pts["a_episodes"] = {"sim": len(sim["episodes"]), "mesure": len(mes["episodes"]),
                         "ok": (len(sim["episodes"]) > 0) == (len(mes["episodes"]) > 0)}
    h, e = s["hors"], s["episode"]
    pts["b_blocs_par_requete"] = {"sim_hors": h["blocs_par_requete_med"], "sim_episode_max": e["blocs_par_requete_max"],
                                  "mesure_hors": m["hors"]["blocs_par_requete_med"], "mesure_episode_max": m["episode"]["blocs_par_requete_max"],
                                  "ok": h["blocs_par_requete_med"] is not None and 220 <= h["blocs_par_requete_med"] <= 320
                                  and (not mes["episodes"] or (e["blocs_par_requete_max"] or 0) >= 450)}
    pts["c_evictions"] = {"sim_hors": h["evictions_med"], "sim_episode_max": e["evictions_max"],
                          "mesure_hors": m["hors"]["evictions_med"], "mesure_episode_max": m["episode"]["evictions_max"],
                          "ok": not mes["episodes"] or (e["evictions_max"] or 0) >= 10_000}
    pts["d_part_carte"] = {"sim_hors": h["part_carte_med"], "sim_episode_min": e["part_carte_min"],
                           "mesure_hors": m["hors"]["part_carte_med"], "mesure_episode_min": m["episode"]["part_carte_min"],
                           "ok": not mes["episodes"] or (e["part_carte_min"] is not None and e["part_carte_min"] < 0.5)}
    return {"ok": all(p["ok"] for p in pts.values()), "points": pts}


def simuler_essai(essai: str, instance: int, epingler: bool = False, fin_s: float | None = None, boucle: bool = True,
                  debit_gio_s: float = DEBIT_GIO_S, acceptation: float = ACCEPTATION, graine: int = 0, blocs: int = BLOCS_26B,
                  retention: int = 32, watermark: float = 0.0, sortie: str | None = None, pas: str = "heure",
                  facteurs_decales_s: float = 0.0, facteurs_melanges: int | None = None, facteurs_de: str | None = None) -> dict:
    """Un essai enregistré, une instance, avec ou sans épinglage : séries, épisodes, phases, réalisme face au mesuré."""
    preparer_vllm()
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from charge import crochets_vllm as cv
    import vllm.v1.core.kv_cache_manager as kvm
    import vllm.v1.core.sched.scheduler as sch
    cv.depatcher_jonction(kvm)
    cv.patcher_jonction(kvm, JONCTION, epingler=epingler, dossier=None, vus_min=2)
    cv.patcher_vidage(sch)
    meta, appels = lire_export(os.path.join(essai, "export.jsonl.gz"))
    appels = [a for a in appels if a["i"] == instance]
    ej = json.load(open(os.path.join(essai, "essai.json")))
    dossier_service = _local((ej.get("service") or {}).get("dossier", ""), essai)
    it = []
    for f in glob.glob(os.path.join(dossier_service, f"service-{instance}", "iterations-*.jsonl")):
        it += [json.loads(x) for x in open(f)]
    modele = ModelePas(it, t0=decalage_essai(meta) if pas == "heure" else None)
    # (relecture de Sol du 20/11) les contrôles du contrefactuel : facteurs d'un AUTRE essai (même heure de son essai),
    # décalés dans le temps, ou mélangés entre fenêtres (même distribution, heures indépendantes du trafic)
    if facteurs_de:
        e2 = os.path.abspath(os.path.expanduser(facteurs_de))
        m2, _ = lire_export(os.path.join(e2, "export.jsonl.gz"))
        ej2 = json.load(open(os.path.join(e2, "essai.json")))
        it2 = []
        for f in glob.glob(os.path.join(_local((ej2.get("service") or {}).get("dossier", ""), e2), f"service-{instance}", "iterations-*.jsonl")):
            it2 += [json.loads(x) for x in open(f)]
        modele.facteurs = ModelePas(it2, t0=decalage_essai(m2)).facteurs
    modele.transformer(decalage_s=facteurs_decales_s, melanger=facteurs_melanges)
    horizon = fin_s if fin_s is not None else float(ej.get("duree_totale_s") or max(a["envoi"] for a in appels) + 1)
    s = construire(blocs=blocs, retention=retention, watermark=watermark)
    sim = Simulation(s, Conversations(appels, boucle=boucle, horizon=horizon), modele, Ouvrier(debit_gio_s, debit_gio_s),
                     acceptation=acceptation, graine=graine, etiquette=f"{os.path.basename(essai)} i{instance}")
    b = sim.jouer(fin_s=horizon + 60)
    serie = sim.series()
    # les évictions par seconde, lissées comme le mesuré (≈ 6 s) pour la comparaison des maxima
    for i, x in enumerate(serie):
        fen = serie[max(0, i - 5):i + 1]
        x["evictions_6s"] = round(sum(y["evictions"] for y in fen) / len(fen))
        x["allocations_6s"] = round(sum(y["allocations"] for y in fen) / len(fen))
    eps = episodes(serie)
    ser_ev = [dict(x, evictions=x["allocations_6s"]) for x in serie]   # le compteur de vLLM : ré-allocations (≈ 1 %)
    j = s.kv_cache_manager.jonction().instantane() if hasattr(s.kv_cache_manager, "jonction") else None
    tenus = [a for a in sim.appels.values() if a.get("fin") is not None and a.get("premier") is not None]
    res = {"essai": essai, "instance": instance, "epingler": epingler, "pas": pas, "bilan": b, "jetons_affiches": jetons_affiches(s),
           "episodes": eps, "phases": resume_phases(ser_ev, eps), "jonction_crochet": j,
           "appels": {"n": len(tenus), "premier_token_p50_s": _q([a["premier"] - a["arrivee"] for a in tenus], 0.5),
                      "premier_token_p95_s": _q([a["premier"] - a["arrivee"] for a in tenus], 0.95),
                      "e2e_p95_s": _q([a["fin"] - a["arrivee"] for a in tenus], 0.95),
                      "premiers_tours_hit_jonction": _part([a for a in tenus if a["k"] == 0], lambda a: (a["local"] or 0) >= JONCTION),
                      "suivants_hit_moins_de_jonction": _part([a for a in tenus if a["k"] > 0], lambda a: (a["local"] or 0) < JONCTION)},
           "temps_en_chute_s": round(sum(e["duree_s"] for e in eps), 1)}
    if sortie:
        with open(sortie, "w") as f:
            json.dump({**res, "serie": serie}, f, ensure_ascii=False)
    return res


def _q(xs, p):
    xs = sorted(x for x in xs if x is not None)
    return round(xs[min(len(xs) - 1, int(p * len(xs)))], 3) if xs else None


def _part(xs, f):
    return round(sum(1 for x in xs if f(x)) / len(xs), 4) if xs else None


def mesure_essai(essai: str, instance: int) -> dict:
    m = mesures(essai, instance)
    serie = m["serie"]
    # les évictions et la file par raison (≈ 6 s) recopiées sur la série de 2 s la plus proche
    lent = m["lent"]
    for x in serie:
        if lent:
            y = min(lent, key=lambda y: abs(y["s"] - x["s"]))
            if abs(y["s"] - x["s"]) <= 6:
                x["evictions"] = y.get("evictions")
                x["attente_capacity"], x["attente_deferred"] = y.get("attente_capacity"), y.get("attente_deferred")
    eps = episodes(cumul=m["cumul_hote"])
    return {"essai": essai, "instance": instance, "episodes": eps, "phases": resume_phases(serie, eps),
            "temps_en_chute_s": round(sum(e["duree_s"] for e in eps), 1)}


def main_charge(argv) -> int:
    ap = argparse.ArgumentParser(prog="rejouer_cache_vllm.py charge",
                                 description="un essai enregistré rejoué sur le vrai ordonnanceur de vLLM 0.32 (26B)")
    ap.add_argument("essai", help="dossier d'un essai (atelier/essais/<nom>) dans une archive de séance")
    ap.add_argument("--instance", type=int, action="append", help="1, 2 (par défaut : toutes celles de l'export)")
    ap.add_argument("--epingler", action="store_true", help="avec le crochet d'épinglage de la jonction (charge/crochets_vllm.py)")
    ap.add_argument("--fin", type=float, help="arrêter à cette seconde de l'essai")
    ap.add_argument("--ouvert", action="store_true", help="arrivées enregistrées (boucle ouverte) au lieu de la boucle fermée")
    ap.add_argument("--debit", type=float, default=DEBIT_GIO_S, help="Gio/s de chaque flux de copie hôte ↔ carte")
    ap.add_argument("--acceptation", type=float, default=ACCEPTATION)
    ap.add_argument("--blocs", type=int, default=BLOCS_26B)
    ap.add_argument("--retention", type=int, default=32)
    ap.add_argument("--watermark", type=float, default=0.0)
    ap.add_argument("--graine", type=int, default=0)
    ap.add_argument("--pas", choices=("heure", "contenu"), default="heure",
                    help="durée des pas : par le contenu et le facteur mesuré de la même fenêtre de 2 s (heure), ou par le contenu seul")
    ap.add_argument("--facteurs-decales", type=float, default=0.0, help="décaler les facteurs mesurés de S secondes")
    ap.add_argument("--facteurs-melanges", type=int, help="permuter les facteurs entre fenêtres (graine)")
    ap.add_argument("--facteurs-de", help="prendre les facteurs d'un autre essai (calibration croisée)")
    ap.add_argument("--etiquette", default="", help="suffixe du fichier de sortie")
    ap.add_argument("--sortie", help="dossier où écrire <essai>-i<k>[-epingle].json (séries comprises)")
    a = ap.parse_args(argv)
    essai = os.path.abspath(os.path.expanduser(a.essai))
    if a.instance:
        insts = a.instance
    else:
        _, appels = lire_export(os.path.join(essai, "export.jsonl.gz"))
        insts = sorted({x["i"] for x in appels})
    out = []
    for i in insts:
        chemin = None
        if a.sortie:
            os.makedirs(a.sortie, exist_ok=True)
            chemin = os.path.join(a.sortie, f"{os.path.basename(essai)}-i{i}-{a.pas}{a.etiquette}{'-epingle' if a.epingler else ''}.json")
        r = simuler_essai(essai, i, epingler=a.epingler, fin_s=a.fin, boucle=not a.ouvert, debit_gio_s=a.debit,
                          acceptation=a.acceptation, graine=a.graine, blocs=a.blocs, retention=a.retention,
                          watermark=a.watermark, sortie=chemin, pas=a.pas, facteurs_decales_s=a.facteurs_decales,
                          facteurs_melanges=a.facteurs_melanges, facteurs_de=a.facteurs_de)
        m = mesure_essai(essai, i)
        r["mesure"] = m
        r["realisme"] = realisme(r, m)
        out.append(r)
        print(json.dumps({k: r[k] for k in ("instance", "epingler", "pas", "bilan", "jetons_affiches", "temps_en_chute_s",
                                            "episodes", "appels", "realisme")}
                         | {"mesure_episodes": m["episodes"], "mesure_temps_en_chute_s": m["temps_en_chute_s"]},
                         ensure_ascii=False), flush=True)
    return 0

# ---------------------------------------------------------------- le crochet contre le VRAI gestionnaire (sans GPU)
def verifier_jonction(blocs: int = 6000) -> dict:
    """Le crochet d'épinglage (charge/crochets_vllm.py) sur le vrai ordonnanceur et le vrai gestionnaire de vLLM 0.32 :
    (1) rien d'épinglé à l'allocation, seulement après le premier pas rendu (jetons confirmés) ; (2) 5 × 64 + 191 = 511
    blocs, une référence chacun ; (3) un flot de requêtes étrangères évince la jonction sans épinglage, pas avec ;
    (4) vidage après drainage : références rendues, `reset_prefix_cache` (carte et hôte) réussi, réservoir vide ;
    (5) réarmé à la chauffe suivante seulement, et réépinglé. Rend {« ok », points}."""
    preparer_vllm()
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from charge import crochets_vllm as cv
    import vllm.v1.core.kv_cache_manager as kvm
    from vllm.sampling_params import SamplingParams
    from vllm.v1.request import Request
    points = {}

    import vllm.v1.core.sched.scheduler as sch
    cv.patcher_vidage(sch)

    def moteur(epingler):
        cv.depatcher_jonction(kvm)
        cv.patcher_jonction(kvm, JONCTION, epingler=epingler, dossier=None, vus_min=2)
        s = construire(blocs=blocs)
        sim = Simulation(s, Conversations([]), ModelePas(), Ouvrier())
        return s, sim

    def ajouter(sim, rid, prompt, n_out=8):
        sp = SamplingParams(max_tokens=n_out, ignore_eos=True)
        sp.update_from_generation_config({}, eos_token_id=-1)
        sim.s.add_request(Request(rid, prompt, sp, None, arrival_time=sim.now, block_hasher=sim.hasher))
        sim.sorties[rid] = list(range(9_000_000, 9_000_000 + n_out))

    def pas(sim, n=1, observer=None):
        for _ in range(n):
            if not sim.s.has_requests():
                return
            so = sim.s.schedule()
            if observer:
                observer("schedule", so)
            info = sim._decrire(so)
            sim.o.lancer(so.kv_connector_metadata, sim.now)
            sim.now += 0.03
            sim.s.update_from_output(so, sim._sortie(so, info, sim.now))
            if observer:
                observer("rendu", so)

    def tourner(sim, max_pas=5000):
        k = 0
        while sim.s.has_requests() and k < max_pas:
            pas(sim)
            k += 1
        sim.now += 1.0
        pas(sim)                         # les dernières écritures vers l'hôte rendues
        return k

    commun = list(range(1, PREFIXE_COMMUN + 1))
    etranger = lambda k: list(range(5_000_000 + 10_000 * k, 5_000_000 + 10_000 * k + 6300))  # noqa: E731

    for epingler in (True, False):
        s, sim = moteur(epingler)
        km = s.kv_cache_manager
        j = km.jonction()
        vus = []
        ajouter(sim, "a", commun + list(range(20_000, 20_200)))
        ajouter(sim, "b", commun + list(range(30_000, 30_200)))
        pas(sim, 1, observer=lambda q, so: vus.append((q, j.etat)))
        etat_apres_allocation = j.etat
        tourner(sim)
        if epingler:
            points["1_pas_a_l_allocation"] = {"etat_apres_premier_schedule": etat_apres_allocation,
                                              "acquise_par": j.acquise_par, "ok": etat_apres_allocation == "arme"
                                              and j.etat == "epingle" and (j.acquise_par or {}).get("calcules", 0) - (j.acquise_par or {}).get("en_vol", 0) >= JONCTION}
            refs = [b.ref_cnt for b in j.blocs]
            points["2_blocs"] = {"n": len(j.blocs), "par_groupe": j.c["blocs_par_groupe"], "refs": sorted(set(refs)),
                                 "nuls": sum(b.is_null for b in j.blocs),
                                 "prefixe_attendu": j.prefixe_sha == cv.empreinte_jetons(commun[:JONCTION]),
                                 "ok": len(j.blocs) == 511 and set(refs) == {1} and not any(b.is_null for b in j.blocs)
                                 and j.prefixe_sha == cv.empreinte_jetons(commun[:JONCTION])}
        # le flot : des requêtes étrangères, assez pour faire tourner tout le réservoir plusieurs fois
        for k in range(60):
            ajouter(sim, f"x{k}", etranger(k))
            if k % 6 == 5:
                tourner(sim)
        tourner(sim)
        present, total = sim.jonction_presente()
        points[f"3_flot_{'epingle' if epingler else 'temoin'}"] = {"jonction_presente": f"{present}/{total}",
                                                                   "ok": (present == total) if epingler else (present < total)}
        # premier tour après le flot : hit de la carte
        ajouter(sim, "c", commun + list(range(40_000, 40_200)))
        tourner(sim)
        points[f"3_hit_apres_flot_{'epingle' if epingler else 'temoin'}"] = {"hits": j.c["hits_jonction"], "pertes": j.c["pertes_jonction"]}
        # le vidage, après drainage (comme charge/x30.py vider_cache : rien en cours, puis carte et hôte)
        sim.now += 1.0            # les dernières écritures vers l'hôte rendues (le moteur au repos), puis UN vidage
        pas(sim)
        libres_avant = s.kv_cache_manager.block_pool.get_num_free_blocks()
        ok_reset = s.reset_prefix_cache(reset_connector=True)
        bp = s.kv_cache_manager.block_pool
        if epingler:
            points["4_vidage"] = {"reset": ok_reset, "libres_avant": libres_avant, "libres_apres": bp.get_num_free_blocks(),
                                  "total": bp.num_gpu_blocks, "etat": j.etat, "liberations": j.c["liberations"],
                                  "ok": ok_reset and bp.get_num_free_blocks() == bp.num_gpu_blocks - 1 and j.etat == "vide"
                                  and j.c["liberations"] == 1 and not j.blocs}
            # la chauffe suivante : réarmé à la première admission, réidentifié, réépinglé après confirmation
            ajouter(sim, "d", commun + list(range(50_000, 50_200)))
            pas(sim, 1)
            etat_chauffe = j.etat
            ajouter(sim, "e", commun + list(range(60_000, 60_200)))
            tourner(sim)
            points["5_rearmement"] = {"etat_premiere_admission": etat_chauffe, "etat_final": j.etat,
                                      "rearmements": j.c["rearmements"], "acquisitions": j.c["acquisitions"],
                                      "ok": etat_chauffe == "arme" and j.etat == "epingle" and j.c["acquisitions"] == 2}
            # (relecture de Sol du 20/11, point 2) un vidage refusé (une requête tient encore des blocs) : références
            # rendues, panne définitive ; même un vidage réussi ensuite ne réarme pas, rien n'est plus épinglé
            ajouter(sim, "f", commun + list(range(70_000, 70_200)), n_out=50)
            pas(sim, 3)
            ok_refuse = s.reset_prefix_cache(reset_connector=True)
            etat_refus, tenus_refus = j.etat, len(j.blocs)
            tourner(sim)
            sim.now += 1.0
            pas(sim)
            ok_apres = s.reset_prefix_cache(reset_connector=True)
            for r_ in ("g", "h"):
                ajouter(sim, r_, commun + list(range(80_000 + ord(r_), 80_200 + ord(r_))))
            tourner(sim)
            points["6_vidage_refuse"] = {"reset_refuse": ok_refuse, "etat": etat_refus, "blocs_tenus": tenus_refus,
                                         "reset_suivant": ok_apres, "etat_final": j.etat, "acquisitions": j.c["acquisitions"],
                                         "ok": not ok_refuse and etat_refus == "panne_vidage" and tenus_refus == 0 and ok_apres
                                         and j.etat == "panne_vidage" and j.c["acquisitions"] == 2}
        else:
            points["4_vidage_temoin"] = {"reset": ok_reset, "ok": ok_reset}
    cv.depatcher_jonction(kvm)
    cv.depatcher_vidage(sch)
    return {"ok": all(p.get("ok", True) for p in points.values()), "points": points}


def main_verifier_jonction(argv) -> int:
    r = verifier_jonction()
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
    return 0 if r["ok"] else 1


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["charge"]:
        return main_charge(argv[1:])
    if argv[:1] == ["verifier-jonction"]:
        return main_verifier_jonction(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fichier", default=ENREGISTREMENT)
    ap.add_argument("--retention", default="0", help="0 (défaut de vLLM), un multiple de 32, ou none (dense)")
    ap.add_argument("--eagle", action="store_true", help="comme avec le MTP : le dernier bloc d'un hit est lâché")
    ap.add_argument("--verifier", action="store_true")
    a = ap.parse_args(argv)
    appels = [json.loads(x) for x in open(a.fichier)][1:]
    appels.sort(key=lambda l: (l["conv"], l["appel"]))  # sans éviction, l'ordre entre conversations est indifférent
    if not a.verifier:
        print(json.dumps(bilan(rejouer(appels, None if a.retention == "none" else int(a.retention), a.eagle))))
        return 0
    r0, r32 = rejouer(appels, 0, a.eagle), rejouer(appels, 32, a.eagle)
    b0, b32 = bilan(r0), bilan(r32)
    erreurs = []
    if not a.eagle and b0["egaux_au_mesure"] != b0["appels_suivants"]:
        erreurs.append(f"rétention 0 : {b0['egaux_au_mesure']}/{b0['appels_suivants']} appels suivants égaux au mesuré")
    moins = sum(d32 < d0 for (_, d0, _, _), (_, d32, _, _) in zip(r0, r32))
    if moins:
        erreurs.append(f"rétention 32 : {moins} appels servis par moins de cache qu'à 0")
    print(json.dumps({"eagle": a.eagle, "retention_0": b0, "retention_32": b32,
                      "gain_tokens_par_appel_suivant": round(b0["prerempli_par_appel_suivant"] - b32["prerempli_par_appel_suivant"], 1),
                      "erreurs": erreurs}, ensure_ascii=False, indent=1))
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
