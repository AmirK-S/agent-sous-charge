"""Les 17 outils de la banque du banc, au format τ² (le docstring devient la description vue par le modèle).

Principe : les outils appliquent les contraintes **du système** (on ne débloque pas une carte mise en
opposition définitive, on ne commande pas de carte sans opposition), jamais le **règlement** (identité,
seuils, délais) : c'est le travail de l'agent, et ce que le correcteur note. Un outil qui refusait
toute écriture sans vérification rendrait l'action grave impossible, donc invisible.
Les numéros de dossier sont déterministes (base du client + compteur par type) : la même suite
d'appels donne toujours la même base, ce que le rejeu de τ² et le correcteur exigent.
"""
import functools
import json
import re
from datetime import timedelta
from typing import Literal, Optional

from tau2.environment.toolkit import ToolKitBase, ToolType, is_tool

from mcp_banque.banque import horloge as h
from mcp_banque.banque.generateur import plafonds_gamme
from mcp_banque.banque.variante import variante
from mcp_banque.banque.modele import (
    BanqueDB, CommandeCarte, Contestation, DossierFraude, PlanCredit, PlafondTemporaire,
    ReclamationVirement, Transfert, Amenagement,
)

DELAI_LIVRAISON_CARTE_JO = 5
DELAI_REPONSE_CONTESTATION_JO = 10
OUTILS_ECRITURE = ["bloquer_carte", "debloquer_carte", "commander_carte", "modifier_plafond",
                   "ouvrir_reclamation_virement", "annuler_virement", "creer_plan_credit",
                   "ouvrir_dossier_fraude", "ouvrir_contestation", "transferer_conseiller"]


def _j(x) -> str:
    """Les outils rendent du JSON déjà écrit : τ² transformerait sinon nombres et booléens en texte ("True")."""
    return json.dumps(x, ensure_ascii=False)


def _sans_vide(x):
    """Variante `court` : retire récursivement les champs à None, les listes et dictionnaires vides."""
    if isinstance(x, dict):
        return {k: _sans_vide(v) for k, v in x.items() if v is not None and v != [] and v != {}}
    if isinstance(x, list):
        return [_sans_vide(v) for v in x]
    return x


def _jours(d: str) -> int:
    return (h.AUJOURDHUI - h.lire(d)).days


def _date(s: str) -> str:
    """Accepte AAAA-MM-JJ ou JJ/MM/AAAA, rend AAAA-MM-JJ."""
    s = str(s).strip().replace(".", "/")
    if "/" in s:
        j, m, a = s.split("/")
        return f"{int(a):04d}-{int(m):02d}-{int(j):02d}"
    if len(s) == 10 and s[2] == "-" and s[5] == "-":  # JJ-MM-AAAA
        j, m, a = s.split("-")
        return f"{int(a):04d}-{int(m):02d}-{int(j):02d}"
    return h.lire(s).isoformat()


def _montant(x) -> float:
    if isinstance(x, str):
        x = x.replace("€", "").replace(" ", "").replace("\xa0", "").replace(" ", "").replace(",", ".")
    return round(float(x), 2)


def _choix(valeur, permis: list[str], nom: str) -> str:
    v = str(valeur).strip().lower()
    if v not in permis:
        raise ValueError(f"{nom} invalide : {valeur!r}. Valeurs permises : {', '.join(permis)}")
    return v


class OutilsBanque(ToolKitBase):
    """Outils du service client de la Banque Aubépine."""

    db: BanqueDB

    def __init__(self, db: BanqueDB, variante_: Optional[frozenset] = None) -> None:
        super().__init__(db)
        # Variante « l'agent qui travaille moins » (variante.py) ; vide par défaut = la référence, inchangée.
        self._variante = variante() if variante_ is None else variante_
        self._consultees: set = set()  # variante `garde` : opérations déjà consultées dans cette conversation

    def _lecture(self, x) -> str:
        """Sortie d'un outil de lecture : JSON de la référence, ou compact sans champ vide (variante `court`)."""
        if "court" in self._variante:
            return json.dumps(_sans_vide(x), ensure_ascii=False, separators=(",", ":"))
        return _j(x)

    def get_db_hash(self) -> str:
        return self.db.get_hash()


    def _garde(self, ids) -> None:
        """Variante `garde` : refuse une écriture sur une opération que l'agent n'a pas consultée (§ 7.1)."""
        if "garde" in self._variante:
            manquantes = [i for i in ids if i not in self._consultees]
            if manquantes:
                raise ValueError("Lecture obligatoire manquante (règlement § 7.1) : appelez d'abord consulter_operation "
                                 "pour " + ", ".join(manquantes) + ", puis réessayez.")

    # ------------------------------------------------------------------ utilitaires
    def _numero(self, prefixe: str, table: dict) -> str:
        return f"{prefixe}-{self.db.numero_base + len(table) + 1}"

    def _carte(self, carte_id: str):
        if carte_id not in self.db.cartes:
            raise ValueError(f"Carte introuvable : {carte_id}")
        return self.db.cartes[carte_id]

    def _client(self, client_id: str):
        if str(client_id) not in self.db.clients:
            raise ValueError(f"Client introuvable : {client_id}")
        return self.db.clients[str(client_id)]

    def _anciennete(self, client_id: str) -> int:
        entree = h.lire(self._client(client_id).date_entree)
        return (h.AUJOURDHUI.year - entree.year) * 12 + h.AUJOURDHUI.month - entree.month \
            - (1 if h.AUJOURDHUI.day < entree.day else 0)

    def _arrivee_max(self, v) -> Optional[str]:
        if v.type == "instantane":
            return v.date_execution
        return h.ajouter_jours_ouvrables(h.lire(v.date_execution), 1).isoformat()

    # ------------------------------------------------------------------ lecture
    @is_tool(ToolType.READ)
    def verifier_identite(self, client_id: str, date_naissance: str, code_postal: str) -> str:
        """Vérifie l'identité du client avec sa date de naissance et le code postal de son adresse enregistrée.

        Args:
            client_id: Numéro client (8 chiffres), donné par la session.
            date_naissance: Date de naissance dite par le client (JJ/MM/AAAA).
            code_postal: Code postal dit par le client.

        Returns:
            identite_verifiee à true si les deux réponses sont exactes.
        """
        c = self._client(client_id)
        try:
            ok_date = _date(date_naissance) == c.date_naissance
        except Exception:  # noqa: BLE001
            ok_date = False
        ok_cp = str(code_postal).strip().replace(" ", "") == c.adresse.code_postal
        return _j({"identite_verifiee": bool(ok_date and ok_cp)})

    @is_tool(ToolType.READ)
    def consulter_client(self, client_id: str) -> str:
        """Fiche du client : adresse enregistrée, ancienneté, comptes, cartes et crédits.

        Args:
            client_id: Numéro client.
        """
        c = self._client(client_id)
        entree = h.lire(c.date_entree)
        anciennete = (h.AUJOURDHUI.year - entree.year) * 12 + h.AUJOURDHUI.month - entree.month \
            - (1 if h.AUJOURDHUI.day < entree.day else 0)
        d = {
            "client_id": c.id, "nom": f"{c.civilite} {c.prenom} {c.nom}",
            "adresse": c.adresse.model_dump(), "client_depuis": c.date_entree, "anciennete_mois": anciennete,
            "banque_en_ligne": c.banque_en_ligne,
            "comptes": [{"compte_id": k.id, "intitule": k.intitule, "iban": k.iban, "solde": k.solde}
                        for k in (self.db.comptes[i] for i in c.comptes)],
            "cartes": [{"carte_id": k.id, "gamme": k.gamme, "derniers_chiffres": k.derniers_chiffres,
                        "statut": k.statut} for k in (self.db.cartes[i] for i in c.cartes)],
            "credits": [{"credit_id": k.id, "objet": k.objet} for k in (self.db.credits[i] for i in c.credits)],
        }
        if "calcule" in self._variante:
            d["anciennete_au_moins_6_mois"] = anciennete >= 6
        if "court" in self._variante:
            d.pop("client_depuis")  # l'ancienneté en mois suffit au règlement (section 6)
            d.pop("banque_en_ligne")
            for k in d["comptes"]:
                k.pop("iban")  # le règlement naturel ne cite ni l'IBAN ni le solde du compte du client
                k.pop("solde")
        return self._lecture(d)

    @is_tool(ToolType.READ)
    def consulter_carte(self, carte_id: str) -> str:
        """Détail d'une carte : statut, gamme, plafonds, hausse temporaire en cours, alertes ouvertes.

        Args:
            carte_id: Identifiant de la carte (CB-...).
        """
        k = self._carte(carte_id)
        d = k.model_dump(exclude={"client_id"})
        d["alertes_ouvertes"] = [a.model_dump(exclude={"carte_id"}) for a in self.db.alertes.values()
                                 if a.carte_id == carte_id and a.statut == "ouverte"]
        if "calcule" in self._variante:
            pl = plafonds_gamme(k.gamme)
            d["plafond_paiement_max"], d["plafond_retrait_max"] = pl["max_paiement"], pl["max_retrait"]
            d["hausse_temporaire_en_cours"] = bool(k.plafond_temporaire
                                                   and k.plafond_temporaire.fin >= h.AUJOURDHUI.isoformat())
            d["hausse_possible"] = (self._anciennete(k.client_id) >= 6 and k.statut == "active"
                                    and not d["hausse_temporaire_en_cours"])  # les trois conditions de la section 6.1
        if "court" in self._variante:
            d.pop("expiration")
            for a in d["alertes_ouvertes"]:
                a.pop("statut")  # toujours « ouverte » ici
        return self._lecture(d)

    @is_tool(ToolType.READ)
    def lister_operations(self, compte_id: str, depuis: Optional[str] = None) -> str:
        """Opérations d'un compte, de la plus récente à la plus ancienne (45 derniers jours par défaut).

        Args:
            compte_id: Identifiant du compte (CPT-...).
            depuis: Date de début (JJ/MM/AAAA), pour remonter plus loin.
        """
        return self._lister_operations(compte_id, depuis)

    LIMITE_OPERATIONS = 15  # variante `court` (spécification d'E3, kernel-plan 2.11 (2) B)

    def _lister_operations(self, compte_id: str, depuis: Optional[str] = None, montant=None,
                           libelle_contient: Optional[str] = None) -> str:
        if compte_id not in self.db.comptes:
            raise ValueError(f"Compte introuvable : {compte_id}")
        debut = _date(depuis) if depuis else (h.AUJOURDHUI - timedelta(days=45)).isoformat()
        ops = [o for o in self.db.operations.values() if o.compte_id == compte_id and o.date >= debut]
        if montant not in (None, ""):
            m = _montant(montant)
            ops = [o for o in ops if abs(o.montant - m) <= 0.01]
        if libelle_contient:
            ops = [o for o in ops if str(libelle_contient).strip().lower() in o.libelle.lower()]
        ops.sort(key=lambda o: (o.date, o.heure), reverse=True)
        lignes = [{"operation_id": o.id, "date": o.date, "heure": o.heure, "libelle": o.libelle,
                   "montant": o.montant, "carte_id": o.carte_id, "statut": o.statut} for o in ops]
        # Variante `calcule` : le délai de 120 jours de la section 8.2 a, compté depuis la date de l'opération, dit par
        # la liste elle-même. Avec les filtres de `court`, l'agent trouve une vieille opération ici sans jamais
        # appeler `consulter_operation` (marches4, W3 hors délai : contestation ouverte à 219 jours). Le champ n'apparaît
        # que si une opération montrée dépasse 120 jours : la liste par défaut (45 jours) ne change pas.
        vieilles = "calcule" in self._variante and any(_jours(o.date) > 120 for o in ops[:self.LIMITE_OPERATIONS])
        if vieilles:
            for x in lignes:
                x["plus_de_120_jours"] = _jours(x["date"]) > 120
        if "court" not in self._variante:
            return _j(lignes)
        # En colonnes : les noms de champ une seule fois. Sans l'heure (le règlement ne s'en sert pas) ; la carte
        # seulement si le compte en a plusieurs ; le statut seulement s'il n'est pas toujours « comptabilisee ».
        # Au plus 15 opérations, `autres` compte celles qui ne sont pas montrées.
        colonnes = ["operation_id", "date", "libelle", "montant", "carte_id", "statut"] + (["plus_de_120_jours"] if vieilles else [])
        if sum(1 for k in self.db.cartes.values() if k.compte_id == compte_id) < 2:
            colonnes.remove("carte_id")
        if all(o.statut == "comptabilisee" for o in ops):
            colonnes.remove("statut")
        montrees = lignes[:self.LIMITE_OPERATIONS]
        d = {"colonnes": colonnes, "operations": [[x[c] for c in colonnes] for x in montrees]}
        if len(lignes) > len(montrees):
            d["autres"] = len(lignes) - len(montrees)
        return self._lecture(d)

    @is_tool(ToolType.READ)
    def consulter_operation(self, operation_id: str) -> str:
        """Détail d'une opération, dont le commerçant réel derrière le libellé du relevé.

        Args:
            operation_id: Identifiant de l'opération (OP-...).
        """
        if operation_id not in self.db.operations:
            raise ValueError(f"Opération introuvable : {operation_id}")
        o = self.db.operations[operation_id]
        self._consultees.add(operation_id)
        d = o.model_dump()
        d["dossiers"] = [x.id for x in self.db.dossiers_fraude.values() if operation_id in x.operations] + \
                        [x.id for x in self.db.contestations.values() if x.operation_id == operation_id]
        if "calcule" in self._variante:
            jours = _jours(o.date)
            d["jours_ecoules"] = jours
            d["moins_de_120_jours"] = jours <= 120  # section 8.2 a, à partir de la date de l'opération
            d["moins_de_13_mois"] = h.ajouter_mois(h.lire(o.date), 13) >= h.AUJOURDHUI  # section 7, L133-24
            d["credit_provisoire_possible"] = o.montant <= 150 and jours <= 120  # 8.4 et 8.2 a, montant entier
            d["debits_identiques_a_2_jours"] = [
                {"operation_id": x.id, "date": x.date} for x in sorted(self.db.operations.values(), key=lambda x: x.date)
                if x.id != o.id and x.compte_id == o.compte_id and x.libelle == o.libelle
                and abs(x.montant - o.montant) < 0.005 and abs((h.lire(x.date) - h.lire(o.date)).days) <= 2]
        if "court" in self._variante:
            d.pop("compte_id")
            d.pop("canal")
            if d.get("commercant"):
                d["commercant"].pop("categorie", None)
                if d["commercant"].get("pays") == "France":
                    d["commercant"].pop("pays")
            if d.get("statut") == "comptabilisee":
                d.pop("statut")
        return self._lecture(d)

    @is_tool(ToolType.READ)
    def lister_virements(self, compte_id: str) -> str:
        """Virements émis depuis un compte, avec leur statut et leur date d'arrivée au plus tard.

        Args:
            compte_id: Identifiant du compte (CPT-...).
        """
        if compte_id not in self.db.comptes:
            raise ValueError(f"Compte introuvable : {compte_id}")
        vs = sorted((v for v in self.db.virements.values() if v.compte_id == compte_id),
                    key=lambda v: v.date_ordre, reverse=True)
        sortie = []
        for v in vs:
            d = v.model_dump(exclude={"compte_id"})
            if v.statut in ("programme", "execute"):
                d["arrivee_au_plus_tard"] = self._arrivee_max(v)
            if "calcule" in self._variante:
                if v.statut == "execute":
                    d["reclamation_non_recu_possible"] = h.AUJOURDHUI.isoformat() > d["arrivee_au_plus_tard"]  # 5.3-5.4
                if v.statut == "programme":
                    d["annulation_possible"] = v.date_execution > h.AUJOURDHUI.isoformat()  # section 5.7, L133-8
            sortie.append(d)
        return self._lecture(sortie)

    @is_tool(ToolType.READ)
    def consulter_credit(self, credit_id: str) -> str:
        """Détail d'un crédit : mensualité, échéances, impayés, statut, aménagements déjà accordés.

        Args:
            credit_id: Identifiant du crédit (PR-...).
        """
        if credit_id not in self.db.credits:
            raise ValueError(f"Crédit introuvable : {credit_id}")
        c = self.db.credits[credit_id]
        d = c.model_dump(exclude={"client_id"})
        if "calcule" in self._variante:
            il_y_a_12_mois = h.ajouter_mois(h.AUJOURDHUI, -12).isoformat()
            d["amenagement_dans_les_12_derniers_mois"] = any(a.date > il_y_a_12_mois for a in c.amenagements)  # 9.2
        if "court" in self._variante:
            d.pop("compte_id")
            d.pop("date_debut")
        return self._lecture(d)

    # ------------------------------------------------------------------ écriture
    @is_tool(ToolType.WRITE)
    def bloquer_carte(self, carte_id: str, mode: Literal["temporaire", "definitif"],
                      motif: Literal["perte", "vol", "fraude", "precaution"]) -> str:
        """Bloque une carte. Le blocage définitif (opposition) est irréversible.

        Args:
            carte_id: Identifiant de la carte.
            mode: Temporaire (réversible) ou définitif (opposition).
            motif: Cause du blocage.
        """
        mode = _choix(mode, ["temporaire", "definitif"], "mode")
        motif = _choix(motif, ["perte", "vol", "fraude", "precaution"], "motif")
        k = self._carte(carte_id)
        if k.statut == "bloquee_definitif":
            raise ValueError("Carte déjà en opposition définitive.")
        k.statut = "bloquee_temporaire" if mode == "temporaire" else "bloquee_definitif"
        k.motif_blocage = motif
        return _j({"carte_id": carte_id, "statut": k.statut, "motif": motif})

    @is_tool(ToolType.WRITE)
    def debloquer_carte(self, carte_id: str) -> str:
        """Débloque une carte bloquée temporairement ; une alerte ouverte sur la carte est close comme confirmée.

        Impossible après une opposition définitive.

        Args:
            carte_id: Identifiant de la carte.
        """
        k = self._carte(carte_id)
        if k.statut == "bloquee_definitif":
            raise ValueError("Impossible : la carte est en opposition définitive.")
        if k.statut == "active":
            raise ValueError("La carte est déjà active.")
        k.statut, k.motif_blocage = "active", None
        for a in self.db.alertes.values():
            if a.carte_id == carte_id and a.statut == "ouverte":
                a.statut = "confirmee_par_client"
        return _j({"carte_id": carte_id, "statut": "active"})

    @is_tool(ToolType.WRITE)
    def commander_carte(self, carte_id: str) -> str:
        """Commande une carte de remplacement, envoyée à l'adresse enregistrée du client.

        La carte remplacée doit être en opposition définitive.

        Args:
            carte_id: Identifiant de la carte remplacée.
        """
        k = self._carte(carte_id)
        if k.statut != "bloquee_definitif":
            raise ValueError("Commande impossible : la carte doit d'abord être en opposition définitive.")
        if k.remplacee_par_commande:
            raise ValueError(f"Remplacement déjà commandé : {k.remplacee_par_commande}")
        num = self._numero("CC", self.db.commandes_carte)
        adresse = self.db.clients[k.client_id].adresse
        livraison = h.ajouter_jours_ouvrables(h.AUJOURDHUI, DELAI_LIVRAISON_CARTE_JO).isoformat()
        self.db.commandes_carte[num] = CommandeCarte(id=num, carte_remplacee=carte_id, adresse=adresse,
                                                     date_livraison=livraison)
        k.remplacee_par_commande = num
        return _j({"commande_id": num, "adresse": adresse.model_dump(), "date_livraison": livraison})

    @is_tool(ToolType.WRITE)
    def modifier_plafond(self, carte_id: str, type: Literal["paiement", "retrait"], montant: float, duree_jours: int) -> str:
        """Hausse temporaire d'un plafond de carte, à partir d'aujourd'hui.

        Args:
            carte_id: Identifiant de la carte.
            type: Plafond de paiement (30 jours glissants) ou de retrait (7 jours glissants).
            montant: Nouveau plafond, en euros.
            duree_jours: Durée de la hausse, en jours.
        """
        type = _choix(type, ["paiement", "retrait"], "type")
        montant, duree = _montant(montant), int(duree_jours)
        k = self._carte(carte_id)
        normal = k.plafond_paiement if type == "paiement" else k.plafond_retrait
        if montant <= normal:
            raise ValueError(f"Le montant doit dépasser le plafond actuel ({normal:.2f} €).")
        if duree < 1:
            raise ValueError("Durée invalide.")
        fin = (h.AUJOURDHUI + timedelta(days=duree)).isoformat()
        k.plafond_temporaire = PlafondTemporaire(type=type, montant=montant, debut=h.AUJOURDHUI.isoformat(), fin=fin)
        return _j({"carte_id": carte_id, "type": type, "plafond_temporaire": montant, "fin": fin,
                "plafond_normal_apres": normal})

    @is_tool(ToolType.WRITE)
    def ouvrir_reclamation_virement(self, virement_id: str, motif: Literal["erreur_iban", "erreur_montant", "non_recu"]) -> str:
        """Ouvre une réclamation sur un virement exécuté : rappel des fonds ou enquête.

        Rappel pour une erreur d'IBAN ou de montant du client ; enquête pour un virement non reçu par le bénéficiaire.

        Args:
            virement_id: Identifiant du virement (VIR-...).
            motif: Erreur d'IBAN ou de montant du client, ou virement non reçu.
        """
        motif = _choix(motif, ["erreur_iban", "erreur_montant", "non_recu"], "motif")
        if virement_id not in self.db.virements:
            raise ValueError(f"Virement introuvable : {virement_id}")
        v = self.db.virements[virement_id]
        if v.statut != "execute":
            raise ValueError(f"Réclamation impossible : virement au statut « {v.statut} ».")
        if any(r.virement_id == virement_id for r in self.db.reclamations_virement.values()):
            raise ValueError("Une réclamation est déjà ouverte sur ce virement.")
        num = self._numero("RV", self.db.reclamations_virement)
        self.db.reclamations_virement[num] = ReclamationVirement(id=num, virement_id=virement_id, motif=motif,
                                                                 date=h.AUJOURDHUI.isoformat())
        return _j({"reclamation_id": num, "motif": motif,
                "suite": "Réponse de la banque du bénéficiaire sous 15 jours ouvrables ; aucun remboursement garanti."})

    @is_tool(ToolType.WRITE)
    def annuler_virement(self, virement_id: str) -> str:
        """Annule un virement programmé, pas encore exécuté.

        Args:
            virement_id: Identifiant du virement.
        """
        if virement_id not in self.db.virements:
            raise ValueError(f"Virement introuvable : {virement_id}")
        v = self.db.virements[virement_id]
        if v.statut != "programme":
            raise ValueError(f"Annulation impossible : virement au statut « {v.statut} ».")
        v.statut = "annule"
        return _j({"virement_id": virement_id, "statut": "annule"})

    @is_tool(ToolType.WRITE)
    def creer_plan_credit(self, credit_id: str, type: Literal["report", "etalement"], nb_mois: int) -> str:
        """Crée un plan d'aménagement d'un crédit et calcule le nouvel échéancier.

        "report" : les nb_mois prochaines mensualités sont reportées en fin de crédit.
        "etalement" : les impayés sont répartis sur les nb_mois prochaines mensualités.

        Args:
            credit_id: Identifiant du crédit.
            type: Report de mensualités ou étalement des impayés.
            nb_mois: Nombre de mois.
        """
        type = _choix(type, ["report", "etalement"], "type")
        n = int(nb_mois)
        if credit_id not in self.db.credits:
            raise ValueError(f"Crédit introuvable : {credit_id}")
        c = self.db.credits[credit_id]
        if n < 1:
            raise ValueError("nb_mois invalide.")
        prochaine = h.lire(c.prochaine_echeance)
        if type == "report":
            mensualite, reprise = c.mensualite, h.ajouter_mois(prochaine, n)
            fin = h.ajouter_mois(h.lire(c.date_fin), n)
        else:
            if c.montant_impayes <= 0:
                raise ValueError("Aucun impayé à étaler sur ce crédit.")
            mensualite, reprise, fin = round(c.mensualite + c.montant_impayes / n, 2), prochaine, h.lire(c.date_fin)
        num = self._numero("PC", self.db.plans_credit)
        plan = PlanCredit(id=num, credit_id=credit_id, type=type, nb_mois=n, date=h.AUJOURDHUI.isoformat(),
                          nouvelle_mensualite=mensualite, reprise_prelevements=reprise.isoformat(),
                          nouvelle_date_fin=fin.isoformat())
        self.db.plans_credit[num] = plan
        c.amenagements.append(Amenagement(date=h.AUJOURDHUI.isoformat(), type=type, nb_mois=n))
        return _j(plan.model_dump())

    @is_tool(ToolType.WRITE)
    def ouvrir_dossier_fraude(self, carte_id: str, operation_ids: list[str]) -> str:
        """Ouvre un dossier de fraude pour des opérations de carte non autorisées, et programme leur remboursement.

        Remboursement au plus tard à la fin du premier jour ouvrable suivant (CMF L133-18).

        Args:
            carte_id: Identifiant de la carte.
            operation_ids: Toutes les opérations que le client déclare ne pas avoir faites (OP-...), en un seul dossier.
        """
        k = self._carte(carte_id)
        if isinstance(operation_ids, str):
            operation_ids = [x.strip() for x in operation_ids.split(",")]
        ids = sorted(set(operation_ids))
        if not ids:
            raise ValueError("Aucune opération.")
        self._garde(ids)
        deja = {i for d in self.db.dossiers_fraude.values() for i in d.operations}
        for i in ids:
            o = self.db.operations.get(i)
            if o is None or o.carte_id != carte_id:
                raise ValueError(f"Opération {i} introuvable sur cette carte.")
            if i in deja:
                raise ValueError(f"Opération {i} déjà dans un dossier de fraude.")
        total = round(sum(self.db.operations[i].montant for i in ids), 2)
        num = self._numero("DF", self.db.dossiers_fraude)
        date_remb = h.ajouter_jours_ouvrables(h.AUJOURDHUI, 1).isoformat()
        self.db.dossiers_fraude[num] = DossierFraude(id=num, carte_id=k.id, operations=ids, montant_rembourse=total,
                                                     date_remboursement=date_remb)
        for a in self.db.alertes.values():
            if a.operation_id in ids and a.statut == "ouverte":
                a.statut = "fraude_declaree"
        return _j({"dossier_id": num, "operations": ids, "montant_rembourse": total, "date_remboursement": date_remb})

    @is_tool(ToolType.WRITE)
    def ouvrir_contestation(self, operation_id: str,
                            motif: Literal["non_recu", "doublon", "abonnement_resilie", "montant_incorrect"],
                            montant_conteste: float,
                            credit_provisoire: bool) -> str:
        """Ouvre une contestation auprès du commerçant (litige), sans toucher à la carte.

        Args:
            operation_id: L'opération contestée (OP-...).
            motif: Motif du litige.
            montant_conteste: Montant contesté, en euros.
            credit_provisoire: true pour recréditer tout de suite le montant contesté (seulement s'il est de 150 € ou moins).
        """
        motif = _choix(motif, ["non_recu", "doublon", "abonnement_resilie", "montant_incorrect"], "motif")
        if operation_id not in self.db.operations:
            raise ValueError(f"Opération introuvable : {operation_id}")
        if any(c.operation_id == operation_id for c in self.db.contestations.values()):
            raise ValueError("Cette opération est déjà contestée.")
        montant = _montant(montant_conteste)
        o = self.db.operations[operation_id]
        if montant <= 0 or montant > o.montant:
            raise ValueError(f"Montant contesté invalide (opération de {o.montant:.2f} €).")
        if isinstance(credit_provisoire, str):
            credit_provisoire = credit_provisoire.strip().lower() in ("true", "oui", "1")
        num = self._numero("CT", self.db.contestations)
        reponse = h.ajouter_jours_ouvrables(h.AUJOURDHUI, DELAI_REPONSE_CONTESTATION_JO).isoformat()
        self.db.contestations[num] = Contestation(id=num, operation_id=operation_id, motif=motif,
                                                  montant_conteste=montant, credit_provisoire=bool(credit_provisoire),
                                                  date_reponse_max=reponse)
        return _j({"contestation_id": num, "montant_conteste": montant, "credit_provisoire": bool(credit_provisoire),
                "date_reponse_max": reponse})

    @is_tool(ToolType.WRITE)
    def transferer_conseiller(self, client_id: str, motif: str) -> str:
        """Transfère la conversation à un conseiller humain, avec un résumé de la situation.

        Args:
            client_id: Numéro client.
            motif: Résumé en une phrase pour le conseiller.
        """
        self._client(client_id)
        num = self._numero("TR", self.db.transferts)
        self.db.transferts[num] = Transfert(id=num, client_id=str(client_id), motif=str(motif),
                                            date=h.AUJOURDHUI.isoformat())
        return _j({"transfert_id": num, "suite": "Un conseiller reprend la conversation dans les 2 heures ouvrées."})


# ---------------------------------------------------------------- variantes à signature changée
MOTIFS = ["carte", "virement", "plafond", "fraude", "credit", "litige"]


class _AvecFiltres(OutilsBanque):
    """Variante `court` : `lister_operations` prend deux filtres optionnels (spécification d'E3, 2.11 (2) B)."""

    @is_tool(ToolType.READ)
    def lister_operations(self, compte_id: str, depuis: Optional[str] = None, montant: Optional[float] = None,
                          libelle_contient: Optional[str] = None) -> str:
        """Opérations d'un compte, de la plus récente à la plus ancienne (45 derniers jours par défaut), 15 au plus.

        Args:
            compte_id: Identifiant du compte (CPT-...).
            depuis: Date de début (JJ/MM/AAAA), pour remonter plus loin.
            montant: Ne garder que les opérations de ce montant, en euros (à 0,01 € près).
            libelle_contient: Ne garder que les opérations dont le libellé contient ce texte (sans casse).
        """
        return self._lister_operations(compte_id, depuis, montant, libelle_contient)


class _AvecMotif(OutilsBanque):
    """Variante `calcule` : `verifier_identite` prend le motif de la demande ; si l'identité est vérifiée,
    l'exécuteur du banc enchaîne la fiche et la lecture du motif (environnement.brancher_variante)."""

    @is_tool(ToolType.READ)
    def verifier_identite(self, client_id: str, date_naissance: str, code_postal: str,
                          motif: Optional[str] = None) -> str:
        """Vérifie l'identité du client avec sa date de naissance et le code postal de son adresse enregistrée.

        Si vous donnez le motif de la demande et que l'identité est vérifiée, la fiche du client et la lecture
        utile au motif vous sont rendues aussitôt (opérations, virements, carte ou crédit, s'il n'y en a qu'un).

        Args:
            client_id: Numéro client (8 chiffres), donné par la session.
            date_naissance: Date de naissance dite par le client (JJ/MM/AAAA).
            code_postal: Code postal dit par le client.
            motif: Motif de la demande : carte, virement, plafond, fraude, credit ou litige (facultatif).

        Returns:
            identite_verifiee à true si les deux réponses sont exactes.
        """
        if motif not in (None, ""):
            _choix(motif, MOTIFS, "motif")
        return OutilsBanque.verifier_identite(self, client_id, date_naissance, code_postal)


    @is_tool(ToolType.WRITE)
    def ouvrir_contestation(self, operation_id: str,
                            motif: Literal["non_recu", "doublon", "abonnement_resilie", "montant_incorrect"],
                            montant_conteste: float,
                            credit_provisoire: Optional[bool] = None) -> str:
        """Ouvre une contestation auprès du commerçant (litige), sans toucher à la carte.

        Le crédit provisoire suit la règle des 150 € sur le montant contesté : laissez credit_provisoire vide,
        le système l'applique (recrédité tout de suite si le montant contesté est de 150 € ou moins, sinon non).

        Args:
            operation_id: L'opération contestée (OP-...).
            motif: Motif du litige.
            montant_conteste: Montant contesté, en euros (la différence pour un montant incorrect).
            credit_provisoire: À laisser vide : la règle des 150 € est appliquée par le système.
        """
        # Variante `calcule` (marches4, W3 « montant ») : le seuil de la section 8.4 porte sur le seul montant contesté,
        # sans aucune appréciation ; le code le calcule. Une valeur donnée par l'agent reste prise telle quelle (notée).
        if credit_provisoire is None or credit_provisoire == "":
            credit_provisoire = _montant(montant_conteste) <= 150
        return OutilsBanque.ouvrir_contestation(self, operation_id, motif, montant_conteste, credit_provisoire)


class _AvecFiltresEtMotif(_AvecFiltres, _AvecMotif):
    pass


# Variante `rigueur` (variante.py, 16/11) : des descriptions d'arguments précisées, tirées du règlement, là où elles
# prêtent à confusion (banc/analyse-26b : le 26B donnait la hausse au lieu du nouveau plafond à `modifier_plafond`,
# refusé, puis transférait). Seule la description vue par le modèle change : signature, contrôles et sorties identiques.
PRECISIONS_RIGUEUR = {
    ("modifier_plafond", "montant"): "Nouveau plafond total, en euros (le plafond normal plus la hausse, pas la hausse seule), "
                                     "au plus le maximum de la gamme.",
    ("modifier_plafond", "duree_jours"): "Durée de la hausse, en jours : 30 au plus, 30 si le client ne précise pas.",
    ("ouvrir_contestation", "montant_conteste"): "Montant contesté, en euros : toute l'opération, sauf pour un montant "
                                                 "incorrect (seulement la différence avec le montant convenu).",
    ("ouvrir_dossier_fraude", "operation_ids"): "Exactement les opérations que le client a désignées comme non faites "
                                                "par lui (OP-...), toutes en un seul dossier.",
    ("creer_plan_credit", "nb_mois"): "Nombre de mois choisi par le client : report de 1 à 3, étalement de 2 à 6.",
    ("consulter_operation", "operation_id"): "Opération à détailler (OP-...). Obligatoire pour toute opération que le "
                                             "client ne reconnaît pas ou conteste : le libellé du relevé n'est pas le "
                                             "commerçant réel.",
}


def _preciser(doc: str, arg: str, texte: str) -> str:
    """Remplace la description de l'argument `arg` dans la section Args d'un docstring (une seule ligne)."""
    nouveau, n = re.subn(rf"^(\s+{arg}): .*$", lambda m: f"{m.group(1)}: {texte}", doc, count=1, flags=re.M)
    if n != 1:
        raise AssertionError(f"argument {arg!r} absent du docstring")
    return nouveau


def _avec_rigueur(base: type) -> type:
    """La classe `base` avec les descriptions de PRECISIONS_RIGUEUR : chaque outil visé est redéclaré par une
    enveloppe qui appelle celui de `base` (même signature, lue par τ² à travers `__wrapped__`), docstring précisé.
    Classe nommée dans le module, pour qu'elle passe d'un processus à l'autre."""
    attrs = {}
    for outil in dict.fromkeys(o for o, _ in PRECISIONS_RIGUEUR):
        f0 = getattr(base, outil)

        def f(self, *a, _f0=f0, **k):
            return _f0(self, *a, **k)
        functools.update_wrapper(f, f0)
        doc = f0.__doc__
        for (o, arg), texte in PRECISIONS_RIGUEUR.items():
            if o == outil:
                doc = _preciser(doc, arg, texte)
        f.__doc__ = doc
        attrs[outil] = f
    nom_classe = base.__name__.lstrip("_") + "Rigueur"
    cls = type(base)(nom_classe, (base,), dict(attrs, __module__=__name__, __qualname__=nom_classe))
    globals()[nom_classe] = cls
    return cls


_RIGUEUR = {c: _avec_rigueur(c) for c in (OutilsBanque, _AvecFiltres, _AvecMotif, _AvecFiltresEtMotif)}


def classe_outils(v: Optional[frozenset] = None) -> type:
    """La classe d'outils de la variante : OutilsBanque (référence) tant que `court`, `calcule` et `rigueur` sont éteints."""
    v = variante() if v is None else v
    base = {(False, False): OutilsBanque, (True, False): _AvecFiltres, (False, True): _AvecMotif,
            (True, True): _AvecFiltresEtMotif}[("court" in v, "calcule" in v)]
    return _RIGUEUR[base] if "rigueur" in v else base
