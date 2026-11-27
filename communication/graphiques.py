"""Graphiques du brouillon de vidéo (communication/), tracés depuis les chiffres des fichiers de mesures du dépôt.

Sans dépendance : Python standard seulement (matplotlib n'est pas installé sur ce Mac). Chaque graphique est écrit
en SVG à la main, puis converti en PNG 1280 x 720 par Quick Look (`qlmanage`) et `sips`, présents sur tout Mac.
Ailleurs, l'option `--svg` garde les SVG.

  python3 communication/graphiques.py              # vérifie les sources, écrit communication/graphiques/*.png
  python3 communication/graphiques.py --verifier   # vérifie seulement que chaque chiffre est dans son fichier
  python3 communication/graphiques.py --svg        # garde aussi les SVG

Règle : chaque valeur tracée porte (fichier source, motif de texte). Avant de tracer, le script cherche le motif dans le
fichier ; un chiffre dont le motif manque est signalé et le tracé s'arrête (`--tolerant` pour tracer quand même).
Un chiffre calculé ici (un produit, une soustraction) est marqué « calcul » et sa formule est écrite à côté.

Ce qui est officiel, ce qui est exploratoire :
  officiel     = campagne du protocole gelé, deux machines (v8 : 31B ; v9 : 26B distillé), bleu plein ;
  repérage     = séance de développement, une machine, gris ;
  exploratoire = rejeu du trafic de développement hors protocole gelé, qualité non mesurée, orange.
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import shutil
import subprocess
import sys
import tempfile
from xml.sax.saxutils import escape

RACINE = pathlib.Path(__file__).resolve().parent.parent
SORTIE = pathlib.Path(__file__).resolve().parent / "graphiques"

L, H = 1280, 720
FOND, ENCRE, ENCRE2, ENCRE3, GRILLE = "#ffffff", "#1f2933", "#52606d", "#7b8794", "#e4e7eb"
BLEU, GRIS, ORANGE, ROUGE, VERT = "#1d4e89", "#9aa5b1", "#c2571a", "#b42318", "#2b7a4b"
POLICE = "Helvetica, Arial, sans-serif"

# ------------------------------------------------------------------ les données, chacune avec sa source

# Progression : (étiquette, date, clients/h, sens, nature, fichier, motif)
# sens : "=" mesuré, ">=" au moins (borne basse). nature : officiel, repere, explo.
PROGRES = [
    (("Référence", "31B réglé"), "09/11", 1657, "=", "repere", "mesures/marches-h100-09-11.md", "1 657"),
    (("Gabarit +", "hôte 400 Gio"), "09/11", 5945, "=", "repere", "mesures/marches2-h100-09-11.md", "5 945"),
    (("Moteur", "video 0"), "10/11", 6455, "=", "repere", "mesures/marches3-h100-10-11.md", "6 455"),
    (("MTP + agent", "allégé"), "10/11", 11667, "=", "repere", "mesures/marches4-h100-10-11.md", "11 667"),
    (("31B, pile", "BF16"), "11/11", 11820, ">=", "repere", "mesures/folie2-h100-11-11.md", "11 820"),
    (("26B, deux", "instances"), "11/11", 22200, ">=", "repere", "mesures/folie2-h100-11-11.md", "22 200"),
    (("OFFICIEL v8", "31B"), "16/11", 10495, "=", "officiel", "mesures/campagne-h100-16-11.md", "10 495"),
    (("OFFICIEL v9", "26B distillé"), "17/11", 19680, ">=", "officiel", "mesures/campagne26-h100-17-11.md", "19 680"),
    (("Exploratoire", "MPS + runner V1"), "19/11", 36900, "=", "explo", "mesures/mps-runner-19-11.md", "615/min"),
]
# 36 900 = 615 par minute x 60 : calcul (615/min est dans le fichier ; ×26,6 aussi, vérifié plus bas).
VERIF_SUPPL = [
    ("×26,6", "mesures/mps-runner-19-11.md"),
    ("au moins ×14,2", "mesures/campagne26-h100-17-11.md"),
    ("×7,60", "mesures/campagne-h100-16-11.md"),
    ("1 385", "mesures/campagne26-h100-17-11.md"),
]

# Coût cumulé du projet : (date, $, étiquette, fichier, motif, nature). La nature « prevu » est un chiffre attendu,
# pas dépensé. Les cumuls viennent du tableau du § 3 de HISTORIQUE.md (carte + robots), sauf mention.
COUT = [
    ("22/10", 10.0, "P0, pilote L40S", "HISTORIQUE.md", "≈ 10 $", "reel"),
    ("09/11", 13.9, "essai rapide", "HISTORIQUE.md", "≈ 13,9 $", "reel"),
    ("09/11", 19.7, "repérage", "HISTORIQUE.md", "≈ 19,7 $", "reel"),
    ("09/11", 30.8, "marches 1 à 4", "HISTORIQUE.md", "≈ 30,8 $", "reel"),
    ("09/11", 36.0, "marches 5 à 7", "HISTORIQUE.md", "≈ 36,0 $", "reel"),
    ("10/11", 60.4, "plafond 64", "HISTORIQUE.md", "≈ 60,4 $", "reel"),
    ("10/11", 78.3, "MTP", "HISTORIQUE.md", "≈ 78,3 $", "reel"),
    ("10/11", 97.9, "repérage avant gel", "HISTORIQUE.md", "≈ 97,9 $", "reel"),
    ("11/11", 108.3, "folie 2", "HISTORIQUE.md", "≈ 108,3 $", "reel"),
    ("12/11", 116.0, "tout cumulé", "HISTORIQUE.md", "≈ 116,0 $", "reel"),
    ("16/11", 141.0, "limite512", "HISTORIQUE.md", "≈ 141,0 $", "reel"),
    ("16/11", 195.0, "campagne v8", "REPRISE.md", "environ 195 $", "reel"),
    ("17/11", 291.0, "campagne v9", "mesures/campagne26-h100-17-11.md", "≈ 291 $", "reel"),
    ("18/11", 310.0, "atelier ×30", "HISTORIQUE.md", "≈ 310 $", "reel"),
    ("19/11", 318.8, "mps-runner", "HISTORIQUE.md", "318,8 $", "reel"),
    ("19/11", 339.0, "atelier ×N", "HISTORIQUE.md", "339 $", "reel"),
    ("20/11", 348.0, "sglang-w4", "HISTORIQUE.md", "348 $", "reel"),
    ("21/11", 355.0, "porte 0", "HISTORIQUE.md", "355 $", "reel"),
    ("21/11", 360.8, "LFM2 x3 x4", "HISTORIQUE.md", "360,8 $", "reel"),
    ("22/11", 367.8, "SFT de LFM2 (en cours)", "CLAUDE.md", "367,8 $ attendus", "prevu"),
]

# Où va le temps (analyse de la v9, machine A, 26B distillé, deux instances) :
# (débit/min, durée d'un pas en ms, part du fixe en %), fixe = 12,96 ms.
PAS = [
    (285, 18.54, 70),
    (299, 18.94, 68),
    (314, 19.41, 67),
    (328, 19.86, 65),   # 19,83 à 19,89 sur les trois passages : milieu 19,86
]
PAS_FICHIER = "mesures/analyse-v9-17-11.md"
PAS_FIXE_MS = 12.96

# Partage de la carte (diagnostic du 18/11, 328/min profilé) :
PARTAGE_FICHIER = "mesures/diagnostic-26b-18-11.md"

# MPS : (étiquette, débit/min, ×N sur 1 385/h, tour p95 s, nature)
MPS = [
    (("Sans MPS", "témoin v9, 465/min"), 465, 20.1, 6.5, "repere", "mesures/mps-runner-19-11.md", "6,5 s"),
    (("MPS, runner V1", "465/min"), 465, 20.1, 4.31, "explo", "mesures/mps-runner-19-11.md", "4,31 s"),
    (("MPS, runner V1", "535/min"), 535, 23.2, 4.64, "explo", "mesures/mps-runner-19-11.md", "4,64 s"),
    (("MPS, runner V1", "615/min"), 615, 26.6, 5.31, "explo", "mesures/mps-runner-19-11.md", "5,31 s"),
]


# ------------------------------------------------------------------ vérification

def lire(fichier: str) -> str:
    chemin = RACINE / fichier
    return chemin.read_text(encoding="utf-8") if chemin.exists() else ""


def verifier() -> list[str]:
    """Liste des chiffres dont le motif manque dans leur fichier."""
    manques = []
    verifs = []
    for _e, _d, v, _s, _n, f, m in PROGRES:
        verifs.append((f, m, f"progression {v}"))
    for f_m in VERIF_SUPPL:
        verifs.append((f_m[1], f_m[0], "rapport ×N"))
    for d, v, e, f, m, nat in COUT:
        if nat != "ignore":
            verifs.append((f, m, f"coût {v} ({e})"))
    for deb, duree, part in PAS:
        verifs.append((PAS_FICHIER, f"{part} %", f"part du fixe {part} % à {deb}/min"))
        verifs.append((PAS_FICHIER, f"{str(deb)}", f"palier {deb}"))
    verifs.append((PAS_FICHIER, "12,96", "fixe 12,96 ms"))
    for mot in ("18,54 ms", "18,94 ms", "19,41 ms", "19,83", "19,89 ms"):
        verifs.append((PAS_FICHIER, mot, f"durée de pas {mot}"))
    for mot in ("17,4 ms", "35,1 ms", "16 %", "47 %", "2,13 fois"):
        verifs.append((PARTAGE_FICHIER, mot, f"partage de la carte {mot}"))
    for _e, deb, x, tour, _n, f, m in MPS:
        verifs.append((f, m, f"MPS {deb}/min tour p95"))
    for f, m, quoi in verifs:
        if m not in lire(f):
            manques.append(f"{quoi} : « {m} » absent de {f}")
    return manques


# ------------------------------------------------------------------ SVG à la main

def t(x, y, s, taille=22, couleur=ENCRE, ancre="start", gras=False):
    poids = ' font-weight="700"' if gras else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{POLICE}" font-size="{taille}" fill="{couleur}" '
            f'text-anchor="{ancre}"{poids}>{escape(str(s))}</text>')


def ligne(x1, y1, x2, y2, couleur=GRILLE, ep=1.5, tirets=None):
    d = f' stroke-dasharray="{tirets}"' if tirets else ""
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{couleur}" stroke-width="{ep}"{d}/>'


def barre(x, y_haut, largeur, y_bas, couleur, creuse=False):
    h = max(0.0, y_bas - y_haut)
    r = min(4.0, h / 2, largeur / 2)
    chemin = (f"M{x:.1f},{y_bas:.1f} L{x:.1f},{y_haut + r:.1f} Q{x:.1f},{y_haut:.1f} {x + r:.1f},{y_haut:.1f} "
              f"L{x + largeur - r:.1f},{y_haut:.1f} Q{x + largeur:.1f},{y_haut:.1f} {x + largeur:.1f},{y_haut + r:.1f} "
              f"L{x + largeur:.1f},{y_bas:.1f} Z")
    if creuse:
        return f'<path d="{chemin}" fill="{FOND}" stroke="{couleur}" stroke-width="3" stroke-dasharray="10 6"/>'
    return f'<path d="{chemin}" fill="{couleur}"/>'


def rect(x, y, w, h, couleur):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{couleur}"/>'


def cadre(titre, sous_titre, source, corps):
    """Image 1280 x 720 centrée dans un carré 1280 x 1280 (Quick Look rend un carré, `sips` rogne au centre)."""
    haut = t(64, 72, titre, 38, ENCRE, gras=True) + t(64, 112, sous_titre, 22, ENCRE2) + t(64, 696, source, 15, ENCRE3)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{L}" height="{L}" viewBox="0 0 {L} {L}">'
            f'<rect width="{L}" height="{L}" fill="{FOND}"/><g transform="translate(0,{(L - H) // 2})">'
            f'{haut}{corps}</g></svg>')


def fmt(n, dec=0):
    return f"{n:,.{dec}f}".replace(",", " ").replace(".", ",")


def legende(x, y, entrees):
    out, cx = [], x
    for couleur, texte in entrees:
        out.append(rect(cx, y - 14, 18, 18, couleur))
        out.append(t(cx + 26, y + 2, texte, 18, ENCRE2))
        cx += 26 + 11 * len(texte) + 30
    return "".join(out)


COULEUR = {"officiel": BLEU, "repere": GRIS, "explo": ORANGE}


# ------------------------------------------------------------------ graphique 1 : la progression

def g_progression() -> str:
    x0, x1, yb, yh = 120, 1230, 520, 190
    vmax = 40000
    y_de = lambda v: yb - (yb - yh) * v / vmax
    out = []
    for v in (0, 10000, 20000, 30000, 40000):
        out.append(ligne(x0, y_de(v), x1, y_de(v), GRILLE, 1))
        out.append(t(x0 - 12, y_de(v) + 7, fmt(v), 18, ENCRE3, "end"))
    n = len(PROGRES)
    pas = (x1 - x0) / n
    larg = pas * 0.62
    for i, (etiq, date, v, sens, nature, _f, _m) in enumerate(PROGRES):
        cx = x0 + pas * (i + 0.5)
        out.append(barre(cx - larg / 2, y_de(v), larg, yb, COULEUR[nature]))
        txt = ("≥ " if sens == ">=" else "") + fmt(v)
        out.append(t(cx, y_de(v) - 10, txt, 19, ENCRE, "middle", gras=True))
        out.append(t(cx, yb + 28, etiq[0], 15, ENCRE, "middle", gras=etiq[0].startswith(("OFFI", "Explo"))))
        out.append(t(cx, yb + 48, etiq[1], 15, ENCRE2, "middle"))
        out.append(t(cx, yb + 68, date, 14, ENCRE3, "middle"))
    out.append(ligne(x0, yb, x1, yb, ENCRE3, 1.5))
    out.append(t(x0, 160, "clients servis par heure sur une seule H100, dans les critères du banc", 18, ENCRE2))
    out.append(legende(x0, 636, [(GRIS, "repérage (une machine)"), (BLEU, "officiel (protocole gelé, deux machines)"),
                                  (ORANGE, "exploratoire (hors protocole)")]))
    out.append(t(x1, 666, "Gains officiels : v8 ×7,6 sur 1 382/h ; v9 au moins ×14,2 sur 1 385/h ; exploratoire ×26,6 sur 1 385/h.",
                 15, ENCRE3, "end"))
    return cadre("Clients servis par heure : du repérage à l'officiel",
                 "Les barres grises, bleues et orange ne se comparent pas à nu : seules les bleues sont officielles.",
                 "Sources : mesures/marches*, folie2, campagne-h100-16-11, campagne26-h100-17-11, mps-runner-19-11 (.md). "
                 "36 900 = 615/min × 60 (calcul).",
                 "".join(out))


# ------------------------------------------------------------------ graphique 2 : le coût cumulé

def g_cout() -> str:
    pts = [(dt.date(2026, int(d[3:5]), int(d[:2])), v, e, nat) for d, v, e, _f, _m, nat in COUT if nat != "ignore"]
    x0, x1, yb, yh = 120, 1200, 580, 160
    d0, d1 = dt.date(2026, 10, 20), dt.date(2026, 11, 23)
    vmax = 400
    x_de = lambda d: x0 + (x1 - x0) * (d - d0).days / (d1 - d0).days
    y_de = lambda v: yb - (yb - yh) * v / vmax
    out = []
    for v in (0, 100, 200, 300, 400):
        out.append(ligne(x0, y_de(v), x1, y_de(v), GRILLE, 1))
        out.append(t(x0 - 12, y_de(v) + 7, f"{v} $", 18, ENCRE3, "end"))
    for d in (dt.date(2026, 10, 22), dt.date(2026, 11, 1), dt.date(2026, 11, 8), dt.date(2026, 11, 15), dt.date(2026, 11, 22)):
        out.append(ligne(x_de(d), yb, x_de(d), yb + 6, ENCRE3, 1.5))
        out.append(t(x_de(d), yb + 28, d.strftime("%d/%m"), 16, ENCRE3, "middle"))
    out.append(ligne(x0, yb, x1, yb, ENCRE3, 1.5))
    reels = [(x_de(d), y_de(v)) for d, v, e, nat in pts if nat == "reel"]
    chemin = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in reels)
    out.append(f'<path d="{chemin}" fill="none" stroke="{BLEU}" stroke-width="3.5"/>')
    for x, y in reels:
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{BLEU}"/>')
    prevu = [p for p in pts if p[3] == "prevu"][0]
    dernier = [p for p in pts if p[3] == "reel"][-1]
    out.append(ligne(x_de(dernier[0]), y_de(dernier[1]), x_de(prevu[0]), y_de(prevu[1]), ORANGE, 3.5, "9 6"))
    out.append(f'<circle cx="{x_de(prevu[0]):.1f}" cy="{y_de(prevu[1]):.1f}" r="6" fill="{FOND}" stroke="{ORANGE}" stroke-width="3"/>')
    # jalons annotés
    notes = {"campagne v8": (-10, -16, "end"), "campagne v9": (-12, -14, "end"), "repérage avant gel": (-10, -14, "end"),
             "atelier ×30": (14, 26, "start"), "porte 0": (14, 30, "start")}
    for d, v, e, nat in pts:
        if e in notes:
            dx, dy, an = notes[e]
            out.append(t(x_de(d) + dx, y_de(v) + dy, f"{e} : {fmt(v, 1 if v % 1 else 0)} $", 16, ENCRE2, an))
    out.append(t(x_de(prevu[0]) - 12, y_de(prevu[1]) - 16, f"SFT de LFM2, attendu : ≈ {fmt(prevu[1], 1)} $ (en cours)", 16, ORANGE, "end"))
    out.append(t(x0, 150, "Dépense cumulée du projet, GPU et clients simulés compris (dollars)", 18, ENCRE2))
    out.append(legende(x0, 650, [(BLEU, "dépensé, relevé aux crédits et aux journaux"), (ORANGE, "attendu, pas encore dépensé")]))
    return cadre("Ce que ça a coûté : environ 361 $ au 21/11",
                 "Du 22/10 au 21/11 : 10 $ de L40S avant le 08/11, puis les séances H100 de Vast et les clients simulés d'OpenRouter.",
                 "Sources : HISTORIQUE.md § 3 (tableau des séances), REPRISE.md et CLAUDE.md pour ≈ 195 $ et 367,8 $, "
                 "mesures/campagne26-h100-17-11.md pour ≈ 291 $.",
                 "".join(out))


# ------------------------------------------------------------------ graphique 3 : où va le temps

def g_temps() -> str:
    x0, x1, yb, yh = 120, 760, 570, 190
    vmax = 24.0
    y_de = lambda v: yb - (yb - yh) * v / vmax
    out = []
    for v in (0, 5, 10, 15, 20):
        out.append(ligne(x0, y_de(v), x1, y_de(v), GRILLE, 1))
        out.append(t(x0 - 12, y_de(v) + 7, f"{v} ms", 18, ENCRE3, "end"))
    n = len(PAS)
    pas = (x1 - x0) / n
    larg = pas * 0.6
    for i, (deb, duree, part) in enumerate(PAS):
        cx = x0 + pas * (i + 0.5)
        fixe = PAS_FIXE_MS
        out.append(rect(cx - larg / 2, y_de(fixe), larg, yb - y_de(fixe), BLEU))
        out.append(rect(cx - larg / 2, y_de(duree), larg, y_de(fixe) - y_de(duree), ORANGE))
        out.append(t(cx, y_de(fixe) + 40, f"{part} %", 26, "#ffffff", "middle", gras=True))
        out.append(t(cx, y_de(duree) - 10, f"{fmt(duree, 2)} ms", 19, ENCRE, "middle", gras=True))
        out.append(t(cx, yb + 30, f"{deb}/min", 17, ENCRE, "middle"))
    out.append(ligne(x0, yb, x1, yb, ENCRE3, 1.5))
    out.append(t(x0, 168, "Durée d'un pas de calcul, par palier (2 instances, 26B distillé)", 18, ENCRE2))
    out.append(legende(x0, 640, [(BLEU, "fixe : 12,96 ms, ne bouge pas avec la charge"), (ORANGE, "variable : 0,0436 ms par token")]))
    # panneau de droite : le partage de la carte
    px = 840
    out.append(t(px, 168, "La carte partagée entre deux instances (328/min)", 18, ENCRE2))
    larg_b = 340
    # une instance : pas de 17,4 ms sur une période de 35,1 ms
    out.append(t(px, 230, "Une instance, vue sur 35,1 ms :", 18, ENCRE))
    out.append(rect(px, 244, larg_b * 17.4 / 35.1, 40, BLEU))
    out.append(rect(px + larg_b * 17.4 / 35.1, 244, larg_b * (1 - 17.4 / 35.1), 40, GRILLE))
    out.append(t(px + 8, 270, "calcule 17,4 ms", 17, "#ffffff"))
    out.append(t(px + larg_b * 17.4 / 35.1 + 8, 270, "attend", 17, ENCRE2))
    out.append(t(px, 318, "Les deux moteurs ensemble :", 18, ENCRE))
    a, b = 47, 16
    c = 100 - a - b
    out.append(rect(px, 332, larg_b * a / 100, 40, ORANGE))
    out.append(rect(px + larg_b * a / 100, 332, larg_b * b / 100, 40, BLEU))
    out.append(rect(px + larg_b * (a + b) / 100, 332, larg_b * c / 100, 40, GRILLE))
    out.append(t(px + 8, 358, "un seul : 47 %", 16, "#ffffff"))
    out.append(t(px + larg_b * a / 100 + 4, 358, "16 %", 16, "#ffffff"))
    out.append(t(px + larg_b * (a + b) / 100 + 8, 358, "aucun : 37 %", 16, ENCRE2))
    out.append(t(px, 392, "« aucun » = 100 − 47 − 16, calcul d'ici", 14, ENCRE3))
    out.append(t(px, 450, "Seul sur la carte, un pas est 2,13 fois plus court :", 18, ENCRE))
    out.append(t(px, 478, "le partage double la durée du pas.", 18, ENCRE, gras=True))
    out.append(t(px, 530, "Suite : MPS (partage de la carte géré par", 17, ENCRE2))
    out.append(t(px, 554, "NVIDIA) lève ce goulot, après un plantage", 17, ENCRE2))
    out.append(t(px, 578, "de vLLM 0.32 contourné par l'ancien runner.", 17, ENCRE2))
    return cadre("Où va le temps : deux tiers du pas sont fixes",
                 "Le 26B distillé, deux instances sur une H100, sans MPS : la carte est « occupée » à 100 % mais se partage mal.",
                 "Sources : mesures/analyse-v9-17-11.md § 1 (droite fixe + variable, machine A) ; "
                 "mesures/diagnostic-26b-18-11.md § 2 (17,4 ms, 35,1 ms, 16 %, 47 %, 2,13 fois).",
                 "".join(out))


# ------------------------------------------------------------------ graphique 4 : MPS et le runner

def g_mps() -> str:
    x0, x1, yb, yh = 120, 1200, 560, 190
    vmax = 30
    y_de = lambda v: yb - (yb - yh) * v / vmax
    out = []
    for v in (0, 10, 20, 30):
        out.append(ligne(x0, y_de(v), x1, y_de(v), GRILLE, 1))
        out.append(t(x0 - 12, y_de(v) + 7, f"×{v}", 18, ENCRE3, "end"))
    n = len(MPS)
    pas = (x1 - x0) / (n + 1.6)
    larg = pas * 0.6
    for i, (etiq, deb, x, tour, nature, _f, _m) in enumerate(MPS):
        cx = x0 + pas * (i + 0.7)
        out.append(barre(cx - larg / 2, y_de(x), larg, yb, COULEUR[nature]))
        out.append(t(cx, y_de(x) - 10, f"×{fmt(x, 1)}", 22, ENCRE, "middle", gras=True))
        out.append(t(cx, y_de(x) + 34, (fmt(tour, 1) if i == 0 else fmt(tour, 2)) + " s", 19, "#ffffff", "middle"))
        out.append(t(cx, yb + 28, etiq[0], 16, ENCRE, "middle"))
        out.append(t(cx, yb + 48, etiq[1], 16, ENCRE2, "middle"))
    # le plantage, tel que décrit dans mesures/debug-mps-18-11.md
    px = x0 + pas * 4.15
    out.append(rect(px, 210, 290, 175, "#fdecea"))
    out.append(t(px + 14, 242, "Avec le runner V2", 18, ROUGE, gras=True))
    out.append(t(px + 14, 270, "(défaut de vLLM 0.32),", 17, ENCRE))
    out.append(t(px + 14, 294, "MPS plante en 1,5 à 8 min :", 17, ENCRE))
    out.append(t(px + 14, 318, "illegal memory access.", 17, ENCRE))
    out.append(t(px + 14, 346, "Contournement :", 17, ENCRE, gras=True))
    out.append(t(px + 14, 370, "VLLM_USE_V2_MODEL_RUNNER=0", 15, ENCRE))
    out.append(t(x0, 168, "Débit tenu en rejeu (×N sur la référence de 1 385 clients/h) ; dans la barre : tour p95, limite 10 s", 18, ENCRE2))
    out.append(legende(x0, 640, [(GRIS, "témoin v9, sans MPS (repère)"), (ORANGE, "exploratoire : MPS + VLLM_USE_V2_MODEL_RUNNER=0")]))
    return cadre("MPS tient avec l'ancien runner de vLLM",
                 "Exploratoire : rejeu du trafic de développement, 2 instances FP8, MTP 3. Qualité non mesurée, rien d'officiel.",
                 "Sources : mesures/mps-runner-19-11.md § 1 (×N, tours p95, témoin à 6,5 s) ; mesures/debug-mps-18-11.md § 5 (plantage).",
                 "".join(out))


GRAPHIQUES = [
    ("01-progression", g_progression),
    ("02-cout-cumule", g_cout),
    ("03-ou-va-le-temps", g_temps),
    ("04-mps-et-runner", g_mps),
]


def ecrire_png(nom: str, svg: str, garder_svg: bool) -> pathlib.Path:
    SORTIE.mkdir(parents=True, exist_ok=True)
    png = SORTIE / f"{nom}.png"
    with tempfile.TemporaryDirectory() as tmp:
        f = pathlib.Path(tmp) / f"{nom}.svg"
        f.write_text(svg, encoding="utf-8")
        if garder_svg:
            shutil.copy(f, SORTIE / f"{nom}.svg")
        if not shutil.which("qlmanage"):
            if not garder_svg:
                shutil.copy(f, SORTIE / f"{nom}.svg")
            print(f"  {nom} : pas de qlmanage, SVG seulement")
            return SORTIE / f"{nom}.svg"
        subprocess.run(["qlmanage", "-t", "-s", str(L), "-o", tmp, str(f)], check=True, capture_output=True)
        subprocess.run(["sips", "-c", str(H), str(L), str(f) + ".png", "--out", str(png)], check=True, capture_output=True)
    return png


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verifier", action="store_true", help="vérifier les sources, ne rien écrire")
    ap.add_argument("--svg", action="store_true", help="garder aussi les SVG")
    ap.add_argument("--tolerant", action="store_true", help="tracer même si un chiffre manque dans sa source")
    a = ap.parse_args()
    manques = verifier()
    if manques:
        print("Chiffres absents de leur fichier source :")
        for m in manques:
            print("  -", m)
        if not a.tolerant:
            sys.exit(1)
    else:
        print("Tous les chiffres tracés sont dans leur fichier source.")
    if a.verifier:
        return
    for nom, f in GRAPHIQUES:
        print("  ", ecrire_png(nom, f(), a.svg))


if __name__ == "__main__":
    main()
