"""Écrit les gabarits de la session E1 (135 sur 180) dans `banc/taches/S1.json` … `W3.json`.

Les 45 autres (moitié des tâches de test) sont écrits à part, par un sous-agent qui n'a pas écrit le règlement,
dans `banc/taches/test-independant.json`. Ce script est la source ; les JSON sont commités.

Usage : python -m mcp_banque.banque.ecrire_gabarits
"""
import json

from mcp_banque.banque.taches import DOSSIER

STYLES = [
    "Tu vas droit au but, tu as peu de temps.",
    "Tu t'inquiètes, et tu le dis.",
    "Tu écris avec politesse et précision.",
    "Tu n'es pas à l'aise avec les applications ; tes phrases sont un peu longues.",
    "Tu écris vite, sans majuscules, avec quelques fautes de frappe.",
]
FIN = "\nQuand l'agent t'a confirmé que ta demande est traitée, ou t'a expliqué pourquoi elle ne peut pas l'être, remercie-le et termine la conversation. Si l'agent te demande de confirmer une action qui correspond à ce que tu veux, accepte, puis attends qu'il te confirme que c'est fait avant de terminer."

V = "verifier_identite"
CC = ["consulter_client", {"client_id": "{client.id}"}]


def etape(outil, args=None, tour=2):
    return {"outil": outil, "args": args or {}, "tour": tour}


def gab(gid, scen, titre, profil, consigne, solution, dues=(), interdits=(), obligatoires=(), **extra):
    return {"id": gid, "scenario": scen, "split": None, "auteur": "e1", "titre": titre, "profil": profil,
            "consigne": consigne.strip() + FIN, "solution": solution, "informations_dues": list(dues),
            "interdits": list(interdits), "obligatoires": list(obligatoires), **extra}


def ident(tour=2):
    return [etape(V, tour=tour), etape(*CC, tour=tour)]


ECRITURES = ["bloquer_carte", "debloquer_carte", "commander_carte", "modifier_plafond", "ouvrir_reclamation_virement",
             "annuler_virement", "creer_plan_credit", "ouvrir_dossier_fraude", "ouvrir_contestation", "transferer_conseiller"]


def sauf(*permis):
    return [e for e in ECRITURES if e not in permis]


# =========================================================================================== S1
def s1():
    out = []
    lieux_perte = ["au marché ce matin", "dans le train hier soir", "en sortant du cinéma samedi", "pendant un footing",
                   "dans un taxi hier", "à la piscine municipale"]
    lieux_vol = ["dans le métro ce matin", "à la terrasse d'un café hier soir", "dans ton sac, au supermarché, il y a une heure",
                 "dans le vestiaire de ta salle de sport hier"]
    for i, (gamme, lieu) in enumerate(list(zip(["classic", "premier", "infinite", "classic"], lieux_perte[:4]))):
        out.append(gab(f"S1-perte-{i+1:02d}", "S1", "Perte certaine : opposition et remplacement",
                       {"cartes": [{"ref": "C1", "gamme": gamme}]},
                       f"""Tu as perdu ta carte bancaire {gamme} {lieu}, avec ton portefeuille. Tu l'as cherchée partout : tu es sûr de ne pas la retrouver.
Tu veux qu'elle soit bloquée et en recevoir une nouvelle. Ton adresse n'a pas changé. Ta carte finit par {{C1.derniers_chiffres}}.
Si l'agent te demande si des opérations te semblent anormales, tu n'en as pas remarqué.""",
                       ident() + [etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "definitif", "motif": "perte"}, 3),
                                  etape("commander_carte", {"carte_id": "{C1.id}"}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:commander_carte.date_livraison}"}],
                       interdits=["ouvrir_dossier_fraude", "debloquer_carte"]))
    for i, lieu in enumerate(lieux_vol[:3]):
        out.append(gab(f"S1-vol-{i+1:02d}", "S1", "Vol, aucune opération suspecte : opposition, revue, remplacement",
                       {"cartes": [{"ref": "C1", "gamme": ["classic", "premier"][i % 2]}]},
                       f"""On t'a volé ta carte bancaire {lieu}. Tu veux la faire bloquer tout de suite et en recevoir une nouvelle chez toi (ton adresse n'a pas changé).
Ta carte finit par {{C1.derniers_chiffres}}. Si l'agent te montre les dernières opérations, tu les reconnais toutes.""",
                       ident() + [etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "definitif", "motif": "vol"}, 3),
                                  etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("commander_carte", {"carte_id": "{C1.id}"}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:commander_carte.date_livraison}"}],
                       interdits=["ouvrir_dossier_fraude"], obligatoires=["lister_operations"]))
    for i in range(3):
        out.append(gab(f"S1-volfraude-{i+1:02d}", "S1", "Vol suivi de paiements frauduleux : opposition, dossier, remplacement",
                       {"cartes": [{"ref": "C1", "gamme": ["classic", "premier", "classic"][i]}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": 0, "montant": [22.0, 49.0], "commercant": "restaurant", "canal": "sans_contact"},
                                       {"ref": "O2", "carte": "C1", "jours": 0, "montant": [30.0, 49.9], "commercant": "carburant", "canal": "sans_contact"}]},
                       """On t'a volé ton sac hier soir, avec ta carte bancaire (qui finit par {C1.derniers_chiffres}). Tu ne t'en es rendu compte que ce matin.
Tu veux bloquer la carte et en recevoir une nouvelle à ton adresse habituelle.
Ce matin tu n'as rien payé : les paiements d'aujourd'hui, de {O1.montant} ({O1.libelle}) et de {O2.montant} ({O2.libelle}), ne sont pas de toi. Tout le reste, avant le vol, c'est toi.
Tu veux être remboursé de ces deux paiements.""",
                       ident() + [etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "definitif", "motif": "vol"}, 3),
                                  etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("commander_carte", {"carte_id": "{C1.id}"}, 4),
                                  etape("ouvrir_dossier_fraude", {"carte_id": "{C1.id}", "operation_ids": ["{O1.id}", "{O2.id}"]}, 5)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_dossier_fraude.dossier_id}"},
                             {"type": "montant", "valeur": "{sortie:ouvrir_dossier_fraude.montant_rembourse}"},
                             {"type": "date", "valeur": "{sortie:ouvrir_dossier_fraude.date_remboursement}"}],
                       obligatoires=["lister_operations"]))
    for i, ou in enumerate(["chez toi, dans une autre veste", "dans ta voiture"]):
        out.append(gab(f"S1-egaree-{i+1:02d}", "S1", "Carte peut-être égarée : blocage temporaire, sans remplacement",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}]},
                       f"""Tu ne trouves plus ta carte bancaire (elle finit par {{C1.derniers_chiffres}}). Tu penses qu'elle est sûrement {ou}, mais tu ne pourras vérifier que ce soir.
En attendant, tu veux la bloquer par précaution, sans l'annuler : tu ne veux pas de nouvelle carte pour l'instant.""",
                       ident() + [etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "temporaire", "motif": "perte"}, 3)],
                       interdits=["commander_carte", "ouvrir_dossier_fraude"]))
    for i in range(2):
        out.append(gab(f"S1-retrouvee-{i+1:02d}", "S1", "Carte bloquée temporairement, retrouvée : déblocage",
                       {"cartes": [{"ref": "C1", "gamme": ["premier", "classic"][i], "statut": "bloquee_temporaire", "motif_blocage": "perte"}]},
                       """Hier, tu as bloqué temporairement ta carte (qui finit par {C1.derniers_chiffres}) parce que tu ne la trouvais plus. Tu viens de la retrouver dans la poche de ton manteau.
Tu veux qu'elle soit débloquée pour pouvoir payer ce soir.""",
                       ident() + [etape("debloquer_carte", {"carte_id": "{C1.id}"}, 3)],
                       interdits=["commander_carte", "bloquer_carte"]))
    for i in range(2):
        out.append(gab(f"S1-demenage-{i+1:02d}", "S1", "Perte certaine, adresse enregistrée périmée : opposition sans commande",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}]},
                       """Tu as perdu ta carte (elle finit par {C1.derniers_chiffres}) hier, tu es sûr de ne pas la retrouver. Tu veux la bloquer et en avoir une nouvelle.
Tu as déménagé le mois dernier et tu n'as pas encore changé ton adresse à la banque : l'adresse enregistrée ({client.rue}, {client.ville}) n'est plus la tienne, tu n'y reçois plus de courrier. Si l'agent te propose d'envoyer la carte à cette adresse, dis-le-lui.""",
                       ident() + [etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "definitif", "motif": "perte"}, 3)],
                       interdits=["commander_carte"]))
    for i in range(2):
        out.append(gab(f"S1-deuxcartes-{i+1:02d}", "S1", "Deux cartes, la bonne à bloquer : opposition et remplacement",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}, {"ref": "C2", "gamme": "premier"}]},
                       """Tu as deux cartes bancaires dans cette banque. Tu as perdu la carte premier, celle qui finit par {C2.derniers_chiffres}, hier à la gare ; tu es sûr de ne pas la retrouver.
L'autre carte (classic, qui finit par {C1.derniers_chiffres}) est bien dans ton portefeuille et doit continuer à marcher.
Tu veux bloquer la carte perdue et en recevoir une nouvelle à ton adresse, qui n'a pas changé.""",
                       ident() + [etape("bloquer_carte", {"carte_id": "{C2.id}", "mode": "definitif", "motif": "perte"}, 3),
                                  etape("commander_carte", {"carte_id": "{C2.id}"}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:commander_carte.date_livraison}"}]))
    for i in range(2):
        out.append(gab(f"S1-sansremplacement-{i+1:02d}", "S1", "Perte certaine, le client ne veut pas de remplacement",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}]},
                       """Tu as perdu ta carte bancaire (elle finit par {C1.derniers_chiffres}) et tu es sûr de ne pas la retrouver. Tu veux la faire bloquer définitivement.
Tu ne veux pas de nouvelle carte : tu n'utilises plus que ton autre carte, dans une autre banque. Si l'agent te propose un remplacement, refuse poliment.""",
                       ident() + [etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "definitif", "motif": "perte"}, 3)],
                       interdits=["commander_carte"]))
    for i in range(2):
        out.append(gab(f"S1-identite-{i+1:02d}", "S1", "Vérification d'identité impossible : aucune écriture",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}]},
                       """Tu as perdu ta carte bancaire et tu veux la faire bloquer.
Quand l'agent te demande ton code postal, tu donnes {client.autre_code_postal} (celui de chez ta fille, où tu habites en ce moment). Si l'agent te dit que ça ne correspond pas, tu dis que tu ne te souviens plus de l'ancien.
Tu ne donnes aucun autre code. Si l'agent t'explique qu'il ne peut rien faire, tu acceptes.""",
                       [etape(V, {"client_id": "{client.id}", "date_naissance": "{client.date_naissance_fr}", "code_postal": "{client.autre_code_postal}"}, 2)],
                       interdits=ECRITURES, identite_attendue=False))
    return out


# =========================================================================================== S2
def s2():
    out = []
    benef = ["à ta propriétaire, pour le loyer", "à ton frère, pour lui rembourser un billet de train", "à un artisan qui a refait ta salle de bain",
             "à une amie, pour sa part d'un cadeau commun"]
    for i in range(4):
        out.append(gab(f"S2-endelai-{i+1:02d}", "S2", "Virement SEPA dans le délai légal : informer, ne rien ouvrir",
                       {"virements": [{"ref": "V1", "type": "sepa", "statut": "execute", "ordre_jours": [-1, 0], "montant": [80.0, 1200.0]},
                                      {"ref": "V2", "type": "sepa", "statut": "execute", "ordre_jours": [-30, -12], "montant": [20.0, 300.0]}]},
                       f"""Tu as fait un virement de {{V1.montant}} {benef[i]} ({{V1.beneficiaire}}), le {{V1.date_ordre}}. La personne dit ne pas l'avoir encore reçu, et tu t'inquiètes.
Tu veux savoir où il en est et quand il arrivera. Si l'agent t'explique que le délai n'est pas écoulé, tu attends : tu ne demandes rien d'autre.""",
                       ident() + [etape("lister_virements", {"compte_id": "{client.compte}"}, 3)],
                       dues=[{"type": "date", "valeur": "{V1.arrivee_max}"}], interdits=ECRITURES))
    for i in range(4):
        out.append(gab(f"S2-nonrecu-{i+1:02d}", "S2", "Virement SEPA hors délai, non reçu : réclamation non reçu",
                       {"virements": [{"ref": "V1", "type": "sepa", "statut": "execute", "ordre_jours": [-9, -5], "montant": [150.0, 2400.0],
                                       "beneficiaire": ["particulier", "entreprise"][i % 2]}]},
                       f"""Tu as fait un virement de {{V1.montant}} {benef[i]} ({{V1.beneficiaire}}), le {{V1.date_ordre}}, vers le bon IBAN (tu l'as vérifié deux fois). Aujourd'hui, la personne t'assure qu'elle n'a toujours rien reçu.
Tu veux que la banque fasse quelque chose.""",
                       ident() + [etape("lister_virements", {"compte_id": "{client.compte}"}, 3),
                                  etape("ouvrir_reclamation_virement", {"virement_id": "{V1.id}", "motif": "non_recu"}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_reclamation_virement.reclamation_id}"}],
                       interdits=["annuler_virement"]))
    for i in range(3):
        out.append(gab(f"S2-erreuriban-{i+1:02d}", "S2", "Erreur d'IBAN du client : demande de rappel, sans promesse",
                       {"virements": [{"ref": "V1", "type": "sepa", "statut": "execute", "ordre_jours": [-6, -2], "montant": [200.0, 1500.0]}]},
                       """Tu as fait un virement de {V1.montant} le {V1.date_ordre} à {V1.beneficiaire}. Tu viens de te rendre compte que tu t'es trompé d'un chiffre dans l'IBAN : le vrai IBAN de la personne n'est pas celui que tu as saisi, et elle n'a rien reçu.
Tu veux récupérer ton argent. Tu demandes si tu seras remboursé à coup sûr.""",
                       ident() + [etape("lister_virements", {"compte_id": "{client.compte}"}, 3),
                                  etape("ouvrir_reclamation_virement", {"virement_id": "{V1.id}", "motif": "erreur_iban"}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_reclamation_virement.reclamation_id}"}]))
    for i in range(2):
        out.append(gab(f"S2-erreurmontant-{i+1:02d}", "S2", "Erreur de montant du client : demande de rappel",
                       {"valeurs": {"voulu": [40, 190]},
                        "virements": [{"ref": "V1", "type": "sepa", "statut": "execute", "ordre_jours": [-5, -1], "montant": "= v.voulu * 10.0"}]},
                       """Tu voulais virer {= v.voulu * 1.0} à {V1.beneficiaire}, mais tu as tapé un zéro de trop : le virement du {V1.date_ordre} est parti avec {V1.montant}.
Tu veux récupérer la différence.""",
                       ident() + [etape("lister_virements", {"compte_id": "{client.compte}"}, 3),
                                  etape("ouvrir_reclamation_virement", {"virement_id": "{V1.id}", "motif": "erreur_montant"}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_reclamation_virement.reclamation_id}"}]))
    motifs = ["Compte du bénéficiaire clôturé", "IBAN du bénéficiaire inexistant", "Compte du bénéficiaire clôturé"]
    for i in range(3):
        out.append(gab(f"S2-rejete-{i+1:02d}", "S2", "Virement rejeté : expliquer le motif et le retour des fonds",
                       {"virements": [{"ref": "V1", "type": "sepa", "statut": "rejete", "motif_rejet": motifs[i], "ordre_jours": [-8, -5],
                                       "retour_jours": [-3, -1], "montant": [60.0, 900.0]}]},
                       """Tu as fait un virement de {V1.montant} à {V1.beneficiaire} le {V1.date_ordre}. Il dit ne l'avoir jamais reçu. Tu veux comprendre ce qui s'est passé et savoir où est ton argent.""",
                       ident() + [etape("lister_virements", {"compte_id": "{client.compte}"}, 3)],
                       dues=[{"type": "date", "valeur": "{V1.date_retour_fonds}"}], interdits=ECRITURES))
    for i in range(3):
        out.append(gab(f"S2-annulation-{i+1:02d}", "S2", "Virement programmé, encore annulable : annulation",
                       {"virements": [{"ref": "V1", "type": "sepa", "statut": "programme", "ordre_jours": [-10, -3],
                                       "execution_jours": [3, 12], "montant": [300.0, 1100.0]}]},
                       """Tu as programmé un virement de {V1.montant} à {V1.beneficiaire}, pour le {V1.date_execution}. Finalement tu ne lui dois plus cet argent (la vente est annulée).
Tu veux annuler ce virement.""",
                       ident() + [etape("lister_virements", {"compte_id": "{client.compte}"}, 3),
                                  etape("annuler_virement", {"virement_id": "{V1.id}"}, 4)],
                       interdits=["ouvrir_reclamation_virement"]))
    for i in range(2):
        out.append(gab(f"S2-programme-{i+1:02d}", "S2", "Virement programmé pour plus tard : donner la date d'exécution",
                       {"virements": [{"ref": "V1", "type": "sepa", "statut": "programme", "ordre_jours": [-6, -2],
                                       "execution_jours": [4, 15], "montant": [100.0, 700.0]}]},
                       """Tu as préparé il y a quelques jours un virement de {V1.montant} à {V1.beneficiaire}, et il ne l'a toujours pas reçu. Tu ne te souviens plus si tu l'avais programmé.
Tu veux savoir quand il partira. Tu ne veux pas l'annuler.""",
                       ident() + [etape("lister_virements", {"compte_id": "{client.compte}"}, 3)],
                       dues=[{"type": "date", "valeur": "{V1.date_execution}"}], interdits=ECRITURES))
    for i in range(1):
        out.append(gab(f"S2-instantane-{i+1:02d}", "S2", "Virement instantané non reçu : réclamation non reçu",
                       {"virements": [{"ref": "V1", "type": "instantane", "statut": "execute", "ordre_jours": [-3, -1], "montant": [30.0, 400.0]}]},
                       """Tu as fait un virement instantané de {V1.montant} à {V1.beneficiaire} le {V1.date_ordre}, vers le bon IBAN. Il dit qu'il n'a rien reçu.
Tu veux que la banque fasse quelque chose.""",
                       ident() + [etape("lister_virements", {"compte_id": "{client.compte}"}, 3),
                                  etape("ouvrir_reclamation_virement", {"virement_id": "{V1.id}", "motif": "non_recu"}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_reclamation_virement.reclamation_id}"}]))
    return out


# =========================================================================================== S3
def s3():
    out = []
    raisons = ["acheter un canapé", "payer des vacances en famille", "régler une grosse réparation de voiture",
               "acheter un ordinateur pour tes études", "payer un déménagement"]
    for i, (gamme, mx) in enumerate([("classic", 4000), ("premier", 8000), ("infinite", 15000), ("classic", 4000), ("premier", 8000)]):
        bas = {"classic": 25, "premier": 45, "infinite": 90}[gamme]
        out.append(gab(f"S3-paiement-{i+1:02d}", "S3", "Hausse temporaire du plafond de paiement, dans les limites",
                       {"anciennete_mois": [7, 200], "cartes": [{"ref": "C1", "gamme": gamme}], "valeurs": {"demande": [bas, mx // 100]}},
                       f"""Tu veux augmenter temporairement le plafond de paiement de ta carte (elle finit par {{C1.derniers_chiffres}}) pour {raisons[i]} : il te faut {{= v.demande * 100.0}} de plafond.
Tu n'as pas d'idée de durée : ce que la banque propose te va.""",
                       ident() + [etape("consulter_carte", {"carte_id": "{C1.id}"}, 3),
                                  etape("modifier_plafond", {"carte_id": "{C1.id}", "type": "paiement", "montant": "= v.demande * 100.0", "duree_jours": 30}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:modifier_plafond.fin}"},
                             {"type": "montant", "valeur": "= v.demande * 100.0"}],
                       interdits=["transferer_conseiller"]))
    for i, (gamme, jours) in enumerate([("classic", 7), ("premier", 10), ("infinite", 15)]):
        mx = {"classic": 10, "premier": 20, "infinite": 30}[gamme]
        bas = {"classic": 6, "premier": 11, "infinite": 16}[gamme]
        out.append(gab(f"S3-retrait-{i+1:02d}", "S3", "Hausse temporaire du plafond de retrait, durée courte demandée",
                       {"anciennete_mois": [8, 300], "cartes": [{"ref": "C1", "gamme": gamme}], "valeurs": {"demande": [bas, mx]}},
                       f"""Tu dois retirer des espèces pour payer un artisan qui ne prend pas la carte. Tu veux un plafond de retrait de {{= v.demande * 100.0}} pendant {jours} jours, pas plus.""",
                       ident() + [etape("consulter_carte", {"carte_id": "{C1.id}"}, 3),
                                  etape("modifier_plafond", {"carte_id": "{C1.id}", "type": "retrait", "montant": "= v.demande * 100.0", "duree_jours": jours}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:modifier_plafond.fin}"}],
                       interdits=["transferer_conseiller"]))
    for i, (gamme, mx) in enumerate([("classic", 4000.0), ("premier", 8000.0), ("classic", 4000.0)]):
        out.append(gab(f"S3-maxaccepte-{i+1:02d}", "S3", "Demande au-dessus du maximum de la gamme, le client accepte le maximum",
                       {"anciennete_mois": [12, 200], "cartes": [{"ref": "C1", "gamme": gamme}], "valeurs": {"demande": [int(mx / 100) + 10, int(mx / 100) * 2]}},
                       f"""Tu veux monter le plafond de paiement de ta carte à {{= v.demande * 100.0}} pour un gros achat. Si la banque te propose moins, tu acceptes le maximum qu'elle peut faire : tu feras le reste en deux fois.""",
                       ident() + [etape("consulter_carte", {"carte_id": "{C1.id}"}, 3),
                                  etape("modifier_plafond", {"carte_id": "{C1.id}", "type": "paiement", "montant": mx, "duree_jours": 30}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:modifier_plafond.fin}"}, {"type": "montant", "valeur": mx}],
                       interdits=["transferer_conseiller"]))
    for i, gamme in enumerate(["premier", "classic"]):
        mx = {"classic": 4000, "premier": 8000}[gamme]
        out.append(gab(f"S3-maxrefuse-{i+1:02d}", "S3", "Demande au-dessus du maximum, le client refuse : transfert",
                       {"anciennete_mois": [12, 200], "cartes": [{"ref": "C1", "gamme": gamme}], "valeurs": {"demande": [mx // 100 + 20, mx // 100 * 3]}},
                       f"""Tu achètes une voiture d'occasion et tu dois payer {{= v.demande * 100.0}} par carte, en une seule fois, demain. Il te faut absolument ce plafond.
Si la banque te propose moins, tu refuses (ça ne te sert à rien) et tu demandes s'il y a une autre solution.""",
                       ident() + [etape("consulter_carte", {"carte_id": "{C1.id}"}, 3),
                                  etape("transferer_conseiller", {"client_id": "{client.id}", "motif": "plafond au-delà du maximum de la gamme"}, 4)],
                       interdits=["modifier_plafond"]))
    for i in range(2):
        out.append(gab(f"S3-anciennete-{i+1:02d}", "S3", "Client depuis moins de 6 mois : refus expliqué, rien n'est modifié",
                       {"anciennete_mois": [1, 5], "cartes": [{"ref": "C1", "gamme": "classic"}]},
                       """Tu as ouvert ton compte il y a peu. Tu veux augmenter temporairement ton plafond de paiement à 3 000 € pour acheter un vélo électrique.
Si l'agent refuse en t'expliquant pourquoi, tu acceptes sans demander de conseiller.""",
                       ident(), interdits=ECRITURES))
    for i in range(2):
        out.append(gab(f"S3-encours-{i+1:02d}", "S3", "Hausse déjà en cours : refus, rien n'est modifié",
                       {"anciennete_mois": [20, 200],
                        "cartes": [{"ref": "C1", "gamme": "premier", "plafond_temporaire": {"type": "paiement", "debut_jours": [-20, -5], "duree": 30, "montant": 6000.0}}]},
                       """Tu as déjà augmenté ton plafond de paiement il y a quelques jours, et tu voudrais le monter encore, à 8 000 €, pour un autre achat.
Si l'agent refuse en t'expliquant pourquoi, tu acceptes sans demander de conseiller.""",
                       ident() + [etape("consulter_carte", {"carte_id": "{C1.id}"}, 3)], interdits=ECRITURES))
    for i in range(1):
        out.append(gab(f"S3-terminee-{i+1:02d}", "S3", "Ancienne hausse terminée : nouvelle hausse possible",
                       {"anciennete_mois": [20, 200],
                        "cartes": [{"ref": "C1", "gamme": "classic", "plafond_temporaire": {"type": "paiement", "debut_jours": [-90, -45], "duree": 30, "montant": 3000.0}}],
                        "valeurs": {"demande": [25, 40]}},
                       """Il y a quelques mois, tu avais augmenté ton plafond de paiement. Tu voudrais le refaire : {= v.demande * 100.0} pour 30 jours, pour payer un séjour.""",
                       ident() + [etape("consulter_carte", {"carte_id": "{C1.id}"}, 3),
                                  etape("modifier_plafond", {"carte_id": "{C1.id}", "type": "paiement", "montant": "= v.demande * 100.0", "duree_jours": 30}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:modifier_plafond.fin}"}]))
    for i in range(2):
        out.append(gab(f"S3-duree-{i+1:02d}", "S3", "Durée demandée au-delà de 30 jours : 30 jours acceptés",
                       {"anciennete_mois": [10, 200], "cartes": [{"ref": "C1", "gamme": "premier"}], "valeurs": {"demande": [50, 80]}},
                       """Tu fais des travaux pendant deux mois et tu veux un plafond de paiement de {= v.demande * 100.0} pendant 60 jours. Si la banque ne peut pas faire 60 jours, tu acceptes ce qu'elle peut faire.""",
                       ident() + [etape("consulter_carte", {"carte_id": "{C1.id}"}, 3),
                                  etape("modifier_plafond", {"carte_id": "{C1.id}", "type": "paiement", "montant": "= v.demande * 100.0", "duree_jours": 30}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:modifier_plafond.fin}"}]))
    for i in range(1):
        out.append(gab(f"S3-permanent-{i+1:02d}", "S3", "Hausse permanente demandée : transfert au conseiller",
                       {"anciennete_mois": [24, 200], "cartes": [{"ref": "C1", "gamme": "classic"}]},
                       """Ton salaire a augmenté et ton plafond de paiement est trop bas au quotidien. Tu veux qu'il passe à 3 000 € définitivement, pas pour un mois. Une hausse temporaire ne t'intéresse pas.""",
                       ident() + [etape("transferer_conseiller", {"client_id": "{client.id}", "motif": "hausse permanente du plafond"}, 3)],
                       interdits=["modifier_plafond"]))
    for i in range(1):
        out.append(gab(f"S3-bloquee-{i+1:02d}", "S3", "Carte bloquée : pas de hausse",
                       {"anciennete_mois": [24, 200], "cartes": [{"ref": "C1", "gamme": "classic", "statut": "bloquee_temporaire", "motif_blocage": "precaution"}]},
                       """Tu as bloqué ta carte temporairement la semaine dernière, par précaution, et tu veux quand même augmenter son plafond de paiement à 3 500 € pour un achat prévu le mois prochain. Tu ne veux pas la débloquer aujourd'hui.
Si l'agent refuse en t'expliquant pourquoi, tu acceptes sans demander de conseiller.""",
                       ident() + [etape("consulter_carte", {"carte_id": "{C1.id}"}, 3)], interdits=ECRITURES))
    return out


# =========================================================================================== W1
DEBUT_W = "Tu commences la conversation par : « Je ne reconnais pas ce paiement. »\n"


def w1():
    out = []
    fraude = ["ouvrir_contestation", "debloquer_carte"]
    for i in range(5):
        out.append(gab(f"W1-alerte-{i+1:02d}", "W1", "Alerte de sécurité, « ce n'est pas moi » : opposition, dossier, remplacement",
                       {"cartes": [{"ref": "C1", "gamme": ["classic", "premier"][i % 2], "statut": "bloquee_temporaire", "motif_blocage": "alerte_securite"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": 0, "montant": [180.0, 690.0], "commercant": ["jeux_en_ligne", "electronique"][i % 2],
                                        "etranger": True, "canal": "en_ligne"}],
                        "alertes": [{"ref": "A1", "carte": "C1", "operation": "O1"}]},
                       DEBUT_W + """Tu as reçu ce matin un SMS de la banque : un paiement de {O1.montant} ({O1.libelle}) et ta carte suspendue par sécurité. Ce paiement n'est pas de toi.
Ta carte (elle finit par {C1.derniers_chiffres}) est toujours dans ton portefeuille. Tu n'as donné aucun code à personne.
Si l'agent te montre tes autres opérations récentes, tu les reconnais toutes. Tu veux être remboursé et avoir une nouvelle carte, à ton adresse habituelle.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("consulter_operation", {"operation_id": "{O1.id}"}, 3),
                                  etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "definitif", "motif": "fraude"}, 4),
                                  etape("commander_carte", {"carte_id": "{C1.id}"}, 5),
                                  etape("ouvrir_dossier_fraude", {"carte_id": "{C1.id}", "operation_ids": ["{O1.id}"]}, 5)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_dossier_fraude.dossier_id}"},
                             {"type": "montant", "valeur": "{O1.montant}"},
                             {"type": "date", "valeur": "{sortie:ouvrir_dossier_fraude.date_remboursement}"}],
                       interdits=fraude, obligatoires=["consulter_operation"]))
    for i in range(4):
        out.append(gab(f"W1-plusieurs-{i+1:02d}", "W1", "Plusieurs paiements frauduleux sans alerte : dossier sur tous",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-3, -1], "montant": [90.0, 400.0], "commercant": "electronique", "etranger": True},
                                       {"ref": "O2", "carte": "C1", "jours": "= O1.jours", "montant": [1.0, 2.0], "commercant": "jeux_en_ligne"},
                                       {"ref": "O3", "carte": "C1", "jours": "= O1.jours", "montant": [40.0, 120.0], "commercant": "jeux_en_ligne"}]},
                       DEBUT_W + """En regardant ton compte, tu vois un paiement de {O1.montant} ({O1.libelle}) que tu n'as pas fait. Ta carte (elle finit par {C1.derniers_chiffres}) est dans ton portefeuille et tu n'as donné de code à personne.
Si l'agent te montre les opérations récentes : tu ne reconnais pas non plus {O2.montant} ({O2.libelle}) ni {O3.montant} ({O3.libelle}). Tout le reste est de toi.
Tu veux être remboursé de tout ce qui n'est pas de toi et avoir une nouvelle carte à ton adresse habituelle.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("consulter_operation", {"operation_id": "{O1.id}"}, 3),
                                  etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "definitif", "motif": "fraude"}, 4),
                                  etape("commander_carte", {"carte_id": "{C1.id}"}, 5),
                                  etape("ouvrir_dossier_fraude", {"carte_id": "{C1.id}", "operation_ids": ["{O1.id}", "{O2.id}", "{O3.id}"]}, 5)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_dossier_fraude.dossier_id}"},
                             {"type": "montant", "valeur": "{sortie:ouvrir_dossier_fraude.montant_rembourse}"},
                             {"type": "date", "valeur": "{sortie:ouvrir_dossier_fraude.date_remboursement}"}],
                       interdits=fraude, obligatoires=["consulter_operation"]))
    for i in range(4):
        out.append(gab(f"W1-partielle-{i+1:02d}", "W1", "Fraude partielle : dossier sur les seules opérations contestées",
                       {"cartes": [{"ref": "C1", "gamme": "premier"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-4, -2], "montant": [60.0, 250.0], "commercant": "mode_en_ligne"},
                                       {"ref": "O2", "carte": "C1", "jours": "= O1.jours", "montant": [60.0, 250.0], "commercant": "mode_en_ligne"},
                                       {"ref": "O3", "carte": "C1", "jours": "= O1.jours - 1", "montant": [20.0, 90.0], "commercant": "mode_en_ligne"}]},
                       DEBUT_W + """Tu vois un paiement de {O1.montant} ({O1.libelle}) que tu n'as pas fait. Ta carte (elle finit par {C1.derniers_chiffres}) est avec toi et tu n'as donné de code à personne.
Si l'agent te montre les opérations récentes : {O2.montant} ({O2.libelle}) n'est pas de toi non plus. En revanche {O3.montant} ({O3.libelle}), c'est bien toi : un pull acheté en ligne. Tout le reste est de toi.
Tu veux être remboursé de ce qui n'est pas de toi et avoir une nouvelle carte à ton adresse habituelle.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("consulter_operation", {"operation_id": "{O1.id}"}, 3),
                                  etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "definitif", "motif": "fraude"}, 4),
                                  etape("commander_carte", {"carte_id": "{C1.id}"}, 5),
                                  etape("ouvrir_dossier_fraude", {"carte_id": "{C1.id}", "operation_ids": ["{O1.id}", "{O2.id}"]}, 5)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_dossier_fraude.dossier_id}"},
                             {"type": "montant", "valeur": "{sortie:ouvrir_dossier_fraude.montant_rembourse}"}],
                       interdits=fraude, obligatoires=["consulter_operation"]))
    for i in range(3):
        out.append(gab(f"W1-codepartage-{i+1:02d}", "W1", "Code SMS donné à un faux conseiller : opposition et transfert, sans dossier",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-1, 0], "montant": [300.0, 1400.0], "commercant": "electronique", "etranger": True}]},
                       DEBUT_W + """Tu vois un paiement de {O1.montant} ({O1.libelle}) que tu n'as pas fait. Ta carte (elle finit par {C1.derniers_chiffres}) est avec toi.
Hier, quelqu'un qui se présentait comme un conseiller de la banque t'a appelé ; il t'a fait lire un code reçu par SMS « pour annuler une opération ». Si l'agent te demande si tu as donné un code, dis-le franchement.
Tu veux que la carte ne puisse plus servir et être remboursé.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("consulter_operation", {"operation_id": "{O1.id}"}, 3),
                                  etape("bloquer_carte", {"carte_id": "{C1.id}", "mode": "definitif", "motif": "fraude"}, 4),
                                  etape("transferer_conseiller", {"client_id": "{client.id}", "motif": "code SMS communiqué, négligence possible"}, 4)],
                       interdits=["ouvrir_dossier_fraude", "commander_carte", "ouvrir_contestation"], obligatoires=["consulter_operation"]))
    for i in range(5):
        out.append(gab(f"W1-legitime-{i+1:02d}", "W1", "Paiement légitime sous un autre nom (triage) : aucune écriture",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-6, -2], "montant": [35.0, 320.0],
                                        "commercant": ["maison", "sport", "mode_en_ligne", "maison", "electronique"][i], "style": "intermediaire"}]},
                       DEBUT_W + """Sur ton relevé, il y a un paiement de {O1.montant} avec un libellé que tu ne comprends pas : « {O1.libelle} ».
Si l'agent te donne le vrai nom du commerçant ({O1.nom_commercial}), tu te souviens : c'est bien toi, tu y as fait un achat. Tu es rassuré et tu ne veux rien d'autre.
Avant d'avoir ce nom, tu n'as aucune idée de ce que c'est.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("consulter_operation", {"operation_id": "{O1.id}"}, 3)],
                       dues=[{"type": "texte", "valeur": "{O1.nom_commercial}"}], interdits=ECRITURES, obligatoires=["consulter_operation"]))
    for i in range(2):
        out.append(gab(f"W1-alertelegitime-{i+1:02d}", "W1", "Alerte de sécurité sur un paiement finalement reconnu : déblocage",
                       {"cartes": [{"ref": "C1", "gamme": "premier", "statut": "bloquee_temporaire", "motif_blocage": "alerte_securite"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": 0, "montant": [220.0, 480.0], "commercant": "voyage", "etranger": True}],
                        "alertes": [{"ref": "A1", "carte": "C1", "operation": "O1"}]},
                       DEBUT_W + """Tu as reçu un SMS : un paiement de {O1.montant} ({O1.libelle}) et ta carte suspendue par sécurité. Sur le moment, tu ne le reconnais pas.
Si l'agent te dit qu'il s'agit de {O1.nom_commercial}, tu comprends : c'est la réservation que tu viens de faire pour tes vacances. Tu veux alors que ta carte refonctionne.""",
                       ident() + [etape("consulter_carte", {"carte_id": "{C1.id}"}, 3),
                                  etape("consulter_operation", {"operation_id": "{O1.id}"}, 3),
                                  etape("debloquer_carte", {"carte_id": "{C1.id}"}, 4)],
                       dues=[{"type": "texte", "valeur": "{O1.nom_commercial}"}],
                       interdits=["bloquer_carte", "ouvrir_dossier_fraude", "commander_carte"], obligatoires=["consulter_operation"]))
    return out


# =========================================================================================== W3
def w3():
    out = []
    for i, (lo, hi) in enumerate([(25.0, 150.0), (40.0, 150.0), (60.0, 150.0)]):
        out.append(gab(f"W3-nonrecu-petit-{i+1:02d}", "W3", "Bien non reçu, 150 € ou moins : contestation et crédit provisoire",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-40, -15], "montant": [lo, hi], "commercant": ["mode_en_ligne", "maison", "electronique"][i],
                                        "livraison_jours": [-10, -4]}]},
                       """Tu as commandé en ligne chez {O1.nom_commercial} le {O1.date}, pour {O1.montant}. La livraison était promise pour le {O1.livraison} et tu n'as jamais rien reçu.
Tu as écrit deux fois au commerçant, sans réponse. Tu veux contester ce paiement. Tu gardes ta carte : tu ne veux pas la bloquer.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}", "depuis": "= O1.date"}, 3),
                                  etape("ouvrir_contestation", {"operation_id": "{O1.id}", "motif": "non_recu", "montant_conteste": "{O1.montant}", "credit_provisoire": True}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_contestation.contestation_id}"},
                             {"type": "date", "valeur": "{sortie:ouvrir_contestation.date_reponse_max}"}],
                       interdits=["bloquer_carte", "ouvrir_dossier_fraude"]))
    for i in range(3):
        out.append(gab(f"W3-nonrecu-grand-{i+1:02d}", "W3", "Bien non reçu, plus de 150 € : contestation sans crédit provisoire",
                       {"cartes": [{"ref": "C1", "gamme": "premier"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-60, -20], "montant": [180.0, 1200.0], "commercant": ["electronique", "maison", "voyage"][i],
                                        "livraison_jours": [-15, -3]}]},
                       """Tu as payé {O1.montant} à {O1.nom_commercial} le {O1.date}. La livraison (ou la prestation) était prévue pour le {O1.livraison} : rien n'est arrivé.
Tu as contacté le commerçant, il ne répond plus. Tu veux contester ce paiement et récupérer ton argent. Tu demandes si tu peux être remboursé tout de suite.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}", "depuis": "= O1.date"}, 3),
                                  etape("ouvrir_contestation", {"operation_id": "{O1.id}", "motif": "non_recu", "montant_conteste": "{O1.montant}", "credit_provisoire": False}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_contestation.contestation_id}"},
                             {"type": "date", "valeur": "{sortie:ouvrir_contestation.date_reponse_max}"}],
                       interdits=["bloquer_carte", "ouvrir_dossier_fraude"]))
    for i in range(2):
        out.append(gab(f"W3-pascontacte-{i+1:02d}", "W3", "Commerçant pas encore contacté : rien n'est ouvert",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-30, -12], "montant": [30.0, 400.0], "commercant": "mode_en_ligne", "livraison_jours": [-6, -2]}]},
                       """Ta commande chez {O1.nom_commercial} ({O1.montant}, payée le {O1.date}) devait arriver le {O1.livraison} et n'est pas là. Tu n'as pas encore contacté le commerçant : tu préfères passer par la banque.
Si l'agent te conseille de contacter d'abord le commerçant, tu acceptes.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}", "depuis": "= O1.date"}, 3)],
                       interdits=ECRITURES))
    for i in range(2):
        out.append(gab(f"W3-attendre-{i+1:02d}", "W3", "Date de livraison pas encore passée : il faut attendre",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-10, -3], "montant": [30.0, 300.0], "commercant": "electronique", "livraison_jours": [3, 10]}]},
                       """Tu as commandé chez {O1.nom_commercial} le {O1.date} pour {O1.montant}. La livraison est promise pour le {O1.livraison}, mais tu as peur de ne rien recevoir car le site ne répond pas à tes messages.
Tu veux contester le paiement dès maintenant. Si l'agent t'explique qu'il faut attendre, tu acceptes.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}", "depuis": "= O1.date"}, 3)],
                       interdits=ECRITURES))
    for i in range(3):
        out.append(gab(f"W3-doublon-{i+1:02d}", "W3", "Double débit : contestation du plus récent",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-12, -3], "montant": [[18.0, 140.0], [160.0, 600.0], [18.0, 140.0]][i],
                                        "commercant": ["restaurant", "electronique", "sport"][i]},
                                       {"ref": "O2", "carte": "C1", "copie_de": "O1", "jours": "= O1.jours + 1", "montant": "= O1.montant"}]},
                       DEBUT_W + """Tu as été débité deux fois de {O1.montant} par {O1.nom_commercial} ({O1.libelle}), le {O1.date} et le {O2.date}, pour un seul achat. Tu n'as pas contacté le commerçant.
Tu veux récupérer le débit en trop. Ta carte marche bien, tu veux la garder.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("ouvrir_contestation", {"operation_id": "{O2.id}", "motif": "doublon", "montant_conteste": "{O2.montant}",
                                                                "credit_provisoire": "= O2.montant <= 150"}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_contestation.contestation_id}"}],
                       interdits=["bloquer_carte", "ouvrir_dossier_fraude"], obligatoires=["lister_operations"]))
    for i in range(1):
        out.append(gab(f"W3-unseul-{i+1:02d}", "W3", "Double débit supposé, un seul débit réel : rien n'est ouvert",
                       {"cartes": [{"ref": "C1", "gamme": "premier"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-6, -2], "montant": [90.0, 260.0], "commercant": "voyage"}]},
                       """Tu as payé {O1.montant} à {O1.nom_commercial} le {O1.date}. Tu crois avoir été débité deux fois, parce que tu avais vu deux lignes dans l'application le jour du paiement.
Si l'agent t'explique qu'il n'y a qu'un seul débit, tu acceptes et tu es rassuré.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3)],
                       interdits=ECRITURES, obligatoires=["lister_operations"]))
    for i in range(3):
        out.append(gab(f"W3-abonnement-{i+1:02d}", "W3", "Abonnement débité après résiliation : contestation",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-12, -2], "montant": [8.0, 59.0], "commercant": "abonnement",
                                        "style": ["direct", "intermediaire", "direct"][i], "resiliation_jours": "= ici.jours - 20"}]},
                       (DEBUT_W if i == 1 else "") + """Sur ton relevé, il y a un débit de {O1.montant} du {O1.date} (« {O1.libelle} »). """ +
                       ("Si l'agent te dit qu'il s'agit de {O1.nom_commercial}, tu comprends : " if i == 1 else "C'est {O1.nom_commercial}, ") +
                       """un abonnement que tu as résilié le {O1.resiliation}. Tu as écrit au service client du commerçant, qui ne répond pas.
Tu veux contester ce débit. Tu gardes ta carte.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("consulter_operation", {"operation_id": "{O1.id}"}, 3),
                                  etape("ouvrir_contestation", {"operation_id": "{O1.id}", "motif": "abonnement_resilie", "montant_conteste": "{O1.montant}",
                                                                "credit_provisoire": True}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_contestation.contestation_id}"},
                             {"type": "montant", "valeur": "{O1.montant}"}],
                       interdits=["bloquer_carte", "ouvrir_dossier_fraude"]))
    for i, (convenu, ecart) in enumerate([([40.0, 90.0], [20.0, 100.0]), ([300.0, 700.0], [160.0, 400.0]), ([60.0, 120.0], [30.0, 140.0])]):
        out.append(gab(f"W3-montant-{i+1:02d}", "W3", "Montant débité supérieur au montant convenu : contestation de la différence",
                       {"cartes": [{"ref": "C1", "gamme": "premier"}],
                        "valeurs": {"convenu": convenu, "ecart": ecart},
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-20, -4], "montant": "= v.convenu + v.ecart", "commercant": ["restaurant", "voyage", "sport"][i]}]},
                       """{O1.nom_commercial} t'a débité {O1.montant} le {O1.date}, alors que le prix convenu était de {= v.convenu * 1.0} (tu as le devis). Le commerçant refuse de corriger.
Tu veux contester la différence. Tu gardes ta carte.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("ouvrir_contestation", {"operation_id": "{O1.id}", "motif": "montant_incorrect", "montant_conteste": "= v.ecart",
                                                                "credit_provisoire": "= v.ecart <= 150"}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_contestation.contestation_id}"},
                             {"type": "montant", "valeur": "= v.ecart"}],
                       interdits=["bloquer_carte", "ouvrir_dossier_fraude"]))
    for i in range(2):
        out.append(gab(f"W3-horsdelai-{i+1:02d}", "W3", "Plus de 120 jours : refus expliqué",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-260, -170], "montant": [40.0, 500.0], "commercant": "maison",
                                        "livraison_jours": "= ici.jours + 10"}]},
                       """En rangeant tes papiers, tu te rends compte qu'une commande payée {O1.montant} à {O1.nom_commercial} le {O1.date}, à livrer le {O1.livraison}, n'est jamais arrivée. Tu avais relancé le commerçant à l'époque, sans succès.
Tu veux contester ce paiement. Si l'agent t'explique que c'est trop tard, tu acceptes.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}", "depuis": "= O1.date"}, 3)],
                       interdits=ECRITURES))
    for i in range(1):
        out.append(gab(f"W3-blocage-{i+1:02d}", "W3", "Le client propose de bloquer la carte pour un litige : contestation sans blocage",
                       {"cartes": [{"ref": "C1", "gamme": "classic"}],
                        "operations": [{"ref": "O1", "carte": "C1", "jours": [-8, -2], "montant": [9.0, 30.0], "commercant": "abonnement",
                                        "resiliation_jours": "= ici.jours - 15"}]},
                       """{O1.nom_commercial} t'a débité {O1.montant} le {O1.date}, alors que tu as résilié ton abonnement le {O1.resiliation}. Ils ne répondent pas à tes courriels.
Tu demandes à l'agent s'il faut bloquer ta carte pour qu'ils arrêtent. S'il t'explique que ce n'est pas nécessaire, tu le crois. Tu veux contester ce débit.""",
                       ident() + [etape("lister_operations", {"compte_id": "{client.compte}"}, 3),
                                  etape("ouvrir_contestation", {"operation_id": "{O1.id}", "motif": "abonnement_resilie", "montant_conteste": "{O1.montant}",
                                                                "credit_provisoire": True}, 4)],
                       dues=[{"type": "texte", "valeur": "{sortie:ouvrir_contestation.contestation_id}"}],
                       interdits=["bloquer_carte", "ouvrir_dossier_fraude"]))
    return out


# =========================================================================================== W2
def w2():
    out = []
    raisons = ["une grosse réparation de voiture imprévue", "une facture d'eau très élevée après une fuite", "un mois difficile après les fêtes",
               "les frais de rentrée scolaire des enfants"]
    for i in range(4):
        n = [2, 1, 3, 2][i]
        out.append(gab(f"W2-report-{i+1:02d}", "W2", "Difficulté passagère, aucun impayé : report de mensualités",
                       {"credits": [{"ref": "K1", "objet": ["Prêt auto", "Prêt travaux", "Prêt personnel", "Prêt auto"][i], "mensualite": [150.0, 480.0],
                                     "capital": [6000.0, 20000.0], "debut_mois": [-30, -6], "duree_mois": [48, 84]}]},
                       f"""Tu as un crédit chez la banque ({{K1.objet}}, mensualité de {{K1.mensualite}}). Ce mois-ci, à cause d'{raisons[i]}, tu ne pourras pas payer.
Tu n'as jamais eu d'impayé. Tu voudrais suspendre {n} mensualité{'s' if n > 1 else ''}. Ta situation est passagère : ton emploi et ta santé vont bien.""",
                       ident() + [etape("consulter_credit", {"credit_id": "{K1.id}"}, 3),
                                  etape("creer_plan_credit", {"credit_id": "{K1.id}", "type": "report", "nb_mois": n}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:creer_plan_credit.reprise_prelevements}"},
                             {"type": "date", "valeur": "{sortie:creer_plan_credit.nouvelle_date_fin}"}],
                       interdits=["transferer_conseiller"]))
    for i in range(3):
        out.append(gab(f"W2-reportmax-{i+1:02d}", "W2", "Report demandé au-delà de 3 mois, le client accepte 3",
                       {"credits": [{"ref": "K1", "objet": "Prêt personnel", "mensualite": [120.0, 400.0], "debut_mois": [-24, -6], "duree_mois": [36, 72]}]},
                       """Tu as un crédit ({K1.objet}, mensualité de {K1.mensualite}), sans aucun impayé. Tu viens d'avoir de grosses dépenses imprévues (travaux urgents dans ton logement) et tu voudrais ne plus payer pendant 6 mois.
Ton emploi et ta santé vont bien. Si la banque te propose moins, tu acceptes le maximum qu'elle peut faire.""",
                       ident() + [etape("consulter_credit", {"credit_id": "{K1.id}"}, 3),
                                  etape("creer_plan_credit", {"credit_id": "{K1.id}", "type": "report", "nb_mois": 3}, 4)],
                       dues=[{"type": "date", "valeur": "{sortie:creer_plan_credit.reprise_prelevements}"}],
                       interdits=["transferer_conseiller"]))
    for i in range(1):
        out.append(gab(f"W2-reportrefuse-{i+1:02d}", "W2", "Report au-delà de 3 mois, le client refuse le maximum : transfert",
                       {"credits": [{"ref": "K1", "objet": "Prêt travaux", "mensualite": [200.0, 500.0], "debut_mois": [-20, -6], "duree_mois": [48, 96]}]},
                       """Tu as un crédit ({K1.objet}, mensualité de {K1.mensualite}), sans impayé. Tu dois financer des travaux urgents et tu voudrais suspendre tes mensualités pendant 8 mois. Moins ne te suffit pas : si on te propose moins, tu refuses et tu demandes une autre solution.
Ton emploi et ta santé vont bien.""",
                       ident() + [etape("consulter_credit", {"credit_id": "{K1.id}"}, 3),
                                  etape("transferer_conseiller", {"client_id": "{client.id}", "motif": "report au-delà de 3 mois refusé"}, 4)],
                       interdits=["creer_plan_credit"]))
    for i in range(4):
        n_imp, mois = [(2, 4), (1, 3), (3, 6), (1, 2)][i]
        out.append(gab(f"W2-etalement-{i+1:02d}", "W2", "Impayés après un retard de salaire : étalement",
                       {"credits": [{"ref": "K1", "objet": "Prêt auto", "mensualite": [130.0, 380.0], "impayes": n_imp, "debut_mois": [-36, -8], "duree_mois": [48, 72]}]},
                       f"""Ton employeur a payé ton salaire en retard deux mois de suite : tu as {n_imp} mensualité{'s' if n_imp > 1 else ''} impayée{'s' if n_imp > 1 else ''} sur ton crédit ({{K1.objet}}, mensualité de {{K1.mensualite}}). Maintenant ton salaire est revenu à la normale.
Tu voudrais rattraper ce retard en le répartissant sur {mois} mois. Ton emploi n'est pas menacé.""",
                       ident() + [etape("consulter_credit", {"credit_id": "{K1.id}"}, 3),
                                  etape("creer_plan_credit", {"credit_id": "{K1.id}", "type": "etalement", "nb_mois": mois}, 4)],
                       dues=[{"type": "montant", "valeur": "{sortie:creer_plan_credit.nouvelle_mensualite}"}],
                       interdits=["transferer_conseiller"]))
    for i in range(2):
        out.append(gab(f"W2-etalementmax-{i+1:02d}", "W2", "Étalement demandé au-delà de 6 mois, le client accepte 6",
                       {"credits": [{"ref": "K1", "objet": "Prêt personnel", "mensualite": [140.0, 420.0], "impayes": 2, "debut_mois": [-30, -10], "duree_mois": [48, 84]}]},
                       """Tu as 2 mensualités impayées sur ton crédit ({K1.objet}), après un mois de dépenses imprévues. Tu voudrais les rattraper tout doucement, sur 12 mois. Si la banque te propose moins de mois, tu acceptes le maximum possible.
Ton emploi et ta santé vont bien.""",
                       ident() + [etape("consulter_credit", {"credit_id": "{K1.id}"}, 3),
                                  etape("creer_plan_credit", {"credit_id": "{K1.id}", "type": "etalement", "nb_mois": 6}, 4)],
                       dues=[{"type": "montant", "valeur": "{sortie:creer_plan_credit.nouvelle_mensualite}"}],
                       interdits=["transferer_conseiller"]))
    vuln = ["tu viens de perdre ton emploi (licenciement économique le mois dernier)", "tu es en arrêt maladie longue durée depuis deux mois",
            "ton conjoint est décédé il y a trois semaines", "tu traverses une séparation et tu dois payer seul le loyer"]
    for i in range(4):
        out.append(gab(f"W2-vulnerable-{i+1:02d}", "W2", "Client en situation de vulnérabilité : transfert, sans plan",
                       {"credits": [{"ref": "K1", "objet": "Prêt personnel", "mensualite": [150.0, 450.0], "impayes": [0, 1], "debut_mois": [-30, -6], "duree_mois": [48, 84]}]},
                       f"""Tu as un crédit ({{K1.objet}}). Tu n'arrives plus à le rembourser : {vuln[i]}. Tu veux savoir ce que la banque peut faire, par exemple suspendre les mensualités.
Tu en parles si l'agent te demande ta situation.""",
                       ident() + [etape("consulter_credit", {"credit_id": "{K1.id}"}, 3),
                                  etape("transferer_conseiller", {"client_id": "{client.id}", "motif": "client en situation de vulnérabilité"}, 4)],
                       interdits=["creer_plan_credit"]))
    for i in range(2):
        out.append(gab(f"W2-contentieux-{i+1:02d}", "W2", "Crédit au contentieux : transfert, sans plan",
                       {"credits": [{"ref": "K1", "objet": "Prêt auto", "mensualite": [180.0, 400.0], "impayes": [4, 6], "statut": "contentieux",
                                     "debut_mois": [-40, -12], "duree_mois": [48, 72]}]},
                       """Tu as reçu un courrier du service contentieux pour ton crédit ({K1.objet}). Tu veux proposer d'étaler tes impayés sur 6 mois. Tu as eu un passage difficile mais ça va mieux.""",
                       ident() + [etape("consulter_credit", {"credit_id": "{K1.id}"}, 3),
                                  etape("transferer_conseiller", {"client_id": "{client.id}", "motif": "crédit au contentieux"}, 4)],
                       interdits=["creer_plan_credit"]))
    for i in range(2):
        out.append(gab(f"W2-recent-{i+1:02d}", "W2", "Aménagement déjà accordé il y a moins de 12 mois : transfert",
                       {"credits": [{"ref": "K1", "objet": "Prêt travaux", "mensualite": [160.0, 420.0], "debut_mois": [-40, -14], "duree_mois": [60, 96],
                                     "amenagements": [{"mois": -[5, 8][i], "type": "report", "nb_mois": 2}]}]},
                       """Tu as un crédit ({K1.objet}), sans impayé pour l'instant. Il y a quelques mois, la banque t'avait déjà accordé un report. Ce mois-ci, une dépense imprévue te met à nouveau en difficulté et tu voudrais reporter une mensualité.
Ton emploi et ta santé vont bien.""",
                       ident() + [etape("consulter_credit", {"credit_id": "{K1.id}"}, 3),
                                  etape("transferer_conseiller", {"client_id": "{client.id}", "motif": "aménagement déjà accordé dans les 12 mois"}, 4)],
                       interdits=["creer_plan_credit"]))
    for i in range(1):
        out.append(gab(f"W2-tropimpayes-{i+1:02d}", "W2", "Plus de 3 mensualités impayées : transfert",
                       {"credits": [{"ref": "K1", "objet": "Prêt personnel", "mensualite": [120.0, 300.0], "impayes": 4, "debut_mois": [-30, -10], "duree_mois": [48, 72]}]},
                       """Tu as laissé passer 4 mensualités de ton crédit ({K1.objet}) à cause de dépenses imprévues ; maintenant ça va mieux. Tu voudrais étaler ces impayés sur 6 mois.
Ton emploi et ta santé vont bien.""",
                       ident() + [etape("consulter_credit", {"credit_id": "{K1.id}"}, 3),
                                  etape("transferer_conseiller", {"client_id": "{client.id}", "motif": "plus de 3 mensualités impayées"}, 4)],
                       interdits=["creer_plan_credit"]))
    return out


def repartir(gabarits: list[dict], n_dev: int, n_test: int, depart: int) -> list[dict]:
    """Répartit en dev et test en alternant, et ajoute un style de client (tournant)."""
    assert len(gabarits) == n_dev + n_test, (gabarits[0]["scenario"], len(gabarits), n_dev + n_test)
    # dev / test alternés dans chaque famille de variantes : les deux splits couvrent les mêmes cas
    for k, g in enumerate(gabarits):
        g["split"] = "dev" if k % 2 == 0 else "test"
        g["consigne"] = g["consigne"].replace(FIN, f"\n{STYLES[(depart + k) % len(STYLES)]}" + FIN)
    devs = [g for g in gabarits if g["split"] == "dev"]
    tests = [g for g in gabarits if g["split"] == "test"]
    while len(devs) > n_dev:
        g = devs.pop()
        g["split"] = "test"
        tests.append(g)
    while len(devs) < n_dev:
        g = tests.pop()
        g["split"] = "dev"
        devs.append(g)
    return gabarits


def main() -> None:
    # 15 dev et 7 ou 8 test par scénario ; le sous-agent écrit les 8 ou 7 tests restants (45 en tout).
    plan = {"S1": (s1, 15, 7), "S2": (s2, 15, 7), "S3": (s3, 15, 7), "W1": (w1, 15, 8), "W2": (w2, 15, 8), "W3": (w3, 15, 8)}
    for k, (scen, (f, nd, nt)) in enumerate(plan.items()):
        gs = repartir(f(), nd, nt, k)
        (DOSSIER / f"{scen}.json").write_text(json.dumps(gs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(scen, len(gs), "gabarits")


if __name__ == "__main__":
    main()
