"""Un essai de l'atelier ×30 : le trafic de développement enregistré (la mise au point du 17/11 : les vraies requêtes de
l'agent, en tokens, mêmes préfixes et mêmes longueurs) rejoué sans robots, à un débit d'arrivée fixé, sur le service en
cours (pod/atelier/servir.sh), par le générateur réparé (charge/moteur_multi.py : 4 travailleurs, --gel-gc, uvloop) ;
puis le verdict dans les critères (charge.x30.verdict_essai) et les mesures de l'essai.

Deux modes :
- « moteur » (le banc du moteur, rapide) : chauffe fixe de 60 s, fenêtre de 150 s, vidage jusqu'à 600 s (il finit quand la dernière conversation de la fenêtre finit : une conversation coupée compte en panne, 18/11), aucun serveur
  d'outils (le rejeu applique le délai d'outil de 0,3 s du banc) ; le routeur sert seulement à garder chaque conversation
  sur son instance (le cache de préfixe ; à une instance, il est de passage) ;
- « agent » (la confirmation d'un gagnant, courte : 3 min) : le palier de la clôture, chauffe 120 s, fenêtre 180 s,
  vidage jusqu'à 900 s, le routeur avec ses mesures et ses traces, la collecte pleine.
Ce n'est jamais la qualité : le rejeu ne joue que des tokens enregistrés (la qualité : pod/atelier/qualite_calme.sh).

Sorties dans --dossier : journal.jsonl, rapport.json, analyse.txt, metrics brutes par instance (avant, après), py-spy
dump --native des cœurs moteurs et des frontaux au milieu de la fenêtre, nsys (--nsys-s, si le service tourne sous
« nsys launch »), export.jsonl.gz (l'export du palier), essai.json (le résumé : débit, tour p95, premier token p99,
tokens par seconde, durée et période des pas par instance, acceptation du MTP, verdict).

  python pod/atelier/banc_moteur.py --debit 400 --dossier D [--mode moteur|agent] [--nsys-s 10] [--graine 7301117]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
sys.path.insert(0, DEPOT)
from charge import cloture as cl  # noqa: E402
from charge import x30  # noqa: E402

# (relecture de Sol, P0-4) la chauffe ADAPTATIVE de charge.moteur : au moins « chauffe », puis jusqu'à ce que les
# conversations ouvertes et le cache soient stables sur « stabilite » secondes (deux moitiés à 5 % près), au plus
# « chauffe_max » (5 min) ; le vidage jusqu'à la fin des conversations de la fenêtre, borné (dimensionné par balayer.py sur
# les durées observées)
MODES = {"moteur": {"chauffe": 60, "chauffe_max": 300, "stabilite": 60, "fenetre": 150, "vidage": 600},
         "agent": {"chauffe": 120, "chauffe_max": 300, "stabilite": 60, "fenetre": 180, "vidage": 900},
         # (séance debug-mps) l'ENDURANCE : un seul débit, 15 min de fenêtre ; le but est la stabilité, pas le débit ; une
         # instance morte arrête l'essai tout de suite (le guetteur), le verdict dit « tient » ou « plante » (minute, noyau)
         "endurance": {"chauffe": 60, "chauffe_max": 120, "stabilite": 60, "fenetre": 900, "vidage": 300}}


# (essai LFM2, sixième relecture de Sol) avec --fin-au-plus-tard seulement (les configurations « essai_min ») : les bornes
# de tout le chemin viennent d'UNE source, charge/bornes_essai.py (l'admission de balayer.py en est la somme)
from charge import bornes_essai as BE  # noqa: E402
TRAITEMENT_MAX_S = BE.TRAITEMENT_MAX_S


def sortie_generateur(v: dict, code: int, essai_min: bool) -> dict:
    """Un générateur sorti en erreur (code non nul, tué) : un TENU devient « observation interrompue » (de toujours) ; pour
    les configurations « essai_min » (huitième relecture de Sol, B2), TOUT état sauf le plantage d'une instance (jugé à
    part), une saturation partielle comprise : une mesure incomplète n'est jamais comptée."""
    if code != 0 and (v["etat"] == x30.TENU or (essai_min and v["etat"] != x30.PLANTAGE)):
        return {**v, "etat": x30.INTERROMPUE, "raisons": v["raisons"] + [f"générateur en erreur (code {code})"]}
    return v


def manque_de_temps(etape: str, maintenant: float, fin: float, phases_s: float) -> str | None:
    """(quatrième et sixième relectures de Sol) None si l'essai tient encore avant la fermeture « fin » (epoch ; 0 : sans
    contrôle), sinon la raison. « avant_releves » : relevés, uvloop, travailleurs, phases, fin du générateur et après ;
    « avant_generateur » : travailleurs et tout le reste (le générateur revérifie lui-même, travailleurs prêts)."""
    if not fin:
        return None
    besoin = (BE.reste_avant_releves_s(phases_s) if etape == "avant_releves" else BE.reste_avant_generateur_s(phases_s))
    if maintenant + besoin <= fin:
        return None
    return f"temps ({etape}) : {int(fin - maintenant)} s avant la fermeture de l'atelier, {int(besoin)} s demandées"


def env(nom: str, defaut: str = "") -> str:
    return os.environ.get(nom, defaut)


def metriques(url: str, chemin: str) -> None:
    try:
        with urllib.request.urlopen(url + "/metrics", timeout=10) as r:
            open(chemin, "wb").write(r.read())
    except OSError as e:
        open(chemin, "w").write(f"# erreur : {e!r}\n")


def pyspy_dumps(processus: list[dict], dossier: str, pyspy: str) -> list[str]:
    """py-spy dump --native des cœurs moteurs et des frontaux (le profil court : Python ou code natif, quel fil)."""
    out = []
    for p in processus:
        if p.get("role") not in ("moteur", "api"):
            continue
        f = os.path.join(dossier, f"pyspy-{p.get('nom', p['role'])}-{p['pid']}.txt")
        try:
            r = subprocess.run([pyspy, "dump", "--native", "--pid", str(p["pid"])], capture_output=True, text=True, timeout=30)
            open(f, "w").write(r.stdout + r.stderr)
            out.append(os.path.basename(f))
        except (OSError, subprocess.TimeoutExpired) as e:
            open(f, "w").write(f"py-spy : {e!r}\n")
    return out


def nsys_capture(n: int, dossier: str, duree: float) -> list[str]:
    for k in range(1, n + 1):
        subprocess.run(["nsys", "start", f"--session=x30-{k}", "--sample=none", "--cpuctxsw=none",
                        f"--output={dossier}/nsys-{k}"], capture_output=True, timeout=60)
    time.sleep(duree)
    for k in range(1, n + 1):
        subprocess.run(["nsys", "stop", f"--session=x30-{k}"], capture_output=True, timeout=300)
    # l'analyse (charge.x30.nsys_traces, corrigée du défaut du diagnostic du 18/11) ; les exports SQLite GARDÉS (une
    # analyse refaite plus tard part du vrai fichier) ; un profil raté se journalise, il ne change jamais l'essai
    bases = []
    for k in range(1, n + 1):
        rep = os.path.join(dossier, f"nsys-{k}.nsys-rep")
        if os.path.exists(rep):
            try:
                subprocess.run(["nsys", "export", "--type", "sqlite", "--force-overwrite", "true", "--output",
                                os.path.join(dossier, f"nsys-{k}.sqlite"), rep], capture_output=True, timeout=900)
            except (OSError, subprocess.TimeoutExpired):
                pass
            if os.path.exists(os.path.join(dossier, f"nsys-{k}.sqlite")):
                bases.append(os.path.join(dossier, f"nsys-{k}.sqlite"))
    try:
        a = x30.nsys_traces(bases) if bases else {"exploitable_par_trace": False, "raison": "aucun export SQLite"}
    except Exception as e:  # noqa: BLE001
        a = {"exploitable_par_trace": False, "raison": repr(e)[:200]}
    json.dump(a, open(os.path.join(dossier, "nsys-analyse.json"), "w"), ensure_ascii=False, indent=1, default=str)
    return sorted(f for f in os.listdir(dossier) if f.startswith("nsys-"))


def traces_carte(d: str, service: dict) -> None:
    """Les journaux du serveur MPS COMPLETS (tout CUDA_MPS_LOG_DIRECTORY : control.log, server.log… ; relecture de Sol,
    P0-2 : jamais tronqués, le premier défaut peut être loin du dernier) et les Xid du pilote (nvidia-smi -q ; dmesg s'il
    est lisible) dans le dossier de l'essai, à la fin de chaque essai ; rien ne bloque."""
    import glob
    import shutil
    mps = os.environ.get("CUDA_MPS_LOG_DIRECTORY") or os.path.join(os.environ.get("MPS_DIR", "/tmp"), "mps-log")
    for p in sorted(glob.glob(os.path.join(mps, "*"))):
        if os.path.isfile(p):
            try:
                shutil.copy2(p, os.path.join(d, "mps-" + os.path.basename(p)))
            except OSError:
                pass
    for nom, cmd in (("smi-q-apres.txt", [os.environ.get("SMI_Q", "nvidia-smi"), "-q"]), ("dmesg-nvrm.txt", ["dmesg"])):
        try:
            x = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            sortie = x.stdout + x.stderr
            if nom.startswith("dmesg"):
                sortie = "\n".join(l for l in sortie.splitlines() if "NVRM" in l or "Xid" in l or "ermission" in l)[-20000:]
            open(os.path.join(d, nom), "w").write(sortie)
        except (OSError, subprocess.TimeoutExpired) as e:
            open(os.path.join(d, nom), "w").write(f"indisponible : {e!r}\n")


class Thermique(threading.Thread):
    """(protocole v10, § 2 point 2) la garde thermique : « nvidia-smi -q -d PERFORMANCE,CLOCK,POWER,TEMPERATURE » toutes
    les X30_THERMIQUE_S secondes (5 par défaut) pendant tout l'essai, chaque échantillon dans thermique.jsonl (le premier
    texte brut gardé : smi-q-thermique-premier.txt) ; après chacun, la stabilité de la carte sur la durée de stabilité de
    la chauffe (charge.x30.stabilise) écrite dans stabilite-carte.json, que la chauffe du générateur attend."""

    def __init__(self, dossier: str, stabilite_s: float):
        super().__init__(daemon=True)
        self.d, self.stab_s, self.echs, self.fin = dossier, stabilite_s, [], threading.Event()
        self.smi = os.environ.get("SMI_Q", "nvidia-smi")
        self.periode = float(os.environ.get("X30_THERMIQUE_S", "5"))

    def run(self):
        premier = True
        with open(os.path.join(self.d, "thermique.jsonl"), "a") as f:
            while not self.fin.is_set():
                t = time.time()
                try:
                    r = subprocess.run([self.smi, "-q", "-d", "PERFORMANCE,CLOCK,POWER,TEMPERATURE"], capture_output=True, text=True, timeout=20)
                    if premier:
                        open(os.path.join(self.d, "smi-q-thermique-premier.txt"), "w").write(r.stdout + r.stderr)
                        premier = False
                    e = x30.echantillon_thermique(r.stdout, t) if r.returncode == 0 else {"t": round(t, 3), "erreur": f"code {r.returncode} : {r.stderr[:120]}"}
                except (OSError, subprocess.TimeoutExpired) as x:
                    e = {"t": round(t, 3), "erreur": repr(x)[:160]}
                self.echs.append(e)
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
                f.flush()
                st = x30.stabilise(self.echs, time.time(), self.stab_s)
                try:
                    json.dump({"t": time.time(), "stable": st.get("stable"), "detail": st}, open(os.path.join(self.d, "stabilite-carte.json.tmp"), "w"))
                    os.replace(os.path.join(self.d, "stabilite-carte.json.tmp"), os.path.join(self.d, "stabilite-carte.json"))
                except OSError:
                    pass
                self.fin.wait(self.periode)

    def arreter(self):
        self.fin.set()
        self.join(timeout=30)


def x30_q(xs, q):
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * (len(xs) - 1) + 0.5))]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--debit", type=int, required=True, help="clients par minute")
    p.add_argument("--dossier", required=True)
    p.add_argument("--mode", choices=sorted(MODES), default="moteur")
    p.add_argument("--service", default=None, help="service.json (par défaut celui de l'atelier)")
    p.add_argument("--graine", type=int, default=int(env("GRAINE_REJEU", "7301117")))
    p.add_argument("--chauffe-s", type=float); p.add_argument("--chauffe-max-s", type=float)
    p.add_argument("--fenetre-s", type=float); p.add_argument("--vidage-s", type=float)
    p.add_argument("--nsys-s", type=float, default=0)
    # (essai LFM2, troisième relecture de Sol, bloquant 1) l'heure (epoch) à laquelle l'atelier ferme : juste avant le
    # générateur, après le vidage du cache et l'état de départ (dont la durée n'est pas bornée à l'admission), l'essai est
    # interrompu (« temps ») si ses trois phases et une minute de rapport ne tiennent plus avant elle ; 0 : sans contrôle
    p.add_argument("--fin-au-plus-tard", type=float, default=0)
    p.add_argument("--sans-pyspy", action="store_true")
    a = p.parse_args()
    W = env("W", "/workspace")
    seance = env("SEANCE", os.path.join(W, "seance"))
    at = os.path.join(seance, "atelier")
    sys.path.insert(0, ICI)
    import verrou
    jeton = verrou.prendre(at, "banc_moteur")   # (P0-3) jamais un essai sans le verrou de la carte
    if jeton is None:
        print(f"REFUS : la carte est prise par {verrou.tenu_par(at)}", file=sys.stderr)
        return 3
    try:
        return essai(a, W, seance, at)
    finally:
        verrou.liberer(at, jeton)


def arreter_groupe(pgid, attente_s: float = 10) -> None:
    """Un groupe de processus (celui d'un générateur, noté par son pid) : TERM, puis KILL après attente_s."""
    import signal
    try:
        os.killpg(int(pgid), signal.SIGTERM)
    except (OSError, ValueError, TypeError):
        return
    fin = time.time() + attente_s
    while time.time() < fin and x30.groupe_vivant(pgid):
        time.sleep(0.5)
    if x30.groupe_vivant(pgid):
        try:
            os.killpg(int(pgid), signal.SIGKILL)
        except OSError:
            pass
        time.sleep(1)


def arreter_pids(pids: list, attente_s: float = 10) -> None:
    """Des pids vérifiés (processus de charge d'un essai précédent) : TERM, puis KILL après attente_s."""
    import signal
    for p in pids:
        try:
            os.kill(int(p), signal.SIGTERM)
        except OSError:
            pass
    fin = time.time() + attente_s
    while time.time() < fin and any(vivants_de({str(p): p for p in pids}).values()):
        time.sleep(0.5)
    for p in pids:
        try:
            os.kill(int(p), signal.SIGKILL)
        except OSError:
            pass


def vivants_de(pids: dict | None) -> dict:
    """Les pids donnés (ceux du service INITIAL), vivants ou non, relus directement (jamais via service.json)."""
    out = {}
    for k, p in (pids or {}).items():
        try:
            os.kill(int(p), 0); out[k] = True
        except (OSError, ValueError, TypeError):
            out[k] = False
    return out


def lire_sorties(f: str, attendues: list, attente_s: float = 10) -> dict:
    """Les codes de sortie des instances (« <k> <code> », servir.sh) ; on attend un peu ceux des instances mortes."""
    fin = time.time() + attente_s
    while True:
        s = {}
        try:
            for l in open(f):
                x = l.split()
                if len(x) == 2 and x[0].isdigit() and x[1].lstrip("-").isdigit():
                    s[int(x[0])] = int(x[1])
        except OSError:
            pass
        if all(k in s for k in attendues if k is not None) or time.time() > fin:
            return s
        time.sleep(1)


def empreinte_service(sj: str) -> dict:
    """Ce qui identifie le service mesuré : son empreinte de configuration, ses pids (vivants ?), l'heure où il est prêt,
    le modèle servi et le commit."""
    try:
        s = json.load(open(sj))
    except (OSError, ValueError):
        return {"etat": "absent"}
    vivants = {}
    for k, p in (s.get("pids") or {}).items():
        try:
            os.kill(int(p), 0); vivants[k] = True
        except (OSError, ValueError):
            vivants[k] = False
    return {"etat": s.get("etat"), "nom": s.get("nom"), "empreinte": s.get("empreinte"), "pret": s.get("pret"),
            "pids": s.get("pids"), "vivants": vivants, "modele": s.get("modele"), "commit": s.get("commit"), "dossier": s.get("dossier"),
            "modele_empreinte": s.get("modele_empreinte"), "identite": s.get("identite")}


def essai(a, W: str, seance: str, at: str) -> int:
    sj = a.service or os.path.join(at, "service.json")
    service = json.load(open(sj))
    if service.get("etat") != "pret":
        print(f"REFUS : aucun service prêt ({service.get('etat')})", file=sys.stderr)
        return 3
    avant = empreinte_service(sj)
    m = dict(MODES[a.mode])
    # les durées réduites de la répétition à sec (variables X30_CHAUFFE_S… écrites par la séance à sec)
    for k, opt in (("chauffe", a.chauffe_s), ("chauffe_max", a.chauffe_max_s), ("fenetre", a.fenetre_s), ("vidage", a.vidage_s)):
        v = opt if opt is not None else env(f"X30_{a.mode.upper()}_{k.upper()}_S")
        if v not in (None, ""):
            m[k] = float(v)
    m["chauffe_max"] = max(m["chauffe_max"], m["chauffe"])
    m["stabilite"] = min(m["stabilite"], m["chauffe_max"] / 2)
    d = a.dossier
    os.makedirs(d, exist_ok=True)
    n = service["config"]["N_INSTANCES"]
    # (v10) la garde thermique, pendant tout l'essai (vidage compris : la carte refroidit, la chauffe la réchauffe)
    therm = Thermique(d, m["stabilite"])
    therm.start()
    def interrompu_avant(raisons: list, alertes: list, **en_plus) -> int:
        """Rien n'est mesuré : l'essai est « observation interrompue », ses raisons et son état de départ écrits."""
        therm.arreter()
        res = {"debit": a.debit, "mode": a.mode, "config": service["nom"], "empreinte": service["empreinte"], "graine": a.graine,
               "etat": x30.INTERROMPUE, "raisons": raisons, "verdict": {"etat": x30.INTERROMPUE, "raisons": raisons},
               "service_mesure": {"avant": avant, "apres": empreinte_service(sj), "change": False},
               "palier": {}, "durees_s": m, "alertes": alertes, **en_plus}
        json.dump(res, open(os.path.join(d, "essai.json"), "w"), ensure_ascii=False, indent=1, default=str)
        print(json.dumps({"debit": a.debit, "etat": res["etat"], "raisons": raisons[:3]}, ensure_ascii=False))
        return 0

    # (atelier ×N, 19/11 : l'effet d'ordre de l'A/B/B/A) l'état de départ, AVANT tout : aucun processus de charge d'un
    # essai précédent vivant (lus, jamais tués par motif ; le générateur précédent, noté par son groupe, est arrêté par
    # son groupe s'il vit encore, et l'essai est interrompu) ; puis, après le vidage, aucune requête en cours ni en file,
    # et la mémoire de l'hôte revenue (charge.x30.juger_depart) ; sinon « observation interrompue »
    gj = os.path.join(at, "generateur.json")
    prec = None
    try:
        prec = json.load(open(gj))
        # seulement ses processus de charge (un numéro de groupe peut avoir été repris), arrêtés par leurs pids
        prec["membres"] = x30.membres_de_charge(prec.get("pgid"), prec.get("jeton"))
        prec["vivant"] = bool(prec["membres"])
        if prec["vivant"]:
            arreter_pids([m["pid"] for m in prec["membres"]])
            prec["arrete_maintenant"] = not x30.membres_de_charge(prec.get("pgid"), prec.get("jeton"))
    except (OSError, ValueError, TypeError):
        prec = None
    proc = x30.processus_de_charge(at)
    mh = service.get("memoire_hote") or {}
    premier = next((l for l in x30.lire_jsonl(os.path.join(at, "memoire-hote.jsonl")) if str(l.get("etiquette", "")).startswith("repos")), None)
    depart = {"processus": proc, "generateur_precedent": prec}
    if proc or (prec and prec.get("vivant")):
        depart.update(x30.juger_depart(proc, prec, None, None, None, None, None, None))
        json.dump(depart, open(os.path.join(d, "etat-depart.json"), "w"), ensure_ascii=False, indent=1)
        return interrompu_avant(["état de départ non propre : " + r for r in depart["raisons"]],
                                ["un essai précédent chargeait encore le service : rien n'est mesuré"], etat_depart=depart)
    # (protocole v10, § 2 point 3) le cache des préfixes VIDÉ avant chaque essai (drainage, puis /reset_prefix_cache sur
    # chaque moteur, succès exigé) ; le même état de départ pour tous les essais d'un service, puis la même chauffe.
    # X30_VIDAGE_CACHE=0 : sans (dit dans l'essai) ; (relecture de Sol, P1) seulement à sec (A_SEC=1) : sur une vraie carte,
    # la dérogation est refusée et le cache vidé comme toujours
    vidage = {"ok": None, "raison": "X30_VIDAGE_CACHE=0 : cache non vidé"}
    if env("X30_VIDAGE_CACHE", "1") == "0" and env("A_SEC", "0") != "1":
        print("X30_VIDAGE_CACHE=0 refusé hors répétition à sec : le cache est vidé", file=sys.stderr)
    if env("X30_VIDAGE_CACHE", "1") != "0" or env("A_SEC", "0") != "1":
        vidage = x30.vider_cache(service["instances"], float(env("X30_DRAINAGE_MAX_S", "120")),
                                 moteur=service["config"].get("MOTEUR", "vllm"))
    json.dump(vidage, open(os.path.join(d, "vidage-cache.json"), "w"), ensure_ascii=False, indent=1)
    if vidage["ok"] is False:
        raisons = [f"cache des préfixes NON VIDÉ : {u} {x.get('raison') or ('restantes ' + str(x.get('restantes')) if x.get('restantes') else 'http ' + str(x.get('http')) + ' ' + str(x.get('reponse'))[:80])}"
                   for u, x in vidage["instances"].items() if not x.get("succes")]
        return interrompu_avant(raisons, ["le cache n'a pas pu être vidé : rien n'est mesuré"], vidage_cache=vidage, etat_depart=depart)
    depart["requetes"] = x30.requetes_en_cours(service["instances"])
    depart["memoire_hote"] = {"maintenant": x30.memoire_hote(), "pret": mh.get("pret"), "repos": mh.get("repos"), "repos_premier": premier}
    depart.update(x30.juger_depart(proc, prec, depart["requetes"], vidage if vidage["ok"] is not None else None,
                                   depart["memoire_hote"]["maintenant"], mh.get("pret"), mh.get("repos"), premier,
                                   float(env("X30_HOTE_TOLERANCE_GIO", str(x30.HOTE_TOLERANCE_GIO)))))
    json.dump(depart, open(os.path.join(d, "etat-depart.json"), "w"), ensure_ascii=False, indent=1)
    if not depart["ok"]:
        return interrompu_avant(["état de départ non propre : " + r for r in depart["raisons"]],
                                ["l'état de départ n'est pas celui des autres essais : rien n'est mesuré"], etat_depart=depart, vidage_cache=vidage)
    phases_s = m["chauffe_max"] + m["fenetre"] + m["vidage"]
    r_ = manque_de_temps("avant_releves", time.time(), a.fin_au_plus_tard, phases_s)
    if r_:
        return interrompu_avant([r_], ["les contrôles préalables ont mangé le temps : rien n'est mesuré"], etat_depart=depart, vidage_cache=vidage)
    for k, u in enumerate(service["instances"], 1):
        metriques(u, os.path.join(d, f"metrics-i{k}-avant.prom"))
    vtau = env("VTAU", os.path.join(W, "venv-tau"))
    py = os.path.join(vtau, "bin", "python")
    # (porte 0) le rejeu de la configuration : l'enregistrement de Gemma, ou sa conversion pour le candidat servi
    # ($W/rejeu-<candidat> : charge.x30.dossier_rejeu), avec les jetons de son sel écrits au manifeste de la conversion
    rd = x30.dossier_rejeu(service["config"], W)
    sel_ = []
    if x30.est_candidat(service["config"]):
        mc = json.load(open(os.path.join(rd, "manifeste-conversion.json")))
        sel_ = ["--sel-chiffres", mc["sel_chiffres"]]
    gen = [py, "-m", "charge.moteur_multi", "--travailleurs", env("TRAVAILLEURS", "4"), "--rejeu", os.path.join(rd, "conversations.jsonl"),
           "--rejeu-journal", os.path.join(rd, "journal-enregistrement.jsonl"), *sel_, "--gel-gc", "--url", service["routeur"],
           "--modele", service["id"], "--graine", str(a.graine), "--paliers", str(a.debit), "--carte", env("CARTE", "nvidia-smi"),
           "--chauffe-min-s", f"{m['chauffe']:g}", "--chauffe-max-s", f"{m['chauffe_max']:g}", "--stabilite-s", f"{m['stabilite']:g}",
           "--fenetre-s", f"{m['fenetre']:g}", "--vidage-max-s", f"{m['vidage']:g}", "--facteur-reflexion", env("FACTEUR_REFLEXION", "1"),
           "--arret-p95-s", env("ARRET_P95_S", "30"), "--traces", "non", "--pids", json.dumps(service["pids"]), "--sortie", d,
           "--stabilite-carte", os.path.join(d, "stabilite-carte.json")]
    try:
        subprocess.run([py, "-c", "import uvloop"], capture_output=True, check=True, timeout=30)
        gen.insert(5, "--uvloop")
    except (subprocess.CalledProcessError, OSError, subprocess.TimeoutExpired):
        pass
    gen_env = {}
    if a.fin_au_plus_tard:
        # (quatrième relecture de Sol) l'heure revérifiée APRÈS les relevés et uvloop ; le générateur la revérifie lui-même
        # une fois ses travailleurs prêts (charge/moteur_multi.py, X30_FIN_AU_PLUS_TARD), avec les phases et la fin réservées
        r_ = manque_de_temps("avant_generateur", time.time(), a.fin_au_plus_tard, phases_s)
        if r_:
            return interrompu_avant([r_], ["les préparatifs ont mangé le temps : rien n'est mesuré"], etat_depart=depart, vidage_cache=vidage)
        gen_env = {"X30_FIN_AU_PLUS_TARD": str(a.fin_au_plus_tard), "X30_BESOIN_APRES_DEPART_S": str(int(BE.reste_apres_depart_s(phases_s))),
                   "X30_ARRET_TEMPS": os.path.join(d, "arret-temps.json")}
    # (sixième relecture de Sol) le chien de garde : quoi que fasse le générateur, son groupe est arrêté à l'heure où il ne
    # reste plus que l'après (relevés, analyse, export, diagnostics, arrêt, résumé) ; jamais sans heure de fermeture
    t_chien = (a.fin_au_plus_tard - BE.apres_generateur_s()) if a.fin_au_plus_tard else 0
    chien = {}
    t0 = time.time()
    proc_json = os.path.join(service["dossier"], "processus.json")
    processus = json.load(open(proc_json)) if os.path.exists(proc_json) else []
    pyspy = os.path.join(W, "venv", "bin", "py-spy")
    profils: dict = {}

    def profil():
        # la chauffe est adaptative : on attend le début de la fenêtre dans le journal du pilote, puis la moitié de la fenêtre
        fin_attente = time.time() + m["chauffe_max"] + 120
        while time.time() < fin_attente:
            if any(os.path.exists(x) and '"fenetre"' in open(x, errors="replace").read() for x in
                   (os.path.join(d, "journal-pilote.jsonl"), os.path.join(d, "journal.jsonl"))):
                break
            time.sleep(2)
        time.sleep(m["fenetre"] / 2)
        # un profil raté se journalise (profils["erreur"]) : il ne change jamais la classe de l'essai (constat du 18/11 :
        # la clôture a sauté le bras MPS sur des « profils inexploitables »)
        try:
            if not a.sans_pyspy and os.path.exists(pyspy):
                profils["pyspy"] = pyspy_dumps(processus, d, pyspy)
            if a.nsys_s and service["config"].get("NSYS"):
                profils["nsys"] = nsys_capture(n, d, a.nsys_s)
            elif a.nsys_s:
                profils["nsys"] = "service sans « nsys launch » (NSYS=0) : pas de capture"
        except Exception as e:  # noqa: BLE001
            profils["erreur"] = repr(e)[:300]
    th = threading.Thread(target=profil, daemon=True)
    th.start()
    # le guetteur : une instance morte pendant l'essai (le plantage) arrête le générateur tout de suite, son heure notée
    mort = {}
    with open(os.path.join(d, "moteur.log"), "w") as log:
        # (19/11) le jeton de l'essai dans l'environnement du générateur : ses travailleurs le gardent (reconnus s'ils lui
        # survivaient)
        q = subprocess.Popen(gen, cwd=DEPOT, env={**os.environ, "PYTHONPATH": DEPOT, "X30_GENERATEUR_ESSAI": d, **gen_env}, stdout=log,
                             stderr=subprocess.STDOUT, start_new_session=True)
        json.dump({"pgid": q.pid, "essai": d, "jeton": d, "t": time.time()}, open(gj, "w"))
        while q.poll() is None:
            try:
                q.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            if q.poll() is None and not mort:
                vv = vivants_de(avant.get("pids"))
                cour = empreinte_service(sj)
                if vv and not all(vv.values()):
                    mort.update(t=time.time(), morts=[k for k, x in vv.items() if not x])
                elif cour.get("pret") != avant.get("pret") or cour.get("pids") != avant.get("pids"):
                    mort.update(t=time.time(), remplace=True)
                if mort:
                    # (relecture de Sol du 18/11 au soir) une instance morte arrête AUSSI le générateur : avant, seul le
                    # remplacement le coupait, et chaque plantage MPS laissait ≈ 15 min de charge contre un serveur mort
                    import signal
                    try:
                        os.killpg(q.pid, signal.SIGTERM)
                    except OSError:
                        pass
            elif q.poll() is None and mort and time.time() - mort["t"] > 30:
                # SIGTERM ignoré 30 s : SIGKILL au groupe du générateur (jamais d'attente sans fin)
                import signal
                try:
                    os.killpg(q.pid, signal.SIGKILL)
                except OSError:
                    pass
            if q.poll() is None and t_chien and time.time() >= t_chien:
                # (sixième relecture de Sol) le chien de garde : il ne reste que le temps de l'après ; le groupe est tué
                import signal
                chien.update(t=time.time(), reste_s=int(a.fin_au_plus_tard - time.time()))
                try:
                    os.killpg(q.pid, signal.SIGKILL)
                except OSError:
                    pass
                try:
                    q.wait(timeout=BE.ARRET_GENERATEUR_S)
                except subprocess.TimeoutExpired:
                    break   # l'arrêt du groupe est revérifié juste après (arreter_groupe)
        r = q
    # (19/11) le générateur fini : ses travailleurs ne lui survivent jamais (son groupe arrêté et vérifié, par son pid)
    restes = x30.groupe_vivant(q.pid)
    if restes:
        arreter_groupe(q.pid)
    json.dump({"pgid": q.pid, "essai": d, "jeton": d, "t": time.time(), "fini": True, "restes_arretes": restes,
               "vivant": x30.groupe_vivant(q.pid)}, open(gj, "w"))
    if chien:
        return interrompu_avant([f"temps : générateur arrêté par le chien de garde {chien['reste_s']} s avant la fermeture de "
                                 "l'atelier (au-delà des bornes de charge/bornes_essai.py)"],
                                ["l'essai a dépassé ses bornes : rien n'est mesuré, la fermeture protégée"], etat_depart=depart, vidage_cache=vidage)
    if gen_env and os.path.exists(gen_env["X30_ARRET_TEMPS"]):
        at_ = json.load(open(gen_env["X30_ARRET_TEMPS"]))
        return interrompu_avant([f"temps : le générateur a refusé de charger, travailleurs prêts {at_.get('reste_s')} s avant la "
                                 f"fermeture, {at_.get('besoin_s')} s demandées"],
                                ["le démarrage des travailleurs a mangé le temps : rien n'est mesuré"], etat_depart=depart, vidage_cache=vidage)
    th.join(timeout=1200 if a.nsys_s else 5)   # l'export SQLite de nsys peut durer : il n'est jamais coupé
    therm.arreter()
    for k, u in enumerate(service["instances"], 1):
        metriques(u, os.path.join(d, f"metrics-i{k}-apres.prom"))
    duree = time.time() - t0
    j = os.path.join(d, "journal.jsonl")
    if os.path.exists(j):
        borne_ = TRAITEMENT_MAX_S if a.fin_au_plus_tard else None   # (quatrième relecture de Sol) bornés pour essai_min
        for cmd_, sortie_ in (([py, "-m", "charge.analyse", j], "analyse.txt"),
                              ([py, "-m", "charge.export_palier", d, "--collecte", os.path.join(seance, "collecte"), "--bras",
                                service["nom"], "--instances", str(n)], "export.log")):
            try:
                subprocess.run(cmd_, cwd=DEPOT, env={**os.environ, "PYTHONPATH": DEPOT},
                               stdout=open(os.path.join(d, sortie_), "w"), stderr=subprocess.STDOUT, timeout=borne_)
            except subprocess.TimeoutExpired:
                open(os.path.join(d, sortie_), "a").write(f"\nCOUPÉ après {borne_} s (fermeture de l'atelier réservée)\n")
    pal = cl.palier(d) if os.path.exists(j) else {"rates": ["pas de journal"]}
    instr = cl.instrument(j) if os.path.exists(j) else {"ok": False, "raisons": ["pas de journal"]}
    apres = empreinte_service(sj)
    # (relecture de Sol du 18/11, P0-3) l'identité du service d'abord ; un plantage seulement pour une instance DU SERVICE
    # INITIAL morte (ses pids relus directement) avec une preuve pour elle (erreur fatale dans SON vllm.log, ou code de
    # sortie non nul écrit par le parent des instances) ; tout le reste : observation interrompue
    vi = vivants_de(avant.get("pids"))
    ext = {k: x30.extrait_plantage(os.path.join(service["dossier"], f"service-{k}", "vllm.log"), t0) for k in range(1, n + 1)}
    sorties = lire_sorties(os.path.join(service["dossier"], "sorties"), [x30.instance_de(c) for c, v in vi.items() if not v])
    jug = x30.juger_plantage(avant, apres, vi, ext, sorties)
    change = jug["etat"] != "aucun" and jug["etat"] != "plantage"
    plantage = None
    if jug["etat"] == "plantage":
        k0 = jug["instances"][0]
        prem = ext[k0] if x30.erreur_fatale(ext[k0]) else {"erreur": f"instance {k0} sortie avec le code {sorties.get(k0)}"}
        plantage = {**prem, "instance": k0, "jugement": jug, "instances": list(ext.values()),
                    "guetteur": mort or None, "minute_guetteur": round((mort["t"] - t0) / 60, 1) if mort else None}
        if plantage.get("minute") is None:
            plantage["minute"] = plantage["minute_guetteur"]
    # (Sol, 18/11) le journal du serveur MPS et les Xid du pilote, à chaque essai
    traces_carte(d, service)
    rapport = {}
    try:
        rapport = (json.load(open(os.path.join(d, "rapport.json"))).get("paliers") or [{}])[0]
    except (OSError, ValueError):
        pass
    v = x30.classer_essai(rapport, instr, service_change=change, plantage=plantage)
    if change:
        v = {**v, "raisons": [jug.get("raison") or jug["etat"]] + v["raisons"], "jugement": jug}
    v = sortie_generateur(v, r.returncode, bool(a.fin_au_plus_tard))
    # (relecture de Sol de l'atelier SGLang et 4 bits, P1) chaque appel a-t-il généré la longueur demandée ? au-delà de
    # LONGUEUR_ECARTS_MAX d'écarts, l'essai n'est pas mesuré (un moteur qui génère moins a un plafond flatteur)
    try:
        longueurs = x30.longueurs_rejeu(cl.lire(j)) if os.path.exists(j) else {"ok": None, "raison": "pas de journal"}
    except (OSError, ValueError) as e:
        longueurs = {"ok": None, "raison": repr(e)[:120]}
    if longueurs.get("ok") is False and v["etat"] not in (x30.PLANTAGE,):
        v = {**v, "etat": x30.INTERROMPUE, "raisons": v["raisons"] + [
            f"longueur générée ≠ demandée sur {longueurs['ecarts']} appels sur {longueurs['appels']} (part {longueurs['part']}, seuil {longueurs['seuil']})"]}
    # les durées des conversations (de l'arrivée prévue à la fin) : le vidage des essais suivants en est dimensionné
    try:
        L = cl.lire(j)
        prev = {l["numero"]: l["prevu"] for l in L if l.get("type") == "prevue"}
        durees_conv = [round(l["fin"] - prev[l["numero"]], 2) for l in L if l.get("type") == "conversation" and l.get("numero") in prev and l.get("fin")]
    except (OSError, ValueError, KeyError, TypeError):
        durees_conv = []
    b = cl.bornes_palier(cl.lire(j)) if os.path.exists(j) else {}
    # (v10) la garde thermique sur la fenêtre, la stabilité de la carte avant elle ; un bridage rejette l'essai
    garde = x30.juger_thermique(therm.echs, b.get("f0_mur"), b.get("f1_mur"))
    stab = x30.stabilise(therm.echs, b["f0_mur"], m["stabilite"]) if b.get("f0_mur") else None
    v = x30.appliquer_garde(v, garde, stab)
    # (v10) le manifeste du trafic : la liste exacte des conversations rejouées (comparaisons appariées : charge.x30.meme_trafic)
    man = None
    try:
        src = os.path.join(x30.dossier_rejeu(service["config"], W), "conversations.jsonl")
        sha_src = x30.CacheEmpreintes(env("X30_CACHE_EMPREINTES", os.path.join(W, "empreintes-cache.json"))).sha(src) if os.path.exists(src) else None
        man = x30.manifeste_trafic(cl.lire(j), a.graine, a.debit, sha_src) if os.path.exists(j) else None
        json.dump(man, open(os.path.join(d, "trafic.json"), "w"), ensure_ascii=False)
    except (OSError, ValueError, KeyError, TypeError) as e:
        man = {"erreur": repr(e)[:160]}
    par_inst = {k: [os.path.join(service["dossier"], f"service-{k}")] for k in range(1, n + 1)}
    it = cl.iterations_fenetre(par_inst, b.get("f0_mur"), b.get("f1_mur"))
    tok, tpm, tous_pas = {}, {}, []
    for k in range(1, n + 1):
        L = [x for x in cl._lignes([os.path.join(par_inst[k][0], f) for f in sorted(os.listdir(par_inst[k][0])) if f.startswith("iterations-")])
             if b.get("f0_mur") and b["f0_mur"] <= x.get("t", 0) < (b.get("f1_mur") or 1e18)] if os.path.isdir(par_inst[k][0]) else []
        fen = (b["f1_mur"] - b["f0_mur"]) if b.get("f0_mur") and b.get("f1_mur") else None
        tok[str(k)] = {"decodage_par_s": round(sum(x.get("gen_tok", 0) for x in L) / fen, 1) if fen else None,
                       "prefill_par_s": round(sum(x.get("ctx_tok", 0) for x in L) / fen, 1) if fen else None}
        # (v10, § 3 indicateur 2, et § 4) les tokens émis par milliseconde de calcul et par pas, sur la fenêtre
        tpm[str(k)] = x30.tokens_par_ms(L)
        tous_pas += L
    spec = {}
    from charge.marches_outils import spec as spec_
    for k in range(1, n + 1):
        try:
            spec[str(k)] = spec_(os.path.join(d, f"metrics-i{k}-avant.prom"), os.path.join(d, f"metrics-i{k}-apres.prom"))
        except Exception as e:  # noqa: BLE001
            spec[str(k)] = {"erreur": repr(e)[:120]}
    # (atelier SGLang) son décodage spéculatif : les jauges de SGLang (longueur acceptée par pas, taux), après l'essai
    if service["config"].get("MOTEUR") == "sglang":
        for k in range(1, n + 1):
            try:
                spec[str(k)] = {"moteur": "sglang", **x30.spec_sglang(open(os.path.join(d, f"metrics-i{k}-apres.prom"), errors="replace").read())}
            except OSError as e:
                spec[str(k)] = {"erreur": repr(e)[:120]}
    acc = [s.get("acceptation") for s in spec.values() if isinstance(s, dict) and s.get("acceptation") is not None]
    alerte = []
    if service["config"]["MTP_K"] and acc and min(acc) < 0.40:
        alerte.append(f"acceptation du MTP {min(acc)} < 0,40 : texte suspect (4 bits ?), à vérifier au calme")
    res = {"debit": a.debit, "mode": a.mode, "config": service["nom"], "empreinte": service["empreinte"], "graine": a.graine,
             "durees_s": m, "duree_totale_s": round(duree, 1), "etat": v["etat"], "raisons": v["raisons"], "verdict": v,
             "service_mesure": {"avant": avant, "apres": apres, "change": change}, "plantage": plantage,
             # (séance mps-marlin) le moteur MoE de chaque instance, lu dans son vllm.log au démarrage
             "moe": {k: (x or {}).get("moe") for k, x in (service.get("place_reelle") or {}).items()},
             "endurance": x30.verdict_endurance(v["etat"], plantage) if a.mode == "endurance" else None,
             "durees_conversations_p50_p99_s": [x30_q(durees_conv, .5), x30_q(durees_conv, .99)], "durees_conversations_s": durees_conv,
             "palier": pal, "instrument": {k: instr.get(k) for k in ("ok", "raisons", "retard_injection_s", "ecart_offert", "debit_offert", "reconciliation")},
             "pas": it, "tokens": tok, "mtp": spec, "alertes": alerte, "profils": profils, "code_generateur": r.returncode,
             # (v10) tokens émis par ms de calcul et par pas ; acceptation du MTP par position ; garde thermique de la
             # fenêtre ; stabilité de la carte avant elle ; vidage du cache ; manifeste du trafic (sa liste : trafic.json)
             "tokens_par_ms": {"instances": tpm, "total": x30.tokens_par_ms(tous_pas)},
             "mtp_par_position": {k: (s_ or {}).get("acceptation_par_position") for k, s_ in spec.items() if isinstance(s_, dict)},
             "mtp_tokens_par_pas": {k: (s_ or {}).get("tokens_par_pas") for k, s_ in spec.items() if isinstance(s_, dict)},
             "thermique": garde, "stabilisation": stab, "vidage_cache": vidage, "etat_depart": depart, "longueurs": longueurs,
             "generateur_restes_arretes": restes,
             "trafic": {k_: v_ for k_, v_ in (man or {}).items() if k_ not in ("sequence", "fenetre")},
             "service": {k: service.get(k) for k in ("dossier", "place_calculee", "place_reelle", "clients_mps")}}
    json.dump(res, open(os.path.join(d, "essai.json"), "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({"debit": a.debit, "etat": v["etat"], "tour_p95_s": v.get("tour_p95_s"), "premier_token_p99_s": v.get("premier_token_p99_s"),
                      "retard_envoi_p99_s": v.get("retard_envoi_p99_s"), "raisons": v["raisons"][:3]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
