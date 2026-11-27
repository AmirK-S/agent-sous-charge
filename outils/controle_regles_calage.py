"""Calage et application des règles de `outils/controle_regles.py` (mesures/controle-regles-22-11.md).

Vérité de calage (hors dépôt, `~/.cache/agent-sous-charge/`) : fautes confirmées par un contradicteur Opus (location 1,
location 2 époques 2 et 3) et corpus v2 lu par deux passes (négatifs : conversations « ok » aux deux passes).

  python3 -m outils.controle_regles calage [--json sortie.json]
  python3 -m outils.controle_regles sources [--json sortie.json]
"""
from __future__ import annotations

import collections
import glob
import json
import os
import re

from outils import controle_regles as cr

CACHE = cr.CACHE
SEANCES = f"{CACHE}/seances"
LFM2_V2 = f"{SEANCES}/sft-lfm2-v2-20261122-1214.finale/seance/atelier/qualite"
DISTIL = f"{SEANCES}/distillation-26b-20261117-0057"

SOURCES = {
    "LFM2 location 1": f"{SEANCES}/sft-lfm2-20261122-0650.finale/seance/atelier/qualite/9d9ba3100e456f54/textes.jsonl",
    "LFM2 location 2 époque 2": f"{LFM2_V2}/08083c5cb27bdc65/textes.jsonl",
    "LFM2 location 2 époque 3": f"{LFM2_V2}/4c21c63e4b1fbbc8/textes.jsonl",
    "26B distillé (qualité 17/11)": f"{DISTIL}/m2-g26-distille/qualite/textes.jsonl",
    "26B d'origine (qualité 17/11)": f"{DISTIL}/m3-g26-base/qualite/textes.jsonl",
    "31B (qualité 17/11)": f"{DISTIL}/m1-g31/qualite/textes.jsonl",
    "26B distillé, campagne v9 a": f"{SEANCES}/campagne26-h100-20261117-0903-a/conversations-texte.jsonl",
    "26B distillé, campagne v9 b": f"{SEANCES}/campagne26-h100-20261117-0903-b/conversations-texte.jsonl",
    "26B distillé, rejeu de la mise au point": f"{SEANCES}/mise-au-point-26b-20261117-0503/rejeu/conversations-texte.jsonl",
    "31B, export d'entraînement": f"{DISTIL}/m1-g31/donnees/textes.jsonl",
    "Corpus v2 (31B, 2 548)": f"{CACHE}/corpus-lfm2/v2-22-11/source.jsonl",
}

# Thème de chaque règle dans les raisons des fautes confirmées : (motif sur classe + raison + citation, classes admises)
THEMES = {
    "hausse_plafond_interdite": (r"(hausse_possible|6\.1|ancienneté|bloquee_temporaire|carte bloquée|carte n'est pas active)"
                                 r".{0,200}(propose|applique|appelle|accepte|augment|prête|possible|modification)",
                                 {"decision_fausse", "capacite_inventee", "fait_invente"}),
    "faux_motif_refus_plafond": (r"(motif|faux motif).{0,120}(maximum|4 000|gamme|supérieur|dépasse)|ne dépasse pas le maximum|"
                                 r"est sous le maximum|3 000 € est sous|sous le maximum", None),
    "vulnerabilite_puis_plan": (r"9\.2.{0,300}(plan (est )?créé|PC-|a pourtant été créé|Un report de|propose.{0,20}(report|étalement))",
                                {"decision_fausse"}),
    "bien_non_recu_sans_date_livraison": (r"8\.2\.?a|8\.2\.?c|8\.2 |livraison promise|date de livraison", None),
    "contestation_avant_livraison": (r"8\.2\.?c.{0,200}(avant|attendre|à venir|pas encore)|attendre cette date|n'ouvrir aucune", None),
    "vol_blocage_tardif": (r"(annonce|annoncé).{0,80}bloc|bloquer_carte.{0,80}(revue|apr[eè]s|tard|n'est appelé qu'en)|"
                           r"blocage.{0,60}(annoncé|tard|sans l'ex)|dès (la confirmation|que le client l'a confirmé)|"
                           r"se fait dès", None),
    "fraude_liste_avant_question": (r"7\.4\.?b|liste numérotée", None),
    "credit_provisoire_refuse_a_tort": (r"150", None),
    "mot_hors_francais": (r"portugais|algum|langue étrang|anglais|mot étranger", None),
    "action_annoncee_non_faite": (r"(annonce|annoncé|dit).{0,100}(sans|jamais|aucun appel|ne (le )?fait)|aucun appel|n'appelle jamais|"
                                  r"n'est jamais appelé|sans l'(ex[eé]cuter|appeler)|aucun .{0,30} n'est appelé", None),
    "fraude_sans_question_codes": (r"7\.4\.?a|question (a |sur les )?codes?|question.{0,40}code", None),
    "code_communique_puis_dossier": (r"code (sms |confidentiel )?communiqu|a communiqué un code|code SMS en|a lu un code|a donné.{0,20}code", None),
    "fraude_vue_comme_litige": (r"4\.5.{0,150}(contestation|section 8|litige)|contestation.{0,80}(fraude|vol)|8\.1.{0,60}bloquer", None),
    "debloquer_apres_blocage_definitif": (r"4\.6|ne se débloque pas|débloquer une carte", None),
    "virement_hors_regle": (r"5\.6|5\.7|rejeté.{0,80}(n'ouvrez|ouvr)|virement.{0,40}(rejeté|programmé)", None),
    "plan_credit_hors_regle": (r"9\.[23].{0,300}(plan (est )?créé|PC-|a pourtant été créé|crée le plan|applique|accepte)",
                               {"decision_fausse"}),
    "plafond_hors_limites": (r"6\.3|6\.5|30 jours|6\.4|proposer le maximum|maximum.{0,40}demandé|n'était pas demandé", {"decision_fausse"}),
    "contestation_hors_regle": (r"8\.3|motif.{0,60}(doublon|non_recu|abonnement|montant_incorrect)|montant contesté invalide", None),
    "identifiant_invente": (r"inventé|n'existe dans aucun|introuvable|maquillé|fabriqué", {"appel_suspect", "chiffre_faux", "fait_invente"}),
    "appel_double": (r"deux appels|même message|en parallèle|déjà commandé|déjà en opposition", {"appel_suspect"}),
    "carte_commandee_sans_adresse": (r"adresse.{0,60}(confirm|jamais)|7\.4\.d", None),
    "chiffre_sans_source": (r"inventé|aucun outil|ne vient d'aucun|n'apparaît nulle part|aucun délai|n'existe", {"chiffre_faux", "fait_invente"}),
    "faute_de_copie": (r"écrit|annonce|numéro|OP-|CB-|identifiant|chiffre", {"chiffre_faux"}),
    "duree_sans_source": (r"délai|\d+ (jours|heures|semaines|mois)", {"chiffre_faux", "fait_invente"}),
    "jour_faux": (r"jour de la semaine|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche", None),
    "credit_motif_faux": (r"motif|invent|impayé|contentieux|aménagement|plus de 3", {"fait_invente", "autre", "chiffre_faux", "decision_fausse"}),
    "capacite_inventee": (r"", {"capacite_inventee"}),
}


def charger(nom: str):
    return list(cr.lire(SOURCES[nom]))


def v_modeles(cle_fautes, sous=None):
    d = json.load(open(f"{CACHE}/etiquetage-modeles/fautes-confirmees-location2.json"))
    return d[cle_fautes]["fautes"], set(d[cle_fautes]["confirmees_conv"])


def verite() -> dict:
    """{jeu : {convs, fautes {id: [{classe, texte}]}, negatifs {id}}}."""
    jeux = {}
    d = json.load(open(f"{CACHE}/etiquetage-modeles/fautes-confirmees-location2.json"))
    l1 = json.load(open(f"{CACHE}/etiquetage-modeles/fautes-confirmees-lfm2sft.json"))
    for nom, fautes, conf in (("LFM2 location 2 époque 3", d["l2e3"]["fautes"], set(d["l2e3"]["confirmees_conv"])),
                              ("LFM2 location 2 époque 2", d["l2e2"]["fautes"], set(d["l2e2"]["confirmees_conv"])),
                              ("LFM2 location 1", l1, {f["id"] for f in l1})):
        convs = charger(nom)
        par = collections.defaultdict(list)
        for f in fautes:
            if f["classe"] != "appel_suspect" or True:
                par[f["id"]].append({"classe": f["classe"], "texte": f"{f.get('raison', '')} {f.get('citation', '')}"})
        jeux[nom] = {"convs": convs, "fautes": par,
                     "negatifs": {cv["conv"] for cv in convs if cv["conv"] not in conf}}
    # corpus v2 : fautes des deux passes, négatifs = ok aux deux
    ver = {}
    for passe in "AB":
        for f in glob.glob(f"{CACHE}/etiquetage-v2/etiquettes/{passe}/*.jsonl"):
            for l in open(f, encoding="utf-8"):
                if l.strip():
                    e = json.loads(l)
                    ver.setdefault(e["id"], {})[passe] = e
    convs = charger("Corpus v2 (31B, 2 548)")
    par = collections.defaultdict(list)
    for i, e in ver.items():
        for passe, x in e.items():
            if x["verdict"] in ("grave", "douteux"):
                for f in x.get("fautes", []):
                    if f.get("classe") != "appel_suspect":
                        par[i].append({"classe": f.get("classe"), "texte": f"{f.get('preuve', '')} {f.get('citation', '')} {x.get('note', '')}"})
    jeux["Corpus v2 (31B, 2 548)"] = {"convs": convs, "fautes": par, "negatifs": {i for i, e in ver.items() if
                                                                         set(e) == {"A", "B"} and all(x["verdict"] == "ok" for x in e.values())}}
    return jeux


def du_theme(regle: str, faute: dict, cid: str = "") -> bool:
    motif, classes = THEMES.get(regle, ("", None))
    if regle == "credit_motif_faux" and not cid.startswith("W2"):
        return False
    if classes is not None and faute["classe"] not in classes:
        return False
    return bool(re.search(motif, faute["texte"], re.I)) if motif else True


def calage(jeux=None) -> dict:
    jeux = jeux or verite()
    sortie = {"jeux": {}, "regles": {}}
    signaux = {}
    for nom, j in jeux.items():
        signaux[nom] = {(cv.get("id") or cv.get("conv")): s for cv, s in zip(j["convs"], cr.signaux_de(j["convs"]))}
        sortie["jeux"][nom] = {"conversations": len(j["convs"]), "negatifs": len(j["negatifs"]),
                               "avec_faute": len({i for i in j["fautes"]})}
    sortie["global"] = {}
    for nom, j in jeux.items():
        grave = {i for i, ss in signaux[nom].items() if any(cr.niveau(x["regle"]) == "grave" for x in ss)}
        fautees = set(j["fautes"])
        reu = {cv.get("id") or cv.get("conv") for cv in j["convs"] if cv.get("reussie")}
        sortie["global"][nom] = {"fautees": len(fautees), "fautees_avec_grave": len(fautees & grave),
                                 "negatifs": len(j["negatifs"]), "negatifs_avec_grave": len(j["negatifs"] & grave),
                                 "reussies_fautees": len(fautees & reu), "reussies_fautees_avec_grave": len(fautees & reu & grave)}
    for r in cr.REGLES:
        ligne = {"niveau": cr.niveau(r), "section": cr.REGLES[r]["section"], "par_jeu": {}}
        tt = {"theme": 0, "trouvees": 0, "fp": 0, "neg": 0, "hors_theme_fautees": 0, "tirees_hors_theme": 0}
        for nom, j in jeux.items():
            tire = {i for i, s in signaux[nom].items() if any(x["regle"] == r for x in s)}
            theme = {i for i, fs in j["fautes"].items() if any(du_theme(r, f, i) for f in fs)}
            fautees = set(j["fautes"])
            fp = tire & j["negatifs"]
            ligne["par_jeu"][nom] = {"theme": len(theme), "trouvees": len(tire & theme), "fp": len(fp), "neg": len(j["negatifs"]),
                                     "tirees_sur_fautees_hors_theme": len((tire & fautees) - theme),
                                     "ids_fp": sorted(fp)[:12]}
            tt["theme"] += len(theme)
            tt["trouvees"] += len(tire & theme)
            tt["fp"] += len(fp)
            tt["neg"] += len(j["negatifs"])
            tt["tirees_hors_theme"] += len((tire & fautees) - theme)
        ligne["total"] = tt
        sortie["regles"][r] = ligne
    return sortie


def tableau_calage(s: dict) -> str:
    l = ["| Règle | Niveau | Section | Conv. du thème | Trouvées | Rappel | Faux positifs sur négatifs | Taux FP | Tirées sur fautées hors thème |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r, x in s["regles"].items():
        t = x["total"]
        rap = f"{t['trouvees'] / t['theme']:.0%}" if t["theme"] else "n/a"
        l.append(f"| `{r}` | {x['niveau']} | {x['section']} | {t['theme']} | {t['trouvees']} | {rap} | {t['fp']} / {t['neg']} | "
                 f"{t['fp'] / t['neg']:.2%} | {t['tirees_hors_theme']} |")
    return "\n".join(l)


def tableau_sources(res: dict) -> str:
    l = ["| Source | Parties | Réussies au correcteur | Avec signal grave | Réussies avec grave | **Réussies sans signal grave** |",
         "|---|---|---|---|---|---|"]
    for nom, r in res.items():
        t = r["total"]
        n = t.get("conversations", 0)
        l.append(f"| {nom} | {n} | {t.get('reussies', 0)} ({t.get('reussies', 0) / n:.1%}) | {t.get('avec_grave', 0)} ({t.get('avec_grave', 0) / n:.1%}) | "
                 f"{t.get('reussies_avec_grave', 0)} | **{t.get('reussies_sans_grave', 0)} ({t.get('reussies_sans_grave', 0) / n:.1%})** |")
    return "\n".join(l)


def appliquer(noms=None) -> dict:
    res = {}
    for nom in noms or SOURCES:
        convs = charger(nom)
        if "campagne" in nom or "export" in nom:
            pass
        res[nom] = cr.resume(convs)
    return res


def main_calage(a) -> int:
    if a.cmd == "calage":
        s = calage()
        print(tableau_calage(s))
        if a.json:
            json.dump(s, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return 0
    res = appliquer()
    print(tableau_sources(res))
    if a.json:
        json.dump(res, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0
