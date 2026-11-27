"""La copie de l'archive finale vers le Mac, dimensionnée sur le débit RÉELLEMENT mesuré et reprenable (18/11, défaut vu en
vrai à la fin du diagnostic, Vast 61151711, Japon : T = octets / 20 Mo/s + 20 s, soit 26 s pour 127 Mo ; le lien était
bien plus lent, la copie a été coupée à 8 Mo, aucune preuve).

- Le débit mesuré : la médiane des dernières copies continues de la séance (<dest>-copies.jsonl : chaque tentative réussie,
  octets attendus / durée), à défaut 1 Mo/s (prudent).
- Une tentative : T = 3 × (octets restants / débit mesuré) + 60 s, plafonné au temps qui reste avant la fin de la fenêtre
  de preuve ; débit permis B = 1,5 × le débit mesuré (jamais 20 Mo/s supposés) ; B × T réservé AU COMPTEUR AVANT, débité en
  entier (le plafond du trafic montant tient) ; la source relue au décalage déjà reçu (reprise).
- Jusqu'à 3 tentatives tant que la fenêtre le permet ; fini quand la taille et l'empreinte sont celles publiées.

  python copie_archive.py --dest ARCH --octets N --empreinte SHA --copies <dest>-copies.jsonl --compteur <dest>-trafic.json \
      --plafond-octets P --limite-epoch T -- <commande qui écrit l'archive à partir de l'octet {decalage}>
(dans la commande, « {decalage} » est remplacé par le nombre d'octets déjà reçus : « tail -c +{decalage1} fichier »
utilise {decalage1} = décalage + 1.)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import copier  # noqa: E402

DEBIT_DEFAUT = 1_000_000
MARGE, FIXE_S, ESSAIS, B_FACTEUR = 3.0, 60.0, 3, 1.5


def debit_mesure(copies: str, n: int = 10, mini_octets: int = 1_000_000) -> float | None:
    """La médiane des débits observés (octets attendus / durée) sur les n dernières tentatives réussies d'au moins 1 Mo."""
    obs = []
    try:
        for l in open(copies):
            try:
                c = json.loads(l)
            except ValueError:
                continue
            for t in c.get("tentatives") or []:
                if t.get("code") == 0 and (t.get("attendus") or 0) >= mini_octets and (t.get("duree_s") or 0) > 0:
                    obs.append(t["attendus"] / t["duree_s"])
    except OSError:
        return None
    return statistics.median(obs[-n:]) if obs else None


def sha(f: str) -> str:
    h = hashlib.sha256()
    with open(f, "rb") as x:
        for b in iter(lambda: x.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def plan(octets_restants: int, debit: float, reste_s: float, marge: float = MARGE, fixe_s: float = FIXE_S) -> tuple[int, int]:
    """(T, B) d'une tentative."""
    T = max(1, int(min(max(1.0, reste_s), marge * octets_restants / debit + fixe_s)))
    B = int(B_FACTEUR * debit)
    return T, B


def copier_archive(a) -> dict:
    debit = debit_mesure(a.copies) if a.copies else None
    debit = a.debit or debit or DEBIT_DEFAUT
    journal = []
    for k in range(1, a.essais + 1):
        recu = os.path.getsize(a.dest) if os.path.exists(a.dest) else 0
        if recu >= a.octets:
            break
        reste_s = a.limite_epoch - time.time()
        if reste_s < 5:
            journal.append({"essai": k, "refus": "fenêtre de preuve épuisée"}); break
        T, B = plan(a.octets - recu, debit, reste_s, a.marge, a.fixe_s)
        R = B * T
        if a.compteur:
            deja = copier.lire_compteur(a.compteur)
            if deja + R > a.plafond_octets:
                journal.append({"essai": k, "refus": f"plafond du trafic ({deja} + {R} > {a.plafond_octets})"}); break
            copier.ajouter_compteur(a.compteur, R)          # AVANT : réussite ou échec, débité en entier
        cmd = [x.replace("{decalage1}", str(recu + 1)).replace("{decalage}", str(recu)) for x in a.commande]
        lim = [sys.executable, os.path.join(ICI, "limiteur.py"), "--plafond", str(R), "--debit", str(B), "--"] + cmd
        t0 = time.time()
        with open(a.dest, "ab") as out:
            # T imposé ; à T, TOUT le groupe tué (le limiteur et sa source : rien n'écrit plus après, la reprise part du
            # vrai décalage)
            q = subprocess.Popen(lim, stdout=out, stderr=subprocess.DEVNULL, start_new_session=True)
            try:
                code = q.wait(timeout=T)
            except subprocess.TimeoutExpired:
                import signal
                os.killpg(q.pid, signal.SIGKILL)
                q.wait()
                code = "délai"
        apres = os.path.getsize(a.dest)
        duree = time.time() - t0
        journal.append({"essai": k, "decalage": recu, "T": T, "B": B, "reserve": R, "code": code, "recus": apres - recu,
                        "duree_s": round(duree, 1)})
        if apres - recu > 1_000_000 and duree > 1:
            debit = max(debit * 0.5, min(debit * 2, (apres - recu) / duree))   # le lien de CETTE copie, pour la suivante
    fin = os.path.getsize(a.dest) if os.path.exists(a.dest) else 0
    ok = fin == a.octets and sha(a.dest) == a.empreinte
    return {"ok": ok, "octets": fin, "attendus": a.octets, "debit_mesure": round(debit), "essais": journal}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dest", required=True); p.add_argument("--octets", type=int, required=True)
    p.add_argument("--empreinte", required=True); p.add_argument("--copies", default="")
    p.add_argument("--compteur", default=""); p.add_argument("--plafond-octets", type=int, default=10 * 10 ** 9)
    p.add_argument("--limite-epoch", type=float, required=True)
    p.add_argument("--debit", type=float, default=0, help="débit imposé (octets/s) au lieu du mesuré")
    p.add_argument("--essais", type=int, default=ESSAIS); p.add_argument("--marge", type=float, default=MARGE)
    p.add_argument("--fixe-s", type=float, default=FIXE_S)
    p.add_argument("commande", nargs=argparse.REMAINDER)
    a = p.parse_args()
    if a.commande and a.commande[0] == "--":
        a.commande = a.commande[1:]
    r = copier_archive(a)
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
