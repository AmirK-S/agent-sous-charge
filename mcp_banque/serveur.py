"""Serveur MCP de la banque (P1.4, étendu en E1) : un domaine τ² derrière MCP, à l'état près.

Deux domaines, un par processus : `banque` (le banc E1, `mcp_banque/banque/`) ou `banking_knowledge`
(τ³ à l'identique, P1). E1 ajoute le **délai fixe par appel d'outil** (`--delai-outil`, 0,3 s par défaut,
variable BANQUE_DELAI_OUTIL), qui imite le temps de réponse du système central d'une vraie banque.
Il est appliqué par `await anyio.sleep` avant l'exécution, hors du fil de travail : 300 conversations qui
attendent n'occupent aucun des 40 fils d'anyio. Les outils `session_*` n'ont pas de délai.

Serveur à état : il tient une base bancaire par conversation, comme une banque tient ses données.
Chaque appel porte, dans son `_meta`, l'identifiant de sa conversation et qui appelle (agent ou client).
Aucune optimisation des outils : P1.5 doit prouver zéro écart avec l'exécution directe dans τ³.
Seule exception, sans effet sur les réponses (P1.5 le vérifie) : l'index BM25, en lecture seule,
est construit une fois et partagé ; les conversations sont libérées à leur fermeture, ou après
30 minutes sans appel (fuite de mémoire relevée en P1.4 : environ 20 Mo par conversation).

Lancement : python -m mcp_banque.serveur --domaine banque [--port 8765] [--delai-outil 0.3]
           python -m mcp_banque.serveur --domaine banking_knowledge   (P1)
"""
import argparse
import functools
import threading
import time
import uuid
from typing import Any

import anyio
import uvicorn
from mcp import types
from mcp.server.lowlevel import Server
from opentelemetry import context as otel_context
from opentelemetry import trace  # noqa: F401

from mcp_banque.traces import installer

import os

from tau2.data_model.tasks import EnvFunctionCall, InitializationData
from tau2.environment.environment import Environment

CLE_CONVERSATION = "agent-sous-charge/conversation"
CLE_DEMANDEUR = "agent-sous-charge/demandeur"

# Outils de gestion de session, à côté des outils bancaires.
OUVRIR, ETAT, EMPREINTE, FERMER = "session_ouvrir", "session_etat_initial", "session_empreinte", "session_fermer"
# P1.7 : le client abandonne. L'abandon prend le verrou de la conversation : il attend la fin de l'outil
# en cours (jamais d'écriture coupée en deux), et tout appel d'outil arrivé après est refusé sans être exécuté.
ABANDONNER = "session_abandonner"

INACTIVITE_MAX_S = 30 * 60
DOMAINE = "banking_knowledge"
DELAI_OUTIL_S = float(os.environ.get("BANQUE_DELAI_OUTIL", "0.3"))


def _fabrique(**kwargs) -> Environment:
    """L'environnement neuf d'une conversation, selon le domaine du processus."""
    if DOMAINE == "banque":
        from mcp_banque.banque.environnement import get_environment as env_banque
        return env_banque()
    from tau2.domains.banking_knowledge.environment import get_environment
    return get_environment(**kwargs)

conversations: dict[str, Environment] = {}
abandonnees: set[str] = set()
verrous: dict[str, threading.Lock] = {}
dernier_appel: dict[str, float] = {}
_verrou_global = threading.Lock()


def _partager_index_bm25() -> None:
    """Un seul index BM25 par réglage (top_k), au lieu d'un par conversation.

    Sûr : la recherche ne fait que lire l'état du pipeline (vérifié dans tau2/knowledge/pipeline.py).
    Le contenu des 698 documents est le même pour tout le monde ; seul le réglage compte.
    """
    from tau2.domains.banking_knowledge import retrieval as _recherche
    from tau2.domains.banking_knowledge.environment import get_knowledge_base
    original = _recherche.create_bm25_retrieval_pipeline

    @functools.lru_cache(maxsize=None)
    def construire(top_k: int):
        return original(get_knowledge_base(), top_k=top_k)

    def partage(knowledge_base, top_k: int = 10, postprocessors=None):
        if postprocessors:
            return original(knowledge_base, top_k=top_k, postprocessors=postprocessors)
        return construire(top_k)

    _recherche.create_bm25_retrieval_pipeline = partage


def _menage() -> None:
    """Libère les conversations sans appel depuis INACTIVITE_MAX_S (filet de sécurité)."""
    limite = time.monotonic() - INACTIVITE_MAX_S
    with _verrou_global:
        for cid in [c for c, t in dernier_appel.items() if t < limite]:
            conversations.pop(cid, None)
            verrous.pop(cid, None)
            dernier_appel.pop(cid, None)


def _texte(contenu: str, erreur: bool = False) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(type="text", text=contenu)], is_error=erreur)


def _catalogue() -> list[types.Tool]:
    """Les schémas tels que τ³ les génère (agent puis client), plus les outils de session."""
    modele = _fabrique() if DOMAINE == "banque" else _fabrique(retrieval_variant="bm25")
    outils = []
    try:
        outils_client = modele.get_user_tools() or []
    except ValueError:  # domaine banque : pas d'outils côté client
        outils_client = []
    for outil in modele.get_tools() + outils_client:
        f = outil.openai_schema["function"]
        outils.append(types.Tool(name=f["name"], description=f.get("description", ""), input_schema=f["parameters"]))
    for nom, desc in [
        (OUVRIR, "Ouvre une conversation : crée sa base bancaire. Renvoie l'identifiant de conversation."),
        (ETAT, "Applique l'état initial d'une tâche (données et actions d'initialisation)."),
        (EMPREINTE, "Renvoie les empreintes (hash) des bases agent et client de la conversation."),
        (FERMER, "Ferme la conversation et libère sa base."),
        (ABANDONNER, "Le client abandonne : plus aucun outil exécuté pour cette conversation."),
    ]:
        outils.append(types.Tool(name=nom, description=desc, input_schema={"type": "object"}))
    return outils


def _executer(nom: str, args: dict[str, Any], meta: dict[str, Any]) -> types.CallToolResult:
    """Exécution synchrone, dans un fil à part : les outils τ³ sont du Python bloquant."""
    if nom == "session_compte":
        return _texte(str(len(conversations)))
    if nom == OUVRIR:
        cid = uuid.uuid4().hex
        conversations[cid] = _fabrique() if DOMAINE == "banque" else _fabrique(
            retrieval_variant=args.get("retrieval_variant"),
            retrieval_kwargs=args.get("retrieval_kwargs"),
            read_log_allowlist=set(args["read_log_allowlist"]) if args.get("read_log_allowlist") is not None else None,
        )
        verrous[cid] = threading.Lock()
        dernier_appel[cid] = time.monotonic()
        _menage()
        return _texte(cid)

    cid = meta.get(CLE_CONVERSATION)
    with _verrou_global:
        env, verrou = conversations.get(cid), verrous.get(cid)
    if env is None:
        return _texte(f"conversation inconnue : {cid}", erreur=True)
    dernier_appel[cid] = time.monotonic()
    with verrou:
        if nom == ETAT:
            donnees = args.get("initialization_data")
            actions = args.get("initialization_actions")
            env.set_state(
                initialization_data=InitializationData.model_validate(donnees) if donnees else None,
                initialization_actions=[EnvFunctionCall.model_validate(a) for a in actions] if actions else None,
                message_history=[],
            )
            return _texte("ok")
        if nom == ABANDONNER:
            abandonnees.add(cid)
            return _texte("ok")
        if nom == EMPREINTE:
            return _texte(f"{env.get_db_hash()}|{env.get_user_db_hash()}")
        if nom == FERMER:
            with _verrou_global:
                conversations.pop(cid, None)
                verrous.pop(cid, None)
                dernier_appel.pop(cid, None)
                abandonnees.discard(cid)
            return _texte("ok")
        if cid in abandonnees:
            return _texte("conversation abandonnée : appel refusé, rien n'a été exécuté", erreur=True)
        # Outil bancaire : même chemin que Environment.get_response, moins l'enveloppe d'erreur,
        # que le client remet à l'identique en relançant l'exception avec le même texte.
        try:
            resultat = env.make_tool_call(nom, requestor=meta.get(CLE_DEMANDEUR, "assistant"), **args)
            env.sync_tools()
        except Exception as e:  # noqa: BLE001 — le texte de l'exception fait partie de la réponse attendue
            return _texte(str(e), erreur=True)
        return _texte(Environment.to_json_str(resultat))


def creer_serveur() -> Server:
    if DOMAINE == "banking_knowledge":
        _partager_index_bm25()
    catalogue = _catalogue()

    async def lister(ctx, params) -> types.ListToolsResult:
        return types.ListToolsResult(tools=catalogue)

    # Nombre de conversations ouvertes, pour mesurer la mémoire (P1.5).
    catalogue.append(types.Tool(name="session_compte", description="Nombre de conversations ouvertes.",
                                input_schema={"type": "object"}))

    traceur = installer("serveur-mcp-banque")

    def executer_trace(contexte, nom, args, meta):
        jeton = otel_context.attach(contexte)
        try:
            with traceur.start_as_current_span(f"banque {nom}", attributes={
                    "outil": nom, "conversation": str(meta.get(CLE_CONVERSATION))}) as span:
                r = _executer(nom, args, meta)
                span.set_attribute("erreur", bool(r.is_error))
                return r
        finally:
            otel_context.detach(jeton)

    async def appeler(ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
        meta = dict(params.meta or {})
        # Le SDK MCP a déjà ouvert un span « tools/call » rattaché à la trace de τ³ : on s'y accroche.
        contexte = otel_context.get_current()
        if DELAI_OUTIL_S > 0 and not params.name.startswith("session_"):
            await anyio.sleep(DELAI_OUTIL_S)
        return await anyio.to_thread.run_sync(executer_trace, contexte, params.name, dict(params.arguments or {}), meta)

    return Server(f"banque-{DOMAINE}", version="0.2.0", on_list_tools=lister, on_call_tool=appeler)


def main() -> None:
    global DOMAINE, DELAI_OUTIL_S
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--domaine", choices=["banque", "banking_knowledge"], default="banking_knowledge")
    p.add_argument("--reglement", default=None, choices=["naturel", "x2", "x4", "36k"],
                   help="règlement du domaine banque (défaut : naturel, ou la variable BANQUE_REGLEMENT)")
    p.add_argument("--variante", default=None,
                   help="« l'agent qui travaille moins » (banque/variante.py) : parallele, court, calcule, rigueur, allege (les trois premiers), maxi (les quatre) ; défaut : aucune")
    p.add_argument("--delai-outil", type=float, default=None,
                   help="délai fixe par appel d'outil bancaire, en secondes (défaut : 0,3 pour banque, 0 pour banking_knowledge)")
    a = p.parse_args()
    DOMAINE = a.domaine
    if a.reglement:
        os.environ["BANQUE_REGLEMENT"] = a.reglement
    if a.variante is not None:
        from mcp_banque.banque.variante import fixer
        fixer(a.variante)
    if a.delai_outil is not None:
        DELAI_OUTIL_S = a.delai_outil
    elif DOMAINE == "banking_knowledge" and "BANQUE_DELAI_OUTIL" not in os.environ:
        DELAI_OUTIL_S = 0.0  # P1 : pas de délai, comme avant E1
    app = creer_serveur().streamable_http_app(json_response=True, max_sessions=None)
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
