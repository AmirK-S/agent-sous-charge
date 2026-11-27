"""Le robot « hors scénario » (banc/plan-optimisation.md § 7) : désactivé par défaut, tirage rejouable, part visée."""
import asyncio
import unittest

from charge.robots import COMPORTEMENTS, ConfigRobotIA, PROMPT_ROBOT, RobotIA, tirage_hors_scenario


class FauxHttp:
    """Rend toujours le même message ; garde les corps envoyés."""
    def __init__(self):
        self.corps = []

    async def post(self, url, json=None, headers=None, timeout=None):
        self.corps.append(json)

        class R:
            status_code = 200

            @staticmethod
            def json():
                return {"choices": [{"message": {"content": "Bonjour, j'ai un souci."}}], "usage": {}}
        return R()


class Conv:
    def __init__(self, graine):
        self.client, self.graine, self.accueil = {}, graine, "Bonjour, que puis-je faire ?"
        self.tache = type("T", (), {"consigne": "Ta carte est perdue."})()


class TestHorsScenario(unittest.TestCase):
    def test_defaut_inchange(self):
        c = ConfigRobotIA()
        self.assertEqual(c.profil, "scenario")
        self.assertEqual(set(c.empreinte()), {"modele", "fournisseur", "temperature", "max_tokens", "empreinte_prompt"})
        http = FauxHttp()
        r = RobotIA(Conv(7), http, "cle", c)
        for _ in range(30):
            m = asyncio.run(r.repondre("Pouvez-vous préciser ?"))
            self.assertNotIn("hors_scenario", m.meta)
        self.assertTrue(all("Consigne de jeu" not in str(b["messages"]) for b in http.corps))
        self.assertEqual(http.corps[0]["messages"][0]["content"].split("\n")[0], PROMPT_ROBOT.split("\n")[0])

    def test_part_et_rejeu(self):
        tirages = [tirage_hors_scenario(g, t, 0.2) for g in range(500) for t in range(8)]
        part = sum(x is not None for x in tirages) / len(tirages)
        self.assertAlmostEqual(part, 0.2, delta=0.005)  # stratifié : la part visée, presque exactement
        for g in range(200):  # au plus un tour d'écart par conversation
            n = sum(tirage_hors_scenario(g, t, 0.2) is not None for t in range(10))
            self.assertEqual(n, 2)
        self.assertEqual(set(x for x in tirages if x), set(COMPORTEMENTS))
        self.assertEqual(tirages, [tirage_hors_scenario(g, t, 0.2) for g in range(500) for t in range(8)])

    def test_consigne_hors_historique(self):
        c = ConfigRobotIA(profil="hors_scenario", part_hors_scenario=1.0)
        self.assertIn("profil", c.empreinte())
        http = FauxHttp()
        r = RobotIA(Conv(3), http, "cle", c)
        m = asyncio.run(r.premier_message())
        self.assertIn(m.meta["hors_scenario"], COMPORTEMENTS)
        self.assertIn("Consigne de jeu", http.corps[0]["messages"][-1]["content"])
        self.assertTrue(all("Consigne de jeu" not in x["content"] for x in r.historique))  # jamais gardée

    def test_profil_inconnu(self):
        with self.assertRaises(ValueError):
            ConfigRobotIA(profil="autre")


if __name__ == "__main__":
    unittest.main()
