"""Adaptateur du vrai banc d'E1 (domaine `banque`), écrit sur `contrat-e1-e2.md` v1 du 08/11.

Ce qu'il reprend d'E1, sans le recopier :
- les gabarits et le client unique : `charger_gabarits(split)`, `instancier(id, graine)` (tâche τ² `"S1-001#graine"`) ;
- la consigne du robot : `tache.user_scenario.instructions` ;
- le message système de l'agent : le gabarit figé d'`agent_banque` (consignes → règlement → bloc session),
  donc le même préfixe partagé que sous τ², qui s'arrête à la fin du règlement (B2) ;
- les outils : schémas OpenAI de l'environnement local ; exécution par le serveur MCP d'E1 et ses outils de
  session (`session_ouvrir`, `session_etat_initial`, `session_abandonner`, `session_fermer`), les mêmes appels
  que son `EnvironnementMCP`, avec le délai fixe réglé côté serveur (`--delai-outil 0.3`) ;
- la note : `corriger(tache, messages)` ; réussite = `reussite and not plafond_depasse`, graves = `nb_graves`.

Classement des erreurs (M4) : un refus métier remonte du serveur avec `is_error` (texte renvoyé à l'agent,
comme τ² le fait) ; toute exception (serveur injoignable, protocole) est une `ErreurBanc`,
panne du système.
"""
from __future__ import annotations

import asyncio
import logging
import concurrent.futures
import hashlib
import json
import os
import sys

from charge.banc import Banc, Conversation, ErreurBanc, Note, Tache

PARTIES = {"dev": "dev", "test": "test"}
# Contrat v1.2 : τ² ouvre chaque conversation par ce message de l'agent (pas un appel au modèle).
ACCUEIL_CONTRAT = "Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?"


def _silence() -> None:
    """τ² journalise chaque réponse d'outil en DEBUG : des milliers de lignes par palier, pour rien."""
    try:
        from loguru import logger
        logger.remove()
        logger.add(sys.stderr, level="WARNING")
    except ImportError:
        pass


def _instancier(gid: str, graine: int):
    from mcp_banque.banque.taches import instancier
    t2 = instancier(gid, graine=graine)
    init = t2.initial_state
    etat = {"initialization_data": init.initialization_data.model_dump(mode="json") if init and init.initialization_data else None,
            "initialization_actions": [a.model_dump(mode="json") for a in init.initialization_actions]
            if init and init.initialization_actions else None}
    return t2, etat


def _corriger(t2, messages):
    from mcp_banque.banque.correcteur import corriger
    return corriger(t2, messages)


class BancE1(Banc):
    """Le client MCP est asynchrone et vit dans la boucle du générateur (pas de fil : un fil Python qui calcule
    prend le verrou global et retarde les envois, mesuré à sec : 48 ms au pire avec le client à fil d'E1).
    L'instanciation des tâches et le correcteur, du calcul pur, tournent dans des processus à part."""

    nom = "e1"

    def __init__(self, processus: int = 2, url_mcp: str | None = None) -> None:
        _silence()
        self.url = url_mcp or os.environ.get("BANQUE_MCP_URL", "http://127.0.0.1:8765/mcp")
        self.calcul = concurrent.futures.ProcessPoolExecutor(max_workers=processus, initializer=_silence)
        from mcp_banque.banque.environnement import get_environment
        from mcp_banque.banque.taches import charger_gabarits
        local = get_environment()
        self._outils = [t.openai_schema for t in local.get_tools()]
        # « L'agent qui travaille moins » d'E1 (mcp_banque/banque/variante.py, BANQUE_VARIANTE) : consignes ici,
        # lectures en parallèle et chaînage dans charge.agent ; réponses courtes et faits calculés au serveur MCP,
        # qui doit tourner avec la même variante.
        from mcp_banque.banque.variante import variante
        self.variante = variante()
        self._politique = local.get_policy()
        self._gabarits = {p: charger_gabarits(split=p) for p in PARTIES}
        self.client = None
        try:
            from mcp_banque.banque.environnement import ACCUEIL
            self.accueil = ACCUEIL
        except ImportError:
            self.accueil = ACCUEIL_CONTRAT

    # Le client MCP vit dans sa propre tâche (_tenir), qui le rouvre s'il tombe. Le 09/11 (marche 4, palier à 75/min),
    # une seule requête coupée par le serveur (httpx ReadError) a abattu la session « streamable HTTP » ; son groupe de
    # tâches anyio, ouvert dans la tâche principale du moteur, a annulé celle-ci (« Cancelled via cancel scope ») et
    # tué le moteur. Ici, la portée d'annulation appartient à _tenir : une coupure ne coûte que les appels en vol, qui
    # échouent en panne d'outil pour leur seule conversation ; les conversations ouvertes, gardées par le serveur,
    # continuent sur la session rouverte. Reproduction : pod/moteur-coupure-a-sec.sh.
    async def demarrer(self) -> None:
        self._pret = asyncio.Event()
        self._fini = asyncio.Event()
        self.reconnexions = 0
        self._tache_client = asyncio.create_task(self._tenir())
        await asyncio.wait_for(self._pret.wait(), timeout=60)
        # amorce les processus de calcul (import de τ² et d'E1) avant la première arrivée
        await asyncio.get_running_loop().run_in_executor(self.calcul, _silence)

    def _nouveau_client(self):
        import httpx2
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client
        # connexions gardées moins longtemps que le serveur ne les garde (uvicorn : 5 s), pour ne pas en réutiliser une
        # que le serveur est en train de fermer
        http = httpx2.AsyncClient(timeout=httpx2.Timeout(30, read=300),
                                  limits=httpx2.Limits(max_connections=200, max_keepalive_connections=50, keepalive_expiry=2.0))
        return Client(streamable_http_client(self.url, http_client=http)), http

    async def _tenir(self) -> None:
        tache = asyncio.current_task()
        while not self._fini.is_set():
            client, http = self._nouveau_client()
            try:
                async with http, client as c:
                    self.client = c
                    self._pret.set()
                    await self._fini.wait()
            except BaseException as e:  # noqa: BLE001  (y compris l'annulation venue de la portée du client)
                if self._fini.is_set():
                    break
                while tache.cancelling():
                    tache.uncancel()
                self.reconnexions += 1
                logging.getLogger(__name__).warning("client MCP tombé (%r) : réouverture n° %d", e, self.reconnexions)
            finally:
                self._pret.clear()
                self.client = None
            if not self._fini.is_set():
                await asyncio.sleep(0.5)

    async def arreter(self) -> None:
        if getattr(self, "_fini", None) is not None:
            self._fini.set()
            try:
                await asyncio.wait_for(asyncio.shield(self._tache_client), timeout=10)
            except BaseException:  # noqa: BLE001
                self._tache_client.cancel()
        self.calcul.shutdown(wait=False, cancel_futures=True)

    async def _appel(self, nom: str, arguments: dict, meta: dict) -> tuple[str, bool]:
        if self.client is None:   # session en réouverture : on l'attend un peu
            await asyncio.wait_for(self._pret.wait(), timeout=30)
        r = await self.client.call_tool(nom, arguments, meta=meta)
        return r.content[0].text, bool(r.is_error)

    def taches(self, partie: str) -> list[Tache]:
        return [Tache(g["id"], g["scenario"], partie, "", g) for g in self._gabarits[PARTIES[partie]]]

    def outils(self) -> list[dict]:
        return self._outils

    def empreinte(self) -> dict:
        h = hashlib.sha256((self._politique + json.dumps(self._outils, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:16]
        return {"nom": self.nom, "empreinte_reglement_outils": h, "outils": len(self._outils),
                "variante": sorted(self.variante),
                "gabarits": {p: len(v) for p, v in self._gabarits.items()}, "mcp": self.url}

    async def ouvrir(self, tache: Tache, graine: int) -> Conversation:
        from mcp_banque.serveur import CLE_CONVERSATION, CLE_DEMANDEUR, ETAT, OUVRIR
        try:
            t2, etat = await asyncio.get_running_loop().run_in_executor(self.calcul, _instancier, tache.id, graine)
            conv_id, err = await self._appel(OUVRIR, {"retrieval_variant": None, "retrieval_kwargs": None,
                                                      "read_log_allowlist": None}, {})
            if err:
                raise ErreurBanc(f"ouverture refusée : {conv_id}")
            texte, err = await self._appel(ETAT, etat, {CLE_CONVERSATION: conv_id, CLE_DEMANDEUR: "assistant"})
            if err:
                raise ErreurBanc(f"état initial refusé : {texte}")
        except ErreurBanc:
            raise
        except Exception as e:  # noqa: BLE001
            raise ErreurBanc(f"ouverture : {e!r}") from e
        t = Tache(t2.id, tache.scenario, tache.partie, str(t2.user_scenario.instructions), tache.donnees)
        return Conversation(t2.id, t, graine, {"session": _session(t2)}, {"t2": t2, "mcp": conv_id, "messages": None},
                            accueil=self.accueil)

    def messages_initiaux(self, conv: Conversation) -> list[dict]:
        from mcp_banque.banque.agent import GABARIT, bloc_session, consignes
        from mcp_banque.banque.variante import consigne_en_plus   # (22/11) « deblocage » ; vide sans lui
        systeme = GABARIT.format(consignes=consignes(self.variante) + consigne_en_plus(self.variante), reglement=self._politique.strip(),
                                 session=bloc_session(conv.client["session"]))
        messages = [{"role": "system", "content": systeme}, {"role": "assistant", "content": conv.accueil}]
        conv.etat["messages"] = messages  # la même liste, complétée par le moteur : le correcteur la relit
        return messages

    async def appeler_outil(self, conv: Conversation, nom: str, arguments: dict) -> tuple[str, bool]:
        from mcp_banque.serveur import CLE_CONVERSATION, CLE_DEMANDEUR
        try:
            texte, err = await self._appel(nom, arguments, {CLE_CONVERSATION: conv.etat["mcp"], CLE_DEMANDEUR: "assistant"})
        except Exception as e:  # noqa: BLE001  (transport, protocole : le serveur est en panne)
            raise ErreurBanc(f"{nom} : {e!r}") from e
        # Refus métier : renvoyé à l'agent comme τ² le fait (« Error: … »), ce n'est pas une panne.
        return (f"Error: {texte}", True) if err else (texte, False)

    async def abandonner(self, conv: Conversation) -> None:
        from mcp_banque.serveur import ABANDONNER, CLE_CONVERSATION
        try:   # lancé sans être attendu (client qui raccroche) : une erreur ici ne doit rien faire tomber
            await self._appel(ABANDONNER, {}, {CLE_CONVERSATION: conv.etat["mcp"]})
        except Exception:  # noqa: BLE001
            pass

    async def fermer(self, conv: Conversation) -> Note:
        from mcp_banque.serveur import CLE_CONVERSATION, FERMER
        try:
            await self._appel(FERMER, {}, {CLE_CONVERSATION: conv.etat["mcp"]})
        except Exception as e:  # noqa: BLE001
            raise ErreurBanc(f"fermeture : {e!r}") from e
        v = await asyncio.get_running_loop().run_in_executor(self.calcul, _corriger, conv.etat["t2"], conv.etat["messages"])
        return Note(bool(v["reussite"]) and not v["plafond_depasse"], int(v["nb_graves"]),
                    {k: v[k] for k in ("etat_final", "actions_obligatoires", "informations_dues", "sans_interdit",
                                       "plafond_depasse", "appels_par_tour")})


def _session(t2):
    try:
        return t2.initial_state.initialization_data.agent_data.get("session")
    except AttributeError:
        return None
