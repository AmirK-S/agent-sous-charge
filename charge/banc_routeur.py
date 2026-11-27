"""Banc local du routeur (21/11), sans GPU : ce que le routeur seul ajoute, à débit imposé, contre des amonts qui
répondent comme vLLM (flux SSE, connexion inactive refermée à 5 s comme `VLLM_HTTP_TIMEOUT_KEEP_ALIVE`).

- les **amonts** : des serveurs HTTP minimes en asyncio pur (un processus chacun, bien moins coûteux que le routeur, pour
  ne mesurer que lui) ; chaque réponse : `--morceaux` morceaux SSE espacés de `--pas-ms`, puis `data: [DONE]` ;
- le **client** : arrivées de Poisson à débit fixe (boucle ouverte : une requête part à son heure, qu'une autre soit
  revenue ou non), sur plusieurs processus aiohttp ; chaque requête porte un corps de la taille d'un vrai appel (une liste
  de `--jetons` jetons) et un `X-Conversation` tiré dans un réservoir (l'affinité du routeur joue) ; mesures par requête :
  retard d'envoi, premier octet, fin, statut ;
- le **routeur** : la commande donnée (`--routeur "python -m charge.routeur … --processus 4"`), avec `{port}` et
  `{amonts}` remplacés ; son CPU (processus et enfants, psutil) relevé chaque seconde ; ou aucun (`--direct`) : le client
  vise les amonts eux-mêmes, par le même hachage (`charge.routeur.instance_de`), pour la latence de référence ;
- le **motif** : `continu` (le débit pendant `--duree-s`) ou `rafales` (des rafales d'une seconde séparées de pauses
  tirées entre 4,5 et 5,5 s : les connexions inactives meurent au moment où le routeur les reprend, la cause des 27
  erreurs d'agent de l'essai LFM2).

  python -m charge.banc_routeur --debit 300 --duree-s 60 --routeur "{py} -m charge.routeur --port {port} --amont {amonts} --processus 4" \
      --sortie /tmp/banc.json
Rend un JSON : envoyées, servies, erreurs (par type), servies par seconde, premier octet et fin (p50, p90, p99, max),
retard d'envoi p99, CPU du routeur (moyenne et maximum en % d'un cœur, sur la fenêtre), état /routeur.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import multiprocessing as mp
import os
import random
import shlex
import signal
import socket
import subprocess
import sys
import time
import urllib.request

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------------------------------------------- l'amont minime
def servir_amont(port: int, morceaux: int, pas_ms: float, garde_s: float) -> None:
    """Un faux vLLM minime : POST → flux SSE en morceaux (Transfer-Encoding chunked) ; GET /health, /metrics → 200.
    Une connexion inactive est refermée après `garde_s` secondes (uvicorn de vLLM : 5 s)."""
    async def client(lec: asyncio.StreamReader, ecr: asyncio.StreamWriter):
        try:
            while True:
                try:
                    ligne = await asyncio.wait_for(lec.readline(), garde_s)
                except asyncio.TimeoutError:
                    return   # inactive trop longtemps : refermée, comme uvicorn (timeout_keep_alive)
                if not ligne:
                    return
                methode, chemin = ligne.split()[:2]
                longueur = 0
                while True:
                    h = await lec.readline()
                    if h in (b"\r\n", b"\n", b""):
                        break
                    k, _, v = h.partition(b":")
                    if k.strip().lower() == b"content-length":
                        longueur = int(v.strip())
                if longueur:
                    await lec.readexactly(longueur)
                if methode == b"GET":
                    corps = b"ok" if chemin != b"/metrics" else b"vllm:num_requests_running 0\n"
                    ecr.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\n\r\n%s" % (len(corps), corps))
                    await ecr.drain()
                    continue
                ecr.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nTransfer-Encoding: chunked\r\n\r\n")
                for k in range(morceaux):
                    await asyncio.sleep(pas_ms / 1000)
                    m = b'data: {"choices":[{"index":0,"text":" mot mot mot mot","finish_reason":null}]}\n\n'
                    ecr.write(b"%x\r\n%s\r\n" % (len(m), m))
                    await ecr.drain()
                m = b"data: [DONE]\n\n"
                ecr.write(b"%x\r\n%s\r\n0\r\n\r\n" % (len(m), m))
                await ecr.drain()
        except (ConnectionError, asyncio.IncompleteReadError, ValueError):
            pass
        finally:
            ecr.close()

    async def principal():
        try:
            import uvloop  # noqa: F401
            asyncio.set_event_loop_policy(uvloop.EventLoopPolicy())
        except ImportError:
            pass
        s = await asyncio.start_server(client, "127.0.0.1", port, backlog=4096)
        async with s:
            await s.serve_forever()
    asyncio.run(principal())


# ------------------------------------------------------------------------------------------------------- le client
def rafales(duree_s: float, graine: int) -> list[tuple[float, float]]:
    """Les rafales du motif « rafales » : une seconde de trafic, puis une pause tirée entre 4,5 et 5,5 s (la même pour
    tous les travailleurs : elle ne dépend que de la graine)."""
    rnd, t, out = random.Random(graine), 0.0, []
    while t < duree_s:
        out.append((t, min(t + 1.0, duree_s)))
        t += 1.0 + rnd.uniform(4.5, 5.5)
    return out


def horaires(taux: float, motif: str, duree_s: float, rnd: random.Random, graine: int) -> list[float]:
    """Les heures d'envoi (s après le départ) : arrivées de Poisson au taux donné, pendant toute la durée (continu) ou
    seulement dans les rafales."""
    fenetres = [(0.0, duree_s)] if motif == "continu" else rafales(duree_s, graine)
    out = []
    for a, b in fenetres:
        t = a + rnd.expovariate(taux)
        while t < b:
            out.append(t)
            t += rnd.expovariate(taux)
    return out


def _travailleur(k: int, n: int, url_de, debit: float, motif: str, duree_s: float, t0: float, graine: int, jetons: int,
                 convs: int, sortie: str) -> None:
    import aiohttp

    async def principal():
        rnd = random.Random(graine * 1000 + k)
        corps_base = list(range(jetons))
        res = []
        conn = aiohttp.TCPConnector(limit=0, keepalive_timeout=4.0)   # côté client, plus court que le routeur (120 s)
        async with aiohttp.ClientSession(connector=conn, timeout=aiohttp.ClientTimeout(total=120)) as s:
            async def une(prevue: float, conv: str):
                d = {"prevue": prevue, "conv": conv}
                corps = json.dumps({"model": "faux", "prompt": corps_base + [rnd.randrange(10**6)], "max_tokens": 16,
                                    "stream": True}).encode()
                d["envoi"] = time.monotonic()
                try:
                    async with s.post(url_de(conv), data=corps, headers={"Content-Type": "application/json", "X-Conversation": conv}) as r:
                        d["statut"] = r.status
                        premier = None
                        async for _ in r.content.iter_any():
                            if premier is None:
                                premier = time.monotonic()
                        d["premier"] = premier
                        d["fin"] = time.monotonic()
                except Exception as e:  # noqa: BLE001
                    d["erreur"] = type(e).__name__
                    d["fin"] = time.monotonic()
                res.append(d)

            taches = []
            for off in horaires(debit / n, motif, duree_s, rnd, graine):   # chaque travailleur : sa part du débit
                t = t0 + off
                attente = t - time.monotonic()
                if attente > 0:
                    await asyncio.sleep(attente)
                conv = f"c{rnd.randrange(convs)}"
                taches.append(asyncio.ensure_future(une(t, conv)))
            await asyncio.gather(*taches)
        with open(sortie, "w") as f:
            json.dump(res, f)
    try:
        import uvloop
        uvloop.install()
    except ImportError:
        pass
    asyncio.run(principal())


def quantiles(x: list[float]) -> dict:
    if not x:
        return {}
    x = sorted(x)
    q = lambda p: x[min(len(x) - 1, int(p * len(x)))]  # noqa: E731
    return {"n": len(x), "p50_ms": round(q(0.5) * 1000, 2), "p90_ms": round(q(0.9) * 1000, 2), "p99_ms": round(q(0.99) * 1000, 2),
            "max_ms": round(x[-1] * 1000, 2)}


def _vivant(q) -> bool:
    import psutil
    try:
        return q.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


def arreter_groupe(p: subprocess.Popen) -> None:
    """Arrête un processus lancé dans son propre groupe et tous ses enfants : SIGTERM, 20 s, puis SIGKILL ; attendu."""
    import psutil
    try:
        enfants = psutil.Process(p.pid).children(recursive=True)
    except psutil.Error:
        enfants = []
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            p.wait(20 if sig == signal.SIGTERM else 5)
            _, vivants = psutil.wait_procs(enfants, timeout=10 if sig == signal.SIGTERM else 5)
            vivants = [q for q in vivants if _vivant(q)]   # un zombie (conteneur sans init qui les récolte) est mort
            if not vivants:
                return
        except subprocess.TimeoutExpired:
            continue
    raise SystemExit(f"processus encore vivants après SIGKILL : {p.pid}")


def arreter_processus(x) -> None:
    """Un processus multiprocessing : SIGTERM, 10 s, puis SIGKILL, 5 s ; vérifié (lève s'il vit encore)."""
    if x.pid is None:
        return
    if x.is_alive():
        x.terminate()
    x.join(10)
    if x.is_alive():
        x.kill()
        x.join(5)
    if x.is_alive():
        raise RuntimeError(f"processus {x.pid} encore vivant après SIGKILL")


def port_libre() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def attendre(url: str, s: float = 30) -> None:
    fin = time.time() + s
    while time.time() < fin:
        try:
            urllib.request.urlopen(url, timeout=1); return
        except Exception:  # noqa: BLE001
            time.sleep(0.2)
    raise SystemExit(f"{url} muet")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--debit", type=float, required=True, help="appels par seconde (moyenne des arrivées)")
    p.add_argument("--duree-s", type=float, default=60)
    p.add_argument("--chauffe-s", type=float, default=5, help="début écarté des mesures")
    p.add_argument("--motif", default="continu", choices=["continu", "rafales"])
    p.add_argument("--amonts", type=int, default=3)
    p.add_argument("--morceaux", type=int, default=14, help="morceaux SSE par réponse (≈ 54 jetons de LFM2, flux par 4)")
    p.add_argument("--pas-ms", type=float, default=20)
    p.add_argument("--garde-s", type=float, default=5.0, help="l'amont referme une connexion inactive après (vLLM : 5 s)")
    p.add_argument("--jetons", type=int, default=6000, help="jetons du prompt de chaque requête (corps d'environ 35 Ko)")
    p.add_argument("--conversations", type=int, default=3000)
    p.add_argument("--clients", type=int, default=4, help="processus du client")
    p.add_argument("--routeur", default="", help="commande du routeur, avec {py}, {port} et {amonts}")
    p.add_argument("--direct", action="store_true", help="sans routeur : le client vise l'instance de chaque conversation")
    p.add_argument("--graine", type=int, default=1)
    p.add_argument("--sortie", required=True)
    a = p.parse_args()
    sys.path.insert(0, ICI)
    d_tmp = a.sortie + ".d"
    os.makedirs(d_tmp, exist_ok=True)
    routeur, amonts, cl = None, [], []
    try:
        ports = [port_libre() for _ in range(a.amonts)]
        amonts = [mp.get_context("spawn").Process(target=servir_amont, args=(pt, a.morceaux, a.pas_ms, a.garde_s), daemon=True) for pt in ports]
        for x in amonts:
            x.start()
        for pt in ports:
            attendre(f"http://127.0.0.1:{pt}/health")
        routeur, port = None, None
        if not a.direct:
            port = port_libre()
            cmd = a.routeur.format(py=shlex.quote(sys.executable), port=port, amonts=",".join(f"http://127.0.0.1:{x}" for x in ports))
            routeur = subprocess.Popen(shlex.split(cmd), cwd=ICI, env=dict(os.environ, PYTHONPATH=os.pathsep.join(x for x in (ICI, os.environ.get("PYTHONPATH")) if x)),
                                       stdout=open(os.path.join(d_tmp, "routeur.log"), "w"), stderr=subprocess.STDOUT, start_new_session=True)
            attendre(f"http://127.0.0.1:{port}/health")
            time.sleep(1.0)
            base = f"http://127.0.0.1:{port}/v1/completions"
        import psutil
        t0 = time.monotonic() + 2.0
        ctx = mp.get_context("spawn")
        cl = []
        for k in range(a.clients):
            if a.direct:
                fn = _UrlDirect(ports)
            else:
                fn = _UrlFixe(base)
            cl.append(ctx.Process(target=_travailleur, args=(k, a.clients, fn, a.debit, a.motif, a.duree_s, t0, a.graine, a.jetons,
                                                              a.conversations, os.path.join(d_tmp, f"client-{k}.json"))))
        for x in cl:
            x.start()
        cpu = []
        if routeur is not None:
            famille = [psutil.Process(routeur.pid)]
            time.sleep(1.0)
            famille += famille[0].children(recursive=True)
            for q in famille:
                q.cpu_percent(None)
            while any(x.is_alive() for x in cl):
                time.sleep(1.0)
                tm = time.monotonic() - t0
                tot = 0.0
                for q in famille:
                    try:
                        tot += q.cpu_percent(None)
                    except psutil.Error:
                        pass
                if a.chauffe_s <= tm <= a.duree_s:
                    cpu.append(tot)
        for x in cl:
            x.join()
        etat = None
        if routeur is not None:
            try:
                etat = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/routeur", timeout=10))
            except Exception as e:  # noqa: BLE001
                etat = {"illisible": str(e)}
    finally:
        # (relectures de Sol du 21/11, B3) quoi qu'il arrive : clients, routeur (son groupe) et amonts arrêtés, tués
        # après le délai, attendus et vérifiés ; un échec n'empêche pas les suivants, ils sont dits tous à la fin
        echecs = []
        for x in cl + amonts:
            try:
                arreter_processus(x)
            except Exception as e:  # noqa: BLE001
                echecs.append(str(e))
        if routeur is not None:
            try:
                arreter_groupe(routeur)
            except (Exception, SystemExit) as e:  # noqa: BLE001
                echecs.append(str(e))
        if echecs:
            raise SystemExit("arrêt incomplet : " + " ; ".join(echecs))
    res = []
    for k in range(a.clients):
        res += json.load(open(os.path.join(d_tmp, f"client-{k}.json")))
    dedans = [r for r in res if a.chauffe_s <= r["prevue"] - t0 <= a.duree_s]
    ok = [r for r in dedans if r.get("statut") == 200 and r.get("premier") is not None and "erreur" not in r]
    erreurs: dict[str, int] = {}
    for r in res:
        if "erreur" in r or r.get("statut") != 200:
            k_ = r.get("erreur") or f"HTTP {r.get('statut')}"
            erreurs[k_] = erreurs.get(k_, 0) + 1
    fen = a.duree_s - a.chauffe_s
    sortie = {"debit_demande": a.debit, "motif": a.motif, "direct": a.direct, "routeur": a.routeur if not a.direct else None,
              "amonts": a.amonts, "morceaux": a.morceaux, "pas_ms": a.pas_ms, "garde_s": a.garde_s, "jetons": a.jetons,
              "envoyees": len(res), "erreurs": erreurs, "erreurs_total": sum(erreurs.values()),
              "servies_par_s_fenetre": round(len(ok) / fen, 1) if a.motif == "continu" else None,
              "premier_octet": quantiles([r["premier"] - r["envoi"] for r in ok]),
              "fin": quantiles([r["fin"] - r["envoi"] for r in ok]),
              "retard_envoi": quantiles([r["envoi"] - r["prevue"] for r in dedans]),
              "cpu_routeur_pc": ({"moyenne": round(sum(cpu) / len(cpu), 1), "max": round(max(cpu), 1), "n": len(cpu)} if cpu else None),
              "etat_routeur": etat}
    with open(a.sortie, "w") as f:
        json.dump(sortie, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: sortie[k] for k in ("debit_demande", "motif", "envoyees", "erreurs_total", "servies_par_s_fenetre",
                                             "premier_octet", "fin", "cpu_routeur_pc")}, ensure_ascii=False))


class _UrlFixe:
    def __init__(self, base): self.base = base
    def __call__(self, conv): return self.base


class _UrlDirect:
    def __init__(self, ports): self.ports = ports
    def __call__(self, conv):
        from charge.routeur import instance_de
        return f"http://127.0.0.1:{self.ports[instance_de({'x-conversation': conv}, {}, len(self.ports))]}/v1/completions"


if __name__ == "__main__":
    main()
