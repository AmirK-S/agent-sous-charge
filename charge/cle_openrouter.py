"""La marge de la clé OpenRouter des robots, lue avant de louer et avant de dépenser (relance v10, mesures/v10-23-11.md).

Le 23/11, la clé des robots (« test de charge ») avait sa propre limite (150 $, puis 200 $), distincte du crédit du compte
(en recharge automatique) : à la limite, OpenRouter répond HTTP 403 « Key limit exceeded (total limit) » à chaque appel.
Rien ne la lisait avant la séance. Ici : `GET https://openrouter.ai/api/v1/key` rend `limit`, `usage` et `limit_remaining`
de la clé qui appelle ; la campagne refuse de partir si `limit_remaining` ne couvre pas le besoin (le reste du plafond des
robots de la page de dépense) plus une marge.

La marge : max(MARGE_MIN_USD, MARGE_PART × besoin), soit 6,60 $ pour un plafond de 33 $. Pourquoi : le compteur d'OpenRouter
suit la dépense avec un retard, des appels sont en vol au moment de la lecture, et la clé peut servir ailleurs pendant la
séance (au 23/11, la dépense de la clé a monté plus vite que nos seuls journaux : voir le rapport). Une clé sans limite
propre (`limit` nul) passe : c'est alors le crédit du compte qui borne, en recharge automatique.

La clé n'est jamais affichée ni écrite : ni dans la sortie, ni dans le fichier rendu, ni dans un message d'erreur (seuls
les champs chiffrés sont gardés ; `label`, qui montre une partie de la clé, est écarté).

  python -m charge.cle_openrouter verifier --besoin 33 [--sortie f.json] [--url URL]
  # code 0 : marge suffisante ; 3 : marge insuffisante ; 4 : marge illisible (clé absente, réseau, réponse inattendue)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.request

URL_CLE = "https://openrouter.ai/api/v1/key"
MARGE_MIN_USD = 5.0
MARGE_PART = 0.20
CHAMPS = ("limit", "usage", "limit_remaining", "limit_reset", "is_free_tier", "usage_daily", "usage_weekly", "usage_monthly")


class MargeIllisible(Exception):
    """La marge ne se lit pas ; le message ne contient jamais la clé."""


def marge(besoin_usd: float) -> float:
    return round(max(MARGE_MIN_USD, MARGE_PART * float(besoin_usd)), 2)


def _sans_cle(texte: str, cle: str | None) -> str:
    t = str(texte)
    if cle:
        t = t.replace(cle, "[clé masquée]")
    return t[:300]


def lire(cle: str | None, url: str = URL_CLE, ouvrir=None, delai_s: float = 20.0, essais: int = 3,
         pause_s: float = 2.0) -> dict:
    """Les champs chiffrés de la clé (CHAMPS), ou MargeIllisible. `ouvrir(requete, timeout)` : urllib par défaut (tests :
    une fausse). Une URL file:// (répétition à sec seulement, refusée par les scripts hors de l'à sec) se lit sans clé."""
    ouvrir = ouvrir or urllib.request.urlopen
    if not url.startswith("file://") and not cle:
        raise MargeIllisible("clé OpenRouter absente (~/.config/openrouter/env) : Amir la saisit lui-même")
    derniere = None
    for essai in range(max(1, essais)):
        try:
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {cle}"} if cle else {})
            with ouvrir(req, timeout=delai_s) as r:
                code = getattr(r, "status", None) or r.getcode()
                corps = r.read()
            if code is not None and code != 200:     # (une URL file:// n'a pas de code)
                raise MargeIllisible(f"HTTP {code}")
            d = json.loads(corps)
            d = d.get("data", d) if isinstance(d, dict) else None
            if not isinstance(d, dict) or "usage" not in d or "limit" not in d:
                raise MargeIllisible("réponse sans les champs limit et usage")
            out = {k: d.get(k) for k in CHAMPS if k in d}
            for k in ("limit", "usage", "limit_remaining"):
                v = out.get(k)
                if v is not None and not isinstance(v, (int, float)):
                    raise MargeIllisible(f"champ {k} non numérique")
            if out.get("limit") is not None and out.get("limit_remaining") is None:
                out["limit_remaining"] = round(out["limit"] - (out.get("usage") or 0), 6)
            return out
        except urllib.error.HTTPError as e:
            derniere = f"HTTP {e.code}"
            if e.code in (401, 403):
                break          # la clé elle-même est refusée : inutile de réessayer
        except MargeIllisible as e:
            derniere = _sans_cle(e, cle)
        except (urllib.error.URLError, OSError, ValueError) as e:
            derniere = _sans_cle(f"{type(e).__name__} : {getattr(e, 'reason', e)}", cle)
        if essai < essais - 1:
            time.sleep(pause_s)
    raise MargeIllisible(_sans_cle(f"lecture de la clé impossible ({derniere})", cle))


def _d(x) -> str:
    return "?" if x is None else f"{float(x):.2f}"


def verdict(info: dict, besoin_usd: float, marge_usd: float | None = None) -> dict:
    """{ok, raison, besoin_usd, marge_usd, exige_usd, limit, usage, limit_remaining, limite_a_demander_usd}."""
    m = marge(besoin_usd) if marge_usd is None else round(float(marge_usd), 2)
    exige = round(float(besoin_usd) + m, 2)
    lim, use, rest = info.get("limit"), info.get("usage"), info.get("limit_remaining")
    r = {"besoin_usd": round(float(besoin_usd), 2), "marge_usd": m, "exige_usd": exige, "limit": lim, "usage": use,
         "limit_remaining": rest, "limite_a_demander_usd": None}
    if lim is None:
        r.update(ok=True, raison="clé sans limite propre : le crédit du compte borne (recharge automatique)")
        return r
    if rest is None or rest < exige:
        # la limite à demander à Amir : la dépense déjà faite plus ce qu'il faut, arrondie aux 5 $ du dessus
        a = int(math.ceil(((use or 0) + exige) / 5.0) * 5)
        r.update(ok=False, limite_a_demander_usd=a,
                 raison=(f"marge de la clé insuffisante : {_d(rest)} $ restants (limite {_d(lim)} $, dépensé {_d(use)} $), il faut "
                         f"{exige} $ ({besoin_usd:g} $ de plafond des robots + {m:g} $ de marge) : demander à Amir de porter "
                         f"la limite de la clé à {a} $ au moins"))
        return r
    r.update(ok=True, raison=f"marge de la clé suffisante : {_d(rest)} $ restants pour {exige:.2f} $ exigés (limite {_d(lim)} $, dépensé {_d(use)} $)")
    return r


def main(argv=None) -> int:
    from charge.robots import charger_cle_openrouter
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    v = s.add_parser("verifier")
    v.add_argument("--besoin", type=float, required=True, help="dollars de robots que la séance peut encore dépenser")
    v.add_argument("--marge", type=float, default=None, help="dollars en plus (défaut : max(5 $, 20 % du besoin))")
    v.add_argument("--url", default=URL_CLE)
    v.add_argument("--sortie", default="", help="fichier JSON du verdict (sans la clé)")
    a = p.parse_args(argv)
    url = a.url
    cle = None if url.startswith("file://") else charger_cle_openrouter()
    try:
        info = lire(cle, url)
    except MargeIllisible as e:
        r = {"ok": False, "illisible": True, "raison": f"marge de la clé illisible : {e}", "besoin_usd": a.besoin}
        code = 4
    else:
        r = verdict(info, a.besoin, a.marge)
        code = 0 if r["ok"] else 3
    r["url"] = url if url.startswith("file://") else URL_CLE
    r["heure"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    texte = json.dumps(r, ensure_ascii=False)
    if cle and cle in texte:      # défense en profondeur : jamais la clé dans ce qui sort
        texte = texte.replace(cle, "[clé masquée]")
    if a.sortie:
        with open(a.sortie, "w") as f:
            f.write(texte + "\n")
    print(r["raison"])
    return code


if __name__ == "__main__":
    sys.exit(main())
