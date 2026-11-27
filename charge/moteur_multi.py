"""Le générateur de charge en plusieurs processus : le même calendrier, les mêmes conversations, les mêmes journaux que
`charge.moteur`, mais les conversations réparties sur N travailleurs (4 par défaut).

Pourquoi (17/11) : en campagne v9, le palier à 328/min tombe trois fois sur la seule condition « générateur » (retard
d'envoi p99 77 à 85 ms > 50 ms) alors que tout le reste passe ; au rejeu de la mise au point à 300/min, 148 des 149 envois
en retard de plus de 50 ms tombaient sur un passage de la génération 2 du ramasse-miettes (0,42 s). Un seul processus
Python porte toutes les conversations, les flux, le journal et les sondes : son tas grossit avec la charge, et chaque
passage du ramasse-miettes, chaque rafale de flux, retarde tous les envois.

Partage du travail :
- le **pilote** (ce processus) garde tout ce qui fait le calendrier et la mesure : les tirages (`calendrier.Tirages`,
  même graine), les paliers (chauffe, fenêtre, vidage, arrêt anticipé), les sondes (vLLM, carte, CPU : un seul
  processus) et l'en-tête ; en rejeu, il choisit aussi la conversation enregistrée de chaque client (le choix tourne en
  rond dans le réservoir : il dépend de l'ordre des clients, que seul le pilote connaît) ;
- chaque **travailleur** joue les conversations dont le numéro du calendrier vaut k modulo N (partage déterministe,
  aucun tirage nouveau) : même code que `charge.moteur` (`Seance._conversation`, `_conversation_rejeu`), même horloge
  (le T0 monotone du pilote : `time.monotonic` est commun à tous les processus de la machine), son propre client HTTP,
  son propre banc et ses robots, son propre journal ;
- le pilote envoie chaque arrivée à son travailleur à l'heure prévue (un tube par travailleur) ; chaque travailleur
  renvoie son état toutes les 0,2 s (appels en vol et leur premier token, conversations et tours ouverts, conversations
  finies, durées des tours) : le vidage, la sonde des orphelines, la stabilité et l'arrêt anticipé en ont besoin ;
- à la fin, le journal du pilote (`journal-pilote.jsonl`) et ceux des travailleurs (`travailleur-k/journal.jsonl`,
  gardés) sont fusionnés en flux dans `journal.jsonl`, au format de `charge.moteur` (l'en-tête dit `travailleurs` et le
  processus de chacun) ; une ligne tronquée (processus tué en écrivant) est sautée et comptée (incident) ; `charge.analyse`
  le lit sans changement. Le CPU de chaque travailleur est relevé par la sonde (`cpu_travailleur_k`) ;
- échanges bornés et non bloquants (relecture de Sol, 17/11) : chaque tube est écrit par un fil à part (la boucle ne
  bloque jamais sur un tube plein), sa file est bornée ; le pilote surveille ses travailleurs : un travailleur mort, un
  tube fermé ou une file saturée **invalide le palier** (ligne « palier » / « invalide », lue par charge.analyse comme
  une panne de l'instrument) ; chaque arrivée reçue par un travailleur est écrite (« recue ») : le débit offert se juge
  sur les arrivées reçues, réconciliées avec les prévues et les terminées (charge/cloture.py, `instrument`).
Non pris en charge (refusé) : les robots IA mêlés aux scriptés (`--robots-ia`, l'ordre de création décidait lesquels).

Options en plus de `charge.moteur` : --travailleurs N (4), --uvloop (boucle uvloop si le paquet est là),
--gc-gen2-jamais (plus de passage de la génération 2 du ramasse-miettes ; la mémoire de pointe est relevée dans « fin »).
  python -m charge.moteur_multi --travailleurs 4 --rejeu R/conversations.jsonl --rejeu-journal R/journal.jsonl --gel-gc …
"""
from __future__ import annotations

import asyncio
import heapq
import json
import multiprocessing as mp
import os
import queue
import sys
import threading
import time
from dataclasses import asdict

import httpx

from charge import bornes_essai as BE
from charge import calendrier as cal
from charge import rejeu as rj
from charge import traces as tr
from charge.agent import ContexteAgent
from charge.journal import Journal
from charge.journal import Journal
from charge.moteur import Config, Seance, config_depuis, parser
from charge.robots import ConfigRobotIA, charger_cle_openrouter, fabrique
from charge.sondes import sonde_carte, sonde_cpu

PERIODE_ETAT_S = 0.2
FILE_MAX = 20_000          # messages en attente sur un tube au-delà desquels le palier est invalidé
RETARD_FILE_MAX = 2_000    # idem, relevé par la surveillance toutes les 0,5 s
# (relance v10, Sol passe 2) un travailleur vivant dont aucun état n'arrive depuis ce délai (compté depuis son « prêt »,
# puis depuis son dernier état reçu) est muet : le palier est invalidé et arrêté. Les états partent toutes les 0,2 s ; 30 s,
# ce sont 150 états manqués, loin des retards mesurés de la boucle (p99 1 ms en v10, `retard_boucle_p99_s`)
ETAT_MUET_S = 30.0


class Envoyeur:
    """Écrit sur un tube depuis un fil à part, par une file bornée : `envoyer` ne bloque jamais la boucle ; il rend False
    si la file est pleine ou le tube fermé (le pilote invalide alors le palier)."""

    def __init__(self, conn, file_max: int = FILE_MAX):
        self.conn, self.file_max, self.erreur = conn, file_max, None
        self.q: queue.SimpleQueue = queue.SimpleQueue()
        self.fil = threading.Thread(target=self._boucle, daemon=True)
        self.fil.start()

    def envoyer(self, m) -> bool:
        if self.erreur is not None or self.q.qsize() >= self.file_max:
            return False
        self.q.put(m)
        return True

    def en_attente(self) -> int:
        return self.q.qsize()

    def _boucle(self) -> None:
        while True:
            m = self.q.get()
            if m is None:
                return
            try:
                self.conn.send(m)
            except (OSError, ValueError, EOFError) as e:
                self.erreur = repr(e)[:160]
                return

    def fermer(self, attente_s: float = 10.0) -> None:
        self.q.put(None)
        self.fil.join(attente_s)


def fusionner_journaux(principal: str, sources: list[str], sortie: str) -> dict:
    """Fusion en flux (mémoire constante) : l'en-tête (« seance ») du journal principal d'abord, puis toutes les lignes
    des sources dans l'ordre de leur heure, puis la « fin » du principal ; une ligne illisible (tronquée) est sautée et
    comptée, et un incident l'écrit. Les sources sont gardées. Rend le nombre de lignes et de lignes sautées."""
    stats = {"lignes": 0, "tronquees": 0, "sources": len(sources) + 1}
    tete, fin = [], []

    def cle(d):
        for c in ("t", "fin", "envoi", "prevu", "debut"):
            if isinstance(d.get(c), (int, float)):
                return d[c]
        return 0.0

    def flux(chemin, est_principal):
        if not os.path.exists(chemin):
            return
        with open(chemin, encoding="utf-8", errors="replace") as f:
            for n, l in enumerate(f):
                if not l.strip():
                    continue
                try:
                    d = json.loads(l)
                except ValueError:
                    stats["tronquees"] += 1
                    continue
                if est_principal and d.get("type") == "seance":
                    tete.append(l if l.endswith("\n") else l + "\n")
                    continue
                if est_principal and d.get("type") == "fin":
                    fin.append(l if l.endswith("\n") else l + "\n")
                    continue
                yield cle(d), n, l if l.endswith("\n") else l + "\n"

    # le journal du pilote est petit (calendrier, paliers, sondes) : lu d'abord en entier, pour que l'en-tête soit la
    # première ligne même si le ramasse-miettes a écrit avant lui (relevé à sec le 17/11) ; les sources, en flux
    principal_l = sorted(flux(principal, True), key=lambda x: x[0])
    flots = [iter(principal_l)] + [flux(c, False) for c in sources]
    tmp = sortie + ".fusion"
    with open(tmp, "w", encoding="utf-8") as g:
        g.writelines(tete)
        derniere = 0.0
        for x in heapq.merge(*flots, key=lambda x: x[0]):
            g.write(x[2])
            derniere = x[0]
            stats["lignes"] += 1
        if stats["tronquees"]:
            g.write(json.dumps({"type": "incident", "origine": "instrument", "t": round(derniere, 4),
                                "detail": f"fusion des journaux : {stats['tronquees']} lignes illisibles sautées"}, ensure_ascii=False) + "\n")
        g.writelines(fin)
    os.replace(tmp, sortie)
    return stats
# Gardes de temps (17/11 : en campagne v9, la rampe des robots s'est figée 85 min sur une tâche qui n'aboutissait jamais,
# malgré le délai de 60 s de httpx, qui ne borne que chaque lecture) : un appel au robot est borné en tout à
# GARDE_ROBOT_S (2 × 60 s, et 60 s de plus par tentative au-delà de la première), l'ouverture et la fermeture d'une
# conversation dans le banc (outils MCP) à GARDE_OUTIL_S ; les tours, outils compris, l'étaient déjà par la patience du
# client (30 s). À la fin, un travailleur n'attend ses conversations annulées que GARDE_FIN_S.
DELAI_REQUETE_S = 60.0
GARDE_OUTIL_S = 2 * 30.0
GARDE_FIN_S = 30.0


class ErreurGarde(Exception):
    pass


async def borne(coro, garde_s: float, quoi: str):
    try:
        return await asyncio.wait_for(coro, garde_s)
    except asyncio.TimeoutError:
        raise ErreurGarde(f"{quoi} : pas de réponse en {garde_s:g} s (garde de temps)") from None


class RobotBorne:
    """Un robot dont chaque message est borné en temps ; au-delà, ErreurRobot (une panne de l'instrument, comptée)."""

    def __init__(self, robot, garde_s: float):
        self.r, self.garde_s = robot, garde_s

    async def _borner(self, coro, quoi):
        from charge.robots import ErreurRobot
        try:
            return await borne(coro, self.garde_s, quoi)
        except ErreurGarde as e:
            raise ErreurRobot(str(e)) from None

    async def premier_message(self):
        return await self._borner(self.r.premier_message(), "premier message du robot")

    async def repondre(self, reponse_agent: str):
        return await self._borner(self.r.repondre(reponse_agent), "réponse du robot")

    def __getattr__(self, nom):
        return getattr(self.r, nom)


def borner_banc(banc, garde_s: float = GARDE_OUTIL_S) -> None:
    """Les appels du banc qui ne sont pas dans un tour (ouvrir, fermer, abandonner), bornés en temps."""
    for nom in ("ouvrir", "fermer", "abandonner"):
        f = getattr(banc, nom, None)
        if f is None:
            continue

        def enveloppe(f=f, nom=nom):
            async def g(*a, **k):
                return await borne(f(*a, **k), garde_s, f"banc.{nom}")
            return g
        setattr(banc, nom, enveloppe())


def installer_uvloop(voulu: bool) -> str:
    if not voulu:
        return "asyncio"
    try:
        import uvloop
        uvloop.install()
        return f"uvloop {uvloop.__version__}"
    except ImportError:
        return "asyncio (uvloop absent)"


def memoire_max_mio() -> float:
    import resource
    m = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(m / 2**20 if sys.platform == "darwin" else m / 1024, 1)


def geler_gc(cfg: Config) -> int | None:
    """--gel-gc : le tas chargé (réservoir, banc) sorti des passages du ramasse-miettes ; CHARGE_GC_GEN2=jamais (option
    --gc-gen2-jamais) : plus aucun passage de la génération 2 dans ce processus (les cycles des générations 0 et 1 restent
    ramassés ; ce qui survit fuit jusqu'à la fin du palier, le processus se termine avec lui : la mémoire est relevée)."""
    import gc
    if os.environ.get("CHARGE_GC_GEN2") == "jamais":
        a, b, _ = gc.get_threshold()
        gc.set_threshold(a, b, 10**9)
    if not cfg.gel_gc:
        return None
    gc.collect()
    gc.freeze()
    return gc.get_freeze_count()


# ============================================================================================ le travailleur
class Travailleur(Seance):
    """Les conversations d'un travailleur : le code de `Seance`, sans calendrier ni sondes."""

    def __init__(self, cfg: Config, k: int, n: int, t0: float, t0_mur: float, conn):
        sortie = cfg.sortie
        cfg.sortie = os.path.join(sortie, f"travailleur-{k}")
        if cfg.tokens:
            cfg.tokens = f"{cfg.tokens}.t{k}"
        super().__init__(cfg)
        self.h.t0, self.h.t0_mur = t0, t0_mur      # l'horloge du pilote
        self.k, self.n, self.conn = k, n, conn
        self.env = Envoyeur(conn)
        self.nouvelles_finies: list[int] = []
        self.nouvelles_durees: list[tuple] = []
        self.fin_demandee = asyncio.Event()
        self.coupees = 0
        self._envoyees: set[int] = set()
        self._vues_durees = 0
        # (relance v10) la garde des robots refusés est tenue par le PILOTE (il voit tous les travailleurs) : chaque
        # travailleur lui envoie, avec son état, l'heure de son dernier message de robot réussi et ses nouveaux refus
        self._robot_ok_dernier: float | None = None
        self._refus_nouveaux: list[tuple[float, str]] = []

    def _robot_ok(self, t: float) -> None:
        if self._robot_ok_dernier is None or t > self._robot_ok_dernier:
            self._robot_ok_dernier = t

    def _robot_refus(self, t: float, erreur) -> None:
        from charge.garde_robots import code_de
        c = code_de(erreur)
        if c is not None:
            self._refus_nouveaux.append((round(t, 4), c))

    def _suivre_gc(self) -> None:
        """Comme `Seance._suivre_gc`, avec le numéro du travailleur (les pauses d'un processus n'arrêtent que lui)."""
        import gc
        debut = {}

        def rappel(phase, info):
            if phase == "start":
                debut["t"] = time.perf_counter()
            elif "t" in debut:
                d = time.perf_counter() - debut.pop("t")
                if d > 0.002:
                    self.j.ecrire("gc", t=round(self.h.maintenant(), 4), generation=info.get("generation"), duree_s=round(d, 4),
                                  travailleur=self.k)
        gc.callbacks.append(rappel)

    async def _recevoir(self) -> None:
        boucle = asyncio.get_running_loop()
        pret = asyncio.Event()
        boucle.add_reader(self.conn.fileno(), pret.set)
        try:
            while True:
                await pret.wait()
                pret.clear()
                while self.conn.poll():
                    m = self.conn.recv()
                    if m[0] == "arrivee":
                        _, numero, palier, prevu, scenario, tache, graine, membre, source = m
                        a = cal.Arrivee(numero, palier, prevu, scenario, tache, graine)
                        # l'arrivée est offerte quand son travailleur la reçoit (réconciliée avec les prévues)
                        self.j.ecrire("recue", numero=numero, t=round(self.h.maintenant(), 4), travailleur=self.k)
                        if source:
                            self.sources[numero] = source
                        self.conversations[numero] = asyncio.create_task(self._conversation(a, membre))
                    elif m[0] == "etat?":
                        self._envoyer_etat(m[1])
                    elif m[0] == "fin":
                        self.fin_demandee.set()
                        return
        finally:
            boucle.remove_reader(self.conn.fileno())

    def _envoyer_etat(self, seq: int = 0) -> None:
        nf = list(self.finies - self._envoyees)
        self._envoyees |= set(nf)
        d = self.durees_tours[self._vues_durees:]
        self._vues_durees = len(self.durees_tours)
        # (Sol, relance v10) l'heure de cet état : tout ce qui précède (refus, réussites) y est ; les refus ne sont effacés
        # qu'une fois l'état confié à l'envoyeur (file pleine ou tube fermé : gardés pour le suivant, et le pilote, qui ne
        # reçoit plus rien de ce travailleur, le déclare muet)
        h = round(self.h.maintenant(), 4)
        refus = list(self._refus_nouveaux)
        if self.env.envoyer(("etat", self.k, {"en_vol": [v for v in self.suivi.en_vol.values()], "ouvertes": self.suivi.conversations_ouvertes,
                                            "tours_ouverts": self.suivi.tours_ouverts, "finies": nf, "durees": d,
                                            "tours_en_cours": list(self.tours_en_cours.values()),
                                            "robot_ok": self._robot_ok_dernier, "refus": refus, "heure": h}, seq)):
            del self._refus_nouveaux[:len(refus)]

    async def _etat(self) -> None:
        """Toutes les 0,2 s (et à chaque demande du pilote) : l'état qu'il réunit (sondes, vidage, stabilité, arrêt anticipé)."""
        while not self.fin_demandee.is_set():
            self._envoyer_etat()
            try:
                await asyncio.wait_for(self.fin_demandee.wait(), PERIODE_ETAT_S)
            except asyncio.TimeoutError:
                pass

    async def tourner(self, sel_base: int, chiffres: list | None) -> None:
        cfg = self.cfg
        self._suivre_gc()
        limites = httpx.Limits(max_connections=4000, max_keepalive_connections=4000)
        http_agent = httpx.AsyncClient(limits=limites, timeout=httpx.Timeout(300, connect=10))
        http_robot = httpx.AsyncClient(limits=limites, timeout=httpx.Timeout(90, connect=10))
        banc_demarre = False
        if cfg.rejeu:
            self.reservoir = rj.Reservoir(cfg.rejeu, cfg.rejeu_journal or None)
            self.reservoir_autre = rj.Reservoir(cfg.rejeu_autre, cfg.rejeu_autre_journal or None) if cfg.rejeu_autre else None
            self.sel_base, self.chiffres = sel_base, chiffres
            self.fabrique_robot = None
        else:
            await self.banc.demarrer()
            banc_demarre = True
            self.taches = {t.id: t for t in self.banc.taches(cfg.partie)}
            borner_banc(self.banc)
            if cfg.robot == "ia":
                rcfg = ConfigRobotIA(**cfg.robot_ia)
                brut = fabrique("ia", client_http=http_robot, cle=charger_cle_openrouter(), config=rcfg)
                garde = 2 * DELAI_REQUETE_S + DELAI_REQUETE_S * max(0, int(getattr(rcfg, "tentatives", 1)) - 1)
                self.fabrique_robot = lambda conv, brut=brut, garde=garde: RobotBorne(brut(conv), garde)
            else:
                brut = fabrique("scripte", latence_s=cfg.robot_latence_s)
                self.fabrique_robot = lambda conv, brut=brut: RobotBorne(brut(conv), 2 * DELAI_REQUETE_S)
        g = geler_gc(cfg)
        if g is not None:
            self.j.ecrire("gc_gele", t=round(self.h.maintenant(), 4), objets=g, travailleur=self.k)
        route = "/v1/completions" if cfg.rejeu else "/v1/chat/completions"
        from charge.lfm2 import preparer_pour
        self.ctx = ContexteAgent(http_agent, cfg.url.rstrip("/") + route, cfg.modele, self.banc, self.j,
                                 self.h.maintenant, self.suivi, cfg.temperature, cfg.max_tokens, traces=self.traceur,
                                 preparer=preparer_pour(cfg.modele),
                                 controle_envoi=os.environ.get("AGENT_CONTROLE_ENVOI", "0") == "1",
                                 controle_actions=os.environ.get("AGENT_CONTROLE_ACTIONS", "0") == "1")   # (21/11) LFM2 : la préparation de son corpus
        # (v10, 23/11) chaque travailleur écrit s'il joue le contrôle avant envoi (la preuve, lue par charge.campagne_v10)
        # (23/11, LFM2 gardé) et s'il joue le contrôle des actions
        self.j.ecrire("agent", t=round(self.h.maintenant(), 4), travailleur=self.k, controle_envoi=bool(self.ctx.controle_envoi),
                      controle_actions=bool(self.ctx.controle_actions))
        if cfg.tokens:
            self.ctx.tokens = open(cfg.tokens, "a")
        self.env.envoyer(("pret", self.k, os.getpid()))
        vidange = asyncio.create_task(self._vidange())
        etat = asyncio.create_task(self._etat())
        try:
            await self._recevoir()
            encore = [t for t in self.conversations.values() if not t.done()]
            for t in encore:
                t.cancel()
            if encore:
                _, figees = await asyncio.wait(encore, timeout=GARDE_FIN_S)
                if figees:
                    self.j.ecrire("incident", origine="instrument", travailleur=self.k, t=round(self.h.maintenant(), 3),
                                  detail=f"{len(figees)} conversations figées après {GARDE_FIN_S:g} s d'annulation : abandonnées")
            self.coupees = len(encore)
        finally:
            self.fin_demandee.set()
            self.etat.arret.set()
            await asyncio.gather(vidange, etat, return_exceptions=True)
            await http_agent.aclose()
            await http_robot.aclose()
            if banc_demarre:
                await self.banc.arreter()
            if self.traceur is not None:
                self.traceur.fermer()
            self.j.fermer()
            if self.ctx.tokens is not None:
                self.ctx.tokens.close()
        self.env.envoyer(("termine", self.k, {"conversations": len(self.conversations), "coupees": self.coupees, "memoire_max_mio": memoire_max_mio()}))
        self.env.fermer()


def _travailleur(cfg_dict: dict, k: int, n: int, t0: float, t0_mur: float, conn, sel_base: int, chiffres, uvloop_voulu: bool) -> None:
    installer_uvloop(uvloop_voulu)
    t = Travailleur(Config(**cfg_dict), k, n, t0, t0_mur, conn)
    boucle = asyncio.new_event_loop()
    if not t.cfg.rejeu:
        # le pilote arrête un travailleur en retard par SIGTERM (fin bornée) : son pool de calcul s'arrête avec lui
        import signal
        signal.signal(signal.SIGTERM, lambda *_: (arreter_pool_banc(getattr(t, "banc", None)), os._exit(0)))
    try:
        boucle.run_until_complete(t.tourner(sel_base, chiffres))
    finally:
        # (campagne v10, 22/11, vu à sec) avec des robots, le pool de calcul du banc (ProcessPoolExecutor) a ses propres
        # processus : un os._exit les laisserait orphelins, et ils retiendraient le suivi des ressources du pilote, qui ne
        # sortirait plus. Ils sont arrêtés ici d'abord (sans effet en rejeu : le banc n'y est pas ouvert).
        arreter_pool_banc(getattr(t, "banc", None))
        # asyncio.run attendrait pour toujours une tâche figée : le journal est fermé, le pilote a reçu « termine »
        if any(not x.done() for x in asyncio.all_tasks(boucle)):
            os._exit(0)
        boucle.close()


def arreter_pool_banc(banc) -> int:
    """Les processus du pool de calcul du banc d'E1 (`banc.calcul`, ProcessPoolExecutor) arrêtés et attendus (bornés) ;
    rend leur nombre. Sans pool, ou déjà arrêté : 0."""
    calcul = getattr(banc, "calcul", None)
    procs = list((getattr(calcul, "_processes", None) or {}).values())
    for x in procs:
        try:
            x.terminate()
        except Exception:  # noqa: BLE001
            pass
    for x in procs:
        try:
            x.join(timeout=2)
            if x.is_alive():
                x.kill()
                x.join(timeout=2)
        except Exception:  # noqa: BLE001
            pass
    if calcul is not None:
        try:
            calcul.shutdown(wait=False, cancel_futures=True)
        except Exception:  # noqa: BLE001
            pass
    return len(procs)


# ============================================================================================ le pilote
def arreter_travailleurs(procs, attente_s: float = 5.0) -> list:
    """Les travailleurs arrêtés, bornés : join court, puis terminate, puis kill ; rend ceux qui restent vivants (aucun en
    pratique). Sert quand le pilote sort avant sa boucle principale (contradicteur du 22/11, P0-2)."""
    for p in procs:
        if p.is_alive():
            p.terminate()
    fin = time.monotonic() + attente_s
    for p in procs:
        p.join(timeout=max(0.0, fin - time.monotonic()))
    for p in procs:
        if p.is_alive():
            p.kill()
            p.join(timeout=2)
    return [p for p in procs if p.is_alive()]


class _SuiviReuni:
    """L'état réuni des travailleurs, lu par les sondes comme `modele.Suivi`."""

    def __init__(self, n: int):
        self.par = [{"en_vol": [], "ouvertes": 0, "tours_ouverts": 0} for _ in range(n)]

    @property
    def en_vol(self) -> dict:
        return {(k, i): v for k, e in enumerate(self.par) for i, v in enumerate(e["en_vol"])}

    @property
    def conversations_ouvertes(self) -> int:
        return sum(e["ouvertes"] for e in self.par)

    @property
    def tours_ouverts(self) -> int:
        return sum(e["tours_ouverts"] for e in self.par)


async def sonde_vllm_reunie(pilote, url_metrics: str, periode: float = 1.0) -> None:
    """`sondes.sonde_vllm`, pour le pilote : l'état de chaque travailleur est redemandé et attendu (au plus 0,3 s) juste
    avant et juste après chaque lecture de /metrics ; les appels en vol d'un travailleur sont le plus grand des deux
    relevés. Sans cela, l'état réuni a jusqu'à 0,2 s de retard et des appels qui viennent de finir passent pour des
    générations orphelines (à sec le 17/11 : 65 secondes « en excès » sur 225 avec l'état périodique seul, 10 avec le
    relevé d'après seulement, 0 avec un seul processus). Une vraie orpheline (le client parti, le serveur qui génère
    encore) manque aux deux relevés, et dure : elle reste vue."""
    from charge.sondes import _cadence, extraire_vllm, lire_prometheus
    j, maintenant, suivi, etat = pilote.j, pilote.h.maintenant, pilote.suivi, pilote.etat
    async with httpx.AsyncClient(timeout=5) as http:
        consecutifs = 0
        async for _ in _cadence(periode, etat.arret):
            frais_avant = await pilote.rafraichir()
            avant = [len(e["en_vol"]) for e in suivi.par]
            t = maintenant()
            try:
                r = await http.get(url_metrics)
                v = extraire_vllm(lire_prometheus(r.text))
            except Exception as e:  # noqa: BLE001
                j.ecrire("sonde", src="vllm", t=round(t, 3), erreur=repr(e)[:200])
                continue
            t_lu = maintenant()
            frais = await pilote.rafraichir() and frais_avant
            en_vol_l = list(suivi.en_vol.values())
            en_vol = sum(max(a, len(e["en_vol"])) for a, e in zip(avant, suivi.par))
            sans_premier = [debut for debut, premier in en_vol_l if premier is None]
            serveur = (v["running"] or 0) + (v["waiting"] or 0)
            exces = serveur - en_vol
            consecutifs = consecutifs + 1 if exces > 0 else 0
            etat.vllm = v
            etat.historique.append((t_lu, suivi.conversations_ouvertes, v["kv"]))
            j.ecrire("sonde", src="vllm", t=round(t, 3), duree_lecture=round(t_lu - t, 4), **v)
            j.ecrire("sonde", src="vol", t=round(t_lu, 3), en_vol=en_vol, serveur=serveur, exces=exces,
                     exces_consecutifs=consecutifs, tours_ouverts=suivi.tours_ouverts,
                     conversations_ouvertes=suivi.conversations_ouvertes,
                     age_plus_vieille_attente=round(t_lu - min(sans_premier), 3) if sans_premier else 0.0,
                     etat_frais=frais, attente_etat_s=round(maintenant() - t_lu, 4))


class Pilote(Seance):
    def __init__(self, cfg: Config, n: int = 4, uvloop_voulu: bool = False):
        if n < 1:
            raise SystemExit("--travailleurs : au moins 1")
        if cfg.robots_ia > 0:
            raise SystemExit("--robots-ia n'est pas pris en charge en plusieurs processus (charge.moteur)")
        super().__init__(cfg)
        # le journal du pilote à part ; journal.jsonl sera la fusion (les sources restent)
        self.j.fermer()
        os.remove(os.path.join(cfg.sortie, "journal.jsonl"))
        self.j = Journal(os.path.join(cfg.sortie, "journal-pilote.jsonl"))
        self.chemin_fusion = os.path.join(cfg.sortie, "journal.jsonl")
        self.envs: list[Envoyeur] = []
        self.invalides: list[str] = []
        self.fin_envoyee = False
        self.n, self.uvloop_voulu = n, uvloop_voulu
        self.suivi = _SuiviReuni(n)
        self.tours_par = [[] for _ in range(n)]
        self.conns, self.procs, self.pids = [], [], []
        self.termines: dict[int, dict] = {}
        self.seq, self.seq_vu = 0, [0] * n
        self.rafraichi = asyncio.Event()
        self.etat_vu: dict[int, tuple[float, float]] = {}   # travailleur -> (heure de son dernier état, reçu à)
        self.recu_a: dict[int, float] = {}                  # travailleur -> dernier message reçu (ou son « prêt »)

    # les tours en cours des travailleurs, pour l'arrêt anticipé
    @property
    def tours_en_cours(self):
        class _V(dict):
            pass
        v = _V()
        for k, liste in enumerate(getattr(self, "tours_par", [])):
            for i, p in enumerate(liste):
                v[(k, i)] = p
        return v

    @tours_en_cours.setter
    def tours_en_cours(self, _):
        pass

    def _lire(self, k: int) -> None:
        c = self.conns[k]
        while c.poll():
            try:
                m = c.recv()
            except (EOFError, OSError):
                try:
                    asyncio.get_running_loop().remove_reader(c.fileno())
                except (ValueError, OSError):
                    pass
                return
            if m[0] == "etat":
                e = m[2]
                if len(m) > 3 and m[3]:
                    self.seq_vu[k] = m[3]
                self.suivi.par[k] = {"en_vol": e["en_vol"], "ouvertes": e["ouvertes"], "tours_ouverts": e["tours_ouverts"]}
                self.finies.update(e["finies"])
                self.durees_tours.extend(tuple(x) for x in e["durees"])
                self.tours_par[k] = e["tours_en_cours"]
                # (relance v10) la garde des robots refusés, réunie sur tous les travailleurs (charge/garde_robots.py)
                self.garde.succes(e.get("robot_ok"))
                for t_, c_ in e.get("refus") or ():
                    self.garde.refus(t_, c_)
                self.recu_a[k] = time.monotonic()
                if e.get("heure") is not None:
                    self.etat_vu[k] = (e["heure"], time.monotonic())
            elif m[0] == "termine":
                self.termines[k] = m[2]

    def _parlent(self) -> list[int]:
        """Les travailleurs vivants, pas encore finis, dont un état est arrivé il y a moins de ETAT_MUET_S."""
        t = time.monotonic()
        return [k for k, p in enumerate(self.procs) if p.is_alive() and k not in self.termines
                and k in self.etat_vu and t - self.etat_vu[k][1] < ETAT_MUET_S]

    def _garde_declenchee(self) -> bool:
        """Comme Seance._garde_declenchee ; en plus (Sol, passe 2), un travailleur muet arrête le palier tout de suite : la
        garde ne le voit plus, et le palier, invalidé, ne mesure plus rien."""
        if super()._garde_declenchee():
            return True
        muets = [r for r in self.invalides if r.startswith("travailleur") and " muet" in r]
        if not muets:
            return False
        self.interrompu = {"raison": muets[0]}
        t = round(self.h.maintenant(), 4)
        self.j.ecrire("palier", palier=self.palier, evenement="interrompu", t=t, raison=muets[0], phase=self.phase, debit=self.debit)
        self.j.vider()
        return True

    def _garde_jusqua(self) -> float | None:
        """(Sol, relance v10) la garde ne juge que jusqu'à l'heure du plus ancien des derniers états des travailleurs qui
        parlent : avant elle, tous leurs refus et réussites sont reçus. Aucun travailleur qui parle : rien n'est jugé (un
        travailleur mort ou muet invalide déjà le palier)."""
        ks = self._parlent()
        if not ks or len(ks) < len([k for k, p in enumerate(self.procs) if p.is_alive() and k not in self.termines]):
            # un travailleur vivant mais muet : ses événements manquent, on juge sur ceux qui parlent seulement si le muet
            # est déjà déclaré (palier invalide) ; sinon on attend
            if not ks or not any(r.startswith("travailleur") and "muet" in r for r in self.invalides):
                return None
        return min(self.etat_vu[k][0] for k in ks)

    def invalider(self, raison: str) -> None:
        """Le palier en cours ne vaut plus rien comme mesure : écrit une fois par raison (charge.analyse le lit)."""
        if raison in self.invalides:
            return
        self.invalides.append(raison)
        t = round(self.h.maintenant(), 4)
        self.j.ecrire("palier", palier=self.palier, evenement="invalide", t=t, raison=raison, debit=self.debit)
        self.j.ecrire("incident", origine="instrument", t=t, detail=f"générateur : {raison}")

    async def _surveiller(self) -> None:
        """Toutes les 0,5 s : un travailleur mort, un tube fermé, une file saturée invalident le palier."""
        tic = time.monotonic()
        while not self.etat.arret.is_set():
            # (Sol, passe 4) une pause du PILOTE lui-même (plus de 5 s entre deux rondes de 0,5 s) n'est pas le silence d'un
            # travailleur : les délais du muet sont décalés d'autant, et rien n'est jugé muet à cette ronde
            # (Sol, passe 5) et tout retard du pilote sur sa ronde de 0,5 s, même petit et répété, est déduit du silence : le
            # délai du muet ne compte que le temps où le pilote était là pour lire
            maintenant = time.monotonic()
            pause = maintenant - tic > 5.0
            retard = (maintenant - tic) if pause else max(0.0, maintenant - tic - 0.5)
            if retard > 0:
                for k in self.recu_a:
                    self.recu_a[k] += retard
            tic = maintenant
            for k, p in enumerate(self.procs):
                if not self.fin_envoyee and not p.is_alive() and k not in self.termines:
                    self.invalider(f"travailleur {k} mort (code {p.exitcode})")
                e = self.envs[k] if k < len(self.envs) else None
                # (18/11, vu en vrai à 473–499/min) un travailleur qui a FINI (« termine » reçu, ou sorti avec le code 0)
                # ferme son tube : les demandes d'état qui suivent échouent ; ce n'est pas une panne de l'instrument
                fini = k in self.termines or (not p.is_alive() and p.exitcode == 0)
                if e is not None and e.erreur and not fini:
                    self.invalider(f"tube du travailleur {k} fermé ({e.erreur})")
                elif e is not None and e.en_attente() > RETARD_FILE_MAX:
                    self.invalider(f"travailleur {k} en retard : {e.en_attente()} messages en attente")
                # (Sol, relance v10) un travailleur vivant dont aucun état n'arrive plus : ses refus et ses réussites
                # manquent à la garde, ses conversations au suivi ; le palier ne vaut plus rien
                r = self.recu_a.get(k)
                if self.cfg.garde_refus_s > 0 and not pause and not self.fin_envoyee and not fini and p.is_alive() \
                        and r is not None and time.monotonic() - r > ETAT_MUET_S:
                    # (Sol, passe 4) avant de juger le silence, les messages déjà arrivés sur le tube sont lus
                    if k < len(self.conns):
                        try:
                            self._lire(k)
                        except Exception:  # noqa: BLE001
                            pass
                    r = self.recu_a.get(k, r)
                    if time.monotonic() - r > ETAT_MUET_S:
                        self.invalider(f"travailleur {k} muet : aucun état depuis {time.monotonic() - r:.0f} s")
            try:
                await asyncio.wait_for(self.etat.arret.wait(), 0.5)
            except asyncio.TimeoutError:
                pass

    async def rafraichir(self, attente_max_s: float = 0.3) -> bool:
        """Demande l'état de chaque travailleur et l'attend : True si tous ont répondu."""
        self.seq += 1
        s = self.seq
        for e in self.envs:
            e.envoyer(("etat?", s))
        fin = time.monotonic() + attente_max_s
        while min(self.seq_vu) < s and time.monotonic() < fin:
            await asyncio.sleep(0.002)
        return min(self.seq_vu) >= s

    async def _arrivees(self, tirages: cal.Tirages) -> None:
        """Comme `Seance._arrivees` (même tirage, même règle au changement de débit), mais chaque arrivée part vers le
        travailleur numéro mod N ; en rejeu, la conversation enregistrée est choisie ici, dans l'ordre du calendrier."""
        m = self.h.maintenant
        await self.changement.wait()
        t = m()
        while not self.arrivees_finies.is_set():
            self.changement.clear()
            prochain = t + tirages.intervalle(self.debit) if self.debit > 0 else float("inf")
            attente = prochain - m()
            if attente > 0:
                try:
                    await asyncio.wait_for(self.changement.wait(), attente)
                    t = m()
                    continue
                except asyncio.TimeoutError:
                    pass
            if self.arrivees_finies.is_set():
                break
            t = prochain
            k, s, tache, graine = tirages.client_suivant()
            a = cal.Arrivee(k, self.palier, round(t, 4), s, tache, graine)
            membre = self._membre(a.prevu_s)
            if membre is not None:
                self.dans_fenetre[k] = membre
            source = None
            if self.cfg.rejeu:
                R = self.reservoir_autre if self.reservoir_autre is not None and rj.du_melange(a.graine, self.cfg.rejeu_part) else self.reservoir
                source = R.choisir(a.tache, a.scenario)
            if not self.envs[k % self.n].envoyer(("arrivee", k, a.palier, a.prevu_s, s, tache, graine, membre, source)):
                self.invalider(f"arrivée {k} non transmise au travailleur {k % self.n} (file pleine ou tube fermé)")
            self.j.ecrire("prevue", numero=k, palier=a.palier, prevu=a.prevu_s, scenario=s, tache=tache, graine=graine,
                          fenetre=membre, lance=round(m(), 4), travailleur=k % self.n)
            self.conversations[k] = None

    def _fusionner(self) -> dict:
        """journal.jsonl = la fusion en flux du journal du pilote et de ceux des travailleurs (gardés) ; les tokens et
        les traces des travailleurs, ajoutés à ceux de la séance (les fichiers des travailleurs gardés aussi)."""
        sources = [os.path.join(self.cfg.sortie, f"travailleur-{k}", "journal.jsonl") for k in range(self.n)]
        stats = fusionner_journaux(self.j.chemin, sources, self.chemin_fusion)
        for k in range(self.n):
            d = os.path.join(self.cfg.sortie, f"travailleur-{k}")
            p = os.path.join(d, "traces.jsonl")
            if os.path.exists(p) and os.path.getsize(p):
                with open(os.path.join(self.cfg.sortie, "traces.jsonl"), "a") as g, open(p) as f:
                    g.writelines(f)
            if self.cfg.tokens and os.path.exists(f"{self.cfg.tokens}.t{k}"):
                with open(self.cfg.tokens, "a") as g, open(f"{self.cfg.tokens}.t{k}") as f:
                    g.writelines(f)
        return stats

    async def lancer(self) -> str:
        cfg = self.cfg
        boucle_nom = "uvloop" if "uvloop" in type(asyncio.get_running_loop()).__module__ else "asyncio"
        self._suivre_gc()
        import resource
        mou, dur = resource.getrlimit(resource.RLIMIT_NOFILE)
        cible = 65535 if dur == resource.RLIM_INFINITY else min(65535, dur)
        if mou < cible:
            try:
                resource.setrlimit(resource.RLIMIT_NOFILE, (cible, dur))
            except (ValueError, OSError):
                pass
        valeur_graine, info_graine = self._graine()
        http = httpx.AsyncClient(timeout=httpx.Timeout(30, connect=10))
        self.ctx = type("Ctx", (), {"http": http, "tokens": None})()
        sel_base, chiffres = -1, None
        if cfg.rejeu:
            self.reservoir = rj.Reservoir(cfg.rejeu, cfg.rejeu_journal or None)
            self.reservoir_autre = rj.Reservoir(cfg.rejeu_autre, cfg.rejeu_autre_journal or None) if cfg.rejeu_autre else None
            self.sel_base = sel_base = cfg.sel_base if cfg.sel_base >= 0 else rj.tirer_base()
            par_scenario = self.reservoir.taches_par_scenario()
            if cfg.scenarios:
                par_scenario = {k: v for k, v in par_scenario.items() if k in cfg.scenarios.split(",")}
            self.chiffres = chiffres = await self._chiffres_du_sel(http)
            robot_info = {"type": "rejeu", **self.reservoir.resume(), "sel_chiffres": chiffres, "sel_base": sel_base,
                          "sel_longueur": rj.PREFIXE_SEL, "priorite": cfg.priorite, "delai_outil_s": cfg.delai_outil_s,
                          "melange": ({"part": cfg.rejeu_part, **self.reservoir_autre.resume()} if self.reservoir_autre else None)}
        else:
            await self.banc.demarrer()
            taches = self.banc.taches(cfg.partie)
            if cfg.scenarios:
                taches = [t for t in taches if t.scenario in cfg.scenarios.split(",")]
            self.taches = {t.id: t for t in taches}
            par_scenario: dict[str, list[str]] = {}
            for t in taches:
                par_scenario.setdefault(t.scenario, []).append(t.id)
            await self.banc.arreter()
            robot_info = {"type": "ia", **ConfigRobotIA(**cfg.robot_ia).empreinte()} if cfg.robot == "ia" else {"type": "scripte"}
            if cfg.robot == "ia" and not charger_cle_openrouter():
                raise SystemExit("clé OpenRouter absente (~/.config/openrouter/env) : Amir la saisit lui-même")
        if cfg.passages and not cfg.rejeu:
            with open(cfg.passages, encoding="utf-8") as f:
                tirages = cal.TiragesFixes(json.load(f))
        else:
            tirages = cal.Tirages(valeur_graine, par_scenario)
        g = geler_gc(cfg)
        # les travailleurs (processus neufs : « spawn », rien de la boucle du pilote n'est copié)
        ctx = mp.get_context("spawn")
        for k in range(self.n):
            a, b = ctx.Pipe(duplex=True)
            p = ctx.Process(target=_travailleur, args=(asdict(cfg), k, self.n, self.h.t0, self.h.t0_mur, b, sel_base, chiffres, self.uvloop_voulu),
                            name=f"generateur-travailleur-{k}", daemon=bool(cfg.rejeu))
            # (campagne v10, 22/11, vu à sec) avec des robots, le banc d'E1 ouvre dans chaque travailleur son pool de calcul
            # (ProcessPoolExecutor : instanciation des tâches, correcteur) ; un processus « daemon » ne peut pas avoir
            # d'enfants (« un travailleur du générateur est mort au démarrage ») : ces travailleurs-là ne sont pas
            # « daemon » ; leur fin reste bornée (join puis terminate, plus bas) ; le rejeu, qui n'ouvre pas le banc, est
            # inchangé. (Le calcul dans des fils a été écarté : charge/banc_e1.py le déconseille, retard d'envoi mesuré.)
            p.start()
            self.conns.append(a)
            self.procs.append(p)
        # (contradicteur du 22/11, P0-2) un échec AVANT la boucle principale (travailleur mort au démarrage, pas prêt, plus
        # le temps) arrête d'abord les travailleurs : non « daemon » (avec des robots), ils retiendraient sinon la sortie
        # du pilote sans fin ; daemon (rejeu), l'arrêt explicite ne change rien
        try:
            boucle = asyncio.get_running_loop()
            prets = {}
            limite = time.monotonic() + 300
            while len(prets) < self.n:
                for k, c in enumerate(self.conns):
                    if k not in prets and c.poll(0.05):
                        m = c.recv()
                        if m[0] == "pret":
                            prets[k] = m[2]
                if any(not p.is_alive() for p in self.procs):
                    raise SystemExit("un travailleur du générateur est mort au démarrage")
                if time.monotonic() > limite:
                    raise SystemExit("les travailleurs du générateur ne sont pas prêts après 300 s")
                await asyncio.sleep(0)
            self.pids = [prets[k] for k in range(self.n)]
            for k in range(self.n):        # le délai du muet compte dès le « prêt »
                self.recu_a.setdefault(k, time.monotonic())
            # (essai LFM2, quatrième relecture de Sol) l'heure de fermeture de l'atelier (pod/atelier/banc_moteur.py ; posée
            # seulement pour les configurations « essai_min ») revérifiée une fois les travailleurs prêts : si les trois phases et
            # la fin ne tiennent plus, aucune charge n'est envoyée, la raison écrite, l'essai interrompu par le banc
            arret_temps(os.environ, time.time())
            for k, c in enumerate(self.conns):
                boucle.add_reader(c.fileno(), self._lire, k)
                self.envs.append(Envoyeur(c))
            pids = dict(cfg.pids)
            for k, pid in enumerate(self.pids):
                pids[f"travailleur_{k}"] = pid
            robot_info = {**robot_info, "generateur": {"travailleurs": self.n, "pids": self.pids, "boucle": boucle_nom, "gc_gele": g}}
            self._entete(info_graine, robot_info)
            if g is not None:
                self.j.ecrire("gc_gele", t=round(self.h.maintenant(), 4), objets=g, travailleur="pilote")
        except BaseException:
            arreter_travailleurs(self.procs)
            raise
        sondes = [asyncio.create_task(sonde_vllm_reunie(self, cfg.url.rstrip("/") + "/metrics")),
                  asyncio.create_task(sonde_carte(self.j, self.h.maintenant, self.etat, cfg.carte)),
                  asyncio.create_task(sonde_cpu(self.j, self.h.maintenant, self.etat, pids)),
                  asyncio.create_task(self._vidange()), asyncio.create_task(self._surveiller())]
        try:
            await self._piloter(tirages)
            self.fin_envoyee = True
            for e in self.envs:
                e.envoyer(("fin",))
            limite = time.monotonic() + BE.GEN_ATTENTE_FINALE_S   # (sixième relecture de Sol) une source : charge/bornes_essai.py
            # seulement les travailleurs encore vivants (un mort ne répondra jamais : le palier est déjà invalidé)
            while any(k not in self.termines and self.procs[k].is_alive() for k in range(self.n)) and time.monotonic() < limite:
                await asyncio.sleep(0.1)
            self.j.ecrire("fin", t=round(self.h.maintenant(), 4), conversations=sum(x["conversations"] for x in self.termines.values()),
                          coupees=sum(x["coupees"] for x in self.termines.values()), travailleurs_termines=len(self.termines),
                          memoire_max_mio={"pilote": memoire_max_mio(), **{str(k): x.get("memoire_max_mio") for k, x in sorted(self.termines.items())}},
                          gc_gen2=os.environ.get("CHARGE_GC_GEN2", "auto"), invalide=self.invalides or None)
        finally:
            self.etat.arret.set()
            await asyncio.gather(*sondes, return_exceptions=True)
            for c in self.conns:
                try:
                    boucle.remove_reader(c.fileno())
                except (ValueError, OSError):
                    pass
            for p in self.procs:
                p.join(timeout=BE.GEN_JOIN_PAR_TRAVAILLEUR_S)
                if p.is_alive():
                    p.terminate()
            for e in self.envs:
                e.fermer(BE.GEN_FERMER_PAR_ENVOYEUR_S)
            await http.aclose()
            if self.traceur is not None:
                self.traceur.fermer()
            self.j.fermer()
            self._fusionner()
        return self.chemin_fusion


def arret_temps(environ, maintenant: float) -> None:
    """X30_FIN_AU_PLUS_TARD (epoch) et X30_BESOIN_APRES_DEPART_S : SystemExit si le besoin ne tient plus avant la fermeture,
    la raison écrite dans X30_ARRET_TEMPS (lue par banc_moteur.py) ; rien sans ces variables."""
    fin = float(environ.get("X30_FIN_AU_PLUS_TARD") or 0)
    if not fin:
        return
    besoin = float(environ.get("X30_BESOIN_APRES_DEPART_S") or 0)
    if maintenant + besoin <= fin:
        return
    f = environ.get("X30_ARRET_TEMPS")
    if f:
        with open(f, "w") as o:
            json.dump({"reste_s": int(fin - maintenant), "besoin_s": int(besoin), "t": maintenant}, o)
    raise SystemExit(f"temps : {int(fin - maintenant)} s avant la fermeture de l'atelier, {int(besoin)} s demandées : aucune charge envoyée")


def main() -> None:
    p = parser()
    p.description = __doc__
    p.add_argument("--travailleurs", type=int, default=4, help="processus qui jouent les conversations (4)")
    p.add_argument("--uvloop", action="store_true", help="la boucle uvloop, si le paquet est installé")
    p.add_argument("--gc-gen2-jamais", action="store_true", help="aucun passage de la génération 2 du ramasse-miettes (pilote et travailleurs)")
    a = p.parse_args()
    if a.gc_gen2_jamais:
        os.environ["CHARGE_GC_GEN2"] = "jamais"   # hérité par les travailleurs
    cfg = config_depuis(a)
    nom = installer_uvloop(a.uvloop)
    print(f"générateur : {a.travailleurs} travailleurs, boucle {nom}", file=sys.stderr)
    chemin = asyncio.run(Pilote(cfg, a.travailleurs, a.uvloop).lancer())
    print(f"journal : {chemin}")


if __name__ == "__main__":
    main()
