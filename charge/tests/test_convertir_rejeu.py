"""Le convertisseur de rejeu (charge/convertir_rejeu.py), sur un faux tokenizer et un petit enregistrement synthétique :
aucun modèle réel, aucun réseau. L'enregistrement est rendu par le vrai gabarit de Gemma 4 des outils figés
(`pod/tool_chat_template_gemma4_outils_figes.jinja`, jinja2 seul) puis « tokenisé » par un faux tokenizer à mots.

  PYTHONPATH=. ~/.cache/agent-sous-charge/venv-tau/bin/python -W ignore -m unittest charge.tests.test_convertir_rejeu
"""
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from charge import convertir_rejeu as cv, rejeu as rj

GABARIT_GEMMA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                             "pod", "tool_chat_template_gemma4_outils_figes.jinja")

OUTILS = [
    {"type": "function", "function": {
        "name": "consulter_client", "description": "Lit la fiche client.",
        "parameters": {"type": "object", "properties": {"client_id": {"type": "string", "description": "Numéro client."}},
                       "required": ["client_id"]}}},
    {"type": "function", "function": {
        "name": "virer", "description": "Fait un virement.",
        "parameters": {"type": "object", "properties": {
            "montant": {"type": "number", "description": "En euros."},
            "motif": {"type": "string", "description": "Motif.", "enum": ["loyer", "autre"]}},
            "required": ["montant"]}}},
]


class FausseCible(cv.Cible):
    """Un faux tokenizer : les marques `<...>`, les mots et les blancs sont des jetons (sans perte). `pas` découpe les
    mots en morceaux de `pas` caractères (un autre découpage que celui de la « source » : les longueurs diffèrent).
    Gabarit de discussion à la ChatML, outils en JSON à la fin du message système."""
    RE = re.compile(r"<[^<>]*>|\s+|[^\s<]+|<")

    def __init__(self, nom="faux", base=5000, pas=None):
        self.nom, self.base, self.pas = nom, base, pas
        self.vocab, self.inverse = {}, {}
        self.gabarit_sha256, self.tokenizer_sha256 = "g" * 64, "t" * 64
        self.bos, self.eos = "<|bos|>", "<|im_end|>"
        self.chemin = "faux"

    def _morceaux(self, texte):
        for m in self.RE.findall(texte):
            if self.pas and not m.startswith("<") and not m.isspace():
                for i in range(0, len(m), self.pas):
                    yield m[i:i + self.pas]
            else:
                yield m

    def encoder(self, texte):
        ids = []
        for p in self._morceaux(texte):
            if p not in self.vocab:
                self.vocab[p] = self.base + len(self.vocab)
                self.inverse[self.vocab[p]] = p
            ids.append(self.vocab[p])
        return ids

    def decoder(self, ids):
        return "".join(self.inverse[i] for i in ids)

    def rendre(self, messages, outils, ajouter_invite):
        out = "<|bos|>"
        for m in messages:
            r = m["role"]
            if r == "system":
                out += f"<|im_start|>system\n{m['content']}"
                if outils:
                    out += "\n<tools>" + json.dumps(outils, sort_keys=True, ensure_ascii=False) + "</tools>"
            elif r == "assistant":
                out += "<|im_start|>assistant\n" + (m.get("content") or "")
                for tc in m.get("tool_calls", []):
                    out += "<tool_call>" + json.dumps({"name": tc["function"]["name"],
                                                       "arguments": tc["function"]["arguments"]}, sort_keys=True) + "</tool_call>"
            else:
                out += f"<|im_start|>{r}\n{m['content']}"
            out += "<|im_end|>\n"
        if ajouter_invite:
            out += "<|im_start|>assistant\n"
        return out


def rendu_gemma(messages, outils, invite):
    """Le vrai gabarit de Gemma 4 des outils figés, sans tokenizer."""
    env = cv.CibleLocale._environnement()
    modele = env.from_string(open(GABARIT_GEMMA).read())
    import copy
    return modele.render(messages=copy.deepcopy(messages), tools=outils, add_generation_prompt=invite,
                         bos_token="<bos>", eos_token="<eos>")


def systeme(i):
    return ("Consignes communes de la banque.\nRègle un, règle deux, règle trois.\n"
            f"<session>\nRéférence de session : S-REF{i}X\nClient connecté : numéro {i}\n</session>")


APPEL_GEMMA = '<|tool_call>call:consulter_client{client_id:<|"|>123<|"|>}<tool_call|><|tool_response>'


def conversation(i):
    """Trois appels : un appel d'outil, puis une réponse écrite, puis (autre tour) une réponse écrite. Renvoie les
    triplets (messages avant l'appel, texte rendu en sortie par Gemma, (tour, rang)) et les messages attendus."""
    base = [{"role": "system", "content": systeme(i)},
            {"role": "assistant", "content": "Bonjour, que puis-je faire ?"},
            {"role": "user", "content": "Bonjour, quel est mon solde s'il vous plaît ?"}]
    tc = {"id": "c0", "type": "function", "function": {"name": "consulter_client", "arguments": {"client_id": "123"}}}
    apres_outil = base + [{"role": "assistant", "content": "", "tool_calls": [tc]},
                          {"role": "tool", "tool_call_id": "c0", "name": "consulter_client", "content": '{"solde": 10.5}'}]
    rep = "Votre solde est de 10,5 euros, souhaitez-vous autre chose ?"
    tour2 = apres_outil + [{"role": "assistant", "content": rep},
                           {"role": "user", "content": "Non merci, c'est tout pour aujourd'hui."}]
    return [(base, APPEL_GEMMA, 0, 0), (apres_outil, rep + "<turn|>", 0, 1), (tour2, "Avec plaisir, bonne journée.<turn|>", 1, 0)]


def ecrire_enregistrement(dossier, source, n=3, avec_journal=True):
    os.makedirs(dossier, exist_ok=True)
    taches = ["S1-solde-01", "S1-solde-02", "W1-autre-01"]
    with open(os.path.join(dossier, cv.FICHIER_ENREGISTREMENT), "w") as f:
        f.write(json.dumps({"type": "entete", "modele": "gemma-4-test", "gabarit_sha256": "0" * 64, "partie": "dev",
                            "graine": 7, "variante": "maxi", "service": ["x"]}) + "\n")
        for i in range(n):
            conv = f"{taches[i % 3]}#{100 + i}"
            for k, (msgs, sortie, tour, rang) in enumerate(conversation(i)):
                f.write(json.dumps({"type": "appel", "conv": conv, "appel": k, "tour": tour, "rang": rang,
                                    "scenario": taches[i % 3][:2],
                                    "prompt_token_ids": source.encoder(rendu_gemma(msgs, OUTILS, True)),
                                    "token_ids": source.encoder(sortie), "fin_raison": "stop", "tokens_cache": 4000}) + "\n")
    if avec_journal:
        with open(os.path.join(dossier, cv.FICHIER_JOURNAL), "w") as f:
            f.write(json.dumps({"type": "robot", "debut": 1.0, "fin": 2.5, "conv": "x"}) + "\n")


def lire(chemin):
    return [json.loads(l) for l in open(chemin) if l.strip()]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.source = FausseCible("gemma-faux", base=1000)
        self.cible = FausseCible("candidat-faux", base=5000, pas=4)
        self.entree = os.path.join(self.tmp, "entree")
        ecrire_enregistrement(self.entree, self.source)
        self.sortie = os.path.join(self.tmp, "sortie")


class TestAnalyseGemma(unittest.TestCase):
    def test_aller_retour_du_texte(self):
        """Gemma rendu, relu en messages et outils, rendu de nouveau : le même texte, pour chaque appel."""
        for i in (0, 1):
            for msgs, _, _, _ in conversation(i):
                texte = rendu_gemma(msgs, OUTILS, True)
                m2, o2 = cv.analyser_gemma(texte)
                self.assertEqual(rendu_gemma(m2, o2, True), texte)
                self.assertEqual(o2, OUTILS)            # outils relus tels quels (types en minuscules)
                self.assertEqual(m2[0]["content"], msgs[0]["content"])

    def test_messages_relus(self):
        msgs = conversation(0)[2][0]
        m2, _ = cv.analyser_gemma(rendu_gemma(msgs, OUTILS, True))
        self.assertEqual([m["role"] for m in m2], ["system", "assistant", "user", "assistant", "tool", "assistant", "user"])
        self.assertEqual(m2[3]["tool_calls"][0]["function"], {"name": "consulter_client", "arguments": {"client_id": "123"}})
        self.assertEqual(m2[4]["content"], '{"solde": 10.5}')
        self.assertEqual(m2[4]["tool_call_id"], m2[3]["tool_calls"][0]["id"])

    def test_valeurs_du_balisage(self):
        v, _ = cv._lire_valeur('{a:1,b:2.5,c:true,d:null,e:<|"|>x, y}<|"|>,f:[1,<|"|>z<|"|>],g:{h:3}}', 0)
        self.assertEqual(v, {"a": 1, "b": 2.5, "c": True, "d": None, "e": "x, y}", "f": [1, "z"], "g": {"h": 3}})

    def test_reponse_avec_appel(self):
        m, propre = cv.analyser_reponse(APPEL_GEMMA, 4)
        self.assertTrue(propre)
        self.assertEqual(m["tool_calls"][0]["id"], "call_4")
        self.assertEqual(m["tool_calls"][0]["function"]["arguments"], {"client_id": "123"})

    def test_reponse_coupee_signalee(self):
        m, propre = cv.analyser_reponse('<|tool_call>call:virer{montant:12', 0)
        self.assertFalse(propre)
        self.assertIn("virer", m["content"])

    def test_texte_qui_n_est_pas_gemma(self):
        with self.assertRaises(cv.ErreurConversion):
            cv.analyser_gemma("<|im_start|>system\nbonjour<|im_end|>")


class TestConversion(Base):
    def convertir(self, **kw):
        return cv.convertir(self.entree, self.sortie, self.cible, self.source, **kw)

    def test_format_de_sortie_identique_a_l_entree(self):
        m = self.convertir()
        a = lire(os.path.join(self.entree, cv.FICHIER_ENREGISTREMENT))
        b = lire(os.path.join(self.sortie, cv.FICHIER_ENREGISTREMENT))
        self.assertEqual(b[0]["type"], "entete")
        self.assertEqual(b[0]["modele"], "candidat-faux")
        self.assertEqual(b[0]["gabarit_sha256"], "g" * 64)       # lu par Reservoir.resume()
        self.assertEqual(b[0]["partie"], "dev")
        self.assertEqual(len(a), len(b))
        for x, y in zip(a[1:], b[1:]):
            self.assertEqual(set(x), set(y))
            self.assertEqual({k: x[k] for k in ("type", "conv", "appel", "tour", "rang", "scenario", "fin_raison")},
                             {k: y[k] for k in ("type", "conv", "appel", "tour", "rang", "scenario", "fin_raison")})
            self.assertIsNone(y["tokens_cache"])                 # le cache enregistré ne vaut plus
            self.assertTrue(all(isinstance(t, int) for t in y["prompt_token_ids"] + y["token_ids"]))
        # le même dossier de rejeu : enregistrement, journal, manifeste
        self.assertEqual(sorted(os.listdir(self.sortie)), sorted([cv.FICHIER_ENREGISTREMENT, cv.FICHIER_JOURNAL, cv.FICHIER_MANIFESTE]))
        # et le rejeu le lit comme l'original
        R0 = rj.Reservoir(os.path.join(self.entree, cv.FICHIER_ENREGISTREMENT), os.path.join(self.entree, cv.FICHIER_JOURNAL))
        R1 = rj.Reservoir(os.path.join(self.sortie, cv.FICHIER_ENREGISTREMENT), os.path.join(self.sortie, cv.FICHIER_JOURNAL))
        self.assertEqual(sorted(R0.convs), sorted(R1.convs))
        for c in R0.convs:
            self.assertEqual([len(t) for t in R0.convs[c]["tours"]], [len(t) for t in R1.convs[c]["tours"]])
        self.assertEqual(R1.latences, R0.latences)               # le journal des robots est recopié
        self.assertEqual(m["conversations"], 3)
        self.assertEqual(m["appels"], 9)

    def test_prompt_rendu_par_le_gabarit_du_candidat(self):
        self.convertir()
        b = lire(os.path.join(self.sortie, cv.FICHIER_ENREGISTREMENT))[1:]
        for i in range(3):
            for k, (msgs, _, _, _) in enumerate(conversation(i)):
                attendu = self.cible.encoder(self.cible.rendre(msgs, OUTILS, True))
                self.assertEqual(b[3 * i + k]["prompt_token_ids"], attendu)

    def test_prefixe_recalcule(self):
        m = self.convertir()
        R1 = rj.Reservoir(os.path.join(self.sortie, cv.FICHIER_ENREGISTREMENT))
        R0 = rj.Reservoir(os.path.join(self.entree, cv.FICHIER_ENREGISTREMENT))
        # le préfixe attendu, calculé à part : jetons communs aux premiers prompts rendus par le gabarit du candidat
        premiers = [self.cible.encoder(self.cible.rendre(conversation(i)[0][0], OUTILS, True)) for i in range(3)]
        attendu = 0
        while all(p[attendu] == premiers[0][attendu] for p in premiers):
            attendu += 1
        self.assertEqual(R1.prefixe, attendu)
        self.assertEqual(m["prefixe_commun"], attendu)
        self.assertEqual(m["prefixe_commun_gemma"], R0.prefixe)
        self.assertNotEqual(R1.prefixe, R0.prefixe)              # un autre tokenizer, un autre préfixe en jetons
        self.assertGreater(R1.prefixe, 20)                        # le règlement commun est bien dans le préfixe
        # le préfixe s'arrête au numéro de session propre à la conversation
        commun = self.cible.decoder(premiers[0][:attendu])
        self.assertIn("Référence de session : S-", commun)
        self.assertNotIn("REF0X", commun)
        for c in R1.convs:
            ids = R1.convs[c]["tours"][0][0]["prompt_token_ids"]
            self.assertEqual(ids[:R1.prefixe], premiers[0][:R1.prefixe])

    def test_marqueur_unique_par_conversation_conserve(self):
        self.convertir()
        R1 = rj.Reservoir(os.path.join(self.sortie, cv.FICHIER_ENREGISTREMENT))
        textes = {}
        for c, v in R1.convs.items():
            for t in v["tours"]:
                for a in t:
                    textes.setdefault(c, []).append(self.cible.decoder(a["prompt_token_ids"]))
        for i, c in enumerate(sorted(R1.convs)):
            num = int(c.split("#")[1]) - 100
            for texte in textes[c]:                              # à chaque appel : sa référence, et pas celle des autres
                self.assertIn(f"S-REF{num}X", texte)
                for j in range(3):
                    if j != num:
                        self.assertNotIn(f"S-REF{j}X", texte)
        # le sel du rejeu se pose après le préfixe avec les chiffres de la cible
        ch = [int(x) for x in self.convertir_manifeste()["sel_chiffres"].split(",")]
        self.assertEqual(ch, [self.cible.encoder(str(d))[0] for d in range(10)])
        s = rj.sel(5, ch, 0)
        ids = R1.convs["S1-solde-01#100"]["tours"][0][0]["prompt_token_ids"]
        salé = rj.saler(ids, R1.prefixe, s)
        self.assertEqual(salé[R1.prefixe:R1.prefixe + 7], s)
        self.assertEqual(len(salé), len(ids) + 7)

    def convertir_manifeste(self):
        return json.load(open(os.path.join(self.sortie, cv.FICHIER_MANIFESTE)))

    def test_longueur_de_reponse_retokenisee(self):
        m = self.convertir()
        b = lire(os.path.join(self.sortie, cv.FICHIER_ENREGISTREMENT))[1:]
        a = lire(os.path.join(self.entree, cv.FICHIER_ENREGISTREMENT))[1:]
        # réponse écrite : ce que le gabarit du candidat écrit après l'invite, jusqu'à son jeton de fin
        rep = "Votre solde est de 10,5 euros, souhaitez-vous autre chose ?"
        self.assertEqual(len(b[1]["token_ids"]), len(self.cible.encoder(rep + "<|im_end|>")))
        self.assertNotEqual(len(b[1]["token_ids"]), len(a[1]["token_ids"]))     # pas la longueur de Gemma
        # réponse en appel d'outil : l'appel tel que le candidat l'écrit
        appel = '<tool_call>{"arguments": {"client_id": "123"}, "name": "consulter_client"}</tool_call><|im_end|>'
        self.assertEqual(len(b[0]["token_ids"]), len(self.cible.encoder(appel)))
        self.assertEqual(self.cible.decoder(b[2]["token_ids"]), "Avec plaisir, bonne journée.<|im_end|>")
        # le manifeste le dit : rapport jetons cible / jetons Gemma
        tgt = sum(len(x["token_ids"]) for x in b)
        src = sum(len(x["token_ids"]) for x in a)
        self.assertAlmostEqual(m["rapport_jetons_reponse"], tgt / src, places=3)
        self.assertGreater(m["rapport_jetons_prompt"], 1.0)                      # le découpage en morceaux de 4 caractères

    def test_manifeste(self):
        m = self.convertir()
        d = self.convertir_manifeste()
        for cle in ("entree_empreinte", "sortie_empreinte", "cible", "appels", "conversations", "prefixe_commun",
                    "prompt_moyen", "generes_moyen", "rapport_jetons_prompt", "rapport_jetons_reponse", "rapport_jetons_total",
                    "sel_chiffres", "tokenizer_source", "limites"):
            self.assertIn(cle, d)
        self.assertEqual(d["cible"]["gabarit_sha256"], "g" * 64)
        self.assertEqual(d["cible"]["nom"], "candidat-faux")
        self.assertEqual(m["anomalies"], {})
        R1 = rj.Reservoir(os.path.join(self.sortie, cv.FICHIER_ENREGISTREMENT))
        self.assertEqual(d["sortie_empreinte"], R1.empreinte)
        self.assertEqual(d["prompt_moyen"], R1.resume()["prompt_moyen"])
        self.assertEqual(d["generes_moyen"], R1.resume()["generes_moyen"])

    def test_aller_retour_vers_le_meme_vocabulaire(self):
        """Gemma vers Gemma (même découpage) : les identifiants reviennent identiques, sauf ce que le gabarit réécrit."""
        retour = FausseCible("gemma-faux", base=1000)
        retour.vocab, retour.inverse = dict(self.source.vocab), dict(self.source.inverse)

        class GabaritGemma(FausseCible):
            def rendre(s, messages, outils, ajouter_invite):
                return rendu_gemma(messages, outils, ajouter_invite)
        retour.__class__ = GabaritGemma
        cv.convertir(self.entree, self.sortie, retour, self.source)
        e = cv.ecart_aller_retour(self.entree, self.sortie)
        self.assertEqual(e["appels"], 9)
        self.assertEqual(e["part_prompts_identiques"], 1.0)
        self.assertEqual(e["ecart_longueur_prompt_max_abs"], 0)

    def test_refuse_d_ecraser_l_entree(self):
        with self.assertRaises(cv.ErreurConversion):
            cv.convertir(self.entree, self.entree, self.cible, self.source)

    def test_max_appels(self):
        m = self.convertir(max_appels=4)
        self.assertEqual(m["appels"], 4)


class TestChiffres(unittest.TestCase):
    def test_chiffres_un_token_chacun(self):
        c = FausseCible(pas=3)
        ch = cv.chiffres_du_sel(c)
        self.assertEqual(len(set(ch)), 10)

    def test_chiffres_non_separables(self):
        class Fusion(FausseCible):
            def encoder(self, t):
                return [1, 2] if len(t) == 1 else list(range(3))
        self.assertIsNone(cv.chiffres_du_sel(Fusion()))


class TestCibleManquante(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_dossier_absent(self):
        with self.assertRaises(cv.ErreurConversion) as e:
            cv.CibleLocale(os.path.join(self.tmp, "absent"))
        self.assertIn("introuvable", str(e.exception))

    def test_sans_tokenizer_json(self):
        d = os.path.join(self.tmp, "t")
        os.makedirs(d)
        open(os.path.join(d, "tokenizer.model"), "w").write("x")
        with self.assertRaises(cv.ErreurConversion) as e:
            cv.CibleLocale(d)
        self.assertIn("tokenizer.json", str(e.exception))

    def test_sans_gabarit(self):
        d = dossier_cible(self.tmp, gabarit=None)
        with self.assertRaises(cv.ErreurConversion) as e:
            cv.CibleLocale(d)
        self.assertIn("gabarit", str(e.exception))

    def test_ligne_de_commande_refuse_proprement(self):
        entree = os.path.join(self.tmp, "entree")
        ecrire_enregistrement(entree, FausseCible("gemma-faux", base=1000))
        sortie = os.path.join(self.tmp, "sortie")
        source = dossier_cible(self.tmp, gabarit=None)            # un tokenizer source valide : seule la cible manque
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = cv.main([entree, sortie, "--cible", os.path.join(self.tmp, "absent"), "--source-tokenizer", source])
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(sortie))                  # rien d'écrit
        self.assertIn("introuvable", err.getvalue())              # un message, pas une trace

    def test_pas_de_tokenizer_gemma_demande(self):
        with self.assertRaises(cv.ErreurConversion):
            cv.CibleLocale(os.path.join(self.tmp, "nulle-part"))


CHATML = ("{{ bos_token }}{% if tools %}<tools>{{ tools | tojson }}</tools>{% endif %}"
          "{% for m in messages %}<|im_start|>{{ m.role }}\n{{ m.content }}"
          "{% if m.tool_calls %}{% for tc in m.tool_calls %}<tool_call>{{ tc.function | tojson }}</tool_call>{% endfor %}{% endif %}"
          "<|im_end|>\n{% endfor %}{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}")


def dossier_cible(base, gabarit=CHATML):
    """Un vrai tokenizer.json, construit ici (octets : un jeton par octet, aucun modèle) et un gabarit jinja."""
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers
    d = os.path.join(base, "cible-reelle")
    os.makedirs(d, exist_ok=True)
    alpha = sorted(pre_tokenizers.ByteLevel.alphabet())
    tk = Tokenizer(models.BPE(vocab={c: i for i, c in enumerate(alpha)}, merges=[]))
    tk.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tk.decoder = decoders.ByteLevel()
    tk.add_special_tokens(["<bos>", "<|im_start|>", "<|im_end|>"])
    tk.save(os.path.join(d, "tokenizer.json"))
    json.dump({"bos_token": "<bos>", "eos_token": {"content": "<|im_end|>"}}, open(os.path.join(d, "tokenizer_config.json"), "w"))
    if gabarit:
        open(os.path.join(d, "chat_template.jinja"), "w").write(gabarit)
    return d


class TestCibleLocaleReelle(unittest.TestCase):
    """Le chargeur du disque (tokenizers + jinja2) sur un tokenizer d'octets construit ici : pas de modèle."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_conversion_de_bout_en_bout(self):
        source = FausseCible("gemma-faux", base=1000)
        entree = os.path.join(self.tmp, "entree")
        ecrire_enregistrement(entree, source)
        cible = cv.CibleLocale(dossier_cible(self.tmp), nom="octets")
        m = cv.convertir(entree, os.path.join(self.tmp, "sortie"), cible, source)
        self.assertEqual(m["appels"], 9)
        self.assertEqual(m["cible"]["eos_token"], "<|im_end|>")
        self.assertEqual(len(m["sel_chiffres"].split(",")), 10)
        R = rj.Reservoir(os.path.join(self.tmp, "sortie", cv.FICHIER_ENREGISTREMENT))
        ids = R.convs["S1-solde-01#100"]["tours"][0][0]["prompt_token_ids"]
        texte = cible.decoder(ids)
        self.assertTrue(texte.startswith("<bos><tools>"))
        self.assertIn("S-REF0X", texte)
        self.assertTrue(texte.endswith("<|im_start|>assistant\n"))
        sortie = R.convs["S1-solde-01#100"]["tours"][0][0]["token_ids"]
        self.assertTrue(cible.decoder(sortie).endswith("<|im_end|>"))
        self.assertIn("consulter_client", cible.decoder(sortie))

    def test_gabarit_donne_en_argument_et_empreinte(self):
        d = dossier_cible(self.tmp, gabarit=None)
        g = os.path.join(self.tmp, "g.jinja")
        open(g, "w").write(CHATML)
        c = cv.CibleLocale(d, gabarit=g)
        self.assertEqual(len(c.gabarit_sha256), 64)
        self.assertEqual(c.gabarit_source, os.path.abspath(g))

    def test_gabarit_dans_la_configuration(self):
        d = dossier_cible(self.tmp, gabarit=None)
        cfg = json.load(open(os.path.join(d, "tokenizer_config.json")))
        cfg["chat_template"] = CHATML
        json.dump(cfg, open(os.path.join(d, "tokenizer_config.json"), "w"))
        c = cv.CibleLocale(d)
        self.assertIn("<|im_start|>", c.rendre([{"role": "user", "content": "a"}], None, True))

    def test_gabarit_qui_refuse(self):
        d = dossier_cible(self.tmp, gabarit="{{ raise_exception('non') }}")
        c = cv.CibleLocale(d)
        with self.assertRaises(cv.ErreurConversion):
            c.rendre([{"role": "user", "content": "a"}], None, True)


if __name__ == "__main__":
    unittest.main()
