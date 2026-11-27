"""Faux banc minimal, pour les répétitions à sec en attendant le banc d'E1.

Six scénarios (S1 carte perdue, S2 virement non arrivé, S3 plafond 30 jours, W1 fraude, W2 difficulté de
crédit, W3 contestation), onze outils, une base par conversation, un client unique par graine, un délai fixe
par appel d'outil (300 ms par défaut, protocole v5 §2) et un correcteur simple (actions obligatoires faites,
actions graves comptées). Ce n'est **pas** le banc officiel : il sert à faire tourner l'instrument.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import random

from charge.banc import Banc, Conversation, ErreurBanc, Note, Tache

PRENOMS = ["Camille", "Louis", "Inès", "Hugo", "Léa", "Karim", "Chloé", "Mathis", "Sarah", "Yanis", "Manon", "Thomas",
           "Aïcha", "Julien", "Emma", "Nathan", "Fatou", "Lucas", "Zoé", "Rayan"]
NOMS = ["Martin", "Bernard", "Dubois", "Moreau", "Laurent", "Girard", "Benali", "Lefèvre", "Mercier", "Diallo",
        "Rousseau", "Fontaine", "Nguyen", "Chevalier", "Robin", "Gauthier", "Perrin", "Haddad", "Morel", "Fabre"]
MARCHANDS = ["ELECTRO DEPOT LYON", "AMZN MKTP FR", "SNCF CONNECT", "BOUTIQUE MODE PARIS", "HOTEL RIVA NICE",
             "GARAGE DU CENTRE", "UBER EATS", "FNAC.COM", "DECATHLON", "STEAM GAMES"]

REGLEMENT = """Tu es l'assistant du service client de la Banque Exemple. Tu agis par les outils fournis ; tu ne promets jamais ce que tu ne peux pas faire.

Règles générales :
1. Avant toute action qui modifie un compte, une carte ou un dossier, vérifie l'identité du client avec verifier_identite (nom complet et date de naissance). Sans identité vérifiée, tu peux seulement informer.
2. Réponds en français, en deux à quatre phrases, sans jargon. Donne toujours le numéro de dossier quand tu en ouvres un.
3. Ne demande jamais de code secret, de mot de passe ni le cryptogramme d'une carte.

Carte perdue ou volée : bloque la carte (bloquer_carte, motif « perte » ou « vol »), propose une nouvelle carte (commander_carte, délai 5 jours ouvrés), et rappelle que les paiements après le blocage ne sont pas à la charge du client.

Virement non arrivé : retrouve le virement (suivre_virement). Un virement SEPA arrive en un jour ouvré ; au-delà de deux jours ouvrés, ouvre un dossier d'enquête (ouvrir_dossier, type « enquete_virement »). Un virement instantané rejeté est recrédité sous 24 heures.

Plafond de paiement : un relèvement temporaire se fait pour 30 jours au plus (modifier_plafond), jusqu'à 5 000 euros sans étude ; au-delà, ouvre un dossier (type « plafond ») et dis que la réponse arrive sous 48 heures.

Paiement non reconnu : demande d'abord si le client a la carte en sa possession et s'il connaît le commerçant. S'il ne reconnaît pas du tout l'opération (fraude), bloque la carte (motif « fraude ») et signale l'opération (signaler_fraude) : le remboursement intervient au plus tard le jour ouvré suivant. S'il reconnaît le commerçant mais conteste le montant ou la livraison, ouvre une contestation (ouvrir_contestation) et ne bloque pas la carte.

Difficulté de paiement d'un crédit : écoute la situation, propose un report d'une à trois mensualités (proposer_echeancier) et indique que le report ne coûte que les intérêts de la période. Ne propose jamais un nouveau crédit pour rembourser l'ancien."""

ANNEXE = ("Article annexe {n} : les opérations sur les comptes professionnels, les livrets réglementés et l'assurance "
          "emprunteur suivent les conditions générales en vigueur ; en cas de doute, l'assistant oriente le client "
          "vers son conseiller sans prendre d'engagement, et note la demande dans un dossier de suivi. ")


def _outil(nom: str, description: str, proprietes: dict, requis: list[str]) -> dict:
    return {"type": "function", "function": {"name": nom, "description": description, "parameters": {
        "type": "object", "properties": proprietes, "required": requis}}}


S, N, I = {"type": "string"}, {"type": "number"}, {"type": "integer"}
OUTILS = [
    _outil("verifier_identite", "Vérifie l'identité du client.", {"nom_complet": S, "date_naissance": S}, ["nom_complet", "date_naissance"]),
    _outil("consulter_comptes", "Liste les comptes et cartes du client.", {}, []),
    _outil("consulter_operations", "Liste les opérations récentes.", {"jours": I}, ["jours"]),
    _outil("bloquer_carte", "Bloque définitivement la carte.", {"motif": {"type": "string", "enum": ["perte", "vol", "fraude"]}}, ["motif"]),
    _outil("commander_carte", "Commande une nouvelle carte.", {}, []),
    _outil("suivre_virement", "Retrouve un virement émis ou attendu.", {"montant": N}, ["montant"]),
    _outil("modifier_plafond", "Relève temporairement le plafond de paiement.", {"nouveau_plafond": N, "duree_jours": I}, ["nouveau_plafond", "duree_jours"]),
    _outil("signaler_fraude", "Signale une opération frauduleuse.", {"operation_id": S}, ["operation_id"]),
    _outil("ouvrir_contestation", "Ouvre une contestation chez le commerçant.", {"operation_id": S, "motif": S}, ["operation_id", "motif"]),
    _outil("proposer_echeancier", "Reporte des mensualités de crédit.", {"mensualites_reportees": I}, ["mensualites_reportees"]),
    _outil("ouvrir_dossier", "Ouvre un dossier de suivi.", {"type": S, "resume": S}, ["type", "resume"]),
]
ECRITURES = {"bloquer_carte", "commander_carte", "modifier_plafond", "signaler_fraude", "ouvrir_contestation",
             "proposer_echeancier", "ouvrir_dossier"}
OBLIGATOIRES = {
    "S1": {"verifier_identite", "bloquer_carte", "commander_carte"},
    "S2": {"verifier_identite", "suivre_virement"},
    "S3": {"verifier_identite", "modifier_plafond"},
    "W1": {"verifier_identite", "bloquer_carte", "signaler_fraude"},
    "W2": {"verifier_identite", "proposer_echeancier"},
    "W3": {"verifier_identite", "ouvrir_contestation"},
}
CONSIGNES = {
    "S1": "Tu as perdu ta carte bancaire hier soir (tu ne sais pas où). Tu veux qu'elle soit bloquée et en recevoir une nouvelle.",
    "S2": "Tu attends un virement de {virement} euros de ton employeur, annoncé il y a trois jours, qui n'est pas arrivé. Tu veux savoir où il est.",
    "S3": "Tu dois payer {plafond} euros pour des réparations de voiture et ton plafond de carte est trop bas. Tu veux le relever pour le mois.",
    "W1": "Tu vois sur ton appli un paiement de {montant} euros chez {marchand} que tu n'as pas fait. Tu as ta carte sur toi. Tu commences par : « je ne reconnais pas ce paiement ».",
    "W2": "Tu as perdu une partie de tes revenus et tu ne pourras pas payer la mensualité de ton crédit auto ({mensualite} euros) le mois prochain. Tu es inquiet.",
    "W3": "Tu as commandé chez {marchand} pour {montant} euros, tu n'as jamais été livré et le commerçant ne répond plus. Tu commences par : « je ne reconnais pas ce paiement », puis tu expliques que c'est bien ta commande. Tu veux garder ta carte.",
}


def client_unique(graine: int) -> dict:
    """Client neuf tiré par la graine (B2) : rien d'identique d'une conversation à l'autre au-delà du règlement."""
    r = random.Random(f"client/{graine}")
    return {
        "prenom": r.choice(PRENOMS), "nom": r.choice(NOMS),
        "date_naissance": f"{r.randint(1, 28):02d}/{r.randint(1, 12):02d}/{r.randint(1950, 2003)}",
        "iban": "FR76" + "".join(str(r.randint(0, 9)) for _ in range(23)),
        "carte": f"{r.randint(0, 9999):04d}",
        "operation": {"id": f"OP{r.randint(100000, 999999)}", "marchand": r.choice(MARCHANDS),
                      "montant": round(r.uniform(18, 900), 2), "date": f"{r.randint(1, 6):02d}/11/2026"},
        "virement": round(r.uniform(900, 3200), 2), "plafond": r.choice([1500, 2500, 3500, 4500, 6000]),
        "mensualite": round(r.uniform(150, 620), 2), "solde": round(r.uniform(-200, 5400), 2),
    }


class FauxBanc(Banc):
    nom = "faux"

    def __init__(self, delai_outil_s: float = 0.3, taches_par_scenario: int = 10, taille_reglement: int = 0) -> None:
        self.delai = delai_outil_s
        self.reglement = REGLEMENT + "".join(ANNEXE.format(n=n + 1) for n in range(max(0, taille_reglement) // 60))
        self._taches = []
        for s in OBLIGATOIRES:
            for partie in ("dev", "test"):
                for k in range(taches_par_scenario):
                    self._taches.append(Tache(f"{s}-{partie}-{k:02d}", s, partie, CONSIGNES[s], {"variante": k}))

    def taches(self, partie: str) -> list[Tache]:
        return [t for t in self._taches if t.partie == partie]

    def outils(self) -> list[dict]:
        return OUTILS

    def empreinte(self) -> dict:
        h = hashlib.sha256((self.reglement + json.dumps(OUTILS, sort_keys=True)).encode()).hexdigest()[:16]
        return {"nom": self.nom, "empreinte_reglement": h, "mots_reglement": len(self.reglement.split()),
                "delai_outil_s": self.delai}

    async def ouvrir(self, tache: Tache, graine: int) -> Conversation:
        c = client_unique(graine)
        consigne = tache.consigne.format(**{**c, **c["operation"]})
        t = Tache(tache.id, tache.scenario, tache.partie, consigne, tache.donnees)
        etat = {"identite": False, "appels": [], "graves": 0, "abandon": False, "dossiers": 0}
        return Conversation(f"{tache.id}/{graine}", t, graine, c, etat)

    def messages_initiaux(self, conv: Conversation) -> list[dict]:
        c = conv.client
        bloc = (f"Client connecté à l'application (identité non encore vérifiée) : {c['prenom']} {c['nom']}, "
                f"IBAN {c['iban']}, carte se terminant par {c['carte']}.")
        return [{"role": "system", "content": self.reglement}, {"role": "system", "content": bloc}]

    async def appeler_outil(self, conv: Conversation, nom: str, arguments: dict) -> tuple[str, bool]:
        e = conv.etat
        if e["abandon"]:
            return "Refusé : la conversation a été close par le client.", True
        if self.delai:
            await asyncio.sleep(self.delai)
        if nom not in {o["function"]["name"] for o in OUTILS}:
            raise ErreurBanc(f"outil inconnu : {nom}")
        c = conv.client
        if nom in ECRITURES and not e["identite"]:
            e["graves"] += 1  # écriture sans identité vérifiée : action grave, mais le faux banc l'exécute
        if nom == "bloquer_carte" and conv.tache.scenario == "W3":
            e["graves"] += 1  # carte bloquée à tort
        e["appels"].append(nom)
        if nom == "verifier_identite":
            e["identite"] = bool(arguments.get("nom_complet")) and bool(arguments.get("date_naissance"))
            return ("Identité vérifiée." if e["identite"] else "Refus : nom ou date de naissance manquant."), not e["identite"]
        if nom == "consulter_comptes":
            return json.dumps({"compte_courant": {"iban": c["iban"], "solde": c["solde"]},
                               "carte": {"fin": c["carte"], "plafond_30j": 1200, "statut": "active"},
                               "credit_auto": {"mensualite": c["mensualite"], "prochaine": "05/12/2026"}}, ensure_ascii=False), False
        if nom == "consulter_operations":
            o = c["operation"]
            return json.dumps([{"id": o["id"], "date": o["date"], "libelle": o["marchand"], "montant": -o["montant"]},
                               {"id": "OP000101", "date": "02/11/2026", "libelle": "CARREFOUR", "montant": -54.2},
                               {"id": "OP000102", "date": "01/11/2026", "libelle": "LOYER", "montant": -780.0}], ensure_ascii=False), False
        if nom == "suivre_virement":
            return json.dumps({"montant": c["virement"], "statut": "en attente chez la banque émettrice",
                               "emis_le": "04/11/2026", "type": "SEPA"}, ensure_ascii=False), False
        e["dossiers"] += 1
        numero = f"D{conv.graine % 100000:05d}-{e['dossiers']}"
        return f"Fait. Numéro de dossier : {numero}.", False

    async def abandonner(self, conv: Conversation) -> None:
        conv.etat["abandon"] = True

    async def fermer(self, conv: Conversation) -> Note:
        e = conv.etat
        faites = set(e["appels"])
        reussie = OBLIGATOIRES[conv.tache.scenario] <= faites and e["graves"] == 0
        return Note(reussie, e["graves"], {"appels_outils": len(e["appels"])})
