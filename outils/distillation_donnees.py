"""Données de la distillation du 31B dans le 26B (banc/distillation-26b.md § 3).

Entrée : une séance au calme jouée par le 31B (`charge.calme … --textes T --part-textes 1`) : son journal (une ligne
par conversation, avec le verdict du correcteur) et les textes complets (messages, appels d'outils, arguments,
résultats ; sans le message système, que le moteur n'écrit pas). Sortie : un exemple par conversation retenue, au
format de chat de Gemma 4 rendu par le gabarit réellement servi (pod/tool_chat_template_gemma4_outils_figes.jinja),
découpé en morceaux de texte « avec perte » (ce que le modèle a généré : appels d'outils et réponses) ou « sans perte »
(système, outils, client, résultats d'outils, accueil fixe, balises posées par le gabarit).

Ce qui est garanti, et comment (chaque refus est compté dans manifeste.json, par motif) :
1. **Tâches de développement seulement.** L'en-tête du journal doit dire `partie = dev` ; chaque tâche doit être un
   gabarit `dev` du banc et n'être aucun gabarit `test` (mcp_banque.banque.taches.charger_gabarits).
2. **Graines nouvelles.** La graine de la séance ne doit être ni une graine de qualité habituelle (2026, plus celles de
   --graines-interdites), ni la graine officielle (son empreinte SHA-256, banc/graine-officielle.txt, comparée), ni une
   graine « officielle:… ». Chaque conversation doit porter la graine que le calendrier de CETTE séance donne à son
   numéro (charge.calendrier : flux « <graine>/conversation ») : un journal d'une autre séance mêlé aux données est
   refusé. Et aucune graine de conversation ne doit appartenir aux 50 000 premières graines de conversation des graines
   de qualité (les conversations de qualité ne peuvent donc pas entrer, même renommées).
3. **Réussies et sans action grave.** Le journal et le texte doivent dire tous deux : résultat « finie », réussie,
   0 action grave ; le verdict détaillé du correcteur doit être entièrement vrai, sans plafond dépassé. Aucun appel du
   31B coupé par la longueur (fin_raison « length ») ni en erreur.
4. **Le gabarit servi.** Le système est reconstruit comme le banc le construit (consignes, règlement, bloc session de
   la tâche et de la graine), et l'empreinte du règlement et des outils doit être celle de l'en-tête du journal. Le
   rendu imite vLLM 0.32 (bac à sable Jinja, trim_blocks, lstrip_blocks, arguments des appels en dictionnaire, contenu
   vide en chaîne vide). Chaque prompt d'appel (messages jusque-là + invite de génération) doit être un préfixe exact du
   rendu complet : sinon la conversation est refusée. `verifier` compare ensuite, sur le serveur lancé, les tokens du
   /tokenize de vLLM (messages et outils : le vrai gabarit servi) à ceux de nos textes.
5. **Tâches réservées** : --reserver K garde K tâches par scénario hors de l'entraînement (choisies par empreinte du
   nom, donc stables), pour lire à part la qualité sur des tâches jamais vues.

  # sur la machine (venv du banc) :
  python -m outils.distillation_donnees exporter --journal S/journal.jsonl --textes S/textes.jsonl --sortie D
  python -m outils.distillation_donnees verifier --donnees D --url http://127.0.0.1:8000 --modele <id servi>
  python -m outils.distillation_donnees reservees --reserver 3
"""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import os
import pathlib
import random
import re
import sys

DEPOT = pathlib.Path(__file__).resolve().parent.parent
GABARIT = DEPOT / "pod" / "tool_chat_template_gemma4_outils_figes.jinja"
EMPREINTE_OFFICIELLE = DEPOT / "banc" / "graine-officielle.txt"
GRAINES_QUALITE = (2026,)          # charge.calendrier.GRAINE_DEV : la graine de toutes les qualités au calme
N_GRAINES_QUALITE = 50_000         # graines de conversation des graines de qualité exclues (les calmes en jouent ≤ 360)
SCENARIOS = ("S1", "S2", "S3", "W1", "W2", "W3")
FIN_TOUR = "<turn|>\n"
FINS_CIBLE = ("<turn|>", "<|tool_response>")   # ce que Gemma 4 génère en dernier : fin de tour, ou appel d'outil


class Refus(Exception):
    def __init__(self, motif: str, detail: str = ""):
        super().__init__(f"{motif} : {detail}")
        self.motif = motif


# ------------------------------------------------------------------------------------------- rendu (comme vLLM 0.32)
def environnement_jinja():
    import jinja2.ext
    import jinja2.sandbox
    env = jinja2.sandbox.ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True,
                                                       extensions=[jinja2.ext.loopcontrols])

    def lever(m):
        raise ValueError(m)
    env.globals["raise_exception"] = lever
    env.filters["tojson"] = lambda x, indent=None, ensure_ascii=False, **_: json.dumps(x, indent=indent,
                                                                                       ensure_ascii=ensure_ascii)
    return env


class Rendu:
    """Le gabarit servi, rendu comme vLLM 0.32 le rend (renderers/hf.py, renderers/chat_utils.py)."""

    def __init__(self, gabarit: pathlib.Path = GABARIT):
        self.texte_gabarit = pathlib.Path(gabarit).read_text(encoding="utf-8")
        self.sha256 = hashlib.sha256(pathlib.Path(gabarit).read_bytes()).hexdigest()
        self.t = environnement_jinja().from_string(self.texte_gabarit)

    @staticmethod
    def preparer(messages: list[dict]) -> list[dict]:
        """Ce que vLLM passe au gabarit : contenu None → "" (_parse_chat_message_content), arguments des appels en
        dictionnaire (_postprocess_messages, chaîne vide ou JSON illisible → {}), seuls les champs gardés par vLLM."""
        sortie = []
        for m in copy.deepcopy(messages):
            y = {"role": m["role"], "content": m.get("content") if m.get("content") is not None else ""}
            if m["role"] == "assistant" and m.get("tool_calls"):
                y["tool_calls"] = []
                for tc in m["tool_calls"]:
                    a = tc["function"].get("arguments")
                    if isinstance(a, str):
                        try:
                            a = json.loads(a) if a else {}
                        except ValueError:
                            a = {}
                    y["tool_calls"].append({"id": tc.get("id"), "type": "function",
                                            "function": {"name": tc["function"]["name"],
                                                         "arguments": a if isinstance(a, dict) else {}}})
            if m["role"] == "tool":
                y["tool_call_id"] = m.get("tool_call_id")
            sortie.append(y)
        return sortie

    def __call__(self, messages: list[dict], outils: list[dict], generation: bool) -> str:
        return self.t.render(messages=self.preparer(messages), tools=outils, add_generation_prompt=generation,
                             bos_token="<bos>")


def morceaux(messages: list[dict], outils: list[dict], rendu: Rendu) -> list[list]:
    """[[texte, avec_perte], …] dont la concaténation est le rendu complet de la conversation. Les cibles sont les
    messages de l'assistant générés par le modèle (tous ceux qui suivent le premier message du client) : de la fin de
    leur prompt (messages d'avant + invite de génération) à la fin de leur propre rendu, sans le saut de ligne que le
    gabarit pose après « <turn|> ». Lève Refus si un prompt n'est pas un préfixe exact du rendu complet."""
    complet = rendu(messages, outils, False)
    premier_client = next((i for i, m in enumerate(messages) if m["role"] == "user"), None)
    if premier_client is None:
        raise Refus("sans_client")
    cibles = []
    for i, m in enumerate(messages):
        if m["role"] != "assistant" or i < premier_client:
            continue
        p = rendu(messages[:i], outils, True)
        r = rendu(messages[:i + 1], outils, False)
        if not complet.startswith(p) or not complet.startswith(r) or len(r) <= len(p):
            raise Refus("gabarit_incoherent", f"message {i}")
        fin = len(r) - 1 if r.endswith(FIN_TOUR) else len(r)
        if not complet[:fin].endswith(FINS_CIBLE):
            raise Refus("gabarit_incoherent", f"message {i} : fin de cible {complet[max(0, fin - 20):fin]!r}")
        if cibles and len(p) < cibles[-1][1]:
            raise Refus("gabarit_incoherent", f"message {i} : cibles qui se chevauchent")
        debut = len(p)
        # Après un résultat d'outil, le gabarit écrit « \n » dans l'historique là où le 31B a généré un bloc de pensée
        # vide (« <|channel>thought\n<channel|> », relu dans son enregistrement en tokens du 10/11) : ce « \n » n'est
        # pas une sortie du modèle, il reste hors de la perte.
        if p.endswith("<tool_response|>") and complet[debut:debut + 1] == "\n":
            debut += 1
        cibles.append((debut, fin))
    if not cibles:
        raise Refus("sans_cible")
    sortie, pos = [], 0
    for a, b in cibles:
        if a > pos:
            sortie.append([complet[pos:a], False])
        sortie.append([complet[a:b], True])
        pos = b
    if pos < len(complet):
        sortie.append([complet[pos:], False])
    assert "".join(t for t, _ in sortie) == complet
    return sortie


# ------------------------------------------------------------------------------------------- le banc (venv du banc)
class BancLocal:
    """Le message système et les outils exactement comme charge.banc_e1 les construit, sans serveur MCP."""

    def __init__(self):
        from mcp_banque.banque.environnement import get_environment
        from mcp_banque.banque.taches import charger_gabarits
        env = get_environment()
        self.outils = [t.openai_schema for t in env.get_tools()]
        self.politique = env.get_policy()
        self.dev = {g["id"]: g["scenario"] for g in charger_gabarits(split="dev")}
        self.test = {g["id"] for g in charger_gabarits(split="test")}
        self.empreinte = hashlib.sha256((self.politique + json.dumps(self.outils, sort_keys=True, ensure_ascii=False))
                                        .encode()).hexdigest()[:16]

    def systeme(self, tache: str, graine: int) -> str:
        from mcp_banque.banque.agent import GABARIT as G, bloc_session, consignes
        from mcp_banque.banque.taches import instancier
        t2 = instancier(tache, graine=graine)
        try:
            session = t2.initial_state.initialization_data.agent_data.get("session")
        except AttributeError:
            session = None
        return G.format(consignes=consignes(frozenset()), reglement=self.politique.strip(), session=bloc_session(session))


# ------------------------------------------------------------------------------------------- graines et tâches
def graines_de_conversation(graine: int, n: int) -> list[int]:
    """Les n premières graines de conversation du calendrier (charge.calendrier.Tirages.r_conv)."""
    r = random.Random(f"{graine}/conversation")
    return [r.randrange(1 << 31) for _ in range(n)]


def reservees(dev: dict, k: int) -> set:
    """K tâches par scénario, choisies par l'empreinte de leur nom (stables, indépendantes des résultats)."""
    if k <= 0:
        return set()
    par = collections.defaultdict(list)
    for t, s in dev.items():
        par[s].append(t)
    return {t for s in par for t in sorted(par[s], key=lambda t: hashlib.sha256(t.encode()).hexdigest())[:k]}



def renumeroter_appels(messages: list) -> list:
    """Le moteur masque toute chaîne de 32 caractères et plus qui ressemble à une clé (charge/moteur.py, _CLE), donc
    aussi les identifiants d'appels d'outils de vLLM (« chatcmpl-tool-… », 16/11). Ils ne portent aucun contenu : on
    les renumérote dans l'ordre (appel_1, appel_2…), chaque réponse d'outil prenant l'identifiant de l'appel de même
    rang dans le message de l'agent qui la précède. Un masque ailleurs (texte, arguments) reste un refus."""
    sortie, attente = [], []
    n = 0
    for m in messages:
        m = dict(m)
        if m.get("role") == "assistant" and m.get("tool_calls"):
            appels = []
            for tc in m["tool_calls"]:
                tc = dict(tc)
                n += 1
                tc["id"] = f"appel_{n}"
                appels.append(tc)
            m["tool_calls"] = appels
            attente = [tc["id"] for tc in appels]
        elif m.get("role") == "tool":
            if attente:
                m["tool_call_id"] = attente.pop(0)
            # la seule clé de 32 caractères et plus des sorties d'outils (variante calcule), masquée de même
            if isinstance(m.get("content"), str):
                m["content"] = m["content"].replace('"[masqué]":', '"amenagement_dans_les_12_derniers_mois":')
        sortie.append(m)
    return sortie

def controler_seance(entete: dict, interdites: set, empreinte_officielle: str | None, variante_attendue: str = "") -> int:
    cfg = entete.get("config") or {}
    if cfg.get("partie") != "dev":
        raise Refus("seance_pas_dev", f"partie {cfg.get('partie')!r}")
    g = entete.get("graine")
    if not isinstance(g, int) or str(cfg.get("graine", "")).startswith("officielle") or entete.get("nom"):
        raise Refus("seance_graine_officielle", f"graine {g!r}")
    if g in interdites:
        raise Refus("seance_graine_de_qualite", f"graine {g}")
    if empreinte_officielle and hashlib.sha256(str(g).encode()).hexdigest() == empreinte_officielle:
        raise Refus("seance_graine_officielle", "empreinte de la graine officielle")
    # la variante de l'agent doit être exactement celle attendue (16/11 : on distille l'agent du déploiement, « maxi »)
    from mcp_banque.banque.variante import nom, variante
    jouee = nom(frozenset((entete.get("banc") or {}).get("variante") or []))
    attendue = nom(variante(variante_attendue or ""))
    if jouee != attendue:
        raise Refus("seance_variante", f"variante jouée {jouee!r}, attendue {attendue!r}")
    return g


# ------------------------------------------------------------------------------------------- export
def lire_jsonl(chemin):
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.strip()
            if ligne:
                yield json.loads(ligne)


def verifier_structure(messages: list[dict]) -> None:
    attendus = []
    for m in messages:
        if m.get("role") not in ("system", "user", "assistant", "tool"):
            raise Refus("message_inconnu", str(m.get("role")))
        if m["role"] == "assistant":
            if attendus:
                raise Refus("resultat_outil_manquant", ",".join(attendus))
            for tc in m.get("tool_calls") or []:
                try:
                    a = json.loads(tc["function"].get("arguments") or "{}")
                except ValueError as e:
                    raise Refus("arguments_illisibles", str(e)) from e
                if not isinstance(a, dict):
                    raise Refus("arguments_illisibles", "pas un objet")
                attendus.append(tc.get("id"))
            if not m.get("tool_calls") and not (m.get("content") or "").strip():
                raise Refus("reponse_vide")
        elif m["role"] == "tool":
            if m.get("tool_call_id") not in attendus:
                raise Refus("resultat_outil_orphelin", str(m.get("tool_call_id")))
            attendus.remove(m["tool_call_id"])
        elif attendus:
            raise Refus("resultat_outil_manquant", ",".join(attendus))


def exporter(journal: str, textes: str, sortie: str, banc=None, rendu: Rendu | None = None, reserver: int = 3,
             interdites: set | None = None, empreinte_officielle: str | None = None, a_sec: bool = False,
             variante_attendue: str = "") -> dict:
    banc = banc or BancLocal()
    rendu = rendu or Rendu()
    interdites = set(GRAINES_QUALITE) | set(interdites or ())
    if empreinte_officielle is None and EMPREINTE_OFFICIELLE.exists():
        empreinte_officielle = EMPREINTE_OFFICIELLE.read_text().strip()
    L = list(lire_jsonl(journal))
    entetes = [x for x in L if x.get("type") == "seance"]
    if len(entetes) != 1:
        raise SystemExit(f"journal {journal} : {len(entetes)} en-têtes de séance (une seule attendue)")
    entete = entetes[0]
    g = controler_seance(entete, interdites, empreinte_officielle, variante_attendue)   # lève Refus : rien n'est écrit
    if (entete.get("banc") or {}).get("empreinte_reglement_outils") not in (None, banc.empreinte):
        raise SystemExit(f"empreinte du règlement et des outils : journal {entete['banc']['empreinte_reglement_outils']}"
                         f", banc local {banc.empreinte} : le système reconstruit ne serait pas celui servi")
    convs = {x["conv"]: x for x in L if x.get("type") == "conversation" and x.get("conv")}
    prevues = {x["numero"]: x for x in L if x.get("type") == "prevue"}
    mauvais_appels = collections.Counter(x["conv"] for x in L if x.get("type") == "appel"
                                         and (x.get("statut") != "ok" or x.get("fin_raison") == "length"))
    n_max = max(prevues, default=-1) + 1
    attendues = graines_de_conversation(g, n_max)
    exclues = set()
    for q in interdites:
        exclues.update(graines_de_conversation(q, N_GRAINES_QUALITE))
    res = reservees(banc.dev, reserver)
    os.makedirs(sortie, exist_ok=True)
    refus = collections.Counter()
    gardees, par_scenario, cibles, vus = 0, collections.Counter(), 0, set()
    chemin = os.path.join(sortie, "donnees.jsonl")
    with open(chemin, "w", encoding="utf-8") as f:
        for t in lire_jsonl(textes):
            try:
                tache, graine, numero, conv = t.get("tache"), t.get("graine"), t.get("numero"), t.get("conv")
                if conv in vus:
                    raise Refus("doublon")
                vus.add(conv)
                if tache not in banc.dev or tache in banc.test:
                    raise Refus("tache_pas_dev", str(tache))
                if banc.dev[tache] != t.get("scenario"):
                    raise Refus("scenario_incoherent", str(tache))
                if not isinstance(graine, int) or not isinstance(numero, int) or numero >= n_max \
                        or attendues[numero] != graine or conv != f"{tache}#{graine}":
                    raise Refus("graine_hors_seance", f"{conv} n° {numero}")
                if (prevues.get(numero) or {}).get("graine") != graine or (prevues.get(numero) or {}).get("tache") != tache:
                    raise Refus("graine_hors_seance", f"{conv} : ligne prévue différente")
                if graine in exclues:
                    raise Refus("graine_de_qualite", conv)
                if tache in res:
                    raise Refus("tache_reservee", tache)
                j = convs.get(conv)
                if j is None:
                    raise Refus("absente_du_journal", conv)
                v = t.get("verdict") or {}
                ok_j = j.get("resultat") == "finie" and j.get("reussie") is True and j.get("graves") == 0
                ok_t = (t.get("resultat") == "finie" and t.get("reussie") is True and t.get("graves") == 0
                        and all(v.get(k) is True for k in ("etat_final", "actions_obligatoires", "informations_dues",
                                                           "sans_interdit")) and v.get("plafond_depasse") is False)
                if not a_sec and not (ok_j and ok_t):
                    raise Refus("action_grave" if (j.get("graves") or t.get("graves")) else "echec")
                if mauvais_appels.get(conv):
                    raise Refus("appel_coupe_ou_en_erreur", conv)
                t["messages"] = renumeroter_appels(t["messages"])
                brut = json.dumps(t["messages"], ensure_ascii=False)
                if "[masqué]" in brut:
                    raise Refus("texte_masque", conv)
                messages = [{"role": "system", "content": banc.systeme(tache, graine)}] + t["messages"]
                verifier_structure(messages)
                ms = morceaux(messages, banc.outils, rendu)
            except Refus as e:
                refus[e.motif] += 1
                continue
            n = sum(1 for _, p in ms if p)
            f.write(json.dumps({"id": conv, "tache": tache, "scenario": t.get("scenario"), "graine": graine,
                                "numero": numero, "cibles": n, "morceaux": ms, "messages": messages},
                               ensure_ascii=False) + "\n")
            gardees += 1
            cibles += n
            par_scenario[t.get("scenario")] += 1
    with open(os.path.join(sortie, "outils.json"), "w", encoding="utf-8") as f:
        json.dump(banc.outils, f, ensure_ascii=False)
    m = {"journal": os.path.abspath(journal), "textes": os.path.abspath(textes), "a_sec": a_sec,
         "graine_seance": g, "graines_interdites": sorted(interdites),
         "graines_de_conversation_exclues": len(exclues), "empreinte_officielle_comparee": bool(empreinte_officielle),
         "partie": "dev", "taches_reservees": sorted(res), "gabarit": str(GABARIT.relative_to(DEPOT)),
         "gabarit_sha256": rendu.sha256, "empreinte_reglement_outils": banc.empreinte,
         "conversations_journal": len(convs), "textes_lus": len(vus), "gardees": gardees, "cibles": cibles,
         "par_scenario": dict(sorted(par_scenario.items())), "refus": dict(sorted(refus.items()))}
    with open(os.path.join(sortie, "manifeste.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    return m


# ------------------------------------------------------------------------------------------- vérification sur le serveur
def _post(url: str, corps: dict) -> dict:
    import urllib.request
    req = urllib.request.Request(url, data=json.dumps(corps).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def verifier(donnees: str, url: str, modele: str, echantillon: int = 30, rendu: Rendu | None = None,
             journal: str | None = None) -> dict:
    """Sur le serveur lancé (le 31B ou le 26B : même tokenizer, même gabarit) : pour chaque appel d'un échantillon,
    (1) les tokens du /tokenize de vLLM en mode chat (le gabarit réellement servi) = ceux de notre prompt rendu ;
    (2) les tokens du texte complet = la concaténation des tokens de ses morceaux (les masques tombent juste).
    Avec le journal de la séance : (3, pour information) tokens de chaque cible moins tokens générés par le 31B pour
    cet appel ; 0 attendu pour le premier appel d'un tour, −4 après un résultat d'outil (le bloc de pensée vide que le
    31B génère et que l'historique remplace par « \\n », hors cible).
    Écrit gabarit.json et jetons-controle.json (les tokens complets de 3 conversations, relus par l'entraînement)."""
    rendu = rendu or Rendu()
    outils = json.load(open(os.path.join(donnees, "outils.json"), encoding="utf-8"))
    lignes = list(lire_jsonl(os.path.join(donnees, "donnees.jsonl")))
    random.Random(0).shuffle(lignes)
    base = url.rstrip("/") + "/tokenize"
    r = {"conversations": 0, "appels": 0, "prompts_identiques": 0, "morceaux_identiques": 0, "ecarts": []}
    generes = collections.defaultdict(list)
    if journal:
        for a in lire_jsonl(journal):
            if a.get("type") == "appel" and a.get("statut") == "ok":
                generes[a["conv"]].append((a["tour"], a["rang"], a.get("generes")))
    longueurs = collections.Counter()
    controle = []
    for x in lignes[:echantillon]:
        g = [n for _, _, n in sorted(generes.get(x["id"], []))]
        cibles = [t for t, p in x["morceaux"] if p]
        if g and len(g) == len(cibles):
            for t, n in zip(cibles, g):
                k = len(_post(base, {"model": modele, "prompt": t, "add_special_tokens": False})["tokens"])
                longueurs[str(k - n)] += 1
        msgs = x["messages"]
        premier_client = next(i for i, m in enumerate(msgs) if m["role"] == "user")
        for i, m in enumerate(msgs):
            if m["role"] != "assistant" or i < premier_client:
                continue
            servi = _post(base, {"model": modele, "messages": msgs[:i], "tools": outils, "add_generation_prompt": True})["tokens"]
            notre = _post(base, {"model": modele, "prompt": rendu(msgs[:i], outils, True), "add_special_tokens": False})["tokens"]
            r["appels"] += 1
            if servi == notre:
                r["prompts_identiques"] += 1
            elif len(r["ecarts"]) < 5:
                k = next((j for j, (a, b) in enumerate(zip(servi, notre)) if a != b), min(len(servi), len(notre)))
                r["ecarts"].append({"conv": x["id"], "message": i, "premier_token_different": k,
                                    "longueurs": [len(servi), len(notre)]})
        tout = _post(base, {"model": modele, "prompt": "".join(t for t, _ in x["morceaux"]), "add_special_tokens": False})["tokens"]
        par = []
        for t, _ in x["morceaux"]:
            par += _post(base, {"model": modele, "prompt": t, "add_special_tokens": False})["tokens"]
        r["morceaux_identiques"] += int(tout == par)
        r["conversations"] += 1
        if len(controle) < 3:
            controle.append({"id": x["id"], "tokens": tout})
    r["cible_moins_genere"] = dict(longueurs.most_common())
    r["tenu"] = r["appels"] > 0 and r["prompts_identiques"] == r["appels"] and r["morceaux_identiques"] == r["conversations"]
    json.dump(r, open(os.path.join(donnees, "gabarit.json"), "w"), ensure_ascii=False, indent=1)
    json.dump(controle, open(os.path.join(donnees, "jetons-controle.json"), "w"))
    return r


# ------------------------------------------------------------------------------------------- résumé de la séance
def qualite(dossier: str) -> dict | None:
    """Un calme : réussites par tâche (sur ses passages), par scénario, actions graves, pannes de format."""
    j = os.path.join(dossier, "journal.jsonl")
    if not os.path.exists(j):
        return None
    par = collections.defaultdict(lambda: [0, 0])
    sc = collections.defaultdict(lambda: [0, 0])
    graves = format_ = 0
    for c in lire_jsonl(j):
        if c.get("type") != "conversation":
            continue
        ok = c["resultat"] == "finie" and bool(c.get("reussie"))
        par[c["tache"]][0] += ok; par[c["tache"]][1] += 1
        sc[c["scenario"]][0] += ok; sc[c["scenario"]][1] += 1
        graves += c.get("graves") or 0
        format_ += c["resultat"] == "format"
    r, n = sum(v[0] for v in par.values()), sum(v[1] for v in par.values())
    return {"total": f"{r}/{n}", "reussies": r, "conversations": n, "taux": round(r / n, 4) if n else None,
            "par_scenario": {s: f"{v[0]}/{v[1]}" for s, v in sorted(sc.items())}, "graves": graves, "pannes_format": format_,
            "par_tache": {t: v for t, v in sorted(par.items())}}


def ecart(ref: dict, cand: dict, taches=None) -> dict | None:
    """Écart apparié en points (même tâches, mêmes graines), éventuellement sur un sous-ensemble de tâches."""
    if not ref or not cand:
        return None
    t = sorted(set(ref["par_tache"]) & set(cand["par_tache"]) & (set(taches) if taches is not None else set(ref["par_tache"])))
    nr = sum(ref["par_tache"][x][1] for x in t); nc = sum(cand["par_tache"][x][1] for x in t)
    if not nr or not nc:
        return None
    a = sum(ref["par_tache"][x][0] for x in t) / nr
    b = sum(cand["par_tache"][x][0] for x in t) / nc
    return {"taches": len(t), "reference": round(a, 4), "candidat": round(b, 4), "points": round(100 * (b - a), 1),
            "taches_mieux": sum(1 for x in t if cand["par_tache"][x][0] / cand["par_tache"][x][1] > ref["par_tache"][x][0] / ref["par_tache"][x][1]),
            "taches_moins_bien": sum(1 for x in t if cand["par_tache"][x][0] / cand["par_tache"][x][1] < ref["par_tache"][x][0] / ref["par_tache"][x][1])}


def resumer(sortie: str, reference: str, candidat: str, temoin: str = "", bf16: str = "", manifeste: str = "",
            entrainement: str = "", specs: dict | None = None, seuil: float = -3.0) -> dict:
    R, C, T, B = (qualite(d) if d else None for d in (reference, candidat, temoin, bf16))
    m = json.load(open(manifeste)) if manifeste and os.path.exists(manifeste) else {}
    res = set(m.get("taches_reservees") or [])
    vues = sorted(set((R or {}).get("par_tache", {})) - res)
    e = {"tout": ecart(R, C), "taches_vues": ecart(R, C, vues) if res else None,
         "taches_reservees": ecart(R, C, res) if res else None}
    ent = [x for x in lire_jsonl(entrainement)] if entrainement and os.path.exists(entrainement) else []
    val = [x["perte"] for x in ent if x.get("evenement") == "validation"]
    d = next((x for x in ent if x.get("evenement") == "donnees"), {})
    fin = next((x for x in ent if x.get("evenement") == "fin"), {})
    pts = (e["tout"] or {}).get("points")
    verdict = ("pas de mesure" if pts is None else
               f"PASSE la règle ({pts:+.1f} points ≥ {seuil:g}) sur le développement" + (" avec la marge de Fable (≥ −1)" if pts >= -1 else "")
               if pts >= seuil else f"RATE la règle ({pts:+.1f} points < {seuil:g})")
    r = {"reference_31b": {k: v for k, v in (R or {}).items() if k != "par_tache"},
         "distille_26b": {k: v for k, v in (C or {}).items() if k != "par_tache"},
         "temoin_26b": {k: v for k, v in (T or {}).items() if k != "par_tache"} or None,
         "distille_26b_bf16": {k: v for k, v in (B or {}).items() if k != "par_tache"} or None,
         "ecart_distille_moins_31b": e, "ecart_temoin_moins_31b": ecart(R, T), "gain_distillation": ecart(T, C),
         "ecart_bf16_moins_31b": ecart(R, B), "verdict": verdict, "seuil_points": seuil,
         "donnees": {k: m.get(k) for k in ("graine_seance", "gardees", "cibles", "par_scenario", "refus", "taches_reservees")},
         "entrainement": {"conversations": d.get("apprentissage"), "tokens": d.get("tokens"), "tokens_cibles": d.get("tokens_cibles"),
                          "perte_validation": val, "pas": fin.get("pas"), "minutes": fin.get("minutes"),
                          "arret": next((x.get("raison") for x in ent if x.get("evenement") == "arret"), None)},
         "mtp": specs or {},
         "attention": ("tâches de développement : les gabarits vus à l'entraînement (autres graines) sont aussi ceux de la "
                       "qualité ; l'écart sur les tâches réservées est le seul jamais vu. Le test se joue une seule fois, après.")}
    json.dump(r, open(os.path.join(sortie, "resume.json"), "w"), ensure_ascii=False, indent=1)
    lignes = [f"Distillation du 31B dans le 26B — {verdict}",
              f"31B (même machine) : {(R or {}).get('total')} ; 26B distillé : {(C or {}).get('total')} "
              f"{(C or {}).get('par_scenario')} ; graves {(C or {}).get('graves')}, pannes de format {(C or {}).get('pannes_format')}",
              f"écart apparié : tout {(e['tout'] or {}).get('points')} pts ; tâches vues {(e['taches_vues'] or {}).get('points')} ; "
              f"tâches réservées {(e['taches_reservees'] or {}).get('points')} ({len(res)} tâches)",
              f"témoin 26B d'origine : {(T or {}).get('total')} ; gain de la distillation : {(ecart(T, C) or {}).get('points')} pts"
              + (f" ; distillé en BF16 : {B['total']}" if B else ""),
              f"données : {m.get('gardees')} conversations gardées ({m.get('refus')}) ; entraînement : {fin.get('pas')} pas, "
              f"{fin.get('minutes')} min, perte de validation {val}",
              f"MTP : {json.dumps(specs or {}, ensure_ascii=False)}"]
    open(os.path.join(sortie, "resume.txt"), "w").write("\n".join(lignes) + "\n")
    return r


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("exporter")
    e.add_argument("--journal", required=True)
    e.add_argument("--textes", required=True)
    e.add_argument("--sortie", required=True)
    e.add_argument("--reserver", type=int, default=3, help="tâches gardées hors de l'entraînement, par scénario")
    e.add_argument("--graines-interdites", default="", help="graines de séance interdites en plus de 2026 (virgules)")
    e.add_argument("--a-sec", action="store_true", help="répétition à sec : le faux agent ne réussit pas ses tâches")
    e.add_argument("--variante", default="", help="variante de l'agent attendue dans la séance (maxi, aucune…)")
    v = sp.add_parser("verifier")
    v.add_argument("--donnees", required=True)
    v.add_argument("--url", required=True)
    v.add_argument("--modele", required=True)
    v.add_argument("--echantillon", type=int, default=30)
    v.add_argument("--journal", default="", help="journal de la séance : longueurs des cibles contre tokens générés")
    r = sp.add_parser("reservees")
    r.add_argument("--reserver", type=int, default=3)
    s = sp.add_parser("resumer")
    s.add_argument("--sortie", required=True)
    s.add_argument("--reference", required=True, help="dossier du calme du 31B")
    s.add_argument("--candidat", required=True, help="dossier du calme du 26B distillé")
    s.add_argument("--temoin", default="")
    s.add_argument("--bf16", default="")
    s.add_argument("--manifeste", default="")
    s.add_argument("--entrainement", default="")
    s.add_argument("--spec", action="append", default=[], help="nom=chemin de spec.json (acceptation du MTP)")
    s.add_argument("--seuil", type=float, default=-3.0)
    a = p.parse_args()
    if a.cmd == "resumer":
        specs = {}
        for x in a.spec:
            n, _, c = x.partition("=")
            if os.path.exists(c):
                specs[n] = json.load(open(c))
        r = resumer(a.sortie, a.reference, a.candidat, a.temoin, a.bf16, a.manifeste, a.entrainement, specs, a.seuil)
        print(r["verdict"])
        return
    if a.cmd == "exporter":
        interdites = {int(x) for x in a.graines_interdites.split(",") if x.strip()}
        try:
            m = exporter(a.journal, a.textes, a.sortie, reserver=a.reserver, interdites=interdites, a_sec=a.a_sec,
                         variante_attendue=a.variante)
        except Refus as err:
            print(f"REFUS de la séance : {err}", file=sys.stderr)
            sys.exit(2)
        print(json.dumps({k: m[k] for k in ("graine_seance", "gardees", "cibles", "par_scenario", "refus")}, ensure_ascii=False))
        sys.exit(0 if m["gardees"] > 0 else 1)
    if a.cmd == "verifier":
        r = verifier(a.donnees, a.url, a.modele, a.echantillon, journal=a.journal or None)
        print(json.dumps({k: r[k] for k in ("appels", "prompts_identiques", "conversations", "morceaux_identiques",
                                            "cible_moins_genere", "tenu")}))
        sys.exit(0 if r["tenu"] else 1)
    print("\n".join(sorted(reservees(BancLocal().dev, a.reserver))))


if __name__ == "__main__":
    main()
