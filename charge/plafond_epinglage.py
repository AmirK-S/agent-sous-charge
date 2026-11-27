"""Le plafond de la base AVEC l'épinglage de la jonction, puis sa confirmation A/B/B/A contre la base sans épinglage
(préparé le 21/11/2026 ; page de dépense : pod/page-depense-plafond-epinglage.md ; grille :
pod/atelier/grilles/plafond-epinglage.yaml). Suite de mesures/porte0-epinglage-21-11.md : à 615/min, deux passages épinglés
sur deux tenus, sans chute du cache (criblage du mécanisme, pas une capacité).

Joué par pod/atelier/balayer.py pour une grille qui a un champ « plafond_epingle » ; chaque passage est UN passage contrôlé
de charge/jonction_essai.py (`passage` : service neuf, chauffe connue, contrôle strict des deux moteurs avant et après
l'essai, chauffe 360 s et fenêtre 300 s posées par `durees_essai`). Aucune condition « si_tient » : chaque étape suit
des règles écrites ici, AVANT la séance, et testées (charge/tests/test_plafond_epinglage.py).

1. La recherche (bras E seul, « -pe<k>R ») : `depart` (707/min), puis × `pas` s'il tient (813), ou la bissection
   géométrique entre le plus haut tenu (à défaut `bas_connu`, 615/min, le criblage du 21/11, non rejoué ici) et le plus
   bas saturé (659) ; `recherche_max` passages (2). Un passage ambigu (chauffe insuffisante, observation interrompue,
   bridage) est rejoué UNE fois au même débit et aux mêmes durées, dans le même compte. Pas de « borne répétée » (le
   rejeu d'un saturé proche de x30.suivant) : le budget ne la paie pas, la confirmation la remplace.
2. La confirmation A/B/B/A au palier D (le plus haut tenu par E dans la recherche ; sinon `bas_connu`) : A = T
   (AGENT_JONCTION, compteurs seuls : la base sans épinglage), B = E ; paire 1 (A1, B1) à `graines_abab[0]`, paire 2
   (B2, A2) à `graines_abab[1]`, le même trafic vérifié dans chaque paire (x30.meme_trafic). Verdict de x30.decision_abab
   (confirmé : B tient deux fois et A échoue au moins une fois ; égalité : les quatre tiennent ; infirmé : un B ne tient
   pas ; indécis : un passage ambigu). On s'arrête dès que le verdict est acquis : un B saturé (infirmé), un passage
   ambigu ou planté (indécis). A1 saturé avec B1 et B2 tenus : A2 est joué s'il reste le temps ; sinon le verdict écrit
   est « signal_abb » (un A/B/B : signal exploratoire, PAS un A/B/B/A ; relecture de Sol du 21/11, point 3).

Arrêts de tout, écrits avant : un service qui ne démarre pas ; un contrôle de la jonction raté (avant ou après un
passage) ; en E, des pertes de jonction au-delà de `pertes_max` des requêtes au préfixe (l'épinglage n'a pas tenu) ;
le temps (un passage n'est lancé que s'il finit avant la fermeture de l'atelier, fermeture comprise) ; un arrêt demandé.

Reprise : les passages déjà écrits (lignes « plafond_epingle_passage » de resultats.jsonl, cette grille) sont relus et le
déroulé repart du suivant (une relance par le pilote automatique ne rejoue rien). Résultat EXPLORATOIRE : rejeu sans
robots, une machine, au plus deux paires ; ni la qualité ni une capacité officielle.
"""
from __future__ import annotations

import json
import math
import os
import time

from charge import jonction_essai as je
from charge import x30

CHAMPS = {"temoin", "epingle", "depart", "pas", "bas_connu", "recherche_max", "graine_recherche", "graines_abab", "longueur",
          "pertes_max"}
DEFAUTS = {"pas": 1.15, "bas_connu": 615, "recherche_max": 2, "longueur": 6112, "pertes_max": 0.01}
ORDRE = ("A", "B", "B", "A")
BRAS = {"A": "T", "B": "E"}
INTERDITS = ("si_tient", "si_plante", "si_marge", "temoin_seul")   # aucune condition dans cette grille
# minutes d'un passage, mesurées le 21/11 (porte0-epinglage : 23,4 à 23,6 min de bout en bout, relance du service comprise),
# arrondies à 25 ; plus la fermeture de l'atelier (pod/x30-26b.sh : FERMETURE_S, 300 s avant la fin de séance), qui
# couperait un passage lancé sans elle
PASSAGE_MIN = float(os.environ.get("X30_PLAFOND_PASSAGE_MIN", "25"))


def fermeture_min() -> float:
    return float(os.environ.get("FERMETURE_S", "300")) / 60


def echelle() -> float:
    """(répétitions à sec SEULEMENT) les débits de la grille multipliés par X30_PLAFOND_ECHELLE : le Mac ne rejoue pas
    707/min. Refusé hors d'une répétition (A_SEC=1)."""
    e = os.environ.get("X30_PLAFOND_ECHELLE")
    if not e:
        return 1.0
    if os.environ.get("A_SEC") != "1":
        raise x30.ErreurConfig("X30_PLAFOND_ECHELLE : répétitions à sec seulement (A_SEC=1)")
    return float(e)


def valider(g: dict) -> dict:
    """Le champ « plafond_epingle » complété de ses défauts ; refuse ce qui ne serait pas cette mesure."""
    a = g.get("plafond_epingle")
    if not isinstance(a, dict) or set(a) - CHAMPS:
        raise x30.ErreurConfig(f"plafond_epingle : un dictionnaire de {sorted(CHAMPS)}")
    a = {**DEFAUTS, **a}
    cfgs = {c["NOM"]: c for c in g["configs"]}
    if a.get("temoin") not in cfgs or a.get("epingle") not in cfgs or a["temoin"] == a["epingle"] or len(cfgs) != 2:
        raise x30.ErreurConfig("plafond_epingle : temoin et epingle, les deux seules configurations de la grille")
    for c in g["configs"]:
        if any(k in c for k in INTERDITS):
            raise x30.ErreurConfig(f"plafond_epingle : {c['NOM']} : aucune condition ({', '.join(INTERDITS)}) dans cette grille")
    je.verifier_bras(cfgs[a["temoin"]], cfgs[a["epingle"]], a["longueur"], "plafond_epingle")
    for k in ("depart", "bas_connu", "recherche_max", "graine_recherche", "longueur"):
        if not isinstance(a.get(k), int) or isinstance(a.get(k), bool):
            raise x30.ErreurConfig(f"plafond_epingle : {k} entier")
    if not x30.DEBIT_MIN <= a["bas_connu"] < a["depart"]:
        raise x30.ErreurConfig("plafond_epingle : bas_connu < depart (la recherche part au-dessus du palier connu)")
    if not 1.0 < float(a["pas"]) <= 1.5:
        raise x30.ErreurConfig("plafond_epingle : pas entre 1 (exclu) et 1,5")
    if not 1 <= a["recherche_max"] <= 4:
        raise x30.ErreurConfig("plafond_epingle : recherche_max de 1 à 4")
    ga = a.get("graines_abab")
    if (not isinstance(ga, list) or len(ga) != 2 or not all(isinstance(x, int) for x in ga) or len(set(ga)) != 2
            or a["graine_recherche"] in ga):
        raise x30.ErreurConfig("plafond_epingle : graines_abab, deux graines entières distinctes (et pas celle de la recherche)")
    if not 0 <= float(a["pertes_max"]) < 1:
        raise x30.ErreurConfig("plafond_epingle : pertes_max entre 0 et 1")
    e = echelle()
    if e != 1.0:
        a = {**a, "depart": max(x30.DEBIT_MIN + 1, round(a["depart"] * e)), "bas_connu": max(x30.DEBIT_MIN, round(a["bas_connu"] * e)),
             "echelle": e}
    return a


def classe(p: dict) -> str | None:
    return x30._classe((p.get("mesures") or {}).get("etat") or "") or None


def prochain_debit(recherche: list[tuple[int, str]], a: dict) -> int | None:
    """Le débit du prochain passage de recherche, ou None (recherche finie). recherche : [(débit, classe)] dans l'ordre."""
    if len(recherche) >= int(a["recherche_max"]):
        return None
    if not recherche:
        return int(a["depart"])
    if any(c == x30.PLANTAGE for _, c in recherche):
        return None
    d, c = recherche[-1]
    if c in x30.AMBIGUS:   # rejoué une fois au même débit ; deux fois ambigu à ce débit : la recherche s'arrête
        return None if sum(1 for x, y in recherche if x == d and y in x30.AMBIGUS) >= 2 else d
    tenus = [x for x, y in recherche if y == x30.TENU]
    lo = max(tenus) if tenus else int(a["bas_connu"])
    dessus = [x for x, y in recherche if y == x30.SATURE and x > lo]
    if not dessus:
        if not tenus:
            return None
        nxt = int(round(lo * float(a["pas"])))
    else:
        hi = min(dessus)
        nxt = int(round(math.sqrt(lo * hi)))
        if not lo < nxt < hi:
            return None
    return None if nxt in {x for x, _ in recherche} else nxt


def palier_abab(recherche: list[tuple[int, str]], a: dict) -> tuple[int, str]:
    tenus = [x for x, y in recherche if y == x30.TENU]
    if tenus:
        return max(tenus), "le plus haut palier tenu par l'épinglé dans la recherche"
    return int(a["bas_connu"]), "aucun palier tenu dans la recherche : le palier du criblage du 21/11 (615/min, deux E sur deux)"


def suite_abab(cl: list[str], trafics: list[dict | None]) -> dict:
    """cl : les classes des passages joués, dans l'ordre A1, B1, B2, A2 ; trafics : la comparaison du trafic de chaque paire
    complète. Rend {continuer, verdict?, raison}."""
    if any(c == x30.PLANTAGE for c in cl):
        return {"continuer": False, "verdict": "indecis", "raison": "un passage planté (ni une saturation ni une tenue)"}
    if any(c in x30.AMBIGUS for c in cl):
        return {"continuer": False, "verdict": "indecis", "raison": "un passage ambigu : x30.decision_abab rendrait « indécis » quoi qu'il arrive"}
    for t in trafics:
        if t is not None and not t.get("identique"):
            return {"continuer": False, "verdict": "indecis", "raison": f"une paire n'a pas le même trafic ({t.get('raison')})"}
    b = [c for x, c in zip(ORDRE, cl) if x == "B"]
    if any(c != x30.TENU for c in b):
        return {"continuer": False, "verdict": "infirme", "raison": "l'épinglé ne tient pas à chaque passage"}
    if len(cl) == 3 and cl[0] != x30.TENU:
        # (relecture de Sol du 21/11, point 3) A/B/B n'est pas un A/B/B/A : A2 est joué si le temps le permet ; sinon le
        # verdict est ce SIGNAL, dit comme tel (la seconde paire incomplète : ni son trafic ni l'ordre n'y sont contrôlés)
        return {"continuer": True, "partiel": "signal_abb",
                "raison": "A/B/B : A1 saturé, B1 et B2 tenus ; A2 non joué : signal exploratoire, pas un A/B/B/A complet "
                          "(seconde paire sans témoin, ordre non contrôlé)"}
    if len(cl) == 4:
        d = x30.decision_abab(list(zip(ORDRE, cl)))
        return {"continuer": False, **d}
    return {"continuer": True, "raison": "suite"}


def _controle(p: dict, a: dict) -> str | None:
    """La raison d'un arrêt de tout après ce passage, ou None."""
    if p.get("erreur_service"):
        return p["erreur_service"]
    for k in ("controle_avant", "controle_apres"):
        c = p.get(k)
        if c is not None and not c.get("ok"):
            return f"contrôle de la jonction raté ({p['bras']} {p.get('id') or p.get('config')}, {k}) : {c.get('raisons', [])[:3]}"
    if p.get("controle_apres") is None:
        return f"passage {p.get('n')} sans contrôle après l'essai"
    if p.get("phase") == "recherche" and classe(p) == x30.PLANTAGE:
        return f"plantage en recherche ({p.get('id')}) : ni une saturation ni une tenue"
    if p["bras"] == "E":
        x = je.pertes(p["controle_apres"])
        if x is None or x > float(a["pertes_max"]):
            return f"épinglage non tenu : pertes de jonction {x} des requêtes au préfixe (max {a['pertes_max']})"
    return None


def _trafic(p1: dict, p2: dict) -> dict:
    try:
        m1, m2 = (json.load(open(os.path.join(p["dossier"], "trafic.json"))) for p in (p1, p2))
    except (OSError, ValueError, KeyError, TypeError):
        return {"identique": False, "raison": "manifeste du trafic illisible"}
    return x30.meme_trafic(m1, m2)


def etat(passages: list[dict], a: dict) -> dict:
    """Le déroulé relu sur les passages déjà joués : le prochain passage à jouer, ou la fin et son bilan."""
    for p in passages:
        r = _controle(p, a)
        if r:
            return {"fini": True, "arret": r}
    rech = [p for p in passages if p.get("phase") == "recherche"]
    ab = [p for p in passages if p.get("phase") == "abab"]
    rc = [(int(p["debit"]), classe(p)) for p in rech]
    if not ab:
        nxt = prochain_debit(rc, a)
        if nxt is not None:
            return {"fini": False, "phase": "recherche", "lettre": "E", "bras": "E", "debit": nxt, "graine": int(a["graine_recherche"])}
    d, pourquoi = palier_abab(rc, a)
    cl = [classe(p) for p in ab]
    tr = [_trafic(ab[0], ab[1]) if len(ab) >= 2 else None, _trafic(ab[2], ab[3]) if len(ab) >= 4 else None]
    s = suite_abab(cl, tr)
    if not s["continuer"]:
        return {"fini": True, "palier": d, "pourquoi_palier": pourquoi, "verdict": s.get("verdict"), "raison": s.get("raison"),
                "trafic_des_paires": tr}
    k = len(ab)
    lettre = ORDRE[k]
    return {"fini": False, "phase": "abab", "lettre": lettre, "bras": BRAS[lettre], "debit": d, "graine": int(a["graines_abab"][k // 2]),
            "palier": d, "pourquoi_palier": pourquoi, "partiel": s.get("partiel"), "raison_partiel": s.get("raison") if s.get("partiel") else None}


def verdict_final(passages: list[dict], a: dict, arret: str | None) -> dict:
    """Le verdict écrit : celui des règles s'il est acquis ; un contrôle raté le rend indécis ; un arrêt par le temps (ou
    demandé) rend le signal partiel s'il y en a un (A/B/B), sinon indécis ; sans A/B/B/A joué, aucun verdict."""
    e = etat(passages, a)
    joue = any(p.get("phase") == "abab" and p.get("mesures") for p in passages)
    if e["fini"] and not e.get("arret"):
        return {"verdict": e["verdict"], "raison": e["raison"], "palier": e["palier"], "pourquoi": e["pourquoi_palier"],
                "trafic_des_paires": e.get("trafic_des_paires")}
    if e.get("arret"):
        return {"verdict": "indecis" if joue else None, "raison": e["arret"], "palier": None, "pourquoi": None}
    return {"verdict": e.get("partiel") or ("indecis" if joue else None),
            "raison": "; ".join(x for x in (arret, e.get("raison_partiel")) if x), "palier": e.get("palier") if joue else None,
            "pourquoi": e.get("pourquoi_palier") if joue else None}


def plafond(rc: list[tuple[int, str]]) -> dict:
    h = x30.plus_haut_tenu(rc)
    return {"tenu": h["tenu"], "sature_au_dessus": h["rejete_au_dessus"], "borne_basse": h.get("borne_basse")}


# ------------------------------------------------------------------------------------------------ le déroulé
def jouer(gnom: str, g: dict, b, rejeu: str | None = None) -> str:
    """Le déroulé complet, avec les durées de l'essai alterné (je.durees_essai : chauffe 360 s fixe, fenêtre 300 s), posées
    dans l'environnement des essais et rendues à la fin. Rend « fini », « arret » ou « temps »."""
    avant = {k: os.environ.get(k) for k in je.DUREES_ESSAI}
    os.environ.update(je.durees_essai())
    b.dire(f"{gnom} : durées des passages : chauffe {je.ALTERNE_CHAUFFE_S} s, fenêtre {je.ALTERNE_FENETRE_S} s")
    try:
        return _jouer(gnom, g, b, rejeu)
    finally:
        for k, v in avant.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _relus(gnom: str, b) -> list[dict]:
    lire = getattr(b, "resultats", None)
    if lire is None:
        return []
    return [{k: v for k, v in l.items() if k not in ("type", "grille", "t")} for l in lire()
            if l.get("type") == "plafond_epingle_passage" and l.get("grille") == gnom]


def _jouer(gnom: str, g: dict, b, rejeu: str | None = None) -> str:
    a = valider(g)
    cfgs = {c["NOM"]: c for c in g["configs"]}
    rejeu = rejeu or os.path.join(b.W, "rejeu", "conversations.jsonl")
    att = x30.empreinte_prefixe_rejeu(rejeu, int(a["longueur"]))
    if not att.get("ok"):
        b.dire(f"{gnom} : REFUS : préfixe bancaire attendu illisible ({att.get('raison')})")
        b.ecrire({"type": "plafond_epingle", "grille": gnom, "arret": att.get("raison"), "t": int(time.time())})
        return "fini"
    passages = _relus(gnom, b)
    if passages:
        b.dire(f"{gnom} : reprise après {len(passages)} passages déjà joués ({[p.get('id') for p in passages]})")
    b.arreter_service()
    repos = je.carte_au_repos(os.environ.get("SMI_Q", "nvidia-smi"))
    b.dire(f"{gnom} : moteurs arrêtés, carte {repos}")
    if not repos.get("ok"):
        b.ecrire({"type": "plafond_epingle", "grille": gnom, "arret": f"carte pas au repos : {repos.get('raison')}", "t": int(time.time())})
        return "fini"
    arret = None
    besoin_s = (PASSAGE_MIN + fermeture_min()) * 60
    while True:
        e = etat(passages, a)
        if e["fini"]:
            arret = e.get("arret")
            break
        if b.arret_demande():
            arret = "arrêt demandé"
            break
        if b.reste_utile_s() < besoin_s:
            arret = f"temps : {b.reste_utile_s() // 60} min, il en faut {besoin_s / 60:.0f} par passage (fermeture comprise)"
            break
        if e.get("partiel"):
            b.dire(f"{gnom} : {e['raison_partiel']} ; A2 joué s'il reste le temps")
        n = len(passages) + 1
        cfg = cfgs[a["temoin"] if e["bras"] == "T" else a["epingle"]]
        suffixe = f"-pe{n}{'R' if e['phase'] == 'recherche' else e['lettre']}"
        b.dire(f"{gnom} : passage {n} ({e['phase']}, {e['lettre']} = {cfg['NOM']}) à {e['debit']}/min, graine {e['graine']}")
        p = je.passage(gnom, cfg, e["bras"], e["debit"], e["graine"], suffixe, n, att, int(a["longueur"]), b)
        p.update(phase=e["phase"], lettre=e["lettre"])
        passages.append(p)
        b.ecrire({"type": "plafond_epingle_passage", "grille": gnom, **{k: v for k, v in p.items() if k != "chauffe"}, "t": int(time.time())})
        b.dire(f"{gnom} : passage {n} {p.get('id') or '(non joué)'} : {classe(p)} ; chute {(p.get('mesures') or {}).get('temps_en_chute_fenetre_s')} s ; "
               f"contrôles {(p.get('controle_avant') or {}).get('ok')}/{(p.get('controle_apres') or {}).get('ok')}")
    # (relecture de Sol du 21/11, point 2) seuls les passages VALIDES (contrôles verts, pertes sous le seuil) bornent le
    # plafond ; un passage invalidé est écrit, jamais compté
    valide = lambda p: p.get("mesures") and _controle(p, a) is None   # noqa: E731
    rc = [(int(p["debit"]), classe(p)) for p in passages if p.get("phase") == "recherche" and valide(p)]
    ab = [p for p in passages if p.get("phase") == "abab" and valide(p)]
    fin = verdict_final(passages, a, arret)
    ligne = {"type": "plafond_epingle", "grille": gnom, "passages": [p.get("id") for p in passages],
             "recherche": [{"debit": p.get("debit"), "classe": classe(p), "id": p.get("id"), "valide": bool(valide(p))}
                           for p in passages if p.get("phase") == "recherche"],
             "plafond_epingle": plafond(rc),
             "abab": {"palier": fin.get("palier") or (ab[0]["debit"] if ab else None), "pourquoi": fin.get("pourquoi"),
                      "passages": [(p["lettre"], classe(p), p.get("id")) for p in ab], "verdict": fin["verdict"],
                      "raison": fin["raison"], "trafic_des_paires": fin.get("trafic_des_paires")},
             "bilan": je.bilan(ab), "arret": arret, "echelle": a.get("echelle", 1.0),
             "nature": "exploratoire : rejeu sans robots, une machine, au plus deux paires ; ni qualité ni capacité officielle",
             "t": int(time.time())}
    b.ecrire(ligne)
    b.dire(f"{gnom} : PLAFOND ÉPINGLÉ : tenu {ligne['plafond_epingle']['tenu']}/min, saturé au-dessus {ligne['plafond_epingle']['sature_au_dessus']} ; "
           f"A/B/B/A à {ligne['abab']['palier']}/min : {str(ligne['abab']['verdict']).upper()} ({ligne['abab']['raison']})"
           + (f" ; arrêt : {arret}" if arret else ""))
    b.arreter_service()
    return "temps" if arret and arret.startswith("temps") else ("arret" if arret == "arrêt demandé" else "fini")
