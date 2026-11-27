"""Copie des données de la séance hors du pod, toutes les 5 minutes, avec vérification (protocole v5 §11).

Tourne **hors du pod** (sur le Mac), et tire les fichiers par rsync sur SSH vers ~/.cache/agent-sous-charge/
(jamais sur le Bureau, synchronisé par iCloud). Après chaque copie, l'empreinte SHA-256 de chaque fichier est
calculée des deux côtés et comparée. Un fichier encore en cours d'écriture (le journal) peut différer : il est
repris à la copie suivante. En mode `--final` (charge arrêtée), on recommence jusqu'à ce que tout soit identique
(3 essais) et on écrit `copie-verifiee.json` : c'est la condition pour supprimer le pod.

  python charge/pod/copier.py --hote root@IP --port-ssh 22022 --source /workspace/seance --nom seance-1
  python charge/pod/copier.py … --final        # avant de supprimer le pod ; code 0 = copie vérifiée
Test sur le Mac (source locale, sans SSH) :
  python charge/pod/copier.py --local --source DOSSIER --dest DOSSIER2 --periode 2 --tours 3
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time

DEST = os.path.expanduser("~/.cache/agent-sous-charge/seances")
CALCUL = r"""
import hashlib, json, os, sys
r = sys.argv[1]; out = {}
for d, _, fs in os.walk(r):
    for f in fs:
        p = os.path.join(d, f); h = hashlib.sha256()
        with open(p, 'rb') as x:
            for b in iter(lambda: x.read(1 << 20), b''): h.update(b)
        out[os.path.relpath(p, r)] = [os.path.getsize(p), h.hexdigest()]
print(json.dumps(out))
"""


# --rapide (copies périodiques de la clôture, toutes les 90 s) : les tailles seulement, sans relire chaque fichier des deux
# côtés (le transfert de rsync est vérifié par ses propres sommes) ; la copie finale (--final) garde les empreintes
TAILLES = r"""
import json, os, sys
r = sys.argv[1]; out = {}
for d, _, fs in os.walk(r):
    for f in fs:
        p = os.path.join(d, f)
        try:
            st = os.stat(p)
            out[os.path.relpath(p, r)] = [st.st_size, None, int(st.st_mtime)]
        except OSError:
            pass
print(json.dumps(out))
"""


def empreintes_locales(dossier: str) -> dict:
    r = subprocess.run([sys.executable, "-c", CALCUL, dossier], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def tailles_locales(dossier: str) -> dict:
    r = subprocess.run([sys.executable, "-c", TAILLES, dossier], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def empreintes_distantes(a, script: str = CALCUL) -> dict:
    if a.local:
        return empreintes_locales(a.source) if script == CALCUL else tailles_locales(a.source)
    cmd = ["ssh", *ssh_opts(a), a.hote, f"nice -n 19 python3 -c {shlex.quote(script)} {shlex.quote(a.source)}"]
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=120).stdout)


def ssh_opts(a) -> list[str]:
    o = ["-p", str(a.port_ssh), "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "-o", "StrictHostKeyChecking=accept-new",
         "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4"]
    if not a.sans_multiplexe:
        # Une connexion maîtresse réutilisée (la même que le suivi de pod/essai-h100-mac.sh) : le 09/11, sur un partage
        # de connexion, les nouvelles connexions échouaient par moments (code 255) quand les connexions ouvertes tenaient.
        o += ["-o", "ControlMaster=auto", "-o", "ControlPath=" + os.path.expanduser("~/.ssh/cm-asc-%C"),
              "-o", "ControlPersist=600"]
    if a.cle:
        o += ["-i", os.path.expanduser(a.cle)]
    return o


def octets_recus(sortie: str, local: bool = False) -> int:
    """Les octets réellement passés sur le réseau (compressés), d'après la ligne « sent X bytes  received Y bytes » de
    rsync (GNU et openrsync) : reçus par le Mac ; à sec (copie locale), ceux envoyés."""
    import re
    m = re.search(r"sent ([\d,.]+) bytes\s+received ([\d,.]+) bytes", sortie or "")
    return int(m.group(1 if local else 2).replace(",", "").replace(".", "")) if m else 0


LOURDS = ("*.nsys-rep", "*.sqlite", "*.raw", "metrics-brut-*.prom.gz", "export.jsonl.gz", "*.svg")
ENVOI = "envoi"   # le dossier d'envoi FIGÉ de la machine : chaque artefact lourd y est copié une fois produit (cloture-26b.sh)


def tentative(a, dest: str, args: list[str], attendus: int, archive: int, nom: str, sous: str = "") -> dict:
    """UNE tentative d'envoi bornée (cinquième relecture de Sol) : rsync --bwlimit=B, une durée maximale T imposée (le
    groupe de processus tué à T + 5 s), et à distance un transport plafonné (charge/pod/limiteur.py : jamais plus de B × T
    octets arrivés) ; le compteur réserve B × T AVANT la tentative, débité en entier, réussite ou échec. T est ajusté à ce
    qui est attendu (tailles relevées, plus la liste des fichiers), entre T_MIN et T_MAX. La tentative ne part que si
    B × T tient dans le reste du plafond, l'archive finale réservée ; sinon « saturé » : rien ne part."""
    import math
    import signal
    B = a.debit
    T = int(min(a.duree_max, max(1, math.ceil(attendus / B) + 1)))
    R = B * T
    deja = lire_compteur(a.compteur)
    if deja + R + archive > a.plafond_octets:
        return {"nom": nom, "sature": True, "reserve": 0, "T": T, "compteur_avant": deja}
    ajouter_compteur(a.compteur, R)                              # AVANT : réussite ou échec, débité en entier
    src = a.source.rstrip("/") + "/"
    cmd = ["rsync", "-a", "--partial", "--inplace", f"--timeout={T}", f"--bwlimit={max(1, B // 1024)}"]
    lim = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "limiteur.py"), "--plafond", str(R), "--debit", str(B), "--"]
    if a.local:   # à sec : le même transport plafonné, un « shell distant » qui lance rsync --server ici
        lim += ["bash", "-c", 'shift; exec "$@"', "rsh-local"]
        src = f"localhost:{src}"
    else:
        lim += ["ssh"] + ssh_opts(a)
        cmd += ["-z"]
        src = f"{a.hote}:{src}"
    cmd += ["-e", " ".join(shlex.quote(x) for x in lim)]
    os.makedirs(os.path.join(dest, sous), exist_ok=True)
    t0 = time.time()
    q = subprocess.Popen(cmd + args[:-1] + [src + args[-1], os.path.join(dest, sous).rstrip("/") + "/"], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        code = q.wait(timeout=T + 5)
    except subprocess.TimeoutExpired:
        os.killpg(q.pid, signal.SIGKILL)                          # timeout -k : la tentative s'arrête là (--partial garde)
        q.wait()
        code = "délai"
    # (18/11) la durée réelle : le débit montant mesuré en vient (charge/pod/copie_archive.py, la fenêtre de la preuve)
    return {"nom": nom, "sature": False, "reserve": R, "T": T, "attendus": attendus, "code": code, "duree_s": round(time.time() - t0, 2)}


def plan_tour(a, dest: str) -> tuple[dict, dict, int]:
    """Les tailles des deux côtés ; l'archive finale réservée (toute la séance, hors dossier d'envoi)."""
    dist, loc = empreintes_distantes(a, TAILLES), tailles_locales(dest)
    archive = sum(v[0] for k, v in dist.items() if not k.startswith(ENVOI + "/"))
    return dist, loc, archive


def change(dist: dict, loc: dict, k: str) -> bool:
    return (loc.get(k) or [None, None, None])[0::2] != dist[k][0::2]


def lire_compteur(f: str) -> int:
    try:
        return int(json.load(open(f)).get("octets") or 0)
    except (OSError, ValueError, AttributeError):
        return 0


def ajouter_compteur(f: str, n: int) -> int:
    t = lire_compteur(f) + int(n)
    json.dump({"octets": t, "maj": time.strftime("%Y-%m-%dT%H:%M:%S")}, open(f + ".tmp", "w"))
    os.replace(f + ".tmp", f)
    return t


def rsync(a, dest: str) -> int:
    src = a.source.rstrip("/") + "/"
    # --timeout : coupe un transfert qui ne bouge plus (09/11 : une copie est restée figée plus de 10 min)
    cmd = ["rsync", "-a", "--partial", "--inplace", "--timeout=60", "--stats"]
    if not a.local:
        cmd += ["-z", "-e", "ssh " + " ".join(shlex.quote(x) for x in ssh_opts(a))]
        src = f"{a.hote}:{src}"
    for essai in (1, 2):   # une connexion refusée (code 255) est reprise une fois, 10 s plus tard
        r = subprocess.run(cmd + [src, dest.rstrip("/") + "/"], timeout=600, capture_output=True, text=True)
        if r.returncode == 0:
            return octets_recus(r.stdout, a.local)
        if r.returncode != 255 or essai == 2:
            raise subprocess.CalledProcessError(r.returncode, cmd)
        time.sleep(10)


def comparer(dist: dict, loc: dict) -> dict:
    manquants = sorted(set(dist) - set(loc))
    differents = sorted(k for k in set(dist) & set(loc) if dist[k] != loc[k])
    return {"fichiers": len(dist), "octets": sum(v[0] for v in dist.values()), "manquants": manquants,
            "differents": differents, "identique": not manquants and not differents}


def prioritaires(a, dest: str) -> int:
    """--prioritaires LISTE (relative à la source) : les artefacts lourds mis en file par la machine dès qu'ils sont
    produits (nsys, py-spy, exports, résumés de palier), copiés AVANT le reste du tour ; une erreur n'arrête pas le tour."""
    import tempfile
    liste = os.path.join(tempfile.mkdtemp(), "liste")
    src = a.source.rstrip("/") + "/"
    base = ["rsync", "-a", "--timeout=60", "--stats"]
    if not a.local:
        base += ["-z", "-e", "ssh " + " ".join(shlex.quote(x) for x in ssh_opts(a))]
        src = f"{a.hote}:{src}"
    r0 = subprocess.run(base + [src + a.prioritaires, liste], capture_output=True, text=True, timeout=120)
    if r0.returncode != 0:
        return 0, 0
    noms = sorted({l.strip() for l in open(liste) if l.strip() and not l.startswith("/") and ".." not in l})
    if not noms:
        return 0, octets_recus(r0.stdout, a.local)
    open(liste, "w").write("\n".join(noms) + "\n")
    r = subprocess.run(base + ["--files-from=" + liste, src, dest.rstrip("/") + "/"], capture_output=True, text=True, timeout=600)
    return len(noms), octets_recus(r0.stdout, a.local) + octets_recus(r.stdout, a.local)


def un_tour(a, dest: str) -> dict:
    t = time.time()
    tentatives = []
    if a.compteur and not a.final:
        # le mode borné : (1) la file, (2) les artefacts lourds FIGÉS du dossier d'envoi, (3) le reste, sans les lourds
        import fnmatch
        dist, loc, archive = plan_tour(a, dest)
        surcout = 300 * len(dist) + 1_000_000                     # la liste des fichiers et le protocole
        lourd = lambda k: any(fnmatch.fnmatch(os.path.basename(k), m) for m in LOURDS)  # noqa: E731
        if a.prioritaires:
            # les lourds figés qui ont changé (repérés par leurs tailles : la liste de la machine n'a pas à voyager)
            env = sorted(k for k in dist if k.startswith(ENVOI + "/") and change(dist, loc, k))
            if env:
                # le dossier figé entier (ses fichiers ne changent plus une fois posés : leurs tailles sont exactes)
                tentatives.append(tentative(a, dest, [ENVOI + "/"], sum(dist[k][0] for k in env) + surcout, archive, "envoi figé", ENVOI))
        if not any(x["sature"] for x in tentatives):
            reste = sum(v[0] for k, v in dist.items() if not k.startswith(ENVOI + "/") and not lourd(k) and change(dist, loc, k))
            tentatives.append(tentative(a, dest, [f"--exclude={ENVOI}/"] + [f"--exclude={m}" for m in LOURDS] + [""],
                                        reste + surcout, archive, "reste"))
        if any(x["sature"] for x in tentatives):
            return {"heure": time.strftime("%Y-%m-%dT%H:%M:%S"), "debut": round(t, 3), "sature": True, "tentatives": tentatives,
                    "identique": False, "archive_reservee": archive}
        n_prio, recus = sum(1 for x in tentatives if x["nom"] == "envoi figé"), 0
    else:
        n_prio, recus_prio = prioritaires(a, dest) if a.prioritaires and not a.final else (0, 0)
        recus = rsync(a, dest) + recus_prio
    if a.rapide and not a.final:
        c = comparer(empreintes_distantes(a, TAILLES), tailles_locales(dest))
        c["mode"] = "rapide (tailles)"
    else:
        c = comparer(empreintes_distantes(a), empreintes_locales(dest))
    c["prioritaires"] = n_prio
    if tentatives:
        c["tentatives"] = tentatives
        c["reserve"] = sum(x["reserve"] for x in tentatives)
    c["octets_recus"] = recus
    c["debut"] = round(t, 3)
    c["duree_s"] = round(time.time() - t, 1)
    c["heure"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    return c


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--hote", help="utilisateur@adresse du pod")
    p.add_argument("--port-ssh", type=int, default=22)
    p.add_argument("--cle", default=None, help="clé SSH")
    p.add_argument("--source", required=True)
    p.add_argument("--nom", default="seance")
    p.add_argument("--dest", default=None)
    p.add_argument("--periode", type=float, default=300)
    p.add_argument("--tours", type=int, default=0, help="0 = sans fin")
    p.add_argument("--final", action="store_true")
    p.add_argument("--local", action="store_true", help="source locale (test à sec)")
    p.add_argument("--sans-multiplexe", action="store_true", help="une connexion SSH neuve à chaque appel")
    p.add_argument("--rapide", action="store_true", help="copies périodiques : tailles seulement (la finale reste vérifiée)")
    p.add_argument("--prioritaires", default="", help="liste (relative à la source) des fichiers à copier d'abord")
    p.add_argument("--compteur", default="", help="le compte pessimiste du trafic montant (JSON), mis à jour avant chaque envoi")
    p.add_argument("--plafond-octets", type=int, default=10 * 10 ** 9, help="le plafond du trafic montant (avec l'archive réservée)")
    p.add_argument("--debit", type=int, default=5_000_000, help="B : octets par seconde au plus, par tentative")
    p.add_argument("--duree-max", type=int, default=30, help="T au plus : secondes par tentative (ajustée à ce qui est attendu)")
    a = p.parse_args()
    if not a.local and not a.hote:
        p.error("--hote requis (ou --local)")
    dest = os.path.expanduser(a.dest or os.path.join(DEST, a.nom))
    if os.path.abspath(dest).startswith(os.path.expanduser("~/Desktop")):
        raise SystemExit("refus : pas de données sur le Bureau (synchronisé par iCloud)")
    os.makedirs(dest, exist_ok=True)
    journal = os.path.join(dest, "..", f"{os.path.basename(dest)}-copies.jsonl")
    n = 0
    while True:
        try:
            c = un_tour(a, dest)
        except (subprocess.SubprocessError, OSError, ValueError) as e:
            c = {"heure": time.strftime("%Y-%m-%dT%H:%M:%S"), "erreur": repr(e)[:300], "identique": False}
        with open(journal, "a") as f:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
        etat = "identique" if c.get("identique") else f"à reprendre ({c.get('erreur') or (c.get('manquants', []) + c.get('differents', []))[:5]})"
        print(f"{c['heure']} copie : {c.get('fichiers', '?')} fichiers, {c.get('octets', '?')} octets, {etat}", flush=True)
        n += 1
        if a.final:
            if c.get("identique"):
                with open(os.path.join(dest, "..", f"{os.path.basename(dest)}-copie-verifiee.json"), "w") as f:
                    json.dump(c, f, ensure_ascii=False, indent=1)
                print("COPIE VÉRIFIÉE : le pod peut être supprimé")
                raise SystemExit(0)
            if n >= 3:
                print("COPIE NON VÉRIFIÉE après 3 essais : NE PAS supprimer le pod", file=sys.stderr)
                raise SystemExit(1)
            time.sleep(5)
            continue
        if a.tours and n >= a.tours:
            # En cours de séance, des journaux grossissent pendant le transfert : seule une vraie erreur (rsync, SSH,
            # empreintes illisibles) fait échouer une copie périodique. La copie finale (--final) reste stricte.
            raise SystemExit(1 if c.get("erreur") else 0)
        time.sleep(a.periode)


if __name__ == "__main__":
    main()
