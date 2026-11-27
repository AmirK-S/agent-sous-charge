"""(porte 0 du moonshot) Le recoupement d'une conversion du rejeu par le VRAI `apply_chat_template` de transformers, sur la
machine (le venv de vLLM, $W/venv, a transformers ; le Mac ne l'a pas) : le convertisseur (charge/convertir_rejeu.py) rend
les gabarits par jinja2 « comme transformers » ; ici, sur un échantillon d'appels répartis dans l'enregistrement, les
mêmes messages et outils sont rendus par transformers et retokenisés par son tokenizer, puis comparés au rejeu converti :
- le prompt rendu (texte) identique ;
- ses jetons identiques à ceux du rejeu converti (`prompt_token_ids`) ;
- la réponse (ce que le gabarit écrit après l'invite, retokenisé) identique à `token_ids`.
Le résultat (recoupement.json) est lu par `python -m charge.x30 controle_conversion --recoupement` (bloquant).

  $W/venv/bin/python pod/atelier/recouper_gabarit.py ENTREE SORTIE --cible SNAPSHOT --source-tokenizer GEMMA \
      [--session-a-part] [--n 40] [--resultat recoupement.json]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(ICI)))
from charge import convertir_rejeu as cv  # noqa: E402


def lire_appels(chemin: str) -> list[dict]:
    out = []
    with open(chemin) as f:
        f.readline()
        for l in f:
            if l.strip():
                a = json.loads(l)
                if a.get("type") == "appel":
                    out.append(a)
    return out


def recouper(entree: str, sortie: str, cible_dir: str, source_dir, n: int = 40, session_a_part: bool = False,
             tokenizer=None, cible=None) -> dict:
    """Le recoupement ; `tokenizer` : un objet à la manière de transformers (apply_chat_template, __call__) pour les
    tests, sinon AutoTokenizer du dossier du candidat, hors ligne ; `cible` : le rendu du convertisseur (sinon
    CibleLocale du même dossier, celui que candidats.sh a donné au convertisseur)."""
    cible = cible or cv.CibleLocale(cible_dir)
    if tokenizer is None:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        import transformers
        tokenizer = transformers.AutoTokenizer.from_pretrained(cible_dir, local_files_only=True)
        version = transformers.__version__
    else:
        version = getattr(tokenizer, "version", "faux")
    source = cv.CibleLocale(source_dir, avec_gabarit=False) if isinstance(source_dir, str) else source_dir
    fe, _ = cv._dossier_entree(entree)
    a_src = lire_appels(fe)
    a_cnv = lire_appels(os.path.join(sortie, cv.FICHIER_ENREGISTREMENT))
    if len(a_cnv) > len(a_src) or not a_cnv:
        return {"echantillon": 0, "raison": f"{len(a_cnv)} appels convertis pour {len(a_src)} enregistrés", "transformers": version}
    pas = max(1, len(a_cnv) // max(1, n))
    idx = list(range(0, len(a_cnv), pas))[:n]
    r = {"echantillon": 0, "rendus_identiques": 0, "jetons_identiques": 0, "reponses_identiques": 0, "transformers": version,
         "session_a_part": session_a_part, "premier_ecart": None, "indices": idx}

    def texte(x):
        if isinstance(x, str):
            return x
        if isinstance(x, dict) and "input_ids" in x:   # (transformers 5 : un BatchEncoding si on le demande)
            raise TypeError("apply_chat_template a rendu des jetons, pas du texte")
        return str(x)

    def jetons(t):
        e = tokenizer(t, add_special_tokens=False)
        return list(e["input_ids"] if isinstance(e, dict) or hasattr(e, "keys") else e.input_ids)

    for i in idx:
        a, b = a_src[i], a_cnv[i]
        if (a.get("conv"), a.get("appel")) != (b.get("conv"), b.get("appel")):
            r["premier_ecart"] = r["premier_ecart"] or f"appel {i} : ordre différent ({a.get('conv')} / {b.get('conv')})"
            continue
        r["echantillon"] += 1
        msgs, outils, rep, _ = cv.messages_de_l_appel(a, source, session_a_part)
        try:
            ref = texte(tokenizer.apply_chat_template(msgs, tools=outils or None, add_generation_prompt=True, tokenize=False))
            avec = texte(tokenizer.apply_chat_template(msgs + [rep], tools=outils or None, add_generation_prompt=False, tokenize=False))
        except Exception as e:  # noqa: BLE001 (un gabarit qui refuse est un écart, dit)
            r["premier_ecart"] = r["premier_ecart"] or f"appel {i} : apply_chat_template refuse : {type(e).__name__} : {e}"[:300]
            continue
        ids = jetons(ref)
        if ids == b["prompt_token_ids"]:
            r["jetons_identiques"] += 1
        elif r["premier_ecart"] is None:
            k = next((j for j, (x, y) in enumerate(zip(ids, b["prompt_token_ids"])) if x != y), min(len(ids), len(b["prompt_token_ids"])))
            r["premier_ecart"] = f"appel {i} ({a.get('conv')}) : jetons du prompt différents dès la position {k} ({len(ids)} contre {len(b['prompt_token_ids'])})"
        suite, _ = cv._suffixe_reponse(avec, ref)
        if jetons(suite) == b["token_ids"]:
            r["reponses_identiques"] += 1
        # le rendu du convertisseur (jinja2, charge.convertir_rejeu.CibleLocale) comparé au texte de transformers
        ours = cible.rendre(msgs, outils, True)
        if ours == ref:
            r["rendus_identiques"] += 1
        elif r["premier_ecart"] is None:
            k = next((j for j, (x, y) in enumerate(zip(ours, ref)) if x != y), min(len(ours), len(ref)))
            r["premier_ecart"] = f"appel {i} ({a.get('conv')}) : texte différent dès le caractère {k} : {ref[max(0, k - 40):k + 40]!r} / {ours[max(0, k - 40):k + 40]!r}"
    return r


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("entree")
    p.add_argument("sortie")
    p.add_argument("--cible", required=True)
    p.add_argument("--source-tokenizer", required=True)
    p.add_argument("--session-a-part", action="store_true")
    p.add_argument("--n", type=int, default=40)
    p.add_argument("--resultat", default="")
    a = p.parse_args(argv)
    try:
        r = recouper(a.entree, a.sortie, a.cible, a.source_tokenizer, a.n, a.session_a_part)
    except Exception as e:  # noqa: BLE001 (transformers absent, tokenizer illisible : dit, jamais une trace)
        r = {"echantillon": 0, "raison": f"{type(e).__name__} : {e}"[:400]}
    if a.resultat:
        json.dump(r, open(a.resultat, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in r.items() if k != "indices"}, ensure_ascii=False))
    e = r.get("echantillon") or 0
    return 0 if e and r.get("rendus_identiques") == e and r.get("jetons_identiques") == e and r.get("reponses_identiques") == e else 1


if __name__ == "__main__":
    sys.exit(main())
