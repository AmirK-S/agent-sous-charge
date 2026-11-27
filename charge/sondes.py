"""Les relevés de la séance, chaque seconde, horodatés par le générateur lui-même (protocole v5 §12.3, §13).

- `vllm`  : métriques Prometheus du serveur (requêtes en cours et en attente, occupation du cache KV,
            préemptions, cache de préfixe, tokens). Elles servent au régime stable, à la chauffe, et au
            contrôle croisé ; jamais à la mesure des délais (B3).
- `vol`   : côté client, appels au modèle en vol, tours et conversations ouverts, âge de la plus vieille requête
            sans premier token ; et l'**excès** = (en cours + en attente dans vLLM) − appels en vol. Un excès qui
            dure est une génération orpheline : un défaut du système (§4).
- `carte` : nvidia-smi (et dcgmi s'il est là : part du temps où la mémoire et les cœurs de calcul travaillent) ;
            puissance, température, fréquences, raisons de bridage. Sur le Mac : relevé simulé, marqué comme tel.
- `cpu`   : CPU de chaque processus (générateur, serveur du modèle, serveur MCP) et retard de la boucle
            d'événements du générateur.
- `processus` (avec CHARGE_DETAIL_PROCESSUS=1) : le détail des processus de vLLM, découverts par l'arbre de chaque instance donnée (`modele`,
            `modele_2`…) : chaque frontal d'API (APIServer), chaque cœur moteur (EngineCore), le routeur, avec leur CPU
            (% d'un cœur), leur nombre de fils, de fils actifs et le CPU du fil le plus chargé (un cœur moteur est une
            boucle Python sur un fil : à 100 % sur ce fil, c'est lui qui limite) ; et le coût du relevé lui-même.
            La même classe (`ArbreProcessus`) sert la collecte continue de la séance (charge/collecte.py).
"""
from __future__ import annotations

import asyncio
import collections
import os
import re
import shutil
import time

import httpx

from charge.journal import Journal
from charge.modele import Suivi

_LIGNE = re.compile(r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{[^}]*\})?\s+([-+0-9.eEinfNa]+)")
NOMS_VLLM = {
    # (atelier SGLang, 19/11) les noms de SGLang en second (observability/metrics_collector.py de la v0.5.23) : la même
    # sonde lit l'un ou l'autre moteur ; « kv » de SGLang est sa part de jetons occupés (sglang:token_usage, de 0 à 1)
    "running": ("vllm:num_requests_running", "sglang:num_running_reqs"),
    "waiting": ("vllm:num_requests_waiting", "sglang:num_queue_reqs"),
    "kv": ("vllm:kv_cache_usage_perc", "vllm:gpu_cache_usage_perc", "sglang:token_usage"),
    "preemptions": ("vllm:num_preemptions_total", "vllm:num_preemptions", "sglang:num_retracted_requests_total"),
    "prefix_requetes": ("vllm:prefix_cache_queries_total", "vllm:gpu_prefix_cache_queries_total"),
    "prefix_trouves": ("vllm:prefix_cache_hits_total", "vllm:gpu_prefix_cache_hits_total"),
    "tokens_entree": ("vllm:prompt_tokens_total", "sglang:prompt_tokens_total"),
    "tokens_generes": ("vllm:generation_tokens_total", "sglang:generation_tokens_total"),
    "succes": ("vllm:request_success_total",),
}


def lire_prometheus(texte: str) -> dict[str, float]:
    """Somme des séries de même nom (toutes étiquettes confondues), hors seaux d'histogrammes."""
    valeurs: dict[str, float] = {}
    for ligne in texte.splitlines():
        if not ligne or ligne[0] == "#":
            continue
        m = _LIGNE.match(ligne)
        if not m or m.group(1).endswith("_bucket"):
            continue
        try:
            v = float(m.group(3))
        except ValueError:
            continue
        valeurs[m.group(1)] = valeurs.get(m.group(1), 0.0) + v
    return valeurs


def extraire_vllm(valeurs: dict[str, float]) -> dict[str, float | None]:
    sortie = {}
    for cle, noms in NOMS_VLLM.items():
        sortie[cle] = next((valeurs[n] for n in noms if n in valeurs), None)
    return sortie


class Etat:
    """Derniers relevés, lus par le moteur (chauffe) et par la sonde des orphelines."""

    def __init__(self) -> None:
        self.vllm: dict = {}
        self.historique: list[tuple[float, int, float | None]] = []  # (t, conversations ouvertes, kv)
        self.arret = asyncio.Event()


async def _cadence(periode: float, arret: asyncio.Event):
    prochain = time.monotonic()
    while not arret.is_set():
        prochain += periode
        yield
        attente = prochain - time.monotonic()
        if attente > 0:
            try:
                await asyncio.wait_for(arret.wait(), attente)
            except asyncio.TimeoutError:
                pass
        else:
            prochain = time.monotonic()


async def sonde_vllm(url_metrics: str, journal: Journal, maintenant, suivi: Suivi, etat: Etat, periode: float = 1.0):
    async with httpx.AsyncClient(timeout=5) as http:
        consecutifs = 0
        async for _ in _cadence(periode, etat.arret):
            t = maintenant()
            try:
                r = await http.get(url_metrics)
                v = extraire_vllm(lire_prometheus(r.text))
            except Exception as e:  # noqa: BLE001
                journal.ecrire("sonde", src="vllm", t=round(t, 3), erreur=repr(e)[:200])
                continue
            t_lu = maintenant()
            en_vol = len(suivi.en_vol)
            sans_premier = [debut for debut, premier in suivi.en_vol.values() if premier is None]
            serveur = (v["running"] or 0) + (v["waiting"] or 0)
            exces = serveur - en_vol
            consecutifs = consecutifs + 1 if exces > 0 else 0
            etat.vllm = v
            etat.historique.append((t_lu, suivi.conversations_ouvertes, v["kv"]))
            journal.ecrire("sonde", src="vllm", t=round(t, 3), duree_lecture=round(t_lu - t, 4), **v)
            journal.ecrire("sonde", src="vol", t=round(t_lu, 3), en_vol=en_vol, serveur=serveur, exces=exces,
                           exces_consecutifs=consecutifs, tours_ouverts=suivi.tours_ouverts,
                           conversations_ouvertes=suivi.conversations_ouvertes,
                           age_plus_vieille_attente=round(t_lu - min(sans_premier), 3) if sans_premier else 0.0)


# ------------------------------------------------------------------------------------------------ carte
CHAMPS_SMI = ("utilization.gpu,utilization.memory,power.draw,power.limit,temperature.gpu,clocks.sm,clocks.mem,"
              "memory.used,clocks_event_reasons.active")


async def sonde_carte(journal: Journal, maintenant, etat: Etat, mode: str = "auto", periode_ms: int = 1000):
    """Lit nvidia-smi en continu (-lms) ; chaque ligne est horodatée à sa réception par le générateur."""
    if mode == "auto":
        mode = "nvidia-smi" if shutil.which("nvidia-smi") else "simulee"
    if mode == "simulee":
        async for _ in _cadence(periode_ms / 1000, etat.arret):
            n = etat.vllm.get("running") or 0
            journal.ecrire("sonde", src="carte", simulee=True, t=round(maintenant(), 3),
                           util_calcul=min(100, 10 + 6 * n), util_memoire=min(100, 8 + 5 * n),
                           puissance_w=round(90 + 18 * min(n, 32), 1), limite_w=700.0, temperature_c=40 + min(n, 30),
                           frequence_sm_mhz=1980, frequence_mem_mhz=2619, bridage="0x0")
        return
    taches = [asyncio.create_task(_smi(journal, maintenant, etat, periode_ms))]
    if shutil.which("dcgmi"):
        taches.append(asyncio.create_task(_dcgmi(journal, maintenant, etat, periode_ms)))
    await etat.arret.wait()
    for t in taches:
        t.cancel()
    await asyncio.gather(*taches, return_exceptions=True)


async def _smi(journal, maintenant, etat, periode_ms):
    p = await asyncio.create_subprocess_exec("nvidia-smi", f"--query-gpu={CHAMPS_SMI}", "--format=csv,noheader,nounits",
                                             f"-lms={periode_ms}", stdout=asyncio.subprocess.PIPE)
    noms = ("util_calcul", "util_memoire", "puissance_w", "limite_w", "temperature_c", "frequence_sm_mhz",
            "frequence_mem_mhz", "memoire_mio", "bridage")
    try:
        while not etat.arret.is_set():
            ligne = await p.stdout.readline()
            if not ligne:
                break
            t = maintenant()
            vals = [x.strip() for x in ligne.decode().split(",")]
            d = {}
            for n, x in zip(noms, vals):
                try:
                    d[n] = float(x)
                except ValueError:
                    d[n] = x
            journal.ecrire("sonde", src="carte", t=round(t, 3), **d)
    finally:
        if p.returncode is None:
            p.kill()


async def _dcgmi(journal, maintenant, etat, periode_ms):
    """Profilage DCGM : 1002 SM actifs, 1003 occupation, 1004 cœurs tenseurs actifs, 1005 mémoire (DRAM) active."""
    p = await asyncio.create_subprocess_exec("dcgmi", "dmon", "-e", "1002,1003,1004,1005", "-d", str(periode_ms),
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        while not etat.arret.is_set():
            ligne = await p.stdout.readline()
            if not ligne:
                break
            morceaux = ligne.decode().split()
            if len(morceaux) < 6 or not morceaux[0].startswith("GPU"):
                continue
            try:
                sm, occ, tens, dram = (float(x) for x in morceaux[-4:])
            except ValueError:
                continue
            journal.ecrire("sonde", src="carte_dcgm", t=round(maintenant(), 3), sm_actifs=sm, occupation=occ,
                           tenseurs_actifs=tens, memoire_active=dram)
    finally:
        if p.returncode is None:
            p.kill()


# ------------------------------------------------------------------------------------------------ CPU
def role_processus(texte: str) -> str:
    """Le rôle d'un processus de vLLM d'après son nom et sa ligne de commande : « moteur » (EngineCore), « api »
    (APIServer, ou le `vllm serve` lui-même quand il n'a pas de frontal à part), sinon « autre » (bash, tee, nsys…)."""
    if "EngineCore" in texte:
        return "moteur"
    if "APIServer" in texte or "ApiServer" in texte or "api_server" in texte:
        return "api"
    if "vllm" in texte and " serve" in texte:
        return "serve"
    return "autre"


def nom_fil(pid: int, tid: int) -> str:
    """Le nom d'un fil (Linux : /proc/<pid>/task/<tid>/comm), sinon son numéro."""
    try:
        with open(f"/proc/{pid}/task/{tid}/comm") as f:
            return f"{f.read().strip()}:{tid}"
    except OSError:
        return str(tid)


class ArbreProcessus:
    """Le CPU des processus suivis et de tous les processus de vLLM sous chaque instance, relevé par différence des
    temps CPU (psutil), sans bloquer : `releve()` rend une liste de lignes et coûte quelques millisecondes.

    racines : {nom: pid} ; un nom qui commence par « modele » est une instance de vLLM (son arbre est parcouru et
    chaque processus reçoit un rôle : moteur, api, ou lanceur pour un `vllm serve` qui a des frontaux à part, avec le
    numéro de l'instance) ; les autres (routeur, generateur, outils…) sont relevés avec leurs enfants. `fils=True` :
    les fils de chaque cœur moteur et frontal (nombre, actifs, CPU du plus chargé). L'arbre est refait toutes les
    `refaire_s` secondes (sur macOS, parcourir la table des processus coûte 10 à 20 ms)."""

    def __init__(self, racines: dict[str, int], fils: bool = True, refaire_s: float = 30.0):
        import psutil
        self.psutil = psutil
        self.racines = {k: int(v) for k, v in racines.items() if v}
        self.fils = fils
        self.refaire_s = refaire_s
        self.suivis: list[tuple[dict, object]] = []   # (étiquette, processus)
        self.prec: dict[tuple[str, int], tuple[float, float]] = {}  # (ligne, pid) -> (t, temps CPU)
        self.prec_fils: dict[tuple[int, int], float] = {}
        self.refait = 0.0

    def _instance(self, nom: str) -> int:
        suf = nom[len("modele"):].lstrip("_")
        return int(suf) if suf.isdigit() else 1

    def refaire(self) -> None:
        ps = self.psutil
        suivis = []
        for nom, pid in self.racines.items():
            try:
                racine = ps.Process(pid)
                famille = [racine] + racine.children(recursive=True)
            except ps.Error:
                continue
            if not nom.startswith("modele"):
                suivis.append(({"nom": nom, "role": nom, "famille": [q.pid for q in famille]}, racine))
                if nom == "routeur":
                    # (21/11) le routeur en plusieurs processus (charge/routeur.py --processus) : la racine est un
                    # superviseur qui ne relaie rien ; chaque processus a sa ligne, avec ses fils, pour que le fil
                    # saturé d'un processus se voie (charge/cloture.py, « routeur ») ; la ligne « routeur » garde le total
                    j = 0
                    for q in famille[1:]:
                        try:
                            if q.ppid() != racine.pid or "resource_tracker" in " ".join(q.cmdline()):
                                continue
                        except ps.Error:
                            continue
                        j += 1
                        suivis.append(({"nom": f"routeur_p{j}", "role": "routeur", "famille": [q.pid]}, q))
                continue
            k = self._instance(nom)
            lignes = []
            for q in famille:
                try:
                    texte = " ".join(q.cmdline()) + " " + q.name()
                except ps.Error:
                    continue
                lignes.append((role_processus(texte), q))
            a_frontaux = any(r == "api" for r, _ in lignes)
            n = collections.Counter()
            for r, q in lignes:
                if r == "serve":
                    r = "lanceur" if a_frontaux else "api"
                if r == "autre":
                    continue
                n[r] += 1
                suivis.append(({"nom": f"{r}_{k}" + (f"_{n[r]}" if n[r] > 1 else ""), "role": r, "instance": k}, q))
        self.suivis = suivis
        self.refait = time.monotonic()

    def _cpu(self, pids: list[int], t: float, cle: str = "") -> float | None:
        total, connu = 0.0, False
        for pid in pids:
            try:
                c = self.psutil.Process(pid).cpu_times()
            except self.psutil.Error:
                continue
            v = c.user + c.system
            if (cle, pid) in self.prec:
                t0, v0 = self.prec[(cle, pid)]
                if t > t0:
                    total += 100.0 * (v - v0) / (t - t0)
                    connu = True
            self.prec[(cle, pid)] = (t, v)   # par ligne : un processus compté dans deux lignes (total du routeur, la sienne)
        return round(total, 1) if connu else None

    def releve(self) -> list[dict]:
        if time.monotonic() - self.refait > self.refaire_s or not self.suivis:
            self.refaire()
        t = time.monotonic()
        out = []
        for etiquette, q in self.suivis:
            d = {k: v for k, v in etiquette.items() if k != "famille"}
            d["pid"] = q.pid
            d["cpu"] = self._cpu(etiquette.get("famille") or [q.pid], t, etiquette["nom"])
            if self.fils and d["role"] in ("moteur", "api", "lanceur", "routeur", "generateur"):
                try:
                    fils = q.threads()
                    actifs, plus, par_fil = 0, 0.0, []
                    for f in fils:
                        v = f.user_time + f.system_time
                        cle = (q.pid, f.id)
                        if cle in self.prec_fils:
                            dv = v - self.prec_fils[cle]
                            if dv > 0.01:   # plus de 10 ms de CPU depuis le relevé précédent
                                actifs += 1
                                par_fil.append((dv, f.id))
                            plus = max(plus, dv)
                        self.prec_fils[cle] = v
                    d["fils"], d["fils_actifs"] = len(fils), actifs
                    # le CPU par fil (s de CPU depuis le relevé précédent), les plus chargés d'abord, avec le nom du fil
                    d["par_fil"] = [[nom_fil(q.pid, t), round(x, 3)] for x, t in sorted(par_fil, reverse=True)[:6]]
                    d["cpu_fil_max_s"] = round(plus, 3)   # secondes de CPU du fil le plus chargé depuis le relevé précédent
                    c = q.num_ctx_switches()   # commutations de contexte (volontaires : attentes ; forcées : préemption)
                    cle = (q.pid, "ctx")
                    if cle in self.prec_fils:
                        v0, i0 = self.prec_fils[cle]
                        d["ctx_volontaires"], d["ctx_forcees"] = c.voluntary - v0, c.involuntary - i0
                    self.prec_fils[cle] = (c.voluntary, c.involuntary)
                    d["rss_mio"] = round(q.memory_info().rss / 2**20)
                except self.psutil.Error:
                    pass
            out.append(d)
        return out


async def sonde_cpu(journal: Journal, maintenant, etat: Etat, pids: dict[str, int], periode: float = 1.0):
    """CPU de chaque processus (et de ses enfants), dans un fil à part.

    Mesuré à sec : sur macOS, chercher les processus enfants parcourt toute la table des processus et bloquait la
    boucle d'événements 10 à 20 ms chaque seconde (100 % des envois en retard de plus de 10 ms tombaient sur ce
    relevé). D'où : le relevé tourne hors de la boucle, et la liste des enfants n'est refaite que toutes les 30 s.
    """
    import psutil
    procs = {"generateur": psutil.Process(os.getpid())}
    for nom, pid in pids.items():
        try:
            procs[nom] = psutil.Process(pid)
        except psutil.Error:
            pass
    familles: dict[str, list] = {}
    refaite = [0.0]

    def mesurer() -> dict:
        if time.monotonic() - refaite[0] > 30:
            for nom, p in procs.items():
                try:
                    familles[nom] = [p] + p.children(recursive=True)
                except psutil.Error:
                    familles[nom] = [p]
                for q in familles[nom]:
                    try:
                        q.cpu_percent(None)  # amorce : le premier appel rend toujours 0
                    except psutil.Error:
                        pass
            refaite[0] = time.monotonic()
        d = {}
        for nom, membres in familles.items():
            total = 0.0
            for q in membres:
                try:
                    total += q.cpu_percent(None)
                except psutil.Error:
                    pass
            d[f"cpu_{nom}"] = round(total, 1)
        return d

    # le détail des processus de vLLM (frontaux, cœurs moteurs) et du routeur, si une instance est suivie ; le
    # générateur et les outils restent dans la ligne « cpu ». Seulement avec CHARGE_DETAIL_PROCESSUS=1 (la clôture) : la
    # campagne v9 garde son instrument tel qu'il a été gelé
    detail = None
    if os.environ.get("CHARGE_DETAIL_PROCESSUS", "0") == "1" and any(k.startswith("modele") for k in pids):
        detail = ArbreProcessus({k: v for k, v in pids.items() if k.startswith("modele") or k == "routeur"})

    def mesurer_detail() -> tuple[list, float]:
        c0 = time.thread_time()
        try:
            return detail.releve(), time.thread_time() - c0
        except Exception:  # noqa: BLE001
            return [], time.thread_time() - c0

    prochain = time.monotonic() + periode
    while not etat.arret.is_set():
        try:
            await asyncio.wait_for(etat.arret.wait(), max(0.0, prochain - time.monotonic()))
            break
        except asyncio.TimeoutError:
            pass
        retard_boucle = max(0.0, time.monotonic() - prochain)  # réveil en retard = boucle occupée
        prochain += periode
        d = await asyncio.to_thread(mesurer)
        journal.ecrire("sonde", src="cpu", t=round(maintenant(), 3), retard_boucle_s=round(retard_boucle, 4), **d)
        if detail is not None:
            procs, cout = await asyncio.to_thread(mesurer_detail)
            journal.ecrire("sonde", src="processus", t=round(maintenant(), 3), procs=procs, cout_releve_ms=round(cout * 1000, 2))
