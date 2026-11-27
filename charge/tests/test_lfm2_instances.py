"""L'essai de LFM2-8B-A1B à 3 puis 4 instances sous MPS (21/11/2026 ; page : pod/page-depense-lfm2-instances.md ; grille :
pod/atelier/grilles/lfm2-instances.yaml ; enchaînement : pod/atelier/lfm2-instances.sh) : 4 instances permises pour un
candidat seulement, la place MESURÉE de LFM2 (charge.x30.PLACE_MESUREE) et ce qu'elle refuse, les graphes jusqu'à 512,
la recherche « decisif » (une question au départ), la condition « si_echoue », la grille (ordre, place, coût en tête), le
script (fermeture dès la réponse) et la page (tableau au tarif, plafond, dépôt). Aucun modèle, aucun réseau.

  PYTHONPATH=. ~/.cache/agent-sous-charge/venv-tau/bin/python -W ignore -m unittest charge.tests.test_lfm2_instances
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from charge import x30
from charge.tests.test_porte0 import balayer_isole, essai_ligne

DEPOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GRILLE = os.path.join(DEPOT, "pod", "atelier", "grilles", "lfm2-instances.yaml")
PAGE = os.path.join(DEPOT, "pod", "page-depense-lfm2-instances.md")
SCRIPT = os.path.join(DEPOT, "pod", "atelier", "lfm2-instances.sh")
sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))
X3, X4 = "l2-lfm2-x3-mps-g512", "l2-lfm2-x4-mps-g512"


def isole(tc, tmp):
    """balayer.py isolé pour ce test, RECHARGÉ à la fin : les remplacements du test (essai, lancer, servir_pour…) ne fuient
    jamais vers les autres modules de tests qui partagent le module (vu dans la suite complète : test_atelier_v10)."""
    import importlib
    b = balayer_isole(tmp)
    tc.addCleanup(importlib.reload, b)
    return b


def lfm2(**kw):
    c = {"NOM": "l", "MODELE": "lfm2-8b-a1b", "N_INSTANCES": 2, "MPS": 1, "POIDS": "bf16", "MTP_K": 0, "RETENTION": 0,
         "HOTE_GIO_TOTAL": 0, "ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0"}
    c.update(kw)
    return x30.valider(c)


def tarif(t, prefixe, prix_h):
    """(nombre de lignes, minutes attendues, au pire, coût attendu, au pire) des lignes « … N min X $ » ; chaque coût vérifié
    au tarif."""
    att = pire = 0.0
    ma_t = mp_t = n = 0
    for l in t.splitlines():
        if not re.match(prefixe + r".*\d+ min\s+(\[[0-9,]+\] )?[0-9,]+ \$$", l):
            continue
        n += 1
        mp, ma, cp, ca = re.search(r"(?:\[(\d+)\] )?(\d+) min\s+(?:\[([0-9,]+)\] )?([0-9,]+) \$$", l).groups()
        ma, ca = int(ma), float(ca.replace(",", "."))
        mp, cp = int(mp or ma), float((cp or str(ca)).replace(",", "."))
        assert abs(ca - ma * prix_h / 60) <= 0.01 and abs(cp - mp * prix_h / 60) <= 0.01, l
        att += ca; pire += cp; ma_t += ma; mp_t += mp
    return n, ma_t, mp_t, round(att, 2), round(pire, 2)


class TestConfig(unittest.TestCase):
    def test_quatre_instances_pour_un_candidat_seulement(self):
        self.assertEqual(lfm2(N_INSTANCES=4)["U_INSTANCE"], 0.235)
        with self.assertRaises(x30.ErreurConfig):
            x30.valider({"NOM": "g", "N_INSTANCES": 4})                     # le 26B : 1 à 3
        with self.assertRaises(x30.ErreurConfig):
            lfm2(N_INSTANCES=5)

    def test_capture_des_graphes(self):
        # vLLM 0.32 (config/vllm.py l. 2354-2365) : min(MNS × (1 + MTP_K) × 2, 512), bornée par MBT ; GRAPHES_MAX la remplace
        self.assertEqual(x30.capture_graphes(lfm2()), 128)                  # la porte 0 du 21/11 : « largest=128 »
        self.assertEqual(x30.capture_graphes(x30.valider({"NOM": "g"})), 512)   # le 26B, MTP 3 : « largest=512 »
        self.assertEqual(x30.capture_graphes(lfm2(MNS=96)), 192)
        self.assertEqual(x30.capture_graphes(lfm2(MNS=96, GRAPHES_MAX=512)), 512)
        with self.assertRaises(x30.ErreurConfig):
            lfm2(GRAPHES_MAX=256)                                            # 512 au moins, MBT au plus

    def test_arguments(self):
        a = x30.args_instance(lfm2(N_INSTANCES=4, MNS=72, GRAPHES_MAX=512))
        s = " ".join(a)
        for x in ("--max-cudagraph-capture-size 512", "--max-num-seqs 72", "--gpu-memory-utilization 0.235",
                  "--prefix-cache-retention-interval 0", "--max-num-batched-tokens 4096"):
            self.assertIn(x, s)
        for x in ("--speculative-config", "--kv-offloading-size", "--limit-mm-per-prompt", "--quantization", "--compilation-config"):
            self.assertNotIn(x, s)


class TestPlace(unittest.TestCase):
    def p(self, **kw):
        return x30.place_memoire(lfm2(**kw))

    def test_mesures_du_21_11(self):
        m = x30.PLACE_MESUREE["lfm2-8b-a1b"]
        self.assertEqual((m["activation_gio"], m["graphes_gio"], m["graphes_capture"], m["cache_gio"], m["cache_jetons"]),
                         (0.23, 0.12, 128, 20.93, 1823346))
        self.assertEqual(m["pic_cache_jetons"], round(0.031 * 1823346))       # 3,1 % au plus des quatre vllm.log

    def test_trois_et_quatre_instances(self):
        x3 = self.p(N_INSTANCES=3, MNS=96, GRAPHES_MAX=512)
        self.assertTrue(x3["tient"], x3["raisons"])
        self.assertEqual((x3["part_gio"], x3["activation_gio"], x3["graphes_gio"], x3["cache_gio"]), (24.8, 0.35, 0.72, 7.39))
        self.assertGreater(x3["cache_jetons"], 4 * x3["cache_jetons_exiges"])
        x4 = self.p(N_INSTANCES=4, MNS=72, GRAPHES_MAX=512)
        self.assertTrue(x4["tient"], x4["raisons"])
        self.assertEqual((x4["part_gio"], x4["cache_gio"], x4["capture_graphes"]), (18.62, 1.21, 512))
        self.assertGreater(x4["cache_jetons"], x4["cache_jetons_exiges"])
        self.assertLess(x4["cache_jetons"], 1.2 * x4["cache_jetons_exiges"])  # juste : MNS 80 ne tient plus
        self.assertLessEqual(4 * x4["u_instance"], x30.UTIL_TOTALE_MAX + 1e-9)

    def test_ce_qui_ne_tient_pas(self):
        for kw in ({"N_INSTANCES": 4, "MNS": 80, "GRAPHES_MAX": 512}, {"N_INSTANCES": 4, "MNS": 96, "GRAPHES_MAX": 512},
                   {"N_INSTANCES": 4, "MNS": 72, "GRAPHES_MAX": 1024}):
            p = self.p(**kw)
            self.assertFalse(p["tient"], kw)
            self.assertIn("exigés", p["raisons"][0])

    def test_la_porte_0_et_granite_inchanges(self):
        l2 = self.p()                                                         # la configuration jouée le 21/11
        self.assertTrue(l2["tient"])
        self.assertGreater(l2["cache_gio"], 15)
        g = x30.place_memoire(x30.valider({"NOM": "g", "MODELE": "granite-4.0-h-tiny", "N_INSTANCES": 2, "MPS": 1, "POIDS": "bf16",
                                            "MTP_K": 0, "RETENTION": 0, "HOTE_GIO_TOTAL": 0}))
        self.assertEqual((g["activation_gio"], g["graphes_gio"]), (x30.ACTIVATION_CANDIDAT_GIO, x30.GRAPHES_CANDIDAT_GIO))
        self.assertNotIn("cache_jetons", g)
        self.assertIsNone(x30.mesure_place(lfm2(POIDS="fp8")))               # FP8 en ligne : pas mesuré, les hypothèses

    def test_max_model_len_toujours_exige(self):
        p = self.p(N_INSTANCES=4, MNS=8, GRAPHES_MAX=512)
        self.assertEqual(p["cache_jetons_exiges"], x30.MAX_MODEL_LEN_CANDIDAT)
        self.assertIn("--max-model-len 32768", open(os.path.join(DEPOT, "pod", "atelier", "servir_candidat.sh")).read())


class TestRecherche(unittest.TestCase):
    def test_suivant_decisif(self):
        s = x30.suivant_decisif
        self.assertEqual(s([], 963), 963)
        self.assertIsNone(s([(963, x30.TENU)], 963))
        self.assertIsNone(s([(963, x30.SATURE)], 963))
        self.assertIsNone(s([(963, x30.PLANTAGE)], 963))
        self.assertEqual(s([(963, x30.CHAUFFE)], 963), 963)                   # ambigu : rejoué une fois
        self.assertEqual(s([(963, x30.BRIDE)], 963), 963)
        self.assertIsNone(s([(963, x30.CHAUFFE), (963, x30.INTERROMPUE)], 963))
        self.assertIsNone(s([(963, x30.CHAUFFE), (963, x30.TENU)], 963))

    def test_si_echoue_decide(self):
        d = x30.si_echoue_decide
        self.assertEqual(d([], X3), (True, ""))                               # aucun essai (refusée) : la question reste ouverte
        self.assertEqual(d([essai_ligne(X3, 963, "sature", "lfm2-8b-a1b")], X3), (True, ""))
        ok, r = d([essai_ligne(X3, 963, "tenu", "lfm2-8b-a1b")], X3)
        self.assertFalse(ok)
        self.assertIn("la réponse est donnée", r)


class TestGrille(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.b = isole(self, self.tmp)
        self.g = self.b.charger_grille(GRILLE)

    def test_grille(self):
        g = self.g
        c = {x["NOM"]: x for x in g["configs"]}
        self.assertEqual(list(c), ["l2-26b-reference", X3, X4])
        self.assertTrue(g["attendre_prerequis"])
        self.assertEqual((g["temoin"]["config"], g["temoin"]["debit"], g["temoin"]["cloture"]), ("l2-26b-reference", 535, "aucune"))
        self.assertTrue(c["l2-26b-reference"]["temoin_seul"])
        self.assertEqual({k: c["l2-26b-reference"][k] for k in ("N_INSTANCES", "MPS", "POIDS", "MTP_K", "MNS", "MBT", "ENV_EN_PLUS")},
                         {"N_INSTANCES": 2, "MPS": 1, "POIDS": "fp8", "MTP_K": 3, "MNS": 64, "MBT": 4096, "ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0"})
        seuil = int(-(-x30.PORTE0_CRITERE * x30.PORTE0_REFERENCE_PAR_MIN // 1))
        for n, nb, mns in ((X3, 3, 96), (X4, 4, 72)):
            x = c[n]
            self.assertEqual((x["MODELE"], x["POIDS"], x["MTP_K"], x["RETENTION"], x["HOTE_GIO_TOTAL"], x["MPS"]),
                             ("lfm2-8b-a1b", "bf16", 0, 0, 0, 1))
            self.assertEqual((x["N_INSTANCES"], x["MNS"], x["GRAPHES_MAX"], x["MBT"]), (nb, mns, 512, 4096))
            self.assertEqual(x["ENV_EN_PLUS"], "VLLM_USE_V2_MODEL_RUNNER=0")
            self.assertEqual((x["depart"], x["decisif"]), (seuil, True))         # 963, une question
            self.assertTrue(x30.place_memoire({k: v for k, v in x.items() if k in x30.CLES})["tient"], n)
        self.assertEqual(c[X3]["N_INSTANCES"] * c[X3]["MNS"], c[X4]["N_INSTANCES"] * c[X4]["MNS"])   # 288 places des deux côtés
        self.assertNotIn("si_echoue", c[X3])
        self.assertEqual(c[X4]["si_echoue"], X3)

    def test_cout_en_tete(self):
        t = open(GRILLE, encoding="utf-8").read()
        n, ma, mp, att, pire = tarif(t, r"^#", 1.60)
        self.assertEqual((n, ma, mp), (10, 91, 262))                           # les deux rejeux allongés comptés au pire
        self.assertAlmostEqual(att, 2.42, delta=0.02)
        self.assertAlmostEqual(att - 0.48, 1.94, delta=0.02)                   # x3 passe : x4 sautée
        self.assertAlmostEqual(pire, 6.99, delta=0.02)
        for x in ("≈ 1 h 31 ≈ 2,4 $", "≈ 1 h 13 ≈ 1,9 $ si x3 passe", "au pire ≈ 4 h 22 ≈ 7,0 $", "lfm2-instances.sh"):
            self.assertIn(x, t)

    def test_grille_refuse_les_conditions_mal_posees(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        base = {"MODELE": "lfm2-8b-a1b", "N_INSTANCES": 2, "MPS": 1, "POIDS": "bf16", "MTP_K": 0, "RETENTION": 0, "HOTE_GIO_TOTAL": 0,
                "ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0", "depart": 963}
        for configs in ([{**base, "NOM": "b", "si_echoue": "a"}, {**base, "NOM": "a"}],          # visée plus bas
                        [{"NOM": "a"}, {**base, "NOM": "b", "si_echoue": "a"}],                 # visée : le 26B
                        [{**base, "NOM": "a", "decisif": "oui"}],
                        [{**{k: v for k, v in base.items() if k != "depart"}, "NOM": "a", "decisif": True}]):
            f = os.path.join(d, "g.json")
            json.dump({"nom": "g", "configs": configs}, open(f, "w"))
            with self.assertRaises(x30.ErreurConfig, msg=configs):
                self.b.charger_grille(f)

    def tourner(self, etats_x3, etats_x4=()):
        """_tourner sur la vraie grille, service et essais simulés : rend la liste des essais joués (configuration, débit)."""
        b = self.b
        shutil.copy(GRILLE, os.path.join(b.GRILLES, "001-lfm2-instances.yaml"))
        suite = {X3: list(etats_x3), X4: list(etats_x4)}
        joues = []

        def essai(gnom, cfg, debit, mode, base, **k):
            e = suite[cfg["NOM"]].pop(0)
            joues.append((cfg["NOM"], debit))
            l = {**essai_ligne(cfg["NOM"], debit, e, "lfm2-8b-a1b"), "identite": "i-" + cfg["NOM"], "t": len(joues),
                 "id": f"{cfg['NOM']}-{len(joues)}"}
            b.ecrire(l)
            return l
        b.essai = essai
        b.servir_pour = lambda cfg: "i-" + cfg["NOM"]
        b.reste_utile_s = lambda: 10 ** 6
        b.dire = lambda *a: None
        ancien = x30.prerequis
        x30.prerequis = lambda cfg, et: ("pret", "")
        self.addCleanup(setattr, x30, "prerequis", ancien)
        self.assertEqual(b._tourner(False, False), "fini")
        return joues, {n: b.etat_config(n) for n in ("l2-26b-reference", X3, X4)}

    def test_x3_passe_x4_sautee(self):
        joues, etats = self.tourner([x30.TENU])
        self.assertEqual(joues, [(X3, 963)])
        self.assertEqual(etats, {"l2-26b-reference": "saute", X3: "fini", X4: "saute"})

    def test_x3_sature_x4_jouee_une_fois(self):
        joues, etats = self.tourner([x30.SATURE], [x30.SATURE])
        self.assertEqual(joues, [(X3, 963), (X4, 963)])                      # ni 837, ni 1 107 : arrêt dès la réponse
        self.assertEqual(etats[X4], "fini")

    def test_decisif_jamais_promu_en_base(self):
        self.tourner([x30.TENU])
        self.assertFalse([l for l in self.b.resultats() if l.get("type") == "base"])

    def admission(self, reste_s, etats_x3, etats_x4=()):
        """_tourner avec un temps utile fixe (secondes, avant la réserve de fermeture) : les essais joués."""
        b = self.b
        shutil.copy(GRILLE, os.path.join(b.GRILLES, "001-lfm2-instances.yaml"))
        suite = {X3: list(etats_x3), X4: list(etats_x4)}
        joues = []

        def essai(gnom, cfg, debit, mode, base, **k):
            joues.append((cfg["NOM"], debit, k.get("long", False)))
            b.ecrire({**essai_ligne(cfg["NOM"], debit, suite[cfg["NOM"]].pop(0), "lfm2-8b-a1b"), "identite": "i-" + cfg["NOM"],
                      "id": f"{cfg['NOM']}-{len(joues)}"})
        b.essai = essai
        b.servir_pour = lambda cfg: "i-" + cfg["NOM"]
        b.reste_utile_s = lambda: reste_s
        b.dire = lambda *a: None
        ancien = x30.prerequis
        x30.prerequis = lambda cfg, et: ("pret", "")
        self.addCleanup(setattr, x30, "prerequis", ancien)
        return b._tourner(False, False), joues

    def test_admission_jusqu_a_la_fermeture_reelle(self):
        # la somme des bornes de charge/bornes_essai.py : 35,72 min ; allongé 41,97 min
        b = self.b
        for k in ("X30_MOTEUR_CHAUFFE_MAX_S", "X30_MOTEUR_FENETRE_S", "X30_MOTEUR_VIDAGE_S"):
            self.assertNotIn(k, os.environ)
        self.assertEqual(b.duree_essai_min({"NOM": "z", "essai_min": 19}, "moteur"), 35.72)
        self.assertEqual(b.duree_essai_min({"NOM": "z", "essai_min": 19}, "moteur", True), 41.97)
        self.assertEqual(b.duree_essai_min({"NOM": "z", "essai_min": 50}, "moteur"), 50)
        self.assertEqual(b.duree_essai_min({}, "moteur"), b.EST_ESSAI_MIN["moteur"])
        # service 10 + essai 35,72, plus les 5 min de fermeture : 50,72 min ; 50 refusées, 51 admises
        r, j = self.admission(50 * 60, [x30.TENU])
        self.assertEqual((r, j), ("temps", []))
        self.assertIn("faute de temps", open(os.path.join(b.AT, "balayage", X3, "raison")).read())
        r, j = self.admission(51 * 60, [x30.TENU])
        self.assertEqual(j, [(X3, 963, False)])

    def test_redemarrage_reserve_et_reverifie(self):
        # (seconde relecture de Sol, bloquant 2) après un essai ambigu au départ non propre, le service arrêté doit être
        # redémarré pour le rejeu : service + rejeu réservés avant ; le temps revérifié après le démarrage
        b = self.b
        cfg = {k: v for k, v in b.charger_grille(GRILLE)["configs"][1].items()}
        b.ecrire({**essai_ligne(X3, 963, x30.INTERROMPUE, "lfm2-8b-a1b"), "identite": "i", "id": "x-1", "depart_propre": False})
        horloge = {"reste": (10 + 41.97 + 5) * 60 - 1}
        b.reste_utile_s = lambda: horloge["reste"]
        b.dire = lambda *a: None
        servis, joues = [], []
        b.essai = lambda *a, **k: joues.append(a[2])
        b.arreter_service = lambda: None

        def servir(c):
            servis.append(1); horloge["reste"] -= 10 * 60
            return "i"
        b.servir_pour = servir
        b.ARRETE_APRES[X3] = "i"
        self.assertEqual(b.jouer_config("g", {}, cfg), "temps")               # 1 s de moins que service + rejeu : rien
        self.assertEqual((servis, joues), ([], []))
        horloge["reste"] = (10 + 41.97 + 5) * 60 + 30
        b.ARRETE_APRES[X3] = "i"
        def servir_lent(c):
            servis.append(1); horloge["reste"] -= 11 * 60
            return "i"
        b.servir_pour = servir_lent
        self.assertEqual(b.jouer_config("g", {}, cfg), "temps")               # le démarrage a pris 11 min : rejeu refusé après
        self.assertEqual((len(servis), joues), (1, []))
        self.assertIn("redémarrage", open(os.path.join(b.AT, "balayage", X3, "raison")).read())

    def test_bilan_du_temoin_refuse(self):
        from charge import porte0_close
        b = self.b
        b.ecrire({"type": "temoin", "moment": "ouverture", "config": "l2-26b-reference", "debit": 535, "erreur": "place", "t": 1})
        self.assertIn("service refusé (ouverture : place)", porte0_close.bilan(GRILLE, b.AT)[0])

    def test_fermeture_passee_au_banc(self):
        # l'heure de fermeture réelle passée au banc pour les configurations à essai_min ; le banc l'applique avant le générateur
        t = open(os.path.join(DEPOT, "pod", "atelier", "balayer.py")).read()
        self.assertIn('cmd += ["--fin-au-plus-tard", str(int(time.time() + reste_avant_fermeture_s() - LIGNE_S))]', t)
        m = open(os.path.join(DEPOT, "pod", "atelier", "banc_moteur.py")).read()
        i, j = m.index('r_ = manque_de_temps("avant_releves"'), m.index('gen = [py, "-m", "charge.moteur_multi"')
        self.assertLess(m.index("x30.vider_cache(service"), i)
        self.assertLess(i, j)

    def test_tourner_sans_temoin_de_cloture_sur_temps(self):
        b = self.b
        shutil.copy(GRILLE, os.path.join(b.GRILLES, "001-lfm2-instances.yaml"))
        appels = []
        b.jouer_temoin = lambda moment: appels.append(moment)
        b.temoins_joues = lambda moment: [{"t": 1}] if moment == "ouverture" else []
        b.aa_ouverture = lambda: None
        for r in ("temps", "fini"):
            b._tourner = lambda attendre, nsys, r=r: r
            import verrou
            ancien = (verrou.prendre, verrou.liberer)
            verrou.prendre, verrou.liberer = (lambda at, qui: "j"), (lambda at, j: None)
            try:
                self.assertEqual(b.tourner(False, False, cloture=True), 0)
            finally:
                verrou.prendre, verrou.liberer = ancien
        self.assertEqual(appels, [])

    def test_pas_de_temoin_de_cloture(self):
        b = self.b
        shutil.copy(GRILLE, os.path.join(b.GRILLES, "001-lfm2-instances.yaml"))
        self.assertTrue(b.cloture_aucune())
        self.assertFalse(b.cloture_si_temps())
        b.ecrire({"type": "temoin", "moment": "ouverture", "config": "l2-26b-reference", "debit": 535, "t": 1})
        self.assertEqual(b.reserve_cloture_s(), 0)
        t = open(os.path.join(DEPOT, "pod", "atelier", "balayer.py")).read()
        self.assertIn('if (r == "temps" or (r == "fini" and cloture)) and not cloture_aucune():', t)

    def test_essai_min_borne(self):
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        f = os.path.join(d, "g.json")
        json.dump({"nom": "g", "configs": [{"NOM": "a", "essai_min": 1}]}, open(f, "w"))
        with self.assertRaises(x30.ErreurConfig):
            self.b.charger_grille(f)

    def test_bilan_par_configuration(self):
        from charge import porte0_close
        self.tourner([x30.TENU])
        lignes = porte0_close.bilan(GRILLE, self.b.AT)
        self.assertEqual(len(lignes), 3)
        self.assertTrue(lignes[0].startswith("l2-26b-reference : témoin"))
        self.assertIn("état saute", lignes[0])
        self.assertIn("passe", lignes[1])
        self.assertTrue(lignes[2].startswith(X4 + " : non joué ; état saute"), lignes[2])
        self.assertIn("état fini", lignes[1])
        self.assertIn("la réponse est donnée", lignes[2])

    def test_ambigu_rejoue_une_fois(self):
        joues, _ = self.tourner([x30.CHAUFFE, x30.TENU])
        self.assertEqual(joues, [(X3, 963), (X3, 963)])


class TestTemoin(unittest.TestCase):
    def test_temoin_jamais_tenu_aucun_echec(self):
        # (relecture de Sol, bloquant 1) un témoin interrompu ne valide pas la machine
        t = essai_ligne("l2-26b-reference", 535, x30.INTERROMPUE, "gemma26", "ouverture", "fp8")
        r = x30.verdict_porte0([t, essai_ligne(X3, 963, "sature", "lfm2-8b-a1b")])
        self.assertEqual((r["candidats"][0]["verdict"], r["porte"]), ("indecis_temoin", "indécise"))
        self.assertIn("jamais TENU", r["temoin_26b"]["note"])
        tenu = essai_ligne("l2-26b-reference", 535, x30.TENU, "gemma26", "ouverture", "fp8")
        r = x30.verdict_porte0([t, tenu, essai_ligne(X3, 963, "sature", "lfm2-8b-a1b")])
        self.assertEqual(r["candidats"][0]["verdict"], "echoue")
        r = x30.verdict_porte0([t, essai_ligne(X3, 963, "tenu", "lfm2-8b-a1b")])
        self.assertEqual(r["candidats"][0]["verdict"], "passe")


class TestHorlogeDuBanc(unittest.TestCase):
    """(quatrième relecture de Sol) le scénario rejoué avec une horloge simulée : 19 min 30 disponibles à l'admission,
    vidage du cache 60 s, relevés et uvloop 70 s, puis le démarrage des travailleurs ; chaque étape revérifie l'heure."""

    def setUp(self):
        import banc_moteur
        self.bm = banc_moteur
        tmp = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, tmp, True)
        self.b = isole(self, tmp)
        self.phases = 300 + 150 + 600                                          # chauffe au plus, fenêtre, vidage par défaut

    def test_admission_est_la_somme_des_bornes(self):
        # (sixième relecture de Sol) l'admission = la somme de TOUTES les bornes du chemin + 2 min, une seule source
        from charge import bornes_essai as BE
        somme = (BE.PREPARATIFS_MAX_S + BE.RELEVES_MAX_S + BE.UVLOOP_MAX_S + BE.TRAVAILLEURS_MAX_S + self.phases
                 + BE.GEN_ATTENTE_FINALE_S + 4 * (BE.GEN_JOIN_PAR_TRAVAILLEUR_S + BE.GEN_FERMER_PAR_ENVOYEUR_S) + BE.GEN_DIVERS_S
                 + BE.ARRET_GENERATEUR_S + BE.PROFIL_JOIN_S + BE.THERMIQUE_ARRET_S + BE.RELEVES_FIN_S + 2 * BE.TRAITEMENT_MAX_S
                 + BE.DIAGNOSTICS_MAX_S + BE.RESUME_S)
        self.assertEqual(BE.MARGE_S, 120)
        self.assertEqual(BE.admission_s(self.phases), somme + BE.MARGE_S)
        self.assertGreaterEqual(self.b.duree_essai_min({"NOM": X3, "essai_min": 19}, "moteur") * 60, somme + BE.MARGE_S - 1)
        # les attentes du générateur viennent de la même source (et gardent leurs valeurs d'avant : le 26B inchangé)
        mm = open(os.path.join(DEPOT, "charge", "moteur_multi.py")).read()
        for x in ("time.monotonic() + BE.GEN_ATTENTE_FINALE_S", "p.join(timeout=BE.GEN_JOIN_PAR_TRAVAILLEUR_S)",
                  "e.fermer(BE.GEN_FERMER_PAR_ENVOYEUR_S)"):
            self.assertIn(x, mm)
        self.assertEqual((BE.GEN_ATTENTE_FINALE_S, BE.GEN_JOIN_PAR_TRAVAILLEUR_S, BE.GEN_FERMER_PAR_ENVOYEUR_S), (120, 30, 2))

    def test_scenario_de_sol_6(self):
        # préparatifs 130, relevés 40, uvloop 30, démarrage 30, phases 1 050, attente finale 120, relevés finaux 40, analyse
        # et export 240, diagnostics 60, arrêt 30, résumé 30 : 1 800 s ; admis seulement avec ce temps, et les trois gardes
        # l'acceptent ; la fermeture à 1 680 s (l'ancienne admission) est refusée dès la première garde
        from charge import bornes_essai as BE
        bm, t0 = self.bm, 1_000_000.0
        chemin = 130 + 40 + 30 + 30 + self.phases + 120 + 40 + 240 + 60 + 30 + 30
        self.assertGreaterEqual(BE.admission_s(self.phases), chemin)
        fin = t0 + BE.admission_s(self.phases)
        self.assertIsNone(bm.manque_de_temps("avant_releves", t0 + 130, fin, self.phases))
        self.assertIsNone(bm.manque_de_temps("avant_generateur", t0 + 200, fin, self.phases))
        self.assertLessEqual(t0 + 230 + BE.reste_apres_depart_s(self.phases), fin)          # la garde du générateur passe
        self.assertIsNotNone(bm.manque_de_temps("avant_releves", t0 + 130, t0 + 1680, self.phases))
        # le chien de garde tue le générateur quand il ne reste que l'après : essai.json toujours écrit avant la fermeture
        t = open(os.path.join(DEPOT, "pod", "atelier", "banc_moteur.py")).read()
        self.assertIn("t_chien = (a.fin_au_plus_tard - BE.apres_generateur_s()) if a.fin_au_plus_tard else 0", t)

    def test_scenario_de_sol_refuse_dans_le_banc(self):
        bm, t0 = self.bm, 1_000_000.0
        fin = t0 + 19.5 * 60                                                   # admis (ancienne règle) avec 19 min 30
        t = t0 + 60                                                            # vidage du cache : 60 s
        self.assertIsNotNone(bm.manque_de_temps("avant_releves", t, fin, self.phases))
        t += 70                                                                # relevés et uvloop : 70 s
        self.assertIsNotNone(bm.manque_de_temps("avant_generateur", t, fin, self.phases))

    def test_chaque_etape_reverifie(self):
        bm, t0 = self.bm, 1_000_000.0
        fin = t0 + self.b.duree_essai_min({"NOM": X3, "essai_min": 19}, "moteur") * 60   # admis tout juste
        t = t0 + 90                                                            # vidage et état de départ ordinaires
        self.assertIsNone(bm.manque_de_temps("avant_releves", t, fin, self.phases))
        self.assertIsNotNone(bm.manque_de_temps("avant_releves", t + 200, fin, self.phases))   # vidage lent : refusé
        t += 70
        self.assertIsNone(bm.manque_de_temps("avant_generateur", t, fin, self.phases))
        self.assertIsNotNone(bm.manque_de_temps("avant_generateur", t + 200, fin, self.phases))  # relevés lents : refusé
        # le générateur, travailleurs prêts : phases + fin réservées ; 300 s de démarrage : refusé, raison écrite
        from charge import moteur_multi
        d = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, d, True)
        env = {"X30_FIN_AU_PLUS_TARD": str(fin), "X30_BESOIN_APRES_DEPART_S": str(__import__("charge.bornes_essai", fromlist=["x"]).reste_apres_depart_s(self.phases)),
               "X30_ARRET_TEMPS": os.path.join(d, "arret-temps.json")}
        moteur_multi.arret_temps(env, t + 30)                               # démarrage typique : la charge part
        self.assertFalse(os.path.exists(env["X30_ARRET_TEMPS"]))
        with self.assertRaises(SystemExit):
            moteur_multi.arret_temps(env, t + 300)
        self.assertGreater(json.load(open(env["X30_ARRET_TEMPS"]))["besoin_s"], self.phases)
        moteur_multi.arret_temps({}, t + 10 ** 6)                              # sans variables : aucun contrôle (le 26B)

    def test_grilles_du_26b_inchangees(self):
        # sans « essai_min » : ni heure de fermeture passée au banc, ni traitements bornés, ni contrôle du générateur
        self.assertEqual(self.b.duree_essai_min({"NOM": "t"}, "moteur"), self.b.EST_ESSAI_MIN["moteur"])
        self.assertIsNone(self.bm.manque_de_temps("avant_releves", 10 ** 9, 0, self.phases))
        t = open(os.path.join(DEPOT, "pod", "atelier", "balayer.py")).read()
        self.assertIn('if cfg.get("essai_min"):   # (essai LFM2, troisième relecture de Sol)', t)
        m = open(os.path.join(DEPOT, "pod", "atelier", "banc_moteur.py")).read()
        self.assertIn("borne_ = TRAITEMENT_MAX_S if a.fin_au_plus_tard else None", m)
        import glob
        for g in glob.glob(os.path.join(DEPOT, "pod", "atelier", "grilles", "*.yaml")):
            if not g.endswith("lfm2-instances.yaml") and not os.path.basename(g).startswith("sft-lfm2-"):   # (22/11) les grilles LFM2 de la location 1 aussi
                self.assertNotIn("essai_min", open(g).read(), g)


class TestEcheanceDure(unittest.TestCase):
    """(huitième relecture de Sol) l'échéance tenue de l'EXTÉRIEUR par le balayeur : vrais processus, vrais groupes."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.b = isole(self, self.tmp)
        self.b.dire = lambda *a: None
        self.b.fds_verrou = lambda: ()

    def enfant(self, script):
        f = os.path.join(self.tmp, "enfant.py")
        open(f, "w").write(script)
        return [sys.executable, f]

    def test_banc_et_generateur_tues_a_l_heure_et_disparus(self):
        # un « banc » qui lance un « générateur » dans SON propre groupe (comme banc_moteur.py), l'écrit, puis bloque ;
        # le générateur ignore TERM : il faut KILL
        pg = os.path.join(self.tmp, "pgid")
        cmd = self.enfant("import os, subprocess, sys, time\n"
                          "g = subprocess.Popen([sys.executable, '-c', 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(600)'],"
                          " start_new_session=True)\n"
                          f"open({pg!r}, 'w').write(str(g.pid))\ntime.sleep(600)\n")
        groupes = lambda: [int(open(pg).read())] if os.path.exists(pg) else []   # noqa: E731
        t0 = time.time()
        with open(os.path.join(self.tmp, "log"), "w") as log:
            code = self.b.lancer(cmd, log, fin=time.time() + 2, groupes_en_plus=groupes)
        self.assertEqual(code, self.b.CODE_ECHEANCE)
        self.assertTrue(self.b.LANCER_ETAT["coupe"] and self.b.LANCER_ETAT["disparus"])
        self.assertEqual(len(self.b.LANCER_ETAT["groupes"]), 2)
        self.assertFalse(any(x30.groupe_vivant(g) for g in self.b.LANCER_ETAT["groupes"]))
        self.assertLess(time.time() - t0, 2 + self.b.TUER_GRACE_S + self.b.TUER_VERIF_S + 6)

    def test_sans_echeance_comme_avant(self):
        with open(os.path.join(self.tmp, "log"), "w") as log:
            self.assertEqual(self.b.lancer(self.enfant("import sys; sys.exit(3)\n"), log), 3)
        self.assertEqual(self.b.LANCER_ETAT, {})

    def test_bloquer(self):
        self.b.bloquer("groupe vivant")
        self.assertTrue(os.path.exists(os.path.join(self.b.AT, "ARRET_BALAYAGE")))
        self.assertIn("groupe vivant", open(os.path.join(self.b.AT, "carte-non-liberee")).read())
        self.assertTrue(self.b.arret_demande())

    def essai_simule(self, coupe, etat="sature"):
        b = self.b
        cfg = {k: v for k, v in b.charger_grille(GRILLE)["configs"][1].items()}
        b.reste_utile_s = lambda: 3600
        b.durees_observees = lambda nom: []
        arrets = []
        b.arreter_service = lambda fin=0: arrets.append(fin)
        d_ = os.path.join(b.AT, "essais")

        def lancer(cmd, log, env=None, fin=0, groupes_en_plus=None):
            b.LANCER_ETAT.clear()
            self.fin_vue = fin
            if coupe:
                b.LANCER_ETAT.update(coupe=True, groupes=[1, 2], disparus=True)
                return b.CODE_ECHEANCE
            dd = cmd[cmd.index("--dossier") + 1]
            json.dump({"etat": etat, "palier": {}, "etat_depart": {"ok": True}}, open(os.path.join(dd, "essai.json"), "w"))
            return 0
        b.lancer = lancer
        l = b.essai("g", cfg, 963, "moteur", None)
        return l, arrets, b.resultats()

    def test_essai_coupe_ecrit_interrompu_jamais_compte(self):
        l, arrets, res = self.essai_simule(True)
        self.assertEqual((l["etat"], l["coupe_temps"]), (x30.INTERROMPUE, True))
        self.assertIn("échéance dure", l["raisons"][0])
        self.assertAlmostEqual(self.fin_vue, time.time() + 3600 - 300 - self.b.LIGNE_S, delta=5)
        self.assertIsNone(x30.si_echoue_decide(res, X3)[1] or None)          # ni passe, ni échec : indécis
        v = x30.verdict_porte0(res)
        self.assertEqual(v["candidats"][0]["verdict"], "indecis")

    def test_ligne_ecrite_avant_l_arret_du_service(self):
        l, arrets, res = self.essai_simule(False, "sature")
        types = [r["type"] for r in res]
        self.assertEqual(types[:2], ["essai", "redemarrage"])                   # la ligne d'abord, puis l'arrêt borné
        self.assertEqual(len(arrets), 1)
        self.assertAlmostEqual(arrets[0], time.time() + self.b.ARRET_SERVICE_MAX_S, delta=5)


class TestNeuviemeRelecture(unittest.TestCase):
    """(huitième relecture de Sol) B2, B3 et la course de découverte du groupe."""

    def test_b2_generateur_tue_jamais_compte_sature(self):
        import banc_moteur as bm
        sat = {"etat": x30.SATURE, "raisons": ["tour p95 12 s"]}
        # la reproduction de Sol : générateur sorti avec -9, données partielles qui suggèrent une saturation
        self.assertEqual(bm.sortie_generateur(sat, -9, True)["etat"], x30.INTERROMPUE)
        self.assertEqual(bm.sortie_generateur({**sat, "etat": x30.TENU}, 1, True)["etat"], x30.INTERROMPUE)
        self.assertEqual(bm.sortie_generateur({**sat, "etat": x30.PLANTAGE}, -9, True)["etat"], x30.PLANTAGE)
        self.assertEqual(bm.sortie_generateur(sat, 0, True)["etat"], x30.SATURE)
        # le 26B (sans échéance) : la règle d'avant, seul un tenu est invalidé
        self.assertEqual(bm.sortie_generateur(sat, -9, False)["etat"], x30.SATURE)
        self.assertEqual(bm.sortie_generateur({**sat, "etat": x30.TENU}, -9, False)["etat"], x30.INTERROMPUE)

    def test_b3_nvidia_smi_borne_dans_fin_machine(self):
        tmp = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, tmp, True)
        faux = os.path.join(tmp, "nvidia-smi")
        open(faux, "w").write("#!/bin/sh\nsleep 600\n"); os.chmod(faux, 0o755)
        ligne = [l for l in open(os.path.join(DEPOT, "charge", "pod", "fin_machine.sh")) if l.startswith("pids_carte()")][0]
        t0 = time.time()
        p = subprocess.run(["bash", "-c", ligne + "pids_carte; echo fini"], env={**os.environ, "PATH": tmp + ":" + os.environ["PATH"],
                           "SMI_TIMEOUT_S": "1"}, capture_output=True, text=True, timeout=30)
        self.assertIn("fini", p.stdout)
        self.assertLess(time.time() - t0, 10)                                  # un pilote bloqué ne retarde plus la fin
        # (relecture 9, B3 bis) un nvidia-smi coupé par son délai n'est jamais lu comme « aucun producteur »
        q = subprocess.run(["bash", "-c", ligne + "pids_carte; echo code=$?"], env={**os.environ, "PATH": tmp + ":" + os.environ["PATH"],
                           "SMI_TIMEOUT_S": "1"}, capture_output=True, text=True, timeout=30)
        self.assertIn("code=2", q.stdout)
        src = open(os.path.join(DEPOT, "charge", "pod", "fin_machine.sh")).read()
        self.assertIn('pc=$(pids_carte) || { journal "carte illisible', src)   # carte illisible : producteur supposé vivant, destruction interdite
        # (relecture 10) un nvidia-smi ABSENT n'est pas un inventaire vide, sauf en répétition à sec
        vide = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, vide, True)
        for sim, attendu in (("0", "code=2"), ("1", "code=0")):
            r = subprocess.run(["/bin/bash", "-c", ligne + "pids_carte; echo code=$?"], env={"PATH": vide, "SIMULATION": sim},
                               capture_output=True, text=True, timeout=30)
            self.assertIn(attendu, r.stdout)
        rc = open(os.path.join(DEPOT, "pod", "recuperer-cloture.sh")).read()
        self.assertLess(rc.index('[ "$DESTRUCTIBLE" = oui ] ||'), rc.index('loueur_outils.py" detruire'))   # la récupération respecte « destructible »
        t = open(os.path.join(DEPOT, "pod", "x30-26b.sh")).read()
        self.assertIn('timeout -k 10 "${ARRET_SERVICE_MAX_S:-300}" bash "$ICI/atelier/servir.sh" arreter', t)
        self.assertEqual(t.count('timeout -k 5 "${SMI_TIMEOUT_S:-20}" nvidia-smi'), 2)

    def test_course_groupe_publie_pendant_l_arret(self):
        tmp = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, tmp, True)
        b = isole(self, tmp); b.dire = lambda *a: None; b.fds_verrou = lambda: ()
        g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"], start_new_session=True)
        self.addCleanup(lambda: g.poll() is None and g.kill())
        appels = []

        def groupes():
            appels.append(1)
            return [] if len(appels) == 1 else [g.pid]                     # absent au premier relevé, publié ensuite
        f = os.path.join(tmp, "e.py"); open(f, "w").write("import time; time.sleep(600)\n")
        with open(os.path.join(tmp, "log"), "w") as log:
            self.assertEqual(b.lancer([sys.executable, f], log, fin=time.time() + 1, groupes_en_plus=groupes), b.CODE_ECHEANCE)
        self.assertIn(g.pid, b.LANCER_ETAT["groupes"])
        self.assertTrue(b.LANCER_ETAT["disparus"])
        self.assertFalse(x30.groupe_vivant(g.pid))

    def test_b4_dit_dans_la_page(self):
        t = open(PAGE, encoding="utf-8").read()
        self.assertIn("Risque résiduel préexistant, accepté par l'orchestrateur", t)
        self.assertIn("≈ 12,9 $", t)


class TestScript(unittest.TestCase):
    def lancer(self, code_tourner, etats, pid=False):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        at = os.path.join(tmp, "seance", "atelier")
        os.makedirs(os.path.join(at, "grilles"))
        for n, e in etats.items():
            os.makedirs(os.path.join(at, "balayage", n))
            open(os.path.join(at, "balayage", n, "etat"), "w").write(e + "\n")
        if pid:
            open(os.path.join(at, "balayer.pid"), "w").write("1")
        faux = os.path.join(tmp, "faux_balayer.py")
        appels = os.path.join(tmp, "appels.txt")
        open(faux, "w").write("import sys\nopen(%r, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                              "sys.exit(%d if sys.argv[1] == 'tourner' else 0)\n" % (appels, code_tourner))
        env = {**os.environ, "W": tmp, "SEANCE": os.path.join(tmp, "seance"), "VTAU": os.path.dirname(os.path.dirname(sys.executable)),
               "BALAYER_PY": faux, "PYTHONPATH": DEPOT}
        p = subprocess.run(["bash", SCRIPT], env=env, capture_output=True, text=True, timeout=60)
        return p.returncode, open(appels).read() if os.path.exists(appels) else "", os.path.exists(os.path.join(at, "FERMER"))

    def test_fermeture_des_la_reponse(self):
        closes = {"l2-26b-reference": "saute", X3: "fini", X4: "saute"}
        code, a, fermer = self.lancer(0, closes)
        self.assertEqual((code, fermer), (0, True))
        self.assertEqual(a.splitlines(), ["ajouter " + GRILLE, "tourner", "tableau"])

    def test_rien_ferme_sinon(self):
        closes = {"l2-26b-reference": "saute", X3: "fini", X4: "saute"}
        self.assertEqual(self.lancer(3, closes)[::2], (3, False))                    # verrou de la carte refusé
        self.assertEqual(self.lancer(0, closes, pid=True)[::2], (3, False))          # un autre balayage tourne

    def test_fermeture_meme_si_le_temps_a_refuse_x4(self):
        # (relecture de Sol, bloquant 2) balayage sorti sans erreur, x4 encore ouverte (refusée par le temps) : fermé, dit
        code, a, fermer = self.lancer(0, {"l2-26b-reference": "saute", X3: "fini", X4: ""})
        self.assertEqual((code, fermer), (0, True))


class TestServir(unittest.TestCase):
    def test_arret_verifie_jusqu_a_quatre_ports(self):
        t = open(os.path.join(DEPOT, "pod", "atelier", "servir.sh")).read()
        self.assertIn('for k in 1 2 3 4; do ports="$ports $((PORT_VLLM + k))"; done', t)


class TestPage(unittest.TestCase):
    def test_tableau_plafond_depot(self):
        t = open(PAGE, encoding="utf-8").read()
        bloc = t.split("```")[1]
        n, ma, mp, att, pire = tarif(bloc, r"^\d\.|^   ", 1.60)
        self.assertEqual((n, ma, mp), (10, 91, 262))
        self.assertAlmostEqual(att, 2.42, delta=0.02)
        self.assertAlmostEqual(pire, 6.99, delta=0.02)
        for x in ("--plafond-seance 5.8", "--credit-min 5.8", "--budget-min-min 150", "--plafond 1.61", "--sans-robots",
                  "AUTO_SCRIPT=pod/atelier/lfm2-instances.sh", "CANDIDATS=lfm2-8b-a1b", "X30_ABAB_MAX=0", "AUTO_QUALITE=0",
                  "dépôt", "sm()", "3,80 $ tout juste", "≈ 7 $ au pire extrême", "ne borne plus alors la dépense",
                  "pas de garantie contre un manque de mémoire", "42 535", "ls-tree -r HEAD"):
            self.assertIn(x, t)
        # la location : (plafond − réserve) / prix ≥ 150 min avec la réserve du 21/11 (1,65 $) au plus cher (1,61 $/h) ;
        # l'atelier fermé 22 min avant la fin absolue ; le chemin attendu (91 min, archive comprise) y tient avec marge
        loc_min = (5.8 - 1.65) / 1.61 * 60
        self.assertGreaterEqual(loc_min, 150)
        self.assertLessEqual(91 - 5, loc_min - 22)
        # les deux chemins, avec la réserve réelle de x4 (service neuf 10 + essai 35,72 min) avant la fermeture
        self.assertLessEqual(26 + 1 + 22 + 17 + 10 + 35.72, loc_min - 22)       # attendu : x4 admis (66 min + 46)
        self.assertGreater(35 + 2 + 25 + 10 + 40 + 10 + 35.72, loc_min - 22)   # le plus lent : x4 refusé, dit dans la page


if __name__ == "__main__":
    unittest.main()
