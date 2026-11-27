"""Banc local du routeur avec le vrai générateur (21/11), sans GPU : des faux vLLM (`charge.faux_agent`, connexions
inactives refermées à 5 s comme vLLM), le routeur à juger (avec ses mesures et ses traces, comme l'atelier), et
`charge.moteur_multi` en rejeu d'un enregistrement (le même code que sur la machine louée).

Pour chaque débit (clients par minute) : les faux vLLM et le routeur neufs, un palier du générateur (chauffe, fenêtre,
vidage), puis le relevé : appels servis par seconde dans la fenêtre, erreurs (tout l'essai), premier token et durée des
appels vus par le client (p50, p99), retard d'envoi du générateur, CPU du routeur (sonde du générateur, processus et
enfants), état /routeur.

  python -m charge.banc_routeur_reel --rejeu R --debits 870,1160,1740 --routeur "{py} -m charge.routeur --port {port} \
      --amont {amonts} --mesures --traces {traces} --processus 6" --sortie /tmp/banc-reel
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import urllib.request

from charge.banc_routeur import arreter_groupe, attendre, port_libre, quantiles

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def lire(f: str):
    for l in open(f):
        try:
            yield json.loads(l)
        except ValueError:
            continue


def relever(journal: str) -> dict:
    pal = {d["evenement"]: d["t"] for d in lire(journal) if d.get("type") == "palier"}
    t0, t1 = pal.get("fenetre"), pal.get("fin_fenetre")
    appels = [d for d in lire(journal) if d.get("type") == "appel"]
    dedans = [d for d in appels if t0 is not None and t1 is not None and d.get("envoi") is not None and t0 <= d["envoi"] < t1]
    ok = [d for d in dedans if d.get("statut") == "ok"]
    erreurs: dict[str, int] = {}
    # « annule » : un appel encore en vol à la fin du vidage, coupé par le générateur (pas une erreur du service)
    annules = sum(1 for d in appels if d.get("statut") == "annule")
    for d in appels:
        if d.get("statut") not in ("ok", "annule"):
            k = f"{d.get('statut')}: {str(d.get('erreur'))[:60]}"
            erreurs[k] = erreurs.get(k, 0) + 1
    cpu = [d.get("cpu_routeur") for d in lire(journal) if d.get("type") == "sonde" and d.get("src") == "cpu"
           and t0 is not None and t1 is not None and t0 <= d["t"] < t1 and d.get("cpu_routeur") is not None]
    gen = [d.get("cpu_generateur", 0) + sum(v for k, v in d.items() if k.startswith("cpu_travailleur_")) for d in lire(journal)
           if d.get("type") == "sonde" and d.get("src") == "cpu" and t0 is not None and t0 <= d["t"] < (t1 or 0)]
    conv = [d for d in lire(journal) if d.get("type") == "conversation"]
    return {"fenetre_s": round(t1 - t0, 1) if t0 is not None and t1 is not None else None,
            "appels_total": len(appels), "appels_fenetre": len(dedans),
            "servis_par_s": round(len(ok) / (t1 - t0), 1) if t0 is not None and t1 is not None else None,
            "erreurs": erreurs, "erreurs_total": sum(erreurs.values()), "annules_fin_de_vidage": annules,
            "premier_token": quantiles([d["premier"] - d["envoi"] for d in ok if d.get("premier") is not None]),
            "duree_appel": quantiles([d["fin"] - d["envoi"] for d in ok if d.get("fin") is not None]),
            "retard_envoi": quantiles([d["envoi"] - d["prevu"] for d in dedans if d.get("prevu") is not None]),
            "cpu_routeur_pc": {"moyenne": round(sum(cpu) / len(cpu), 1), "max": round(max(cpu), 1), "n": len(cpu)} if cpu else None,
            "cpu_generateur_pc": round(sum(gen) / len(gen), 1) if gen else None,
            "conversations": {r: sum(1 for d in conv if d.get("resultat") == r) for r in sorted({d.get("resultat") for d in conv})}}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--rejeu", required=True, help="dossier avec conversations.jsonl et journal-enregistrement.jsonl")
    p.add_argument("--debits", required=True, help="clients par minute, séparés par des virgules")
    p.add_argument("--routeur", required=True, help="commande, avec {py}, {port}, {amonts}, {traces}")
    p.add_argument("--instances", type=int, default=4)
    p.add_argument("--vitesse", type=float, default=100)
    p.add_argument("--keep-alive-s", type=float, default=5.0)
    p.add_argument("--travailleurs", type=int, default=6)
    p.add_argument("--chauffe-min-s", type=float, default=30)
    p.add_argument("--chauffe-max-s", type=float, default=60)
    p.add_argument("--fenetre-s", type=float, default=60)
    p.add_argument("--vidage-max-s", type=float, default=60)
    p.add_argument("--facteur-reflexion", type=float, default=0.12)
    p.add_argument("--sortie", required=True)
    a = p.parse_args()
    py = sys.executable
    os.makedirs(a.sortie, exist_ok=True)
    resultats = []
    for debit in [float(x) for x in a.debits.split(",")]:
        d = os.path.join(a.sortie, f"d{debit:g}")
        os.makedirs(d, exist_ok=True)
        groupes, faux = [], []
        try:
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(x for x in (ICI, os.environ.get("PYTHONPATH")) if x))
            ports = [port_libre() for _ in range(a.instances)]
            for k, pt in enumerate(ports):   # chacun enregistré dès son lancement
                faux.append(subprocess.Popen([py, "-m", "charge.faux_agent", "--port", str(pt), "--vitesse", f"{a.vitesse:g}",
                                              "--max-seqs", "512", "--kv-tokens", "4000000", "--keep-alive-s", f"{a.keep_alive_s:g}",
                                              "--nom", "faux"], cwd=ICI, env=env, stdout=open(os.path.join(d, f"faux-{k}.log"), "w"),
                                             stderr=subprocess.STDOUT, start_new_session=True))
            for pt in ports:
                attendre(f"http://127.0.0.1:{pt}/health")
            port = port_libre()
            cmd = a.routeur.format(py=shlex.quote(py), port=port, amonts=",".join(f"http://127.0.0.1:{x}" for x in ports),
                                   traces=shlex.quote(os.path.join(d, "routeur-traces.jsonl")))
            routeur_ = subprocess.Popen(shlex.split(cmd), cwd=ICI, env=env, stdout=open(os.path.join(d, "routeur.log"), "w"),
                                        stderr=subprocess.STDOUT, start_new_session=True)
            groupes.append(routeur_)
            attendre(f"http://127.0.0.1:{port}/health")
            gen = [py, "-m", "charge.moteur_multi", "--travailleurs", str(a.travailleurs), "--uvloop",
                   "--rejeu", os.path.join(a.rejeu, "conversations.jsonl"),
                   "--rejeu-journal", os.path.join(a.rejeu, "journal-enregistrement.jsonl"), "--gel-gc",
                   "--url", f"http://127.0.0.1:{port}", "--modele", "faux", "--graine", "7306215", "--paliers", f"{debit:g}",
                   "--carte", "simulee", "--chauffe-min-s", f"{a.chauffe_min_s:g}", "--chauffe-max-s", f"{a.chauffe_max_s:g}",
                   "--stabilite-s", "30", "--fenetre-s", f"{a.fenetre_s:g}", "--vidage-max-s", f"{a.vidage_max_s:g}",
                   "--facteur-reflexion", f"{a.facteur_reflexion:g}", "--arret-p95-s", "1000", "--traces", "non",
                   "--pids", json.dumps({"routeur": routeur_.pid}), "--sortie", d]
            t = time.time()
            g = subprocess.Popen(gen, cwd=ICI, env=env, stdout=open(os.path.join(d, "moteur.log"), "w"), stderr=subprocess.STDOUT,
                                 start_new_session=True)
            groupes.append(g)
            try:
                code_g = g.wait(a.chauffe_max_s + a.fenetre_s + a.vidage_max_s + 300)
            except subprocess.TimeoutExpired:
                code_g = "délai dépassé"
            try:
                etat = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/routeur", timeout=10))
            except Exception as e:  # noqa: BLE001
                etat = {"illisible": str(e)}
        finally:
            # (relecture de Sol du 21/11, B3) quoi qu'il arrive : générateur, routeur et faux vLLM arrêtés (groupes) et attendus
            echecs = []
            for x in groupes[::-1] + faux:   # chacun, même si un précédent a échoué ; les échecs dits ensemble
                try:
                    arreter_groupe(x)
                except (Exception, SystemExit) as e:  # noqa: BLE001
                    echecs.append(str(e))
            if echecs:
                raise SystemExit("arrêt incomplet : " + " ; ".join(echecs))
        r = {"debit_clients_min": debit, "routeur": a.routeur, "code_generateur": code_g, "duree_s": round(time.time() - t),
             **relever(os.path.join(d, "journal.jsonl")),
             "etat_routeur": {k: etat.get(k) for k in ("requetes", "erreurs", "processus", "requetes_par_processus")}}
        tr = os.path.join(d, "routeur-traces.jsonl")
        r["traces_routeur"] = sum(1 for _ in open(tr)) if os.path.exists(tr) else 0
        resultats.append(r)
        print(json.dumps({k: r[k] for k in ("debit_clients_min", "servis_par_s", "erreurs_total", "premier_token", "cpu_routeur_pc",
                                            "retard_envoi")}, ensure_ascii=False), flush=True)
    json.dump(resultats, open(os.path.join(a.sortie, "resultats.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
