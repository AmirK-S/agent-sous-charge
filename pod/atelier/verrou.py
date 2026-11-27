"""Le verrou unique de la carte (atelier ×30 ; deuxième relecture de Sol du 18/11, P0-2) : un verrou NOYAU, flock sur un
seul fichier ($SEANCE/atelier/carte.verrou), le même en bash (pod/atelier/commun.sh, prendre_verrou : `flock`, ou ce
module sur le Mac qui n'a pas `flock`) et en Python (fcntl.flock). Tenu pendant toute l'opération : le noyau le rend à la
mort du dernier processus qui garde le descripteur (plus de répertoire ni de pid à interpréter, plus de course).
Les appels imbriqués héritent du DESCRIPTEUR (X30_VERROU_FD, X30_VERROU_TENU=1 dans l'environnement) : un flock sur ce
même descripteur réussit (même description de fichier ouvert), un flock d'un autre processus, qui ouvre le fichier à
neuf, échoue. Les processus détachés de longue vie (instances, routeur, collecte) ne reçoivent jamais ce descripteur.

  python verrou.py tenir FD   # (bash, sans `flock`) : prend le verrou sur le descripteur FD hérité ; code 1 si pris
  python verrou.py herite FD  # code 0 si FD porte déjà le verrou (appel imbriqué)
"""
from __future__ import annotations

import fcntl
import os
import sys


_PRIS: set[int] = set()   # les descripteurs pris ICI (un verrou hérité n'est jamais rendu par l'enfant)


def chemin(at: str) -> str:
    return os.path.join(at, "carte.verrou")


def _essayer(fd: int) -> bool:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def tenu_par(at: str) -> str:
    try:
        return open(chemin(at) + ".qui").read().strip() or "inconnu"
    except OSError:
        return "inconnu"


def herite() -> int | None:
    """Le descripteur hérité du parent qui tient le verrou, s'il le porte vraiment."""
    if os.environ.get("X30_VERROU_TENU") != "1":
        return None
    try:
        fd = int(os.environ.get("X30_VERROU_FD", ""))
    except ValueError:
        return None
    try:
        os.fstat(fd)
    except OSError:
        return None
    return fd if _essayer(fd) else None


def prendre(at: str, nom: str) -> int | None:
    """Rend le descripteur qui porte le verrou (hérité ou pris), None si un autre le tient. Le descripteur est rendu
    héritable et annoncé dans l'environnement : les sous-processus le reçoivent par pass_fds."""
    fd = herite()
    if fd is not None:
        return fd
    os.makedirs(at, exist_ok=True)
    fd = os.open(chemin(at), os.O_RDWR | os.O_CREAT, 0o644)
    if not _essayer(fd):
        os.close(fd)
        return None
    os.set_inheritable(fd, True)
    _PRIS.add(fd)
    os.environ.update(X30_VERROU_TENU="1", X30_VERROU_FD=str(fd))
    open(chemin(at) + ".qui", "w").write(f"{nom} ({os.getpid()})\n")
    return fd


def liberer(at: str, fd: int | None) -> None:
    """Rend le verrou s'il a été pris ici (pas s'il est hérité : le parent le garde)."""
    if fd is None or fd not in _PRIS:
        return
    _PRIS.discard(fd)
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
    except OSError:
        pass
    os.environ.pop("X30_VERROU_TENU", None)
    os.environ.pop("X30_VERROU_FD", None)


if __name__ == "__main__":
    c, fd = sys.argv[1], int(sys.argv[2])
    sys.exit(0 if _essayer(fd) else 1)
