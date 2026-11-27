"""Crochets d'observation chargés dans les processus de vLLM (séance de clôture ; analyse v9 du 17/11, § 8, points 2 et 6).

Chargé par un `sitecustomize.py` (pod/cloture-26b.sh le pose dans $W/crochets, mis en tête de PYTHONPATH des seules
instances de vLLM) quand CHARGE_CROCHETS=<dossier> est défini ; sans cette variable, rien n'est fait. Tout est
protégé : une erreur ici n'arrête jamais vLLM, elle est écrite une fois dans <dossier>/crochets-<pid>.err.

1. **La durée de chaque pas** (`--enable-logging-iteration-details`, vLLM 0.32, `vllm/v1/metrics/loggers.py`,
   `_log_iteration_details`) : vLLM écrit une ligne « Iteration(n): … iteration elapsed time: x ms » par pas, dans le
   frontal, horodatée à la seconde. Un filtre posé sur le logger `vllm.v1.metrics.loggers` prend ces enregistrements
   (leurs arguments, pas le texte), les écrit en JSON dans <dossier>/iterations-<pid>.jsonl avec l'heure murale à la
   microseconde (`record.created`, horloge commune aux deux instances) et les retire de vllm.log (≈ 50 lignes par
   seconde et par instance). Le reste du journal de vLLM est intact.
2. **Le détail de chaque requête** : vLLM 0.32 garde par requête (`RequestStateStats`) l'arrivée (heure murale, après
   le gabarit et le découpage en tokens : `input_processor.py`), l'entrée en file, la planification, le premier et le
   dernier token (horloge monotone du cœur moteur, la même pour tous les processus de la machine sous Linux). Il ne
   les sort que par OpenTelemetry (`do_tracing`, appelé à la fin de chaque requête si `tracing_enabled`). Le crochet
   active ce chemin et remplace `do_tracing` par l'écriture d'une ligne JSON dans <dossier>/traces-<pid>.jsonl
   (avec l'écart monotone → mur du frontal) ; si un collecteur OpenTelemetry était configuré, l'original est appelé aussi.

CHARGE_CROCHETS_ACTIF=<fichier> : les lignes ne sont écrites que tant que ce fichier existe (relu une fois par seconde) :
le palier sans profilage se joue sans elles, pour mesurer leur coût avec le reste de la collecte.

3. **La jonction du préfixe commun** (20/11, `banc/cache-kv-prefixe-vllm-20-11.md` § 5.1, spécification de Sol dans
   `banc/relecture-cache-kv-sol-20-11.md` point 5 et 6), sur `vllm.v1.core.kv_cache_manager.KVCacheManager` (cœur moteur) :
   - `AGENT_JONCTION=<L>` : compteurs seuls (le témoin) ; `AGENT_EPINGLER_PREFIXE=<L>` : compteurs et épinglage. Sans l'une
     ni l'autre, rien n'est posé. L est la longueur de la jonction en jetons (6 112 pour le 26B : 191 blocs de 32).
   - Identification exacte : le hachage (granularité `hash_block_size`, chaîné, donc contexte LoRA et sel compris) du bloc
     qui finit à L, vu dans `AGENT_JONCTION_VUS` (2 par défaut) requêtes distinctes sans adaptateur. Les blocs de chaque
     groupe sont relus dans l'index du réservoir par ce hachage ramené au bloc du groupe (`resolve_block_hashes`) :
     groupe plein, blocs 0 à L/32 − 1 ; groupe glissant, les `_contiguous_blocks_for_hit` blocs qui finissent à L.
   - Acquisition effective seulement : la requête porteuse a ses L premiers jetons **confirmés** (calculés et rendus par
     un pas : `num_computed_tokens − num_in_flight_tokens ≥ L`), elle tourne (pas en attente de l'hôte), et les 511 blocs
     sont dans l'index (aucun bloc nul, aucun manquant), sinon on réessaie plus tard. Une référence par bloc, une seule
     fois ; relue après coup (compteur ≥ 1, hachage inchangé), sinon tout est rendu.
   - Vidage (relecture de Sol du 20/11, point 2) : `KVCacheManager.reset_prefix_cache` enveloppé, les références rendues
     (le même nombre, une fois) AVANT l'original, aucune acquisition pendant (« vidage ») ; son issue lue : échec ⇒
     « panne_vidage », définitive (plus aucune acquisition ni reprise) ; réussite ⇒ « vide_carte ». Puis
     `Scheduler.reset_prefix_cache` enveloppé (même module chargé par le sitecustomize) : « vide » seulement si la carte
     ET l'hôte (`reset_connector`, soit `?reset_external=true`) ont réussi, sinon « panne_vidage ». Le réarmement n'a lieu
     qu'à la première admission qui suit un état « vide » (la chauffe de l'essai suivant), identification refaite.
     Le drainage reste celui de `charge/x30.py vider_cache`, qui ne tente plus la remise à zéro après son expiration.
   - Restitution garantie (point 3) : après `touch`, toute sortie autre que l'épinglage (refus ou exception) rend les
     références prises, puis l'exception remonte jusqu'à l'enveloppe qui l'avale et la compte (« erreurs »).
   - Empreinte du préfixe (point 4) : `prefixe_sha`, sha256 des L premiers jetons de la requête qui l'a identifié, à
     comparer à celle du rejeu (`charge/jonction_essai.py`, chauffe connue avant chaque passage).
   - Compteurs (`jonction-<pid>.json`, réécrit au plus une fois par seconde, et une ligne par seconde dans
     `jonction-<pid>.jsonl`) : état, acquisitions, libérations, blocs épinglés par groupe, requêtes au préfixe, hits de
     jonction (hit de la carte ≥ L à l'admission), pertes, épisodes de perte (secondes où les pertes font au moins la
     moitié des requêtes au préfixe, ≥ 3 requêtes). Sous MPS, chaque moteur a son crochet et son fichier.
"""
from __future__ import annotations

import importlib.abc
import importlib.machinery
import json
import logging
import os
import sys
import time

CIBLE_TRACES = "vllm.v1.engine.output_processor"
LOGGER_ITERATIONS = "vllm.v1.metrics.loggers"


class _Etat:
    def __init__(self, dossier: str, drapeau: str | None):
        self.dossier, self.drapeau = dossier, drapeau
        self._actif, self._vu = True, 0.0
        self.fichiers: dict[str, int] = {}
        self.erreur_dite = False

    def actif(self) -> bool:
        if not self.drapeau:
            return True
        t = time.monotonic()
        if t - self._vu > 1.0:
            self._actif, self._vu = os.path.exists(self.drapeau), t
        return self._actif

    def ecrire(self, nom: str, d: dict) -> None:
        fd = self.fichiers.get(nom)
        if fd is None:
            fd = os.open(os.path.join(self.dossier, f"{nom}-{os.getpid()}.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
            self.fichiers[nom] = fd
        os.write(fd, (json.dumps(d, separators=(",", ":")) + "\n").encode())   # une ligne, une écriture

    def erreur(self, quoi: str, e: BaseException) -> None:
        if self.erreur_dite:
            return
        self.erreur_dite = True
        try:
            with open(os.path.join(self.dossier, f"crochets-{os.getpid()}.err"), "a") as f:
                f.write(f"{time.time():.3f} {quoi} : {e!r}\n")
        except OSError:
            pass


ETAT: _Etat | None = None


class FiltreIterations(logging.Filter):
    """Prend les « Iteration(…) » de vLLM 0.32 (arguments positionnels de `_log_iteration_details`) ; laisse passer le reste."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.msg if isinstance(record.msg, str) else ""
        if "Iteration(%d)" not in msg:
            return True
        try:
            a = record.args if isinstance(record.args, tuple) else ()
            if ETAT is not None and ETAT.actif() and len(a) >= 10:
                ETAT.ecrire("iterations", {"t": round(record.created, 6), "n": a[1], "ctx_req": a[2], "ctx_tok": a[3],
                                           "gen_req": a[4], "gen_tok": a[5], "ms": round(float(a[6]), 3),
                                           "factice": bool(a[7]), "kv_pc": round(float(a[9]), 2)})
        except Exception as e:  # noqa: BLE001
            if ETAT is not None:
                ETAT.erreur("itérations", e)
        return False   # hors de vllm.log : la ligne est dans iterations-<pid>.jsonl (ou omise hors profilage)


def tracer(self, engine_core_output, req_state, iteration_stats) -> None:
    """Remplace OutputProcessor.do_tracing : une ligne par requête finie."""
    try:
        if ETAT is not None and ETAT.actif():
            s = req_state.stats
            p = getattr(req_state, "prompt_token_ids", None)
            ETAT.ecrire("traces", {
                "id": str(getattr(req_state, "external_req_id", None) or getattr(req_state, "request_id", "")),
                "arrivee": round(s.arrival_time, 6), "file": round(s.queued_ts, 6), "planifiee": round(s.scheduled_ts, 6),
                "premier": round(s.first_token_ts, 6), "dernier": round(s.last_token_ts, 6),
                "fin_mur": round(getattr(iteration_stats, "iteration_timestamp", 0.0) or time.time(), 6),
                "mono_vers_mur": round(time.time() - time.monotonic(), 6),
                "prompt": len(p) if p is not None else None, "generes": s.num_generation_tokens,
                "preemptions": s.num_preemptions})
    except Exception as e:  # noqa: BLE001
        if ETAT is not None:
            ETAT.erreur("traces", e)
    orig = getattr(type(self), "_do_tracing_otel", None)
    if orig is not None and getattr(self, "_tracing_otel", False):
        orig(self, engine_core_output, req_state, iteration_stats)


def patcher_traces(module) -> None:
    cls = getattr(module, "OutputProcessor", None)
    if cls is None or getattr(cls, "_crochet_traces", False):
        return
    init = cls.__init__

    def __init__(self, *a, **k):
        init(self, *a, **k)
        self._tracing_otel = bool(getattr(self, "tracing_enabled", False))
        self.tracing_enabled = True

    cls._do_tracing_otel = cls.do_tracing
    cls.__init__ = __init__
    cls.do_tracing = tracer
    cls._crochet_traces = True


# --------------------------------------------------------------------- la jonction du préfixe commun (20/11, point 3)
CIBLE_KV = "vllm.v1.core.kv_cache_manager"
JONCTION_ECRITURE_S = 1.0
EPISODE_PART_PERTES = 0.5
EPISODE_MIN_REQUETES = 3


RESOLVE = None   # `resolve_block_hashes` de vLLM 0.32 (kv_cache_utils.py l. 2766), remplacé par les tests


def _hash_groupe(block_hashes, hash_block_size: int, block_size: int):
    """La vue des hachages d'une requête au bloc d'un groupe (vLLM 0.32 `kv_cache_utils.resolve_block_hashes`)."""
    if block_size == hash_block_size:
        return block_hashes
    f = RESOLVE
    if f is None:
        from vllm.v1.core.kv_cache_utils import resolve_block_hashes as f
    return f(block_hashes, hash_block_size, block_size)


def _blocs_fenetre(manager, use_eagle: bool) -> int:
    """Blocs contigus qu'exige un hit glissant (vLLM 0.32 `SlidingWindowManager._contiguous_blocks_for_hit`, l. 943-954)."""
    f = getattr(type(manager), "_contiguous_blocks_for_hit", None)
    if f is not None:
        return f(manager.sliding_window, manager.block_size, use_eagle)
    return -(-(manager.sliding_window - 1) // manager.block_size) + (1 if use_eagle else 0)


ETATS_SANS_COMPTE = ("vidage", "vide_carte", "panne_vidage")


def empreinte_jetons(ids) -> str:
    """L'empreinte d'une suite de jetons (la même que charge/x30.py empreinte_prefixe_rejeu) : sha256 du JSON compact."""
    import hashlib
    return hashlib.sha256(json.dumps([int(x) for x in ids], separators=(",", ":")).encode()).hexdigest()[:16]


class Jonction:
    """La jonction du préfixe commun d'UN gestionnaire de cache (un moteur) : identification, épinglage, compteurs.

    Ne touche qu'à des API du réservoir de vLLM 0.32 : `get_cached_block`, `touch` (une référence de plus), `free_blocks`
    (la référence rendue). Toute erreur est avalée et écrite une fois : vLLM n'est jamais arrêté par ce crochet."""

    def __init__(self, manager, longueur: int, epingler: bool, vus_min: int = 2, dossier: str | None = None,
                 horloge=time.time):
        self.m, self.L, self.epingler, self.vus_min = manager, int(longueur), bool(epingler), max(1, int(vus_min))
        self.dossier, self.horloge = dossier, horloge
        self.etat = "arme" if self.epingler else "compte"
        self.raison_panne: str | None = None
        self.hachage = None          # le hachage du bloc (de hash_block_size) qui finit à L : l'identité exacte du préfixe
        self.candidats: dict = {}    # hachage -> requêtes distinctes vues
        self.blocs: list = []        # les blocs épinglés : une référence chacun
        self.acquise_par: dict | None = None
        self.prefixe_sha: str | None = None   # (point 4) l'empreinte des L premiers jetons : le préfixe bancaire attendu ?
        self.c = {"acquisitions": 0, "liberations": 0, "refus_acquisition": 0, "blocs_epingles": 0,
                  "blocs_par_groupe": {}, "requetes_prefixe": 0, "hits_jonction": 0, "pertes_jonction": 0,
                  "episodes_perte": 0, "secondes_en_perte": 0, "vidages": 0, "rearmements": 0,
                  "vidages_echoues": 0, "erreurs": 0, "restitutions_sur_exception": 0}
        self._seconde, self._sec_req, self._sec_pertes, self._en_episode = None, 0, 0, False
        self._ecrit = 0.0
        self.erreur_dite = False

    # -------------------------------------------------------------- géométrie
    def _hbs(self) -> int:
        return int(self.m.block_pool.hash_block_size)

    def _hachage_jonction(self, request):
        hbs = self._hbs()
        if self.L % hbs or len(request.block_hashes) < self.L // hbs:
            return None
        return request.block_hashes[self.L // hbs - 1]

    def _plan(self) -> list[tuple[int, int, int]]:
        """(groupe, premier bloc, dernier bloc + 1) à épingler, groupe par groupe."""
        coord = self.m.coordinator
        eagle = getattr(coord, "eagle_group_ids", None) or set()   # vLLM 0.32 : la chute EAGLE, groupe par groupe
        plan = []
        for g, man in enumerate(coord.single_type_managers):
            bs = man.block_size
            if self.L % bs:
                return []
            fin = self.L // bs
            if hasattr(man, "sliding_window"):
                debut = max(0, fin - _blocs_fenetre(man, g in eagle))
            else:
                debut = 0
            plan.append((g, debut, fin))
        return plan

    # -------------------------------------------------------------- admission : identification et compteurs
    def admission(self, request, num_hits: int) -> None:
        # (relecture de Sol du 20/11, point 2) réarmé SEULEMENT après un vidage complet réussi (carte puis hôte :
        # apres_vidage) ; après un échec, plus jamais (état « panne_vidage ») ; pendant un vidage, rien
        if self.etat == "vide":
            self.etat, self.c["rearmements"] = ("arme" if self.epingler else "compte"), self.c["rearmements"] + 1
        if self.etat in ETATS_SANS_COMPTE:
            return
        if getattr(request, "lora_request", None) is not None or request.num_tokens <= self.L:
            return
        h = self._hachage_jonction(request)
        if h is None:
            return
        if self.hachage is None:
            vus = self.candidats.setdefault(h, set())
            vus.add(request.request_id)
            if len(vus) < self.vus_min:
                return
            self.hachage, self.candidats = h, {}
            self.prefixe_sha = empreinte_jetons(list(getattr(request, "prompt_token_ids", None) or [])[:self.L])
            self.ecrire(force=True)
        if h != self.hachage:
            return
        self.c["requetes_prefixe"] += 1
        perdu = num_hits < self.L
        self.c["hits_jonction" if not perdu else "pertes_jonction"] += 1
        self._compter_seconde(perdu)
        self.ecrire()

    def _compter_seconde(self, perdu: bool) -> None:
        s = int(self.horloge())
        if s != self._seconde:
            self._clore_seconde()
            self._seconde, self._sec_req, self._sec_pertes = s, 0, 0
        self._sec_req += 1
        self._sec_pertes += int(perdu)

    def _clore_seconde(self) -> None:
        if self._seconde is None:
            return
        en_perte = self._sec_req >= EPISODE_MIN_REQUETES and self._sec_pertes >= EPISODE_PART_PERTES * self._sec_req
        if en_perte:
            self.c["secondes_en_perte"] += 1
            if not self._en_episode:
                self.c["episodes_perte"] += 1
        self._en_episode = en_perte
        self.ecrire()

    # -------------------------------------------------------------- acquisition effective
    def apres_allocation(self, request) -> None:
        if self.etat != "arme" or self.hachage is None or getattr(request, "lora_request", None) is not None:
            return
        confirmes = request.num_computed_tokens - int(getattr(request, "num_in_flight_tokens", 0) or 0)
        if confirmes < self.L or str(getattr(request.status, "name", request.status)) != "RUNNING":
            return
        if self._hachage_jonction(request) != self.hachage:
            return
        self.acquerir(request)

    def acquerir(self, request) -> bool:
        bp, hbs = self.m.block_pool, self._hbs()
        plan = self._plan()
        blocs, par_groupe = [], {}
        if not plan:
            self.c["refus_acquisition"] += 1
            return False
        for g, debut, fin in plan:
            vue = _hash_groupe(request.block_hashes, hbs, self.m.coordinator.single_type_managers[g].block_size)
            for j in range(debut, fin):
                trouves = bp.get_cached_block(vue[j], [g])
                if not trouves or trouves[0].is_null:
                    self.c["refus_acquisition"] += 1
                    return False
                blocs.append((trouves[0], vue[j], g))
            par_groupe[str(g)] = fin - debut
        tenus = [b for b, _, _ in blocs]
        bp.touch(tenus)
        # (relecture de Sol du 20/11, point 3) à partir d'ici, toute sortie qui n'est pas l'épinglage rend les références
        # prises, exception comprise (puis l'exception remonte, avalée et écrite par l'enveloppe)
        garde = True
        try:
            def relu(b, h, g):          # relu après coup : le même bloc sous le même hachage, tenu
                x = bp.get_cached_block(h, [g])
                return b.ref_cnt >= 1 and bool(x) and x[0] is b
            if not all(relu(*x) for x in blocs):
                self.c["refus_acquisition"] += 1
                return False
            garde = False
        finally:
            if garde:
                try:
                    bp.free_blocks(tenus)
                except Exception as e:  # noqa: BLE001
                    self.erreur("restitution", e)
                if sys.exc_info()[0] is not None:
                    self.c["restitutions_sur_exception"] += 1
        self.blocs = tenus
        self.acquise_par = {"requete": request.request_id, "calcules": request.num_computed_tokens,
                            "en_vol": int(getattr(request, "num_in_flight_tokens", 0) or 0), "t": round(self.horloge(), 3)}
        self.etat = "epingle"
        self.c["acquisitions"] += 1
        self.c["blocs_epingles"] = len(self.blocs)
        self.c["blocs_par_groupe"] = par_groupe
        self.ecrire(force=True)
        return True

    def liberer(self) -> int:
        n = len(self.blocs)
        if n:
            self.m.block_pool.free_blocks(self.blocs)
            self.c["liberations"] += 1
        self.blocs = []
        self.c["blocs_epingles"] = 0
        return n

    def avant_vidage(self) -> None:
        """Avant `KVCacheManager.reset_prefix_cache` : les références rendues (sinon le vidage échoue : « some blocks are
        not freed yet »), aucune acquisition tant que l'issue n'est pas connue (état « vidage »)."""
        self.liberer()
        if self.etat != "panne_vidage":
            self.etat = "vidage"
        self.c["vidages"] += 1
        self.ecrire(force=True)

    def apres_vidage_carte(self, ok: bool) -> None:
        """L'issue du vidage de la carte : échec ⇒ panne définitive (aucune reprise) ; réussite ⇒ « vide_carte », en
        attente de l'issue du cache de l'hôte (apres_vidage)."""
        if self.etat == "panne_vidage":
            return
        if not ok:
            self._panne("vidage de la carte refusé")
        else:
            self.hachage, self.candidats, self.prefixe_sha = None, {}, None
            self.etat = "vide_carte"
        self.ecrire(force=True)

    def apres_vidage(self, ok: bool, hote: bool) -> None:
        """L'issue complète (`Scheduler.reset_prefix_cache`) : réarmable à la chauffe suivante (« vide ») seulement si la
        carte ET l'hôte ont été vidés avec succès ; sinon panne définitive."""
        if self.etat == "panne_vidage":
            return
        if ok and hote and self.etat == "vide_carte":
            self.etat = "vide"
        elif not ok:
            self._panne("vidage refusé (carte ou hôte)")
        else:
            self._panne("vidage sans le cache de l'hôte (reset_external absent)" if not hote else f"vidage incohérent ({self.etat})")
        self.ecrire(force=True)

    def _panne(self, raison: str) -> None:
        self.liberer()
        self.etat, self.raison_panne = "panne_vidage", raison
        self.c["vidages_echoues"] += 1

    # -------------------------------------------------------------- compteurs exposés
    def instantane(self) -> dict:
        return {"t": round(self.horloge(), 3), "pid": os.getpid(), "longueur": self.L, "epingler": self.epingler,
                "etat": self.etat, "prefixe_identifie": self.hachage is not None, "prefixe_sha": self.prefixe_sha,
                "raison_panne": self.raison_panne, "derniere_erreur": getattr(self, "derniere_erreur", None),
                "acquise_par": self.acquise_par, **self.c}

    def ecrire(self, force: bool = False) -> None:
        if not self.dossier:
            return
        t = time.monotonic()
        if not force and t - self._ecrit < JONCTION_ECRITURE_S:
            return
        self._ecrit = t
        try:
            d = self.instantane()
            base = os.path.join(self.dossier, f"jonction-{os.getpid()}")
            with open(base + ".json.tmp", "w") as f:
                json.dump(d, f)
            os.replace(base + ".json.tmp", base + ".json")
            fd = os.open(base + ".jsonl", os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
            try:
                os.write(fd, (json.dumps(d, separators=(",", ":")) + "\n").encode())
            finally:
                os.close(fd)
        except Exception as e:  # noqa: BLE001
            self.erreur("écriture", e)

    def erreur(self, quoi: str, e: BaseException) -> None:
        self.c["erreurs"] = self.c.get("erreurs", 0) + 1
        self.derniere_erreur = f"{quoi} : {e!r}"[:300]
        if self.erreur_dite or not self.dossier:
            return
        self.erreur_dite = True
        try:
            with open(os.path.join(self.dossier, f"jonction-{os.getpid()}.err"), "a") as f:
                f.write(f"{time.time():.3f} {quoi} : {e!r}\n")
        except OSError:
            pass


def reglage_jonction(env=None) -> tuple[int, bool] | None:
    """(longueur, épingler) depuis l'environnement, ou None (rien à poser)."""
    env = os.environ if env is None else env
    for nom, epingler in (("AGENT_EPINGLER_PREFIXE", True), ("AGENT_JONCTION", False)):
        v = (env.get(nom) or "").strip()
        if v:
            n = int(v)
            if n <= 0:
                raise ValueError(f"{nom}={v} : une longueur positive est attendue")
            return n, epingler
    return None


def patcher_jonction(module, longueur: int, epingler: bool, dossier: str | None = None, vus_min: int | None = None,
                     horloge=time.time) -> None:
    """Enveloppe `KVCacheManager` (record_prefix_cache_stats, allocate_slots, reset_prefix_cache) ; l'état de chaque
    gestionnaire vit sur lui-même (`_jonction`), créé au premier appel : un moteur, un état."""
    cls = getattr(module, "KVCacheManager", None)
    if cls is None or getattr(cls, "_crochet_jonction", False):
        return
    vus = vus_min if vus_min is not None else int(os.environ.get("AGENT_JONCTION_VUS", "2") or 2)
    rec, alloc, reset = cls.record_prefix_cache_stats, cls.allocate_slots, cls.reset_prefix_cache

    def etat(self) -> Jonction:
        j = self.__dict__.get("_jonction")
        if j is None:
            j = self.__dict__["_jonction"] = Jonction(self, longueur, epingler, vus, dossier, horloge)
        return j

    def record_prefix_cache_stats(self, request, num_hits):
        try:
            etat(self).admission(request, num_hits)
        except Exception as e:  # noqa: BLE001
            etat(self).erreur("admission", e)
        return rec(self, request, num_hits)

    def allocate_slots(self, request, *a, **k):
        out = alloc(self, request, *a, **k)
        if out is not None:
            try:
                etat(self).apres_allocation(request)
            except Exception as e:  # noqa: BLE001
                etat(self).erreur("acquisition", e)
        return out

    def reset_prefix_cache(self, *a, **k):
        try:
            etat(self).avant_vidage()
        except Exception as e:  # noqa: BLE001
            etat(self).erreur("vidage", e)
        ok = reset(self, *a, **k)
        try:
            etat(self).apres_vidage_carte(bool(ok))
        except Exception as e:  # noqa: BLE001
            etat(self).erreur("vidage", e)
        return ok

    cls._jonction_originaux = (rec, alloc, reset)
    cls.record_prefix_cache_stats = record_prefix_cache_stats
    cls.allocate_slots = allocate_slots
    cls.reset_prefix_cache = reset_prefix_cache
    cls.jonction = etat
    cls._crochet_jonction = True


CIBLE_SCHED = "vllm.v1.core.sched.scheduler"


def patcher_vidage(module) -> None:
    """Enveloppe `Scheduler.reset_prefix_cache(reset_running_requests, reset_connector)` (vLLM 0.32, scheduler.py
    l. 2840-2883) : son issue (carte puis hôte) est rendue à la jonction de son gestionnaire."""
    cls = getattr(module, "Scheduler", None)
    if cls is None or getattr(cls, "_crochet_vidage", False):
        return
    orig = cls.reset_prefix_cache

    def reset_prefix_cache(self, reset_running_requests: bool = False, reset_connector: bool = False):
        ok = orig(self, reset_running_requests, reset_connector)
        km = getattr(self, "kv_cache_manager", None)
        if km is not None and hasattr(km, "jonction"):
            try:
                km.jonction().apres_vidage(bool(ok), bool(reset_connector) or getattr(self, "connector", None) is None)
            except Exception as e:  # noqa: BLE001
                km.jonction().erreur("issue du vidage", e)
        return ok

    cls._vidage_original = orig
    cls.reset_prefix_cache = reset_prefix_cache
    cls._crochet_vidage = True


def depatcher_vidage(module) -> None:
    cls = getattr(module, "Scheduler", None)
    if cls is None or not getattr(cls, "_crochet_vidage", False):
        return
    cls.reset_prefix_cache = cls._vidage_original
    del cls._vidage_original
    cls._crochet_vidage = False


def depatcher_jonction(module) -> None:
    """Remet `KVCacheManager` d'origine (tests et simulateur)."""
    cls = getattr(module, "KVCacheManager", None)
    if cls is None or not getattr(cls, "_crochet_jonction", False):
        return
    cls.record_prefix_cache_stats, cls.allocate_slots, cls.reset_prefix_cache = cls._jonction_originaux
    del cls._jonction_originaux, cls.jonction
    cls._crochet_jonction = False


def _patcher_kv(module) -> None:
    r = reglage_jonction()
    if r is not None:
        patcher_jonction(module, r[0], r[1], dossier=os.environ.get("CHARGE_CROCHETS") or None)


def _patcher_sched(module) -> None:
    if reglage_jonction() is not None:
        patcher_vidage(module)


def _patch_de(nom: str):
    """Le patch d'un module cible (lu à l'appel : les tests changent CIBLE_TRACES)."""
    return {CIBLE_TRACES: patcher_traces, CIBLE_KV: _patcher_kv, CIBLE_SCHED: _patcher_sched}[nom]


class _Apres(importlib.abc.MetaPathFinder):
    """Pose le patch d'un module cible (_patch_de) juste après son exécution (sans l'importer nous-mêmes)."""

    def __init__(self, cibles=None):
        self.cibles = set(cibles if cibles is not None else ())

    def find_spec(self, fullname, path, target=None):
        if fullname not in self.cibles:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or spec.loader is None or not hasattr(spec.loader, "exec_module"):
            return spec
        executer = spec.loader.exec_module
        patch = _patch_de(fullname)

        def exec_module(module):
            executer(module)
            try:
                patch(module)
            except Exception as e:  # noqa: BLE001
                if ETAT is not None:
                    ETAT.erreur(f"patch de {fullname}", e)
        spec.loader.exec_module = exec_module
        return spec


def _poser_apres(cible: str) -> None:
    if cible in sys.modules:
        _patch_de(cible)(sys.modules[cible])
        return
    for f in sys.meta_path:
        if isinstance(f, _Apres):
            f.cibles.add(cible)
            return
    sys.meta_path.insert(0, _Apres({cible}))


def installer(dossier: str | None = None, drapeau: str | None = None) -> bool:
    global ETAT
    dossier = dossier or os.environ.get("CHARGE_CROCHETS")
    try:
        if reglage_jonction() is not None:       # (20/11) la jonction, même sans dossier de crochets
            _poser_apres(CIBLE_KV)
            _poser_apres(CIBLE_SCHED)
    except Exception as e:  # noqa: BLE001
        if ETAT is not None:
            ETAT.erreur("installation de la jonction", e)
    if not dossier:
        return False
    try:
        os.makedirs(dossier, exist_ok=True)
        ETAT = _Etat(dossier, drapeau if drapeau is not None else os.environ.get("CHARGE_CROCHETS_ACTIF"))
        lg = logging.getLogger(LOGGER_ITERATIONS)
        if not any(isinstance(f, FiltreIterations) for f in lg.filters):
            lg.addFilter(FiltreIterations())
        _poser_apres(CIBLE_TRACES)
        return True
    except Exception as e:  # noqa: BLE001
        if ETAT is not None:
            ETAT.erreur("installation", e)
        return False


SITECUSTOMIZE = '''# posé par pod/cloture-26b.sh (charge/crochets_vllm.py) ; sans CHARGE_CROCHETS ni jonction, ne fait rien
import os
if os.environ.get("CHARGE_CROCHETS") or os.environ.get("AGENT_EPINGLER_PREFIXE") or os.environ.get("AGENT_JONCTION"):
    try:
        import crochets_vllm
        crochets_vllm.installer()
    except Exception:
        pass
# le sitecustomize de l'image (s'il y en a un) reste exécuté
try:
    import sys
    _ici = os.path.dirname(os.path.abspath(__file__))
    for _p in sys.path:
        _f = os.path.join(_p or ".", "sitecustomize.py")
        if os.path.abspath(_p or ".") != _ici and os.path.exists(_f):
            exec(compile(open(_f).read(), _f, "exec"), {"__name__": "sitecustomize_image", "__file__": _f})
            break
except Exception:
    pass
'''


def poser(dossier: str) -> None:
    """Écrit <dossier>/sitecustomize.py et <dossier>/crochets_vllm.py (une copie de ce fichier)."""
    os.makedirs(dossier, exist_ok=True)
    with open(os.path.join(dossier, "sitecustomize.py"), "w") as f:
        f.write(SITECUSTOMIZE)
    with open(__file__) as src, open(os.path.join(dossier, "crochets_vllm.py"), "w") as f:
        f.write(src.read())


if __name__ == "__main__":
    poser(sys.argv[1])
    print(f"crochets posés dans {sys.argv[1]}")
