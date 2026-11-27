"""Le transport borné des copies de la clôture (cinquième relecture de Sol) : un relais placé entre rsync (ou `cat`) et
ssh. Il lance la commande donnée, relaie l'entrée standard vers elle et sa sortie vers la sienne, compte les octets qui
ARRIVENT de la machine, ne dépasse jamais --debit (octets/s, il dort au besoin) et coupe tout (code 3) dès que --plafond
octets sont arrivés : quoi que fasse la source (un fichier qui grossit pendant l'envoi), une tentative ne transfère
jamais plus que ce qui a été réservé pour elle.

  rsync -e "python3 limiteur.py --plafond 50000000 --debit 5000000 -- ssh -p 22 …" root@hôte:/workspace/seance/ dest/
  python3 limiteur.py --plafond N --debit B -- ssh … "cat /workspace/seance-finale.tar.zst" > archive
"""
from __future__ import annotations

import argparse
import os
import select
import subprocess
import sys
import threading
import time


def lire(fd: int, n: int) -> bytes:
    """Lecture qui tolère un descripteur non bloquant (openrsync partage sa socket non bloquante avec le shell distant)."""
    while True:
        try:
            return os.read(fd, n)
        except BlockingIOError:
            select.select([fd], [], [], 1.0)


def ecrire(fd: int, b: bytes) -> None:
    while b:
        try:
            b = b[os.write(fd, b):]
        except BlockingIOError:
            select.select([], [fd], [], 1.0)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--plafond", type=int, required=True, help="octets entrants au plus")
    p.add_argument("--debit", type=int, required=True, help="octets entrants par seconde au plus")
    p.add_argument("--compte", default="", help="fichier : les octets réellement arrivés, écrits à la fin")
    p.add_argument("commande", nargs=argparse.REMAINDER)
    a = p.parse_args()
    cmd = a.commande[1:] if a.commande and a.commande[0] == "--" else a.commande
    # une paire de sockets pour l'enfant (son entrée et sa sortie) : rsync --server en local (openrsync) les exige
    import socket
    nous, lui = socket.socketpair()
    q = subprocess.Popen(cmd, stdin=lui.fileno(), stdout=lui.fileno(), pass_fds=())
    lui.close()

    def vers_enfant():
        try:
            while True:
                b = lire(0, 65536)
                if not b:
                    break
                nous.sendall(b)
        except OSError:
            pass
        try:
            nous.shutdown(socket.SHUT_WR)
        except OSError:
            pass
    threading.Thread(target=vers_enfant, daemon=True).start()
    recus, t0, code = 0, time.monotonic(), 0
    try:
        while True:
            b = nous.recv(min(65536, max(1, a.plafond - recus)))
            if not b:
                break
            recus += len(b)
            ecrire(1, b)
            attente = recus / a.debit - (time.monotonic() - t0)
            if attente > 0:
                time.sleep(attente)
            if recus >= a.plafond:
                # le plafond atteint : la tentative s'arrête là (rsync --partial garde ce qui est arrivé)
                code = 3
                break
    except OSError:
        code = 4
    if code:
        q.kill()
    q.wait()
    if a.compte:
        open(a.compte, "w").write(str(recus))
    return code or q.returncode


if __name__ == "__main__":
    sys.exit(main())
