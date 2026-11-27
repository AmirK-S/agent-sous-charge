"""Relais TCP de répétition à sec : transmet ECOUTE → CIBLE ; quand le fichier COUPE apparaît, réinitialise d'un coup
toutes les connexions ouvertes (comme une connexion fermée par le serveur au milieu d'une requête, le 09/11), puis
efface le fichier et continue d'accepter.
  python relais_coupe.py 8766 8765 /chemin/coupe
"""
import asyncio, os, socket, struct, sys

ECOUTE, CIBLE, COUPE = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
ouvertes = set()


def reset(w):
    try:
        s = w.get_extra_info("socket")
        if s is not None:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        w.transport.abort()
    except Exception:
        pass


async def tuyau(r, w):
    try:
        while (d := await r.read(65536)):
            w.write(d)
            await w.drain()
    except Exception:
        pass
    finally:
        reset(w)


async def client(r, w):
    try:
        r2, w2 = await asyncio.open_connection("127.0.0.1", CIBLE)
    except OSError:
        reset(w); return
    paire = (w, w2); ouvertes.add(paire)
    await asyncio.gather(tuyau(r, w2), tuyau(r2, w))
    ouvertes.discard(paire)


async def veille():
    while True:
        await asyncio.sleep(0.2)
        if os.path.exists(COUPE):
            n = len(ouvertes)
            for a, b in list(ouvertes):
                reset(a); reset(b)
            os.remove(COUPE)
            print(f"coupure : {n} connexions réinitialisées", flush=True)


async def main():
    srv = await asyncio.start_server(client, "127.0.0.1", ECOUTE)
    async with srv:
        await asyncio.gather(srv.serve_forever(), veille())

asyncio.run(main())
