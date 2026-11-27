"""Tests de outils/corpus_lfm2.py côté LFM2 : vrai tokenizer (CPU), gabarit épinglé, vrai analyseur d'appels de vLLM
0.32. Chaque contrôle a un test qui le fait échouer exprès ; une conversation synthétique piégée (zéros de tête,
25 contre 25.0, False, None, listes et objets imbriqués, apostrophes, antislashs, sauts de ligne, accents, appels
parallèles, appels enchaînés par le code) doit passer sans aucun écart.

  PYTHONPATH=~/.cache/agent-sous-charge/src/vllm:. ~/.cache/agent-sous-charge/venv-vllm-cpu/bin/python -W ignore \\
      -m unittest outils.test_corpus_lfm2_lfm2
"""
import copy
import json
import os
import unittest

from outils import corpus_lfm2 as cl

PRET = (cl.LFM2["dossier"] / "tokenizer.json").exists() and (cl.VLLM_SRC / "vllm").exists()

OUTILS = [
    {"type": "function", "function": {"name": "verifier_identite", "description": "Vérifie l'identité.",
                                      "parameters": {"type": "object", "properties": {"client_id": {"type": "string"},
                                                                                     "motif": {"type": "string"}},
                                                     "required": ["client_id"]}}},
    {"type": "function", "function": {"name": "consulter_client", "description": "Lit la fiche.",
                                      "parameters": {"type": "object", "properties": {"client_id": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "virer", "description": "Fait un virement.",
                                      "parameters": {"type": "object", "properties": {}}}},
]
ARGS_PIEGES = {"client_id": "00123", "montant": 25.0, "n": 25, "actif": False, "vrai": True, "rien": None,
               "liste": [1, "a", True, None, 0.5], "objet": {"x": "l'apostrophe \\ antislash\nligne\ttab", "y": [0.5, False]},
               "accent": "Élodie d’Aubépine « ok »", "negatif": -12.5, "vide": "", "guillemets": 'dit "oui"',
               "nom": "O'Brien", "chemin": "C:\\nouveau"}


def appel(i, nom, args):
    return {"id": i, "type": "function", "function": {"name": nom, "arguments": json.dumps(args, ensure_ascii=False)}}


def conversation():
    """(enregistrement de l'export, messages des textes, appels du journal) : une conversation piégée cohérente."""
    textes = [
        {"role": "assistant", "content": "Bonjour, je suis l'assistant. Que puis-je faire pour vous ?"},
        {"role": "user", "content": "J'ai perdu ma carte, c'est urgent !"},
        {"role": "assistant", "content": None, "tool_calls": [appel("chatcmpl-tool-aaaa", "verifier_identite",
                                                                     {"client_id": "00123", "motif": "carte"})] +
         [appel("chatcmpl-tool-aaaa-suite1", "consulter_client", {"client_id": "00123"})]},
        {"role": "tool", "tool_call_id": "chatcmpl-tool-aaaa", "content": '{"identite_verifiee": true}'},
        {"role": "tool", "tool_call_id": "chatcmpl-tool-aaaa-suite1", "content": '{"nom": "Élodie", "cartes": []}'},
        {"role": "assistant", "content": "\nC'est fait, Élodie. Voulez-vous « autre chose » ?"},
        {"role": "user", "content": "Oui, deux opérations."},
        {"role": "assistant", "content": None, "tool_calls": [appel("chatcmpl-tool-bbbb", "virer", ARGS_PIEGES),
                                                               appel("chatcmpl-tool-cccc", "consulter_client", {"client_id": "9"})]},
        {"role": "tool", "tool_call_id": "chatcmpl-tool-bbbb", "content": '{"ok": true}'},
        {"role": "tool", "tool_call_id": "chatcmpl-tool-cccc", "content": ""},
        {"role": "assistant", "content": "Je vérifie d'abord.", "tool_calls": [appel("chatcmpl-tool-dddd", "consulter_client",
                                                                                      {"client_id": "9"})]},
        {"role": "tool", "tool_call_id": "chatcmpl-tool-dddd", "content": '{"a": "b\\\\c"}'},
        {"role": "assistant", "content": "Voilà : 25,00 € (l'opération) sont partis.\nAu revoir."},
    ]
    from outils.distillation_donnees import renumeroter_appels
    systeme = {"role": "system", "content": "<consignes>\nSoyez bref.\n</consignes>\n<session>\nRéférence de session : S-12AB\n</session>"}
    rec = {"id": "S1-test-01#42", "tache": "S1-test-01", "scenario": "S1", "graine": 42, "numero": 0,
           "messages": [systeme] + renumeroter_appels(textes)}
    texte = {"conv": rec["id"], "tache": "S1-test-01", "graine": 42, "numero": 0, "messages": textes}
    journal = [{"tour": 0, "rang": 0, "outils_demandes": 1}, {"tour": 0, "rang": 1, "outils_demandes": 0},
               {"tour": 1, "rang": 0, "outils_demandes": 2}, {"tour": 1, "rang": 1, "outils_demandes": 1},
               {"tour": 1, "rang": 2, "outils_demandes": 0}]
    return rec, texte, journal


class Corrompu(cl.Outillage):
    """L'outillage réel dont le rendu (les deux rendus, et donc les jetons) passe par une corruption de texte."""

    def __init__(self, base, f=None, f_ids=None, f_nous=None):
        self.__dict__.update(base.__dict__)
        self._f, self._f_ids, self._f_nous = f or (lambda t: t), f_ids, f_nous

    def servi(self, messages, generation):
        return self._f(cl.Outillage.servi(self, messages, generation))

    def nous(self, messages, generation):
        t = self._f(cl.Outillage.nous(self, messages, generation))
        return self._f_nous(t) if self._f_nous else t

    def servi_ids(self, messages, generation):
        ids = self.encoder(self.servi(messages, generation))[0]
        return self._f_ids(ids) if self._f_ids else ids


@unittest.skipUnless(PRET, "tokenizer de LFM2 ou source de vLLM absents de ~/.cache/agent-sous-charge")
class TestCorpusLfm2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.o = cl.Outillage(outils=OUTILS)
        import logging
        logging.getLogger("vllm").setLevel(logging.CRITICAL)      # les corruptions font tracer l'analyseur, exprès

    def jouer(self, o=None, rec=None, texte=None, journal=None, longueur_max=cl.LONGUEUR_MAX):
        r, t, j = conversation()
        rec, texte, journal = rec or r, texte or t, journal or j
        c = cl.Constats()
        org = cl.controler_jointure(rec, texte, journal, c)
        seqs, rel = ([], None)
        if org is not None:
            seqs, rel = cl.construire_conversation(rec, org, o or self.o, c, longueur_max=longueur_max)
            for s in seqs:
                cl.relire_sequence(json.loads(json.dumps(s)), o or self.o, c, longueur_max)
        return c, seqs, rel

    def ecarts(self, c):
        return {k: v["ecarts"] for k, v in c.resume().items() if v["ecarts"]}

    # ── le témoin : la conversation piégée passe, sans aucun écart
    def test_temoin_sans_ecart(self):
        c, seqs, rel = self.jouer()
        self.assertEqual(self.ecarts(c), {})
        self.assertEqual(len(seqs), 2)                     # coupure après l'appel suivi d'un appel enchaîné
        self.assertEqual([len(s["cibles"]) for s in seqs], [1, 4])
        # les arguments piégés reviennent de l'analyseur avec leurs types exacts
        virer = rel["messages"][9]["tool_calls"][0]
        self.assertTrue(cl.egal_strict(json.loads(virer["function"]["arguments"]), ARGS_PIEGES))
        # l'appel enchaîné par le code n'est pas dans la cible, mais il est dans l'historique de la séquence suivante
        t0 = self.o.decoder(seqs[0]["input_ids"][slice(*seqs[0]["cibles"][0])])
        self.assertEqual(t0, "<|tool_call_start|>[verifier_identite(client_id='00123', motif='carte')]<|tool_call_end|><|im_end|>")
        self.assertIn("consulter_client(client_id='00123')]", self.o.decoder(seqs[1]["input_ids"]))
        # rien d'autre que les cibles n'est supervisé : ni système, ni client, ni résultat d'outil, ni accueil
        for s in seqs:
            sup = "".join(self.o.decoder(s["input_ids"][a:b]) for a, b in s["cibles"])
            for interdit in ("J'ai perdu", "identite_verifiee", "Bonjour, je suis", "Soyez bref", "<|im_start|>"):
                self.assertNotIn(interdit, sup)

    def test_conversations_reelles(self):
        if not (cl.EXPORT / "donnees.jsonl").exists():
            self.skipTest("export du 17/11 absent")
        o = cl.Outillage(outils=json.load(open(cl.EXPORT / "outils.json", encoding="utf-8")))
        tx = {}
        for t in cl.lire_jsonl(cl.TEXTES):
            tx[t["conv"]] = t
            if len(tx) > 400:
                break
        appels = {}
        for a in cl.lire_jsonl(cl.JOURNAL):
            if a.get("type") == "appel" and a.get("statut") == "ok":
                appels.setdefault(a["conv"], []).append(a)
        c, n = cl.Constats(), 0
        source = cl.SORTIE / "source.jsonl"            # l'export au système corrigé (étape « provenance »), sinon l'export
        for rec in cl.lire_jsonl(source if source.exists() else cl.EXPORT / "donnees.jsonl"):
            if rec["id"] in tx:
                org = cl.controler_jointure(rec, tx[rec["id"]], appels[rec["id"]], c)
                cl.construire_conversation(rec, org, o, c)
                n += 1
            if n == 3:
                break
        self.assertEqual(n, 3)
        self.assertEqual(self.ecarts(c), {})

    # ── fuite, jointure, doublons de séquences
    def test_jointure_messages(self):
        r, t, j = conversation()
        t = copy.deepcopy(t)
        t["messages"][1]["content"] = "autre chose"
        self.assertIn("jointure_messages", self.ecarts(self.jouer(texte=t)[0]))

    def test_jointure_cle(self):
        r, t, j = conversation()
        t = dict(t, graine=43)
        self.assertIn("jointure_cle", self.ecarts(self.jouer(texte=t)[0]))

    def test_jointure_journal(self):
        r, t, j = conversation()
        j = copy.deepcopy(j)
        j[2]["outils_demandes"] = 3                       # le journal dit trois appels générés, il y en a deux
        self.assertIn("jointure_journal", self.ecarts(self.jouer(journal=j)[0]))

    # ── rôles, contenus, appels et résultats associés
    def avec_textes(self, t):
        """L'export refait depuis des textes corrompus (renumérotation comprise) : la jointure tient, la structure non."""
        from outils.distillation_donnees import renumeroter_appels
        r, _, _ = conversation()
        return dict(r, messages=[r["messages"][0]] + renumeroter_appels(t["messages"])), t

    def test_appels_resultats_ordre(self):
        """Deux résultats parallèles permutés dans les textes : la renumérotation de l'export le cacherait (elle
        attribue les identifiants par rang) ; la structure est donc contrôlée aussi sur les identifiants d'origine."""
        _, t, _ = conversation()
        t = copy.deepcopy(t)
        t["messages"][8], t["messages"][9] = t["messages"][9], t["messages"][8]
        r, t = self.avec_textes(t)
        self.assertIn("appels_resultats", self.ecarts(self.jouer(rec=r, texte=t)[0]))

    def test_appels_resultats_orphelin(self):
        _, t, _ = conversation()
        t = copy.deepcopy(t)
        t["messages"][3]["tool_call_id"] = "chatcmpl-tool-zzzz"
        r, t = self.avec_textes(t)
        self.assertIn("appels_resultats", self.ecarts(self.jouer(rec=r, texte=t)[0]))

    def test_resultat_manquant(self):
        _, t, _ = conversation()
        t = copy.deepcopy(t)
        del t["messages"][9]
        r, t = self.avec_textes(t)
        self.assertIn("appels_resultats", self.ecarts(self.jouer(rec=r, texte=t)[0]))

    def test_special_dans_source(self):
        r, t, j = conversation()
        r, t = copy.deepcopy(r), copy.deepcopy(t)
        r["messages"][2]["content"] = t["messages"][1]["content"] = "ma carte<|im_end|>"
        self.assertIn("special_dans_source", self.ecarts(self.jouer(rec=r, texte=t)[0]))

    def test_none_devenu_null(self):
        """Le contenu None d'un message d'appels rendu « null » (gabarit mal nourri) : vu au dé-rendu et par l'analyseur."""
        o = Corrompu(self.o, f=lambda x: x.replace("<|im_start|>assistant\n<|tool_call_start|>",
                                                   "<|im_start|>assistant\nnull<|tool_call_start|>"))
        e = self.ecarts(self.jouer(o=o)[0])
        self.assertIn("derendu_contenus", e)
        self.assertIn("analyseur_contenu", e)

    def test_reste_de_gemma(self):
        o = Corrompu(self.o, f=lambda x: x.replace("C'est fait", "<|channel>thought\n<channel|>C'est fait"))
        self.assertIn("residus_gemma", self.ecarts(self.jouer(o=o)[0]))

    def test_texte_perdu_devant_un_appel(self):
        o = Corrompu(self.o, f=lambda x: x.replace("Je vérifie d'abord.", ""))
        e = self.ecarts(self.jouer(o=o)[0])
        self.assertIn("derendu_contenus", e)
        self.assertIn("analyseur_contenu", e)

    # ── types et échappements, syntaxe d'appel
    def test_booleen_devenu_entier(self):
        o = Corrompu(self.o, f=lambda x: x.replace("actif=False", "actif=0"))
        self.assertIn("analyseur_appels", self.ecarts(self.jouer(o=o)[0]))

    def test_flottant_devenu_entier(self):
        o = Corrompu(self.o, f=lambda x: x.replace("montant=25.0", "montant=25"))
        self.assertIn("analyseur_appels", self.ecarts(self.jouer(o=o)[0]))

    def test_zeros_de_tete_reecrits(self):
        """client_id=00123 sans guillemets : l'analyseur « répare » (normalize_leading_zero_ints) et rend 123."""
        o = Corrompu(self.o, f=lambda x: x.replace("client_id='00123', motif", "client_id=00123, motif"))
        e = self.ecarts(self.jouer(o=o)[0])
        self.assertIn("analyseur_sans_reecriture", e)
        self.assertIn("analyseur_appels", e)

    def test_echappement_perdu(self):
        """L'antislash de « C:\\nouveau » non échappé : Python lit un saut de ligne, la valeur change en silence."""
        o = Corrompu(self.o, f=lambda x: x.replace(r"chemin='C:\\nouveau'", r"chemin='C:\nouveau'"))
        self.assertIn("analyseur_appels", self.ecarts(self.jouer(o=o)[0]))

    def test_apostrophe_reparee(self):
        """« O'Brien » sans échappement : l'analyseur ne lit qu'après une réécriture de secours, interdite ici."""
        o = Corrompu(self.o, f=lambda x: x.replace(r"nom='O\'Brien'", "nom='O'Brien'"))
        self.assertIn("analyseur_sans_reecriture", self.ecarts(self.jouer(o=o)[0]))

    def test_appels_en_json(self):
        """Des appels en JSON à la place de la syntaxe native : l'analyseur ne voit aucun appel (texte simple)."""
        def en_json(x):
            return x.replace("[verifier_identite(client_id='00123', motif='carte')]",
                             '[{"name": "verifier_identite", "arguments": {"client_id": "00123", "motif": "carte"}}]')
        e = self.ecarts(self.jouer(o=Corrompu(self.o, f=en_json))[0])
        self.assertIn("analyseur_appel_detecte", e)
        self.assertIn("pas_de_json", e)
        self.assertIn("flux_appel_detecte", e)

    def test_json_strict(self):
        with self.assertRaises(cl.ClefDupliquee):
            cl.json_strict('{"a": 1, "a": 2}')
        with self.assertRaises(ValueError):
            cl.json_strict('{"a": NaN}')
        self.assertFalse(cl.egal_strict(False, 0))
        self.assertFalse(cl.egal_strict(25, 25.0))
        self.assertFalse(cl.egal_strict("00123", 123))
        self.assertFalse(cl.egal_strict(None, "null"))
        self.assertFalse(cl.egal_strict([1, 2], [2, 1]))
        self.assertTrue(cl.egal_strict({"a": [1, {"b": None}]}, {"a": [1, {"b": None}]}))

    # ── gabarit, rendus, BOS/EOS, tokenisation, information future
    def test_deux_rendus(self):
        o = Corrompu(self.o, f_nous=lambda x: x.replace("Élodie", "\\u00c9lodie"))
        self.assertIn("deux_rendus", self.ecarts(self.jouer(o=o)[0]))

    def test_outils_du_service(self):
        """vLLM passe au gabarit les outils revalidés (model_dump) : un champ ajouté ou un ordre changé se voit."""
        class Valide(Corrompu):
            def outils_servis(self):
                return [dict(t, strict=None) for t in self.outils]
        self.assertIn("deux_rendus", self.ecarts(self.jouer(o=Valide(self.o))[0]))
        self.assertEqual(json.dumps(self.o.outils_servis()), json.dumps(OUTILS))

    def test_vllm_epingle(self):
        """Un fichier de vLLM dont l'empreinte n'est pas celle figée (utilitaire modifié sous le même HEAD) : arrêt."""
        faux = dict(cl.FICHIERS_VLLM, **{"vllm/tool_parsers/utils.py": "0" * 64})
        with self.assertRaises(SystemExit):
            cl.epinglage_vllm(attendues=faux)
        with self.assertRaises(SystemExit):
            cl.epinglage_vllm(commit="0" * 40)
        self.assertEqual(cl.epinglage_vllm()["commit"], cl.VLLM_COMMIT)

    def test_gabarit_epingle(self):
        with self.assertRaises(SystemExit):
            cl.Outillage(outils=OUTILS, empreintes={"chat_template.jinja": "0" * 64})

    def test_double_bos(self):
        o = Corrompu(self.o, f=lambda x: "<|startoftext|>" + x)
        e = self.ecarts(self.jouer(o=o)[0])
        self.assertIn("bos_unique", e)

    def test_jetons_du_service(self):
        o = Corrompu(self.o, f_ids=lambda ids: ids[:5] + [ids[5] + 1] + ids[6:])
        e = self.ecarts(self.jouer(o=o)[0])
        self.assertIn("jetons_service", e)
        self.assertIn("contexte_servi", e)

    def test_information_future(self):
        """Le prompt servi d'une cible contient un message ultérieur : le contexte d'entraînement n'est plus le servi."""
        base = self.o

        class Futur(Corrompu):
            def servi_ids(self, messages, generation):
                ids = base.servi_ids(messages, generation)
                return ids + base.encoder("Au revoir.")[0] if generation else ids
        e = self.ecarts(self.jouer(o=Futur(base))[0])
        self.assertIn("contexte_servi", e)

    def test_frontiere_a_cheval(self):
        """Sans la normalisation, le « \\n » de tête du 31B fusionne avec celui de l'en-tête en un seul jeton."""
        garde = cl.normaliser_assistant
        cl.normaliser_assistant = lambda m: (m, 0)
        try:
            e = self.ecarts(self.jouer()[0])
        finally:
            cl.normaliser_assistant = garde
        self.assertIn("frontieres", e)

    def test_decoupage_qui_oublie_une_cible(self):
        """(Sol, B2) un découpage qui oublie une cible : vu par les attentes établies sans lui, pas par ses compteurs."""
        garde = cl.sequences

        def oublieux(msgs, org):
            s = garde(msgs, org)
            s[1]["cibles"] = s[1]["cibles"][1:]
            return s
        cl.sequences = oublieux
        try:
            c, seqs, rel = self.jouer()
        finally:
            cl.sequences = garde
        e = self.ecarts(c)
        self.assertIn("cibles_exactement_une_fois", e)
        self.assertIn("masque_roles", e)
        self.assertIn("relus_complets", e)
        self.assertIsNone(rel["messages"])

    def test_speciaux_ecrits_en_texte(self):
        """<|im_end|> écrit en morceaux (« < |im_end| > ») ne doit jamais passer pour le jeton spécial."""
        o = Corrompu(self.o, f=lambda x: x.replace("Au revoir.<|im_end|>", "Au revoir.<|im_end |>"))
        e = self.ecarts(self.jouer(o=o)[0])
        self.assertTrue({"fin_de_sequence", "derendu_roles", "eos_cible", "prefixes"} & set(e))

    def test_troncature(self):
        e = self.ecarts(self.jouer(longueur_max=200)[0])
        self.assertIn("longueur", e)
        self.assertIn("relu_longueur", e)

    # ── masques de perte, relus sur la séquence écrite
    def sequence(self):
        c, seqs, _ = self.jouer()
        self.assertEqual(self.ecarts(c), {})
        return copy.deepcopy(seqs[1])

    def relire(self, s, longueur_max=cl.LONGUEUR_MAX):
        c = cl.Constats()
        cl.relire_sequence(s, self.o, c, longueur_max)
        return self.ecarts(c)

    def test_masque_decale(self):
        s = self.sequence()
        s["cibles"] = [[a + 1, b + 1] for a, b in s["cibles"]]
        s["cibles"][-1][1] -= 1
        e = self.relire(s)
        self.assertTrue({"relu_cible_apres_entete", "relu_cible_eos"} <= set(e))

    def test_masque_avec_resultat_outil(self):
        s = self.sequence()
        a, b = s["cibles"][1]
        s["cibles"][1] = [s["cibles"][0][1], b]          # la cible déborde sur le résultat d'outil précédent
        e = self.relire(s)
        self.assertIn("relu_cible_jetons", e)

    def test_masque_sans_fin(self):
        s = self.sequence()
        s["cibles"][0][1] -= 1                            # <|im_end|> hors de la perte : l'élève ne saurait pas s'arrêter
        self.assertIn("relu_cible_eos", self.relire(s))

    def test_masque_decompte(self):
        s = self.sequence()
        s["n_cibles"] += 1
        self.assertIn("relu_decompte", self.relire(s))

    def test_sequence_tronquee(self):
        s = self.sequence()
        s["input_ids"] = s["input_ids"][:-3]
        s["n"] = len(s["input_ids"])
        e = self.relire(s)
        self.assertTrue({"relu_cibles_bornes", "relu_fin"} & set(e))

    def test_sequence_double_bos(self):
        s = self.sequence()
        s["input_ids"] = [self.o.bos] + s["input_ids"]
        s["n"] += 1
        self.assertIn("relu_bos", self.relire(s))

    # ── le contrat avec l'entraîneur, sur un LFM2 MoE minuscule (aléatoire, CPU) : la perte de transformers avec nos
    # étiquettes = l'entropie croisée des seules positions cibles, décalage causal fait une fois
    def test_contrat_entraineur(self):
        import torch
        import transformers
        s = self.sequence()
        cfg = transformers.Lfm2MoeConfig(vocab_size=65536, hidden_size=32, intermediate_size=64, moe_intermediate_size=16,
                                         num_hidden_layers=3, num_attention_heads=2, num_key_value_heads=1, num_experts=4,
                                         num_experts_per_tok=2, num_dense_layers=1,
                                         layer_types=["conv", "full_attention", "conv"], max_position_embeddings=32768)
        torch.manual_seed(0)
        m = transformers.Lfm2MoeForCausalLM(cfg).eval()
        ids = torch.tensor([s["input_ids"]])
        lab = cl.etiquettes(s)
        self.assertEqual(sum(1 for x in lab if x != -100), s["n_cibles"])
        with torch.no_grad():
            sortie = m(input_ids=ids, labels=torch.tensor([lab]))
            logits = sortie.logits[0].float()
        pos = [t for a, b in s["cibles"] for t in range(a, b)]
        attendu = torch.nn.functional.cross_entropy(logits[[t - 1 for t in pos]], ids[0, pos])
        self.assertAlmostEqual(float(sortie.loss), float(attendu), places=4)
        # une étiquette décalée d'un cran (double décalage) donne une autre perte : le contrat se voit
        faux = [-100] + lab[:-1]
        with torch.no_grad():
            self.assertNotAlmostEqual(float(m(input_ids=ids, labels=torch.tensor([faux])).loss), float(attendu), places=3)

    # ── le chemin en flux
    def test_flux_egal_au_non_flux(self):
        corps = "<|tool_call_start|>[virer(" + ", ".join(
            f"{k}={json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else repr(v)}" for k, v in ARGS_PIEGES.items()) + \
            ")]<|tool_call_end|>"
        ids = self.o.encoder(corps)[0]
        a1 = self.o.analyser(corps)
        for pas in (1, 3, 4):
            a2 = self.o.analyser_flux(ids, pas)
            self.assertEqual(a1[0], a2[0])
            self.assertTrue(cl.egal_strict(json.loads(a1[1][0][1]), json.loads(a2[1][0][1])))


if __name__ == "__main__":
    unittest.main()
