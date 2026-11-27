"""La porte 0 du moonshot (20/11/2026) : les candidats bruts dans l'atelier (charge/x30.py : MODELE, CANDIDATS, place,
contrôle du texte adapté, contrôle bloquant de la conversion), la conversion du rejeu vers les formats de Granite 4.0
H-Tiny et de LFM2-8B-A1B (gabarits RÉELS, lus par l'API de métadonnées de Hugging Face à la révision épinglée :
charge/tests/donnees/ ; tokenizers FACTICES construits ici, aux jetons spéciaux de chaque format), le recoupement par un
faux apply_chat_template (pod/atelier/recouper_gabarit.py), et la grille pod/atelier/grilles/porte0-moonshot.yaml
(ordre, durées et coût en tête, vérifiés). Aucun modèle, aucun réseau.

  PYTHONPATH=. ~/.cache/agent-sous-charge/venv-tau/bin/python -W ignore -m unittest charge.tests.test_porte0
"""
import copy
import math
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

from charge import convertir_rejeu as cv, rejeu as rj, x30
from charge.tests import test_convertir_rejeu as tc

DEPOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DONNEES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees")
GRILLE = os.path.join(DEPOT, "pod", "atelier", "grilles", "porte0-moonshot.yaml")
sys.path.insert(0, os.path.join(DEPOT, "pod", "atelier"))

# les jetons spéciaux de chaque format (tokenizer_config.json de l'API : bos, eos ; balises des gabarits)
FORMATS = {
    "granite-4.0-h-tiny": {"speciaux": ["<|start_of_role|>", "<|end_of_role|>", "<|end_of_text|>", "<|unk|>", "<|pad|>"],
                           "bos": "<|end_of_text|>", "eos": "<|end_of_text|>"},
    "lfm2-8b-a1b": {"speciaux": ["<|startoftext|>", "<|im_start|>", "<|im_end|>", "<|pad|>", "<|tool_call_start|>",
                                 "<|tool_call_end|>", "<|tool_list_start|>", "<|tool_list_end|>", "<|tool_response_start|>",
                                 "<|tool_response_end|>"],
                    "bos": "<|startoftext|>", "eos": "<|im_end|>"},
}


def gabarit(nom):
    return open(os.path.join(DONNEES, f"gabarit-{nom}.jinja")).read()


def dossier_candidat(base, nom, gabarit_texte=None):
    """Un dossier au format du dépôt du candidat : un VRAI tokenizer.json (un jeton par octet, plus les jetons spéciaux du
    format), tokenizer_config.json (bos et eos de l'API), chat_template.jinja (le gabarit réel)."""
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers
    d = os.path.join(base, nom)
    os.makedirs(d, exist_ok=True)
    alpha = sorted(pre_tokenizers.ByteLevel.alphabet())
    tk = Tokenizer(models.BPE(vocab={c: i for i, c in enumerate(alpha)}, merges=[]))
    tk.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tk.decoder = decoders.ByteLevel()
    tk.add_special_tokens(FORMATS[nom]["speciaux"])
    tk.save(os.path.join(d, "tokenizer.json"))
    json.dump({"bos_token": FORMATS[nom]["bos"], "eos_token": FORMATS[nom]["eos"]}, open(os.path.join(d, "tokenizer_config.json"), "w"))
    open(os.path.join(d, "chat_template.jinja"), "w").write(gabarit_texte if gabarit_texte is not None else gabarit(nom))
    return d


class FauxTransformers:
    """Un tokenizer « à la manière de transformers » pour le recoupement : apply_chat_template rendu par un jinja2 réglé
    comme transformers (trim_blocks, lstrip_blocks, tojson, raise_exception), indépendant de CibleLocale ; tokenisation par
    le même tokenizer.json. `decalage` : un gabarit volontairement différent (un espace en plus) pour le cas d'échec."""
    version = "faux"

    def __init__(self, dossier, decalage=False):
        import jinja2
        import jinja2.ext
        from jinja2.sandbox import ImmutableSandboxedEnvironment
        from tokenizers import Tokenizer
        env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=[jinja2.ext.loopcontrols])
        env.filters["tojson"] = lambda x, ensure_ascii=False, indent=None, separators=None, sort_keys=False: json.dumps(
            x, ensure_ascii=ensure_ascii, indent=indent, separators=separators, sort_keys=sort_keys)

        def echec(m):
            raise jinja2.exceptions.TemplateError(m)
        env.globals["raise_exception"] = echec
        texte = open(os.path.join(dossier, "chat_template.jinja")).read()
        self.modele = env.from_string(texte + (" " if decalage else ""))
        cfg = json.load(open(os.path.join(dossier, "tokenizer_config.json")))
        self.bos, self.eos = cfg["bos_token"], cfg["eos_token"]
        self.tk = Tokenizer.from_file(os.path.join(dossier, "tokenizer.json"))

    def apply_chat_template(self, messages, tools=None, add_generation_prompt=False, tokenize=False):
        assert tokenize is False
        return self.modele.render(messages=copy.deepcopy(messages), tools=tools, add_generation_prompt=add_generation_prompt,
                                  bos_token=self.bos, eos_token=self.eos)

    def __call__(self, texte, add_special_tokens=False):
        return {"input_ids": self.tk.encode(texte, add_special_tokens=add_special_tokens).ids}


class TestGabaritsReels(unittest.TestCase):
    def test_empreintes_des_gabarits_epinglees(self):
        """Les gabarits des tests sont ceux de l'API à la révision épinglée : leurs empreintes sont dans CANDIDATS (la
        machine refuse un chat_template.jinja téléchargé d'une autre empreinte)."""
        for nom in FORMATS:
            self.assertEqual(hashlib.sha256(gabarit(nom).encode()).hexdigest(), x30.CANDIDATS[nom]["gabarit_sha256"], nom)

    def test_candidats_epingles(self):
        for nom, d in x30.CANDIDATS.items():
            self.assertRegex(d["revision"], r"^[0-9a-f]{40}$")
            self.assertIn("/", d["depot"])
            self.assertGreater(d["octets_poids"], 10 * 2**30)
        self.assertEqual(x30.CANDIDATS["granite-4.0-h-tiny"]["architecture"], "GraniteMoeHybridForCausalLM")
        self.assertEqual(x30.CANDIDATS["lfm2-8b-a1b"]["architecture"], "Lfm2MoeForCausalLM")


class BaseConversion(unittest.TestCase):
    nom = None

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.source = tc.FausseCible("gemma-faux", base=1000)
        self.entree = os.path.join(self.tmp, "entree")
        tc.ecrire_enregistrement(self.entree, self.source)
        self.dossier = dossier_candidat(self.tmp, self.nom)
        self.cible = cv.CibleLocale(self.dossier, nom=self.nom)
        self.sortie = os.path.join(self.tmp, "sortie")

    def convertir(self, **kw):
        kw.setdefault("session_a_part", True)
        kw.setdefault("echantillon_texte", 100)
        kw.setdefault("repli_sel", True)
        return cv.convertir(self.entree, self.sortie, self.cible, self.source, **kw)

    def appels(self):
        return tc.lire(os.path.join(self.sortie, cv.FICHIER_ENREGISTREMENT))[1:]

    def commun(self):
        R = rj.Reservoir(os.path.join(self.sortie, cv.FICHIER_ENREGISTREMENT))
        ids = R.convs[sorted(R.convs)[0]]["tours"][0][0]["prompt_token_ids"]
        return R, self.cible.decoder(ids[:R.prefixe])


class TestGranite(BaseConversion):
    nom = "granite-4.0-h-tiny"

    def test_format_du_prompt(self):
        m = self.convertir()
        b = self.appels()
        t = self.cible.decoder(b[0]["prompt_token_ids"])
        # le message système : règlement, puis les outils (balises <tools>), puis le bloc de session en second système
        self.assertTrue(t.startswith("<|start_of_role|>system<|end_of_role|>Consignes communes de la banque."))
        self.assertIn("You are provided with function signatures within <tools></tools> XML tags:\n<tools>\n{", t)
        self.assertLess(t.index('"name": "consulter_client"'), t.index("<session>"))
        self.assertIn("<|end_of_text|>\n<|start_of_role|>system<|end_of_role|><session>\nRéférence de session : S-REF0X", t)
        self.assertTrue(t.endswith("<|start_of_role|>assistant<|end_of_role|>"))
        # la réponse d'outil rendue comme Granite la lit (rôle user, <tool_response>)
        t1 = self.cible.decoder(b[1]["prompt_token_ids"])
        self.assertIn('<|start_of_role|>user<|end_of_role|>\n<tool_response>\n{"solde": 10.5}\n</tool_response><|end_of_text|>', t1)
        self.assertEqual(m["aller_retour_texte"], {"echantillon": 9, "identiques": 9, "jetons_seulement": 0})
        self.assertTrue(m["session_a_part"])

    def test_reponses(self):
        self.convertir()
        b = self.appels()
        self.assertEqual(self.cible.decoder(b[0]["token_ids"]),
                         '<tool_call>\n{"name": "consulter_client", "arguments": {"client_id": "123"}}\n</tool_call><|end_of_text|>')
        self.assertEqual(self.cible.decoder(b[1]["token_ids"]),
                         "Votre solde est de 10,5 euros, souhaitez-vous autre chose ?<|end_of_text|>")

    def test_prefixe_avec_les_outils_et_sel(self):
        m = self.convertir()
        R, commun = self.commun()
        self.assertIn("consulter_client", commun)            # les outils sont dans le préfixe partagé
        self.assertIn("virer", commun)
        self.assertIn("Référence de session : S-REF", commun)
        self.assertNotIn("REF0X", commun)
        self.assertEqual(len(m["sel_chiffres"].split(",")), 10)

    def test_sans_separation_le_prefixe_perd_les_outils(self):
        """La raison de --session-a-part : Granite écrit les outils APRÈS le contenu du système, donc après le bloc de
        session ; sans la séparation, le préfixe commun s'arrête avant les outils."""
        m_sep = self.convertir()
        shutil.rmtree(self.sortie)
        m = self.convertir(session_a_part=False)
        _, commun = self.commun()
        self.assertNotIn("consulter_client", commun)
        self.assertLess(m["prefixe_commun"], m_sep["prefixe_commun"] * 0.8)


class TestLfm2(BaseConversion):
    nom = "lfm2-8b-a1b"

    def test_format_du_prompt(self):
        m = self.convertir()
        b = self.appels()
        t = self.cible.decoder(b[0]["prompt_token_ids"])
        self.assertTrue(t.startswith("<|startoftext|><|im_start|>system\nConsignes communes de la banque."))
        self.assertIn("\nList of tools: <|tool_list_start|>[{", t)
        self.assertLess(t.index("<|tool_list_end|>"), t.index("<session>"))
        self.assertIn("<|im_end|>\n<|im_start|>system\n<session>\nRéférence de session : S-REF0X", t)
        self.assertTrue(t.endswith("<|im_start|>assistant\n"))
        t1 = self.cible.decoder(b[1]["prompt_token_ids"])
        self.assertIn('<|im_start|>tool\n<|tool_response_start|>{"solde": 10.5}<|tool_response_end|><|im_end|>', t1)
        self.assertIn("<|tool_call_start|>[consulter_client(client_id='123')]<|tool_call_end|><|im_end|>", t1)
        self.assertEqual(m["aller_retour_texte"]["identiques"], m["aller_retour_texte"]["echantillon"])

    def test_reponses(self):
        self.convertir()
        b = self.appels()
        self.assertEqual(self.cible.decoder(b[0]["token_ids"]),
                         "<|tool_call_start|>[consulter_client(client_id='123')]<|tool_call_end|><|im_end|>")
        self.assertEqual(self.cible.decoder(b[2]["token_ids"]), "Avec plaisir, bonne journée.<|im_end|>")

    def test_prefixe_avec_les_outils(self):
        self.convertir()
        _, commun = self.commun()
        self.assertIn("<|tool_list_end|>", commun)
        self.assertNotIn("REF0X", commun)

    def test_arguments_en_chaine_refuses_par_le_gabarit(self):
        """Le gabarit de LFM2 refuse des arguments d'outil en chaîne JSON : le convertisseur passe des objets (relus du
        balisage de Gemma) ; une chaîne donnerait une erreur dite, pas un rejeu faux."""
        msgs = [{"role": "system", "content": "x"}, {"role": "assistant", "content": "",
                 "tool_calls": [{"id": "c", "type": "function", "function": {"name": "f", "arguments": '{"a": 1}'}}]}]
        with self.assertRaises(cv.ErreurConversion):
            self.cible.rendre(msgs, None, False)


class TestRecoupement(BaseConversion):
    nom = "granite-4.0-h-tiny"

    def test_recoupement_identique(self):
        import recouper_gabarit as rg
        self.convertir()
        r = rg.recouper(self.entree, self.sortie, self.dossier, self.source, n=5, session_a_part=True,
                        tokenizer=FauxTransformers(self.dossier), cible=self.cible)
        self.assertEqual(r["echantillon"], 5)
        self.assertEqual((r["rendus_identiques"], r["jetons_identiques"], r["reponses_identiques"]), (5, 5, 5))
        self.assertIsNone(r["premier_ecart"])

    def test_recoupement_qui_diverge_est_dit(self):
        import recouper_gabarit as rg
        self.convertir()
        r = rg.recouper(self.entree, self.sortie, self.dossier, self.source, n=3, session_a_part=True,
                        tokenizer=FauxTransformers(self.dossier, decalage=True), cible=self.cible)
        self.assertEqual(r["echantillon"], 3)
        self.assertLess(r["jetons_identiques"], 3)
        self.assertTrue(r["premier_ecart"])
        cc = x30.controle_conversion(self.manifeste_ok(), r)
        self.assertFalse(cc["ok"])
        self.assertTrue(any("apply_chat_template" in x for x in cc["raisons"]))

    def test_recoupement_lfm2(self):
        import recouper_gabarit as rg
        d = dossier_candidat(self.tmp, "lfm2-8b-a1b")
        cible = cv.CibleLocale(d, nom="lfm2-8b-a1b")
        cv.convertir(self.entree, self.sortie, cible, self.source, session_a_part=True)
        r = rg.recouper(self.entree, self.sortie, d, self.source, n=9, session_a_part=True, tokenizer=FauxTransformers(d), cible=cible)
        self.assertEqual((r["echantillon"], r["rendus_identiques"], r["jetons_identiques"]), (9, 9, 9))

    def manifeste_ok(self):
        return {"rapport_jetons_reponse": 1.3, "rapport_jetons_prompt": 1.2, "rapport_prefixe": 1.1, "prefixe_commun": 7000,
                "prefixe_commun_gemma": 6123, "appels": 2609, "anomalies": {}, "aller_retour_texte": {"echantillon": 100, "identiques": 100},
                "sel_chiffres": ",".join(map(str, range(10)))}


class TestControleConversion(unittest.TestCase):
    def ok(self, **kw):
        m = TestRecoupement.manifeste_ok(None)
        m.update(kw)
        return m

    def rc(self, **kw):
        r = {"echantillon": 40, "rendus_identiques": 40, "jetons_identiques": 40, "reponses_identiques": 40, "transformers": "5.x"}
        r.update(kw)
        return r

    def test_passe(self):
        self.assertTrue(x30.controle_conversion(self.ok(), self.rc())["ok"])

    def test_refus(self):
        for kw, mot in (({"rapport_jetons_reponse": 0.3}, "rapport_jetons_reponse"), ({"rapport_jetons_prompt": 3.1}, "rapport_jetons_prompt"),
                        ({"rapport_prefixe": 0.6}, "préfixe"), ({"anomalies": {"reponse_balisage_non_lu": 80}}, "anomalies"),
                        ({"aller_retour_texte": {"echantillon": 100, "identiques": 99}}, "aller-retour"),
                        ({"sel_chiffres": None}, "sel")):
            r = x30.controle_conversion(self.ok(**kw), self.rc())
            self.assertFalse(r["ok"], kw)
            self.assertTrue(any(mot in x for x in r["raisons"]), (kw, r["raisons"]))

    def test_recoupement_exige_sur_la_machine(self):
        self.assertFalse(x30.controle_conversion(self.ok(), None)["ok"])
        r = x30.controle_conversion(self.ok(), None, exiger_recoupement=False)
        self.assertTrue(r["ok"])
        self.assertEqual(r["constats"]["recoupement"], "non recoupé")
        self.assertFalse(x30.controle_conversion(self.ok(), self.rc(jetons_identiques=39))["ok"])
        self.assertFalse(x30.controle_conversion(self.ok(), self.rc(echantillon=0, rendus_identiques=0, jetons_identiques=0))["ok"])


class TestReparation(unittest.TestCase):
    def test_reflexion_jamais_fermee(self):
        """Vu 35 fois sur 2 609 dans l'enregistrement de la mise au point : la réflexion « fermée » par la fin d'un appel."""
        t = '<|channel>thought<tool_call|><|tool_call>call:lister_virements{compte_id:<|"|>CPT-1<|"|>}<tool_call|><|tool_response>'
        self.assertFalse(cv.analyser_reponse(t, 0)[1])
        m, propre = cv.lire_reponse(t, 0)
        self.assertTrue(propre)
        self.assertEqual(m["tool_calls"][0]["function"], {"name": "lister_virements", "arguments": {"compte_id": "CPT-1"}})
        # du charabia reste du charabia (compté en anomalie, jamais « réparé »)
        self.assertIsNone(cv.reparer_reflexion_ouverte('<|channel>thoughtake_action:lister{a:1}<tool_call|><|tool_response>'))
        self.assertIsNone(cv.reparer_reflexion_ouverte("<|channel>thought<channel|>Bonjour."))


class TestSel(unittest.TestCase):
    def test_repli_sur_des_lettres(self):
        class SansChiffres(tc.FausseCible):
            def encoder(self, t):
                if any(c.isdigit() for c in t):
                    return [1, 2] if len(t) == 1 else list(range(len(t) + 3))
                return super().encoder(t)
        c = SansChiffres()
        self.assertIsNone(cv.chiffres_du_sel(c))
        r = cv.chiffres_du_sel(c, repli=True)
        self.assertEqual(len(set(r)), 10)

    def test_separer_session(self):
        m = [{"role": "system", "content": "Règles.\n<session>\nRéf : 1\n</session>"}, {"role": "user", "content": "a"}]
        s = cv.separer_session(m)
        self.assertEqual([x["role"] for x in s], ["system", "system", "user"])
        self.assertEqual(s[0]["content"], "Règles.")
        self.assertEqual(s[1]["content"], "<session>\nRéf : 1\n</session>")
        self.assertEqual(cv.separer_session([{"role": "system", "content": "sans bloc"}]), [{"role": "system", "content": "sans bloc"}])


def cfg(**kw):
    base = {"NOM": "c", "MODELE": "granite-4.0-h-tiny", "POIDS": "bf16", "MTP_K": 0, "RETENTION": 0, "HOTE_GIO_TOTAL": 0,
            "N_INSTANCES": 2, "MPS": 1, "ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0"}
    base.update(kw)
    return x30.valider(base)


class TestConfigCandidat(unittest.TestCase):
    def test_gemma_inchange(self):
        """MODELE au défaut : ni l'empreinte, ni les arguments, ni la place du 26B ne changent."""
        c = x30.valider({"NOM": "r", "N_INSTANCES": 2, "MPS": 1, "POIDS": "fp8", "MTP_K": 3, "ENV_EN_PLUS": "VLLM_USE_V2_MODEL_RUNNER=0"})
        ancienne = hashlib.sha256(json.dumps({k: c[k] for k in x30.CLES if k not in ("NOM", "MOTEUR", "MODELE", "SUFFIX_K")}, sort_keys=True).encode()).hexdigest()[:12]
        self.assertEqual(x30.empreinte(c), ancienne)
        a = x30.args_instance(c)
        self.assertIn("--limit-mm-per-prompt", a)
        self.assertNotIn("--quantization", a)                 # la quantification du 26B vient de servir-gemma26.sh
        self.assertEqual(x30.place_memoire(c)["consomme_gio"], x30.CONSOMME_FP8_GIO)
        self.assertEqual(x30.dossier_rejeu(c, "/w"), "/w/rejeu")
        with self.assertRaises(x30.ErreurConfig):
            x30.valider({"NOM": "r", "POIDS": "bf16"})        # bf16 : un candidat seulement

    def test_candidat_valide(self):
        c = cfg()
        a = x30.args_instance(c)
        self.assertNotIn("--limit-mm-per-prompt", a)
        self.assertNotIn("--speculative-config", a)
        self.assertNotIn("--kv-offloading-size", a)
        self.assertEqual(a[a.index("--prefix-cache-retention-interval") + 1], "0")
        self.assertNotIn("--quantization", a)
        self.assertEqual(x30.args_instance(cfg(POIDS="fp8"))[x30.args_instance(cfg(POIDS="fp8")).index("--quantization") + 1], "fp8_per_tensor")
        self.assertEqual(x30.dossier_rejeu(c, "/w"), "/w/rejeu-granite-4.0-h-tiny")
        self.assertNotEqual(x30.empreinte(c), x30.empreinte(cfg(MODELE="lfm2-8b-a1b")))

    def test_candidat_refus(self):
        for kw in ({"MODELE": "inconnu"}, {"MTP_K": 3}, {"RETENTION": 32}, {"HOTE_GIO_TOTAL": 200}, {"POIDS": "w4a16"},
                   {"MOTEUR": "sglang"}):
            with self.assertRaises(x30.ErreurConfig, msg=kw):
                cfg(**kw)
        with self.assertRaises(x30.ErreurConfig):            # HOTE_GIO_TOTAL explicite exigé (le défaut 400 refusé)
            x30.valider({"NOM": "c", "MODELE": "granite-4.0-h-tiny", "POIDS": "bf16", "MTP_K": 0, "RETENTION": 0})

    def test_place(self):
        g2, l2 = x30.place_memoire(cfg()), x30.place_memoire(cfg(MODELE="lfm2-8b-a1b"))
        self.assertTrue(g2["tient"] and l2["tient"])
        self.assertAlmostEqual(g2["consomme_gio"], round(x30.CANDIDATS["granite-4.0-h-tiny"]["octets_poids"] / 2**30 + x30.HORS_TORCH_GIO, 2))
        self.assertGreater(g2["cache_gio"], 15)
        self.assertGreater(l2["cache_gio"], 15)
        g1 = x30.place_memoire(cfg(N_INSTANCES=1, MPS=0, ENV_EN_PLUS=""))
        self.assertGreater(g1["cache_gio"], 50)
        self.assertLess(x30.place_memoire(cfg(POIDS="fp8"))["consomme_gio"], g2["consomme_gio"])
        self.assertEqual(g2["activation_gio"], x30.ACTIVATION_CANDIDAT_GIO)

    def test_prerequis(self):
        with tempfile.TemporaryDirectory() as et:
            c = cfg()
            self.assertEqual(x30.prerequis(c, et)[0], "attendre")
            open(os.path.join(et, "candidat-granite-4.0-h-tiny.incompatible"), "w").write("conversion : préfixe trop court")
            self.assertEqual(x30.prerequis(c, et), ("refuse", "candidat granite-4.0-h-tiny indisponible : conversion : préfixe trop court"))
            os.remove(os.path.join(et, "candidat-granite-4.0-h-tiny.incompatible"))
            open(os.path.join(et, "candidat-granite-4.0-h-tiny.fait"), "w").write("x")
            self.assertEqual(x30.prerequis(c, et)[0], "pret")
            self.assertEqual(x30.prerequis(x30.valider({"NOM": "r"}), et)[0], "pret")

    def test_place_reelle_hybride(self):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write("INFO Mamba cache mode is set to 'align' for GraniteMoeHybridForCausalLM by default when prefix caching is enabled\n"
                    "INFO Setting attention block size to 400 tokens to ensure that attention page size is >= mamba page size.\n"
                    "INFO Model loading took 12.95 GiB\n")
        self.addCleanup(os.remove, f.name)
        p = x30.place_reelle(f.name)
        self.assertEqual((p["mamba_cache_mode"], p["bloc_attention"], p["poids_gio"]), ("align", "400", 12.95))


class TestControleTexteAdapte(unittest.TestCase):
    def test_redire_l_operation(self):
        j = x30.reponse_juste
        self.assertTrue(j("5", "2 + 3 = 5", "2 + 3"))
        self.assertTrue(j("42", "7 x 6 = 42.", "7 × 6"))
        self.assertTrue(j("42", "7×6=42", "7 × 6"))
        self.assertTrue(j("6", "10 - 4 = 6", "10 - 4"))
        self.assertTrue(j("5", "5", "2 + 3"))
        # rien d'autre en plus : une autre opération, un autre résultat, du texte
        self.assertFalse(j("5", "2 + 4 = 5", "2 + 3"))
        self.assertFalse(j("5", "2 + 3 = 6", "2 + 3"))
        self.assertFalse(j("5", "2 + 3 = 5 du charabia", "2 + 3"))
        self.assertFalse(j("5", "1 + 4 = 5", "2 + 3"))
        # sans énoncé (le 26B) : la règle de toujours
        self.assertFalse(j("5", "2 + 3 = 5"))
        self.assertEqual(set(x30.ENONCES), {n for n, _, a in x30.CONTROLES_TEXTE if re.fullmatch(r"\d+", a)})


def balayer_isole(tmp):
    """balayer.py sur un atelier vide (son dossier, ses grilles, ses résultats)."""
    import importlib
    import balayer
    importlib.reload(balayer)
    balayer.SEANCE = tmp
    balayer.AT = os.path.join(tmp, "atelier")
    balayer.GRILLES = os.path.join(balayer.AT, "grilles")
    balayer.RES = os.path.join(balayer.AT, "resultats.jsonl")
    os.makedirs(balayer.GRILLES, exist_ok=True)
    return balayer


class TestGrille(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.b = balayer_isole(self.tmp)
        self.g = self.b.charger_grille(GRILLE)

    def test_grille_valide(self):
        g = self.g
        c = {x["NOM"]: x for x in g["configs"]}
        self.assertEqual(list(c), ["p0-26b-reference", "p0-granite-x2-mps", "p0-lfm2-x2-mps"])
        self.assertTrue(g["attendre_prerequis"])
        self.assertEqual(g["temoin"]["config"], "p0-26b-reference")
        self.assertEqual((g["temoin"]["debit"], g["temoin"]["cloture"]), (535, "si_temps"))
        self.assertTrue(c["p0-26b-reference"]["temoin_seul"])
        self.assertEqual(c["p0-26b-reference"]["MODELE"], "gemma26")
        for n, x in c.items():
            if n == "p0-26b-reference":
                continue
            self.assertIn(x["MODELE"], x30.CANDIDATS)
            self.assertEqual((x["POIDS"], x["MTP_K"], x["RETENTION"], x["HOTE_GIO_TOTAL"]), ("bf16", 0, 0, 0))
            self.assertEqual(x["depart"], int(math.ceil(x30.PORTE0_CRITERE * x30.PORTE0_REFERENCE_PAR_MIN)))   # le critère : 963
            self.assertEqual(x["max_essais"], 2)
            self.assertNotIn("si_tient", x)
            self.assertNotIn("si_marge", x)
            self.assertTrue(x30.place_memoire({k: v for k, v in x.items() if k in x30.CLES})["tient"], n)
            if x["MPS"]:
                self.assertEqual(x["ENV_EN_PLUS"], "VLLM_USE_V2_MODEL_RUNNER=0")   # MPS + runner V2 plante (18/11)
        # deux instances sous MPS (une instance : outillée, testée, pas jouée dans la location commune)
        self.assertEqual([c[n]["N_INSTANCES"] for n in list(c)[1:]], [2, 2])
        self.assertTrue(x30.place_memoire(cfg(N_INSTANCES=1, MPS=0, ENV_EN_PLUS=""))["tient"])
        # la recherche : 963 puis 1 107 s'il tient, 837 s'il sature
        self.assertEqual(x30.suivant([], 963, max_essais=2), 963)
        self.assertEqual(x30.suivant([(963, "tenu")], 963, max_essais=2), 1107)
        self.assertEqual(x30.suivant([(963, "sature")], 963, max_essais=2), 837)
        self.assertIsNone(x30.suivant([(963, "sature"), (837, "tenu")], 963, max_essais=2))

    @staticmethod
    def lignes_de_cout(t, prefixe):
        """(minutes attendues, au pire, coût attendu, au pire) des lignes « … N min X $ » d'un tableau ; chaque coût est
        vérifié au tarif (1,75 $/h)."""
        att = pire = 0.0
        ma_t = mp_t = n = 0
        for l in t.splitlines():
            if not re.match(prefixe + r".*\d+ min\s+(\[[0-9,]+\] )?[0-9,]+ \$$", l):
                continue
            n += 1
            mp, ma, cp, ca = re.search(r"(?:\[(\d+)\] )?(\d+) min\s+(?:\[([0-9,]+)\] )?([0-9,]+) \$$", l).groups()
            ma, ca = int(ma), float(ca.replace(",", "."))
            mp, cp = int(mp or ma), float((cp or str(ca)).replace(",", "."))
            assert abs(ca - ma * 1.75 / 60) <= 0.01 and abs(cp - mp * 1.75 / 60) <= 0.01, l
            att += ca; pire += cp; ma_t += ma; mp_t += mp
        return n, ma_t, mp_t, round(att, 2), round(pire, 2)

    def test_cout_en_tete(self):
        """Le tableau de la grille : la part « porte 0 », ouverture comprise, ≈ 1 h 14 ≈ 2,2 $ (au pire 1 h 34, 2,7 $)."""
        t = open(GRILLE, encoding="utf-8").read()
        n, ma, mp, att, pire = self.lignes_de_cout(t, r"^#")
        self.assertEqual((n, ma, mp), (5, 74, 94))
        self.assertAlmostEqual(att, 2.15, delta=0.03)
        self.assertAlmostEqual(pire, 2.74, delta=0.03)
        self.assertIn("Part « porte 0 » attendue ≈ 1 h 14 ≈ 2,2 $", t)
        self.assertIn("au pire ≈ 1 h 34 ≈ 2,7 $", t)
        self.assertIn("CANDIDATS=granite-4.0-h-tiny,lfm2-8b-a1b", t)
        self.assertIn("porte0-epinglage.sh", t)

    def test_page_commune(self):
        """La page commune (porte 0 puis épinglage, une location) : son tableau au tarif ; attendu 3 h 10 ≈ 5,5 $, 4 h ≈ 7,0 $
        avec la suite T E de l'épinglage (le chiffre accordé par Amir), au pire 4 h 35 ≈ 8,0 $ ; l'atelier fermé à 7 $
        (ARRET_DUR_USD=7 moins 5 min) laisse passer T E E T + T E ; la fin absolue (11,2 $ moins la réserve de 3,1 à 3,7 $)
        tombe après la fermeture de l'atelier et ses 17 min de marges (copie, destruction, incident)."""
        t = open(os.path.join(DEPOT, "pod", "page-depense-porte0-epinglage.md"), encoding="utf-8").read()
        bloc = t.split("```")[1]
        n, ma, mp, att, pire = self.lignes_de_cout(bloc, r"^\d\.|^   ")
        self.assertEqual((n, ma, mp), (9, 190, 275))
        self.assertAlmostEqual(att, 5.55, delta=0.03)
        self.assertAlmostEqual(att + 1.46, 7.0, delta=0.03)
        self.assertAlmostEqual(pire, 8.04, delta=0.03)
        for x in ("Attendu ≈ 3 h 10 ≈ 5,5 $", "≈ 4 h ≈ 7,0 $ avec elle", "≈ 4 h 35 ≈ 8,0 $", "--plafond-seance 11.2", "ARRET_DUR_USD=7",
                  "AUTO_SCRIPT=pod/atelier/porte0-epinglage.sh", "13,42 $"):
            self.assertIn(x, t)
        # l'atelier : ouverture, porte 0, passage, T E E T + T E, tableau (sans l'archive) tient avant la fermeture à 7 $
        travail_te = ma + 50 - 10
        fermeture_min = 7 / 1.75 * 60 - 5
        self.assertLessEqual(travail_te, fermeture_min)
        # la fin absolue après la fermeture de l'atelier et ses marges, pour toute réserve de 3,1 à 3,7 $
        for reserve in (3.1, 3.7):
            fin_abs_min = (11.2 - reserve) / 1.75 * 60
            self.assertGreaterEqual(fin_abs_min - 17, 7 / 1.75 * 60 - 0.5)
        # la grille de l'épinglage, telle que la page la cite
        g = self.b.charger_grille(os.path.join(DEPOT, "pod", "atelier", "grilles", "epinglage-jonction.yaml"))
        self.assertEqual(g["alterne"]["ordre"], ["T", "E", "E", "T"])

    def test_temoin_seul_et_cloture_si_temps(self):
        b = self.b
        import shutil as sh
        sh.copy(GRILLE, os.path.join(b.GRILLES, "001-porte0.yaml"))
        self.assertTrue(b.cloture_si_temps())
        b.ecrire({"type": "temoin", "moment": "ouverture", "config": "p0-26b-reference", "t": 1})
        b.ecrire({"type": "essai", "config": "p0-granite-x2-mps", "t": 2})
        self.assertEqual(b.reserve_cloture_s(), 0)        # rien de réservé : joué seulement s'il reste le temps
        # temoin_seul : jamais en recherche ; une grille sans lui garde la réserve d'avant
        g2 = os.path.join(self.tmp, "g2.yaml")
        open(g2, "w").write("nom: g2\nconfigs:\n  - {NOM: a, temoin_seul: oui}\n")
        with self.assertRaises(x30.ErreurConfig):
            b.charger_grille(g2)
        open(g2, "w").write("nom: g2\ntemoin: {config: a, debit: 100, cloture: parfois}\nconfigs:\n  - {NOM: a}\n")
        with self.assertRaises(x30.ErreurConfig):
            b.charger_grille(g2)

    def test_attente_des_candidats_puis_refus_si_job_mort(self):
        """attendre_prerequis : le balayage attend les candidats en cours d'installation ; un job mort sans marque les fait
        refuser (jamais une attente sans fin)."""
        b = self.b
        import shutil as sh
        sh.copy(GRILLE, os.path.join(b.GRILLES, "001-porte0.yaml"))
        et = os.path.join(self.tmp, "etapes")
        os.makedirs(et)
        open(os.path.join(et, "candidats.liste"), "w").write("granite-4.0-h-tiny lfm2-8b-a1b\n")
        open(os.path.join(et, "candidats.pid"), "w").write("999999\n")       # un pid mort
        joues, dits = [], []
        b.jouer_config = lambda gnom, g, cfg: joues.append(cfg["NOM"]) or "fini"
        b.reste_utile_s = lambda: 10**6
        b.dire = lambda *a: dits.append(" ".join(map(str, a)))
        r = b._tourner(False, False)
        self.assertEqual(r, "fini")
        self.assertEqual(joues, [])                                          # ni le témoin seul, ni un candidat sans installation
        self.assertEqual(b.etat_config("p0-26b-reference"), "saute")
        for n in ("p0-granite-x2-mps", "p0-lfm2-x2-mps"):
            self.assertEqual(b.etat_config(n), "refuse")
            self.assertIn("installation interrompue", open(os.path.join(b.AT, "balayage", n, "raison")).read())

    def test_candidat_pret_joue(self):
        b = self.b
        import shutil as sh
        sh.copy(GRILLE, os.path.join(b.GRILLES, "001-porte0.yaml"))
        et = os.path.join(self.tmp, "etapes")
        os.makedirs(et)
        open(os.path.join(et, "candidat-granite-4.0-h-tiny.fait"), "w").write("x")
        open(os.path.join(et, "candidat-lfm2-8b-a1b.incompatible"), "w").write("préfixe trop court")
        joues = []
        b.jouer_config = lambda gnom, g, cfg: joues.append(cfg["NOM"]) or "fini"
        b.reste_utile_s = lambda: 10**6
        b.dire = lambda *a: None
        self.assertEqual(b._tourner(False, False), "fini")
        self.assertEqual(joues, ["p0-granite-x2-mps"])
        self.assertEqual(b.etat_config("p0-lfm2-x2-mps"), "refuse")


def essai_ligne(config, debit, etat, modele="granite-4.0-h-tiny", temoin=None, poids="bf16"):
    return {"type": "essai", "config": config, "debit": debit, "etat": etat, "modele": modele, "temoin": temoin, "poids": poids,
            "n": 2, "mps": 1, "mode": "moteur", "id": f"{config}-{debit}" + (f"-temoin-{temoin}" if temoin else "")}


class TestVerdictPorte0(unittest.TestCase):
    def v(self, *essais):
        return x30.verdict_porte0(list(essais))

    def test_passe(self):
        r = self.v(essai_ligne("p0-26b-reference", 535, "tenu", "gemma26", "ouverture", "fp8"),
                   essai_ligne("g", 963, "tenu"), essai_ligne("g", 1107, "sature"))
        c = r["candidats"][0]
        self.assertEqual((c["verdict"], c["tenu_par_min"], c["rapport_26b"], r["porte"]), ("passe", 963, 1.8, "ouverte"))
        self.assertIn("tient son débit", r["temoin_26b"]["note"])

    def test_echoue_et_indecis_bf16(self):
        r = self.v(essai_ligne("g", 963, "sature"), essai_ligne("g", 837, "sature"))
        self.assertEqual((r["candidats"][0]["verdict"], r["porte"]), ("echoue", "fermée"))
        r = self.v(essai_ligne("g", 963, "sature"), essai_ligne("g", 837, "tenu"))
        self.assertEqual((r["candidats"][0]["verdict"], r["porte"]), ("indecis_bf16", "indécise"))      # ×1,56 en BF16
        r = self.v(essai_ligne("g", 963, "sature", poids="fp8"), essai_ligne("g", 837, "tenu", poids="fp8"))
        self.assertEqual(r["candidats"][0]["verdict"], "echoue")                                          # en FP8 : échec
        r = self.v(essai_ligne("g", 963, "chauffe_insuffisante"))
        self.assertEqual(r["candidats"][0]["verdict"], "indecis")

    def test_machine_lente_dite_et_sans_candidat(self):
        r = self.v(essai_ligne("p0-26b-reference", 535, "sature", "gemma26", "ouverture", "fp8"), essai_ligne("g", 963, "tenu"))
        self.assertIn("plus lente", r["temoin_26b"]["note"])
        self.assertIsNone(self.v(essai_ligne("r", 535, "tenu", "gemma26")))
        t = x30.texte_resume({"lignes": [], "base": None, "provisoire": None, "abab": [], "aa": [], "temoins": [],
                              "robots": {"total_usd": 0, "plafond_usd": 0}, "conclusion": {"texte": "x", "avertissement": "y"},
                              "porte0": self.v(essai_ligne("g", 963, "tenu"), essai_ligne("g", 1107, "tenu"))})
        self.assertIn("PORTE 0 : OUVERTE", t)
        self.assertIn("au moins 1107/min", t)


class TestRelectureSol(unittest.TestCase):
    """La relecture de Sol de la page commune (20/11, banc/relecture-page-porte0-epinglage-sol-20-11.md) : les bloquants."""

    def ok(self):
        return TestRecoupement.manifeste_ok(None)

    def test_reponses_exigees_au_recoupement(self):
        rc = {"echantillon": 40, "rendus_identiques": 40, "jetons_identiques": 40, "reponses_identiques": 0}
        r = x30.controle_conversion(self.ok(), rc)
        self.assertFalse(r["ok"])
        self.assertTrue(any("0 réponses" in x for x in r["raisons"]), r["raisons"])
        self.assertFalse(x30.controle_conversion(self.ok(), {k: v for k, v in rc.items() if k != "reponses_identiques"})["ok"])
        self.assertTrue(x30.controle_conversion(self.ok(), {**rc, "reponses_identiques": 40})["ok"])

    def test_temoin_sature_pas_d_echec(self):
        t26 = essai_ligne("p0-26b-reference", 535, "sature", "gemma26", "ouverture", "fp8")
        r = x30.verdict_porte0([t26, essai_ligne("g", 963, "sature"), essai_ligne("g", 837, "sature")])
        self.assertEqual((r["candidats"][0]["verdict"], r["porte"]), ("indecis_machine", "indécise"))
        r = x30.verdict_porte0([t26, essai_ligne("g", 963, "sature", poids="fp8"), essai_ligne("g", 837, "tenu", poids="fp8")])
        self.assertEqual(r["candidats"][0]["verdict"], "indecis_machine")
        r = x30.verdict_porte0([t26, essai_ligne("g", 963, "tenu")])
        self.assertEqual(r["candidats"][0]["verdict"], "passe")          # une machine plus lente n'invalide pas un passe

    def test_fin_machine_arrete_les_candidats(self):
        t = open(os.path.join(DEPOT, "charge", "pod", "fin_machine.sh")).read()
        self.assertIn("seance/etapes/candidats.pid", t)

    def enchainer(self, code_tourner, etats):
        """pod/atelier/porte0-epinglage.sh avec un faux balayer.py (il note ses appels, rend code_tourner)."""
        import subprocess
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        at = os.path.join(tmp, "seance", "atelier")
        os.makedirs(os.path.join(at, "grilles"))
        for n, e in etats.items():
            os.makedirs(os.path.join(at, "balayage", n))
            open(os.path.join(at, "balayage", n, "etat"), "w").write(e + "\n")
        faux = os.path.join(tmp, "faux_balayer.py")
        appels = os.path.join(tmp, "appels.txt")
        open(faux, "w").write("import sys\nopen(%r, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                              "sys.exit(%d if sys.argv[1] == 'tourner' else 0)\n" % (appels, code_tourner))
        env = {**os.environ, "W": tmp, "SEANCE": os.path.join(tmp, "seance"), "VTAU": os.path.dirname(os.path.dirname(sys.executable)),
               "BALAYER_PY": faux, "PYTHONPATH": DEPOT}
        p = subprocess.run(["bash", os.path.join(DEPOT, "pod", "atelier", "porte0-epinglage.sh")], env=env, capture_output=True, text=True,
                           timeout=60)
        return p.returncode, (open(appels).read() if os.path.exists(appels) else "")

    def test_epinglage_seulement_apres_une_porte0_finie(self):
        closes = {"p0-26b-reference": "saute", "p0-granite-x2-mps": "fini", "p0-lfm2-x2-mps": "refuse"}
        code, a = self.enchainer(3, closes)                                 # verrou refusé : le balayage rend 3
        self.assertEqual(code, 3)
        self.assertNotIn("epinglage-jonction", a)
        code, a = self.enchainer(0, {**closes, "p0-lfm2-x2-mps": ""})       # une configuration encore ouverte
        self.assertEqual(code, 3)
        self.assertNotIn("epinglage-jonction", a)
        code, a = self.enchainer(0, closes)                                 # finie : l'épinglage ajouté, joué, tableau
        self.assertEqual(code, 0)
        self.assertIn("ajouter " + os.path.join(DEPOT, "pod", "atelier", "grilles", "epinglage-jonction.yaml"), a)
        self.assertEqual(a.splitlines()[-1], "tableau")

    def test_reprise_de_l_epinglage_avec_ses_durees(self):
        """(seconde relecture de Sol) une RELANCE après une interruption entre l'ajout de l'épinglage et sa clôture : le premier
        « balayer.py tourner » du script (sans aucune variable de durée) rejoue l'épinglage ; ses essais ont quand même la
        chauffe de 360 s (fixe) et la fenêtre de 300 s, et l'environnement d'avant est rendu ensuite."""
        from charge import jonction_essai as je
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        b = balayer_isole(tmp)
        import shutil as sh
        sh.copy(GRILLE, os.path.join(b.GRILLES, "001-porte0-moonshot.yaml"))
        sh.copy(os.path.join(DEPOT, "pod", "atelier", "grilles", "epinglage-jonction.yaml"), os.path.join(b.GRILLES, "002-epinglage-jonction.yaml"))
        for n, e in {"p0-26b-reference": "saute", "p0-granite-x2-mps": "fini", "p0-lfm2-x2-mps": "fini"}.items():
            b.marquer_config(n, e)
        vu, ancien = [], je._jouer
        self.addCleanup(setattr, je, "_jouer", ancien)
        je._jouer = lambda gnom, g, bb, rejeu=None: vu.append((gnom, {k: os.environ.get(k) for k in je.DUREES_ESSAI})) or "fini"
        avant = {k: os.environ.pop(k, None) for k in je.DUREES_ESSAI}      # la relance : aucune durée dans l'environnement
        self.addCleanup(lambda: [os.environ.__setitem__(k, v) for k, v in avant.items() if v is not None])
        b.reste_utile_s = lambda: 10 ** 6
        b.dire = lambda *a: None
        self.assertEqual(b._tourner(False, False), "fini")
        self.assertEqual(vu, [("002-epinglage-jonction.yaml", {"X30_MOTEUR_CHAUFFE_S": "360", "X30_MOTEUR_CHAUFFE_MAX_S": "360",
                                                                "X30_MOTEUR_FENETRE_S": "300"})])
        self.assertEqual({k: os.environ.get(k) for k in je.DUREES_ESSAI}, {k: None for k in je.DUREES_ESSAI})   # rendu
        # rendu aussi après une exception, et une valeur d'avant restaurée telle quelle
        os.environ["X30_MOTEUR_FENETRE_S"] = "150"
        je._jouer = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("panne"))
        with self.assertRaises(RuntimeError):
            je.jouer("g", {}, type("B", (), {"dire": staticmethod(lambda *a: None)}))
        self.assertEqual(os.environ.pop("X30_MOTEUR_FENETRE_S"), "150")
        self.assertNotIn("X30_MOTEUR_CHAUFFE_S", os.environ)
        # le script d'enchaînement ne pose plus aucune durée
        t = open(os.path.join(DEPOT, "pod", "atelier", "porte0-epinglage.sh")).read()
        self.assertNotIn("X30_MOTEUR_CHAUFFE_S=", t)

    def test_page_engagement_residuel_et_credit(self):
        t = open(os.path.join(DEPOT, "pod", "page-depense-porte0-epinglage.md"), encoding="utf-8").read()
        self.assertIn("engagement résiduel", t)
        self.assertNotIn("a fortiori", t)
        self.assertNotIn("borne basse", t)
        self.assertIn("sm()", t)                                           # les commandes du § 6 en fonction (zsh)
        # le plafond tout compris (disque arrêté 48 h compris) tient dans le crédit, et ce qui reste paie au moins deux jours
        # de disque arrêté de plus (0,8 $ par jour) : le temps pour l'orchestrateur de récupérer l'archive à la main
        self.assertLessEqual(11.2, 13.42)
        self.assertGreaterEqual((13.42 - 11.2) / 0.8, 2.0)
        self.assertIn("≈ 2,7 jours", t)


if __name__ == "__main__":
    unittest.main()
