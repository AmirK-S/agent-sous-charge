"""Les gardes de temps de charge/capacite_robots.py : une requête qui ne répond jamais (le serveur garde la connexion
ouverte sans rien envoyer) est comptée « sans réponse » et la marche finit à l'heure ; une requête qui ne se laisse même
pas annuler (la tâche figée de la campagne v9, 17/11) est comptée aussi ; le JSON de sortie est écrit marche après marche."""
import asyncio
import json
import os
import tempfile
import time
import unittest

import httpx

from charge import capacite_robots as cr
from charge.robots import ConfigRobotIA

REPONSE = json.dumps({"choices": [{"message": {"content": "bonjour"}}], "usage": {"cost": 0.0001, "prompt_tokens": 10,
                                                                                     "completion_tokens": 3}, "provider": "faux"})


async def serveur_muet_une_fois_sur_deux():
    """Un faux point d'API : une requête sur deux reçoit une réponse 200, l'autre jamais rien (connexion gardée)."""
    compte = [0]

    async def client(r, w):
        try:
            tete = await r.readuntil(b"\r\n\r\n")
            n = int(next((l.split(b":")[1] for l in tete.split(b"\r\n") if l.lower().startswith(b"content-length")), b"0"))
            await r.readexactly(n)
            compte[0] += 1
            if compte[0] % 2 == 0:
                await asyncio.sleep(3600)   # ne répond jamais
            corps = REPONSE.encode()
            w.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: " + str(len(corps)).encode() + b"\r\n\r\n" + corps)
            await w.drain()
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.CancelledError):
            pass
        finally:
            w.close()
    s = await asyncio.start_server(client, "127.0.0.1", 0)
    return s, s.sockets[0].getsockname()[1]


class Figee:
    """Un client dont la requête ne se laisse pas annuler : elle avale chaque annulation et dort encore."""
    async def post(self, *a, **k):
        while True:
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                continue


class TestGardes(unittest.TestCase):
    def test_requete_sans_reponse(self):
        async def jouer():
            s, port = await serveur_muet_une_fois_sur_deux()
            cfg = ConfigRobotIA(url=f"http://127.0.0.1:{port}/v1/chat/completions")
            async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=5)) as http:
                t = time.monotonic()
                r = await cr.palier(8.0, 1.0, http, "faux", cfg, ["systeme"], "bonjour", 10.0, [0.0], delai_s=0.5)
                duree = time.monotonic() - t
            s.close()
            return r, duree
        r, duree = asyncio.run(jouer())
        self.assertLess(duree, 1.0 + 2 * 0.5 + 1.0)           # la marche finit à l'heure malgré les requêtes muettes
        self.assertGreater(r["sans_reponse"], 0)
        self.assertGreater(r["reussis"], 0)
        self.assertEqual(r["reussis"] + r["sans_reponse"], r["envoyes"])
        self.assertFalse(cr.palier_tenu(r))                   # les sans-réponse comptent comme des échecs

    def test_requete_figee(self):
        async def jouer():
            cfg = ConfigRobotIA(url="http://127.0.0.1:9/inutile")
            t = time.monotonic()
            r = await cr.palier(5.0, 0.6, Figee(), "faux", cfg, ["systeme"], "bonjour", 10.0, [0.0], delai_s=0.2)
            return r, time.monotonic() - t
        # asyncio.run attendrait pour toujours la tâche figée en fermant la boucle : cr.executer ne l'attend pas
        r, duree = cr.executer(jouer(), sortir_si_fige=False)
        self.assertLess(duree, 0.6 + 2 * 0.2 + 5 + 1.0)       # la garde de la marche, puis 5 s d'attente de l'annulation
        self.assertGreater(r["envoyes"], 0)
        self.assertEqual(r["sans_reponse"], r["envoyes"])
        self.assertEqual(r["annulees_par_la_garde"], r["envoyes"])

    def test_plafond_au_pire(self):
        # des requêtes qui ne répondent jamais : leur coût est inconnu, elles comptent au pire ; la marche s'arrête de lancer
        async def jouer():
            cfg = ConfigRobotIA(url="http://127.0.0.1:9/inutile")
            depense = [0.0]
            r = await cr.palier(50.0, 1.0, Figee(), "faux", cfg, ["s"], "b", 0.03, depense, delai_s=0.2, cout_inconnu=0.01)
            return r, depense[0]
        r, depense = cr.executer(jouer(), sortir_si_fige=False)
        self.assertLessEqual(r["envoyes"], 3)                 # 3 × 0,01 $ engagés au pire : plus rien n'est lancé
        self.assertAlmostEqual(depense, 0.01 * r["envoyes"])
        self.assertAlmostEqual(cr.engage([{"cout": 0.002}, {"code": "sans_reponse"}], 3, 0.0005), 0.002 + 2 * 0.002)

    def test_sortie_ecrite_d_un_coup(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "sous", "capacite.json")
            cr.ecrire_sortie(c, {"paliers": [{"envoyes": 3}], "en_cours": True})
            self.assertEqual(json.load(open(c))["en_cours"], True)
            cr.ecrire_sortie(c, {"paliers": [{"envoyes": 3}, {"envoyes": 5}], "en_cours": False})
            self.assertEqual(len(json.load(open(c))["paliers"]), 2)
            self.assertFalse(os.path.exists(c + ".tmp"))


if __name__ == "__main__":
    unittest.main()
