"""Le convertisseur de rejeu (porte 0 du moonshot, `banc/plan-moonshot-19-11.md` § 2 astuce 1 et § 3 ; relecture de Sol,
`banc/relecture-plan-moonshot-sol-19-11.md` P0). Sur le Mac, sans GPU, sans réseau : aucun téléchargement, aucun appel
HTTP, les tokenizers sont lus sur le disque, à un chemin donné.

Le problème : le rejeu (`charge/rejeu.py`, `charge/moteur.py`) envoie à `/v1/completions` les `prompt_token_ids` de Gemma
et impose `min_tokens = max_tokens = len(token_ids)` avec `ignore_eos`. Ces identifiants ne désignent rien chez un autre
tokenizer (Granite 4.0 H-Tiny, LFM2-8B-A1B), et imposer le nombre de jetons de Gemma compare des volumes de texte
différents. Le convertisseur refait donc le trafic pour le candidat :

1. chaque appel enregistré est détokenisé avec le tokenizer Gemma local, puis le texte rendu par le gabarit de Gemma est
   relu en messages et en outils (le journal d'enregistrement ne garde ni les messages par appel ni les outils : le
   prompt en tokens est la seule source complète, outils compris) ;
2. messages et outils sont rendus avec le **gabarit de discussion du candidat** (jinja2, comme `apply_chat_template`,
   avec l'invite de génération), puis retokenisés avec le tokenizer du candidat : ce sont les nouveaux
   `prompt_token_ids` ;
3. la réponse enregistrée (ses jetons Gemma, détokenisés et relus en message d'assistant : texte et appels d'outils) est
   rendue par le même gabarit ; la part qui suit l'invite de génération, retokenisée, donne les nouveaux `token_ids`,
   donc la longueur imposée équivalente (l'équivalent du jeton de fin de tour compris, comme à l'enregistrement) ;
4. le préfixe commun aux premiers appels et le marqueur unique par conversation (la référence de session du bloc
   `<session>`, qui reste dans le message système) se recalculent tout seuls, sur le nouvel enregistrement, par
   `charge.rejeu.Reservoir` ; les chiffres du sel (un token chacun chez le candidat) sont écrits au manifeste, à passer
   à `--sel-chiffres`.

Sortie : un dossier de rejeu au même format que l'original (`conversations.jsonl` : une ligne d'en-tête puis un appel
par ligne ; `journal-enregistrement.jsonl` recopié, il ne dépend pas des tokens : mots par tour et latences des robots),
et `manifeste-conversion.json` (tokenizer cible, empreintes, nombre d'appels, préfixe commun, longueurs moyennes, rapport
jetons cible / jetons Gemma, anomalies). `tokens_cache` est mis à `None` (le cache enregistré ne vaut plus).

  python -m charge.convertir_rejeu ENTREE SORTIE --cible DOSSIER_TOKENIZER [--gabarit FICHIER.jinja]
         [--source-tokenizer DOSSIER_GEMMA] [--gabarit-args '{"enable_thinking": false}'] [--nom NOM]
         [--max-appels N] [--aller-retour] [--session-a-part] [--echantillon-texte N] [--repli-sel]

(porte 0, sur la machine : pod/atelier/candidats.sh) `--session-a-part` sort le bloc `<session>` du message système en un
second message système (le règlement et les outils restent devant lui, comme la marche « outils figés » du Gemma) ;
`--echantillon-texte N` vérifie l'aller-retour du texte sur environ N appels (manifeste : « aller_retour_texte ») ;
`--repli-sel` prend dix lettres d'un jeton si les chiffres n'en sont pas. Le contrôle bloquant de la conversion est
`python -m charge.x30 controle_conversion`.

`--aller-retour` : à n'utiliser que si la cible a le vocabulaire de Gemma (essai à sec : Gemma vers Gemma) ; compare les
identifiants obtenus à ceux de l'enregistrement et écrit l'écart au manifeste.

Limites (dites au manifeste) : le rendu jinja2 est celui de `transformers` pour l'essentiel (bac à sable, `tojson`,
`raise_exception`, `strftime_now`), pas `transformers` lui-même, absent du Mac : à recouper sur le pod avec le vrai
`apply_chat_template` avant de s'y fier pour Granite et LFM2. Les identifiants d'appels d'outils sont générés
(`call_0`, `call_1`...), comme le fait un client OpenAI qui n'en a pas reçu.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import re
import shutil
import statistics
import sys

from charge import rejeu as rj

Q = '<|"|>'                       # le guillemet de Gemma 4
FICHIER_ENREGISTREMENT = "conversations.jsonl"
FICHIER_JOURNAL = "journal-enregistrement.jsonl"
FICHIER_MANIFESTE = "manifeste-conversion.json"


class ErreurConversion(Exception):
    pass


# ───────────────────────── lecture du balisage de Gemma 4 (texte rendu → messages et outils) ─────────────────────────

def _lire_chaine(s: str, i: int) -> tuple[str, int]:
    j = s.find(Q, i + len(Q))
    if j < 0:
        raise ErreurConversion(f"chaîne non fermée à {i} : {s[i:i + 60]!r}")
    return s[i + len(Q):j], j + len(Q)


_RE_NOMBRE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$")
_RE_BRUT = re.compile(r"[^,}\]]+")
_RE_CLE = re.compile(r"[^:,{}\[\]]+")


def _lire_valeur(s: str, i: int):
    """Une valeur du balisage de Gemma : chaîne entre `<|"|>`, objet `{k:v,...}`, liste `[...]`, nombre, true, false,
    null. Renvoie (valeur, position après)."""
    if s.startswith(Q, i):
        return _lire_chaine(s, i)
    if s.startswith("{", i):
        return _lire_objet(s, i)
    if s.startswith("[", i):
        out, i = [], i + 1
        while i < len(s) and s[i] != "]":
            v, i = _lire_valeur(s, i)
            out.append(v)
            if s.startswith(",", i):
                i += 1
        if i >= len(s):
            raise ErreurConversion("liste non fermée")
        return out, i + 1
    m = _RE_BRUT.match(s, i)
    if not m:
        raise ErreurConversion(f"valeur illisible à {i} : {s[i:i + 60]!r}")
    brut = m.group(0)
    if brut == "true":
        v = True
    elif brut == "false":
        v = False
    elif brut == "null":
        v = None
    elif _RE_NOMBRE.match(brut):
        v = float(brut) if re.search(r"[.eE]", brut) else int(brut)
    else:
        v = brut
    return v, m.end()


def _lire_objet(s: str, i: int):
    if not s.startswith("{", i):
        raise ErreurConversion(f"objet attendu à {i} : {s[i:i + 60]!r}")
    i += 1
    out = {}
    while True:
        if i >= len(s):
            raise ErreurConversion("objet non fermé")
        if s[i] == "}":
            return out, i + 1
        if s.startswith(Q, i):
            cle, i = _lire_chaine(s, i)
        else:
            m = _RE_CLE.match(s, i)
            if not m:
                raise ErreurConversion(f"clé illisible à {i} : {s[i:i + 60]!r}")
            cle, i = m.group(0), m.end()
        if not s.startswith(":", i):
            raise ErreurConversion(f"« : » attendu après la clé {cle!r}")
        out[cle], i = _lire_valeur(s, i + 1)
        if s.startswith(",", i):
            i += 1


def _schema(v):
    """Un schéma lu chez Gemma (types en majuscules) rendu en schéma JSON (types en minuscules)."""
    if isinstance(v, dict):
        return {k: (x.lower() if k == "type" and isinstance(x, str) else _schema(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [_schema(x) for x in v]
    return v


_CANAL = re.compile(r"<\|channel>.*?<channel\|>", re.S)


def _elements(seg: str) -> list[tuple]:
    """Les éléments d'un tour du modèle : ('texte', t), ('appel', nom, arguments), ('reponse', nom, contenu)."""
    out, i, n = [], 0, len(seg)
    P_APPEL, P_REP = "<|tool_call>call:", "<|tool_response>response:"
    while i < n:
        if seg.startswith(P_APPEL, i):
            j = seg.find("{", i + len(P_APPEL))
            if j < 0:
                raise ErreurConversion(f"appel d'outil sans arguments : {seg[i:i + 80]!r}")
            nom = seg[i + len(P_APPEL):j]
            args, k = _lire_objet(seg, j)
            if not seg.startswith("<tool_call|>", k):
                raise ErreurConversion(f"appel d'outil {nom} non fermé : {seg[k:k + 40]!r}")
            out.append(("appel", nom, args))
            i = k + len("<tool_call|>")
        elif seg.startswith(P_REP, i):
            j = seg.find("{", i + len(P_REP))
            if j < 0:
                raise ErreurConversion(f"réponse d'outil sans contenu : {seg[i:i + 80]!r}")
            nom = seg[i + len(P_REP):j]
            obj, k = _lire_objet(seg, j)
            if not seg.startswith("<tool_response|>", k):
                raise ErreurConversion(f"réponse d'outil {nom} non fermée : {seg[k:k + 40]!r}")
            contenu = obj["value"] if list(obj) == ["value"] else json.dumps(obj, ensure_ascii=False, sort_keys=True)
            if not isinstance(contenu, str):
                contenu = json.dumps(contenu, ensure_ascii=False)
            out.append(("reponse", nom, contenu))
            i = k + len("<tool_response|>")
        elif seg.startswith("<|tool_response>", i):          # le jeton d'arrêt après des appels, sans réponse
            i += len("<|tool_response>")
        else:
            cand = [x for x in (seg.find("<|tool_call>", i), seg.find("<|tool_response>", i)) if x >= 0]
            fin = min(cand) if cand else n
            t = seg[i:fin].strip()
            if t:
                out.append(("texte", t))
            i = fin
    return out


def _messages_du_tour(elements: list[tuple], compteur: list[int]) -> list[dict]:
    """Un tour du modèle relu en messages : assistant (texte et appels), puis un message d'outil par réponse, puis
    l'assistant suivant, comme les écrit le client."""
    msgs: list[dict] = []
    cur = None                      # l'assistant ouvert, qui peut encore recevoir des appels
    non_repondus: list[tuple] = []  # (id, nom) des appels sans réponse, dans l'ordre
    for e in elements:
        if e[0] == "texte":
            cur = {"role": "assistant", "content": e[1]}
            msgs.append(cur)
        elif e[0] == "appel":
            if cur is None or cur.get("_ferme"):
                cur = {"role": "assistant", "content": ""}
                msgs.append(cur)
            ident = f"call_{compteur[0]}"
            compteur[0] += 1
            cur.setdefault("tool_calls", []).append({"id": ident, "type": "function",
                                                     "function": {"name": e[1], "arguments": e[2]}})
            non_repondus.append((ident, e[1]))
        else:
            if cur is not None:
                cur["_ferme"] = True
            ident = None
            for k, (i_, n_) in enumerate(non_repondus):
                if n_ == e[1]:
                    ident = i_
                    del non_repondus[k]
                    break
            if ident is None:
                ident = non_repondus.pop(0)[0] if non_repondus else f"call_{compteur[0]}"
            msgs.append({"role": "tool", "tool_call_id": ident, "name": e[1], "content": e[2]})
    for m in msgs:
        m.pop("_ferme", None)
    # le texte seul qui suit une réponse d'outil est un nouvel assistant ; un texte suivi d'appels reste un seul message
    return msgs


def analyser_gemma(texte: str) -> tuple[list[dict], list[dict]]:
    """Le texte rendu par le gabarit de Gemma 4 (celui des outils figés) relu en (messages, outils). Le dernier tour du
    modèle, ouvert (l'invite de génération), n'est pas un message."""
    if texte.startswith("<bos>"):
        texte = texte[len("<bos>"):]
    pos = [(m.start(), m.end(), m.group(1)) for m in re.finditer(r"<\|turn>(system|developer|user|model)\n", texte)]
    if not pos or pos[0][0] != 0:
        raise ErreurConversion(f"le texte ne commence pas par un tour de Gemma 4 : {texte[:80]!r}")
    messages, outils, compteur = [], [], [0]
    for k, (debut, fin_marque, role) in enumerate(pos):
        fin = pos[k + 1][0] if k + 1 < len(pos) else len(texte)
        seg = texte[fin_marque:fin]
        ferme = "<turn|>" in seg
        if ferme:
            seg = seg[:seg.rindex("<turn|>")]
        if role in ("system", "developer"):
            if k:
                raise ErreurConversion("un tour système au milieu de la conversation")
            i = seg.find("<|tool>")
            if i < 0:
                contenu = seg.strip()
            else:
                pre, reste, p = seg[:i], seg[i:], 0
                while reste.startswith("<|tool>declaration:", p):
                    j = reste.find("{", p)
                    nom = reste[p + len("<|tool>declaration:"):j]
                    obj, q = _lire_objet(reste, j)
                    if not reste.startswith("<tool|>", q):
                        raise ErreurConversion(f"déclaration de {nom} non fermée")
                    outils.append({"type": "function", "function": {
                        "name": nom, "description": obj.get("description", ""),
                        "parameters": _schema(obj.get("parameters") or {"type": "object", "properties": {}})}})
                    p = q + len("<tool|>")
                contenu = pre.strip() + reste[p:]        # reste[p:] : « \n<session>... » du gabarit des outils figés
            messages.append({"role": "system", "content": contenu})
        elif role == "user":
            messages.append({"role": "user", "content": seg.strip()})
        else:
            sain = _CANAL.sub("", seg)
            messages.extend(_messages_du_tour(_elements(sain), compteur))
            if ferme and sain.endswith("<tool_response|>\n"):
                # « \n<turn|> » juste après des réponses d'outils : le modèle a répondu par un message vide, que le
                # gabarit écrit ainsi ; sans lui, le prompt rendu perd ces jetons
                messages.append({"role": "assistant", "content": ""})
    return messages, outils


def reparer_reflexion_ouverte(texte: str) -> str | None:
    """(porte 0, vu sur l'enregistrement de la mise au point : 35 réponses sur 2 609) Gemma ouvre parfois un bloc de réflexion
    et le « ferme » par la fin d'un appel d'outil (« <|channel>thought<tool_call|><|tool_call>call:f{…}<tool_call|> ») : la
    réponse est en fait cet appel. Rend le texte à partir du premier « <|tool_call> » si la réflexion n'a jamais été fermée
    avant lui et que la suite se lit ; sinon None (la réponse reste à balisage non lu, comptée)."""
    if not texte.startswith("<|channel>") or "<channel|>" in texte:
        return None
    i = texte.find("<|tool_call>")
    if i < 0:
        return None
    reste = texte[i:]
    try:
        el = _elements(_CANAL.sub("", reste).rstrip())
    except ErreurConversion:
        return None
    return reste if el and all(e[0] in ("appel", "texte") for e in el) and any(e[0] == "appel" for e in el) else None


def lire_reponse(sortie_gemma: str, nb_appels: int, stats: collections.Counter | None = None) -> tuple[dict, bool]:
    """La réponse enregistrée relue (analyser_reponse), après la réparation d'une réflexion jamais fermée (comptée)."""
    r = reparer_reflexion_ouverte(sortie_gemma)
    if r is not None:
        if stats is not None:
            stats["reponse_reparee"] += 1
        sortie_gemma = r
    return analyser_reponse(sortie_gemma, nb_appels)


def analyser_reponse(texte: str, depart_id: int = 0) -> tuple[dict, bool]:
    """La réponse enregistrée (texte détokenisé) en message d'assistant. Renvoie (message, lue_proprement) : si le
    balisage est coupé (réponse tronquée), le texte brut devient le contenu."""
    brut = _CANAL.sub("", texte)
    while brut.endswith("<turn|>"):
        brut = brut[:-len("<turn|>")]
    if "<|channel>" in brut:        # un bloc de réflexion jamais fermé (sortie abîmée) : le texte brut, signalé
        return {"role": "assistant", "content": brut.strip()}, False
    try:
        elements = _elements(brut)
    except ErreurConversion:
        return {"role": "assistant", "content": brut.strip()}, False
    msgs = _messages_du_tour([e for e in elements if e[0] != "reponse"], [depart_id])
    if not msgs:
        return {"role": "assistant", "content": ""}, True
    if len(msgs) == 1:
        return msgs[0], True
    # plusieurs messages : texte et appels séparés, on les réunit en un seul message d'assistant
    fusion = {"role": "assistant", "content": " ".join(m["content"] for m in msgs if m.get("content"))}
    appels = [c for m in msgs for c in m.get("tool_calls", [])]
    if appels:
        fusion["tool_calls"] = appels
    return fusion, False


# ───────────────────────── la cible : tokenizer et gabarit lus sur le disque ─────────────────────────

class Cible:
    """Ce dont la conversion a besoin d'un candidat : rendre un gabarit, encoder, décoder. `CibleLocale` le fait avec
    un dossier du disque ; les tests le font avec un faux."""
    nom = "cible"
    chemin = ""
    tokenizer_sha256 = ""
    gabarit_sha256 = ""
    gabarit_source = ""
    bos = ""
    eos = ""
    gabarit_args: dict = {}

    def encoder(self, texte: str) -> list[int]:
        raise NotImplementedError

    def decoder(self, ids: list[int]) -> str:
        raise NotImplementedError

    def rendre(self, messages: list[dict], outils: list[dict] | None, ajouter_invite: bool) -> str:
        raise NotImplementedError

    def decrire(self) -> dict:
        return {"nom": self.nom, "chemin": self.chemin, "tokenizer_sha256": self.tokenizer_sha256,
                "gabarit_sha256": self.gabarit_sha256, "gabarit_source": self.gabarit_source, "bos_token": self.bos,
                "eos_token": self.eos, "gabarit_args": self.gabarit_args}


def _sha(octets: bytes) -> str:
    return hashlib.sha256(octets).hexdigest()


def _jeton(v) -> str:
    if isinstance(v, dict):
        return v.get("content", "")
    return v or ""


class CibleLocale(Cible):
    def __init__(self, chemin: str, gabarit: str | None = None, gabarit_args: dict | None = None, nom: str | None = None,
                 avec_gabarit: bool = True):
        chemin = os.path.expanduser(chemin)
        if not os.path.isdir(chemin):
            raise ErreurConversion(f"tokenizer cible introuvable : {chemin} n'est pas un dossier (rien n'est téléchargé : "
                                   "le dossier doit déjà être sur le disque, avec tokenizer.json et un gabarit de discussion)")
        fichier = os.path.join(chemin, "tokenizer.json")
        if not os.path.exists(fichier):
            autres = [f for f in ("tokenizer.model", "tekken.json", "vocab.json") if os.path.exists(os.path.join(chemin, f))]
            raise ErreurConversion(f"{chemin} n'a pas de tokenizer.json" + (f" (il a {', '.join(autres)} : le convertir en "
                                   "tokenizer.json d'abord)" if autres else ""))
        try:
            from tokenizers import Tokenizer
        except ImportError as e:
            raise ErreurConversion("le paquet `tokenizers` manque (utiliser ~/.cache/agent-sous-charge/venv-tau/bin/python)") from e
        brut = open(fichier, "rb").read()
        self.tk = Tokenizer.from_str(brut.decode("utf-8"))
        self.chemin, self.tokenizer_sha256 = chemin, _sha(brut)
        self.nom = nom or os.path.basename(chemin.rstrip("/"))
        cfg = {}
        cp = os.path.join(chemin, "tokenizer_config.json")
        if os.path.exists(cp):
            cfg = json.load(open(cp))
        self.bos, self.eos = _jeton(cfg.get("bos_token")), _jeton(cfg.get("eos_token"))
        self.gabarit_args = dict(gabarit_args or {})
        self._gabarits, texte = {}, None
        if not avec_gabarit and not gabarit:
            # (porte 0) le tokenizer source ne sert qu'à détokeniser : son gabarit n'est ni lu ni compilé (celui de la
            # fusion du 26B n'a pas à passer par le bac à sable de jinja2)
            self.gabarit_source = ""
        elif gabarit:
            if not os.path.exists(gabarit):
                raise ErreurConversion(f"gabarit introuvable : {gabarit}")
            texte, self.gabarit_source = open(gabarit).read(), os.path.abspath(gabarit)
        elif os.path.exists(os.path.join(chemin, "chat_template.jinja")):
            texte = open(os.path.join(chemin, "chat_template.jinja")).read()
            self.gabarit_source = os.path.join(chemin, "chat_template.jinja")
        elif cfg.get("chat_template"):
            ct = cfg["chat_template"]
            self.gabarit_source = cp
            if isinstance(ct, list):
                self._gabarits = {t.get("name"): t["template"] for t in ct}
                texte = self._gabarits.get("default") or next(iter(self._gabarits.values()))
            else:
                texte = ct
        if not texte and not avec_gabarit:      # le tokenizer source ne sert qu'à détokeniser
            texte = ""
        elif not texte:
            raise ErreurConversion(f"{chemin} : aucun gabarit de discussion (chat_template.jinja, ou chat_template dans "
                                   "tokenizer_config.json) ; en donner un avec --gabarit")
        self.gabarit_sha256 = _sha(texte.encode())
        self._env = self._environnement()
        self._modele = self._env.from_string(texte)
        self._modele_outils = self._env.from_string(self._gabarits["tool_use"]) if "tool_use" in self._gabarits else None

    @staticmethod
    def _environnement():
        import jinja2
        import jinja2.ext
        import jinja2.exceptions
        from jinja2.sandbox import ImmutableSandboxedEnvironment
        env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=[jinja2.ext.loopcontrols])

        def tojson(x, ensure_ascii=False, indent=None, separators=None, sort_keys=False):
            return json.dumps(x, ensure_ascii=ensure_ascii, indent=indent, separators=separators, sort_keys=sort_keys)

        def echec(message):
            raise jinja2.exceptions.TemplateError(message)

        env.filters["tojson"] = tojson
        env.globals["raise_exception"] = echec
        env.globals["strftime_now"] = lambda f: datetime.datetime(2026, 11, 20, 12, 0, 0).strftime(f)   # fixe : reproductible
        return env

    def encoder(self, texte: str) -> list[int]:
        return self.tk.encode(texte, add_special_tokens=False).ids

    def decoder(self, ids: list[int]) -> str:
        return self.tk.decode(list(ids), skip_special_tokens=False)

    def rendre(self, messages, outils, ajouter_invite):
        import copy
        modele = self._modele_outils if (outils and self._modele_outils) else self._modele
        try:
            return modele.render(messages=copy.deepcopy(messages), tools=outils or None, add_generation_prompt=ajouter_invite,
                                 bos_token=self.bos, eos_token=self.eos, **self.gabarit_args)
        except Exception as e:      # jinja2.TemplateError, TypeError d'un gabarit pointilleux...
            raise ErreurConversion(f"le gabarit de {self.nom} refuse les messages : {type(e).__name__} : {e}") from e


def trouver_tokenizer_gemma(explicite: str | None = None, modele: str = "") -> str:
    """Le tokenizer Gemma déjà sur le disque (jamais téléchargé) : celui qu'on donne, sinon le cache de l'expérience, sinon
    le cache de HuggingFace."""
    if explicite:
        return explicite
    base = os.path.expanduser("~/.cache/agent-sous-charge/tokenizers")
    ordre = ["gemma-4-26b-a4b", "gemma-4-31b-842da37", "gemma-4-31b"]
    if "31" in modele:
        ordre = ["gemma-4-31b-842da37", "gemma-4-31b", "gemma-4-26b-a4b"]
    candidats = [os.path.join(base, d) for d in ordre]
    import glob
    candidats += sorted(glob.glob(os.path.expanduser("~/.cache/huggingface/hub/models--google--gemma*/snapshots/*")))
    for c in candidats:
        if os.path.exists(os.path.join(c, "tokenizer.json")):
            return c
    raise ErreurConversion("aucun tokenizer Gemma sur le disque (cherché dans ~/.cache/agent-sous-charge/tokenizers et "
                           "~/.cache/huggingface) : donner --source-tokenizer ; rien n'est téléchargé")


# ───────────────────────── la conversion ─────────────────────────

def _empreinte_fichier(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def chiffres_du_sel(cible: Cible, repli: bool = False) -> list[int] | None:
    """Les dix tokens des chiffres 0 à 9 chez le candidat, un token chacun et distincts (sinon None : le moteur les lira
    par le /tokenize du serveur, ou il faudra les donner à la main). (porte 0) repli : à défaut de chiffres d'un seul
    jeton, dix lettres d'un seul jeton (le sel n'a besoin que de dix jetons distincts posés après le préfixe : le rejeu
    impose la longueur de la réponse, le sens des jetons n'y joue aucun rôle)."""
    d = cible.encoder("0123456789")
    if len(d) == 10 and len(set(d)) == 10:
        return d
    seuls = [cible.encoder(str(c)) for c in range(10)]
    if all(len(x) == 1 for x in seuls) and len({x[0] for x in seuls}) == 10:
        return [x[0] for x in seuls]
    if repli:
        lettres = [cible.encoder(c) for c in "abcdefghij"]
        if all(len(x) == 1 for x in lettres) and len({x[0] for x in lettres}) == 10:
            return [x[0] for x in lettres]
    return None


def separer_session(messages: list[dict]) -> list[dict]:
    """(porte 0) le bloc `<session>` (propre à la conversation) sorti du message système en un SECOND message système,
    juste après : le règlement et les outils (communs à toutes les conversations) restent devant lui quel que soit le
    gabarit du candidat. C'est la marche « outils figés dans le préfixe » du Gemma (son gabarit coupe le message système au
    même marqueur et rend les outils entre les deux) faite dans les messages : Granite 4 écrit les outils APRÈS le contenu
    du message système, LFM2 aussi ; sans cette séparation, le préfixe commun s'arrêterait au règlement."""
    if not messages or messages[0].get("role") != "system" or not isinstance(messages[0].get("content"), str):
        return messages
    t = messages[0]["content"]
    if "\n<session>" not in t:
        return messages
    avant, apres = t.split("\n<session>", 1)
    return [{"role": "system", "content": avant.strip()}, {"role": "system", "content": "<session>" + apres}] + messages[1:]


def _suffixe_reponse(avec: str, invite: str) -> tuple[str, bool]:
    """La part du rendu « avec la réponse » qui suit le rendu « avec l'invite de génération ». Renvoie (texte, propre) ;
    `propre` est faux si l'invite n'est pas un préfixe (on prend alors ce qui suit le préfixe commun)."""
    propre = avec.startswith(invite)
    if propre:
        suite = avec[len(invite):]
    else:
        p = 0
        court = min(len(avec), len(invite))
        while p < court and avec[p] == invite[p]:
            p += 1
        suite = avec[p:]
    # Tout ce que le gabarit écrit entre l'invite et la fin du message compte, y compris sa colle (le « \n » de Gemma
    # après un résultat d'outil : le modèle l'écrit réellement dans la plupart des cas, essai à sec du 20/11).
    return suite.rstrip("\n"), propre      # le « \n » d'après le jeton de fin de tour n'est pas généré par le modèle


def messages_de_l_appel(a: dict, source, session_a_part: bool = False) -> tuple[list[dict], list[dict], dict, bool]:
    """(messages, outils, réponse, réponse lue proprement) d'un appel enregistré, tels que le candidat les reçoit
    (le recoupement par transformers, pod/atelier/recouper_gabarit.py, part des mêmes)."""
    messages, outils = analyser_gemma(source.decoder(a["prompt_token_ids"]))
    nb_appels = sum(len(m.get("tool_calls", [])) for m in messages)
    reponse, propre = lire_reponse(source.decoder(a["token_ids"]), nb_appels)
    if session_a_part:
        messages = separer_session(messages)
    return messages, outils, reponse, propre


def convertir_appel(a: dict, source: Cible | object, cible: Cible, stats: collections.Counter,
                    session_a_part: bool = False, verifier_texte: bool = False) -> dict:
    """Un appel enregistré en un appel du candidat (mêmes champs, jetons du candidat). verifier_texte : l'aller-retour du
    texte (décoder les jetons convertis rend le texte rendu), compté dans stats."""
    texte = source.decoder(a["prompt_token_ids"])
    messages, outils = analyser_gemma(texte)
    nb_appels = sum(len(m.get("tool_calls", [])) for m in messages)
    if session_a_part:
        messages = separer_session(messages)
    prompt = cible.rendre(messages, outils, True)
    sortie_gemma = source.decoder(a["token_ids"])
    reponse, propre = lire_reponse(sortie_gemma, nb_appels, stats)
    if not propre:
        stats["reponse_balisage_non_lu"] += 1
    avec = cible.rendre(messages + [reponse], outils, False)
    suite, invite_prefixe = _suffixe_reponse(avec, prompt)
    if not invite_prefixe:
        stats["reponse_hors_invite"] += 1
    ids_prompt, ids_sortie = cible.encoder(prompt), cible.encoder(suite)
    if verifier_texte:
        # (porte 0) l'aller-retour : le texte, sinon au moins les jetons (un décodage qui normalise les espaces rend un autre
        # texte mais les mêmes jetons une fois réencodé)
        stats["aller_retour_echantillon"] += 1
        if cible.decoder(ids_prompt) == prompt and cible.decoder(ids_sortie) == suite:
            stats["aller_retour_identiques"] += 1
        elif cible.encoder(cible.decoder(ids_prompt)) == ids_prompt and cible.encoder(cible.decoder(ids_sortie)) == ids_sortie:
            stats["aller_retour_identiques"] += 1
            stats["aller_retour_jetons_seulement"] += 1
    if not ids_sortie:
        # une réponse vide ne se rejoue pas (min_tokens = max_tokens = 0) : un jeton au moins, compté
        stats["reponse_vide"] += 1
        ids_sortie = cible.encoder(cible.eos) or cible.encoder(" ")
    stats["appels_avec_outils"] += 1 if reponse.get("tool_calls") else 0
    return {**{k: a[k] for k in ("type", "conv", "appel", "tour", "rang", "scenario") if k in a},
            "prompt_token_ids": ids_prompt, "token_ids": ids_sortie, "fin_raison": a.get("fin_raison"),
            "tokens_cache": None}


def _dossier_entree(entree: str) -> tuple[str, str | None]:
    if os.path.isdir(entree):
        e = os.path.join(entree, FICHIER_ENREGISTREMENT)
        j = os.path.join(entree, FICHIER_JOURNAL)
        return e, (j if os.path.exists(j) else None)
    j = os.path.join(os.path.dirname(os.path.abspath(entree)), FICHIER_JOURNAL)
    return entree, (j if os.path.exists(j) else None)


def convertir(entree: str, sortie: str, cible: Cible, source, nom_source: str = "", max_appels: int | None = None,
              progression=None, session_a_part: bool = False, echantillon_texte: int = 0, repli_sel: bool = False) -> dict:
    """Convertit le dossier de rejeu `entree` (ou son conversations.jsonl) vers le dossier `sortie`. `source` : tout objet
    qui a `decoder(ids) -> texte` (le tokenizer Gemma). Renvoie le manifeste (aussi écrit dans `sortie`)."""
    fichier, journal = _dossier_entree(entree)
    if not os.path.exists(fichier):
        raise ErreurConversion(f"enregistrement introuvable : {fichier}")
    if os.path.abspath(os.path.dirname(os.path.abspath(fichier))) == os.path.abspath(sortie):
        raise ErreurConversion("la sortie est le dossier de l'entrée : refus d'écraser l'enregistrement de référence")
    os.makedirs(sortie, exist_ok=True)
    chiffres = chiffres_du_sel(cible, repli=repli_sel)
    # (porte 0) l'aller-retour du texte sur un appel sur `pas_texte` (echantillon_texte appels visés), tous si 0 < n ≤ appels
    pas_texte = 0
    if echantillon_texte:
        with open(fichier) as f_:
            n_ = sum(1 for l_ in f_ if '"type": "appel"' in l_)
        n_ = min(n_, max_appels) if max_appels else n_
        pas_texte = max(1, n_ // echantillon_texte)
    stats: collections.Counter = collections.Counter()
    ent_src, n_src_p, n_src_g, n_tgt_p, n_tgt_g = None, [], [], [], []
    tmp = os.path.join(sortie, FICHIER_ENREGISTREMENT + ".tmp")
    with open(fichier) as f, open(tmp, "w") as g:
        brut = f.readline()
        ent_src = json.loads(brut) if brut.strip() else None
        if not ent_src or ent_src.get("type") != "entete":
            raise ErreurConversion(f"{fichier} : pas d'en-tête à la première ligne")
        entete = {"type": "entete", "modele": cible.nom, "gabarit_sha256": cible.gabarit_sha256,
                  "partie": ent_src.get("partie"), "graine": ent_src.get("graine"), "variante": ent_src.get("variante"),
                  "date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "conversion": {"source": os.path.abspath(fichier), "cible": cible.decrire(),
                                 "sel_chiffres": ",".join(map(str, chiffres)) if chiffres else None},
                  "source_entete": ent_src}
        g.write(json.dumps(entete, ensure_ascii=False) + "\n")
        for brut in f:
            if not brut.strip():
                continue
            a = json.loads(brut)
            if a.get("type") != "appel":
                continue
            if max_appels is not None and stats["appels"] >= max_appels:
                break
            try:
                b = convertir_appel(a, source, cible, stats, session_a_part=session_a_part,
                                    verifier_texte=bool(pas_texte) and stats["appels"] % pas_texte == 0)
            except ErreurConversion as e:
                raise ErreurConversion(f"{a.get('conv')} appel {a.get('appel')} : {e}") from e
            g.write(json.dumps(b, ensure_ascii=False) + "\n")
            stats["appels"] += 1
            n_src_p.append(len(a["prompt_token_ids"]))
            n_src_g.append(len(a["token_ids"]))
            n_tgt_p.append(len(b["prompt_token_ids"]))
            n_tgt_g.append(len(b["token_ids"]))
            if progression and stats["appels"] % 200 == 0:
                progression(stats["appels"])
    if not stats["appels"]:
        os.remove(tmp)
        raise ErreurConversion(f"aucun appel dans {fichier}")
    final = os.path.join(sortie, FICHIER_ENREGISTREMENT)
    os.replace(tmp, final)
    if journal:
        shutil.copyfile(journal, os.path.join(sortie, FICHIER_JOURNAL))

    R_cible = rj.Reservoir(final, os.path.join(sortie, FICHIER_JOURNAL) if journal else None)
    # le préfixe commun de la source, sur les appels convertis seulement (même périmètre)
    p_src = _prefixe_source(fichier, stats["appels"])
    somme = lambda x: sum(x) or 1
    manifeste = {
        "type": "manifeste_conversion",
        "date": entete["date"],
        "entree": os.path.abspath(fichier), "entree_empreinte": _empreinte_fichier(fichier),
        "journal_recopie": bool(journal),
        "tokenizer_source": nom_source or getattr(source, "chemin", ""),
        "cible": cible.decrire(),
        "sortie": os.path.abspath(final), "sortie_empreinte": R_cible.empreinte,
        "conversations": len(R_cible.convs), "appels": stats["appels"],
        "prefixe_commun": R_cible.prefixe, "prefixe_commun_gemma": p_src,
        "prompt_moyen": round(statistics.mean(n_tgt_p), 1), "prompt_moyen_gemma": round(statistics.mean(n_src_p), 1),
        "generes_moyen": round(statistics.mean(n_tgt_g), 2), "generes_moyen_gemma": round(statistics.mean(n_src_g), 2),
        "rapport_jetons_prompt": round(somme(n_tgt_p) / somme(n_src_p), 4),
        "rapport_jetons_reponse": round(somme(n_tgt_g) / somme(n_src_g), 4),
        "rapport_jetons_total": round((somme(n_tgt_p) + somme(n_tgt_g)) / (somme(n_src_p) + somme(n_src_g)), 4),
        "rapport_prefixe": round(R_cible.prefixe / p_src, 4) if p_src else None,
        "sel_chiffres": ",".join(map(str, chiffres)) if chiffres else None,
        "anomalies": {k: stats[k] for k in ("reponse_balisage_non_lu", "reponse_hors_invite", "reponse_vide") if stats[k]},
        "session_a_part": session_a_part,
        "reponses_reparees": stats["reponse_reparee"],
        "aller_retour_texte": ({"echantillon": stats["aller_retour_echantillon"], "identiques": stats["aller_retour_identiques"],
                                "jetons_seulement": stats["aller_retour_jetons_seulement"]} if pas_texte else None),
        "sel_jetons": (None if not chiffres else "chiffres" if chiffres == chiffres_du_sel(cible) else "lettres (repli)"),
        "appels_avec_outils": stats["appels_avec_outils"],
        "avertissements": [],
        "limites": ["gabarit rendu par jinja2 (comme transformers), pas par transformers : à recouper sur le pod",
                    "identifiants d'appels d'outils générés (call_N)",
                    "trajectoires du professeur imposées : le candidat pourrait en produire d'autres (relecture de Sol, P0)"],
    }
    if chiffres is None:
        manifeste["avertissements"].append("les chiffres 0 à 9 ne sont pas dix tokens distincts chez la cible : "
                                           "le sel ne marche qu'avec --sel-chiffres donné à la main")
    if manifeste["rapport_prefixe"] is not None and manifeste["rapport_prefixe"] < 0.5:
        manifeste["avertissements"].append("le préfixe commun tombe sous la moitié de celui de Gemma : le gabarit du candidat "
                                           "place sans doute des éléments propres à la conversation avant le règlement")
    with open(os.path.join(sortie, FICHIER_MANIFESTE), "w") as f:
        json.dump(manifeste, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return manifeste


def _prefixe_source(fichier: str, n_appels: int) -> int | None:
    """Le préfixe commun aux premiers appels de la source (comme Reservoir), limité aux n premiers appels lus."""
    premiers, vus = {}, 0
    with open(fichier) as f:
        f.readline()
        for brut in f:
            if not brut.strip():
                continue
            a = json.loads(brut)
            if a.get("type") != "appel":
                continue
            vus += 1
            if vus > n_appels:
                break
            if a["tour"] == 0 and a["rang"] == 0:
                premiers[a["conv"]] = a["prompt_token_ids"]
    if not premiers:
        return None
    lst = list(premiers.values())
    court = min(len(x) for x in lst)
    p = 0
    while p < court and all(x[p] == lst[0][p] for x in lst):
        p += 1
    return p


def ecart_aller_retour(entree: str, sortie: str) -> dict:
    """Pour une cible qui a le vocabulaire de Gemma : les identifiants convertis contre ceux de l'enregistrement, appel
    par appel (même ordre dans les deux fichiers). Dit l'écart, sans le cacher."""
    a_f, _ = _dossier_entree(entree)
    s_f = os.path.join(sortie, FICHIER_ENREGISTREMENT) if os.path.isdir(sortie) else sortie
    ident_p = ident_g = n = 0
    ecarts_p, ecarts_g, premiers = [], [], []
    par_cause = collections.Counter()
    exemples = []
    with open(a_f) as fa, open(s_f) as fs:
        fa.readline()
        fs.readline()
        for la, ls in zip(fa, fs):
            if not la.strip():
                continue
            a, b = json.loads(la), json.loads(ls)
            n += 1
            pa, pb, ga, gb = a["prompt_token_ids"], b["prompt_token_ids"], a["token_ids"], b["token_ids"]
            if pa == pb:
                ident_p += 1
            else:
                k = 0
                while k < min(len(pa), len(pb)) and pa[k] == pb[k]:
                    k += 1
                premiers.append(k)
                if len(exemples) < 3:
                    exemples.append({"conv": a["conv"], "appel": a["appel"], "premier_ecart": k,
                                     "longueur_gemma": len(pa), "longueur_convertie": len(pb)})
            ecarts_p.append(len(pb) - len(pa))
            if ga == gb:
                ident_g += 1
            else:
                ecarts_g.append(len(gb) - len(ga))
                par_cause[len(gb) - len(ga)] += 1
    return {"appels": n, "prompts_identiques": ident_p, "part_prompts_identiques": round(ident_p / n, 4) if n else None,
            "reponses_identiques": ident_g, "part_reponses_identiques": round(ident_g / n, 4) if n else None,
            "ecart_longueur_prompt_moyen": round(statistics.mean(ecarts_p), 3) if ecarts_p else None,
            "ecart_longueur_prompt_max_abs": max((abs(x) for x in ecarts_p), default=0),
            "premier_ecart_median": statistics.median(premiers) if premiers else None,
            "ecarts_longueur_reponse": dict(par_cause.most_common(6)),
            "exemples_prompt_different": exemples}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("entree", help="dossier de rejeu (conversations.jsonl, journal-enregistrement.jsonl) ou son conversations.jsonl")
    p.add_argument("sortie", help="dossier de sortie (jamais le dossier de l'entrée ; hors du dépôt)")
    p.add_argument("--cible", required=True, help="dossier local du tokenizer du candidat (tokenizer.json + gabarit)")
    p.add_argument("--gabarit", default=None, help="gabarit jinja à utiliser à la place de celui du dossier")
    p.add_argument("--gabarit-args", default="", help='arguments du gabarit en JSON, ex. \'{"enable_thinking": false}\'')
    p.add_argument("--source-tokenizer", default=None, help="dossier du tokenizer Gemma (sinon cherché sur le disque)")
    p.add_argument("--nom", default=None, help="nom du modèle cible (sinon le nom du dossier)")
    p.add_argument("--max-appels", type=int, default=None, help="n'en convertir que les n premiers (essai)")
    p.add_argument("--aller-retour", action="store_true", help="cible au vocabulaire de Gemma : mesurer l'écart des identifiants")
    # (porte 0 du moonshot, sur la machine : pod/atelier/candidats.sh)
    p.add_argument("--session-a-part", action="store_true", help="le bloc <session> en second message système (outils dans le préfixe)")
    p.add_argument("--echantillon-texte", type=int, default=0, help="l'aller-retour du texte sur environ N appels répartis")
    p.add_argument("--repli-sel", action="store_true", help="à défaut de chiffres d'un jeton, dix lettres d'un jeton pour le sel")
    a = p.parse_args(argv)
    try:
        args = json.loads(a.gabarit_args) if a.gabarit_args else {}
        entete = json.loads(open(_dossier_entree(a.entree)[0]).readline()) if os.path.exists(_dossier_entree(a.entree)[0]) else {}
        src = CibleLocale(trouver_tokenizer_gemma(a.source_tokenizer, str(entete.get("modele", ""))), avec_gabarit=False)
        cible = CibleLocale(a.cible, a.gabarit, args, a.nom)
        m = convertir(a.entree, a.sortie, cible, src, nom_source=src.chemin, max_appels=a.max_appels,
                      progression=lambda n: print(f"  {n} appels", file=sys.stderr), session_a_part=a.session_a_part,
                      echantillon_texte=a.echantillon_texte, repli_sel=a.repli_sel)
        if a.aller_retour:
            m["aller_retour"] = ecart_aller_retour(a.entree, a.sortie)
            with open(os.path.join(a.sortie, FICHIER_MANIFESTE), "w") as f:
                json.dump(m, f, ensure_ascii=False, indent=2)
                f.write("\n")
    except ErreurConversion as e:
        print(f"convertir_rejeu : {e}", file=sys.stderr)
        return 2
    print(json.dumps({k: m[k] for k in ("appels", "conversations", "prefixe_commun", "prefixe_commun_gemma", "prompt_moyen",
                                         "generes_moyen", "rapport_jetons_prompt", "rapport_jetons_reponse",
                                         "sel_chiffres", "anomalies", "avertissements") if k in m}
                     | ({"aller_retour": m["aller_retour"]} if "aller_retour" in m else {}), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
