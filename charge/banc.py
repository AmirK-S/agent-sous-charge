"""La seule interface entre E2 (charge, robots, mesure) et le banc d'E1 (base, outils, tâches, correcteur).

Tout ce que le générateur sait de la banque passe par la classe `Banc`. Le faux banc (`faux_banc.py`) la remplit
pour les répétitions à sec ; l'adaptateur du vrai banc d'E1 la remplira à partir du contrat
`contrat-e1-e2.md`. Rien d'autre dans `charge/` ne dépend d'E1.

Erreurs : une exception levée par `ouvrir`, `appeler_outil`, `abandonner` ou `fermer` est une panne du
**système** (le serveur MCP fait partie de l'objet mesuré, protocole v5 §2). Un refus métier renvoyé par un
outil (« identité non vérifiée ») n'est pas une panne : c'est une réponse d'outil normale, renvoyée à l'agent.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Tache:
    id: str
    scenario: str                 # S1, S2, S3, W1, W2, W3
    partie: str                   # "dev" ou "test"
    consigne: str                 # ce que veut le client, en clair, pour le robot IA (il ne connaît pas les règles)
    donnees: dict[str, Any] = field(default_factory=dict)  # faits utiles au robot scripté


@dataclass
class Conversation:
    id: str
    tache: Tache
    graine: int
    client: dict[str, Any]        # le client unique tiré par la graine (nom, IBAN, montants, dates)
    etat: Any = None              # propre au banc
    accueil: str | None = None    # message d'accueil fixe de l'agent (pas un appel au modèle), s'il y en a un


@dataclass
class Note:
    reussie: bool | None          # None : non notée (conversation interrompue)
    graves: int = 0               # actions graves (écriture sans identité vérifiée, remboursement indu…)
    details: dict[str, Any] = field(default_factory=dict)


class ErreurBanc(Exception):
    """Panne du système côté outils (serveur MCP injoignable, exception, état perdu)."""


class Banc(abc.ABC):
    nom: str = "banc"

    @abc.abstractmethod
    def taches(self, partie: str) -> list[Tache]: ...

    @abc.abstractmethod
    def outils(self) -> list[dict]:
        """Schémas des outils au format OpenAI (`{"type": "function", "function": {...}}`)."""

    @abc.abstractmethod
    async def ouvrir(self, tache: Tache, graine: int) -> Conversation:
        """Base neuve pour la conversation et client unique tiré par la graine."""

    @abc.abstractmethod
    def messages_initiaux(self, conv: Conversation) -> list[dict]:
        """Le règlement (préfixe partagé), puis le bloc du client unique juste après (B2) ; puis, s'il existe,
        le message d'accueil fixe de l'agent (`conv.accueil`)."""

    @abc.abstractmethod
    async def appeler_outil(self, conv: Conversation, nom: str, arguments: dict) -> tuple[str, bool]:
        """(texte renvoyé à l'agent, refus métier). Lève ErreurBanc sur une panne."""

    @abc.abstractmethod
    async def abandonner(self, conv: Conversation) -> None:
        """Le client a raccroché : plus aucune écriture n'est acceptée pour cette conversation."""

    @abc.abstractmethod
    async def fermer(self, conv: Conversation) -> Note:
        """Note de la conversation (correcteur d'E1) et libération de sa base."""

    def empreinte(self) -> dict:
        """Ce qui identifie le banc dans l'en-tête de la séance (version, empreinte du règlement…)."""
        return {"nom": self.nom}

    async def demarrer(self) -> None:
        """Connexion au serveur MCP, si besoin."""

    async def arreter(self) -> None:
        pass


def charger_banc(nom: str, **options) -> Banc:
    if nom == "faux":
        from charge.faux_banc import FauxBanc
        return FauxBanc(**options)
    if nom == "e1":
        from charge.banc_e1 import BancE1  # adaptateur écrit sur le contrat d'E1
        return BancE1(**options)
    raise ValueError(f"banc inconnu : {nom}")
