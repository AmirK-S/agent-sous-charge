"""Faux outil de rejeu forcé (répétition à sec) : la même interface qu'outils/rejeu_force.py d'E3
(side-session-notes/…/format-rejeu.md) ; lit l'enregistrement, vérifie son format, écrit des mesures factices."""
import argparse, json, sys

p = argparse.ArgumentParser()
s = p.add_subparsers(dest="cmd", required=True)
r = s.add_parser("rejouer"); r.add_argument("--entree", required=True); r.add_argument("--config", required=True)
r.add_argument("--lot", type=int, required=True); r.add_argument("--n", type=int); r.add_argument("--sortie", required=True)
j = s.add_parser("juger"); j.add_argument("--base"); j.add_argument("--candidat"); j.add_argument("--bruit", nargs="*")
j.add_argument("--sortie", required=True)
a = p.parse_args()
if a.cmd == "rejouer":
    L = [json.loads(l) for l in open(a.entree)]
    assert L[0]["type"] == "entete" and L[0]["service"] and L[0]["gabarit_sha256"], "en-tête incomplet"
    appels = [l for l in L[1:] if l["type"] == "appel"]
    par_conv = {}
    for x in appels:
        assert x["prompt_token_ids"] and x["token_ids"] and x["fin_raison"], "appel incomplet"
        par_conv.setdefault(x["conv"], []).append(x["appel"])
    assert all(v == sorted(v) and len(set(v)) == len(v) for v in par_conv.values()), "numéros d'appel en désordre"
    convs = list(par_conv)[: a.n] if a.n else list(par_conv)
    with open(a.sortie, "w") as f:
        for c in convs:
            f.write(json.dumps({"conv": c, "appels": len(par_conv[c]), "config": json.load(open(a.config)), "lot": a.lot}) + "\n")
    print(f"faux rejeu : {len(convs)} conversations, {len(appels)} appels")
else:
    json.dump({"faux": True, "ecart_logprob_moyen": 0.0, "kl_moyenne": 0.0, "accord_meilleur": 1.0},
              open(a.sortie, "w"))
