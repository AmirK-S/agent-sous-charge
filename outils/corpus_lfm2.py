"""Corpus SFT de LFM2-8B-A1B depuis les conversations parfaites du 31B (étape 1 de banc/entrainement-lfm2-21-11.md,
décision de l'orchestrateur ; tables de contrôles de banc/relecture-entrainement-lfm2-sol-21-11.md § 2 et de
banc/relecture-entrainement-lfm2-fable-21-11.md § 2). Sur le Mac, sans GPU, rien de loué ; seuls les petits fichiers
texte du dépôt LFM2 (tokenizer, gabarit, config) sont sur le disque, dans ~/.cache/agent-sous-charge/tokenizers/.

Source : les MESSAGES STRUCTURÉS de l'export du 17/11 (outils/distillation_donnees.py, `donnees.jsonl`, 2 584
conversations), jamais le convertisseur de rejeu, avec UNE correction prouvée : le message système refait comme le banc
l'écrit (consignes de la variante de la séance ; l'export les avait sans variante, 224 jetons Gemma de moins que ce que
le 31B a reçu, vu sur chaque appel contre tokens_entree du journal). Le journal et les textes de la séance servent à la
jointure et à l'origine de chaque appel d'outil (généré par le 31B, ou enchaîné par le code de la variante « calcule » :
identifiant « …-suiteN », que l'export a renuméroté).

Format écrit (corpus.jsonl) : une ligne par séquence, `input_ids` (jetons LFM2, BOS compris, rien à ajouter) et
`cibles` ([a, b) en positions de jetons) ; étiquettes = `etiquettes(ligne)` (alignées, -100 hors cibles), le décalage
causal étant celui de la perte de transformers. Pas d'empaquetage : une séquence par exemple.

Quatre étapes, chacune écrit son JSON dans SORTIE (~/.cache/agent-sous-charge/corpus-lfm2/21-11) ; la porte les lit
toutes et sort en erreur au premier contrôle raté.

  T=~/.cache/agent-sous-charge/venv-tau/bin/python                       # le banc (mcp_banque, tau2)
  C="env PYTHONPATH=$HOME/.cache/agent-sous-charge/src/vllm ~/.cache/agent-sous-charge/venv-vllm-cpu/bin/python"
  $T -m outils.corpus_lfm2 provenance     # ré-export, exclusions, manifeste, intersections nulles
  $C -m outils.corpus_lfm2 construire     # rendu LFM2, tokenisation, masques, analyseur de vLLM 0.32
  $T -m outils.corpus_lfm2 rejeu          # rejeu à blanc des appels relus contre l'environnement bancaire
  python3 -m outils.corpus_lfm2 porte     # la porte bloquante (lit les trois JSON)

Choix écrits (rapport : mesures/corpus-lfm2-21-11.md) :
- syntaxe native de LFM2 (liste d'appels façon Python entre <|tool_call_start|> et <|tool_call_end|>), rendue par le
  gabarit épinglé et relue par le vrai Lfm2ToolParser ;
- bloc <session> en second message système (comme la porte 0 : le règlement et les outils forment le préfixe commun) ;
- cible = ce que le modèle a généré à cet appel, fin <|im_end|> comprise ; le « \\n » posé après par le gabarit, les
  appels enchaînés par le code, l'en-tête <|im_start|>assistant\\n, le système, le client et les résultats d'outils sont
  hors perte ;
- un appel du 31B suivi d'appels enchaînés par le code clôt la séquence : la suivante repart du contexte servi (liste
  fusionnée dans l'historique), pour que chaque cible soit précédée exactement du prompt que le service lui donne.
"""
from __future__ import annotations

import argparse
import ast
import collections
import hashlib
import json
import os
import pathlib
import re
import sys

DEPOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = pathlib.Path(os.path.expanduser("~/.cache/agent-sous-charge"))
SEANCE = CACHE / "seances" / "distillation-26b-20261117-0057"
EXPORT = SEANCE / "donnees"
JOURNAL = SEANCE / "m1-g31" / "donnees" / "journal.jsonl"
TEXTES = SEANCE / "m1-g31" / "donnees" / "textes.jsonl"
SORTIE = CACHE / "corpus-lfm2" / "21-11"
MANIFESTE_DEPOT = DEPOT / "mesures" / "corpus-lfm2-21-11-manifeste.jsonl"

# Le dépôt LFM2 épinglé (charge/x30.py, CANDIDATS) ; empreintes relevées le 21/11 sur les fichiers téléchargés à cette
# révision (en-tête x-repo-commit vérifié). Aucun poids.
LFM2 = {"depot": "LiquidAI/LFM2-8B-A1B", "revision": "7ed1404fdf502a5446c1b67d4fe1533158d6f2ad",
        "dossier": CACHE / "tokenizers" / "lfm2-8b-a1b-7ed1404",
        "sha256": {"chat_template.jinja": "5504d163d879bfb6fd4135b7fa3d56768b2e69dd718338f7b146750289f46ab0",
                   "tokenizer.json": "d7a0ab0fc22e41ec8c6d7450a9ff9ce40e196ec5e5a2fa6a2105e064e0514ed7",
                   "tokenizer_config.json": "8cba5b0c7acab23a0d4cc9ac587346c9220a1b6d288fc5346fe118202fd6f43e",
                   "config.json": "3a63e1ee647926ef3c5eabb7d3a4b5feb38ccece9c624679fa34289692464fa4",
                   "generation_config.json": "f7de2fded96ae1d174989025d46b2351e4ded99c799ac559d8186f0e2fb6295d",
                   "special_tokens_map.json": "742aefe2b7dec496e8caffdba03a75d0c1a9925d53bd3f3e0d388c96b591b6f4"}}
VLLM_SRC = CACHE / "src" / "vllm"
VLLM_COMMIT = "5df63a7203cdb9328d824a27b682e77c7b9928be"      # étiquette v0.32.0
MODELE_SOURCE = "google/gemma-4-31B-it"
ATTENDUES_EXPORT = 2584         # gardées par l'export du 17/11 (manifeste.json)
CIBLES_EXPORT = 14023           # morceaux avec perte de l'export du 17/11 (appels enchaînés compris)
# (22/11) audit sémantique (mesures/audit-semantique-corpus-lfm2-22-11.md) : 28 affirmations inventées que le correcteur
# laisse passer et 44 conversations où la question des codes (7.4.a) est sautée, 71 distinctes, exclues du corpus.
EXCLUSIONS = DEPOT / "mesures" / "exclusions-corpus-lfm2-22-11.txt"
EXCLUSIONS_SHA256 = "2b7a2603a812958e8c3426de94f8941ff5da3ef1cc15ddbfb46fe7105cda1702"
ATTENDUES = 2513                # 2 584 - 71
CIBLES_GEMMA = 13519            # 14 023 - 504 morceaux avec perte des 71 exclues
PREFIXE_PORTE0 = 6521           # préfixe commun en jetons LFM2 mesuré à la porte 0 (mesures/porte0-epinglage-21-11.md § 3)
LONGUEUR_MAX = 32768            # contexte annoncé par la fiche de LFM2-8B-A1B (config.json dit 128 000 positions : on garde le
                                # plus prudent)
FIN = "<|im_end|>"
DEBUT_APPEL, FIN_APPEL = "<|tool_call_start|>", "<|tool_call_end|>"
SPECIAUX = ("<|startoftext|>", "<|im_start|>", "<|im_end|>", "<|tool_call_start|>", "<|tool_call_end|>",
            "<|tool_response_start|>", "<|tool_response_end|>", "<|tool_list_start|>", "<|tool_list_end|>", "<|pad|>")
SPECIAUX_CIBLE = ("<|im_end|>", "<|tool_call_start|>", "<|tool_call_end|>")      # les seuls permis dans une cible
RESIDUS_GEMMA = ("<|channel>", "<channel|>", "<|turn>", "<turn|>", "<|tool_call>", "<tool_call|>", "<|tool_response>",
                 "<tool_response|>", '<|"|>', "<bos>", "<eos>")


# ───────────────────────────────────────────── constats (chaque contrôle compte ses écarts)
class Constats:
    """Écarts par contrôle, avec au plus cinq exemples chacun. Un contrôle « vu » sans écart est passé."""

    def __init__(self):
        self.ecarts = collections.Counter()
        self.vus = collections.Counter()
        self.exemples = collections.defaultdict(list)

    def vu(self, controle: str, n: int = 1):
        self.vus[controle] += n

    def ko(self, controle: str, detail: str = ""):
        self.vus[controle] += 0
        self.ecarts[controle] += 1
        if len(self.exemples[controle]) < 5:
            self.exemples[controle].append(str(detail)[:400])

    def verifier(self, controle: str, condition: bool, detail: str = "") -> bool:
        self.vu(controle)
        if not condition:
            self.ko(controle, detail)
        return bool(condition)

    def resume(self) -> dict:
        noms = sorted(set(self.vus) | set(self.ecarts))
        return {n: {"vus": self.vus[n], "ecarts": self.ecarts[n], "exemples": self.exemples.get(n, [])} for n in noms}


# ───────────────────────────────────────────── types et valeurs
class ClefDupliquee(ValueError):
    pass


def json_strict(s: str):
    """json.loads qui refuse les clés dupliquées et NaN/Infinity (un doublon garde sinon la dernière valeur en silence)."""
    def paires(p):
        d = {}
        for k, v in p:
            if k in d:
                raise ClefDupliquee(f"clé dupliquée {k!r}")
            d[k] = v
        return d

    def constante(c):
        raise ValueError(f"constante JSON refusée : {c}")
    return json.loads(s, object_pairs_hook=paires, parse_constant=constante)


def egal_strict(a, b) -> bool:
    """Égalité récursive des types ET des valeurs : False ≠ 0, 25 ≠ 25.0, "00123" ≠ 123, None ≠ "null", ordre des clés
    indifférent, ordre des listes compris."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(egal_strict(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(egal_strict(x, y) for x, y in zip(a, b))
    return a == b


def sha(x) -> str:
    b = x if isinstance(x, bytes) else json.dumps(x, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(b).hexdigest()


def empreinte_fichier(chemin) -> str | None:
    chemin = pathlib.Path(chemin)
    if not chemin.exists():
        return None
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def lire_jsonl(chemin):
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip():
                yield json.loads(ligne)


# ───────────────────────────────────────────── jointure, origine des appels, structure
def est_enchaine(ident) -> bool:
    """Un appel posé par le code de la variante « calcule » (charge/agent.py, _chainer : identifiant « <id>-suiteN »)."""
    return isinstance(ident, str) and re.search(r"-suite\d+$", ident) is not None


def origines(messages_textes: list[dict]) -> list[list[bool]]:
    """Pour chaque message (des textes de la séance), la liste « généré par le modèle » de ses appels d'outils."""
    return [[not est_enchaine(tc.get("id")) for tc in (m.get("tool_calls") or [])] for m in messages_textes]


def controler_jointure(rec: dict, texte: dict, appels_journal: list[dict], c: Constats) -> list[list[bool]] | None:
    """L'export, les textes et le journal disent la même conversation. Renvoie l'origine des appels, alignée sur les
    messages de l'export (système compris), ou None."""
    from outils.distillation_donnees import renumeroter_appels
    ok = c.verifier("jointure_cle", texte is not None and texte.get("conv") == rec["id"] and texte.get("tache") == rec["tache"]
                    and texte.get("graine") == rec["graine"] and texte.get("numero") == rec["numero"], rec["id"])
    if not ok:
        return None
    src = rec["messages"]
    ok = c.verifier("jointure_messages", src[0]["role"] == "system" and src[1:] == renumeroter_appels(texte["messages"]),
                    f"{rec['id']} : messages de l'export ≠ textes renumérotés")
    if not ok:
        return None
    # la structure sur les identifiants d'ORIGINE (la renumérotation de l'export, par rang, cacherait une permutation)
    controler_structure(texte["messages"], c, rec["id"] + " (textes)")
    org = [[]] + origines(texte["messages"])
    premier = next(i for i, m in enumerate(src) if m["role"] == "user")
    generes = [sum(org[i]) for i, m in enumerate(src) if m["role"] == "assistant" and i > premier]
    demandes = [a.get("outils_demandes") for a in sorted(appels_journal, key=lambda a: (a["tour"], a["rang"]))]
    c.verifier("jointure_journal", generes == demandes, f"{rec['id']} : appels générés {generes}, journal {demandes}")
    # un appel enchaîné vient toujours après les appels générés du même message
    for o in org:
        c.verifier("enchaines_apres_generes", o == sorted(o, reverse=True), f"{rec['id']} : {o}")
    return org


def controler_structure(messages: list[dict], c: Constats, ident: str) -> None:
    """Appels et résultats associés : identifiants uniques, chaque résultat suit son appel, dans l'ordre des appels, sans
    orphelin ni manque ; rôles connus ; contenus en chaîne ; aucun texte spécial de LFM2 ni reste de Gemma dans un contenu
    source (il serait tokenisé en jeton spécial)."""
    vus, attente = set(), []
    for k, m in enumerate(messages):
        c.verifier("roles_connus", m.get("role") in ("system", "user", "assistant", "tool"), f"{ident} message {k}")
        contenu = m.get("content")
        c.verifier("contenus_types", contenu is None or isinstance(contenu, str), f"{ident} message {k} : {type(contenu)}")
        if isinstance(contenu, str):
            for s in SPECIAUX + RESIDUS_GEMMA:
                c.verifier("special_dans_source", s not in contenu, f"{ident} message {k} : {s}")
            # le masque des clés d'API du moteur (essai raté n° 1 du 16/11) ne doit avoir touché aucun texte gardé
            c.verifier("texte_masque", "[masqué]" not in contenu, f"{ident} message {k}")
        for tc in m.get("tool_calls") or []:
            c.verifier("texte_masque", "[masqué]" not in json.dumps(tc, ensure_ascii=False), f"{ident} message {k}")
        if m.get("role") == "assistant":
            c.verifier("appels_resultats", not attente, f"{ident} message {k} : résultats manquants {attente}")
            attente = []
            for tc in m.get("tool_calls") or []:
                i = tc.get("id")
                c.verifier("appels_resultats", i not in vus, f"{ident} : identifiant {i} répété")
                vus.add(i)
                attente.append(i)
                try:
                    a = json_strict(tc["function"].get("arguments") or "{}")
                    c.verifier("arguments_objet", isinstance(a, dict), f"{ident} : {tc['function']['name']}")
                except ValueError as e:
                    c.ko("arguments_objet", f"{ident} : {e}")
            if not m.get("tool_calls"):
                c.verifier("contenus_types", isinstance(contenu, str) and contenu.strip() != "", f"{ident} message {k} vide")
        elif m.get("role") == "tool":
            ok = bool(attente) and m.get("tool_call_id") == attente[0]
            c.verifier("appels_resultats", ok, f"{ident} message {k} : résultat {m.get('tool_call_id')} attendu {attente[:1]}")
            if attente:
                attente.pop(0)
        else:
            c.verifier("appels_resultats", not attente, f"{ident} message {k} : résultats manquants {attente}")


# ───────────────────────────────────────────── messages tels que le client les envoie à LFM2
def separer_session(messages: list[dict]) -> list[dict]:
    """Le bloc <session> en second message système, comme la porte 0 (charge.convertir_rejeu.separer_session, même
    fonction) : LFM2 écrit les outils à la fin du premier message système, le préfixe commun reste règlement + outils."""
    from charge.convertir_rejeu import separer_session as s
    return s(messages)


from charge.lfm2 import normaliser_assistant  # noqa: E402  (la préparation partagée avec le client du banc)


def messages_lfm2(src: list[dict], org: list[list[bool]]) -> tuple[list[dict], list[list[bool]], int]:
    """Les messages de la source au format OpenAI que le client enverrait (arguments en chaîne JSON, contenu None gardé),
    préparés comme charge.lfm2.preparer (session à part, contenus de l'assistant sans espaces de tête ni de fin) ;
    l'origine des appels suit le décalage d'un message."""
    m = separer_session(json.loads(json.dumps(src)))
    m, n = normaliser_assistant(m)
    decal = len(m) - len(src)
    return m, [[]] * decal + [list(o) for o in org], n


def sans_enchaines(m: dict, org: list[bool]) -> dict:
    """Le message de l'assistant réduit à ce que le modèle a généré (appels enchaînés par le code retirés)."""
    y = dict(m)
    if m.get("tool_calls"):
        y["tool_calls"] = [tc for tc, g in zip(m["tool_calls"], org) if g]
    return y


def sequences(messages: list[dict], org: list[list[bool]]) -> list[dict]:
    """Découpe en séquences d'entraînement : [{"cibles": [i…], "messages": […]}]. Une séquence s'arrête après une
    cible suivie d'appels enchaînés ; son dernier message est réduit à la part générée."""
    premier = next(i for i, m in enumerate(messages) if m["role"] == "user")
    cibles = [i for i, m in enumerate(messages) if m["role"] == "assistant" and i > premier]
    out, cour = [], []
    for i in cibles:
        cour.append(i)
        if not all(org[i]) or i == cibles[-1]:
            msgs = messages[:i] + [sans_enchaines(messages[i], org[i])]
            out.append({"cibles": cour, "messages": msgs})
            cour = []
    return out


# ───────────────────────────────────────────── outillage réel (tokenizer, gabarit, analyseur, rendu servi)
# Empreintes figées le 21/11 des fichiers de vLLM que la porte utilise, sur le clone au commit 5df63a7 (v0.32.0). Elles
# ne sont pas comparées aux objets git (pas d'accès git hors du dépôt depuis la session) : une modification locale
# postérieure au 21/11, elle, arrête tout.
FICHIERS_VLLM = {
    "vllm/tool_parsers/lfm2_tool_parser.py": "6a70a5606aa0db8cde484bf900ac2b6d6192876907938d7ca6a13132ce1336ef",
    "vllm/tool_parsers/utils.py": "fd857fcf8569a8361c237682e0c2ccfbbb2cc92fa8f6f02a67919fd77e04562d",
    "vllm/tool_parsers/abstract_tool_parser.py": "6c55c28eaa73742391045cdef614cf2eb5fbcf789fdc12769db518fdf9545d2e",
    "vllm/renderers/chat_utils.py": "9a5d1db66e15285303987073f0c69c3ef3b4745e8c4ab71b9b063f1579fb2061",
    "vllm/renderers/hf.py": "da50b54985ba82cb261db3e1eda304e2e0c8f8fd484baacc35cf94eb2a783043",
    "vllm/entrypoints/openai/chat_completion/protocol.py": "8744d5e2004b2d376e34cf17de51c919bca6d81b0cc8392da138db1ef05a7c61",
    "vllm/v1/engine/detokenizer.py": "b9e23b5714b80fbccbff3149541f690bc3ff1d41b064f27bfa7fe85b2bc15476"}


def epinglage_vllm(src: pathlib.Path = VLLM_SRC, commit: str = VLLM_COMMIT, attendues: dict = FICHIERS_VLLM) -> dict:
    """Le vLLM importé est la source épinglée : modules chargés depuis `src`, HEAD du clone = le commit de la v0.32.0, et
    les empreintes des fichiers réellement utilisés (relevées pour le rapport). Sinon, arrêt."""
    import importlib
    for mod in (f[:-3].replace("/", ".") for f in attendues):
        chemin = pathlib.Path(importlib.import_module(mod).__file__).resolve()
        if pathlib.Path(src).resolve() not in chemin.parents:
            raise SystemExit(f"{mod} importé depuis {chemin}, pas depuis la source épinglée {src}")
    tete = (pathlib.Path(src) / ".git" / "HEAD").read_text().strip()
    if tete != commit:
        raise SystemExit(f"la source de vLLM est à {tete}, pas au commit épinglé {commit}")
    vues = {f: empreinte_fichier(pathlib.Path(src) / f) for f in attendues}
    autres = {f: h for f, h in vues.items() if h != attendues[f]}
    if autres:
        raise SystemExit(f"fichiers de vLLM modifiés depuis l'épinglage : {sorted(autres)}")
    return {"commit": tete, "fichiers": vues}

class Outillage:
    """Le vrai tokenizer de LFM2 (transformers, sur CPU), le gabarit épinglé, la préparation des messages de vLLM 0.32
    (renderers.chat_utils.parse_chat_messages) et son analyseur d'appels (tool_parsers.lfm2_tool_parser), importés de la
    source locale à l'étiquette v0.32.0. Un second rendu, indépendant de transformers et de vLLM (jinja2 seul, comme
    charge.convertir_rejeu), doit donner le même texte."""

    def __init__(self, dossier: pathlib.Path | str = LFM2["dossier"], outils: list | None = None,
                 empreintes: dict | None = LFM2["sha256"]):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        dossier = pathlib.Path(dossier)
        self.empreintes = {f: hashlib.sha256((dossier / f).read_bytes()).hexdigest() for f in sorted(os.listdir(dossier))
                           if (dossier / f).is_file()}
        if empreintes is not None:
            for f, h in empreintes.items():
                if self.empreintes.get(f) != h:
                    raise SystemExit(f"{dossier}/{f} : empreinte {self.empreintes.get(f)} ≠ épinglée {h}")
        import transformers
        from vllm.renderers.chat_utils import parse_chat_messages
        from vllm.tool_parsers.lfm2_tool_parser import Lfm2ToolParser
        import vllm.tool_parsers.lfm2_tool_parser as mod
        self.source_analyseur = os.path.abspath(mod.__file__)
        self.transformers = transformers.__version__
        self.tok = transformers.AutoTokenizer.from_pretrained(str(dossier), local_files_only=True)
        self.gabarit = (dossier / "chat_template.jinja").read_text(encoding="utf-8")
        self._parse = parse_chat_messages
        self._Analyseur = Lfm2ToolParser
        import types
        self._mc = types.SimpleNamespace(multimodal_config=None, enable_prompt_embeds=False)
        from charge.convertir_rejeu import CibleLocale
        self._jinja = CibleLocale._environnement().from_string(self.gabarit)
        self.outils = outils
        self.ids = {s: self.tok.convert_tokens_to_ids(s) for s in SPECIAUX}
        self.bos, self.eos = self.tok.bos_token_id, self.tok.eos_token_id
        if (self.bos, self.eos) != (BOS_ID, EOS_ID) or len(set(self.ids.values())) != len(SPECIAUX):
            raise SystemExit(f"jetons spéciaux inattendus : BOS {self.bos}, EOS {self.eos}, {self.ids}")
        self.vllm = epinglage_vllm()

    # -- le rendu servi : vLLM prépare les messages, transformers applique le gabarit (renderers/hf.py)
    def conversation_servie(self, messages):
        conv, _, _ = self._parse(json.loads(json.dumps(messages)), self._mc, "string")
        return conv

    def outils_servis(self):
        """Les outils tels que vLLM les passe au gabarit : validés par ChatCompletionToolsParam puis model_dump()
        (renderers/online_renderer.py, l. 287), pas la liste brute du client."""
        if self.outils is None:
            return None
        cle = json.dumps(self.outils, ensure_ascii=False)
        if getattr(self, "_cle_outils", None) != cle:
            from vllm.entrypoints.openai.chat_completion.protocol import ChatCompletionToolsParam
            self._servis = [ChatCompletionToolsParam.model_validate(t).model_dump() for t in self.outils]
            self._cle_outils = cle
        return self._servis

    def servi(self, messages, generation: bool) -> str:
        return self.tok.apply_chat_template(self.conversation_servie(messages), tools=self.outils_servis(),
                                            add_generation_prompt=generation, tokenize=False)

    def servi_ids(self, messages, generation: bool) -> list[int]:
        return list(self.tok.apply_chat_template(self.conversation_servie(messages), tools=self.outils_servis(),
                                                 add_generation_prompt=generation, tokenize=True, return_dict=False))

    # -- le second rendu, indépendant : nos messages (arguments en dictionnaire par json_strict, None → ""), jinja2 seul
    def nous(self, messages, generation: bool) -> str:
        prep = []
        for m in json.loads(json.dumps(messages)):
            y = {"role": m["role"], "content": m.get("content") if m.get("content") is not None else ""}
            if m.get("tool_calls"):
                y["tool_calls"] = [{"id": t.get("id"), "type": "function",
                                    "function": {"name": t["function"]["name"],
                                                 "arguments": json_strict(t["function"].get("arguments") or "{}")}}
                                   for t in m["tool_calls"]]
            if m["role"] == "tool":
                y["tool_call_id"] = m.get("tool_call_id")
            prep.append(y)
        return self._jinja.render(messages=prep, tools=self.outils, add_generation_prompt=generation,
                                  bos_token=self.tok.bos_token, eos_token=self.tok.eos_token)

    def encoder(self, texte: str):
        e = self.tok(texte, add_special_tokens=False, return_offsets_mapping=True)
        return list(e["input_ids"]), [tuple(x) for x in e["offset_mapping"]]

    def decoder(self, ids) -> str:
        return self.tok.decode(list(ids), skip_special_tokens=False)

    # -- l'analyseur d'appels de vLLM 0.32, tel quel
    def analyser(self, sortie: str):
        r = self._Analyseur(self.tok).extract_tool_calls(sortie, None)
        return r.tools_called, [(t.function.name, t.function.arguments) for t in r.tool_calls], r.content

    def analyser_flux(self, ids: list[int], pas: int = 1):
        """Le chemin en flux (le banc appelle en flux : charge/modele.py), par paquets de `pas` jetons comme
        --stream-interval ; accumulé comme le client du banc (contenu concaténé, appels par index)."""
        p = self._Analyseur(self.tok)
        contenu, appels = [], {}
        prec_t, prec_ids = "", []
        k = 0
        while k < len(ids):
            k = min(len(ids), k + pas)
            cur_ids = ids[:k]
            cur_t = self.decoder(cur_ids)
            # comme le détokeniseur incrémental de vLLM : un caractère UTF-8 coupé entre deux jetons attend le suivant
            while cur_t.endswith("�") and k < len(ids):
                k += 1
                cur_ids = ids[:k]
                cur_t = self.decoder(cur_ids)
            d = p.extract_tool_calls_streaming(prec_t, cur_t, cur_t[len(prec_t):], prec_ids, cur_ids,
                                               cur_ids[len(prec_ids):], None)
            if d is not None:
                if d.content:
                    contenu.append(d.content)
                for tc in d.tool_calls or []:
                    a = appels.setdefault(tc.index, {"nom": "", "args": []})
                    if tc.function is not None and tc.function.name:
                        a["nom"] += tc.function.name
                    if tc.function is not None and tc.function.arguments:
                        a["args"].append(tc.function.arguments)
            prec_t, prec_ids = cur_t, cur_ids
        return bool(appels), [(a["nom"], "".join(a["args"])) for _, a in sorted(appels.items())], "".join(contenu) or None


# ───────────────────────────────────────────── dé-rendu (texte LFM2 → blocs) pour comparer à la source
_BLOC = re.compile(r"<\|im_start\|>(system|user|assistant|tool)\n(.*?)<\|im_end\|>(\n?)", re.S)


def blocs(texte: str) -> list[tuple[str, str, int, int]]:
    """[(rôle, corps, début du corps, fin de <|im_end|>)] ; le texte doit être couvert entièrement (après le BOS)."""
    out, pos = [], len("<|startoftext|>") if texte.startswith("<|startoftext|>") else 0
    for m in _BLOC.finditer(texte):
        if m.start() != pos:
            return out + [("?", texte[pos:m.start()], pos, m.start())]
        out.append((m.group(1), m.group(2), m.start(2), m.end(2) + len(FIN)))
        pos = m.end()
    if pos != len(texte):
        out.append(("?", texte[pos:], pos, len(texte)))
    return out


def corps_attendu(m: dict, outils: list | None, premier_systeme: bool) -> str:
    """Ce que le corps d'un bloc doit contenir, écrit depuis la source (pas depuis le gabarit) : le contenu exact, les
    outils en JSON à la fin du premier système, la réponse d'outil entre ses balises, le contenu d'un message d'appels
    (s'il y en a) devant la liste des appels (relue à part, par l'analyseur)."""
    c = m.get("content")
    if m["role"] == "system" and premier_systeme and outils:
        return (c + "\n" if c else "") + "List of tools: <|tool_list_start|>[" + \
            ", ".join(json.dumps(t, ensure_ascii=False) for t in outils) + "]<|tool_list_end|>"
    if m["role"] == "tool":
        return "<|tool_response_start|>" + c + "<|tool_response_end|>"
    if m["role"] == "assistant" and m.get("tool_calls"):
        return c or ""
    return c


def appels_source(m: dict) -> list[tuple[str, object]]:
    return [(t["function"]["name"], json_strict(t["function"].get("arguments") or "{}")) for t in m.get("tool_calls") or []]


def comparer_appels(attendus, relus, c: Constats, controle: str, ident: str) -> None:
    ok = len(attendus) == len(relus)
    for (n1, a1), (n2, s2) in zip(attendus, relus):
        try:
            a2 = json_strict(s2)
        except ValueError:
            a2 = None
        ok = ok and n1 == n2 and egal_strict(a1, a2)
        if not (n1 == n2 and egal_strict(a1, a2)):
            c.ko(controle + "_detail", f"{ident} : {n1}({a1!r}) relu {n2}({s2})")
    c.verifier(controle, ok, f"{ident} : {len(attendus)} appels attendus, {len(relus)} relus")


# ───────────────────────────────────────────── une conversation
def construire_conversation(rec: dict, org: list[list[bool]], o: Outillage, c: Constats,
                            longueur_max: int = LONGUEUR_MAX, flux: bool = True, n_appels_journal: int | None = None) -> tuple[list[dict], dict]:
    """Les séquences d'une conversation (jetons, cibles en positions de jetons) et ses messages relus (ce que le client
    du banc reconstruirait des sorties du modèle, appels enchaînés par le code ajoutés tels quels), en vérifiant tout."""
    ident = rec["id"]
    msgs, org, n_norm = messages_lfm2(rec["messages"], org)
    from charge.lfm2 import preparer
    c.verifier("preparation_client", preparer(rec["messages"]) == msgs, f"{ident} : charge.lfm2.preparer diffère du corpus")
    controler_structure(msgs, c, ident)
    # les cibles attendues, établies sans le découpage : tous les messages de l'assistant après le premier message du
    # client (l'accueil fixe exclu), autant que d'appels au modèle dans le journal
    premier = next(i for i, m in enumerate(msgs) if m["role"] == "user")
    attendues = [i for i, m in enumerate(msgs) if m["role"] == "assistant" and i > premier]
    if n_appels_journal is not None:
        c.verifier("cibles_journal", len(attendues) == n_appels_journal, f"{ident} : {len(attendues)} / {n_appels_journal}")
    relus, couverts, debut_seq = {}, [], 0
    sortie = []
    for k, s in enumerate(sequences(msgs, org)):
        ms = s["messages"]
        texte_n = o.servi(ms, False)
        c.verifier("deux_rendus", texte_n == o.nous(ms, False), f"{ident} séquence {k}")
        if not c.verifier("fin_de_sequence", texte_n.endswith(FIN + "\n"), f"{ident} séquence {k}"):
            continue
        texte = texte_n[:-1]                                   # le « \n » d'après la dernière fin n'est jamais généré
        ids, offs = o.encoder(texte)
        # BOS une seule fois, au début ; les jetons du service = les nôtres (puis le « \n » final)
        c.verifier("bos_unique", ids[:1] == [o.bos] and ids.count(o.bos) == 1, f"{ident} séquence {k} : {ids.count(o.bos)} BOS")
        sid = o.servi_ids(ms, False)
        c.verifier("jetons_service", sid[:len(ids)] == ids and o.decoder(sid[len(ids):]) == "\n", f"{ident} séquence {k}")
        for sp in SPECIAUX:
            c.verifier("speciaux_atomiques", texte.count(sp) == ids.count(o.ids[sp]), f"{ident} séquence {k} : {sp}")
        c.verifier("longueur", len(ids) <= longueur_max, f"{ident} séquence {k} : {len(ids)} jetons")
        # dé-rendu : chaque bloc = la source
        bl = blocs(texte)
        c.verifier("derendu_roles", [b[0] for b in bl] == [m["role"] for m in ms], f"{ident} séquence {k}")
        for j, (b, m) in enumerate(zip(bl, ms)):
            attendu = corps_attendu(m, o.outils, j == 0)
            corps = b[1]
            if m["role"] == "assistant" and m.get("tool_calls"):
                corps = corps.split(DEBUT_APPEL)[0]
                c.verifier("derendu_appel_present", DEBUT_APPEL in b[1] and b[1].endswith(FIN_APPEL), f"{ident} message {j}")
            c.verifier("derendu_contenus", corps == attendu, f"{ident} message {j} ({m['role']}) : {corps[:60]!r} / {str(attendu)[:60]!r}")
        # les cibles : prompt servi, préfixes, positions
        debuts = {a: t for t, (a, _) in enumerate(offs)}
        fins = {b: t for t, (_, b) in enumerate(offs)}
        cibles, pieces, pos = [], [], 0
        for i in s["cibles"]:
            p = o.servi(ms[:i], True)
            c.verifier("deux_rendus", p == o.nous(ms[:i], True), f"{ident} message {i} (prompt)")
            r = texte_n if i == len(ms) - 1 else o.servi(ms[:i + 1], False)
            ok = c.verifier("prefixes", texte_n.startswith(p) and texte_n.startswith(r) and r.endswith(FIN + "\n")
                            and len(r) > len(p) and p.endswith("<|im_start|>assistant\n") and len(p) >= pos,
                            f"{ident} message {i}")
            if not ok:
                continue
            ca, cb = len(p), len(r) - 1
            ta, tb = debuts.get(ca), fins.get(cb)
            if not c.verifier("frontieres", ta is not None and tb is not None, f"{ident} message {i} : jeton à cheval"):
                continue
            tb += 1
            # pas d'information future : le contexte d'entraînement de la cible = le prompt servi, jeton pour jeton
            c.verifier("contexte_servi", o.servi_ids(ms[:i], True) == ids[:ta], f"{ident} message {i}")
            t = texte[ca:cb]
            ti, _ = o.encoder(t)
            c.verifier("additivite", ids[ta:tb] == ti, f"{ident} message {i}")
            c.verifier("eos_cible", t.endswith(FIN) and ids[tb - 1] == o.eos and ids[ta:tb].count(o.eos) == 1, f"{ident} message {i}")
            for sp in SPECIAUX:
                if sp not in SPECIAUX_CIBLE:
                    c.verifier("speciaux_cible", sp not in t, f"{ident} message {i} : {sp}")
            for rg in RESIDUS_GEMMA:
                c.verifier("residus_gemma", rg not in t, f"{ident} message {i} : {rg}")
            corps = t[:-len(FIN)]
            c.verifier("contenu_null", corps.strip() not in ("", "null", "None"), f"{ident} message {i} : {corps[:40]!r}")
            if texte[pos:ca]:
                pieces.append((texte[pos:ca], False))
            pieces.append((t, True))
            pos = cb
            cibles.append([ta, tb])
            couverts.append(i)
            # l'analyseur de vLLM 0.32 sur la sortie (le texte de la cible sans le jeton d'arrêt, que vLLM retire)
            m = ms[i]
            attendus = appels_source(m)
            appele, lus, contenu = o.analyser(corps)
            c.verifier("analyseur_appel_detecte", appele == bool(attendus), f"{ident} message {i} : {corps[:80]!r}")
            comparer_appels(attendus, lus, c, "analyseur_appels", f"{ident} message {i}")
            src_c = m.get("content")
            if attendus:
                c.verifier("analyseur_contenu", (contenu or "") == (src_c or ""), f"{ident} message {i} : {contenu!r} / {src_c!r}")
                bloc = corps.split(DEBUT_APPEL, 1)[1].split(FIN_APPEL, 1)[0].strip()
                try:
                    ast.parse(bloc)
                    c.vu("analyseur_sans_reecriture")
                except (SyntaxError, ValueError):
                    c.ko("analyseur_sans_reecriture", f"{ident} message {i} : {bloc[:120]}")
                c.verifier("pas_de_json", not bloc.startswith("[{"), f"{ident} message {i}")
            else:
                c.verifier("analyseur_contenu", contenu == src_c == corps, f"{ident} message {i}")
            if flux:
                for pas in (1, 4):
                    fa, fl, fc = o.analyser_flux(ids[ta:tb - 1], pas)
                    c.verifier("flux_appel_detecte", fa == bool(attendus), f"{ident} message {i} pas {pas}")
                    comparer_appels(attendus, fl, c, "flux_appels", f"{ident} message {i} pas {pas}")
                    c.verifier("flux_contenu", (fc or "") == (src_c or ""), f"{ident} message {i} pas {pas} : {fc!r}")
            # le message relu, tel que le client du banc le reconstruit (appels enchaînés par le code en plus)
            enchaines = [tc for tc, g in zip(msgs[i].get("tool_calls") or [], org[i]) if not g]
            relus[i] = {"role": "assistant", "content": contenu if attendus else corps,
                        "tool_calls": [{"id": f"relu_{i}_{q}", "type": "function", "function": {"name": n, "arguments": a}}
                                       for q, (n, a) in enumerate(lus)] + enchaines}
        if pos < len(texte):
            pieces.append((texte[pos:], False))
        # tokenisation additive de tous les morceaux ; masque exact
        tout = []
        for t, _ in pieces:
            tout += o.encoder(t)[0]
        c.verifier("additivite", tout == ids, f"{ident} séquence {k} (morceaux)")
        sup = [False] * len(ids)
        for a, b in cibles:
            for q in range(a, b):
                sup[q] = True
        interdits = {o.bos, o.ids["<|im_start|>"], o.ids["<|tool_response_start|>"], o.ids["<|tool_response_end|>"],
                     o.ids["<|tool_list_start|>"], o.ids["<|tool_list_end|>"], o.ids["<|pad|>"]}
        c.verifier("masque_jetons", not any(sup[q] and ids[q] in interdits for q in range(len(ids))), f"{ident} séquence {k}")
        c.verifier("masque_fins", sum(1 for q in range(len(ids)) if sup[q] and ids[q] == o.eos) == len(cibles),
                   f"{ident} séquence {k}")
        # rôle de chaque caractère supervisé : dans un bloc assistant cible, du début du corps à la fin de <|im_end|>
        # les blocs à superviser sont établis depuis le dé-rendu, sans s["cibles"] : tous les blocs de l'assistant
        # après le premier client et après la dernière cible de la séquence précédente
        cibles_bloc = {(b[2], b[3]) for j, b in enumerate(bl) if b[0] == "assistant" and j > premier and j >= debut_seq}
        car = {(offs[a][0], offs[b - 1][1]) for a, b in cibles}
        c.verifier("masque_roles", car == cibles_bloc and len(cibles) == len(cibles_bloc), f"{ident} séquence {k}")
        debut_seq = len(ms)
        sortie.append({"id": ident, "k": k, "tache": rec["tache"], "scenario": rec["scenario"], "graine": rec["graine"],
                       "input_ids": ids, "cibles": cibles, "messages_cibles": list(s["cibles"]), "n": len(ids),
                       "n_cibles": sum(b - a for a, b in cibles), "sha256": sha(ids)})
    # messages relus de toute la conversation (source, avec les messages de l'assistant remplacés)
    # chaque cible attendue supervisée exactement une fois ; aucun repli sur le message d'origine
    c.verifier("cibles_exactement_une_fois", couverts == attendues, f"{ident} : couvertes {couverts}, attendues {attendues}")
    ok = c.verifier("relus_complets", sorted(relus) == attendues, ident)
    rel = [relus[i] if i in relus else m for i, m in enumerate(msgs)] if ok else None
    return sortie, {"id": ident, "tache": rec["tache"], "graine": rec["graine"], "scenario": rec["scenario"],
                    "normalises": n_norm, "messages": rel}


def etiquettes(s: dict, ignore: int = -100) -> list[int]:
    """Le contrat avec l'entraîneur : `input_ids` tels quels, et des étiquettes ALIGNÉES sur eux (étiquette[t] =
    input_ids[t] si t est dans une cible [a, b), `ignore` ailleurs). Le décalage causal (logits en t-1 → jeton t) est
    celui que fait la perte de transformers (ForCausalLMLoss) : ne pas décaler une seconde fois."""
    lab = [ignore] * len(s["input_ids"])
    for a, b in s["cibles"]:
        lab[a:b] = s["input_ids"][a:b]
    return lab


def relire_sequence(s: dict, o: Outillage, c: Constats, longueur_max: int = LONGUEUR_MAX) -> None:
    """Relecture d'une séquence ÉCRITE (après aller-retour JSON), indépendante de la construction : ce que
    l'entraînement lira. BOS unique en tête ; cibles croissantes, disjointes, dans les bornes ; chaque cible commence
    juste après « <|im_start|>assistant\\n », finit par <|im_end|> (un seul) et ne contient aucun jeton interdit ; le
    « \\n » d'après une cible n'est pas supervisé ; aucun jeton de remplissage ; longueur et décomptes exacts."""
    ids, cb = s["input_ids"], s["cibles"]
    ident = f"{s['id']} séquence {s['k']}"
    c.verifier("relu_bos", ids[:1] == [o.bos] and ids.count(o.bos) == 1, ident)
    c.verifier("relu_longueur", 0 < len(ids) == s["n"] <= longueur_max, f"{ident} : {len(ids)}")
    c.verifier("relu_pas_de_remplissage", o.ids["<|pad|>"] not in ids, ident)
    entete = o.encoder("<|im_start|>assistant\n")[0]
    interdits = {o.bos, o.ids["<|im_start|>"], o.ids["<|tool_response_start|>"], o.ids["<|tool_response_end|>"],
                 o.ids["<|tool_list_start|>"], o.ids["<|tool_list_end|>"], o.ids["<|pad|>"]}
    fin_prec = 0
    for a, b in cb:
        ok = fin_prec <= a < b <= len(ids)
        c.verifier("relu_cibles_bornes", ok, f"{ident} : [{a}, {b})")
        if not ok:
            continue
        c.verifier("relu_cible_apres_entete", ids[a - len(entete):a] == entete, f"{ident} : [{a}, {b})")
        c.verifier("relu_cible_eos", ids[b - 1] == o.eos and ids[a:b].count(o.eos) == 1, f"{ident} : [{a}, {b})")
        c.verifier("relu_cible_jetons", not any(t in interdits for t in ids[a:b]), f"{ident} : [{a}, {b})")
        c.verifier("relu_apres_cible", b == len(ids) or o.decoder(ids[b:b + 1]) == "\n", f"{ident} : [{a}, {b})")
        fin_prec = b
    c.verifier("relu_decompte", s["n_cibles"] == sum(b - a for a, b in cb) and len(cb) > 0, ident)
    c.verifier("relu_fin", bool(cb) and cb[-1][1] == len(ids), f"{ident} : la séquence finit sur sa dernière cible")


# ───────────────────────────────────────────── étape « construire » (venv CPU de vLLM)
def histogramme(valeurs, bornes=(1024, 2048, 4096, 6144, 7168, 8192, 10240, 12288, 16384, 24576, 32768)) -> dict:
    h = collections.Counter()
    for v in valeurs:
        h[next((f"≤{b}" for b in bornes if v <= b), f">{bornes[-1]}")] += 1
    return {k: h[k] for k in [f"≤{b}" for b in bornes] + [f">{bornes[-1]}"] if h[k]}


def prefixe_commun(listes: list[list[int]]) -> int:
    if not listes:
        return 0
    a, b = min(listes), max(listes)
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def prefixe_chemin_porte0(recs: list[dict], o: Outillage) -> int:
    """Le préfixe commun que donne le chemin de la porte 0 (charge.convertir_rejeu : prompt rendu par Gemma, puis messages
    ET outils relus depuis ce texte, session à part, rendu LFM2) sur nos premières conversations. Il doit retrouver les
    6 521 jetons mesurés à la porte 0 : c'est la preuve que notre système est celui que le 31B a reçu ; l'écart avec
    notre préfixe vient des outils relus du rendu Gemma (champs « title » perdus), pas de notre rendu."""
    from charge import convertir_rejeu as cv
    from outils.distillation_donnees import Rendu
    rg, garde, ids = Rendu(), o.outils, []
    try:
        for r in recs:
            m2, outils2 = cv.analyser_gemma(rg(r["messages"][:3], garde, True))
            o.outils = outils2
            ids.append(o.servi_ids(cv.separer_session(m2), True))
    finally:
        o.outils = garde
    return prefixe_commun(ids)


def construire(export: pathlib.Path = EXPORT, journal: pathlib.Path = JOURNAL, textes: pathlib.Path = TEXTES,
               sortie: pathlib.Path = SORTIE, limite: int | None = None, flux: bool = True, o: Outillage | None = None) -> dict:
    sortie = pathlib.Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    outils = json.load(open(export / "outils.json", encoding="utf-8"))
    o = o or Outillage(outils=outils)
    o.outils = outils
    c = Constats()
    c.verifier("outils_service", json.dumps(o.outils_servis(), ensure_ascii=False) == json.dumps(outils, ensure_ascii=False),
               "les outils validés par vLLM diffèrent de la liste du banc")
    tx = {t["conv"]: t for t in lire_jsonl(textes)}
    appels = collections.defaultdict(list)
    for a in lire_jsonl(journal):
        if a.get("type") == "appel" and a.get("statut") == "ok":
            appels[a["conv"]].append(a)
    longueurs, par_scen, n_cibles, n_seq, n_conv = [], collections.defaultdict(list), 0, 0, 0
    premiers, vus_sha, n_norm, systeme1 = [], set(), 0, None
    cibles_par_scen = collections.Counter()
    for f in ("construction.json", "porte.json"):          # un ancien rapport ne survit jamais à une reconstruction
        (sortie / f).unlink(missing_ok=True)
    source_avant, outils_avant = empreinte_fichier(sortie / "source.jsonl"), empreinte_fichier(export / "outils.json")
    with open(sortie / "corpus.jsonl.tmp", "w", encoding="utf-8") as fc, open(sortie / "relus.jsonl.tmp", "w", encoding="utf-8") as fr:
        # la source : l'export du 17/11 au système corrigé par l'étape « provenance » (consignes de la variante)
        for q, rec in enumerate(lire_jsonl(sortie / "source.jsonl")):
            if limite is not None and q >= limite:
                break
            n_conv += 1
            org = controler_jointure(rec, tx.get(rec["id"]), appels.get(rec["id"], []), c)
            if org is None:
                continue
            seqs, rel = construire_conversation(rec, org, o, c, flux=flux, n_appels_journal=len(appels.get(rec["id"], [])))
            for s in seqs:
                c.verifier("doublons_sequences", s["sha256"] not in vus_sha, s["id"])
                vus_sha.add(s["sha256"])
                longueurs.append(s["n"])
                par_scen[s["scenario"]].append(s["n"])
                n_cibles += len(s["cibles"])
                cibles_par_scen[s["scenario"]] += s["n_cibles"]
                if s["k"] == 0:
                    premiers.append(s["input_ids"])
                ligne = json.dumps(s)
                relire_sequence(json.loads(ligne), o, c)
                fc.write(ligne + "\n")
                n_seq += 1
            n_norm += rel["normalises"]
            if systeme1 is None:
                systeme1 = separer_session(rec["messages"])[0]
            fr.write(json.dumps(rel, ensure_ascii=False) + "\n")
    c.verifier("fichiers_stables", (source_avant, outils_avant) == (empreinte_fichier(sortie / "source.jsonl"),
               empreinte_fichier(export / "outils.json")), "source ou outils remplacés pendant la construction")
    os.replace(sortie / "corpus.jsonl.tmp", sortie / "corpus.jsonl")
    os.replace(sortie / "relus.jsonl.tmp", sortie / "relus.jsonl")
    pc = prefixe_commun(premiers)
    # le préfixe commun doit couvrir tout le premier système (consignes, règlement, liste des outils) et l'ouverture du
    # bloc de session ; il s'arrête dans la référence de session, propre à chaque conversation
    debut = "<|startoftext|><|im_start|>system\n" + corps_attendu(systeme1, outils, True) + \
        "<|im_end|>\n<|im_start|>system\n<session>\nRéférence de session : S-" if systeme1 else None
    texte_pc = o.decoder(premiers[0][:pc]) if premiers else ""
    c.verifier("prefixe_couvre_systeme", debut is not None and texte_pc.startswith(debut[:-len("S-")])
               and len(texte_pc) <= len(debut) + 8, f"{len(texte_pc)} caractères, attendu ≈ {len(debut or '')}")
    p0 = prefixe_chemin_porte0([x for _, x in zip(range(3), lire_jsonl(sortie / "source.jsonl"))], o)
    c.verifier("prefixe_porte0_reconcilie", p0 == PREFIXE_PORTE0, f"chemin de la porte 0 : {p0} jetons, mesuré {PREFIXE_PORTE0}")
    r = {"etape": "construire", "prefixe_chemin_porte0": p0, "lfm2": {k: str(v) for k, v in LFM2.items() if k != "sha256"},
         "empreintes_fichiers_lfm2": o.empreintes, "transformers": o.transformers, "analyseur": o.source_analyseur,
         "vllm": o.vllm, "tokenizers": __import__("tokenizers").__version__,
         "vllm_commit_attendu": VLLM_COMMIT, "conversations": n_conv, "sequences": n_seq, "cibles": n_cibles,
         "jetons": sum(longueurs), "jetons_cibles": sum(cibles_par_scen.values()),
         "jetons_cibles_par_scenario": dict(sorted(cibles_par_scen.items())),
         "longueur_max": max(longueurs, default=0), "longueur_max_par_scenario": {k: max(v) for k, v in sorted(par_scen.items())},
         "histogramme_longueurs": histogramme(longueurs), "prefixe_commun": pc, "prefixe_porte0": PREFIXE_PORTE0,
         "contenus_assistant_normalises": n_norm,
         "flux": flux, "limite": limite, "constats": c.resume(),
         "corpus_sha256": empreinte_fichier(sortie / "corpus.jsonl"), "relus_sha256": empreinte_fichier(sortie / "relus.jsonl"),
         "source_sha256": source_avant, "outils_sha256": outils_avant}
    json.dump(r, open(sortie / "construction.json", "w"), ensure_ascii=False, indent=1)
    return r


def lecture(sortie: pathlib.Path = SORTIE, n: int = 10, o: Outillage | None = None) -> pathlib.Path:
    """Dix séquences à lire à l'œil (contrôle 9 de Fable) : les plus longues, celles aux cibles les plus chargées en
    appels, des appels parallèles, et deux tirées au hasard (graine fixe) ; les cibles entre ⟦ et ⟧, le système coupé."""
    import random
    o = o or Outillage(outils=json.load(open(EXPORT / "outils.json", encoding="utf-8")))
    seqs = list(lire_jsonl(pathlib.Path(sortie) / "corpus.jsonl"))
    ap = o.ids[DEBUT_APPEL]

    def appels_max(s):
        return max(o.decoder(s["input_ids"][a:b]).count("), ") + 1 if ap in s["input_ids"][a:b] else 0 for a, b in s["cibles"])
    choix = sorted(seqs, key=lambda s: -s["n"])[:3] + sorted(seqs, key=lambda s: -appels_max(s))[:3] + \
        sorted(seqs, key=lambda s: -len(s["cibles"]))[:2] + random.Random(2111).sample(seqs, min(len(seqs), 12))
    lignes, vus = [], set()
    choix = [s for s in choix if not ((s["id"], s["k"]) in vus or vus.add((s["id"], s["k"])))]
    for s in choix[:n]:
        ids, pos, morceaux = s["input_ids"], 0, []
        for a, b in s["cibles"]:
            morceaux += [o.decoder(ids[pos:a]), "⟦" + o.decoder(ids[a:b]) + "⟧"]
            pos = b
        morceaux.append(o.decoder(ids[pos:]))
        t = "".join(morceaux)
        coupe = t.find("<|im_start|>system\n<session>")
        lignes.append(f"=== {s['id']} séquence {s['k']} : {s['n']} jetons, {len(s['cibles'])} cibles, {s['n_cibles']} jetons cibles\n"
                      f"[… système, règlement et outils coupés : {coupe} caractères …]\n{t[coupe:]}\n")
    f = pathlib.Path(sortie) / "lecture.txt"
    f.write_text("\n".join(lignes), encoding="utf-8")
    return f


# ───────────────────────────────────────────── étape « provenance » (venv du banc)
def variante_de_la_seance(journal: pathlib.Path = JOURNAL) -> str:
    """La variante de l'agent jouée par la séance (en-tête du journal), posée dans BANQUE_VARIANTE avant de construire le
    banc local : le règlement et les outils en dépendent (sans elle, l'empreinte diffère et le système reconstruit
    ne serait pas celui servi)."""
    from mcp_banque.banque.variante import nom
    for x in lire_jsonl(journal):
        if x.get("type") == "seance":
            v = nom(frozenset((x.get("banc") or {}).get("variante") or []))
            os.environ["BANQUE_VARIANTE"] = v
            return v
    raise SystemExit(f"{journal} : pas d'en-tête de séance")


# Les qualités protégées de la séance source, qui DOIVENT être sur le disque et lisibles (registre explicite) ; les
# autres journaux « qualite* » trouvés sous les séances copiées s'y ajoutent, eux aussi lus sans erreur.
QUALITES_PROTEGEES = {
    SEANCE / "m1-g31" / "qualite" / "journal.jsonl": ("c7a4c27423a92930719b57a36ec9c4041c0770f0604ca8ca1416488947f6d592", 360),
    SEANCE / "m2-g26-distille" / "qualite" / "journal.jsonl": ("7f1f7ce33f1f3d7409a228723ded2bc581eea160cd6abfcff5473ec0ace63820", 360),
    SEANCE / "m3-g26-base" / "qualite" / "journal.jsonl": ("de1fd1dbc73085ae281758776de39139fd9f71f2ccb35d187573923a26783f84", 360)}


def graines_qualite_sur_disque(c: Constats, racine: pathlib.Path = CACHE / "seances",
                               protegees=QUALITES_PROTEGEES) -> set:
    """(tâche, graine) de toutes les conversations des qualités au calme : l'entraînement ne doit en contenir aucune.
    Un journal protégé absent, un journal illisible ou sans conversation est un écart (jamais ignoré en silence)."""
    vus = set()
    protegees_ = {pathlib.Path(x) for x in protegees}
    # (Sol, 2e relecture) un journal protégé tronqué mais valide se voit à son empreinte et à son effectif figés
    for j, attendu in (protegees.items() if isinstance(protegees, dict) else ()):
        h = empreinte_fichier(j)
        n = sum(1 for x in lire_jsonl(j) if x.get("type") == "conversation") if h else 0
        c.verifier("qualites_integres", (h, n) == attendu, f"{j} : {h} et {n} conversations, attendu {attendu}")
    chemins = list(dict.fromkeys([pathlib.Path(x) for x in protegees] + sorted(pathlib.Path(racine).glob("**/qualite*/journal.jsonl"))))
    for j in chemins:
        n = 0
        try:
            for x in lire_jsonl(j):
                if x.get("type") == "conversation" and x.get("conv"):
                    t, _, g = x["conv"].partition("#")
                    vus.add((t, g))
                    n += 1
        except (OSError, ValueError) as e:
            c.ko("qualites_lisibles", f"{j} : {type(e).__name__}")
            continue
        if j in protegees_ or n > 0:
            c.verifier("qualites_lisibles", n > 0, f"{j} : aucune conversation")
        else:                               # journal vide d'une séance coupée (0 octet) : rien à exclure, compté à part
            c.vu("qualites_vides_hors_registre")
    return vus


def controler_fuites(recs: list[dict], dev: dict, test: set, reservees: set, exclues: set, qualite: set,
                     c: Constats) -> None:
    """Intersections nulles : tâches de test, tâches réservées, graines de conversation des qualités (2026, 50 000
    premières), (tâche, graine) de toute qualité sur le disque ; tâche de développement et scénario cohérent."""
    for r in recs:
        c.verifier("fuite_tache_test", r["tache"] not in test, r["id"])
        c.verifier("fuite_tache_dev", r["tache"] in dev and dev[r["tache"]] == r["scenario"], r["id"])
        c.verifier("fuite_tache_reservee", r["tache"] not in reservees, r["id"])
        c.verifier("fuite_graine_qualite", r["graine"] not in exclues, r["id"])
        c.verifier("fuite_conversation_qualite", (r["tache"], str(r["graine"])) not in qualite, r["id"])
        c.verifier("fuite_identifiant", r["id"] == f"{r['tache']}#{r['graine']}", r["id"])


def controler_doublons(recs: list[dict], c: Constats) -> None:
    """Doublons exacts (identifiant, messages) et par trajectoire normalisée (sans système ni identifiants d'appels,
    espaces et casse écrasés)."""
    def norm(m):
        t = re.sub(r"\s+", " ", (m.get("content") or "")).strip().lower()
        return [m["role"], t, [(x["function"]["name"], json.dumps(json_strict(x["function"]["arguments"] or "{}"), sort_keys=True))
                               for x in m.get("tool_calls") or []]]
    ids, ex, tr = set(), set(), set()
    for r in recs:
        c.verifier("doublon_identifiant", r["id"] not in ids, r["id"])
        ids.add(r["id"])
        h = sha(r["messages"])
        c.verifier("doublon_exact", h not in ex, r["id"])
        ex.add(h)
        h = sha([norm(m) for m in r["messages"] if m["role"] != "system"])
        c.verifier("doublon_trajectoire", h not in tr, r["id"])
        tr.add(h)


TOKENIZER_GEMMA = CACHE / "tokenizers" / "gemma-4-31b-842da37" / "tokenizer.json"
COMMIT_SEANCE = DEPOT / "archives" / "seances" / SEANCE.name / f"{SEANCE.name}.commit"


def controler_code_de_seance(c: Constats, commit_fichier: pathlib.Path = COMMIT_SEANCE) -> None:
    """L'identité, pas seulement la longueur : au commit qui a lancé la séance du 17/11 (archives/…/.commit),
    mcp_banque/banque/agent.py (consignes, gabarit du système, bloc de session) est octet pour octet celui d'aujourd'hui,
    et charge/banc_e1.py écrivait déjà les consignes de la variante. Le règlement et les outils sont prouvés à part
    (empreinte de l'en-tête du journal)."""
    import subprocess
    commit = commit_fichier.read_text().strip() if commit_fichier.exists() else ""

    def montrer(f):
        r = subprocess.run(["git", "show", f"{commit}:{f}"], cwd=DEPOT, capture_output=True)
        return r.stdout if r.returncode == 0 else None
    agent = montrer("mcp_banque/banque/agent.py") if commit else None
    c.verifier("code_de_seance_consignes", agent is not None and agent == (DEPOT / "mcp_banque/banque/agent.py").read_bytes(),
               f"commit {commit or 'absent'}")
    banc = montrer("charge/banc_e1.py") if commit else None
    c.verifier("code_de_seance_variante", banc is not None and b"consignes=consignes(self.variante)" in banc, f"commit {commit or 'absent'}")


def systemes_servis(recs: list[dict], banc, journal: pathlib.Path, c: Constats,
                    tokenizer_gemma: pathlib.Path = TOKENIZER_GEMMA) -> list[dict]:
    """Les enregistrements avec le message système du banc (consignes de la variante active), chacun vérifié : il ne
    diffère de celui de l'export que par les consignes, et pour chaque appel du 31B le prompt rendu par le gabarit servi
    de Gemma, tokenisé par son tokenizer, a exactement le nombre de jetons que vLLM a compté (journal, tokens_entree)."""
    from mcp_banque.banque.agent import GABARIT, bloc_session, consignes
    from mcp_banque.banque.taches import instancier
    from mcp_banque.banque.variante import variante
    from outils.distillation_donnees import Rendu
    from tokenizers import Tokenizer
    tk = Tokenizer.from_file(str(tokenizer_gemma))
    rg = Rendu()
    outils = banc.outils
    v = variante()
    c_base, c_var = consignes(frozenset()), consignes(v)
    appels = collections.defaultdict(list)
    for a in lire_jsonl(journal):
        if a.get("type") == "appel" and a.get("statut") == "ok":
            appels[a["conv"]].append(a)
    out = []
    for r in recs:
        t2 = instancier(r["tache"], graine=r["graine"])
        try:
            session = t2.initial_state.initialization_data.agent_data.get("session")
        except AttributeError:
            session = None
        s = GABARIT.format(consignes=c_var, reglement=banc.politique.strip(), session=bloc_session(session))
        ancien = r["messages"][0]["content"]
        c.verifier("systeme_seules_consignes", ancien == banc.systeme(r["tache"], r["graine"])
                   and ancien.replace(c_base, c_var, 1) == s, r["id"])
        msgs = [{"role": "system", "content": s}] + r["messages"][1:]
        prem = next(i for i, m in enumerate(msgs) if m["role"] == "user")
        cib = [i for i, m in enumerate(msgs) if m["role"] == "assistant" and i > prem]
        js = sorted(appels.get(r["id"], []), key=lambda a: (a["tour"], a["rang"]))
        c.verifier("prompt_31b_appels", len(js) == len(cib), f"{r['id']} : {len(js)} appels, {len(cib)} cibles")
        for i, a in zip(cib, js):
            n = len(tk.encode(rg(msgs[:i], outils, True), add_special_tokens=False).ids)
            c.verifier("prompt_31b_jetons", n == a.get("tokens_entree"), f"{r['id']} message {i} : {n} contre {a.get('tokens_entree')}")
        out.append({k: x for k, x in dict(r, messages=msgs).items() if k != "morceaux"})
    return out


def appliquer_exclusions(recs: list[dict], octets: bytes, c: "Constats", sha_attendue: str | None = None,
                         attendues: int | None = None) -> tuple[list[dict], str]:
    """Retire les conversations listées (un id par ligne, suivi de la raison ; # pour un commentaire). La liste doit être
    celle épinglée, chaque id doit exister dans l'export, et l'effectif restant doit être celui attendu."""
    sha_attendue = EXCLUSIONS_SHA256 if sha_attendue is None else sha_attendue
    attendues = ATTENDUES if attendues is None else attendues
    h = hashlib.sha256(octets).hexdigest()
    ids = [l.split()[0] for l in octets.decode("utf-8").splitlines() if l.strip() and not l.startswith("#")]
    presents = {r["id"] for r in recs}
    c.verifier("exclusions_appliquees", h == sha_attendue, f"liste des exclusions {h[:16]}, épinglée {sha_attendue[:16]}")
    c.verifier("exclusions_appliquees", len(ids) == len(set(ids)) and set(ids) <= presents,
               f"{len(set(ids) - presents)} id absents de l'export, {len(ids) - len(set(ids))} doublons")
    ex = set(ids)
    gardes = [r for r in recs if r["id"] not in ex]
    c.verifier("exclusions_appliquees", len(gardes) == attendues, f"{len(gardes)} conversations après exclusion")
    return gardes, h


def controler_outils(octets: bytes, outils_banc, c: "Constats") -> str:
    """Compare les outils de l'export à ceux du banc (sérialisation ordonnée, ordre des clés compris) et rend l'empreinte
    des MÊMES octets ; un fichier illisible est un écart, jamais une exception silencieuse."""
    try:
        lus = json.loads(octets.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        c.verifier("outils_identiques", False, f"outils.json illisible : {e}")
    else:
        c.verifier("outils_identiques", json.dumps(lus, ensure_ascii=False) == json.dumps(outils_banc, ensure_ascii=False),
                   "outils.json ≠ outils du banc (ordre des clés compris)")
    return hashlib.sha256(octets).hexdigest()


def provenance(export: pathlib.Path = EXPORT, journal: pathlib.Path = JOURNAL, textes: pathlib.Path = TEXTES,
               sortie: pathlib.Path = SORTIE, manifeste_depot: pathlib.Path | None = MANIFESTE_DEPOT) -> dict:
    from outils import distillation_donnees as dd
    sortie = pathlib.Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    c = Constats()
    v = variante_de_la_seance(journal)
    banc = dd.BancLocal()
    m17 = json.load(open(export / "manifeste.json"))
    c.verifier("empreinte_reglement_outils", banc.empreinte == m17["empreinte_reglement_outils"],
               f"banc {banc.empreinte}, export {m17['empreinte_reglement_outils']}")
    # (Sol, 4e relecture) outils.json lu UNE fois : la comparaison au banc et l'empreinte certifiée portent sur les
    # mêmes octets ; la stabilité du fichier est revérifiée à la fin de l'étape.
    outils_sha = controler_outils((export / "outils.json").read_bytes(), banc.outils, c)
    # 1. le ré-export, aujourd'hui, depuis le journal et les textes copiés sur le Mac, avec les exclusions d'origine
    re_dir = sortie / "re-export"
    m = dd.exporter(str(journal), str(textes), str(re_dir), banc=banc, reserver=3, variante_attendue=v)
    for k in ("gardees", "cibles", "par_scenario", "refus", "taches_reservees", "graine_seance", "gabarit_sha256",
              "graines_de_conversation_exclues", "empreinte_officielle_comparee"):
        c.verifier("re_export_identique", m.get(k) == m17.get(k), f"{k} : {m.get(k)} / {m17.get(k)}")
    a = {r["id"]: r for r in lire_jsonl(re_dir / "donnees.jsonl")}
    recs = list(lire_jsonl(export / "donnees.jsonl"))
    c.verifier("effectif_attendu", len(recs) == ATTENDUES_EXPORT, f"{len(recs)} conversations")
    for r in recs:
        b = a.get(r["id"])
        c.verifier("re_export_identique", b is not None and b["messages"] == r["messages"] and b["morceaux"] == r["morceaux"],
                   r["id"])
    c.verifier("re_export_identique", set(a) == {r["id"] for r in recs}, "ensembles d'identifiants")
    # 2. fuites et doublons
    res = dd.reservees(banc.dev, 3)
    exclues = set(dd.graines_de_conversation(2026, dd.N_GRAINES_QUALITE))
    qualite = graines_qualite_sur_disque(c)
    controler_fuites(recs, banc.dev, banc.test, res, exclues, qualite, c)
    controler_doublons(recs, c)
    # (22/11) exclusions de l'audit sémantique, sur la liste épinglée par son empreinte
    recs, exclusions_sha = appliquer_exclusions(recs, EXCLUSIONS.read_bytes(), c)
    # couverture par scénario avant et après filtrage (« réussie » n'est pas « parfaite » : le filtre de l'export
    # exige aussi 0 action grave, le verdict détaillé tout vrai et aucun appel coupé)
    couverture = collections.defaultdict(lambda: {"jouees": 0, "reussies": 0, "reservees": 0, "gardees": 0})
    for x in lire_jsonl(journal):
        if x.get("type") == "conversation":
            s = couverture[x.get("scenario")]
            s["jouees"] += 1
            s["reussies"] += int(x.get("resultat") == "finie" and x.get("reussie") is True)
            s["reservees"] += int(x.get("tache") in res)
    for r in recs:
        couverture[r["scenario"]]["gardees"] += 1
    # 3. le système que le 31B a VRAIMENT reçu. L'export reconstruit le système avec les consignes SANS variante
    # (BancLocal.systeme : consignes(frozenset())), alors que le banc les écrit avec la variante de la séance
    # (charge/banc_e1.py, messages_initiaux : consignes(self.variante)) : il manque CONSIGNE_PARALLELE et
    # CONSIGNE_RIGUEUR. On le refait comme le banc, et on le prouve sur CHAQUE appel du 31B : jetons Gemma du prompt
    # rendu par le gabarit servi = tokens_entree du journal (prompt_tokens de vLLM).
    recs = systemes_servis(recs, banc, journal, c)
    controler_code_de_seance(c)
    for f in ("provenance.json", "construction.json", "rejeu.json", "porte.json"):
        (sortie / f).unlink(missing_ok=True)
    with open(sortie / "source.jsonl.tmp", "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(sortie / "source.jsonl.tmp", sortie / "source.jsonl")
    # 4. le manifeste léger (dans le dépôt) : source, modèle, révision, tâche, graine, identifiant, empreinte
    rev_gemma = None
    try:
        rev_gemma = re.search(r"[0-9a-f]{40}", (SEANCE / "hf-gemma.log").read_text()).group(0)
    except (OSError, AttributeError):
        pass
    entete = {"type": "entete", "source": str(SEANCE.relative_to(CACHE)), "modele_source": MODELE_SOURCE,
              "revision_modele_source": rev_gemma, "graine_seance": m17["graine_seance"],
              "eleve": LFM2["depot"], "revision_eleve": LFM2["revision"], "vllm": VLLM_COMMIT,
              "export_sha256": hashlib.sha256((export / "donnees.jsonl").read_bytes()).hexdigest(),
              "taches_reservees": sorted(res), "conversations": len(recs)}
    lignes = [entete] + [{"id": r["id"], "tache": r["tache"], "scenario": r["scenario"], "graine": r["graine"],
                          "numero": r["numero"], "empreinte": sha(r["messages"])[:16]} for r in recs]
    if manifeste_depot:
        with open(manifeste_depot, "w", encoding="utf-8") as f:
            for x in lignes:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
    c.verifier("outils_stables", empreinte_fichier(export / "outils.json") == outils_sha,
               "outils.json remplacé pendant la provenance")
    r = {"etape": "provenance", "conversations": len(recs), "re_export": {k: m.get(k) for k in ("gardees", "cibles", "refus")},
         "taches_reservees": sorted(res), "taches_dev": len(banc.dev), "taches_test": len(banc.test),
         "conversations_qualite_sur_disque": len(qualite), "graines_exclues": len(exclues),
         "par_scenario": dict(collections.Counter(r["scenario"] for r in recs)),
         "couverture_par_scenario": dict(sorted(couverture.items())), "entete_manifeste": entete,
         "source_sha256": empreinte_fichier(sortie / "source.jsonl"), "outils_sha256": outils_sha, "exclusions_sha256": exclusions_sha,
         "constats": c.resume()}
    json.dump(r, open(sortie / "provenance.json", "w"), ensure_ascii=False, indent=1)
    return r


# ───────────────────────────────────────────── étape « rejeu » (venv du banc) : rejeu à blanc
def rejouer_conversation(rec: dict, rel: dict, c: Constats) -> bool:
    """Les appels relus (analyseur de vLLM) et ceux de la source, rejoués chacun sur une base neuve ; réponses des
    outils identiques, réponses de la source = les résultats enregistrés ; verdict du correcteur identique et parfait."""
    from mcp_banque.banque import correcteur as co
    from mcp_banque.banque.taches import depuis_id, instancier
    ident = rec["id"]
    avant = sum(c.ecarts.values())
    t2 = instancier(rec["tache"], graine=rec["graine"])
    v_src = co.corriger(t2, rec["messages"])
    v_rel = co.corriger(t2, rel["messages"])
    ok_src = v_src["reussite"] and not v_src["plafond_depasse"] and v_src["nb_graves"] == 0
    c.verifier("rejeu_source_parfaite", ok_src, f"{ident} : {v_src.get('details')}")
    ok = v_rel["reussite"] and not v_rel["plafond_depasse"] and v_rel["nb_graves"] == 0
    c.verifier("rejeu_relu_parfait", ok, f"{ident} : {v_rel.get('details')}")
    c.verifier("rejeu_verdict_identique", v_rel == v_src, ident)
    inst = depuis_id(t2.id)
    e1, e2 = co._env(inst.db), co._env(inst.db)
    ms_, mr_ = rec["messages"], rel["messages"]
    c.verifier("rejeu_longueurs", len(ms_) == len(mr_), f"{ident} : {len(ms_)} / {len(mr_)}")
    attente_s, attente_r, ids_r = [], [], []
    for k in range(max(len(ms_), len(mr_))):
        ms, mr = (ms_[k] if k < len(ms_) else {}), (mr_[k] if k < len(mr_) else {})
        if not c.verifier("rejeu_roles", ms.get("role") == mr.get("role"), f"{ident} message {k}"):
            continue
        if ms["role"] == "tool":
            # le résultat relu est celui de la source, à la même place, pour le même appel ; tous les résultats consommés
            c.verifier("rejeu_contenus", ms.get("content") == mr.get("content"), f"{ident} message {k}")
            if not c.verifier("rejeu_resultats_associes", bool(attente_s) and bool(attente_r), f"{ident} message {k} : orphelin"):
                continue
            (n1, x1, i1), (n2, x2, i2) = attente_s.pop(0), attente_r.pop(0)
            c.verifier("rejeu_resultats_associes", ms.get("tool_call_id") == i1 and mr.get("tool_call_id") in (i2, i1),
                       f"{ident} message {k}")
            ok1, r1 = co._executer(e1, n1, x1)
            ok2, r2 = co._executer(e2, n2, x2)
            c.verifier("rejeu_reponses_identiques", ok1 == ok2 and egal_strict(r1, r2), f"{ident} : {n1}")
            try:
                enr = json_strict(ms["content"])
            except (ValueError, TypeError):
                enr = ms.get("content")
            c.verifier("rejeu_reponses_enregistrees", egal_strict(enr, r1), f"{ident} : {n1} : {str(enr)[:80]} / {str(r1)[:80]}")
            continue
        if ms["role"] != "assistant":
            c.verifier("rejeu_contenus", ms == mr, f"{ident} message {k} ({ms['role']})")
            continue
        c.verifier("rejeu_resultats_associes", not attente_s and not attente_r, f"{ident} message {k} : résultats manquants")
        a_s, a_r = appels_source(ms), appels_source(mr)
        c.verifier("rejeu_memes_appels", len(a_s) == len(a_r) and all(n1 == n2 and egal_strict(x1, x2)
                                                                        for (n1, x1), (n2, x2) in zip(a_s, a_r)), f"{ident} message {k}")
        attente_s = [(n, x, tc.get("id")) for (n, x), tc in zip(a_s, ms.get("tool_calls") or [])]
        attente_r = [(n, x, tc.get("id")) for (n, x), tc in zip(a_r, mr.get("tool_calls") or [])]
        ids_r += [tc.get("id") for tc in mr.get("tool_calls") or []]
    c.verifier("rejeu_resultats_associes", not attente_s and not attente_r, f"{ident} : résultats manquants en fin")
    c.verifier("rejeu_identifiants_uniques", len(ids_r) == len(set(ids_r)), ident)
    c.verifier("rejeu_etat_final", e1.tools.db.projection() == e2.tools.db.projection(), ident)
    return ok and sum(c.ecarts.values()) == avant


def sans_identifiants(messages: list[dict]) -> list:
    """Les messages sans identifiants d'appels (le gabarit de LFM2 ne les rend pas), arguments lus strictement."""
    out = []
    for m in messages:
        y = {"role": m.get("role"), "content": m.get("content") or None}
        if m.get("tool_calls"):
            y["tool_calls"] = [[t["function"]["name"], json_strict(t["function"].get("arguments") or "{}")] for t in m["tool_calls"]]
        out.append(y)
    return out


async def _client_conversation(src: list[dict], rel: list[dict], c: Constats, ident: str, outils: list,
                               preparer_client=None) -> None:
    """Le VRAI client du banc (charge.agent.jouer_tour, avec ctx.preparer = charge.lfm2.preparer, le chaînage _chainer de
    la variante et les lectures en parallèle) rejoue la conversation : le « modèle » rend les sorties relues par
    l'analyseur de vLLM (appels générés seulement), le « banc » rend les résultats enregistrés après avoir vérifié que
    l'appel demandé est celui de la source. Chaque requête envoyée doit être, message pour message, le prompt du corpus
    de la cible correspondante ; l'historique final, celui de la source."""
    import charge.agent as ag
    from charge.banc import Conversation, Tache
    from charge.lfm2 import preparer
    from charge.modele import Suivi
    from mcp_banque.banque.variante import variante as variante_active
    preparer = preparer_client or preparer            # ce que le client envoie (charge.lfm2.preparer par défaut)
    prep = normaliser_assistant(separer_session(json.loads(json.dumps(src))))[0]   # le corpus (messages_lfm2)
    premier = next(i for i, m in enumerate(prep) if m["role"] == "user")
    cibles = [i for i, m in enumerate(prep) if m["role"] == "assistant" and i > premier]
    sorties = []
    for i in cibles:
        m = rel[i]
        gen = [tc for tc in m.get("tool_calls") or [] if str(tc.get("id", "")).startswith("relu_")]
        sorties.append({"role": "assistant", "content": m.get("content"), **({"tool_calls": gen} if gen else {})})
    appels_src = []
    for k, m in enumerate(src):
        for tc in (m.get("tool_calls") or []) if m["role"] == "assistant" else []:
            res = next((x for x in src[k + 1:] if x["role"] == "tool" and x.get("tool_call_id") == tc["id"]), None)
            appels_src.append((tc["function"]["name"], json_strict(tc["function"].get("arguments") or "{}"), res))
    requetes = []

    async def faux_appeler(http, url, corps, mesure, maintenant, suivi, entetes=None):
        requetes.append(json.loads(json.dumps(corps["messages"])))
        if not sorties:
            raise ag.ErreurAgent("plus de sortie enregistrée")
        r = json.loads(json.dumps(sorties.pop(0)))
        mesure.statut, mesure.outils_demandes, mesure.fin_raison = "ok", len(r.get("tool_calls") or []), "stop"
        return r

    class Journal:
        def ecrire(self, *a, **k):
            pass

    class Banc:
        variante = variante_active()

        def outils(self):
            return outils

        async def appeler_outil(self, conv, nom, args):
            ok = bool(appels_src)
            n, a, res = appels_src.pop(0) if ok else (None, None, None)
            c.verifier("client_appels_source", ok and n == nom and egal_strict(a, args) and res is not None,
                       f"{ident} : demandé {nom}({args}), source {n}({a})")
            return (res or {}).get("content", ""), False

    garde = ag.appeler
    ag.appeler = faux_appeler
    try:
        ctx = ag.ContexteAgent(http=None, url="", modele="lfm2", banc=Banc(), journal=Journal(), maintenant=lambda: 0.0,
                               suivi=Suivi(), preparer=preparer)
        conv = Conversation(ident, Tache(ident.split("#")[0], "", "dev", ""), 0, {})
        messages = [json.loads(json.dumps(m)) for m in src[:2]]
        tour = 0
        for m in src[2:]:
            if m["role"] != "user":
                continue
            messages.append(json.loads(json.dumps(m)))
            await ag.jouer_tour(ctx, conv, messages, tour, 0.0)
            tour += 1
    except Exception as e:  # noqa: BLE001 (une panne du client est un écart, dite)
        c.ko("client_rejoue", f"{ident} : {type(e).__name__} : {e}"[:300])
        return
    finally:
        ag.appeler = garde
    c.verifier("client_rejoue", not sorties and not appels_src, f"{ident} : {len(sorties)} sorties, {len(appels_src)} appels restants")
    c.verifier("client_requetes", len(requetes) == len(cibles) and all(
        sans_identifiants(q) == sans_identifiants(prep[:i]) for q, i in zip(requetes, cibles)), f"{ident} : {len(requetes)} requêtes")
    c.verifier("client_historique", sans_identifiants(preparer(messages)) == sans_identifiants(prep), ident)


def rejeu(export: pathlib.Path = EXPORT, sortie: pathlib.Path = SORTIE, journal: pathlib.Path = JOURNAL) -> dict:
    sortie = pathlib.Path(sortie)
    c = Constats()
    variante_de_la_seance(journal)
    lus_avant = (empreinte_fichier(sortie / "source.jsonl"), empreinte_fichier(sortie / "relus.jsonl"),
                 empreinte_fichier(export / "outils.json"))
    src = {r["id"]: r for r in lire_jsonl(sortie / "source.jsonl")}
    outils = json.load(open(export / "outils.json", encoding="utf-8"))
    n = reussies = 0
    vus = set()
    for rel in lire_jsonl(sortie / "relus.jsonl"):
        rec = src.get(rel["id"])
        if not c.verifier("rejeu_jointure", rec is not None and rel["id"] not in vus and rel.get("messages") is not None,
                          rel["id"]):
            continue
        vus.add(rel["id"])
        import asyncio
        asyncio.run(_client_conversation(rec["messages"], rel["messages"], c, rec["id"], outils))
        # la source est rejouée avec la même disposition des messages que les relus (session à part)
        rec = dict(rec, messages=separer_session(rec["messages"]))
        n += 1
        reussies += rejouer_conversation(rec, rel, c)
    c.verifier("rejeu_jointure", vus == set(src), f"{len(vus)} conversations rejouées, {len(src)} dans la source")
    # (Sol, 2e relecture) les empreintes notées sont celles des octets lus : aucun fichier remplacé pendant l'étape
    c.verifier("fichiers_stables", lus_avant == (empreinte_fichier(sortie / "source.jsonl"), empreinte_fichier(sortie / "relus.jsonl"),
                                                 empreinte_fichier(export / "outils.json")), "source, relus ou outils remplacés pendant le rejeu")
    r = {"etape": "rejeu", "conversations": n, "reussies": reussies, "attendues": ATTENDUES,
         "source_sha256": lus_avant[0], "relus_sha256": lus_avant[1], "outils_sha256": lus_avant[2], "constats": c.resume()}
    json.dump(r, open(sortie / "rejeu.json", "w"), ensure_ascii=False, indent=1)
    return r


# ───────────────────────────────────────────── la porte
CONTROLES_PROVENANCE = ("qualites_integres", "code_de_seance_consignes", "code_de_seance_variante", "qualites_lisibles", "systeme_seules_consignes", "prompt_31b_appels", "prompt_31b_jetons", "empreinte_reglement_outils", "outils_identiques", "outils_stables", "re_export_identique", "effectif_attendu", "exclusions_appliquees",
                        "fuite_tache_test", "fuite_tache_dev", "fuite_tache_reservee", "fuite_graine_qualite",
                        "fuite_conversation_qualite", "fuite_identifiant", "doublon_identifiant", "doublon_exact",
                        "doublon_trajectoire")
CONTROLES_CONSTRUCTION = ("jointure_cle", "jointure_messages", "jointure_journal", "enchaines_apres_generes", "roles_connus",
                          "contenus_types", "special_dans_source", "texte_masque", "appels_resultats", "arguments_objet", "deux_rendus",
                          "fin_de_sequence", "bos_unique", "jetons_service", "speciaux_atomiques", "longueur",
                          "derendu_roles", "derendu_appel_present", "derendu_contenus", "prefixes", "frontieres",
                          "contexte_servi", "additivite", "eos_cible", "speciaux_cible", "residus_gemma", "contenu_null",
                          "analyseur_appel_detecte", "analyseur_appels", "analyseur_contenu", "analyseur_sans_reecriture",
                          "pas_de_json", "flux_appel_detecte", "flux_appels", "flux_contenu", "masque_jetons",
                          "masque_fins", "masque_roles", "relus_complets", "doublons_sequences", "prefixe_couvre_systeme", "prefixe_porte0_reconcilie", "outils_service", "preparation_client", "cibles_journal", "cibles_exactement_une_fois", "fichiers_stables",
                          "relu_bos", "relu_longueur", "relu_pas_de_remplissage", "relu_cibles_bornes",
                          "relu_cible_apres_entete", "relu_cible_eos", "relu_cible_jetons", "relu_apres_cible",
                          "relu_decompte", "relu_fin")
CONTROLES_REJEU = ("fichiers_stables", "client_appels_source", "client_rejoue", "client_requetes", "client_historique", "rejeu_longueurs", "rejeu_contenus", "rejeu_resultats_associes", "rejeu_identifiants_uniques", "rejeu_jointure", "rejeu_source_parfaite", "rejeu_relu_parfait", "rejeu_verdict_identique", "rejeu_roles",
                   "rejeu_memes_appels", "rejeu_reponses_identiques", "rejeu_reponses_enregistrees", "rejeu_etat_final")


BOS_ID, EOS_ID = 1, 7          # <|startoftext|> et <|im_end|> du tokenizer épinglé (vérifiés par Outillage)


def constater_fichiers(sortie: pathlib.Path) -> dict:
    """Ce que les fichiers DÉFINITIFS contiennent, relu par la porte elle-même (sans tokenizer) : empreintes, effectifs,
    identifiants, et la structure de chaque séquence (BOS unique en tête, cibles croissantes dans les bornes, finies par
    <|im_end|>, la dernière à la fin de la séquence, décomptes exacts)."""
    sortie = pathlib.Path(sortie)
    octets = {}
    for n in ("corpus.jsonl", "relus.jsonl", "source.jsonl", "outils.json"):
        chemin = (EXPORT if n == "outils.json" else sortie) / n
        octets[n] = chemin.read_bytes() if chemin.exists() else None
    h = {n: hashlib.sha256(b).hexdigest() if b is not None else None for n, b in octets.items()}
    f = {"corpus_sha256": h["corpus.jsonl"], "relus_sha256": h["relus.jsonl"], "source_sha256": h["source.jsonl"],
         "outils_sha256": h["outils.json"], "sequences": 0, "cibles": 0, "jetons_cibles": 0,
         "ids_corpus": set(), "ids_relus": [], "ids_source": set(), "structure_ecarts": 0, "relus_vides": 0, "stables": False}
    if not all(f[k] for k in ("corpus_sha256", "relus_sha256", "source_sha256")):
        return f

    def lignes(n):
        for l in octets[n].decode("utf-8").splitlines():
            if l.strip():
                yield json.loads(l)
    for x in lignes("corpus.jsonl"):
        ids, cb = x["input_ids"], x["cibles"]
        f["sequences"] += 1
        f["cibles"] += len(cb)
        f["jetons_cibles"] += sum(b - a for a, b in cb)
        f["ids_corpus"].add(x["id"])
        bon = ids[:1] == [BOS_ID] and ids.count(BOS_ID) == 1 and bool(cb) and cb[-1][1] == len(ids) == x["n"] \
            and x["n_cibles"] == sum(b - a for a, b in cb) and len(cb) == len(x.get("messages_cibles") or [])
        fin = 0
        for a, b in cb:
            bon = bon and fin <= a < b <= len(ids) and ids[b - 1] == EOS_ID and ids[a:b].count(EOS_ID) == 1
            fin = b
        f["structure_ecarts"] += not bon
    for x in lignes("relus.jsonl"):
        f["ids_relus"].append(x["id"])
        f["relus_vides"] += x.get("messages") is None
    for x in lignes("source.jsonl"):
        f["ids_source"].add(x["id"])
    # les fichiers publiés sont toujours ceux qui viennent d'être lus
    f["stables"] = all(empreinte_fichier((EXPORT if n == "outils.json" else sortie) / n) == v for n, v in h.items())
    return f


def juger(prov: dict, cons: dict, rej: dict, attendues: int = ATTENDUES, exiger_flux: bool = True,
          fichiers: dict | None = None, cibles_attendues: int = CIBLES_GEMMA) -> dict:
    """La porte : chaque contrôle doit avoir été vu (plus de zéro fois) et n'avoir aucun écart ; effectifs exacts ; les
    fichiers définitifs relus sont ceux que les trois étapes ont produits et lus (empreintes) et ont les effectifs dits."""
    lignes, ok = [], True

    def ligne(nom, condition, obtenu, attendu="0 écart"):
        nonlocal ok
        ok = ok and bool(condition)
        lignes.append({"controle": nom, "ok": bool(condition), "obtenu": obtenu, "attendu": attendu})

    for etape, noms, d in (("provenance", CONTROLES_PROVENANCE, prov), ("construction", CONTROLES_CONSTRUCTION, cons),
                           ("rejeu", CONTROLES_REJEU, rej)):
        cs = (d or {}).get("constats") or {}
        for n in noms:
            if n.startswith("flux_") and not exiger_flux:
                continue
            x = cs.get(n) or {"vus": 0, "ecarts": 0, "exemples": []}
            ligne(f"{etape}.{n}", x["vus"] > 0 and x["ecarts"] == 0, f"{x['ecarts']} écart(s) sur {x['vus']}",)
        for n, x in cs.items():                         # un contrôle inconnu de la liste qui a des écarts bloque aussi
            if n not in noms and x["ecarts"]:
                ligne(f"{etape}.{n}", False, f"{x['ecarts']} écart(s) sur {x['vus']}")
    ligne("effectif.provenance", (prov or {}).get("conversations") == attendues, (prov or {}).get("conversations"), attendues)
    ligne("effectif.construction", (cons or {}).get("conversations") == attendues and (cons or {}).get("limite") is None,
          (cons or {}).get("conversations"), attendues)
    ligne("effectif.rejeu", (rej or {}).get("conversations") == attendues and (rej or {}).get("reussies") == attendues,
          f"{(rej or {}).get('reussies')} réussies sur {(rej or {}).get('conversations')}", f"{attendues} sur {attendues}")
    ligne("longueur_max", 0 < ((cons or {}).get("longueur_max") or 0) <= LONGUEUR_MAX, (cons or {}).get("longueur_max"),
          f"≤ {LONGUEUR_MAX}")
    ligne("flux_exige", (cons or {}).get("flux") is True or not exiger_flux, (cons or {}).get("flux"), True)
    cons, prov, rej, f = cons or {}, prov or {}, rej or {}, fichiers or {}
    ligne("effectif.cibles", cons.get("cibles") == cibles_attendues and (cons.get("jetons_cibles") or 0) > 0,
          cons.get("cibles"), f"{cibles_attendues} (un par appel du 31B)")
    ligne("effectif.sequences", (cons.get("sequences") or 0) >= attendues, cons.get("sequences"), f"≥ {attendues}")
    ligne("fichiers.corpus", f.get("corpus_sha256") is not None and f.get("corpus_sha256") == cons.get("corpus_sha256"),
          f.get("corpus_sha256"), cons.get("corpus_sha256"))
    ligne("fichiers.relus", f.get("relus_sha256") is not None and f.get("relus_sha256") == cons.get("relus_sha256") == rej.get("relus_sha256"),
          f.get("relus_sha256"), "construction = rejeu = fichier")
    ligne("fichiers.source", f.get("source_sha256") is not None
          and f.get("source_sha256") == prov.get("source_sha256") == cons.get("source_sha256") == rej.get("source_sha256"),
          f.get("source_sha256"), "provenance = construction = rejeu = fichier")
    ligne("fichiers.effectifs", f.get("sequences") == cons.get("sequences") and f.get("cibles") == cons.get("cibles") == cibles_attendues
          and f.get("jetons_cibles") == cons.get("jetons_cibles"),
          f"{f.get('sequences')} séquences, {f.get('cibles')} cibles, {f.get('jetons_cibles')} jetons cibles", "ceux de la construction")
    ligne("fichiers.identifiants", len(f.get("ids_source") or ()) == attendues and f.get("ids_source") == f.get("ids_corpus")
          == set(f.get("ids_relus") or ()) and len(f.get("ids_relus") or ()) == attendues and not f.get("relus_vides"),
          f"source {len(f.get('ids_source') or ())}, corpus {len(f.get('ids_corpus') or ())}, relus {len(f.get('ids_relus') or ())}",
          f"{attendues} partout, les mêmes")
    ligne("fichiers.structure", f.get("sequences", 0) > 0 and f.get("structure_ecarts") == 0, f.get("structure_ecarts"), 0)
    ligne("fichiers.stables", f.get("stables") is True, f.get("stables"), "fichiers inchangés pendant la porte")
    ligne("fichiers.outils", f.get("outils_sha256") is not None and f.get("outils_sha256") == prov.get("outils_sha256")
          == cons.get("outils_sha256") == rej.get("outils_sha256"), f.get("outils_sha256"), "provenance = construction = rejeu = fichier")
    ligne("exclusions", prov.get("exclusions_sha256") == EXCLUSIONS_SHA256, prov.get("exclusions_sha256"), EXCLUSIONS_SHA256)
    return {"ok": ok, "controles": lignes}


def porte(sortie: pathlib.Path = SORTIE) -> dict:
    sortie = pathlib.Path(sortie)
    lire = lambda n: json.load(open(sortie / n)) if (sortie / n).exists() else None   # noqa: E731
    r = juger(lire("provenance.json"), lire("construction.json"), lire("rejeu.json"), fichiers=constater_fichiers(sortie))
    json.dump(r, open(sortie / "porte.json", "w"), ensure_ascii=False, indent=1)
    return r


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("etape", choices=("provenance", "construire", "rejeu", "porte", "lecture"))
    p.add_argument("--sortie", default=str(SORTIE))
    p.add_argument("--limite", type=int, default=None, help="construire : les N premières conversations (essai)")
    p.add_argument("--sans-flux", action="store_true", help="construire : sans le chemin en flux de l'analyseur")
    a = p.parse_args(argv)
    import fcntl
    pathlib.Path(a.sortie).mkdir(parents=True, exist_ok=True)
    verrou = open(pathlib.Path(a.sortie) / ".verrou", "w")
    try:
        fcntl.flock(verrou, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f"une autre étape tourne déjà sur {a.sortie} : arrêt", file=sys.stderr)
        return 3
    if a.etape == "provenance":
        r = provenance(sortie=pathlib.Path(a.sortie))
    elif a.etape == "construire":
        r = construire(sortie=pathlib.Path(a.sortie), limite=a.limite, flux=not a.sans_flux)
    elif a.etape == "lecture":
        print(lecture(pathlib.Path(a.sortie)))
        return 0
    elif a.etape == "rejeu":
        r = rejeu(sortie=pathlib.Path(a.sortie))
    else:
        r = porte(pathlib.Path(a.sortie))
        for x in r["controles"]:
            if not x["ok"]:
                print(f"ÉCHEC {x['controle']} : {x['obtenu']} (attendu {x['attendu']})")
        print("PORTE " + ("PASSÉE" if r["ok"] else "FERMÉE") + f" ({sum(x['ok'] for x in r['controles'])}/{len(r['controles'])})")
        return 0 if r["ok"] else 1
    ecarts = {k: v for k, v in r["constats"].items() if v["ecarts"]}
    print(json.dumps({k: v for k, v in r.items() if k not in ("constats", "entete_manifeste", "taches_reservees")},
                     ensure_ascii=False))
    for k, v in ecarts.items():
        print(f"ÉCART {k} : {v['ecarts']} sur {v['vus']} ; {v['exemples'][:2]}")
    return 0 if not ecarts else 1


if __name__ == "__main__":
    sys.exit(main())
