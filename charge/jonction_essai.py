"""L'essai alterné de l'épinglage de la jonction (banc/epinglage-jonction-20-11.md, relecture de Sol du 20/11 :
banc/relecture-epinglage-sol-20-11.md) : témoin T (`AGENT_JONCTION`, compteurs seuls) et épinglé E
(`AGENT_EPINGLER_PREFIXE`), même configuration, même débit, même graine, chaque passage sur un service neuf.

Joué par pod/atelier/balayer.py pour une grille qui a un champ « alterne » (pod/atelier/grilles/epinglage-jonction.yaml) ;
ce module ne dépend de balayer que par les fonctions qu'on lui passe (servir, essai, arrêt, journal), pour que la fusion
avec les autres sessions reste simple.

Par passage, dans l'ordre (tout contrôle raté arrête l'essai, la raison écrite ; aucune reprise silencieuse) :
1. avant le premier passage : moteurs arrêtés (servir.sh arreter, vérifié), carte libre (mémoire utilisée < 2 048 Mio)
   et refroidie (≤ ALTERNE_TEMP_MAX_C, attente bornée) : la grille peut suivre celle de la porte 0 dans la même location ;
2. service neuf ; **chauffe connue** (point 4) : deux premiers appels de conversations distinctes du rejeu, plus le
   premier à nouveau, envoyés à chaque instance ; puis `jonctions_verifiees` (charge/x30.py) sur les deux moteurs, pids
   lus dans leurs journaux, vivants, relevés récents, empreinte du préfixe égale à celle du rejeu, et en E : 511 blocs
   répartis 64 × 5 + 191, acquisition confirmée ; en T : rien d'épinglé ;
3. l'essai (banc_moteur.py, son vidage du cache, sa chauffe de 360 s et sa fenêtre de 300 s) ;
4. après l'essai : `jonctions_verifiees` de nouveau, relevé postérieur à la fin de la fenêtre moins 10 s, et en E une
   acquisition antérieure au début de la fenêtre (le préfixe épinglé pendant toute la mesure) ;
5. les mesures au verdict : temps en chute dans la fenêtre (charge.x30.chutes_instances, collecte/instances.jsonl),
   pertes de jonction pendant l'essai, tour p95, premier token p50 et p99, expirations (appels annulés et tours en
   erreur dans la fenêtre), stabilité (dérives du palier), classe.

Règles d'arrêt (écrites avant) : panne du crochet ou contrôle raté ⇒ arrêt ; premier témoin sans falaise (temps en chute
< chute_min_temoin_s ET aucune perte de jonction) ⇒ arrêt ; après T E E T, les passages de « suite » seulement si le
mécanisme est observable : les deux E contrôlés avec des pertes ≤ pertes_max, et au moins un T avec une falaise.
Le résultat est EXPLORATOIRE : T E E T ne met pas les deux bras aussi souvent en premier dans chaque paire au sens strict
(deux paires), trois gains sur trois donneraient p = 0,125 au test des signes unilatéral ; aucune confirmation de capacité.
"""
from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import time
import urllib.request

from charge import x30

ALTERNE_TEMP_MAX_C = float(os.environ.get("X30_ALTERNE_TEMP_MAX_C", "70"))
ALTERNE_REFROIDIR_S = float(os.environ.get("X30_ALTERNE_REFROIDIR_S", "300"))
CARTE_LIBRE_MIO = 2048
CHAMPS = {"temoin", "epingle", "debit", "graine", "ordre", "suite", "longueur", "pertes_max", "chute_min_temoin_s"}
DEFAUTS = {"ordre": ["T", "E", "E", "T"], "suite": ["T", "E"], "longueur": 6112, "pertes_max": 0.01, "chute_min_temoin_s": 5.0}


def _env(cfg: dict) -> dict:
    return x30.env_en_plus(cfg.get("ENV_EN_PLUS", ""))


def valider_alterne(g: dict) -> dict:
    """Le champ « alterne » d'une grille, complété de ses défauts ; refuse ce qui ne serait pas un essai T/E propre :
    T et E de la grille, identiques hors des variables de la jonction, T en compteurs seuls, E en épinglage, même L."""
    a = g.get("alterne")
    if not isinstance(a, dict) or set(a) - CHAMPS:
        raise x30.ErreurConfig(f"alterne : un dictionnaire de {sorted(CHAMPS)}")
    a = {**DEFAUTS, **a}
    cfgs = {c["NOM"]: c for c in g["configs"]}
    if a.get("temoin") not in cfgs or a.get("epingle") not in cfgs or a["temoin"] == a["epingle"]:
        raise x30.ErreurConfig("alterne : temoin et epingle, deux configurations distinctes de la grille")
    if not isinstance(a.get("debit"), int) or a["debit"] < x30.DEBIT_MIN or not isinstance(a.get("graine"), int):
        raise x30.ErreurConfig("alterne : debit entier et graine entière")
    for k in ("ordre", "suite"):
        if not isinstance(a[k], list) or set(a[k]) - {"T", "E"}:
            raise x30.ErreurConfig(f"alterne : {k}, une liste de T et de E")
    if a["ordre"] != ["T", "E", "E", "T"]:
        raise x30.ErreurConfig("alterne : ordre T E E T (le témoin d'abord : arrêt s'il n'a pas de falaise)")
    verifier_bras(cfgs[a["temoin"]], cfgs[a["epingle"]], a["longueur"], "alterne")
    if not 0 <= float(a["pertes_max"]) < 1:
        raise x30.ErreurConfig("alterne : pertes_max entre 0 et 1")
    return a


def verifier_bras(t: dict, e: dict, longueur, quoi: str = "alterne") -> None:
    """Les deux bras d'un essai de la jonction : T en compteurs seuls (AGENT_JONCTION=L, pas d'épinglage), E en épinglage
    (AGENT_EPINGLER_PREFIXE=L), identiques hors des variables de la jonction (refus sinon). Partagé avec le plafond
    épinglé (charge/plafond_epinglage.py)."""
    et, ee = _env(t), _env(e)
    L = str(longueur)
    if et.get("AGENT_JONCTION") != L or "AGENT_EPINGLER_PREFIXE" in et:
        raise x30.ErreurConfig(f"{quoi} : le témoin {t['NOM']} doit avoir AGENT_JONCTION={L} et pas d'épinglage")
    if ee.get("AGENT_EPINGLER_PREFIXE") != L or "AGENT_JONCTION" in ee:
        raise x30.ErreurConfig(f"{quoi} : l'épinglé {e['NOM']} doit avoir AGENT_EPINGLER_PREFIXE={L} (et pas AGENT_JONCTION)")
    sans = lambda d: {k: v for k, v in d.items() if k not in ("AGENT_JONCTION", "AGENT_EPINGLER_PREFIXE", "AGENT_JONCTION_VUS")}  # noqa: E731
    autres = lambda c: {k: v for k, v in c.items() if k in x30.CLES and k not in ("NOM", "ENV_EN_PLUS")}  # noqa: E731
    if autres(t) != autres(e) or sans(et) != sans(ee):
        raise x30.ErreurConfig(f"{quoi} : témoin et épinglé doivent être identiques hors des variables de la jonction")


# ----------------------------------------------------------------------------------------------- moteurs et chauffe
_PID_MOTEUR = re.compile(r"\(EngineCore pid=(\d+)\)")


def moteurs_attendus(dossier_service: str) -> dict:
    """{service-<k> : pid du cœur moteur}, lu dans service-<k>/vllm.log (le dernier pid nommé : celui du service courant)."""
    out = {}
    for f in sorted(glob.glob(os.path.join(dossier_service, "service-*", "vllm.log"))):
        pid = None
        try:
            with open(f, errors="replace") as x:
                for l in x:
                    m = _PID_MOTEUR.search(l)
                    if m:
                        pid = int(m.group(1))
        except OSError:
            continue
        if pid is not None:
            out[os.path.basename(os.path.dirname(f))] = pid
    return out


def _poster(url: str, corps: dict, delai_s: float) -> dict:
    q = urllib.request.Request(url, data=json.dumps(corps).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(q, timeout=delai_s) as r:
        return json.load(r)


def chauffe_connue(instances: list[str], modele: str, chauffe: list[dict], delai_s: float = 120, poster=_poster) -> dict:
    """Deux premiers appels de conversations distinctes du rejeu (le préfixe bancaire), puis le premier à nouveau, à
    chaque instance, l'un après l'autre (le second voit le premier : identification ; le troisième, l'épinglage acquis)."""
    reponses, erreurs = [], []
    for u in instances:
        for i, c in enumerate([chauffe[0], chauffe[1], chauffe[0]]):
            corps = {"model": modele, "prompt": c["prompt_token_ids"], "max_tokens": 8, "temperature": 0.0, "ignore_eos": True}
            try:
                r = poster(u.rstrip("/") + "/v1/completions", corps, delai_s)
                reponses.append({"instance": u, "i": i, "ok": bool((r.get("choices") or [{}])[0].get("text") is not None)})
            except Exception as e:  # noqa: BLE001
                erreurs.append(f"{u} n° {i} : {e!r}"[:200])
    return {"ok": not erreurs and len(reponses) == 3 * len(instances), "erreurs": erreurs, "n": len(reponses)}


def releves(dossier_service: str) -> list[dict]:
    return x30.lire_jonctions(dossier_service)


# ------------------------------------------------------------------------------------------ entre deux expériences
def carte_au_repos(smi: str = "nvidia-smi", attendre_s: float = ALTERNE_REFROIDIR_S, temp_max: float = ALTERNE_TEMP_MAX_C,
                   sortie=None, dormir=time.sleep) -> dict:
    """Moteurs arrêtés : la carte libre (mémoire utilisée < 2 048 Mio) et refroidie (≤ temp_max), attente bornée."""
    def lire():
        if sortie is not None:
            return sortie()
        return subprocess.run([smi, "--query-gpu=memory.used,temperature.gpu", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, timeout=30).stdout
    t0 = time.monotonic()
    derniere = None
    while True:
        try:
            m, t = (float(x) for x in lire().strip().splitlines()[0].split(",")[:2])
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "raison": f"nvidia-smi illisible : {e!r}"[:200]}
        derniere = {"memoire_mio": m, "temperature_c": t}
        if m >= CARTE_LIBRE_MIO:
            return {"ok": False, "raison": f"carte non libérée ({m:.0f} Mio utilisés)", **derniere}
        if t <= temp_max:
            return {"ok": True, "attente_s": round(time.monotonic() - t0, 1), **derniere}
        if time.monotonic() - t0 >= attendre_s:
            return {"ok": False, "raison": f"carte à {t:.0f} °C après {attendre_s:.0f} s (max {temp_max:.0f})", **derniere}
        dormir(10)


# --------------------------------------------------------------------------------------------------- les mesures
def _meta(dossier_essai: str) -> dict | None:
    import gzip
    try:
        with gzip.open(os.path.join(dossier_essai, "export.jsonl.gz"), "rt") as f:
            for l in f:
                d = json.loads(l)
                if d.get("type") == "meta":
                    return d
    except (OSError, ValueError):
        return None
    return None


def mesures_passage(dossier_essai: str, seance: str) -> dict:
    """Au verdict : classe, tour p95, premier token p50 et p99, expirations, stabilité, temps en chute dans la fenêtre."""
    import gzip
    out: dict = {}
    try:
        e = json.load(open(os.path.join(dossier_essai, "essai.json")))
    except (OSError, ValueError):
        return {"lisible": False}
    p = e.get("palier") or {}
    out.update(etat=e.get("etat"), tour_p95_s=p.get("tour_p95_s"), premier_token_p50_s=p.get("premier_token_p50_s"),
               premier_token_p99_s=p.get("premier_token_p99_s"), rates=p.get("rates"), derive=p.get("derive"),
               stable=not (p.get("rates") or []) and not any((p.get("derive") or {}).values()), lisible=True)
    meta = _meta(dossier_essai)
    if meta is None:
        return out
    t0 = x30_t0(meta)
    f0, f1 = (float(x) for x in meta["fenetre_s"])
    out["fenetre_mur"] = [t0 + f0, t0 + f1]
    annules = erreurs = appels = 0
    with gzip.open(os.path.join(dossier_essai, "export.jsonl.gz"), "rt") as f:
        for l in f:
            d = json.loads(l)
            if d.get("type") == "appel" and d.get("envoi") is not None and f0 <= d["envoi"] <= f1:
                appels += 1
                annules += d.get("statut") == "annule"
            elif d.get("type") == "tour" and d.get("envoi") is not None and f0 <= d["envoi"] <= f1:
                erreurs += d.get("resultat") not in ("ok", None)
    out["expirations"] = {"appels_fenetre": appels, "appels_annules": annules, "tours_en_erreur": erreurs}
    lignes = []
    inst = os.path.join(seance, "collecte", "instances.jsonl")
    if os.path.exists(inst):
        with open(inst) as f:
            for l in f:
                try:
                    d = json.loads(l)
                except ValueError:
                    continue
                if t0 - 5 <= (d.get("t") or 0) <= t0 + f1 + 600:
                    lignes.append(d)
    ch = x30.chutes_instances(lignes, t0, fenetre=(f0, f1))
    out["chute"] = {"temps_en_chute_fenetre_s": ch["temps_en_chute_fenetre_s"], "temps_en_chute_s": ch["temps_en_chute_s"],
                    "episodes": ch["episodes"], "sensibilite": {i: v["sensibilite"] for i, v in ch["instances"].items()}}
    out["temps_en_chute_fenetre_s"] = ch["temps_en_chute_fenetre_s"]
    return out


def x30_t0(meta: dict) -> float:
    return float(meta["fenetre_mur"][0]) - float(meta["fenetre_s"][0])


# ------------------------------------------------------------------------------------------------- les décisions
def pertes(controle: dict) -> float | None:
    n = controle.get("requetes_prefixe") or 0
    return round((controle.get("pertes") or 0) / n, 5) if n else None


def falaise(p: dict, chute_min_s: float) -> bool:
    return (p.get("mesures", {}).get("temps_en_chute_fenetre_s") or 0) >= chute_min_s or (p.get("controle_apres") or {}).get("pertes", 0) > 0


def decision(passages: list[dict], a: dict) -> dict:
    """Continuer ou s'arrêter après chaque passage (règles du docstring). passages : [{bras, controle_avant,
    controle_apres, mesures}]."""
    for p in passages:
        for k in ("controle_avant", "controle_apres"):
            c = p.get(k)
            if c is not None and not c.get("ok"):
                return {"continuer": False, "raison": f"panne ou contrôle raté ({p['bras']} {p.get('id')}, {k}) : {c.get('raisons', [])[:3]}"}
    if passages and passages[0]["bras"] == "T" and not falaise(passages[0], float(a["chute_min_temoin_s"])):
        return {"continuer": False, "raison": "le premier témoin n'a pas de falaise (ni chute dans la fenêtre ni perte de jonction) : rien à apprendre"}
    n = len(passages)
    if n < len(a["ordre"]):
        return {"continuer": True}
    if n == len(a["ordre"]):
        es = [p for p in passages if p["bras"] == "E"]
        ts = [p for p in passages if p["bras"] == "T"]
        pe = [pertes(p.get("controle_apres") or {}) for p in es]
        if any(x is None or x > float(a["pertes_max"]) for x in pe):
            return {"continuer": False, "raison": f"mécanisme non observable : pertes de jonction en E {pe} (max {a['pertes_max']})"}
        if not any(falaise(p, float(a["chute_min_temoin_s"])) for p in ts):
            return {"continuer": False, "raison": "mécanisme non observable : aucun témoin avec une falaise"}
        return {"continuer": bool(a["suite"]), "raison": "mécanisme observable : les passages de la suite sont joués" if a["suite"] else "fini"}
    return {"continuer": n < len(a["ordre"]) + len(a["suite"]), "raison": "suite"}


def bilan(passages: list[dict]) -> dict:
    """Les paires (T, E) dans l'ordre joué, l'écart de temps en chute, et l'effet du bras sur la grandeur continue
    (exploratoire : test des signes rendu, jamais une confirmation)."""
    paires = []
    for k in range(0, len(passages) - 1, 2):
        a, b = passages[k], passages[k + 1]
        if {a["bras"], b["bras"]} != {"T", "E"}:
            continue
        t, e = (a, b) if a["bras"] == "T" else (b, a)
        paires.append({"T": t.get("id"), "E": e.get("id"),
                       "chute_T": t.get("mesures", {}).get("temps_en_chute_fenetre_s"),
                       "chute_E": e.get("mesures", {}).get("temps_en_chute_fenetre_s"),
                       "tour_p95_T": t.get("mesures", {}).get("tour_p95_s"), "tour_p95_E": e.get("mesures", {}).get("tour_p95_s"),
                       "premier_p99_T": t.get("mesures", {}).get("premier_token_p99_s"),
                       "premier_p99_E": e.get("mesures", {}).get("premier_token_p99_s")})
    gains = [p for p in paires if p["chute_T"] is not None and p["chute_E"] is not None and p["chute_E"] < p["chute_T"]]
    pertes_ = [p for p in paires if p["chute_T"] is not None and p["chute_E"] is not None and p["chute_E"] > p["chute_T"]]
    return {"paires": paires, "gains": len(gains), "contre": len(pertes_), "p_signes_unilateral": round(0.5 ** len(paires), 4) if paires and len(gains) == len(paires) else None,
            "nature": "exploratoire : criblage du mécanisme, ni confirmation de capacité ni de qualité"}


def passage(gnom: str, cfg: dict, bras: str, debit: int, graine: int, suffixe: str, n: int, att: dict, longueur: int, b) -> dict:
    """UN passage contrôlé (partagé avec charge/plafond_epinglage.py) : service neuf ; chauffe connue ; contrôle strict des
    deux moteurs AVANT l'essai (jonctions_verifiees : pids lus dans les journaux, vivants, relevés récents, préfixe
    bancaire du rejeu, en E 511 blocs 64 × 5 + 191 et acquisition confirmée, en T rien d'épinglé) ; l'essai seulement si
    ce contrôle passe ; puis le contrôle APRÈS (relevé postérieur à la fin de la fenêtre moins 10 s, en E acquisition
    antérieure au début de la fenêtre) et les mesures. Rend le passage ; « erreur_service » si le service ne démarre pas."""
    b.arreter_service()
    code, msg = b.servir(cfg)
    if code != 0:
        return {"bras": bras, "n": n, "config": cfg["NOM"], "debit": int(debit), "graine": int(graine),
                "erreur_service": f"service {cfg['NOM']} : {msg}"}
    sj = json.load(open(os.path.join(b.AT, "service.json")))
    dossier_service = sj.get("dossier", "")
    attendus = moteurs_attendus(dossier_service)
    ch = chauffe_connue(sj.get("instances") or [], sj.get("id") or "", att["chauffe"])
    time.sleep(float(os.environ.get("X30_ALTERNE_RELEVE_S", "2")))
    avant = x30.jonctions_verifiees(releves(dossier_service), attendus, epingler=(bras == "E"), longueur=int(longueur),
                                    prefixe_sha=att["sha"])
    if len(attendus) != int(cfg["N_INSTANCES"]):
        avant = {**avant, "ok": False, "raisons": avant["raisons"] + [f"{len(attendus)} moteurs lus pour {cfg['N_INSTANCES']} instances"]}
    if not ch["ok"]:
        avant = {**avant, "ok": False, "raisons": avant["raisons"] + [f"chauffe connue : {ch['erreurs'][:2]}"]}
    p = {"bras": bras, "n": n, "config": cfg["NOM"], "debit": int(debit), "graine": int(graine), "chauffe": ch,
         "controle_avant": avant, "moteurs": attendus}
    if avant["ok"]:
        l = b.essai(gnom, cfg, int(debit), "moteur", None, suffixe=suffixe, graine=int(graine))
        p["id"], p["dossier"] = l.get("id"), l.get("dossier")
        p["mesures"] = mesures_passage(l["dossier"], b.SEANCE)
        fm = p["mesures"].get("fenetre_mur")
        p["controle_apres"] = x30.jonctions_verifiees(
            releves(dossier_service), attendus, epingler=(bras == "E"), longueur=int(longueur), prefixe_sha=att["sha"],
            recent_apres=(fm[1] - 10) if fm else None, acquis_avant=fm[0] if fm else None,
            vivant=lambda _p: True)   # le service a pu être arrêté après un essai saturé : le pid vérifié vivant avant
        if not fm:
            p["controle_apres"] = {**p["controle_apres"], "ok": False, "raisons": p["controle_apres"]["raisons"] + ["fenêtre de l'essai illisible"]}
    return p


# ------------------------------------------------------------------------------------------------ le déroulé
# (relecture de Sol de la page commune, 20/11, seconde lecture) les durées de l'essai alterné vivent ICI, dans son chemin
# d'exécution, pas dans le script qui l'enchaîne : chauffe 360 s (fixe : chauffe et chauffe maximale égales), fenêtre 300 s,
# posées pour les essais de jouer() et rendues ensuite. Une relance qui rejoue l'épinglage par n'importe quel « balayer.py
# tourner » (reprise après une interruption, pilote automatique) a donc les mêmes durées. X30_ALTERNE_CHAUFFE_S et
# X30_ALTERNE_FENETRE_S : les répétitions à sec seulement.
ALTERNE_CHAUFFE_S = os.environ.get("X30_ALTERNE_CHAUFFE_S", "360")
ALTERNE_FENETRE_S = os.environ.get("X30_ALTERNE_FENETRE_S", "300")
DUREES_ESSAI = ("X30_MOTEUR_CHAUFFE_S", "X30_MOTEUR_CHAUFFE_MAX_S", "X30_MOTEUR_FENETRE_S")


def durees_essai() -> dict:
    return {"X30_MOTEUR_CHAUFFE_S": ALTERNE_CHAUFFE_S, "X30_MOTEUR_CHAUFFE_MAX_S": ALTERNE_CHAUFFE_S,
            "X30_MOTEUR_FENETRE_S": ALTERNE_FENETRE_S}


def jouer(gnom: str, g: dict, b, rejeu: str | None = None) -> str:
    """Le déroulé complet, avec SES durées d'essai (durees_essai : posées dans l'environnement des essais, celui d'avant
    rendu à la fin, même sur une exception)."""
    avant = {k: os.environ.get(k) for k in DUREES_ESSAI}
    os.environ.update(durees_essai())
    b.dire(f"{gnom} : durées de l'essai alterné : chauffe {ALTERNE_CHAUFFE_S} s, fenêtre {ALTERNE_FENETRE_S} s")
    try:
        return _jouer(gnom, g, b, rejeu)
    finally:
        for k, v in avant.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _jouer(gnom: str, g: dict, b, rejeu: str | None = None) -> str:
    """Le déroulé complet ; b : le module balayer (servir, essai, arreter_service, dire, ecrire, arret_demande,
    reste_utile_s, AT, SEANCE, W, EST_SERVICE_MIN). Rend « fini », « arret » ou « temps »."""
    a = valider_alterne(g)
    cfgs = {c["NOM"]: c for c in g["configs"]}
    rejeu = rejeu or os.path.join(b.W, "rejeu", "conversations.jsonl")
    att = x30.empreinte_prefixe_rejeu(rejeu, int(a["longueur"]))
    if not att.get("ok"):
        b.dire(f"{gnom} : REFUS : préfixe bancaire attendu illisible ({att.get('raison')})")
        b.ecrire({"type": "alterne", "grille": gnom, "arret": att.get("raison"), "t": int(time.time())})
        return "fini"
    b.arreter_service()
    repos = carte_au_repos(os.environ.get("SMI_Q", "nvidia-smi"))
    b.dire(f"{gnom} : moteurs arrêtés, carte {repos}")
    if not repos.get("ok"):
        b.ecrire({"type": "alterne", "grille": gnom, "arret": f"carte pas au repos : {repos.get('raison')}", "t": int(time.time())})
        return "fini"
    passages, arret = [], None
    sequence = list(a["ordre"]) + list(a["suite"])
    duree_passage_min = float(os.environ.get("X30_ALTERNE_PASSAGE_MIN", "25"))
    for i, bras in enumerate(sequence, start=1):
        if b.arret_demande():
            arret = "arrêt demandé"
            break
        if b.reste_utile_s() < duree_passage_min * 60:
            arret = f"temps : {b.reste_utile_s() // 60} min, il en faut {duree_passage_min:.0f} par passage"
            break
        cfg = cfgs[a["temoin"] if bras == "T" else a["epingle"]]
        p = passage(gnom, cfg, bras, int(a["debit"]), int(a["graine"]), f"-jt{i}{bras}", i, att, int(a["longueur"]), b)
        if p.get("erreur_service"):
            arret = p["erreur_service"]
            break
        passages.append(p)
        b.ecrire({"type": "alterne_passage", "grille": gnom, **{k: v for k, v in p.items() if k != "chauffe"}, "t": int(time.time())})
        dec = decision(passages, a)
        b.dire(f"{gnom} : passage {i} ({bras}) {p.get('id') or '(non joué)'} : chute {p.get('mesures', {}).get('temps_en_chute_fenetre_s')} s, "
               f"contrôles {p['controle_avant']['ok']}/{(p.get('controle_apres') or {}).get('ok')} ; {dec.get('raison') or 'suite'}")
        if not dec["continuer"]:
            arret = dec.get("raison")
            break
    bl = bilan([p for p in passages if p.get("mesures")])
    b.ecrire({"type": "alterne", "grille": gnom, "passages": [p.get("id") for p in passages], "bilan": bl, "arret": arret,
              "t": int(time.time())})
    b.dire(f"{gnom} : fin de l'essai alterné ({len(passages)} passages ; {bl['gains']} gains sur {len(bl['paires'])} paires, "
           f"{bl['nature']}){' ; arrêt : ' + arret if arret else ''}")
    b.arreter_service()
    return "temps" if arret and arret.startswith("temps") else ("arret" if arret == "arrêt demandé" else "fini")
