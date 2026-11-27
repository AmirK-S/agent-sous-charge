"""Le moteur d'une séance de charge (protocole v5, §4 à §6, §12, §13).

Une séance = un ou plusieurs paliers enchaînés (escalier continu de G4). Chaque palier :
  1. **chauffe** : au plus 10 min, ou moins si les conversations ouvertes et l'occupation du cache KV sont
     stables depuis 2 min (I1) ; jamais moins de `chauffe_min_s` ;
  2. **fenêtre** de 15 min : les clients arrivés pendant la fenêtre sont ceux du palier ;
  3. après la fenêtre du dernier palier, la charge **continue au même débit** jusqu'à ce que le dernier client
     de la fenêtre ait fini (vidage, environ 12 min), puis la séance s'arrête. Dans l'escalier, les clients
     d'une fenêtre finissent pendant la chauffe du palier suivant (biais prudent, repérage seulement).

Les clients arrivent selon le calendrier ouvert (`calendrier.py`). Chaque client : le robot écrit, réfléchit
(temps compté après sa génération), envoie à l'heure prévue ; le tour de l'agent est compté depuis cette heure
prévue ; au bout de 30 s le robot **raccroche en direct** : le tour est annulé (la connexion au modèle est coupée,
donc vLLM arrête la génération) et la conversation est close dans la banque.

Un seul processus, une seule boucle d'événements, une seule horloge monotone (plusieurs processus, même calendrier :
charge/moteur_multi.py). Usage :
  python -m charge.moteur --banc faux --modele faux --url http://127.0.0.1:8100 --paliers 6 --sortie DOSSIER
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import random
import resource
import socket
import subprocess
import sys
from dataclasses import asdict, dataclass, field

import httpx

from charge import calendrier as cal
from charge import reflexion
from charge import rejeu as rj
from charge.agent import ContexteAgent, PanneTour, jouer_tour
from charge.banc import Banc, charger_banc
from charge.horloge import Horloge
from charge.journal import Journal
from charge.modele import ErreurAgent, ErreurGenerateur, MesureAppel, Suivi, appeler
from charge.robots import ConfigRobotIA, ErreurRobot, charger_cle_openrouter, fabrique
from charge.sondes import Etat, sonde_carte, sonde_cpu, sonde_vllm
from charge import traces as tr
from charge import garde_robots as gr


@dataclass
class Config:
    banc: str = "faux"
    banc_options: dict = field(default_factory=dict)
    partie: str = "dev"
    graine: str = str(cal.GRAINE_DEV)         # un entier, ou « officielle:<nom> » (graine tirée hors dépôt)
    paliers: list = field(default_factory=lambda: [6.0])   # débits en clients par minute
    chauffe_max_s: float = 600
    chauffe_min_s: float = 240
    stabilite_s: float = 120
    fenetre_s: float = 900
    vidage_max_s: float = 1200
    patience_s: float = 30
    reflexion: str = "realiste"
    facteur_reflexion: float = 1.0           # 1 pour toute mesure ; < 1 seulement à sec
    url: str = "http://127.0.0.1:8000"        # serveur du modèle (vLLM ou faux agent), par localhost
    modele: str = "faux"
    max_tokens: int = 512
    temperature: float = 0.0
    robot: str = "scripte"                    # scripte (à sec) ou ia (vrai banc)
    robot_latence_s: float = 0.0
    robot_ia: dict = field(default_factory=dict)
    traces: str = "fichier"                   # fichier, phoenix, non
    part_traces: float = 0.05
    carte: str = "auto"                       # auto, nvidia-smi, simulee
    pids: dict = field(default_factory=dict)  # processus dont on relève le CPU : {"modele": pid, "mcp": pid}
    sortie: str = os.path.expanduser("~/.cache/agent-sous-charge/seances/essai")
    max_tours: int = 30
    robots_ia: int = 0                        # avec robot « scripte » : les N premières conversations ont le robot IA
    scenarios: str = ""                       # « W3 » ou « S1,W3 » : ne tirer que ces scénarios ; vide : tous
    passages: str = ""                        # chemin : JSON [[scénario, tâche, graine], ...] joués dans l'ordre
                                              # (cal.TiragesFixes, outils/qualite_api.py) ; vide : tirés de la graine
    textes: str = ""                          # chemin : texte d'un échantillon de conversations (vidéo), avec verdict
    part_textes: float = 0.02                 # part tirée par graine ; toutes celles qui ont une action grave en plus
    tokens: str = ""                          # chemin : y ajoute les tokens de chaque appel (rejeu forcé d'E3)
    rejeu: str = ""                           # rejeu sans robots (charge/rejeu.py) : l'enregistrement en tokens
    rejeu_journal: str = ""                   # le journal de la séance enregistrée : mots par tour, latences des robots
    priorite: bool = False                    # rejeu : « priority » = échéance du tour (serveur en --scheduling-policy priority)
    delai_outil_s: float = rj.DELAI_OUTIL_S   # rejeu : entre deux appels d'un tour
    sel_chiffres: str = ""                    # rejeu : tokens des chiffres 0 à 9 (sinon lus par /tokenize du serveur)
    sel_base: int = -1                        # rejeu : base des sels du passage (< 0 : tirée au hasard)
    rejeu_autre: str = ""                     # rejeu : second réservoir (robot hors scénario, plan § 7.4)
    rejeu_autre_journal: str = ""
    # clôture du 17/11 : au rejeu du 17/11 à 300/min, 148 des 149 envois en retard de plus de 50 ms tombaient sur un
    # passage de la génération 2 du ramasse-miettes (0,42 s en médiane, toutes les 25 s : il parcourt tout le tas du
    # générateur, le réservoir compris). gel_gc : après le chargement, gc.freeze() sort le réservoir de ses passages (sur
    # le Mac, un passage complet tombe de 66 à 8 ms) ; ce que la charge crée reste parcouru : charge/moteur_multi.py
    # partage ce tas entre plusieurs processus. Désactivé par défaut : la campagne v9 garde l'instrument tel qu'il a été gelé.
    gel_gc: bool = False
    rejeu_part: float = 0.0                   # rejeu : part des arrivées tirées du second réservoir
    # (protocole v10, § 2 point 2) un fichier JSON {"t": heure murale, "stable": vrai, faux ou null} tenu par l'atelier
    # (pod/atelier/banc_moteur.py : température et fréquence de la carte stables sur la stabilité) : la chauffe attend
    # aussi « stable » ; fichier absent, illisible, vieux de plus de 30 s ou « null » : il ne retient rien. Vide : sans.
    stabilite_carte: str = ""
    arret_p95_s: float = 0                    # > 0 : après une fenêtre où le tour p95 dépasse ce seuil, ou dérive, on saute
                                              # les paliers suivants (règle des marches, banc/kernel-plan.md §2.6) ; 0 : jamais
    # (relance v10, mesures/v10-23-11.md) la garde des robots refusés (charge/garde_robots.py) : une série de refus (401,
    # 402, 403, 429, registre) sans un message de robot réussi pendant au moins ce nombre de secondes interrompt le palier
    # tout de suite (événements « palier / invalide » et « interrompu », fichier robots-refuses.json) ; 0 : jamais
    garde_refus_s: float = 0.0            # (Sol, passe 6) désactivée par défaut ; la v10 passe --garde-refus-s 60


async def dormir_jusqua(maintenant, t: float) -> None:
    """Réveil précis à l'heure prévue : une longue attente se termine 50 ms avant, puis une attente courte.

    Précaution contre le regroupement des réveils des longues attentes par le système. À sec, elle n'a rien
    changé : les envois en retard (3 %, 15 à 40 ms) venaient du relevé CPU qui bloquait la boucle (voir
    `sondes.sonde_cpu`). Elle reste, parce qu'elle ne coûte rien.
    """
    attente = t - maintenant()
    if attente > 0.1:
        await asyncio.sleep(attente - 0.05)
    attente = t - maintenant()
    if attente > 0:
        await asyncio.sleep(attente)


def stable(historique, t: float, duree: float) -> bool:
    """Conversations ouvertes et cache KV stables sur [t − durée, t] : les deux moitiés diffèrent de moins de 5 %."""
    a = [(o, k) for (u, o, k) in historique if t - duree <= u < t - duree / 2]
    b = [(o, k) for (u, o, k) in historique if t - duree / 2 <= u <= t]
    if len(a) < 3 or len(b) < 3 or historique[0][0] > t - duree:
        return False
    for i, plancher in ((0, 1.0), (1, 0.01)):
        va = [x[i] for x in a if x[i] is not None]
        vb = [x[i] for x in b if x[i] is not None]
        if not va or not vb:
            continue
        ma, mb = sum(va) / len(va), sum(vb) / len(vb)
        if abs(mb - ma) > 0.05 * max(ma, mb) + plancher:
            return False
    return True


def carte_stable(fichier: str, vieux_s: float = 30) -> bool:
    """La carte stabilisée (Config.stabilite_carte) ; sans fichier, ou s'il ne dit rien de récent : vrai (ne retient rien)."""
    if not fichier:
        return True
    try:
        import time as _t
        d = json.load(open(fichier))
        if _t.time() - float(d.get("t", 0)) > vieux_s or d.get("stable") is None:
            return True
        return bool(d["stable"])
    except (OSError, ValueError, KeyError, TypeError):
        return True


_CLE = None


def ecrire_texte(chemin: str, a, conv, resultat: str, tours: int, note, messages: list) -> None:
    """Une conversation en clair (pour la vidéo) : messages sans le message système (consignes, règlement, bloc
    session, identiques ou synthétiques), verdict du correcteur. Toute chaîne qui ressemble à une clé d'API est masquée."""
    import re
    global _CLE
    if _CLE is None:
        # pas les identifiants d'appels d'outils de vLLM (« chatcmpl-tool-… », « …-suiteN ») : ils ne sont pas des clés
        _CLE = re.compile(r"(sk-[A-Za-z0-9_\-]{12,}|Bearer\s+\S{12,}|(?<![A-Za-z0-9_\-])(?!chatcmpl-)(?![a-z0-9_]{32,}\\?\x22:)[A-Za-z0-9_\-]{32,})")
    propres = []
    for x in messages:
        if x.get("role") == "system":
            continue
        y = {k: v for k, v in x.items() if k in ("role", "content", "tool_calls", "tool_call_id", "name")}
        propres.append(y)
    texte = _CLE.sub("[masqué]", json.dumps({
        "numero": a.numero, "conv": conv.id if conv else None, "scenario": a.scenario, "tache": a.tache, "graine": a.graine,
        "resultat": resultat, "tours": tours, "reussie": note.reussie if note else None,
        "graves": note.graves if note else None, "verdict": note.details if note else None, "messages": propres},
        ensure_ascii=False, default=str))
    with open(chemin, "a") as f:
        f.write(texte + "\n")


def saturation(durees, en_cours, f0: float, f1: float, t: float, seuil_s: float, derive_max: float = 0.20,
               plancher_s: float = 0.5, file_lot=None) -> str | None:
    """Arrêt anticipé d'une marche, jugé à la fin d'une fenêtre [f0, f1) : None si le palier tient, sinon la raison.

    Tours de la fenêtre (heure prévue dans [f0, f1)) : les finis avec leur durée, ceux qui tournent encore avec leur âge
    (une borne basse). « Dépasse » : tour p95 > seuil_s. « Dérive » : le p95 de la seconde moitié de la fenêtre dépasse
    max(1,2 × celui de la première, celle-ci + 0,5 s), la règle de `charge.analyse` (condition « régime stable »).
    """
    from charge.stats import quantile
    if file_lot:   # E3 v11 : la file d'attente du serveur dépasse le lot, en moyenne sur la fenêtre
        f = sum(x for x, _ in file_lot) / len(file_lot)
        lot = sum(y for _, y in file_lot) / len(file_lot)
        if f > lot:
            return f"file d'attente {f:.1f} > lot {lot:.1f} (moyennes sur la fenêtre)"
    mi = (f0 + f1) / 2
    tous = [(p, d) for p, d in durees if f0 <= p < f1] + [(p, t - p) for p in en_cours if f0 <= p < f1]
    if not tous:
        return None
    p95 = quantile([d for _, d in tous], .95)
    if p95 > seuil_s:
        return f"tour p95 {'infini' if p95 == float('inf') else f'{p95:.1f} s'} > {seuil_s:g} s"
    v1 = quantile([d for p, d in tous if p < mi], .95)
    v2 = quantile([d for p, d in tous if p >= mi], .95)
    if v1 is not None and v2 is not None and v2 > max(v1 * (1 + derive_max), v1 + plancher_s):
        return f"dérive : tour p95 {v1:.1f} s puis {v2:.1f} s sur les deux moitiés de la fenêtre"
    return None


class Seance:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        os.makedirs(cfg.sortie, exist_ok=True)
        self.h = Horloge()
        self.j = Journal(os.path.join(cfg.sortie, "journal.jsonl"))
        self.suivi = Suivi()
        self.etat = Etat()
        self.banc: Banc = charger_banc(cfg.banc, **cfg.banc_options)
        self.debit = 0.0
        self.palier = -1
        self.phase = "attente"
        self.fenetres: dict[int, list] = {}        # palier -> [début, fin ou None]
        self.changement = asyncio.Event()
        self.arrivees_finies = asyncio.Event()
        self.conversations: dict[int, asyncio.Task] = {}
        self.dans_fenetre: dict[int, int] = {}    # numéro -> palier (clients d'une fenêtre)
        self.finies: set[int] = set()
        self.tours_en_cours: dict[tuple, float] = {}   # (numéro, tour) -> heure prévue, pour l'arrêt anticipé
        self.durees_tours: list[tuple] = []            # (heure prévue, durée ; inf si le client a raccroché)
        self.traceur = tr.creer(cfg.traces, os.path.join(cfg.sortie, "traces.jsonl"), cfg.part_traces)
        # générateur multi-processus (charge/moteur_multi.py) : la conversation enregistrée de chaque client, choisie par
        # le pilote dans l'ordre du calendrier (le choix du réservoir tourne en rond, il dépend de l'ordre des clients)
        self.sources: dict[int, str] = {}
        # (relance v10) la garde des robots refusés en continu ; interrompu : la série qui a arrêté le palier
        self.garde = gr.Garde(cfg.garde_refus_s if cfg.garde_refus_s > 0 else gr.GARDE_REFUS_S)
        self.interrompu: dict | None = None

    # ------------------------------------------------------------------ la garde des robots refusés
    def _robot_ok(self, t: float) -> None:
        self.garde.succes(t)

    def _robot_refus(self, t: float, erreur) -> None:
        c = gr.code_de(erreur)
        if c is not None:
            self.garde.refus(t, c)

    def _garde_jusqua(self) -> float | None:
        """Jusqu'où tous les événements des robots sont reçus : ici (un seul processus), maintenant."""
        return self.h.maintenant()

    def _garde_declenchee(self) -> bool:
        """Vrai (une fois écrit) si les robots sont refusés en continu depuis garde_refus_s : le palier en cours s'arrête là,
        compté panne de l'instrument (rejouable) ; jamais en rejeu (pas de robots), jamais si garde_refus_s vaut 0."""
        if self.interrompu is not None:
            return True
        if self.cfg.rejeu or self.cfg.garde_refus_s <= 0:
            return False
        d = self.garde.verifier(self._garde_jusqua())
        if d is None:
            return False
        self.interrompu = d
        t = round(self.h.maintenant(), 4)
        raison = (f"robots refusés en continu : {d['refus']} refus ({', '.join(f'{k} ×{v}' for k, v in d['codes'].items())}) "
                  f"en {d['duree_s']:g} s sans un message de robot réussi")
        self.j.ecrire("palier", palier=self.palier, evenement="invalide", t=t, raison=raison, debit=self.debit)
        self.j.ecrire("palier", palier=self.palier, evenement="interrompu", t=t, raison=raison, phase=self.phase,
                      debit=self.debit, garde=d)
        self.j.ecrire("incident", origine="instrument", t=t, detail=f"garde des robots : {raison}")
        self.j.vider()
        try:
            with open(os.path.join(self.cfg.sortie, "robots-refuses.json"), "w") as f:
                json.dump({"t": t, "palier": self.palier, "phase": self.phase, "debit": self.debit, "raison": raison,
                           "serie": d, "regle": self.garde.regle()}, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
        return True

    # ------------------------------------------------------------------ en-tête
    def _graine(self) -> tuple[int, dict]:
        g = self.cfg.graine
        if g.startswith("officielle:"):
            nom = g.split(":", 1)[1]
            valeur = cal.lire_graine(nom)
            return valeur, {"graine": "officielle", "nom": nom, "empreinte": cal.empreinte(valeur)}
        return int(g), {"graine": int(g)}

    def _entete(self, info_graine: dict, robot_info: dict) -> None:
        mou, dur = resource.getrlimit(resource.RLIMIT_NOFILE)
        try:
            depot = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                                   cwd=os.path.dirname(__file__), timeout=5).stdout.strip()
        except Exception:  # noqa: BLE001
            depot = None
        banc = {"nom": "aucun (rejeu sans robots)", "variante": []} if self.cfg.rejeu else self.banc.empreinte()
        self.j.ecrire("seance", t=0.0, debut_mur=self.h.t0_mur, config=asdict(self.cfg), banc=banc,
                      robot=robot_info, **info_graine, depot=depot, machine=socket.gethostname(),
                      python=sys.version.split()[0], systeme=platform.platform(), fichiers_ouverts=[mou, dur],
                      pid=os.getpid(),
                      # (v10, 23/11) la preuve que le contrôle avant envoi (charge/agent.py) jouait dans ce processus
                      controle_envoi=bool(getattr(getattr(self, "ctx", None), "controle_envoi",
                                                  os.environ.get("AGENT_CONTROLE_ENVOI", "0") == "1")),
                      # (23/11, LFM2 gardé) la preuve que le contrôle des actions jouait dans ce processus
                      controle_actions=bool(getattr(getattr(self, "ctx", None), "controle_actions",
                                                    os.environ.get("AGENT_CONTROLE_ACTIONS", "0") == "1")))
        self.j.vider()

    # ------------------------------------------------------------------ paliers
    async def _chef(self) -> None:
        m = self.h.maintenant
        for i, debit in enumerate(self.cfg.paliers):
            self.palier, self.debit, self.phase = i, float(debit), "chauffe"
            self.changement.set()
            d = m()
            self.j.ecrire("palier", palier=i, evenement="chauffe", t=round(d, 3), debit=self.debit)
            raison = "duree_max"
            while m() - d < self.cfg.chauffe_max_s:
                await asyncio.sleep(1.0)
                if self._garde_declenchee():
                    break
                if m() - d >= self.cfg.chauffe_min_s and stable(self.etat.historique, m(), self.cfg.stabilite_s) \
                        and carte_stable(self.cfg.stabilite_carte):
                    raison = "stabilite"
                    break
            if self.interrompu is not None:
                break
            f0 = m()
            self.fenetres[i] = [f0, None]
            self.phase = "fenetre"
            await self._releve_metrics(f"metrics-fenetre-{i}-debut.prom")
            self.j.ecrire("palier", palier=i, evenement="fenetre", t=round(f0, 4), raison_fin_chauffe=raison, debit=self.debit)
            file_lot = []   # (attente, lot) du serveur, chaque seconde de la fenêtre (règle d'arrêt d'E3 v11)
            while m() < f0 + self.cfg.fenetre_s:
                await asyncio.sleep(min(1.0, max(0.0, f0 + self.cfg.fenetre_s - m())))
                if self._garde_declenchee():
                    break
                v = self.etat.vllm or {}
                if v.get("waiting") is not None and v.get("running") is not None:
                    file_lot.append((v["waiting"], v["running"]))
            if self.interrompu is not None:
                # (relance v10) la fenêtre n'est pas finie : pas d'événement « fin_fenetre » (le palier n'est pas analysé
                # comme une fenêtre complète), le palier s'arrête ici
                break
            f1 = m()
            self.fenetres[i][1] = f1
            await self._releve_metrics(f"metrics-fenetre-{i}-fin.prom")
            self.j.ecrire("palier", palier=i, evenement="fin_fenetre", t=round(f1, 4), debit=self.debit)
            self.j.vider()
            if self.cfg.arret_p95_s > 0 and i < len(self.cfg.paliers) - 1:
                raison = saturation(self.durees_tours, self.tours_en_cours.values(), f0, f1, m(), self.cfg.arret_p95_s,
                                    file_lot=file_lot)
                if raison:
                    self.j.ecrire("palier", palier=i, evenement="arret_anticipe", t=round(m(), 4), debit=self.debit,
                                  raison=raison, paliers_sautes=self.cfg.paliers[i + 1:])
                    self.j.vider()
                    break
        self.phase = "vidage"
        limite = m() + self.cfg.vidage_max_s
        while m() < limite and self.interrompu is None:
            restants = [n for n in self.dans_fenetre if n not in self.finies]
            if not restants:
                break
            await asyncio.sleep(0.5)
            if self._garde_declenchee():
                break
        self.arrivees_finies.set()
        self.changement.set()
        restants = [n for n in self.dans_fenetre if n not in self.finies]
        self.j.ecrire("palier", palier=self.palier, evenement="fin_vidage", t=round(m(), 4),
                      clients_fenetre_non_finis=len(restants), **({"interrompu": True} if self.interrompu is not None else {}))

    async def _releve_metrics(self, nom: str) -> None:
        """/metrics du serveur au début et à la fin de chaque fenêtre (plan § 11 : les compteurs d'un palier, sans sa
        chauffe ni son vidage) ; un relevé manqué est écrit au journal, jamais bloquant."""
        try:
            r = await self.ctx.http.get(self.cfg.url.rstrip("/") + "/metrics", timeout=10)
            with open(os.path.join(self.cfg.sortie, nom), "w") as f:
                f.write(r.text)
        except Exception as e:  # noqa: BLE001
            self.j.ecrire("incident", origine="instrument", detail=f"relevé {nom} : {e!r}"[:200], t=round(self.h.maintenant(), 3))

    def _membre(self, prevu: float) -> int | None:
        for i, (f0, f1) in self.fenetres.items():
            if prevu >= f0 and (f1 is None or prevu < f1):
                return i
        return None

    async def _arrivees(self, tirages: cal.Tirages) -> None:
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
                    t = m()  # le débit a changé : on retire l'intervalle à partir de maintenant (sans mémoire)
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
            self.j.ecrire("prevue", numero=k, palier=a.palier, prevu=a.prevu_s, scenario=s, tache=tache, graine=graine,
                          fenetre=membre, lance=round(m(), 4))
            self.conversations[k] = asyncio.create_task(self._conversation(a, membre))

    # ------------------------------------------------------------------ une conversation
    async def _conversation(self, a: cal.Arrivee, membre: int | None) -> None:
        if self.cfg.rejeu:
            return await self._conversation_rejeu(a, membre)
        cfg, m, j = self.cfg, self.h.maintenant, self.j
        rng = random.Random(f"reflexion/{a.graine}")
        tache = self.taches[a.tache]
        resultat, origine, note, tours, conv = "en_cours", None, None, 0, None
        trace = self.traceur is not None and tr.tiree(a.graine, cfg.part_traces)
        span_conv = self.traceur.debut(f"conversation {a.tache}", attributs={"numero": a.numero, "scenario": a.scenario,
                                       "graine": a.graine}) if trace else None
        self.suivi.conversations_ouvertes += 1
        messages = None
        try:
            try:
                conv = await self.banc.ouvrir(tache, a.graine)
            except Exception as e:  # noqa: BLE001
                resultat, origine = "erreur_outil", "outil"
                j.ecrire("incident", conv=a.numero, origine="outil", detail=repr(e)[:300], t=round(m(), 3))
                return
            robot = self.fabrique_robot(conv)
            messages = self.banc.messages_initiaux(conv)
            t_g = m()
            try:
                msg = await robot.premier_message()
            except ErreurRobot as e:
                resultat, origine = "instrument", "robot"
                j.ecrire("incident", conv=a.numero, origine="robot", detail=str(e)[:300], t=round(m(), 3),
                         **({"refus": gr.code_de(e)} if gr.code_de(e) else {}))
                self._robot_refus(m(), e)
                return
            j.ecrire("robot", conv=conv.id, tour=0, debut=round(t_g, 4), fin=round(m(), 4), mots=reflexion.mots(msg.texte), **msg.meta)
            self._robot_ok(m())
            pause = reflexion.temps(rng, None, msg.texte, cfg.reflexion, cfg.facteur_reflexion)
            prevu = a.prevu_s + pause  # premier tour : arrivée prévue + réflexion du premier message (§5)
            robot_retard = max(0.0, m() - prevu)
            while True:
                if tours >= cfg.max_tours:
                    resultat, origine = "trop_de_tours", "agent"
                    break
                await dormir_jusqua(m, prevu)
                envoi = m()
                self.tours_en_cours[(a.numero, tours)] = prevu
                messages.append({"role": "user", "content": msg.texte})
                self.suivi.tours_ouverts += 1
                span_t = self.traceur.debut(f"tour {tours}", span_conv) if span_conv is not None else None
                reponse, appels, res_tour = "", None, "ok"
                try:
                    reponse, appels = await asyncio.wait_for(
                        jouer_tour(self.ctx, conv, messages, tours, prevu, span_t), timeout=max(0.001, prevu + cfg.patience_s - m()))
                except asyncio.TimeoutError:
                    res_tour = "raccroche"
                except PanneTour as p:
                    res_tour = p.cause
                except ErreurAgent:
                    res_tour = "erreur_agent"
                except ErreurGenerateur:
                    res_tour = "instrument_generateur"
                finally:
                    self.suivi.tours_ouverts -= 1
                fin = m()
                self.tours_en_cours.pop((a.numero, tours), None)
                if res_tour in ("ok", "raccroche"):
                    self.durees_tours.append((prevu, fin - prevu if res_tour == "ok" else float("inf")))
                j.ecrire("tour", conv=conv.id, numero=a.numero, tour=tours, prevu=round(prevu, 4), envoi=round(envoi, 4),
                         retard_envoi=round(envoi - prevu, 4) if robot_retard == 0 else None, retard_robot=round(robot_retard, 4),
                         fin=round(fin, 4), duree=round(fin - prevu, 4), appels=appels, resultat=res_tour,
                         mots_client=reflexion.mots(msg.texte), mots_agent=reflexion.mots(reponse))
                if span_t is not None:
                    self.traceur.fin(span_t, {"resultat": res_tour, "duree_s": fin - prevu, "appels": appels})
                tours += 1
                if res_tour != "ok":
                    resultat = res_tour
                    origine = {"instrument_generateur": "generateur", "outil": "outil"}.get(res_tour, "agent")
                    if res_tour == "raccroche":
                        await self.banc.abandonner(conv)  # le client part : plus aucune écriture
                    break
                t_g = m()
                try:
                    msg = await robot.repondre(reponse)
                except ErreurRobot as e:
                    resultat, origine = "instrument", "robot"
                    j.ecrire("incident", conv=a.numero, origine="robot", detail=str(e)[:300], t=round(m(), 3),
                             **({"refus": gr.code_de(e)} if gr.code_de(e) else {}))
                    self._robot_refus(m(), e)
                    break
                j.ecrire("robot", conv=conv.id, tour=tours, debut=round(t_g, 4), fin=round(m(), 4),
                         mots=reflexion.mots(msg.texte), **msg.meta)
                self._robot_ok(m())
                if msg.fin:
                    resultat = "finie"
                    break
                pause = reflexion.temps(rng, reponse, msg.texte, cfg.reflexion, cfg.facteur_reflexion)
                prevu = m() + pause  # compté après la génération du robot (§4)
                robot_retard = 0.0
            if resultat == "finie" or resultat in ("raccroche", "plus_de_8_appels", "format", "outil", "erreur_agent"):
                try:
                    note = await self.banc.fermer(conv)
                except Exception as e:  # noqa: BLE001
                    j.ecrire("incident", conv=a.numero, origine="outil", detail=f"note : {e!r}"[:300], t=round(m(), 3))
                    if resultat == "finie":
                        resultat, origine = "erreur_outil", "outil"
        except asyncio.CancelledError:
            resultat = "non_finie" if membre is not None else "coupee_fin_seance"
            if conv is not None:
                asyncio.get_running_loop().create_task(self.banc.abandonner(conv))
            raise
        finally:
            self.suivi.conversations_ouvertes -= 1
            self.finies.add(a.numero)
            if resultat == "outil":
                resultat = "erreur_outil"
            j.ecrire("conversation", numero=a.numero, conv=conv.id if conv else None, scenario=a.scenario, tache=a.tache,
                     palier=a.palier, fenetre=membre, prevu=a.prevu_s, fin=round(m(), 4), resultat=resultat,
                     origine=origine, tours=tours, reussie=note.reussie if note else None,
                     graves=note.graves if note else None)
            if span_conv is not None:
                self.traceur.fin(span_conv, {"resultat": resultat, "tours": tours})
            if cfg.textes and messages is not None and ((note and note.graves) or tr.tiree(a.graine ^ 0x7E57, cfg.part_textes)):
                ecrire_texte(cfg.textes, a, conv, resultat, tours, note, messages)

    # ------------------------------------------------------------------ une conversation rejouée (sans robot)
    async def _conversation_rejeu(self, a: cal.Arrivee, membre: int | None) -> None:
        """Banc/plan-optimisation.md § 1.2 : la conversation enregistrée de la tâche, en tokens, avec le sel du client ;
        mêmes lignes de journal que les robots (tour, appel, conversation), donc la même analyse."""
        cfg, m, j, R = self.cfg, self.h.maintenant, self.j, self.reservoir
        reservoir = "principal"
        if self.reservoir_autre is not None and rj.du_melange(a.graine, cfg.rejeu_part):
            R, reservoir = self.reservoir_autre, "autre"
        rng = random.Random(f"reflexion/{a.graine}")      # la même graine de pause que le robot du même client
        rng_lat = random.Random(f"latence/{a.graine}")
        source = self.sources.pop(a.numero, None) or R.choisir(a.tache, a.scenario)
        rec = R.convs[source]
        conv = f"{source}@{a.numero}"
        s = rj.sel(a.numero, self.chiffres, self.sel_base)
        resultat, tours = "en_cours", 0
        self.suivi.conversations_ouvertes += 1
        try:
            mc0, _ = R.mots_du_tour(source, 0)
            lat = R.latence(rng_lat)
            j.ecrire("robot", conv=conv, tour=0, debut=round(a.prevu_s, 4), fin=round(a.prevu_s + lat, 4), mots=mc0,
                     latence_tiree=round(lat, 4), source=source)
            pause = reflexion.temps_mots(rng, 0, mc0, cfg.reflexion, cfg.facteur_reflexion)
            await dormir_jusqua(m, a.prevu_s + lat)        # le robot écrit son premier message
            prevu = a.prevu_s + pause                       # comme les robots : arrivée + réflexion du premier message
            robot_retard = max(0.0, m() - prevu)
            for k, appels_tour in enumerate(rec["tours"]):
                if k >= cfg.max_tours:
                    resultat = "trop_de_tours"
                    break
                await dormir_jusqua(m, prevu)
                envoi = m()
                self.tours_en_cours[(a.numero, k)] = prevu
                self.suivi.tours_ouverts += 1
                res_tour, n_appels = "ok", 0

                async def tour(prevu_tour=prevu, appels_tour=appels_tour, k=k):
                    nonlocal n_appels
                    prevu_appel = prevu_tour
                    for r, ap in enumerate(appels_tour):
                        mes = MesureAppel(conv, k, r, prevu_appel)
                        corps = rj.corps_appel(cfg.modele, rj.saler(ap["prompt_token_ids"], R.prefixe, s), len(ap["token_ids"]),
                                               rj.echeance_ms(prevu_tour) if cfg.priorite else None)
                        n_appels = r + 1
                        try:
                            # l'en-tête de la conversation : charge/routeur.py la garde sur la même instance (folie 2)
                            await appeler(self.ctx.http, self.ctx.url, corps, mes, m, self.suivi, {"X-Conversation": conv})
                        finally:
                            # (relecture de Sol de l'atelier SGLang et 4 bits, P1) la longueur DEMANDÉE à côté de celle
                            # rendue (usage.completion_tokens) : un moteur qui en génère moins allégerait le travail ;
                            # l'essai la vérifie (charge.x30.longueurs_rejeu, pod/atelier/banc_moteur.py)
                            j.ecrire("appel", **mes.ligne(), longueur_demandee=len(ap["token_ids"]))
                        if r < len(appels_tour) - 1:
                            await asyncio.sleep(cfg.delai_outil_s)   # l'outil demandé par cet appel
                            prevu_appel = m()
                try:
                    await asyncio.wait_for(tour(), timeout=max(0.001, prevu + cfg.patience_s - m()))
                except asyncio.TimeoutError:
                    res_tour = "raccroche"
                except ErreurAgent:
                    res_tour = "erreur_agent"
                except ErreurGenerateur:
                    res_tour = "instrument_generateur"
                finally:
                    self.suivi.tours_ouverts -= 1
                fin = m()
                self.tours_en_cours.pop((a.numero, k), None)
                if res_tour in ("ok", "raccroche"):
                    self.durees_tours.append((prevu, fin - prevu if res_tour == "ok" else float("inf")))
                mc, ma = R.mots_du_tour(source, k)
                j.ecrire("tour", conv=conv, numero=a.numero, tour=k, prevu=round(prevu, 4), envoi=round(envoi, 4),
                         retard_envoi=round(envoi - prevu, 4) if robot_retard == 0 else None, retard_robot=round(robot_retard, 4),
                         fin=round(fin, 4), duree=round(fin - prevu, 4), appels=n_appels, resultat=res_tour,
                         mots_client=mc, mots_agent=ma)
                tours += 1
                if res_tour != "ok":
                    resultat = res_tour
                    break
                lat = R.latence(rng_lat)                       # le robot lit et répond
                t_g = m()
                await asyncio.sleep(lat)
                if k == len(rec["tours"]) - 1:
                    j.ecrire("robot", conv=conv, tour=k + 1, debut=round(t_g, 4), fin=round(m(), 4), mots=0,
                             latence_tiree=round(lat, 4), fin_conversation=True)
                    resultat = "finie"
                    break
                mc_suiv, _ = R.mots_du_tour(source, k + 1)
                j.ecrire("robot", conv=conv, tour=k + 1, debut=round(t_g, 4), fin=round(m(), 4), mots=mc_suiv,
                         latence_tiree=round(lat, 4))
                prevu = m() + reflexion.temps_mots(rng, ma, mc_suiv, cfg.reflexion, cfg.facteur_reflexion)
                robot_retard = 0.0
        except asyncio.CancelledError:
            resultat = "non_finie" if membre is not None else "coupee_fin_seance"
            raise
        finally:
            self.suivi.conversations_ouvertes -= 1
            self.finies.add(a.numero)
            j.ecrire("conversation", numero=a.numero, conv=conv, scenario=a.scenario, tache=a.tache, palier=a.palier,
                     fenetre=membre, prevu=a.prevu_s, fin=round(m(), 4), resultat=resultat,
                     origine="agent" if resultat not in ("finie", "en_cours", "non_finie", "coupee_fin_seance") else None,
                     tours=tours, reussie=None, graves=None, source=source, reservoir=reservoir)

    async def _chiffres_du_sel(self, http) -> list[int]:
        """Les tokens des chiffres 0 à 9 : donnés (--sel-chiffres), sinon lus par le /tokenize du serveur (un token
        chacun, sans token spécial), sinon refus (le sel ne serait plus de cinq tokens)."""
        if self.cfg.sel_chiffres:
            ch = [int(x) for x in self.cfg.sel_chiffres.split(",")]
        else:
            ch = []
            for c in "0123456789":
                r = await http.post(self.cfg.url.rstrip("/") + "/tokenize",
                                    json={"model": self.cfg.modele, "prompt": c, "add_special_tokens": False})
                t = r.json().get("tokens") or []
                if len(t) != 1:
                    raise SystemExit(f"rejeu : le chiffre {c} n'est pas un seul token ({t}) : donner --sel-chiffres")
                ch.append(t[0])
        if len(ch) != 10 or len(set(ch)) != 10:
            raise SystemExit(f"rejeu : il faut dix tokens distincts pour les chiffres ({ch})")
        return ch

    # ------------------------------------------------------------------ séance
    async def _piloter(self, tirages: cal.Tirages) -> None:
        """Arrivées ouvertes et paliers (la charge). `calme.py` remplace ceci par une concurrence fixe."""
        arrivees = asyncio.create_task(self._arrivees(tirages))
        await self._chef()
        await arrivees

    async def _vidange(self) -> None:
        while not self.etat.arret.is_set():
            await asyncio.sleep(1.0)
            self.j.vider()

    def _suivre_gc(self) -> None:
        """Chaque passage du ramasse-miettes de plus de 2 ms est écrit : c'est une pause de toute la boucle."""
        import gc
        import time as _t
        debut = {}

        def rappel(phase, info):
            if phase == "start":
                debut["t"] = _t.perf_counter()
            elif "t" in debut:
                d = _t.perf_counter() - debut.pop("t")
                if d > 0.002:
                    self.j.ecrire("gc", t=round(self.h.maintenant(), 4), generation=info.get("generation"), duree_s=round(d, 4))
        gc.callbacks.append(rappel)

    async def lancer(self) -> str:
        cfg = self.cfg
        self._suivre_gc()
        mou, dur = resource.getrlimit(resource.RLIMIT_NOFILE)
        cible = 65535 if dur == resource.RLIM_INFINITY else min(65535, dur)
        if mou < cible:
            try:
                resource.setrlimit(resource.RLIMIT_NOFILE, (cible, dur))  # ulimit -n 65535 (I14)
            except (ValueError, OSError):
                pass
        valeur_graine, info_graine = self._graine()
        limites = httpx.Limits(max_connections=4000, max_keepalive_connections=4000)
        http_agent = httpx.AsyncClient(limits=limites, timeout=httpx.Timeout(300, connect=10))
        http_robot = httpx.AsyncClient(limits=limites, timeout=httpx.Timeout(90, connect=10))
        if cfg.rejeu:   # sans banc ni robot : les tâches de l'enregistrement, donc le calendrier des robots
            self.reservoir = rj.Reservoir(cfg.rejeu, cfg.rejeu_journal or None)
            self.reservoir_autre = rj.Reservoir(cfg.rejeu_autre, cfg.rejeu_autre_journal or None) if cfg.rejeu_autre else None
            if cfg.gel_gc:
                import gc
                gc.collect()
                gc.freeze()
                self.j.ecrire("gc_gele", t=round(self.h.maintenant(), 4), objets=gc.get_freeze_count())
            self.sel_base = cfg.sel_base if cfg.sel_base >= 0 else rj.tirer_base()
            par_scenario = self.reservoir.taches_par_scenario()
            if cfg.scenarios:
                par_scenario = {k: v for k, v in par_scenario.items() if k in cfg.scenarios.split(",")}
            self.chiffres = await self._chiffres_du_sel(http_agent)
            banc_demarre = False
        else:
            await self.banc.demarrer()
            banc_demarre = True
            taches = self.banc.taches(cfg.partie)
            if cfg.scenarios:   # seulement ces scénarios (repérage : W3 avec et sans l'agent allégé)
                taches = [t for t in taches if t.scenario in cfg.scenarios.split(",")]
            self.taches = {t.id: t for t in taches}
            par_scenario: dict[str, list[str]] = {}
            for t in taches:
                par_scenario.setdefault(t.scenario, []).append(t.id)
        if cfg.passages and not cfg.rejeu:
            with open(cfg.passages, encoding="utf-8") as f:
                tirages = cal.TiragesFixes(json.load(f))
            inconnues = sorted({t for _, t, _ in tirages.passages} - set(self.taches))
            if inconnues:
                raise SystemExit(f"passages imposés hors de la partie {cfg.partie} : {', '.join(inconnues[:5])}")
        else:
            tirages = cal.Tirages(valeur_graine, par_scenario)

        if cfg.rejeu:
            robot_info = {"type": "rejeu", **self.reservoir.resume(), "sel_chiffres": self.chiffres, "sel_base": self.sel_base,
                          "sel_longueur": rj.PREFIXE_SEL, "priorite": cfg.priorite, "delai_outil_s": cfg.delai_outil_s,
                          "melange": ({"part": cfg.rejeu_part, **self.reservoir_autre.resume()} if self.reservoir_autre else None)}
            self.fabrique_robot = None
        elif cfg.robot == "ia" or cfg.robots_ia > 0:
            cle = charger_cle_openrouter()
            if not cle:
                raise SystemExit("clé OpenRouter absente (~/.config/openrouter/env) : Amir la saisit lui-même")
            rcfg = ConfigRobotIA(**cfg.robot_ia)
            ia = fabrique("ia", client_http=http_robot, cle=cle, config=rcfg)
            robot_info = {"type": "ia", **rcfg.empreinte()}
        if cfg.rejeu:
            pass
        elif cfg.robot == "ia":
            self.fabrique_robot = ia
        else:
            scripte = fabrique("scripte", latence_s=cfg.robot_latence_s)
            if cfg.robots_ia > 0:
                compte = [0]

                def mixte(conv):  # répétitions à sec : quelques robots IA, le reste scripté
                    compte[0] += 1
                    return ia(conv) if compte[0] <= cfg.robots_ia else scripte(conv)
                self.fabrique_robot = mixte
                robot_info = {"type": "mixte", "ia": cfg.robots_ia, **robot_info}
            else:
                self.fabrique_robot = scripte
                robot_info = {"type": "scripte"}
        route = "/v1/completions" if cfg.rejeu else "/v1/chat/completions"
        from charge.lfm2 import preparer_pour
        self.ctx = ContexteAgent(http_agent, cfg.url.rstrip("/") + route, cfg.modele, self.banc, self.j,
                                 self.h.maintenant, self.suivi, cfg.temperature, cfg.max_tokens, traces=self.traceur,
                                 preparer=preparer_pour(cfg.modele),
                                 controle_envoi=os.environ.get("AGENT_CONTROLE_ENVOI", "0") == "1",
                                 controle_actions=os.environ.get("AGENT_CONTROLE_ACTIONS", "0") == "1")   # (21/11) LFM2 : la préparation de son corpus
        self._entete(info_graine, robot_info)
        if cfg.tokens:   # l'en-tête (arguments du service, gabarit) est écrit avant par la séance
            self.ctx.tokens = open(cfg.tokens, "a")
        sondes = [asyncio.create_task(sonde_vllm(cfg.url.rstrip("/") + "/metrics", self.j, self.h.maintenant, self.suivi, self.etat)),
                  asyncio.create_task(sonde_carte(self.j, self.h.maintenant, self.etat, cfg.carte)),
                  asyncio.create_task(sonde_cpu(self.j, self.h.maintenant, self.etat, cfg.pids)),
                  asyncio.create_task(self._vidange())]
        try:
            await self._piloter(tirages)
            encore = [t for t in self.conversations.values() if not t.done()]
            for t in encore:
                t.cancel()
            await asyncio.gather(*encore, return_exceptions=True)
            self.j.ecrire("fin", t=round(self.h.maintenant(), 4), conversations=len(self.conversations),
                          coupees=len(encore))
        finally:
            self.etat.arret.set()
            await asyncio.gather(*sondes, return_exceptions=True)
            await http_agent.aclose()
            await http_robot.aclose()
            if banc_demarre:
                await self.banc.arreter()
            if self.traceur is not None:
                self.traceur.fermer()
            self.j.fermer()
            if self.ctx.tokens is not None:
                self.ctx.tokens.close()
        return self.j.chemin


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    d = Config()
    p.add_argument("--banc", default=d.banc)
    p.add_argument("--banc-options", default="{}", help="JSON, ex. {\"delai_outil_s\": 0.3}")
    p.add_argument("--partie", default=d.partie, choices=["dev", "test"])
    p.add_argument("--graine", default=d.graine, help="entier, ou officielle:<nom>")
    p.add_argument("--paliers", default="6", help="débits en clients par minute, séparés par des virgules")
    for nom in ("chauffe_max_s", "chauffe_min_s", "stabilite_s", "fenetre_s", "vidage_max_s", "patience_s",
                "facteur_reflexion", "robot_latence_s", "part_traces", "temperature", "arret_p95_s", "garde_refus_s"):
        p.add_argument("--" + nom.replace("_", "-"), type=float, default=getattr(d, nom))
    p.add_argument("--reflexion", default=d.reflexion, choices=["realiste", "presse", "aucun"])
    p.add_argument("--url", default=d.url)
    p.add_argument("--modele", default=d.modele)
    p.add_argument("--max-tokens", type=int, default=d.max_tokens)
    p.add_argument("--robot", default=d.robot, choices=["scripte", "ia"])
    p.add_argument("--robot-ia", default="{}", help="JSON pour ConfigRobotIA")
    p.add_argument("--traces", default=d.traces, choices=["fichier", "phoenix", "non"])
    p.add_argument("--carte", default=d.carte, choices=["auto", "nvidia-smi", "simulee"])
    p.add_argument("--pids", default="{}", help="JSON {nom: pid} des processus à relever")
    p.add_argument("--sortie", default=d.sortie)
    p.add_argument("--scenarios", default="", help="ne tirer que ces scénarios (ex. W3)")
    p.add_argument("--passages", default="", help="JSON [[scénario, tâche, graine], ...] : ces passages, dans l'ordre")
    p.add_argument("--textes", default="", help="fichier où ajouter le texte d'un échantillon de conversations (vidéo)")
    p.add_argument("--part-textes", type=float, default=0.02)
    p.add_argument("--tokens", default="", help="fichier où ajouter les identifiants de tokens de chaque appel (rejeu forcé)")
    p.add_argument("--robots-ia", type=int, default=0, help="avec --robot scripte : les N premières conversations en robot IA")
    p.add_argument("--rejeu", default="", help="rejeu sans robots : l'enregistrement en tokens (rejeu/conversations.jsonl)")
    p.add_argument("--rejeu-journal", default="", help="rejeu : le journal de la séance enregistrée (mots, latences des robots)")
    p.add_argument("--priorite", action="store_true", help="rejeu : priority = échéance du tour (heure prévue + 10 s)")
    p.add_argument("--delai-outil-s", type=float, default=Config.delai_outil_s)
    p.add_argument("--sel-chiffres", default="", help="rejeu : tokens des chiffres 0 à 9, séparés par des virgules")
    p.add_argument("--sel-base", type=int, default=-1, help="rejeu : base des sels (par défaut tirée au hasard)")
    p.add_argument("--rejeu-autre", default="", help="rejeu : second réservoir (robot hors scénario)")
    p.add_argument("--rejeu-autre-journal", default="")
    p.add_argument("--gel-gc", action="store_true", help="après le chargement du réservoir, gc.freeze() (pauses du ramasse-miettes)")
    p.add_argument("--rejeu-part", type=float, default=0.0, help="rejeu : part des arrivées tirées du second réservoir")
    p.add_argument("--stabilite-carte", default="", help="la chauffe attend aussi la carte stable (fichier JSON de l'atelier)")
    return p


def config_depuis(a) -> Config:
    return Config(banc=a.banc, banc_options=json.loads(a.banc_options), partie=a.partie, graine=a.graine,
                  paliers=[float(x) for x in a.paliers.split(",")], chauffe_max_s=a.chauffe_max_s,
                  chauffe_min_s=a.chauffe_min_s, stabilite_s=a.stabilite_s, fenetre_s=a.fenetre_s,
                  vidage_max_s=a.vidage_max_s, patience_s=a.patience_s, reflexion=a.reflexion,
                  facteur_reflexion=a.facteur_reflexion, url=a.url, modele=a.modele, max_tokens=a.max_tokens,
                  temperature=a.temperature, robot=a.robot, robot_latence_s=a.robot_latence_s,
                  robot_ia=json.loads(a.robot_ia), traces=a.traces, part_traces=a.part_traces, carte=a.carte,
                  pids={k: int(v) for k, v in json.loads(a.pids).items()}, sortie=os.path.expanduser(a.sortie),
                  robots_ia=a.robots_ia, arret_p95_s=a.arret_p95_s,
                  garde_refus_s=getattr(a, "garde_refus_s", 0.0),
                  tokens=a.tokens, textes=a.textes, part_textes=a.part_textes,
                  scenarios=a.scenarios, passages=a.passages, rejeu=a.rejeu, rejeu_journal=a.rejeu_journal, priorite=a.priorite,
                  delai_outil_s=a.delai_outil_s, sel_chiffres=a.sel_chiffres, sel_base=a.sel_base,
                  rejeu_autre=a.rejeu_autre, rejeu_autre_journal=a.rejeu_autre_journal, rejeu_part=a.rejeu_part,
                  gel_gc=getattr(a, "gel_gc", False), stabilite_carte=getattr(a, "stabilite_carte", "") or "")


def main() -> None:
    cfg = config_depuis(parser().parse_args())
    chemin = asyncio.run(Seance(cfg).lancer())
    print(f"journal : {chemin}")


if __name__ == "__main__":
    main()
