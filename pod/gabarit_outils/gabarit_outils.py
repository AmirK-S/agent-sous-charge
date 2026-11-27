"""Marche E3 n°1 : « le gabarit qui fige les outils dans le préfixe », pour Mistral Small 3.2 servi par vLLM 0.32.0.

Pourquoi un greffon. Avec `--tokenizer-mode mistral`, vLLM refuse tout gabarit de chat personnalisé
(`vllm/tokenizers/mistral.py`, `validate_request_params` : « chat_template is not supported for Mistral
tokenizers ») et le dépôt du modèle n'en publie aucun (seulement `tekken.json`). Le prompt est construit par
mistral_common (`InstructTokenizerV11`, version déclarée par `tekken.json`), qui range `[AVAILABLE_TOOLS]` juste
avant le **dernier** message du client (`_message_position_to_encode_tools_settings = UserMessagePosition.last`) :
les outils changent de place à chaque tour, et tout ce qui suit leur ancienne place est recalculé.

Ce que fait le greffon, et seulement quand `GABARIT_OUTILS_FIGES=1` :
  - le premier message système est coupé au marqueur `\n<session>` (posé par l'agent d'E1, `agent.GABARIT`) ;
  - le prompt devient : [SYSTEM_PROMPT] consignes + règlement [/SYSTEM_PROMPT] [AVAILABLE_TOOLS] schémas
    [/AVAILABLE_TOOLS] [SYSTEM_PROMPT] <session>…</session> [/SYSTEM_PROMPT] puis la conversation, sans plus
    jamais de [AVAILABLE_TOOLS] devant un message du client ;
  - le JSON des outils est produit exactement comme mistral_common le fait (`model_dump`, `ensure_ascii=False`) ;
  - rien d'autre ne change : appels d'outils, résultats et leur analyse (`--tool-call-parser mistral`) gardent le
    format v11. Mistral a lui-même déplacé les outils au premier message du client à partir de la version v13
    (`InstructTokenizerV13`) ; on va un cran plus loin, avant le bloc client.
Sans marqueur, ou sans outils, le prompt est celui d'origine.

Chargé par vLLM comme greffon général (point d'entrée `vllm.general_plugins`, appelé à l'analyse des arguments
dans le processus du serveur d'API, `vllm/engine/arg_utils.py`), ou à la main : `gabarit_outils.activer(force=True)`.
"""
from __future__ import annotations

import contextvars
import json
import os

MARQUEUR = "\n<session>"
_etat: contextvars.ContextVar = contextvars.ContextVar("gabarit_outils_etat", default=None)


def _outils_json(outils) -> str:
    return json.dumps([t.model_dump(exclude={"function": {"strict": True}}) for t in outils], ensure_ascii=False)


def activer(force: bool = False) -> bool:
    """Installe le gabarit si `GABARIT_OUTILS_FIGES=1` (ou `force`). Rend True s'il est actif."""
    if not force and os.environ.get("GABARIT_OUTILS_FIGES") != "1":
        return False
    from mistral_common.protocol.instruct.messages import SystemMessage
    from mistral_common.tokens.tokenizers import instruct as I

    cls = I.InstructTokenizerV11
    if getattr(cls, "_gabarit_outils_figes", False):
        return True
    instruct0, systeme0, client0 = cls.encode_instruct, cls.encode_system_message, cls.encode_user_message

    def encode_instruct(self, request):
        jeton = _etat.set({"outils": request.available_tools, "premier": True, "emis": False})
        try:
            return instruct0(self, request)
        finally:
            _etat.reset(jeton)

    def encode_system_message(self, message):
        e = _etat.get()
        if e is None or not e["premier"]:
            return systeme0(self, message)
        e["premier"] = False
        texte = message.content if isinstance(message.content, str) else None
        if not e["outils"] or texte is None or MARQUEUR not in texte:
            return systeme0(self, message)
        avant, apres = texte.split(MARQUEUR, 1)
        t1, a1 = systeme0(self, SystemMessage(content=avant))
        outils = [self.BEGIN_AVAILABLE_TOOLS, *self.tokenizer.encode(_outils_json(e["outils"]), bos=False, eos=False),
                  self.END_AVAILABLE_TOOLS]
        t2, a2 = systeme0(self, SystemMessage(content=MARQUEUR.lstrip("\n") + apres))
        e["emis"] = True
        return t1 + outils + t2, a1 + a2

    def encode_user_message(self, message, available_tools, is_last, is_first, *a, **k):
        e = _etat.get()
        if e is not None and e["emis"]:
            available_tools = None          # déjà rangés après le règlement : plus jamais devant un message
        return client0(self, message, available_tools, is_last, is_first, *a, **k)

    cls.encode_instruct = encode_instruct
    cls.encode_system_message = encode_system_message
    cls.encode_user_message = encode_user_message
    cls._gabarit_outils_figes = True
    import logging
    logging.getLogger("gabarit_outils").warning(
        "gabarit_outils actif : [AVAILABLE_TOOLS] figé après le règlement (marqueur %r), mistral_common %s",
        MARQUEUR, getattr(__import__("mistral_common"), "__version__", "?"))
    return True
