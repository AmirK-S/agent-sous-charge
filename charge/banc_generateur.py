"""Banc du générateur de charge, sur le Mac et sans carte : le faux serveur (charge.faux_agent, rapide, il ne limite
pas) et le rejeu d'un enregistrement, pour mesurer l'instrument lui-même : retard d'injection (p50, p95, p99, max),
débit offert contre le calendrier, retard de la boucle, CPU du générateur, passages du ramasse-miettes. Compare un seul
processus (`charge.moteur`) et plusieurs (`charge.moteur_multi`), avec ou sans tas gelé (--gel-gc) et uvloop.

Critère (orchestrateur, 17/11) : à 328/min et 400/min, retard d'envoi p99 < 10 ms et débit offert à ±1 %.

  python -m charge.banc_generateur --rejeu R/conversations.jsonl --rejeu-journal R/journal-enregistrement.jsonl \
     --debits 328,400 --variantes "1,4" --gel-gc --sortie /tmp/banc-generateur
Variante : « 1 » (charge.moteur), « 4 » (charge.moteur_multi --travailleurs 4), « 4u » (avec uvloop), « 4g » (sans passage
de la génération 2), « 1n » (sans gel). Les retards et les passages du ramasse-miettes sont comptés dans la fenêtre.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time

from charge import cloture


def port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def jouer(variante: str, debit: float, a, sortie: str, url: str) -> dict:
    n = int(variante.rstrip("ung"))
    gel = a.gel_gc and not variante.endswith("n")
    mod = ["-m", "charge.moteur"] if n == 1 else ["-m", "charge.moteur_multi", "--travailleurs", str(n)] + (["--uvloop"] if "u" in variante else []) + (["--gc-gen2-jamais"] if "g" in variante else [])
    cmd = [sys.executable, *mod, "--rejeu", a.rejeu, "--rejeu-journal", a.rejeu_journal, "--url", url, "--modele", "faux",
           "--graine", str(a.graine), "--paliers", str(debit), "--carte", "simulee", "--chauffe-min-s", str(a.chauffe_s),
           "--chauffe-max-s", str(a.chauffe_s), "--stabilite-s", "20", "--fenetre-s", str(a.fenetre_s), "--vidage-max-s", str(a.vidage_s),
           "--traces", "non", "--sel-chiffres", "15,16,17,18,19,20,21,22,23,24", "--sel-base", "1234567", "--sortie", sortie]
    if gel:
        cmd.append("--gel-gc")
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": os.path.dirname(os.path.dirname(os.path.abspath(__file__)))})
    j = os.path.join(sortie, "journal.jsonl")
    if r.returncode != 0 or not os.path.exists(j):
        return {"variante": variante, "debit": debit, "erreur": (r.stderr or r.stdout)[-600:]}
    i = cloture.instrument(j)
    L = cloture.lire(j)
    B = cloture.bornes_palier(L)
    dans = lambda t: B["f0"] is not None and B["f0"] <= t < (B["f1"] or 1e18)  # noqa: E731
    gc2 = [l["duree_s"] for l in L if l.get("type") == "gc" and l.get("generation") == 2 and dans(l["t"])]
    fin = next((l for l in L if l.get("type") == "fin"), {})
    cpu = [l for l in L if l.get("type") == "sonde" and l.get("src") == "cpu" and B["f0"] and B["f0"] <= l["t"] < (B["f1"] or 1e18)]
    cles = sorted({k for l in cpu for k in l if k.startswith("cpu_generateur") or k.startswith("cpu_travailleur")})
    try:
        from charge.analyse import analyser
        g = analyser(j)["paliers"][0]["generateur"]
    except Exception:  # noqa: BLE001
        g = {}
    return {"variante": variante, "debit": debit, "gel_gc": gel, "duree_s": round(time.time() - t0),
            "retard_injection_s": i["retard_injection_s"], "ecart_offert": i["ecart_offert"], "instrument_ok": i["ok"],
            "retard_envoi_p99_analyse_s": g.get("retard_envoi_p99_s"), "retard_boucle_p99_s": i["retard_boucle_s"]["p99"],
            "gc_gen2_fenetre": {"n": len(gc2), "max_s": max(gc2) if gc2 else None}, "memoire_max_mio": fin.get("memoire_max_mio"),
            "cpu_moyen": {k[4:]: round(sum(l.get(k) or 0 for l in cpu) / len(cpu), 1) for k in cles} if cpu else {}}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--rejeu", required=True)
    p.add_argument("--rejeu-journal", required=True)
    p.add_argument("--debits", default="328,400")
    p.add_argument("--variantes", default="1,4")
    p.add_argument("--gel-gc", action="store_true")
    p.add_argument("--graine", type=int, default=7301117)
    p.add_argument("--chauffe-s", type=float, default=60)
    p.add_argument("--fenetre-s", type=float, default=120)
    p.add_argument("--vidage-s", type=float, default=20)
    p.add_argument("--vitesse", type=float, default=40, help="vitesse du faux serveur (grande : il ne limite pas)")
    p.add_argument("--sortie", required=True)
    a = p.parse_args()
    os.makedirs(a.sortie, exist_ok=True)
    port = port_libre()
    depot = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    serveur = subprocess.Popen([sys.executable, "-m", "charge.faux_agent", "--port", str(port), "--vitesse", str(a.vitesse),
                                "--max-seqs", "512", "--kv-tokens", "50000000", "--nom", "faux"], cwd=depot,
                               env={**os.environ, "PYTHONPATH": depot}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        import urllib.request
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1)
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        res = []
        for d in [float(x) for x in a.debits.split(",")]:
            for v in a.variantes.split(","):
                r = jouer(v, d, a, os.path.join(a.sortie, f"{v}-{int(d)}"), f"http://127.0.0.1:{port}")
                res.append(r)
                print(json.dumps(r, ensure_ascii=False), flush=True)
        json.dump(res, open(os.path.join(a.sortie, "banc.json"), "w"), ensure_ascii=False, indent=1)
    finally:
        serveur.terminate()
        serveur.wait(10)


if __name__ == "__main__":
    main()
