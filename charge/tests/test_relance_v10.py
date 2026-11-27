"""Relance de la v10 après l'incident de l'instrument du 23/11 (mesures/v10-23-11.md) : la clé OpenRouter des robots à sa
limite (HTTP 403) a fait tomber 1 601 conversations de p615 et 5 373 de p615-2, et p615-2 a été classé « rejete ».

- le classement (charge.marches_outils.palier_etat) : un palier dominé par l'instrument (plus de 1 % des clients de la
  fenêtre, une série persistante de refus, ou interrompu par la garde) est « instrument », quelles que soient ses autres
  conditions ; en dessous, la règle d'avant ;
- la garde (charge/garde_robots.py, charge/moteur.py, charge/moteur_multi.py) : 60 s de refus (401, 402, 403, 429,
  registre) sans un message de robot réussi arrêtent le palier tout de suite ;
- le registre des robots (charge/robots.py) : un refus d'OpenRouter est réglé à 0 $, une autre erreur au maximum ;
- la marge de la clé (charge/cle_openrouter.py) : lue sans réseau (fausse réponse), refus sous plafond + marge, la clé
  jamais affichée ni écrite.
"""
import asyncio
import io
import json
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

from charge import cle_openrouter as co
from charge import garde_robots as gr
from charge import marches_outils as mo

async def _sans_attente(*_a, **_k):
    return None


R403 = 'HTTP 403 : {"error":{"message":"Key limit exceeded (total limit). Manage it using https://openrouter.ai/settings/keys"}}'


# ----------------------------------------------------------------------------------------------- la règle des refus
class TestCodeRefus(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(gr.code_refus(R403), "403")
        self.assertEqual(gr.code_refus("HTTP 401 : clé refusée"), "401")
        self.assertEqual(gr.code_refus("HTTP 402 : crédit"), "402")
        self.assertEqual(gr.code_refus("HTTP 429 : trop"), "429")
        self.assertEqual(gr.code_refus("plafond des robots : 1 $ dépensés + 0 $ réservés + 0,001 $ > 1,00 $"), "registre")
        self.assertEqual(gr.code_refus("registre des robots illisible (x) : appels refusés"), "registre")

    def test_pannes_passageres_ne_sont_pas_des_refus(self):
        for d in ("HTTP 500 : erreur", "HTTP 503 : surchargé", "HTTP 404 : x", "réponse sans choix : {}",
                  "réponse du robot : pas de réponse en 120 s (garde de temps)", "ReadTimeout('')", "", None,
                  "HTTP 4030 : x", "xHTTP 403"):
            self.assertIsNone(gr.code_refus(d), d)


class TestGarde(unittest.TestCase):
    def test_serie_de_60_s_declenche(self):
        g = gr.Garde(60, 5)
        g.succes(9.0)
        for i in range(0, 61):
            g.refus(10.0 + i, "403")
            if i < 60:
                self.assertIsNone(g.verifier(10.0 + i), i)
        d = g.verifier(70.0)
        self.assertEqual((d["debut"], d["dernier"], d["refus"], d["codes"]), (10.0, 70.0, 61, {"403": 61}))
        self.assertTrue(g.bilan()["persistant"])
        self.assertIs(g.verifier(None), d)               # figée

    def test_une_reussite_remet_a_zero(self):
        g = gr.Garde(60, 5)
        for i in range(50):
            g.refus(float(i), "429")
        g.succes(50.0)
        for i in range(51, 100):
            g.refus(float(i), "429")
            self.assertIsNone(g.verifier(float(i)))
        self.assertEqual(g.bilan()["refus"], 99)

    def test_reussite_retardee_au_milieu_de_la_serie(self):
        # (Sol, passe 1) le travailleur A envoie 70 s de refus, le travailleur B est en retard : le pilote ne juge que
        # jusqu'à l'heure du plus ancien des derniers états ; la réussite de B à 35 s, reçue ensuite, annule la série
        g = gr.Garde(60, 5)
        for i in range(71):
            g.refus(float(i), "403")
        self.assertIsNone(g.verifier(None))              # B n'a encore rien dit
        self.assertIsNone(g.verifier(30.0))              # tout est reçu jusqu'à 30 s seulement : 30 s de série
        g.succes(35.0)                                   # l'état de B, heure 71 s
        self.assertIsNone(g.verifier(71.0))              # série de 36 à 70 s : 34 s
        self.assertEqual(g.etat_serie(71.0)["debut"], 36.0)
        for i in range(71, 97):
            g.refus(float(i), "403")
        self.assertEqual(g.verifier(96.0)["debut"], 36.0)  # 60 s sans réussite, tout reçu

    def test_refus_isoles_ne_font_pas_une_serie(self):
        g = gr.Garde(60, 5)
        for t in (0.0, 20.0, 40.0, 60.0, 80.0, 100.0):    # six refus espacés de 20 s (faible débit, vidage)
            g.refus(t, "403")
            self.assertIsNone(g.verifier(t))
        g2 = gr.Garde(60, 5)
        g2.refus(0.0, "403")
        g2.refus(100.0, "403")                           # deux refus isolés (modération)
        self.assertIsNone(g2.verifier(100.0))
        g3 = gr.Garde(60, 5)
        for t in (0.0, 14.0, 28.0, 42.0, 56.0, 61.0):    # trous de 14 s au plus : continus
            g3.refus(t, "registre")
        self.assertEqual(g3.verifier(61.0)["codes"], {"registre": 6})

    def test_refus_plus_vieux_que_la_derniere_reussite(self):
        g = gr.Garde(60, 5)
        g.succes(100.0)
        g.refus(50.0, "403")
        self.assertEqual(g.bilan()["refus"], 1)
        self.assertIsNone(g.etat_serie())

    def test_code_porte_par_l_erreur(self):
        from charge.robots import ErreurRobot
        self.assertEqual(gr.code_de(ErreurRobot("appel du robot au-delà de 150 s (HTTP 429 : x)", refus="429")), "429")
        self.assertEqual(gr.code_de(ErreurRobot(R403)), "403")
        self.assertIsNone(gr.code_de(ErreurRobot("HTTP 503 : x")))
        self.assertIsNone(gr.code_de(ErreurRobot("réponse du robot : pas de réponse en 120 s (garde de temps)")))

    def test_bilan_journal_comme_le_23_11(self):
        # p615-2 : refus dès t = 11 s, aucune réussite avant 1 157 s (journal de la séance campagne-v10-20261123-1716)
        L = [{"type": "incident", "origine": "robot", "detail": R403, "t": 11.0 + 0.1 * i} for i in range(700)]
        L += [{"type": "robot", "fin": 1158.0}, {"type": "incident", "origine": "outil", "detail": R403, "t": 5.0},
              {"type": "incident", "origine": "robot", "detail": "appel du robot au-delà de 150 s", "refus": "429", "t": 2.0}]
        b = gr.bilan_journal(L)
        self.assertTrue(b["persistant"])
        self.assertEqual(b["serie"]["debut"], 2.0)                    # le 429 à 2 s, 9 s avant : la même série
        self.assertEqual(b["par_code"], {"403": 700, "429": 1})
        self.assertFalse(gr.bilan_journal(L, debut=80.0)["persistant"])  # bornes du palier respectées
        self.assertFalse(gr.bilan_journal(L, fin=60.0)["persistant"])
        self.assertAlmostEqual(b["serie_max_s"], 11.0 + 69.9 - 2.0, places=3)  # (Sol, passe 6) toute la série, pas 60 s


# ----------------------------------------------------------------------------------------------- le classement
def palier(**k):
    conditions = {c: True for c in ("tour_p95", "premier_token_p99", "pannes", "regime_stable", "carte_saine", "orphelines",
                                    "generateur", "file_lot", "cache_au_dela", "robots_a_l_heure")}
    conditions.update(k.pop("conditions", {}))
    p = {"debit_par_min": 615.0, "clients": 9156, "instrument": 0, "conditions": conditions, "valide": False,
         "a_rejouer": False, "refus_robots": {"refus": 0, "persistant": False}, "interrompu": False, "tours": {"p95_s": 6.6}}
    p.update(k)
    return p


class TestClassement(unittest.TestCase):
    def etat(self, p):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "rapport.json"), "w") as f:
            json.dump({"paliers": [p]}, f)
        return mo.palier_etat_v10(d)

    def test_ancienne_regle_inchangee_hors_v10(self):
        # (Sol, passe 1) les autres campagnes (marches, clôture, r1, mise au point) gardent palier_etat tel quel
        d = tempfile.mkdtemp()
        p = palier(instrument=5373, a_rejouer=True, conditions={"tour_p95": False, "robots_a_l_heure": False})
        with open(os.path.join(d, "rapport.json"), "w") as f:
            json.dump({"paliers": [p]}, f)
        self.assertEqual(mo.palier_etat(d), "rejete")
        self.assertEqual(mo.palier_etat_v10(d), "instrument")

    def test_generateur_invalide(self):
        p = palier(invalide_generateur=True, invalide_raisons=["travailleur 1 muet : aucun état depuis 12 s"],
                   conditions={"generateur": False, "pannes": False})
        self.assertEqual(self.etat(p), "instrument")
        self.assertIn("muet", mo.instrument_dominant(p))

    def test_p615_2_du_23_11_est_instrument(self):
        # les chiffres de p615-2 (rapport.json de la séance) : classé « rejete » par l'ancienne règle
        p = palier(instrument=5373, a_rejouer=True,
                   conditions={"tour_p95": False, "premier_token_p99": False, "pannes": False, "regime_stable": False,
                               "cache_au_dela": False, "robots_a_l_heure": False},
                   refus_robots={"refus": 11340, "par_code": {"403": 11340}, "persistant": True,
                                 "serie": {"debut": 11.078, "duree_s": 60.035, "refus": 599, "codes": {"403": 599}}})
        self.assertEqual(self.etat(p), "instrument")
        self.assertIn("refusés en continu", mo.instrument_dominant(p))
        p["refus_robots"] = {"refus": 0, "persistant": False}      # même sans la série : 58,7 % des clients tombés
        self.assertEqual(self.etat(p), "instrument")
        self.assertIn("5373 clients sur 9156", mo.instrument_dominant(p))

    def test_p615_du_23_11_reste_instrument(self):
        p = palier(instrument=1601, a_rejouer=True)
        self.assertEqual(self.etat(p), "instrument")

    def test_seuil_de_1_pour_cent(self):
        echec = {"tour_p95": False, "robots_a_l_heure": False}
        self.assertEqual(self.etat(palier(instrument=92, a_rejouer=True, conditions=echec)), "instrument")   # 1,005 %
        self.assertEqual(self.etat(palier(instrument=91, a_rejouer=True, conditions=echec)), "rejete")       # 0,994 %
        self.assertEqual(self.etat(palier(instrument=91, a_rejouer=True)), "instrument")                     # règle d'avant
        self.assertEqual(self.etat(palier(instrument=0, conditions={"tour_p95": False})), "rejete")
        self.assertEqual(self.etat(palier(valide=True)), "valide")

    def test_interrompu_ou_serie_persistante_avant_valide(self):
        self.assertEqual(self.etat(palier(interrompu=True, conditions={"tour_p95": False})), "instrument")
        p = palier(valide=True, refus_robots={"refus": 3000, "persistant": True, "serie": {"refus": 3000, "duree_s": 70}})
        self.assertEqual(self.etat(p), "instrument")

    def test_rapport_ancien_sans_champs_neufs(self):
        p = palier(instrument=0, conditions={"tour_p95": False})
        del p["refus_robots"], p["interrompu"]
        self.assertEqual(self.etat(p), "rejete")
        self.assertIsNone(mo.instrument_dominant({"clients": 0, "instrument": 0}))


# ----------------------------------------------------------------------------------------------- la garde dans le moteur
class TestGardeMoteur(unittest.TestCase):
    def config(self, d, **k):
        from charge.moteur import Config
        base = dict(paliers=[60.0], chauffe_min_s=30, chauffe_max_s=30, fenetre_s=30, vidage_max_s=30, carte="simulee",
                    traces="non", sortie=d, garde_refus_s=1.0)
        base.update(k)
        return Config(**base)

    def jouer_chef(self, s, refus=True):
        async def nourrir():
            while True:
                if refus:
                    s._robot_refus(s.h.maintenant(), R403)
                await asyncio.sleep(0.05)

        async def tout():
            t = asyncio.create_task(nourrir())
            try:
                await asyncio.wait_for(s._chef(), 20)
            finally:
                t.cancel()
        asyncio.run(tout())
        s.j.fermer()
        return [json.loads(l) for l in open(os.path.join(s.cfg.sortie, "journal.jsonl"))]

    def test_refus_continus_interrompent_le_palier(self):
        from charge.moteur import Seance
        import time
        d = tempfile.mkdtemp()
        s = Seance(self.config(d))
        t0 = time.monotonic()
        L = self.jouer_chef(s)
        self.assertLess(time.monotonic() - t0, 5)                # 1 s de garde, pas 30 + 30 + 30 s
        ev = {l["evenement"]: l for l in L if l["type"] == "palier"}
        self.assertIn("invalide", ev)
        self.assertIn("robots refusés en continu", ev["invalide"]["raison"])
        self.assertEqual(ev["interrompu"]["phase"], "chauffe")
        self.assertNotIn("fenetre", ev)
        self.assertTrue(ev["fin_vidage"].get("interrompu"))
        r = json.load(open(os.path.join(d, "robots-refuses.json")))
        self.assertEqual(r["serie"]["codes"], {"403": r["serie"]["refus"]})
        self.assertTrue(any(l["type"] == "incident" and l["origine"] == "instrument" and "garde des robots" in l["detail"] for l in L))

    def test_garde_a_zero_ou_en_rejeu_ne_coupe_rien(self):
        from charge.moteur import Seance
        for k in ({"garde_refus_s": 0}, {"rejeu": "x"}):
            s = Seance(self.config(tempfile.mkdtemp(), chauffe_min_s=1, chauffe_max_s=1, fenetre_s=1, vidage_max_s=1, **k))
            s._releve_metrics = lambda nom: asyncio.sleep(0)
            for i in range(200):
                s._robot_refus(float(i) / 10, R403)
            L = self.jouer_chef(s, refus=False)
            self.assertNotIn("interrompu", [l.get("evenement") for l in L if l["type"] == "palier"], k)
            self.assertFalse(os.path.exists(os.path.join(s.cfg.sortie, "robots-refuses.json")))

    def test_option_de_la_ligne_de_commande(self):
        from charge.moteur import config_depuis, parser
        self.assertEqual(config_depuis(parser().parse_args([])).garde_refus_s, 0.0)    # (Sol, passe 6) désactivée par défaut hors v10
        self.assertEqual(config_depuis(parser().parse_args(["--garde-refus-s", "15"])).garde_refus_s, 15.0)


class TestGardeMulti(unittest.TestCase):
    def travailleur(self, envoi_ok=True):
        from charge.moteur_multi import Travailleur

        class Env:
            def __init__(self):
                self.m = []

            def envoyer(self, m):
                self.m.append(m)
                return envoi_ok

        w = object.__new__(Travailleur)
        w.k, w.finies, w._envoyees, w.durees_tours, w._vues_durees = 0, set(), set(), [], 0
        w.tours_en_cours, w.env, w._robot_ok_dernier, w._refus_nouveaux = {}, Env(), None, []
        w.suivi = type("S", (), {"en_vol": {}, "conversations_ouvertes": 0, "tours_ouverts": 0})()
        w.h = type("H", (), {"maintenant": staticmethod(lambda: 7.0)})()
        return w

    def test_le_travailleur_envoie_ses_refus_avec_l_heure(self):
        from charge.robots import ErreurRobot
        w = self.travailleur()
        w._robot_ok(5.0)
        w._robot_refus(6.0, ErreurRobot(R403))
        w._robot_refus(6.2, ErreurRobot("appel du robot au-delà de 150 s (HTTP 429 : x)", refus="429"))
        w._robot_refus(6.5, ErreurRobot("HTTP 500 : passager"))      # pas un refus : non envoyé
        w._envoyer_etat()
        e = w.env.m[-1][2]
        self.assertEqual((e["robot_ok"], e["refus"], e["heure"]), (5.0, [(6.0, "403"), (6.2, "429")], 7.0))
        w._envoyer_etat()
        self.assertEqual(w.env.m[-1][2]["refus"], [])     # envoyés une seule fois

    def test_refus_gardes_si_l_envoi_echoue(self):
        from charge.robots import ErreurRobot
        w = self.travailleur(envoi_ok=False)
        w._robot_refus(6.0, ErreurRobot(R403))
        w._envoyer_etat()
        w._envoyer_etat()
        self.assertEqual(w.env.m[-1][2]["refus"], [(6.0, "403")])   # toujours là pour l'envoi suivant

    def pilote(self):
        from charge.moteur import Config
        from charge.moteur_multi import Pilote
        p = Pilote(Config(paliers=[60.0], carte="simulee", traces="non", sortie=tempfile.mkdtemp(), garde_refus_s=1.0), n=2)

        class Proc:
            def is_alive(self):
                return True
        p.procs = [Proc(), Proc()]

        class Conn:
            def __init__(self):
                self.msgs = []

            def poll(self):
                return bool(self.msgs)

            def recv(self):
                return self.msgs.pop(0)
        p.conns = [Conn(), Conn()]
        return p

    @staticmethod
    def etat(k, heure, ok=None, refus=()):
        return ("etat", k, {"en_vol": [], "ouvertes": 0, "tours_ouverts": 0, "finies": [], "durees": [],
                            "tours_en_cours": [], "robot_ok": ok, "refus": list(refus), "heure": heure}, 0)

    def recevoir(self, p, k, m):
        p.conns[k].msgs.append(m)
        p._lire(k)

    def test_le_pilote_juge_jusqu_au_plus_ancien_etat(self):
        p = self.pilote()
        self.recevoir(p, 0, self.etat(0, 11.2, refus=[(10.0 + i / 10, "403") for i in range(12)]))
        self.assertIsNone(p.garde.verifier(p._garde_jusqua()))      # le travailleur 1 n'a encore rien dit
        self.recevoir(p, 1, self.etat(1, 10.5))
        self.assertIsNone(p.garde.verifier(p._garde_jusqua()))      # tout reçu jusqu'à 10,5 s : 0,5 s de série
        self.recevoir(p, 1, self.etat(1, 11.3))
        self.assertIsNotNone(p.garde.verifier(p._garde_jusqua()))   # 1,1 s de refus, aucune réussite, tout reçu
        p.j.fermer()

    def test_travailleur_qui_ne_parle_jamais(self):
        # (Sol, passe 2) vivant, prêt, mais aucun état depuis plus de ETAT_MUET_S : palier invalidé ET arrêté
        import time
        from charge import moteur_multi as mm
        p = self.pilote()
        p.envs = []
        p.recu_a = {0: time.monotonic(), 1: time.monotonic() - mm.ETAT_MUET_S - 1}

        async def une_ronde():
            t = asyncio.create_task(p._surveiller())
            await asyncio.sleep(0.2)
            p.etat.arret.set()
            await t
        asyncio.run(une_ronde())
        self.assertTrue(any("travailleur 1 muet" in r for r in p.invalides), p.invalides)
        self.assertFalse(any("travailleur 0" in r for r in p.invalides))
        self.assertTrue(p._garde_declenchee())
        self.assertIn("muet", p.interrompu["raison"])
        p.j.fermer()

    def test_un_etat_en_attente_sur_le_tube_n_est_pas_un_silence(self):
        # (Sol, passe 4) le pilote lit le tube avant de juger : un état arrivé mais pas encore lu sauve le travailleur
        import time
        from charge import moteur_multi as mm
        p = self.pilote()
        p.envs = []
        p.recu_a = {0: time.monotonic(), 1: time.monotonic() - mm.ETAT_MUET_S - 1}
        p.conns[1].msgs.append(self.etat(1, 50.0))

        async def une_ronde():
            t = asyncio.create_task(p._surveiller())
            await asyncio.sleep(0.2)
            p.etat.arret.set()
            await t
        asyncio.run(une_ronde())
        self.assertFalse(any("muet" in r for r in p.invalides), p.invalides)
        p.j.fermer()

    def test_une_reussite_d_un_autre_travailleur_annule(self):
        p = self.pilote()
        self.recevoir(p, 0, self.etat(0, 11.2, refus=[(10.0 + i / 10, "403") for i in range(12)]))
        self.recevoir(p, 1, self.etat(1, 11.3, ok=10.6))             # B réussissait au milieu de la série de A
        self.assertIsNone(p.garde.verifier(p._garde_jusqua()))
        p.j.fermer()


# ----------------------------------------------------------------------------------------------- le registre des robots
class TestRegistreRefus(unittest.TestCase):
    def jouer(self, code):
        from charge import budget_robots as br
        from charge.robots import ConfigRobotIA, ErreurRobot, RobotIA

        class Http:
            async def post(self, url, json=None, headers=None, timeout=None):
                class R:
                    status_code = code
                    text = R403[len(f"HTTP {code} : "):] if code == 403 else "erreur"
                return R()

        class Conv:
            client, graine, accueil = {}, 7, "Bonjour"
            tache = type("T", (), {"consigne": "Ta carte est perdue."})()

        d = tempfile.mkdtemp()
        reg = os.path.join(d, "budget.json")
        env = {"ROBOTS_BUDGET_FICHIER": reg, "ROBOTS_PLAFOND_USD": "5"}
        with mock.patch.dict(os.environ, env), mock.patch("asyncio.sleep", new=_sans_attente):
            r = RobotIA(Conv(), Http(), "cle-de-test", ConfigRobotIA(tentatives=2))
            with self.assertRaises(ErreurRobot) as e:
                asyncio.run(r.premier_message())
            return br.etat(reg), e.exception

    def test_refus_de_la_cle_regles_a_zero(self):
        for code in (401, 402, 403):
            etat, e = self.jouer(code)
            self.assertEqual(etat["depense_usd"], 0.0, code)
            self.assertEqual(etat["en_vol"], 0)
            self.assertEqual(e.refus, str(code))

    def test_429_et_autres_erreurs_restent_au_maximum(self):
        etat, e = self.jouer(429)                        # (Sol) gratuité d'un 429 de fournisseur non établie
        self.assertGreater(etat["depense_usd"], 0.0)
        self.assertEqual(e.refus, "429")                 # mais c'est un refus pour la garde
        etat, e = self.jouer(500)
        self.assertGreater(etat["depense_usd"], 0.0)
        self.assertIsNone(e.refus)


# ----------------------------------------------------------------------------------------------- la marge de la clé
CLE = "sk-or-v1-" + "a" * 64


class Rep(io.BytesIO):
    def __init__(self, corps, status=200):
        super().__init__(corps.encode() if isinstance(corps, str) else corps)
        self.status = status

    def getcode(self):
        return self.status


def ouvrir_avec(*reponses):
    vues = []

    def ouvrir(req, timeout=None):
        vues.append(req)
        r = reponses[min(len(vues) - 1, len(reponses) - 1)]
        if isinstance(r, Exception):
            raise r
        return r
    return ouvrir, vues


class TestMargeCle(unittest.TestCase):
    def test_lecture_et_verdict(self):
        ouvrir, vues = ouvrir_avec(Rep(json.dumps({"data": {"label": "sk-or-v1-aaa...aaa", "limit": 200, "usage": 153.89,
                                                             "limit_remaining": 46.11, "is_free_tier": False}})))
        info = co.lire(CLE, ouvrir=ouvrir)
        self.assertNotIn("label", info)
        self.assertEqual(vues[0].get_header("Authorization"), f"Bearer {CLE}")
        self.assertEqual(vues[0].full_url, co.URL_CLE)
        v = co.verdict(info, 33)
        self.assertEqual((v["ok"], v["marge_usd"], v["exige_usd"]), (True, 6.6, 39.6))
        v = co.verdict({"limit": 200, "usage": 175.0, "limit_remaining": 25.0}, 33)
        self.assertFalse(v["ok"])
        self.assertEqual(v["limite_a_demander_usd"], 215)        # 175 + 39,60, arrondi aux 5 $ du dessus
        self.assertIn("215 $", v["raison"])

    def test_sans_limite_propre_et_reste_calcule(self):
        self.assertTrue(co.verdict({"limit": None, "usage": 900.0, "limit_remaining": None}, 33)["ok"])
        ouvrir, _ = ouvrir_avec(Rep(json.dumps({"data": {"limit": 50, "usage": 20}})))
        self.assertEqual(co.lire(CLE, ouvrir=ouvrir)["limit_remaining"], 30)
        self.assertEqual(co.marge(10), 5.0)
        self.assertEqual(co.marge(100), 20.0)

    def test_illisible_sans_jamais_la_cle(self):
        cas = [urllib.error.URLError(f"connexion refusée {CLE}"), Rep("pas du json"), Rep(json.dumps({"data": {}})),
               Rep(json.dumps({"data": {"limit": "beaucoup", "usage": 1}})), Rep("{}", status=500),
               urllib.error.HTTPError(co.URL_CLE, 401, "Unauthorized", {}, None)]
        for r in cas:
            ouvrir, vues = ouvrir_avec(r)
            with self.assertRaises(co.MargeIllisible) as e:
                co.lire(CLE, ouvrir=ouvrir, essais=2, pause_s=0)
            self.assertNotIn(CLE, str(e.exception))
        ouvrir, vues = ouvrir_avec(urllib.error.HTTPError(co.URL_CLE, 401, "Unauthorized", {}, None))
        with self.assertRaises(co.MargeIllisible):
            co.lire(CLE, ouvrir=ouvrir, essais=3, pause_s=0)
        self.assertEqual(len(vues), 1)                            # clé refusée : pas de nouvel essai
        with self.assertRaises(co.MargeIllisible):
            co.lire(None, ouvrir=ouvrir)                          # sans clé : rien n'est envoyé

    def test_ligne_de_commande_ne_montre_jamais_la_cle(self):
        d = tempfile.mkdtemp()
        sortie = os.path.join(d, "marge.json")
        rep = Rep(json.dumps({"data": {"label": CLE[:12], "limit": 200, "usage": 190.0, "limit_remaining": 10.0}}))
        ouvrir, _ = ouvrir_avec(rep)
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": CLE}), mock.patch("urllib.request.urlopen", ouvrir), \
                mock.patch("sys.stdout", out):
            code = co.main(["verifier", "--besoin", "33", "--sortie", sortie])
        self.assertEqual(code, 3)
        texte = open(sortie).read() + out.getvalue()
        self.assertNotIn(CLE, texte)
        self.assertNotIn(CLE[:12], texte)
        self.assertEqual(json.loads(open(sortie).read())["limite_a_demander_usd"], 230)
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": CLE}), \
                mock.patch("urllib.request.urlopen", ouvrir_avec(urllib.error.URLError("hors ligne"))[0]), \
                mock.patch("time.sleep"), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(co.main(["verifier", "--besoin", "33", "--sortie", sortie]), 4)

    def test_fichier_de_repetition(self):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "cle.json")
        json.dump({"data": {"limit": 100, "usage": 0, "limit_remaining": 100}}, open(f, "w"))
        with mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(co.main(["verifier", "--besoin", "5", "--url", "file://" + f]), 0)


# ----------------------------------------------------------------------------------------------- le Mac après la location
class TestMacDetruitApresRefus(unittest.TestCase):
    """(Sol, passe 2) toute sortie de pod/campagne-v10-mac.sh avant le lancement, après la location, détruit la machine
    louée (vérifié) ; jamais avec --verifier. Faux loueur local (LOUEUR_CMD), aucun réseau."""

    def jouer(self, *args):
        import subprocess
        d = tempfile.mkdtemp()
        loc = os.path.join(d, "loc.json")
        with open(loc, "w") as f:
            json.dump({"id": 4242, "hote": "root@192.0.2.9", "port_ssh": 22}, f)
        faux = os.path.join(d, "loueur.sh")
        with open(faux, "w") as f:
            f.write(f'#!/bin/bash\necho "$@" >> {d}/appels\n[ "$1" = etat ] && echo \'{{"etat": "absente"}}\'\nexit 0\n')
        racine = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        env = {**os.environ, "DEST_RACINE": os.path.join(d, "mac"), "LOUEUR_CMD": f"bash {faux}", "DESTRUCTION_ATTENTE_S": "5"}
        env.pop("ROBOTS_PLAFOND_V10_USD", None)
        r = subprocess.run(["bash", os.path.join(racine, "pod", "campagne-v10-mac.sh"), *[a.replace("LOC", loc) for a in args]],
                           env=env, capture_output=True, text=True, timeout=120)
        p = os.path.join(d, "appels")
        appels = open(p).read() if os.path.exists(p) else ""
        return r, appels

    def test_option_mal_formee_apres_location(self):
        r, appels = self.jouer("--loc-a", "LOC", "--nom")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("detruire vast 4242", appels)
        self.assertIn("détruite (vérifié)", r.stdout)

    def test_refus_apres_location(self):
        r, appels = self.jouer("--loc-a", "LOC", "--nom", "essai-refus")
        self.assertEqual(r.returncode, 3)                  # plafond des robots absent : refus avant tout
        self.assertIn("detruire vast 4242", appels)

    def test_option_inconnue_avant_la_location(self):
        # (Sol, passe 3) l'analyse échoue AVANT d'avoir lu --loc-a : le relevé préalable la connaît quand même
        r, appels = self.jouer("--option-inconnue", "--loc-a", "LOC")
        self.assertEqual(r.returncode, 2)
        self.assertIn("detruire vast 4242", appels)

    def test_jamais_a_sec_meme_mal_formee(self):
        r, appels = self.jouer("--loc-a", "LOC", "--a-sec", "un-seul-dossier")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(appels, "")

    def test_jamais_avec_verifier(self):
        r, appels = self.jouer("--verifier", "--loc-a", "LOC", "--nom", "essai-verifier")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(appels, "")


if __name__ == "__main__":
    unittest.main()
