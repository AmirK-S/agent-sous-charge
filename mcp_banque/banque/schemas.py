"""Écrit ce que voit le modèle, pour le compter sans GPU : schémas des outils (français, et traduction anglaise),
consignes, règlement et un exemple de bloc session. Sortie : `banc/mesures-tokens/entree.json`.

Usage (venv τ²) : python -m mcp_banque.banque.schemas
Puis (venv tokenizers) : ~/.cache/agent-sous-charge/venv-tokenizers/bin/python mcp_banque/banque/compter_tokens.py
"""
import copy
import json
from pathlib import Path

from mcp_banque.banque.agent import CONSIGNE_RIGUEUR, CONSIGNES, GABARIT, MAX_TOKENS, bloc_session
from mcp_banque.banque.environnement import REGLEMENT, get_environment
from mcp_banque.banque.outils import PRECISIONS_RIGUEUR
from mcp_banque.banque.taches import charger_gabarits, instance

RACINE = Path(__file__).resolve().parents[2]
SORTIE = RACINE / "banc" / "mesures-tokens"

CONSIGNES_EN = """You are the customer service assistant of Aubépine Bank, in its app chat.
At each step, you do one thing only: either you write a message to the customer, or you call one or more tools.
Always follow the policy below. The session data is at the end."""

EN = {
    "verifier_identite": ("Checks the customer's identity with their date of birth and the postcode of their registered address.",
                          {"client_id": "Customer number (8 digits), given by the session.",
                           "date_naissance": "Date of birth given by the customer (DD/MM/YYYY).",
                           "code_postal": "Postcode given by the customer."}),
    "consulter_client": ("Customer record: registered address, seniority, accounts, cards and loans.", {"client_id": "Customer number."}),
    "consulter_carte": ("Card details: status, range, limits, temporary increase in progress, open alerts.", {"carte_id": "Card identifier (CB-...)."}),
    "lister_operations": ("Transactions of an account, most recent first (last 45 days by default).",
                          {"compte_id": "Account identifier (CPT-...).", "depuis": "Start date (DD/MM/YYYY), to go further back."}),
    "consulter_operation": ("Transaction details, including the actual merchant behind the statement label.",
                            {"operation_id": "Transaction identifier (OP-...)."}),
    "lister_virements": ("Transfers sent from an account, with their status and latest arrival date.", {"compte_id": "Account identifier (CPT-...)."}),
    "consulter_credit": ("Loan details: instalment, schedule, arrears, status, arrangements already granted.", {"credit_id": "Loan identifier (PR-...)."}),
    "bloquer_carte": ("Blocks a card. A permanent block (opposition) is irreversible.",
                      {"carte_id": "Card identifier.", "mode": "Temporary (reversible) or permanent (opposition).", "motif": "Reason for the block."}),
    "debloquer_carte": ("Unblocks a temporarily blocked card; an open alert on the card is closed as confirmed.\n\nImpossible after a permanent block.",
                        {"carte_id": "Card identifier."}),
    "commander_carte": ("Orders a replacement card, sent to the customer's registered address.\n\nThe replaced card must be permanently blocked.",
                        {"carte_id": "Identifier of the replaced card."}),
    "modifier_plafond": ("Temporary increase of a card limit, starting today.",
                         {"carte_id": "Card identifier.", "type": "Payment limit (rolling 30 days) or withdrawal limit (rolling 7 days).",
                          "montant": "New limit, in euros.", "duree_jours": "Duration of the increase, in days."}),
    "ouvrir_reclamation_virement": ("Opens a claim on an executed transfer: recall of funds or investigation.\n\nRecall for a customer IBAN or amount error; "
                                    "investigation for a transfer not received by the beneficiary.",
                                    {"virement_id": "Transfer identifier (VIR-...).", "motif": "Customer IBAN or amount error, or transfer not received."}),
    "annuler_virement": ("Cancels a scheduled transfer not yet executed.", {"virement_id": "Transfer identifier."}),
    "creer_plan_credit": ("Creates a loan arrangement plan and computes the new schedule.\n\n\"report\": the next nb_mois instalments are deferred to the end of the loan.\n"
                          "\"etalement\": the arrears are spread over the next nb_mois instalments.",
                          {"credit_id": "Loan identifier.", "type": "Deferral of instalments or spreading of arrears.", "nb_mois": "Number of months."}),
    "ouvrir_dossier_fraude": ("Opens a fraud case for unauthorised card transactions, and schedules their refund.\n\n"
                              "Refund at the latest by the end of the next business day (CMF L133-18).",
                              {"carte_id": "Card identifier.", "operation_ids": "All the transactions the customer says they did not make (OP-...), in a single case."}),
    "ouvrir_contestation": ("Opens a dispute with the merchant (chargeback), without touching the card.",
                            {"operation_id": "The disputed transaction (OP-...).", "motif": "Reason for the dispute.",
                             "montant_conteste": "Disputed amount, in euros.",
                             "credit_provisoire": "true to credit back the disputed amount immediately (only if it is 150 € or less)."}),
    "transferer_conseiller": ("Transfers the conversation to a human advisor, with a summary of the situation.",
                              {"client_id": "Customer number.", "motif": "One-sentence summary for the advisor."}),
}

# Variante `rigueur` (agent.CONSIGNE_RIGUEUR, outils.PRECISIONS_RIGUEUR), en anglais : même sens, pour le compte des tokens.
CONSIGNE_RIGUEUR_EN = """Method, in every case:
- A tool error or refusal is to be read: fix the argument and try again. On its own, it is never a reason to transfer.
- Before any write, do the reads the policy requires for this case (e.g. `consulter_operation` for an unrecognised payment, even with the list shown).
- Before acting, check the cases where the policy says to refuse, to wait or to transfer.
- When the policy says to show a list or to offer an option, do it, then wait for the customer's answer before writing.
- The disputed or refunded amount is the one the policy specifies (the whole transaction, or only the difference)."""

PRECISIONS_RIGUEUR_EN = {
    ("modifier_plafond", "montant"): "New total limit, in euros (the normal limit plus the increase, not the increase alone), "
                                     "at most the maximum of the range.",
    ("modifier_plafond", "duree_jours"): "Duration of the increase, in days: 30 at most, 30 if the customer does not say.",
    ("ouvrir_contestation", "montant_conteste"): "Disputed amount, in euros: the whole transaction, except for an incorrect "
                                                 "amount (only the difference with the agreed amount).",
    ("ouvrir_dossier_fraude", "operation_ids"): "Exactly the transactions the customer named as not made by them (OP-...), "
                                                "all in a single case.",
    ("creer_plan_credit", "nb_mois"): "Number of months chosen by the customer: deferral 1 to 3, spreading 2 to 6.",
    ("consulter_operation", "operation_id"): "Transaction to detail (OP-...). Mandatory for any transaction the customer "
                                             "does not recognise or disputes: the statement label is not the real merchant.",
}


def main() -> None:
    env = get_environment()
    fr = [t.openai_schema for t in env.get_tools()]
    en = copy.deepcopy(fr)
    for t in en:
        f = t["function"]
        desc, params = EN[f["name"]]
        f["description"] = desc
        for p, d in params.items():
            f["parameters"]["properties"][p]["description"] = d
    g = charger_gabarits(split="dev")[0]
    inst = instance(g["id"], 0)
    session = inst.db["session"]
    reglement_en = (RACINE / "banc" / "reglement-en.md").read_text(encoding="utf-8")
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / "entree.json").write_text(json.dumps({
        "max_tokens": MAX_TOKENS,
        "fr": {"consignes": CONSIGNES, "reglement": REGLEMENT.strip(), "outils": fr,
               "systeme": GABARIT.format(consignes=CONSIGNES, reglement=REGLEMENT.strip(), session=bloc_session(session)),
               "session": bloc_session(session), "premier_message": "Bonjour, j'ai perdu ma carte bancaire hier soir."},
        "en": {"consignes": CONSIGNES_EN, "reglement": reglement_en.strip(), "outils": en,
               "systeme": GABARIT.format(consignes=CONSIGNES_EN, reglement=reglement_en.strip(), session=bloc_session(session)),
               "session": bloc_session(session), "premier_message": "Hello, I lost my bank card last night."},
        "rigueur": {"fr": {"consigne": CONSIGNE_RIGUEUR, "precisions": [[o, a, t] for (o, a), t in PRECISIONS_RIGUEUR.items()]},
                    "en": {"consigne": CONSIGNE_RIGUEUR_EN,
                           "precisions": [[o, a, t] for (o, a), t in PRECISIONS_RIGUEUR_EN.items()]}},
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"écrit : {SORTIE / 'entree.json'} ({len(fr)} outils)")


if __name__ == "__main__":
    main()
