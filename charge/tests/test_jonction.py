"""La jonction du préfixe commun (charge/crochets_vllm.py, point 3) contre des objets factices du gestionnaire de cache de
vLLM 0.32 ; le détecteur d'épisodes de chute et l'effet d'ordre continu (charge/x30.py). Le même crochet est vérifié
contre le VRAI gestionnaire par `outils/rejouer_cache_vllm.py verifier-jonction` (venv CPU de vLLM)."""
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

from charge import crochets_vllm as cv
from charge import x30

L = 6112
HBS = 16


class Bloc:
    def __init__(self, i, h=None, nul=False):
        self.block_id, self.block_hash, self.is_null, self.ref_cnt = i, h, nul, 0


class Reservoir:
    """BlockPool factice : index hachage-avec-groupe → bloc, compteurs de références, vidage refusé si un bloc est tenu."""

    def __init__(self):
        self.hash_block_size = HBS
        self.index, self.blocs, self.touches, self.liberes = {}, [], 0, 0
        self.casse = False

    def ajouter(self, cle, nul=False):
        b = Bloc(len(self.blocs), cle, nul)
        self.blocs.append(b)
        self.index[cle] = b
        return b

    def get_cached_block(self, h, groupes):
        if self.casse:
            raise RuntimeError("réservoir cassé")
        out = []
        for g in groupes:
            b = self.index.get((h, g))
            if b is None:
                return None
            out.append(b)
        return out

    def touch(self, blocs):
        for b in blocs:
            b.ref_cnt += 1
            self.touches += 1

    def free_blocks(self, blocs):
        for b in blocs:
            b.ref_cnt -= 1
            assert b.ref_cnt >= 0
            self.liberes += 1

    def reset_prefix_cache(self):
        if any(b.ref_cnt for b in self.blocs):
            return False
        self.index.clear()
        return True


class Glissant:
    def __init__(self):
        self.block_size, self.sliding_window = 16, 1024

    @classmethod
    def _contiguous_blocks_for_hit(cls, w, bs, eagle):      # vLLM 0.32, single_type_kv_cache_manager.py l. 943-954
        return -(-(w - 1) // bs) + (1 if eagle else 0)


class Plein:
    block_size = 32


def resolve(bh, hbs, bs):
    k = bs // hbs
    return [tuple(bh[j * k:(j + 1) * k]) for j in range(len(bh) // k)]


class Requete:
    def __init__(self, rid, n=6300, propre=None, lora=None):
        self.request_id, self.num_tokens, self.lora_request = rid, n, lora
        commun = [("p", i) for i in range(L // HBS)]
        self.block_hashes = commun + [(propre or rid, i) for i in range(L // HBS, n // HBS)]
        self.num_computed_tokens, self.num_in_flight_tokens = 0, 0
        self.status = types.SimpleNamespace(name="RUNNING")
        self.prompt_token_ids = list(range(L)) + [10 ** 6 + hash(rid) % 1000] * (n - L)


def ordonnanceur_factice(km, ok_hote=True):
    """Scheduler factice : reset_prefix_cache(reset_running_requests, reset_connector) = carte puis hôte (scheduler.py
    l. 2840-2883)."""
    class Scheduler:
        def __init__(self):
            self.kv_cache_manager, self.connector = km, object()

        def reset_prefix_cache(self, reset_running_requests=False, reset_connector=False):
            ok = self.kv_cache_manager.reset_prefix_cache()
            if reset_connector:
                ok = ok_hote and ok
            return ok
    mod = types.SimpleNamespace(Scheduler=Scheduler)
    cv.patcher_vidage(mod)
    return mod.Scheduler()


def module_factice():
    class KVCacheManager:
        def __init__(self, reservoir):
            self.block_pool = reservoir
            self.coordinator = types.SimpleNamespace(single_type_managers=[Glissant() for _ in range(5)] + [Plein()],
                                                     eagle_group_ids=set())
            self.vidages = []

        def record_prefix_cache_stats(self, request, num_hits):
            return None

        def allocate_slots(self, request, n, **k):
            return "blocs"

        def reset_prefix_cache(self):
            refs = sum(b.ref_cnt for b in self.block_pool.blocs)
            self.vidages.append(refs)
            return self.block_pool.reset_prefix_cache()
    return types.SimpleNamespace(KVCacheManager=KVCacheManager)


def remplir(res, groupes_glissants=range(5), sauf=None, nul=None):
    """Les blocs de la jonction dans l'index : 64 par groupe glissant (blocs 318 à 381), 191 pleins (0 à 190)."""
    commun = [("p", i) for i in range(L // HBS)]
    mk = lambda h, g: (h, g)  # noqa: E731
    for g in groupes_glissants:
        for j in range(L // 16 - 64, L // 16):
            if (g, j) != sauf:
                res.ajouter(mk(commun[j], g), nul=(g, j) == nul)
    vue = resolve(commun, HBS, 32)
    for j in range(L // 32):
        if (5, j) != sauf:
            res.ajouter(mk(vue[j], 5), nul=(5, j) == nul)


class Base(unittest.TestCase):
    def setUp(self):
        cv.RESOLVE = resolve
        self.d = tempfile.mkdtemp()
        self.mod = module_factice()
        self.t = [1000.0]
        cv.patcher_jonction(self.mod, L, epingler=True, dossier=self.d, vus_min=2, horloge=lambda: self.t[0])
        self.res = Reservoir()
        remplir(self.res)
        self.m = self.mod.KVCacheManager(self.res)

    def tearDown(self):
        cv.RESOLVE = None
        shutil.rmtree(self.d)

    def admettre(self, r, hit=L):
        self.m.record_prefix_cache_stats(r, hit)

    def confirmer(self, r, n=None, en_vol=0):
        r.num_computed_tokens, r.num_in_flight_tokens = (n if n is not None else r.num_tokens), en_vol
        return self.m.allocate_slots(r, 1)

    def tenus(self):
        return sum(b.ref_cnt for b in self.res.blocs)


class Reglage(unittest.TestCase):
    def test_desactive_par_defaut(self):
        self.assertIsNone(cv.reglage_jonction({}))
        self.assertEqual(cv.reglage_jonction({"AGENT_JONCTION": "6112"}), (6112, False))
        self.assertEqual(cv.reglage_jonction({"AGENT_EPINGLER_PREFIXE": "6112", "AGENT_JONCTION": "6112"}), (6112, True))
        with self.assertRaises(ValueError):
            cv.reglage_jonction({"AGENT_EPINGLER_PREFIXE": "0"})

    def test_sans_variable_le_gestionnaire_n_est_pas_touche(self):
        anciens = dict(os.environ)
        try:
            os.environ.pop("AGENT_EPINGLER_PREFIXE", None)
            os.environ.pop("AGENT_JONCTION", None)
            mod = module_factice()
            cv._patcher_kv(mod)
            self.assertFalse(getattr(mod.KVCacheManager, "_crochet_jonction", False))
            os.environ["AGENT_EPINGLER_PREFIXE"] = "6112"
            cv._patcher_kv(mod)
            self.assertTrue(mod.KVCacheManager._crochet_jonction)
        finally:
            os.environ.clear()
            os.environ.update(anciens)

    def test_les_variables_passent_la_liste_blanche_des_instances(self):
        self.assertEqual(x30.env_en_plus("AGENT_EPINGLER_PREFIXE=6112"), {"AGENT_EPINGLER_PREFIXE": "6112"})
        self.assertEqual(x30.env_en_plus("AGENT_JONCTION=6112"), {"AGENT_JONCTION": "6112"})

    def test_le_sitecustomize_s_ouvre_aussi_sur_la_jonction(self):
        self.assertIn('os.environ.get("AGENT_EPINGLER_PREFIXE")', cv.SITECUSTOMIZE)


class Identification(Base):
    def test_il_faut_deux_requetes_distinctes(self):
        a = Requete("a")
        self.admettre(a)
        self.confirmer(a)
        self.assertEqual(self.m.jonction().etat, "arme")
        self.assertEqual(self.tenus(), 0)                       # vu une seule fois : rien n'est épinglé
        b = Requete("b")
        self.admettre(b)
        self.assertTrue(self.m.jonction().hachage is not None)
        self.assertEqual(self.m.jonction().c["requetes_prefixe"], 1)

    def test_lora_et_prompts_courts_ignores(self):
        for r in (Requete("a", lora="adaptateur"), Requete("b", lora="adaptateur"), Requete("c", n=L), Requete("d", n=L)):
            self.admettre(r)
        self.assertIsNone(self.m.jonction().hachage)


class Acquisition(Base):
    def preparer(self):
        a, b = Requete("a"), Requete("b")
        self.admettre(a)
        self.admettre(b)
        return b

    def test_pas_avant_confirmation_ni_pendant_un_chargement(self):
        b = self.preparer()
        self.confirmer(b, n=L + 200, en_vol=300)                # calculés 6 312, dont 300 encore en vol : 6 012 confirmés
        self.assertEqual(self.tenus(), 0)
        b.status = types.SimpleNamespace(name="WAITING_FOR_REMOTE_KVS")
        self.confirmer(b)
        self.assertEqual(self.tenus(), 0)
        b.status = types.SimpleNamespace(name="RUNNING")
        self.confirmer(b, n=L + 200, en_vol=200)                # exactement L confirmés
        self.assertEqual(self.m.jonction().etat, "epingle")

    def test_une_reference_par_bloc_une_seule_fois(self):
        b = self.preparer()
        self.confirmer(b)
        self.confirmer(b)
        self.confirmer(Requete("c"))
        j = self.m.jonction()
        self.assertEqual(j.c["blocs_epingles"], 5 * 64 + 191)
        self.assertEqual(j.c["blocs_par_groupe"], {**{str(g): 64 for g in range(5)}, "5": 191})
        self.assertEqual(self.tenus(), 511)
        self.assertTrue(all(b.ref_cnt == 1 for b in self.res.blocs))
        self.assertEqual(j.c["acquisitions"], 1)

    def test_bloc_manquant_ou_nul_rien_n_est_tenu(self):
        for sauf, nul in (((2, 340), None), ((5, 100), None), (None, (3, 330))):
            res = Reservoir()
            remplir(res, sauf=sauf, nul=nul)
            m = self.mod.KVCacheManager(res)
            for r in (Requete("a"), Requete("b")):
                m.record_prefix_cache_stats(r, L)
            r = Requete("b")
            r.num_computed_tokens = r.num_tokens
            m.allocate_slots(r, 1)
            self.assertEqual(sum(b.ref_cnt for b in res.blocs), 0, (sauf, nul))
            self.assertEqual(m.jonction().etat, "arme")
            self.assertGreaterEqual(m.jonction().c["refus_acquisition"], 1)

    def test_hachage_change_au_moment_du_touch_tout_est_rendu(self):
        b = self.preparer()
        touch = self.res.touch

        def touch_puis_reutilise(blocs):
            touch(blocs)
            del self.res.index[blocs[10].block_hash]           # le bloc a été repris entre la lecture et la référence
        self.res.touch = touch_puis_reutilise
        self.confirmer(b)
        self.assertEqual(self.tenus(), 0)
        self.assertEqual(self.m.jonction().etat, "arme")

    def test_une_erreur_n_arrete_pas_vllm(self):
        b = self.preparer()
        self.res.casse = True
        self.assertEqual(self.confirmer(b), "blocs")
        self.assertTrue([f for f in os.listdir(self.d) if f.endswith(".err")])


class Vidage(Base):
    def epingler(self):
        self.admettre(Requete("a"))
        self.admettre(Requete("b"))
        self.confirmer(Requete("b"))
        self.assertEqual(self.tenus(), 511)

    def test_references_rendues_avant_le_vidage_puis_rearmement_a_la_chauffe(self):
        self.epingler()
        s = ordonnanceur_factice(self.m)
        self.assertTrue(s.reset_prefix_cache(False, True))
        self.assertEqual(self.m.vidages, [0])                  # l'original n'a vu aucune référence
        j = self.m.jonction()
        self.assertEqual((j.etat, j.c["liberations"], j.c["vidages"]), ("vide", 1, 1))
        self.assertIsNone(j.hachage)
        self.assertEqual(self.res.touches, self.res.liberes)   # chaque référence équilibrée
        remplir(self.res)
        self.confirmer(Requete("c"))                             # pas d'acquisition avant la chauffe
        self.assertEqual(self.tenus(), 0)
        self.admettre(Requete("d"))                             # la chauffe suivante : réarmé, mais à réidentifier
        self.assertEqual((j.etat, j.c["rearmements"]), ("arme", 1))
        self.assertIsNone(j.hachage)
        self.admettre(Requete("e"))
        self.confirmer(Requete("e"))
        self.assertEqual(self.tenus(), 511)

    def test_echec_de_la_carte_panne_definitive(self):
        self.epingler()
        self.res.blocs[0].ref_cnt += 1                          # une requête tient encore un bloc : la carte refuse
        s = ordonnanceur_factice(self.m)
        self.assertFalse(s.reset_prefix_cache(False, True))
        j = self.m.jonction()
        self.assertEqual((j.etat, j.c["vidages_echoues"]), ("panne_vidage", 1))
        self.res.blocs[0].ref_cnt -= 1
        self.assertEqual(self.tenus(), 0)                       # références rendues, une fois
        for r in ("x", "y", "z"):                               # aucune reprise : ni réarmement, ni acquisition
            self.admettre(Requete(r))
            self.confirmer(Requete(r))
        self.assertTrue(s.reset_prefix_cache(False, True))     # même un vidage réussi ensuite ne réarme pas
        self.admettre(Requete("w"))
        self.confirmer(Requete("w"))
        self.assertEqual((j.etat, self.tenus()), ("panne_vidage", 0))

    def test_echec_de_l_hote_ou_hote_absent_panne(self):
        for ok_hote, connecteur in ((False, True), (True, False)):
            res = Reservoir()
            remplir(res)
            m = self.mod.KVCacheManager(res)
            s = ordonnanceur_factice(m, ok_hote=ok_hote)
            m.record_prefix_cache_stats(Requete("a"), L)
            m.record_prefix_cache_stats(Requete("b"), L)
            b = Requete("b")
            b.num_computed_tokens = b.num_tokens
            m.allocate_slots(b, 1)
            s.reset_prefix_cache(False, connecteur)
            m.record_prefix_cache_stats(Requete("c"), L)
            self.assertEqual(m.jonction().etat, "panne_vidage", (ok_hote, connecteur))
            self.assertEqual(sum(x.ref_cnt for x in res.blocs), 0)

    def test_vidage_de_la_carte_seule_ne_rearme_pas(self):
        self.epingler()
        self.assertTrue(self.m.reset_prefix_cache())            # sans l'ordonnanceur : l'issue de l'hôte inconnue
        self.admettre(Requete("c"))
        self.assertEqual(self.m.jonction().etat, "vide_carte")

    def test_vidage_sans_epinglage(self):
        s = ordonnanceur_factice(self.m)
        self.assertTrue(s.reset_prefix_cache(False, True))
        self.assertEqual(self.m.jonction().c["liberations"], 0)


class Restitution(Base):
    def test_exception_apres_touch_references_rendues(self):
        self.admettre(Requete("a"))
        self.admettre(Requete("b"))
        lire = self.res.get_cached_block
        n = [0]

        def lire_puis_panne(h, g):
            n[0] += 1
            if n[0] > 511 + 100:                                # pendant la relecture, après le touch
                raise RuntimeError("panne pendant la relecture")
            return lire(h, g)
        self.res.get_cached_block = lire_puis_panne
        self.assertEqual(self.confirmer(Requete("b")), "blocs")  # vLLM continue
        j = self.m.jonction()
        self.assertEqual(self.tenus(), 0)
        self.assertEqual(self.res.touches, self.res.liberes)
        self.assertEqual((j.etat, j.c["restitutions_sur_exception"], j.c["erreurs"]), ("arme", 1, 1))
        self.assertIn("panne pendant la relecture", j.instantane()["derniere_erreur"])


class Empreinte(Base):
    def test_prefixe_sha_egal_a_celui_du_rejeu(self):
        self.admettre(Requete("a"))
        self.admettre(Requete("b"))
        d = tempfile.mkdtemp()
        try:
            f = os.path.join(d, "conversations.jsonl")
            with open(f, "w") as x:
                x.write('{"verdict": {}}\n')
                for k in range(3):
                    x.write(json.dumps({"type": "appel", "conv": f"c{k}", "tour": 0, "rang": 0,
                                        "prompt_token_ids": list(range(L)) + [7000 + k] * 50}) + "\n")
                x.write(json.dumps({"type": "appel", "conv": "c0", "tour": 0, "rang": 1, "prompt_token_ids": [1, 2]}) + "\n")
            r = x30.empreinte_prefixe_rejeu(f, L)
            self.assertTrue(r["ok"])
            self.assertEqual(r["sha"], self.m.jonction().prefixe_sha)
            self.assertEqual(len(r["chauffe"]), 2)
            self.assertFalse(x30.empreinte_prefixe_rejeu(f, L + 1)["ok"])   # le préfixe commun ne fait que L
        finally:
            shutil.rmtree(d)


def releve(svc, pid, **k):
    d = {"service": svc, "pid": pid, "t": 2000.0, "longueur": L, "epingler": True, "etat": "epingle", "prefixe_sha": "abc",
         "blocs_epingles": 511, "blocs_par_groupe": dict(x30.JONCTION_PAR_GROUPE_26B), "acquisitions": 1,
         "acquise_par": {"calcules": 6400, "en_vol": 0, "t": 1500.0}, "liberations": 0, "vidages": 0, "erreurs": 0,
         "vidages_echoues": 0, "pertes_jonction": 0, "requetes_prefixe": 100}
    d.update(k)
    return d


class Verification(unittest.TestCase):
    """jonctions_verifiees (relecture de Sol du 20/11, point 1) : chaque défaut reproduit est refusé."""
    ATT = {"service-1": 11, "service-2": 22}

    def verifier(self, rel, att=None, **k):
        return x30.jonctions_verifiees(rel, self.ATT if att is None else att, prefixe_sha="abc", recent_apres=1900,
                                       acquis_avant=1600, vivant=lambda p: p in (11, 22), **k)

    def test_deux_moteurs_conformes(self):
        self.assertTrue(self.verifier([releve("service-1", 11), releve("service-2", 22)])["ok"])

    def test_chaque_defaut_refuse(self):
        bon = [releve("service-1", 11), releve("service-2", 22)]
        cas = {
            "deux copies du même moteur": ([releve("service-1", 11), releve("service-1", 11)], None),
            "un seul bloc": ([releve("service-1", 11), releve("service-2", 22, blocs_epingles=1, blocs_par_groupe={"5": 1})], None),
            "zéro acquisition": ([releve("service-1", 11), releve("service-2", 22, acquisitions=0)], None),
            "même pid pour deux services": (bon, {"service-1": 11, "service-2": 11}),
            "pid inattendu": ([releve("service-1", 11), releve("service-2", 33)], None),
            "processus mort": (bon, {"service-1": 11, "service-2": 44}),
            "relevé ancien": ([releve("service-1", 11), releve("service-2", 22, t=1800.0)], None),
            "erreur du crochet": ([releve("service-1", 11), releve("service-2", 22, erreurs=1)], None),
            "panne de vidage": ([releve("service-1", 11), releve("service-2", 22, etat="panne_vidage", vidages_echoues=1)], None),
            "autre préfixe": ([releve("service-1", 11), releve("service-2", 22, prefixe_sha="xyz")], None),
            "acquise pendant la fenêtre": ([releve("service-1", 11), releve("service-2", 22, acquise_par={"calcules": 6400, "en_vol": 0, "t": 1700.0})], None),
            "acquisition non confirmée": ([releve("service-1", 11), releve("service-2", 22, acquise_par={"calcules": 6200, "en_vol": 300, "t": 1500.0})], None),
            "répartition fausse": ([releve("service-1", 11), releve("service-2", 22, blocs_par_groupe={**x30.JONCTION_PAR_GROUPE_26B, "5": 190, "4": 65})], None),
            "aucun moteur attendu": (bon, {}),
        }
        for nom, (rel, att) in cas.items():
            r = self.verifier(rel, att)
            self.assertFalse(r["ok"], nom)
            self.assertTrue(r["raisons"], nom)

    def test_temoin(self):
        t = [releve("service-1", 11, epingler=False, etat="compte", blocs_epingles=0, blocs_par_groupe={}, acquisitions=0,
                    acquise_par=None),
             releve("service-2", 22, epingler=False, etat="compte", blocs_epingles=0, blocs_par_groupe={}, acquisitions=0,
                    acquise_par=None)]
        self.assertTrue(self.verifier(t, epingler=False)["ok"])
        t[1]["blocs_epingles"] = 511
        self.assertFalse(self.verifier(t, epingler=False)["ok"])
        self.assertFalse(self.verifier([releve("service-1", 11), releve("service-2", 22)], epingler=False)["ok"])


class Compteurs(Base):
    def test_hits_pertes_episodes_et_fichier(self):
        self.admettre(Requete("a"))
        self.admettre(Requete("b"))
        for k in range(4):                                     # seconde 1000 : 4 pertes sur 4 : un épisode
            self.admettre(Requete(f"p{k}"), hit=0)
        self.t[0] = 1001.0
        for k in range(4):                                     # seconde 1001 : 4 hits
            self.admettre(Requete(f"h{k}"))
        self.t[0] = 1002.0
        for k in range(3):                                     # seconde 1002 : 2 pertes sur 3 : un second épisode
            self.admettre(Requete(f"q{k}"), hit=32 * k)
        self.t[0] = 1003.0
        self.admettre(Requete("z"))
        c = self.m.jonction().c
        self.assertEqual((c["requetes_prefixe"], c["hits_jonction"], c["pertes_jonction"]), (13, 6, 7))
        self.assertEqual((c["episodes_perte"], c["secondes_en_perte"]), (2, 2))
        f = [x for x in os.listdir(self.d) if x.startswith("jonction-") and x.endswith(".json")]
        self.assertEqual(len(f), 1)
        d = json.load(open(os.path.join(self.d, f[0])))
        self.assertEqual(d["etat"], "arme")
        self.assertTrue(d["prefixe_identifie"])

    def test_deux_moteurs_deux_etats(self):
        res2 = Reservoir()
        remplir(res2)
        m2 = self.mod.KVCacheManager(res2)
        for m in (self.m, m2):
            m.record_prefix_cache_stats(Requete("a"), L)
            m.record_prefix_cache_stats(Requete("b"), L)
        b = Requete("b")
        b.num_computed_tokens = b.num_tokens
        self.m.allocate_slots(b, 1)
        self.assertEqual((self.m.jonction().etat, m2.jonction().etat), ("epingle", "arme"))
        m2.allocate_slots(b, 1)
        self.assertEqual((sum(x.ref_cnt for x in self.res.blocs), sum(x.ref_cnt for x in res2.blocs)), (511, 511))
        i1, i2 = self.m.jonction().instantane(), m2.jonction().instantane()
        i1["service"], i2["service"] = "service-1", "service-2"
        i2["pid"] = i1["pid"] + 1                                # un même processus de test : deux moteurs simulés
        r = x30.jonctions_verifiees([i1, i2], {"service-1": i1["pid"], "service-2": i2["pid"]}, vivant=lambda p: True, maintenant=1001.0)
        self.assertTrue(r["ok"], r["raisons"])

    def test_compteurs_seuls_n_epinglent_rien(self):
        mod = module_factice()
        cv.patcher_jonction(mod, L, epingler=False, dossier=None, vus_min=2)
        m = mod.KVCacheManager(self.res)
        for r in (Requete("a"), Requete("b"), Requete("c")):
            m.record_prefix_cache_stats(r, L)
            r.num_computed_tokens = r.num_tokens
            m.allocate_slots(r, 1)
        self.assertEqual(self.tenus(), 0)
        self.assertEqual((m.jonction().etat, m.jonction().c["hits_jonction"]), ("compte", 2))
        cv.depatcher_jonction(mod)
        self.assertFalse(mod.KVCacheManager._crochet_jonction)


class Chargement(unittest.TestCase):
    def test_pose_a_l_import_du_module_cible(self):
        d = tempfile.mkdtemp()
        anciens = dict(os.environ)
        ancien = cv.CIBLE_KV
        try:
            pk = os.path.join(d, "paquet_jonction_test")
            os.makedirs(pk)
            open(os.path.join(pk, "__init__.py"), "w").close()
            with open(os.path.join(pk, "kv_cache_manager.py"), "w") as f:
                f.write("class KVCacheManager:\n"
                        "    def record_prefix_cache_stats(self, r, n): pass\n"
                        "    def allocate_slots(self, r, n, **k): return 1\n"
                        "    def reset_prefix_cache(self): return True\n")
            sys.path.insert(0, d)
            cv.CIBLE_KV = "paquet_jonction_test.kv_cache_manager"
            os.environ.pop("CHARGE_CROCHETS", None)
            os.environ["AGENT_EPINGLER_PREFIXE"] = "6112"
            cv.installer(None, None)
            import paquet_jonction_test.kv_cache_manager as km
            self.assertTrue(km.KVCacheManager._crochet_jonction)
        finally:
            cv.CIBLE_KV = ancien
            os.environ.clear()
            os.environ.update(anciens)
            sys.path.remove(d)
            sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, cv._Apres)]
            sys.modules.pop("paquet_jonction_test.kv_cache_manager", None)
            sys.modules.pop("paquet_jonction_test", None)
            shutil.rmtree(d)


class Episodes(unittest.TestCase):
    def test_taux_sur_l_horodatage_reel_et_remises_a_zero(self):
        tx = x30.taux_compteur([(0, 0), (2, 10_000), (5, 100_000), (7, 50), (9, 2_050)])
        self.assertEqual([round(r) for _, _, r in tx], [5_000, 30_000, 1_000])   # 3 s réelles ; 50 < 100 000 : remise à zéro

    def test_hysteresis_duree_minimale_et_fusion(self):
        s = [(t, 0) for t in range(0, 10)] + [(t, 40_000) for t in range(10, 16)] + [(t, 20_000) for t in range(16, 20)] \
            + [(t, 5_000) for t in range(20, 22)] + [(t, 40_000) for t in range(22, 26)] + [(t, 0) for t in range(26, 40)] \
            + [(40, 90_000)] + [(t, 0) for t in range(41, 50)]
        e = x30.episodes_chute(s, seuil=30_000)
        # la seconde t couvre [t − 1, t] : entré à 9, tenu par l'hystérésis jusqu'à 20, 2 s sous la sortie puis reprise :
        # fusionné (écart < 4 s) ; le pic isolé d'une seconde est écarté (durée < 2 s)
        self.assertEqual([(x["debut_s"], x["fin_s"]) for x in e["episodes"]], [(9.0, 25.0)])
        sans = x30.episodes_chute(s, seuil=30_000, fusion_s=0)
        self.assertEqual(len(sans["episodes"]), 2)

    def test_sensibilite_au_seuil_et_fenetre(self):
        lignes = []
        cumul = 0
        for k in range(0, 200):
            t = 1000 + 2 * k + (0.3 if k % 7 == 0 else 0)
            taux = 50_000 if 50 <= k < 60 else (25_000 if 100 <= k < 110 else 2_000)
            cumul += taux * 2
            lignes.append({"t": t, "i": 1, "g": {"hote_trouves": cumul, "en_attente": 40 if 50 <= k < 60 else 1}})
            lignes.append({"t": t, "i": 2, "g": {"hote_trouves": k, "en_attente": 0}})
        r = x30.chutes_instances(lignes, t0_mur=1000, fenetre=(90, 130))
        i1 = r["instances"]["1"]
        self.assertEqual(i1["n"], 1)
        self.assertEqual(i1["episodes"][0]["file_max"], 40)
        self.assertEqual(i1["sensibilite"]["20000"]["n"], 2)       # 25 k passe sous 30 k, pas sous 20 k
        self.assertEqual(i1["sensibilite"]["45000"]["n"], 1)
        self.assertEqual(r["instances"]["2"]["n"], 0)
        self.assertAlmostEqual(r["temps_en_chute_fenetre_s"], 20.0, delta=1.0)


class OrdreContinu(unittest.TestCase):
    def paire(self, a, b, identique=True):
        return {"passages": [{"temps_en_chute_fenetre_s": a, "etat": "chauffe_insuffisante"}, {"temps_en_chute_fenetre_s": b}],
                "trafic": {"identique": identique}}

    def test_trois_paires_au_moins(self):
        r = x30.effet_ordre_continu([self.paire(0, 30), self.paire(0, 40)])
        self.assertEqual(r["verdict"], "insuffisant")

    def test_suspect_seulement_a_quatre_paires_dans_le_meme_sens(self):
        self.assertEqual(x30.effet_ordre_continu([self.paire(0, 30)] * 3)["verdict"], "indetermine")
        r = x30.effet_ordre_continu([self.paire(0, 30)] * 4)
        self.assertEqual((r["verdict"], r["p_signes"]), ("suspect", 0.125))

    def test_egaux_absent_mixte_et_classe_ignoree(self):
        self.assertEqual(x30.effet_ordre_continu([self.paire(10, 12), self.paire(0, 0), self.paire(30, 3)])["verdict"], "absent")
        self.assertEqual(x30.effet_ordre_continu([self.paire(0, 30), self.paire(40, 3), self.paire(0, 0)])["verdict"], "mixte")
        r = x30.effet_ordre_continu([self.paire(0, 30), self.paire(None, 3), self.paire(0, 1, identique=False)] + [self.paire(5, 5)] * 2)
        self.assertEqual((r["exploitables"], r["paires"][1], r["paires"][2]), (3, "inexploitable", "inexploitable"))


if __name__ == "__main__":
    unittest.main()
