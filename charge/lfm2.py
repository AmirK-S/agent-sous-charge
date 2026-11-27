"""La préparation des messages pour LFM2-8B-A1B, la même à l'entraînement (outils/corpus_lfm2.py) et au service
(charge.agent.ContexteAgent.preparer) : sans elle, l'élève serait servi sur un autre historique que celui de son corpus.

1. Le bloc <session> en second message système (charge.convertir_rejeu.separer_session, comme la porte 0) : le gabarit
   de LFM2 écrit la liste des outils à la fin du premier message système ; le règlement et les outils restent ainsi le
   préfixe commun à toutes les conversations.
2. Le contenu des messages de l'assistant sans espaces de tête ni de fin. Reste de Gemma : après un résultat d'outil,
   le 31B génère un bloc de pensée vide que l'historique remplace par « \\n » (banc/distillation-26b.md § 2). Gardé, ce
   « \\n » fusionnerait avec celui de « <|im_start|>assistant\\n » en un jeton à cheval sur la cible ; l'analyseur de vLLM
   retire de même les espaces autour des appels.
Rien d'autre n'est touché ; les messages d'entrée ne sont pas modifiés (copie).
"""
from __future__ import annotations

import copy


def normaliser_assistant(messages: list[dict]) -> tuple[list[dict], int]:
    out, n = [], 0
    for m in messages:
        if m.get("role") == "assistant" and isinstance(m.get("content"), str) and m["content"] != m["content"].strip():
            m = dict(m, content=m["content"].strip())
            n += 1
        out.append(m)
    return out, n


def preparer(messages: list[dict]) -> list[dict]:
    from charge.convertir_rejeu import separer_session
    return normaliser_assistant(separer_session(copy.deepcopy(messages)))[0]


def preparer_pour(modele: str | None):
    """La préparation que le client doit appliquer au modèle servi : celle du corpus pour LFM2 (nom servi
    « lfm2-8b-a1b » par pod/atelier/servir.sh, ou un dépôt LiquidAI/LFM2…, y compris un élève entraîné dont le nom
    commence par lfm2), aucune pour les autres. charge.moteur et charge.moteur_multi la branchent sur ContexteAgent."""
    return preparer if "lfm2" in str(modele or "").lower() else None
