"""État, adresse SSH, arrêt et redémarrage d'une machine louée, pour le suivi côté Mac (pod/essai-h100-mac.sh).

  python3 pod/loueur_outils.py etat vast|runpod ID        # une ligne JSON : etat, hote, port, details
  python3 pod/loueur_outils.py demarrer vast|runpod ID
  python3 pod/loueur_outils.py arreter vast|runpod ID     # (tests et secours)
  python3 pod/loueur_outils.py detruire vast ID           # seulement après une copie vérifiée et la preuve (recuperer-cloture.sh)

États : « marche » (en marche, SSH possible), « arretee » (arrêtée, disque gardé : la minuterie l'a arrêtée faute de
copie confirmée), « demarrage » (en cours de démarrage), « absente » (détruite), « illisible ».
Sources, lues le 09/11 : Vast `GET /api/v0/instances/{id}/`, `PUT /api/v0/instances/{id}` avec {"state": "stopped"} ou
{"state": "running"} (docs.vast.ai/api-reference/instances/manage-instance), liste `GET /api/v1/instances/` ;
Runpod `GET /v1/pods/{id}`, `POST /v1/pods/{id}/stop`, `POST /v1/pods/{id}/start` (le démarrage suit la même forme
que l'arrêt documenté : à vérifier à la première reprise réelle).
Les clés sont lues par charge/cles.py et passées à curl par l'entrée standard, jamais affichées.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
from charge.cles import cle_runpod, cle_vast  # noqa: E402

VAST_API = os.environ.get("VAST_API") or os.environ.get("VAST_RACINE", "https://console.vast.ai").rstrip("/") + "/api/v0"  # VAST_RACINE (22/11) : autre hôte, ex. https://cloud.vast.ai quand console.vast.ai bloque l'adresse du Mac (403) ; VAST_API reste le repère du mode test
RUNPOD_REST = os.environ.get("RUNPOD_REST", "https://rest.runpod.io/v1")


def requete(methode: str, url: str, cle: str, corps=None) -> tuple[int, dict]:
    cmd = ["curl", "-s", "-m", "30", "-X", methode, "-H", "@-", "-H", "Content-Type: application/json", "-w", "\n%{http_code}", url]
    if corps is not None:
        cmd[1:1] = ["--data", json.dumps(corps)]
    r = subprocess.run(cmd, input=f"Authorization: Bearer {cle}\n", capture_output=True, text=True)
    texte, _, code = r.stdout.rpartition("\n")
    try:
        d = json.loads(texte) if texte.strip() else {}
    except ValueError:
        d = {"brut": texte[:200]}
    return int(code or 0), d


def liste_v1_contient(ident: str, cle: str) -> tuple[bool | None, str]:
    """(troisième relecture de Sol, location 1 du 22/11) la preuve d'absence : la liste v1 lue (HTTP 200, « instances »
    une liste dont chaque élément porte un identifiant entier ou une chaîne de chiffres). Rend True si l'instance y est,
    False si elle n'y est pas, None si la liste ne prouve rien."""
    code1, l = requete("GET", VAST_API.replace("/api/v0", "/api/v1") + "/instances/", cle)
    liste = l.get("instances") if isinstance(l, dict) else None
    bon_id = lambda x: isinstance(x, dict) and (isinstance(x.get("id"), int) and not isinstance(x.get("id"), bool)
                                                or isinstance(x.get("id"), str) and x["id"].isdigit())  # noqa: E731
    if code1 != 200 or not isinstance(liste, list) or not all(bon_id(x) for x in liste):
        return None, f"liste v1 illisible (HTTP {code1})"
    dans = any(str(x.get("id")) == str(ident) for x in liste)
    return dans, ("encore dans la liste v1" if dans else "absente de la liste v1")


def etat_vast(ident: str) -> dict:
    cle = cle_vast()
    code, d = requete("GET", f"{VAST_API}/instances/{ident}/", cle)
    if code not in (200, 404, 410):
        return {"etat": "illisible", "details": f"HTTP {code}"}
    i = None
    if code == 200:
        i = d.get("instances", d) if isinstance(d, dict) else d
        if isinstance(i, list):
            i = i[0] if i else None
    if not i:
        # (troisième passe de Sol du 23/11, P0) un 404 ou un 410 peut décrire un point d'API indisponible plutôt que
        # l'absence de l'instance : comme pour une instance vide, « absente » seulement si la liste v1 le prouve
        dans, pourquoi = liste_v1_contient(ident, cle)
        lu = "instance vide" if code == 200 else f"HTTP {code}"
        return {"etat": "absente" if dans is False else "illisible", "details": f"{lu}, {pourquoi}"}
    voulu, reel = i.get("intended_status"), i.get("actual_status")
    hote, port = None, None
    p = (i.get("ports") or {}).get("22/tcp")
    if i.get("public_ipaddr") and p:
        hote, port = str(i["public_ipaddr"]).strip(), int(p[0]["HostPort"])
    elif i.get("ssh_host") and i.get("ssh_port"):
        hote, port = str(i["ssh_host"]).strip(), int(i["ssh_port"])
    if voulu == "stopped" or i.get("cur_state") == "stopped" or reel in ("stopped", "exited"):
        e = "arretee"
    elif reel == "running":
        e = "marche"
    else:
        e = "demarrage"
    stockage = (i.get("storage_cost") or 0) * (i.get("disk_space") or 0) / 720 if i.get("storage_cost") else None
    return {"etat": e, "hote": hote, "port": port, "voulu": voulu, "reel": reel,
            "stockage_dollars_par_heure": round(stockage, 4) if stockage else None,
            "details": (i.get("status_msg") or "")[:120]}


def etat_runpod(ident: str) -> dict:
    cle = cle_runpod()
    code, d = requete("GET", f"{RUNPOD_REST}/pods/{ident}", cle)
    if code == 404:
        return {"etat": "absente", "details": "HTTP 404"}
    if code != 200:
        return {"etat": "illisible", "details": f"HTTP {code}"}
    statut = d.get("desiredStatus")
    ip, port = (d.get("publicIp") or "").strip() or None, (d.get("portMappings") or {}).get("22")
    e = "arretee" if statut in ("EXITED", "STOPPED") else ("marche" if statut == "RUNNING" and ip and port else "demarrage")
    return {"etat": e, "hote": ip, "port": int(port) if port else None, "voulu": statut, "details": ""}


def changer(loueur: str, ident: str, voulu: str) -> dict:
    if loueur == "vast":
        code, d = requete("PUT", f"{VAST_API}/instances/{ident}", cle_vast(), {"state": voulu})
    else:
        code, d = requete("POST", f"{RUNPOD_REST}/pods/{ident}/{'start' if voulu == 'running' else 'stop'}", cle_runpod())
    return {"ok": 200 <= code < 300 and (loueur != "vast" or bool(d.get("success"))), "details": f"HTTP {code} {json.dumps(d)[:150]}"}


def detruire_vast(ident: str) -> dict:
    """(relecture de Sol de l'atelier SGLang et 4 bits, P0) DELETE /api/v0/instances/{id}/ (docs.vast.ai, destroy instance) :
    appelé seulement par pod/recuperer-cloture.sh, après la copie vérifiée (taille et SHA-256) et la preuve déposée, quand
    la machine ne s'est pas détruite d'elle-même ; la destruction est ensuite vérifiée par l'état (« absente »)."""
    code, d = requete("DELETE", f"{VAST_API}/instances/{ident}/", cle_vast())
    return {"ok": 200 <= code < 300 or code in (404, 410), "details": f"HTTP {code} {json.dumps(d)[:150]}"}


def main() -> None:
    cmd, loueur, ident = sys.argv[1:4]
    if cmd == "etat":
        r = etat_vast(ident) if loueur == "vast" else etat_runpod(ident)
    elif cmd == "demarrer":
        r = changer(loueur, ident, "running")
    elif cmd == "arreter":
        r = changer(loueur, ident, "stopped")
    elif cmd == "detruire" and loueur == "vast":
        r = detruire_vast(ident)
    else:
        raise SystemExit(f"commande inconnue : {cmd}")
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
