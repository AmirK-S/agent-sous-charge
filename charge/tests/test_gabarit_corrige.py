"""Le gabarit corrigé (pod/tool_chat_template_gemma4_outils_figes_corrige.jinja) et sa réécriture sur les identifiants
(charge/gabarit_corrige.py) : mêmes prompts, au token près, sur une conversation à outils."""
import hashlib
import json
import os
import tempfile
import unittest

from charge import gabarit_corrige as gc

DEPOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ACTUEL = os.path.join(DEPOT, "pod", "tool_chat_template_gemma4_outils_figes.jinja")
CORRIGE = os.path.join(DEPOT, "pod", "tool_chat_template_gemma4_outils_figes_corrige.jinja")
TOKENIZER = os.path.expanduser("~/.cache/agent-sous-charge/tokenizers/gemma-4-26b-a4b/tokenizer.json")


def _sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


class TestIdentifiants(unittest.TestCase):
    def test_remplacement(self):
        ids = [1, 2, 51, 107, 9, 9, 51, 106, 51, 107, 3, 51]
        c, n = gc.corriger_ids(ids)
        self.assertEqual(n, 2)
        self.assertEqual(c, [1, 2, 51, 100, 45518, 107, 101, 9, 9, 51, 106, 51, 100, 45518, 107, 101, 3, 51])

    def test_rien_a_faire(self):
        self.assertEqual(gc.corriger_ids([5, 107, 51, 106]), ([5, 107, 51, 106], 0))

    def test_enregistrement_et_recopie(self):
        # appel 0 : le client ; sortie : bloc vide + appel d'outil + <|tool_response> (50) ; appel 1 : après l'outil, le
        # gabarit actuel remet « \n » (107) à la place du bloc vide ; appel 2 : la suite.
        p0 = [2, 7, 7]
        s0 = [100, 45518, 107, 101, 60, 61, 50]
        p1 = p0 + [60, 61, 50, 80, 51]                     # la sortie (rognée du bloc vide par le parseur), le résultat
        s1 = [100, 45518, 107, 101, 70, 71, 106]
        p2 = p1 + [107, 70, 71, 106, 90]                   # gabarit actuel : 51 puis 107, puis la suite
        d = tempfile.mkdtemp()
        e, s = os.path.join(d, "e.jsonl"), os.path.join(d, "s.jsonl")
        with open(e, "w") as f:
            f.write(json.dumps({"type": "entete", "partie": "dev"}) + "\n")
            for k, (p, t) in enumerate([(p0, s0), (p1, s1), (p2, [5, 106])]):
                f.write(json.dumps({"type": "appel", "conv": "S1-x#1", "appel": k, "tour": 0, "rang": k, "scenario": "S1",
                                    "prompt_token_ids": p, "token_ids": t, "tokens_cache": 3}) + "\n")
        b = gc.corriger_enregistrement(e, s)
        self.assertEqual((b["appels"], b["appels_touches"], b["remplacements"]), (3, 1, 1))
        self.assertEqual(b["recopie_avant"]["apres_outil"]["recopiees"], 0)
        self.assertEqual(b["recopie_apres"]["apres_outil"]["recopiees"], 1)
        lignes = [json.loads(l) for l in open(s)]
        self.assertEqual(lignes[0]["gabarit_corrige"]["source_sha256"], _sha(e))
        self.assertEqual(lignes[3]["prompt_token_ids"], p1 + [100, 45518, 107, 101, 70, 71, 106, 90])
        self.assertIsNone(lignes[3]["tokens_cache"])
        self.assertEqual(lignes[2]["prompt_token_ids"], p1)


class TestGabarit(unittest.TestCase):
    def test_une_seule_ligne_change(self):
        a = open(ACTUEL).read().splitlines()
        b = open(CORRIGE).read().splitlines()
        self.assertEqual(_sha(ACTUEL), "c86277cb70c34ab61aa7d17619cd227961e130a310dc70d57fff97055ff0a20b")
        ajoutees = [l for l in b if l not in a]
        retirees = [l for l in a if l not in b]
        self.assertEqual(retirees, ["            {{- '\\n' -}}"])
        self.assertTrue(any("'<|channel>thought\\n<channel|>' if (ns_tr_out.flag and not has_content) else '\\n'" in l
                            for l in ajoutees))

    @unittest.skipUnless(os.path.exists(TOKENIZER), "tokenizer de Gemma 4 absent de ce Mac")
    def test_rendu_identique_a_la_reecriture(self):
        try:
            import jinja2
            from tokenizers import Tokenizer
        except ImportError:
            self.skipTest("jinja2 ou tokenizers absents")
        T = Tokenizer.from_file(TOKENIZER)
        self.assertEqual(tuple(T.encode("<|channel>thought\n<channel|>", add_special_tokens=False).ids), gc.CANAL)
        self.assertEqual(tuple(T.encode("\n", add_special_tokens=False).ids), gc.NL)
        self.assertEqual(T.encode("<tool_response|>", add_special_tokens=False).ids, [gc.FIN_REPONSE])
        env = jinja2.Environment(extensions=["jinja2.ext.loopcontrols"])

        def _r(m):
            raise RuntimeError(m)
        env.globals["raise_exception"] = _r
        A, B = (env.from_string(open(p).read()) for p in (ACTUEL, CORRIGE))
        outil = [{"type": "function", "function": {"name": "lire_fiche", "description": "d",
                                                   "parameters": {"type": "object", "properties": {"id": {"type": "string"}}}}}]
        tc = lambda i, n, a: {"id": i, "type": "function", "function": {"name": n, "arguments": a}}
        msgs = [{"role": "system", "content": "Consignes.\n<session>\nClient connecté : X, numéro client 1\n</session>"},
                {"role": "user", "content": "Bonjour, ma carte est bloquée."},
                {"role": "assistant", "content": "", "tool_calls": [tc("a", "lire_fiche", {"id": "1"})]},
                {"role": "tool", "tool_call_id": "a", "content": '{"nom":"X"}'},
                {"role": "assistant", "content": "", "tool_calls": [tc("b", "lire_fiche", {"id": "2"}), tc("c", "lire_fiche", {"id": "3"})]},
                {"role": "tool", "tool_call_id": "b", "content": '{"a":1}'},
                {"role": "tool", "tool_call_id": "c", "content": '{"b":2}'},
                {"role": "assistant", "content": "Votre carte est débloquée."},
                {"role": "user", "content": "Merci."},
                {"role": "assistant", "content": "", "tool_calls": [tc("d", "lire_fiche", {"id": "4"})]},
                {"role": "tool", "tool_call_id": "d", "content": "ok"}]
        vus = 0
        for k in range(2, len(msgs) + 1):
            m = msgs[:k]
            if m[-1]["role"] == "assistant":
                continue
            ra = A.render(messages=m, tools=outil, add_generation_prompt=True, bos_token="<bos>")
            rb = B.render(messages=m, tools=outil, add_generation_prompt=True, bos_token="<bos>")
            ia = T.encode(ra, add_special_tokens=False).ids
            ib = T.encode(rb, add_special_tokens=False).ids
            c, n = gc.corriger_ids(ia)
            self.assertEqual(c, ib, f"{k} messages")
            vus += n
        self.assertGreater(vus, 0)
        # avec le gabarit corrigé, le dernier tour d'outil se lit « <tool_response|><|channel>thought\n<channel|> »
        self.assertIn("<tool_response|><|channel>thought\n<channel|>", rb)


if __name__ == "__main__":
    unittest.main()
