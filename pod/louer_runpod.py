"""Loue la H100 SXM de l'essai rapide chez Runpod, puis passe la main à pod/essai-h100-mac.sh (voir pod/louer-runpod.sh).

Sources lues le 08/11 : création `POST https://rest.runpod.io/v1/pods` (docs.runpod.io/api-reference/pods/POST/pods :
`gpuTypeIds`, `gpuCount`, `cloudType`, `minVCPUPerGPU`, `minRAMPerGPU` en Go, `allowedCudaVersions`, `containerDiskInGb`,
`ports`, `env`) ; stock et prix par GraphQL (`gpuTypes { lowestPrice(input: {gpuCount, secureCloud, minVcpuCount,
minMemoryInGb}) }`) ; suppression `DELETE /v1/pods/{id}`, puis `GET /v1/pods/{id}` qui répond 404 « pod not found »
quand le pod n'existe plus (constaté au test à blanc du 08/11). Le compte n'est jamais modifié : la clé SSH passe par la
variable `PUBLIC_KEY` du pod.

Étapes : empreinte de l'image relue au registre ; stock et prix, Community d'abord puis Secure ; arrêt si le prix réel
(carte + 180 Go de disque de conteneur à 0,10 $/Go/mois) dépasse le plafond (4,10 $/h) ; création ; attente d'une adresse
publique, d'un port 22 et d'un SSH qui répond, 15 min au plus ; sinon suppression, vérification, et
« LA MACHINE EXISTE PEUT-ÊTRE ENCORE » si elle n'est pas confirmée ; fichier de la machine sous
~/.cache/agent-sous-charge/seances/ ; commande de pod/essai-h100-mac.sh --loueur runpod (lancée avec --enchainer).
Tests à sec : RUNPOD_REST, RUNPOD_GRAPHQL (fausse API), IMAGE_DIGEST_LU, SSH_TEST.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(ICI)
sys.path.insert(0, DEPOT)
sys.path.insert(0, ICI)
from charge.cles import CleAbsente, cle_runpod  # noqa: E402
import louer_vast  # noqa: E402
from louer_vast import ALERTE, DIGEST, IMAGE, TAG, digest_registre, dire, ssh_repond  # noqa: E402

louer_vast.PREFIXE[0] = "louer-runpod"

REST = os.environ.get("RUNPOD_REST", "https://rest.runpod.io/v1")
GRAPHQL = os.environ.get("RUNPOD_GRAPHQL", "https://api.runpod.io/graphql")
CARTE = "NVIDIA H100 80GB HBM3"   # la SXM (« H100 SXM » dans l'affichage de Runpod)
# Démarrage du conteneur : poser la clé publique (variable PUBLIC_KEY du pod), lancer sshd, puis rester en vie.
DEMARRAGE_SSH = ("mkdir -p /root/.ssh /run/sshd && chmod 700 /root/.ssh && "
                 "printf '%s\\n' \"$PUBLIC_KEY\" >> /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys && "
                 "ssh-keygen -A && /usr/sbin/sshd && exec sleep infinity")
DISQUE_PAR_GO_MOIS = 0.10          # disque de conteneur, $/Go/mois (tarifs Runpod)


class ErreurApi(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


def requete(methode: str, url: str, corps, cle: str) -> tuple[int, dict]:
    cmd = ["curl", "-s", "-m", "60", "-X", methode, "-H", "@-", "-H", "Content-Type: application/json",
           "-w", "\n%{http_code}", url]
    if corps is not None:
        cmd[1:1] = ["--data", json.dumps(corps)]
    r = subprocess.run(cmd, input=f"Authorization: Bearer {cle}\n", capture_output=True, text=True)
    texte, _, code = r.stdout.rpartition("\n")
    try:
        d = json.loads(texte) if texte.strip() else {}
    except ValueError:
        d = {"brut": texte[:300]}
    return int(code or 0), d


def stock(cle: str, communautaire: bool, vcpu: int, ram: int) -> dict | None:
    q = ('query { gpuTypes(input: {id: "%s"}) { id displayName lowestPrice(input: {gpuCount: 1, secureCloud: %s, '
         'minVcpuCount: %d, minMemoryInGb: %d}) { uninterruptablePrice stockStatus minVcpu minMemory } } }'
         % (CARTE, "false" if communautaire else "true", vcpu, ram))
    code, d = requete("POST", GRAPHQL, {"query": q}, cle)
    if code != 200 or "errors" in d:
        raise ErreurApi(f"GraphQL : HTTP {code} {json.dumps(d)[:200]}")
    lp = ((d.get("data") or {}).get("gpuTypes") or [{}])[0].get("lowestPrice") or {}
    return lp if lp.get("uninterruptablePrice") else None


def prix_reel(prix_carte: float, disque: float) -> float:
    return prix_carte + DISQUE_PAR_GO_MOIS * disque / 730


def supprimer(cle: str, ident: str, attente_s: float) -> bool:
    code, d = requete("DELETE", f"{REST}/pods/{ident}", None, cle)
    dire(f"suppression demandée : HTTP {code}")
    for _ in range(6):
        time.sleep(attente_s)
        code, d = requete("GET", f"{REST}/pods/{ident}", None, cle)
        if code == 404:
            dire(f"vérifié : le pod {ident} n'existe plus (404)")
            return True
        dire(f"vérification : HTTP {code}")
    return False


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--plafond", type=float, default=4.10, help="$/h, prix réel avec le disque")
    p.add_argument("--disque", type=int, default=180, help="disque de conteneur (poids du modèle ; effacé à l'arrêt)")
    p.add_argument("--volume", type=int, default=20,
                   help="volume /workspace (données de la séance ; survit à l'arrêt, 0,20 $/Go/mois arrêté)")
    p.add_argument("--vcpu", type=int, default=16)
    p.add_argument("--ram-go", type=int, default=64)
    p.add_argument("--nuages", default="COMMUNITY,SECURE", help="ordre d'essai")
    p.add_argument("--cle-ssh", default="~/.ssh/runpod_ed25519.pub")
    p.add_argument("--seance", choices=["essai", "reperage"], default="essai",
                   help="séance enchaînée : essai (pod/essai-h100-mac.sh) ou repérage (pod/reperage-h100-mac.sh)")
    p.add_argument("--nom", default=None, help="par défaut <séance>-h100-<date>")
    p.add_argument("--env", default=None, help="variables pour le script de la machine, passées à la séance (--env)")
    p.add_argument("--attente-max-s", type=float, default=900)
    p.add_argument("--periode-s", type=float, default=10)
    p.add_argument("--chercher-seulement", action="store_true", help="affiche ce qui serait loué, ne loue rien")
    p.add_argument("--enchainer", action="store_true", help="lance pod/essai-h100-mac.sh une fois la machine prête")
    a = p.parse_args()
    a.nom = a.nom or f"{a.seance}-h100-" + time.strftime("%Y%m%d-%H%M")
    dest = os.path.expanduser(os.environ.get("DEST", "~/.cache/agent-sous-charge/seances"))
    os.makedirs(dest, exist_ok=True)
    try:
        cle = cle_runpod()
    except CleAbsente as e:
        dire(f"CLÉ ABSENTE : {e}")
        return 2
    pub = open(os.path.expanduser(a.cle_ssh)).read().strip()
    privee = os.path.expanduser(a.cle_ssh[:-4] if a.cle_ssh.endswith(".pub") else a.cle_ssh)

    lu = digest_registre()
    if lu != DIGEST:
        dire(f"l'image {IMAGE}:{TAG} a changé au registre ({lu}, épinglée {DIGEST}) : arrêt, rien n'est loué")
        return 2
    dire(f"image épinglée vérifiée au registre : {DIGEST[:19]}…")

    candidats = []
    for nuage in a.nuages.split(","):
        lp = stock(cle, nuage == "COMMUNITY", a.vcpu, a.ram_go)
        if lp is None:
            dire(f"{nuage} : aucun stock de {CARTE} (une carte, ≥ {a.vcpu} vCPU, ≥ {a.ram_go} Go)")
            continue
        prix = prix_reel(lp["uninterruptablePrice"], a.disque + a.volume)
        dire(f"{nuage} : {lp['uninterruptablePrice']} $/h la carte, {prix:.3f} $/h avec {a.disque} Go de disque et {a.volume} Go de volume ; stock {lp.get('stockStatus')}, "
             f"au moins {lp.get('minVcpu')} vCPU et {lp.get('minMemory')} Go")
        candidats.append((nuage, prix, lp))
    retenus = [c for c in candidats if c[1] <= a.plafond]
    if not retenus:
        dire(f"rien sous le plafond de {a.plafond:.2f} $/h : rien n'est loué")
        return 3
    if a.chercher_seulement:
        dire(f"serait loué : {retenus[0][0]} à {retenus[0][1]:.3f} $/h (sinon, dans l'ordre : {[c[0] for c in retenus[1:]]})")
        return 0

    ident, choisi = None, None
    for nuage, prix, lp in retenus:
        corps = {"name": a.nom, "imageName": f"{IMAGE}@{DIGEST}", "gpuTypeIds": [CARTE], "gpuCount": 1,
                 "cloudType": nuage, "minVCPUPerGPU": a.vcpu, "minRAMPerGPU": a.ram_go, "allowedCudaVersions": ["13.0"],
                 "containerDiskInGb": a.disque, "volumeInGb": a.volume, "volumeMountPath": "/workspace", "ports": ["22/tcp"], "env": {"PUBLIC_KEY": pub},
                 "supportPublicIp": True,
                 # Notre image (docker/Dockerfile) installe openssh-server mais ne démarre rien : sans cette commande,
                 # la clé n'est pas posée et sshd ne tourne pas (le test à blanc du 08/11 utilisait runpod/base, qui
                 # le fait tout seul). Trouvé par l'orchestrateur au contrôle, avant la première location.
                 "dockerStartCmd": ["bash", "-c", DEMARRAGE_SSH]}
        code, d = requete("POST", f"{REST}/pods", corps, cle)
        if code in (200, 201) and d.get("id"):
            ident, choisi = d["id"], (nuage, prix, d)
            break
        dire(f"{nuage} : création refusée (HTTP {code} {json.dumps(d)[:200]})")
    if ident is None:
        dire("aucune création n'a abouti : rien n'est loué")
        return 4
    nuage, prix, d = choisi
    fichier = os.path.join(dest, f"{a.nom}-machine.json")
    machine = {"loueur": "runpod", "id": ident, "nuage": nuage, "prix_h": round(prix, 4), "cout_carte_h": d.get("costPerHr"),
               "machine": d.get("machineId"), "image": f"{IMAGE}@{DIGEST}", "cree": time.strftime("%Y-%m-%dT%H:%M:%S")}
    json.dump(machine, open(fichier, "w"), ensure_ascii=False, indent=1)
    dire(f"pod {ident} créé ({nuage}, {d.get('costPerHr')} $/h la carte) ; noté dans {fichier}")

    pret = False
    try:
        if d.get("costPerHr") and prix_reel(float(d["costPerHr"]), a.disque + a.volume) > a.plafond:
            raise ErreurApi(f"prix facturé {d['costPerHr']} $/h au-dessus du plafond")
        debut = time.time()
        while time.time() - debut < a.attente_max_s:
            code, e = requete("GET", f"{REST}/pods/{ident}", None, cle)
            ip, port = (e.get("publicIp") or "").strip(), (e.get("portMappings") or {}).get("22")
            dire(f"état {e.get('desiredStatus')}, SSH {ip or '?'}:{port or '?'}")
            if code == 200 and ip and port and ssh_repond(ip, int(port), privee):
                pret = True
                break
            time.sleep(a.periode_s)
        if not pret:
            raise ErreurApi(f"pas de SSH après {a.attente_max_s:.0f} s")
    except (ErreurApi, KeyboardInterrupt, OSError, ValueError) as ex:
        dire(f"échec après la création : {ex!r} ; suppression")
        if supprimer(cle, ident, a.periode_s):
            machine["supprime"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            json.dump(machine, open(fichier, "w"), ensure_ascii=False, indent=1)
            return 5
        dire(f"{ALERTE} (runpod, {ident}) : suppression non confirmée ; la supprimer à la main dans la console de Runpod")
        return 6

    machine.update({"hote": f"root@{ip}", "port_ssh": int(port), "pret": time.strftime("%Y-%m-%dT%H:%M:%S")})
    json.dump(machine, open(fichier, "w"), ensure_ascii=False, indent=1)
    cmd = ["bash", os.path.join(DEPOT, "pod", f"{a.seance}-h100-mac.sh"), "--loueur", "runpod", "--id", ident,
           "--hote", f"root@{ip}", "--port-ssh", str(port), "--cle", privee, "--nom", a.nom] + (["--env", a.env] if a.env else [])
    dire(f"machine prête : {ident}, root@{ip} port {port}, {prix:.3f} $/h ({nuage})")
    print(" ".join(shlex.quote(x) for x in cmd), flush=True)
    if a.enchainer:
        os.execvp(cmd[0], cmd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
