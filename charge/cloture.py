"""La séance de clôture de la v9 (pod/cloture-26b.sh), repérage sans robots et rien d'officiel : ses règles, écrites
avant la séance, une fonction chacune (tests : charge/tests/test_cloture.py), et ses analyses.

**Clôture réduite (17/11 soir, 6 $)** : D, puis M (le bras MPS, `mps_seance`), puis U (une instance seule à la moitié
du débit, `seule_seance`) ; C et A ne partent plus (leur code reste). Mesures directes de l'analyse v9 (§ 8) :
`iterations_fenetre` (la durée de chaque pas), `traces_fenetre` (le premier token requête par requête), `etat_carte`.

Trois étapes reprenables à l'origine (revue de Codex du 17/11, banc/revue-plan-expert-codex-17-11.md ; relecture de Sol,
banc/relecture-cloture-sol-17-11.md), chacune avec une échéance absolue depuis le début de la facturation :
D. **Diagnostic** (≈ 3,5 $, installation comprise) : le témoin (la finale v9 servie à l'identique) en rejeu du trafic de
   la mise au point, au bas et au haut de la grille officielle (285 et 328/min : elle n'a désigné aucun goulot), plus le
   seuil S = 1,15 × genou ; l'instrument d'abord ; un palier **sans profilage** au genou pour mesurer ce que coûte
   l'instrumentation (et, après un allègement, le témoin refait avec l'instrumentation retenue, qui donne le premier
   token de référence) ; puis deux captures nsys de 25 s (285 et 328/min) sur les DEUX instances lancées sous nsys.
C. **Criblage** (≈ 2,5 $) : deux candidats au plus, **choisis par `choisir_candidats` d'après le diagnostic** ; chacun
   joué au seuil S puis, s'il y passe, au genou du témoin.
A. **Comparaison du seul gagnant** (le reste) : paires A/B en ordre équilibré tiré d'avance, une graine fraîche par paire,
   fenêtres utiles de 600 s, vidage complet, grille préécrite ; intervalle apparié à 95 % sur le logarithme du rapport
   des capacités, encadrements publiés.

Règles (seuils = déclencheurs proposés par la revue, pas des lois) :
- `instrument(journal)` : **l'instrument d'abord**. Retard d'injection p99 ≤ 50 ms et arrivées réellement offertes (reçues
  par les travailleurs du générateur, réconciliées avec les prévues et les terminées) pas plus de 1 % sous les prévues, et
  aucun palier invalidé par le générateur ; sinon « réparer avant de conclure » : aucune conclusion, aucun criblage.
- `cout_instrumentation(sans, avec)` : le palier profilé au genou contre le palier sans profilage au même débit ; si le
  temps par token (le pas du moteur, son débit) se dégrade de plus de 2 % ou le tour p50 de plus de 5 %, « alléger » ;
  le premier token p50, surtout fait de file, est seulement publié. Comparaison successive : la collecte et l'évolution
  du cache s'y mêlent (limite dite).
- `qui_limite(diag)` : dans l'ordre, (1) l'instrument ; (2) un **fil de cœur moteur** à ≥ 90 % d'un cœur pendant au moins
  la moitié des secondes de la fenêtre, **et** la carte occupée moins de 90 % du temps : « Python du cœur moteur »
  seulement si py-spy montre ce fil actif ≥ 90 % avec moins de 30 % d'attente native (synchronisation CUDA, socket…),
  sinon « fil du cœur moteur occupé (Python non confirmé) » ; (3) la **carte** : occupée ≥ 90 % du temps (union des noyaux
  des DEUX moteurs sur la fenêtre capturée par nsys si pris, sinon nvidia-smi ≥ 95 %) ; (4) le **frontal d'API** ou (5) le
  **routeur** : fil le plus chargé ≥ 90 % la moitié des secondes ; (6) sinon « aucun processus saturé ». Rien n'est présumé.
- `choisir_candidats(diag)` : deux au plus, dans l'ordre : frontal accusé → `api2` ; moteurs hors du nœud NUMA de la carte
  → `numa` (un bridage du quota CPU est signalé, pas « corrigé » par une affinité) ; remplissage des graphes ≥ 10 % des
  tokens ou ≥ 20 % des pas sans graphe → `graphes` ; carte accusée → `moe` (le backend suivant de la liste de vLLM) puis
  MTP ; fil moteur accusé → MTP (plus de tokens par pas) puis `graphes` ; rien d'accusé → `budget1024` puis MTP.
  MTP = `mtp4` si la position 3 est acceptée ≥ 50 %, sinon `mtp2`. CANDIDATS=… (orchestrateur) remplace la règle.
- `criblage(temoin, bras)` : un candidat **donne un signal** si ses paliers au seuil S et au genou sont **validés (toutes
  conditions)** avec un **instrument sain** (le dernier essai de chaque débit fait foi), et si son premier token p99 au
  genou ne dépasse pas celui du témoin de plus de 10 % ; sinon il s'arrête. Entre deux signaux : le plus bas tour p95 au
  seuil.
- `paires(...)` : « gain crédible » si l'estimation est ≥ 15 % et la borne basse > 0 ; « gain d'au moins 15 % établi »
  si la borne basse ≥ 15 % ; moins de trois paires utilisables, ou une capacité seulement bornée par la grille :
  exploratoire (les encadrements sont publiés).
- `decomposition(...)` : « où va le temps » est une **approximation** (moyennes de populations différentes), pas une
  attribution causale ; le retard d'injection, avant l'envoi, est publié à part.

  python -m charge.cloture instrument PALIER [--debit 300]
  python -m charge.cloture diagnostic SEANCE --collecte SEANCE/collecte --sortie SEANCE/diagnostic.json
  python -m charge.cloture candidats SEANCE/diagnostic.json
  python -m charge.cloture criblage SEANCE --sortie SEANCE/criblage.json
  python -m charge.cloture ordre_paires 6 --graine 7301117
  python -m charge.cloture paires SEANCE/comparaison
  python -m charge.cloture resume SEANCE
"""
from __future__ import annotations

import argparse
import collections
import csv
import gzip
import json
import math
import os
import random
import re
import sys

G_REF = int(os.environ.get("G_REF", "328"))   # le haut de la grille officielle v9 (285 à 328 validés : aucun goulot désigné)
SEUIL_GAIN = 0.15
TOLERANCE_TTFT = 0.10
RETARD_P99_MAX_S = float(os.environ.get("CLOTURE_RETARD_P99_MAX_S", "0.050"))   # changé seulement à sec
OFFERT_MIN = -0.01
COUT_MAX = 0.02
FIL_SATURE = 0.90
PART_SECONDES = 0.5
CARTE_OCCUPEE = 0.90
SMI_OCCUPEE = 95.0
PADDING_MAX = 0.10
SANS_GRAPHE_MAX = 0.20
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}

# les bras : les arguments de vllm serve qui changent par rapport au témoin (pod/cloture-26b.sh les applique)
BRAS = {"temoin": {}, "mtp0": {"spec": 0}, "mtp2": {"spec": 2}, "mtp4": {"spec": 4},
        "budget512": {"args": ["--max-num-batched-tokens", "512"]}, "budget1024": {"args": ["--max-num-batched-tokens", "1024"]},
        "api2": {"args": ["--api-server-count", "2"]}, "numa": {"numa": True},
        # graphes adaptés : des tailles serrées, multiples de num_speculative_tokens + 1 = 4 (vLLM 0.32 ajuste aussi),
        # jusqu'à 64 séquences × 4 positions
        "graphes": {"args": ["--cudagraph-capture-sizes"] + [str(x) for x in list(range(4, 129, 4)) + list(range(136, 257, 8))]}}
MOE_CLI = {"TRITON": "triton", "FLASHINFER_CUTLASS": "flashinfer_cutlass", "FLASHINFER_TRTLLM": "flashinfer_trtllm"}


def lire(chemin: str) -> list[dict]:
    o = gzip.open if chemin.endswith(".gz") else open
    with o(chemin, "rt", errors="replace") as f:
        return [json.loads(l) for l in f if l.strip()]


def _q(xs: list[float], q: float):
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    a, b = int(math.floor(k)), int(math.ceil(k))
    return round(xs[a] + (xs[b] - xs[a]) * (k - a), 5)


def _json(*p):
    c = os.path.join(*p)
    try:
        return json.load(open(c))
    except (OSError, ValueError):
        return None


def bornes_palier(L: list[dict]) -> dict:
    """La fenêtre du palier, en temps du journal et en heure murale (pour la collecte)."""
    s = next((l for l in L if l.get("type") == "seance"), {})
    b = [l for l in L if l.get("type") == "palier"]
    f0 = next((l["t"] for l in b if l.get("evenement") == "fenetre"), None)
    f1 = next((l["t"] for l in b if l.get("evenement") == "fin_fenetre"), None)
    fin = next((l["t"] for l in L if l.get("type") == "fin"), None)
    d0 = s.get("debut_mur")
    mur = (lambda t: None if t is None or d0 is None else d0 + t)
    debit = next((l.get("debit") for l in b), None)
    return {"f0": f0, "f1": f1, "fin": fin, "debut_mur": d0, "f0_mur": mur(f0), "f1_mur": mur(f1), "fin_mur": mur(fin), "debit": debit}


# ------------------------------------------------------------------------------------------- l'instrument
def instrument(journal: str, debit: float | None = None) -> dict:
    """Retard d'injection (envoi réel − heure prévue, chaque tour et chaque premier appel), p50/p95/p99 ; débit
    réellement offert dans la fenêtre (arrivées lancées / durée) contre le débit demandé ; retard de la boucle."""
    L = lire(journal)
    B = bornes_palier(L)
    f0, f1 = B["f0"], B["f1"]
    debit = debit or B["debit"]
    dans = (lambda t: t is not None and (f0 is None or f0 <= t < (f1 or 1e18)))
    r = [l["retard_envoi"] for l in L if l.get("type") == "tour" and l.get("retard_envoi") is not None and dans(l.get("prevu"))]
    lance = [l["lance"] - l["prevu"] for l in L if l.get("type") == "prevue" and l.get("lance") is not None and dans(l.get("prevu"))]
    # le débit réellement offert : les arrivées lancées dans la fenêtre contre celles que le calendrier y prévoit (le
    # calendrier est un tirage de Poisson, le même pour tous les bras à graine égale : sur 300 s à 300/min il s'écarte
    # du débit nominal de ±2,6 % sans que l'instrument y soit pour rien ; l'écart nominal est publié à part)
    n_arr = sum(1 for l in L if l.get("type") == "prevue" and dans(l.get("prevu")))
    # en plusieurs processus (charge/moteur_multi.py), une arrivée n'est offerte que quand son travailleur l'a reçue
    # (ligne « recue ») ; sinon (un seul processus), quand le générateur l'a lancée
    prevus = {l["numero"]: l["prevu"] for l in L if l.get("type") == "prevue" and dans(l.get("prevu"))}
    recues = {l["numero"]: l["t"] for l in L if l.get("type") == "recue"}
    multi = bool(recues)
    if multi:
        n_lance = sum(1 for k in prevus if k in recues and dans(recues[k]))
        lance = [recues[k] - prevus[k] for k in prevus if k in recues]
    else:
        n_lance = sum(1 for l in L if l.get("type") == "prevue" and dans(l.get("lance")))
    terminees = sum(1 for l in L if l.get("type") == "conversation" and l.get("numero") in prevus
                    and l.get("resultat") not in ("non_finie", "coupee_fin_seance"))
    invalide = [l for l in L if l.get("type") == "palier" and l.get("evenement") == "invalide"]
    boucle = [l["retard_boucle_s"] for l in L if l.get("type") == "sonde" and l.get("src") == "cpu" and dans(l.get("t"))]
    duree = (f1 - f0) if f0 is not None and f1 is not None else None
    offert = n_lance / duree * 60 if duree else None
    ecart = (n_lance / n_arr - 1) if n_arr else None
    nominal = (n_arr / duree * 60 / debit - 1) if duree and debit else None
    p99 = _q(r, 0.99)
    ok = p99 is not None and p99 <= RETARD_P99_MAX_S and (ecart is None or ecart >= OFFERT_MIN) and not invalide
    raisons = [f"palier invalidé par le générateur : {l.get('raison')}" for l in invalide]
    if p99 is None:
        raisons.append("aucun tour dans la fenêtre")
    elif p99 > RETARD_P99_MAX_S:
        raisons.append(f"retard d'injection p99 {p99 * 1000:.0f} ms > {RETARD_P99_MAX_S * 1000:.0f} ms")
    if ecart is not None and ecart < OFFERT_MIN:
        raisons.append(f"{n_lance} arrivées {'reçues par les travailleurs' if multi else 'lancées'} pour {n_arr} prévues ({100 * ecart:.1f} %)")
    sigma = (math.sqrt(n_arr) / n_arr) if n_arr else None
    return {"debit_demande": debit, "debit_offert": round(offert, 2) if offert else None, "ecart_offert": round(ecart, 4) if ecart is not None else None,
            "ecart_calendrier_nominal": round(nominal, 4) if nominal is not None else None,
            "ecart_type_poisson": round(sigma, 4) if sigma else None, "arrivees": n_arr, "lancees": n_lance,
            "reconciliation": {"prevues": n_arr, ("recues" if multi else "lancees"): n_lance, "terminees": terminees,
                               "source": "travailleurs (lignes « recue »)" if multi else "générateur (lignes « prevue »)"},
            "retard_injection_s": {"p50": _q(r, .5), "p95": _q(r, .95), "p99": p99, "max": max(r) if r else None, "n": len(r)},
            "retard_lancement_s": {"p50": _q(lance, .5), "p99": _q(lance, .99)},
            "retard_boucle_s": {"p50": _q(boucle, .5), "p99": _q(boucle, .99)},
            "ok": ok, "raisons": raisons}


# ------------------------------------------------------------------------------------------- le palier
def palier(dossier: str) -> dict:
    """Ce qu'un palier rejoué dit : état, tour p50/p95, premier token p50/p99, temps par token, CPU (rapport de
    charge.moteur)."""
    r = _json(dossier, "rapport.json") or {}
    p = (r.get("paliers") or [{}])[0]
    t, pt = p.get("tours") or {}, p.get("premier_token") or {}
    etat = None
    try:
        from charge.marches_outils import palier_etat
        etat = palier_etat(dossier)
    except Exception:  # noqa: BLE001
        pass
    j = os.path.join(dossier, "journal.jsonl")
    i = instrument(j) if os.path.exists(j) else {"ok": False, "raisons": ["pas de journal"]}
    return {"debit": p.get("debit_par_min"), "etat": etat, "valide": p.get("valide"), "instrument_ok": i["ok"],
            "instrument_raisons": i["raisons"],
            "rates": [k for k, v in (p.get("conditions") or {}).items() if not v],
            "tour_p50_s": t.get("p50_s"), "tour_p95_s": t.get("p95_s"),
            "premier_token_p50_s": pt.get("p50_s"), "premier_token_p99_s": pt.get("p99_observe_s"),
            "temps_par_token_s": (p.get("temps_par_token") or {}).get("moyenne_s"), "clients": p.get("clients"),
            "derive": {k: v.get("tenu") for k, v in (p.get("derive") or {}).items()},
            "generateur": {k: (p.get("generateur") or {}).get(k) for k in ("retard_envoi_p99_s", "retard_boucle_p99_s", "cpu_generateur_moyen")}}


def cout_instrumentation(sans: dict, avec: dict) -> dict:
    """Le palier profilé contre le palier sans profilage, au même débit (dictionnaires de `palier`)."""
    ecarts = {}
    for k in ("temps_par_token_s", "tour_p50_s", "premier_token_p50_s"):
        a, b = sans.get(k), avec.get(k)
        if a and b:
            ecarts[k] = round(b / a - 1, 4)
    # le débit du moteur se lit sur le temps par token (le pas de décodage) ; le tour p50 contient la file et les outils,
    # le premier token p50 surtout la file (à sec, +1,7 ms sur 29 ms suffisaient à déclencher) : seulement publié
    seuils = {"temps_par_token_s": COUT_MAX, "tour_p50_s": 2.5 * COUT_MAX}
    depasse = [k for k, s in seuils.items() if (ecarts.get(k) or 0) > s]
    return {"ecarts": ecarts, "depasse": depasse, "alleger": bool(depasse),
            "regle": f"alléger si le temps par token se dégrade de plus de {COUT_MAX:.0%} ou le tour p50 de plus de {2.5 * COUT_MAX:.0%} avec la collecte"}


# ------------------------------------------------------------------------------------------- la collecte d'une fenêtre
def _dans(l, t0, t1):
    return t0 is not None and t1 is not None and t0 <= l.get("t", -1) < t1


def processus_fenetre(collecte: str, t0: float | None, t1: float | None) -> dict:
    """Par processus (nom de la collecte : moteur_1, api_1, routeur, generateur…) : CPU moyen et p95 (% d'un cœur), fil
    le plus chargé (p50, part des secondes à ≥ 90 % d'un cœur), fils actifs ; la machine ; le coût de la collecte."""
    f = os.path.join(collecte, "processus.jsonl")
    if not os.path.exists(f):
        return {}
    par: dict[str, dict] = {}
    machine = []
    for l in lire(f):
        if not _dans(l, t0, t1):
            continue
        machine.append(l.get("machine") or {})
        for p in l.get("procs") or []:
            n = p.get("nom")
            if not n:
                continue
            e = par.setdefault(n, {"role": p.get("role"), "cpu": [], "fil": [], "actifs": [], "par_fil": collections.Counter(), "n": 0})
            e["n"] += 1
            for nom_f, x in p.get("par_fil") or []:
                e["par_fil"][nom_f] += x
            if p.get("cpu") is not None:
                e["cpu"].append(p["cpu"])
            if p.get("cpu_fil_max_s") is not None:
                e["fil"].append(p["cpu_fil_max_s"])
            if p.get("fils_actifs") is not None:
                e["actifs"].append(p["fils_actifs"])
    out = {"processus": {}}
    for n, e in sorted(par.items()):
        out["processus"][n] = {"role": e["role"], "cpu_moyen": round(sum(e["cpu"]) / len(e["cpu"]), 1) if e["cpu"] else None,
                               "cpu_p95": _q(e["cpu"], .95), "fil_max_p50": _q(e["fil"], .5),
                               "part_fil_sature": round(sum(1 for x in e["fil"] if x >= FIL_SATURE) / len(e["fil"]), 3) if e["fil"] else None,
                               "fils_actifs_moyen": round(sum(e["actifs"]) / len(e["actifs"]), 1) if e["actifs"] else None, "releves": len(e["cpu"]),
                               # le CPU par fil, en part d'un cœur sur la fenêtre : les quatre fils les plus chargés
                               "fils_principaux": [[f, round(x / e["n"], 3)] for f, x in e["par_fil"].most_common(4)] if e["n"] else []}
    if machine:
        cpu = [m.get("cpu_pc") for m in machine if m.get("cpu_pc") is not None]
        out["machine"] = {"cpu_pc_moyen": round(sum(cpu) / len(cpu), 1) if cpu else None,
                          "coeurs_sup_90_moyen": round(sum(m.get("coeurs_sup_90", 0) for m in machine) / len(machine), 2),
                          "coeurs": machine[-1].get("coeurs")}
    c = os.path.join(collecte, "cout.jsonl")
    if os.path.exists(c):
        x = [l for l in lire(c) if _dans(l, t0, t1)]
        if x:
            out["cout_collecte"] = {"cpu_pc_moyen": round(sum(l["cpu_collecte_pc"] for l in x) / len(x), 2),
                                    "enfants_pc_moyen": {k: round(sum(l["cpu_enfants_pc"].get(k, 0) for l in x) / len(x), 2)
                                                         for k in sorted({k for l in x for k in l["cpu_enfants_pc"]})}}
    q = os.path.join(collecte, "cgroup.jsonl")
    if os.path.exists(q):
        x = [l for l in lire(q) if _dans(l, t0, t1)]
        if len(x) >= 2:
            a, b = x[0], x[-1]
            out["cgroup"] = {"bridages": (b.get("nr_throttled") or 0) - (a.get("nr_throttled") or 0),
                             "bride_s": round(((b.get("throttled_usec") or 0) - (a.get("throttled_usec") or 0)) / 1e6, 3),
                             "quota_coeurs": b.get("quota_coeurs")}
    return out


def carte_fenetre(collecte: str, t0: float | None, t1: float | None) -> dict:
    """nvidia-smi à 100 ms (occupation : part du temps où au moins un noyau tourne, au sens de nvidia-smi ; puissance,
    fréquence) et DCGM s'il a produit des données. Absent = None, jamais zéro."""
    out = {}
    f = os.path.join(collecte, "gpu-smi.csv")
    if os.path.exists(f) and t0 is not None:
        from datetime import datetime, timezone
        u, w, mhz = [], [], []
        for row in csv.reader(open(f)):
            if not row or row[0].startswith("#"):
                continue
            try:
                ts = datetime.strptime(row[0].strip(), "%Y/%m/%d %H:%M:%S.%f").replace(tzinfo=timezone.utc).timestamp()
            except ValueError:
                continue
            if not (t0 <= ts + float(os.environ.get("DECALAGE_SMI_S", "0")) < t1):
                continue
            try:
                u.append(float(row[1])); w.append(float(row[3])); mhz.append(float(row[4]))
            except (ValueError, IndexError):
                pass
        if u:
            out["smi"] = {"echantillons": len(u), "occupation_moyenne_pc": round(sum(u) / len(u), 1), "occupation_p10_pc": _q(u, .1),
                          "part_sous_50_pc": round(sum(1 for x in u if x < 50) / len(u), 3),
                          "part_a_zero": round(sum(1 for x in u if x == 0) / len(u), 3),
                          "puissance_w_moyenne": round(sum(w) / len(w), 1) if w else None, "sm_mhz_moyen": round(sum(mhz) / len(mhz)) if mhz else None}
    d = os.path.join(collecte, "gpu-dcgm.jsonl")
    if os.path.exists(d):
        x = [l for l in lire(d) if _dans(l, t0, t1)]
        out["dcgm"] = ({k: round(sum(l[k] for l in x) / len(x), 4) for k in ("sm_actifs", "occupation", "tenseurs", "dram")} | {"echantillons": len(x)}
                       if x else {"echantillons": 0, "note": "dcgmi présent mais aucune donnée dans la fenêtre"})
    return out


def instances_fenetre(collecte: str, t0: float | None, t1: float | None) -> dict:
    """Par instance : moyennes des jauges (en cours, en attente, cache) et différences des histogrammes et compteurs
    entre le premier et le dernier relevé de la fenêtre (temps moyen en file, préremplissage, décodage, inter-token, e2e ;
    MTP : acceptation, tokens par pas)."""
    f = os.path.join(collecte, "instances.jsonl")
    if not os.path.exists(f):
        return {}
    par: dict[int, list] = {}
    for l in lire(f):
        if _dans(l, t0, t1) and "g" in l:
            par.setdefault(l["i"], []).append(l)
    out = {}
    for i, x in sorted(par.items()):
        g = lambda k: [l["g"][k] for l in x if k in l["g"]]  # noqa: E731
        d = {"releves": len(x)}
        for k in ("en_cours", "en_attente", "kv"):
            v = g(k)
            d[k + "_moyen"] = round(sum(v) / len(v), 3) if v else None
            d[k + "_max"] = max(v) if v else None
        a, b = x[0], x[-1]
        for k in ("file", "preremplissage", "decodage", "inference", "premier_token", "inter_token", "e2e"):
            if k in a.get("h", {}) and k in b.get("h", {}):
                n = b["h"][k][1] - a["h"][k][1]
                d[k + "_moyen_s"] = round((b["h"][k][0] - a["h"][k][0]) / n, 5) if n > 0 else None
        def dg(k):
            return (b["g"][k] - a["g"][k]) if k in a["g"] and k in b["g"] else None
        br, pr, ac = dg("spec_brouillons"), dg("spec_proposes"), dg("spec_acceptes")
        if br:
            d["mtp"] = {"acceptation": round(ac / pr, 4) if pr else None, "tokens_par_pas": round(1 + ac / br, 3)}
        tg = dg("tokens_generes")
        if tg is not None and b["t"] > a["t"]:
            d["tokens_generes_par_s"] = round(tg / (b["t"] - a["t"]), 1)
        out[str(i)] = d
    return out


def routeur_fenetre(collecte: str, t0: float | None, t1: float | None) -> dict | None:
    f = os.path.join(collecte, "routeur.jsonl")
    if not os.path.exists(f):
        return None
    x = [l for l in lire(f) if _dans(l, t0, t1) and l.get("mesures")]
    if len(x) < 2:
        return None
    # (21/11) le routeur en plusieurs processus : un processus mort dans la fenêtre (ses comptes depuis son dernier envoi,
    # nominalement une seconde, perdus) ou un relevé incomplet (un vivant sans envoi récent) : la fenêtre est sautée
    if any(l.get("incomplet") for l in x) or len({(l.get("processus") or {}).get("morts") for l in x}) > 1:
        return None
    a, b = x[0]["mesures"], x[-1]["mesures"]
    s = {}
    for nom in ("entete", "premier", "e2e"):
        n = sum(b[i].get("n_" + nom, 0) - a.get(i, {}).get("n_" + nom, 0) for i in b)
        so = sum(b[i].get("somme_" + nom, 0) - a.get(i, {}).get("somme_" + nom, 0) for i in b)
        s[nom + "_moyen_s"] = round(so / n, 5) if n > 0 else None
    s["requetes_par_instance"] = {i: b[i].get("n_e2e", 0) - a.get(i, {}).get("n_e2e", 0) for i in b}
    return s


# ------------------------------------------------------------------------------------------- nsys, graphes, MFU
def _intervalles(csv_trace: str, max_lignes: int = 5_000_000) -> list[tuple[float, float]]:
    debut = duree = nom = None
    iv = []
    with open(csv_trace, errors="replace") as f:
        r = csv.reader(f)
        for row in r:
            if debut is None:
                if any(c.startswith("Start") for c in row) and any(c.startswith("Duration") for c in row):
                    debut = next(k for k, c in enumerate(row) if c.startswith("Start"))
                    duree = next(k for k, c in enumerate(row) if c.startswith("Duration"))
                    nom = next((k for k, c in enumerate(row) if c == "Name"), None)
                continue
            try:
                s, d = float(row[debut]), float(row[duree])
            except (ValueError, IndexError):
                continue
            if nom is not None and len(row) > nom and "memcpy" in row[nom].lower():
                continue
            iv.append((s, s + d))
            if len(iv) >= max_lignes:
                break
    return iv


def _union(iv: list, w0: float, w1: float) -> tuple[float, list]:
    """Temps occupé par au moins un intervalle dans [w0, w1], et les trous (bords de la fenêtre compris)."""
    iv = sorted((max(a, w0), min(b, w1)) for a, b in iv if b > w0 and a < w1)
    occupe, trous, fin = 0.0, [], w0
    for a, b in iv:
        if a > fin:
            trous.append(a - fin)
        if b > fin:
            occupe += b - max(a, fin)
            fin = b
    if w1 > fin:
        trous.append(w1 - fin)
    return occupe, trous


def nsys_trous(csv_traces, fenetre_s: float | None = None, max_lignes: int = 5_000_000) -> dict:
    """La part du temps où la carte exécute au moins un noyau, sur la **fenêtre de capture** et sur les **deux moteurs**
    (relecture de Sol, 17/11 : une seule instance tracée et l'intervalle premier–dernier noyau surestimaient
    l'occupation) : csv_traces, une ou plusieurs sorties de `nsys stats --report cuda_gpu_trace` (une par moteur, prises
    en même temps) ; la fenêtre est [premier noyau des traces, + fenetre_s] (la durée capturée ; sans elle, jusqu'à la fin
    maximale des noyaux), ses bords comptent comme des trous. Rend l'occupation de la carte (union des moteurs), celle de
    chaque moteur, et les trous de l'union (nombre, part > 10 µs, > 100 µs, p50/p99)."""
    if isinstance(csv_traces, str):
        csv_traces = [csv_traces]
    par = [_intervalles(c, max_lignes) for c in csv_traces]
    tous = [x for iv in par for x in iv]
    if not tous:
        return {"noyaux": 0, "traces": len(csv_traces)}
    w0 = min(a for a, _ in tous)
    w1 = w0 + fenetre_s * 1e9 if fenetre_s else max(b for _, b in tous)
    total = w1 - w0
    occupe, trous = _union(tous, w0, w1)
    t = sorted(trous)
    return {"noyaux": len(tous), "traces": len(csv_traces), "fenetre_s": round(total / 1e9, 3),
            "fenetre": "explicite : durée capturée depuis le premier noyau des traces" if fenetre_s else "premier noyau → fin maximale",
            "part_occupee": round(occupe / total, 4) if total else None,
            "part_occupee_par_moteur": [round(_union(iv, w0, w1)[0] / total, 4) if total else None for iv in par],
            "trous": len(t), "trous_sup_10us": sum(1 for x in t if x > 1e4), "trous_sup_100us": sum(1 for x in t if x > 1e5),
            "part_trous_sup_100us": round(sum(x for x in t if x > 1e5) / total, 4) if total else None,
            "trou_p50_us": round(_q(t, .5) / 1e3, 2) if t else None, "trou_p99_us": round(_q(t, .99) / 1e3, 2) if t else None}


def _balayage(par: list[list[tuple[float, float]]], w0: float, w1: float) -> dict:
    """Sur [w0, w1] : le temps où au moins un moteur calcule, exactement un (les moteurs alternent), au moins deux (ils
    se recouvrent : c'est ce que permet MPS), et chaque moteur seul."""
    ev = []
    for k, iv in enumerate(par):
        for a, b in iv:
            a, b = max(a, w0), min(b, w1)
            if b > a:
                ev.append((a, 1, k))
                ev.append((b, -1, k))
    ev.sort()
    actifs = [0] * len(par)
    t_prec, un, deux, occ = w0, 0.0, 0.0, 0.0
    occ_k = [0.0] * len(par)
    for t, d, k in ev:
        n = sum(1 for x in actifs if x > 0)
        dt = t - t_prec
        if n >= 1:
            occ += dt
        if n == 1:
            un += dt
        if n >= 2:
            deux += dt
        for j, x in enumerate(actifs):
            if x > 0:
                occ_k[j] += dt
        actifs[k] += d
        t_prec = t
    total = w1 - w0
    return {"part_occupee": round(occ / total, 4) if total else None, "part_un_seul_moteur": round(un / total, 4) if total else None,
            "part_recouvrement": round(deux / total, 4) if total else None,
            "part_occupee_par_moteur": [round(x / total, 4) if total else None for x in occ_k]}


def nsys_sqlite(chemins: list[str], attendues: int = 2) -> dict:
    """L'occupation de la carte d'après les exports SQLite de nsys (un par moteur, `nsys export --type sqlite`), sur les
    **vraies bornes de la capture** (ANALYSIS_DETAILS : début et fin de la collecte) et une **horloge commune** (le début de
    chaque session en heure UTC, TARGET_INFO_SESSION_START_TIME, ajouté aux instants relatifs) : la fenêtre est
    l'intersection des captures ; on y mesure la carte occupée (au moins un moteur), les moteurs qui **alternent**
    (exactement un) ou **se recouvrent** (deux à la fois). Sans ces tables : « horloge commune inconnue », rien n'est
    recoupé entre moteurs (relecture de Sol, 17/11)."""
    import sqlite3
    par, captures, notes = [], [], []
    bornes_ok = []
    for c in chemins:
        db = sqlite3.connect(c)
        try:
            ker = db.execute("SELECT start, end FROM CUPTI_ACTIVITY_KIND_KERNEL").fetchall()
        except sqlite3.Error:
            ker = []
        try:
            t0 = db.execute("SELECT utcEpochNs FROM TARGET_INFO_SESSION_START_TIME").fetchone()[0]
        except (sqlite3.Error, TypeError):
            t0 = None
        try:
            a, b = db.execute("SELECT startTime, stopTime FROM ANALYSIS_DETAILS").fetchone()
        except (sqlite3.Error, TypeError):
            a = b = None
        db.close()
        if t0 is None:
            notes.append(f"{os.path.basename(c)} : début de session inconnu (horloge commune impossible)")
        if a is None:
            notes.append(f"{os.path.basename(c)} : bornes de la capture inconnues")
        decal = t0 or 0
        bornes_ok.append(a is not None and b is not None and b > a)
        par.append([(decal + x, decal + y) for x, y in ker])
        captures.append((decal + a, decal + b) if a is not None else (min((x for x, _ in par[-1]), default=0), max((y for _, y in par[-1]), default=0)))
    # exploitable (relecture de Sol, P0-5) : toutes les traces attendues, des noyaux dans chacune, des bornes de capture
    # valides, une horloge commune et une intersection des captures positive ; sinon « profil inexploitable », dit
    raisons = []
    if len(chemins) < attendues:
        raisons.append(f"{len(chemins)} trace(s) sur {attendues}")
    raisons += [f"{os.path.basename(c)} : aucun noyau" for c, iv in zip(chemins, par) if not iv]
    raisons += [f"{os.path.basename(c)} : bornes de capture invalides" for c, ok in zip(chemins, bornes_ok) if not ok]
    if not any(par):
        return {"noyaux": 0, "traces": len(chemins), "notes": notes, "exploitable": False, "raisons": raisons or ["aucun noyau"]}
    commune = not notes
    w0, w1 = max(x for x, _ in captures), min(y for _, y in captures)
    if not commune:
        raisons.append("horloge commune inconnue")
    elif w1 <= w0:
        raisons.append("les captures ne se recouvrent pas dans le temps")
    if not commune or w1 <= w0:
        # sans horloge commune, chaque moteur sur sa propre capture ; pas de recouvrement mesurable
        out = {"noyaux": sum(len(x) for x in par), "traces": len(chemins), "horloge_commune": False, "notes": notes,
               "part_occupee_par_moteur": [_balayage([iv], cap[0], cap[1])["part_occupee"] for iv, cap in zip(par, captures)]}
        out["part_occupee"] = None
        out.update(exploitable=False, raisons=raisons)
        return out
    out = {"noyaux": sum(len(x) for x in par), "traces": len(chemins), "horloge_commune": True,
           "fenetre": "intersection des vraies bornes de capture, horloge UTC commune", "fenetre_s": round((w1 - w0) / 1e9, 3),
           "decalage_des_captures_ms": round((max(x for x, _ in captures) - min(x for x, _ in captures)) / 1e6, 3)}
    out.update(_balayage(par, w0, w1))
    out.update(exploitable=not raisons, raisons=raisons)
    # les trous de la carte (aucun moteur), sur la même fenêtre
    tous = [x for iv in par for x in iv]
    _, trous = _union(tous, w0, w1)
    t = sorted(trous)
    total = w1 - w0
    out.update({"trous": len(t), "trous_sup_100us": sum(1 for x in t if x > 1e5),
                "part_trous_sup_100us": round(sum(x for x in t if x > 1e5) / total, 4) if total else None,
                "trou_p50_us": round(_q(t, .5) / 1e3, 2) if t else None, "trou_p99_us": round(_q(t, .99) / 1e3, 2) if t else None})
    return out


def nsys_noyaux(csv_sum: str, n: int = 12) -> list:
    out = []
    try:
        rows = list(csv.reader(open(csv_sum, errors="replace")))
    except OSError:
        return out
    tete = next((k for k, r in enumerate(rows) if r and r[0].startswith("Time")), None)
    if tete is None:
        return out
    for r in rows[tete + 1: tete + 1 + n]:
        try:
            out.append({"part": float(r[0]) / 100, "total_ms": round(float(r[1]) / 1e6, 2), "instances": int(float(r[2])), "nom": r[-1][:140]})
        except (ValueError, IndexError):
            pass
    return out


_TABLE = re.compile(r"^\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*([A-Z_]+)\s*\|\s*(\d+)\s*\|")


def graphes_et_mfu(vllm_log: str) -> dict:
    """Les tableaux de --cudagraph-metrics (tokens non remplis, remplis, mode, nombre) et les lignes de
    --enable-mfu-metrics (« MFU: x TF/s/device y GB/s/device ») d'un journal de vLLM 0.32 ; le backend MoE choisi et sa liste."""
    out = {}
    try:
        t = open(vllm_log, errors="replace").read()
    except OSError:
        return out
    tok = pad = pas = sans = 0
    modes = {}
    for l in t.splitlines():
        m = _TABLE.search(l.split("] ", 1)[-1].strip() if "] |" in l else l.strip())
        if m:
            u, p, _, mode, c = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4), int(m.group(5))
            tok += u * c; pad += p * c; pas += c
            modes[mode] = modes.get(mode, 0) + c
            if mode == "NONE":
                sans += c
    if pas:
        out["graphes"] = {"pas": pas, "part_remplissage": round((pad - tok) / pad, 4) if pad else None,
                          "part_pas_sans_graphe": round(sans / pas, 4), "modes": modes}
    mfu = re.findall(r"MFU: ([\d.]+) TF/s/device ([\d.]+) GB/s/device", t)
    if mfu:
        tf = [float(a) for a, _ in mfu]; gb = [float(b) for _, b in mfu]
        out["mfu"] = {"releves": len(mfu), "tflops_moyen": round(sum(tf) / len(tf), 1), "go_s_moyen": round(sum(gb) / len(gb), 1)}
    m = re.search(r"Using (\w+) Fp8 MoE backend out of potential backends: \[([^\]]*)\]", t)
    if m:
        out["moe"] = {"choisi": m.group(1), "possibles": [x.strip(" '\"") for x in m.group(2).split(",") if x.strip()]}
    m = re.search(r"non-default args: (\{.*\})", t)
    if m:
        out["arguments_non_defaut"] = m.group(1)[:600]
    return out


# ------------------------------------------------------------------------------------------- mesures directes (analyse v9, § 8)
def _lignes(chemins) -> list[dict]:
    out = []
    for c in chemins:
        try:
            with open(c, errors="replace") as f:
                for l in f:
                    try:
                        out.append(json.loads(l))
                    except ValueError:
                        pass   # une ligne coupée par l'arrêt
        except OSError:
            pass
    return out


def _droite(xs: list[float], ys: list[float]):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    vx = sum((x - mx) ** 2 for x in xs)
    if vx <= 0:
        return None
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / vx
    return {"fixe_ms": round(my - b * mx, 3), "par_token_ms": round(b, 5), "pas": n}


def services_par_instance(seance: str, motif: str = "services-") -> dict[int, list[str]]:
    """Les dossiers de service de chaque instance (service → 1, service-2 → 2), tous bras confondus : la fenêtre du palier
    sépare les bras (servis à des heures différentes)."""
    out: dict[int, list[str]] = {}
    for b in sorted(os.listdir(seance)) if os.path.isdir(seance) else []:
        if not b.startswith(motif) or not os.path.isdir(os.path.join(seance, b)):
            continue
        for s in sorted(os.listdir(os.path.join(seance, b))):
            m = re.fullmatch(r"service(?:-(\d+))?", s)
            if m:
                out.setdefault(int(m.group(1) or 1), []).append(os.path.join(seance, b, s))
    return out


def iterations_fenetre(par_instance: dict[int, list[str]], t0: float | None, t1: float | None) -> dict:
    """La durée de chaque pas par instance (--enable-logging-iteration-details, crochets_vllm : iterations-<pid>.jsonl) sur
    la fenêtre : pas par seconde, durée, **période** (écart entre deux pas successifs de la même instance : la cadence réelle
    d'une requête), la droite durée = fixe + par token, et le recoupement des pas des deux instances en heure murale
    commune (alternance ou recouvrement : la mesure directe, sans nsys)."""
    inst, iv = {}, []
    for k in sorted(par_instance):
        L = [x for x in _lignes([os.path.join(d, f) for d in par_instance[k] for f in (sorted(os.listdir(d)) if os.path.isdir(d) else []) if f.startswith("iterations-")])
             if not x.get("factice") and (t0 is None or t0 <= x.get("t", 0) < (t1 or 1e18))]
        L.sort(key=lambda x: x["t"])
        if not L:
            inst[str(k)] = {"pas": 0}
            iv.append([])
            continue
        ms = [x["ms"] for x in L]
        tok = [x.get("ctx_tok", 0) + x.get("gen_tok", 0) for x in L]
        per = [(b["t"] - a["t"]) * 1000 for a, b in zip(L, L[1:])]
        duree = (t1 - t0) if (t0 is not None and t1) else (L[-1]["t"] - L[0]["t"]) or None
        inst[str(k)] = {"pas": len(L), "pas_par_s": round(len(L) / duree, 2) if duree else None,
                        "duree_ms_p50": _q(ms, .5), "duree_ms_p95": _q(ms, .95), "duree_ms_moyenne": round(sum(ms) / len(ms), 3),
                        "periode_ms_p50": _q(per, .5), "periode_ms_p95": _q(per, .95),
                        "tokens_par_pas_p50": _q(tok, .5), "requetes_en_decodage_moyen": round(sum(x.get("gen_req", 0) for x in L) / len(L), 2),
                        "part_du_temps_dans_un_pas": round(sum(ms) / 1000 / duree, 4) if duree else None,
                        "droite": _droite(tok, ms)}
        iv.append([(x["t"] - x["ms"] / 1000, x["t"]) for x in L])
    out = {"instances": inst, "nature": ("durée : vue par le cœur moteur (temps mur du pas, vLLM 0.32 core.py) ; horodatage : "
                                         "la réception par le frontal (≤ 1 ms après) ; période : écart entre deux pas d'une instance")}
    if sum(1 for x in iv if x) >= 2:
        w0 = t0 if t0 is not None else max(x[0][0] for x in iv if x)
        w1 = t1 if t1 is not None else min(x[-1][1] for x in iv if x)
        if w1 > w0:
            out["recoupement_des_pas"] = _balayage([x for x in iv if x], w0, w1)
    return out


_ID_ROUTEUR = re.compile(r"(r[0-9a-f]{9,})")


def traces_fenetre(par_instance: dict[int, list[str]], routeur: list[str], t0: float | None, t1: float | None) -> dict:
    """Le détail du premier token (analyse v9 § 8 point 6) : chaque requête du routeur (--traces : reçue, corps lu, relayée,
    premier octet) jointe à sa trace vLLM (crochets_vllm : arrivée après gabarit et découpage, file, planifiée, premier
    token ; horloge monotone convertie par l'écart mesuré dans le frontal) par le X-Request-Id que pose le routeur."""
    V = {}
    for k in sorted(par_instance):
        for x in _lignes([os.path.join(d, f) for d in par_instance[k] for f in (sorted(os.listdir(d)) if os.path.isdir(d) else []) if f.startswith("traces-")]):
            m = _ID_ROUTEUR.search(str(x.get("id", "")))
            if m:
                V[m.group(1)] = x
    R = [r for r in _lignes(routeur) if r.get("premier_octet") and (t0 is None or t0 <= r.get("recue", 0) < (t1 or 1e18))]
    postes = collections.defaultdict(list)
    joints = 0
    for r in R:
        v = V.get(r.get("id"))
        if not v:
            continue
        joints += 1
        mur = (lambda t, v=v: t + v["mono_vers_mur"])
        postes["routeur : réception → relais"].append(r["relayee"] - r["recue"])
        postes["vers vLLM, HTTP, gabarit, découpage"].append(v["arrivee"] - r["relayee"])
        postes["frontal → file du moteur"].append(mur(v["file"]) - v["arrivee"])
        postes["file du moteur"].append(v["planifiee"] - v["file"])
        postes["préremplissage (jusqu'au 1er token)"].append(v["premier"] - v["planifiee"])
        postes["1er token → 1er octet au routeur"].append(r["premier_octet"] - mur(v["premier"]))
        postes["premier octet vu par le routeur"].append(r["premier_octet"] - r["recue"])
    res = {n: {"moyenne_ms": round(1000 * sum(x) / len(x), 2), "p50_ms": round(1000 * _q(x, .5), 2), "p95_ms": round(1000 * _q(x, .95), 2)}
           for n, x in postes.items() if x}
    return {"requetes_routeur": len(R), "traces_vllm": len(V), "jointes": joints, "postes": res,
            "nature": "horloges : murale (routeur, arrivée vLLM) et monotone du moteur convertie ; même machine"}


def etat_carte(texte_q: str, demon_lance: bool = False) -> dict:
    """`nvidia-smi -q` avant tout (analyse v9 § 8 point 4) : le mode de calcul, le type de chaque processus (« C », ou
    « M+C » sous MPS) ; un MPS de l'hôte (processus M+C ou serveur MPS sans notre démon) change le sens du bras sans MPS."""
    modes = re.findall(r"Compute Mode\s*:\s*(.+)", texte_q)
    types = re.findall(r"^\s*Type\s*:\s*(\S+)", texte_q, re.M)
    noms = re.findall(r"Name\s*:\s*(\S*mps\S*)", texte_q, re.I)
    tubes = [t for t in re.findall(r"^(/\S*mps\S*)\s*$", texte_q, re.M)]   # « ls -d » : un répertoire de tubes MPS existe
    mps = any("M" in t for t in types) or bool(noms) or bool(tubes)
    return {"mode_de_calcul": sorted(set(m.strip() for m in modes)), "types_de_processus": types,
            "processus_mps": noms, "tubes_mps": tubes, "mps_hote": bool(mps and not demon_lance), "mps_vu": mps}


def seule_seance(seance: str) -> dict:
    """Une instance seule à la moitié du débit (même place mémoire par instance) contre les deux instances au débit plein
    (le palier profilé de D) : ce que coûte le partage de la carte, sur la période et la durée des pas."""
    U = os.path.join(seance, "seule")
    x = dernier_nomme(os.path.join(U, "grille.txt"), "seule-", prefixe=True)
    d = os.path.join(U, x) if x else None
    if not d or not os.path.exists(os.path.join(d, "journal.jsonl")):
        return {"etat": (_json(U, "etat.json") or {}).get("etat", "non joué")}
    B = bornes_palier(lire(os.path.join(d, "journal.jsonl")))
    seule = iterations_fenetre({1: [os.path.join(seance, "services-seule", "service")]}, B["f0_mur"], B["f1_mur"])
    out = {"etat": (_json(U, "etat.json") or {}).get("etat", "joue"), "palier": palier(d), "iterations": seule["instances"].get("1")}
    D = os.path.join(seance, "diagnostic")
    # la référence à deux instances : le témoin refait avec l'instrumentation retenue (après un allègement), sinon le palier
    # profilé au même débit (relecture de Sol)
    h = dernier_nomme(os.path.join(D, "grille.txt"), "retenu-", prefixe=True) or dernier_nomme(os.path.join(D, "grille.txt"), "haut-", prefixe=True)
    if h and os.path.exists(os.path.join(D, h, "journal.jsonl")):
        Bh = bornes_palier(lire(os.path.join(D, h, "journal.jsonl")))
        deux = iterations_fenetre(services_par_instance(seance), Bh["f0_mur"], Bh["f1_mur"])["instances"]
        out["deux_instances"] = deux
        p1 = (out["iterations"] or {}).get("periode_ms_p50")
        p2 = [v.get("periode_ms_p50") for v in deux.values() if v.get("periode_ms_p50")]
        d1 = (out["iterations"] or {}).get("duree_ms_p50")
        d2 = [v.get("duree_ms_p50") for v in deux.values() if v.get("duree_ms_p50")]
        if p1 and p2:
            out["cout_du_partage_periode"] = round(sum(p2) / len(p2) / p1 - 1, 4)
        if d1 and d2:
            out["cout_du_partage_duree"] = round(sum(d2) / len(d2) / d1 - 1, 4)
    out["note"] = "exploratoire : un palier ; à charge par instance égale (moitié du débit), pas à charge de carte égale"
    return out


# ------------------------------------------------------------------------------------------- où va le temps
APPROXIMATION = ("approximation : différences de moyennes prises sur des populations différentes (appels de la fenêtre côté "
                 "client, requêtes finies côté vLLM et routeur) ; ordre de grandeur, pas une attribution causale")


def decomposition(dossier: str, collecte: str | None = None, delai_outil_s: float = 0.3) -> dict:
    """Le temps d'un tour (moyenne sur la fenêtre), découpé : retard d'injection du générateur ; puis par appel :
    routeur (client − routeur), frontal d'API et flux (routeur − e2e de vLLM ; sans --mesures du routeur : client − vLLM,
    « hors moteur »), file du moteur, préremplissage, décodage ; et les outils (délai fixe entre deux appels d'un tour)."""
    L = lire(os.path.join(dossier, "journal.jsonl"))
    B = bornes_palier(L)
    f0, f1 = B["f0"], B["f1"]
    dans = (lambda t: t is not None and f0 is not None and f0 <= t < (f1 or 1e18))
    ap = [l for l in L if l.get("type") == "appel" and l.get("statut") == "ok" and dans(l.get("envoi"))]
    to = [l for l in L if l.get("type") == "tour" and l.get("resultat") == "ok" and dans(l.get("prevu"))]
    if not ap or not to:
        return {"note": "pas d'appels dans la fenêtre"}
    client = sum(l["fin"] - l["envoi"] for l in ap) / len(ap)
    par_tour = len(ap) / len(to) if to else None
    ma, mb = os.path.join(dossier, "metrics-fenetre-0-debut.prom"), os.path.join(dossier, "metrics-fenetre-0-fin.prom")
    v = {}
    if os.path.exists(ma) and os.path.exists(mb):
        from charge.marches_outils import temps_service
        ts = temps_service(ma, mb)
        v = {k: (ts.get(k) or {}).get("moyenne_s") for k in ("file", "preremplissage", "decodage", "e2e")}
    rt = routeur_fenetre(collecte, B["f0_mur"], B["f1_mur"]) if collecte else None
    retard = [l["retard_envoi"] for l in to if l.get("retard_envoi") is not None]
    lignes = []
    def ajouter(nom, par_appel=None, tour=None):
        lignes.append({"poste": nom, "par_appel_s": None if par_appel is None else round(par_appel, 4),
                       "par_tour_s": round(tour if tour is not None else (par_appel or 0) * (par_tour or 0), 4)})
    if v.get("e2e") is not None:
        if rt and rt.get("e2e_moyen_s") is not None:
            ajouter("routeur", client - rt["e2e_moyen_s"])
            ajouter("frontal d'API et flux", rt["e2e_moyen_s"] - v["e2e"])
        else:
            ajouter("hors moteur (routeur, frontal d'API, flux)", client - v["e2e"])
        for k, nom in (("file", "file du moteur"), ("preremplissage", "préremplissage"), ("decodage", "décodage")):
            if v.get(k) is not None:
                ajouter(nom, v[k])
        reste = v["e2e"] - sum(v.get(k) or 0 for k in ("file", "preremplissage", "decodage"))
        ajouter("reste dans vLLM (e2e − file − préremplissage − décodage)", reste)
    else:
        ajouter("appel entier (pas d'histogrammes de vLLM)", client)
    ajouter("outils (délai fixe entre deux appels)", None, delai_outil_s * max(0.0, (par_tour or 1) - 1))
    tour = sum(l["fin"] - l["envoi"] for l in to) / len(to)
    total = sum(l["par_tour_s"] for l in lignes)
    for l in lignes:
        l["part"] = round(l["par_tour_s"] / total, 4) if total else None
    # le retard d'injection précède l'envoi : il n'est pas dans le tour mesuré (envoi → fin), il est publié à part
    return {"tour_moyen_mesure_s": round(tour, 4), "tour_moyen_reconstitue_s": round(total, 4), "appels_par_tour": round(par_tour, 3),
            "appel_client_moyen_s": round(client, 4), "vllm": v, "routeur": rt, "postes": lignes,
            "avant_l_envoi_s": {"retard_d_injection_moyen": round(sum(retard) / len(retard), 4) if retard else None},
            "nature": APPROXIMATION}


# ------------------------------------------------------------------------------------------- le diagnostic
ATTENTE_NATIVE = ("synchronize", "item (", "tolist", "_wait", "wait (", "recv", "poll", "select", "sleep", "acquire", "cpu (")


def pyspy_fenetre(collecte: str, t0: float | None, t1: float | None) -> dict:
    """Les échantillons py-spy de chaque cible qui recoupent la fenêtre : la part active du fil le plus actif, et la part
    des échantillons dont le cadre propre est une attente native (synchronisation CUDA, lecture d'un tenseur, attente de
    socket ou de verrou : un fil occupé à 100 % peut tourner dans du natif, pas dans Python)."""
    f = os.path.join(collecte, "pyspy.jsonl")
    if not os.path.exists(f) or t0 is None or t1 is None:
        return {}
    out = {}
    for l in lire(f):
        if l.get("t1", 0) < t0 or l.get("t0", 1e18) > t1 or not l.get("resume"):
            continue
        rs = l["resume"]
        e = out.setdefault(l["cible"], {"echantillons": 0, "natif": 0, "fil_max": 0.0, "captures": 0, "feuille_native": 0, "avec_natif": False})
        e["captures"] += 1
        e["echantillons"] += rs.get("echantillons") or 0
        e["feuille_native"] += rs.get("feuille_native") or 0
        e["avec_natif"] = e["avec_natif"] or bool(l.get("natif"))
        e["natif"] += sum(x for c, x, _ in rs.get("propre") or [] if any(m in c for m in ATTENTE_NATIVE))
        e["fil_max"] = max([e["fil_max"]] + list((rs.get("fils") or {}).values()))
    for e in out.values():
        e["part_attente_native"] = round(e["natif"] / e["echantillons"], 3) if e["echantillons"] else None
        # avec --native : la part des échantillons dont le cadre propre est du code natif (pas un fichier .py)
        e["part_feuille_native"] = round(e["feuille_native"] / e["echantillons"], 3) if e["echantillons"] and e["avec_natif"] else None
    return out


def python_confirme(pyspy: dict, nom: str) -> bool | None:
    """True si py-spy montre le fil du moteur actif ≥ 90 % et moins de 30 % de ses échantillons en attente native ;
    False s'il montre surtout de l'attente native ; None sans échantillon."""
    e = (pyspy or {}).get(nom)
    if not e or not e.get("echantillons"):
        return None
    if e.get("part_feuille_native") is not None and e["part_feuille_native"] >= 0.5:
        return False   # py-spy --native : le fil passe surtout son temps dans du code natif
    return e["fil_max"] >= FIL_SATURE and (e.get("part_attente_native") or 0) < 0.30


def diagnostic_palier(dossier: str, collecte: str | None, seance: str | None = None) -> dict:
    L = lire(os.path.join(dossier, "journal.jsonl"))
    B = bornes_palier(L)
    d = {"dossier": os.path.basename(dossier), "palier": palier(dossier), "instrument": instrument(os.path.join(dossier, "journal.jsonl")),
         "decomposition": decomposition(dossier, collecte), "bornes": B}
    if seance:
        pi = services_par_instance(seance)
        it = iterations_fenetre(pi, B["f0_mur"], B["f1_mur"])
        if any(v.get("pas") for v in it["instances"].values()):
            d["iterations"] = it
        rt = [os.path.join(seance, b, "routeur-traces.jsonl") for b in sorted(os.listdir(seance)) if b.startswith("services-")]
        tr = traces_fenetre(pi, [x for x in rt if os.path.exists(x)], B["f0_mur"], B["f1_mur"])
        if tr["requetes_routeur"] or tr["traces_vllm"]:
            d["traces"] = tr
    if collecte:
        d["processus"] = processus_fenetre(collecte, B["f0_mur"], B["f1_mur"])
        d["carte"] = carte_fenetre(collecte, B["f0_mur"], B["f1_mur"])
        d["instances"] = instances_fenetre(collecte, B["f0_mur"], B["f1_mur"])
        d["pyspy"] = pyspy_fenetre(collecte, B["f0_mur"], B["f1_mur"])
    return d


PYTHON_CONFIRME = "Python du cœur moteur"
FIL_MOTEUR = "fil du cœur moteur occupé (Python non confirmé)"


def qui_limite(d: dict, nsys: dict | None = None) -> dict:
    """La règle (en tête du fichier), sur le diagnostic d'un palier (`diagnostic_palier`) et la capture nsys au même débit."""
    signaux, chiffres = [], {}
    if not d["instrument"]["ok"]:
        return {"limite": "instrument", "signaux": ["instrument : " + " ; ".join(d["instrument"]["raisons"])],
                "conclusion": "réparer l'instrument avant de conclure sur le modèle"}
    procs = (d.get("processus") or {}).get("processus") or {}
    occ = pleine = None
    if nsys and nsys.get("part_occupee") is not None:
        occ, src = nsys["part_occupee"], f"nsys (union des noyaux de {nsys.get('traces', 1)} moteur(s), fenêtre de {nsys.get('fenetre_s')} s)"
        pleine = occ >= CARTE_OCCUPEE
    elif (d.get("carte") or {}).get("smi"):
        occ, src = d["carte"]["smi"]["occupation_moyenne_pc"] / 100, "nvidia-smi à 100 ms (seuil 95 %)"
        pleine = occ * 100 >= SMI_OCCUPEE
    chiffres["carte_occupee"] = None if occ is None else round(occ, 3)
    sature = lambda role: [(n, p) for n, p in procs.items() if p["role"] == role and (p.get("part_fil_sature") or 0) >= PART_SECONDES]  # noqa: E731
    for n, p in procs.items():
        chiffres[n] = {"fil_max_p50": p.get("fil_max_p50"), "part_fil_sature": p.get("part_fil_sature"), "cpu_moyen": p.get("cpu_moyen")}
    moteurs = sature("moteur")
    limite = None
    if moteurs and not pleine:
        conf = [python_confirme(d.get("pyspy"), n) for n, _ in moteurs]
        # un fil à 100 % peut tourner dans du natif (attente de la carte, copie) : « Python » seulement si py-spy le montre
        limite = PYTHON_CONFIRME if any(c is True for c in conf) else FIL_MOTEUR
        signaux.append("cœur moteur : " + ", ".join(f"{n} fil à ≥ 90 % {100 * p['part_fil_sature']:.0f} % des secondes" for n, p in moteurs)
                       + (f" ; carte occupée {100 * occ:.0f} %" if occ is not None else " ; occupation de la carte inconnue")
                       + (" ; py-spy : Python confirmé" if limite == PYTHON_CONFIRME else
                          " ; py-spy : " + ("surtout de l'attente native" if any(c is False for c in conf) else "pas d'échantillon")
                          + " : diagnostic incertain"))
    if pleine:
        limite = limite or "carte"
        signaux.append(f"carte occupée {100 * occ:.0f} % du temps ({src})")
    for role, nom in (("api", "frontal d'API"), ("routeur", "routeur")):
        s = sature(role)
        if s:
            limite = limite or nom
            signaux.append(f"{nom} : " + ", ".join(f"{n} à ≥ 90 % {100 * p['part_fil_sature']:.0f} % des secondes" for n, p in s))
    if nsys and nsys.get("part_recouvrement") is not None and len(nsys.get("part_occupee_par_moteur") or []) >= 2:
        po = nsys["part_occupee_par_moteur"]
        if min(po) >= 0.2 and nsys["part_recouvrement"] < 0.05:
            signaux.append(f"constat : les moteurs ne se recouvrent pas sur la carte (ils alternent) : recouvrement "
                           f"{100 * nsys['part_recouvrement']:.1f} % du temps pour {100 * po[0]:.0f} % et {100 * po[1]:.0f} % "
                           f"d'occupation chacun ; hypothèse, non prouvée : l'absence de MPS (le bras MPS la teste)")
    cg = (d.get("processus") or {}).get("cgroup") or {}
    if cg.get("bridages"):
        signaux.append(f"quota CPU du conteneur : {cg['bridages']} bridages, {cg.get('bride_s')} s bridées (une affinité NUMA n'y change rien)")
    return {"limite": limite or "aucun processus saturé", "signaux": signaux or ["aucun fil à 90 % la moitié du temps, carte sous 90 %"],
            "chiffres": chiffres, "conclusion": {None: "ordonnancement, cache ou dérive : voir la file et les moitiés de fenêtre"}.get(limite, f"limite principale : {limite}")}


def choisir_candidats(diag: dict) -> list[dict]:
    """La règle (en tête du fichier) : deux candidats au plus, avec leur raison. `diag` : diagnostic.json."""
    if os.environ.get("CANDIDATS"):
        return [{"bras": b, "raison": "imposé par l'orchestrateur (CANDIDATS)"} for b in os.environ["CANDIDATS"].split(",")[:2]]
    h = diag.get("haut") or {}
    v = diag.get("verdict_haut") or {}
    if not h or not h.get("instrument", {}).get("ok"):
        return []
    lim = v.get("limite")
    g = diag.get("graphes") or {}
    acc = diag.get("mtp_par_position") or {}
    mtp = "mtp4" if (acc.get("2") or acc.get(2) or 0) >= 0.5 else "mtp2"
    moe = None
    m = diag.get("moe") or {}
    for b in m.get("possibles") or []:
        if b != m.get("choisi") and b in MOE_CLI:
            moe = "moe:" + MOE_CLI[b]
            break
    c = []
    def ajouter(b, r):
        if b and b not in [x["bras"] for x in c]:
            c.append({"bras": b, "raison": r})
    if lim == "frontal d'API":
        ajouter("api2", "frontal d'API accusé")
    if (diag.get("numa") or {}).get("hors_noeud"):
        ajouter("numa", "moteurs hors du nœud NUMA de la carte")
    if g and ((g.get("part_remplissage") or 0) >= PADDING_MAX or (g.get("part_pas_sans_graphe") or 0) >= SANS_GRAPHE_MAX):
        ajouter("graphes", f"graphes : remplissage {g.get('part_remplissage')}, pas sans graphe {g.get('part_pas_sans_graphe')}")
    if lim == "carte":
        ajouter(moe, f"carte accusée : backend MoE suivant ({m.get('choisi')} → {moe})")
        ajouter(mtp, "carte accusée : MTP réglé sur l'acceptation par position")
    elif lim in (PYTHON_CONFIRME, FIL_MOTEUR):
        ajouter(mtp, f"{lim} : plus de tokens par pas")
        ajouter("graphes", f"{lim} : moins de lancements hors graphe")
    else:
        ajouter("budget1024", f"{lim or 'rien'} : budget de préremplissage 1 024 contre 4 096")
        ajouter(mtp, "MTP réglé sur l'acceptation par position")
    return c[:2]


def args_bras(bras: str) -> dict:
    """Ce que change un bras : {"spec": k} (num_speculative_tokens), {"args": [...]} (en plus de vllm serve),
    {"numa": True}. « moe:<backend> » : --moe-backend."""
    if bras.startswith("moe:"):
        return {"args": ["--moe-backend", bras.split(":", 1)[1]]}
    if bras not in BRAS:
        raise ValueError(f"bras inconnu : {bras}")
    return BRAS[bras]


# ------------------------------------------------------------------------------------------- criblage
def criblage(temoin: dict, bras: dict) -> dict:
    """temoin : {"genou": G, "seuil": S, "premier_token_p99_au_genou": x, "etat_au_seuil": …} ;
    bras : {nom: {S: palier, G: palier}} (dictionnaires de `palier`)."""
    G, S, ref = temoin["genou"], temoin["seuil"], temoin.get("premier_token_p99_au_genou")
    out, signaux = {}, []
    for nom, p in bras.items():
        ps, pg = p.get(str(S)) or p.get(S), p.get(str(G)) or p.get(G)
        r = {"au_seuil": ps and ps.get("etat"), "au_genou": pg and pg.get("etat")}
        if not ps or ps.get("etat") != "valide":
            r["signal"], r["pourquoi"] = False, f"non validé au seuil {S}/min"
        elif not ps.get("instrument_ok", True):
            r["signal"], r["pourquoi"] = False, f"instrument à réparer au seuil : {'; '.join(ps.get('instrument_raisons') or [])}"
        elif not pg or pg.get("etat") != "valide":
            r["signal"], r["pourquoi"] = False, f"non validé au genou {G}/min"
        elif not pg.get("instrument_ok", True):
            r["signal"], r["pourquoi"] = False, f"instrument à réparer au genou : {'; '.join(pg.get('instrument_raisons') or [])}"
        elif pg.get("premier_token_p99_s") is None or ref is None:
            r["signal"], r["pourquoi"] = False, "premier token au genou non mesuré"
        elif pg["premier_token_p99_s"] > ref * (1 + TOLERANCE_TTFT):
            r["signal"], r["pourquoi"] = False, f"premier token p99 au genou {pg['premier_token_p99_s']} s > {ref} s + 10 %"
        else:
            r["signal"], r["pourquoi"] = True, f"validé à {S}/min, premier token p99 au genou {pg['premier_token_p99_s']} s (témoin {ref} s)"
            signaux.append((ps.get("tour_p95_s") or 1e9, nom))
        out[nom] = r
    gagnant = min(signaux)[1] if signaux else None
    return {"regle": f"signal : validé (toutes conditions) et instrument sain au seuil S = {S}/min (1,15 × {G}) et au genou, premier token p99 au genou ≤ témoin + 10 %",
            "temoin": temoin, "bras": out, "gagnant": gagnant,
            "seuil_deja_tenu_par_le_temoin": temoin.get("etat_au_seuil") == "valide"}


def suivant_criblage(joues: list[tuple[int, str]], genou: int, seuil: int) -> int | None:
    """Un candidat : le seuil S d'abord ; validé, le genou G (premier token) ; rejeté au seuil, il s'arrête. Un palier
    encore « instrument » compte comme rejeté (charge.mise_au_point rejoue une fois)."""
    e = dict(joues)
    if seuil not in e:
        return seuil
    if e[seuil] != "valide":
        return None
    return genou if genou not in e else None


# ------------------------------------------------------------------------------------------- comparaison par paires
def grille_comparaison(G: int, pas: float = 1.075, n_haut: int = 3) -> list[int]:
    """La grille préécrite de l'étape A : le genou du témoin, puis par pas de 7,5 % (G, 1,075 G, 1,156 G ≈ S, …)."""
    g = [int(G)]
    for _ in range(n_haut + 1):
        g.append(int(math.floor(g[-1] * pas + 0.5)))
    return g


def suivant_grille(grille: list[int], joues: list[tuple[int, str]]) -> int | None:
    """Escalier sur la grille : on part du troisième point (≈ S) ; validé : on monte jusqu'au premier rejet ; rejeté :
    on descend jusqu'au premier validé. Rend le prochain débit, ou None quand la capacité est encadrée."""
    e = dict(joues)
    k0 = min(2, len(grille) - 1)
    if grille[k0] not in e:
        return grille[k0]
    if e[grille[k0]] == "valide":
        for d in grille[k0 + 1:]:
            if d not in e:
                return d
            if e[d] != "valide":
                return None
        return None
    for d in reversed(grille[:k0]):
        if d not in e:
            return d
        if e[d] == "valide":
            return None
    return None


def capacite_grille(grille: list[int], joues: list[tuple[int, str]]) -> dict:
    e = dict(joues)
    v = [d for d in grille if e.get(d) == "valide"]
    r = [d for d in grille if d in e and e[d] != "valide" and (not v or d > max(v))]
    return {"accepte": max(v) if v else None, "rejete": min(r) if r else None,
            "forme": "au moins" if v and not r else "moins de" if not v else "encadrée"}


def ordre_paires(n: int = 6, graine: int = 7301117) -> list[str]:
    """L'ordre préécrit des paires : moitié « AB », moitié « BA », mélangées par une graine fixe (équilibré, randomisé)."""
    o = ["AB"] * (n // 2) + ["BA"] * (n - n // 2)
    random.Random(f"paires/{graine}").shuffle(o)
    return o


def paires(caps: list[tuple[int | None, int | None]], encadrements: list | None = None) -> dict:
    """caps : [(capacité A, capacité B)] par paire (dernier débit accepté de la grille). Logarithme du rapport B/A par
    paire, moyenne, intervalle apparié à 95 % (t de Student). encadrements : [(capacité_grille A, B)] ; si une
    capacité n'est que bornée par la grille (« au moins », « moins de »), la conclusion reste exploratoire."""
    x = [math.log(b / a) for a, b in caps if a and b]
    n = len(x)
    bornees = [k + 1 for k, (ea, eb) in enumerate(encadrements or []) if ea.get("forme") != "encadrée" or eb.get("forme") != "encadrée"]
    if n == 0:
        return {"paires_utilisables": 0, "conclusion": "aucune paire utilisable", "paires_bornees_par_la_grille": bornees}
    m = sum(x) / n
    if n < 2:
        return {"paires_utilisables": 1, "gain_estime": round(math.exp(m) - 1, 4), "conclusion": "exploratoire (une seule paire)"}
    sd = math.sqrt(sum((y - m) ** 2 for y in x) / (n - 1))
    h = T95.get(n - 1, 1.96) * sd / math.sqrt(n)
    bas, haut = math.exp(m - h) - 1, math.exp(m + h) - 1
    g = math.exp(m) - 1
    if n < 3:
        c = "exploratoire (moins de trois paires)"
    elif bas >= SEUIL_GAIN:
        c = "gain d'au moins 15 % établi"
    elif g >= SEUIL_GAIN and bas > 0:
        c = "gain positif crédible (estimation ≥ 15 %, borne basse > 0)"
    else:
        c = "pas de gain crédible"
    if bornees:
        c = f"exploratoire : capacités seulement bornées par la grille (paires {bornees}) ; estimation indicative"
    return {"paires_utilisables": n, "log_rapports": [round(y, 4) for y in x], "gain_estime": round(g, 4),
            "intervalle_95": [round(bas, 4), round(haut, 4)], "conclusion": c, "paires_bornees_par_la_grille": bornees}


# ------------------------------------------------------------------------------------------- tableaux
def tableau_temps(dec: dict) -> str:
    if not dec.get("postes"):
        return "  (pas de décomposition)"
    l = [f"  {'poste':<58} {'par appel':>10} {'par tour':>9} {'part':>6}"]
    for p in dec["postes"]:
        pa = "" if p["par_appel_s"] is None else f"{p['par_appel_s'] * 1000:.0f} ms"
        l.append(f"  {p['poste']:<58} {pa:>10} {p['par_tour_s'] * 1000:>6.0f} ms {100 * (p['part'] or 0):>5.1f} %")
    l.append(f"  tour moyen mesuré (envoi → fin) {dec['tour_moyen_mesure_s']} s, reconstitué {dec['tour_moyen_reconstitue_s']} s ; "
             f"{dec['appels_par_tour']} appels par tour ; avant l'envoi : retard d'injection moyen "
             f"{(dec.get('avant_l_envoi_s') or {}).get('retard_d_injection_moyen')} s")
    l.append("  (" + dec.get("nature", APPROXIMATION) + ")")
    return "\n".join(l)


def diagnostic(seance: str, collecte: str | None = None) -> dict:
    """Le diagnostic de l'étape D, sur les paliers de SEANCE/diagnostic/ (sans-profil-<G>, haut-<G>, bas-<b>, seuil-<S>)
    et les captures nsys (SEANCE/diagnostic/nsys-*/)."""
    D = os.path.join(seance, "diagnostic")
    collecte = collecte or os.path.join(seance, "collecte")
    out = {}
    noms = sorted(os.listdir(D)) if os.path.isdir(D) else []
    t = _json(seance, "temoin.json") or {}
    for prefixe, cle in (("sans-profil-", "sans_profil"), ("haut-", "haut"), ("bas-", "bas"), (f"seuil-{t.get('seuil')}", "seuil"),
                         ("retenu-", "retenu")):
        # le dernier essai (p-r1) du palier ; au seuil, celui du débit S (les autres « seuil-<débit> » sont la montée)
        x = dernier_nomme(os.path.join(D, "grille.txt"), prefixe, prefixe=(cle != "seuil"))
        d = os.path.join(D, x) if x and os.path.exists(os.path.join(D, x, "journal.jsonl")) else None
        if d:
            out[cle] = diagnostic_palier(d, collecte, seance)
    for n in noms:
        if n.startswith("nsys-") and os.path.exists(os.path.join(D, n, "trous.json")):
            out.setdefault("nsys", {})[n[5:]] = _json(D, n, "trous.json")
            # les noyaux les plus coûteux de chaque moteur (noyaux-<k>_cuda_gpu_kern_sum.csv)
            for k in (1, 2):
                x = nsys_noyaux(os.path.join(D, n, f"noyaux-{k}_cuda_gpu_kern_sum.csv"))
                if x:
                    out["nsys"][n[5:]][f"noyaux_principaux_moteur_{k}"] = x
            out["nsys"][n[5:]]["noyaux_principaux"] = out["nsys"][n[5:]].get("noyaux_principaux_moteur_1", [])
    if out.get("sans_profil") and out.get("haut"):
        out["cout_instrumentation"] = cout_instrumentation(out["sans_profil"]["palier"], out["haut"]["palier"])
    if out.get("sans_profil") and out.get("retenu"):
        # après un allègement, le témoin refait avec l'instrumentation retenue doit repasser sous le seuil
        out["cout_instrumentation_retenue"] = cout_instrumentation(out["sans_profil"]["palier"], out["retenu"]["palier"])
    for cle in ("haut", "bas"):
        if out.get(cle):
            deb = out[cle]["palier"].get("debit")
            ns = next((v for k, v in (out.get("nsys") or {}).items() if deb and k.endswith(str(int(deb)))), None)
            out["verdict_" + cle] = qui_limite(out[cle], ns)
    for f in ("services-diagnostic/service/vllm.log", "services-nsys/service/vllm.log", "services-temoin/service/vllm.log"):
        gm = graphes_et_mfu(os.path.join(seance, f))
        for k, v in gm.items():
            out.setdefault(k, v)
    # l'acceptation par position (MTP 3), sur la fenêtre du palier au genou, relevés de la collecte
    h = out.get("haut")
    if h:
        try:
            out["mtp_par_position"] = acceptation_par_position(os.path.join(D, h["dossier"]))
        except Exception:  # noqa: BLE001
            pass
    numa = _json(seance, "numa.json")
    if numa:
        out["numa"] = numa
    if _json(seance, "carte.json"):
        out["carte_avant"] = _json(seance, "carte.json")
    if os.path.isdir(os.path.join(seance, "seule")):
        out["seule"] = seule_seance(seance)
    out["candidats"] = choisir_candidats(out)
    return out


def acceptation_par_position(dossier: str) -> dict:
    a, b = os.path.join(dossier, "metrics-fenetre-0-debut.prom"), os.path.join(dossier, "metrics-fenetre-0-fin.prom")
    if not (os.path.exists(a) and os.path.exists(b)):
        return {}
    from charge.marches_outils import spec
    return spec(a, b).get("acceptation_par_position") or {}


def _liste_cpu(t: str) -> set[int]:
    out = set()
    for morceau in t.strip().split(","):
        if "-" in morceau:
            a, b = morceau.split("-")
            out |= set(range(int(a), int(b) + 1))
        elif morceau.strip():
            out.add(int(morceau))
    return out


def numa(bus_pci: str | None, pids: list[int]) -> dict:
    """Le nœud NUMA de la carte (/sys/bus/pci/devices/<bus>/numa_node), ses CPU, et l'affinité des processus donnés
    (cœurs moteurs) : `hors_noeud` si un moteur peut tourner hors du nœud de la carte alors que la machine en a plusieurs."""
    out = {"bus_pci": bus_pci}
    noeuds = sorted(int(n[4:]) for n in os.listdir("/sys/devices/system/node") if n.startswith("node") and n[4:].isdigit()) \
        if os.path.isdir("/sys/devices/system/node") else []
    out["noeuds"] = noeuds
    n = None
    if bus_pci:
        for b in (bus_pci.lower(), bus_pci.lower()[4:] if len(bus_pci) > 12 else bus_pci.lower()):
            f = f"/sys/bus/pci/devices/{b}/numa_node"
            if os.path.exists(f):
                n = int(open(f).read().strip())
                break
    out["noeud_carte"] = n
    cpus = None
    if n is not None and n >= 0 and os.path.exists(f"/sys/devices/system/node/node{n}/cpulist"):
        cpus = _liste_cpu(open(f"/sys/devices/system/node/node{n}/cpulist").read())
        out["cpu_du_noeud"] = open(f"/sys/devices/system/node/node{n}/cpulist").read().strip()
    aff = {}
    try:
        import psutil
        for p in pids:
            try:
                aff[str(p)] = sorted(psutil.Process(p).cpu_affinity())
            except (psutil.Error, AttributeError):
                pass
    except ImportError:
        pass
    out["affinites"] = {k: (f"{v[0]}-{v[-1]} ({len(v)})" if v else "") for k, v in aff.items()}
    out["hors_noeud"] = bool(cpus and len(noeuds) > 1 and any(set(v) - cpus for v in aff.values()))
    return out


def texte_diagnostic(d: dict) -> str:
    l = ["== diagnostic (étape D)"]
    for cle, titre in (("sans_profil", "au genou, sans profilage"), ("haut", "au genou, profilé"), ("bas", "sous le genou, profilé"), ("seuil", "au seuil S")):
        x = d.get(cle)
        if not x:
            continue
        p, i = x["palier"], x["instrument"]
        l.append(f"-- {titre} : {p['debit']}/min, {p['etat']} (tour p95 {p['tour_p95_s']} s, 1er token p99 {p['premier_token_p99_s']} s, "
                 f"par token {p['temps_par_token_s']} s ; raté : {', '.join(p['rates']) or 'rien'})")
        r = i["retard_injection_s"]
        l.append(f"   instrument : {'sain' if i['ok'] else 'À RÉPARER : ' + ' ; '.join(i['raisons'])} (retard d'injection p50/p95/p99 "
                 f"{r['p50']}/{r['p95']}/{r['p99']} s ; offert {i['debit_offert']}/min, écart {i['ecart_offert']}, hasard ±{i['ecart_type_poisson']})")
        if cle in ("haut", "bas"):
            l.append("   où va le temps :")
            l.append(tableau_temps(x["decomposition"]))
            v = d.get("verdict_" + cle) or {}
            l.append(f"   qui limite : {v.get('limite')} — {' ; '.join(v.get('signaux') or [])}")
            pr = (x.get("processus") or {}).get("processus") or {}
            for n, q in pr.items():
                l.append(f"     {n:<14} CPU {q['cpu_moyen']} % (p95 {q['cpu_p95']}), fil le plus chargé p50 {q['fil_max_p50']} s/s, "
                         f"≥ 90 % pendant {q['part_fil_sature']} des secondes, fils actifs {q['fils_actifs_moyen']}"
                         + (f" ; par fil : {q['fils_principaux']}" if q.get("fils_principaux") else ""))
            c = x.get("carte") or {}
            if c.get("smi"):
                l.append(f"     carte (nvidia-smi 100 ms) : occupation {c['smi']['occupation_moyenne_pc']} %, sous 50 % {c['smi']['part_sous_50_pc']}, "
                         f"{c['smi']['puissance_w_moyenne']} W")
            if c.get("dcgm"):
                l.append(f"     DCGM : {c['dcgm']}")
            for i_, q in (x.get("instances") or {}).items():
                l.append(f"     instance {i_} : en cours {q.get('en_cours_moyen')}, en attente {q.get('en_attente_moyen')}, file {q.get('file_moyen_s')} s, "
                         f"inter-token {q.get('inter_token_moyen_s')} s, MTP {q.get('mtp')}")
            cc = (x.get("processus") or {}).get("cout_collecte")
            if cc:
                l.append(f"     coût de la collecte : {cc}")
        it = x.get("iterations")
        if it:
            for i_, q in it["instances"].items():
                l.append(f"   pas de l'instance {i_} : {q.get('pas_par_s')} pas/s, durée p50 {q.get('duree_ms_p50')} ms, période p50 "
                         f"{q.get('periode_ms_p50')} ms (p95 {q.get('periode_ms_p95')}), {q.get('tokens_par_pas_p50')} tokens par pas, "
                         f"dans un pas {q.get('part_du_temps_dans_un_pas')} du temps ; droite {q.get('droite')}")
            rc = it.get("recoupement_des_pas")
            if rc:
                l.append(f"   les pas des deux instances : se recouvrent {rc['part_recouvrement']} du temps, un seul {rc['part_un_seul_moteur']}, "
                         f"aucun {round(1 - (rc['part_occupee'] or 0), 4)}")
        tr = x.get("traces")
        if tr:
            l.append(f"   premier token, requête par requête ({tr['jointes']} jointes sur {tr['requetes_routeur']} du routeur) :")
            for n, v in tr["postes"].items():
                l.append(f"     {n:<40} moyenne {v['moyenne_ms']} ms, p50 {v['p50_ms']}, p95 {v['p95_ms']}")
    for k, v in (d.get("nsys") or {}).items():
        l.append(f"-- nsys {k} : occupée {v.get('part_occupee')}, trous > 100 µs {v.get('part_trous_sup_100us')} du temps, "
                 f"trou p50/p99 {v.get('trou_p50_us')}/{v.get('trou_p99_us')} µs ; noyaux : "
                 + ", ".join(f"{n['nom'][:40]} {100 * n['part']:.0f} %" for n in (v.get("noyaux_principaux") or [])[:4]))
    if d.get("carte_avant"):
        c = d["carte_avant"]
        l.append(f"-- carte avant tout : mode de calcul {c.get('mode_de_calcul')}, processus {c.get('types_de_processus')}"
                 + (" ; MPS DE L'HÔTE : le bras « sans MPS » ne l'est pas" if c.get("mps_hote") else " ; pas de MPS de l'hôte"))
    if d.get("seule"):
        u = d["seule"]
        l.append(f"-- une instance seule : {u.get('etat')} ; période {(u.get('iterations') or {}).get('periode_ms_p50')} ms, durée "
                 f"{(u.get('iterations') or {}).get('duree_ms_p50')} ms ; coût du partage (période) {u.get('cout_du_partage_periode')}, "
                 f"(durée) {u.get('cout_du_partage_duree')}")
    for k in ("graphes", "mfu", "moe", "numa", "mtp_par_position", "cout_instrumentation"):
        if d.get(k):
            l.append(f"-- {k} : {json.dumps(d[k], ensure_ascii=False)[:400]}")
    l.append("-- candidats du criblage : " + (" ; ".join(f"{c['bras']} ({c['raison']})" for c in d.get("candidats") or []) or "aucun"))
    return "\n".join(l)


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    s = a.add_subparsers(dest="cmd", required=True)
    x = s.add_parser("instrument"); x.add_argument("palier"); x.add_argument("--debit", type=float)
    x = s.add_parser("palier"); x.add_argument("palier")
    x = s.add_parser("decomposition"); x.add_argument("palier"); x.add_argument("--collecte")
    x = s.add_parser("diagnostic"); x.add_argument("seance"); x.add_argument("--collecte"); x.add_argument("--sortie")
    x = s.add_parser("candidats"); x.add_argument("diagnostic")
    x = s.add_parser("args_bras"); x.add_argument("bras")
    x = s.add_parser("dernier"); x.add_argument("grille_txt"); x.add_argument("debit", type=int)
    x = s.add_parser("nsys_trous"); x.add_argument("csv", nargs="+"); x.add_argument("--fenetre-s", type=float); x.add_argument("--sortie")
    x = s.add_parser("nsys_sqlite"); x.add_argument("sqlite", nargs="+"); x.add_argument("--sortie"); x.add_argument("--attendues", type=int, default=2)
    x = s.add_parser("mps"); x.add_argument("seance")
    x = s.add_parser("seule"); x.add_argument("seance")
    x = s.add_parser("etat_carte"); x.add_argument("fichier"); x.add_argument("--demon", action="store_true")
    x = s.add_parser("iterations"); x.add_argument("dossiers", nargs="+"); x.add_argument("--t0", type=float); x.add_argument("--t1", type=float)
    x = s.add_parser("criblage"); x.add_argument("seance"); x.add_argument("--sortie")
    x = s.add_parser("grille"); x.add_argument("genou", type=int)
    x = s.add_parser("suivant_grille"); x.add_argument("genou", type=int); x.add_argument("grille_txt")
    x = s.add_parser("ordre_paires"); x.add_argument("n", type=int); x.add_argument("--graine", type=int, default=7301117)
    x = s.add_parser("paires"); x.add_argument("dossier")
    x = s.add_parser("numa"); x.add_argument("--bus", default=""); x.add_argument("pids", nargs="*", type=int)
    x = s.add_parser("temoin"); x.add_argument("seance"); x.add_argument("--sortie")
    x = s.add_parser("suivant_temoin"); x.add_argument("grille_txt")
    x = s.add_parser("suivant_criblage"); x.add_argument("grille_txt"); x.add_argument("--genou", type=int, required=True); x.add_argument("--seuil", type=int, required=True)
    o = a.parse_args()
    if o.cmd == "suivant_temoin":
        from charge.mise_au_point import lire_grille
        n = suivant_temoin(lire_grille(o.grille_txt))
        print("" if n is None else n)
        return None
    if o.cmd == "suivant_criblage":
        from charge.mise_au_point import lire_grille
        n = suivant_criblage(lire_grille(o.grille_txt), o.genou, o.seuil)
        print("" if n is None else n)
        return None
    if o.cmd == "numa":
        print(json.dumps(numa(o.bus or None, o.pids), ensure_ascii=False))
        return None
    if o.cmd == "temoin":
        t = temoin_depuis_paliers(o.seance)
        if o.sortie:
            json.dump(t, open(o.sortie, "w"), ensure_ascii=False)
        print(json.dumps(t, ensure_ascii=False))
        return None
    if o.cmd == "instrument":
        print(json.dumps(instrument(os.path.join(o.palier, "journal.jsonl"), o.debit), ensure_ascii=False))
    elif o.cmd == "palier":
        print(json.dumps(palier(o.palier), ensure_ascii=False))
    elif o.cmd == "decomposition":
        print(tableau_temps(decomposition(o.palier, o.collecte)))
    elif o.cmd == "diagnostic":
        d = diagnostic(o.seance, o.collecte)
        if o.sortie:
            json.dump(d, open(o.sortie, "w"), ensure_ascii=False, indent=1, default=str)
            open(o.sortie[:-5] + ".txt", "w").write(texte_diagnostic(d) + "\n")
        print(texte_diagnostic(d))
    elif o.cmd == "candidats":
        print(",".join(c["bras"] for c in choisir_candidats(json.load(open(o.diagnostic)))))
    elif o.cmd == "dernier":
        print(dernier_essai(o.grille_txt).get(o.debit, ""))
    elif o.cmd == "args_bras":
        print(json.dumps(args_bras(o.bras)))
    elif o.cmd == "nsys_sqlite":
        r = nsys_sqlite(o.sqlite, o.attendues)
        if o.sortie:
            json.dump(r, open(o.sortie, "w"))
        print(json.dumps(r))
    elif o.cmd == "mps":
        print(json.dumps(mps_seance(o.seance), ensure_ascii=False))
    elif o.cmd == "seule":
        print(json.dumps(seule_seance(o.seance), ensure_ascii=False))
    elif o.cmd == "etat_carte":
        print(json.dumps(etat_carte(open(o.fichier, errors="replace").read(), o.demon), ensure_ascii=False))
    elif o.cmd == "iterations":
        print(json.dumps(iterations_fenetre({k + 1: [d] for k, d in enumerate(o.dossiers)}, o.t0, o.t1), ensure_ascii=False))
    elif o.cmd == "nsys_trous":
        r = nsys_trous(o.csv, o.fenetre_s)
        if o.sortie:
            json.dump(r, open(o.sortie, "w"))
        print(json.dumps(r))
    elif o.cmd == "criblage":
        r = criblage_seance(o.seance)
        if o.sortie:
            json.dump(r, open(o.sortie, "w"), ensure_ascii=False, indent=1)
        print(json.dumps({k: r[k] for k in ("gagnant", "bras")}, ensure_ascii=False))
    elif o.cmd == "grille":
        print(",".join(map(str, grille_comparaison(o.genou))))
    elif o.cmd == "suivant_grille":
        from charge.mise_au_point import lire_grille
        n = suivant_grille(grille_comparaison(o.genou), lire_grille(o.grille_txt))
        print("" if n is None else n)
    elif o.cmd == "ordre_paires":
        print(" ".join(ordre_paires(o.n, o.graine)))
    elif o.cmd == "paires":
        print(json.dumps(paires_seance(o.dossier), ensure_ascii=False))
    return None


MONTEE_RAPPORTS = (378 / 328, 438 / 328, 500 / 328)   # la ligne droite du 17/11 : 378 → 438 → 500, puis +10 %
MONTEE_PAS = 1.10
MONTEE_TEMOIN_MAX = int(os.environ.get("CLOTURE_MONTEE_MAX", "6"))   # pas de +10 % au plus après 500 (à sec : moins)


def montee_temoin(g_ref: int = G_REF, n_en_plus: int = MONTEE_TEMOIN_MAX) -> list[int]:
    m = [int(math.floor(g_ref * r + 0.5)) for r in MONTEE_RAPPORTS]
    for _ in range(n_en_plus):
        m.append(int(math.floor(m[-1] * MONTEE_PAS + 0.5)))
    return m


def suivant_temoin(joues: list[tuple[int, str]], g_ref: int = G_REF, max_montee: int = MONTEE_TEMOIN_MAX) -> int | None:
    """La montée de l'étape D (et du bras MPS) : G_REF (328) ; s'il est rejeté, G_REF / 1,05 une fois et c'est tout ; s'il
    est validé, 378 → 438 → 500 puis +10 % tant que ça tient, jusqu'au premier échec (le plafond exploratoire)."""
    e = dict(joues)
    if g_ref not in e:
        return g_ref
    if e[g_ref] != "valide":
        bas = int(math.floor(g_ref / 1.05 + 0.5))
        return bas if bas not in e else None
    for x in montee_temoin(g_ref, max_montee):
        if x not in e:
            return x
        if e[x] != "valide":
            return None
    return None


def genou_temoin(joues: list[tuple[int, str]], g_ref: int = G_REF) -> int | None:
    e = dict(joues)
    if e.get(g_ref) != "valide":
        bas = int(math.floor(g_ref / 1.05 + 0.5))
        return bas if e.get(bas) == "valide" else None
    v = [d for d, x in joues if x == "valide" and d >= g_ref]
    r = [d for d, x in joues if x != "valide" and d > g_ref]
    return max(d for d in v if not r or d < min(r))


def temoin_depuis_paliers(seance: str) -> dict:
    """temoin.json : le genou G du témoin (grille de l'étape D), le seuil S = ⌈1,15 G⌉, le premier token p99 de
    référence au genou (le palier profilé au genou si G = G_REF : même instrumentation que les candidats ; sinon le
    palier de la montée à G), l'état du témoin au seuil."""
    from charge.mise_au_point import lire_grille
    D = os.path.join(seance, "diagnostic")
    joues = lire_grille(os.path.join(D, "temoin-grille.txt"))
    G = genou_temoin(joues)
    if G is None:
        return {"genou": None, "joues": joues}
    S = int(math.ceil(G * (1 + SEUIL_GAIN)))
    ref, source = None, None
    sous = dernier_essai(os.path.join(D, "temoin-grille.txt"))
    # la référence du premier token : le témoin joué avec l'instrumentation retenue (celle des candidats) : le palier
    # « retenu » refait après un allègement, sinon le palier profilé au genou, sinon le palier de la montée à G
    for nom in (f"retenu-{G}", f"haut-{G}"):
        x = dernier_nomme(os.path.join(D, "grille.txt"), nom)
        if x and os.path.exists(os.path.join(D, x, "rapport.json")):
            ref, source = palier(os.path.join(D, x)).get("premier_token_p99_s"), x
            break
    if ref is None and G in sous:
        ref, source = palier(os.path.join(D, sous[G])).get("premier_token_p99_s"), sous[G]
    return {"genou": G, "seuil": S, "premier_token_p99_au_genou": ref, "reference": source, "etat_au_seuil": dict(joues).get(S),
            "joues": joues}


def dernier_essai(grille_txt: str) -> dict:
    """{débit: sous-dossier du dernier essai} d'une grille (« débit sous-dossier état » par ligne, dans l'ordre joué) :
    un palier rejoué pour l'instrument (p345-r1) remplace le premier essai."""
    out = {}
    if os.path.exists(grille_txt):
        for l in open(grille_txt):
            x = l.split()
            if len(x) >= 3:
                out[int(float(x[0]))] = x[1]
    return out


def essais(grille_txt: str) -> list[str]:
    """Les sous-dossiers d'une grille dans l'ordre joué."""
    if not os.path.exists(grille_txt):
        return []
    return [l.split()[1] for l in open(grille_txt) if len(l.split()) >= 3]


def base_essai(sous: str) -> str:
    """« seuil-345-r1 » → « seuil-345 » : le nom du palier sans le numéro de son rejeu pour l'instrument."""
    return re.sub(r"-r\d+$", "", sous)


def dernier_nomme(grille_txt: str, nom: str, prefixe: bool = False) -> str | None:
    """Le dernier essai joué du palier `nom` (ou du premier palier dont le nom commence par `nom`, prefixe=True)."""
    c = [x for x in essais(grille_txt) if (base_essai(x).startswith(nom) if prefixe else base_essai(x) == nom)]
    return c[-1] if c else None


def bornes_montee(joues: list[tuple[int, str]], g_ref: int = G_REF) -> dict:
    """Le genou d'une montée et sa nature : « borné » si un débit plus haut a été REJETÉ (le genou est encadré), sinon
    « borne basse » (la montée s'est arrêtée faute de temps ou au bout de la liste : la capacité est au moins ce débit)."""
    g = genou_temoin(joues, g_ref)
    au_dessus = sorted(d for d, x in joues if x != "valide" and g is not None and d > g)
    return {"genou": g, "rejete_au_dessus": au_dessus[0] if au_dessus else None,
            "nature": "borné" if au_dessus else ("borne basse" if g else "aucun")}


def mps_seance(seance: str) -> dict:
    """Le bras MPS contre l'étape D (troisième relecture de Sol) : chaque montée avec ses bornes (un genou non encadré est
    une borne basse, jamais comparé comme un genou), la comparaison À DÉBIT IDENTIQUE (les débits joués des deux côtés),
    et le recouvrement des moteurs sur la PREMIÈRE capture nsys EXPLOITABLE de chaque côté, au même débit si possible."""
    from charge.mise_au_point import lire_grille
    D, M = os.path.join(seance, "diagnostic"), os.path.join(seance, "mps")
    jd, jm = lire_grille(os.path.join(D, "temoin-grille.txt")), lire_grille(os.path.join(M, "temoin-grille.txt"))
    bd, bm = bornes_montee(jd), bornes_montee(jm)

    def captures(dossier):
        out = {}
        for n in sorted(os.listdir(dossier)) if os.path.isdir(dossier) else []:
            if n.startswith("nsys-") and os.path.exists(os.path.join(dossier, n, "trous.json")):
                t = _json(dossier, n, "trous.json") or {}
                if t.get("exploitable"):
                    m = re.search(r"(\d+)$", n)
                    out[int(m.group(1)) if m else n] = {k: t.get(k) for k in ("part_occupee", "part_recouvrement", "part_un_seul_moteur",
                                                                               "part_occupee_par_moteur", "horloge_commune")} | {"capture": n}
        return out
    cd, cm = captures(D), captures(M)
    communs = sorted(set(cd) & set(cm), key=lambda x: (not isinstance(x, int), x))
    ns_d = cd[communs[0]] if communs else (next(iter(cd.values())) if cd else None)
    ns_m = cm[communs[0]] if communs else (next(iter(cm.values())) if cm else None)
    ed, em = dict(jd), dict(jm)
    e = {"sans_mps": {"joues": jd, **bd, "nsys": ns_d}, "mps": {"joues": jm, **bm, "nsys": ns_m},
         "a_debit_identique": [{"debit": x, "sans_mps": ed[x], "mps": em[x]} for x in sorted(set(ed) & set(em))],
         "nsys_au_meme_debit": bool(communs), "etat": (_json(M, "etat.json") or {}).get("etat")}
    if bd["genou"] and bm["genou"]:
        if bd["nature"] == "borné" and bm["nature"] == "borné":
            e["gain_au_genou"] = round(bm["genou"] / bd["genou"] - 1, 4)
        else:
            # une montée interrompue : seulement des bornes (au moins / au plus), pas de gain chiffré
            e["gain_au_genou"] = None
            e["bornes_du_gain"] = {"sans_mps": [bd["genou"], bd["rejete_au_dessus"]], "mps": [bm["genou"], bm["rejete_au_dessus"]]}
    e["note"] = "exploratoire : une montée de chaque côté, même règle ; ni intervalle ni confirmation"
    return e


def temoin_seance(seance: str) -> dict:
    """Le genou du témoin pour le criblage : G (G_REF, ou plus si la montée du témoin au seuil a passé), S, son premier
    token p99 au genou (le palier sans profilage)."""
    t = _json(seance, "temoin.json")
    if t:
        return t
    return {"genou": G_REF, "seuil": int(math.ceil(G_REF * (1 + SEUIL_GAIN)))}


def criblage_seance(seance: str) -> dict:
    t = temoin_seance(seance)
    C = os.path.join(seance, "criblage")
    bras = {}
    if os.path.isdir(C):
        for b in sorted(os.listdir(C)):
            d = os.path.join(C, b)
            if os.path.isdir(d):
                # le dernier essai de chaque débit (un rejeu pour l'instrument remplace le premier)
                bras[b] = {str(deb): palier(os.path.join(d, sous)) for deb, sous in dernier_essai(os.path.join(d, "grille.txt")).items()
                           if os.path.isdir(os.path.join(d, sous))}
    return criblage(t, bras)


def paires_seance(dossier: str) -> dict:
    """SEANCE/comparaison/paire-<k>-<A|B>/grille.txt : la capacité de chaque passage sur la grille préécrite."""
    from charge.mise_au_point import lire_grille
    t = _json(os.path.dirname(dossier), "temoin.json") or {"genou": G_REF}
    g = grille_comparaison(t["genou"])
    caps, enc = [], []
    k = 1
    while os.path.isdir(os.path.join(dossier, f"paire-{k}-A")) or os.path.isdir(os.path.join(dossier, f"paire-{k}-B")):
        ca = capacite_grille(g, lire_grille(os.path.join(dossier, f"paire-{k}-A", "grille.txt")))
        cb = capacite_grille(g, lire_grille(os.path.join(dossier, f"paire-{k}-B", "grille.txt")))
        caps.append((ca["accepte"], cb["accepte"]))
        enc.append((ca, cb))
        k += 1
    r = paires(caps, enc)
    r["grille"] = g
    r["capacites"] = caps
    r["encadrements"] = [{"A": [a["accepte"], a["rejete"], a["forme"]], "B": [b["accepte"], b["rejete"], b["forme"]]} for a, b in enc]
    return r


if __name__ == "__main__":
    main()
