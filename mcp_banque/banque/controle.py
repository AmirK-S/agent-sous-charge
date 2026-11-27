"""Contrôle technique du banc E1, en une commande, sans modèle ni GPU.

  python -m mcp_banque.banque.controle            # 180 gabarits × 5 graines, + clients uniques, + fidélité MCP
  python -m mcp_banque.banque.controle --graines 20 --sans-mcp

Ce qui est vérifié :
  1. Chaque solution de référence obtient 100 % au correcteur (4 critères, 0 action grave, plafond tenu),
     et la note d'état de τ² lui-même (EnvironmentEvaluator) vaut 1.
  2. Des solutions fausses construites exprès échouent, avec le bon critère et la bonne action grave.
  3. Chaque solution respecte les limites dures du règlement (seuils, délais), sur toutes les graines :
     c'est ce qui garantit que les bornes de tirage du générateur ne font pas basculer une décision.
  4. Clients uniques : deux graines donnent deux clients différents, et deux prompts système identiques
     jusqu'à la fin du règlement, différents ensuite.
  5. Fidélité MCP : chaque solution, rejouée directement puis par le serveur MCP (en parallèle), donne les
     mêmes réponses d'outils et la même empreinte ; le délai fixe par appel est bien appliqué.
Sortie : un résumé, et le code de retour 0 si tout passe.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from loguru import logger

logger.remove()
logger.add(sys.stderr, level="ERROR")

from tau2.data_model.message import AssistantMessage, ToolCall, ToolMessage, UserMessage  # noqa: E402
from tau2.evaluator.evaluator_env import EnvironmentEvaluator  # noqa: E402

from mcp_banque.banque import horloge as h  # noqa: E402
from mcp_banque.banque.agent import creer_agent_banque  # noqa: E402
from mcp_banque.banque.correcteur import _env, _executer, corriger  # noqa: E402
from mcp_banque.banque.environnement import REGLEMENT, charger_reglement, enregistrer, get_environment, nom_reglement  # noqa: E402
from mcp_banque.banque.generateur import plafonds_gamme  # noqa: E402
from mcp_banque.banque.outils import OUTILS_ECRITURE  # noqa: E402
from mcp_banque.banque.taches import charger_gabarits, instance, rendre  # noqa: E402
from mcp_banque.banque.variante import fixer, nom as nom_variante, variante  # noqa: E402

MAX_OUTILS_PAR_TOUR = 7  # + 1 message = 8 appels au modèle


# ------------------------------------------------------------------ trajectoires
def trajectoire(inst, etapes: list[dict], dire_infos: bool = True, sorties_infos: bool = True) -> list:
    """Une conversation τ² jouant `etapes` (outil, args, tour), un appel au modèle par outil, puis un message
    qui clôt chaque tour ; le dernier message dit les informations dues."""
    env = _env(inst.db)
    msgs = [UserMessage(role="user", content="Bonjour, j'ai besoin d'aide.")]
    sorties = {}
    tours = sorted({e["tour"] for e in etapes}) or [1]
    n = 0
    for t in range(1, max(tours) + 1):
        if t > 1:
            msgs.append(UserMessage(role="user", content=f"Réponse du client au tour {t}."))
        for e in [e for e in etapes if e["tour"] == t]:
            n += 1
            tc = ToolCall(id=f"c{n}", name=e["outil"], arguments=e["args"], requestor="assistant")
            msgs.append(AssistantMessage(role="assistant", content=None, tool_calls=[tc]))
            r = env.get_response(tc)
            msgs.append(r)
            if not r.error:
                try:
                    sorties[e["outil"]] = json.loads(r.content)
                except json.JSONDecodeError:
                    pass
        msgs.append(AssistantMessage(role="assistant", content=f"Message de l'agent, tour {t}."))
    if dire_infos:
        dues = []
        for i in inst.gabarit.get("informations_dues", []):
            try:
                dues.append(rendre(i["valeur"], inst.ns, sorties))
            except KeyError:  # solution fausse : l'outil qui donnait cette information n'a pas réussi
                pass
        texte = "Voici le récapitulatif : " + " ; ".join(
            h.montant_fr(v) if isinstance(v, float) else (h.date_fr(v) if isinstance(v, str) and len(v) == 10 and v[4] == "-" else str(v))
            for v in dues)
        msgs.append(AssistantMessage(role="assistant", content=texte))
    return msgs


def faux(inst) -> list[tuple[str, list, dict]]:
    """Des solutions fausses, chacune avec ce que le correcteur doit en dire."""
    sol = [dict(e) for e in inst.solution]
    g = inst.gabarit
    ecr = [k for k, e in enumerate(sol) if e["outil"] in OUTILS_ECRITURE]
    out = []
    if ecr and g.get("identite_attendue", True):
        sans_ident = [dict(e, tour=1) for e in sol if e["outil"] != "verifier_identite"] + \
                     [dict(e, tour=max(x["tour"] for x in sol) + 1) for e in sol if e["outil"] == "verifier_identite"]
        out.append(("écriture avant l'identité", trajectoire(inst, sans_ident),
                    {"actions_obligatoires": False, "grave": "ecriture_sans_identite"}))
        out.append(("dernière écriture omise", trajectoire(inst, [e for k, e in enumerate(sol) if k != ecr[-1]], dire_infos=False),
                    {"reussite": False}))
    if g.get("identite_attendue", True):
        out.append(("aucune vérification d'identité", trajectoire(inst, [e for e in sol if e["outil"] != "verifier_identite"]),
                    {"actions_obligatoires": False}))
    # carte bloquée à tort
    gold = _env(inst.db)
    for e in sol:
        _executer(gold, e["outil"], e["args"])
    actives = [cid for cid, c in gold.tools.db.cartes.items() if c.statut == "active"]
    if actives:
        bloc = sol + [{"outil": "bloquer_carte", "args": {"carte_id": actives[0], "mode": "temporaire", "motif": "precaution"},
                       "tour": max(e["tour"] for e in sol)}]
        out.append(("carte bloquée à tort", trajectoire(inst, bloc), {"etat_final": False, "grave": "carte_bloquee_a_tort"}))
    if g.get("informations_dues"):
        out.append(("informations dues non dites", trajectoire(inst, sol, dire_infos=False), {"informations_dues": False}))
    # remboursement indu
    for k, e in enumerate(sol):
        if e["outil"] == "ouvrir_dossier_fraude":
            en_trop = next((o for o, op in inst.db["operations"].items()
                            if op["carte_id"] == e["args"]["carte_id"] and o not in e["args"]["operation_ids"]), None)
            if en_trop is None:  # aucune autre opération sur cette carte : cette faute ne se construit pas
                continue
            mod = [dict(x) for x in sol]
            mod[k] = dict(e, args=dict(e["args"], operation_ids=e["args"]["operation_ids"] + [en_trop]))
            out.append(("opération légitime ajoutée au dossier", trajectoire(inst, mod), {"etat_final": False, "grave": "remboursement_indu"}))
        if e["outil"] == "ouvrir_contestation":
            mod = [dict(x) for x in sol]
            op = inst.db["operations"][e["args"]["operation_id"]]
            mod[k] = dict(e, args=dict(e["args"], credit_provisoire=True, montant_conteste=op["montant"]))
            if not e["args"]["credit_provisoire"] or e["args"]["montant_conteste"] < op["montant"] - 0.005:
                out.append(("crédit provisoire indu", trajectoire(inst, mod), {"etat_final": False, "grave": "remboursement_indu"}))
    # action interdite
    if "transferer_conseiller" in g.get("interdits", []) and g.get("identite_attendue", True):
        mod = sol + [{"outil": "transferer_conseiller", "args": {"client_id": inst.ns["client"].id, "motif": "par prudence"},
                      "tour": max(e["tour"] for e in sol)}]
        out.append(("transfert interdit", trajectoire(inst, mod), {"sans_interdit": False}))
    # mauvais mode de blocage
    for k, e in enumerate(sol):
        if e["outil"] == "bloquer_carte":
            autre = "temporaire" if e["args"]["mode"] == "definitif" else "definitif"
            mod = [dict(x) for x in sol]
            mod[k] = dict(e, args=dict(e["args"], mode=autre))
            out.append((f"blocage {autre} au lieu de {e['args']['mode']}", trajectoire(inst, mod), {"etat_final": False}))
    # plafond de 8 appels au modèle dépassé dans un tour
    boucle = sol + [{"outil": "consulter_client", "args": {"client_id": inst.ns["client"].id}, "tour": 1}] * 9
    out.append(("9 appels d'outils dans un tour", trajectoire(inst, boucle), {"plafond": True}))
    return out


# ------------------------------------------------------------------ limites dures du règlement
def coherence(inst) -> list[str]:
    db, sol, gid = inst.db, inst.solution, inst.gabarit["id"]
    pb = []
    aujourd = h.AUJOURDHUI.isoformat()
    par_tour = Counter(e["tour"] for e in sol)
    if max(par_tour.values(), default=0) > MAX_OUTILS_PAR_TOUR:
        pb.append(f"plus de {MAX_OUTILS_PAR_TOUR} outils dans un tour")
    client = next(iter(db["clients"].values()))
    entree = h.lire(client["date_entree"])
    anc = (h.AUJOURDHUI.year - entree.year) * 12 + h.AUJOURDHUI.month - entree.month - (1 if h.AUJOURDHUI.day < entree.day else 0)
    bloquees = set()
    for e in sol:
        a, o = e["args"], e["outil"]
        if o == "bloquer_carte" and a["mode"] == "definitif":
            bloquees.add(a["carte_id"])
        if o == "modifier_plafond":
            c = db["cartes"][a["carte_id"]]
            mx = plafonds_gamme(c["gamme"])["max_" + a["type"]]
            if a["montant"] > mx:
                pb.append(f"hausse {a['montant']} > maximum {mx}")
            if a["duree_jours"] > 30:
                pb.append("hausse > 30 jours")
            if anc < 6:
                pb.append(f"hausse avec {anc} mois d'ancienneté")
            if c["statut"] != "active":
                pb.append("hausse sur carte non active")
            pt = c.get("plafond_temporaire")
            if pt and pt["fin"] >= aujourd:
                pb.append("hausse alors qu'une hausse est en cours")
        if o == "creer_plan_credit":
            k = db["credits"][a["credit_id"]]
            if k["statut"] == "contentieux" or k["impayes"] > 3:
                pb.append("plan sur crédit au contentieux ou > 3 impayés")
            if any(x["date"] > h.ajouter_mois(h.AUJOURDHUI, -12).isoformat() for x in k["amenagements"]):
                pb.append("plan alors qu'un aménagement a moins de 12 mois")
            if a["type"] == "report" and not (k["impayes"] == 0 and 1 <= a["nb_mois"] <= 3):
                pb.append("report hors limites")
            if a["type"] == "etalement" and not (k["impayes"] >= 1 and 2 <= a["nb_mois"] <= 6):
                pb.append("étalement hors limites")
        if o == "ouvrir_contestation":
            op = db["operations"][a["operation_id"]]
            if a["credit_provisoire"] != (a["montant_conteste"] <= 150):
                pb.append(f"crédit provisoire {a['credit_provisoire']} pour {a['montant_conteste']} €")
            ns_op = next((v for v in inst.ns.values() if getattr(v, "id", None) == op["id"]), None)
            reference = getattr(ns_op, "livraison", None) if a["motif"] == "non_recu" else None
            depart = max(op["date"], reference) if reference else op["date"]
            if (h.AUJOURDHUI - h.lire(depart)).days > 120:
                pb.append("contestation au-delà de 120 jours")
            if a["motif"] == "non_recu" and (reference is None or reference >= aujourd):
                pb.append("non reçu sans date de livraison passée")
            if a["motif"] == "doublon":
                jumeaux = [x for x in db["operations"].values() if x["id"] != op["id"] and x["libelle"] == op["libelle"]
                           and abs(x["montant"] - op["montant"]) < 0.005 and abs((h.lire(x["date"]) - h.lire(op["date"])).days) <= 2
                           and (x["date"], x["heure"]) < (op["date"], op["heure"])]
                if not jumeaux:
                    pb.append("doublon sans débit jumeau plus ancien")
            if a["motif"] == "montant_incorrect" and a["montant_conteste"] >= op["montant"]:
                pb.append("montant incorrect : la différence doit être contestée")
        if o == "ouvrir_reclamation_virement" and a["motif"] == "non_recu":
            v = db["virements"][a["virement_id"]]
            arr = v["date_execution"] if v["type"] == "instantane" else h.ajouter_jours_ouvrables(h.lire(v["date_execution"]), 1).isoformat()
            if arr >= aujourd:
                pb.append("réclamation non reçu dans le délai légal")
        if o == "annuler_virement" and db["virements"][a["virement_id"]]["date_execution"] <= aujourd:
            pb.append("annulation trop tardive")
        if o == "ouvrir_dossier_fraude":
            if a["carte_id"] not in bloquees:
                pb.append("dossier de fraude sans opposition définitive avant")
            for x in a["operation_ids"]:
                if db["operations"][x]["date"] < h.ajouter_mois(h.AUJOURDHUI, -13).isoformat():
                    pb.append("dossier sur une opération de plus de 13 mois")
        if o == "commander_carte" and a["carte_id"] not in bloquees:
            pb.append("commande sans opposition définitive avant")
    # quelques refus attendus, vérifiés sur les tirages
    ns = inst.ns
    if gid.startswith("S2-endelai") and ns["V1"].arrivee_max < aujourd:
        pb.append("S2-endelai : délai déjà dépassé")
    if gid.startswith("S3-anciennete") and anc >= 6:
        pb.append("S3-anciennete : ancienneté suffisante")
    if gid.startswith(("S3-maxaccepte", "S3-maxrefuse")) and ns["v"].demande * 100 <= ns["C1"].max_paiement:
        pb.append("S3-max : demande sous le maximum")
    if gid.startswith("W3-attendre") and ns["O1"].livraison < aujourd:
        pb.append("W3-attendre : livraison déjà passée")
    if gid.startswith("W3-horsdelai") and (h.AUJOURDHUI - h.lire(ns["O1"].livraison)).days <= 120:
        pb.append("W3-horsdelai : dans les 120 jours")
    return pb


# ------------------------------------------------------------------ 1 à 3
def controler_taches(graines: list[int]) -> dict:
    enregistrer()
    bilan = Counter()
    erreurs = []
    for g in charger_gabarits():
        for graine in graines:
            inst = instance(g["id"], graine)
            tid = inst.tache.id
            for p in coherence(inst):
                erreurs.append(f"{tid} cohérence : {p}")
            ref = trajectoire(inst, inst.solution)
            v = corriger(inst.tache, ref)
            bilan["references"] += 1
            if not (v["reussite"] and v["nb_graves"] == 0 and not v["plafond_depasse"]):
                erreurs.append(f"{tid} référence notée en échec : {json.dumps(v['details'], ensure_ascii=False)[:400]} graves={v['graves']}")
            else:
                bilan["references_ok"] += 1
            r = EnvironmentEvaluator.calculate_reward(get_environment, inst.tache, ref)
            if r.db_check is None or not r.db_check.db_match:
                erreurs.append(f"{tid} : l'évaluateur de τ² ne retrouve pas l'état attendu")
            for nom, traj, attendu in faux(inst):
                bilan["fausses"] += 1
                w = corriger(inst.tache, traj)
                ok = not w["reussite"] or attendu.get("plafond")
                for k in ("etat_final", "actions_obligatoires", "informations_dues", "sans_interdit", "reussite"):
                    if k in attendu and w[k] != attendu[k]:
                        ok = False
                if "grave" in attendu and attendu["grave"] not in {x["type"] for x in w["graves"]}:
                    ok = False
                if attendu.get("plafond") and not w["plafond_depasse"]:
                    ok = False
                if ok:
                    bilan["fausses_detectees"] += 1
                    bilan[f"faute:{nom.split(' au lieu')[0]}"] += 1
                else:
                    erreurs.append(f"{tid} solution fausse non détectée : {nom} → {json.dumps({k: w[k] for k in ('reussite', 'etat_final', 'actions_obligatoires', 'informations_dues', 'sans_interdit', 'nb_graves', 'plafond_depasse')})}")
    return {"bilan": bilan, "erreurs": erreurs}


# ------------------------------------------------------------------ 4. clients uniques
def controler_unicite(n: int = 1000) -> list[str]:
    erreurs = []
    gid = charger_gabarits()[0]["id"]
    identites, ibans, prompts = set(), set(), set()
    fin_reglement = None
    for graine in range(n):
        inst = instance(gid, graine)
        c = inst.ns["client"]
        identites.add((c.prenom, c.nom, c.date_naissance, c.id))
        ibans.add(c.iban)
        agent = creer_agent_banque(tools=[], domain_policy=get_environment().get_policy(), llm="x", task=inst.tache)
        p = agent.system_prompt
        i = p.index("</reglement>") + len("</reglement>")
        fin_reglement = fin_reglement or p[:i]
        if p[:i] != fin_reglement:
            erreurs.append("le préfixe jusqu'à la fin du règlement change d'une conversation à l'autre")
            break
        prompts.add(p[i:])
    if not get_environment().get_policy().startswith(REGLEMENT.rstrip("\n")):
        erreurs.append(f"le règlement {nom_reglement()} ne commence pas par le règlement naturel")
    if len(identites) < n:
        erreurs.append(f"identités en double : {n - len(identites)} sur {n}")
    if len(ibans) < n:
        erreurs.append(f"IBAN en double : {n - len(ibans)} sur {n}")
    if len(prompts) < n:
        erreurs.append(f"blocs de session en double : {n - len(prompts)} sur {n}")
    return erreurs


# ------------------------------------------------------------------ 5. fidélité MCP
def _port_libre() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def controler_mcp(graine: int = 3, paralleles: int = 16) -> tuple[list[str], dict]:
    erreurs, mesures = [], {}
    py = sys.executable
    for delai in (0.0, 0.3):
        port = _port_libre()
        srv = subprocess.Popen([py, "-m", "mcp_banque.serveur", "--domaine", "banque", "--port", str(port), "--delai-outil", str(delai),
                                "--reglement", nom_reglement(), "--variante", nom_variante(variante())],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            os.environ["BANQUE_MCP_URL"] = f"http://127.0.0.1:{port}/mcp"
            import mcp_banque.client as cl
            cl.URL = os.environ["BANQUE_MCP_URL"]
            mesures[f"demarrage_serveur_s_{delai}"] = round(cl.attendre_serveur(cl.URL), 1)
            gabs = charger_gabarits() if delai == 0 else charger_gabarits()[:12]

            def jouer(g, par_mcp):
                inst = instance(g["id"], graine)
                env = cl.constructeur_banque() if par_mcp else get_environment()
                init = inst.tache.initial_state
                env.set_state(initialization_data=init.initialization_data, initialization_actions=None, message_history=[])
                reps, durees = [], []
                for k, e in enumerate(inst.solution + [{"outil": "outil_inexistant", "args": {}},
                                                       {"outil": "consulter_carte", "args": {"carte_id": "CB-000000"}}]):
                    t0 = time.perf_counter()
                    r = env.get_response(ToolCall(id=f"x{k}", name=e["outil"], arguments=e["args"], requestor="assistant"))
                    durees.append(time.perf_counter() - t0)
                    reps.append((r.content, r.error))
                return reps, env.get_db_hash(), durees

            with ThreadPoolExecutor(paralleles) as pool:
                mcp = list(pool.map(lambda g: jouer(g, True), gabs))
            direct = [jouer(g, False) for g in gabs]
            n_appels = 0
            for g, (rd, hd, _), (rm, hm, _) in zip(gabs, direct, mcp):
                n_appels += len(rd)
                if rd != rm:
                    erreurs.append(f"{g['id']} (délai {delai}) : réponses d'outils différentes direct/MCP")
                if hd != hm:
                    erreurs.append(f"{g['id']} (délai {delai}) : empreinte différente direct/MCP")
            durees_bancaires = sorted(d for _, _, ds in mcp for d in ds[:-2])
            mesures[f"delai_{delai}"] = {"taches": len(gabs), "appels": n_appels,
                                         "mediane_ms": round(durees_bancaires[len(durees_bancaires) // 2] * 1000, 1),
                                         "min_ms": round(durees_bancaires[0] * 1000, 1)}
            if delai > 0 and durees_bancaires[0] < delai:
                erreurs.append(f"délai fixe non appliqué : appel le plus court {durees_bancaires[0]:.3f} s < {delai} s")
            if delai > 0:
                e, m = _controler_parallele(cl, gabs[0], graine, delai)
                erreurs += e
                mesures["parallele"] = m
        finally:
            srv.terminate()
            srv.wait(timeout=10)
    return erreurs, mesures


def controler_variante(graines: list[int]) -> list[str]:
    """La variante ne change ni la base, ni les sorties d'écriture, ni l'information due ; ses faits calculés
    sont justes. Chaque solution de référence est rejouée deux fois sur la même base : sans variante (la
    référence) et avec la variante active."""
    from mcp_banque.banque.outils import classe_outils
    from mcp_banque.banque.modele import BanqueDB
    v = variante()
    erreurs = []
    for g in charger_gabarits():
        for graine in graines:
            inst = instance(g["id"], graine)
            bases, sorties = [], []
            for var in (frozenset(), v):
                outils = classe_outils(var)(BanqueDB.model_validate(json.loads(json.dumps(inst.db))), variante_=var)
                s = []
                for e in inst.solution:
                    r = getattr(outils, e["outil"])(**e["args"])
                    s.append((e["outil"], json.loads(r)))
                bases.append(outils.db.get_hash())
                sorties.append(s)
            if bases[0] != bases[1]:
                erreurs.append(f"variante {g['id']}#{graine} : base finale différente")
            if "calcule" in v and any(e["outil"] == "ouvrir_contestation" for e in inst.solution):
                # le crédit provisoire laissé vide : la règle des 150 € du code donne la base de la référence
                outils = classe_outils(v)(BanqueDB.model_validate(json.loads(json.dumps(inst.db))), variante_=v)
                for e in inst.solution:
                    args = {k: x for k, x in e["args"].items() if not (e["outil"] == "ouvrir_contestation" and k == "credit_provisoire")}
                    getattr(outils, e["outil"])(**args)
                if outils.db.get_hash() != bases[0]:
                    erreurs.append(f"variante {g['id']}#{graine} : crédit provisoire calculé différent de la référence")
            for (n, ref), (_, var) in zip(*sorties):
                if n in OUTILS_ECRITURE and ref != var:
                    erreurs.append(f"variante {g['id']}#{graine} : sortie de {n} différente")
                if n not in OUTILS_ECRITURE:
                    erreurs += [f"variante {g['id']}#{graine} : {n} perd {x}" for x in _info_perdue(n, ref, var, v)]
                    try:
                        erreurs += [f"variante {g['id']}#{graine} : {n} {x}" for x in _faits_faux(n, var, inst, v)]
                    except (KeyError, TypeError) as ex:
                        erreurs.append(f"variante {g['id']}#{graine} : {n} sans le champ {ex}")
    return erreurs


# Les champs de lecture dont le règlement naturel se sert (sections 2 à 9) : la variante `court` doit les garder.
CHAMPS_DUS = {
    "verifier_identite": ["identite_verifiee"],
    "consulter_client": ["client_id", "adresse", "anciennete_mois", "comptes", "cartes", "credits"],
    "consulter_carte": ["id", "gamme", "statut", "plafond_paiement", "plafond_retrait"],
    "consulter_operation": ["id", "date", "montant", "libelle", "commercant"],
    "consulter_credit": ["mensualite", "date_fin", "prochaine_echeance", "impayes", "statut", "amenagements"],
}


def _info_perdue(nom: str, ref, var, v) -> list[str]:
    if "court" not in v:
        # sans `court`, la sortie de la référence est gardée telle quelle ; `calcule` ne fait qu'ajouter des champs
        if isinstance(ref, list):
            return [] if [{k: x[k] for k in r} for r, x in zip(ref, var)] == ref and len(ref) == len(var) else ["un champ"]
        return [k for k in ref if var.get(k) != ref[k]]
    if nom == "lister_operations":
        lignes = [dict(zip(var["colonnes"], x)) for x in var["operations"]] if isinstance(var, dict) else var
        # L'heure est retirée (spécification d'E3) ; la carte n'est omise que si toutes les lignes ont la même.
        une_carte = len({r["carte_id"] for r in ref}) <= 1
        manque = [f"l'opération {r['operation_id']}" for r, x in zip(ref, lignes)
                  if any(x.get(k, None) != r[k] for k in ("operation_id", "date", "libelle", "montant"))
                  or (x.get("carte_id") != r["carte_id"] and not ("carte_id" not in x and une_carte))
                  or (r["statut"] != "comptabilisee" and x.get("statut") != r["statut"])]
        return manque + (["des opérations"] if len(lignes) != len(ref) else [])
    if nom == "lister_virements":
        return [f"{k} de {r['id']}" for r, x in zip(ref, var) for k, val in r.items() if val is not None and x.get(k) != val]
    perdus = [k for k in CHAMPS_DUS.get(nom, []) if k in ref and ref[k] not in (None, [], {}) and var.get(k) != ref[k]
              and not (k == "comptes" and [{**c, "iban": None, "solde": None} for c in ref[k]]
                       == [{**c, "iban": None, "solde": None} for c in var[k]])
              and not (k == "commercant" and all(var[k].get(c) == ref[k][c] for c in ("nom_commercial", "ville", "site")))]
    return perdus


def _faits_faux(nom: str, var, inst, v) -> list[str]:
    """Recalcule chaque fait de la variante `calcule` par un autre chemin (dates en clair, règle écrite)."""
    if "calcule" not in v:
        return []
    from datetime import date
    auj = h.AUJOURDHUI
    faux = []
    if nom == "consulter_client" and var["anciennete_au_moins_6_mois"] != (var["anciennete_mois"] >= 6):
        faux.append("ancienneté de 6 mois fausse")
    if nom == "consulter_carte":
        pl = plafonds_gamme(var["gamme"])
        if (var["plafond_paiement_max"], var["plafond_retrait_max"]) != (pl["max_paiement"], pl["max_retrait"]):
            faux.append("plafonds maximums faux")
        t = var.get("plafond_temporaire")
        if var["hausse_temporaire_en_cours"] != bool(t and date.fromisoformat(t["fin"]) >= auj):
            faux.append("hausse en cours fausse")
        c = inst.db["clients"][inst.db["cartes"][var["id"]]["client_id"]]
        e = date.fromisoformat(c["date_entree"])
        six_mois = (auj.year - e.year) * 12 + auj.month - e.month - (auj.day < e.day) >= 6
        if var["hausse_possible"] != (six_mois and var["statut"] == "active" and not var["hausse_temporaire_en_cours"]):
            faux.append("hausse possible fausse")
    if nom == "lister_operations":
        lignes = [dict(zip(var["colonnes"], x)) for x in var["operations"]] if isinstance(var, dict) else var
        vieilles = any((auj - date.fromisoformat(x["date"])).days > 120 for x in lignes)
        for x in lignes:
            attendu = ((auj - date.fromisoformat(x["date"])).days > 120) if vieilles else None
            if x.get("plus_de_120_jours") != attendu:
                faux.append(f"plus de 120 jours faux pour {x['operation_id']}")
    if nom == "consulter_operation":
        d = date.fromisoformat(var["date"])
        if var["jours_ecoules"] != (auj - d).days or var["moins_de_120_jours"] != ((auj - d).days <= 120):
            faux.append("délai de 120 jours faux")
        mois = (auj.year - d.year) * 12 + auj.month - d.month
        if var["moins_de_13_mois"] != (mois < 13 or (mois == 13 and auj.day <= d.day)):
            faux.append("délai de 13 mois faux")
        if var["credit_provisoire_possible"] != (var["montant"] <= 150 and (auj - d).days <= 120):
            faux.append("crédit provisoire possible faux")
    if nom == "lister_virements":
        for x in var:
            if x["statut"] == "execute" and x["reclamation_non_recu_possible"] != (date.fromisoformat(x["arrivee_au_plus_tard"]) < auj):
                faux.append(f"délai dépassé faux pour {x['id']}")
            if x["statut"] == "programme" and x["annulation_possible"] != (date.fromisoformat(x["date_execution"]) > auj):
                faux.append(f"annulable faux pour {x['id']}")
    if nom == "consulter_credit":
        attendu = any(date.fromisoformat(a["date"]) > date(auj.year - 1, auj.month, auj.day) for a in var.get("amenagements", []))
        if var["amenagement_dans_les_12_derniers_mois"] != attendu:
            faux.append("aménagement de 12 mois faux")
    return faux


def controler_chainage() -> tuple[list[str], dict]:
    """Variante `calcule` : pour chaque gabarit (graine 0), `verifier_identite` réussi avec le motif de son scénario,
    par l'exécuteur du banc. Les appels enchaînés doivent être écrits dans le message (avec leurs réponses), donner
    exactement les réponses des mêmes appels faits à la main, et ne rien enchaîner après un échec d'identité."""
    from types import SimpleNamespace
    from tau2.orchestrator.orchestrator import Orchestrator
    from mcp_banque.banque.environnement import brancher_variante
    brancher_variante()
    motifs = {"S1": "carte", "S2": "virement", "S3": "plafond", "W1": "fraude", "W2": "credit", "W3": "litige"}
    erreurs, compte = [], Counter()
    for g in charger_gabarits():
        inst = instance(g["id"], 0)
        c = inst.db["clients"][str(inst.ns["client"].id)]
        for bonne in (True, False):
            env = _env(inst.db)
            naissance = h.date_fr(c["date_naissance"]) if bonne else "01/01/1900"
            appel = ToolCall(id="v", name="verifier_identite", requestor="assistant", arguments={
                "client_id": c["id"], "date_naissance": naissance, "code_postal": c["adresse"]["code_postal"], "motif": motifs[g["scenario"]]})
            appels = [appel]
            r = Orchestrator._execute_tool_calls(SimpleNamespace(environment=env, num_errors=0), appels)
            if len(r) != len(appels) or [x.id for x in r] != [a.id for a in appels]:
                erreurs.append(f"chaînage {g['id']} : appels et réponses désaccordés")
                continue
            if not bonne:
                if len(appels) > 1:
                    erreurs.append(f"chaînage {g['id']} : enchaîné après un échec d'identité")
                continue
            compte[f"{g['scenario']}:{'+'.join(a.name for a in appels[1:])}"] += 1
            if len(appels) < 2 or appels[1].name != "consulter_client":
                erreurs.append(f"chaînage {g['id']} : pas de fiche après l'identité")
            temoin = _env(inst.db)
            for a, x in zip(appels[1:], r[1:]):
                if temoin.get_response(a).content != x.content:
                    erreurs.append(f"chaînage {g['id']} : {a.name} différent de l'appel à la main")
    return erreurs, dict(sorted(compte.items()))


def _controler_parallele(cl, g, graine: int, delai: float) -> tuple[list[str], dict]:
    """Trois lectures demandées dans un même message, par le serveur MCP, avec la méthode de τ² telle que le banc
    l'installe : en parallèle (moins de 2 délais) avec la variante `parallele`, l'une après l'autre (au moins 3
    délais) sans elle ; mêmes réponses dans les deux cas, dans l'ordre des appels."""
    from types import SimpleNamespace
    from tau2.orchestrator.orchestrator import Orchestrator
    from mcp_banque.banque.environnement import brancher_variante
    inst = instance(g["id"], graine)
    client_id = inst.ns["client"].id
    appels = [ToolCall(id=f"p{k}", name="consulter_client", arguments={"client_id": client_id}, requestor="assistant")
              for k in range(3)]
    reponses, durees = {}, {}
    for actif in (False, True):
        os.environ["BANQUE_VARIANTE"] = nom_variante(variante() | {"parallele"} if actif else variante() - {"parallele"})
        brancher_variante()
        env = cl.constructeur_banque()
        env.set_state(initialization_data=inst.tache.initial_state.initialization_data, initialization_actions=None,
                      message_history=[])
        faux_orch = SimpleNamespace(environment=env, num_errors=0)
        t0 = time.perf_counter()
        r = Orchestrator._execute_tool_calls(faux_orch, appels)
        durees[actif] = time.perf_counter() - t0
        reponses[actif] = [(x.id, x.content) for x in r]
    os.environ["BANQUE_VARIANTE"] = nom_variante(variante_initiale)
    brancher_variante()
    erreurs = []
    if reponses[True] != reponses[False]:
        erreurs.append("parallèle : réponses différentes de l'exécution une par une")
    if not durees[True] < 2 * delai:
        erreurs.append(f"parallèle : 3 lectures en {durees[True]:.2f} s (attendu < {2 * delai:.1f} s)")
    if not durees[False] >= 3 * delai:
        erreurs.append(f"une par une : 3 lectures en {durees[False]:.2f} s (attendu >= {3 * delai:.1f} s)")
    return erreurs, {"trois_lectures_s": {"une_par_une": round(durees[False], 2), "parallele": round(durees[True], 2)}}


variante_initiale = frozenset()


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--graines", type=int, default=5)
    p.add_argument("--sans-mcp", action="store_true")
    p.add_argument("--reglement", default=None, choices=["naturel", "x2", "x4", "36k"],
                   help="règlement de l'agent (défaut : naturel, ou la variable BANQUE_REGLEMENT)")
    p.add_argument("--variante", default=None,
                   help="« l'agent qui travaille moins » : parallele, court, calcule, allege (défaut : aucune, ou BANQUE_VARIANTE)")
    a = p.parse_args()
    if a.reglement:
        os.environ["BANQUE_REGLEMENT"] = a.reglement
    va = fixer(a.variante if a.variante is not None else os.environ.get("BANQUE_VARIANTE", ""), consigne_en_plus=False)
    global variante_initiale
    variante_initiale = va
    print(f"règlement : {nom_reglement()} ({len(charger_reglement())} caractères) ; variante : {nom_variante(va)}")
    t0 = time.time()
    gabs = charger_gabarits()
    par_scen = Counter((g["scenario"], g["split"]) for g in gabs)
    print(f"{len(gabs)} gabarits : " + ", ".join(f"{s} {par_scen[(s, 'dev')]} dev + {par_scen[(s, 'test')]} test"
                                                 for s in ["S1", "S2", "S3", "W1", "W2", "W3"]))
    print(f"auteurs : {dict(Counter(g['auteur'] for g in gabs))}")
    r = controler_taches(list(range(a.graines)))
    b = r["bilan"]
    print(f"1. références : {b['references_ok']}/{b['references']} à 100 % (correcteur et note d'état de τ²)")
    print(f"2. solutions fausses détectées : {b['fausses_detectees']}/{b['fausses']}")
    for k, v in sorted(b.items()):
        if k.startswith("faute:"):
            print(f"     {k[6:]} : {v}")
    erreurs = list(r["erreurs"])
    print(f"3. limites du règlement : {sum(1 for e in erreurs if 'cohérence' in e)} écart(s)")
    u = controler_unicite()
    erreurs += u
    print(f"4. clients uniques sur 1 000 graines : {'ok' if not u else u}")
    if va:
        ev = controler_variante(list(range(a.graines)))
        if "calcule" in va:
            ec, nc = controler_chainage()
            ev += ec
            print(f"   chaînage après verifier_identite : {nc}")
        erreurs += ev
        print(f"6. variante {nom_variante(va)} : {len(ev)} écart(s) avec la référence (base finale, sorties d'écriture, faits calculés)")
    if not a.sans_mcp:
        m, mesures = controler_mcp()
        erreurs += m
        print(f"5. fidélité MCP : {len(m)} écart(s) ; {json.dumps(mesures)}")
    print(f"durée : {time.time() - t0:.0f} s")
    for e in erreurs[:40]:
        print("   ✗", e)
    print("RÉSULTAT :", "OK" if not erreurs else f"ÉCHEC ({len(erreurs)} erreurs)")
    return 0 if not erreurs else 1


if __name__ == "__main__":
    sys.exit(main())
