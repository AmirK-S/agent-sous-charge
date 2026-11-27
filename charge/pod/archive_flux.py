"""La copie de l'archive finale en plusieurs flux (atelier ×N, 19/11 : 333 Mo à ≈ 255 Ko/s sur un seul flux, la garde du
Mac a coupé la copie à 81 Mo ; à la main, 8 flux par plages d'octets : 325 Mo en 6 min). Remplace, pour la copie finale
(pod/essai-h100-mac.sh) et la récupération (pod/recuperer-cloture.sh), la tentative unique de charge/pod/copie_archive.py
et le rsync de charge/pod/archive_bornee.py.

- L'archive est coupée en morceaux (32 Mio par défaut, au moins un par flux) ; FLUX connexions en parallèle (4 à 6 ; 6 au
  plus), chacune tire un morceau à la fois : « tail -c +{debut1} archive | head -c {longueur} » sur la machine ; chaque
  morceau dans son propre fichier (<dest>.morceaux/), repris à l'octet près (une coupure ou un flux immobile plus de
  --immobile-s : le morceau repart de ce qu'il a reçu, jusqu'à --essais-morceau fois).
- Le trafic : la réservation se base sur la TAILLE RÉELLE de ce qui manque (jamais B × T : un B par défaut de 20 Mo/s
  réservait 720 Mo pour copier 14 Mo et épuisait le plafond), réservée au compteur de la séance AVANT tout envoi, refusée
  au-delà du plafond (code 3, rien ne part) ; chaque reprise d'un morceau réserve à nouveau ce qui lui manque ; chaque
  tentative passe par le transport plafonné (charge/pod/limiteur.py : jamais plus que sa réservation).
- La fenêtre : rien ne démarre après --limite-epoch, tout s'arrête à elle.
- Le progrès : --progres F reçoit « <octets reçus> <attendus> <époque du dernier octet reçu> » toutes les 2 s (la garde
  du Mac compte ces octets comme un progrès : pod/garde-mac.sh ; une copie immobile garde son ancienne époque).
- La fin : morceaux mis bout à bout, taille et SHA-256 contre ceux publiés (archive.json) ; sinon rien n'est gardé.

  python archive_flux.py --dest ARCH --octets N --empreinte SHA [--flux 6] [--compteur F --plafond-octets P]
      [--limite-epoch T] [--progres F] -- <commande qui écrit les octets {debut1}… sur {longueur} octets>
(« {debut} » : décalage depuis 0 ; « {debut1} » : décalage + 1, pour « tail -c + » ; « {longueur} » : octets du morceau.)
Codes : 0 copiée et vérifiée, 1 incomplète ou empreinte différente (relançable : les morceaux reçus sont gardés), 3 plafond.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import copier  # noqa: E402

FLUX_MAX = 6
MORCEAU = 32 * 1024 * 1024


def morceaux(octets: int, flux: int, taille: int = MORCEAU) -> list[tuple[int, int]]:
    """(début, longueur) de chaque morceau : au moins un par flux, au plus `taille` octets chacun."""
    if octets <= 0:
        return []
    n = max(flux, -(-octets // taille))
    n = min(n, octets)
    p = -(-octets // n)
    return [(d, min(p, octets - d)) for d in range(0, octets, p)]


def sha(f: str) -> str:
    h = hashlib.sha256()
    with open(f, "rb") as x:
        for b in iter(lambda: x.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def taille(f: str) -> int:
    try:
        return os.path.getsize(f)
    except OSError:
        return 0


class Copie:
    def __init__(self, a):
        self.a = a
        self.flux = max(1, min(FLUX_MAX, a.flux))
        self.rep = a.dest + ".morceaux"
        self.plan = morceaux(a.octets, self.flux, a.morceau_octets)
        self.verrou = threading.Lock()
        self.journal: list[dict] = []
        self.reserve = 0
        self.refus = None
        self.fin = threading.Event()
        self.vu, self.t_vu = -1, time.time()

    def part(self, i: int) -> str:
        return os.path.join(self.rep, f"{i:04d}")

    def recus(self) -> int:
        return sum(min(taille(self.part(i)), n) for i, (_, n) in enumerate(self.plan))

    def reserver(self, n: int) -> bool:
        """Réserve n octets au compteur de la séance, AVANT l'envoi ; False si le plafond ne le permet pas."""
        if not self.a.compteur or n <= 0:
            with self.verrou:
                self.reserve += max(0, n)
            return True
        with self.verrou:
            deja = copier.lire_compteur(self.a.compteur)
            if deja + n > self.a.plafond_octets:
                self.refus = f"plafond du trafic ({deja} + {n} > {self.a.plafond_octets})"
                return False
            copier.ajouter_compteur(self.a.compteur, n)
            self.reserve += n
            return True

    def progres(self) -> None:
        if not self.a.progres:
            return
        r = self.recus()
        if r > self.vu:
            self.vu, self.t_vu = r, time.time()
        try:
            open(self.a.progres + ".tmp", "w").write(f"{r} {self.a.octets} {int(self.t_vu)}\n")
            os.replace(self.a.progres + ".tmp", self.a.progres)
        except OSError:
            pass

    def tentative(self, i: int, k: int) -> bool:
        """Une tentative du morceau i, depuis ce qu'il a reçu ; True s'il est complet."""
        debut, n = self.plan[i]
        f = self.part(i)
        deja = taille(f)
        if deja > n:                    # jamais plus long que le morceau : repris de zéro
            os.remove(f); deja = 0
        if deja == n:
            return True
        reste = n - deja
        if k > 1 and not self.reserver(reste):   # la première tentative est dans la réservation initiale
            return False
        cmd = [x.replace("{debut1}", str(debut + deja + 1)).replace("{debut}", str(debut + deja)).replace("{longueur}", str(reste))
               for x in self.a.commande]
        lim = [sys.executable, os.path.join(ICI, "limiteur.py"), "--plafond", str(reste),
               "--debit", str(int(self.a.debit_flux) if self.a.debit_flux else 10 ** 12), "--"] + cmd
        t0 = time.time()
        code = None
        with open(f, "ab") as out:
            q = subprocess.Popen(lim, stdout=out, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
            vu, t_vu = deja, time.time()
            while q.poll() is None:
                time.sleep(0.5)
                t = taille(f)
                if t > vu:
                    vu, t_vu = t, time.time()
                pourquoi = ("immobile" if time.time() - t_vu > self.a.immobile_s else
                            "fenêtre" if time.time() > self.a.limite_epoch else "arrêt" if self.fin.is_set() else None)
                if pourquoi:
                    try:
                        os.killpg(q.pid, signal.SIGKILL)
                    except OSError:
                        pass
                    q.wait()
                    code = pourquoi
                    break
            if code is None:
                code = q.returncode
        apres = taille(f)
        with self.verrou:
            self.journal.append({"morceau": i, "essai": k, "debut": debut + deja, "demandes": reste, "recus": apres - deja,
                                 "code": code, "duree_s": round(time.time() - t0, 1)})
        return apres == n

    def travailleur(self, file: queue.Queue) -> None:
        while not self.fin.is_set():
            try:
                i = file.get_nowait()
            except queue.Empty:
                return
            for k in range(1, self.a.essais_morceau + 1):
                if self.fin.is_set() or time.time() > self.a.limite_epoch - 2:
                    break
                if self.tentative(i, k):
                    break
                if self.refus:
                    self.fin.set(); break
                time.sleep(self.a.pause_s)

    def copier(self) -> dict:
        t0 = time.time()
        a = self.a
        if os.path.exists(a.dest) and taille(a.dest) == a.octets and sha(a.dest) == a.empreinte:
            return {"ok": True, "octets": a.octets, "attendus": a.octets, "deja_la": True, "flux": self.flux, "reserve": 0}
        os.makedirs(self.rep, exist_ok=True)
        manque = a.octets - self.recus()
        if time.time() > a.limite_epoch - 5:
            return {"ok": False, "octets": self.recus(), "attendus": a.octets, "refus": "fenêtre de preuve épuisée", "flux": self.flux, "reserve": 0}
        if not self.reserver(manque):
            return {"ok": False, "octets": self.recus(), "attendus": a.octets, "refus": self.refus, "flux": self.flux, "reserve": 0, "code": 3}
        file: queue.Queue = queue.Queue()
        for i in range(len(self.plan)):
            file.put(i)
        ths = [threading.Thread(target=self.travailleur, args=(file,), daemon=True) for _ in range(self.flux)]
        for t in ths:
            t.start()
        while any(t.is_alive() for t in ths):
            self.progres()
            for t in ths:
                t.join(timeout=2.0 / len(ths))
        self.progres()
        recus = self.recus()
        r = {"ok": False, "octets": recus, "attendus": a.octets, "flux": self.flux, "morceaux": len(self.plan), "reserve": self.reserve,
             "tentatives": len(self.journal), "reprises": sum(1 for j in self.journal if j["essai"] > 1),
             "duree_s": round(time.time() - t0, 1), "journal": self.journal}
        if self.refus:
            r["refus"] = self.refus
        if recus != a.octets:
            r["raison"] = "incomplète : les morceaux reçus sont gardés, une relance reprend à l'octet près"
            return r
        with open(a.dest + ".tmp", "wb") as out:
            for i in range(len(self.plan)):
                with open(self.part(i), "rb") as x:
                    shutil.copyfileobj(x, out, 1 << 20)
        h = sha(a.dest + ".tmp")
        if h != a.empreinte:
            os.remove(a.dest + ".tmp"); shutil.rmtree(self.rep, ignore_errors=True)
            r["raison"] = f"empreinte différente ({h} ≠ {a.empreinte}) : rien n'est gardé"
            return r
        os.replace(a.dest + ".tmp", a.dest)
        shutil.rmtree(self.rep, ignore_errors=True)
        r.update(ok=True, octets=taille(a.dest), debit_moyen=round(a.octets / max(0.1, r["duree_s"])))
        return r


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dest", required=True); p.add_argument("--octets", type=int, required=True)
    p.add_argument("--empreinte", required=True)
    p.add_argument("--flux", type=int, default=6, help=f"connexions en parallèle (1 à {FLUX_MAX})")
    p.add_argument("--morceau-octets", type=int, default=MORCEAU)
    p.add_argument("--compteur", default=""); p.add_argument("--plafond-octets", type=int, default=10 * 10 ** 9)
    p.add_argument("--limite-epoch", type=float, default=0, help="rien après cette heure (0 : dans 1 h)")
    p.add_argument("--immobile-s", type=float, default=60, help="un flux qui ne reçoit rien pendant ce temps est coupé et repris")
    p.add_argument("--essais-morceau", type=int, default=6)
    p.add_argument("--pause-s", type=float, default=2.0)
    p.add_argument("--debit-flux", type=float, default=0, help="octets/s au plus par flux (0 : sans limite ; à sec : un lien lent)")
    p.add_argument("--progres", default="")
    p.add_argument("commande", nargs=argparse.REMAINDER)
    a = p.parse_args()
    if a.commande and a.commande[0] == "--":
        a.commande = a.commande[1:]
    if not a.commande:
        p.error("il faut la commande qui écrit un morceau")
    if not a.limite_epoch:
        a.limite_epoch = time.time() + 3600
    r = Copie(a).copier()
    print(json.dumps({k: v for k, v in r.items() if k != "journal"} | {"journal": r.get("journal", [])[-12:]}, ensure_ascii=False))
    return 0 if r["ok"] else (3 if r.get("code") == 3 else 1)


if __name__ == "__main__":
    sys.exit(main())
