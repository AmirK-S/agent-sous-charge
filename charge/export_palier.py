"""L'export d'un palier pour un tableau de bord : un seul fichier `export.jsonl.gz` par palier, une ligne JSON par
enregistrement, qui réunit le journal du générateur (charge.moteur) et la collecte continue de la séance
(charge/collecte.py) sur l'intervalle du palier. Réutilisable par toute séance qui a les deux.

Lignes (champ `type`), toutes horodatées en secondes depuis le début du palier (`s`) :
- `schema` (la première) : la version, la description de chaque type et de ses champs, les unités ;
- `meta` : bras, débit demandé, fenêtre (début et fin, en s et en heure murale), configuration du générateur, verdict ;
- `seconde` : une par seconde du palier : arrivées, envois et fins de tours, retard d'injection max ; côté vLLM (via le
  routeur) en cours, en attente, cache ; côté client appels en vol ; CPU de chaque processus (`cpu.<nom>`, % d'un cœur)
  et son fil le plus chargé (`fil.<nom>`, s de CPU par s) ; carte (nvidia-smi, moyenne des relevés de 100 ms de la
  seconde : `gpu_occ`, `gpu_w`, et `gpu_occ_min`) ; DCGM s'il y en a (`sm_actifs`, `tenseurs`, `dram`) ;
- `instance` : toutes les 2 s environ, par instance : jauges et moyennes des histogrammes de vLLM depuis le relevé
  précédent (file, préremplissage, décodage, inter-token, e2e, en s) et tokens générés par s ;
- `appel` : un par appel au modèle : conversation, tour, rang, instance (celle du routeur), envoi, premier token et fin
  (s), tokens d'entrée, servis par le cache, générés, statut ;
- `tour` : un par tour : prévu, envoi, fin, durée, appels, résultat, retard d'injection ;
- `pyspy` : les échantillons de py-spy qui recoupent le palier (cible, fonctions les plus vues, part active des fils) ;
- `resume` (la dernière) : le palier (charge.cloture.palier), l'instrument, la décomposition du temps.
Absent = champ absent (jamais zéro).

  python -m charge.export_palier PALIER --collecte SEANCE/collecte --bras temoin [--sortie PALIER/export.jsonl.gz]
"""
from __future__ import annotations

import argparse
import collections
import csv
import gzip
import json
import os

from charge import cloture
from charge.routeur import instance_de

VERSION = 1
SCHEMA = {
    "version": VERSION,
    "unites": {"s": "secondes depuis le début du palier", "cpu": "% d'un cœur", "fil": "secondes de CPU par seconde",
               "gpu_occ": "% (nvidia-smi utilization.gpu)", "temps": "secondes"},
    "types": {
        "meta": "bras, debit, fenetre_s [début, fin], fenetre_mur, config, verdict",
        "seconde": "s, arrivees, envois, tours_finis, retard_max_s, en_cours, en_attente, kv, en_vol, cpu.<nom>, fil.<nom>, gpu_occ, gpu_occ_min, gpu_w, sm_actifs, tenseurs, dram",
        "instance": "s, i, en_cours, en_attente, kv, file_s, preremplissage_s, decodage_s, inter_token_s, e2e_s, premier_token_s, tokens_generes_par_s, mtp_tokens_par_pas",
        "appel": "conv, tour, rang, i, envoi, premier, fin, entree, cache, generes, statut",
        "tour": "conv, tour, prevu, envoi, fin, duree, appels, resultat, retard",
        "pyspy": "s0, s1, cible, propre (fonctions vues en propre), fils (part active)",
        "resume": "palier, instrument, decomposition"}}


def exporter(dossier: str, collecte: str | None, bras: str = "", sortie: str | None = None, n_instances: int = 2) -> str:
    L = cloture.lire(os.path.join(dossier, "journal.jsonl"))
    B = cloture.bornes_palier(L)
    d0 = B["debut_mur"] or 0.0
    t_fin = B["fin"] or max((l.get("t", 0) for l in L), default=0)
    m0, m1 = d0, d0 + t_fin
    sortie = sortie or os.path.join(dossier, "export.jsonl.gz")
    sec = collections.defaultdict(dict)

    def add(t, k, v=1, mode="somme"):
        if t is None:
            return
        e = sec[int(t)]
        if mode == "somme":
            e[k] = e.get(k, 0) + v
        elif mode == "max":
            e[k] = max(e.get(k, v), v)
        else:
            e[k] = v
    lignes = []
    for l in L:
        ty = l.get("type")
        if ty == "prevue":
            add(l.get("prevu"), "arrivees")
        elif ty == "tour":
            add(l.get("envoi"), "envois")
            add(l.get("fin"), "tours_finis")
            if l.get("retard_envoi") is not None:
                add(l.get("envoi"), "retard_max_s", round(l["retard_envoi"], 4), "max")
            lignes.append({"type": "tour", "conv": l.get("conv"), "tour": l.get("tour"), "prevu": l.get("prevu"), "envoi": l.get("envoi"),
                           "fin": l.get("fin"), "duree": l.get("duree"), "appels": l.get("appels"), "resultat": l.get("resultat"),
                           "retard": l.get("retard_envoi")})
        elif ty == "appel":
            lignes.append({"type": "appel", "conv": l.get("conv"), "tour": l.get("tour"), "rang": l.get("rang"),
                           "i": instance_de({"x-conversation": l.get("conv") or ""}, {}, n_instances) + 1, "envoi": l.get("envoi"),
                           "premier": l.get("premier"), "fin": l.get("fin"), "entree": l.get("tokens_entree"), "cache": l.get("tokens_cache"),
                           "generes": l.get("generes"), "statut": l.get("statut")})
        elif ty == "sonde" and l.get("src") == "vllm":
            for k, n in (("running", "en_cours"), ("waiting", "en_attente"), ("kv", "kv")):
                if l.get(k) is not None:
                    add(l["t"], n, l[k], "dernier")
        elif ty == "sonde" and l.get("src") == "vol":
            add(l["t"], "en_vol", l.get("en_vol"), "dernier")
        elif ty == "sonde" and l.get("src") == "processus" and not collecte:
            for p in l.get("procs") or []:
                if p.get("cpu") is not None:
                    add(l["t"], "cpu." + p["nom"], p["cpu"], "dernier")
    if collecte:
        f = os.path.join(collecte, "processus.jsonl")
        if os.path.exists(f):
            for l in cloture.lire(f):
                if m0 <= l["t"] < m1:
                    s = l["t"] - d0
                    for p in l.get("procs") or []:
                        if p.get("nom") and p.get("cpu") is not None:
                            add(s, "cpu." + p["nom"], p["cpu"], "dernier")
                        if p.get("nom") and p.get("cpu_fil_max_s") is not None:
                            add(s, "fil." + p["nom"], p["cpu_fil_max_s"], "dernier")
                    if (l.get("machine") or {}).get("cpu_pc") is not None:
                        add(s, "cpu_machine_pc", l["machine"]["cpu_pc"], "dernier")
        f = os.path.join(collecte, "gpu-smi.csv")
        if os.path.exists(f):
            from datetime import datetime, timezone
            par = collections.defaultdict(list)
            for row in csv.reader(open(f)):
                if not row or row[0].startswith("#"):
                    continue
                try:
                    ts = datetime.strptime(row[0].strip(), "%Y/%m/%d %H:%M:%S.%f").replace(tzinfo=timezone.utc).timestamp()
                    if m0 <= ts < m1:
                        par[int(ts - d0)].append((float(row[1]), float(row[3])))
                except (ValueError, IndexError):
                    continue
            for s, x in par.items():
                add(s, "gpu_occ", round(sum(a for a, _ in x) / len(x), 1), "dernier")
                add(s, "gpu_occ_min", min(a for a, _ in x), "dernier")
                add(s, "gpu_w", round(sum(b for _, b in x) / len(x), 1), "dernier")
        f = os.path.join(collecte, "gpu-dcgm.jsonl")
        if os.path.exists(f):
            for l in cloture.lire(f):
                if m0 <= l["t"] < m1:
                    for k in ("sm_actifs", "tenseurs", "dram"):
                        add(l["t"] - d0, k, l.get(k), "dernier")
        f = os.path.join(collecte, "instances.jsonl")
        if os.path.exists(f):
            prec = {}
            for l in cloture.lire(f):
                if "g" not in l or not (m0 <= l["t"] < m1):
                    continue
                i = l["i"]
                r = {"type": "instance", "s": round(l["t"] - d0, 2), "i": i}
                for k, n in (("en_cours", "en_cours"), ("en_attente", "en_attente"), ("kv", "kv")):
                    if k in l["g"]:
                        r[n] = l["g"][k]
                a = prec.get(i)
                if a:
                    for k in ("file", "preremplissage", "decodage", "inter_token", "e2e", "premier_token"):
                        if k in a["h"] and k in l["h"]:
                            n = l["h"][k][1] - a["h"][k][1]
                            if n > 0:
                                r[k + "_s"] = round((l["h"][k][0] - a["h"][k][0]) / n, 5)
                    dt = l["t"] - a["t"]
                    if dt > 0 and "tokens_generes" in l["g"] and "tokens_generes" in a["g"]:
                        r["tokens_generes_par_s"] = round((l["g"]["tokens_generes"] - a["g"]["tokens_generes"]) / dt, 1)
                    if "spec_brouillons" in l["g"] and "spec_brouillons" in a["g"]:
                        db = l["g"]["spec_brouillons"] - a["g"]["spec_brouillons"]
                        if db > 0:
                            r["mtp_tokens_par_pas"] = round(1 + (l["g"].get("spec_acceptes", 0) - a["g"].get("spec_acceptes", 0)) / db, 3)
                prec[i] = l
                lignes.append(r)
        f = os.path.join(collecte, "pyspy.jsonl")
        if os.path.exists(f):
            for l in cloture.lire(f):
                if l.get("t1", 0) >= m0 and l.get("t0", 1e18) < m1:
                    rs = l.get("resume") or {}
                    lignes.append({"type": "pyspy", "s0": round(l["t0"] - d0, 1), "s1": round(l["t1"] - d0, 1), "cible": l.get("cible"),
                                   "etiquette": l.get("etiquette"), "propre": (rs.get("propre") or [])[:10], "fils": rs.get("fils"),
                                   "erreur": l.get("erreur")})
    p = cloture.palier(dossier)
    meta = {"type": "meta", "bras": bras, "debit": B["debit"], "fenetre_s": [B["f0"], B["f1"]], "fenetre_mur": [B["f0_mur"], B["f1_mur"]],
            "config": next((l.get("config") for l in L if l.get("type") == "seance"), None), "verdict": p.get("etat")}
    with gzip.open(sortie, "wt") as f:
        def w(d):
            f.write(json.dumps(d, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")
        w({"type": "schema", **SCHEMA})
        w(meta)
        for s in sorted(sec):
            w({"type": "seconde", "s": s, **sec[s]})
        for l in lignes:
            w(l)
        w({"type": "resume", "palier": p, "instrument": cloture.instrument(os.path.join(dossier, "journal.jsonl")),
           "decomposition": cloture.decomposition(dossier, collecte)})
    return sortie


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("palier")
    a.add_argument("--collecte")
    a.add_argument("--bras", default="")
    a.add_argument("--sortie")
    a.add_argument("--instances", type=int, default=2)
    x = a.parse_args()
    s = exporter(x.palier, x.collecte, x.bras, x.sortie, x.instances)
    print(f"{s} ({os.path.getsize(s) // 1024} Kio)")


if __name__ == "__main__":
    main()
