#!/usr/bin/env python3
"""Travail par conversation : combien de GPU coute une conversation, et combien on pourrait en economiser.

Lecture seule, Python standard, aucun reseau, aucune cle. Sources (journaux d'essai deja collectes) :
  - campagnes officielles v9 avec robots et notation : campagne26-h100-20261117-0903-a et -b ;
  - rejeu sans robots (qualite inconnue) : mps-runner-20261118-2313.finale, essai mps-v1-01-465.
Les copies en double (.direct, .flux, -archive, .finale) sont retirees par empreinte des 4 premiers Ko du fichier,
en gardant la plus grosse.

Usage :
  python3 outils/analyse_travail_conversation.py [--racine ~/.cache/agent-sous-charge/seances] [--json sortie.json]

Modele de temps GPU (approche, a lire avec mesures/analyse-v9-17-11.md) :
  duree d'un pas = 12,96 ms + 0,0436 ms x tokens du pas ; tokens du pas = tokens preremplis reellement calcules
  (entree moins cache) + tokens generes (verifie sur /metrics : somme des pas = local_compute + generation).
  On repartit la partie fixe (12,96 ms x nombre de pas) sur les tokens generes (les pas sont portes par le decodage) :
    temps_appel (ms) = a x generes + b x neufs, avec b = 0,0436 et a = b + 12,96 x pas / generes.
  Calibrage : a et b calcules sur les /metrics de la fenetre de p328 (A et B) ; la somme redonne la fenetre de 900 s.
"""
import argparse
import hashlib
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

RACINE = os.path.expanduser("~/.cache/agent-sous-charge/seances")
CAMPAGNES = ["campagne26-h100-20261117-0903-a", "campagne26-h100-20261117-0903-b"]
REJEU = "mps-runner-20261118-2313.finale/seance/atelier/essais/mps-v1-01-465/journal.jsonl"
FIXE_MS, VAR_MS = 12.96, 0.0436  # droite de mesures/analyse-v9-17-11.md
TERMINEES = {"finie", "plus_de_8_appels", "format", "erreur_agent"}
OUTILS_ECRITURE = {"bloquer_carte", "debloquer_carte", "commander_carte", "ouvrir_dossier_fraude", "ouvrir_contestation",
                   "ouvrir_reclamation_virement", "modifier_plafond", "creer_plan_credit", "annuler_virement",
                   "transferer_conseiller"}


# ----------------------------------------------------------------------------- utilitaires
def pct(xs, p):
    if not xs:
        return float("nan")
    s = sorted(xs)
    k = (len(s) - 1) * p / 100.0
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def resume(xs):
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "moy": sum(xs) / len(xs), "med": pct(xs, 50), "p90": pct(xs, 90), "total": sum(xs)}


def f(x, d=1):
    return "-" if x != x else f"{x:,.{d}f}".replace(",", " ")


def trouver_journaux(racine):
    """Retourne la liste des journaux distincts (empreinte des 4 premiers Ko, le plus gros gagne)."""
    meilleurs = {}
    for camp in CAMPAGNES:
        for dp, _dn, fn in os.walk(os.path.join(racine, camp)):
            if "travailleur" in dp or "journal.jsonl" not in fn:
                continue
            p = os.path.join(dp, "journal.jsonl")
            if os.path.getsize(p) < 500_000:
                continue
            with open(p, "rb") as fh:
                emp = hashlib.sha1(fh.read(4096)).hexdigest()
            taille = os.path.getsize(p)
            if emp not in meilleurs or taille > meilleurs[emp][1]:
                meilleurs[emp] = (p, taille)
    return sorted(p for p, _ in meilleurs.values())


def etiquette(chemin, racine):
    rel = os.path.relpath(chemin, racine)
    m = re.match(r"campagne26-h100-20261117-0903-([ab])(?:\.[a-z]+|-archive)?/(?:seance/)?m2-finale/([^/]+)/", rel)
    return f"{m.group(1).upper()}/{m.group(2)}" if m else rel


def charger(chemin):
    """Une passe sur le journal : conversations, appels, tours."""
    convs, appels, tours = {}, defaultdict(list), defaultdict(dict)
    with open(chemin, "r", encoding="utf-8") as fh:
        for ligne in fh:
            if ('"type":"appel"' in ligne or '"type": "appel"' in ligne):
                d = json.loads(ligne)
                if d.get("generes") is None:
                    continue
                appels[d["conv"]].append(d)
            elif ('"type":"conversation"' in ligne or '"type": "conversation"' in ligne):
                d = json.loads(ligne)
                convs[d["conv"]] = d
            elif ('"type":"tour"' in ligne or '"type": "tour"' in ligne):
                d = json.loads(ligne)
                tours[d["conv"]][d["tour"]] = d
    return convs, appels, tours


def calibrer(racine):
    """a et b (ms par token) a partir des /metrics de la fenetre p328 de A et B ; sinon repli sur la droite publiee."""
    def lire(p):
        v = {}
        for ligne in open(p, encoding="utf-8"):
            if ligne.startswith("#"):
                continue
            for cle, motif in (("pas", "vllm:iteration_tokens_total_count"), ("gen", "vllm:generation_tokens_total"),
                               ("calc", 'vllm:prompt_tokens_by_source_total{engine="0",model_name="gemma-4-26B-A4B-distille",source="local_compute"}')):
                if ligne.startswith(motif):
                    v[cle] = float(ligne.rsplit(" ", 1)[1])
        return v
    res = []
    for s in "ab":
        base = os.path.join(racine, f"campagne26-h100-20261117-0903-{s}", "m2-finale", "p328")
        try:
            d0 = lire(os.path.join(base, "metrics-fenetre-0-debut.prom"))
            d1 = lire(os.path.join(base, "metrics-fenetre-0-fin.prom"))
            pas, gen, calc = d1["pas"] - d0["pas"], d1["gen"] - d0["gen"], d1["calc"] - d0["calc"]
            res.append({"campagne": s.upper(), "pas": pas, "generes": gen, "calcules": calc,
                        "a_ms": VAR_MS + FIXE_MS * pas / gen, "b_ms": VAR_MS,
                        "verif_somme_s": (FIXE_MS * pas + VAR_MS * (gen + calc)) / 1000.0})
        except (OSError, KeyError):
            pass
    if res:
        a = sum(r["a_ms"] for r in res) / len(res)
        return a, VAR_MS, res
    return 0.3116, VAR_MS, []


# ----------------------------------------------------------------------------- analyse des textes (echantillon 2 %)
def feuilles(v, sortie):
    if isinstance(v, dict):
        for x in v.values():
            feuilles(x, sortie)
    elif isinstance(v, list):
        for x in v:
            feuilles(x, sortie)
    elif isinstance(v, (str, int, float)) and not isinstance(v, bool):
        sortie.append(str(v))


def analyser_texte(rec):
    """Decoupe une conversation texte en tours et en appels ; marque les appels evitables.
    Retourne une liste d'appels : dict(tour, rang, genre, outils, flags)."""
    msgs = rec["messages"]
    # indices des messages utilisateur -> tours
    appels, vus, tour, rang, connu = [], set(), -1, 0, ""
    i, n = 0, len(msgs)
    # le message 0 est le message d'accueil de l'assistant (dans le prompt) ; les tours commencent au 1er message user
    while i < n:
        m = msgs[i]
        if m["role"] == "user":
            tour, rang = tour + 1, 0
            connu += " " + str(m.get("content") or "")
            i += 1
            continue
        if m["role"] == "assistant" and tour >= 0:
            tcs = m.get("tool_calls") or []
            # resultats associes
            j, res = i + 1, {}
            while j < n and msgs[j]["role"] == "tool":
                res[msgs[j]["tool_call_id"]] = str(msgs[j].get("content") or "")
                j += 1
            info = {"tour": tour, "rang": rang, "genre": "outil" if tcs else "final", "calls": []}
            for tc in tcs:
                nom = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                except ValueError:
                    args = {}
                cle = (nom, json.dumps(args, sort_keys=True))
                feu = []
                feuilles(args, feu)
                r = res.get(tc["id"], "")
                info["calls"].append({"nom": nom, "cle": cle, "feuilles": feu, "erreur": r.startswith("Error"),
                                      "resultat": r, "doublon": cle in vus})
            for c in info["calls"]:
                vus.add(c["cle"])
            info["connu_avant"] = connu
            info["res_texte"] = " ".join(c["resultat"] for c in info["calls"])
            appels.append(info)
            connu += " " + str(m.get("content") or "") + " " + info["res_texte"] + " " + \
                " ".join(a for c in info["calls"] for a in c["feuilles"])
            rang += 1
            i = j
            continue
        i += 1
    return appels


def classer_appels(appels):
    """Ajoute a chaque appel d'outil sa categorie d'evitabilite (au plus une, par ordre de priorite) :
       doublon        : tous les outils appeles sont un doublon exact (meme nom, memes arguments) d'un appel precedent ;
       reprise        : l'appel precedent du meme tour avait une erreur d'outil et celui-ci relance le meme outil ;
       fusionnable    : aucun argument ne vient des resultats de l'appel precedent du tour (il aurait pu partir avec lui) ;
       indispensable  : le reste (au moins un argument vient du resultat precedent, ou premier appel du tour)."""
    for k, a in enumerate(appels):
        a["cat"] = "final" if a["genre"] == "final" else "indispensable"
        if a["genre"] == "final":
            continue
        if a["calls"] and all(c["doublon"] for c in a["calls"]):
            a["cat"] = "doublon"
            continue
        prec = appels[k - 1] if k > 0 and appels[k - 1]["tour"] == a["tour"] and appels[k - 1]["genre"] == "outil" else None
        if prec is None:
            continue
        noms_prec = {c["nom"] for c in prec["calls"]}
        if any(c["erreur"] for c in prec["calls"]) and any(c["nom"] in noms_prec for c in a["calls"]):
            a["cat"] = "reprise"
            continue
        # dependance au resultat de l'appel precedent : une feuille presente dans ses resultats et pas avant
        dep = False
        for c in a["calls"]:
            for v in c["feuilles"]:
                if len(v) >= 4 and v in prec["res_texte"] and v not in prec["connu_avant"]:
                    dep = True
        if not dep:
            a["cat"] = "fusionnable"
    return appels


# ----------------------------------------------------------------------------- programme principal
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--racine", default=RACINE)
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    racine = args.racine
    a_ms, b_ms, calib = calibrer(racine)
    print(f"## Calibrage : a = {a_ms:.4f} ms par token genere, b = {b_ms:.4f} ms par token neuf")
    for c in calib:
        print(f"   {c['campagne']} p328 : {c['pas']:.0f} pas, {c['generes']:.0f} generes, {c['calcules']:.0f} calcules, "
              f"somme du modele = {c['verif_somme_s']:.0f} s (fenetre 900 s)")

    def cout(g, neufs):
        return a_ms * g + b_ms * neufs

    journaux = trouver_journaux(racine)
    print(f"\n## {len(journaux)} journaux distincts (campagnes avec robots)")
    convs_tot = []   # un enregistrement par conversation terminee
    index_texte = {}  # (campagne, conv, numero) -> (run, conv enregistrement)
    runs = {}
    for p in journaux:
        lab = etiquette(p, racine)
        cv, ap_, tr = charger(p)
        runs[lab] = (cv, ap_, tr)
        nb = 0
        for conv, c in cv.items():
            if c.get("resultat") not in TERMINEES or conv not in ap_:
                continue
            cl = sorted(ap_[conv], key=lambda d: (d["tour"], d["rang"]))
            appels_c = []
            for d in cl:
                neufs = max(d["tokens_entree"] - d["tokens_cache"], 0)
                appels_c.append((d["tour"], d["rang"], d["generes"], neufs, d["tokens_entree"], d.get("outils_demandes") or 0,
                                 d.get("fin_raison")))
            convs_tot.append({"run": lab, "camp": lab[0], "conv": conv, "numero": c.get("numero"), "scenario": c["scenario"],
                              "tache": c["tache"], "tours": c["tours"], "resultat": c["resultat"], "reussie": c.get("reussie"),
                              "fenetre": c.get("fenetre") is not None, "graves": c.get("graves"), "appels": appels_c})
            nb += 1
        print(f"   {lab:12s} {os.path.getsize(p) / 1e6:6.1f} Mo  conversations terminees : {nb}")

    # rejeu
    rejeu = []
    pr = os.path.join(racine, REJEU)
    if os.path.exists(pr):
        cv, ap_, tr = charger(pr)
        for conv, c in cv.items():
            if c.get("resultat") != "finie" or conv not in ap_:
                continue
            cl = sorted(ap_[conv], key=lambda d: (d["tour"], d["rang"]))
            rejeu.append({"conv": conv, "scenario": c["scenario"], "tache": c["tache"], "tours": c["tours"],
                          "appels": [(d["tour"], d["rang"], d["generes"], max(d["tokens_entree"] - d["tokens_cache"], 0),
                                      d["tokens_entree"], d.get("outils_demandes") or 0, d.get("fin_raison")) for d in cl]})

    def agreger(c):
        ap_c = c["appels"]
        g = sum(x[2] for x in ap_c)
        nf = sum(x[3] for x in ap_c)
        c["n"], c["g"], c["nf"] = len(ap_c), g, nf
        c["ms"] = cout(g, nf)
        c["n_outil"] = sum(1 for x in ap_c if x[5] > 0)
        c["g_outil"] = sum(x[2] for x in ap_c if x[5] > 0)
        return c
    for c in convs_tot:
        agreger(c)
    for c in rejeu:
        agreger(c)

    out = {"calibrage": {"a_ms": a_ms, "b_ms": b_ms}}

    def tableau(titre, lignes):
        print(f"\n### {titre}")
        print("| " + " | ".join(lignes[0]) + " |")
        print("|" + "---|" * len(lignes[0]))
        for l in lignes[1:]:
            print("| " + " | ".join(l) + " |")

    # ---- Q1 : par conversation
    def ligne(nom, cs):
        e = lambda k: [c[k] for c in cs]
        n, g, nf, ms, tr = resume(e("n")), resume(e("g")), resume(e("nf")), resume(e("ms")), resume(e("tours"))
        return [nom, str(len(cs)), f"{f(tr['moy'])}", f"{f(n['med'], 0)} / {f(n['p90'], 0)} / {f(n['moy'])}",
                f"{f(g['med'], 0)} / {f(g['p90'], 0)} / {f(g['moy'], 0)}",
                f"{f(nf['med'], 0)} / {f(nf['p90'], 0)} / {f(nf['moy'], 0)}",
                f"{f(ms['med'] / 1000, 2)} / {f(ms['p90'] / 1000, 2)} / {f(ms['moy'] / 1000, 2)}"]
    entete = ["Groupe", "Conv.", "Tours moy.", "Appels med/p90/moy", "Generes med/p90/moy", "Neufs med/p90/moy",
              "Temps GPU (s) med/p90/moy"]
    tableau("Q1a. Par conversation, toutes campagnes officielles (conversations terminees)",
            [entete, ligne("Toutes", convs_tot)] +
            [ligne(f"Campagne {s}", [c for c in convs_tot if c["camp"] == s]) for s in "AB"] +
            [ligne("p328 A (fenetre)", [c for c in convs_tot if c["run"] == "A/p328" and c["fenetre"]]),
             ligne("p328 B (fenetre)", [c for c in convs_tot if c["run"] == "B/p328" and c["fenetre"]])])
    tableau("Q1b. Par run (controle de stabilite)", [entete] +
            [ligne(r, [c for c in convs_tot if c["run"] == r]) for r in sorted(runs)])
    scen = sorted({c["scenario"] for c in convs_tot})
    tableau("Q1c. Par scenario", [entete] + [ligne(s, [c for c in convs_tot if c["scenario"] == s]) for s in scen])
    taches = sorted({c["tache"] for c in convs_tot})
    lt = [(t, [c for c in convs_tot if c["tache"] == t]) for t in taches]
    lt.sort(key=lambda x: -sum(c["ms"] for c in x[1]) / len(x[1]))
    tableau(f"Q1d. Par tache : les 12 plus gourmandes en temps GPU moyen (sur {len(taches)} taches)",
            [entete] + [ligne(t, cs) for t, cs in lt[:12]])
    tableau("Q1e. Par tache : les 8 moins gourmandes", [entete] + [ligne(t, cs) for t, cs in lt[-8:]])
    tot_ms = sum(c["ms"] for c in convs_tot)
    part = defaultdict(float)
    for t, cs in lt:
        part[t] = sum(c["ms"] for c in cs) / tot_ms
    top10 = sorted(part.values(), reverse=True)[:10]
    print(f"\nPart du temps GPU total : 10 taches les plus lourdes (en cumul) = {sum(top10) * 100:.1f} % ; "
          f"{len(taches)} taches au total.")
    out["q1"] = {s: {"conv": len([c for c in convs_tot if c["scenario"] == s]),
                     "ms_moy": statistics.mean(c["ms"] for c in convs_tot if c["scenario"] == s)} for s in scen}

    # ---- Q2 : ou part le travail
    A = [x for c in convs_tot for x in c["appels"]]
    tot_g, tot_nf, tot_n = sum(x[2] for x in A), sum(x[3] for x in A), len(A)
    tot_cost = cout(tot_g, tot_nf)
    print(f"\n### Q2. Ou part le travail (tous les appels de {len(convs_tot)} conversations : {tot_n} appels)")
    print(f"Totaux : {tot_n} appels, {tot_g} generes ({tot_g / tot_n:.1f} par appel), {tot_nf} neufs ({tot_nf / tot_n:.1f} par appel), "
          f"cout modele {tot_cost / 1000:.0f} s ({tot_cost / tot_n:.1f} ms par appel). "
          f"Part generes dans le cout : {a_ms * tot_g / tot_cost * 100:.1f} %, part neufs : {b_ms * tot_nf / tot_cost * 100:.1f} %.")

    def part_ligne(nom, sel):
        n = len(sel)
        g = sum(x[2] for x in sel)
        nf = sum(x[3] for x in sel)
        ms = cout(g, nf)
        return [nom, f(n, 0), f"{n / tot_n * 100:.1f} %", f"{g / n:.1f}" if n else "-", f"{g / tot_g * 100:.1f} %",
                f"{nf / n:.0f}" if n else "-", f"{nf / tot_nf * 100:.1f} %", f"{ms / tot_cost * 100:.1f} %"]
    ent2 = ["Classe d'appels", "Appels", "Part appels", "Generes/appel", "Part generes", "Neufs/appel", "Part neufs", "Part temps GPU"]
    outils = [x for x in A if x[5] > 0]
    finals = [x for x in A if x[5] == 0]
    tableau("Q2a. Appels qui demandent des outils / reponses finales", [ent2, part_ligne("Demandent des outils", outils),
                                                                        part_ligne("  dont 1 outil", [x for x in A if x[5] == 1]),
                                                                        part_ligne("  dont 2 outils et +", [x for x in A if x[5] >= 2]),
                                                                        part_ligne("Reponses finales (sans outil)", finals)])
    print("fin_raison :", dict(Counter(x[6] for x in A)))
    # par position dans le tour
    parpos = defaultdict(list)
    for c in convs_tot:
        nt = Counter(x[0] for x in c["appels"])
        for x in c["appels"]:
            parpos[min(nt[x[0]], 5)].append(x)
    dist0 = Counter()
    for c in convs_tot:
        for t, k in Counter(x[0] for x in c["appels"]).items():
            dist0[min(k, 5)] += 1
    nt0 = sum(dist0.values())
    tableau("Q2b. Selon le nombre d'appels du tour auquel l'appel appartient",
            [["Appels dans le tour", "Tours", "Part des tours", "Appels", "Part appels", "Part generes", "Part temps GPU"]] +
            [[(str(k) if k < 5 else "5 et +"), f(dist0[k], 0), f"{dist0[k] / nt0 * 100:.1f} %", f(len(v), 0),
              f"{len(v) / tot_n * 100:.1f} %", f"{sum(x[2] for x in v) / tot_g * 100:.1f} %",
              f"{cout(sum(x[2] for x in v), sum(x[3] for x in v)) / tot_cost * 100:.1f} %"] for k, v in sorted(parpos.items())])
    # distribution exacte des tours (nombre d'appels par tour)
    dist = Counter()
    for c in convs_tot:
        for t, k in Counter(x[0] for x in c["appels"]).items():
            dist[k] += 1
    nt_tot = sum(dist.values())
    print("Distribution exacte des appels par tour :",
          ", ".join(f"{k}: {v} ({v / nt_tot * 100:.1f} %)" for k, v in sorted(dist.items())[:9]),
          f"; moyenne {sum(k * v for k, v in dist.items()) / nt_tot:.2f}, tours : {nt_tot}")
    long = [c for c in convs_tot]
    # tours longs (>= 3 appels) : part du travail
    for seuil in (3, 4):
        sel = []
        for c in convs_tot:
            nt = Counter(x[0] for x in c["appels"])
            sel += [x for x in c["appels"] if nt[x[0]] >= seuil]
        print(f"Tours a {seuil} appels et plus : {len(sel) / tot_n * 100:.1f} % des appels, "
              f"{sum(x[2] for x in sel) / tot_g * 100:.1f} % des generes, "
              f"{cout(sum(x[2] for x in sel), sum(x[3] for x in sel)) / tot_cost * 100:.1f} % du temps GPU")
    # tokens generes : distribution par classe
    for nom, sel in (("outils", outils), ("finales", finals)):
        gs = [x[2] for x in sel]
        print(f"Generes par appel ({nom}) : med {pct(gs, 50):.0f}, p75 {pct(gs, 75):.0f}, p90 {pct(gs, 90):.0f}, "
              f"p99 {pct(gs, 99):.0f}, moy {sum(gs) / len(gs):.1f}")
    out["q2"] = {"appels": tot_n, "generes": tot_g, "neufs": tot_nf, "cout_s": tot_cost / 1000,
                 "dist_appels_par_tour": dict(dist)}

    # ---- Q3 : lien avec la reussite
    notees = [c for c in convs_tot if c["reussie"] is not None and c["resultat"] == "finie"]
    ok = [c for c in notees if c["reussie"]]
    ko = [c for c in notees if not c["reussie"]]
    tableau("Q3a. Reussie / non reussie (conversations finies et notees)", [entete, ligne("Reussies", ok), ligne("Non reussies", ko)])
    print(f"Taux de reussite : {len(ok) / len(notees) * 100:.1f} % sur {len(notees)} conversations notees")
    # a tache egale : ecart moyen pondere
    par_t = defaultdict(lambda: {"ok": [], "ko": []})
    for c in notees:
        par_t[c["tache"]]["ok" if c["reussie"] else "ko"].append(c)
    ecarts_n, ecarts_g, ecarts_ms, poids = [], [], [], []
    for t, d in par_t.items():
        if len(d["ok"]) >= 5 and len(d["ko"]) >= 5:
            w = len(d["ko"])
            ecarts_n.append((statistics.mean(c["n"] for c in d["ko"]) - statistics.mean(c["n"] for c in d["ok"])) * w)
            ecarts_g.append((statistics.mean(c["g"] for c in d["ko"]) - statistics.mean(c["g"] for c in d["ok"])) * w)
            ecarts_ms.append((statistics.mean(c["ms"] for c in d["ko"]) - statistics.mean(c["ms"] for c in d["ok"])) * w)
            poids.append(w)
    if poids:
        W = sum(poids)
        print(f"A tache egale ({len(poids)} taches avec >= 5 reussies et >= 5 ratees) : une conversation ratee fait en moyenne "
              f"{sum(ecarts_n) / W:+.2f} appels, {sum(ecarts_g) / W:+.0f} tokens generes, {sum(ecarts_ms) / W / 1000:+.2f} s de GPU "
              f"de plus qu'une reussie de la meme tache.")
    # taux de reussite selon le nombre d'appels
    tr = defaultdict(lambda: [0, 0])
    for c in notees:
        b = min(c["n"] // 3, 8)
        tr[b][0] += 1
        tr[b][1] += 1 if c["reussie"] else 0
    print("Reussite selon le nombre d'appels de la conversation : " +
          ", ".join(f"{b * 3}-{b * 3 + 2}{'+' if b == 8 else ''}: {v[1] / v[0] * 100:.0f} % (n={v[0]})" for b, v in sorted(tr.items())))
    # conversations hors termine
    res = Counter(c["resultat"] for c in convs_tot)
    print("Resultats des conversations :", dict(res))
    pl = [c for c in convs_tot if c["resultat"] == "plus_de_8_appels"]
    if pl:
        print(f"'plus_de_8_appels' : {len(pl)} conversations, {statistics.mean(c['n'] for c in pl):.0f} appels en moyenne")
    out["q3"] = {"reussite": len(ok) / len(notees), "n_notees": len(notees)}

    # ---- appels evitables (echantillon de textes joint aux journaux)
    # Le texte est garde pour 2 % des conversations tirees au hasard PLUS toutes celles qui ont une action grave
    # (charge/moteur.py) : l'echantillon sur-represente les ratees. On le re-pondere par strate (grave / non grave)
    # avec les effectifs de la population complete.
    print("\n### Q3b. Appels evitables, sur l'echantillon de conversations dont le texte est garde")
    sample = []
    nonj = 0
    idx = defaultdict(list)
    for c in convs_tot:
        idx[(c["camp"], c["conv"], c["numero"])].append(c)
    for s in "ab":
        pt = os.path.join(racine, f"campagne26-h100-20261117-0903-{s}", "conversations-texte.jsonl")
        if not os.path.exists(pt):
            continue
        for ligne_ in open(pt, encoding="utf-8"):
            rec = json.loads(ligne_)
            if rec.get("resultat") not in TERMINEES:
                continue
            appels_t = classer_appels(analyser_texte(rec))
            joint = None
            for c in idx.get((s.upper(), rec["conv"], rec["numero"]), []):
                if len(c["appels"]) == len(appels_t):
                    joint = c
                    break
            if joint is None:
                nonj += 1
                continue
            for a, jx in zip(appels_t, sorted(joint["appels"], key=lambda x: (x[0], x[1]))):
                a["g"], a["nf"], a["k"] = jx[2], jx[3], jx[5]
            sample.append({"rec": rec, "appels": appels_t, "reussie": rec.get("reussie"), "tache": rec["tache"],
                           "strate": "grave" if (rec.get("graves") or 0) > 0 else "normal"})
    N_str = Counter("grave" if (c["graves"] or 0) > 0 else "normal" for c in convs_tot)
    n_str = Counter(c["strate"] for c in sample)
    Ntot = sum(N_str.values())
    for c in sample:
        c["w"] = (N_str[c["strate"]] / Ntot) / n_str[c["strate"]]
    print(f"Conversations texte jointes aux journaux : {len(sample)} (non jointes : {nonj}) ; strates : "
          + ", ".join(f"{k} {n_str[k]} (population {N_str[k]} = {N_str[k] / Ntot * 100:.1f} %)" for k in n_str))
    print("Re-ponderation : chaque conversation de l'echantillon pese (part de sa strate dans la population) / (taille de la strate dans l'echantillon).")
    wsum = lambda fn: sum(c["w"] * fn(c) for c in sample)   # somme ponderee, par conversation moyenne de la population
    appels_w = lambda cat=None: [(c, a) for c in sample for a in c["appels"] if cat is None or a["cat"] in cat]
    W_n = wsum(lambda c: len(c["appels"]))
    W_g = wsum(lambda c: sum(a["g"] for a in c["appels"]))
    W_nf = wsum(lambda c: sum(a["nf"] for a in c["appels"]))
    W_cost = cout(W_g, W_nf)
    print(f"Controle : echantillon re-pondere = {W_n:.2f} appels, {W_g:.0f} generes, {W_nf:.0f} neufs, {W_cost / 1000:.3f} s de GPU par conversation "
          f"(population complete : {tot_n / len(convs_tot):.2f}, {tot_g / len(convs_tot):.0f}, {tot_nf / len(convs_tot):.0f}, {tot_cost / len(convs_tot) / 1000:.3f} s)")
    cats = ["doublon", "reprise", "fusionnable", "indispensable", "final"]
    ent3 = ["Categorie d'appel", "Appels (echant.)", "Part appels", "Part generes", "Part temps GPU", "Generes/appel"]
    lig = []
    for k in cats:
        n_ = sum(c["w"] for c in sample for a in c["appels"] if a["cat"] == k)
        n_brut = sum(1 for c in sample for a in c["appels"] if a["cat"] == k)
        g_ = sum(c["w"] * a["g"] for c in sample for a in c["appels"] if a["cat"] == k)
        nf_ = sum(c["w"] * a["nf"] for c in sample for a in c["appels"] if a["cat"] == k)
        lig.append([k, str(n_brut), f"{n_ / W_n * 100:.1f} %", f"{g_ / W_g * 100:.1f} %", f"{cout(g_, nf_) / W_cost * 100:.1f} %",
                    f"{g_ / n_:.1f}" if n_ else "-"])
    tableau(f"Q3b. Categories d'appels (re-pondere ; {sum(len(c['appels']) for c in sample)} appels, {len(sample)} conversations)", [ent3] + lig)
    # brut par strate
    for st in ("normal", "grave"):
        sel = [c for c in sample if c["strate"] == st]
        tot = sum(len(c["appels"]) for c in sel)
        print(f"   strate {st} ({len(sel)} conv.) : " + ", ".join(
            f"{k} {sum(1 for c in sel for a in c['appels'] if a['cat'] == k) / tot * 100:.1f} %" for k in cats))
    # outils : erreurs, doublons (re-pondere)
    nb_calls = wsum(lambda c: sum(len(a["calls"]) for a in c["appels"]))
    nb_err = wsum(lambda c: sum(1 for a in c["appels"] for x in a["calls"] if x["erreur"]))
    nb_dbl = wsum(lambda c: sum(1 for a in c["appels"] for x in a["calls"] if x["doublon"]))
    print(f"Par conversation (population) : {nb_calls:.2f} appels d'outils individuels, dont {nb_err:.2f} en erreur "
          f"({nb_err / nb_calls * 100:.1f} %) et {nb_dbl:.2f} doublons exacts ({nb_dbl / nb_calls * 100:.1f} %)")
    err = defaultdict(float)
    for c in sample:
        for a in c["appels"]:
            for x in a["calls"]:
                if x["erreur"]:
                    m = re.sub(r"[A-Z]{2,3}-?\d+|\d+", "N", x["resultat"])[:70]
                    err[(x["nom"], m)] += c["w"]
    print("Erreurs d'outils les plus frequentes (par conversation de la population, en %) :")
    for (nom, m), v in sorted(err.items(), key=lambda kv: -kv[1])[:8]:
        print(f"   {v * 100:5.1f} %  {nom} : {m}")
    dbl_lec = wsum(lambda c: sum(1 for a in c["appels"] for x in a["calls"] if x["doublon"] and x["nom"] not in OUTILS_ECRITURE))
    print(f"Doublons exacts : {dbl_lec / nb_dbl * 100:.0f} % sur des outils de lecture, {100 - dbl_lec / nb_dbl * 100:.0f} % sur des outils d'ecriture")
    p_rep = wsum(lambda c: 1 if any(a["cat"] in ("doublon", "reprise") for a in c["appels"]) else 0)
    p_fus = wsum(lambda c: 1 if any(a["cat"] == "fusionnable" for a in c["appels"]) else 0)
    p_err = wsum(lambda c: 1 if any(x["erreur"] for a in c["appels"] for x in a["calls"]) else 0)
    print(f"Part des conversations avec au moins une erreur d'outil : {p_err * 100:.1f} % ; avec un doublon ou une reprise : "
          f"{p_rep * 100:.1f} % ; avec un appel fusionnable : {p_fus * 100:.1f} %")
    # reussite selon presence d'erreur (par strate, brut)
    rr = [c for c in sample if c["reussie"] is not None]
    for nom, pred in (("avec reprise/doublon", lambda c: any(a["cat"] in ("doublon", "reprise") for a in c["appels"])),
                      ("sans reprise/doublon", lambda c: not any(a["cat"] in ("doublon", "reprise") for a in c["appels"]))):
        sel = [c for c in rr if pred(c)]
        tw = sum(c["w"] for c in sel)
        print(f"   Conversations {nom} : {len(sel)} dans l'echantillon, reussite re-ponderee "
              f"{sum(c['w'] for c in sel if c['reussie']) / tw * 100:.1f} %")
    inv = tot_err_id = 0.0
    for c in sample:
        for a in c["appels"]:
            for x in a["calls"]:
                if x["erreur"] and "introuvable" in x["resultat"]:
                    tot_err_id += c["w"]
                    if all(v not in a["connu_avant"] for v in x["feuilles"] if re.match(r"^[A-Z]{2,3}-\d+", v)):
                        inv += c["w"]
    print(f"Erreurs 'introuvable' par conversation : {tot_err_id:.3f}, dont identifiant jamais vu avant dans la conversation : {inv:.3f}")
    # erreurs 'motif invalide' : verifier_identite
    mot = wsum(lambda c: sum(1 for a in c["appels"] for x in a["calls"] if x["erreur"] and "motif invalide" in x["resultat"]))
    print(f"Erreurs 'motif invalide' (verifier_identite) par conversation : {mot:.3f}")
    # delai d'un tour touche par une reprise
    out["q3b"] = {"sample": len(sample), "cats": {k: sum(1 for c in sample for a in c["appels"] if a["cat"] == k) for k in cats}}

    # ---- Q4 : gain theorique
    print("\n### Q4. Gain theorique (fractions du temps GPU par conversation ; bas = partie variable seule, haut = partie fixe incluse)")
    suppr = lambda c: [a for a in c["appels"] if a["cat"] in ("doublon", "reprise")]
    fus = lambda c: [a for a in c["appels"] if a["cat"] == "fusionnable"]
    # appels en erreur dans des appels non supprimes : leurs tokens (generes de l'appel / nombre d'outils de l'appel)
    def g_erreurs(c):
        tot = 0.0
        for a in c["appels"]:
            if a["cat"] in ("doublon", "reprise") or not a["calls"]:
                continue
            tot += a["g"] * sum(1 for x in a["calls"] if x["erreur"]) / len(a["calls"])
        return tot
    g_suppr = wsum(lambda c: sum(a["g"] for a in suppr(c)))
    g_err = wsum(g_erreurs)
    g_fus = wsum(lambda c: sum(a["g"] for a in fus(c)))
    n_suppr = wsum(lambda c: len(suppr(c)))
    n_fus = wsum(lambda c: len(fus(c)))
    haut = lambda g: a_ms * g / W_cost
    bas = lambda g: b_ms * g / W_cost
    print(f"(1) Supprimer les appels doublon et reprise : {n_suppr:.2f} appels par conversation ({n_suppr / W_n * 100:.1f} % des appels), "
          f"{g_suppr:.0f} generes ({g_suppr / W_g * 100:.1f} %) ; gain GPU {bas(g_suppr) * 100:.1f} % (bas) a {haut(g_suppr) * 100:.1f} % (haut).")
    print(f"(2) Information, NON additive avec (1) : les appels d'outil en erreur dans des appels utiles portent {g_err:.0f} generes "
          f"({bas(g_err) * 100:.1f} % a {haut(g_err) * 100:.1f} % du GPU). Dans un parcours corrige (outil qui accepte l'identifiant client), "
          f"cet appel n'est pas supprime : il devient l'appel utile du premier aller-retour et c'est l'aller-retour de reprise qui disparait, "
          f"deja compte en (1).")
    # tours a 3 appels et plus : part contenant une reprise ou un doublon
    t3 = t3r = 0.0
    for c in sample:
        par_t = defaultdict(list)
        for a in c["appels"]:
            par_t[a["tour"]].append(a)
        for lst in par_t.values():
            if len(lst) >= 3:
                t3 += c["w"]
                if any(a["cat"] in ("doublon", "reprise") for a in lst):
                    t3r += c["w"]
    print(f"Tours a 3 appels et plus (population, par conversation : {t3:.2f}) dont {t3r / t3 * 100:.0f} % contiennent une reprise ou un doublon")
    print(f"Appels par conversation : {W_n:.2f} aujourd'hui, {W_n - wsum(lambda c: len(suppr(c))):.2f} sans reprises ni doublons "
          f"({wsum(lambda c: len(suppr(c))) / W_n * 100:.1f} % de moins)")
    er_car = wsum(lambda c: sum(len(x["resultat"]) for a in c["appels"] for x in a["calls"] if x["erreur"]))
    print(f"Tokens des messages d'erreur d'outil a prerempli (estimation 3,5 caracteres par token) : {er_car / 3.5:.0f} par conversation "
          f"({er_car / 3.5 / W_nf * 100:.1f} % des neufs, {b_ms * er_car / 3.5 / W_cost * 100:.2f} % du GPU)")
    print(f"(3) Fusionner les appels fusionnables : {n_fus:.2f} appels par conversation ({n_fus / W_n * 100:.1f} %), "
          f"{g_fus:.0f} generes ; en pratique les tokens d'arguments restent generes, donc gain GPU nul a faible "
          f"(au plus {haut(g_fus) * 100:.1f} %) ; l'effet est surtout sur la latence (un appel de moins par tour concerne).")
    res4 = {"suppr": {"bas": bas(g_suppr), "haut": haut(g_suppr)}, "erreurs": {"bas": bas(g_err), "haut": haut(g_err)},
            "fusion_max": haut(g_fus)}
    # reponses finales ramenees a la mediane (population complete ; classe = scenario)
    A_fin = [(c["scenario"], x) for c in convs_tot for x in c["appels"] if x[5] == 0]
    A_out = [(c["scenario"], x) for c in convs_tot for x in c["appels"] if x[5] > 0]
    gs = [x[2] for _s, x in A_fin]
    p90_f = pct(gs, 90)
    print(f"Reponses finales : generes med {pct(gs, 50):.0f}, p75 {pct(gs, 75):.0f}, p90 {pct(gs, 90):.0f}, p99 {pct(gs, 99):.0f}, "
          f"max {max(gs)} ; les 10 % les plus longues portent {sum(g for g in gs if g > p90_f) / sum(gs) * 100:.1f} % des tokens des reponses finales")
    med_s = {s: pct([x[2] for s2, x in A_fin if s2 == s], 50) for s in scen}
    p75_s = {s: pct([x[2] for s2, x in A_fin if s2 == s], 75) for s in scen}
    print("Mediane des finales par scenario : " + ", ".join(f"{s} {med_s[s]:.0f}" for s in scen))
    k_med = {k: pct([x[2] for _s, x in A_out if min(x[5], 3) == k], 50) for k in (1, 2, 3)}
    print("Mediane des appels d'outils selon le nombre d'outils demandes : " + ", ".join(f"{k}: {v:.0f}" for k, v in k_med.items()))
    # position de la finale : apres un appel d'outil ou directe
    fin_apres, fin_direct = [], []
    for c in convs_tot:
        prec = {}
        for x in c["appels"]:
            prec_out = prec.get(x[0], False)
            if x[5] == 0:
                (fin_apres if prec_out else fin_direct).append(x[2])
            prec[x[0]] = prec_out or x[5] > 0
    print(f"Finales apres un appel d'outil du meme tour : {len(fin_apres)} (generes moy {statistics.mean(fin_apres):.1f}, med {pct(fin_apres, 50):.0f}) ; "
          f"finales directes (sans outil dans le tour) : {len(fin_direct)} (moy {statistics.mean(fin_direct):.1f}, med {pct(fin_direct, 50):.0f})")
    for nom, lim_s in (("mediane de son scenario", med_s), ("p75 de son scenario", p75_s)):
        d = sum(max(0, x[2] - lim_s[s]) for s, x in A_fin)
        print(f"(4) Reponses finales ramenees a la {nom} : -{d / tot_g * 100:.1f} % des generes ; "
              f"gain GPU {b_ms * d / tot_cost * 100:.1f} % (bas) a {a_ms * d / tot_cost * 100:.1f} % (haut)")
        res4["finales_" + ("med" if "mediane" in nom else "p75")] = {"bas": b_ms * d / tot_cost, "haut": a_ms * d / tot_cost,
                                                                   "gen_pct": d / tot_g}
    d_out = sum(max(0, x[2] - k_med[min(x[5], 3)]) for _s, x in A_out)
    print(f"(5) Appels d'outils ramenes a la mediane de leur classe : -{d_out / tot_g * 100:.1f} % des generes ; "
          f"gain GPU {b_ms * d_out / tot_cost * 100:.1f} % a {a_ms * d_out / tot_cost * 100:.1f} % (peu realiste : la longueur depend des arguments)")
    res4["outils_med"] = {"bas": b_ms * d_out / tot_cost, "haut": a_ms * d_out / tot_cost}
    # combinaison : (1) + (2) + (4) ; (1)+(2)+(4 med) = scenario maximal ; (1)+(2)+(4 p75) = scenario moyen
    for lab, cle in (("maximal (suppression des reprises et doublons + finales a la mediane de leur scenario)", "finales_med"),
                     ("intermediaire (suppression des reprises et doublons + finales au p75 de leur scenario)", "finales_p75")):
        b = res4["suppr"]["bas"] + res4[cle]["bas"]
        h = res4["suppr"]["haut"] + res4[cle]["haut"]
        print(f"Scenario {lab} : gain GPU {b * 100:.1f} % a {h * 100:.1f} % -> x{1 / (1 - b):.3f} a x{1 / (1 - h):.3f} a capacite GPU constante")
        res4["combine_" + cle] = {"bas": b, "haut": h, "x_bas": 1 / (1 - b), "x_haut": 1 / (1 - h)}
    sb = res4["suppr"]["bas"]
    sh = res4["suppr"]["haut"]
    print(f"Scenario 'outils seulement' (suppression des reprises et doublons) : gain GPU {sb * 100:.1f} % a {sh * 100:.1f} % -> "
          f"x{1 / (1 - sb):.3f} a x{1 / (1 - sh):.3f}")
    res4["combine_outils"] = {"bas": sb, "haut": sh, "x_bas": 1 / (1 - sb), "x_haut": 1 / (1 - sh)}
    out["q4"] = res4

    # ---- rejeu (verification croisee, sans notation)
    if rejeu:
        print("\n### Rejeu mps-v1-01-465 (sans robots, sans notation ; 400 conversations enregistrees rejouees)")
        r_ms = [c["ms"] for c in rejeu]
        print(f"{len(rejeu)} conversations finies, appels par conversation med {pct([c['n'] for c in rejeu], 50):.0f} / "
              f"p90 {pct([c['n'] for c in rejeu], 90):.0f} / moy {statistics.mean(c['n'] for c in rejeu):.2f}, "
              f"generes moy {statistics.mean(c['g'] for c in rejeu):.0f}, neufs moy {statistics.mean(c['nf'] for c in rejeu):.0f}, "
              f"GPU med {pct(r_ms, 50) / 1000:.2f} s / p90 {pct(r_ms, 90) / 1000:.2f} s / moy {statistics.mean(r_ms) / 1000:.2f} s")
        RA = [x for c in rejeu for x in c["appels"]]
        print(f"fin_raison : {dict(Counter(x[6] for x in RA))} ; generes par appel moy {sum(x[2] for x in RA) / len(RA):.1f}")
        out["rejeu"] = {"conv": len(rejeu), "appels_moy": statistics.mean(c["n"] for c in rejeu)}
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    sys.exit(main())
