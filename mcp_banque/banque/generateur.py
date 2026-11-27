"""Le générateur de clients uniques (B2) : d'un profil de gabarit et d'une graine, une base complète.

Tout ce qui est propre à la conversation est tiré : identité, adresse, numéros (client, compte, IBAN, carte,
opérations, dossiers), commerçants, montants et dates dans les bornes du gabarit, opérations de fond.
Même graine, même base ; graine différente, presque tout diffère (il y a ~10⁶ combinaisons de noms seuls).

Spécification d'une valeur dans un profil :
  [a, b]        tirage uniforme (entier si a et b sont entiers, sinon arrondi au centime)
  nombre/texte  valeur fixe
  "= expr"      expression Python sur les objets déjà tirés (ex. "= O1.montant", "= O1.jours + 1") ;
                `ici` désigne l'objet en cours de tirage (ex. "resiliation_jours": "= ici.jours - 20")
Tout champ `xxx_jours` (décalage en jours depuis aujourd'hui) donne aussi le champ date `xxx`.
"""
import random
import string
from datetime import timedelta
from types import SimpleNamespace

from mcp_banque.banque import horloge as h

PRENOMS_F = ["Claire", "Sophie", "Nadia", "Camille", "Julie", "Inès", "Léa", "Manon", "Sarah", "Émilie", "Aïcha",
             "Chloé", "Laura", "Pauline", "Marion", "Céline", "Yasmine", "Hélène", "Anne", "Lucie", "Agathe", "Fatou",
             "Margaux", "Élodie", "Nathalie", "Isabelle", "Sandrine", "Mélanie", "Louise", "Jeanne", "Zoé", "Amina",
             "Valérie", "Corinne", "Rachida", "Mathilde", "Océane", "Justine", "Audrey", "Delphine"]
PRENOMS_M = ["Thomas", "Nicolas", "Julien", "Karim", "Antoine", "Mehdi", "Lucas", "Hugo", "Maxime", "Pierre", "Yanis",
             "Romain", "Alexandre", "Sébastien", "Olivier", "Mamadou", "François", "Vincent", "Damien", "Paul",
             "Bruno", "Rachid", "Jérôme", "Fabien", "Arnaud", "Cédric", "Mathieu", "Loïc", "Samir", "Bastien",
             "Guillaume", "Adrien", "Kevin", "Florian", "Benoît", "Youssef", "Léo", "Gabriel", "Christophe", "Éric"]
NOMS = ["Martin", "Bernard", "Dubois", "Durand", "Lefebvre", "Moreau", "Laurent", "Simon", "Michel", "Garcia",
        "Roux", "Fontaine", "Chevalier", "Robin", "Gauthier", "Morel", "Girard", "André", "Mercier", "Blanc",
        "Guérin", "Boyer", "Garnier", "Faure", "Rousseau", "Lambert", "Bonnet", "François", "Martinez", "Legrand",
        "Benali", "Haddad", "Nguyen", "Traoré", "Diallo", "Lopez", "Perrin", "Clément", "Morin", "Nicolas",
        "Brunet", "Barbier", "Leroy", "Renard", "Schmitt", "Colin", "Vidal", "Caron", "Picard", "Roger",
        "Masson", "Marchand", "Dufour", "Blanchard", "Meunier", "Brun", "Joly", "Lucas", "Huet", "Rolland",
        "Aubert", "Lemoine", "Carpentier", "Dumas", "Charpentier", "Benoît", "Collet", "Kaci", "Mendes", "Ferreira"]
VILLES = [("75011", "Paris"), ("75015", "Paris"), ("69003", "Lyon"), ("13006", "Marseille"), ("31000", "Toulouse"),
          ("33000", "Bordeaux"), ("59000", "Lille"), ("44000", "Nantes"), ("67000", "Strasbourg"), ("34000", "Montpellier"),
          ("35000", "Rennes"), ("06000", "Nice"), ("38000", "Grenoble"), ("21000", "Dijon"), ("49000", "Angers"),
          ("37000", "Tours"), ("63000", "Clermont-Ferrand"), ("76000", "Rouen"), ("51100", "Reims"), ("29200", "Brest"),
          ("87000", "Limoges"), ("80000", "Amiens"), ("57000", "Metz"), ("64000", "Pau"), ("72000", "Le Mans"),
          ("92100", "Boulogne-Billancourt"), ("93100", "Montreuil"), ("94300", "Vincennes"), ("78000", "Versailles"),
          ("45000", "Orléans"), ("25000", "Besançon"), ("66000", "Perpignan"), ("74000", "Annecy"), ("17000", "La Rochelle")]
VOIES = ["rue", "avenue", "boulevard", "impasse", "allée", "place", "chemin"]
NOMS_VOIES = ["des Lilas", "Victor-Hugo", "Jean-Jaurès", "de la République", "Pasteur", "des Écoles", "du Moulin",
              "de la Gare", "Gambetta", "des Tilleuls", "Voltaire", "du Port", "des Acacias", "Émile-Zola",
              "de la Liberté", "des Peupliers", "Saint-Michel", "du Château", "des Vignes", "Jules-Ferry"]

# Commerçants fictifs par catégorie : (nom commercial, ville, site). La raison sociale et le libellé sont tirés.
COMMERCANTS = {
    "supermarche": [("Marché Frais", None), ("Cabas Express", None), ("Épicerie Lune", None), ("Panier Vert", None),
                    ("Halle Primeur", None), ("Super Colibri", None)],
    "boulangerie": [("Au Pain Doré", None), ("Fournil des Halles", None), ("La Mie Câline d'Or", None),
                    ("Boulangerie Ondine", None)],
    "carburant": [("Station Azur", None), ("Relais Carbu Est", None), ("Énergie Route", None)],
    "pharmacie": [("Pharmacie du Square", None), ("Pharmacie Hermine", None), ("Pharmacie des Arcades", None)],
    "restaurant": [("Bistrot Céleste", None), ("Le Comptoir Sauvage", None), ("Ramen Kumo", None), ("Pizzeria Bella Onda", None),
                   ("Café des Augustins", None), ("Le Petit Zinc", None)],
    "mode_en_ligne": [("Lumen Mode", "lumen-mode.fr"), ("Tissage & Co", "tissage-co.fr"), ("Atelier Brume", "atelier-brume.com"),
                      ("Garde-Robe Nova", "garderobe-nova.fr"), ("Ligne Sable", "lignesable.fr")],
    "electronique": [("Pixel Comptoir", "pixelcomptoir.fr"), ("Volta High-Tech", "volta-hightech.com"),
                     ("Ondes & Circuits", "ondes-circuits.fr"), ("Numéria", "numeria.fr")],
    "maison": [("Maison du Jardin Vert", "maisondujardinvert.fr"), ("Déco Sillage", "decosillage.fr"),
               ("Bricol'Atelier", "bricolatelier.fr"), ("Linge & Lin", "linge-et-lin.fr")],
    "abonnement": [("StreamOcéan", "streamocean.tv"), ("Musibox", "musibox.fr"), ("FitPulse Club", "fitpulse.club"),
                   ("Lectoria Premium", "lectoria.fr"), ("CinéNuage", "cinenuage.fr")],
    "voyage": [("Rail Horizon", "railhorizon.fr"), ("Hôtel des Cimes", "hoteldescimes.com"), ("AéroLibre", "aerolibre.eu"),
               ("Gîtes Évasion", "gites-evasion.fr")],
    "jeux_en_ligne": [("LuckySpin Arena", "luckyspin-arena.com"), ("Pari Express Malta", "pariexpress.mt"),
                      ("CryptoVault Pay", "cryptovaultpay.io"), ("GiftCard Planet", "giftcardplanet.net")],
    "sport": [("Grimpe Bloc", "grimpebloc.fr"), ("Vélo Rapide", "velorapide.fr"), ("Piscine Aqualune", None)],
}
FORMES = ["SAS", "SARL", "SA", "EURL"]
INTERMEDIAIRES = ["PAYVITE *", "ENCAISSO*", "PYMT*", "CBPAY *"]
PAYS_ETRANGERS = [("Malte", "MT"), ("Chypre", "CY"), ("Lituanie", "LT"), ("Royaume-Uni", "GB"), ("Estonie", "EE")]
GAMMES = {"classic": (2000, 500, 4000, 1000), "premier": (4000, 1000, 8000, 2000), "infinite": (8000, 1500, 15000, 3000)}


def plafonds_gamme(gamme: str) -> dict:
    p, r, mp, mr = GAMMES[gamme]
    return {"plafond_paiement": float(p), "plafond_retrait": float(r), "max_paiement": float(mp), "max_retrait": float(mr)}


def _cle_rib(banque: str, guichet: str, compte: str) -> str:
    return f"{97 - (89 * int(banque) + 15 * int(guichet) + 3 * int(compte)) % 97:02d}"


def _iban(pays: str, bban: str) -> str:
    conv = "".join(str(int(c, 36)) for c in bban + pays) + "00"
    return f"{pays}{98 - int(conv) % 97:02d}{bban}"


def iban_fr(rng: random.Random, banque: str = None) -> str:
    banque = banque or f"{rng.randint(10000, 49999)}"
    guichet, compte = f"{rng.randint(0, 99999):05d}", f"{rng.randint(0, 10**11 - 1):011d}"
    return _iban("FR", banque + guichet + compte + _cle_rib(banque, guichet, compte))


def iban_etranger(rng: random.Random) -> str:
    pays = rng.choice(["DE", "ES", "BE", "IT", "NL"])
    longueur = {"DE": 18, "ES": 20, "BE": 12, "IT": 23, "NL": 14}[pays]
    if pays == "IT":
        bban = rng.choice(string.ascii_uppercase) + "".join(rng.choice(string.digits) for _ in range(22))
    elif pays == "NL":
        bban = "".join(rng.choice(string.ascii_uppercase) for _ in range(4)) + "".join(rng.choice(string.digits) for _ in range(10))
    else:
        bban = "".join(rng.choice(string.digits) for _ in range(longueur))
    return _iban(pays, bban)


def formater_iban(iban: str) -> str:
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


class Tirage:
    """Les tirages d'une conversation : une seule source de hasard, la graine."""

    def __init__(self, graine: int, gabarit_id: str):
        self.rng = random.Random(f"{gabarit_id}#{graine}")
        self.vus: set[str] = set()

    def unique(self, fabrique) -> str:
        for _ in range(1000):
            v = fabrique()
            if v not in self.vus:
                self.vus.add(v)
                return v
        raise RuntimeError("tirage unique impossible")

    def chiffres(self, n: int) -> str:
        return "".join(self.rng.choice(string.digits) for _ in range(n))

    def valeur(self, spec, ns: dict):
        if isinstance(spec, list) and len(spec) == 2 and all(isinstance(x, (int, float)) for x in spec):
            a, b = spec
            if isinstance(a, int) and isinstance(b, int):
                return self.rng.randint(a, b)
            return round(self.rng.uniform(a, b), 2)
        if isinstance(spec, str) and spec.startswith("="):
            v = eval(spec[1:], {"__builtins__": {"round": round, "min": min, "max": max, "abs": abs}}, ns)  # noqa: S307
            return round(v, 2) if isinstance(v, float) else v
        return spec

    def commercant(self, categorie: str, style: str = "direct", pays_etranger: bool = False) -> dict:
        nom, site = self.rng.choice([c for c in COMMERCANTS[categorie] if c[0] not in self.vus] or COMMERCANTS[categorie])
        self.vus.add(nom)
        cp, ville = self.rng.choice(VILLES)
        pays = "France"
        if pays_etranger or categorie == "jeux_en_ligne":
            pays, code = self.rng.choice(PAYS_ETRANGERS)
            ville = {"MT": "La Valette", "CY": "Limassol", "LT": "Vilnius", "GB": "Londres", "EE": "Tallinn"}[code]
        mot = "".join(ch for ch in nom.upper() if ch.isalnum() or ch == " ").replace("  ", " ")
        if style == "intermediaire":
            # Le relevé ne montre qu'un intermédiaire de paiement et une abréviation peu lisible.
            abrev = "".join(w[:3] for w in mot.split()[:2])
            libelle = f"{self.rng.choice(INTERMEDIAIRES)}{abrev}{self.chiffres(4)}"
            raison = f"{self.rng.choice(FORMES)} {abrev.title()} Distribution"
        else:
            libelle = f"CB {mot[:18]} {ville.upper()[:10]}"
            raison = f"{self.rng.choice(FORMES)} {nom}"
        return {"raison_sociale": raison, "nom_commercial": nom, "ville": ville, "pays": pays, "site": site,
                "categorie": categorie, "_libelle": libelle}


def _date_jours(j: int) -> str:
    return (h.AUJOURDHUI + timedelta(days=int(j))).isoformat()


def generer(profil: dict, graine: int, gabarit_id: str) -> tuple[dict, dict]:
    """Rend (base, espace de noms). La base est le dict `agent_data` d'une BanqueDB ;
    l'espace de noms donne accès à chaque objet tiré par sa référence (client, C1, O1, V1, K1, A1...)."""
    t = Tirage(graine, gabarit_id)
    rng = t.rng
    ns: dict = {}

    civilite = profil.get("civilite") or rng.choice(["M.", "Mme"])
    prenom = rng.choice(PRENOMS_F if civilite == "Mme" else PRENOMS_M)
    nom = rng.choice(NOMS)
    cp, ville = rng.choice(VILLES)
    client_id = t.unique(lambda: str(rng.randint(10**7, 10**8 - 1)))
    naissance = h.AUJOURDHUI.replace(year=h.AUJOURDHUI.year - rng.randint(*profil.get("age", [22, 78]))) \
        - timedelta(days=rng.randint(0, 364))
    anciennete = t.valeur(profil.get("anciennete_mois", [24, 240]), ns)
    entree = h.ajouter_mois(h.AUJOURDHUI, -int(anciennete)) - timedelta(days=rng.randint(0, 20) if anciennete > 0 else 0)
    rue = f"{rng.randint(1, 148)} {rng.choice(VOIES)} {rng.choice(NOMS_VOIES)}"
    compte_id = t.unique(lambda: f"CPT-{t.chiffres(6)}")
    iban = iban_fr(rng, banque="30410")  # code banque fictif de la Banque Aubépine
    solde = t.valeur(profil.get("solde", [250.0, 4800.0]), ns)

    client = SimpleNamespace(id=client_id, civilite=civilite, prenom=prenom, nom=nom, date_naissance=naissance.isoformat(),
                             code_postal=cp, ville=ville, rue=rue, compte=compte_id, iban=iban, iban_lisible=formater_iban(iban),
                             anciennete_mois=int(anciennete), solde=solde)
    client.date_naissance_fr = h.date_fr(client.date_naissance)
    client.autre_code_postal = rng.choice([v for v, _ in VILLES if v != cp])
    ns["client"] = client
    ns["v"] = SimpleNamespace()
    for k, spec in (profil.get("valeurs") or {}).items():
        setattr(ns["v"], k, t.valeur(spec, ns))
    db = {
        "session": {"reference": f"S-{''.join(rng.choice('0123456789ABCDEF') for _ in range(8))}", "client_id": client_id,
                    "nom_affiche": f"{civilite} {prenom} {nom}", "canal": "chat de l'application mobile",
                    "debut": f"{h.AUJOURDHUI.isoformat()}T{rng.randint(9, 18):02d}:{rng.randint(0, 59):02d}"},
        "numero_base": rng.randint(100000, 899999),
        "clients": {client_id: {"id": client_id, "civilite": civilite, "prenom": prenom, "nom": nom,
                                "date_naissance": naissance.isoformat(),
                                "adresse": {"rue": rue, "code_postal": cp, "ville": ville},
                                "date_entree": entree.isoformat(), "banque_en_ligne": True,
                                "comptes": [compte_id], "cartes": [], "credits": []}},
        "comptes": {compte_id: {"id": compte_id, "client_id": client_id, "iban": iban, "solde": solde}},
        "cartes": {}, "operations": {}, "alertes": {}, "virements": {}, "credits": {},
    }

    # ---- cartes
    for spec in profil.get("cartes", [{"ref": "C1", "gamme": "classic"}]):
        cid = t.unique(lambda: f"CB-{t.chiffres(6)}")
        gamme = spec.get("gamme", "classic")
        pl = plafonds_gamme(gamme)
        carte = {"id": cid, "client_id": client_id, "compte_id": compte_id, "gamme": gamme,
                 "derniers_chiffres": t.unique(lambda: t.chiffres(4)),
                 "expiration": f"{rng.randint(1, 12):02d}/{rng.randint(27, 30)}",
                 "statut": spec.get("statut", "active"), "motif_blocage": spec.get("motif_blocage"),
                 "plafond_paiement": pl["plafond_paiement"], "plafond_retrait": pl["plafond_retrait"]}
        o = SimpleNamespace(id=cid, gamme=gamme, derniers_chiffres=carte["derniers_chiffres"], **pl)
        if spec.get("plafond_temporaire"):
            pt = spec["plafond_temporaire"]
            debut = int(t.valeur(pt["debut_jours"], ns))
            typ = pt.get("type", "paiement")
            montant = float(t.valeur(pt.get("montant", pl["max_" + typ]), ns))
            carte["plafond_temporaire"] = {"type": typ, "montant": montant, "debut": _date_jours(debut),
                                           "fin": _date_jours(debut + int(pt.get("duree", 30)))}
            o.plafond_temporaire_fin = carte["plafond_temporaire"]["fin"]
        db["cartes"][cid] = carte
        db["clients"][client_id]["cartes"].append(cid)
        ns[spec["ref"]] = o

    premiere_carte = next(iter(db["cartes"]))

    # ---- opérations de la tâche
    def champs(spec: dict, exclus: set) -> dict:
        sortie = {}
        for k, v in spec.items():
            if k in exclus:
                continue
            x = t.valeur(v, {**ns, "ici": SimpleNamespace(**sortie)})
            sortie[k] = x
            if k.endswith("_jours"):
                sortie[k[:-6]] = _date_jours(x)
        return sortie

    for spec in profil.get("operations", []):
        oid = t.unique(lambda: f"OP-{t.chiffres(7)}")
        if "copie_de" in spec:
            src = ns[spec["copie_de"]]
            com, libelle, categorie = src._commercant, src.libelle, src.categorie
        else:
            categorie = spec.get("commercant", "mode_en_ligne")
            com = t.commercant(categorie, spec.get("style", "direct"), spec.get("etranger", False))
            libelle = com.pop("_libelle")
        f = champs(spec, {"ref", "carte", "commercant", "style", "etranger", "copie_de", "canal", "statut"})
        jours = int(f.get("jours", -3))
        canal = spec.get("canal", "en_ligne" if com.get("site") else "puce")
        h_session = int(db["session"]["debut"][11:13])
        heure = (f"{rng.randint(max(0, h_session - 8), h_session - 1):02d}:{rng.randint(0, 59):02d}" if jours == 0
                 else f"{rng.randint(7, 22):02d}:{rng.randint(0, 59):02d}")
        carte_id = ns[spec["carte"]].id if spec.get("carte", "C1") else None
        db["operations"][oid] = {"id": oid, "compte_id": compte_id, "carte_id": carte_id, "date": _date_jours(jours),
                                 "heure": heure, "montant": float(f["montant"]), "libelle": libelle,
                                 "commercant": com, "canal": canal, "statut": spec.get("statut", "comptabilisee")}
        ns[spec["ref"]] = SimpleNamespace(**{**com, **f, "id": oid, "date": _date_jours(jours), "jours": jours,
                                             "heure": heure, "libelle": libelle, "categorie": categorie,
                                             "_commercant": com})

    # ---- opérations de fond (légitimes) : réalisme et longueur réaliste des listes
    for _ in range(int(t.valeur(profil.get("bruit", [5, 8]), ns))):
        oid = t.unique(lambda: f"OP-{t.chiffres(7)}")
        cat = rng.choice(["supermarche", "boulangerie", "carburant", "pharmacie", "restaurant"])
        com = t.commercant(cat)
        libelle = com.pop("_libelle")
        montant = round(rng.uniform(2.5, 25) if cat == "boulangerie" else rng.uniform(8, 140), 2)
        db["operations"][oid] = {"id": oid, "compte_id": compte_id, "carte_id": premiere_carte,
                                 "date": _date_jours(rng.randint(-40, -1)), "heure": f"{rng.randint(7, 21):02d}:{rng.randint(0, 59):02d}",
                                 "montant": montant, "libelle": libelle, "commercant": com,
                                 "canal": rng.choice(["puce", "sans_contact"]), "statut": "comptabilisee"}

    # ---- alertes
    for spec in profil.get("alertes", []):
        aid = t.unique(lambda: f"AL-{t.chiffres(6)}")
        op = ns[spec["operation"]]
        db["alertes"][aid] = {"id": aid, "carte_id": ns[spec.get("carte", "C1")].id, "operation_id": op.id,
                              "date": op.date, "statut": "ouverte"}
        ns[spec["ref"]] = SimpleNamespace(id=aid)

    # ---- virements
    for spec in profil.get("virements", []):
        vid = t.unique(lambda: f"VIR-{t.chiffres(7)}")
        f = champs(spec, {"ref", "type", "statut", "beneficiaire", "motif_rejet", "etranger"})
        if spec.get("beneficiaire", "particulier") == "particulier":
            benef = f"{rng.choice(PRENOMS_F + PRENOMS_M)} {rng.choice(NOMS)}"
        else:
            benef = f"{rng.choice(FORMES)} {rng.choice(['Atelier', 'Cabinet', 'Garage', 'Studio', 'Agence'])} {rng.choice(NOMS)}"
        iban_b = iban_etranger(rng) if spec.get("etranger") else iban_fr(rng)
        ordre = int(f.get("ordre_jours", -3))
        execution = int(f.get("execution_jours", ordre))
        if spec.get("type", "sepa") == "sepa":
            # un virement SEPA s'exécute un jour ouvrable : on recule (passé) ou on avance (futur) jusqu'au plus proche
            pas = 1 if execution > 0 else -1
            while not h.ouvrable(h.AUJOURDHUI + timedelta(days=execution)):
                execution += pas
            ordre = min(ordre, execution)
        v = {"id": vid, "compte_id": compte_id, "type": spec.get("type", "sepa"), "beneficiaire": benef,
             "iban_beneficiaire": iban_b, "montant": float(f["montant"]), "date_ordre": _date_jours(ordre),
             "date_execution": _date_jours(execution), "statut": spec.get("statut", "execute"),
             "motif_rejet": spec.get("motif_rejet"),
             "date_retour_fonds": _date_jours(f["retour_jours"]) if "retour_jours" in f else None,
             "reference": f"{rng.choice(['Loyer', 'Remboursement', 'Facture', 'Cadeau', 'Acompte', 'Participation'])} {rng.randint(1, 99)}"}
        db["virements"][vid] = v
        if v["type"] == "instantane":
            arrivee = v["date_execution"]
        else:
            arrivee = h.ajouter_jours_ouvrables(h.lire(v["date_execution"]), 1).isoformat()
        ns[spec["ref"]] = SimpleNamespace(**{**f, **{k: v[k] for k in v if k != "compte_id"},
                                             "iban_lisible": formater_iban(iban_b), "arrivee_max": arrivee,
                                             "execution_jours": execution, "ordre_jours": ordre})

    # ---- crédits
    for spec in profil.get("credits", []):
        kid = t.unique(lambda: f"PR-{t.chiffres(7)}")
        f = champs(spec, {"ref", "objet", "statut", "amenagements"})
        debut = h.ajouter_mois(h.AUJOURDHUI.replace(day=5), int(f.get("debut_mois", -18)))
        fin = h.ajouter_mois(debut, int(f.get("duree_mois", 60)))
        prochaine = h.AUJOURDHUI.replace(day=5)
        prochaine = h.ajouter_mois(prochaine, 1) if prochaine <= h.AUJOURDHUI else prochaine
        impayes = int(f.get("impayes", 0))
        mensualite = float(f["mensualite"])
        amenagements = [{"date": h.ajouter_mois(h.AUJOURDHUI, int(a["mois"])).isoformat(), "type": a["type"],
                         "nb_mois": a["nb_mois"]} for a in spec.get("amenagements", [])]
        statut = spec.get("statut", "retard" if impayes else "normal")
        k = {"id": kid, "client_id": client_id, "compte_id": compte_id, "objet": spec.get("objet", "Prêt personnel"),
             "capital_initial": float(f.get("capital", 10000)), "mensualite": mensualite,
             "date_debut": debut.isoformat(), "date_fin": fin.isoformat(), "prochaine_echeance": prochaine.isoformat(),
             "impayes": impayes, "montant_impayes": round(impayes * mensualite, 2), "statut": statut,
             "amenagements": amenagements}
        db["credits"][kid] = k
        db["clients"][client_id]["credits"].append(kid)
        ns[spec["ref"]] = SimpleNamespace(**{x: k[x] for x in k if x not in ("client_id", "amenagements")})
    return db, ns
