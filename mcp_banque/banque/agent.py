"""L'agent du banc : l'agent LLM de τ², avec des consignes en français et le bloc client unique
placé juste après le règlement (fin du message système).

Ordre du message système, figé : consignes (identiques pour tous) → règlement (identique) → bloc session
(propre à la conversation). Le préfixe commun s'arrête donc exactement à la fin du règlement (B2).
Réglages de génération figés avec le règlement : température 0, `max_tokens` = MAX_TOKENS.
"""
from typing import Optional

from tau2.agent.llm_agent import LLMAgent

from mcp_banque.banque import horloge as h
from mcp_banque.banque.variante import variante

MAX_TOKENS = 512
TEMPERATURE = 0.0

CONSIGNES = """Vous êtes l'assistant du service client de la Banque Aubépine, dans le chat de son application.
À chaque étape, vous faites une seule chose : soit vous écrivez un message au client, soit vous appelez un ou plusieurs outils.
Suivez toujours le règlement ci-dessous. Les données de la session sont à la fin."""
# Variante `parallele` (variante.py) : une phrase de plus, à la fin des consignes (le préfixe reste commun).
# Texte de la spécification d'E3 (kernel-plan 2.11 (2), variante A), mot pour mot.
CONSIGNE_PARALLELE = ("Quand plusieurs outils n'ont pas besoin du résultat l'un de l'autre, appelez-les dans le même "
                      "message (par exemple `verifier_identite` et `consulter_client`, dont vous connaissez déjà les arguments).")


# Variante `rigueur` (variante.py, 16/11) : un bloc de méthode générique, tiré du règlement (sections 2 à 9), jamais
# d'une tâche ; écrit contre les pertes du Gemma 4 26B-A4B (banc/analyse-26b) : refus d'outil suivi d'un transfert,
# lecture obligatoire sautée, cas de refus ou de transfert ignoré, écriture avant la réponse du client, montant faux.
# À la fin des consignes, avant le règlement : le préfixe reste commun à toutes les conversations.
CONSIGNE_RIGUEUR = """Méthode, dans tous les cas :
- Une erreur ou un refus d'outil se lit : corrigez l'argument et réessayez. Ce n'est jamais, à lui seul, un motif de transfert.
- Avant toute écriture, faites les lectures que le règlement demande pour ce cas (ex. `consulter_operation` pour un paiement non reconnu, même liste affichée).
- Avant d'agir, vérifiez les cas où le règlement dit de refuser, d'attendre ou de transférer.
- Quand le règlement dit de montrer une liste ou de proposer une option, faites-le, puis attendez la réponse du client avant d'écrire.
- Le montant contesté ou remboursé est celui que le règlement désigne (toute l'opération, ou seulement la différence)."""


def consignes(v: frozenset = None) -> str:
    v = variante() if v is None else v
    return (CONSIGNES + ("\n" + CONSIGNE_PARALLELE if "parallele" in v else "")
            + ("\n" + CONSIGNE_RIGUEUR if "rigueur" in v else ""))

GABARIT = """<consignes>
{consignes}
</consignes>
<reglement>
{reglement}
</reglement>
<session>
{session}
</session>"""


def bloc_session(session: Optional[dict]) -> str:
    """Le bloc client unique : ce que le canal sait de la conversation avant la première question."""
    if not session:
        return "Aucune session."
    jour, heure = session["debut"].split("T")
    return (f"Référence de session : {session['reference']}\n"
            f"Ouverte le {h.date_fr(jour)} à {heure}, canal : {session.get('canal', 'chat')}\n"
            f"Client connecté : {session['nom_affiche']}, numéro client {session['client_id']}")


def session_de_la_tache(task) -> Optional[dict]:
    try:
        return task.initial_state.initialization_data.agent_data.get("session")
    except AttributeError:
        return None


class AgentBanque(LLMAgent):
    def __init__(self, tools, domain_policy: str, llm: str, llm_args: Optional[dict] = None, session: Optional[dict] = None):
        args = dict(llm_args or {})
        args["temperature"] = TEMPERATURE
        args["max_tokens"] = MAX_TOKENS
        super().__init__(tools=tools, domain_policy=domain_policy, llm=llm, llm_args=args)
        self.session = session

    @property
    def system_prompt(self) -> str:
        return GABARIT.format(consignes=consignes(), reglement=self.domain_policy.strip(),
                              session=bloc_session(self.session))


def creer_agent_banque(tools, domain_policy, **kwargs):
    return AgentBanque(tools=tools, domain_policy=domain_policy, llm=kwargs.get("llm"),
                       llm_args=kwargs.get("llm_args"), session=session_de_la_tache(kwargs.get("task")))
