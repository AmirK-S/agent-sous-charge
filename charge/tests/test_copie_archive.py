"""La copie de l'archive finale sur un lien lent (18/11 : 26 s supposés pour 127 Mo au diagnostic, copie coupée à 8 Mo).

  python -m unittest charge.tests.test_copie_archive -v
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.path.dirname(os.path.dirname(ICI))
CA = os.path.join(DEPOT, "charge", "pod", "copie_archive.py")
LIM = os.path.join(DEPOT, "charge", "pod", "limiteur.py")
sys.path.insert(0, os.path.join(DEPOT, "charge", "pod"))
import copie_archive  # noqa: E402


def archive(d, n):
    f = os.path.join(d, "seance-finale.tar.zst")
    open(f, "wb").write(os.urandom(n))
    return f, hashlib.sha256(open(f, "rb").read()).hexdigest()


def copies(d, debits):
    f = os.path.join(d, "x-copies.jsonl")
    with open(f, "w") as o:
        for b in debits:
            o.write(json.dumps({"tentatives": [{"code": 0, "attendus": 2_000_000, "duree_s": 2_000_000 / b}]}) + "\n")
    return f


class TestCopieArchive(unittest.TestCase):
    def lancer(self, d, f, n, h, *opts, lien=1_000_000):
        dest = os.path.join(d, "arch")
        cmd = [sys.executable, CA, "--dest", dest, "--octets", str(n), "--empreinte", h, "--limite-epoch", str(time.time() + 300),
               "--compteur", os.path.join(d, "trafic.json"), *opts, "--",
               sys.executable, LIM, "--plafond", str(10 ** 12), "--debit", str(lien), "--", "tail", "-c", "+{decalage1}", f]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=200)
        return r, json.loads(r.stdout or "{}"), dest

    def test_debit_mesure_mediane(self):
        d = tempfile.mkdtemp()
        self.assertEqual(copie_archive.debit_mesure(copies(d, [1e6, 3e6, 2e6])), 2e6)
        self.assertIsNone(copie_archive.debit_mesure(os.path.join(d, "absent")))
        T, B = copie_archive.plan(127_000_000, 1e6, 10_000)
        self.assertEqual((T, B), (int(3 * 127 + 60), 1_500_000))            # 441 s pour 127 Mo à 1 Mo/s, pas 26 s

    def test_lien_lent_1_mo_par_s_l_archive_arrive(self):
        # le débit mesuré pendant la séance (1 Mo/s) : l'archive de 3 Mo passe d'un coup, réservée au compteur avant
        d = tempfile.mkdtemp()
        f, h = archive(d, 3_000_000)
        r, j, dest = self.lancer(d, f, 3_000_000, h, "--copies", copies(d, [1e6] * 5))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(j["ok"]); self.assertEqual(len(j["essais"]), 1)
        self.assertEqual(hashlib.sha256(open(dest, "rb").read()).hexdigest(), h)
        self.assertGreaterEqual(json.load(open(os.path.join(d, "trafic.json")))["octets"], j["essais"][0]["reserve"])

    def test_debit_surestime_reprise_au_decalage(self):
        # un débit mesuré trop optimiste (10 Mo/s, sans marge) sur un lien à 1 Mo/s : chaque tentative est coupée, la
        # suivante reprend au décalage reçu ; l'archive arrive en trois tentatives au plus, intacte
        d = tempfile.mkdtemp()
        f, h = archive(d, 2_000_000)
        r, j, dest = self.lancer(d, f, 2_000_000, h, "--debit", "10000000", "--marge", "3", "--fixe-s", "0")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(j["ok"]); self.assertGreater(len(j["essais"]), 1)
        self.assertGreater(j["essais"][1]["decalage"], 0)
        self.assertEqual(hashlib.sha256(open(dest, "rb").read()).hexdigest(), h)

    def test_fenetre_ou_plafond_epuises_rien_de_plus(self):
        d = tempfile.mkdtemp()
        f, h = archive(d, 2_000_000)
        r, j, _ = self.lancer(d, f, 2_000_000, h, "--plafond-octets", "1000", "--copies", copies(d, [1e6]))
        self.assertEqual(r.returncode, 1); self.assertIn("plafond du trafic", j["essais"][0]["refus"])


if __name__ == "__main__":
    unittest.main()
