"""(campagne v10, 22/11 ; lancé depuis le dépôt : python outils/banc_registre_robots.py) Débit du registre des robots (charge/budget_robots.py) : 8 processus, chacun garde ~12 appels « en vol » et fait
réserver puis régler en boucle pendant 15 s ; on compte les appels réglés par seconde (deux écritures sous verrou chacun)."""
import json
import multiprocessing as mp
import os
import sys
import tempfile
import time

sys.path.insert(0, os.getcwd())
from charge import budget_robots as br  # noqa: E402


def boucle(chemin, duree, q):
    os.environ["ROBOTS_PLAFOND_USD"] = "1000000"
    fin = time.time() + duree
    en_vol, n, attentes = [], 0, []
    while time.time() < fin:
        t = time.perf_counter()
        en_vol.append(br.reserver(chemin, 0.0004))
        attentes.append(time.perf_counter() - t)
        if len(en_vol) > 12:
            t = time.perf_counter()
            br.regler(chemin, en_vol.pop(0), 0.0003)
            attentes.append(time.perf_counter() - t)
            n += 1
    q.put((n, attentes))


if __name__ == "__main__":
    d = tempfile.mkdtemp()
    chemin = os.path.join(d, "registre.json")
    duree, np_ = 15, 8
    q = mp.Queue()
    ps = [mp.Process(target=boucle, args=(chemin, duree, q)) for _ in range(np_)]
    for p in ps:
        p.start()
    res = [q.get() for _ in ps]
    for p in ps:
        p.join()
    n = sum(r[0] for r in res)
    a = sorted(x for r in res for x in r[1])
    print(json.dumps({"processus": np_, "duree_s": duree, "appels_regles_par_s": round(n / duree, 1),
                      "attente_verrou_p50_ms": round(1000 * a[len(a) // 2], 2), "attente_verrou_p99_ms": round(1000 * a[int(len(a) * 0.99)], 2),
                      "charge_moyenne_mac": os.getloadavg()[0]}))
