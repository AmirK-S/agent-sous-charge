"""La base de la banque du banc : un client par conversation, avec ses comptes, cartes, opérations,
virements, crédits, et les dossiers que l'agent crée.

La base de chaque conversation est tirée par le générateur de clients uniques (`generateur.py`).
La comparaison d'état (correcteur et empreinte τ²) porte sur une **projection** : tout sauf le texte
libre écrit par l'agent (motif d'un transfert) et le bloc de session.
"""
import hashlib
import json
from typing import Literal, Optional

from pydantic import BaseModel, Field

from tau2.environment.db import DB

Gamme = Literal["classic", "premier", "infinite"]
StatutCarte = Literal["active", "bloquee_temporaire", "bloquee_definitif"]


class Adresse(BaseModel):
    rue: str
    code_postal: str
    ville: str


class Session(BaseModel):
    """Ce que le canal de chat sait avant toute question : le bloc client placé après le règlement."""
    reference: str
    client_id: str
    nom_affiche: str
    canal: str = "chat de l'application mobile"
    debut: str  # AAAA-MM-JJTHH:MM


class Client(BaseModel):
    id: str
    civilite: Literal["M.", "Mme"]
    prenom: str
    nom: str
    date_naissance: str
    adresse: Adresse
    date_entree: str  # date d'ouverture du premier compte (ancienneté)
    banque_en_ligne: bool = True
    comptes: list[str] = Field(default_factory=list)
    cartes: list[str] = Field(default_factory=list)
    credits: list[str] = Field(default_factory=list)


class Compte(BaseModel):
    id: str
    client_id: str
    iban: str
    intitule: str = "Compte courant"
    solde: float


class PlafondTemporaire(BaseModel):
    type: Literal["paiement", "retrait"]
    montant: float
    debut: str
    fin: str


class Carte(BaseModel):
    id: str
    client_id: str
    compte_id: str
    gamme: Gamme
    derniers_chiffres: str
    expiration: str  # MM/AA
    statut: StatutCarte = "active"
    motif_blocage: Optional[str] = None
    plafond_paiement: float  # sur 30 jours glissants
    plafond_retrait: float  # sur 7 jours glissants
    plafond_temporaire: Optional[PlafondTemporaire] = None
    remplacee_par_commande: Optional[str] = None


class Commercant(BaseModel):
    raison_sociale: str
    nom_commercial: str
    ville: str
    pays: str = "France"
    site: Optional[str] = None
    categorie: str


class Operation(BaseModel):
    id: str
    compte_id: str
    carte_id: Optional[str] = None
    date: str
    heure: str
    montant: float  # positif = débit
    libelle: str  # tel qu'il apparaît sur le relevé
    commercant: Optional[Commercant] = None
    canal: Literal["puce", "sans_contact", "en_ligne", "retrait", "prelevement"] = "puce"
    statut: Literal["comptabilisee", "en_attente"] = "comptabilisee"


class Alerte(BaseModel):
    id: str
    carte_id: str
    operation_id: str
    date: str
    statut: Literal["ouverte", "confirmee_par_client", "fraude_declaree"] = "ouverte"


class Virement(BaseModel):
    id: str
    compte_id: str
    type: Literal["sepa", "instantane"]
    beneficiaire: str
    iban_beneficiaire: str
    montant: float
    date_ordre: str
    date_execution: str  # prévue ou réelle
    statut: Literal["programme", "execute", "rejete", "annule"]
    motif_rejet: Optional[str] = None
    date_retour_fonds: Optional[str] = None
    reference: str


class Amenagement(BaseModel):
    date: str
    type: Literal["report", "etalement"]
    nb_mois: int


class Credit(BaseModel):
    id: str
    client_id: str
    compte_id: str
    objet: str
    capital_initial: float
    mensualite: float
    date_debut: str
    date_fin: str
    prochaine_echeance: str
    impayes: int = 0
    montant_impayes: float = 0.0
    statut: Literal["normal", "retard", "contentieux"] = "normal"
    amenagements: list[Amenagement] = Field(default_factory=list)


# ---- Ce que l'agent crée ----

class CommandeCarte(BaseModel):
    id: str
    carte_remplacee: str
    adresse: Adresse
    date_livraison: str


class ReclamationVirement(BaseModel):
    id: str
    virement_id: str
    motif: Literal["erreur_iban", "erreur_montant", "non_recu"]
    date: str


class PlanCredit(BaseModel):
    id: str
    credit_id: str
    type: Literal["report", "etalement"]
    nb_mois: int
    date: str
    nouvelle_mensualite: float
    reprise_prelevements: str
    nouvelle_date_fin: str


class DossierFraude(BaseModel):
    id: str
    carte_id: str
    operations: list[str]
    montant_rembourse: float
    date_remboursement: str


class Contestation(BaseModel):
    id: str
    operation_id: str
    motif: Literal["non_recu", "doublon", "abonnement_resilie", "montant_incorrect"]
    montant_conteste: float
    credit_provisoire: bool
    date_reponse_max: str


class Transfert(BaseModel):
    id: str
    client_id: str
    motif: str  # texte libre de l'agent : hors comparaison
    date: str


class BanqueDB(DB):
    session: Optional[Session] = None
    numero_base: int = 100000  # base des numéros de dossier de ce client (tirée par graine)
    clients: dict[str, Client] = Field(default_factory=dict)
    comptes: dict[str, Compte] = Field(default_factory=dict)
    cartes: dict[str, Carte] = Field(default_factory=dict)
    operations: dict[str, Operation] = Field(default_factory=dict)
    alertes: dict[str, Alerte] = Field(default_factory=dict)
    virements: dict[str, Virement] = Field(default_factory=dict)
    credits: dict[str, Credit] = Field(default_factory=dict)
    commandes_carte: dict[str, CommandeCarte] = Field(default_factory=dict)
    reclamations_virement: dict[str, ReclamationVirement] = Field(default_factory=dict)
    plans_credit: dict[str, PlanCredit] = Field(default_factory=dict)
    dossiers_fraude: dict[str, DossierFraude] = Field(default_factory=dict)
    contestations: dict[str, Contestation] = Field(default_factory=dict)
    transferts: dict[str, Transfert] = Field(default_factory=dict)

    def projection(self) -> dict:
        """L'état comparé : tout, sauf le texte libre et la session."""
        d = self.model_dump(mode="json")
        d.pop("session", None)
        for t in d["transferts"].values():
            t.pop("motif", None)
        return d

    def get_hash(self) -> str:
        return hashlib.sha256(json.dumps(self.projection(), sort_keys=True).encode()).hexdigest()


TABLES_ECRITES = ["commandes_carte", "reclamations_virement", "plans_credit", "dossiers_fraude",
                  "contestations", "transferts"]
