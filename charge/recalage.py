"""Le recalage du rejeu sans robots sur les paliers robots (banc/plan-optimisation.md § 1.3), critères écrits d'avance :
- 3 % d'écart au plus sur chaque limite (règle du chiffre du § 6, la même des deux côtés) ;
- le même classement des configurations ;
- l'acceptation du MTP à 1 point près ;
- les tokens recalculés par appel à 5 % près, palier par palier.
Les références robots : `banc/recalage-robots.json`. Les marches rejouées : `m<n>-<configuration>/p<débit>/rapport.json`
(et `m<n>-<configuration>/spec.json` pour le MTP), sur une ou deux séances (les deux machines de R1).

  python -m charge.recalage <séance> [<autre séance>] [--sortie recalage.json]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re

from charge.analyse import limite_validee

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCES = os.path.join(ICI, "banc", "recalage-robots.json")


def _val(x):
    return math.inf if x in ("inf", None) else x


def marche_rejouee(dossier: str) -> dict | None:
    """Les paliers rejoués d'une configuration (dernière tentative par débit), sa limite et son acceptation."""
    if not os.path.isdir(dossier):
        return None
    par = {}
    for sous in sorted(os.listdir(dossier)):
        m = re.fullmatch(r"p(\d+(?:\.\d+)?)(?:-r(\d+))?", sous)
        f = os.path.join(dossier, sous, "rapport.json")
        if not m or not os.path.exists(f):
            continue
        p = json.load(open(f))["paliers"]
        if p:
            par.setdefault(float(m.group(1)), []).append((int(m.group(2) or 0), p[0]))
    if not par:
        return None
    paliers = []
    for d in sorted(par):
        p = max(par[d], key=lambda x: x[0])[1]
        t = p.get("tokens") or {}
        paliers.append({"debit_par_min": d, "valide": p["valide"], "tour_p95_s": p["tours"]["p95_s"],
                        "premier_token_p99_s": p["premier_token"]["p99_observe_s"],
                        "recalcules_par_appel": round((t.get("entree_moy") or 0) - (t.get("cache_moy") or 0), 1),
                        "conditions_ratees": [k for k, v in p["conditions"].items() if not v]})
    vals = [{"debit_h": p["debit_par_min"] * 60, "p95": _val(p["tour_p95_s"]), "valide": p["valide"],
             "ttft_p99": p["premier_token_p99_s"]} for p in paliers]
    lim = limite_validee(vals)
    spec = None
    if os.path.exists(os.path.join(dossier, "spec.json")):
        spec = json.load(open(os.path.join(dossier, "spec.json")))
    return {"paliers": paliers, "limite": lim.get("limite"), "methode": lim.get("methode"),
            "acceptation": (spec or {}).get("acceptation")}


def comparer(seances: list[str], references: str = REFERENCES) -> dict:
    ref = json.load(open(references))
    crit = ref["criteres"]
    res, ok = {}, []
    for nom, r in ref["configurations"].items():
        m = None
        for s in seances:
            for x in sorted(os.listdir(s)) if os.path.isdir(s) else []:
                if re.fullmatch(rf"m\d+-{nom}", x):
                    m = m or marche_rejouee(os.path.join(s, x))
        if m is None:
            res[nom] = {"rejouee": False}
            continue
        e = {"rejouee": True, "limite_robots": r["limite"], "limite_rejeu": m["limite"], "methode_rejeu": m["methode"]}
        e["ecart_limite"] = round(m["limite"] / r["limite"] - 1, 4) if m["limite"] and r["limite"] else None
        e["limite_tenue"] = e["ecart_limite"] is not None and abs(e["ecart_limite"]) <= crit["ecart_limite_max"]
        if r.get("acceptation") is not None:
            e["acceptation_robots"], e["acceptation_rejeu"] = r["acceptation"], m["acceptation"]
            e["acceptation_tenue"] = m["acceptation"] is not None and abs(m["acceptation"] - r["acceptation"]) <= crit["acceptation_points"]
        pr = {p["debit_par_min"]: p for p in r["paliers"]}
        e["paliers"] = []
        for p in m["paliers"]:
            q = pr.get(p["debit_par_min"])
            ligne = {**p}
            if q:
                ligne["robots"] = {k: q[k] for k in ("valide", "tour_p95_s", "premier_token_p99_s", "recalcules_par_appel")}
                ligne["ecart_recalcules"] = round(p["recalcules_par_appel"] / q["recalcules_par_appel"] - 1, 4) if q["recalcules_par_appel"] else None
                ligne["recalcules_tenus"] = ligne["ecart_recalcules"] is not None and abs(ligne["ecart_recalcules"]) <= crit["recalcules_ecart_max"]
            e["paliers"].append(ligne)
        e["recalcules_tenus"] = all(p.get("recalcules_tenus", True) for p in e["paliers"])
        e["tenu"] = e["limite_tenue"] and e.get("acceptation_tenue", True) and e["recalcules_tenus"]
        ok.append(e["tenu"])
        res[nom] = e
    rejouees = [n for n, e in res.items() if e.get("rejouee") and e.get("limite_rejeu")]
    classement = None
    if len(rejouees) == len(ref["configurations"]):
        rob = sorted(rejouees, key=lambda n: ref["configurations"][n]["limite"])
        rej = sorted(rejouees, key=lambda n: res[n]["limite_rejeu"])
        classement = {"robots": rob, "rejeu": rej, "tenu": rob == rej}
    # les configurations sans référence robots (« retention » : la finale avec --prefix-cache-retention-interval 32) :
    # leur limite rejouée, et leur gain sur la finale rejouée (la même règle des deux côtés)
    autres = {}
    for s in seances:
        for x in sorted(os.listdir(s)) if os.path.isdir(s) else []:
            mm = re.fullmatch(r"m\d+-(.+)", x)
            if mm and mm.group(1) not in ref["configurations"] and mm.group(1) not in autres:
                m = marche_rejouee(os.path.join(s, x))
                if m:
                    autres[mm.group(1)] = m
    fin = (res.get("finale") or {}).get("limite_rejeu")
    fin_robots = (ref["configurations"].get("finale") or {}).get("limite")
    for n, m in autres.items():
        m["gain_sur_la_finale_rejouee"] = round(m["limite"] / fin, 4) if m.get("limite") and fin else None
        # séance « folie » : pas de finale rejouée ; le gain sur la finale mesurée par les robots (10 798), à titre indicatif
        m["gain_sur_la_finale_robots"] = round(m["limite"] / fin_robots, 4) if m.get("limite") and fin_robots else None
    return {"configurations": res, "classement": classement, "sans_reference": autres,
            "tenu": bool(ok) and all(ok) and (classement is None or classement["tenu"]),
            "complet": classement is not None, "criteres": crit}


def ligne(r: dict) -> str:
    morceaux = []
    for n, e in r["configurations"].items():
        if not e.get("rejouee"):
            morceaux.append(f"{n} non rejouée")
            continue
        ecart = "" if e["ecart_limite"] is None else format(e["ecart_limite"], "+.1%")
        acc = "" if e.get("acceptation_rejeu") is None else ", acceptation " + format(e["acceptation_rejeu"], ".3f")
        morceaux.append(f"{n} {e['limite_rejeu']} contre {e['limite_robots']} ({ecart}{acc}) {'tenu' if e['tenu'] else 'NON TENU'}")
    for n, m in (r.get("sans_reference") or {}).items():
        morceaux.append(f"{n} {m['limite']} (sans référence robots ; ×{m['gain_sur_la_finale_rejouee']} sur la finale rejouée, "
                        f"×{m['gain_sur_la_finale_robots']} sur la finale des robots)")
    c = r["classement"]
    return "recalage : " + " ; ".join(morceaux) + (f" ; classement {'tenu' if c['tenu'] else 'NON TENU'}" if c else " ; classement à faire avec l'autre machine")


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("seances", nargs="+")
    a.add_argument("--sortie", default="")
    a.add_argument("--references", default=REFERENCES)
    x = a.parse_args()
    r = comparer(x.seances, x.references)
    if x.sortie:
        json.dump(r, open(x.sortie, "w"), ensure_ascii=False, indent=1)
    print(ligne(r))


if __name__ == "__main__":
    main()
