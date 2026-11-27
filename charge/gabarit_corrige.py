"""Le gabarit corrigé (banc/analyses-16-11/RESULTATS.md § 1), sur un enregistrement en tokens.

Après un résultat d'outil, le modèle écrit d'abord un bloc de réflexion vide, `<|channel>thought\\n<channel|>` (4 tokens :
100, 45518, 107, 101), que le parseur retire ; le gabarit des outils figés (`c86277cb…`) remet `\\n` (107) à sa place
dans le prompt suivant (branche `continues_into_next`) : le prompt suivant diffère de « prompt + sortie » dès le premier
token généré, et le cache ne sert pas la sortie. Le gabarit corrigé
(`pod/tool_chat_template_gemma4_outils_figes_corrige.jinja`) réécrit le bloc vide à cet endroit.

Le rejeu sans robots (`charge/rejeu.py`) envoie les prompts enregistrés en tokens à `/v1/completions` : le gabarit servi n'y
joue aucun rôle. Le bras « gabarit corrigé » rejoue donc le même trafic **réécrit comme le gabarit corrigé l'aurait
rendu** : dans chaque prompt, chaque `<tool_response|>` (51) suivi de `\\n` (107) devient `<tool_response|>` suivi du bloc
vide (le seul endroit où le gabarit écrit 51 puis 107 est cette branche : un résultat d'outil suivi de la suite du même
tour du modèle). Les sorties enregistrées (longueurs générées) ne changent pas. Le contrôle (`recopie`) : la part des
sorties écrites après un outil que le prompt suivant reprend en entier (au jeton d'arrêt près) ; 87 % attendus après
correction sur l'enregistrement du 10/11 (RESULTATS.md § 1), contre presque 0 avant. Sur la machine, la qualité au calme
du gabarit corrigé est enregistrée aussi en tokens : le même contrôle y mesure ce que le vrai gabarit corrigé rend.

  python -m charge.gabarit_corrige corriger conversations.jsonl conversations-corrige.jsonl [--sortie bilan.json]
  python -m charge.gabarit_corrige recopie conversations.jsonl
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys

FIN_REPONSE = 51                       # <tool_response|>
NL = (107,)                            # « \n »
CANAL = (100, 45518, 107, 101)         # <|channel>thought\n<channel|> (tokenizer de Gemma 4, 26B et 31B identiques)


def corriger_ids(ids: list, fin: int = FIN_REPONSE, nl: tuple = NL, canal: tuple = CANAL) -> tuple[list, int]:
    """Le prompt rendu par le gabarit corrigé : chaque `fin` suivi de `nl` (pas en dernière position) devient `fin`
    suivi de `canal`. Renvoie (prompt, nombre de remplacements)."""
    out, n, i, L, k = [], 0, 0, len(ids), len(nl)
    while i < L:
        out.append(ids[i])
        if ids[i] == fin and tuple(ids[i + 1:i + 1 + k]) == nl and i + 1 + k <= L:
            out.extend(canal)
            n += 1
            i += 1 + k
            continue
        i += 1
    return out, n


def _appels(chemin: str):
    entete, par = None, collections.defaultdict(list)
    with open(chemin) as f:
        for brut in f:
            l = json.loads(brut)
            if l.get("type") == "entete":
                entete = l
            elif l.get("type") == "appel":
                par[l["conv"]].append(l)
    for v in par.values():
        v.sort(key=lambda a: a["appel"])
    return entete, par


def _empreinte(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def recopie(chemin: str, fin: int = FIN_REPONSE) -> dict:
    """Après un résultat d'outil (le prompt finit par `fin`), la sortie est-elle reprise en entier par le prompt suivant
    (au dernier token près, le jeton d'arrêt) ? Et après un message du client, pour comparer."""
    _, par = _appels(chemin)
    c = collections.Counter()
    tokens_repris = collections.Counter()
    for v in par.values():
        for a, b in zip(v, v[1:]):
            p, s, n = a["prompt_token_ids"], a.get("token_ids") or [], b["prompt_token_ids"]
            cle = "apres_outil" if p and p[-1] == fin else "apres_client"
            c[cle + "_total"] += 1
            if n[:len(p)] != p:
                c[cle + "_ne_prolonge_pas"] += 1
                continue
            i = 0
            while i < len(s) - 1 and len(p) + i < len(n) and n[len(p) + i] == s[i]:
                i += 1
            tokens_repris[cle] += i
            if i >= len(s) - 1:
                c[cle + "_recopiees"] += 1
    r = {}
    for cle in ("apres_outil", "apres_client"):
        t = c[cle + "_total"]
        r[cle] = {"appels": t, "recopiees": c[cle + "_recopiees"], "ne_prolonge_pas": c[cle + "_ne_prolonge_pas"],
                  "part_recopiee": round(c[cle + "_recopiees"] / t, 4) if t else None,
                  "tokens_repris_par_appel": round(tokens_repris[cle] / t, 2) if t else None}
    return r


def corriger_enregistrement(entree: str, sortie: str, fin: int = FIN_REPONSE, nl: tuple = NL, canal: tuple = CANAL) -> dict:
    """Réécrit l'enregistrement comme le gabarit corrigé l'aurait rendu ; l'en-tête garde la source et son empreinte."""
    remplacements, appels_touches, appels, tokens_avant, tokens_apres = 0, 0, 0, 0, 0
    with open(entree) as f, open(sortie, "w") as g:
        for brut in f:
            l = json.loads(brut)
            if l.get("type") == "entete":
                l = dict(l, gabarit_corrige={"source": entree, "source_sha256": _empreinte(entree),
                                             "regle": f"{fin} suivi de {list(nl)} → {fin} suivi de {list(canal)}",
                                             "pourquoi": "banc/analyses-16-11/RESULTATS.md § 1"})
            elif l.get("type") == "appel":
                appels += 1
                tokens_avant += len(l["prompt_token_ids"])
                ids, n = corriger_ids(l["prompt_token_ids"], fin, nl, canal)
                if n:
                    appels_touches += 1
                    remplacements += n
                    l = dict(l, prompt_token_ids=ids, tokens_cache=None)   # le cache enregistré ne vaut plus
                tokens_apres += len(ids)
            g.write(json.dumps(l, ensure_ascii=False) + "\n")
    return {"appels": appels, "appels_touches": appels_touches, "remplacements": remplacements,
            "tokens_prompt_par_appel_avant": round(tokens_avant / appels, 1) if appels else None,
            "tokens_prompt_par_appel_apres": round(tokens_apres / appels, 1) if appels else None,
            "recopie_avant": recopie(entree, fin), "recopie_apres": recopie(sortie, fin),
            "sortie_sha256": _empreinte(sortie)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    c = s.add_parser("corriger")
    c.add_argument("entree"); c.add_argument("sortie"); c.add_argument("--sortie-bilan", "--bilan", dest="bilan")
    c.add_argument("--canal", default=",".join(map(str, CANAL)), help="tokens du bloc vide (lus par le /tokenize du serveur)")
    c.add_argument("--nl", default=",".join(map(str, NL)))
    c.add_argument("--fin", type=int, default=FIN_REPONSE)
    r = s.add_parser("recopie"); r.add_argument("enregistrement"); r.add_argument("--fin", type=int, default=FIN_REPONSE)
    a = p.parse_args()
    if a.cmd == "corriger":
        ids = lambda x: tuple(int(v) for v in x.split(",") if v.strip())
        b = corriger_enregistrement(a.entree, a.sortie, a.fin, ids(a.nl), ids(a.canal))
        if a.bilan:
            json.dump(b, open(a.bilan, "w"), ensure_ascii=False, indent=1)
        ao, ap = b["recopie_avant"]["apres_outil"], b["recopie_apres"]["apres_outil"]
        print(f"gabarit corrigé : {b['remplacements']} blocs vides réécrits dans {b['appels_touches']}/{b['appels']} prompts ; "
              f"prompt moyen {b['tokens_prompt_par_appel_avant']} → {b['tokens_prompt_par_appel_apres']} tokens ; "
              f"sorties après outil reprises en entier {ao['recopiees']}/{ao['appels']} → {ap['recopiees']}/{ap['appels']}")
    else:
        print(json.dumps(recopie(a.enregistrement, a.fin), ensure_ascii=False))


if __name__ == "__main__":
    main()
