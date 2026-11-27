"""Recalcul à la main des chiffres d'un palier, par un code qui ne partage rien avec `analyse.py`.

Il relit le journal brut, retrouve les clients de la fenêtre par leur seule heure prévue, refait les soustractions,
trie et prend le rang ceil(0,95 × n) avec des boucles simples. Il écrit aussi `tours-fenetre.csv` (une ligne par
tour) pour refaire le p95 dans un tableur, et affiche un échantillon de clients avec le détail des calculs.

  python -m charge.verif_main JOURNAL [--palier 0] [--echantillon 5]
"""
import argparse
import csv
import json
import math
import os
import random


def charger(chemin):
    out = []
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip():
                out.append(json.loads(ligne))
    return out


def rang_95(valeurs, p=0.95):
    v = sorted(valeurs)
    if not v:
        return None
    return v[int(math.ceil(p * len(v))) - 1]


def recalculer(chemin, palier=0):
    L = charger(chemin)
    f0 = f1 = None
    for l in L:
        if l["type"] == "palier" and l["palier"] == palier:
            if l["evenement"] == "fenetre":
                f0 = l["t"]
            if l["evenement"] == "fin_fenetre":
                f1 = l["t"]
    clients = set()
    for l in L:
        if l["type"] == "prevue" and f0 <= l["prevu"] < f1:
            clients.add(l["numero"])
    fins = {}
    convs_ids = {}
    for l in L:
        if l["type"] == "conversation":
            fins[l["numero"]] = l["resultat"]
            if l["conv"]:
                convs_ids[l["conv"]] = l["numero"]
    pannes = 0
    for n in clients:
        r = fins.get(n, "non_finie")
        if r not in ("finie", "instrument", "instrument_generateur"):
            pannes += 1
    durees = []
    lignes_csv = []
    for l in L:
        if l["type"] == "tour" and l["numero"] in clients:
            if l["resultat"] == "ok":
                d = l["fin"] - l["prevu"]
            elif l["resultat"] == "raccroche":
                d = float("inf")
            else:
                continue
            durees.append(d)
            lignes_csv.append([l["numero"], l["tour"], l["prevu"], l["fin"], d, l["resultat"]])
    n_appels = 0
    depasse = 0
    for l in L:
        if l["type"] == "appel" and convs_ids.get(l["conv"]) in clients:
            if l["premier"] is not None:
                n_appels += 1
                if l["premier"] - l["prevu"] > 2.0:
                    depasse += 1
            elif l["statut"] == "annule" and l["fin"] - l["prevu"] > 2.0:
                n_appels += 1
                depasse += 1
    return {"clients": len(clients), "tours": len(durees), "tour_p95_s": rang_95(durees), "appels": n_appels,
            "depassements_2s": depasse, "pannes": pannes, "_csv": lignes_csv, "_clients": sorted(clients), "_L": L}


def echantillon(r, n=5, graine=7):
    L = r["_L"]
    choisis = random.Random(graine).sample(r["_clients"], min(n, len(r["_clients"])))
    sortie = []
    for k in sorted(choisis):
        tours = [l for l in L if l["type"] == "tour" and l["numero"] == k]
        det = [f"tour {t['tour']} : fin {t['fin']} − prévu {t['prevu']} = {round(t['fin'] - t['prevu'], 4)} s ({t['resultat']})"
               for t in tours]
        sortie.append((k, det))
    return sortie


def main():
    p = argparse.ArgumentParser()
    p.add_argument("journal")
    p.add_argument("--palier", type=int, default=0)
    p.add_argument("--echantillon", type=int, default=5)
    a = p.parse_args()
    r = recalculer(a.journal, a.palier)
    chemin_csv = os.path.join(os.path.dirname(a.journal), f"tours-fenetre-palier{a.palier}.csv")
    with open(chemin_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["client", "tour", "prevu_s", "fin_s", "duree_s", "resultat"])
        w.writerows(r["_csv"])
    for k, det in echantillon(r, a.echantillon):
        print(f"client {k}")
        for x in det:
            print("   ", x)
    print(json.dumps({k: v for k, v in r.items() if not k.startswith("_")}, ensure_ascii=False))
    print(f"tableau des tours : {chemin_csv}")


if __name__ == "__main__":
    main()
