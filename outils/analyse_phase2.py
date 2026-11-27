"""Pourquoi suffix ralentit LFM2 brut à 963 clients/min (phase 2 de la location 1 du 22/11), sans GPU, 0 $.

Lit l'archive d'une séance de l'atelier (`<seance>/atelier/essais/<essai>/`, `<seance>/atelier/services/<service>/`,
`<seance>/collecte/`) et rend, sur la FENÊTRE DE MESURE SEULE de chaque essai (bornes du journal du banc,
`charge.cloture.bornes_palier`) :

- les pas de chaque instance (`iterations-<pid>.jsonl`, posé par `charge/crochets_vllm.py`) : pas par seconde, période
  (écart entre deux pas), durée « ms » (le temps que le cœur moteur attend le résultat du pas : `capture_iteration_details`
  de vLLM 0.32, `v1/engine/core.py` l. 578-620, autour de `future.result()` et de `sample_tokens`), taille de lot, jetons
  programmés par requête en décodage, et les droites « période = fixe + a × requêtes en décodage + c × requêtes en
  préremplissage » (moindres carrés, en Python pur) ;
- les modes des graphes CUDA (tableaux « CUDAGraph Stats » de `vllm.log`, heure UTC, un tableau par 10 s) ;
- le processeur par fil (`collecte/processus.jsonl`, une ligne par seconde, s de CPU par seconde et par fil), le cgroupe
  (`collecte/cgroup.jsonl` : cœurs consommés, périodes bridées) ;
- la carte (`collecte/gpu-smi.csv`, 10 relevés par seconde, heure UTC) : utilisation, puissance, fréquence ;
- les files de chaque instance (`collecte/instances.jsonl` : en cours, en attente, cache KV, et les moyennes des
  histogrammes de vLLM sur la fenêtre : file, préremplissage, décodage, premier jeton, écart entre jetons) ;
- le routeur (`routeur-traces.jsonl` joint aux `traces-<pid>.jsonl` : `charge.cloture.traces_fenetre`) ;
- la spéculation sur la fenêtre (`charge.sft_lfm2.spec_fenetre`, relevés du routeur, somme des instances) ;
- les appels et les tours des clients de la fenêtre, choisis comme le verdict (`charge.analyse.analyser_palier` : les
  clients arrivés dans la fenêtre, tous leurs tours ; durée = fin − heure prévue) ;
- le temps de carte occupée par jeton émis (utilisation moyenne × durée / jetons émis, jetons des requêtes finies dans
  la fenêtre, `traces-<pid>.jsonl`) : un repère grossier, qui mêle préremplissage, décodage et recouvrement des instances
  sous MPS ; ce n'est pas un coût de vérification.

Usage :
  python3 outils/analyse_phase2.py <seance> --essai s2-lfm2-x3-brut-01-963 --essai s2-lfm2-x3-suffix4-01-963 \
      [--sortie fichier.json]
Le service de chaque essai est retrouvé par son étiquette (le nom de la configuration, préfixe du dossier de service).
Test : python3 -m unittest charge.tests.test_analyse_phase2
"""
from __future__ import annotations

import argparse
import bisect
import collections
import datetime
import glob
import json
import os
import re
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RACINE not in sys.path:
    sys.path.insert(0, RACINE)

# ------------------------------------------------------------------------------------------- outils de calcul


def quantile(xs, q):
    """Quantile par interpolation linéaire (la même règle que charge.cloture._q), None si vide."""
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    a = int(k)
    b = min(a + 1, len(xs) - 1)
    return xs[a] + (xs[b] - xs[a]) * (k - a)


def moyenne(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def mco(X, y):
    """Moindres carrés ordinaires (équations normales, pivot de Gauss) : les coefficients de y ≈ X·c. Sans numpy."""
    p = len(X[0])
    A = [[sum(r[i] * r[j] for r in X) for j in range(p)] + [sum(r[i] * v for r, v in zip(X, y))] for i in range(p)]
    for c in range(p):
        piv = max(range(c, p), key=lambda r: abs(A[r][c]))
        A[c], A[piv] = A[piv], A[c]
        if abs(A[c][c]) < 1e-12:
            raise ValueError("système singulier")
        for r in range(p):
            if r != c:
                f = A[r][c] / A[c][c]
                A[r] = [a - f * b for a, b in zip(A[r], A[c])]
    return [A[i][p] / A[i][i] for i in range(p)]


def r2(X, y, c):
    m = sum(y) / len(y)
    tot = sum((v - m) ** 2 for v in y)
    res = sum((v - sum(a * b for a, b in zip(r, c))) ** 2 for r, v in zip(X, y))
    return 1 - res / tot if tot > 0 else None


def _r(x, n=3):
    return None if x is None else round(x, n)


def lire_jsonl(chemin, filtre=None):
    """Les lignes JSON d'un fichier ; une ligne coupée (arrêt) est sautée. `filtre` : sous-chaîne exigée (lecture rapide)."""
    out = []
    with open(chemin, errors="replace") as f:
        for l in f:
            if filtre is not None and filtre not in l:
                continue
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
    return out


# ------------------------------------------------------------------------------------------- la fenêtre


def fenetre(journal: str) -> dict:
    """Les bornes de la fenêtre de mesure (temps du journal et heure murale), comme le verdict."""
    from charge import cloture as cl
    L = [d for d in lire_jsonl(journal) if d.get("type") in ("seance", "palier", "fin")]
    return cl.bornes_palier(L)


# ------------------------------------------------------------------------------------------- les pas


def pas(iterations: list[dict], t0: float, t1: float) -> dict:
    """Les pas d'une instance sur [t0, t1) (heure murale du frontal) et leurs droites."""
    L = sorted((x for x in iterations if not x.get("factice") and t0 <= x.get("t", 0) < t1), key=lambda x: x["t"])
    if len(L) < 10:
        return {"pas": len(L)}
    duree = t1 - t0
    per = [(b["t"] - a["t"]) * 1000 for a, b in zip(L, L[1:])]
    ms = [x["ms"] for x in L]
    gr = sum(x.get("gen_req", 0) for x in L)
    gt = sum(x.get("gen_tok", 0) for x in L)
    out = {
        "pas": len(L), "pas_par_s": _r(len(L) / duree, 2),
        "periode_ms": {"p50": _r(quantile(per, .5), 2), "p95": _r(quantile(per, .95), 2), "moyenne": _r(moyenne(per), 2)},
        "attente_ms": {"p50": _r(quantile(ms, .5), 2), "p95": _r(quantile(ms, .95), 2), "moyenne": _r(moyenne(ms), 2)},
        "part_du_temps_en_attente": _r(sum(ms) / 1000 / duree, 3),
        "requetes_en_decodage": {"moyenne": _r(gr / len(L), 2), "p95": quantile([x.get("gen_req", 0) for x in L], .95),
                                  "max": max(x.get("gen_req", 0) for x in L)},
        "requetes_en_prefill_par_pas": _r(moyenne(x.get("ctx_req", 0) for x in L), 2),
        "jetons_prefill_par_pas": _r(moyenne(x.get("ctx_tok", 0) for x in L), 1),
        "jetons_programmes_par_requete_en_decodage": _r(gt / gr, 3) if gr else None,
        "jetons_programmes_par_pas_p50": quantile([x.get("ctx_tok", 0) + x.get("gen_tok", 0) for x in L], .5),
        "part_pas_sans_prefill": _r(sum(1 for x in L if not x.get("ctx_tok")) / len(L), 3),
    }
    # période(i → i+1) = travail hors attente du pas i+1 + son attente : on l'attache au pas i+1
    X = [[1.0, b.get("gen_req", 0), b.get("ctx_req", 0)] for b in L[1:]]
    try:
        c = mco(X, per)
        out["droite_periode_ms"] = {"fixe": _r(c[0], 2), "par_requete_en_decodage": _r(c[1], 3),
                                    "par_requete_en_prefill": _r(c[2], 2), "r2": _r(r2(X, per, c), 3)}
        c2 = mco(X, [b["ms"] for b in L[1:]])
        out["droite_attente_ms"] = {"fixe": _r(c2[0], 2), "par_requete_en_decodage": _r(c2[1], 3),
                                    "par_requete_en_prefill": _r(c2[2], 2), "r2": _r(r2(X, [b["ms"] for b in L[1:]], c2), 3)}
        # la même période contre les JETONS de préremplissage (étalon grossier du coût de calcul d'un jeton)
        Xj = [[1.0, b.get("gen_req", 0), b.get("ctx_tok", 0) / 1000] for b in L[1:]]
        c3 = mco(Xj, per)
        out["droite_periode_jetons_ms"] = {"fixe": _r(c3[0], 2), "par_requete_en_decodage": _r(c3[1], 3),
                                           "par_1000_jetons_de_prefill": _r(c3[2], 2), "r2": _r(r2(Xj, per, c3), 3)}
    except ValueError:
        pass
    pur = [(b, p) for b, p in zip(L[1:], per) if not b.get("ctx_tok")]
    if len(pur) >= 20:
        Xp = [[1.0, b.get("gen_req", 0)] for b, _ in pur]
        try:
            c = mco(Xp, [p for _, p in pur])
            out["decodage_pur"] = {"pas": len(pur), "periode_p50_ms": _r(quantile([p for _, p in pur], .5), 2),
                                   "fixe_ms": _r(c[0], 2), "par_requete_ms": _r(c[1], 3)}
        except ValueError:
            pass
    return out


def pas_par_tranche(iterations: list[dict], t0: float, t1: float, tranche: float = 30.0) -> list[dict]:
    """La période p50 et le lot moyen par tranche de temps (pour voir une dérive au fil de l'essai)."""
    out = []
    t = t0
    while t < t1:
        L = sorted((x for x in iterations if not x.get("factice") and t <= x.get("t", 0) < t + tranche), key=lambda x: x["t"])
        if len(L) >= 3:
            per = [(b["t"] - a["t"]) * 1000 for a, b in zip(L, L[1:])]
            out.append({"debut": round(t - t0), "pas_par_s": _r(len(L) / tranche, 1), "periode_p50_ms": _r(quantile(per, .5), 1),
                        "requetes_en_decodage": _r(moyenne(x.get("gen_req", 0) for x in L), 1)})
        t += tranche
    return out


def recoupement(par_instance: dict, t0: float, t1: float) -> dict:
    """La part du temps où au moins un, et au moins deux moteurs attendent leur pas (intervalles [t − ms, t]).
    Approché : t est l'heure du frontal, prise après le transport des sorties (≤ quelques ms après la fin réelle)."""
    ev = []
    for L in par_instance.values():
        for x in L:
            if x.get("factice"):
                continue
            a, b = max(t0, x["t"] - x["ms"] / 1000), min(t1, x["t"])
            if a < b:   # tout intervalle qui croise la fenêtre, coupé aux deux bornes
                ev.append((a, 1))
                ev.append((b, -1))
    ev.sort()
    n, prec, un, deux = 0, t0, 0.0, 0.0
    for t, d in ev:
        if n >= 1:
            un += t - prec
        if n >= 2:
            deux += t - prec
        n += d
        prec = t
    return {"au_moins_un": _r(un / (t1 - t0), 3), "au_moins_deux": _r(deux / (t1 - t0), 3)}


# ------------------------------------------------------------------------------------------- les graphes CUDA

_LIGNE_GRAPHE = re.compile(r"INFO (\d\d)-(\d\d) (\d\d):(\d\d):(\d\d) \[cuda_graph\.py:\d+\] \|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(FULL|PIECEWISE|NONE)\s*\|\s*(\d+)\s*\|")


def graphes(vllm_log: str, t0: float, t1: float, annee: int) -> dict:
    """Les pas par mode de graphe CUDA dans [t0, t1) : somme des tableaux « CUDAGraph Stats » (heure UTC du journal).
    Un tableau couvre les 10 s qui précèdent son heure (intervalle du journal de vLLM, supposé, non contrôlé) : on garde
    ceux dont l'heure tombe dans (t0 + 10, t1]."""
    modes = collections.Counter()
    jetons = collections.defaultdict(int)
    with open(vllm_log, errors="replace", newline="\n") as f:
        for l in f:
            if "cuda_graph.py" not in l or "|" not in l:
                continue
            m = _LIGNE_GRAPHE.search(l)
            if not m:
                continue
            mo, j, h, mi, s = (int(x) for x in m.groups()[:5])
            t = datetime.datetime(annee, mo, j, h, mi, s, tzinfo=datetime.timezone.utc).timestamp()
            if t0 + 10 < t <= t1:
                n = int(m.group(10))
                modes[m.group(9)] += n
                jetons[m.group(9)] += n * int(m.group(6))
    tot = sum(modes.values())
    return {"pas": tot, "par_mode": dict(modes), "parts": {k: _r(v / tot, 3) for k, v in modes.items()} if tot else {},
            "jetons_moyens": {k: _r(jetons[k] / v, 1) for k, v in modes.items() if v}}


# ------------------------------------------------------------------------------------------- le processeur


def cpu_fils(processus: list[dict], t0: float, t1: float, etiquette: str | None = None) -> dict:
    """Par processus : CPU moyen (% d'un cœur) et, par fil, les s de CPU par seconde (le fil principal marqué « principal »)."""
    L = [p for p in processus if t0 <= p.get("t", 0) < t1 and (etiquette is None or p.get("etiquette") == etiquette)]
    if not L:
        return {"releves": 0}
    cpu = collections.defaultdict(list)
    fil = collections.defaultdict(float)
    forcees = collections.defaultdict(float)
    mach = []
    for p in L:
        mach.append((p.get("machine") or {}).get("cpu_pc"))
        for q in p.get("procs", []):
            cpu[q["nom"]].append(q.get("cpu") or 0.0)
            forcees[q["nom"]] += q.get("ctx_forcees") or 0
            for n, v in q.get("par_fil", []):
                nom, _, tid = n.rpartition(":")
                fil[(q["nom"], nom + (" (principal)" if tid == str(q.get("pid")) else ""))] += v
    fils = collections.defaultdict(dict)
    for (p, n), v in fil.items():
        if v / len(L) >= 0.01:
            fils[p][n] = _r(v / len(L), 3)
    coeurs = next(((p.get("machine") or {}).get("coeurs") for p in L if (p.get("machine") or {}).get("coeurs")), None)
    return {"releves": len(L), "machine_cpu_pc": _r(moyenne(x for x in mach if x is not None), 1), "coeurs_machine": coeurs,
            "nature": "s de CPU par fil, divisées par le nombre de relevés (≈ 1 par seconde) ; compte peut-être l'attente active du pilote CUDA",
            "processus": {n: {"cpu_pc": _r(moyenne(v), 1), "changements_forces_par_s": _r(forcees[n] / len(L), 1),
                              "fils_s_par_s": dict(fils.get(n, {}))} for n, v in cpu.items()}}


def cgroupe(lignes: list[dict], t0: float, t1: float) -> dict:
    L = [c for c in lignes if t0 <= c.get("t", 0) < t1]
    if len(L) < 2:
        return {}
    a, b = L[0], L[-1]
    dt = b["t"] - a["t"]
    return {"coeurs_consommes": _r((b["usage_usec"] - a["usage_usec"]) / 1e6 / dt, 2), "quota_coeurs": b.get("quota_coeurs"),
            "periodes": b["nr_periods"] - a["nr_periods"], "periodes_bridees": b["nr_throttled"] - a["nr_throttled"],
            "bride_s": _r((b["throttled_usec"] - a["throttled_usec"]) / 1e6, 3)}


# ------------------------------------------------------------------------------------------- la carte


def lire_smi(chemin: str) -> list[tuple]:
    """(t, utilisation %, utilisation mémoire %, puissance W, fréquence SM MHz, plafond de puissance W ou None).
    Heure lue comme UTC : nvidia-smi écrit l'heure de la machine louée, réglée en UTC (les journaux de vLLM aussi)."""
    out = []
    with open(chemin, errors="replace") as f:
        for l in f:
            if l.startswith("#"):
                continue
            c = [x.strip() for x in l.split(",")]
            try:
                t = datetime.datetime.strptime(c[0], "%Y/%m/%d %H:%M:%S.%f").replace(tzinfo=datetime.timezone.utc).timestamp()
                lim = float(c[8]) if len(c) > 8 else None
                out.append((t, float(c[1]), float(c[2]), float(c[3]), float(c[4]), lim))
            except (ValueError, IndexError):
                pass
    return out


def carte(smi: list[tuple], t0: float, t1: float) -> dict:
    L = [r for r in smi if t0 <= r[0] < t1]
    if not L:
        return {"releves": 0}
    return {"releves": len(L), "utilisation_pc": _r(moyenne(r[1] for r in L), 1),
            "part_releves_a_99_pc_ou_plus": _r(sum(1 for r in L if r[1] >= 99) / len(L), 3),
            "utilisation_memoire_pc": _r(moyenne(r[2] for r in L), 1), "puissance_w": _r(moyenne(r[3] for r in L), 1),
            "frequence_sm_mhz": _r(moyenne(r[4] for r in L), 0),
            "plafond_puissance_w": next((r[5] for r in L if len(r) > 5 and r[5] is not None), None)}


# ------------------------------------------------------------------------------------------- les files


def files(instances: list[dict], t0: float, t1: float) -> dict:
    """Par instance : en cours, en attente, cache KV (moyenne, max), et la moyenne de chaque histogramme sur la fenêtre."""
    out = {}
    for i in sorted({x.get("i") for x in instances}):
        L = sorted((x for x in instances if x.get("i") == i and t0 <= x.get("t", 0) < t1), key=lambda x: x["t"])
        if len(L) < 2:
            continue
        g = lambda k: [(x.get("g") or {}).get(k) or 0.0 for x in L]  # noqa: E731
        d = {"en_cours": {"moyenne": _r(moyenne(g("en_cours")), 1), "max": max(g("en_cours"))},
             "en_attente": {"moyenne": _r(moyenne(g("en_attente")), 2), "max": max(g("en_attente"))},
             "kv": _r(moyenne(g("kv")), 3), "preemptions": g("preemptions")[-1] - g("preemptions")[0]}
        a, b = L[0].get("h") or {}, L[-1].get("h") or {}
        for h in ("file", "preremplissage", "decodage", "premier_token", "inter_token", "lot_iteration"):
            if h in a and h in b and b[h][1] > a[h][1]:
                d[h + "_moyenne"] = _r((b[h][0] - a[h][0]) / (b[h][1] - a[h][1]), 4)
        out[str(i)] = d
    return out


# ------------------------------------------------------------------------------------------- appels et tours


def appels_et_tours(journal: str) -> dict:
    """Les clients de la fenêtre (comme charge.analyse.analyser_palier) : premier jeton, temps par jeton, tours, et ce qui
    fait les tours lents (≥ p95 : somme des premiers jetons, somme des décodages, nombre d'appels, jetons émis)."""
    from charge import analyse as an
    from charge import stats as st
    L = lire_jsonl(journal)
    ens = {l["numero"] for l in L if l.get("type") == "prevue" and l.get("fenetre") == 0}
    conv_num = {l["conv"]: l["numero"] for l in L if l.get("type") in ("tour", "conversation") and l.get("conv")}
    tours = [t for t in L if t.get("type") == "tour" and t.get("numero") in ens]
    appels = [a for a in L if a.get("type") == "appel" and conv_num.get(a.get("conv")) in ens]
    # la règle du verdict : un appel annulé sans premier jeton au-delà de 2 s compte comme dépassement (infini)
    ttft = [x for x in (an.ttft_appel(a, an.SEUILS["premier_token_s"]) for a in appels) if x is not None]
    tpot = [(a["fin"] - a["premier"]) / (a["generes"] - 1) for a in appels
            if a.get("statut") == "ok" and a.get("premier") is not None and (a.get("generes") or 0) > 1]
    par_tour = collections.defaultdict(list)
    for a in appels:
        par_tour[(a["conv"], a["tour"])].append(a)
    D = []
    for t in tours:
        d = an.duree_tour(t)
        if d is None:
            continue
        A = par_tour.get((t["conv"], t["tour"]), [])
        D.append((d, sum((a["premier"] - a["prevu"]) for a in A if a.get("premier") is not None),
                  sum((a["fin"] - a["premier"]) for a in A if a.get("premier") is not None and a.get("fin") is not None),
                  len(A), sum(a.get("generes") or 0 for a in A)))
    D.sort(key=lambda x: x[0])
    p95 = st.quantile([x[0] for x in D], .95)
    lents = [x for x in D if x[0] >= p95] if p95 is not None else []
    resume = lambda E: {"tours": len(E), "duree_moyenne_s": _r(moyenne(x[0] for x in E if x[0] != float("inf")), 3),  # noqa: E731
                        "premiers_jetons_s": _r(moyenne(x[1] for x in E), 3), "decodage_s": _r(moyenne(x[2] for x in E), 3),
                        "appels": _r(moyenne(x[3] for x in E), 2), "jetons_emis": _r(moyenne(x[4] for x in E), 1)}
    return {"clients": len(ens), "appels": len(appels), "tours": len(D),
            "quantiles": "au rang (charge.stats.quantile), comme le verdict",
            "tour_p50_s": _r(st.quantile([x[0] for x in D], .5), 3), "tour_p95_s": _r(p95, 3),
            "premier_jeton_s": {"p50": _r(st.quantile(ttft, .5), 3), "p95": _r(st.quantile(ttft, .95), 3), "p99": _r(st.quantile(ttft, .99), 3),
                                "au_dela_de_2_s": sum(1 for x in ttft if x > an.SEUILS["premier_token_s"])},
            "ms_par_jeton": {"p50": _r(1000 * quantile(tpot, .5), 1) if tpot else None, "p95": _r(1000 * quantile(tpot, .95), 1) if tpot else None},
            "jetons_par_appel": _r(moyenne(a.get("generes") or 0 for a in appels), 1),
            "jetons_de_prompt_par_appel": _r(moyenne(a["tokens_entree"] for a in appels if a.get("tokens_entree") is not None), 0),
            "tous_les_tours": resume(D), "tours_lents_p95": resume(lents)}


def premiers_jetons_par_tranche(journal: str, tranche: float = 30.0) -> list[dict]:
    """Tous les appels (fenêtre ou non), par tranche d'heure prévue : premier jeton p99 et appels au-delà de 2 s."""
    L = lire_jsonl(journal, '"appel"')
    t = collections.defaultdict(list)
    for a in L:
        if a.get("type") == "appel" and a.get("premier") is not None:
            t[int(a["prevu"] // tranche) * int(tranche)].append(a["premier"] - a["prevu"])
    return [{"debut": k, "appels": len(v), "p99_s": _r(quantile(v, .99), 2), "au_dela_de_2_s": sum(1 for x in v if x > 2)}
            for k, v in sorted(t.items())]


# ------------------------------------------------------------------------------------------- jetons émis


def jetons_emis(traces: list[dict], t0: float, t1: float) -> dict:
    """Les requêtes finies dans [t0, t1) (heure murale de fin) et leurs jetons générés."""
    L = [x for x in traces if t0 <= x.get("fin_mur", 0) < t1]
    return {"requetes": len(L), "jetons": sum(x.get("generes") or 0 for x in L),
            "jetons_par_s": _r(sum(x.get("generes") or 0 for x in L) / (t1 - t0), 1)}


# ------------------------------------------------------------------------------------------- l'essai entier


def service_de(seance: str, config: str, debut: float | None = None) -> str:
    """Le dossier de service d'une configuration (atelier/services/<config>-AAAAMMJJ-HHMMSS, heure UTC de la machine) :
    le dernier lancé avant le début de l'essai (`debut`, heure murale) ; sans `debut`, le dernier."""
    c = []
    for d in glob.glob(os.path.join(seance, "atelier", "services", config + "-2*")):
        m = re.search(r"-(\d{8}-\d{6})$", d)
        if m:
            t = datetime.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").replace(tzinfo=datetime.timezone.utc).timestamp()
            if debut is None or t <= debut:
                c.append((t, d))
    if not c:
        raise FileNotFoundError(f"aucun service {config} lancé avant l'essai dans {seance}")
    return max(c)[1]


def analyser(seance: str, essai: str) -> dict:
    from charge import cloture as cl
    from charge import sft_lfm2
    de = os.path.join(seance, "atelier", "essais", essai)
    e = json.load(open(os.path.join(de, "essai.json")))
    config = e["config"]
    b = fenetre(os.path.join(de, "journal.jsonl"))
    ds = service_de(seance, config, b["debut_mur"])
    t0, t1 = b["f0_mur"], b["f1_mur"]
    annee = datetime.datetime.fromtimestamp(t0, datetime.timezone.utc).year
    insts = sorted(int(m.group(1)) for m in (re.fullmatch(r"service-(\d+)", x) for x in os.listdir(ds)) if m)
    it, tr = {}, {}
    for i in insts:
        d = os.path.join(ds, f"service-{i}")
        it[i] = [x for f in sorted(glob.glob(os.path.join(d, "iterations-*.jsonl"))) for x in lire_jsonl(f)]
        tr[i] = [x for f in sorted(glob.glob(os.path.join(d, "traces-*.jsonl"))) for x in lire_jsonl(f)]
    col = os.path.join(seance, "collecte")
    proc = lire_jsonl(os.path.join(col, "processus.jsonl"))
    smi = lire_smi(os.path.join(col, "gpu-smi.csv"))
    out = {"essai": essai, "config": config, "service": os.path.relpath(ds, seance), "verdict": e.get("etat"),
           "graine": e.get("graine"), "mtp_tout_l_essai": e.get("mtp"),
           "fenetre": {"f0_mur": t0, "f1_mur": t1, "duree_s": _r(t1 - t0, 1)},
           "pas": {str(i): pas(it[i], t0, t1) for i in insts},
           "pas_par_tranche_de_30_s_tout_l_essai": {str(i): pas_par_tranche(it[i], b["debut_mur"], b["fin_mur"]) for i in insts},
           "recoupement_des_attentes": recoupement(it, t0, t1),
           "graphes": {str(i): graphes(os.path.join(ds, f"service-{i}", "vllm.log"), t0, t1, annee) for i in insts},
           "processeur": cpu_fils(proc, t0, t1, etiquette=config),
           "cgroupe": cgroupe(lire_jsonl(os.path.join(col, "cgroup.jsonl")), t0, t1),
           "carte": carte(smi, t0, t1),
           "files": files(lire_jsonl(os.path.join(col, "instances.jsonl")), t0, t1),
           "routeur": cl.traces_fenetre({i: [os.path.join(ds, f"service-{i}")] for i in insts},
                                        [os.path.join(ds, "routeur-traces.jsonl")], t0, t1),
           "speculation_fenetre": sft_lfm2.spec_fenetre(de, k=int(_reglage(ds, "SUFFIX_K") or 4)),
           "jetons_emis": {str(i): jetons_emis(tr[i], t0, t1) for i in insts},
           "appels_et_tours": appels_et_tours(os.path.join(de, "journal.jsonl")),
           "premiers_jetons_par_tranche_de_30_s": premiers_jetons_par_tranche(os.path.join(de, "journal.jsonl"))}
    tot = sum(v["jetons"] for v in out["jetons_emis"].values())
    u = out["carte"].get("utilisation_pc")
    if tot and u is not None:
        out["carte_occupee_ms_par_jeton_emis"] = _r(u / 100 * (t1 - t0) * 1000 / tot, 4)
        out["jetons_emis_par_s_total"] = _r(tot / (t1 - t0), 1)
    out["avertissements_vllm"] = _avertissements(os.path.join(ds, f"service-{insts[0]}", "vllm.log"))
    return out


def _reglage(ds: str, cle: str):
    try:
        for l in open(os.path.join(ds, "config.env")):
            if l.startswith(cle + "="):
                return l.split("=", 1)[1].strip()
    except OSError:
        pass
    return None


def _avertissements(vllm_log: str) -> list[str]:
    """Les avertissements de démarrage qui changent le service (ordonnancement asynchrone, jetons programmés, JIT)."""
    out = []
    try:
        for n, l in enumerate(open(vllm_log, errors="replace", newline="\n"), 1):
            if any(m in l for m in ("Async scheduling", "max_num_scheduled_tokens", "jit_monitor.py:140", "Available KV cache memory",
                                    "GPU KV cache size")):
                out.append(f"l. {n} : " + re.sub(r"^.*?(WARNING|INFO)", r"\1", l.strip())[:220])
    except OSError:
        pass
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("seance", help="dossier de la séance (celui qui contient atelier/ et collecte/)")
    ap.add_argument("--essai", action="append", required=True)
    ap.add_argument("--sortie", help="fichier JSON des résultats")
    a = ap.parse_args(argv)
    res = {e: analyser(a.seance, e) for e in a.essai}
    txt = json.dumps(res, ensure_ascii=False, indent=1)
    if a.sortie:
        with open(a.sortie, "w") as f:
            f.write(txt + "\n")
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
