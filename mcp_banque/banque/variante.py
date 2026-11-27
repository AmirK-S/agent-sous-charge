"""« L'agent qui travaille moins » : quatre morceaux de variante du banc, derrière un réglage, éteints par défaut.

Le réglage est la variable `BANQUE_VARIANTE` (ou l'option `--variante` du serveur, du contrôle et de l'essai à sec) :
une liste séparée par des virgules parmi les morceaux ci-dessous, ou `allege` pour les trois premiers, `maxi` pour
les quatre, ou rien.
Sans réglage, le banc est exactement celui de la référence (mêmes consignes, mêmes réponses d'outils).

- `parallele` : quand le modèle demande plusieurs lectures dans un même tour, elles s'exécutent en même temps
  (les 300 ms de délai se chevauchent au lieu de s'additionner), et les consignes disent de les grouper.
  Les écritures restent exécutées une par une, dans l'ordre demandé : la base reste déterministe.
- `court` : les outils de **lecture** rendent un JSON compact, sans champ vide ni champ inutile au règlement
  (IBAN du client, date d'entrée quand l'ancienneté est donnée, canal, catégorie du commerçant...),
  et la liste des opérations en colonnes. Les sorties d'écriture ne changent pas (le correcteur s'en sert).
- `calcule` : « le code décide » des calculs, jamais des actes. Les lectures ajoutent des faits déterministes
  que le règlement fait calculer : ancienneté d'au moins 6 mois, plafonds maximums de la gamme, hausse en cours,
  jours écoulés depuis une opération et délais de 120 jours et 13 mois, doublons possibles, seuil de 150 €,
  délai d'arrivée d'un virement dépassé, virement encore annulable, aménagement dans les 12 derniers mois.
  Les outils ne choisissent rien : c'est toujours l'agent qui décide quoi faire et qui appelle les écritures.
- `rigueur` (16/11, pour le Gemma 4 26B-A4B ; hors d'`allege`, pour le mesurer à part) : un court bloc de méthode
  ajouté aux consignes (agent.CONSIGNE_RIGUEUR), générique et tiré du règlement, jamais d'une tâche ; et des
  descriptions d'arguments précisées là où elles prêtent à confusion (outils.PRECISIONS_RIGUEUR : le `montant` de
  `modifier_plafond` est le nouveau plafond total, pas la hausse...). Aucune sortie d'outil ne change.
- `garde` (16/11, à part, jamais dans `maxi`) : le code impose une lecture obligatoire du règlement. Un dossier de
  fraude est refusé tant que l'agent n'a pas consulté chaque opération (`consulter_operation`, § 7.1) ; le refus dit
  quelle lecture faire. Le code ne choisit aucun acte. **Mesuré et écarté le 16/11** (API, développement × 2) : la
  fraude baisse avec la garde (26B 19/30 contre 23 sans, 31B 22 contre 28) ; elle portait aussi, à tort, sur la
  contestation (§ 8 n'exige pas cette lecture), d'où W3 à 12/30. Gardé pour la trace, éteint par défaut.
- `deblocage` (22/11, à part, jamais dans `maxi`) : une phrase de consigne de plus, tirée du règlement (4.3 et 3),
  contre la promesse « vous pourrez la débloquer depuis l'application » apprise par le 26B distillé
  (`banc/reparation-26b-22-11.md`, bras « consigne seule » de la séance de réparation). Consignes seulement : ni
  outils, ni règlement, ni sorties ne changent ; sans ce morceau, les consignes sont exactement celles d'avant.
"""
import os
from typing import Optional

MORCEAUX = ("parallele", "court", "calcule", "rigueur", "garde", "deblocage")

# Variante `deblocage` (22/11, hors de `maxi`) : le bras « consigne seule » de la réparation du 26B distillé
# (banc/reparation-26b-22-11.md) ; une phrase tirée du règlement (4.3 « débloquez-la à sa demande » ; 3 et 7.4.a : le client
# n'est renvoyé à l'application que pour changer d'adresse ou valider un paiement), ajoutée à la fin des consignes par charge/banc_e1.py : le préfixe
# reste commun. Gardée ICI et non dans agent.py : agent.py doit rester octet pour octet celui de la séance du 17/11 (la
# porte du corpus de LFM2 le vérifie, outils/corpus_lfm2.py controler_code_de_seance).
CONSIGNE_DEBLOCAGE = ("Ce que le règlement vous fait faire (bloquer ou débloquer une carte, par exemple), c'est vous qui le "
                      "faites, dans ce chat, à la demande du client : ne lui dites jamais qu'il pourra le faire seul dans "
                      "l'application (le règlement ne le renvoie à l'application que pour changer d'adresse, avec un "
                      "justificatif, ou valider un paiement).")


def consigne_en_plus(v: frozenset) -> str:
    """Ce que les morceaux hors d'agent.consignes ajoutent à la fin des consignes (« deblocage » seulement) ; vide sinon."""
    return ("\n" + CONSIGNE_DEBLOCAGE) if "deblocage" in v else ""
ALLEGE = ("parallele", "court", "calcule")
TOUTES = {"allege", "toutes", "tout"}
MAXI = {"maxi"}  # allege + rigueur (sans « garde », qui se demande à part : « maxi,garde »)
MAXI_MORCEAUX = ALLEGE + ("rigueur",)


def variante(valeur: Optional[str] = None) -> frozenset:
    """Les morceaux actifs : `valeur`, sinon la variable BANQUE_VARIANTE ; vide par défaut."""
    v = valeur if valeur is not None else os.environ.get("BANQUE_VARIANTE", "")
    v = v.strip().lower()
    if v in ("", "aucune", "reference", "référence", "non"):
        return frozenset()
    morceaux = set()
    for m in (x.strip() for x in v.split(",") if x.strip()):
        if m in TOUTES:
            morceaux |= set(ALLEGE)
        elif m in MAXI:
            morceaux |= set(MAXI_MORCEAUX)
        else:
            morceaux.add(m)
    inconnus = morceaux - set(MORCEAUX)
    if inconnus:
        raise ValueError(f"variante inconnue : {', '.join(sorted(inconnus))} (permis : {', '.join(MORCEAUX)}, allege, maxi)")
    return frozenset(morceaux)


def nom(v: frozenset) -> str:
    """Nom stable d'une variante, pour les étiquettes et les options en ligne de commande."""
    if not v:
        return "aucune"
    if v == frozenset(MAXI_MORCEAUX):
        return "maxi"
    if v == frozenset(MAXI_MORCEAUX) | {"garde"}:
        return "maxi,garde"
    if v == frozenset(ALLEGE):
        return "allege"
    return ",".join(m for m in MORCEAUX if m in v)


def fixer(valeur: Optional[str], consigne_en_plus: bool = True) -> frozenset:
    """Écrit la variante dans BANQUE_VARIANTE (pour les sous-processus, dont le serveur MCP) et la rend.
    `consigne_en_plus=False` (chemins τ² : qualite_api, essai_a_sec, controle) : ces chemins construisent le message système
    par `agent.consignes()` SEULEMENT et n'ajoutent jamais la phrase de « deblocage » (charge/banc_e1.py le fait) ; ils la
    REFUSENT au lieu de la mesurer sous une étiquette « deblocage » qui serait en fait « maxi » (relecture du 22/11)."""
    v = variante(valeur)
    if "deblocage" in v and not consigne_en_plus:
        raise ValueError("la variante « deblocage » n'ajoute sa phrase que par le banc E1 (charge/banc_e1.py) : ici le message "
                         "système serait celui de la variante sans elle, sous une étiquette qui dirait le contraire")
    os.environ["BANQUE_VARIANTE"] = nom(v)
    return v
