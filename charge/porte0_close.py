"""(location commune porte 0 + épinglage, relecture de Sol du 20/11, P0) Les configurations d'une grille qui ne sont pas
closes dans l'atelier (état « fini », « refuse » ou « saute » dans <atelier>/balayage/<NOM>/etat) : imprimées séparées par
des espaces, rien si toutes sont closes. pod/atelier/porte0-epinglage.sh n'ajoute la grille de l'épinglage qu'avec une
sortie vide (et un balayage sorti sans erreur).

  python -m charge.porte0_close <grille.yaml> <dossier de l'atelier>
  python -m charge.porte0_close <grille.yaml> <dossier de l'atelier> --bilan   # une ligne par configuration
"""
from __future__ import annotations

import os
import sys

CLOS = ("fini", "refuse", "saute")


def ouvertes(grille: str, atelier: str) -> list[str]:
    import yaml
    out = []
    for c in yaml.safe_load(open(grille, encoding="utf-8"))["configs"]:
        f = os.path.join(atelier, "balayage", c["NOM"], "etat")
        if (open(f).read().strip() if os.path.exists(f) else "") not in CLOS:
            out.append(c["NOM"])
    return out


def bilan(grille: str, atelier: str) -> list[str]:
    """(essai LFM2, relecture de Sol du 21/11, point 8) une ligne par configuration de la grille, jouée ou non : son état
    (balayage/<NOM>/etat et sa raison), et pour un candidat son verdict (charge.x30.verdict_porte0) ou « non joué »."""
    import json
    import yaml
    from charge import x30
    res = []
    f = os.path.join(atelier, "resultats.jsonl")
    if os.path.exists(f):
        for l in open(f, encoding="utf-8"):
            try:
                res.append(json.loads(l))
            except ValueError:
                pass
    v = {c["config"]: c for c in (x30.verdict_porte0(res) or {}).get("candidats") or []}
    out = []
    for c in yaml.safe_load(open(grille, encoding="utf-8"))["configs"]:
        d = os.path.join(atelier, "balayage", c["NOM"])
        lire = lambda n: open(os.path.join(d, n)).read().strip() if os.path.exists(os.path.join(d, n)) else ""   # noqa: E731
        joue = any(e.get("type") == "essai" and e.get("config") == c["NOM"] for e in res)
        # (seconde relecture de Sol, point 4) toujours l'état et la raison ; une configuration jamais atteinte distinguée
        # d'une recherche commencée puis interrompue
        etat = lire("etat") or ("commencée puis interrompue (temps ou arrêt)" if joue else "jamais atteinte (temps ou arrêt)")
        raison = lire("raison")
        fin = f" ; état {etat}" + (f" ({raison})" if raison else "")
        if c.get("temoin_seul"):
            t = [(e.get("temoin"), e["debit"], e["etat"]) for e in res if e.get("type") == "essai" and e.get("config") == c["NOM"]]
            # (troisième relecture de Sol, point 3) le refus du service du témoin (ligne « temoin », champ erreur)
            err = [f"{e.get('moment')} : {str(e['erreur'])[:200]}" for e in res
                   if e.get("type") == "temoin" and e.get("config") == c["NOM"] and e.get("erreur")]
            out.append(f"{c['NOM']} : témoin {t or 'non joué'}" + (f" ; service refusé ({'; '.join(err)})" if err else "") + fin)
        elif c["NOM"] in v:
            x = v[c["NOM"]]
            out.append(f"{c['NOM']} : {x['verdict']} (essais {x['essais']}, tenu {x['tenu_par_min']}, seuil {(x30.verdict_porte0(res) or {}).get('seuil_par_min')})" + fin)
        else:
            out.append(f"{c['NOM']} : non joué" + fin)
    return out


if __name__ == "__main__":
    if sys.argv[3:] == ["--bilan"]:
        print("\n".join(bilan(sys.argv[1], sys.argv[2])))
    else:
        print(" ".join(ouvertes(sys.argv[1], sys.argv[2])))
