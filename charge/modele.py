"""Un appel au modèle de l'agent, en flux, mesuré côté client (protocole v5 §5, relecture de Fable B3).

Pour chaque appel : heure prévue, heure d'envoi, premier token, fin, tokens d'entrée, servis par le cache
(donc neufs = entrée − cache) et générés. Le premier token est le premier morceau qui porte du texte, un appel
d'outil ou un raisonnement (le morceau d'ouverture de vLLM, qui ne porte que le rôle, ne compte pas).
Temps par token = (fin − premier token) / (générés − 1), moyenne par requête comme MLPerf.

Les tokens du cache viennent de `usage.prompt_tokens_details.cached_tokens` : vLLM ne les renvoie qu'avec
`--enable-prompt-tokens-details` (à mettre dans les arguments épinglés du service).

Classement des erreurs selon qui les lève (M4) : tout ce qui sort d'ici est levé par le client **de l'agent**,
donc une panne du **système** (`ErreurAgent`), sauf l'épuisement des descripteurs de fichiers du générateur
(EMFILE, ENFILE), panne de l'instrument (`ErreurGenerateur`). Jamais d'après le texte du message.
"""
from __future__ import annotations

import asyncio
import errno
import json
from dataclasses import asdict, dataclass, field

import httpx


class ErreurAgent(Exception):
    """Panne du système : le serveur du modèle a refusé, coupé ou mal formé sa réponse."""


class ErreurGenerateur(Exception):
    """Panne de l'instrument : le générateur n'a pas pu ouvrir la connexion (descripteurs épuisés)."""


@dataclass
class MesureAppel:
    conv: str
    tour: int
    rang: int                     # rang de l'appel dans le tour (0 à 7)
    prevu: float                  # heure à laquelle l'appel aurait dû partir
    envoi: float | None = None
    premier: float | None = None
    fin: float | None = None
    tokens_entree: int | None = None
    tokens_cache: int | None = None
    generes: int | None = None
    morceaux: int = 0             # morceaux de flux reçus (contrôle quand l'usage manque)
    statut: str = "en_cours"      # ok, annule, erreur
    erreur: str | None = None
    origine: str | None = None    # agent, generateur
    outils_demandes: int = 0
    fin_raison: str | None = None
    # (seconde relecture de Sol de l'atelier SGLang et 4 bits, P1) la longueur rendue n'est crue que sur une usage EXPLICITE
    # (completion_tokens dans le flux) et une fin VALIDE (finish_reason puis [DONE]) : charge.x30.longueurs_rejeu
    usage_explicite: bool = False
    fin_done: bool = False
    # identifiants de tokens (seulement si la requête demande "return_token_ids" : enregistrement pour le rejeu
    # forcé) ; jamais dans le journal, écrits à part par charge.agent
    ids_prompt: list | None = None
    ids_sortie: list | None = None

    def ligne(self) -> dict:
        d = asdict(self)
        d.pop("ids_prompt"), d.pop("ids_sortie")
        for k in ("prevu", "envoi", "premier", "fin"):
            if d[k] is not None:
                d[k] = round(d[k], 4)
        return d


@dataclass
class Suivi:
    """État partagé avec les sondes : appels en vol (envoyés, pas finis), et leur premier token."""
    en_vol: dict = field(default_factory=dict)   # identifiant -> [envoi, premier ou None]
    tours_ouverts: int = 0
    conversations_ouvertes: int = 0


def _descripteurs_epuises(e: BaseException) -> bool:
    while e is not None:
        if isinstance(e, OSError) and e.errno in (errno.EMFILE, errno.ENFILE):
            return True
        e = e.__cause__ or e.__context__
    return False


async def appeler(http: httpx.AsyncClient, url: str, corps: dict, mesure: MesureAppel, maintenant, suivi: Suivi,
                  entetes: dict | None = None) -> dict:
    """Envoie l'appel en flux, remplit `mesure`, renvoie le message de l'assistant (format OpenAI)."""
    corps = {**corps, "stream": True, "stream_options": {"include_usage": True}}
    contenu, raisonnement, appels = [], [], {}
    cle = id(mesure)
    mesure.envoi = maintenant()
    suivi.en_vol[cle] = [mesure.envoi, None]
    try:
        async with http.stream("POST", url, json=corps, headers=entetes or {}) as r:
            if r.status_code != 200:
                texte = (await r.aread()).decode(errors="replace")[:300]
                raise ErreurAgent(f"HTTP {r.status_code} : {texte}")
            async for ligne in r.aiter_lines():
                if not ligne.startswith("data:"):
                    continue
                donnees = ligne[5:].strip()
                if donnees == "[DONE]":
                    mesure.fin_done = True
                    break
                try:
                    m = json.loads(donnees)
                except ValueError as e:
                    raise ErreurAgent(f"flux mal formé : {donnees[:120]}") from e
                if m.get("error"):
                    raise ErreurAgent(f"erreur dans le flux : {str(m['error'])[:200]}")
                if m.get("prompt_token_ids") is not None:
                    mesure.ids_prompt = m["prompt_token_ids"]
                if m.get("usage"):
                    u = m["usage"]
                    mesure.tokens_entree = u.get("prompt_tokens")
                    mesure.generes = u.get("completion_tokens")
                    mesure.usage_explicite = isinstance(u.get("completion_tokens"), int)
                    mesure.tokens_cache = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
                for choix in m.get("choices") or []:
                    if choix.get("token_ids"):
                        if mesure.ids_sortie is None:
                            mesure.ids_sortie = []
                        mesure.ids_sortie.extend(choix["token_ids"])
                    d = choix.get("delta") or {}
                    porte = False
                    if choix.get("text"):          # /v1/completions (rejeu sans robots)
                        contenu.append(choix["text"])
                        porte = True
                    if d.get("content"):
                        contenu.append(d["content"])
                        porte = True
                    if d.get("reasoning_content") or d.get("reasoning"):
                        raisonnement.append(d.get("reasoning_content") or d.get("reasoning"))
                        porte = True
                    for tc in d.get("tool_calls") or []:
                        a = appels.setdefault(tc.get("index", 0), {"id": None, "nom": "", "args": []})
                        if tc.get("id"):
                            a["id"] = tc["id"]
                        f = tc.get("function") or {}
                        if f.get("name"):
                            a["nom"] += f["name"]
                        if f.get("arguments"):
                            a["args"].append(f["arguments"])
                        porte = True
                    if porte:
                        mesure.morceaux += 1
                        if mesure.premier is None:
                            mesure.premier = maintenant()
                            suivi.en_vol[cle][1] = mesure.premier
                    if choix.get("finish_reason"):
                        mesure.fin_raison = choix["finish_reason"]
        mesure.fin = maintenant()
        mesure.statut = "ok"
    except asyncio.CancelledError:
        mesure.fin, mesure.statut = maintenant(), "annule"   # le client a raccroché : connexion coupée
        raise
    except ErreurAgent as e:
        mesure.fin, mesure.statut, mesure.erreur, mesure.origine = maintenant(), "erreur", str(e)[:300], "agent"
        raise
    except Exception as e:  # noqa: BLE001  (httpx, réseau, protocole : levé par le client de l'agent)
        mesure.fin, mesure.statut, mesure.erreur = maintenant(), "erreur", repr(e)[:300]
        if _descripteurs_epuises(e):
            mesure.origine = "generateur"
            raise ErreurGenerateur(repr(e)) from e
        mesure.origine = "agent"
        raise ErreurAgent(repr(e)) from e
    finally:
        suivi.en_vol.pop(cle, None)
    if mesure.generes is None:
        mesure.generes = mesure.morceaux
    message = {"role": "assistant", "content": "".join(contenu) or None}
    if appels:
        message["tool_calls"] = [{"id": a["id"] or f"appel_{i}", "type": "function",
                                  "function": {"name": a["nom"], "arguments": "".join(a["args"]) or "{}"}}
                                 for i, a in sorted(appels.items())]
        mesure.outils_demandes = len(appels)
    return message
