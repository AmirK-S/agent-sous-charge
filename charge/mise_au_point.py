"""Les règles de la mise au point de la v9 (pod/mise-au-point-26b.sh), écrites avant la séance, une fonction chacune
(tests : charge/tests/test_mise_au_point.py) :

- `suivant(joues)` : le prochain palier du rejeu du bras témoin. **Montée géométrique** (par défaut 300, 360, 430, 520,
  620, 740/min, environ × 1,2) jusqu'au premier palier rejeté ; puis **affinage par pas de 5 %** depuis le dernier palier
  validé de la montée, jusqu'au premier rejet (ou jusqu'au palier rejeté de la montée). Si le premier palier de la
  montée est rejeté : **descente** par pas de 5 % (quatre au plus) jusqu'au premier validé. Un palier encore « instrument »
  après son rejeu compte comme rejeté (jamais de genou sur un palier douteux) ;
- `genou(joues)` : le dernier palier validé de la chaîne (le genou), le premier rejeté au-dessus, et la forme (« valeur »,
  « au moins » si toute la montée passe, « moins de » si rien ne passe) ;
- `suivant_corrige(joues, genou)` : le bras « gabarit corrigé », **au genou du témoin puis à + 5 %** ; s'il passe les
  deux et qu'on le demande (temps restant), il continue par pas de 5 % jusqu'au premier rejet (trois de plus au plus),
  pour donner le genou de la finale corrigée ;
- `decision(...)` : **règle écrite d'avance** : le gabarit corrigé est retenu pour la v9 s'il **gagne au moins 3 % au
  genou** (son genou ≥ 1,03 × celui du témoin : il passe le palier à + 5 % que le témoin n'a pas passé) **sans perdre plus
  d'1 point de qualité** (développement × 2 = 180 passages, robots en direct, appariés passage par passage au même
  passage joué avec le gabarit actuel : les 180 premières conversations de l'enregistrement, même graine), et seulement
  si le contrôle sur la machine montre le gabarit corrigé actif et la qualité mesurée (au moins 90 % des passages
  appariés). Sinon, le gabarit actuel. Puis **L_FINALE = genou retenu × 0,95**, arrondi au client par minute (protocole v9,
  point 4), le genou retenu étant celui du bras retenu ;
- `inscrire(...)` (sur le Mac, après la séance) : écrit `L_FINALE` et `GABARIT_26` dans le bloc v9 du protocole, à la
  place de `A_REMPLIR`, et la provenance dans `banc/mise-au-point-v9.json` ; ne commite rien, ne gèle rien.

  python -m charge.mise_au_point suivant SEANCE/temoin/grille.txt [--montee 300,360,430,520,620,740] [--pas 1.05]
  python -m charge.mise_au_point genou SEANCE/temoin/grille.txt
  python -m charge.mise_au_point suivant_corrige SEANCE/corrige/grille.txt --genou 452 [--continuer]
  python -m charge.mise_au_point decision SEANCE --sortie SEANCE/mise-au-point.json
  python -m charge.mise_au_point inscrire ~/.cache/agent-sous-charge/seances/<nom> [--protocole banc/PROTOCOLE.md]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MONTEE = (300, 360, 430, 520, 620, 740)
PAS = 1.05
MAX_DESCENTE = 4
MAX_CORRIGE_EN_PLUS = 3
SEUIL_GAIN = 0.03
SEUIL_QUALITE_POINTS = -1.0
PART_APPARIEE_MIN = 0.9
FACTEUR_L = 0.95
GABARITS = {"actuel": ("pod/tool_chat_template_gemma4_outils_figes.jinja",
                       "c86277cb70c34ab61aa7d17619cd227961e130a310dc70d57fff97055ff0a20b"),
            "corrige": ("pod/tool_chat_template_gemma4_outils_figes_corrige.jinja",
                        "16fe731d147e9c6bb0dd2dc9ad6d811a5c309299f7a7082907dbb13e9fe5626f")}


def arrondi(x: float) -> int:
    return int(math.floor(x + 0.5))


def lire_grille(chemin: str) -> list[tuple[int, str]]:
    """grille.txt (« débit sous-dossier état » par ligne, dans l'ordre joué) : [(débit, état)], la dernière tentative de
    chaque débit gardée à sa place de premier passage."""
    if not os.path.exists(chemin):
        return []
    ordre, etat = [], {}
    with open(chemin) as f:
        for l in f:
            x = l.split()
            if len(x) < 3:
                continue
            d = int(float(x[0]))
            if d not in etat:
                ordre.append(d)
            etat[d] = x[2]
    return [(d, etat[d]) for d in ordre]


def _valide(e: str | None) -> bool:
    return e == "valide"


def _plus_haut(x: float, avant: int) -> int:
    v = arrondi(x)
    return v if v > avant else avant + 1


def _chaine(joues, montee=MONTEE, pas=PAS, max_descente=MAX_DESCENTE):
    """Déroule la règle sur les paliers joués : (prochain débit ou None, genou, rejet au-dessus, forme)."""
    e = dict(joues)
    montee = [int(d) for d in montee]
    V = R = None
    for d in montee:
        if d not in e:
            return d, V, None, None
        if not _valide(e[d]):
            R = d
            break
        V = d
    if R is None:
        return None, V, None, "au moins"
    if V is None:   # le premier palier de la montée est rejeté : descente par pas de 5 %
        haut = R
        for _ in range(max_descente):
            x = arrondi(haut / pas)
            x = x if x < haut else haut - 1
            if x <= 0:
                break
            if x not in e:
                return x, None, haut, None
            if _valide(e[x]):
                return None, x, haut, "valeur"
            haut = x
        return None, None, haut, "moins de"
    x = V
    while True:   # l'affinage, depuis le dernier validé de la montée
        x = _plus_haut(x * pas, x)
        if x >= R:
            return None, V, R, "valeur"
        if x not in e:
            return x, V, None, None
        if not _valide(e[x]):
            return None, V, x, "valeur"
        V = x


def suivant(joues, montee=MONTEE, pas=PAS, max_descente=MAX_DESCENTE) -> int | None:
    return _chaine(joues, montee, pas, max_descente)[0]


def genou(joues, montee=MONTEE, pas=PAS, max_descente=MAX_DESCENTE) -> dict:
    n, g, r, forme = _chaine(joues, montee, pas, max_descente)
    if n is not None:
        forme = "inachevé (coupé faute de temps)" if g is not None else "aucun palier validé (coupé)"
    return {"genou": g, "rejet_au_dessus": r, "forme": forme, "prochain_non_joue": n,
            "joues": [[d, x] for d, x in joues]}


def chaine_corrige(g: int, pas=PAS, n_en_plus=MAX_CORRIGE_EN_PLUS) -> list[int]:
    c = [int(g)]
    for _ in range(1 + n_en_plus):
        c.append(_plus_haut(c[-1] * pas, c[-1]))
    return c


def suivant_corrige(joues, g: int, pas=PAS, continuer: bool = False, n_en_plus=MAX_CORRIGE_EN_PLUS) -> int | None:
    """Au genou du témoin, puis à + 5 % ; puis (continuer) par pas de 5 % jusqu'au premier rejet."""
    e = dict(joues)
    c = chaine_corrige(g, pas, n_en_plus)
    for k, d in enumerate(c):
        if k >= 2 and not continuer:
            return None
        if d not in e:
            return d
        if not _valide(e[d]):
            return None
    return None


def genou_corrige(joues, g: int, pas=PAS, n_en_plus=MAX_CORRIGE_EN_PLUS) -> dict:
    e = dict(joues)
    gc = rej = None
    for d in chaine_corrige(g, pas, n_en_plus):
        if d not in e:
            break
        if not _valide(e[d]):
            rej = d
            break
        gc = d
    return {"genou": gc, "rejet_au_dessus": rej, "joues": [[d, x] for d, x in joues],
            "borne_basse": gc is not None and rej is None}


# ------------------------------------------------------------------------------------------- la qualité appariée
def qualite_appariee(corrige_calme: str, actuel_calme: str) -> dict:
    """Le gabarit corrigé contre le gabarit actuel, sur leurs passages communs (même tâche, même graine du client)."""
    from charge.campagne_v9 import apparier, passages
    pc, pa = passages(corrige_calme), passages(actuel_calme)
    communs = set(pc) & set(pa)
    a = apparier({k: pc[k] for k in communs}, {k: pa[k] for k in communs}, ind=set())["total"]
    return {"corrige": len(pc), "actuel_enregistrement": len(pa), "communs": len(communs),
            "ecart_points": a.get("ecart_points"), "fourchette_points": a.get("fourchette_points"),
            "reussies_corrige": a.get("finale"), "reussies_actuel": a.get("reference"),
            "gagnees": a.get("gagnees"), "perdues": a.get("perdues"),
            "graves_corrige": a.get("graves_finale"), "graves_actuel": a.get("graves_reference")}


def decision(temoin: dict, corrige: dict | None, qualite: dict | None, n_qualite: int, gabarit_actif: bool | None,
             seuil_gain=SEUIL_GAIN, seuil_points=SEUIL_QUALITE_POINTS, part_min=PART_APPARIEE_MIN) -> dict:
    from charge.campagne_v9 import grille
    G = temoin.get("genou")
    raisons = []
    gain = None
    if G is None:
        raisons.append("pas de genou mesuré pour le bras témoin : aucune L_FINALE")
    gc = (corrige or {}).get("genou")
    if G is not None:
        if gc is None:
            raisons.append("le gabarit corrigé ne passe pas le genou du témoin" if corrige and corrige.get("joues")
                           else "bras corrigé non joué")
        else:
            gain = round(gc / G - 1, 4)
            if gain < seuil_gain:
                raisons.append(f"gain au genou {100 * gain:+.1f} % < {100 * seuil_gain:.0f} %")
    q_ok = False
    if not qualite or qualite.get("ecart_points") is None:
        raisons.append("qualité du gabarit corrigé non mesurée")
    elif qualite["communs"] < part_min * n_qualite:
        raisons.append(f"qualité appariée sur {qualite['communs']} passages seulement (au moins {part_min:.0%} de {n_qualite})")
    elif qualite["ecart_points"] < seuil_points:
        raisons.append(f"qualité {qualite['ecart_points']:+.2f} points < {seuil_points:g}")
    else:
        q_ok = True
    if gabarit_actif is not True:
        raisons.append("gabarit corrigé non vérifié actif sur le serveur" if gabarit_actif is None else "gabarit corrigé INACTIF sur le serveur")
    retenu = G is not None and gain is not None and gain >= seuil_gain and q_ok and gabarit_actif is True
    choix = "corrige" if retenu else "actuel"
    g_retenu = gc if retenu else G
    L = arrondi(g_retenu * FACTEUR_L) if g_retenu else None
    try:
        g9 = grille(L) if L else None
    except ValueError as x:
        g9, raisons = None, raisons + [str(x)]
        L = None
    return {"regle": (f"gabarit corrigé retenu s'il gagne au moins {100 * seuil_gain:.0f} % au genou (genou corrigé ≥ "
                      f"{1 + seuil_gain:g} × genou du témoin) sans perdre plus de {-seuil_points:g} point de qualité (appariée, "
                      f"au moins {part_min:.0%} des {n_qualite} passages), gabarit vérifié actif ; L_FINALE = genou retenu × {FACTEUR_L}"),
            "genou_temoin": G, "forme_temoin": temoin.get("forme"), "genou_corrige": gc,
            "genou_corrige_borne_basse": (corrige or {}).get("borne_basse"), "gain_au_genou": gain,
            "qualite": qualite, "gabarit_actif": gabarit_actif,
            "gabarit": choix, "gabarit_fichier": GABARITS[choix][0], "gabarit_sha256": GABARITS[choix][1],
            "pourquoi_pas_corrige": [] if retenu else raisons,
            "genou_retenu": g_retenu, "L_FINALE": L, "grille_v9": g9}


def decision_seance(seance: str, n_qualite: int) -> dict:
    """La décision depuis les fichiers de la séance (témoin, bras corrigé, qualité, contrôle du gabarit)."""
    def j(*p):
        c = os.path.join(seance, *p)
        return json.load(open(c)) if os.path.exists(c) else None
    regle = j("regle-montee.json") or {}   # la même règle que la séance (montée, pas) : écrite par la machine
    t = genou(lire_grille(os.path.join(seance, "temoin", "grille.txt")), **regle)
    G = t["genou"]
    c = genou_corrige(lire_grille(os.path.join(seance, "corrige", "grille.txt")), G, pas=regle.get("pas", PAS)) if G else None
    q = None
    qc, qa = os.path.join(seance, "corrige", "qualite"), os.path.join(seance, "enregistrement")
    if os.path.exists(os.path.join(qc, "journal.jsonl")) and os.path.exists(os.path.join(qa, "journal.jsonl")):
        q = qualite_appariee(qc, qa)
    ctl = j("corrige", "controle-gabarit.json") or {}
    d = decision(t, c, q, n_qualite, ctl.get("actif"))
    d.update(temoin=t, corrige=c, controle_gabarit=ctl, bilan_ids=j("corrige", "bilan-ids.json"))
    return d


# ------------------------------------------------------------------------------------------- le contrôle du gabarit servi
def controle_gabarit(url: str, modele: str, attendu: str, a_sec: bool = False) -> dict:
    """Le /tokenize du serveur sur une conversation à outils : le gabarit corrigé doit rendre <tool_response|> suivi du
    bloc vide (51, 100, 45518, 107, 101) ; l'actuel, <tool_response|> suivi de « \\n » (51, 107)."""
    import urllib.request
    from charge.gabarit_corrige import CANAL, FIN_REPONSE, NL
    tc = lambda i: {"id": i, "type": "function", "function": {"name": "lire_fiche", "arguments": json.dumps({"id": i})}}
    msgs = [{"role": "system", "content": "Consignes.\n<session>\nClient connecté : X, numéro client 1\n</session>"},
            {"role": "user", "content": "Bonjour."},
            {"role": "assistant", "content": "", "tool_calls": [tc("a")]},
            {"role": "tool", "tool_call_id": "a", "content": "{\"nom\": \"X\"}"},
            {"role": "assistant", "content": "Bonjour X."},
            {"role": "user", "content": "Merci."}]
    outils = [{"type": "function", "function": {"name": "lire_fiche", "description": "d",
                                                "parameters": {"type": "object", "properties": {"id": {"type": "string"}}}}}]
    corps = json.dumps({"model": modele, "messages": msgs, "tools": outils, "add_generation_prompt": True}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/tokenize", data=corps, headers={"Content-Type": "application/json"})
    ids = json.load(urllib.request.urlopen(req, timeout=60)).get("tokens") or []
    canal, nl = [FIN_REPONSE, *CANAL], [FIN_REPONSE, *NL]

    def contient(m):
        return any(ids[i:i + len(m)] == m for i in range(len(ids) - len(m) + 1))
    vu = "corrige" if contient(canal) else ("actuel" if contient(nl) else None)
    if vu is None:   # sur un vrai vLLM, l'un des deux motifs est toujours là : son absence est un échec
        actif = bool(a_sec)
        note = "SIMULÉ : faux serveur à sec (aucun des deux motifs), compté actif" if a_sec else "aucun des deux motifs : gabarit inconnu"
    else:
        actif, note = vu == attendu, f"le serveur rend le motif du gabarit « {vu} »"
    return {"attendu": attendu, "vu": vu, "actif": actif, "note": note, "tokens": len(ids)}


# ------------------------------------------------------------------------------------------- sur le Mac : inscrire
def _remplacer(texte: str, cle: str, valeur: str, forcer: bool) -> tuple[str, str]:
    m = re.search(r"`" + re.escape(cle) + r" = ([^`]+)`", texte)
    if not m:
        raise SystemExit(f"REFUS : la ligne `{cle} = …` manque au protocole")
    avant = m.group(1).strip()
    if avant == valeur:
        return texte, f"{cle} déjà à {valeur}"
    if avant != "A_REMPLIR" and not forcer:
        raise SystemExit(f"REFUS : {cle} vaut déjà « {avant} » dans le protocole (≠ {valeur}) ; --forcer pour remplacer")
    return texte[:m.start()] + f"`{cle} = {valeur}`" + texte[m.end():], f"{cle} : {avant} → {valeur}"


def inscrire(seance: str, protocole: str, sortie_provenance: str | None = None, forcer: bool = False) -> dict:
    from charge.campagne_v9 import grille
    c = os.path.join(seance, "mise-au-point.json")
    if not os.path.exists(c):
        raise SystemExit(f"REFUS : {c} absent (la séance n'a pas écrit sa décision)")
    brut = open(c, "rb").read()
    d = json.loads(brut)
    L, gab = d.get("L_FINALE"), d.get("gabarit")
    if not isinstance(L, int) or L <= 0:
        raise SystemExit(f"REFUS : L_FINALE illisible dans {c} ({L!r}) : rien n'est inscrit")
    if gab not in GABARITS:
        raise SystemExit(f"REFUS : gabarit « {gab} » inconnu (actuel ou corrige)")
    if d.get("gabarit_sha256") != GABARITS[gab][1]:
        raise SystemExit(f"REFUS : empreinte du gabarit {d.get('gabarit_sha256')} ≠ {GABARITS[gab][1]}")
    f = os.path.join(RACINE, GABARITS[gab][0])
    if hashlib.sha256(open(f, "rb").read()).hexdigest() != GABARITS[gab][1]:
        raise SystemExit(f"REFUS : {GABARITS[gab][0]} n'a plus l'empreinte {GABARITS[gab][1]}")
    g = grille(L)
    texte = open(protocole).read()
    texte, n1 = _remplacer(texte, "L_FINALE", str(L), forcer)
    texte, n2 = _remplacer(texte, "GABARIT_26", gab, forcer)
    with open(protocole, "w") as h:
        h.write(texte)
    prov = {"seance": os.path.basename(os.path.normpath(seance)), "mise_au_point_sha256": hashlib.sha256(brut).hexdigest(),
            "L_FINALE": L, "grille_v9": g, "gabarit": gab, "gabarit_sha256": GABARITS[gab][1],
            "genou_temoin": d.get("genou_temoin"), "genou_corrige": d.get("genou_corrige"), "genou_retenu": d.get("genou_retenu"),
            "gain_au_genou": d.get("gain_au_genou"), "qualite": d.get("qualite"), "pourquoi_pas_corrige": d.get("pourquoi_pas_corrige"),
            "paliers_temoin": (d.get("temoin") or {}).get("joues"), "paliers_corrige": (d.get("corrige") or {}).get("joues"),
            "note": "inscrit dans le bloc v9 du protocole, non gelé (le gel est le commit qui porte la v9 remplie et son empreinte)"}
    sp = sortie_provenance or os.path.join(os.path.dirname(os.path.abspath(protocole)), "mise-au-point-v9.json")
    with open(sp, "w") as h:
        json.dump(prov, h, ensure_ascii=False, indent=1)
    return {"changements": [n1, n2], "provenance": sp, **prov}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    for nom in ("suivant", "genou"):
        x = s.add_parser(nom); x.add_argument("grille")
        x.add_argument("--montee", default=",".join(map(str, MONTEE))); x.add_argument("--pas", type=float, default=PAS)
        x.add_argument("--max-descente", type=int, default=MAX_DESCENTE); x.add_argument("--sortie")
    for nom in ("suivant_corrige", "genou_corrige"):
        x = s.add_parser(nom); x.add_argument("grille"); x.add_argument("--genou", type=int, required=True)
        x.add_argument("--pas", type=float, default=PAS); x.add_argument("--continuer", action="store_true")
    d = s.add_parser("decision"); d.add_argument("seance"); d.add_argument("--n-qualite", type=int, default=180); d.add_argument("--sortie")
    c = s.add_parser("controle_gabarit"); c.add_argument("--url", required=True); c.add_argument("--modele", required=True)
    c.add_argument("--attendu", choices=sorted(GABARITS), required=True); c.add_argument("--a-sec", action="store_true"); c.add_argument("--sortie")
    i = s.add_parser("inscrire"); i.add_argument("seance"); i.add_argument("--protocole", default=os.path.join(RACINE, "banc", "PROTOCOLE.md"))
    i.add_argument("--provenance"); i.add_argument("--forcer", action="store_true")
    a = p.parse_args()
    if a.cmd in ("suivant", "genou"):
        joues, m = lire_grille(a.grille), [int(x) for x in a.montee.split(",") if x.strip()]
        if a.cmd == "suivant":
            n = suivant(joues, m, a.pas, a.max_descente)
            print("" if n is None else n)
        else:
            r = genou(joues, m, a.pas, a.max_descente)
            if a.sortie:
                json.dump(r, open(a.sortie, "w"), ensure_ascii=False, indent=1)
            print(f"genou {r['genou']}/min ({r['forme']}) ; premier rejet au-dessus {r['rejet_au_dessus']} ; joués {r['joues']}")
    elif a.cmd == "suivant_corrige":
        n = suivant_corrige(lire_grille(a.grille), a.genou, a.pas, a.continuer)
        print("" if n is None else n)
    elif a.cmd == "genou_corrige":
        print(json.dumps(genou_corrige(lire_grille(a.grille), a.genou, a.pas), ensure_ascii=False))
    elif a.cmd == "decision":
        r = decision_seance(a.seance, a.n_qualite)
        if a.sortie:
            json.dump(r, open(a.sortie, "w"), ensure_ascii=False, indent=1)
        print(f"genou du témoin {r['genou_temoin']}/min ({r['forme_temoin']}) ; gabarit corrigé : genou {r['genou_corrige']}, "
              f"gain {r['gain_au_genou']}, qualité {(r['qualite'] or {}).get('ecart_points')} points ; RETENU : gabarit « {r['gabarit']} »"
              + (f" ({' ; '.join(r['pourquoi_pas_corrige'])})" if r["pourquoi_pas_corrige"] else "")
              + f" ; L_FINALE = {r['L_FINALE']} (genou retenu {r['genou_retenu']} × {FACTEUR_L})")
        sys.exit(0 if r["L_FINALE"] else 1)
    elif a.cmd == "controle_gabarit":
        r = controle_gabarit(a.url, a.modele, a.attendu, a.a_sec)
        if a.sortie:
            json.dump(r, open(a.sortie, "w"), ensure_ascii=False, indent=1)
        print(json.dumps(r, ensure_ascii=False))
    elif a.cmd == "inscrire":
        r = inscrire(a.seance, a.protocole, a.provenance, a.forcer)
        print(" ; ".join(r["changements"]) + f" ; grille v9 {r['grille_v9']} ; provenance : {r['provenance']} (rien n'est commité ni gelé)")


if __name__ == "__main__":
    main()
