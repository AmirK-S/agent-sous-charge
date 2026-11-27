"""Loue la H100 de l'essai rapide chez Vast.ai, puis passe la main à pod/essai-h100-mac.sh (voir pod/louer-vast.sh).

Sources lues le 08/11 : recherche d'offres `POST /api/v0/bundles/` (docs.vast.ai/api-reference/search/search-offers),
création `PUT /api/v0/asks/{offre}/` (…/instances/create-instance), clé SSH attachée à UNE instance
`POST /api/v0/instances/{id}/ssh` (…/instances/attach-ssh-key), destruction `DELETE /api/v0/instances/{id}`
(…/instances/destroy-instance). Le compte d'Amir n'est jamais modifié (aucune clé ajoutée au compte).

Étapes :
1. l'image est épinglée par son empreinte sha256 ; on relit l'empreinte du tag au registre et on s'arrête si elles diffèrent ;
2. offres H100 SXM à une carte, filtrées ici (filtre de banc/arbitrage-cloud.md §75) : 700 W, CUDA ≥ 13, ≥ 16 vCPU
   effectifs, ≥ 64 Go de RAM, débit descendant ≥ 1 000 Mbit/s, fiabilité ≥ 0,98, disque libre ≥ 180 Go, offre
   disponible encore au moins 3 h ; vérifiées ou non par Vast (les moins chères ne le sont pas) ;
3. la moins chère au prix réel (prix de base + stockage de 180 Go) ; arrêt si elle dépasse le plafond (2,80 $/h) ;
4. création (à la demande, SSH direct, 180 Go), clé SSH attachée à l'instance, attente de l'état « running » et d'un
   SSH qui répond, 15 min au plus ;
5. toute erreur après la création : destruction, vérification par la liste des instances, sinon
   « LA MACHINE EXISTE PEUT-ÊTRE ENCORE » ;
6. succès : identifiant, hôte, port et prix écrits dans ~/.cache/agent-sous-charge/seances/<nom>-machine.json, et la
   commande exacte de pod/essai-h100-mac.sh (lancée directement avec --enchainer).

Toutes les requêtes passent par curl (le client HTTP de Python est refusé par Cloudflare chez Runpod) ; la clé est
donnée à curl par l'entrée standard, jamais en argument, jamais affichée.
Tests à sec : VAST_API (fausse API), IMAGE_DIGEST_LU (empreinte « lue »), SSH_TEST (commande de test du SSH).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shlex
import subprocess
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(ICI)
sys.path.insert(0, DEPOT)
from charge.cles import CleAbsente, cle_vast  # noqa: E402

API = os.environ.get("VAST_API") or os.environ.get("VAST_RACINE", "https://console.vast.ai").rstrip("/") + "/api/v0"  # VAST_RACINE (22/11) : autre hôte, ex. https://cloud.vast.ai quand console.vast.ai bloque l'adresse du Mac (403) ; VAST_API reste le repère du mode test
IMAGE = "ghcr.io/amirk-s/agent-sous-charge-gpu"
TAG = "vllm0.32.0-tau96a3ef92"
DIGEST = "sha256:d7290778afda0c698ce131c7a7d0505fa2043ee03890fb3855dc4f93a90a40d5"  # lu au registre le 08/11
ALERTE = "LA MACHINE EXISTE PEUT-ÊTRE ENCORE"
MARGE_OFFRE_X30_MIN = 60   # (23/11) l'offre x30 doit tenir la location payée par le plafond, plus cette marge


PREFIXE = ["louer-vast"]


def dire(*a):
    print(time.strftime("%H:%M:%S"), f"{PREFIXE[0]} :", *a, flush=True)


class ErreurApi(Exception):
    pass


def api(methode: str, chemin: str, corps=None, cle: str = "") -> dict:
    cmd = ["curl", "-s", "-m", "60", "-X", methode, "-H", "@-", "-H", "Content-Type: application/json",
           "-w", "\n%{http_code}", f"{API}{chemin}"]
    if corps is not None:
        cmd[1:1] = ["--data", json.dumps(corps)]
    r = subprocess.run(cmd, input=f"Authorization: Bearer {cle}\n", capture_output=True, text=True)
    texte, _, code = r.stdout.rpartition("\n")
    if not code.startswith("2"):
        raise ErreurApi(f"{methode} {chemin} : HTTP {code or r.returncode} {texte[:200]}")
    try:
        return json.loads(texte) if texte.strip() else {}
    except ValueError as e:
        raise ErreurApi(f"{methode} {chemin} : réponse illisible {texte[:200]}") from e


def digest_registre() -> str:
    if os.environ.get("IMAGE_DIGEST_LU"):
        return os.environ["IMAGE_DIGEST_LU"]
    depot = IMAGE.split("/", 1)[1]
    jeton = json.loads(subprocess.run(["curl", "-s", "-m", "30", f"https://ghcr.io/token?scope=repository:{depot}:pull"],
                                      capture_output=True, text=True).stdout)["token"]
    entetes = subprocess.run(["curl", "-s", "-I", "-m", "30", "-H", f"Authorization: Bearer {jeton}", "-H",
                              "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, "
                              "application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json",
                              f"https://ghcr.io/v2/{depot}/manifests/{TAG}"], capture_output=True, text=True).stdout
    for l in entetes.splitlines():
        if l.lower().startswith("docker-content-digest:"):
            return l.split(":", 1)[1].strip()
    raise ErreurApi("empreinte de l'image introuvable au registre")


def prix_reel(o: dict, disque: float) -> float:
    """Prix de base + stockage du disque demandé (storage_cost en $/Go/mois de 720 h ; dph_total n'en compte que 8 Go)."""
    return (o.get("dph_base") or o["dph_total"]) + (o.get("storage_cost") or 0) * disque / 720


def raisons_rejet(o: dict, a, maintenant: float) -> list[str]:
    r = []
    if o.get("gpu_name") != "H100 SXM" or o.get("num_gpus") != 1:
        r.append("pas une H100 SXM seule")
    if (o.get("gpu_max_power") or 0) < 700:
        r.append(f"{o.get('gpu_max_power')} W")
    if (o.get("cuda_max_good") or 0) < 13:
        r.append(f"CUDA {o.get('cuda_max_good')}")
    if (o.get("cpu_cores_effective") or 0) < 16:
        r.append(f"{o.get('cpu_cores_effective', 0):.0f} vCPU")
    if (o.get("cpu_ram") or 0) < a.ram_min_gio * 1024:
        r.append(f"{(o.get('cpu_ram') or 0) / 1024:.0f} Go de RAM")
    if (o.get("inet_down") or 0) < (getattr(a, "reseau_min_mbit", None) or 1000):
        r.append(f"{o.get('inet_down', 0):.0f} Mbit/s")
    if (o.get("reliability2") or o.get("reliability") or 0) < (getattr(a, "fiabilite_min", None) or 0.98):
        r.append(f"fiabilité {o.get('reliability2')}")
    if (o.get("disk_space") or 0) < a.disque:
        r.append(f"{o.get('disk_space', 0):.0f} Go de disque libre")
    if o.get("end_date") and o["end_date"] - maintenant < a.duree_min_h * 3600:
        r.append(f"disponible encore {(o['end_date'] - maintenant) / 3600:.1f} h")
    if o.get("rentable") is False:
        r.append("non louable")
    if getattr(a, "machine", None) and str(o.get("machine_id")) != str(a.machine):
        r.append(f"machine {o.get('machine_id')}, pas la machine {a.machine} de la page de dépense")
    if o.get("machine_id") is not None and str(o.get("machine_id")) in (getattr(a, "exclure_machines", None) or set()):
        r.append(f"machine {o.get('machine_id')} déjà louée (campagne : deux hôtes différents)")
    return r


def chercher(a, cle: str) -> tuple[dict | None, list]:
    corps = {"gpu_name": {"eq": "H100 SXM"}, "num_gpus": {"eq": 1}, "rentable": {"eq": True},
             "verified": {"in": [True, False]}, "type": "on-demand", "order": [["dph_total", "asc"]], "limit": 100}
    if a.ram_min_gio > 64:
        corps["cpu_ram"] = {"gte": a.ram_min_gio * 1024}   # campagne : 400 Gio d'hôte épinglés et le reste (Fable B3)
    d = api("POST", "/bundles/", corps, cle)
    offres = d.get("offers", []) if isinstance(d, dict) else d
    t = time.time()
    tableau = []
    for o in offres:
        prix = prix_reel(o, a.disque)
        rejets = raisons_rejet(o, a, t)
        if getattr(a, "seance", "") == "ultime" and (not math.isfinite(prix) or prix <= 0 or prix > a.plafond):
            rejets.append("prix hors plafond ultime")
        tableau.append((o, rejets, prix))
    # --preferer-hote-entier (R1, connecteur natif) : /dev/shm est attribué par Vast en proportion de la part de l'hôte
    # louée (125 Gio pour 684 Gio de mémoire le 09/11 ; --shm-size est refusé), donc une offre qui loue l'hôte entier
    # (gpu_frac = 1) passe d'abord, puis la moins chère ; la machine mesure /dev/shm au démarrage
    if getattr(a, "preferer_hote_entier", False):
        cle_tri = lambda x: ((x[0].get("gpu_frac") or 0) < 0.99, x[2])  # noqa: E731
    else:
        cle_tri = lambda x: x[2]  # noqa: E731
    gardees = sorted((x for x in tableau if not x[1]), key=cle_tri)
    return (gardees[0] if gardees else None), tableau



def chercher_enchere(a, cle: str):
    corps = {"gpu_name": {"eq": "H100 SXM"}, "num_gpus": {"eq": 1}, "rentable": {"eq": True},
             "verified": {"in": [True, False]}, "type": "bid", "order": [["dph_total", "asc"]], "limit": 100}
    if a.ram_min_gio > 64:
        corps["cpu_ram"] = {"gte": a.ram_min_gio * 1024}
    d = api("POST", "/bundles/", corps, cle)
    offres = d.get("offers", []) if isinstance(d, dict) else d
    tableau = []
    for o in offres:
        rejets = raisons_rejet(o, a, time.time())
        try:
            minimum = float(o["min_bid"])
            if not math.isfinite(minimum) or minimum < 0:
                raise ValueError()
            if a.enchere < minimum:
                rejets.append(f"enchère {a.enchere:g} sous min_bid {minimum:g}")
        except (KeyError, TypeError, ValueError):
            rejets.append("min_bid inconnu")
        try:
            stockage = float(o["storage_cost"]) * a.disque / 720
            if not math.isfinite(stockage) or stockage < 0:
                raise ValueError()
        except (KeyError, TypeError, ValueError):
            stockage = float("inf")
            rejets.append("stockage inconnu")
        prix = a.enchere_max + stockage
        if prix > 3:
            rejets.append("enchère maximale et stockage dépassent 3 $/h")
        if 2 * stockage > prix:
            rejets.append("stockage arrêté dépasse le prix budget")
        desc = a.volume_descendant_go if a.volume_descendant_go is not None else VOLUME_DESCENDANT_X30_GO
        maximum = a.trafic_pire_max if a.trafic_pire_max is not None else TRAFIC_PIRE_MAX_X30_USD
        try:
            tarifs = [float(o[x]) for x in ("inet_down_cost", "inet_up_cost")]
            if any(not math.isfinite(x) or x < 0 for x in tarifs): raise ValueError()
            trafic = trafic_pire(o, desc)
        except (KeyError, TypeError, ValueError):
            trafic = None
        if trafic is None or trafic > maximum:
            rejets.append("trafic inconnu ou trop cher")
        tableau.append((o, rejets, prix))
    gardees = sorted((x for x in tableau if not x[1]), key=lambda x: a.enchere + float(x[0]["storage_cost"]) * a.disque / 720)
    return (gardees[0] if gardees else None), tableau


def prix_fixe_enchere(o, cle):
    try:
        d = api("POST", "/bundles/", {"type": "on-demand", "machine_id": {"eq": o["machine_id"]}, "limit": 1}, cle)
        offres = d.get("offers", []) if isinstance(d, dict) else d
        return offres[0].get("dph_total") if offres else None
    except (Exception,):
        return None

def etat_instance(cle: str, ident: int) -> dict:
    d = api("GET", f"/instances/{ident}/", None, cle)
    inst = d.get("instances", d) if isinstance(d, dict) else d
    if isinstance(inst, list):
        inst = inst[0] if inst else {}
    return inst or {}


def adresse_ssh(inst: dict) -> tuple[str | None, int | None]:
    ip = inst.get("public_ipaddr")
    ports = inst.get("ports") or {}
    p = ports.get("22/tcp")
    if ip and p:
        return ip.strip(), int(p[0]["HostPort"])
    # Hôte sans SSH direct (direct_port_start = -1, vu le 09/11) : le relais de Vast (ssh_host, ssh_port).
    if inst.get("ssh_host") and inst.get("ssh_port"):
        return str(inst["ssh_host"]).strip(), int(inst["ssh_port"])
    return None, None


def ssh_repond(ip: str, port: int, cle_privee: str) -> bool:
    test = os.environ.get("SSH_TEST")
    if test:
        return subprocess.run(test, shell=True).returncode == 0
    return subprocess.run(["ssh", "-i", cle_privee, "-p", str(port), "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                           "-o", "StrictHostKeyChecking=accept-new", f"root@{ip}", "true"],
                          capture_output=True).returncode == 0


def dans_liste_v1(cle: str, ident: int) -> bool | None:
    """La liste des instances du compte se lit par GET /api/v1/instances/ (la v0 répond 410 « deprecated_endpoint »
    depuis le 09/11). Vrai si l'instance y est, faux sinon, None si la liste est illisible : (troisième passe de Sol
    du 23/11) une liste ne vaut preuve que lue en HTTP 200, en JSON, avec « instances » une liste dont chaque élément
    porte un identifiant entier (ou une chaîne de chiffres) ; toute autre forme est illisible, jamais « absente »."""
    api_v1 = API.replace("/api/v0", "/api/v1")
    cmd = ["curl", "-s", "-m", "60", "-H", "@-", "-w", "\n%{http_code}", f"{api_v1}/instances/"]
    r = subprocess.run(cmd, input=f"Authorization: Bearer {cle}\n", capture_output=True, text=True)
    texte, _, code = r.stdout.rpartition("\n")
    if code != "200":
        return None
    try:
        d = json.loads(texte)
    except ValueError:
        return None
    liste = d.get("instances") if isinstance(d, dict) else None
    if not isinstance(liste, list) or not all(_id_bien_forme(x) for x in liste):
        return None
    return any(str(x.get("id")) == str(ident) for x in liste)


def _id_bien_forme(x) -> bool:
    i = x.get("id") if isinstance(x, dict) else None
    return (isinstance(i, int) and not isinstance(i, bool)) or (isinstance(i, str) and i.isdigit())


def absente(cle: str, ident: int) -> tuple[bool, str]:
    """Absente seulement si l'instance elle-même est vide (ou 404, 410) ET qu'elle n'est pas dans la liste v1."""
    try:
        seule = not etat_instance(cle, ident)
    except ErreurApi as e:
        if "HTTP 404" not in str(e) and "HTTP 410" not in str(e):
            return False, f"lecture de l'instance : {e}"
        seule = True
    if not seule:
        return False, "l'instance répond encore"
    # (troisième passe de Sol du 23/11, P0) un 404 ou un 410 peut venir d'un point d'API indisponible : sans liste v1
    # lisible et bien formée qui ne contient pas l'identifiant, rien n'est prouvé
    liste = dans_liste_v1(cle, ident)
    if liste is None:
        return False, "instance vide (ou 404, 410) mais liste v1 illisible : absence non prouvée"
    if liste:
        return False, "l'instance est encore dans la liste v1"
    return True, "instance vide et absente de la liste v1"


def detruire(cle: str, ident: int, attente_s: float) -> bool:
    try:
        r = api("DELETE", f"/instances/{ident}", None, cle)
        dire(f"destruction demandée : {json.dumps(r)[:120]}")
    except ErreurApi as e:
        dire(f"destruction : {e}")
    for _ in range(6):
        time.sleep(attente_s)
        ok, pourquoi = absente(cle, ident)
        if ok:
            dire(f"vérifié : l'instance {ident} n'existe plus ({pourquoi})")
            return True
        dire(f"vérification : {pourquoi}")
    return False


# ------------------------------------------------------------------------------------------- clôture : le budget dès la location
# (relectures de Sol du 17/11 au soir) : l'heure notée AVANT la création ; la réserve (trafic au pire, disque arrêté 48 h)
# déduite ; la fin de la machine (charge/pod/fin_machine.sh, SEUL propriétaire des actions de fin : archive, puis
# destruction sur preuve liée, sinon arrêt) armée par le script onstart de la création, donc dès le démarrage, avant tout
# SSH ; et une garde détachée sur le Mac qui ne DÉTRUIT JAMAIS : à l'échéance + 10 min, une instance qui tourne encore et
# ne répond pas est ARRÊTÉE, avec une alerte.
VOLUME_DESCENDANT_GO = 90   # image (≈ 30 Go), poids du 26B (52), dépôt, paquets, enregistrement : borne haute
PLAFOND_MONTANT_GO = 10     # le plafond effectif des copies vers le Mac (journaux, collecte, nsys, archive), imposé par le Mac
VOLUME_MONTANT_GO = 3 * PLAFOND_MONTANT_GO   # le pire cas chiffré : trois fois le plafond (quatrième relecture de Sol)
RESERVE_FIXE_USD = 0.05     # arrondis de facturation
TRAFIC_PIRE_MAX_USD = 0.40  # le pire cas du trafic (90 Go descendants + 30 Go montants) au-delà : l'offre est écartée
# l'atelier ×30 (pod/x30-26b.sh, 18/11) : la même protection que la clôture, 20 $ tout compris (banc/regle-x30-18-11.md)
FIN_MACHINE = ("cloture", "x30", "debug-mps")
# la séance debug-mps (18/11, oui d'Amir) : l'atelier ×30 réutilisé tel quel (même lanceur, même protection), 5 $ tout
# compris, ni quantification ni qualité au calme (aucun robot), la grille pod/atelier/grilles/debug-mps.yaml
X30_SEANCES = ("x30", "debug-mps")
PLAFOND_DEBUG_MPS_USD = 5.0
# + le venv de llm-compressor (torch et CUDA : ≈ 8 Go), borne haute ; (porte 0 du moonshot, relecture de Sol du 20/11) + les
# deux candidats bruts (12,93 + 15,53 Gio de poids, ≈ 30 Go avec leurs tokenizers) : 140 Go
VOLUME_DESCENDANT_X30_GO = 140
TRAFIC_PIRE_MAX_X30_USD = 0.60
ROBOTS_X30_USD = 1.50                 # le plafond des robots de la qualité au calme (charge/x30.py), réservé d'emblée
GARDE_APRES_S = float(os.environ.get("GARDE_APRES_S", "600"))   # la garde n'agit qu'à l'échéance + 10 min
GARDE_ESSAIS = int(os.environ.get("GARDE_ESSAIS", "10"))


def trafic_pire(o: dict, descendant: float = VOLUME_DESCENDANT_GO) -> float | None:
    """Le pire cas du trafic (inet_down_cost, inet_up_cost : $/Go, champs de l'offre de Vast) : 90 Go descendants (110
    pour l'atelier ×30 : le venv de llm-compressor en plus) et trois fois le plafond montant ; None si l'offre ne dit pas
    son prix du trafic."""
    d, u = o.get("inet_down_cost"), o.get("inet_up_cost")
    if d is None or u is None:
        return None
    return round(float(d) * descendant + float(u) * VOLUME_MONTANT_GO, 4)


def reserve_trafic(o: dict, descendant: float = VOLUME_DESCENDANT_GO) -> float | None:
    t = trafic_pire(o, descendant)
    return None if t is None else round(t + RESERVE_FIXE_USD, 4)


FACTEUR_DISQUE_ARRETE_ENCHERE = 2.0
ARRET_RESERVE_H = 48        # l'instance arrêtée sans copie confirmée garde son disque (facturé) jusqu'à 48 h


def reserve_disque_arrete(o: dict, disque: float) -> float:
    """Le disque d'une instance arrêtée pendant 48 h (storage_cost : $/Go/mois de 720 h, comme prix_reel)."""
    return round((o.get("storage_cost") or 0) * disque * ARRET_RESERVE_H / 720, 4)


def fin_absolue(debut: float, prix: float, plafond: float, reserve: float) -> int:
    return int(debut + (plafond - reserve) / prix * 3600)


def ecrire_json(f: str, d: dict) -> None:
    t = f + ".tmp"
    json.dump(d, open(t, "w"), ensure_ascii=False, indent=1)
    os.replace(t, f)


def alerter(texte: str, fichier: str) -> None:
    dire(f"{ALERTE} : {texte}")
    open(fichier, "a").write(time.strftime("%Y-%m-%dT%H:%M:%S ") + texte + "\n")
    if sys.platform == "darwin" and not os.environ.get("VAST_API"):
        subprocess.run(["osascript", "-e", f'display notification "{texte[:180]}" with title "{ALERTE}"'], capture_output=True)


def statut(cle: str, ident: int) -> str:
    """« absente », « arretee », « marche », « demarrage » ou « illisible » (le Mac hors ligne, l'API en panne)."""
    try:
        inst = etat_instance(cle, ident)
    except ErreurApi as e:
        # (troisième passe de Sol du 23/11, P0) 404 ou 410 : « absente » seulement avec la preuve de la liste v1
        if "HTTP 404" in str(e) or "HTTP 410" in str(e):
            return "absente" if absente(cle, ident)[0] else "illisible"
        return "illisible"
    except Exception:  # noqa: BLE001
        return "illisible"
    if not inst:
        return "absente" if absente(cle, ident)[0] else "illisible"
    reel = inst.get("actual_status")
    # (troisième relecture de Sol du 18/11, P0-1) seul l'état RÉEL dit « arrêtée » : une intention d'arrêt
    # (intended_status=stopped) avec actual_status=running ne termine rien, on continue d'arrêter
    if reel in ("stopped", "exited"):
        return "arretee"
    if inst.get("intended_status") == "stopped" or inst.get("cur_state") == "stopped":
        return "arret_demande"
    return "marche" if reel == "running" else "demarrage"


def garder(fichier: str) -> int:
    """La garde du Mac (processus détaché, lancé par `lancer_garde`) : elle ne détruit jamais elle-même (la machine est seule
    propriétaire de sa fin ; une séance x30 arrêtée sans preuve passe par recuperer_auto, qui ne fait détruire qu'après une
    copie vérifiée). Instance absente ou arrêtée : fini. À l'échéance + GARDE_APRES_S, une instance qui tourne
    encore et dont le SSH ne répond pas est ARRÊTÉE (vérifié, réessayé), avec une alerte ; si elle répond (elle finit
    elle-même), la garde attend encore jusqu'à + 3 × GARDE_APRES_S, puis l'arrête quand même (le budget)."""
    if json.load(open(fichier)).get("mode") == "interruptible": return garder_enchere(fichier)
    PREFIXE[0] = "garde-vast"
    m = json.load(open(fichier))
    ident, fin = int(m["id"]), int(m["fin_absolue"])
    cle = cle_vast()
    alerte = fichier.replace("-machine.json", "-ALERTE.txt")
    if sys.platform == "darwin" and not os.environ.get("VAST_API"):   # le Mac reste éveillé tant que la garde tourne
        c = subprocess.Popen(["caffeinate", "-ims", "-w", str(os.getpid())], start_new_session=True)
        open(fichier.replace("-machine.json", "-caffeinate.pid"), "w").write(str(c.pid))
    dire(f"garde de l'instance {ident} (jamais de destruction) : arrêt si elle tourne encore sans répondre après "
         f"{time.strftime('%H:%M:%S', time.localtime(fin + GARDE_APRES_S))}")
    periode = float(os.environ.get("GARDE_PERIODE_S", "60"))
    while True:
        e = statut(cle, ident)
        if e == "arretee" and json.load(open(fichier)).get("recuperation_auto"):
            return recuperer_auto(fichier, ident, alerte, lambda: statut(cle, ident))
        if e in ("absente", "arretee"):
            dire(f"l'instance {ident} est {e} : garde terminée")
            return 0
        t = time.time()
        if t >= fin + GARDE_APRES_S and e in ("marche", "demarrage", "arret_demande"):
            m = json.load(open(fichier))
            ip, port = m.get("hote", "").replace("root@", "") or None, m.get("port_ssh")
            muette = not (ip and port and ssh_repond(ip, int(port), m.get("cle_ssh") or ""))
            if muette or t >= fin + 3 * GARDE_APRES_S:
                pourquoi = "ne répond pas" if muette else "répond mais ne s'est pas arrêtée"
                alerter(f"vast {ident} : tourne encore après l'échéance et {pourquoi} : ARRÊT par la garde (rien n'est détruit)", alerte)
                # (deuxième relecture de Sol du 18/11) jamais d'abandon : intervalle croissant borné (×2, 10 min au plus),
                # une alerte écrite à chaque échec
                attente = float(os.environ.get("GARDE_ATTENTE_S", "10"))
                k = 0
                while True:
                    k += 1
                    try:
                        api("PUT", f"/instances/{ident}", {"state": "stopped"}, cle)
                    except Exception as x:  # noqa: BLE001
                        dire(f"arrêt, essai {k} : {x!r}")
                    time.sleep(attente)
                    if statut(cle, ident) not in ("arretee", "absente") and k > 1:
                        alerter(f"vast {ident} : l'arrêt échoue encore (essai {k}) ; nouvel essai dans {min(600, attente * 2):.0f} s", alerte)
                    attente = min(600.0, attente * 2)
                    if statut(cle, ident) in ("arretee", "absente"):
                        dire(f"instance {ident} arrêtée (vérifié) ; récupération manuelle : bash pod/recuperer-cloture.sh --location {fichier}")
                        if statut(cle, ident) == "arretee" and json.load(open(fichier)).get("recuperation_auto"):
                            return recuperer_auto(fichier, ident, alerte, lambda: statut(cle, ident))
                        return 0
        time.sleep(periode)



def ecrire_json_enchere(f, contenu):
    import tempfile
    fd, temporaire = tempfile.mkstemp(prefix=".enchere-", dir=os.path.dirname(os.path.abspath(f)))
    try:
        with os.fdopen(fd, "w") as sortie:
            json.dump(contenu, sortie, ensure_ascii=False, indent=1)
        os.replace(temporaire, f)
    finally:
        if os.path.exists(temporaire): os.unlink(temporaire)

def classer_enchere(inst, vu_en_marche):
    if inst is None:
        return "illisible"
    if inst == "absente":
        return "absente"
    if not isinstance(inst, dict) or not inst:
        return "illisible"
    reel, voulu = inst.get("actual_status"), inst.get("intended_status")
    if voulu == "stopped":
        if reel in ("stopped", "exited"):
            return "arret_voulu"
        return "arret_en_cours"
    if vu_en_marche and voulu == "running" and (reel != "running" or inst.get("cur_state") == "stopped"):
        return "pause"
    if reel == "running":
        return "marche"
    return "demarrage" if not vu_en_marche else "illisible"


def garder_enchere(fichier, horloge=time.time, dormir=time.sleep, lire=None, agir=None):
    base = fichier.removesuffix("-machine.json")
    chemin = base + "-enchere-etat.json"
    try:
        return _garder_enchere(fichier, horloge, dormir, lire, agir)
    except Exception as erreur:
        texte = (type(erreur).__name__ + ": " + str(erreur))[:200]
        try:
            try:
                with open(chemin) as f: etat = json.load(f)
            except (OSError, ValueError):
                etat = {"mode": "interruptible"}
            etat.update(garde_finie=False, garde_erreur=texte, t=horloge())
            ecrire_json_enchere(chemin, etat)
        except Exception:
            pass
        try:
            alerter("garde enchère en erreur : " + texte, base + "-ALERTE.txt")
        except Exception:
            pass
        raise


def _garder_enchere(fichier, horloge=time.time, dormir=time.sleep, lire=None, agir=None):
    PREFIXE[0] = "garde-vast"
    m = json.load(open(fichier))
    ident, fin = int(m["id"]), int(m["fin_absolue"])
    base = fichier.removesuffix("-machine.json")
    alerte = base + "-ALERTE.txt"
    cle = cle_vast() if lire is None or agir is None else ""
    def lire_vast():
        try:
            inst = etat_instance(cle, ident)
            if not inst:
                return "absente" if absente(cle, ident)[0] else None
            return inst
        except ErreurApi as e:
            if "HTTP 404" in str(e) or "HTTP 410" in str(e):
                return "absente" if absente(cle, ident)[0] else None
            return None
        except Exception:
            return None
    lire = lire or lire_vast
    agir = agir or (lambda methode, chemin, corps: api(methode, chemin, corps, cle))
    chemin_etat = base + "-enchere-etat.json"
    try:
        etat = json.load(open(chemin_etat))
    except (OSError, ValueError):
        etat = {"mode": "interruptible", "en_pause": False, "pause_depuis": None, "pauses": [],
                "pause_totale_s": 0, "arret_apres_pause": False, "vu_en_marche": False, "releve": False}
    etat["garde_finie"] = False
    etat.pop("garde_erreur", None)
    ecrire_json_enchere(chemin_etat, etat)
    if sys.platform == "darwin" and not os.environ.get("VAST_API"):
        c = subprocess.Popen(["caffeinate", "-ims", "-w", str(os.getpid())], start_new_session=True)
        open(base + "-caffeinate.pid", "w").write(str(c.pid))
    vu = bool(etat.get("vu_en_marche"))
    releve_tentee = bool(etat.get("releve_tentee", False))
    minimum_signale = False
    def nettoyer(valeur):
        import re
        if isinstance(valeur, str):
            if cle: valeur = valeur.replace(cle, "[masqué]")
            return re.sub(r'(?i)(token|key|secret|password|authorization)(["\s:=]+)([^\s,}]+)', r'\1\2[masqué]', valeur)
        if isinstance(valeur, dict):
            return {k: nettoyer(v) for k, v in valeur.items() if not any(x in k.lower() for x in ("key", "token", "secret", "password", "authorization"))}
        if isinstance(valeur, list): return [nettoyer(x) for x in valeur]
        return valeur
    def journal(obj):
        obj = nettoyer(obj)
        with open(base + "-enchere.jsonl", "a") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    def evenement(nom, details=""):
        t = horloge()
        details = nettoyer(details)
        texte = nom + (" : " + details if details else "")
        journal({"t": t, "evenement": nom, "detail": details})
        with open(base + ".log", "a") as f:
            f.write(time.strftime("%H:%M:%S", time.localtime(t)) + " enchere : " + texte + "\n")
        dire("enchere :", texte)
    def etat_arret():
        inst = lire()
        if inst == "absente": return "absente"
        if isinstance(inst, dict) and inst.get("intended_status") == "stopped" and inst.get("actual_status") in ("stopped", "exited"):
            return "arretee"
        return "marche"
    def arreter():
        return agir("PUT", f"/instances/{ident}", {"state": "stopped"})
    def demander_arret_verifie():
        demande = [False]
        def etat_apres_demande():
            courant = etat_arret()
            return courant if demande[0] or courant == "absente" else "marche"
        def demander():
            resultat = arreter()
            if isinstance(resultat, dict) and resultat.get("success") is False:
                raise RuntimeError("arrêt refusé par Vast")
            demande[0] = True
            etat.update(arret_demande_par_garde=True, arret_demande_a=horloge())
            ecrire_json_enchere(chemin_etat, etat)
            return resultat
        arreter_verifie(ident, alerte, etat_apres_demande, demander)
    def finir_arret():
        if etat_arret() == "absente":
            return 0
        if not etat.get("arret_demande_par_garde") or etat_arret() != "arretee":
            raise RuntimeError("arrêt par la garde non demandé ou non vérifié")
        etat.setdefault("arret_constate_a", horloge())
        etat.update(arretee_sans_recuperation=True, t=horloge())
        ecrire_json_enchere(chemin_etat, etat)
        cout = float(m.get("stockage_h", 0)) * 24 * FACTEUR_DISQUE_ARRETE_ENCHERE
        limite = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(etat["arret_constate_a"] + ARRET_RESERVE_H * 3600))
        evenement("ARRETEE_SANS_RECUPERATION_AUTO")
        alerter(f"vast {ident} : disque arrêté {cout:.2f} $/jour au tarif doublé ; réserve épuisée le {limite} ; récupération à la main : bash pod/recuperer-cloture.sh --location {fichier}", alerte)
        return 1
    try:
        while True:
            t = horloge()
            inst = lire()
            classement = classer_enchere(inst, vu)
            if classement == "marche": vu = True
            brut = inst if isinstance(inst, dict) else {}
            champs = {k: v for k, v in brut.items() if (k in ("actual_status", "intended_status", "cur_state", "next_state", "status_msg", "is_bid", "min_bid", "dph_total", "dph_base", "public_ipaddr") or any(x in k.lower() for x in ("bid", "dph", "price", "cost"))) and not any(x in k.lower() for x in ("key", "token", "secret", "password"))}
            champs["status_msg"] = str(champs.get("status_msg") or "")[:200]
            ip, port = adresse_ssh(brut)
            champs.update(t=t, heure=time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t)), etat=classement, port_ssh=port)
            journal(champs)
            m = json.load(open(fichier))
            if classement == "absente":
                if etat.get("en_pause") and etat.get("pause_depuis") is not None:
                    etat["pause_totale_s"] = sum(x["duree_s"] for x in etat["pauses"]) + max(0, t - etat["pause_depuis"])
                etat.update(dernier_etat=classement, t=t, absente_a=t, enchere_h_actuelle=m["enchere_h_actuelle"], vu_en_marche=vu)
                ecrire_json_enchere(chemin_etat, etat)
                return 0
            if classement == "arret_voulu" and etat.get("arret_constate_a") is None:
                etat["arret_constate_a"] = t
                evenement("ARRET_CONSTATE")
            if classement == "marche" and etat.get("arret_constate_a") is not None:
                evenement("REPRISE_APRES_ARRET")
                etat.pop("arret_constate_a", None)
            if classement == "pause" and not etat.get("en_pause"):
                etat.update(en_pause=True, pause_depuis=t)
                evenement("PAUSE")
            if classement == "marche" and etat.get("en_pause"):
                debut = etat["pause_depuis"]
                duree = max(0, t - debut)
                etat["pauses"].append({"debut": debut, "fin": t, "duree_s": duree})
                etat["pause_totale_s"] = sum(x["duree_s"] for x in etat["pauses"])
                etat.update(en_pause=False, pause_depuis=None)
                detail = f"durée {duree:.0f} s"
                hote = "root@" + ip if ip else None
                if hote and port and (hote != m.get("hote") or port != m.get("port_ssh")):
                    m.setdefault("adresses_avant", []).append({"hote": m.get("hote"), "port_ssh": m.get("port_ssh"), "t": t})
                    m.update(hote=hote, port_ssh=port)
                    ecrire_json_enchere(fichier, m)
                    detail += f" ; nouvelle adresse {hote}:{port}"
                evenement("REPRISE", detail)
            try:
                au_dessus = float(brut.get("min_bid")) > float(m["enchere_h_actuelle"])
            except (TypeError, ValueError): au_dessus = False
            if au_dessus and not minimum_signale:
                evenement("MIN_BID_AU_DESSUS", str(brut["min_bid"]))
            minimum_signale = au_dessus
            if etat.get("en_pause"):
                duree = max(0, t - etat["pause_depuis"])
                etat["pause_totale_s"] = sum(x["duree_s"] for x in etat["pauses"]) + duree
                if duree >= float(m["releve_apres_min"]) * 60 and not releve_tentee and m["enchere_max_h"] > m["enchere_h_actuelle"]:
                    releve_tentee = True
                    etat["releve_tentee"] = True
                    ecrire_json_enchere(chemin_etat, etat)
                    try:
                        resultat = agir("PUT", f"/instances/bid_price/{ident}/", {"client_id": "me", "price": m["enchere_max_h"]})
                        if resultat.get("success"):
                            m["enchere_h_actuelle"] = m["enchere_max_h"]
                            m["enchere_relevee_a"] = t
                            ecrire_json_enchere(fichier, m)
                            etat["releve"] = True
                        evenement("ENCHERE_RELEVEE", json.dumps(resultat, ensure_ascii=False))
                    except Exception as e:
                        evenement("ENCHERE_RELEVEE", "échec : " + str(e))
                if classement != "arret_voulu" and (duree >= (float(m["reprise_borne_min"]) + 2) * 60 or t >= fin + GARDE_APRES_S):
                    alerter(f"vast {ident} : arrêt après pause, rien n'est détruit par la garde", alerte)
                    demander_arret_verifie()
                    etat["arret_apres_pause"] = True
                    evenement("ARRET_APRES_PAUSE")
                    etat.update(dernier_etat=classement, t=t, enchere_h_actuelle=m["enchere_h_actuelle"], vu_en_marche=vu)
                    ecrire_json_enchere(chemin_etat, etat)
                    return finir_arret()
            etat.update(dernier_etat=classement, t=t, enchere_h_actuelle=m["enchere_h_actuelle"], vu_en_marche=vu)
            ecrire_json_enchere(chemin_etat, etat)
            if classement == "absente": return 0
            if classement == "arret_voulu" and t >= fin + GARDE_APRES_S:
                demander_arret_verifie()
                return finir_arret()
            if not etat.get("en_pause") and t >= fin + GARDE_APRES_S:
                ip_courante = m.get("hote", "").replace("root@", "")
                muette = classement == "marche" and not (ip_courante and m.get("port_ssh") and ssh_repond(ip_courante, int(m["port_ssh"]), m.get("cle_ssh") or ""))
                if classement != "marche" or muette or t >= fin + 3 * GARDE_APRES_S:
                    alerter(f"vast {ident} : après échéance, ARRÊT par la garde (rien n'est détruit)", alerte)
                    demander_arret_verifie()
                    return finir_arret()
            dormir(float(os.environ.get("GARDE_PERIODE_ENCHERE_S", "45")))
    finally:
        if sys.exc_info()[0] is None:
            total = sum(x["duree_s"] for x in etat.get("pauses", []))
            if etat.get("en_pause") and etat.get("pause_depuis") is not None:
                total += max(0, horloge() - etat["pause_depuis"])
            ecrire_json_enchere(base + "-enchere-bilan.json", {"nombre_pauses": len(etat.get("pauses", [])) + int(bool(etat.get("en_pause"))),
                        "pause_totale_s": total, "releve": etat.get("releve", False),
                        "arret_apres_pause": etat.get("arret_apres_pause", False), "enchere_finale": etat.get("enchere_h_actuelle", m.get("enchere_h_actuelle"))})
            etat.update(garde_finie=True, t=horloge())
            ecrire_json_enchere(chemin_etat, etat)

def cout_disque_jour(m: dict) -> float | None:
    """Le disque arrêté, en dollars par jour, au tarif de l'offre (storage_cost en $/Go/mois de 720 h × Go réservés)."""
    try:
        return round(float(m["stockage_go_mois"]) * float(m["disque_go"]) / 30, 3)
    except (KeyError, TypeError, ValueError):
        return None


def arreter_verifie(ident: int, alerte: str, etat, arreter, attente_s: float | None = None) -> bool:
    """(troisième relecture de Sol de l'atelier SGLang, P0) arrête une instance qui tourne encore et le VÉRIFIE : essais à
    intervalle croissant (×2, 10 min au plus), une alerte à chaque échec, jamais d'abandon tant que l'instance tourne.
    Rend True dès qu'elle est arrêtée ou absente."""
    attente = float(os.environ.get("GARDE_ATTENTE_S", "10")) if attente_s is None else attente_s
    k = 0
    while True:
        if etat() in ("arretee", "absente"):
            return True
        k += 1
        try:
            arreter()
        except Exception as x:  # noqa: BLE001
            dire(f"arrêt, essai {k} : {x!r}")
        time.sleep(attente)
        if etat() in ("arretee", "absente"):
            dire(f"instance {ident} arrêtée (vérifié, essai {k})")
            return True
        alerter(f"vast {ident} : tourne encore après la récupération, l'arrêt échoue (essai {k}) ; nouvel essai", alerte)
        attente = min(600.0, attente * 2)


def recuperer_auto(fichier: str, ident: int, alerte: str, etat, lancer=None, essais: int | None = None,
                   delai_s: float | None = None, arreter=None) -> int:
    """(relecture de Sol de l'atelier SGLang et 4 bits, P0) une instance x30 ARRÊTÉE sans preuve (ni destruction, ni arrêt
    conservé voulu : <nom>.conservee) : la garde lance pod/recuperer-cloture.sh (redémarrage, copie par archive_flux,
    taille et SHA-256 vérifiés, preuve, destruction vérifiée par l'API), au plus GARDE_RECUP_ESSAIS fois, chacune bornée
    (RECUP_MAX_S). Rend 0 si l'instance est ABSENTE à la fin ; sinon elle reste arrêtée, une ALERTE visible est écrite
    (avec le coût du disque par jour) et la garde rend 1. etat() : l'état de l'instance ; lancer() : le code de la
    récupération (pour les tests)."""
    base = fichier.replace("-machine.json", "")
    # (troisième relecture de Sol, P1) UNE récupération par défaut : la réserve du disque arrêté n'est comptée qu'une fois
    essais = int(os.environ.get("GARDE_RECUP_ESSAIS", "1")) if essais is None else essais
    delai_s = float(os.environ.get("GARDE_RECUP_DELAI_S", "300")) if delai_s is None else delai_s
    # le suivi du Mac peut encore copier : un délai, puis l'état relu (la machine a pu être détruite entre-temps)
    time.sleep(delai_s)
    if os.path.exists(base + ".conservee"):
        dire(f"instance {ident} arrêtée avec son disque CONSERVÉ volontairement (FIN_ARRET_CONSERVE) : pas de récupération")
        return 0
    if arreter is None:
        def arreter():
            api("PUT", f"/instances/{ident}", {"state": "stopped"}, cle_vast())
    if lancer is None:
        def lancer():
            # (troisième relecture de Sol, P1) la borne budgétée EST la borne réelle : le script vise RECUP_MAX_S − 5 min
            # (son piège arrête l'instance), la garde le tue à RECUP_MAX_S, et le coût est compté sur RECUP_MAX_S
            d = os.path.dirname(os.path.abspath(__file__))
            t = float(os.environ.get("RECUP_MAX_S", "2700"))
            env = {**os.environ, "RECUP_MAX_S": str(int(max(600, t - 300))), "RECUP_COUT_S": str(int(t))}
            q = subprocess.Popen(["bash", os.path.join(d, "recuperer-cloture.sh"), "--location", fichier], env=env,
                                 start_new_session=True)
            try:
                return q.wait(timeout=t)
            except subprocess.TimeoutExpired:
                import signal
                for sig, pause in ((signal.SIGTERM, 30), (signal.SIGKILL, 5)):
                    try:
                        os.killpg(q.pid, sig)
                    except OSError:
                        pass
                    try:
                        q.wait(timeout=pause)
                        break
                    except subprocess.TimeoutExpired:
                        continue
                return 124
    for k in range(1, essais + 1):
        e = etat()
        if e == "absente":
            dire(f"instance {ident} absente : rien à récupérer")
            return 0
        if e != "arretee":   # elle tourne encore (ou redémarre) : arrêtée et vérifiée d'abord, puis récupérée
            dire(f"instance {ident} {e} : arrêt vérifié avant la récupération")
            arreter_verifie(ident, alerte, etat, arreter)
            if etat() == "absente":
                return 0
        dire(f"instance {ident} ARRÊTÉE SANS PREUVE : récupération automatique, essai {k} sur {essais}")
        code = lancer()
        if etat() == "absente":
            dire(f"instance {ident} récupérée puis détruite (copie vérifiée, destruction vérifiée par l'API)")
            return 0
        dire(f"récupération, essai {k} : code {code}, instance toujours là")
        # (troisième relecture de Sol, P0) une récupération tuée ou ratée peut laisser l'instance REDÉMARRÉE : on l'arrête
        # et on le vérifie avant toute autre chose (le GPU ne reste jamais facturé)
        if etat() not in ("arretee", "absente"):
            arreter_verifie(ident, alerte, etat, arreter)
        if code == 3:   # refus du budget de la récupération : un oui d'Amir (--hors-budget), jamais d'office
            break
    if etat() not in ("arretee", "absente"):
        arreter_verifie(ident, alerte, etat, arreter)
    j = cout_disque_jour(json.load(open(fichier)))
    alerter(f"vast {ident} : ARRÊTÉE SANS PREUVE après {essais} récupérations : elle reste arrêtée, son disque coûte "
            f"{j if j is not None else '?'} $ par jour ; récupération à la main : bash pod/recuperer-cloture.sh --location {fichier}", alerte)
    return 1


def lancer_garde(fichier: str) -> int:
    """La garde, détachée (nouvelle session : elle survit au lanceur et au terminal), son pid écrit à côté."""
    base = fichier.replace("-machine.json", "")
    pf = base + "-garde.pid"
    try:
        ancien = int(open(pf).read().strip())
        os.kill(ancien, 0)
        return ancien
    except (OSError, ValueError):
        pass
    q = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--garder", fichier], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=open(base + "-garde.log", "a"), stderr=subprocess.STDOUT)
    open(pf, "w").write(str(q.pid))
    return q.pid


def onstart_fin(fin: int) -> str:
    """Le complément du script onstart (clôture) : charge/pod/fin_machine.sh, compressé et encodé, posé et lancé au
    démarrage de l'instance, avant tout SSH, avec l'échéance absolue ; relancé à chaque démarrage (une instance arrêtée
    puis redémarrée ouvre sa fenêtre de récupération)."""
    import base64
    import gzip
    b = base64.b64encode(gzip.compress(open(os.path.join(DEPOT, "charge", "pod", "fin_machine.sh"), "rb").read())).decode()
    return (f"mkdir -p /workspace/fin && echo {b} | base64 -d | gunzip > /workspace/fin/fin_machine.sh && "
            f"(FIN_ABSOLUE_EPOCH={fin} W=/workspace $(command -v setsid || true) nohup bash /workspace/fin/fin_machine.sh "
            f"> /workspace/fin/onstart.log 2>&1 < /dev/null &)")



def onstart_reprise(fin: int) -> str:
    """L'onstart d'une location en enchère (relancé par Vast à chaque démarrage du conteneur, donc à chaque reprise)."""
    return ("R=/workspace/agent-sous-charge/pod/reprise-enchere.sh ; "
            'O=$(cat /proc/sys/kernel/random/uuid 2>/dev/null || echo "$(date +%s%N)-$$-${RANDOM:-0}") ; '
            # (passe 6 de Sol) l'identifiant est RÉSERVÉ avant tout appel qui peut échouer : un identifiant déjà vu devient
            # REUTILISE-…, que demarrage et relancer ferment toujours (aucune ancienne décision ne peut servir)
            "mkdir -p /workspace/reprise /workspace/fin ; mkdir /workspace/reprise/onstart-$O 2>/dev/null || O=REUTILISE-$(date +%s) ; "
            # (passes 7 à 10 de Sol) les pid d'avant le redémarrage écartés ICI, en shell, avant tout : renommés, sinon vidés
            # (fin_machine ne lit rien dans un pid vide) ; le résultat gardé EN MÉMOIRE (ok_), sans dépendre d'aucun fichier
            "ok_=1 ; for f_ in seance.pid collecte.pid routeur.pid vllm.pid mcp.pid nv-hostengine.pid venv-lc.pid seance/etapes/candidats.pid reprise/battement.pid; do "
            "p_=/workspace/$f_ ; [ -e $p_ ] || continue ; mv -f $p_ $p_.avant-coupure-$O 2>/dev/null || : > $p_ 2>/dev/null ; "
            "[ -s $p_ ] && ok_=0 ; done ; "
            "if [ $ok_ = 1 ]; then "
            "([ -f $R ] && REPRISE_ONSTART=$O timeout 60 bash $R demarrage >> /workspace/fin/reprise.log 2>&1 || true) ; "
            + onstart_fin(fin) + " ; "
            "([ -f $R ] && $(command -v setsid || true) nohup env REPRISE_ONSTART=$O bash $R relancer >> /workspace/fin/reprise.log 2>&1 < /dev/null &) ; "
            # un pid ni renommable ni vidable (disque qui refuse d'écrire) : NI fin_machine (il le lirait), NI relance, NI le
            # script de reprise : l'instance demande son propre arrêt par l'API de Vast (clé du conteneur), toutes les minutes,
            # sans jamais abandonner ; l'arrêt tue la boucle ; disque conservé, jamais de destruction
            "else ( while :; do "
            "K_=${CONTAINER_API_KEY:-$(tr '\\0' '\\n' < /proc/1/environ 2>/dev/null | sed -n 's/^CONTAINER_API_KEY=//p')} ; "
            "I_=${CONTAINER_ID:-$(tr '\\0' '\\n' < /proc/1/environ 2>/dev/null | sed -n 's/^CONTAINER_ID=//p')} ; "
            "curl -s -m 30 -X PUT -H \"Authorization: Bearer $K_\" -H 'Content-Type: application/json' -d '{\"state\": \"stopped\"}' "
            # l'hôte de l'API : celui que le Mac a utilisé pour louer (VAST_RACINE ; la machine joint l'un comme l'autre)
            + API + "/instances/$I_/ > /dev/null 2>&1 ; sleep 60 ; done ) > /dev/null 2>&1 < /dev/null & fi")


DEMARRAGE_MIN = 8        # de la création à la minuterie (image, SSH, envoi du dépôt), facturé aussi
ROBOTS_FOLIE2 = 0.05     # la qualité au calme sur 90 conversations, robots IA


def minuterie_folie2(prix: float, plafond: float) -> int:
    """La minuterie de la folie 2 (minutes) : ce que le plafond de la séance paie au prix de l'offre, moins le démarrage
    et les robots ; 180 au plus."""
    return max(0, min(180, int(((plafond - ROBOTS_FOLIE2) / prix * 60) - DEMARRAGE_MIN)))


def minuterie_cumul(prix: float, plafond: float = 30.0) -> int:
    """40 min de démarrage/copie et 0,20 $ de robots réservés ; dix heures au plus."""
    if prix <= 0 or not 0 < plafond <= 30:
        raise ValueError("prix et plafond invalides")
    return max(0, min(600, int((plafond - 0.20) / prix * 60) - 40))


def minuterie_ultime(prix: float, plafond: float = 20.0) -> int:
    """Réserve 40 minutes et 0,20 $ ; durée strictement financée par le prix."""
    if not math.isfinite(prix) or not math.isfinite(plafond) or prix <= 0 or not 0 < plafond <= 20:
        raise ValueError("ultime : prix positif et plafond de 20 $ au plus")
    return minuterie_cumul(prix, plafond)


def budget_cloture() -> float:
    """Le budget de la clôture, tout compris : UN seul réglage, pod/budget-cloture.env (BUDGET_CLOTURE_USD)."""
    for l in open(os.path.join(ICI, "budget-cloture.env")):
        if l.strip().startswith("BUDGET_CLOTURE_USD="):
            return float(l.split("=", 1)[1].split("#")[0].strip())
    raise SystemExit("pod/budget-cloture.env : BUDGET_CLOTURE_USD manquant")


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--garder":
        return garder(sys.argv[2])
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--plafond", type=float, default=2.80, help="$/h, prix réel avec le disque")
    p.add_argument("--disque", type=float, default=None, help="Go ; 180 par défaut, 160 pour debug-mps")
    p.add_argument("--duree-min-h", type=float, default=3, help="l'offre doit rester disponible au moins ce temps")
    p.add_argument("--cle-ssh", default="~/.ssh/runpod_ed25519.pub")
    p.add_argument("--ram-min-gio", type=float, default=None,
                   help="RAM minimale de l'offre (64 par défaut ; 500 pour la campagne et le kernel FP8 : l'hôte de 400 Gio et le reste)")
    p.add_argument("--shm-gio", type=float, default=440, help="taille de /dev/shm demandée (options Docker) ; 0 : rien demander")
    p.add_argument("--preferer-hote-entier", action="store_true",
                   help="R1 : une offre qui loue l'hôte entier d'abord (/dev/shm proportionnel à la part louée : connecteur natif)")
    p.add_argument("--seance", choices=["essai", "reperage", "marches", "marches2", "marches4", "reperage-gel", "campagne", "kernel-fp8", "r1", "r1-reduite", "folie", "folie-252", "folie2", "cumul", "ultime", "mise-au-point", "cloture", "x30", "debug-mps"], default="essai",
                   help="séance enchaînée : essai (pod/essai-h100-mac.sh) ou repérage (pod/reperage-h100-mac.sh)")
    p.add_argument("--nom", default=None, help="par défaut <séance>-h100-<date>")
    p.add_argument("--env", default=None, help="variables pour le script de la machine, passées à la séance (--env)")
    p.add_argument("--plafond-seance", type=float, default=None,
                   help="folie 2 (7 $), cumul (30 $) ou ultime (20 $) : dépense maximale ; la minuterie en vient, selon le prix de l'offre")
    p.add_argument("--attente-max-s", type=float, default=900)
    p.add_argument("--budget-min-min", type=float, default=90, help="clôture : la location doit financer au moins ce temps")
    p.add_argument("--periode-s", type=float, default=10)
    p.add_argument("--chercher-seulement", action="store_true", help="affiche l'offre choisie, ne loue rien")
    p.add_argument("--exclure-machines", default="", help="identifiants de machine Vast à écarter, séparés par des virgules "
                   "(campagne : la seconde location écarte la machine de la première)")
    p.add_argument("--enchainer", action="store_true", help="lance pod/essai-h100-mac.sh une fois la machine prête")
    # (plafond épinglé, 21/11) une séance x30 SANS qualité au calme : la réserve ne compte pas les 1,50 $ des robots (payés
    # chez OpenRouter, jamais chez Vast) ; le fichier de la location le dit (sans_robots) et pod/x30-26b-mac.sh impose alors
    # ROBOTS_PLAFOND_USD=0 AUTO_QUALITE=0 à la séance, après VARS_EN_PLUS (le dernier gagne) : le plafond est l'exposition
    p.add_argument("--sans-robots", action="store_true", help="x30 : aucun robot (qualité au calme interdite) ; la réserve sans leurs 1,50 $")
    # (plafond épinglé, relecture de Sol du 21/11) le crédit du compte lu AVANT de louer (GET /users/current/, champ
    # « credit ») : sous ce montant, ou illisible, rien n'est loué (une instance d'Amir partage le compte)
    p.add_argument("--credit-min", type=float, default=None, help="$ : crédit Vast minimal pour louer (lu par l'API) ; sinon rien n'est loué")
    p.add_argument("--interruptible", action="store_true")
    p.add_argument("--enchere", type=float)
    p.add_argument("--enchere-max", type=float)
    p.add_argument("--reprise-borne-min", type=float)
    p.add_argument("--releve-apres-min", type=float)
    p.add_argument("--reprise-max-relances", type=int)
    p.add_argument("--volume-descendant-go", type=float)
    p.add_argument("--trafic-pire-max", type=float)
    # 26/11 : assouplir, pour une location écrite dans sa page de dépense, le débit descendant (défaut 1 000 Mbit/s) et la
    # fiabilité (défaut 0,98) ; jamais en dessous de 300 Mbit/s ni de 0,90.
    p.add_argument("--reseau-min-mbit", type=float, default=None)
    p.add_argument("--fiabilite-min", type=float, default=None)
    p.add_argument("--machine", default=None, help="identifiant de machine Vast : toute autre machine est écartée")
    a = p.parse_args()
    options_enchere = (a.enchere, a.enchere_max, a.reprise_borne_min, a.releve_apres_min, a.reprise_max_relances)
    if not a.interruptible and any(x is not None for x in options_enchere):
        p.error("les options d'enchère exigent --interruptible")
    if a.interruptible:
        if a.seance != "x30": p.error("--interruptible exige --seance x30")
        if a.enchere is None or not math.isfinite(a.enchere) or not 0.001 <= a.enchere <= 128:
            p.error("--enchere doit être comprise entre 0,001 et 128")
        a.enchere_max = a.enchere if a.enchere_max is None else a.enchere_max
        a.reprise_borne_min = 20 if a.reprise_borne_min is None else a.reprise_borne_min
        a.releve_apres_min = 10 if a.releve_apres_min is None else a.releve_apres_min
        a.reprise_max_relances = 1 if a.reprise_max_relances is None else a.reprise_max_relances
        if not math.isfinite(a.enchere_max) or a.enchere_max < a.enchere or a.enchere_max > 3:
            p.error("enchère maximale invalide ou supérieure à 3 $/h")
        if not all(math.isfinite(x) for x in (a.reprise_borne_min, a.releve_apres_min)) or a.releve_apres_min < 0 or a.reprise_borne_min <= a.releve_apres_min or a.reprise_max_relances < 0:
            p.error("bornes de reprise invalides")
    if any(x is not None for x in (a.volume_descendant_go, a.trafic_pire_max)):
        if a.seance != "x30" or any(x is not None and (not math.isfinite(x) or x < 0) for x in (a.volume_descendant_go, a.trafic_pire_max)):
            p.error("volume et trafic doivent être positifs et réservés aux séances x30")
    if a.reseau_min_mbit is not None and (not math.isfinite(a.reseau_min_mbit) or not 300 <= a.reseau_min_mbit <= 1000):
        p.error("--reseau-min-mbit doit être entre 300 et 1 000")
    if a.fiabilite_min is not None and (not math.isfinite(a.fiabilite_min) or not 0.90 <= a.fiabilite_min <= 0.98):
        p.error("--fiabilite-min doit être entre 0,90 et 0,98")
    if a.sans_robots and a.seance != "x30":
        p.error("--sans-robots : seulement pour --seance x30")
    if a.seance in ("campagne", "r1") and a.enchainer:
        p.error(f"--enchainer ne vaut pas pour {a.seance} : louer les deux machines, puis pod/{a.seance}-h100-mac.sh --a … --b …")
    a.exclure_machines = {x.strip() for x in a.exclure_machines.split(",") if x.strip()}
    # debug-mps : 160 Go (les 180 de l'atelier moins le 4 bits, ≈ 16 Go, et le venv de llm-compressor, ≈ 8 Go, absents) ;
    # le disque arrêté 48 h est dans la réserve : 20 Go de moins, ≈ 0,18 $ de plus pour les essais
    if a.disque is None:
        a.disque = 160.0 if a.seance == "debug-mps" else 180.0
    if a.ram_min_gio is None:
        a.ram_min_gio = 500 if a.seance in ("kernel-fp8", "r1", "r1-reduite") else 64
        if a.seance in ("folie", "folie-252", "folie2", "cumul", "ultime", "campagne", "mise-au-point", "cloture", "x30", "debug-mps"):
            # 11/11 : le champ cpu_ram de l'offre (« 252 Go ») ne dit pas la limite du conteneur (684 Gio mesurés) ; la
            # folie mesure la mémoire au démarrage et choisit l'hôte (400 Gio à partir de 500, 150 à partir de 240) ; le
            # plan B (folie-252) l'impose à 150
            a.ram_min_gio = 245
    if a.plafond_seance is None:
        a.plafond_seance = PLAFOND_DEBUG_MPS_USD if a.seance == "debug-mps" else 20.0 if a.seance in ("ultime", "campagne", "x30") else (30.0 if a.seance == "cumul" else budget_cloture() if a.seance == "cloture" else 7.0)
    if a.seance == "campagne":
        # protocole v8 (§ 16.5) : minuterie de 540 min sur la machine (pod/campagne-h100.sh), 40 min de démarrage et
        # d'arrêt en plus ; le prix horaire est borné pour que la machine ne dépasse jamais son plafond (20 $)
        if not 0 < a.plafond_seance <= 20:
            p.error("campagne : plafond strictement positif, 20 $ par machine au plus")
        a.plafond = min(a.plafond, round((a.plafond_seance - 0.20) * 60 / (540 + 40), 3))
        a.duree_min_h = max(a.duree_min_h, 10)
    if a.seance == "mise-au-point":
        # mise au point v9 (pod/mise-au-point-26b.sh) : minuterie de 150 min, 40 min de démarrage et d'arrêt en plus ; le
        # prix horaire borné pour que la machine reste sous son plafond (7 $ par défaut : 2,15 $/h)
        if not 0 < a.plafond_seance <= 7:
            p.error("mise-au-point : plafond strictement positif, 7 $ au plus")
        a.plafond = min(a.plafond, round((a.plafond_seance - 0.20) * 60 / (150 + 40), 3))
        a.duree_min_h = max(a.duree_min_h, 4)
    if a.seance == "cloture":
        # clôture v9 (pod/cloture-26b.sh) : le budget tout compris de pod/budget-cloture.env (8 $, oui d'Amir du 18/11),
        # arrêt dur au budget moins 1 $ ; le prix borné à 2,0 $/h
        if not 0 < a.plafond_seance <= budget_cloture():
            p.error(f"cloture : plafond strictement positif, {budget_cloture():g} $ au plus")
        a.plafond = min(a.plafond, 2.0)
        a.duree_min_h = max(a.duree_min_h, 4)
        if "STOCKAGE_USD=" in (a.env or "") or "DEBUT_FACTURATION=" in (a.env or ""):
            p.error("cloture : la réserve et l'heure de la location sont calculées ici, aucun remplacement permis")
    if a.seance == "x30":
        # l'atelier ×30 : 20 $ tout compris, arrêt dur à 19 $ de location (budget − 1 $) ; le prix borné à 2,0 $/h.
        # (23/11) l'offre doit tenir la durée de location que le plafond paie à son prix, plus 1 h (copie, destruction),
        # vérifiée après le calcul de la réserve : 10 h fixes refusaient une séance de 9 $ (4 h au plus) sur une offre de 9,3 h
        if not 0 < a.plafond_seance <= 20:
            p.error("x30 : plafond strictement positif, 20 $ au plus")
        a.plafond = min(a.plafond, 2.0)
        a.duree_min_h = max(a.duree_min_h, 3)
        if "STOCKAGE_USD=" in (a.env or "") or "DEBUT_FACTURATION=" in (a.env or ""):
            p.error("x30 : la réserve et l'heure de la location sont calculées ici, aucun remplacement permis")
    if a.seance == "debug-mps":
        # debug-mps : 5 $ tout compris, arrêt dur à 4 $ de location (budget − 1 $) ; le prix borné à 2,0 $/h laisse au
        # moins 2 h ; l'offre doit tenir 3 h
        if not 0 < a.plafond_seance <= PLAFOND_DEBUG_MPS_USD:
            p.error(f"debug-mps : plafond strictement positif, {PLAFOND_DEBUG_MPS_USD:g} $ au plus")
        a.plafond = min(a.plafond, 2.0)
        a.duree_min_h = max(a.duree_min_h, 3)
        a.budget_min_min = max(a.budget_min_min, 75)
        if "STOCKAGE_USD=" in (a.env or "") or "DEBUT_FACTURATION=" in (a.env or ""):
            p.error("debug-mps : la réserve et l'heure de la location sont calculées ici, aucun remplacement permis")
    if a.seance == "cumul" and (a.plafond_seance > 30 or a.plafond_seance <= 0):
        p.error("cumul : plafond strictement positif, 30 $ au plus")
    if a.seance == "cumul":
        a.duree_min_h = max(a.duree_min_h, 11)
        a.plafond = min(a.plafond, 2.80)
    if a.seance == "r1-reduite":   # une seule machine : l'hôte entier d'abord, pour le connecteur natif (priorité 7)
        a.preferer_hote_entier = True
    if a.seance == "ultime":
        if not 0 < a.plafond_seance <= 20:
            p.error("ultime : plafond strictement positif, 20 $ au plus")
        a.preferer_hote_entier = True
        a.duree_min_h = max(a.duree_min_h, 11)
    a.nom = a.nom or f"{a.seance}-h100-" + time.strftime("%Y%m%d-%H%M")
    dest = os.path.expanduser(os.environ.get("DEST", "~/.cache/agent-sous-charge/seances"))
    os.makedirs(dest, exist_ok=True)
    try:
        cle = cle_vast()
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

    if a.credit_min is not None:
        try:
            credit = float(api("GET", "/users/current/", None, cle).get("credit"))
        except (ErreurApi, TypeError, ValueError) as e:
            dire(f"crédit Vast illisible ({e!r}) : rien n'est loué")
            return 3
        if credit < a.credit_min:
            dire(f"crédit Vast {credit:.2f} $ sous {a.credit_min:.2f} $ : rien n'est loué")
            return 3
        dire(f"crédit Vast {credit:.2f} $ (au moins {a.credit_min:.2f} $ demandés)")
    choix, tableau = chercher_enchere(a, cle) if a.interruptible else chercher(a, cle)
    for o, rejet, prix in tableau:
        if a.interruptible:
            attendu = a.enchere + (prix - a.enchere_max)
            dire(f"offre {o['id']} min_bid {o.get('min_bid')} attendu {attendu:.3f} $/h budget {prix:.3f} $/h : {'retenue' if not rejet else 'écartée (' + ', '.join(rejet) + ')'}")
        else:
            dire(f"offre {o['id']} {o.get('geolocation')} {prix:.3f} $/h : {'retenue' if not rejet else 'écartée (' + ', '.join(rejet) + ')'}")
    if choix is None:
        if a.interruptible and any(r == ["enchère maximale et stockage dépassent 3 $/h"] for _, r, _ in tableau):
            p.error("enchère maximale et stockage dépassent 3 $/h")
        dire("aucune offre ne passe les filtres : rien n'est loué")
        return 3
    o, _, prix = choix
    resume = {"offre": o["id"], "lieu": o.get("geolocation"), "prix_h": round(prix, 4), "dph_total": o.get("dph_total"),
              "verification": o.get("verification"), "vcpu": o.get("cpu_cores_effective"), "ram_go": round(o.get("cpu_ram", 0) / 1024),
              "gpu_frac": o.get("gpu_frac"), "machine_id": o.get("machine_id"),
              "disque_libre_go": o.get("disk_space"), "inet_down": o.get("inet_down"), "fiabilite": o.get("reliability2"),
              # (protocole v10, § 5) le tarif du disque et les Go réservés : le coût d'une machine arrêtée avec son disque
              "stockage_go_mois": o.get("storage_cost"), "disque_go": a.disque,
              "fin_offre": time.strftime("%d/%m %H:%M", time.localtime(o["end_date"])) if o.get("end_date") else None}
    dire(f"offre choisie : {json.dumps(resume, ensure_ascii=False)}")
    if prix > a.plafond:
        dire(f"{prix:.3f} $/h dépasse le plafond de {a.plafond:.2f} $/h : rien n'est loué")
        return 3
    reserve = None
    if a.seance in FIN_MACHINE:
        desc = VOLUME_DESCENDANT_X30_GO if a.seance == "x30" else VOLUME_DESCENDANT_GO
        tmax = TRAFIC_PIRE_MAX_X30_USD if a.seance == "x30" else TRAFIC_PIRE_MAX_USD
        if a.seance == "x30":
            if a.volume_descendant_go is not None: desc = a.volume_descendant_go
            if a.trafic_pire_max is not None: tmax = a.trafic_pire_max
        trafic = reserve_trafic(o, desc)
        if trafic is None:
            dire("l'offre ne dit pas le prix de son trafic (inet_down_cost, inet_up_cost) : rien n'est loué")
            return 3
        if trafic_pire(o, desc) > tmax:
            dire(f"trafic au pire {trafic_pire(o, desc):.2f} $ ({desc} Go descendants, {VOLUME_MONTANT_GO} montants) : plus de {tmax} $, rien n'est loué")
            return 3
        disque_arrete = reserve_disque_arrete(o, a.disque)
        if a.interruptible: disque_arrete = round(disque_arrete * FACTEUR_DISQUE_ARRETE_ENCHERE, 4)
        robots = ROBOTS_X30_USD if a.seance == "x30" and not a.sans_robots else 0.0   # l'atelier : les 20 $ comprennent la qualité au calme
        reserve = round(trafic + disque_arrete + robots, 4)
        dire(f"{a.seance} : réserve {reserve:.2f} $ = trafic au pire {trafic:.2f} $ + disque arrêté {ARRET_RESERVE_H} h {disque_arrete:.2f} $ "
             f"({a.disque:g} Go à {o.get('storage_cost') or 0} $/Go/mois" + (", tarif doublé" if a.interruptible else "") + ")" + (f" + robots de la qualité au calme {robots:.2f} $ (plafond)" if robots else "")
             + (" ; sans robots (--sans-robots : ROBOTS_PLAFOND_USD=0 imposé à la séance)" if a.sans_robots else ""))
        duree = (a.plafond_seance - reserve) / prix * 60
        if duree < a.budget_min_min:
            dire(f"{a.plafond_seance:.2f} $ moins {reserve:.2f} $ de trafic ne paient que {duree:.0f} min à {prix:.3f} $/h : rien n'est loué")
            return 3
        dire(f"{a.seance} : {duree:.0f} min de location au plus ({a.plafond_seance:.2f} $ tout compris, réserve déduite)")
        if a.seance == "x30" and not o.get("end_date"):
            dire("x30 : l'offre ne dit pas jusqu'à quand elle reste disponible (end_date) : rien n'est loué")
            return 3
        if a.seance == "x30":
            reste_min = (o["end_date"] - time.time()) / 60
            if reste_min < duree + MARGE_OFFRE_X30_MIN:
                dire(f"x30 : l'offre ne reste disponible que {reste_min / 60:.1f} h, moins que les {duree:.0f} min de location "
                     f"plus {MARGE_OFFRE_X30_MIN} min de marge : rien n'est loué")
                return 3
    if a.seance in ("cumul", "ultime"):
        if "DUREE_MAX_MIN=" in (a.env or ""):
            p.error("cumul : durée calculée depuis le prix, aucun remplacement permis")
        d = (minuterie_ultime if a.seance == "ultime" else minuterie_cumul)(prix, a.plafond_seance)
        if d < 120:
            dire("budget insuffisant : rien n'est loué")
            return 3
        a.env = f"DUREE_MAX_MIN={d}" + (f" {a.env}" if a.env else "")
        dire(f"{a.seance} : {d} min ; au plus {prix * (d + 40) / 60 + 0.20:.2f} $")
    if a.seance == "ultime":
        a.env += f" FRACTION_HOTE={o.get('gpu_frac', 'inconnue')}"
    if a.seance == "folie2":
        d = minuterie_folie2(prix, a.plafond_seance)
        if d < 120:
            dire(f"à {prix:.3f} $/h, {a.plafond_seance:.2f} $ ne donnent que {d} min de minuterie (120 au moins) : rien n'est loué")
            return 3
        a.env = f"DUREE_MAX_MIN={d}" + (f" {a.env}" if a.env else "")
        dire(f"folie 2 : minuterie de {d} min ({prix:.3f} $/h ; au plus {prix * (d + DEMARRAGE_MIN) / 60 + ROBOTS_FOLIE2:.2f} $ "
             f"avec le démarrage et les robots, plafond {a.plafond_seance:.2f} $)")
    if a.chercher_seulement:
        return 0

    prix_fixe = prix_fixe_enchere(o, cle) if a.interruptible else None

    # Au démarrage : la clé publique posée par nous aussi, et les droits que sshd exige (StrictModes) ; au premier
    # essai du 09/11, la clé attachée à l'instance était refusée par le conteneur (« Permission denied (publickey) »).
    demarrage = ("mkdir -p /root/.ssh && chmod go-w /root && chmod 700 /root/.ssh && "
                 f"(grep -qxF '{pub.strip()}' /root/.ssh/authorized_keys 2>/dev/null || echo '{pub.strip()}' >> /root/.ssh/authorized_keys) && "
                 "chmod 600 /root/.ssh/authorized_keys && chown -R root:root /root/.ssh")
    debut_location = time.time()   # AVANT la création : la facturation peut commencer dès la réponse
    if a.seance in FIN_MACHINE:
        # la fin de la machine armée au démarrage, avant tout SSH (troisième relecture de Sol)
        fin_abs = fin_absolue(debut_location, prix, a.plafond_seance, reserve)
        # (relecture de Sol du 23/11) l'échéance réelle, calculée à cet instant, revérifiée contre la fin de l'offre
        if a.seance == "x30" and fin_abs > o["end_date"] - MARGE_OFFRE_X30_MIN * 60:
            dire(f"x30 : l'échéance de la machine ({time.strftime('%H:%M', time.localtime(fin_abs))}) dépasserait la fin de "
                 f"l'offre moins {MARGE_OFFRE_X30_MIN} min : rien n'est loué")
            return 3
        demarrage += " ; " + (onstart_reprise(fin_abs) if a.interruptible else onstart_fin(fin_abs))
    corps = {"image": f"{IMAGE}@{DIGEST}", "disk": a.disque, "runtype": "ssh_direct", "label": a.nom,
             "target_state": "running", "cancel_unavail": True, "onstart": demarrage}
    if a.interruptible:
        corps["price"] = a.enchere
        # 26/11, 19 h 25 : avec cancel_unavail à true, Vast refuse l'offre en enchère (HTTP 400 « no_such_ask … is not
        # available ») alors qu'elle reste listée louable : l'emplacement est occupé par une enchère plus basse, que la nôtre
        # doit d'abord évincer, donc l'instance ne peut pas « démarrer immédiatement ». La doc (create-instance) met ce champ à
        # false par défaut pour les interruptibles ; l'attente du SSH reste bornée (--attente-max-s, 900 s), puis destruction.
        corps["cancel_unavail"] = False
    # /dev/shm : Vast l'attribue d'office en proportion de la part de GPU (docs.vast.ai/guides/instances/docker-environment ;
    # 125 Gio le 09/11 pour 684 Gio de mémoire), et sa doc ne liste que -e, -h et -p dans les options Docker, mais sa FAQ
    # technique montre « --shm-size=32gb ». On le demande dans le champ env (options Docker) ; si la création est
    # refusée, on la refait sans. La séance mesure /dev/shm au démarrage et choisit le connecteur d'après la mesure.
    if a.shm_gio:
        corps["env"] = f"--shm-size={a.shm_gio:g}g"
    # l'atelier ×30 (18/11) : py-spy refusé sur le cœur moteur pendant le diagnostic (Vast 61151711 : « Permission denied
    # (os error 13) », le conteneur n'a pas ptrace). On DEMANDE la capacité, sans y croire : la doc de Vast dit que ce champ
    # « will only accept ports and environment variables. Other docker run options will be ignored »
    # (docs.vast.ai/guides/templates/template-settings) ; ptrace n'est annoncé que pour les machines virtuelles, qui exigent
    # les images vastai/kvm (docs.vast.ai/guides/instances/virtual-machines), donc pas notre image épinglée. La vérité se
    # lit au démarrage (pod/atelier/installer.sh : contrôle ptrace) ; refusée à la création, on refait sans (puis sans rien).
    caps = ""
    if a.seance in X30_SEANCES:
        caps = " --cap-add=SYS_PTRACE --security-opt seccomp=unconfined"
        corps["env"] = (corps.get("env", "") + caps).strip()
    if caps:
        try:
            r = api("PUT", f"/asks/{o['id']}/", corps, cle)
        except ErreurApi as e:
            r = {"success": False, "erreur": str(e)}
        if not (r.get("success") and r.get("new_contract")):
            dire(f"création refusée avec{caps} ({json.dumps(r)[:160]}) : nouvel essai sans")
            corps["env"] = corps["env"].replace(caps.strip(), "").strip()
            if not corps["env"]:
                corps.pop("env")
    # Un refus de Vast arrive en HTTP 400, donc en ErreurApi levée par api() : on l'attrape ici, sinon le second
    # essai n'avait jamais lieu (09/11 au soir : « invalid env string », le champ n'accepte que -e, -p et -h).
    if not (caps and r.get("success") and r.get("new_contract")):
        try:
            r = api("PUT", f"/asks/{o['id']}/", corps, cle)
        except ErreurApi as e:
            if not a.shm_gio:
                raise
            r = {"success": False, "erreur": str(e)}
    if a.shm_gio and "env" in corps and not (r.get("success") and r.get("new_contract")):
        dire(f"création refusée avec --shm-size ({json.dumps(r)[:160]}) : nouvel essai sans")
        corps.pop("env")
        r = api("PUT", f"/asks/{o['id']}/", corps, cle)
    if not r.get("success") or not r.get("new_contract"):
        dire(f"création refusée : {json.dumps(r)[:200]} ; rien n'est loué")
        return 4
    ident = int(r["new_contract"])
    fichier = os.path.join(dest, f"{a.nom}-machine.json")
    machine = {"loueur": "vast", "id": ident, **resume, "image": corps["image"], "cree": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if caps:
        machine["options_docker"] = corps.get("env")   # ce qui a été accepté à la création (rien ne dit que Vast l'applique)
    if a.seance in FIN_MACHINE:
        machine.update(debut_facturation=int(debut_location), prix_h=round(prix, 4), plafond_usd=a.plafond_seance,
                       reserve_trafic_usd=reserve, reserve_detail={"trafic": trafic, "disque_arrete_48h": disque_arrete},
                       cle_ssh=privee, fin_absolue=fin_abs, fin_machine="armée par onstart",
                       # (relecture de Sol de l'atelier SGLang et 4 bits, P0) les séances x30 : la garde récupère d'elle-même
                       # une instance arrêtée sans preuve (recuperer_auto), bornée, puis la fait détruire après copie vérifiée
                       recuperation_auto=a.seance in X30_SEANCES)
        if a.sans_robots:
            machine.update(sans_robots=True, reserve_robots_usd=0.0)
    if a.interruptible:
        stockage_h = float(o["storage_cost"]) * a.disque / 720
        machine["prix_h"] = prix
        machine.update(recuperation_auto=False, mode="interruptible", facteur_disque_arrete=FACTEUR_DISQUE_ARRETE_ENCHERE, recherche_type="bid", enchere_h=a.enchere,
                       enchere_max_h=a.enchere_max, enchere_h_actuelle=a.enchere,
                       min_bid_location=o["min_bid"], prix_attendu_h=a.enchere + stockage_h,
                       stockage_h=stockage_h, prix_fixe_offre_h=prix_fixe,
                       reprise_borne_min=a.reprise_borne_min, releve_apres_min=a.releve_apres_min,
                       reprise_max_relances=a.reprise_max_relances)
    ecrire_json(fichier, machine)
    dire(f"instance {ident} créée ({prix:.3f} $/h) ; noté dans {fichier}")
    if a.seance in FIN_MACHINE:
        g = lancer_garde(fichier)
        dire(f"fin de la machine armée au démarrage (onstart) : échéance {time.strftime('%H:%M:%S', time.localtime(fin_abs))} ; "
             f"garde du Mac lancée (processus {g}, journal {fichier.replace('-machine.json', '-garde.log')}), jamais de destruction par elle")

    pret = False
    try:
        cle_attachee = False
        debut = time.time()
        while time.time() - debut < a.attente_max_s:
            if not cle_attachee:
                try:
                    api("POST", f"/instances/{ident}/ssh", {"ssh_key": pub}, cle)
                    cle_attachee = True
                    dire("clé SSH attachée à l'instance (pas au compte)")
                except ErreurApi as e:
                    dire(f"clé SSH pas encore attachée : {e}")
            inst = etat_instance(cle, ident)
            ip, port = adresse_ssh(inst)
            dire(f"état {inst.get('actual_status')} ({(inst.get('status_msg') or '')[:80]}), SSH {ip}:{port}")
            if cle_attachee and inst.get("actual_status") == "running" and ip and ssh_repond(ip, port, privee):
                pret = True
                break
            time.sleep(a.periode_s)
        if not pret:
            raise ErreurApi(f"pas de SSH après {a.attente_max_s:.0f} s")
    except (ErreurApi, KeyboardInterrupt, OSError, ValueError) as e:
        dire(f"échec après la création : {e!r} ; destruction")
        if detruire(cle, ident, a.periode_s):
            machine["detruite"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            json.dump(machine, open(fichier, "w"), ensure_ascii=False, indent=1)
            return 5
        dire(f"{ALERTE} (vast, {ident}) : destruction non confirmée ; la supprimer à la main dans la console de Vast")
        return 6

    if a.interruptible:
        machine = json.load(open(fichier))
    machine.update({"hote": f"root@{ip}", "port_ssh": port, "pret": time.strftime("%Y-%m-%dT%H:%M:%S")})
    ecrire_json(fichier, machine)
    cmd = ["bash", os.path.join(DEPOT, "pod", f"{a.seance}-h100-mac.sh"), "--loueur", "vast", "--id", str(ident),
           "--hote", f"root@{ip}", "--port-ssh", str(port), "--cle", privee, "--nom", a.nom] + (["--env", a.env] if a.env else [])
    dire(f"machine prête : {ident}, root@{ip} port {port}, {prix:.3f} $/h")
    # toujours imprimée : les chaînes la cherchent (16/11 : une location réussie en --seance essai, prise pour un échec)
    print(f"vast {ident} root@{ip} {port}", flush=True)
    if a.seance in FIN_MACHINE:
        print(f"--location {fichier}", flush=True)
    if a.seance in X30_SEANCES:   # le lanceur de l'atelier (pod/x30-26b-mac.sh), avec le fichier de la location
        cmd = ["bash", os.path.join(DEPOT, "pod", "x30-26b-mac.sh"), "--nom", a.nom, "--cle", privee, "--location", fichier] \
            + (["--debug-mps"] if a.seance == "debug-mps" else [])
    if a.seance in ("campagne", "r1"):   # deux machines, un seul lanceur : la machine se donne en « --a » ou « --b »
        return 0
    print(" ".join(shlex.quote(x) for x in cmd), flush=True)
    if a.enchainer:
        os.execvp(cmd[0], cmd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
