"""Graphiques de la vidéo (ticket G8), tracés depuis les journaux des séances H100, en lecture seule.

Sans dépendance : Python standard seulement. Chaque graphique est écrit en SVG à la main, puis converti en PNG
(1280 x 720) par Quick Look (`qlmanage`) et `sips`, présents sur tout Mac. Ailleurs, l'option `--svg` garde les SVG.

  python3 video/graphiques.py              # écrit video/images/*.png et affiche les chiffres
  python3 video/graphiques.py --chiffres   # n'écrit rien, affiche seulement les chiffres
  python3 video/graphiques.py --svg        # garde aussi les SVG à côté des PNG

Sources (rien n'est copié dans le dépôt) :
  ~/.cache/agent-sous-charge/seances/essai-h100-20261109-0657/       resume.json, */calme/journal.jsonl
  ~/.cache/agent-sous-charge/seances/reperage-h100-20261109-0759/    escalier/journal.jsonl, balayage/*/bench.json
  ~/.cache/agent-sous-charge/seances/marches-h100-20261109-1405/m1-reference/journal.jsonl
      (référence à 24 et 28 clients/min, copie finale vérifiée ; repli sur le flux continu si elle manque)
  ~/.cache/agent-sous-charge/seances/marches*-h100-*/resume.txt
      (limite de chaque marche, paliers validés et rejetés : escalier, prédictions contre mesures, rendement)
Les prédictions sont recopiées de banc/kernel-plan.md (versions 5 à 13, sections 2.5 à 2.12) et de banc/PROTOCOLE.md § 14 :
la dernière écrite avant chaque mesure, marquée « prédit ». Limite physique : kernel-plan.md, section 2.13 (3).
Tout est du repérage (développement), pas le chiffre officiel (PROTOCOLE.md § 16.5).
Définitions : banc/PROTOCOLE.md, sections 5 à 7 (tours des clients arrivés pendant la fenêtre, raccroché = infini).
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import pathlib
import shutil
import statistics
import subprocess
import re
import tempfile
from xml.sax.saxutils import escape

SEANCES = pathlib.Path.home() / ".cache/agent-sous-charge/seances"
ESSAI = SEANCES / "essai-h100-20261109-0657"
REPERAGE = SEANCES / "reperage-h100-20261109-0759"
MARCHES_M1 = SEANCES / "marches-h100-20261109-1405/m1-reference/journal.jsonl"
MARCHES_M1_FLUX = SEANCES / "marches-h100-20261109-1405.flux/seance/m1-reference/journal.jsonl"
IMAGES = pathlib.Path(__file__).resolve().parent / "images"

# Les quatre séances de marches (repérage, développement), dans l'ordre.
S1, S2, S3, S4 = ("marches-h100-20261109-1405", "marches2-h100-20261109-1927",
                  "marches3-h100-20261109-2237", "marches4-h100-20261110-0400")

# Paliers rejetés pour l'instrument seul, mais comptés comme tenus par la note de mesure :
# gabarit à 60/min, « rejeté pour une panne de l'instrument ; toutes les autres conditions tenues »
# (mesures/marches-h100-09-11.md). Le 110/min de la base à 64 séquences, lui, ne compte pas : les robots
# n'ont pas fourni la charge (lot de 8, contre 21 à 100/min ; mesures/marches3-h100-10-11.md).
PALIERS_INSTRUMENT_COMPTES = {(S1, "gabarit"): 60.0}

# L'escalier : (étiquette sur deux lignes, séance, marche dans resume.txt, prédiction (bas, haut), version, nature,
# prédiction donnée en gain sur la référence ?). Prédiction = la dernière écrite avant la mesure (PROTOCOLE.md § 14 ;
# kernel-plan.md 2.6, 2.8, 2.10, 2.12), en clients/h tels qu'écrits (v6 : 3 626 et 3 421, sur la référence prédite de 1 789).
ESCALIER = [
    (("Référence", "vLLM réglé"), S1, "référence", (1789, 1789), "v6", "base", False),
    (("Hôte seul", "200 Gio"), S1, "cache sur l'hôte", (3626, 3626), "v6", "seule", False),
    (("Gabarit seul", "outils figés"), S1, "gabarit", (3421, 3421), "v6", "seule", False),
    (("Gabarit", "+ hôte 400 Gio"), S2, "base", (6549, 6549), "v9", "cumul", False),
    (("Plafond", "64 séquences"), S3, "base", (6545, 6545), "v11", "cumul", False),
    (("Moteur", '"video":0'), S3, "moteur video 0", (6545, 6942), "v11", "cumul", False),
    (("Cache FP8", "écarté"), S3, "cache FP8", (6738, 6738), "v11", "ecartee", False),
    (("MTP", "sans FP8"), S4, "MTP", (9674, 9674), "v13", "cumul", False),
    (("MTP + agent", "allégé"), S4, "agent allégé + MTP", (12706, 12706), "v13", "cumul", False),
]

# Toutes les prédictions écrites avant mesure, ratées comprises (PROTOCOLE.md § 14), dans l'ordre.
# (étiquette, séance, marche, prédiction (bas, haut), version, prédiction donnée en gain sur la référence ?)
PREDICTIONS = [
    ("Référence", S1, "référence", (2461, 2461), "v5", False),
    ("Référence, recalée", S1, "référence", (1789, 1789), "v6", False),
    ("Hôte seul (autre réglage)", S1, "cache sur l'hôte", (2.03, 2.03), "v6", True),
    ("Gabarit seul", S1, "gabarit", (1.91, 1.91), "v6", True),
    ("Gabarit + hôte", S1, "hôte + gabarit", (2.79, 2.79), "v6", True),
    ("Gabarit + hôte 400 Gio", S2, "base", (6549, 6549), "v9", False),
    ("Cache FP8, 32 séquences", S2, "cache FP8", (9089, 9089), "v9", False),
    ("MTP sur FP8, 32 séquences", S2, "MTP", (13731, 13731), "v9", False),
    ("Plafond 64", S3, "base", (6545, 6545), "v11", False),
    ('Moteur "video":0', S3, "moteur video 0", (6545, 6942), "v11", False),
    ("Cache FP8, 64 séquences", S3, "cache FP8", (6738, 6738), "v11", False),
    ("MTP sur FP8, 64 séquences", S3, "MTP", (13316, 13316), "v11", False),
    ("MTP sans FP8", S4, "MTP", (9674, 9674), "v13", False),
    ("Agent allégé seul", S4, "agent allégé", (9737, 9737), "v13", False),
    ("MTP + agent allégé", S4, "agent allégé + MTP", (12706, 12706), "v13", False),
]

LIMITE_PHYSIQUE = 39852      # clients/h, carte parfaite, cache FP8 permis, sans décodage spéculatif (kernel-plan.md 2.13 (3), v14)
LIMITE_PHYSIQUE_MTP = 55831  # la même avec un MTP parfait à 3,41 tokens par pas (P′, PROTOCOLE.md § 1)
RESTE_PREDIT = 17700         # « tout ce qui précède » sur cette carte, ×1,45 sur le cumul (kernel-plan.md 2.13 (3)), prédit
ROTATION_S = 5.5             # temps de réécriture des blocs libres à 33/min, calculé (kernel-plan.md 2.6)
PREFIXE_CACHE = 3520         # préfixe partagé de Gemma servi par le cache (3 545 tokens arrondis au bloc de 16)
SEUIL_S = 10.0               # tour complet p95 (PROTOCOLE.md §7)

# Palette (dataviz, palette de référence, mode clair) et encre du texte.
FOND, ENCRE, ENCRE2, ENCRE3, GRILLE = "#fcfcfb", "#0b0b0b", "#52514e", "#8a8984", "#e4e3df"
BLEU, BLEU_CLAIR, ORANGE, ROUGE = "#2a78d6", "#9cbfe9", "#eb6834", "#e34948"
POLICE = "Helvetica, Arial, sans-serif"
L, H = 1280, 720


# ---------------------------------------------------------------- lecture des journaux

def lire_jsonl(chemin: pathlib.Path) -> list[dict]:
    with open(chemin) as f:
        return [json.loads(l) for l in f if l.strip()]


def centile(xs: list[float], q: float) -> float:
    """Centile par interpolation linéaire ; un tour raccroché vaut l'infini (PROTOCOLE §5)."""
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = q * (len(xs) - 1)
    f, c = math.floor(k), math.ceil(k)
    if math.isinf(xs[c]):
        return float("inf")
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def fenetres(journal: list[dict]) -> list[dict]:
    """Les paliers dont la fenêtre de mesure est complète."""
    p: dict[int, dict] = {}
    for d in journal:
        if d["type"] == "palier":
            w = p.setdefault(d["palier"], {})
            w[d["evenement"]] = d["t"]
            if "debit" in d:
                w["debit"] = d["debit"]
    return [dict(v, palier=k) for k, v in sorted(p.items()) if "fenetre" in v and "fin_fenetre" in v]


def paliers(journal: list[dict]) -> list[dict]:
    """Par palier : clients arrivés pendant la fenêtre, leurs tours, tour p95, réussite et actions graves."""
    prevues = {f"{d['tache']}#{d['graine']}": d for d in journal if d["type"] == "prevue"}
    tours = [d for d in journal if d["type"] == "tour"]
    convs = {d["conv"]: d for d in journal if d["type"] == "conversation"}
    sortie = []
    for w in fenetres(journal):
        a, b = w["fenetre"], w["fin_fenetre"]
        arrives = {c for c, d in prevues.items() if a <= d["prevu"] < b}
        ts = [t for t in tours if t["conv"] in arrives]
        durees = [t["duree"] if t["resultat"] == "ok" else float("inf") for t in ts]
        cs = [convs[c] for c in arrives if c in convs]
        sortie.append({
            "debit_min": w["debit"], "clients": len(arrives), "tours": len(ts),
            "tour_p95_s": centile(durees, 0.95), "tour_p50_s": centile(durees, 0.50),
            "conversations_journal": len(cs), "non_finies_journal": len(arrives) - len(cs),
            "reussies": sum(bool(c["reussie"]) for c in cs), "graves": sum(c["graves"] or 0 for c in cs),
            "raccrochees": sum(c["resultat"] != "finie" for c in cs),
        })
    return sortie


def survie_cache(journal: list[dict]) -> list[dict]:
    """Premier appel de chaque tour suivant : écart depuis la fin du tour d'avant, et cache gardé ou non."""
    fin = {(t["conv"], t["tour"]): t["fin"] for t in journal if t["type"] == "tour"}
    res = []
    for w in fenetres(journal):
        a, b = w["fenetre"], w["fin_fenetre"]
        ecarts, gardes, intra = [], 0, [0, 0]
        for x in journal:
            if x["type"] != "appel" or x["statut"] != "ok" or not (a <= x["prevu"] < b):
                continue
            garde = x["tokens_cache"] > PREFIXE_CACHE + 64   # plus que le préfixe partagé : la conversation a survécu
            if x["rang"] == 0 and x["tour"] >= 1 and (x["conv"], x["tour"] - 1) in fin:
                ecarts.append(x["envoi"] - fin[(x["conv"], x["tour"] - 1)])
                gardes += garde
            elif x["rang"] >= 1:
                intra[0] += 1
                intra[1] += garde
        res.append({"debit_min": w["debit"], "ecarts_s": ecarts, "tours_suivants": len(ecarts), "gardes": gardes,
                    "perdus_pct": 100 - 100 * gardes / max(1, len(ecarts)),
                    "ecart_median_s": statistics.median(ecarts) if ecarts else float("nan"),
                    "intra_tour_gardes_pct": 100 * intra[1] / max(1, intra[0])})
    return res


def sondes(journal: list[dict]) -> dict:
    """Moyennes des sondes de vLLM et de la carte sur chaque fenêtre, et séries pour la chronologie."""
    v = [d for d in journal if d["type"] == "sonde" and d["src"] == "vllm"]
    c = [d for d in journal if d["type"] == "sonde" and d["src"] == "carte"]
    par = []
    for w in fenetres(journal):
        a, b = w["fenetre"], w["fin_fenetre"]
        vv = [d for d in v if a <= d["t"] < b]
        cc = [d for d in c if a <= d["t"] < b]
        dt = vv[-1]["t"] - vv[0]["t"]
        par.append({
            "debit_min": w["debit"],
            "tokens_entree_s": (vv[-1]["tokens_entree"] - vv[0]["tokens_entree"]) / dt,
            "tokens_generes_s": (vv[-1]["tokens_generes"] - vv[0]["tokens_generes"]) / dt,
            "cache_prefixe_pct": 100 * (vv[-1]["prefix_trouves"] - vv[0]["prefix_trouves"]) / (vv[-1]["prefix_requetes"] - vv[0]["prefix_requetes"]),
            "en_cours": statistics.mean(d["running"] for d in vv), "en_attente": statistics.mean(d["waiting"] for d in vv),
            "cache_kv_pct": 100 * statistics.mean(d["kv"] for d in vv), "cache_kv_max_pct": 100 * max(d["kv"] for d in vv),
            "calcul_pct": statistics.mean(d["util_calcul"] for d in cc), "puissance_w": statistics.mean(d["puissance_w"] for d in cc),
        })
    return {"par_palier": par, "vllm": v, "carte": c, "fenetres": fenetres(journal)}


def balayage() -> list[dict]:
    res = []
    for d in sorted(glob.glob(str(REPERAGE / "balayage" / "mbt*-mns*"))):
        nom = os.path.basename(d)
        mbt, mns = (int(x) for x in nom.replace("mbt", "").split("-mns"))
        f = pathlib.Path(d) / "bench.json"
        if f.exists():
            b = json.loads(f.read_text())
            res.append({"mbt": mbt, "mns": mns, "req_s": b["request_throughput"], "ttft_p99_ms": b["p99_ttft_ms"],
                        "tpot_median_ms": b["median_tpot_ms"], "demarre": True})
        else:
            res.append({"mbt": mbt, "mns": mns, "demarre": False})
    return sorted(res, key=lambda r: (r["mbt"], r["mns"]))


def lire_resume(seance: str) -> dict:
    """resume.txt d'une séance : par marche, la limite écrite par l'analyse et ses paliers (lecture seule)."""
    marches: dict[str, dict] = {}
    courante = None
    for l in (SEANCES / seance / "resume.txt").read_text().splitlines():
        m = re.match(r"== (.+?) : limite (\S+) clients/h \((.*?)\)", l)
        if m:
            nom, lim, methode = m.groups()
            courante = marches[nom] = {"limite": None if lim == "None" else float(lim), "methode": methode, "paliers": []}
            continue
        m = re.match(r"  (\d+(?:\.\d+)?)/min : (\d+) clients, tour p95 (\S+) s, (validé|rejeté)(?: \((.*?)\))?", l)
        if m and courante is not None:
            courante["paliers"].append({"debit": float(m[1]), "clients": int(m[2]), "p95": float(m[3]),
                                        "valide": m[4] == "validé", "raisons": m[5] or ""})
            continue
        courante = None
    return marches


def limite_mesuree(seance: str, marche: str, resumes: dict) -> tuple[float, str]:
    """(clients/h, sens) : « = » limite interpolée ; « ≥ » non atteinte (plus haut palier tenu) ; « ≤ » sous le premier palier."""
    r = resumes[seance][marche]
    if r["limite"] is not None:
        return r["limite"], "="
    if r["methode"].startswith("en deçà"):
        return 60 * min(p["debit"] for p in r["paliers"]), "≤"
    tenus = [p["debit"] for p in r["paliers"] if p["valide"]]
    compte = PALIERS_INSTRUMENT_COMPTES.get((seance, marche))
    if compte:
        tenus.append(compte)
    return 60 * max(tenus), "≥"


# ---------------------------------------------------------------- SVG à la main

def t(x, y, s, taille=22, couleur=ENCRE, ancre="start", gras=False):
    poids = ' font-weight="700"' if gras else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{POLICE}" font-size="{taille}" fill="{couleur}" '
            f'text-anchor="{ancre}"{poids}>{escape(str(s))}</text>')


def ligne(x1, y1, x2, y2, couleur=GRILLE, ep=1.5, tirets=None):
    d = f' stroke-dasharray="{tirets}"' if tirets else ""
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{couleur}" stroke-width="{ep}"{d}/>'


def barre(x, y_haut, largeur, y_bas, couleur, creuse=False):
    """Barre arrondie (4 px) en haut, posée sur la ligne de base ; creuse = prédite (contour en tirets)."""
    h = max(0.0, y_bas - y_haut)
    r = min(4.0, h / 2, largeur / 2)
    chemin = (f"M{x:.1f},{y_bas:.1f} L{x:.1f},{y_haut + r:.1f} Q{x:.1f},{y_haut:.1f} {x + r:.1f},{y_haut:.1f} "
              f"L{x + largeur - r:.1f},{y_haut:.1f} Q{x + largeur:.1f},{y_haut:.1f} {x + largeur:.1f},{y_haut + r:.1f} "
              f"L{x + largeur:.1f},{y_bas:.1f} Z")
    if creuse:
        return f'<path d="{chemin}" fill="{FOND}" stroke="{couleur}" stroke-width="3" stroke-dasharray="10 6"/>'
    return f'<path d="{chemin}" fill="{couleur}"/>'


def rond(x, y, couleur, r=9, creux=False):
    if creux:
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{FOND}" stroke="{couleur}" stroke-width="3"/>'
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{couleur}" stroke="{FOND}" stroke-width="2"/>'


def cadre(titre, sous_titre, source, corps):
    """Image 1280 x 720, centrée dans un carré 1280 x 1280 (Quick Look rend un carré, `sips` rogne au centre)."""
    haut = t(64, 72, titre, 40, ENCRE, gras=True) + t(64, 114, sous_titre, 24, ENCRE2) + t(64, 694, source, 16, ENCRE3)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{L}" height="{L}" viewBox="0 0 {L} {L}">'
            f'<rect width="{L}" height="{L}" fill="{FOND}"/><g transform="translate(0,{(L - H) // 2})">'
            f'{haut}{corps}</g></svg>')


def fmt(n, dec=0):
    s = f"{n:,.{dec}f}".replace(",", " ").replace(".", ",")
    return s


def axe_y(x0, x1, y_de, graduations, unite=""):
    out = []
    for v in graduations:
        y = y_de(v)
        out.append(ligne(x0, y, x1, y, GRILLE, 1))
        out.append(t(x0 - 12, y + 7, f"{fmt(v)}{unite}", 20, ENCRE3, "end"))
    return "".join(out)


# ---------------------------------------------------------------- les graphiques

def g_choix_modele(resume: dict) -> tuple[str, dict]:
    g, m = resume["gemma"], resume["mistral"]
    ch = {
        "gemma_reussite": g["calme"]["reussite"]["total"], "mistral_reussite": m["calme"]["reussite"]["total"],
        "gemma_graves": g["calme"]["graves"], "mistral_graves": m["calme"]["graves"],
        "gemma_ms_par_token": g["sante"]["median_tpot_ms"], "mistral_ms_par_token": m["sante"]["median_tpot_ms"],
    }
    panneaux = [
        ("Dossiers bien traités (sur 20)", [int(ch["gemma_reussite"].split("/")[0]), int(ch["mistral_reussite"].split("/")[0])], 20, "{}"),
        ("Actions graves", [ch["gemma_graves"], ch["mistral_graves"]], 4, "{}"),
        ("Temps par mot écrit (ms par token)", [ch["gemma_ms_par_token"], ch["mistral_ms_par_token"]], 45, "{:.0f} ms"),
    ]
    corps = []
    y_bas, y_haut = 560, 230
    for i, (nom, vals, vmax, f) in enumerate(panneaux):
        x0 = 90 + i * 390
        corps.append(t(x0, 190, nom, 22, ENCRE2, gras=True))
        corps.append(ligne(x0, y_bas, x0 + 330, y_bas, ENCRE3, 1.5))
        for j, (v, coul, qui) in enumerate(zip(vals, (BLEU, ORANGE), ("Gemma 4 31B", "Mistral Small 3.2"))):
            x = x0 + 30 + j * 160
            yh = y_bas - (y_bas - y_haut) * v / vmax
            corps.append(barre(x, yh, 110, y_bas, coul))
            corps.append(t(x + 55, yh - 12, f.format(v), 30, ENCRE, "middle", gras=True))
            corps.append(t(x + 55, y_bas + 32, qui.split(" ")[0], 22, ENCRE, "middle"))
            corps.append(t(x + 55, y_bas + 58, " ".join(qui.split(" ")[1:]), 18, ENCRE3, "middle"))
    svg = cadre("Le modèle fiable est le plus lent",
                "Même banc, même H100, 20 conversations chacun, 2 à la fois",
                "Source : essai-h100-20261109-0657/resume.json (réussite au calme, actions graves ; temps par token : vllm bench serve à 2 req/s)",
                "".join(corps))
    return svg, ch


def g_balayage(bal: list[dict]) -> tuple[str, dict]:
    x0, x1, y_bas, y_haut = 140, 1220, 560, 170
    vmax = 12
    y_de = lambda v: y_bas - (y_bas - y_haut) * v / vmax
    corps = [axe_y(x0, x1, y_de, [0, 2, 4, 6, 8, 10, 12])]
    corps.append(t(x0, 150, "requêtes servies par seconde", 20, ENCRE3))
    largeur = (x1 - x0) / len(bal)
    meilleur = max((r for r in bal if r["demarre"]), key=lambda r: r["req_s"])
    for i, r in enumerate(bal):
        xc = x0 + largeur * (i + 0.5)
        if r["demarre"]:
            coul = BLEU if r is meilleur else "#9cbfe9"
            corps.append(barre(xc - 40, y_de(r["req_s"]), 80, y_bas, coul))
            corps.append(t(xc, y_de(r["req_s"]) - 12, fmt(r["req_s"], 1), 24, ENCRE, "middle", gras=r is meilleur))
        else:
            corps.append(t(xc, y_bas - 20, "ne démarre", 18, ENCRE3, "middle"))
            corps.append(t(xc, y_bas - 0, "pas", 18, ENCRE3, "middle"))
        corps.append(t(xc, y_bas + 30, f"{r['mbt']}", 20, ENCRE, "middle"))
        corps.append(t(xc, y_bas + 54, f"{r['mns']} séq.", 18, ENCRE3, "middle"))
    corps.append(t(x0 - 12, y_bas + 30, "lot", 18, ENCRE3, "end"))
    svg = cadre("Neuf réglages, un gagnant : 4 096 et 32",
                "Tokens par lot et séquences à la fois ; profil réel de Gemma, 320 requêtes ; à 2 048, vLLM refuse de démarrer",
                "Source : reperage-h100-20261109-0759/balayage/*/bench.json (vllm bench serve)",
                "".join(corps))
    return svg, {"balayage": bal, "retenu": f"{meilleur['mbt']} et {meilleur['mns']}"}


def g_premier_chiffre(ref: list[dict], esc: list[dict]) -> tuple[str, dict]:
    """Tour p95 contre débit : la référence (provisoire) et le repérage ; seuil 10 s ; patience 30 s."""
    x0, x1, y_bas, y_haut = 140, 1200, 590, 170
    dmin, dmax, vmax = 20, 44, 32
    x_de = lambda d: x0 + (x1 - x0) * (d - dmin) / (dmax - dmin)
    y_de = lambda v: y_bas - (y_bas - y_haut) * min(v, vmax) / vmax
    corps = [axe_y(x0, x1, y_de, [0, 5, 10, 15, 20, 25, 30], " s")]
    for d in (20, 24, 28, 32, 36, 40, 44):
        corps.append(t(x_de(d), y_bas + 32, f"{d}", 20, ENCRE3, "middle"))
    corps.append(t((x0 + x1) / 2, y_bas + 62, "clients qui arrivent par minute", 20, ENCRE2, "middle"))
    corps.append(t(x0, 150, "tour complet, 95e centile", 20, ENCRE3))
    corps.append(ligne(x0, y_de(SEUIL_S), x1, y_de(SEUIL_S), ENCRE2, 2, "8 6"))
    corps.append(t(x1, y_de(SEUIL_S) - 10, "seuil : 10 s", 20, ENCRE2, "end"))
    corps.append(ligne(x0, y_de(30), x1, y_de(30), GRILLE, 2, "2 6"))
    corps.append(t(x0 + 10, y_de(30) - 10, "patience du client : 30 s, puis il raccroche", 18, ENCRE3))
    pts = [(p["debit_min"], p["tour_p95_s"], True) for p in ref] + [(p["debit_min"], p["tour_p95_s"], False) for p in esc]
    pts.sort()
    chemin = " ".join(f"{'M' if i == 0 else 'L'}{x_de(d):.1f},{y_de(v if math.isfinite(v) else 30):.1f}" for i, (d, v, _) in enumerate(pts))
    corps.append(f'<path d="{chemin}" fill="none" stroke="{BLEU}" stroke-width="2"/>')
    for d, v, prov in pts:
        yy = y_de(v if math.isfinite(v) else 30)
        corps.append(rond(x_de(d), yy, BLEU, 10, creux=prov))
        lab = f"{fmt(v, 1)} s" if math.isfinite(v) else "≥ 30 s"
        corps.append(t(x_de(d) + 16, yy - 14, lab, 22, ENCRE, gras=True))
    # Interpolation du débit où le tour p95 atteint 10 s, entre les deux paliers qui l'encadrent.
    limite = None
    for (d1, v1, _), (d2, v2, _) in zip(pts, pts[1:]):
        if math.isfinite(v1) and math.isfinite(v2) and v1 <= SEUIL_S < v2:
            limite = d1 + (d2 - d1) * (SEUIL_S - v1) / (v2 - v1)
    if limite:
        corps.append(ligne(x_de(limite), y_de(SEUIL_S), x_de(limite), y_bas, BLEU, 2, "4 4"))
        corps.append(t(x_de(limite) - 10, y_bas - 16, f"≈ {fmt(limite, 1)} /min, soit {fmt(round(limite * 60, -1))} clients/h", 22, ENCRE, "end", gras=True))
    corps.append(rond(760, 144 - 6, BLEU, 8, creux=True) + t(776, 144, "référence, 09/11 après-midi", 18, ENCRE2))
    corps.append(rond(1040, 144 - 6, BLEU, 8) + t(1056, 144, "repérage, matin", 18, ENCRE2))
    svg = cadre("Une H100, un agent Gemma : le premier chiffre",
                "Au-delà de 10 s pour 5 % des réponses, le service ne tient plus",
                "Sources : marches-h100-20261109-1405/m1-reference (24 et 28/min, copie finale) ; reperage-h100-20261109-0759/escalier (33 et 41/min)",
                "".join(corps))
    return svg, {"points": pts, "limite_min": limite, "limite_h": limite * 60 if limite else None}


def g_qualite(resume: dict, ref: list[dict], esc: list[dict]) -> tuple[str, dict]:
    """Part des clients bien servis : au calme, puis sous charge (clients arrivés pendant la fenêtre)."""
    g = resume["gemma"]["calme"]
    lignes = [("au calme, 2 à la fois", 19, 20, g["graves"], False)]
    for p in ref:
        lignes.append((f"{int(p['debit_min'])} clients/min", p["reussies"], p["clients"], p["graves"], True))
    for p in esc:
        lignes.append((f"{int(p['debit_min'])} clients/min", p["reussies"], p["clients"], p["graves"], False))
    x0, x1 = 420, 1080
    corps = [t(x0, 170, "part des clients bien servis", 20, ENCRE3)]
    for v in (0, 25, 50, 75, 100):
        x = x0 + (x1 - x0) * v / 100
        corps.append(ligne(x, 180, x, 600, GRILLE, 1))
        corps.append(t(x, 625, f"{v} %", 18, ENCRE3, "middle"))
    hb = 70
    for i, (nom, ok, n, graves, prov) in enumerate(lignes):
        y = 200 + i * (hb + 12)
        pct = 100 * ok / n
        corps.append(t(x0 - 16, y + hb / 2 + 8, nom + (" *" if prov else ""), 22, ENCRE, "end"))
        larg = (x1 - x0) * pct / 100
        corps.append(f'<rect x="{x0}" y="{y}" width="{larg:.1f}" height="{hb}" rx="4" fill="{BLEU}"/>')
        corps.append(t(x0 + larg + 12, y + hb / 2 - 2, f"{fmt(pct)} %", 24, ENCRE, gras=True))
        corps.append(t(x0 + larg + 12, y + hb / 2 + 24, f"{ok}/{n} ; {graves} grave{'s' if graves > 1 else ''}", 18, ENCRE2))
    corps.append(t(64, 656, "* référence du 09/11 après-midi ; sans étoile : repérage du matin. Un client qui raccroche, ou dont la fin n'est pas au journal, compte comme raté.", 16, ENCRE3))
    svg = cadre("Tant que la carte suit, la qualité tient",
                "Puis les clients raccrochent : c'est par là que la qualité se perd sous charge",
                "Sources : essai-h100-20261109-0657/resume.json ; marches-h100-20261109-1405 (m1-reference) ; reperage-h100-20261109-0759/escalier",
                "".join(corps))
    return svg, {"lignes": lignes}


def g_lit_ecrit(son: dict) -> tuple[str, dict]:
    p = son["par_palier"][0]
    entree, sortie = p["tokens_entree_s"], p["tokens_generes_s"]
    x0, x1 = 360, 1180
    corps = []
    neufs = entree * (1 - p["cache_prefixe_pct"] / 100)
    for i, (nom, v, coul) in enumerate((("reçus", entree, "#9cbfe9"), ("dont recalculés", neufs, BLEU), ("écrits", sortie, ORANGE))):
        y = 180 + i * 140
        larg = max(3.0, (x1 - x0) * v / entree)
        corps.append(t(x0 - 20, y + 60, nom, 26, ENCRE, "end"))
        corps.append(f'<rect x="{x0}" y="{y}" width="{larg:.1f}" height="100" rx="4" fill="{coul}"/>')
        dedans = larg > 400
        corps.append(t(x0 + larg - 16 if dedans else x0 + larg + 16, y + 64, f"{fmt(v)} tokens/s", 30, ENCRE, "end" if dedans else "start", gras=True))
    corps.append(t(x0, 610, f"Reçus : {fmt(entree / sortie)} fois plus qu'écrits ; recalculés : {fmt(neufs / sortie)} fois plus. Calcul à {fmt(p['calcul_pct'])} %, {fmt(p['puissance_w'])} W.", 24, ENCRE2))
    svg = cadre("Ce qui étouffe la carte : relire, pas écrire",
                f"Tokens par seconde à {int(p['debit_min'])} clients/min ; recalculés = hors cache de préfixe",
                "Source : reperage-h100-20261109-0759/escalier/journal.jsonl (sondes vLLM et nvidia-smi)",
                "".join(corps))
    return svg, {"entree_s": entree, "recalcules_s": neufs, "generes_s": sortie, "rapport": entree / sortie, "calcul_pct": p["calcul_pct"], "puissance_w": p["puissance_w"]}


def g_memoire(surv: dict) -> tuple[str, dict]:
    ecarts = surv["ecarts_s"]
    x0, x1, y_bas, y_haut = 140, 1200, 560, 190
    pas, xmax = 5, 80
    bacs = [0] * (xmax // pas)
    for e in ecarts:
        bacs[min(int(e // pas), len(bacs) - 1)] += 1
    vmax = max(bacs) * 1.15
    x_de = lambda s: x0 + (x1 - x0) * s / xmax
    y_de = lambda v: y_bas - (y_bas - y_haut) * v / vmax
    corps = [ligne(x0, y_bas, x1, y_bas, ENCRE3, 1.5)]
    for i, n in enumerate(bacs):
        corps.append(barre(x_de(i * pas) + 1, y_de(n), (x1 - x0) / len(bacs) - 2, y_bas, BLEU))
    for s in range(0, xmax, 10):
        corps.append(t(x_de(s), y_bas + 30, f"{s} s", 20, ENCRE3, "middle"))
    corps.append(t(x_de(xmax), y_bas + 30, "75 s et +", 18, ENCRE3, "end"))
    corps.append(t((x0 + x1) / 2, y_bas + 60, "temps entre la réponse de l'agent et le message suivant du client (réflexion, lecture, frappe)", 20, ENCRE2, "middle"))
    corps.append(f'<rect x="{x0}" y="{y_haut - 20}" width="{x_de(ROTATION_S) - x0:.1f}" height="{y_bas - y_haut + 20}" fill="{ORANGE}" opacity="0.18"/>')
    corps.append(ligne(x_de(ROTATION_S), y_haut - 20, x_de(ROTATION_S), y_bas, ORANGE, 3))
    corps.append(t(x_de(ROTATION_S) + 12, y_haut + 4, f"en {fmt(ROTATION_S, 1)} s, vLLM a déjà réécrit sa mémoire libre (calcul)", 22, ENCRE, gras=True))
    med = surv["ecart_median_s"]
    corps.append(ligne(x_de(med), y_haut + 10, x_de(med), y_bas, ENCRE2, 2, "6 5"))
    corps.append(t(x_de(med) - 10, y_haut + 30, f"médiane : {fmt(med, 1)} s", 22, ENCRE2, "end"))
    corps.append(t(x_de(46), y_haut + 90, f"{fmt(surv['perdus_pct'], 1)} % des tours suivants", 26, ENCRE, gras=True))
    corps.append(t(x_de(46), y_haut + 122, "repartent de zéro", 26, ENCRE, gras=True))
    corps.append(t(x_de(46), y_haut + 154, f"({surv['tours_suivants'] - surv['gardes']} sur {surv['tours_suivants']} : contexte recalculé)", 20, ENCRE2))
    svg = cadre("Pendant que le client réfléchit, la carte oublie",
                f"À {int(surv['debit_min'])} clients par minute : la mémoire de la conversation ne survit pas à la réflexion",
                "Source : reperage-h100-20261109-0759/escalier/journal.jsonl ; rotation de 5,5 s calculée dans banc/kernel-plan.md, section 2.6",
                "".join(corps))
    return svg, {k: v for k, v in surv.items() if k != "ecarts_s"}


def g_chronologie(son: dict) -> tuple[str, dict]:
    """Trois petits graphiques empilés, un axe chacun : requêtes en cours, cache KV occupé, puissance."""
    v, c, fen = son["vllm"], son["carte"], son["fenetres"]
    tmax = max(d["t"] for d in v)
    x0, x1 = 300, 1220
    x_de = lambda s: x0 + (x1 - x0) * s / tmax
    series = [
        ("requêtes en cours", [(d["t"], d["running"]) for d in v], 40, ""),  # plafonne à 32 (--max-num-seqs)
        ("cache KV occupé", [(d["t"], 100 * d["kv"]) for d in v], 100, " %"),
        ("puissance de la carte", [(d["t"], d["puissance_w"]) for d in c], 700, " W"),
    ]
    corps = []
    for i, (nom, pts, vmax, u) in enumerate(series):
        yb, yh = 290 + i * 130, 190 + i * 130
        y_de = lambda val, yb=yb, yh=yh, vmax=vmax: yb - (yb - yh) * min(val, vmax) / vmax
        corps.append(ligne(x0, yb, x1, yb, ENCRE3, 1))
        corps.append(t(x0 - 14, yh + 24, nom, 20, ENCRE, "end"))
        corps.append(t(x0 - 14, yb, f"0 à {fmt(vmax)}{u}", 16, ENCRE3, "end"))
        # moyenne glissante de 10 points pour lisser la sonde
        lisse = []
        for k in range(len(pts)):
            fen_k = pts[max(0, k - 5):k + 5]
            lisse.append((pts[k][0], sum(p[1] for p in fen_k) / len(fen_k)))
        chemin = " ".join(f"{'M' if k == 0 else 'L'}{x_de(tt):.1f},{y_de(val):.1f}" for k, (tt, val) in enumerate(lisse[::3]))
        corps.append(f'<path d="{chemin}" fill="none" stroke="{BLEU}" stroke-width="2"/>')
    for w in fen:
        corps.append(f'<rect x="{x_de(w["fenetre"]):.1f}" y="180" width="{x_de(w["fin_fenetre"]) - x_de(w["fenetre"]):.1f}" height="380" fill="{ENCRE3}" opacity="0.08"/>')
        corps.append(t((x_de(w["fenetre"]) + x_de(w["fin_fenetre"])) / 2, 600, f"mesure à {int(w['debit'])} /min", 20, ENCRE2, "middle"))
    corps.append(t(x1, 572, "49/min : journal perdu", 16, ENCRE3, "end"))
    corps.append(t(x_de(fen[-1]["fenetre"]) + 8, 182, "plafond : 32 à la fois", 16, ENCRE2))
    for s in range(0, int(tmax) + 1, 300):
        corps.append(t(x_de(s), 630, f"{s // 60} min", 16, ENCRE3, "middle"))
    svg = cadre("La carte pendant l'escalier",
                "Plus de clients : la file s'allonge, la mémoire se remplit, la puissance monte",
                "Source : reperage-h100-20261109-0759/escalier/journal.jsonl (sondes chaque seconde ; journal copié jusqu'à t = 31 min)",
                "".join(corps))
    return svg, {"duree_min": tmax / 60}


def fleche(x, y, sens, couleur, longueur=34):
    """Petite flèche horizontale (sens +1 vers la droite, −1 vers la gauche) : une borne, pas une valeur."""
    x2 = x + sens * longueur
    pointe = f"{x2:.1f},{y:.1f} {x2 - sens * 9:.1f},{y - 6:.1f} {x2 - sens * 9:.1f},{y + 6:.1f}"
    return ligne(x, y, x2 - sens * 4, y, couleur, 2.5) + f'<polygon points="{pointe}" fill="{couleur}"/>'


def g_escalier(resumes: dict) -> tuple[str, dict]:
    """Une barre par marche (mesurée au repérage), la prédiction écrite avant en tirets, le FP8 en rouge."""
    ref = limite_mesuree(S1, "référence", resumes)[0]
    x0, x1, y_bas, y_haut = 130, 1240, 530, 200
    vmax = 14000
    y_de = lambda v: y_bas - (y_bas - y_haut) * min(v, vmax) / vmax
    corps = [axe_y(x0, x1, y_de, [0, 2000, 4000, 6000, 8000, 10000, 12000, 14000])]
    corps.append(t(x0, 182, "clients par heure sous le seuil de 10 s", 18, ENCRE3))
    larg = (x1 - x0) / len(ESCALIER)
    lb = 72
    sortie = []
    for i, (noms, seance, marche, (pb, ph), version, nature, en_gain) in enumerate(ESCALIER):
        val, sens = limite_mesuree(seance, marche, resumes)
        if en_gain:
            pb, ph = pb * ref, ph * ref
        xc = x0 + larg * (i + 0.5)
        coul = ROUGE if nature == "ecartee" else BLEU_CLAIR if nature == "seule" else BLEU
        corps.append(barre(xc - lb / 2, y_de(val), lb, y_bas, coul))
        if sens == "≥":   # limite non atteinte : la vraie barre est plus haute
            corps.append(f'<polygon points="{xc:.1f},{y_de(val) - 16:.1f} {xc - 10:.1f},{y_de(val) - 4:.1f} '
                         f'{xc + 10:.1f},{y_de(val) - 4:.1f}" fill="{coul}"/>')
        # La prédiction, en tirets par-dessus : contour jusqu'au bas de la fourchette, bande jusqu'au haut.
        corps.append(f'<path d="M{xc - lb / 2 - 6:.1f},{y_bas:.1f} L{xc - lb / 2 - 6:.1f},{y_de(pb):.1f} '
                     f'L{xc + lb / 2 + 6:.1f},{y_de(pb):.1f} L{xc + lb / 2 + 6:.1f},{y_bas:.1f}" fill="none" '
                     f'stroke="{ENCRE2}" stroke-width="2" stroke-dasharray="7 5"/>')
        if ph > pb:
            corps.append(f'<rect x="{xc - lb / 2 - 6:.1f}" y="{y_de(ph):.1f}" width="{lb + 12}" height="{y_de(pb) - y_de(ph):.1f}" '
                         f'fill="{ENCRE3}" opacity="0.15" stroke="{ENCRE2}" stroke-width="1.5" stroke-dasharray="4 4"/>')
        haut = min(y_de(val) - (18 if sens == "≥" else 0), y_de(ph))
        signe = "" if sens == "=" else sens + " "
        corps.append(t(xc, haut - 34, f"{signe}{fmt(round(val))}", 21, ENCRE, "middle", gras=True))
        if nature == "ecartee":   # le FP8 se juge contre la marche sur laquelle il est posé (le moteur)
            gain = f"{fmt(100 * (val / limite_mesuree(S3, 'moteur video 0', resumes)[0] - 1))} %".replace("-", "−")
        else:
            gain = f"×{fmt(val / ref, 2)}"
        corps.append(t(xc, haut - 12, "" if nature == "base" else gain, 17,
                       ROUGE if nature == "ecartee" else ENCRE2, "middle", gras=nature == "ecartee"))
        corps.append(t(xc, y_bas + 26, noms[0], 17, ENCRE, "middle"))
        corps.append(t(xc, y_bas + 47, noms[1], 15, ENCRE3, "middle"))
        corps.append(t(xc, y_bas + 66, f"prédit {fmt(round(pb, -1))}" + (f" à {fmt(round(ph, -1))}" if ph > pb else "")
                       + f" ({version})", 12, ENCRE3, "middle"))
        sortie.append({"marche": " ".join(noms), "mesure": round(val), "sens": sens, "gain": round(val / ref, 2),
                       "predit": (round(pb), round(ph)), "version": version})
    # Légende.
    lx = 480
    corps.append(f'<rect x="{lx}" y="168" width="18" height="18" rx="3" fill="{BLEU}"/>' + t(lx + 26, 183, "mesuré (repérage)", 16, ENCRE2))
    corps.append(f'<rect x="{lx + 178}" y="168" width="18" height="18" rx="3" fill="none" stroke="{ENCRE2}" stroke-width="2" stroke-dasharray="5 3"/>'
                 + t(lx + 204, 183, "prédit avant la mesure", 16, ENCRE2))
    corps.append(f'<rect x="{lx + 392}" y="168" width="18" height="18" rx="3" fill="{BLEU_CLAIR}"/>' + t(lx + 418, 183, "seule", 16, ENCRE2))
    corps.append(f'<rect x="{lx + 478}" y="168" width="18" height="18" rx="3" fill="{ROUGE}"/>' + t(lx + 504, 183, "plus lent", 16, ENCRE2))
    corps.append(t(64, 664, f"Repérage, une machine, tâches de développement : pas le chiffre officiel. ▲ et « ≥ » : limite non atteinte (plus haut palier tenu). "
                   f"Gains sur la référence mesurée ({fmt(round(ref))}/h).", 14, ENCRE3))
    final = limite_mesuree(*ESCALIER[-1][1:3], resumes)[0]
    svg = cadre("L'escalier mesuré : ×7 sur une seule H100",
                f"Chaque marche prédite, puis mesurée ; au bout, {fmt(round(final))} clients/h, {fmt(100 * final / LIMITE_PHYSIQUE)} % de la limite physique calculée",
                "Sources : resume.txt des séances marches (09 et 10/11) ; prédictions : banc/kernel-plan.md 2.6 à 2.12 et PROTOCOLE.md § 14",
                "".join(corps))
    return svg, {"escalier": sortie}


def g_predictions(resumes: dict) -> tuple[str, dict]:
    """Toutes les prédictions écrites avant mesure : écart à la mesure, ratées comprises (PROTOCOLE.md § 14)."""
    ref = limite_mesuree(S1, "référence", resumes)[0]
    emin, emax = -20, 60
    x0, x1 = 430, 960
    x_de = lambda e: x0 + (x1 - x0) * (max(emin, min(emax, e)) - emin) / (emax - emin)
    y0, pas = 182, 28.5
    yb = y0 + pas * (len(PREDICTIONS) - 0.5)
    corps = [f'<rect x="{x_de(-10):.1f}" y="{y0 - 16}" width="{x_de(10) - x_de(-10):.1f}" height="{yb - y0 + 16:.1f}" fill="{BLEU}" opacity="0.08"/>']
    for e in range(emin, emax + 1, 10):
        corps.append(ligne(x_de(e), y0 - 16, x_de(e), yb, ENCRE3 if e == 0 else GRILLE, 1.5 if e == 0 else 1))
        corps.append(t(x_de(e), yb + 24, f"{'+' if e > 0 else ''}{e} %", 16, ENCRE3, "middle"))
    corps.append(t((x0 + x1) / 2, yb + 48, "écart de la prédiction à la mesure (prédit ÷ mesuré − 1)", 16, ENCRE2, "middle"))
    corps.append(t(x_de(0), y0 - 24, "à 10 % près", 14, BLEU, "middle"))
    sortie = []
    for i, (nom, seance, marche, (pb, ph), version, en_gain) in enumerate(PREDICTIONS):
        y = y0 + i * pas
        val, sens = limite_mesuree(seance, marche, resumes)
        m = val / ref if en_gain else val
        eb, eh = 100 * (pb / m - 1), 100 * (ph / m - 1)
        # Mesure « ≥ » : l'écart est au plus celui-ci ; mesure « ≤ » : au moins.
        sens_e = {"=": "=", "≥": "≤", "≤": "≥"}[sens]
        if sens_e == "=":
            coul = BLEU if max(abs(round(eb)), abs(round(eh))) <= 10 else ORANGE
        elif sens_e == "≥":
            coul = ORANGE if round(eb) > 10 else ENCRE3
        else:
            coul = ORANGE if round(eh) < -10 else ENCRE3
        corps.append(t(x0 - 14, y + 6, f"{nom} ({version})", 16, ENCRE, "end"))
        if ph > pb:
            corps.append(ligne(x_de(eb), y, x_de(eh), y, coul, 4))
            corps.append(rond(x_de(eb), y, coul, 6) + rond(x_de(eh), y, coul, 6))
        else:
            corps.append(rond(x_de(eb), y, coul, 7, creux=sens_e != "="))
            if sens_e != "=":
                corps.append(fleche(x_de(eb) + (8 if sens_e == "≥" else -8), y, 1 if sens_e == "≥" else -1, coul))
        signe = lambda e: "+" if e > 0 else "−" if round(e) < 0 else ""
        lab = f"{signe(eb)}{fmt(abs(eb))}" + (f" à {signe(eh)}{fmt(abs(eh))}" if ph > pb else "") + " %"
        lab = ("" if sens_e == "=" else ("au moins " if sens_e == "≥" else "au plus ")) + lab
        xl = x_de(eh) + 14 if sens_e != "≥" else x_de(eb) + 52
        if sens_e == "≤":
            xl = x_de(eb) + 14
        corps.append(t(xl, y + 5, lab, 14, coul if coul != ENCRE3 else ENCRE2))
        if en_gain:
            detail = f"×{fmt(pb, 2)} prédit ; {'' if sens == '=' else sens + ' '}×{fmt(m, 2)} mesuré"
        else:
            detail = (f"{fmt(round(pb))}" + (f" à {fmt(round(ph))}" if ph > pb else "")
                      + f" prédit ; {'' if sens == '=' else sens + ' '}{fmt(round(m))} mesuré")
        corps.append(t(1240, y + 5, detail, 14, ENCRE3, "end"))
        sortie.append({"prediction": f"{nom} ({version})", "ecart_pct": (round(eb, 1), round(eh, 1)), "sens": sens_e,
                       "verdict": {BLEU: "à 10 % près", ORANGE: "ratée", ENCRE3: "borne"}[coul]})
    corps.append(t(64, 664, "Plein : écart mesuré. Creux et flèche : borne (limite non atteinte, ou dépassée dès le premier palier). "
                   "Orange : plus de 10 % d'écart. Hôte seul : prédit pour 400 Gio, joué à 200.", 14, ENCRE3))
    n = {v: sum(s["verdict"] == v for s in sortie) for v in ("à 10 % près", "ratée", "borne")}
    svg = cadre("Nos prédictions contre les mesures",
                f"Toutes écrites avant la mesure : {n['à 10 % près']} à 10 % près, {n['ratée']} ratées de plus de 10 %, "
                f"{n['borne']} encore ouvertes",
                "Sources : banc/PROTOCOLE.md § 14 et banc/kernel-plan.md (versions 5 à 13) ; mesures : resume.txt des séances marches",
                "".join(corps))
    return svg, {"predictions": sortie}


def g_rendement(resumes: dict) -> tuple[str, dict]:
    """Part de la limite physique calculée, marche par marche (cumulées), et ce qu'il resterait (prédit)."""
    lignes = [("Référence", limite_mesuree(S1, "référence", resumes), False),
              ("Gabarit + hôte 400 Gio", limite_mesuree(S2, "base", resumes), False),
              ('Moteur "video":0, 64 séquences', limite_mesuree(S3, "moteur video 0", resumes), False),
              ("MTP + agent allégé", limite_mesuree(S4, "agent allégé + MTP", resumes), False),
              ("Avec tout ce qui reste (prédit)", (RESTE_PREDIT, "="), True)]
    x0, x1 = 470, 1150
    x_de = lambda pct: x0 + (x1 - x0) * pct / 100
    corps = [t(x0, 176, f"part de la limite physique : 100 % = {fmt(LIMITE_PHYSIQUE)} clients/h (H100 parfaite, calculée)", 18, ENCRE3)]
    for v in (0, 25, 50, 75, 100):
        corps.append(ligne(x_de(v), 190, x_de(v), 590, GRILLE, 1))
        corps.append(t(x_de(v), 614, f"{v} %", 16, ENCRE3, "middle"))
    xm = x_de(27.3)
    corps.append(ligne(xm, 190, xm, 590, ENCRE3, 2, "4 4"))
    corps.append(t(xm + 6, 204, "MLPerf : 27 % (autre mesure)", 14, ENCRE3))
    hb, sortie = 56, []
    for i, (nom, (val, sens), predit) in enumerate(lignes):
        y = 205 + i * (hb + 18)
        pct = 100 * val / LIMITE_PHYSIQUE
        corps.append(t(x0 - 16, y + hb / 2 + 7, nom, 20, ENCRE, "end"))
        if predit:
            corps.append(f'<rect x="{x0}" y="{y}" width="{x_de(pct) - x0:.1f}" height="{hb}" rx="4" fill="none" stroke="{BLEU}" stroke-width="3" stroke-dasharray="10 6"/>')
        else:
            corps.append(f'<rect x="{x0}" y="{y}" width="{x_de(pct) - x0:.1f}" height="{hb}" rx="4" fill="{BLEU}"/>')
        corps.append(t(x_de(pct) + 12, y + hb / 2 - 2, f"{fmt(pct)} %", 22, ENCRE, gras=not predit))
        corps.append(t(x_de(pct) + 12, y + hb / 2 + 20, f"{'environ ' if predit else ''}{fmt(round(val, -2 if predit else 0))} clients/h", 16, ENCRE2))
        sortie.append({"marche": nom, "clients_h": round(val), "pct": round(pct, 1)})
    corps.append(t(64, 664, f"Si l'on compte le décodage spéculatif dans la limite ({fmt(LIMITE_PHYSIQUE_MTP)} clients/h), la dernière marche en vaut "
                   f"{fmt(100 * lignes[3][1][0] / LIMITE_PHYSIQUE_MTP)} %. Repérage, pas le chiffre officiel.", 14, ENCRE3))
    svg = cadre("À quelle distance de la limite physique ?",
                "Rendement = clients servis ÷ clients qu'une H100 parfaite servirait sur la même forme de conversations",
                "Sources : banc/kernel-plan.md 2.13 (3) (limite, v14 ; reste ×1,45) ; mesures : resume.txt des séances marches",
                "".join(corps))
    return svg, {"rendement": sortie}


# ---------------------------------------------------------------- écriture

def ecrire_png(nom: str, svg: str, garder_svg: bool) -> pathlib.Path:
    IMAGES.mkdir(parents=True, exist_ok=True)
    png = IMAGES / f"{nom}.png"
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp) / f"{nom}.svg"
        f.write_text(svg, encoding="utf-8")
        if garder_svg:
            shutil.copy(f, IMAGES / f"{nom}.svg")
        if not shutil.which("qlmanage"):
            if not garder_svg:
                shutil.copy(f, IMAGES / f"{nom}.svg")
            print(f"  {nom} : pas de qlmanage, SVG seulement")
            return IMAGES / f"{nom}.svg"
        subprocess.run(["qlmanage", "-t", "-s", str(L), "-o", tmp, str(f)], check=True, capture_output=True)
        subprocess.run(["sips", "-c", str(H), str(L), str(f) + ".png", "--out", str(png)], check=True, capture_output=True)
    return png


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chiffres", action="store_true", help="afficher les chiffres sans écrire d'image")
    ap.add_argument("--svg", action="store_true", help="garder aussi les SVG")
    a = ap.parse_args()

    resume = json.loads((ESSAI / "resume.json").read_text())
    esc_j = lire_jsonl(REPERAGE / "escalier" / "journal.jsonl")
    esc = paliers(esc_j)
    m1 = MARCHES_M1 if MARCHES_M1.exists() else MARCHES_M1_FLUX
    ref = paliers(lire_jsonl(m1)) if m1.exists() else []
    surv = survie_cache(esc_j)
    son = sondes(esc_j)
    bal = balayage()
    resumes = {s: lire_resume(s) for s in (S1, S2, S3, S4)}

    graphiques = {}
    graphiques["01-choix-modele"] = g_choix_modele(resume)
    graphiques["02-balayage"] = g_balayage(bal)
    graphiques["03-premier-chiffre"] = g_premier_chiffre(ref, esc)
    graphiques["04-qualite-sous-charge"] = g_qualite(resume, ref, esc)
    graphiques["05-lire-plus-qu-ecrire"] = g_lit_ecrit(son)
    graphiques["06-memoire-oubliee"] = g_memoire(surv[0])
    graphiques["07-carte-pendant-escalier"] = g_chronologie(son)
    graphiques["08-escalier"] = g_escalier(resumes)
    graphiques["09-rendement"] = g_rendement(resumes)
    graphiques["12-predictions-contre-mesures"] = g_predictions(resumes)

    print("Escalier (resume.txt) :")
    for m in graphiques["08-escalier"][1]["escalier"]:
        print("  ", m)
    print("Prédictions contre mesures :")
    for m in graphiques["12-predictions-contre-mesures"][1]["predictions"]:
        print("  ", m)
    print("Paliers du repérage (33, 41/min) :")
    for p in esc:
        print("  ", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in p.items()})
    print("Paliers de la référence (09/11 après-midi) :")
    for p in ref:
        print("  ", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in p.items()})
    print("Survie du cache entre deux tours :")
    for s in surv:
        print("  ", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items() if k != "ecarts_s"})
    print("Sondes par fenêtre :")
    for p in son["par_palier"]:
        print("  ", {k: round(v, 1) for k, v in p.items()})
    for nom, (svg, ch) in graphiques.items():
        if nom in ("01-choix-modele", "03-premier-chiffre", "05-lire-plus-qu-ecrire", "09-rendement"):
            print(nom, json.dumps(ch, ensure_ascii=False, default=str)[:400])
        if not a.chiffres:
            chemin = ecrire_png(nom, svg, a.svg)
            print(f"  écrit : {chemin.relative_to(IMAGES.parent.parent)} ({chemin.stat().st_size // 1024} Kio)")


if __name__ == "__main__":
    main()
