"""Lecture des clés d'Amir, en un seul endroit, jamais affichées (sauf `--imprimer`, pour une variable de script).

Formats réels (vérifiés le 08/11 en lisant les noms des champs, jamais les valeurs) :
- Runpod : `~/.runpod/config.toml`, section `[default]`, champ `api_key` (on accepte aussi `apikey`, et le champ
  hors section) ; lu avec tomllib, pas avec une expression régulière.
- Vast.ai : `~/.config/vastai/vast_api_key`, la clé seule (écrite par `pod/configurer-cle-vast.sh`, sans fin de ligne).
- OpenRouter : variable OPENROUTER_API_KEY, sinon `~/.config/openrouter/env`, ligne `OPENROUTER_API_KEY=…`
  (on accepte `export`, des espaces autour du `=`, des guillemets, des lignes de commentaire).
Une clé absente ou vide lève `CleAbsente`, avec le chemin et le champ attendus, jamais la valeur.

  python3 charge/cles.py runpod            # dit seulement si la clé est lisible (code 0) ou non (code 1)
  K=$(python3 charge/cles.py runpod --imprimer)
Bibliothèque standard seulement (Python 3.11 ou plus, pour tomllib).
"""
from __future__ import annotations

import os
import re
import sys


class CleAbsente(Exception):
    pass


def _texte(v) -> str | None:
    return v.strip() if isinstance(v, str) and v.strip() else None


def cle_runpod(chemin: str = "~/.runpod/config.toml") -> str:
    import tomllib
    chemin = os.path.expanduser(chemin)
    try:
        with open(chemin, "rb") as f:
            d = tomllib.load(f)
    except OSError as e:
        raise CleAbsente(f"Runpod : {chemin} illisible ({e.strerror})") from None
    except tomllib.TOMLDecodeError as e:
        raise CleAbsente(f"Runpod : {chemin} n'est pas du TOML valide ({e})") from None
    for section in (d.get("default"), d):
        if isinstance(section, dict):
            for nom in ("api_key", "apikey"):
                v = _texte(section.get(nom))
                if v:
                    return v
    raise CleAbsente(f"Runpod : aucun champ api_key (ni apikey) non vide dans {chemin}, section [default] ou hors section")


def cle_vast(chemin: str = "~/.config/vastai/vast_api_key") -> str:
    chemin = os.path.expanduser(chemin)
    try:
        v = _texte(open(chemin).read())
    except OSError as e:
        raise CleAbsente(f"Vast : {chemin} illisible ({e.strerror})") from None
    if not v:
        raise CleAbsente(f"Vast : {chemin} est vide")
    return v


_LIGNE = re.compile(r"^\s*(?:export\s+)?OPENROUTER_API_KEY\s*=\s*(.*?)\s*$")


def cle_openrouter(chemin: str = "~/.config/openrouter/env") -> str:
    v = _texte(os.environ.get("OPENROUTER_API_KEY"))
    if v:
        return v
    chemin = os.path.expanduser(chemin)
    try:
        lignes = open(chemin).read().splitlines()
    except OSError as e:
        raise CleAbsente(f"OpenRouter : {chemin} illisible ({e.strerror})") from None
    for ligne in lignes:
        if ligne.lstrip().startswith("#"):
            continue
        m = _LIGNE.match(ligne)
        if m:
            v = _texte(m.group(1).strip('"').strip("'"))
            if v:
                return v
    raise CleAbsente(f"OpenRouter : aucune ligne OPENROUTER_API_KEY=… non vide dans {chemin}")


LECTEURS = {"runpod": cle_runpod, "vast": cle_vast, "openrouter": cle_openrouter}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in LECTEURS:
        print(f"usage : cles.py {{{','.join(LECTEURS)}}} [--imprimer] [--chemin FICHIER]", file=sys.stderr)
        raise SystemExit(2)
    args = sys.argv[2:]
    chemin = args[args.index("--chemin") + 1] if "--chemin" in args else None
    try:
        cle = LECTEURS[sys.argv[1]](chemin) if chemin else LECTEURS[sys.argv[1]]()
    except CleAbsente as e:
        print(f"CLÉ ABSENTE : {e}", file=sys.stderr)
        raise SystemExit(1)
    if "--imprimer" in args:
        sys.stdout.write(cle)
    else:
        print(f"clé {sys.argv[1]} lisible ({len(cle)} caractères)", file=sys.stderr)


if __name__ == "__main__":
    main()
