"""(Remplacé le 19/11 par charge/pod/archive_flux.py, en plusieurs flux et réservé sur la taille réelle ; gardé pour mémoire.)
Une tentative bornée de copie de l'archive finale (sixième relecture de Sol) : le même compteur persistant que la
séance (<nom>-trafic.json, charge/pod/copier.py), rsync --bwlimit=B au travers du transport plafonné
(charge/pod/limiteur.py) et une durée T imposée (groupe tué à T + 5 s) ; B × T réservé et débité AVANT la tentative ;
T plafonné au temps restant. Si la réservation ne tient pas dans le plafond : rien ne part (code 3), l'archive reste sur
l'instance. Une tentative interrompue reprend là où elle s'est arrêtée (--partial), et chaque tentative est débitée.

  python3 archive_bornee.py --source root@hôte:/workspace/seance-finale.tar.zst --port-ssh 22 --cle ~/.ssh/id \\
      --dest ARCHIVE --compteur <nom>-trafic.json --plafond-octets 10000000000 --debit 20000000 --duree 300
  python3 archive_bornee.py --local --source /chemin/archive … (à sec)
Codes : 0 la tentative s'est terminée (l'appelant vérifie l'empreinte), 1 interrompue (à relancer), 3 plafond.
"""
from __future__ import annotations

import argparse
import os
import shlex
import signal
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
from copier import ajouter_compteur, lire_compteur  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--source", required=True)
    p.add_argument("--dest", required=True)
    p.add_argument("--compteur", required=True)
    p.add_argument("--plafond-octets", type=int, default=10 * 10 ** 9)
    p.add_argument("--debit", type=int, default=20_000_000)
    p.add_argument("--duree", type=int, required=True, help="T : secondes au plus (déjà plafonnée au temps restant)")
    p.add_argument("--local", action="store_true")
    p.add_argument("--port-ssh", type=int, default=22)
    p.add_argument("--cle", default="")
    a = p.parse_args()
    B, T = a.debit, max(1, a.duree)
    R = B * T
    deja = lire_compteur(a.compteur)
    if deja + R > a.plafond_octets:
        print(f"plafond de trafic : {R} octets à réserver, {deja} déjà comptés, plafond {a.plafond_octets} : rien ne part")
        return 3
    ajouter_compteur(a.compteur, R)                                # AVANT : débité en entier, réussite ou échec
    lim = [sys.executable, os.path.join(ICI, "limiteur.py"), "--plafond", str(R), "--debit", str(B), "--"]
    if a.local:
        lim += ["bash", "-c", 'shift; exec "$@"', "rsh-local"]
        src = f"localhost:{a.source}"
    else:
        lim += ["ssh", "-p", str(a.port_ssh), "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "-o", "StrictHostKeyChecking=accept-new"] \
            + (["-i", os.path.expanduser(a.cle)] if a.cle else [])
        src = a.source
    cmd = ["rsync", "--partial", "--inplace", f"--timeout={T}", f"--bwlimit={max(1, B // 1024)}",
           "-e", " ".join(shlex.quote(x) for x in lim), src, a.dest]
    q = subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        code = q.wait(timeout=T + 5)
    except subprocess.TimeoutExpired:
        os.killpg(q.pid, signal.SIGKILL)                           # timeout -k : --partial garde ce qui est arrivé
        q.wait()
        code = None
    print(f"tentative : {R} octets réservés (B {B} o/s × T {T} s), rsync {code if code is not None else 'tué au délai'}")
    return 0 if code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
