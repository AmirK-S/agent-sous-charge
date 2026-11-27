"""Les règles de la campagne officielle v9 (banc/PROTOCOLE.md, bloc v9 en tête), écrites avant le gel, une fonction par
règle (tests : charge/tests/test_campagne_v9.py) :

- `grille(L)` : 7 débits de 0,85 L à 1,15 L par pas de 5 %, arrondis au client par minute ; L = L_FINALE, le genou mesuré
  en rejeu de trafic naturel × 0,95 ;
- `paliers_capacite(d7)` : la rampe du test de capacité des robots, jusqu'à 1,3 × le besoin du plus haut débit de la
  grille (× 2 si la machine B joue sans feu vert : les deux grilles peuvent se chevaucher) ;
- `plafond(capacite, grille)` : le plus haut débit de la grille que l'instrument tient avec la marge de 30 % ; le centre
  hors de portée arrête la machine proprement, avant tout palier ;
- `limite_publiee(marche)` : le chiffre d'une machine et sa forme (« X », « au moins X, limitée par l'instrument »,
  « au moins X, hors grille », « moins de d1 ») ;
- `moities(calme)` : la réussite sur les deux moitiés du test, publiées séparément (banc/analyses-16-11/RESULTATS.md § 3 :
  45 tâches sœurs du développement, 45 de familles indépendantes, `banc/taches/test-independant.json`) ;
- `qualite(finales, references)` : la finale de chaque machine v9 contre la référence de chaque machine v8, appariées
  passage par passage (même graine du calme, la graine v8) ; la paire la plus défavorable décide ;
- `identite(attendu, references)` : le code de HEAD rend-il encore la référence mesurée en v8 ? Sinon la référence
  n'est plus comparable et la campagne ne part pas.

  python -m charge.campagne_v9 grille 333
  python -m charge.campagne_v9 paliers_capacite 383 [--multiplicateur 2]
  python -m charge.campagne_v9 plafond capacite-robots.json grille:283,300,316,333,350,366,383 [--multiplicateur 2]
  python -m charge.campagne_v9 limite SEANCE/m2-finale
  python -m charge.campagne_v9 moities SEANCE/m2-finale/calme
  python -m charge.campagne_v9 qualite --finale a=…/calme --finale b=…/calme --reference b2=…/calme --reference a4=…/calme --sortie f.json
  python -m charge.campagne_v9 identite --attendu banc/reference-v8.json --reference b2=…/m1-reference --reference a4=…/m1-reference
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTEURS_GRILLE = (0.85, 0.90, 0.95, 1.00, 1.05, 1.10, 1.15)
APPELS_ROBOT_V9 = 4.66      # appels de robot par conversation finie, mesurés sur le test (B2, 174/min, analyses-16-11 § 4)
MARGE_CAPACITE = 1.3        # protocole v7 § 4, inchangé
SEUIL_POINTS = -3.0         # § 8 : perte de réussite moyenne au calme contre la référence
PLANCHER_TOTAL, PLANCHER_SCENARIO = 0.70, 0.50


def _lire_json(*p):
    c = os.path.join(*p)
    if not os.path.exists(c):
        return None
    with open(c) as f:
        return json.load(f)


def _debits(g) -> list[int]:
    if isinstance(g, str):
        g = g.split(":", 1)[1] if g.startswith("grille:") else g
        return [int(x) for x in g.split(",") if x.strip()]
    return [int(x) for x in g]


# ------------------------------------------------------------------------------------------- la grille
def grille(L: float) -> list[int]:
    """7 débits, 0,85 L à 1,15 L par pas de 5 %, arrondis au client par minute ; strictement croissants (sinon L est trop
    petit pour un pas de 5 % : refus)."""
    if not L or L <= 0:
        raise ValueError(f"L_FINALE invalide : {L!r}")
    d = [int(math.floor(L * f + 0.5)) for f in FACTEURS_GRILLE]
    if any(b <= a for a, b in zip(d, d[1:])):
        raise ValueError(f"L_FINALE = {L} : grille non strictement croissante {d}")
    return d


def lire_l_finale(protocole: str) -> str:
    """La valeur de `L_FINALE = …` écrite dans le bloc v9 du protocole (un nombre, ou A_REMPLIR tant qu'elle n'est pas
    fixée) ; vide si la ligne manque."""
    import re
    with open(protocole) as f:
        m = re.search(r"`L_FINALE = ([^`]+)`", f.read())
    return m.group(1).strip() if m else ""


def lire_adaptateur(protocole: str) -> str:
    """`ADAPTATEUR_26_SHA256 = …` du bloc v9 : « aucun » (26B d'origine), une empreinte sha256, ou A_REMPLIR."""
    import re
    with open(protocole) as f:
        m = re.search(r"`ADAPTATEUR_26_SHA256 = ([^`]+)`", f.read())
    return m.group(1).strip() if m else ""


def lire_gabarit(protocole: str) -> str:
    """`GABARIT_26 = …` du bloc v9 : « actuel » (gabarit des outils figés c86277cb…), « corrige » (le bloc de réflexion
    vide réécrit après un résultat d'outil, 16fe731d…), ou A_REMPLIR (inscrit par la mise au point, charge.mise_au_point)."""
    import re
    with open(protocole) as f:
        m = re.search(r"`GABARIT_26 = ([^`]+)`", f.read())
    return m.group(1).strip() if m else ""


# ------------------------------------------------------------------------------------------- la capacité des robots
def besoin(debit_min: float, appels: float = APPELS_ROBOT_V9, facteur: float = MARGE_CAPACITE, multiplicateur: float = 1) -> float:
    """Appels de robot par seconde à tenir pour `debit_min` clients par minute, avec la marge (et × 2 sans feu vert)."""
    return multiplicateur * facteur * debit_min / 60 * appels


def paliers_capacite(d7: float, appels: float = APPELS_ROBOT_V9, facteur: float = MARGE_CAPACITE, multiplicateur: float = 1,
                     pas: int = 6, duree_s: float = 45) -> str:
    """La rampe : `pas` paliers réguliers jusqu'à la cible (1,3 × le besoin du plus haut débit), le dernier compris ;
    charge.capacite_robots --arret-au-premier-rate s'arrête au premier palier tenu à moins de 99 %."""
    cible = besoin(d7, appels, facteur, multiplicateur)
    # arrondi au centième par excès : un dernier palier arrondi par défaut (4,64 pour 4,6436) ne tiendrait plus d7
    # (répétition à sec du 17/11 : plafond à 44/min alors que toute la rampe était tenue)
    return ",".join(f"{math.ceil(round(cible * k / pas * 100, 6)) / 100:g}:{duree_s:g}" for k in range(1, pas + 1))


def tenu(capacite: dict | None) -> float:
    """Le plus haut débit demandé tenu à 99 % au moins, sur tous les essais ; 0 sans mesure."""
    m = 0.0
    for e in (capacite or {}).get("essais", [capacite] if capacite else []):
        for p in e.get("paliers", []):
            if p.get("envoyes") and p["reussis"] / p["envoyes"] >= 0.99:
                m = max(m, float(p["debit_demande_s"]))
    return m


def plafond(capacite: dict | None, debits, appels: float = APPELS_ROBOT_V9, facteur: float = MARGE_CAPACITE,
            multiplicateur: float = 1) -> dict:
    """Le plafond de l'instrument sur la grille : le plus haut débit d dont le besoin (marge comprise) est tenu.
    - centre (d4) hors de portée : la machine s'arrête proprement, aucun palier ;
    - plafond sous d7 : les débits au-dessus ne sont pas joués ; si la montée y arrive encore validée, le chiffre est
      « au moins X, limité par l'instrument » ;
    - plafond = d7 : rien n'est retiré."""
    g = _debits(debits)
    t = tenu(capacite)
    dmax = t / (multiplicateur * facteur * appels / 60) if t else 0.0
    jouables = [d for d in g if d <= dmax + 1e-9]
    centre = g[(len(g) - 1) // 2]
    p = max(jouables) if jouables else None
    return {"tenu_appels_s": t, "debit_max_min": round(dmax, 2), "plafond": p, "centre": centre,
            "centre_jouable": p is not None and p >= centre, "tout_jouable": p == g[-1], "grille": g,
            "multiplicateur": multiplicateur, "appels_par_conversation": appels, "facteur": facteur,
            "besoin_d7_appels_s": round(besoin(g[-1], appels, facteur, multiplicateur), 2),
            "texte": (f"tenu {t:g} appels/s : l'instrument tient {dmax:.1f}/min avec la marge de {facteur:g}"
                      f"{' (deux machines à la fois)' if multiplicateur != 1 else ''} ; "
                      + ("toute la grille est jouable" if p == g[-1] else
                         f"plafond {p}/min, au-dessus non joué" if p is not None and p >= centre else
                         f"le centre ({centre}/min) est hors de portée : arrêt propre, aucun palier"))}


# ------------------------------------------------------------------------------------------- le chiffre d'une machine
def limite_publiee(marche: str) -> dict:
    """Le chiffre d'une machine (§ 6) et sa forme, d'après limite.json, grille.txt et plafond-instrument.txt (écrit par
    paliers_grille quand un débit n'est pas joué faute d'instrument)."""
    lim = ((_lire_json(marche, "limite.json") or {}).get("limite_tour_p95_10s")) or {}
    joues, non_joue = [], None
    g, pi = os.path.join(marche, "grille.txt"), os.path.join(marche, "plafond-instrument.txt")
    if os.path.exists(g):
        with open(g) as f:
            joues = [(int(float(l.split()[0])), l.split()[2]) for l in f if l.strip()]
    if os.path.exists(pi):
        with open(pi) as f:
            non_joue = int(f.read().split()[0])
    valeur = lim.get("limite")
    r = {"limite_h": valeur, "methode": lim.get("methode"), "encadrement": lim.get("encadrement"),
         "joues": joues, "non_joue_instrument_min": non_joue}
    if valeur is None:
        bas = min((d for d, _ in joues), default=None)
        r.update(forme="moins de d1" if bas is not None else "aucun palier joué",
                 texte=f"moins de {bas * 60} clients/h (aucun palier validé)" if bas is not None else "aucun palier joué")
    elif str(lim.get("methode", "")).startswith("au moins") and non_joue is not None:
        r.update(forme="au moins, limitée par l'instrument",
                 texte=f"au moins {valeur:g} clients/h, limitée par l'instrument ({non_joue}/min non joué : capacité des robots)")
    elif str(lim.get("methode", "")).startswith("au moins"):
        r.update(forme="au moins, hors grille", texte=f"au moins {valeur:g} clients/h (le plus haut débit de la grille est validé)")
    else:
        r.update(forme="valeur", texte=f"{valeur:g} clients/h ({lim.get('methode')})")
    return r


def plus_bas(limites: dict) -> dict:
    """Le chiffre officiel : le plus bas des deux machines, avec la forme de la machine qui le donne ; écart publié."""
    v = {k: x for k, x in limites.items() if x and x.get("limite_h") is not None}
    if len(v) < 2:
        return {"limite_h": None, "texte": "une machine sans chiffre : pas de chiffre officiel", "machines": limites}
    k = min(v, key=lambda x: v[x]["limite_h"])
    a, b = sorted(x["limite_h"] for x in v.values())
    return {"limite_h": v[k]["limite_h"], "machine": k, "forme": v[k]["forme"], "texte": v[k]["texte"],
            "ecart_entre_machines": round(b / a - 1, 4), "au_dela_de_10_pc": b / a - 1 > 0.10}


# ------------------------------------------------------------------------------------------- la qualité au calme
def _independantes() -> set:
    with open(os.path.join(RACINE, "banc", "taches", "test-independant.json")) as f:
        return {g["id"] for g in json.load(f)}


def moitie(tache: str, independantes: set | None = None) -> str:
    return "independantes" if tache in (independantes if independantes is not None else _independantes()) else "soeurs"


def passages(calme: str) -> dict:
    """{passage (tâche#graine) : {scenario, tache, reussie, graves}} d'un calme (journal.jsonl)."""
    from charge.journal import lire
    r = {}
    for l in lire(os.path.join(calme, "journal.jsonl")):
        if l.get("type") != "conversation":
            continue
        k = l.get("conv") or f"{l['tache']}#n{l.get('numero')}"
        r[k] = {"scenario": l["scenario"], "tache": l["tache"],
                "reussie": bool(l.get("reussie")) and l.get("resultat") == "finie", "graves": int(l.get("graves") or 0)}
    return r


def _taux(xs: list) -> dict:
    n = len(xs); k = sum(1 for x in xs if x["reussie"])
    return {"reussies": k, "total": n, "taux": round(k / n, 4) if n else None, "graves": sum(x["graves"] for x in xs)}


def moities(calme: str) -> dict:
    """La réussite au calme sur chaque moitié du test (et au total, et par scénario)."""
    ind = _independantes()
    P = list(passages(calme).values())
    par_scen = {}
    for x in P:
        par_scen.setdefault(x["scenario"], []).append(x)
    return {"total": _taux(P), "soeurs": _taux([x for x in P if moitie(x["tache"], ind) == "soeurs"]),
            "independantes": _taux([x for x in P if moitie(x["tache"], ind) == "independantes"]),
            "par_scenario": {s: _taux(v) for s, v in sorted(par_scen.items())}}


def apparier(finale: dict, reference: dict, ind: set | None = None) -> dict:
    """La finale contre la référence sur leurs passages communs (même tâche, même graine) : écart en points, fourchette
    appariée à 95 % (différences −1, 0, +1 par passage ; naïve : passages traités comme indépendants), par moitié."""
    ind = ind if ind is not None else _independantes()

    def bloc(cles):
        d = [int(finale[k]["reussie"]) - int(reference[k]["reussie"]) for k in cles]
        n = len(d)
        if not n:
            return {"communs": 0, "ecart_points": None}
        m = sum(d) / n
        s = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1)) if n > 1 else 0.0
        e = 1.96 * s / math.sqrt(n)
        return {"communs": n, "finale": sum(finale[k]["reussie"] for k in cles), "reference": sum(reference[k]["reussie"] for k in cles),
                "ecart_points": round(100 * m, 2), "fourchette_points": [round(100 * (m - e), 2), round(100 * (m + e), 2)],
                "gagnees": sum(1 for x in d if x > 0), "perdues": sum(1 for x in d if x < 0),
                "graves_finale": sum(finale[k]["graves"] for k in cles), "graves_reference": sum(reference[k]["graves"] for k in cles)}
    communs = sorted(set(finale) & set(reference))
    return {"total": bloc(communs),
            "soeurs": bloc([k for k in communs if moitie(finale[k]["tache"], ind) == "soeurs"]),
            "independantes": bloc([k for k in communs if moitie(finale[k]["tache"], ind) == "independantes"]),
            "hors_paires": {"finale": len(set(finale) - set(reference)), "reference": len(set(reference) - set(finale))}}


def qualite(finales: dict, references: dict, seuil: float = SEUIL_POINTS) -> dict:
    """Règle v9 de la qualité, écrite avant : chaque finale v9 (une par machine) contre chaque référence v8 (une par
    machine), appariées ; la règle des 3 points tient si **toutes** les paires sont à −3 points ou mieux (la paire la plus
    défavorable décide) et si chaque finale tient ses planchers (70 % au total, 50 % par scénario). Les deux moitiés du
    test sont publiées pour chaque paire ; une moitié indépendante sous le seuil alors que le total passe est signalée."""
    ind = _independantes()
    P = {k: passages(v) for k, v in finales.items()}
    R = {k: passages(v) for k, v in references.items()}
    paires, pires = {}, None
    for f, pf in P.items():
        for r, pr in R.items():
            a = apparier(pf, pr, ind)
            paires[f"{f}-contre-{r}"] = a
            e = a["total"]["ecart_points"]
            if e is not None and (pires is None or e < paires[pires]["total"]["ecart_points"]):
                pires = f"{f}-contre-{r}"
    planchers = {}
    for f, c in finales.items():
        m = moities(c)
        planchers[f] = {"total": m["total"]["taux"], "ok_total": (m["total"]["taux"] or 0) >= PLANCHER_TOTAL,
                        "scenarios_sous_50": [s for s, x in m["par_scenario"].items() if (x["taux"] or 0) < PLANCHER_SCENARIO],
                        "moities": {k: m[k] for k in ("soeurs", "independantes")}}
    ecarts_ok = all(a["total"]["ecart_points"] is not None and a["total"]["ecart_points"] >= seuil for a in paires.values())
    planchers_ok = all(x["ok_total"] and not x["scenarios_sous_50"] for x in planchers.values())
    alerte = [k for k, a in paires.items() if a["independantes"]["ecart_points"] is not None and a["independantes"]["ecart_points"] < seuil]
    return {"regle": f"toutes les paires (finale v9 × référence v8) à {seuil:g} points ou mieux ; planchers 70 % et 50 %",
            "tient": bool(paires) and ecarts_ok and planchers_ok, "paire_la_plus_defavorable": pires,
            "ecart_le_plus_defavorable_points": paires[pires]["total"]["ecart_points"] if pires else None,
            "paires": paires, "planchers": planchers, "moitie_independante_sous_le_seuil": alerte,
            "references": {k: moities(v)["total"] for k, v in references.items()}}


# ------------------------------------------------------------------------------------------- l'identité de la référence
def _sha256(chemin: str) -> str:
    with open(chemin, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def identite(attendu: dict, references: dict, racine: str = RACINE, reanalyser: bool = True) -> dict:
    """La référence v8 est-elle encore celle que le code de HEAD rendrait (BANQUE_VARIANTE vide) ? Contrôles :
    empreinte du règlement et des outils, du robot, constantes de l'agent, fichiers des tâches et du service de la
    référence ; en-têtes des journaux v8 (graine, test, sans variante, robot) et leurs résultats ; et, si `reanalyser`,
    les paliers v8 de la référence rejugés par le charge.analyse de HEAD (mêmes verdicts, même limite)."""
    ecarts, notes = [], []
    os.environ["BANQUE_VARIANTE"] = ""
    from charge.banc_e1 import BancE1
    from charge.robots import ConfigRobotIA
    from mcp_banque.banque import agent as ag
    b = BancE1(processus=1)
    try:
        e = b.empreinte()
    finally:
        b.calcul.shutdown(wait=False, cancel_futures=True)
    for k, v in attendu["banc"].items():
        if e.get(k) != v:
            ecarts.append(f"banc {k} : {e.get(k)!r} au lieu de {v!r}")
    rob = ConfigRobotIA(fournisseur=attendu["robot"]["fournisseur"]).empreinte()
    for k, v in attendu["robot"].items():
        if rob.get(k) != v:
            ecarts.append(f"robot {k} : {rob.get(k)!r} au lieu de {v!r}")
    for k, v in attendu["agent"].items():
        if getattr(ag, k, None) != v:
            ecarts.append(f"agent {k} : {getattr(ag, k, None)!r} au lieu de {v!r}")
    for f, h in attendu["fichiers_sha256"].items():
        p = os.path.join(racine, f)
        if not os.path.exists(p) or _sha256(p) != h:
            ecarts.append(f"fichier {f} modifié depuis la v8")
    g8 = _lire_json(racine, attendu["graine_v8"]["fichier"]) or {}
    from charge.calendrier import empreinte as emp
    if g8.get("empreinte") != attendu["graine_v8"]["empreinte"] or emp(g8.get("graine")) != attendu["graine_v8"]["empreinte"]:
        ecarts.append("graine v8 révélée absente ou non conforme à son empreinte")
    from charge.journal import lire
    for nom, d in references.items():
        att = attendu["machines"].get(nom, {})
        cal = os.path.join(d, "calme")
        if not os.path.exists(os.path.join(cal, "journal.jsonl")):
            ecarts.append(f"{nom} : calme v8 absent ({cal})"); continue
        tete = next((l for l in lire(os.path.join(cal, "journal.jsonl")) if l.get("type") == "seance"), {})
        cf = tete.get("config") or {}
        for cond, texte in ((tete.get("empreinte") == attendu["graine_v8"]["empreinte"], "graine v8"),
                            (cf.get("partie") == "test", "tâches de test"),
                            ((tete.get("banc") or {}).get("variante") == [], "sans variante"),
                            ((tete.get("banc") or {}).get("empreinte_reglement_outils") == attendu["banc"]["empreinte_reglement_outils"], "règlement et outils"),
                            ((tete.get("robot") or {}).get("empreinte_prompt") == attendu["robot"]["empreinte_prompt"], "robot")):
            if not cond:
                ecarts.append(f"{nom} : en-tête du calme v8 : {texte} non conforme")
        rc = _lire_json(cal, "rapport-calme.json") or {}
        if att.get("calme_reussite") and (rc.get("reussite") or {}).get("total") != att["calme_reussite"]:
            ecarts.append(f"{nom} : calme v8 {(rc.get('reussite') or {}).get('total')} au lieu de {att['calme_reussite']}")
        lim = ((_lire_json(d, "limite.json") or {}).get("limite_tour_p95_10s") or {}).get("limite")
        if att.get("limite_h") is not None and lim != att["limite_h"]:
            ecarts.append(f"{nom} : limite v8 {lim} au lieu de {att['limite_h']}")
        if reanalyser:
            from charge.analyse import analyser, limite_validee
            vals = []
            for sous in sorted(x for x in os.listdir(d) if x.startswith("p") and x[1:].isdigit()):
                j = os.path.join(d, sous, "journal.jsonl")
                ancien = (_lire_json(d, sous, "rapport.json") or {}).get("paliers") or []
                if not os.path.exists(j) or not ancien:
                    continue
                neuf = analyser(j)["paliers"]
                if [p["valide"] for p in neuf] != [p["valide"] for p in ancien]:
                    ecarts.append(f"{nom}/{sous} : verdict v8 changé par le charge.analyse de HEAD")
                for p in neuf:
                    v = p["tours"]["p95_s"]
                    vals.append({"debit_h": p["debit_par_min"] * 60, "valide": p["valide"],
                                 "p95": math.inf if v in (None, "inf") else v,
                                 "ttft_p99": (p.get("premier_token") or {}).get("p99_observe_s")})
            if vals:
                l2 = limite_validee(vals, 10.0).get("limite")
                notes.append(f"{nom} : {len(vals)} paliers v8 rejugés par HEAD, limite {l2}")
                if lim is not None and (l2 is None or abs(l2 - lim) > 0.5):
                    ecarts.append(f"{nom} : limite v8 rejugée {l2} au lieu de {lim}")
    return {"identique": not ecarts, "ecarts": ecarts, "notes": notes, "banc": e, "robot": rob}


# ------------------------------------------------------------------------------------------- ligne de commande
def _paires(xs: list) -> dict:
    return dict(x.split("=", 1) for x in xs or [])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("grille").add_argument("L", type=float)
    for nom in ("l_finale", "adaptateur", "gabarit"):
        s.add_parser(nom).add_argument("protocole")
    c = s.add_parser("paliers_capacite"); c.add_argument("d7", type=float)
    pl = s.add_parser("plafond"); pl.add_argument("capacite"); pl.add_argument("grille")
    for x in (c, pl):
        x.add_argument("--multiplicateur", type=float, default=1)
        x.add_argument("--appels", type=float, default=APPELS_ROBOT_V9)
        x.add_argument("--facteur", type=float, default=MARGE_CAPACITE)
    c.add_argument("--pas", type=int, default=6); c.add_argument("--duree", type=float, default=45)
    pl.add_argument("--sortie")
    li = s.add_parser("limite"); li.add_argument("marche"); li.add_argument("--sortie")
    s.add_parser("moities").add_argument("calme")
    q = s.add_parser("qualite"); q.add_argument("--finale", action="append"); q.add_argument("--reference", action="append")
    q.add_argument("--sortie")
    i = s.add_parser("identite"); i.add_argument("--attendu", default=os.path.join(RACINE, "banc", "reference-v8.json"))
    i.add_argument("--reference", action="append"); i.add_argument("--sans-reanalyse", action="store_true"); i.add_argument("--sortie")
    a = p.parse_args()
    if a.cmd == "grille":
        print("grille:" + ",".join(map(str, grille(a.L))))
    elif a.cmd == "l_finale":
        print(lire_l_finale(a.protocole))
    elif a.cmd == "adaptateur":
        print(lire_adaptateur(a.protocole))
    elif a.cmd == "gabarit":
        print(lire_gabarit(a.protocole))
    elif a.cmd == "paliers_capacite":
        print(paliers_capacite(a.d7, a.appels, a.facteur, a.multiplicateur, a.pas, a.duree))
    elif a.cmd == "plafond":
        r = plafond(_lire_json(a.capacite), a.grille, a.appels, a.facteur, a.multiplicateur)
        if a.sortie:
            json.dump(r, open(a.sortie, "w"), ensure_ascii=False, indent=1)
        print(r["texte"])
        sys.exit(0 if r["centre_jouable"] else 1)
    elif a.cmd == "limite":
        r = limite_publiee(a.marche)
        if a.sortie:
            json.dump(r, open(a.sortie, "w"), ensure_ascii=False, indent=1)
        print(r["texte"])
    elif a.cmd == "moities":
        m = moities(a.calme)
        print(" ; ".join(f"{k} {m[k]['reussies']}/{m[k]['total']}" for k in ("total", "soeurs", "independantes")))
    elif a.cmd == "qualite":
        r = qualite(_paires(a.finale), _paires(a.reference))
        if a.sortie:
            json.dump(r, open(a.sortie, "w"), ensure_ascii=False, indent=1)
        print(("TIENT" if r["tient"] else "NE TIENT PAS") + f" : paire la plus défavorable {r['paire_la_plus_defavorable']}, "
              f"{r['ecart_le_plus_defavorable_points']} points ; moitié indépendante sous le seuil : {r['moitie_independante_sous_le_seuil'] or 'aucune'}")
        sys.exit(0 if r["tient"] else 1)
    elif a.cmd == "identite":
        r = identite(_lire_json(a.attendu), _paires(a.reference), reanalyser=not a.sans_reanalyse)
        if a.sortie:
            json.dump(r, open(a.sortie, "w"), ensure_ascii=False, indent=1)
        print(("IDENTIQUE" if r["identique"] else "DIFFÉRENTE") + " : " + ("; ".join(r["ecarts"]) or "; ".join(r["notes"]) or "contrôles passés"))
        sys.exit(0 if r["identique"] else 1)


if __name__ == "__main__":
    main()
