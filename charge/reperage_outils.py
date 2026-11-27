"""Les petits calculs du repérage (pod/reperage-h100.sh), hors du script bash.

  python -m charge.reperage_outils ligne-bench BENCH.json      # une ligne lisible d'un résultat de vllm bench serve
  python -m charge.reperage_outils choix DOSSIER_BALAYAGE      # tableau du balayage et réglage retenu (JSON)
  python -m charge.reperage_outils limite DOSSIER_ESCALIER     # paliers analysés et débit où le tour p95 atteint 10 s
  python -m charge.reperage_outils resume DOSSIER_SEANCE       # resume.json et resume.txt

Règle de choix du balayage, écrite d'avance : le plus grand débit de requêtes parmi les réglages dont le premier token
p99 reste sous 2 s ; si aucun, le premier token p99 le plus bas.
"""
from __future__ import annotations

import glob
import json
import math
import os
import sys

SEUIL_TTFT_MS = 2000


def lire(*p):
    chemin = os.path.join(*p)
    return json.load(open(chemin)) if os.path.exists(chemin) else None


def texte(*p):
    chemin = os.path.join(*p)
    return open(chemin).read().strip() if os.path.exists(chemin) else None


def ligne_bench(chemin: str) -> str:
    r = json.load(open(chemin))
    return (f"{r.get('request_throughput') or 0:.2f} req/s, premier token p99 {r.get('p99_ttft_ms') or 0:.0f} ms, "
            f"temps par token médian {r.get('median_tpot_ms') or 0:.1f} ms")


def choix(dossier: str) -> dict:
    lignes = []
    for f in sorted(glob.glob(os.path.join(dossier, "*", "bench.json"))):
        cle = os.path.basename(os.path.dirname(f))
        r = json.load(open(f))
        mbt, mns = cle.replace("mbt", "").split("-mns")
        lignes.append({"reglage": cle, "max_num_batched_tokens": int(mbt), "max_num_seqs": int(mns),
                       "req_s": r.get("request_throughput"), "tok_s": r.get("output_throughput"),
                       "ttft_p99_ms": r.get("p99_ttft_ms"), "tpot_median_ms": r.get("median_tpot_ms"),
                       "e2el_p95_ms": r.get("p95_e2el_ms")})
    tenus = [l for l in lignes if l["ttft_p99_ms"] is not None and l["ttft_p99_ms"] <= SEUIL_TTFT_MS]
    if tenus:
        c, regle = max(tenus, key=lambda l: l["req_s"] or 0), "plus grand débit parmi les premiers tokens p99 ≤ 2 s"
    elif lignes:
        c, regle = min(lignes, key=lambda l: l["ttft_p99_ms"] if l["ttft_p99_ms"] is not None else math.inf), \
            "aucun réglage sous 2 s : premier token p99 le plus bas"
    else:
        c, regle = None, "aucune mesure"
    return {"regle": regle, "choix": c, "reglages": lignes}


def limite(dossier: str) -> dict:
    from charge.analyse import interpoler_limite
    r = json.load(open(os.path.join(dossier, "rapport.json")))
    points = []
    for p in r["paliers"]:
        p95 = p["tours"]["p95_s"]
        points.append((p["debit_par_min"] * 60, math.inf if p95 == "inf" or p95 is None else p95))
    from charge.analyse import limite_validee
    vals = [{"debit_h": p["debit_par_min"] * 60, "p95": v, "valide": p["valide"],
             "ttft_p99": (p.get("premier_token") or {}).get("p99_observe_s")} for p, (_, v) in zip(r["paliers"], points)]
    return {"points_clients_h_tour_p95_s": [[d, "inf" if math.isinf(v) else v] for d, v in points],
            # le chiffre publié (§ 6) : depuis le plus haut palier validé, le plus petit franchissement des conditions
            # chiffrées (tour p95 à 10 s, premier token p99 à 2 s) ; le nom de la clé reste pour les lecteurs
            "limite_tour_p95_10s": limite_validee(vals, 10.0),
            "limite_tous_paliers": interpoler_limite(points, 10.0),
            "paliers": [{"debit_h": p["debit_par_min"] * 60, "clients": p["clients"], "valide": p["valide"],
                         "tour_p95_s": p["tours"]["p95_s"], "conditions": p["conditions"]} for p in r["paliers"]]}


def resume(s: str) -> None:
    r = {"manifeste": lire(s, "manifeste.json"), "balayage": lire(s, "balayage", "choix.json"),
         "escalier": lire(s, "escalier", "limite.json"), "nsys": texte(s, "nsys", "etat.txt"),
         "attention": texte(s, "escalier", "service", "attention.txt")}
    json.dump(r, open(os.path.join(s, "resume.json"), "w"), ensure_ascii=False, indent=1)
    t = ["== balayage (règle : " + ((r["balayage"] or {}).get("regle") or "?") + ")"]
    for l in (r["balayage"] or {}).get("reglages", []):
        t.append(f"  {l['reglage']:<18} {l['req_s'] or 0:7.2f} req/s  premier token p99 {l['ttft_p99_ms'] or 0:7.0f} ms  "
                 f"temps par token médian {l['tpot_median_ms'] or 0:6.1f} ms")
    t.append("  retenu : " + str(((r["balayage"] or {}).get("choix") or {}).get("reglage")))
    t.append("== escalier")
    for p in (r["escalier"] or {}).get("paliers", []):
        t.append(f"  {p['debit_h']:.0f} clients/h : {p['clients']} clients, tour p95 {p['tour_p95_s']} s, "
                 f"{'validé' if p['valide'] else 'rejeté'} ; " + ", ".join(k for k, v in p["conditions"].items() if not v))
    t.append("== limite (tour p95 = 10 s) : " + json.dumps((r["escalier"] or {}).get("limite_tour_p95_10s"), ensure_ascii=False))
    t.append(f"== nsys : {r['nsys']}")
    t.append(f"== moteur d'attention : {(r['attention'] or '').splitlines()[0][:150] if r['attention'] else None}")
    open(os.path.join(s, "resume.txt"), "w").write("\n".join(t) + "\n")


def main() -> None:
    cmd, arg = sys.argv[1], sys.argv[2]
    if cmd == "ligne-bench":
        print(ligne_bench(arg))
    elif cmd == "choix":
        c = choix(arg)
        json.dump(c, open(os.path.join(arg, "choix.json"), "w"), ensure_ascii=False, indent=1)
        print(f"{c['choix']['max_num_batched_tokens']} {c['choix']['max_num_seqs']}" if c["choix"] else "")
    elif cmd == "limite":
        l = limite(arg)
        json.dump(l, open(os.path.join(arg, "limite.json"), "w"), ensure_ascii=False, indent=1)
        print("limite", json.dumps(l["limite_tour_p95_10s"], ensure_ascii=False), "; paliers",
              [(p["debit_h"], "validé" if p["valide"] else "rejeté") for p in l["paliers"]])
    elif cmd == "resume":
        resume(arg)
    else:
        raise SystemExit(f"commande inconnue : {cmd}")


if __name__ == "__main__":
    main()
