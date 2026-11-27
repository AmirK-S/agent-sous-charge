"""« Où va le temps » sur les journaux déjà collectés (étape 1 du plan du 17/11, 0 $). Lecture seule.

Pour chaque séance (dossier m2-finale d'une machine) et chaque palier :
  - la droite « durée d'un pas = fixe + variable × tokens » tirée des /metrics de début et de fin de fenêtre ;
  - les histogrammes complets de vLLM sur la fenêtre (différences de compteurs), avec leurs quantiles ;
  - le premier token et le tour vus du client (journal.jsonl), décomposés ;
  - le coût des robots par phase (champ cout_usd des lignes type == "robot", jamais le compteur partagé) ;
  - les sondes CPU, carte et moteur moyennées sur la fenêtre ;
  - les lignes périodiques de vllm.log de chaque instance (débit, lot, file, cache, MTP) sur la fenêtre ;
  - le rythme des appels isolés de la phase au calme (aucun autre appel en vol).

  python3 outils/analyse_v9.py A=~/.cache/.../campagne26-h100-20261117-0903-a/m2-finale \\
      B=~/.cache/.../campagne26-h100-20261117-0903-b/m2-finale V8=~/.cache/.../campagne-h100-20261116-1350-b2/m2-finale \\
      --sortie mesures/analyse-v9-17-11.json

Bibliothèque standard seulement. Les journaux restent dans ~/.cache ; seul le résumé est écrit.
"""
from __future__ import annotations

import argparse
import bisect
import datetime as dt
import json
import math
import os
import re
import statistics as st
import sys
from collections import defaultdict

def lire(chemin: str) -> str:
    with open(chemin) as f:
        return f.read()


# ---------------------------------------------------------------------------------------------- Prometheus
_LIGNE = re.compile(r'^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{[^}]*\})?\s+(\S+)')
_ETIQ = re.compile(r'(\w+)="([^"]*)"')


def lire_prom(texte: str) -> dict:
    """{(nom, étiquettes triées sans model_name ni engine): valeur}. Les commentaires sont ignorés."""
    d = {}
    for ligne in texte.splitlines():
        if not ligne or ligne[0] == "#":
            continue
        m = _LIGNE.match(ligne)
        if not m:
            continue
        nom, etiq, val = m.groups()
        lab = tuple(sorted((k, v) for k, v in _ETIQ.findall(etiq or "") if k not in ("model_name", "engine")))
        try:
            d[(nom, lab)] = d.get((nom, lab), 0.0) + float(val)
        except ValueError:
            pass
    return d


def histo(p: dict, nom: str) -> dict:
    """Histogramme cumulatif : bornes croissantes (+Inf à la fin), cumuls, somme, compte."""
    seaux = sorted(((float("inf") if dict(lab)["le"] == "+Inf" else float(dict(lab)["le"]), v)
                    for (n, lab), v in p.items() if n == nom + "_bucket"), key=lambda x: x[0])
    return {"bornes": [b for b, _ in seaux], "cumuls": [v for _, v in seaux],
            "somme": p.get((nom + "_sum", ()), 0.0), "compte": p.get((nom + "_count", ()), 0.0)}


def delta_histo(h0: dict, h1: dict) -> dict:
    assert h0["bornes"] == h1["bornes"], "bornes différentes entre deux relevés"
    cum = [b - a for a, b in zip(h0["cumuls"], h1["cumuls"])]
    return {"bornes": h1["bornes"], "cumuls": cum, "par_seau": [c - (cum[i - 1] if i else 0) for i, c in enumerate(cum)],
            "somme": h1["somme"] - h0["somme"], "compte": h1["compte"] - h0["compte"]}


def quantile_histo(h: dict, q: float) -> float | None:
    """Quantile par interpolation linéaire dans le seau (convention de Prometheus, borne basse 0)."""
    n = h["compte"]
    if n <= 0:
        return None
    rang = q * n
    bas = 0.0
    prec = 0.0
    for b, c in zip(h["bornes"], h["cumuls"]):
        if c >= rang:
            if math.isinf(b):
                return bas
            if c == prec:
                return b
            return bas + (b - bas) * (rang - prec) / (c - prec)
        bas, prec = b, c
    return bas


def moyenne_histo(h: dict) -> float | None:
    return h["somme"] / h["compte"] if h["compte"] > 0 else None


def compteur(p0: dict, p1: dict, nom: str, **etiq) -> float:
    lab = tuple(sorted(etiq.items()))
    return p1.get((nom, lab), 0.0) - p0.get((nom, lab), 0.0)


# ---------------------------------------------------------------------------------------------- droite
def droite(xs: list[float], ys: list[float]) -> dict:
    """Moindres carrés y = a + b x ; R², résidus, erreur type de a et b."""
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx if sxx else float("nan")
    a = my - b * mx
    res = [y - (a + b * x) for x, y in zip(xs, ys)]
    sst = sum((y - my) ** 2 for y in ys)
    sse = sum(r * r for r in res)
    r2 = 1 - sse / sst if sst else float("nan")
    if n > 2 and sxx:
        s2 = sse / (n - 2)
        eb = math.sqrt(s2 / sxx)
        ea = math.sqrt(s2 * (1 / n + mx * mx / sxx))
    else:
        ea = eb = float("nan")
    return {"fixe": a, "variable": b, "r2": r2, "residus": res, "erreur_fixe": ea, "erreur_variable": eb, "n": n}


# ---------------------------------------------------------------------------------------------- outils
def quantile(v: list[float], q: float) -> float | None:
    if not v:
        return None
    s = sorted(v)
    i = q * (len(s) - 1)
    lo = int(math.floor(i))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def resume(v: list[float]) -> dict:
    if not v:
        return {"n": 0}
    return {"n": len(v), "moyenne": sum(v) / len(v), "p50": quantile(v, 0.5), "p90": quantile(v, 0.9),
            "p95": quantile(v, 0.95), "p99": quantile(v, 0.99), "max": max(v)}


def union(intervalles: list[tuple[float, float]]) -> float:
    tot, fin = 0.0, -float("inf")
    for a, b in sorted(intervalles):
        if b <= fin:
            continue
        tot += b - max(a, fin)
        fin = b
    return tot


# ---------------------------------------------------------------------------------------------- journal
def lire_journal(chemin: str) -> dict:
    """Une passe sur journal.jsonl : en-tête, événements de palier, et les lignes utiles par type."""
    out = defaultdict(list)
    with open(chemin) as f:
        for ligne in f:
            d = json.loads(ligne)
            t = d.get("type")
            if t == "seance":
                out["seance"] = d
            elif t in ("palier", "appel", "tour", "outil", "robot", "conversation", "gc", "fin", "incident"):
                out[t].append(d)
            elif t == "sonde":
                out["sonde_" + d.get("src", "?")].append(d)
    return out


def bornes_palier(j: dict) -> dict:
    ev = {p["evenement"]: p["t"] for p in j["palier"]}
    fin = j["fin"][0]["t"] if j["fin"] else None
    return {"chauffe": ev.get("chauffe"), "f0": ev.get("fenetre"), "f1": ev.get("fin_fenetre"),
            "fin_vidage": ev.get("fin_vidage"), "fin": fin}


def couts_robots(robots: list[dict], b: dict) -> dict:
    """Coût des robots par phase : chauffe, fenêtre, après la fenêtre (vidage). Phase = heure de fin de l'appel."""
    ph = {"chauffe": [0.0, 0], "fenetre": [0.0, 0], "apres_fenetre": [0.0, 0]}
    sans_cout = 0
    for r in robots:
        c = r.get("cout_usd")
        if c is None:
            sans_cout += 1
            c = 0.0
        t = r.get("fin", r.get("debut", 0.0))
        k = "chauffe" if t < b["f0"] else ("fenetre" if t < b["f1"] else "apres_fenetre")
        ph[k][0] += c
        ph[k][1] += 1
    tot = sum(v[0] for v in ph.values())
    return {"total_usd": tot, "appels": len(robots), "sans_cout": sans_cout,
            **{k: {"usd": v[0], "appels": v[1]} for k, v in ph.items()},
            "part_hors_fenetre": (tot - ph["fenetre"][0]) / tot if tot else None,
            "duree_s": {"chauffe": b["f0"] - b["chauffe"], "fenetre": b["f1"] - b["f0"],
                        "apres_fenetre": (b["fin"] or b["fin_vidage"]) - b["f1"]}}


def appels_fenetre(j: dict, b: dict) -> list[dict]:
    return [a for a in j["appel"] if b["f0"] <= a["envoi"] < b["f1"] and a.get("statut") == "ok"
            and a.get("premier") is not None]


def decomposer_tours(j: dict, b: dict) -> dict:
    """Tour (prevu → fin) = retard d'envoi + Σ appels (premier token + génération) + outils (union) + reste."""
    ap = defaultdict(list)
    for a in j["appel"]:
        ap[(a["conv"], a["tour"])].append(a)
    ou = defaultdict(list)
    for o in j["outil"]:
        ou[(o["conv"], o["tour"])].append((o["debut"], o["fin"]))
    lignes = []
    for t in j["tour"]:
        if not (b["f0"] <= t["prevu"] < b["f1"]) or t.get("resultat") != "ok":
            continue
        aa = [a for a in ap[(t["conv"], t["tour"])] if a.get("premier") is not None]
        if not aa:
            continue
        ttft = sum(a["premier"] - a["envoi"] for a in aa)
        gen = sum(a["fin"] - a["premier"] for a in aa)
        outils = union(ou[(t["conv"], t["tour"])])
        retard = t.get("retard_envoi") or 0.0
        lignes.append({"duree": t["duree"], "appels": len(aa), "premier_token": ttft, "generation": gen,
                       "outils": outils, "retard_envoi": retard, "reste": t["duree"] - ttft - gen - outils - retard})
    if not lignes:
        return {"n": 0}
    p95 = quantile([x["duree"] for x in lignes], 0.95)
    lents = [x for x in lignes if x["duree"] >= p95]

    def moy(xs, k):
        return sum(x[k] for x in xs) / len(xs)
    cles = ("duree", "appels", "premier_token", "generation", "outils", "retard_envoi", "reste")
    par_appels = defaultdict(list)
    for x in lignes:
        par_appels[min(x["appels"], 5)].append(x["duree"])
    return {"n": len(lignes), "p95": p95, "moyen": {k: moy(lignes, k) for k in cles},
            "au_dela_p95": {"n": len(lents), **{k: moy(lents, k) for k in cles}},
            "duree_selon_appels": {str(k): resume(v) | {"part": len(v) / len(lignes)} for k, v in sorted(par_appels.items())}}


def moyenne_sondes(lignes: list[dict], b: dict, champs: tuple) -> dict:
    sel = [s for s in lignes if b["f0"] <= s["t"] < b["f1"]]
    out = {"n": len(sel)}
    for c in champs:
        v = [s[c] for s in sel if isinstance(s.get(c), (int, float))]
        if v:
            out[c] = {"moyenne": sum(v) / len(v), "p95": quantile(v, 0.95), "max": max(v),
                      "zeros": sum(1 for x in v if x == 0)}
    return out


# ---------------------------------------------------------------------------------------------- vllm.log
_HEURE = re.compile(r"(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)")
_STATS = re.compile(r"Avg prompt throughput: ([\d.]+) tokens/s, Avg generation throughput: ([\d.]+) tokens/s, "
                    r"Running: (\d+) reqs, Waiting: (\d+) reqs, GPU KV cache usage: ([\d.]+)%, "
                    r"Prefix cache hit rate: ([\d.]+)%")
_SPEC = re.compile(r"Mean acceptance length: ([\d.]+), Accepted throughput: ([\d.]+) tokens/s, "
                   r"Drafted throughput: ([\d.]+) tokens/s")


def _epoch(m, annee: int) -> float:
    mo, j, h, mi, s = (int(x) for x in m.groups())
    return dt.datetime(annee, mo, j, h, mi, s, tzinfo=dt.timezone.utc).timestamp()


def lire_vllm_log(chemin: str, annee: int) -> dict:
    """Lignes périodiques (toutes les 10 s) et faits du démarrage : tailles de graphes, avertissements datés."""
    stats, spec, avert = [], [], defaultdict(list)
    demarrage = {}
    oom = 0
    with open(chemin, errors="replace") as f:
        for ligne in f:
            if "Avg prompt throughput" in ligne:
                m, s = _HEURE.search(ligne), _STATS.search(ligne)
                if m and s:
                    stats.append((_epoch(m, annee), *(float(x) for x in s.groups())))
            elif "SpecDecoding metrics" in ligne:
                m, s = _HEURE.search(ligne), _SPEC.search(ligne)
                if m and s:
                    spec.append((_epoch(m, annee), *(float(x) for x in s.groups())))
            elif "memory allocation failed with OOM" in ligne:
                oom += 1
            elif "Initializing a V1 LLM engine" in ligne:
                for cle in ("cudagraph_capture_sizes", "max_cudagraph_capture_size", "cudagraph_mode"):
                    m = re.search(rf"'{cle}': (\[[^\]]*\]|<[^>]*>|[^,]+)", ligne)
                    if m:
                        demarrage[cle] = m.group(1)
                m = re.search(r"enforce_eager=(\w+)", ligne)
                if m:
                    demarrage["enforce_eager"] = m.group(1)
            elif "Capturing" in ligne and "CUDA graphs" in ligne:
                for nom, n in re.findall(r"Capturing ([\w ]*CUDA graphs \(\w+\)):\s+\d+%\|[^|]*\| \d+/(\d+)", ligne):
                    demarrage.setdefault("graphes", {})[nom.strip()] = int(n)
            elif "Graph capturing finished" in ligne:
                demarrage["capture"] = ligne.split("] ", 1)[-1].strip()
            elif ("WARNING" in ligne or "ERROR" in ligne) and _HEURE.search(ligne):
                m = _HEURE.search(ligne)
                texte = re.sub(r"^.*?\] ", "", ligne.strip())[:160]
                avert[texte].append(_epoch(m, annee))
    return {"stats": stats, "spec": spec, "oom_au_chargement": oom, "demarrage": demarrage,
            "avertissements": {k: {"n": len(v), "premier": min(v), "dernier": max(v)} for k, v in avert.items()}}


def vllm_fenetre(log: dict, t0: float, t1: float) -> dict:
    """Moyennes d'une instance sur [t0, t1) (heures murales). Période d'un pas vue d'une requête :
    T ≈ longueur acceptée × requêtes en cours / débit de génération."""
    s = [x for x in log["stats"] if t0 <= x[0] < t1]
    p = [x for x in log["spec"] if t0 <= x[0] < t1]
    if not s:
        return {"n": 0}
    m = lambda i: sum(x[i] for x in s) / len(s)  # noqa: E731
    out = {"n": len(s), "prefill_tok_s": m(1), "gen_tok_s": m(2), "en_cours": m(3), "en_attente": m(4),
           "cache_carte_pct": m(5), "prefixe_pct": m(6)}
    if p:
        acc = sum(x[2] for x in p) / len(p)
        dra = sum(x[3] for x in p) / len(p)
        out["longueur_acceptee"] = sum(x[1] for x in p) / len(p)
        out["brouillons_s"] = dra / 3.0          # 3 tokens proposés par brouillon (num_speculative_tokens = 3)
        L = 1 + acc / (dra / 3.0) if dra else None
        out["tokens_par_pas_requete"] = L
        if L and out["gen_tok_s"]:
            out["periode_pas_ms"] = 1000 * L * out["en_cours"] / out["gen_tok_s"]
            out["pas_requete_s"] = dra / 3.0     # (requête, pas) par seconde
    return out


# ---------------------------------------------------------------------------------------------- calme
def appels_isoles(appels: list[dict], L: float) -> dict:
    """Rythme d'un pas vu d'un appel (durée de génération × L / tokens générés), selon le nombre d'autres appels en vol
    pendant sa génération (toutes instances confondues : le journal ne dit pas quelle instance a servi l'appel).
    « isoles » : aucun autre appel en vol, donc une seule requête sur toute la carte."""
    ap = [a for a in appels if a.get("premier") is not None and a.get("fin") is not None]
    ap.sort(key=lambda a: a["envoi"])
    debuts = [a["envoi"] for a in ap]
    par = defaultdict(list)
    for i, a in enumerate(ap):
        if a.get("generes", 0) < 16:
            continue
        j = bisect.bisect_left(debuts, a["fin"])
        autres = sum(1 for k, b in enumerate(ap[:j]) if k != i and b["fin"] > a["premier"])
        par[min(autres, 8)].append(1000 * (a["fin"] - a["premier"]) / ((a["generes"] - 1) / L))
    return {"L": L, **resume(par.get(0, [])),
            "selon_autres": {("8+" if k == 8 else str(k)): resume(v) for k, v in sorted(par.items())}}


# ---------------------------------------------------------------------------------------------- palier
HISTOS = ("time_to_first_token_seconds", "request_queue_time_seconds", "request_prefill_time_seconds",
          "request_decode_time_seconds", "request_inference_time_seconds", "e2e_request_latency_seconds",
          "inter_token_latency_seconds", "request_time_per_output_token_seconds", "iteration_tokens_total",
          "request_prompt_tokens", "request_generation_tokens", "request_prefill_kv_computed_tokens")


def analyser_palier(dossier: str, logs: list[dict], n_instances: int) -> dict:
    j = lire_journal(os.path.join(dossier, "journal.jsonl"))
    b = bornes_palier(j)
    t0_mur = j["seance"]["debut_mur"]
    out = {"bornes": b, "debut_mur": t0_mur}
    p0 = lire_prom(lire(os.path.join(dossier, "metrics-fenetre-0-debut.prom")))
    p1 = lire_prom(lire(os.path.join(dossier, "metrics-fenetre-0-fin.prom")))
    duree = b["f1"] - b["f0"]
    hs = {h: delta_histo(histo(p0, "vllm:" + h), histo(p1, "vllm:" + h)) for h in HISTOS}
    out["histogrammes"] = {h: {"moyenne": moyenne_histo(v), "p50": quantile_histo(v, .5), "p90": quantile_histo(v, .9),
                               "p99": quantile_histo(v, .99), "compte": v["compte"],
                               "bornes": ["+Inf" if math.isinf(x) else x for x in v["bornes"]],
                               "par_seau": v["par_seau"]} for h, v in hs.items()}
    it = hs["iteration_tokens_total"]
    pas = it["compte"]
    acc = compteur(p0, p1, "vllm:spec_decode_num_accepted_tokens_total")
    dra = compteur(p0, p1, "vllm:spec_decode_num_drafts_total")
    au_dela = sum(c for bo, c in zip(it["bornes"], it["par_seau"]) if bo > 512)
    out["pas"] = {"pas": pas, "pas_s": pas / duree, "tokens_par_pas": it["somme"] / pas,
                  "duree_pas_cumulee_ms": 1000 * duree / pas,
                  "periode_par_instance_ms": 1000 * duree * n_instances / pas,
                  "itl_moyen_ms": 1000 * (moyenne_histo(hs["inter_token_latency_seconds"]) or 0),
                  "tokens_par_pas_requete": 1 + acc / dra if dra else None,
                  "part_pas_au_dela_512": au_dela / pas if pas else None,
                  "requetes": hs["e2e_request_latency_seconds"]["compte"],
                  "prefill_calcule": compteur(p0, p1, "vllm:prompt_tokens_by_source_total", source="local_compute"),
                  "cache_carte": compteur(p0, p1, "vllm:prompt_tokens_by_source_total", source="local_cache_hit"),
                  "cache_hote": compteur(p0, p1, "vllm:prompt_tokens_by_source_total", source="external_kv_transfer"),
                  "attente_raisons_fin": {r: p1.get(("vllm:num_requests_waiting_by_reason", (("reason", r),)))
                                          for r in ("capacity", "deferred")}}
    # Client : premier token et durée des appels de la fenêtre.
    af = appels_fenetre(j, b)
    out["client"] = {"premier_token_s": resume([a["premier"] - a["envoi"] for a in af]),
                     "appel_s": resume([a["fin"] - a["envoi"] for a in af]),
                     "generes": resume([a["generes"] for a in af]),
                     "neufs": resume([a["tokens_entree"] - (a.get("tokens_cache") or 0) for a in af]),
                     "tokens_entree": resume([a["tokens_entree"] for a in af])}
    L = out["pas"]["tokens_par_pas_requete"] or 3.2
    per = [1000 * (a["fin"] - a["premier"]) / ((a["generes"] - 1) / L) for a in af if a["generes"] >= 16]
    out["client"]["periode_pas_requete_ms"] = resume(per)
    ttft_srv = out["histogrammes"]["time_to_first_token_seconds"]["moyenne"]
    q = out["histogrammes"]["request_queue_time_seconds"]["moyenne"]
    pf = out["histogrammes"]["request_prefill_time_seconds"]["moyenne"]
    ttft_cli = out["client"]["premier_token_s"].get("moyenne")
    out["premier_token"] = {"client_s": ttft_cli, "serveur_s": ttft_srv, "file_s": q, "preremplissage_s": pf,
                            "serveur_hors_file_prerempl_s": ttft_srv - q - pf if None not in (ttft_srv, q, pf) else None,
                            "avant_moteur_s": ttft_cli - ttft_srv if None not in (ttft_cli, ttft_srv) else None}
    out["tours"] = decomposer_tours(j, b)
    out["robots"] = couts_robots(j["robot"], b)
    conv_f = [c for c in j["conversation"] if c.get("fenetre") is not None]
    out["conversations_fenetre"] = {"n": len(conv_f), "reussies": sum(1 for c in conv_f if c.get("reussie")),
                                    "non_finies": [c["conv"] for c in conv_f if c.get("resultat") == "non_finie"]}
    out["cpu"] = moyenne_sondes(j["sonde_cpu"], b, ("cpu_generateur", "cpu_modele", "cpu_modele_2", "cpu_routeur",
                                                    "retard_boucle_s"))
    out["carte"] = moyenne_sondes(j["sonde_carte"], b, ("util_calcul", "util_memoire", "puissance_w",
                                                        "frequence_sm_mhz", "temperature_c"))
    out["moteur_sonde"] = moyenne_sondes(j["sonde_vllm"], b, ("running", "waiting", "kv"))
    g = [x for x in j["gc"] if b["f0"] <= x["t"] < b["f1"]]
    out["ramasse_miettes"] = {"n": len(g), "total_s": sum(x["duree_s"] for x in g),
                              "gen2": sum(1 for x in g if x.get("generation") == 2)}
    out["instances"] = [vllm_fenetre(lg, t0_mur + b["f0"], t0_mur + b["f1"]) for lg in logs]
    return out


def analyser_seance(nom: str, dossier: str) -> dict:
    dossier = os.path.expanduser(dossier)
    grille = [l.split() for l in lire(os.path.join(dossier, "grille.txt")).splitlines() if l.strip()]
    svc = os.path.join(dossier, "services")
    if os.path.isdir(svc):
        logs_ch = [os.path.join(svc, d, "vllm.log") for d in sorted(os.listdir(svc))
                   if os.path.isfile(os.path.join(svc, d, "vllm.log"))]
    else:
        logs_ch = [os.path.join(dossier, "service", "vllm.log")]
    logs_ch = [c for c in logs_ch if os.path.isfile(c)]
    logs = [lire_vllm_log(c, 2026) for c in logs_ch]
    n = max(1, len(logs))
    paliers = {}
    for debit, rep, verdict in grille:
        d = os.path.join(dossier, rep)
        if os.path.isfile(os.path.join(d, "metrics-fenetre-0-fin.prom")):
            paliers[rep] = {"debit": float(debit), "verdict": verdict, **analyser_palier(d, logs, n)}
    pts = [(p["pas"]["tokens_par_pas"], p["pas"]["duree_pas_cumulee_ms"]) for p in paliers.values()]
    ajust = droite([x for x, _ in pts], [y for _, y in pts]) if len(pts) >= 2 else None
    if ajust:
        for p in paliers.values():
            x = p["pas"]["tokens_par_pas"]
            p["pas"]["part_fixe"] = ajust["fixe"] / (ajust["fixe"] + ajust["variable"] * x)
    calme = {}
    jc = os.path.join(dossier, "calme", "journal.jsonl")
    if os.path.isfile(jc):
        jj = lire_journal(jc)
        L = st.mean([x["tokens_par_pas_requete"] for p in paliers.values() for x in [p["pas"]]
                     if x["tokens_par_pas_requete"]]) if paliers else 3.2
        calme = appels_isoles(jj["appel"], L)
    return {"nom": nom, "dossier": dossier, "instances": len(logs), "paliers": paliers, "droite": ajust,
            "calme_isoles": calme,
            "vllm_log": [{"chemin": c, "oom_au_chargement": lg["oom_au_chargement"], "demarrage": lg["demarrage"],
                          "avertissements": lg["avertissements"]} for c, lg in zip(logs_ch, logs)]}


def main(argv=None) -> None:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("seances", nargs="+", help="NOM=dossier m2-finale")
    a.add_argument("--sortie", required=True)
    x = a.parse_args(argv)
    res = {}
    for s in x.seances:
        nom, d = s.split("=", 1)
        res[nom] = analyser_seance(nom, d)
        print(f"{nom} : {len(res[nom]['paliers'])} paliers lus", file=sys.stderr)
    with open(x.sortie, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=lambda o: None)


if __name__ == "__main__":
    main()
