"""La sonde de variante du serveur MCP du banc (relance du 22/11, bloquant trouvé par l'agent v10) : le serveur de
l'atelier tournait SANS variante alors que la qualité au calme joue le client en « maxi » (pod/atelier/qualite_calme.sh) ;
la variante change, côté serveur, les sorties des outils (court, calcule, parallele) et leurs descriptions (rigueur,
mcp_banque/banque/outils.py PRECISIONS_RIGUEUR). La sonde lit le catalogue (tools/list, JSON-RPC sur HTTP) et dit si les
descriptions portent la précision « rigueur » ; « maxi » la contient toujours.

  python -m charge.sonde_mcp <url du serveur MCP> --attendu maxi     # code 0 si la variante vue est cohérente, 1 sinon, 2 illisible
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request

ENTETES = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}


def _poster(url: str, corps: dict, session: str | None, delai: float) -> tuple[dict | None, str | None]:
    e = dict(ENTETES)
    if session:
        e["mcp-session-id"] = session
    r = urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(corps).encode(), headers=e, method="POST"),
                               timeout=delai)
    s = r.headers.get("mcp-session-id") or session
    brut = r.read().decode() or ""
    if not brut.strip():
        return None, s
    if brut.lstrip().startswith("{"):
        return json.loads(brut), s
    for l in brut.splitlines():   # réponse en flux d'événements
        if l.startswith("data:"):
            return json.loads(l[5:].strip()), s
    return None, s


def lister_outils(url: str, delai: float = 20.0) -> list[dict]:
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "sonde", "version": "1"}}}
    _, s = _poster(url, init, None, delai)
    _poster(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, s, delai)
    r, _ = _poster(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, s, delai)
    return ((r or {}).get("result") or {}).get("tools") or []


def rigueur_vue(outils: list[dict]) -> bool:
    """Vrai si une description d'argument porte une précision de PRECISIONS_RIGUEUR (le serveur a « rigueur »)."""
    from mcp_banque.banque.outils import PRECISIONS_RIGUEUR
    for o in outils:
        props = ((o.get("inputSchema") or o.get("input_schema") or {}).get("properties") or {})
        for (outil, arg), precision in PRECISIONS_RIGUEUR.items():
            if o.get("name") == outil and precision[:40] in str((props.get(arg) or {}).get("description") or ""):
                return True
    return False


def juger(outils: list[dict], attendu: str) -> dict:
    """La variante attendue (« maxi », ou « » / « aucune » pour la référence) contre ce que le catalogue montre."""
    from mcp_banque.banque.variante import variante
    morceaux = variante("" if attendu in ("", "aucune") else attendu)
    vu = rigueur_vue(outils)
    ok = bool(outils) and (vu == ("rigueur" in morceaux))
    return {"ok": ok, "outils": len(outils), "rigueur_vue": vu, "rigueur_attendue": "rigueur" in morceaux, "attendu": attendu}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("url"); p.add_argument("--attendu", default="maxi"); p.add_argument("--delai", type=float, default=20.0)
    a = p.parse_args(argv)
    try:
        r = juger(lister_outils(a.url, a.delai), a.attendu)
    except Exception as e:  # noqa: BLE001 — serveur muet ou réponse illisible : la sonde le dit, code 2
        print(json.dumps({"ok": False, "erreur": str(e)[:300]}, ensure_ascii=False))
        return 2
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
