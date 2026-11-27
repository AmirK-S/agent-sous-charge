"""Modèle de capacité : combien de clients une carte sert sous le seuil de 10 s (E0, puis E3).

Deux parties dans ce fichier.

Partie A (E0, 04/11, inchangée) : le modèle de coin de table et son calage sur la nuit du
22/10 (L40S, Mistral Small 3.2). Gardée telle quelle pour que ses chiffres restent
vérifiables (k_dec = 2,5 ; contrôle à 120 conversations par heure), voir
`outils/test_modele_capacite.py`.

Partie B (E3, 08/11) : le modèle reparamétré, comme demandé en I5 de `banc/RELECTURE-FABLE.md`.
  - Les deux modèles candidats sont décrits depuis leur `config.json` Hugging Face (révision
    notée), y compris les couches à fenêtre glissante de Gemma 4 31B.
  - Le délai est compté : le lot actif se déduit de la loi de Little appliquée aux requêtes
    en décodage, le tour se calcule (appels, préremplissage, délai d'outil de 300 ms), et le
    débit retenu est le plus grand qui tient le tour sous le seuil.
  - La mémoire de la carte est une contrainte : au-delà de la place du cache, les conversations
    qui réfléchissent perdent leur cache et le recalculent au tour suivant.
  - La limite physique de la section 9 du protocole est écrite en code (`limite_physique`).
Tous les chiffres et leurs sources sont dans `banc/kernel-plan.md`.

Usage : python3 outils/modele_capacite.py          (tables de E3)
        python3 outils/modele_capacite.py --e0     (tables d'origine de E0)
Tests : python3 -m unittest outils/test_modele_capacite.py -v
"""
import json
import math
import pathlib
import statistics as st
import sys
from dataclasses import dataclass, replace

# =====================================================================================
# Partie A : modèle de E0 (04/11), inchangé
# =====================================================================================

ICI = pathlib.Path(__file__).resolve().parent.parent

# Mistral Small 3.2 24B (config Hugging Face) ; KV en BF16 : 2 x 40 x 8 x 128 x 2 octets.
MODELE = dict(params=24e9, couches=40, tetes=32, dim_tete=128, tetes_kv=8)
KV_OCTETS_BF16 = 2 * 40 * 8 * 128 * 2  # 163 840 octets par token

CARTES = {
    # bande passante (o/s), FP8 dense (FLOP/s), BF16 dense (FLOP/s), tokens de cache KV en BF16
    "L40S": dict(bp=864e9, fp8=733e12, bf16=362e12, kv_tokens=97_712),   # 97 712 mesuré (P1.1)
    "H100": dict(bp=3.35e12, fp8=1979e12, bf16=989e12, kv_tokens=270_000),  # estimé : 44 Go libres
}
PCIE = 25e9  # o/s, PCIe 4 x16 utile, pour le déchargement du cache vers l'hôte


def flops_prefill(debut, fin):
    """FLOP pour pré-remplir les positions [debut, fin) : partie linéaire + attention causale."""
    n = fin - debut
    lin = 2 * MODELE["params"] * n
    att = 4 * MODELE["couches"] * MODELE["tetes"] * MODELE["dim_tete"] * (fin**2 - debut**2) / 2
    return lin, att


def secondes_gpu(appels, carte, prefixe, garde, cascade=False, kv_fp8=False, lot=16, decharge=False,
                 k_pre=1.0, k_dec=1.0):
    """Temps GPU idéal d'une conversation.

    appels : liste de (contexte_avant_appel, tokens_generes) ; le contexte inclut le préfixe partagé.
    garde : part des appels dont le cache propre au client a survécu depuis l'appel précédent.
    """
    c = CARTES[carte]
    kv = KV_OCTETS_BF16 / (2 if kv_fp8 else 1)
    t = 0.0
    precedent = prefixe
    for ctx, sortie in appels:
        # pré-remplissage : le neuf si le cache a survécu, sinon tout le contexte propre au client
        debut_garde = precedent
        debut_evince = prefixe
        for part, debut in ((garde, debut_garde), (1 - garde, debut_evince)):
            if part <= 0:
                continue
            lin, att = flops_prefill(min(debut, ctx), ctx)
            t += k_pre * part * (lin / c["fp8"] + att / c["bf16"])
        if decharge and garde > 0:
            t += garde * (ctx - prefixe) * kv / PCIE  # recharger le cache depuis l'hôte
        # décodage : poids lus une fois par pas, partagés par le lot ; cache lu par séquence
        lu_par_seq = (ctx - prefixe if cascade else ctx) * kv
        prefixe_par_seq = (prefixe * kv / lot) if cascade else 0
        t += k_dec * sortie * (MODELE["params"] / lot + lu_par_seq + prefixe_par_seq) / c["bp"]
        precedent = ctx + sortie
    return t


def capacite(appels, carte, prefixe, duree_s, k, kv_fp8=False, decharge=False, cascade=False, lot=16):
    """Conversations par heure à saturation, avec la mémoire de cache comme contrainte (point fixe).

    k = (k_pre, k_dec).
    """
    c = CARTES[carte]
    tokens_kv = c["kv_tokens"] * (2 if kv_fp8 else 1)
    propre_moyen = st.mean(ctx - prefixe for ctx, _ in appels) if appels else 0
    garde = 1.0
    for _ in range(50):
        s = secondes_gpu(appels, carte, prefixe, garde, cascade, kv_fp8, lot, decharge, k_pre=k[0], k_dec=k[1])
        debit = 1 / s  # conversations par seconde
        ouvertes = debit * duree_s
        if decharge:
            garde_nouv = 1.0
        else:
            place = max(0.0, tokens_kv - prefixe)
            garde_nouv = min(1.0, place / max(1.0, ouvertes * propre_moyen))
        if abs(garde_nouv - garde) < 1e-4:
            break
        garde = 0.5 * garde + 0.5 * garde_nouv
    return debit * 3600, ouvertes, garde


def conversations_22_10():
    """Appels réels (contexte, tokens générés) des 154 conversations notées au repos du 22/10."""
    d = json.loads((ICI / "mesures/p0/repos-mistral-results.json").read_text())
    convs = []
    for s in d["simulations"]:
        appels = [m for m in s["messages"] if m["role"] == "assistant" and m.get("usage")]
        if appels:
            convs.append([(m["usage"]["prompt_tokens"], m["usage"]["completion_tokens"]) for m in appels])
    return convs


def conversation_type(prefixe, tours_client=6, appels_par_tour=2, entree_par_appel=200,
                      sortie_par_appel=70, donnees_client=500):
    """Conversation synthétique du futur banc : préfixe partagé, peu d'outils, résultats courts."""
    appels, ctx = [], prefixe + donnees_client
    for _ in range(tours_client * appels_par_tour):
        ctx += entree_par_appel
        appels.append((ctx, sortie_par_appel))
        ctx += sortie_par_appel
    return appels


def calage_22_10():
    """Les deux facteurs d'efficacité de E0, et le contrôle sur la charge du 22/10.

    Décodage : 0,0986 s par token généré au repos (régression sur 2 086 appels), contexte médian
    d'environ 15 000 tokens, 4 conversations à la fois. k_dec = mesuré / idéal au même lot.
    Pré-remplissage : hypothèse 30 % du calcul crête (k_pre = 3,3), non mesuré.
    Rappel (I5) : ce calage du décodage est circulaire, k_dec est tiré de la mesure qu'il « retrouve ».
    """
    ideal_tok = (MODELE["params"] + 4 * 15_000 * KV_OCTETS_BF16) / CARTES["L40S"]["bp"]
    k_dec = 0.0986 / ideal_tok
    k_pre = 1 / 0.30
    return dict(ideal_tok_s=ideal_tok, k_dec=k_dec, k_pre=k_pre)


def controle_22_10(k_pre, k_dec):
    """Conversations par heure que la partie A donne pour la charge du 22/10 (attendu : 72 à ~150)."""
    duree_22 = 5 * 49 + 12 * 5
    caps = [capacite(a, "L40S", 3_588, duree_22, (k_pre, k_dec), lot=8)[0] for a in conversations_22_10()]
    return 3600 / st.mean(3600 / c for c in caps)


def main_e0():
    cal = calage_22_10()
    k = (cal["k_pre"], cal["k_dec"])
    print("## Calage sur la nuit du 22/10 (L40S, Mistral Small 3.2)\n")
    print(f"- Décodage : idéal {cal['ideal_tok_s'] * 1000:.0f} ms par pas au lot de 4, mesuré 99 ms, "
          f"donc k_dec = {cal['k_dec']:.1f}")
    print(f"- Pré-remplissage : hypothèse 30 % du calcul crête, donc k_pre = {cal['k_pre']:.1f}")
    print(f"- Contrôle : {controle_22_10(*k):.0f} conversations par heure pour la charge du 22/10 "
          f"(attendu entre 72 et environ 150)\n")
    print("| Carte | Préfixe partagé | Réglage | Conversations par heure | Ouvertes | Cache gardé |")
    print("|---|---|---|---|---|---|")
    duree = 6 * 49 + 12 * 2
    for carte in ("L40S", "H100"):
        for prefixe in (6_000, 20_000, 36_000):
            a = conversation_type(prefixe)
            for nom, opt in (
                ("vLLM, cache BF16", {}),
                ("+ cache KV en FP8", dict(kv_fp8=True)),
                ("+ déchargement vers l'hôte", dict(kv_fp8=True, decharge=True)),
                ("+ attention en cascade", dict(kv_fp8=True, decharge=True, cascade=True)),
            ):
                h, n, g = capacite(a, carte, prefixe, duree, k, **opt)
                print(f"| {carte} | {prefixe} | {nom} | {h:.0f} | {n:.0f} | {g:.0%} |")


# =====================================================================================
# Partie B : modèle reparamétré de E3 (08/11)
# =====================================================================================

MIO = 2**20

# Cartes. Sources et calculs : banc/kernel-plan.md, section 1.
#   bp : bande passante mémoire (o/s) ; fp8, bf16 : calcul dense des tensor cores (FLOP/s),
#   moitié des valeurs « avec parcimonie » des fiches ; hbm : mémoire vue par nvidia-smi (o) ;
#   hote : débit utile vers la mémoire du CPU (o/s, hypothèse : environ 80 % du débit PCIe brut
#   dans un sens).
CARTES_E3 = {
    "H100": dict(nom="H100 SXM 80 Go", bp=3.35e12, fp8=1979e12, bf16=989e12,
                 hbm=81_559 * MIO, hote=50e9),          # hbm : hypothèse, à lire au manifeste
    "H100_PCIE": dict(nom="H100 PCIe 80 Go", bp=2.0e12, fp8=1513e12, bf16=756e12,
                      hbm=81_559 * MIO, hote=50e9),
    "L40S": dict(nom="L40S 48 Go", bp=864e9, fp8=733e12, bf16=362e12,
                 hbm=46_068 * MIO, hote=25e9),          # hbm mesuré (manifeste du 19/10)
    "L4": dict(nom="L4 24 Go", bp=300e9, fp8=242.5e12, bf16=121e12,
               hbm=23_034 * MIO, hote=25e9),            # hbm : hypothèse
}
UTILISATION_MEMOIRE = 0.92   # --gpu-memory-utilization de pod/servir-*.sh
SEUIL_TOUR_S = 10.0          # protocole v5, section 7 : tour complet p95 < 10 s


@dataclass(frozen=True)
class Groupe:
    """Un groupe de couches d'attention de même forme."""
    nom: str
    couches: int
    tetes_kv: int
    dim: int
    fenetre: int | None = None   # None : attention pleine ; sinon fenêtre glissante (tokens)
    k_egal_v: bool = False       # poids sans v_proj (vLLM stocke quand même K et V : gemma4.py)


@dataclass(frozen=True)
class Archi:
    nom: str
    source: str
    hidden: int
    inter: int          # MLP à porte : 3 matrices hidden x inter
    vocab: int
    tetes_q: int
    groupes: tuple
    embeddings_lies: bool
    total_hf: int        # paramètres totaux du dépôt (API Hugging Face, champ safetensors.total)
    reserve: float       # mémoire hors poids et hors cache (activations, graphes CUDA), déduite des
                         # mesures sur L40S : 0,92 x 46 068 Mio - poids résidents - cache annoncé par
                         # vLLM (Mistral 97 712 tokens x 163 840 o, P1.1 ; Gemma 7,18 Gio, P0).
                         # Recalculée dans test_modele_capacite.py. Reportée telle quelle sur H100.


ARCHIS = {
    "mistral": Archi(
        nom="Mistral Small 3.2 24B",
        source="mistralai/Mistral-Small-3.2-24B-Instruct-2506, config.json, révision 95a6d26",
        hidden=5120, inter=32768, vocab=131072, tetes_q=32,
        groupes=(Groupe("pleine", 40, 8, 128),),
        embeddings_lies=False, total_hf=24_011_361_280, reserve=2.64e9),
    "gemma": Archi(
        nom="Gemma 4 31B",
        source="google/gemma-4-31B-it, config.json, révision 842da37",
        hidden=5376, inter=21504, vocab=262144, tetes_q=32,
        groupes=(Groupe("glissante", 50, 16, 256, fenetre=1024),
                 Groupe("pleine", 10, 4, 512, k_egal_v=True)),
        embeddings_lies=True, total_hf=31_273_088_876, reserve=3.47e9),
}


def params_lineaires(a):
    """Paramètres des couches linéaires du texte (projections d'attention et MLP)."""
    total = 0
    for g in a.groupes:
        q = a.hidden * a.tetes_q * g.dim
        k = a.hidden * g.tetes_kv * g.dim
        v = 0 if g.k_egal_v else k
        o = a.tetes_q * g.dim * a.hidden
        mlp = 3 * a.hidden * a.inter
        total += g.couches * (q + k + v + o + mlp)
    return total


def params_texte(a):
    return params_lineaires(a) + a.vocab * a.hidden * (1 if a.embeddings_lies else 2)


def octets_poids_lus(a):
    """Octets de poids lus à chaque pas de décodage : linéaires en FP8, tête de sortie en BF16.

    `--quantization fp8` ne quantifie que les `LinearBase` (vLLM, quantization/fp8.py) ; la tête
    de sortie et les embeddings restent en BF16. La lecture d'une ligne d'embedding est négligée.
    """
    return params_lineaires(a) * 1 + a.vocab * a.hidden * 2


def octets_poids_residents(a):
    """Mémoire occupée par les poids : linéaires FP8, embeddings et tête BF16, vision BF16."""
    vision = a.total_hf - params_texte(a)
    tables = a.vocab * a.hidden * 2 * (1 if a.embeddings_lies else 2)
    return params_lineaires(a) + tables + vision * 2


def place_kv(a, carte):
    """Octets disponibles pour le cache KV, comme vLLM les compte."""
    c = CARTES_E3[carte]
    return UTILISATION_MEMOIRE * c["hbm"] - octets_poids_residents(a) - a.reserve


def kv_token(g, octets):
    """Octets de cache KV par token pour un groupe (K et V, toutes ses couches)."""
    return g.couches * 2 * g.tetes_kv * g.dim * octets


def kv_token_plein(a, octets):
    return sum(kv_token(g, octets) for g in a.groupes if g.fenetre is None)


def kv_lu_par_seq(a, ctx, partage, octets):
    """Octets de cache lus par une séquence à un pas de décodage, à `ctx` tokens de contexte.

    `partage` : tokens du préfixe lus une seule fois pour tout le lot (comptés à part).
    Une fenêtre glissante ne lit que ses `fenetre` derniers tokens, jamais partagés.
    """
    total = 0
    for g in a.groupes:
        n = min(ctx, g.fenetre) if g.fenetre else ctx - partage
        total += n * kv_token(g, octets)
    return total


def kv_garde_par_conv(a, propre, octets, fenetre_partagee=False):
    """Cache à garder pour une conversation ouverte : sa partie propre (couches pleines) et sa
    fenêtre glissante entière."""
    total = 0
    for g in a.groupes:
        n = (min(g.fenetre, propre) if fenetre_partagee else g.fenetre) if g.fenetre else propre
        total += n * kv_token(g, octets)
    return total


def flops_attention_token(a, ctx):
    """FLOP d'attention pour un token de requête face à `ctx` tokens (QK et PV : 4 x têtes x dim)."""
    return sum(4 * g.couches * a.tetes_q * g.dim * (min(ctx, g.fenetre) if g.fenetre else ctx)
               for g in a.groupes)


def secondes_prefill(a, carte, debut, fin, k_pre):
    """Temps de carte pour pré-remplir les positions [debut, fin) : linéaire en FP8, attention en BF16."""
    c = CARTES_E3[carte]
    n = max(0, fin - debut)
    lin = 2 * params_lineaires(a) * n
    att = 0.0
    for g in a.groupes:
        par = 4 * g.couches * a.tetes_q * g.dim
        if g.fenetre:
            att += par * n * min(fin, g.fenetre)
        else:
            att += par * (fin**2 - debut**2) / 2
    return k_pre * (lin / c["fp8"] + att / c["bf16"])


@dataclass(frozen=True)
class Forme:
    """La forme d'une conversation. Valeurs par défaut : les hypothèses de E0 (04/11), gardées pour
    mémoire. La forme mesurée sur le vrai banc est dans `FORMES_BANC`."""
    prefixe: int = 20_000            # tokens partagés par toutes les conversations (consignes + règlement)
    propre_initial: int = 500        # tokens propres au client au premier appel (bloc session, outils
                                     # s'ils sont hors du préfixe, premier message, balises)
    tours: float = 6                 # tours du client qui appellent le modèle
    appels_par_tour: float = 2.0     # appels au modèle par tour du client
    entree_par_appel: float = 200    # tokens neufs par appel après le premier (message, résultat d'outil)
    sortie_par_appel: float = 70     # tokens générés par appel
    reflexion_s: float = 49.0        # réflexion du client entre deux tours (G4)
    delai_outil_s: float = 0.3       # délai fixe par appel d'outil (protocole, section 2)
    t_appel_fixe_s: float = 0.0      # latence fixe d'un appel hors de la carte (rendu du gabarit, tokens,
                                     # HTTP) : 0,23 s mesurés pour Gemma sur H100 le 09/11 (MESURES_H100)
    outils_hors_prefixe: int = 0     # tokens des schémas d'outils comptés dans propre_initial
    recalcul_par_tour: float = 0     # tokens recalculés au 1er appel de chaque tour après le premier, en
                                     # plus du neuf (gabarit qui déplace les outils : Mistral)
    premier_appel: int | None = None # tokens préremplis au 1er appel s'ils diffèrent de propre_initial
                                     # (forme de E0 : 500 + 200) ; None : propre_initial
    reflexions_par_conv: float | None = None  # réflexions comptées dans la durée de séjour ; None :
                                     # tours - 1 (version 2) ; la forme de E0 en comptait une par tour
    reflexion_mediane_s: float | None = None  # écart médian entre deux tours (pour la survie du cache) ;
                                     # None : reflexion_s ; 31,6 s mesurés au repérage du 09/11
    reflexion_sigma: float = 0.40    # dispersion log-normale de cet écart (p10 17,6 s, p90 48,5 s au repérage)
    tours_a_recalcul: float | None = None     # tours qui peuvent perdre leur cache ; None : tours - 1
                                     # (version 2) ; la version 1 en comptait un de trop (tous les tours)
    appels_fractionnaires: bool = False  # version 12 : le dernier appel compte pour sa fraction (sinon le nombre
                                     # d'appels par conversation est arrondi dans le préremplissage)
    recalcul_par_appel: float = 0.0  # tokens repréremplis à chaque appel après le premier, en plus du neuf, sans
                                     # allonger le contexte (fin du message précédent rendue autrement par le
                                     # gabarit, bloc de 16 entamé) : 66 mesurés le 09/11 (version 9). Avant : 0,
                                     # et entree_par_appel servait à la fois au préremplissage et à la croissance

    @property
    def appels(self):
        return self.tours * self.appels_par_tour

    @property
    def generes(self):
        return self.appels * self.sortie_par_appel

    @property
    def propre_moyen(self):
        """Partie propre au client, en moyenne sur les pas de décodage."""
        return self.propre_initial + self.appels / 2 * (self.entree_par_appel + self.sortie_par_appel)

    @property
    def propre_fin(self):
        return self.propre_initial + self.appels * (self.entree_par_appel + self.sortie_par_appel)

    def gabarit_fige(self):
        """Marche « gabarit qui fige les outils dans le préfixe » (proposée par E1) : les schémas
        d'outils passent avant le bloc session, donc dans le préfixe partagé, et ne bougent plus."""
        return replace(self, prefixe=self.prefixe + self.outils_hors_prefixe,
                       propre_initial=self.propre_initial - self.outils_hors_prefixe,
                       outils_hors_prefixe=0, recalcul_par_tour=0)

    def avec_reglement(self, reglement, facteur=None, tokens=None):
        """Sensibilité du protocole (section 2) : le règlement de `reglement` tokens est multiplié par
        `facteur`, ou porté à `tokens`, en ajoutant de vraies règles ; le reste ne change pas."""
        cible = tokens if tokens is not None else reglement * facteur
        return replace(self, prefixe=int(self.prefixe - reglement + cible))


ESSAI_A_SEC = pathlib.Path.home() / ".cache/agent-sous-charge/essai-a-sec"
ESSAIS = ("20261108-202516-essai1", "20261108-202947-essai2")


def mesurer_forme(chemins=None, systeme_commun=3_345, outils=2_573):
    """Mesure la forme des conversations dans l'essai à sec de E1 (fichiers `conversations.jsonl`, champ
    `simulation` ; comptes de tokens du fournisseur de l'API, Mistral Small 3.2).

    systeme_commun : tokens communs à deux tours successifs (rendu à deux tours, gabarit officiel) ;
    outils : tokens des schémas dans le gabarit (tokens.json). Le recalcul d'un tour k est
    prompt(1er appel du tour k) - position des outils au tour k-1, moins le vrai neuf.
    Réflexion : formule de G4 (lecture 238 mots/min de la réponse, frappe 36 mots/min, pause de 3,5 s).
    """
    chemins = chemins or [ESSAI_A_SEC / e / "conversations.jsonl" for e in ESSAIS]
    convs = []
    for ch in chemins:
        for ligne in pathlib.Path(ch).read_text().splitlines():
            msgs = json.loads(ligne)["simulation"]["messages"]
            tours, cur = [], None
            for msg in msgs:
                if msg["role"] == "user":
                    cur = dict(mots=len((msg.get("content") or "").split()), appels=[])
                    tours.append(cur)
                elif msg["role"] == "assistant" and msg.get("usage") and cur is not None:
                    u = msg["usage"]
                    cur["appels"].append((u["prompt_tokens"], u["completion_tokens"],
                                          len((msg.get("content") or "").split()) if not msg.get("tool_calls") else 0))
            convs.append([t for t in tours if t["appels"]])
    appels = [c for tours in convs for t in tours for c in t["appels"]]
    neufs, recalc, reflexion = [], [], []
    for tours in convs:
        plat = [c for t in tours for c in t["appels"]]
        neufs += [plat[i][0] - plat[i - 1][0] - plat[i - 1][1] for i in range(1, len(plat))]
        lu = tours[0]["appels"][0][0] - systeme_commun - outils
        for k in range(1, len(tours)):
            p_prec, p = tours[k - 1]["appels"][0][0], tours[k]["appels"][0][0]
            fin_prec = tours[k - 1]["appels"][-1][0] + tours[k - 1]["appels"][-1][1]
            neuf = p - fin_prec
            recalc.append(p - (p_prec - outils - lu) - neuf)
            lu = neuf
            lus = sum(c[2] for c in tours[k - 1]["appels"])
            reflexion.append(lus / 238 * 60 + tours[k]["mots"] / 36 * 60 + 3.5)
    return dict(conversations=len(convs),
                tours=st.mean(len(t) for t in convs),
                appels_par_tour=st.mean(len(t["appels"]) for c in convs for t in c),
                premier_appel=st.median(c[0]["appels"][0][0] for c in convs),
                entree_par_appel=st.mean(neufs), sortie_par_appel=st.mean(c[1] for c in appels),
                recalcul_par_tour=st.mean(recalc), reflexion_s=st.mean(reflexion))


# La forme mesurée sur le banc d'E1 (08/11/2026). Sources : banc/SPEC.md et banc/mesures-tokens/tokens.json
# (tokenizers seuls) ; essai à sec par API, 64 conversations notées de Mistral Small 3.2 face au robot
# GPT-6 Luna (~/.cache/agent-sous-charge/essai-a-sec/, essai1 et essai2) ; rendu à deux tours fait en E3
# (gabarits officiels, mistral_common 1.13.1, tekken v11). Détail et calculs : banc/kernel-plan.md, 1.3.
def forme_e0(prefixe):
    """La forme supposée en E0 et dans la version 1 du plan (commit a7a097e), refaite à l'identique :
    500 tokens de client + 200 neufs au premier appel, 6 tours de 2 appels, 49 s de réflexion à chaque
    tour. Sert à retrouver les recalculs de la relecture de Fable, faits sur la version 1."""
    return Forme(prefixe=prefixe, propre_initial=500, premier_appel=700, tours=6, appels_par_tour=2,
                 entree_par_appel=200, sortie_par_appel=70, reflexion_s=49.0, reflexions_par_conv=6,
                 tours_a_recalcul=6)


# Versions 2 et 3 du plan (gardées pour que leurs chiffres restent vérifiables, tests de la classe H) : règlement
# compté dans tokens.json (3 183 et 3 259 tokens), forme mesurée sur les 64 conversations par les comptes de l'API.
REGLEMENT_V2 = {"mistral": 3_183, "gemma": 3_259}
FORMES_BANC_V2 = {
    "mistral": Forme(prefixe=3_279, propre_initial=5_988 - 3_279, tours=3.33, appels_par_tour=2.29,
                     entree_par_appel=132.9, sortie_par_appel=43.3, reflexion_s=31.7,
                     outils_hors_prefixe=2_573, recalcul_par_tour=2_957),
    "gemma": Forme(prefixe=3_361, propre_initial=5_473 + 55 - 3_361, tours=3.33, appels_par_tour=2.29,
                   entree_par_appel=132.9, sortie_par_appel=43.3, reflexion_s=31.7,
                   outils_hors_prefixe=2_016, recalcul_par_tour=0),
}


# Version 4 (08/11 au soir, marche « gabarit ») : la forme est remesurée avec le règlement actuel du dépôt
# (3 354 tokens chez Mistral et 3 436 chez Gemma depuis le commit c2fde04 d'E1, contre 3 183 et 3 259 dans
# tokens.json) et les gabarits réellement servis, par `pod/verifier_gabarit.py` sur 10 conversations de
# développement de l'essai à sec (rendu local avec les vrais tokenizers, gabarit officiel). Le dialogue (tours,
# appels, tokens neufs et générés, réflexion) reste celui des 64 conversations de l'essai à sec.
REGLEMENT = {"mistral": 3_354, "gemma": 3_436}   # règlement seul, en français (mcp_banque/banque/reglement.md)
FORMES_BANC = {
    # Mistral : 3 452 tokens communs entre deux conversations ; premier appel de 6 174 tokens (médiane) ; outils
    # et balises 2 592 tokens (6 044 communs une fois figés, moins 3 452) ; 2 943 tokens recalculés par tour en
    # plus du neuf (10 conversations ; les 64 de l'essai à sec, comptées par l'API, donnaient 2 957) ;
    # 3,33 tours, 2,29 appels par tour, 132,9 tokens neufs et 43,3 générés par appel ; réflexion 31,7 s (G4).
    "mistral": Forme(prefixe=3_452, propre_initial=6_174 - 3_452, tours=3.33, appels_par_tour=2.29,
                     entree_par_appel=132.9, sortie_par_appel=43.3, reflexion_s=31.7,
                     outils_hors_prefixe=2_592, recalcul_par_tour=2_943),
    # Gemma, avec le gabarit servi (pod/tool_chat_template_gemma4.jinja) : 3 545 tokens communs ; premier appel
    # 5 729 ; outils 2 033 (5 578 communs une fois figés) ; rien de recalculé entre deux tours (41 tokens neufs
    # en moyenne, aucun en plus) ; même dialogue que Mistral [hypothèse : l'essai à sec n'a joué que Mistral].
    "gemma": Forme(prefixe=3_545, propre_initial=5_729 - 3_545, tours=3.33, appels_par_tour=2.29,
                   entree_par_appel=132.9, sortie_par_appel=43.3, reflexion_s=31.7,
                   outils_hors_prefixe=2_033, recalcul_par_tour=0),
}


# ------------------------------------------------------------------ Mesures sur H100 (essai rapide du 09/11)
# Séance essai-h100-20261109-0657 (H100 SXM, vLLM 0.32.0, poids FP8 à la volée, cache BF16) ; données dans
# ~/.cache/agent-sous-charge/seances/essai-h100-20261109-0657/. Calculs : banc/kernel-plan.md, section 2.5.
SEANCE_H100 = pathlib.Path.home() / ".cache/agent-sous-charge/seances/essai-h100-20261109-0657"
GIO = 2**30
MESURES_H100 = {
    "gemma": dict(
        # palier zéro (138 appels, lot moyen 1,42, contexte médian 6 184) : 17,3 ms par token au médian
        k_dec=1.72,
        # banc de santé (1,948 requête/s, 3 013 tokens neufs, 200 générés, temps par token moyen 40,7 ms)
        tpot_sante_s=0.040735, lam_sante=1.948433, entree_sante=3_013, sortie_sante=200,
        place_kv=37.64 * GIO,            # « Available KV cache memory: 37.64 GiB » (vllm.log)
        t_appel_fixe_s=0.23,             # TTFT médian 262 ms pour 207 tokens neufs (préremplissage ~30 ms)
        facteur_p95=2.0,                 # tour p95 6,00 s / tour moyen côté agent 3,00 s, au palier zéro
    ),
    "mistral": dict(
        k_dec=1.31, tpot_sante_s=0.016239, lam_sante=1.972599, entree_sante=3_002, sortie_sante=200,
        place_kv=45.37 * GIO, t_appel_fixe_s=0.39, facteur_p95=1.75,
    ),
}


def k_pre_depuis_sante(nom, k_att, carte="H100"):
    """k_pre tiré du banc de santé : le temps par token mesuré = pas mémoire / (1 - rho), avec
    lot = lambda x (sortie - 1) x temps par token (Little) et rho = lambda x k_pre x préremplissage idéal."""
    a, x = ARCHIS[nom], MESURES_H100[nom]
    tpot, lam = x["tpot_sante_s"], x["lam_sante"]
    lot = lam * (x["sortie_sante"] - 1) * tpot
    ctx = x["entree_sante"] + x["sortie_sante"] / 2
    t_mem = (x["k_dec"] * octets_poids_lus(a) + k_att * lot * kv_lu_par_seq(a, ctx, 0, 2)) / CARTES_E3[carte]["bp"]
    rho = 1 - t_mem / tpot
    return rho / (lam * secondes_prefill(a, carte, 0, x["entree_sante"], 1.0))


def k_dec_depuis_palier_zero(nom, k_att=1.6, seance=SEANCE_H100):
    """k_dec médian des appels du palier zéro : (temps par token - k_att x cache lu x lot) / poids idéaux."""
    a = ARCHIS[nom]
    L = [json.loads(l) for l in (seance / nom / "calme" / "journal.jsonl").read_text().splitlines()]
    ap = [x for x in L if x.get("type") == "appel" and x["statut"] == "ok" and x["generes"] >= 5 and x["premier"]]
    W = octets_poids_lus(a) / CARTES_E3["H100"]["bp"]
    ks = []
    for x in ap:
        d = x["fin"] - x["premier"]
        lot = 1 + sum(max(0.0, min(x["fin"], y["fin"]) - max(x["premier"], y["premier"])) for y in ap if y is not x) / d
        kv = kv_lu_par_seq(a, x["tokens_entree"] + x["generes"] / 2, 0, 2) / CARTES_E3["H100"]["bp"]
        ks.append((d / (x["generes"] - 1) - k_att * kv * lot) / W)
    return st.median(ks)


# La forme de Gemma mesurée sur sa propre séance (20 conversations du palier zéro, robot GPT-6 Luna) :
# 3,30 tours, 2,09 appels par tour, 206,6 tokens neufs et 56,8 générés par appel, premier appel 5 736 tokens
# (médiane) dont 3 520 servis par le cache (le préfixe partagé, arrondi au bloc de 16) ; 1,20 outil par tour à
# 309 ms (soit 0,34 s rapporté aux 1,09 appels d'outil par tour) ; réflexion G4 de 35,1 s entre deux tours.
FORMES_H100 = {
    "gemma": Forme(prefixe=3_545, propre_initial=5_736 - 3_545, tours=3.30, appels_par_tour=2.09,
                   entree_par_appel=206.6, sortie_par_appel=56.8, reflexion_s=35.1, delai_outil_s=0.34,
                   outils_hors_prefixe=2_033, recalcul_par_tour=0, t_appel_fixe_s=0.23),
}


def reglage_h100(nom, k_att=1.6, k_dec=None, **chg):
    """Le réglage de la référence H100 mesurée : k_dec du palier zéro, k_pre tiré du banc de santé pour ce k_att,
    place du cache mesurée, contrainte mémoire du lot active."""
    x = MESURES_H100[nom]
    kd = x["k_dec"] if k_dec is None else k_dec
    base = dict(k_dec=kd, k_att=k_att, k_pre=k_pre_depuis_sante(nom, k_att), place_kv_o=x["place_kv"], memoire_lot=True)
    base.update(chg)
    return Reglage(**base)


# Les coins de la version 5 : k_dec à ±10 % du médian mesuré, k_att de 1,2 à 2,5 avec le k_pre qui lui répond
# (le banc de santé ne fixe que leur somme), facteur p95 de 1,6 à 2,0.
COINS_H100 = tuple((dict(k_dec=kd, k_att=ka), p) for kd in (0.9, 1.1) for ka in (1.2, 2.5) for p in (1.6, 2.0))


def debit_h100(nom, forme=None, k_att=1.6, k_dec_facteur=1.0, facteur_p95=None, **chg):
    x = MESURES_H100[nom]
    f = forme or FORMES_H100[nom]
    r = reglage_h100(nom, k_att=k_att, k_dec=x["k_dec"] * k_dec_facteur, **chg)
    return debit_sous_seuil(f, ARCHIS[nom], "H100", r, facteur_p95=x["facteur_p95"] if facteur_p95 is None else facteur_p95)


def fourchette_h100(nom, forme=None, **chg):
    """(min, centre, max) du débit sous le seuil, en clients/h, sur les coins de COINS_H100."""
    c = debit_h100(nom, forme, **chg).clients_h
    xs = [debit_h100(nom, forme, k_att=e["k_att"], k_dec_facteur=e["k_dec"], facteur_p95=p, **chg).clients_h
          for e, p in COINS_H100]
    return min(xs), c, max(xs)


# ------------------------------------------------------------------ Version 6 : recalage sur le repérage du 09/11
# Séance reperage-h100-20261109-0759 (même H100, vLLM 0.32.0, Gemma) : escalier à 33 puis 41 clients/min, robot IA,
# patience 30 s. Journal copié à 09:08 (fenêtres des paliers 0 et 1 complètes). Calculs : banc/kernel-plan.md, 2.6.
# Ce que la v5 supposait de travers : le cache d'une conversation survit à la réflexion (55 % gardés) ; mesuré : ~2 %.
# vLLM réutilise les blocs libres du plus ancien au plus récent (LRU) ; à 33/min, ~31 Go libres sont réécrits en ~6 s,
# bien moins que les 31,6 s d'écart médian entre deux tours (cache_lru=True dans Reglage).
SEANCE_REPERAGE = pathlib.Path.home() / ".cache/agent-sous-charge/seances/reperage-h100-20261109-0759"
RECALAGE_V6 = dict(
    k_pre=1.8,                # k_pre en charge : neufs mesurés 5 355 tok/s pour 98 % de calcul occupé (le banc de santé disait 2,07)
    facteur_p95=2.1,          # tour p95 / tour moyen : 2,16 à 33/min, 2,0 au palier zéro
    reflexion_mediane_s=31.6, # écart entre la fin d'un tour et l'appel suivant : médiane 31,6 s, p10 17,6 s, p90 48,5 s
    reflexion_sigma=0.40,     # log-normale : ln(48,5 / 17,6) / (2 x 1,28) = 0,40
)
# Fourchette v6 : k_pre de 1,6 à 2,0, facteur p95 de 2,0 à 2,16 (k_dec et k_att mesurés, au centre de la v5).
COINS_V6 = tuple((kp, p) for kp in (1.6, 2.0) for p in (2.0, 2.16))
FORMES_V6 = {"gemma": replace(FORMES_H100["gemma"], reflexion_mediane_s=RECALAGE_V6["reflexion_mediane_s"],
                              reflexion_sigma=RECALAGE_V6["reflexion_sigma"])}


def reglage_v6(nom, k_pre=None, **chg):
    """Le réglage recalé : celui de la v5, k_pre en charge, survie du cache par rotation des blocs libres."""
    return reglage_h100(nom, cache_lru=True, k_pre=RECALAGE_V6["k_pre"] if k_pre is None else k_pre, **chg)


def regime_v6(nom, clients_min, forme=None, k_pre=None, **chg):
    return regime(clients_min / 60, forme or FORMES_V6[nom], ARCHIS[nom], "H100", reglage_v6(nom, k_pre, **chg))


def debit_v6(nom, forme=None, k_pre=None, facteur_p95=None, **chg):
    p = RECALAGE_V6["facteur_p95"] if facteur_p95 is None else facteur_p95
    return debit_sous_seuil(forme or FORMES_V6[nom], ARCHIS[nom], "H100", reglage_v6(nom, k_pre, **chg), facteur_p95=p)


def fourchette_v6(nom, forme=None, **chg):
    """(min, centre, max) du débit sous le seuil, en clients/h, sur les coins de COINS_V6."""
    c = debit_v6(nom, forme, **chg).clients_h
    xs = [debit_v6(nom, forme, k_pre=kp, facteur_p95=p, **chg).clients_h for kp, p in COINS_V6]
    return min(xs), c, max(xs)


def gain_v6(nom, forme=None, **chg):
    """(min, centre, max) du gain d'une marche sur la référence recalée, coin par coin."""
    f0 = FORMES_V6[nom]
    c = debit_v6(nom, forme, **chg).clients_h / debit_v6(nom, f0).clients_h
    xs = [debit_v6(nom, forme, k_pre=kp, facteur_p95=p, **chg).clients_h / debit_v6(nom, f0, k_pre=kp, facteur_p95=p).clients_h
          for kp, p in COINS_V6]
    return min(xs), c, max(xs)


def lire_escalier(seance=SEANCE_REPERAGE, prefixe_cache=3_600):
    """Observables de chaque palier mesuré (fenêtre de mesure seule) : tour moyen et p95, cache touché, tokens neufs
    par seconde, part des tours suivants qui ont perdu leur cache (servis par le cache au plus le préfixe partagé)."""
    L = [json.loads(l) for l in (seance / "escalier" / "journal.jsonl").read_text().splitlines()]
    fen = {}
    for x in L:
        if x.get("type") == "palier" and x["evenement"] in ("fenetre", "fin_fenetre"):
            fen.setdefault(x["palier"], {"debit": x["debit"]})[x["evenement"]] = x["t"]
    out = {}
    for k, w in fen.items():
        if "fin_fenetre" not in w:
            continue
        a, b = w["fenetre"], w["fin_fenetre"]
        tours = sorted(x["duree"] for x in L if x.get("type") == "tour" and a <= x["envoi"] <= b)
        ap = [x for x in L if x.get("type") == "appel" and x["statut"] == "ok" and a <= x["envoi"] <= b]
        ent, cac = sum(x["tokens_entree"] for x in ap), sum(x["tokens_cache"] for x in ap)
        suiv = [x for x in ap if x["rang"] == 0 and x["tour"] > 0]
        out[w["debit"]] = dict(
            tours=len(tours), tour_moyen_s=st.mean(tours), tour_p95_s=tours[int(0.95 * (len(tours) - 1))],
            cache_touche=cac / ent, neufs_s=(ent - cac) / (b - a),
            suivants_perdus=sum(x["tokens_cache"] <= prefixe_cache for x in suiv) / len(suiv))
    return out


# ------------------------------------------------------------------ Version 7 : les marches suivantes de Gemma
# Préparées à sec pendant la séance des marches 1 à 4 (banc/kernel-plan.md, section 2.7). La base est le cumul
# attendu de cette séance : gabarit (outils dans le préfixe) et cache sur l'hôte à 200 Gio (taille jouée : la machine
# louée réservait environ 258 Go de RAM). --max-num-seqs 32, comme à la séance.
CPU_JOUE = 200 * GIO
BASES_V7 = {   # nom : (gabarit ?, changements du réglage)
    "cumul": (True, dict(hote=True, cpu_octets=CPU_JOUE, lot_max=32)),
    "hote": (False, dict(hote=True, cpu_octets=CPU_JOUE, lot_max=32)),
    "gabarit": (True, dict(lot_max=32)),
    "reference": (False, dict(lot_max=32)),
}
# Les marches, chacune un seul changement du réglage. Moteur : k_dec x 0,95 [H] (même kernel FA4, graphes complets
# pour les lots uniformes). MTP : tête google/gemma-4-31B-it-assistant, 3 tokens proposés, acceptation supposée [H].
MARCHES_V7 = {
    "moteur": dict(k_dec=MESURES_H100["gemma"]["k_dec"] * 0.95),
    "fp8": dict(kv_octets=1),
    "mtp": dict(tau=2.5, gamma=3, cout_brouillon=0.12),
}
MTP_COINS = (dict(tau=1.8, gamma=3, cout_brouillon=0.20), dict(tau=3.0, gamma=3, cout_brouillon=0.08))
ORDRE_V7 = ("moteur", "fp8", "mtp")


def _forme_base(base):
    f = FORMES_V6["gemma"]
    return f.gabarit_fige() if BASES_V7[base][0] else f


def k_pre_pour(base, clients_h_mesures, facteur_p95=None):
    """Le k_pre qui fait passer le modèle par le débit mesuré de la base (bissection). C'est le seul paramètre que
    l'on recale : la base mesurée remplace la base prédite, et les gains se recalculent dessus."""
    f, chg = _forme_base(base), BASES_V7[base][1]
    bas, haut = 1.0, 6.0          # k_pre < 1 voudrait dire mieux que le pic de la carte : on ne recale pas en dessous
    if debit_v6("gemma", f, k_pre=bas, facteur_p95=facteur_p95, **chg).clients_h < clients_h_mesures:
        raise ValueError("base mesurée au-dessus du modèle à k_pre = 1 : recaler un autre paramètre (k_dec), "
                         "ou appliquer les gains relatifs de predire_v7 à la base mesurée")
    for _ in range(40):
        k = (bas + haut) / 2
        if debit_v6("gemma", f, k_pre=k, facteur_p95=facteur_p95, **chg).clients_h > clients_h_mesures:
            bas = k
        else:
            haut = k
    return (bas + haut) / 2


def predire_v7(base="cumul", clients_h_mesures=None, marches=ORDRE_V7, k_pre=None, facteur_p95=None, **extra):
    """Chaque marche seule sur la base, puis cumulée dans l'ordre donné. Si la base a été mesurée, k_pre est recalé
    dessus d'abord. Rend une liste de (nom, seule, cumulée) en Regime, et la base."""
    f, chg = _forme_base(base), dict(BASES_V7[base][1], **extra)
    if clients_h_mesures is not None:
        k_pre = k_pre_pour(base, clients_h_mesures, facteur_p95)
    d = lambda **c: debit_v6("gemma", f, k_pre=k_pre, facteur_p95=facteur_p95, **dict(chg, **c))
    ref, cumul, lignes = d(), {}, []
    for nom in marches:
        cumul.update(MARCHES_V7[nom])
        lignes.append((nom, d(**MARCHES_V7[nom]), d(**cumul)))
    return ref, lignes


def paliers_v7(clients_h, parts=(0.85, 0.95, 1.10)):
    """Trois débits (clients/min) autour d'une limite prédite : deux sous la limite, un au-dessus."""
    return tuple(round(clients_h / 60 * p) for p in parts)


@dataclass(frozen=True)
class Reglage:
    """Une configuration du service. Chaque marche de l'escalier change un seul champ."""
    kv_octets: int = 2              # 2 : cache KV en BF16 ; 1 : FP8
    partage_prefixe: bool = False   # kernel maison : préfixe lu une fois par pas pour tout le lot
    hote: bool = False              # cache des conversations qui réfléchissent gardé sur l'hôte
    prechargement: bool = False     # cache rechargé avant le retour du client (latence cachée)
    tau: float = 1.0                # tokens produits par pas et par séquence (décodage spéculatif)
    gamma: int = 0                  # tokens proposés et vérifiés par pas
    cout_brouillon: float = 0.0     # surcoût du brouillon, en fraction du pas
    k_dec: float = 2.5              # temps réel / temps idéal de la lecture des POIDS au décodage (calage
                                    # du 22/10 sur L40S, où le cache ne faisait que 29 % des octets)
    k_pre: float = 1 / 0.30         # temps réel / temps idéal du préremplissage (hypothèse)
    k_att: float | None = None      # temps réel / temps idéal de la lecture du CACHE au décodage (KB1 de la
                                    # relecture de Fable) ; None : le même que k_dec, comme en version 1
    k_calc: float | None = None     # temps réel / temps idéal du calcul au décodage (KM5) ; None : k_pre
    t_fixe_s: float = 0.0           # surcoût fixe par pas (CPU, lancement) ; hypothèse
    place_kv_o: float | None = None # place du cache mesurée (octets), à la place du calcul de place_kv
    memoire_lot: bool = False       # contrainte : les séquences en décodage doivent tenir dans le cache
                                    # (fenêtre glissante comprise) ; ajoutée le 09/11, active pour H100
    lot_max: int | None = None      # --max-num-seqs ; None : sans plafond (vLLM 0.32 sur H100 : 1 024)
    cache_lru: bool = False         # survie du cache par rotation des blocs libres (version 6, repérage du
                                    # 09/11) : un bloc libéré survit tant que l'allocateur n'a pas réutilisé
                                    # la place libre ; sinon, ancienne formule (place / conversations ouvertes)
    cpu_octets: float = 400 * 2**30 # mémoire du CPU donnée au cache déchargé (--kv-offloading-size, en octets)
    hote_o_s: float | None = None   # débit effectif du rechargement depuis l'hôte, vu par une requête (o/s) ;
                                    # None : celui de la carte (50 Go/s, hypothèse). Connecteur simple mesuré le
                                    # 09/11 : environ 9 Go/s (version 9)
    fenetre_partagee: bool = False  # version 9 : une conversation ne garde (et ne recharge) de sa fenêtre glissante
                                    # que sa partie propre ; le reste est dans le préfixe partagé. Mesuré le 09/11 :
                                    # 185 blocs rechargés par tour suivant avec le gabarit, 400 sans (2,6 Mo le bloc)
    facteur_rotation: float = 1.0   # survie mesurée / survie calculée des blocs libres de la carte (version 9 :
                                    # 1,4, calé sur le gabarit à 41/min, 23 % des tours suivants gardés)
    cpu_utile: float = 1.0          # part effective de --kv-offloading-size (version 9 : 1,05, calée sur les pertes
                                    # mesurées de la marche 2 ; vLLM égalise les pages en doublant le bloc des couches
                                    # pleines, sans remplissage : 81 920 blocs de 2,6 Mo pour 200 Go, vllm.log)
    sigma_hote: float | None = None # dispersion effective de la survie dans le cache de l'hôte ; None : celle des
                                    # écarts entre tours. Version 9 : calée sur les pertes mesurées (succès partiels
                                    # compris), qui montent moins brusquement qu'une éviction LRU nette
    octets_glissantes: float = 1.0  # version 10 : octets des couches glissantes relatifs à kv_octets (INT4 sur les
                                    # glissantes seules, FP8 gardé sur les pleines : 0,516)
    attente_lot: tuple | None = None  # version 11 : attente d'une place dans le lot, par appel, c x u^k / (1 - u),
                                    # u = lot / --max-num-seqs (calé sur la base du 09/11 au soir : la file part dès un
                                    # lot moyen de 24 sur 32) ; None : seul le plafond dur compte
    pas_empirique: tuple | None = None  # version 13 : durée d'un pas de décodage (a + b x lot) en secondes, divisée par
                                    # (1 - part du préremplissage), à la place du calcul mémoire ; calée sur les deux
                                    # paliers mesurés du MTP (pas de 89 ms à 30 séquences, 163 ms à 59)
    kv_unique: bool = False         # version 10 : les couches k_egal_v ne gardent qu'un tenseur (V normalisé), K
                                    # refait dans le kernel (rotation et k_norm) : moitié moins d'octets pour elles
    recharge_chaque_tour: bool = True  # versions 5 à 8 : un rechargement depuis l'hôte compté à chaque tour, en plus
                                    # de ceux des tours servis par l'hôte (cache_lru) ; version 9 : False, seuls
                                    # les tours dont le cache revient de l'hôte le paient (double compte corrigé)
    chevauchement: bool = False     # carte parfaite : calcul et lecture mémoire se recouvrent
    part_prefixe_hbm: float = 1.0   # sans partage : part des relectures du préfixe qui vont vraiment
                                    # jusqu'à la HBM (1 : aucune servie par le cache L2 de 50 Mo ;
                                    # inconnue, à mesurer avec ncu au point d'arrêt 1 du plan)


PARFAIT = Reglage(partage_prefixe=True, hote=True, prechargement=True, k_dec=1.0, k_pre=1.0, k_att=1.0, k_calc=1.0,
                  chevauchement=True)


def temps_pas_memoire(octets_poids, kv_tok, prefixe, propre, b, k, bp, partage):
    """Temps d'un pas de décodage limité par la mémoire (forme du calcul de Fable, section 5.4).

    Sans partage : chaque séquence relit préfixe + partie propre.
    Avec partage : le préfixe est lu une fois pour tout le lot.
    """
    lu = b * (propre if partage else prefixe + propre) * kv_tok + (prefixe * kv_tok if partage else 0)
    return k * (octets_poids + lu) / bp


@dataclass
class Regime:
    stable: bool
    clients_h: float = 0.0
    lot: float = 0.0            # séquences en décodage en même temps (moyenne)
    pas_s: float = 0.0          # durée d'un pas, préremplissages intercalés compris
    tour_s: float = 0.0         # tour moyen du client (appels, préremplissages, outils)
    ouvertes: float = 0.0       # conversations ouvertes (loi de Little)
    garde: float = 1.0          # part des tours qui retrouvent leur cache
    part_prefill: float = 0.0   # part du temps de carte passée en préremplissage
    pcie: float = 0.0           # part du lien vers l'hôte utilisée
    raison: str = ""


def regime(clients_s, forme, a, carte, r):
    """État stationnaire du service à `clients_s` arrivées par seconde."""
    c = CARTES_E3[carte]
    hote_bp = c["hote"] if r.hote_o_s is None else r.hote_o_s
    if r.kv_unique:   # un seul tenseur rangé : autant d'octets que deux fois moins de têtes KV
        a = replace(a, groupes=tuple(replace(g, tetes_kv=g.tetes_kv / 2) if g.k_egal_v else g for g in a.groupes))
    if r.octets_glissantes != 1.0:   # même artifice : les octets seuls changent, pas le calcul
        a = replace(a, groupes=tuple(replace(g, tetes_kv=g.tetes_kv * r.octets_glissantes) if g.fenetre else g
                                     for g in a.groupes))
    T = forme.prefixe
    n = forme.appels
    ctx_moy = T + forme.propre_moyen
    kv_pref = T * kv_token_plein(a, r.kv_octets)
    m1 = kv_lu_par_seq(a, ctx_moy, T, r.kv_octets)            # partie propre et fenêtres glissantes
    if r.partage_prefixe:
        M0 = octets_poids_lus(a) + kv_pref                    # préfixe lu une fois pour le lot
    else:                                                     # préfixe relu par chaque séquence,
        p = r.part_prefixe_hbm                                # en partie servi par le L2
        M0 = octets_poids_lus(a) + kv_pref * (1 - p)
        m1 += p * kv_pref
    W = octets_poids_lus(a)
    k_att = r.k_dec if r.k_att is None else r.k_att
    k_calc = r.k_pre if r.k_calc is None else r.k_calc
    lin_tok = 2 * (params_lineaires(a) + a.vocab * a.hidden)
    att_tok = flops_attention_token(a, ctx_moy)
    calc1 = (r.gamma + 1) * (lin_tok / c["fp8"] + att_tok / c["bf16"])   # secondes au pic, par séquence

    # Préremplissage du neuf, appel par appel (le premier appel porte le bloc client, et les outils
    # quand ils sont hors du préfixe).
    t_pre_conv, pos = 0.0, T
    nb = math.ceil(n) if forme.appels_fractionnaires else max(1, int(round(n)))
    for j in range(nb):
        neuf = (forme.premier_appel or forme.propre_initial) if j == 0 else forme.entree_par_appel
        refait = 0 if j == 0 else forme.recalcul_par_appel
        poids = (n - math.floor(n)) if forme.appels_fractionnaires and j == nb - 1 and n % 1 else 1.0
        t_pre_conv += poids * secondes_prefill(a, carte, pos - int(refait), pos + int(neuf), r.k_pre)
        pos += int(neuf + forme.sortie_par_appel)
    t_pre_appel = t_pre_conv / n
    # Recalcul imposé par le gabarit à chaque tour après le premier (milieu de conversation).
    milieu = T + int(forme.propre_moyen)
    t_extra = secondes_prefill(a, carte, milieu - int(forme.recalcul_par_tour), milieu, r.k_pre)
    # Recalcul d'un tour qui a perdu son cache : toute la partie propre déjà écrite (milieu de conversation).
    t_recalc = max(secondes_prefill(a, carte, T, milieu, r.k_pre), t_extra)
    suivants = max(0.0, forme.tours - 1) if forme.tours_a_recalcul is None else forme.tours_a_recalcul
    reflexions = suivants if forme.reflexions_par_conv is None else forme.reflexions_par_conv
    mem_conv = kv_garde_par_conv(a, forme.propre_moyen, r.kv_octets, r.fenetre_partagee)
    mem_prefixe = T * kv_token_plein(a, r.kv_octets)
    place = place_kv(a, carte) if r.place_kv_o is None else r.place_kv_o
    if place <= mem_prefixe:
        return Regime(False, raison="le préfixe ne tient pas dans le cache")

    intra = max(0.0, n - forme.tours)                # appels qui suivent un autre appel du même tour
    octets_token = sum(kv_token(g, r.kv_octets) for g in a.groupes)   # un token neuf prend place dans tous les groupes
    med = forme.reflexion_mediane_s or forme.reflexion_s
    garde, gi, res = 1.0, 1.0, None
    for _ in range(100):
        par_tour = garde * t_extra + (1 - garde) * t_recalc   # recalcul au 1er appel d'un tour suivant
        rho = clients_s * (t_pre_conv + suivants * par_tour + intra * (1 - gi) * t_recalc)
        if rho >= 1:
            return Regime(False, raison="préremplissage saturé")
        b = 1.0
        for it in range(2000):
            t_mem = (r.k_dec * W + k_att * (M0 - W + b * m1)) / c["bp"]
            t_calc = k_calc * b * calc1
            if r.chevauchement:
                t = max(t_mem + r.t_fixe_s, t_calc / (1 - rho))
            else:
                t = (max(t_mem, t_calc) + r.t_fixe_s) / (1 - rho)
            t *= 1 + r.cout_brouillon
            if r.pas_empirique is not None:
                t = (r.pas_empirique[0] + r.pas_empirique[1] * b) / (1 - rho)
            b_nouv = clients_s * (forme.generes / r.tau) * t
            if b_nouv > 8192:
                return Regime(False, raison="le lot diverge")
            if abs(b_nouv - b) < 1e-9:
                break
            # au-delà de 500 pas, amortir : près de la saturation l'itération oscille sans diverger (version 10)
            b = b_nouv if it < 500 else 0.5 * (b + b_nouv)
        else:
            return Regime(False, raison="pas de point fixe")
        if r.lot_max is not None and b > r.lot_max:
            return Regime(False, raison="lot au-delà de --max-num-seqs")
        if r.memoire_lot and mem_prefixe + b * mem_conv > place:
            return Regime(False, raison="le lot en décodage ne tient pas dans le cache")
        # Tour : chaque appel attend un pas, préremplit son neuf, décode ; outils entre les appels.
        ttft = t + t_pre_appel
        if r.attente_lot is not None and r.lot_max is not None:
            u = b / r.lot_max
            if u >= 1:
                return Regime(False, raison="lot au-delà de --max-num-seqs")
            ttft += r.attente_lot[0] * u ** r.attente_lot[1] / (1 - u)
        tour = forme.appels_par_tour * (ttft + forme.t_appel_fixe_s + (forme.sortie_par_appel / r.tau) * t) \
            + (forme.appels_par_tour - 1) * forme.delai_outil_s
        if r.hote and not r.prechargement and r.recharge_chaque_tour:
            tour += mem_conv / hote_bp                 # recharger le cache depuis l'hôte
        tour += suivants / forme.tours * par_tour        # recalcul (gabarit, cache perdu), en moyenne par tour
        tour += (forme.appels_par_tour - 1) * (1 - gi) * t_recalc   # cache perdu entre deux appels d'un tour
        duree = reflexions * forme.reflexion_s + forme.tours * tour
        ouvertes = clients_s * duree
        actives = clients_s * forme.tours * tour         # conversations dans un tour (cache requis sur la carte)
        gi_nouv, rotation, tok = 1.0, None, None
        if r.cache_lru:
            # Rotation des blocs libres (LRU) : survie T = place libre / débit d'allocation ; le cache d'un tour
            # survit si l'écart avant l'appel suivant est plus court que T (écart log-normal).
            tok = (forme.propre_initial + (n - 1) * (forme.entree_par_appel + forme.recalcul_par_appel)
                   + suivants * (1 - garde) * forme.propre_moyen
                   + intra * (1 - gi) * forme.propre_moyen + forme.generes)
            libre = place - mem_prefixe - b * mem_conv
            debit_octets = clients_s * tok * octets_token
            rotation = r.facteur_rotation * libre / debit_octets if libre > 0 else 0.0
            ecart_intra = ttft + forme.t_appel_fixe_s + (forme.sortie_par_appel / r.tau) * t + forme.delai_outil_s
            survie = lambda T_, ecart, sig: 0.0 if T_ <= 0 else 0.5 * (1 + math.erf(math.log(T_ / ecart) / (sig * math.sqrt(2))))
            garde_nouv = survie(rotation, med, forme.reflexion_sigma)
            gi_nouv = survie(rotation, ecart_intra, 0.5)
            if r.hote:                                   # le déchargement vers le CPU garde ce que la carte rend
                T_cpu = r.cpu_utile * r.cpu_octets / debit_octets
                sig = forme.reflexion_sigma if r.sigma_hote is None else r.sigma_hote
                g_cpu, gi_cpu = survie(T_cpu, med, sig), survie(T_cpu, ecart_intra, 0.5)
                tour += max(0.0, g_cpu - garde_nouv) * suivants / forme.tours * mem_conv / hote_bp
                garde_nouv, gi_nouv = max(garde_nouv, g_cpu), max(gi_nouv, gi_cpu)
        elif r.hote:
            besoin = max(b, actives) * mem_conv if not r.prechargement else b * mem_conv
            if mem_prefixe + besoin > place:
                return Regime(False, raison="les tours en cours ne tiennent pas dans le cache")
            garde_nouv = 1.0
        else:
            garde_nouv = min(1.0, (place - mem_prefixe) / max(1.0, ouvertes * mem_conv))
        pcie = clients_s * suivants * 2 * mem_conv / c["hote"] if r.hote else 0.0   # part du lien (débit nominal)
        if pcie >= 1:
            return Regime(False, raison="lien vers l'hôte saturé")
        res = Regime(True, clients_s * 3600, b, t, tour, ouvertes, garde_nouv, rho, pcie)
        res.garde_intra = gi_nouv
        res.rotation_s = rotation if r.cache_lru else None
        res.neufs_s = clients_s * tok if r.cache_lru else None
        if abs(garde_nouv - garde) < 1e-6 and abs(gi_nouv - gi) < 1e-6:
            break
        garde = 0.5 * garde + 0.5 * garde_nouv
        gi = 0.5 * gi + 0.5 * gi_nouv
    return res


def debit_sous_seuil(forme, a, carte, r, seuil=SEUIL_TOUR_S, facteur_p95=1.0):
    """Plus grand débit (clients par heure) dont le tour, multiplié par `facteur_p95`, tient le seuil.

    `facteur_p95` = tour p95 / tour moyen ; 1,0 reproduit la convention de Fable (tour moyen
    comparé au seuil). Hypothèse à remplacer par la mesure de la répétition à sec (E2).
    """
    def tient(lam):
        g = regime(lam, forme, a, carte, r)
        return g.stable and g.tour_s * facteur_p95 <= seuil, g

    ok, g = tient(1e-5)
    if not ok:
        return Regime(False, raison="seuil manqué même à vide : " + (g.raison or f"tour {g.tour_s:.1f} s"))
    bas, haut = 1e-5, 200.0   # v17 : 20 clients/s bornaient la recherche (72 000/h), trop bas pour un MoE
    for _ in range(80):
        milieu = math.sqrt(bas * haut)
        if tient(milieu)[0]:
            bas = milieu
        else:
            haut = milieu
    return tient(bas)[1]


def limite_physique(forme, a, carte="H100", kv_octets=1, seuil=SEUIL_TOUR_S, hote=True):
    """Limite physique de la section 9 du protocole v5, écrite en calcul.

    Une carte parfaite, sur la même forme de conversations :
      - lit les poids et le préfixe partagé une seule fois par pas pour tout le lot ;
      - lit la partie propre du cache une fois par séquence et par pas ;
      - lit les schémas d'outils, identiques pour tous, comme une partie du préfixe partagé ;
      - ne recalcule rien (ni outils déplacés par le gabarit, ni cache perdu) : avec `hote=True`, le cache des conversations qui réfléchissent attend
        dans la mémoire du CPU et revient avant le client (préchargement parfait) ; avec
        `hote=False`, seule la mémoire de la carte compte ;
      - tourne à 100 % de sa bande passante et de son calcul, calcul et mémoire se recouvrant ;
      - prend le plus grand lot qui tient encore le tour sous le seuil.
    Ajouts de E3 au texte du protocole : la limite dépend de la précision du cache et de la place
    mémoire de la carte, qu'il faut donc nommer. Par défaut, la carte parfaite a droit au cache en
    FP8 (`kv_octets=1`), puisque c'est une marche permise : ainsi aucune configuration mesurée ne
    peut dépasser la limite, et le rendement se compare d'une marche à l'autre.
    """
    r = replace(PARFAIT, kv_octets=kv_octets, hote=hote, prechargement=hote)
    return debit_sous_seuil(forme.gabarit_fige(), a, carte, r, seuil)


def rendement(clients_h_mesures, limite):
    """Rendement de la section 9 : débit mesuré / limite physique."""
    return clients_h_mesures / limite.clients_h


# Escalier de la section 10, dans l'ordre du protocole. Une marche = un changement.
# Les valeurs du décodage spéculatif et du kernel géant sont des hypothèses sourcées dans le plan.
MARCHES = (
    ("Référence vLLM 0.32 (cache BF16, gabarit officiel)", {}),
    ("Gabarit qui fige les outils dans le préfixe", "forme:gabarit"),
    ("Cache KV en FP8 (astérisque)", dict(kv_octets=1)),
    ("Cache gardé sur l'hôte pendant la réflexion", dict(hote=True)),
    ("Préchargement avant le retour du client", dict(prechargement=True)),
    ("Agent : 25 % d'appels en moins", "forme*appels_par_tour=0.75"),
    ("Décodage spéculatif (tau 1,8, gamma 3, brouillon 5 %)", dict(tau=1.8, gamma=3, cout_brouillon=0.05)),
    ("Kernel de préfixe partagé", dict(partage_prefixe=True)),
    ("Kernel géant (k_dec x 0,9)", "k_dec*0.9"),
)


def appliquer(marche, forme, r):
    """Applique une marche à (forme, réglage)."""
    if isinstance(marche, dict):
        return forme, replace(r, **marche)
    if marche == "forme:gabarit":
        return forme.gabarit_fige(), r
    if marche.startswith("forme:"):
        cle, val = marche[6:].split("=")
        return replace(forme, **{cle: float(val)}), r
    if marche.startswith("forme*"):
        cle, val = marche[6:].split("=")
        return replace(forme, **{cle: getattr(forme, cle) * float(val)}), r
    if marche.startswith("k_dec*"):
        x = float(marche[6:])            # kernel géant : tout le pas de décodage raccourcit
        return forme, replace(r, k_dec=r.k_dec * x, k_att=None if r.k_att is None else r.k_att * x)
    raise ValueError(marche)


def escalier(forme, a, carte="H100", base=Reglage()):
    """Chaque marche seule contre la référence, et cumulée dans l'ordre du protocole."""
    ref = debit_sous_seuil(forme, a, carte, base)
    lignes, f_cum, r_cum = [], forme, base
    for nom, m in MARCHES:
        f_seul, r_seul = appliquer(m, forme, base)
        if m == dict(prechargement=True):
            r_seul = replace(r_seul, hote=True)      # le préchargement n'a de sens qu'avec l'hôte
        seul = debit_sous_seuil(f_seul, a, carte, r_seul)
        f_cum, r_cum = appliquer(m, f_cum, r_cum)
        cum = debit_sous_seuil(f_cum, a, carte, r_cum)
        lignes.append((nom, seul, cum))
    return ref, lignes


def formes_du_protocole(nom, version=4):
    """Le règlement à sa taille naturelle, puis la sensibilité du protocole : 2x, 4x et 36 000 tokens.
    version=2 : la forme des versions 2 et 3 du plan (tests de la classe H)."""
    formes, regs = (FORMES_BANC_V2, REGLEMENT_V2) if version == 2 else (FORMES_BANC, REGLEMENT)
    f, reg = formes[nom], regs[nom]
    return (("naturel", f), ("2x", f.avec_reglement(reg, 2)), ("4x", f.avec_reglement(reg, 4)),
            ("36 000", f.avec_reglement(reg, tokens=36_000)))


# KB1 : trois efficacités séparées, chacune avec sa fourchette sourcée (banc/kernel-plan.md, section 2.1).
#   k_dec (poids) : 1,25 (SGLang à 80 % de la bande passante, Llama-2-13B au lot de 1 sur H100,
#                   ForgeMegakernel) à 2,5 (notre calage L40S du 22/10) ;
#   k_att (cache) : 1,2 (FlashInfer, 83 à 85 % sur H100 SXM, figure 12) à 2,5 (FlashAttention à 28-44 %
#                   au lot de 16, FlashInfer figure 8 ; et le calage du 22/10) ;
#   k_pre         : 1,5 (FA3 à 75-85 % au préremplissage, GEMM FP8 un peu en dessous) à 3,3 (hypothèse de E0).
COINS = tuple(dict(k_dec=kd, k_att=ka, k_pre=kp)
              for kd in (1.25, 2.5) for ka in (1.2, 2.5) for kp in (1.5, 1 / 0.30))
CENTRE = dict(k_dec=2.5, k_att=1.6, k_pre=1 / 0.30)


def gain_marche(marche, forme, a, eff, carte="H100", avant=()):
    """Gain d'une marche, pour un jeu d'efficacités `eff`, après les marches `avant` (déjà appliquées)."""
    f, r = forme, replace(Reglage(), **eff)
    for m in avant:
        f, r = appliquer(m, f, r)
    ref = debit_sous_seuil(f, a, carte, r)
    f2, r2 = appliquer(marche, f, r)
    if marche == dict(prechargement=True):
        r2 = replace(r2, hote=True)
    g = debit_sous_seuil(f2, a, carte, r2)
    return g.clients_h / ref.clients_h


def fourchette(marche, forme, a, avant=()):
    """(min, centre, max) du gain sur les 8 coins de COINS, et au point central CENTRE."""
    xs = [gain_marche(marche, forme, a, e, avant=avant) for e in COINS]
    return min(xs), gain_marche(marche, forme, a, CENTRE, avant=avant), max(xs)


def _f(g):
    return f"{g.clients_h:,.0f}".replace(",", " ") if g.stable else "—"


def main():
    print("# Modèle de capacité E3 (H100 SXM, sous le seuil de 10 s, forme mesurée du banc)\n")
    cal = calage_22_10()
    print(f"Calage du 22/10 (partie A) : k_dec = {cal['k_dec']:.2f}, k_pre = {cal['k_pre']:.2f}, "
          f"contrôle {controle_22_10(cal['k_pre'], cal['k_dec']):.0f} conversations/h.\n")
    print("## 1. Les deux modèles, depuis leur config.json\n")
    print("| | Paramètres texte | Poids lus par pas | Cache par token (couches pleines, BF16) | "
          "Fenêtre glissante par conversation (BF16) | Place du cache sur H100 |")
    print("|---|---|---|---|---|---|")
    for a in ARCHIS.values():
        fen = sum(kv_token(g, 2) * g.fenetre for g in a.groupes if g.fenetre)
        print(f"| {a.nom} | {params_texte(a) / 1e9:.2f} G | {octets_poids_lus(a) / 1e9:.2f} Go | "
              f"{kv_token_plein(a, 2):,} o | {fen / 1e6:.0f} Mo | {place_kv(a, 'H100') / 1e9:.1f} Go |"
              .replace(",", " "))
    for nom_a, a in ARCHIS.items():
        print(f"\n## 2. {a.nom} : référence, limite physique et rendement\n")
        print("| Règlement | Préfixe partagé | k_dec | Référence (clients/h) | Lot | Tour | Cache gardé | "
              "Part du préremplissage | Limite physique | Rendement |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for nom_f, f in formes_du_protocole(nom_a):
            lim = limite_physique(f, a)
            for k in (1.5, 2.5):
                g = debit_sous_seuil(f, a, "H100", Reglage(k_dec=k))
                rend = f"{rendement(g.clients_h, lim):.0%}" if g.stable else "—"
                print(f"| {nom_f} | {f.prefixe} | {k} | {_f(g)} | {g.lot:.1f} | {g.tour_s:.1f} s | {g.garde:.0%} | "
                      f"{g.part_prefill:.0%} | {_f(lim)} | {rend} |")
        print(f"\n### KB1 : chaque marche seule, au centre (k_dec 2,5, k_att 1,6, k_pre 3,3) et sur les 8 coins\n")
        print("| Marche | " + " | ".join(n for n, _ in formes_du_protocole(nom_a)) + " |")
        print("|---|" + "---|" * len(formes_du_protocole(nom_a)))
        lignes_kb1 = list(MARCHES[1:]) + [("Kernel après le gabarit", dict(partage_prefixe=True), ("forme:gabarit",)),
                                          ("Kernel après le gabarit et le FP8", dict(partage_prefixe=True),
                                           ("forme:gabarit", dict(kv_octets=1)))]
        for ligne in lignes_kb1:
            nom, marche, avant = (ligne + ((),))[:3]
            cases = []
            for _, f in formes_du_protocole(nom_a):
                lo, c, hi = fourchette(marche, f, a, avant=avant)
                cases.append(f"x{c:.2f} ({lo:.2f} à {hi:.2f})")
            print(f"| {nom} | " + " | ".join(cases) + " |")
        for nom_f, f in formes_du_protocole(nom_a):
            ref, lignes = escalier(f, a)
            print(f"\n### Escalier, {a.nom}, règlement {nom_f}, k_dec 2,5 (référence {_f(ref)} clients/h)\n")
            print("| Marche | Seule (clients/h) | Gain seule | Cumulée (clients/h) | Lot cumulé | Tour cumulé |")
            print("|---|---|---|---|---|---|")
            for nom, seul, cum in lignes:
                gain = f"x{seul.clients_h / ref.clients_h:.2f}" if seul.stable and ref.stable else "—"
                print(f"| {nom} | {_f(seul)} | {gain} | {_f(cum)} | {cum.lot:.1f} | {cum.tour_s:.1f} s |")


# ------------------------------------------------------------------ Version 9 : recalage sur les marches 1 à 4 (09/11)
# Séance marches-h100-20261109-1405 (H100 SXM, vLLM 0.32.0, Gemma, robot IA, 4 096 x 32) ; mesures dans
# mesures/marches-h100-09-11.md et ~/.cache/agent-sous-charge/seances/marches-h100-20261109-1405/. Calculs :
# banc/kernel-plan.md, section 2.8. Ce que la v6-v7 supposait de travers, mesuré sur 9 paliers :
#   - la forme : 124,5 tokens de croissance par appel (pas 206,6 : les 206,6 de l'essai mêlaient croissance et
#     recalcul), 66 recalculés en plus à chaque appel, 3,50 tours de 2,10 appels, 51,3 générés ; d'où l'historique
#     d'un tour suivant au-delà du préfixe : 2 856 tokens sans gabarit (v6 : 3 099), 800 avec (v6 : 1 066) ;
#   - la place du cache : 39,96 Gio (v5 : 37,64) ;
#   - le cache gardé sur la carte : 23 % des tours suivants à 41/min avec le gabarit (v6 : 4 %) : facteur 1,4 sur la
#     rotation des blocs libres ;
#   - k_pre, k_dec et k_att calés ensemble sur 7 paliers (écart quadratique 2,4 % sur le tour p95), au lieu de k_pre seul ;
#   - l'hôte (connecteur simple) : environ 1 Go rechargé par tour suivant sans gabarit (400 blocs de 2,6 Mo), 0,1 s
#     de plus au premier token (environ 10 Go/s vus par la requête) ; pertes et succès partiels plus nombreux que
#     prévus : part utile du cache de l'hôte calée sur la limite mesurée (2 845 clients/h).
SEANCE_MARCHES = pathlib.Path.home() / ".cache/agent-sous-charge/seances/marches-h100-20261109-1405"
FORME_V9 = replace(FORMES_V6["gemma"], tours=3.50, appels_par_tour=2.10, propre_initial=5_731 - 3_545,
                   entree_par_appel=124.5, recalcul_par_appel=66, sortie_par_appel=51.3)
RECALAGE_V9 = dict(k_pre=2.25, k_dec=1.90, k_att=0.8, facteur_rotation=1.4, place_kv_o=39.96 * GIO,
                   fenetre_partagee=True, recharge_chaque_tour=False, lot_max=32)
P95_V9 = 2.15            # tour p95 / tour moyen : 2,09 à 2,19 sur les paliers sous 10 s
# Coins : les deux bouts du creux de l'ajustement (k_att 0,6 ou 1,6 avec leurs k_pre et k_dec), facteur p95 2,09 ou 2,19.
COINS_V9 = tuple((dict(k_att=ka, k_pre=kp, k_dec=kd), p)
                 for ka, kp, kd in ((0.6, 2.20, 1.975), (1.6, 2.40, 1.60)) for p in (2.09, 2.19))
# Le connecteur simple joué le 09/11, calé sur la marche 2 : 10 Go/s vus par la requête (0,1 s de plus au premier
# token d'un tour suivant, pour ~1 Go) ; +1,5 ms par pas (régression du temps par token sur les 9 paliers :
# 12 ms + 0,48 ms par séquence + 2,9 ms par millier de tokens neufs/s, + 1,5 ms avec l'hôte) ; survie dans l'hôte
# calée sur les pertes mesurées (pertes franches et succès partiels, en tokens recalculés : 3 %, 18 %, 29 % à 41, 53,
# 66/min) et sur la limite (2 845 clients/h ; le modèle : 2 882).
HOTE_SIMPLE = dict(hote=True, cpu_octets=200 * GIO, hote_o_s=10e9, t_fixe_s=0.0015, cpu_utile=1.05, sigma_hote=0.8)
# Le connecteur natif, supposé [H] : copies groupées (25 Go/s vus par la requête), seuls les blocs des prompts gardés
# (offload_prompt_only, vrai par défaut : environ 15 % de place en plus), surcoût par pas 0,5 ms.
HOTE_NATIF = dict(HOTE_SIMPLE, hote_o_s=25e9, t_fixe_s=0.0005, cpu_utile=1.05 * 1.15)
BASES_V9 = {   # nom : (gabarit ?, changements du réglage)
    "reference": (False, {}),
    "hote": (False, HOTE_SIMPLE),
    "gabarit": (True, {}),
    "cumul": (True, HOTE_SIMPLE),                               # la base de la séance suivante si /dev/shm < 220 Gio
    "cumul400": (True, dict(HOTE_SIMPLE, cpu_octets=400 * GIO)),  # ce qu'a servi la marche 4
    "cumul_natif": (True, HOTE_NATIF),                          # la base si /dev/shm >= 220 Gio
    "hote_natif": (False, HOTE_NATIF),
}
# Mesures de la séance (clients/min, tour p95, tokens neufs/s, lot, part des tours suivants qui perdent leur cache).
MESURES_MARCHES = {
    "reference": ((24, 9.139, 3952, 4.96, 0.92), (28, 10.092, 4769, 6.65, 0.98)),
    "hote": ((41, 8.314, 2295, 6.86, 0.01), (53, 11.465, 4052, 13.01, 0.08), (66, 18.742, 5985, 23.89, 0.23)),
    "gabarit": ((41, 7.157, 1801, 6.05, 0.77), (49, 7.961, 2430, 8.74, 0.89), (60, 8.722, 2978, 11.59, 0.97)),
    "cumul400": ((66, 7.817, 1457, 10.98, 0.0),),
}
LIMITES_MESUREES = {"reference": 1_657, "hote": 2_845, "gabarit": 3_600, "cumul400": 3_960}   # gabarit, cumul : au moins


def _marche_v9(nom, coin):
    """Une marche de la v7, relative au réglage du coin (le moteur retire 5 % au k_dec du coin, pas de la v5)."""
    if nom == "moteur":
        return dict(k_dec=coin["k_dec"] * 0.95)
    return dict(MARCHES_V7[nom])


def reglage_v9(coin=None, **chg):
    c = dict(RECALAGE_V9, **(coin or {}))
    c.update(chg)
    return reglage_h100("gemma", cache_lru=True, **c)


def _forme_v9(base):
    return FORME_V9.gabarit_fige() if BASES_V9[base][0] else FORME_V9


def regime_v9(base, clients_min, coin=None, **chg):
    return regime(clients_min / 60, _forme_v9(base), ARCHIS["gemma"], "H100", reglage_v9(coin, **dict(BASES_V9[base][1], **chg)))


def debit_v9(base, coin=None, facteur_p95=None, **chg):
    return debit_sous_seuil(_forme_v9(base), ARCHIS["gemma"], "H100", reglage_v9(coin, **dict(BASES_V9[base][1], **chg)),
                            facteur_p95=P95_V9 if facteur_p95 is None else facteur_p95)


def fourchette_v9(base, **chg):
    """(min, centre, max) du débit sous le seuil, en clients/h, sur les coins de COINS_V9."""
    c = debit_v9(base, **chg).clients_h
    xs = [debit_v9(base, coin, p, **chg).clients_h for coin, p in COINS_V9]
    return min(xs), c, max(xs)


def predire_v9(base="cumul", marches=ORDRE_V7, coin=None, facteur_p95=None, **extra):
    """Comme predire_v7, sur le réglage recalé : (base, [(nom, seule, cumulée)])."""
    k = dict(RECALAGE_V9, **(coin or {}))
    d = lambda **c: debit_v9(base, coin, facteur_p95, **dict(extra, **c))
    ref, cumul, lignes = d(), {}, []
    for nom in marches:
        m = _marche_v9(nom, k)
        cumul.update(m)
        lignes.append((nom, d(**m), d(**cumul)))
    return ref, lignes


def fourchette_marches_v9(base="cumul", marches=ORDRE_V7):
    """Pour chaque marche cumulée : (min, centre, max) en clients/h sur les coins."""
    centre = predire_v9(base, marches)
    coins = [predire_v9(base, marches, coin, p) for coin, p in COINS_V9]
    out = [("base", min(c[0].clients_h for c in coins), centre[0].clients_h, max(c[0].clients_h for c in coins))]
    for i, (nom, _, cum) in enumerate(centre[1]):
        xs = [c[1][i][2].clients_h for c in coins]
        out.append((nom, min(xs), cum.clients_h, max(xs)))
    return out


def lire_marches(seance=SEANCE_MARCHES, prefixes=None):
    """Observables de chaque palier des marches 1 à 4 (fenêtre de mesure) : forme des conversations, tours suivants
    qui perdent leur cache, tokens recalculés, premier token par sorte d'appel. Les traces sont lues dans journal.jsonl."""
    prefixes = prefixes or {"m1-reference": 3_520, "m2-hote": 3_520, "m3-gabarit": 5_568, "m4-cumul": 5_568}
    out = {}
    for m, P in prefixes.items():
        L = [json.loads(l) for l in (seance / m / "journal.jsonl").read_text().splitlines()]
        fen = {}
        for x in L:
            if x.get("type") == "palier" and x["evenement"] in ("fenetre", "fin_fenetre"):
                fen.setdefault(x["palier"], {"debit": x["debit"]})[x["evenement"]] = x["t"]
        par_conv = {}
        for x in L:
            if x.get("type") == "appel" and x["statut"] == "ok":
                par_conv.setdefault(x["conv"], []).append(x)
        for v in par_conv.values():
            v.sort(key=lambda x: x["envoi"])
        for w in fen.values():
            if "fin_fenetre" not in w:
                continue
            a, b = w["fenetre"], w["fin_fenetre"]
            ap = [x for x in L if x.get("type") == "appel" and x["statut"] == "ok" and a <= x["envoi"] <= b]
            premiers = [x for x in ap if x["tour"] == 0 and x["rang"] == 0]
            suiv = [x for x in ap if x["rang"] == 0 and x["tour"] > 0]
            intra = [x for x in ap if x["rang"] > 0]
            perdus = [x for x in suiv if x["tokens_cache"] <= P + 16]
            croissance = [v[i]["tokens_entree"] - v[i - 1]["tokens_entree"] - v[i - 1]["generes"]
                          for v in par_conv.values() for i in range(1, len(v)) if a <= v[i]["envoi"] <= b]
            tours = [x["duree"] for x in L if x.get("type") == "tour" and a <= x["envoi"] <= b and x["resultat"] == "ok"]
            recalc = lambda v: st.mean(x["tokens_entree"] - x["tokens_cache"] for x in v) if v else 0.0
            ttft = lambda v: st.mean(x["premier"] - x["envoi"] for x in v if x["premier"]) if v else 0.0
            out[(m, w["debit"])] = dict(
                appels_par_conv=len(ap) / max(1, len(premiers)), appels_par_tour=len(ap) / max(1, len(tours)),
                croissance=st.mean(croissance), generes=st.mean(x["generes"] for x in ap),
                au_dela_prefixe=st.mean(x["tokens_entree"] - P for x in suiv),
                perdus=len(perdus) / len(suiv), recalcul_intra=recalc(intra),
                recalcul_suivant_garde=recalc([x for x in suiv if x not in perdus]),
                neufs_s=sum(x["tokens_entree"] - x["tokens_cache"] for x in ap) / (b - a),
                tour_moyen_s=st.mean(tours), ttft_premier=ttft(premiers), ttft_suivant=ttft(suiv), ttft_intra=ttft(intra))
    return out


# ------------------------------------------------------------------ Version 10 : compresser le cache au-delà du FP8
# Préparée à sec (banc/kernel-plan.md, section 2.9). Base : après les marches 5 à 7 (moteur, FP8, MTP), gabarit + hôte
# 400 Gio (retenu par l'orchestrateur), sans plafond de lot (le plafond de 32 séquences est levé d'abord, marche à part).
# Octets par élément, relatifs au FP8, lus dans vLLM 0.32.0 (taille des pages, tête de 256) :
#   int4_per_token_head (TRITON_ATTN) : 128 + 128 + 8 octets d'échelles pour 512 en FP8 -> 0,516 ;
#   nvfp4 (FlashInfer FA2 sur SM90) : 4 bits + une échelle FP8 par 16 valeurs -> 0,5625 ;
#   turboquant_k8v4 : K en FP8 (256) + V sur 4 bits (128 + 4) -> 0,758.
COMPRESSIONS_V10 = {
    "plafond": dict(lot_max=None),
    "kv_unique": dict(kv_unique=True),
    "int4": dict(kv_octets=0.516),
    "nvfp4": dict(kv_octets=0.5625),
    "tq_k8v4": dict(kv_octets=0.758),
    "int4_kv_unique": dict(kv_octets=0.516, kv_unique=True),
    "int4_glissantes": dict(octets_glissantes=0.516),            # INT4 sur les 50 glissantes, FP8 sur les 10 pleines
}


def base_v10(coin=None, lot_max=32):
    """Le réglage après les marches 5 à 7, sur la base cumulée à 400 Gio."""
    k = dict(RECALAGE_V9, **(coin or {}))
    c = dict(BASES_V9["cumul"][1], cpu_octets=400 * GIO, lot_max=lot_max)
    for nom in ORDRE_V7:
        c.update(_marche_v9(nom, k))
    return c


def gain_v10(nom, coin=None, facteur_p95=None, lot_max=None):
    """(débit après la compression, débit avant) en clients/h, après les marches 5 à 7, plafond de lot levé."""
    f = FORME_V9.gabarit_fige()
    p = P95_V9 if facteur_p95 is None else facteur_p95
    d = lambda **x: debit_sous_seuil(f, ARCHIS["gemma"], "H100", reglage_v9(coin, **x), facteur_p95=p).clients_h
    avant = base_v10(coin, lot_max)
    return d(**dict(avant, **COMPRESSIONS_V10[nom])), d(**avant)


# ------------------------------------------------------------------ Version 11 : recalage sur les marches 5 à 7 (09/11 au soir)
# Séance marches2-h100-20261109-1927 (mesures/marches2-h100-09-11.md). Base gabarit + hôte 400 Gio : 86/min 8,96 s,
# 96/min 9,50 s, 111/min 11,93 s (modèle v9 : 8,91, 9,34, 10,10 ; l'écart à 111 est la file du lot : 15 % du temps à 32,
# 4,3 requêtes en attente). FP8 à 119/min : temps par token 35,8 ms à 30,9 séquences, celui du BF16 à 2 % près (le FP8 ne
# gagne que de la place). MTP à 212/min : 3,47 tokens par pas, 25,7 ms par token à 30 séquences, soit un pas qui coûte
# 1,9 fois un pas simple. Calculs : banc/kernel-plan.md, section 2.10.
SEANCE_MARCHES2 = pathlib.Path.home() / ".cache/agent-sous-charge/seances/marches2-h100-20261109-1927"
ATTENTE_LOT_V11 = (0.85, 7.3)          # calée sur 96/min (attente ~0,04 s par appel) et 111/min (~0,40 s)
MARCHES_V11 = {
    "fp8": dict(kv_octets=1, k_att=RECALAGE_V9["k_att"] * 2.0),   # même temps de lecture, deux fois plus de place
    "mtp": dict(tau=3.47, gamma=3, cout_brouillon=0.9),
}
COINS_V11 = (   # (changement des marches, facteur p95) : FP8 un peu plus rapide ou non, MTP plus ou moins cher
    (dict(fp8=1.5, cout=0.8), 2.09), (dict(fp8=1.5, cout=1.0), 2.19), (dict(fp8=2.2, cout=0.8), 2.09),
    (dict(fp8=2.2, cout=1.0), 2.19))
MESURES_MARCHES2 = {"base": ((86, 8.963, 16.43), (96, 9.50, 20.0), (111, 11.926, 27.16)),
                    "fp8": ((119, 22.789, 30.9),), "mtp": ((212, float("inf"), 30.0),)}


def reglage_v11(plafond=32, marches=(), coin=None, **chg):
    """Base gabarit + hôte 400 Gio, --max-num-seqs `plafond` (None : sans plafond), marches parmi fp8 et mtp."""
    c = dict(BASES_V9["cumul"][1], cpu_octets=400 * GIO, lot_max=plafond, attente_lot=ATTENTE_LOT_V11)
    for nom in marches:
        m = dict(MARCHES_V11[nom])
        if coin and nom == "fp8":
            m["k_att"] = RECALAGE_V9["k_att"] * coin["fp8"]
        if coin and nom == "mtp":
            m["cout_brouillon"] = coin["cout"]
        c.update(m)
    c.update(chg)
    return reglage_v9(**c)


def regime_v11(clients_min, plafond=32, marches=(), coin=None, **chg):
    return regime(clients_min / 60, FORME_V9.gabarit_fige(), ARCHIS["gemma"], "H100", reglage_v11(plafond, marches, coin, **chg))


def debit_v11(plafond=32, marches=(), coin=None, facteur_p95=None, **chg):
    return debit_sous_seuil(FORME_V9.gabarit_fige(), ARCHIS["gemma"], "H100", reglage_v11(plafond, marches, coin, **chg),
                            facteur_p95=P95_V9 if facteur_p95 is None else facteur_p95)


def fourchette_v11(plafond=32, marches=(), **chg):
    c = debit_v11(plafond, marches, **chg).clients_h
    xs = [debit_v11(plafond, marches, coin, p, **chg).clients_h for coin, p in COINS_V11]
    return min(xs), c, max(xs)


def paliers_v11(bas, centre):
    """Trois débits (clients/min) qui visent bas : sous le coin bas, sous le centre, au centre."""
    return (round(bas / 60 * 0.9), round(centre / 60 * 0.9), round(centre / 60 * 1.02))


# ------------------------------------------------------------------ Version 12 : l'agent qui travaille moins, les poids en 4 bits
# Mesuré sur l'enregistrement du 09/11 au soir (198 conversations, tokens) et le texte de 311 conversations : 7,25 appels
# par conversation (3,79 appels d'outil de 41,7 tokens générés, 3,46 réponses de 61,9) ; le seul appel qui ne dépend pas
# du résultat précédent est consulter_client juste après verifier_identite (0,78 par conversation) ; les résultats
# d'outils font 367 tokens par conversation, dont lister_operations 38 % (672 tokens) et consulter_client 34 % (229).
# Calculs : banc/kernel-plan.md, section 2.11.
FORME_V12 = replace(FORME_V9, appels_fractionnaires=True)
AGENT_V12 = {   # nom : (appels en moins, tokens générés en moins, tokens de résultats d'outils en moins), par conversation
    "parallele": (0.78, 0.78 * 12.7, 0.0),          # consulter_client dans le message de verifier_identite (+29 tokens)
    "raccourcir": (0.0, 0.0, 240.0),                # lister_operations filtré, champs inutiles retirés (spécification)
    "code": (1.44, 1.44 * 36.7, 0.0),               # verifier_identite(motif) rend la fiche et la liste du motif
    "code_raccourcir": (1.44, 1.44 * 36.7, 240.0),
}
# Poids en 4 bits sur H100 : octets lus par pas relatifs au FP8 (tête et plongements gardés en BF16) et préremplissage.
#   W4A16 (google/gemma-4-31B-it-qat-w4a16-ct, int4 groupes de 32 : 4,5 bits) : Marlin ou Machete, activations BF16, donc
#   les produits linéaires du préremplissage au débit BF16 (989 au lieu de 1 979 TFLOP/s) : k_pre x 1,85 ;
#   W4A8 FP8 (CUTLASS, int4 groupes de 128 : 4,125 bits ; aucun point de contrôle publié) : k_pre x 1,0 à 1,3 [H].
POIDS_V12 = {"w4a16": dict(poids=0.601, pre=1.85), "w4a8": dict(poids=0.558, pre=1.15)}


def forme_agent_v12(nom=None):
    f = FORME_V12
    if nom is None:
        return f
    moins, gen_moins, res_moins = AGENT_V12[nom]
    n = f.appels
    n2 = n - moins
    return replace(f, appels_par_tour=n2 / f.tours, entree_par_appel=((n - 1) * f.entree_par_appel - res_moins) / (n2 - 1),
                   sortie_par_appel=(n * f.sortie_par_appel - gen_moins) / n2)


def reglage_poids_v12(nom, coin=None, pre=None):
    k = dict(RECALAGE_V9, **(coin or {}))
    x = POIDS_V12[nom]
    return dict(k_dec=k["k_dec"] * x["poids"], k_pre=k["k_pre"] * (x["pre"] if pre is None else pre))


def debit_v12(agent=None, poids=None, plafond=64, marches=("fp8", "mtp"), coin=None, facteur_p95=None, pre=None, **chg):
    f = forme_agent_v12(agent).gabarit_fige()
    c = dict(reglage_poids_v12(poids, pre=pre), **chg) if poids else chg
    return debit_sous_seuil(f, ARCHIS["gemma"], "H100", reglage_v11(plafond, marches, coin, **c),
                            facteur_p95=P95_V9 if facteur_p95 is None else facteur_p95)


def gain_v12(agent=None, poids=None, plafond=64, marches=("fp8", "mtp"), **chg):
    """(centre, min, max) du gain sur la même configuration sans le levier, coins de COINS_V11."""
    g = lambda coin=None, p=None: (debit_v12(agent, poids, plafond, marches, coin, p, **chg).clients_h
                                   / debit_v12(None, None, plafond, marches, coin, p).clients_h)
    xs = [g(c, p) for c, p in COINS_V11]
    return g(), min(xs), max(xs)


# ------------------------------------------------------------------ Version 13 : recalage sur la séance « plafond 64 » (10/11)
# Séance marches3-h100-20261109-2237 (mesures/marches3-h100-10-11.md). Moteur "video":0 (FA4 sur toutes les couches,
# blocs de 32) à 64 séquences : 95/min 9,09 s, 104/min 9,52 s, 114/min 10,86 s, limite 6 455 ; base sans moteur 92/min
# 9,20 s, 100/min 9,62 s. FP8 : 93/min 9,93 s, 101/min 10,87 s, 115/min 13,00 s, limite 5 615 (−13 %). MTP sur FP8 à
# 185/min : 58,8 séquences, file de 80, 3,44 tokens par pas, temps par token 47,3 ms. Calculs : kernel-plan, section 2.12.
SEANCE_MARCHES3 = pathlib.Path.home() / ".cache/agent-sous-charge/seances/marches3-h100-20261109-2237"
RECALAGE_V13 = dict(k_dec=1.5, k_att=1.1, k_pre=2.55)   # calés sur les 5 paliers du moteur et de la base (1,5 % d'écart)
# Le FP8 du cache sur cette carte : blocs de 64 (FA3 pour les couches glissantes, FA4 pour les pleines), plus petit commun
# multiple de 128 tokens pour le cache du préfixe (32 sans FP8) : +50 tokens recalculés par appel (236 contre 186
# mesurés) ; lecture du cache k_att x 2,2 pour deux fois moins d'octets (1,1 fois le temps du BF16) ; préremplissage x 1,05.
FP8_V13 = dict(recalcul_en_plus=50, k_att=2.2, k_pre=1.05)
# Le pas du MTP : (15,5 ms + 0,86 ms x lot) / (1 - part du préremplissage). L'ordonnée est la lecture des poids (k_dec 1,5 :
# 14,4 ms) et les trois passes de la tête ; la pente est calée sur le palier à 59 séquences (pas de 163 ms, part du
# préremplissage 0,59) ; elle rend le palier à 30 séquences à 16 % près. Sans FP8 : même pente au centre (0,75 à 1,00 ms),
# et la place du cache en BF16 avec la tête (34,98 Gio, vllm.log).
MTP_V13 = dict(tau=3.44, gamma=3, cout_brouillon=0.0)
MTP_RECALCUL_V13 = 121   # tokens recalculés en plus par appel avec le MTP : 357 mesurés (même à vide, 3 requêtes en cours)
                         # contre 236 au FP8 seul ; supposé le même sans FP8 [H]
PAS_MTP_V13 = {"fp8": (0.0155, 0.00086), "bf16": (0.0155, 0.00086)}
COINS_V13 = tuple((b, p) for b in (0.00075, 0.00100) for p in (2.09, 2.19))
# L'agent allégé d'E1 (BANQUE_VARIANTE=allege), mesuré par API : 7,83 -> 5,72 appels par conversation (−27 %), lectures
# −40 % de tokens ; rapporté à notre forme : −1,98 appel, −73 tokens générés, −147 tokens de résultats d'outils.
AGENT_V12["allege"] = (7.35 * (1 - 5.72 / 7.83), 7.35 * (1 - 5.72 / 7.83) * 36.7, 0.40 * 367)


def debit_v13(agent=None, fp8=False, mtp=False, plafond=64, coin=None, facteur_p95=None):
    """Le moteur ("video":0) à `plafond` séquences, gabarit et hôte 400 Gio ; FP8, MTP et agent allégé au choix."""
    f = forme_agent_v12(agent)
    c = dict(RECALAGE_V13)
    if fp8:
        f = replace(f, recalcul_par_appel=f.recalcul_par_appel + FP8_V13["recalcul_en_plus"])
        c.update(kv_octets=1, k_att=c["k_att"] * FP8_V13["k_att"], k_pre=c["k_pre"] * FP8_V13["k_pre"])
    if mtp:
        f = replace(f, recalcul_par_appel=f.recalcul_par_appel + MTP_RECALCUL_V13)
        a, b = PAS_MTP_V13["fp8" if fp8 else "bf16"]
        if coin is not None:
            b = coin
        c.update(MTP_V13, pas_empirique=(a, b), place_kv_o=34.98 * GIO)
    return debit_sous_seuil(f.gabarit_fige(), ARCHIS["gemma"], "H100", reglage_v11(plafond, (), **c),
                            facteur_p95=P95_V9 if facteur_p95 is None else facteur_p95)


def fourchette_v13(agent=None, fp8=False, mtp=False, plafond=64):
    c = debit_v13(agent, fp8, mtp, plafond).clients_h
    if mtp:
        xs = [debit_v13(agent, fp8, mtp, plafond, b, p).clients_h for b, p in COINS_V13]
    else:
        xs = [debit_v13(agent, fp8, mtp, plafond, None, p).clients_h for p in (2.09, 2.19)]
    return min(xs), c, max(xs)


# ------------------------------------------------------------------ Version 14 : MTP sans FP8 et agent allégé mesurés (10/11)
# Séance marches4-h100-20261110-0400 (mesures/marches4-h100-10-11.md). MTP (BF16, moteur, 64) : 130/min 4,60 s, 145/min
# 5,34 s, 160/min 6,76 s (lots 9,6, 13,1, 20,0) ; agent allégé seul : 135/min 11,94 s, 150/min débordé ; les deux : 175/min
# 4,86 s, 190/min 6,67 s, 210/min débordé ; limite 11 667. L'agent allégé fait 1,57 appel par tour au lieu de 2,07, mais
# 62,7 tokens générés par appel au lieu de 51,2 : autant de tokens à décoder par conversation (environ 340).
# Calculs : banc/kernel-plan.md, section 2.13.
MTP_V14 = dict(tau=3.41, gamma=3, cout_brouillon=0.0, pas_empirique=(0.015, 0.0008), place_kv_o=34.98 * GIO)
MTP_RECALCUL_V14 = 75     # tokens recalculés en plus par appel avec le MTP en BF16 (222 à 263 mesurés contre 187)


def forme_allegee_v14(f=None):
    """L'agent allégé mesuré : appels x 1,57 / 2,07, mêmes tokens générés par conversation, 7 % de tokens neufs en moins."""
    f = f or FORME_V12
    n = f.appels
    n2 = n * 1.57 / 2.07
    croissance = (n - 1) * f.entree_par_appel - 0.07 * 1230
    return replace(f, appels_par_tour=n2 / f.tours, entree_par_appel=croissance / (n2 - 1), sortie_par_appel=n * f.sortie_par_appel / n2)


def debit_v14(allege=False, mtp=False, plafond=64, facteur_p95=None, recalcul_mtp=None, **chg):
    f = forme_allegee_v14() if allege else FORME_V12
    c = dict(RECALAGE_V13)
    if mtp:
        f = replace(f, recalcul_par_appel=f.recalcul_par_appel + (MTP_RECALCUL_V14 if recalcul_mtp is None else recalcul_mtp))
        c.update(MTP_V14)
    c.update(chg)
    return debit_sous_seuil(f.gabarit_fige(), ARCHIS["gemma"], "H100", reglage_v11(plafond, (), **c),
                            facteur_p95=P95_V9 if facteur_p95 is None else facteur_p95)



# ------------------------------------------------------------------ Version 15 (R0, 10/11) : f1 mesuré par E1, banc des pas
# banc/f1-recalcul-frontieres.md (E1) : --prefix-cache-retention-interval 32 fait garder aux couches glissantes l'état des
# tokens générés. Rejeu du vrai gestionnaire de cache de vLLM 0.32.0 : 189,0 -> 155,6 tokens préremplis par appel suivant
# sans MTP (-33,4), 220,1 -> 187,6 avec le MTP qui lâche son bloc (-32,5). Il reste 14,4 tokens d'arrondi au bloc de 32 et
# 8,2 d'évictions, sans réglage. On applique -32,5 à la configuration finale (MTP, bloc gardé : recalcul +10).
F1_RECALCUL = -32.5
RECALCUL_FINALE = 10        # tokens recalculés en plus par appel avec le MTP et disable_eagle_block_drop (v15, v19)


def debit_v15(allege=False, f1=False, plafond=64, tau=None, pas=None, k_pre=None, facteur_p95=None, **chg):
    """La configuration finale du repérage d'avant gel (MTP, bloc gardé), avec f1 au choix, et des mesures du banc des
    pas à la place des calages de la v14 : `pas` = (ordonnée, pente) du pas de décodage en secondes, `k_pre`, `tau`."""
    r = RECALCUL_FINALE + (F1_RECALCUL if f1 else 0.0)
    c = dict(chg)
    if tau is not None:
        c["tau"] = tau
    if pas is not None:
        c["pas_empirique"] = tuple(pas)
    if k_pre is not None:
        c["k_pre"] = k_pre
    return debit_v14(allege=allege, mtp=True, plafond=plafond, facteur_p95=facteur_p95, recalcul_mtp=r, **c)


# ------------------------------------------------------------------ Version 16 (10/11) : le genou du lien de l'hôte
# Contre-vérification du brainstorm de Fable sur les données brutes (banc/plan-optimisation.md, § 8). Les vllm.log du
# repérage d'avant gel (relevés de 10 s) donnent, dans chaque fenêtre, la part des tokens servie par la carte et par l'hôte.
# On en tire le débit demandé au lien (tokens rechargés par appel × appels/s × 82 Ko pour les couches pleines, plus au
# plus 1 024 tokens × 819 Ko pour les glissantes). Mesuré [S] :
#   MTP seul        154/min : 3,5 Go/s (premier token p99 1,00 s) ; 171/min : 7,4 Go/s (2,12 s, rejeté)
#   MTP + option    177/min : 5,1 Go/s (1,27 s, validé)          ; 197/min : 23 à 37 Go/s (6,19 s, débordé)
#   + agent allégé  196/min : 4,4 Go/s (1,14 s, validé)          ; 218/min : 10,5 Go/s (2,63 s, rejeté)
# Le premier token p99 suit l'occupation du lien simple (environ 10 Go/s vus par une requête, mesuré le 09/11) : il passe
# 2 s vers 70 % d'occupation. Le modèle des versions 6 à 15 (survie des blocs, `garde`) ne voit pas ce genou : il prédit
# 2,4 Go/s à 197/min et une carte qui garde 85 % du cache, contre 68 % mesurés.
# Modèle du genou [C, sur ces six points] : demande(λ) = 5,1 Go/s × exp(pente × (λ − 177)), pente de 0,044 (MTP seul,
# avant la rupture) à 0,087 par client/min (option, rupture comprise) ; le genou est le débit où la demande atteint
# 70 % du lien. Une place du cache plus grande, ou des octets par séquence plus petits, décalent la courbe : la même
# pression revient à λ × (place relative)^élasticité, avec une élasticité de 0,5 à 1 [H].
LIEN_SIMPLE_O_S = 10e9
DEMANDE_177_O_S = 5.1e9
PENTES_LIEN = (0.044, 0.087)
OCCUPATION_MAX_LIEN = 0.70
PLACE_MESUREE_GIO = 37.32           # vllm.log du 10/11 ; vLLM propose jusqu'à 42,57 Gio (--kv-cache-memory)
OCTETS_SEQ_MESURES_GIO = (0.75, 0.80)   # cache occupé / séquences en cours, paliers non débordés [S]


def genou_lien(lien_o_s=LIEN_SIMPLE_O_S, place_gio=PLACE_MESUREE_GIO, octets_seq=1.0, pente=PENTES_LIEN[0],
               elasticite=1.0):
    """Débit (clients/min) où le lien de l'hôte atteint OCCUPATION_MAX_LIEN, configuration finale (MTP, option).
    `octets_seq` : octets par séquence relatifs (0,5 pour un cache en FP8)."""
    lam = 177 + math.log(OCCUPATION_MAX_LIEN * lien_o_s / DEMANDE_177_O_S) / pente
    pression = (place_gio / PLACE_MESUREE_GIO) / octets_seq
    return lam * pression ** elasticite


def limite_v16(lien_o_s=LIEN_SIMPLE_O_S, place_gio=PLACE_MESUREE_GIO, octets_seq=1.0, pente=PENTES_LIEN[0],
               elasticite=1.0, **chg_v15):
    """La limite (clients/h) : le plus petit du pas (`debit_v15`, sans le genou) et du genou du lien."""
    pas = debit_v15(**chg_v15).clients_h
    lien = 60 * genou_lien(lien_o_s, place_gio, octets_seq, pente, elasticite)
    return {"pas": pas, "lien": lien, "limite": min(pas, lien), "goulot": "lien" if lien < pas else "pas"}


# ------------------------------------------------------------------ Version 17 (11/11) : Gemma 4 26B-A4B, un MoE
# config.json de google/gemma-4-26B-A4B-it (Hugging Face, lu le 11/11) : 30 couches (25 glissantes à 8 têtes KV de 256,
# fenêtre 1 024 ; 5 pleines à 2 têtes KV de 512, K = V), 16 têtes de requête, largeur 2 816, MLP dense de 2 112 et
# 128 experts de 704 (8 actifs) à chaque couche, vocabulaire 262 144 lié, 25 805 936 206 paramètres (API, vision comprise).
# Le modèle de capacité ne connaît que les couches denses : on range tous les experts dans une largeur équivalente, pour
# que les octets lus au décodage soient justes (à un lot de 20 séquences × 4 tokens, chaque expert est touché :
# 128 × (1 − (120/128)^80) = 127,3), et l'on corrige le calcul par `facteur_calcul_moe` (seuls 8 experts calculent).
EXPERTS_26B = 30 * 128 * 3 * 2816 * 704          # 22,84 milliards
DENSE_26B = 30 * 3 * 2816 * 2112                 # 0,54 milliard
ARCHIS["gemma26"] = Archi(
    nom="Gemma 4 26B-A4B", source="google/gemma-4-26B-A4B-it, config.json (11/11/2026)",
    hidden=2816, inter=round((EXPERTS_26B + DENSE_26B) / (30 * 3 * 2816)), vocab=262144, tetes_q=16,
    groupes=(Groupe("glissante", 25, 8, 256, fenetre=1024), Groupe("pleine", 5, 2, 512, k_egal_v=True)),
    embeddings_lies=True, total_hf=25_805_936_206, reserve=3.47e9)


def facteur_calcul_moe(contexte=6_300, n=200):
    """Temps de préremplissage du 26B quand seuls 8 experts sur 128 calculent, rapporté à celui que le modèle compte
    (tous les experts) : linéaires actifs en FP8, attention en BF16, à contexte réel."""
    a = ARCHIS["gemma26"]
    c = CARTES_E3["H100"]
    tout = secondes_prefill(a, "H100", contexte - n, contexte, 1.0)
    lin_tout = 2 * params_lineaires(a) * n / c["fp8"]
    lin_actif = 2 * (params_lineaires(a) - EXPERTS_26B * (1 - 8 / 128)) * n / c["fp8"]
    return (tout - lin_tout + lin_actif) / tout


def limite_physique_26b(kv_octets=1, mtp_tau=None):
    """La limite physique (§ 9 du protocole) du 26B-A4B sur notre forme de conversations (celle du 31B, [H]) : carte
    parfaite, tous les experts lus une fois par pas, 8 sur 128 calculés."""
    f = facteur_calcul_moe()
    r = replace(PARFAIT, kv_octets=kv_octets, hote=True, prechargement=True, k_pre=f, k_calc=f)
    if mtp_tau:
        r = replace(r, tau=mtp_tau, gamma=3)
    return debit_sous_seuil(FORME_V12.gabarit_fige(), ARCHIS["gemma26"], "H100", r, SEUIL_TOUR_S)


# ------------------------------------------------------------------ Version 18 (11/11) : la séance « folie », le CPU du moteur
# mesures/folie-h100-11-11.md. Le 26B-A4B (MTP, cache BF16, 64 séquences, hôte de 150 Gio, connecteur simple) :
# 190/min validé, 266/min validé, 372/min rejeté (premier token p99 5,26 s). À 372/min, la carte ne calcule que 58,5 % du
# temps (79,5 % à 190/min), le cache de la carte est rempli à 19 %, le lien de l'hôte sert 0,85 Go/s, et 64 requêtes
# attendent derrière 54 en cours ; le cœur du moteur est à 105 % de CPU (144 % au plus), le serveur d'API à 66 %. Le 31B,
# lui, faisait calculer la carte 94 à 96 % du temps (repérage du 10/11). Le 26B est borné par le CPU du cœur du moteur.
# Calage du simulateur de Fable sur les trois paliers (outils/sim_ordonnanceur_fable.py, pas = a + b·séquences + c·tokens
# préremplis) : a = 9 ms, b = 0,9 ms par séquence et par pas, c = 30 µs par token prérempli. Il rend les tours p95
# (2,43 ; 3,38 ; 19,2 s contre 2,63 ; 3,55 ; 18,05 mesurés). La pente de 0,9 ms par séquence vaut 9 fois la lecture du cache
# du 26B à l'idéal (0,10 ms) : c'est le coût par séquence du moteur (ordonnanceur, MTP, échantillonnage, connecteur).
PAS_26B_SEANCE = (0.009, 0.0009, 0.00003)      # (a, b, c) du simulateur, recalés le 11/11
CPU_MOTEUR_PAR_SEQ_S = 0.0009                  # [C] : borne basse du pas imposée par le cœur du moteur, par séquence


def pas_minimal_moteur(lot, a=PAS_26B_SEANCE[0], b=CPU_MOTEUR_PAR_SEQ_S):
    """Le pas en dessous duquel le cœur du moteur (un processus Python) ne descend pas, à `lot` séquences [C, 26B].
    Pour le 31B à 19 séquences : 26 ms, sous les 47 ms de la carte, donc caché."""
    return a + b * lot


# ------------------------------------------------------------------ Version 19 (11/11) : folie 2, le genou du 31B revu
# Séance folie2-h100-20261111-2059, marche m1 (31B, MTP, bloc gardé, cache BF16 de 42,57 Gio, f1, hôte de 400 Gio,
# connecteur simple) : 177/min 5,38 s ; 197/min 9,13 s (validé, 11 820 clients/h au moins) ; 220/min effondré.
# À 220/min : le lien sert en moyenne 13,3 Go/s (25 % des 54 mesurés), 7,6 requêtes attendent l'hôte sur 105 en
# attente, et le cache de la carte est plein à 84 % (99,8 % au plus). **Le genou v16 (« le lien à 70 % ») est réfuté
# comme mécanisme** : c'est la place de la carte, puis le pas, qui cèdent. Le simulateur recalé sur ces trois paliers
# (b = 1,1 ms par séquence et par pas ; 197/min rendu à 9,13 s exactement) donne au lien effectif de 25, 40 et 50 Go/s
# ×1,02, ×1,03, ×1,03 seulement, et au FP8 tel quel ×0,93.
# nsys à 177/min (15 s, 13,8 s de temps de carte) : multiplications FP8 57,1 %, attention 34,0 % (couches pleines 18,1 %,
# glissantes 15,3 %), multiplications BF16 (têtes) 5,3 %, noyaux fusionnés 2,5 %.
PAS_31B_FOLIE2 = (0.012, 0.0011, 0.00009)     # (a, b, c) du simulateur, recalés le 11/11 sur folie 2
NSYS_31B_177 = {"gemm_fp8": 0.571, "attention": 0.340, "attention_pleines": 0.181, "attention_glissantes": 0.153,
                "gemm_bf16": 0.053, "fusionnes": 0.025}

if __name__ == "__main__":
    if "--e0" in sys.argv:
        main_e0()
    else:
        main()
