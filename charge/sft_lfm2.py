"""Les règles de la location 1 du plan du 22/11 (contrôle technique de LFM2, SFT, qualité, vitesse de LFM2 entraîné), écrites
avant la location (page : pod/page-depense-sft-lfm2.md ; enchaînement : pod/atelier/sft-lfm2.sh ; entraînement :
pod/sft_lfm2.py). Rien ici ne touche à la carte : lecture des fichiers de l'atelier seulement.

- CORPUS_SHA256 : le corpus certifié par sa porte (113/113, mesures/corpus-lfm2-21-11.md, mise à jour du 22/11) ; la
  machine refuse tout autre fichier ;
- porte_qualite : la porte de POURSUITE vers la phase 5 (≥ 310/360 au calme, passages complets) ; ce n'est pas une preuve
  de qualité égale au 26B (banc/relecture-plan-sol-22-11.md § 6), seulement le droit de mesurer la vitesse ;
- bilan : une ligne par configuration d'une grille (verdict, débit, latences, acceptation de suffix sur la FENÊTRE seule).

  python -m charge.sft_lfm2 porte <dossier du calme> [--seuil 310] [--attendus 360]   # code 0 passe, 1 échoue, 2 invalide
  python -m charge.sft_lfm2 qualite <atelier> <nom>       # le dossier du calme de cette configuration (cle.json)
  python -m charge.sft_lfm2 bilan <atelier> <grille>      # une ligne par configuration
  python -m charge.sft_lfm2 sha <fichier> [--corpus v1|v2|v3]   # code 0 si c'est le corpus certifié de cette version (v1 par défaut)
  python -m charge.sft_lfm2 decompresser <corpus.jsonl.xz> <corpus.jsonl> [--corpus v1|v2|v3]   # lzma de la bibliothèque
                                                          # standard (l'image n'a ni zstd ni xz, incident du 22/11) ; code 0
                                                          # si c'est le corpus certifié
  python -m charge.sft_lfm2 compresser <corpus.jsonl> <corpus.jsonl.xz>     # côté Mac ; relu avant le renommage
  python -m charge.sft_lfm2 sha_xz <corpus.jsonl.xz>      # le sha256 du contenu décompressé
  python -m charge.sft_lfm2 corpus <v1|v2|v3> [champ]        # (location 2) l'empreinte épinglée (ou sequences, conversations,
                                                          # dossier) de cette version ; code 2 si la version est inconnue
  python -m charge.sft_lfm2 porte_corpus <v1|v2|v3> <dossier>   # (côté Mac) la porte du corpus PASSÉE pour CETTE empreinte
  python -m charge.sft_lfm2 epoques <n> "<époques de qualité>"   # (location 2) contrôle et forme normale de la liste
  python -m charge.sft_lfm2 adaptateur_epoque <entrainement> <e> <n> <0|1>   # (location 2) l'adaptateur à fusionner, puis la note
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import os
import sys

CORPUS_SHA256 = "f4ba6191a136000bfe0352766960bcb64eb56a2aec06765f8cc392ec086ac109"
CORPUS_SEQUENCES = 4951
CORPUS_CONVERSATIONS = 2513
# (location 2 du 22/11, pod/page-depense-sft-lfm2-v2.md) le corpus v2 (outils/corpus_lfm2_v2.py, mesures/corpus-lfm2-v2-22-11.md :
# porte 137/137, 2 548 conversations, 5 021 séquences), épinglé à côté du v1, qui reste le défaut partout
CORPUS_V2_SHA256 = "723d017a89f1aae0d9732cd8fa353e7becfe4687244554d9beadc8fe20e4d092"
CORPUS_V2_SEQUENCES = 5021
CORPUS_V2_CONVERSATIONS = 2548
# (location 3 du 22/11, pod/page-depense-sft-lfm2-v3.md) le corpus v3 = le v2 moins ses 97 conversations fautives
# (outils/corpus_lfm2_v3.py, mesures/corpus-lfm2-v3-22-11.md : porte du v3 24/24, 2 451 conversations, 4 827 séquences)
CORPUS_V3_SHA256 = "6da9163b5beb1b2d24b612bafb9cb20fa7e22affb6453c393caa7587f4499d68"
CORPUS_V3_SEQUENCES = 4827
CORPUS_V3_CONVERSATIONS = 2451
CORPUS = {
    "v1": {"sha256": CORPUS_SHA256, "sequences": CORPUS_SEQUENCES, "conversations": CORPUS_CONVERSATIONS, "controles": 113,
           "dossier": "~/.cache/agent-sous-charge/corpus-lfm2/21-11"},
    "v2": {"sha256": CORPUS_V2_SHA256, "sequences": CORPUS_V2_SEQUENCES, "conversations": CORPUS_V2_CONVERSATIONS,
           "controles": 137, "dossier": "~/.cache/agent-sous-charge/corpus-lfm2/v2-22-11"},
    "v3": {"sha256": CORPUS_V3_SHA256, "sequences": CORPUS_V3_SEQUENCES, "conversations": CORPUS_V3_CONVERSATIONS,
           "controles": 24, "dossier": "~/.cache/agent-sous-charge/corpus-lfm2/v3-22-11"},
}
CORPUS["v4d"] = {"sha256": None, "sequences": None, "conversations": None, "controles": 17,
                 "dossier": "~/.cache/agent-sous-charge/corpus-lfm2/v4d-dagger-24-11"}

EPOQUES_MAX = 5          # (location 3) 5 époques ; la location 2 en bornait 4
SEUIL_QUALITE = 310          # sur 360 (plan du 22/11, étape 4 ; banc/entrainement-lfm2-21-11.md § 4 point 2)
ATTENDUS_QUALITE = 360


def sha_fichier(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def corpus_sha(version: str = "v1") -> str:
    """L'empreinte épinglée d'une version du corpus ; ValueError si la version est inconnue (jamais un défaut silencieux)."""
    if version not in CORPUS:
        raise ValueError(f"corpus {version!r} inconnu ({', '.join(sorted(CORPUS))})")
    if CORPUS[version]["sha256"] is None:
        raise ValueError("corpus v4d non épinglé : construire puis épingler, banc/dagger-lfm2-24-11.md § 3.4")
    return CORPUS[version]["sha256"]


def porte_corpus(version: str, dossier: str) -> tuple[bool, str]:
    """(côté Mac, avant tout envoi) la porte du corpus de cette version PASSÉE et liée à SON empreinte : porte.json « ok »,
    tous ses contrôles passés et en nombre attendu (113 pour le v1, 137 pour le v2, 24 pour le v3), construction.json à l'empreinte
    épinglée, corpus.jsonl lui-même à cette empreinte. Rend (ok, raison)."""
    try:
        attendu = corpus_sha(version)
    except ValueError as e:
        return False, str(e)
    try:
        p = json.load(open(os.path.join(dossier, "porte.json")))
    except (OSError, ValueError) as e:
        return False, f"porte.json illisible ({e})"
    ctl = p.get("controles") or []
    if p.get("ok") is not True or not ctl or not all(c.get("ok") is True for c in ctl):
        return False, "porte du corpus non passée"
    if len(ctl) != CORPUS[version]["controles"]:
        return False, f"{len(ctl)} contrôles à la porte, {CORPUS[version]['controles']} attendus pour le {version}"
    try:
        c = json.load(open(os.path.join(dossier, "construction.json")))
    except (OSError, ValueError) as e:
        return False, f"construction.json illisible ({e})"
    if c.get("corpus_sha256") != attendu:
        return False, f"construction.json : corpus {str(c.get('corpus_sha256'))[:12]}… au lieu de {attendu[:12]}… ({version})"
    f = os.path.join(dossier, "corpus.jsonl")
    h = sha_fichier(f) if os.path.exists(f) else "absent"
    if h != attendu:
        return False, f"corpus.jsonl : sha256 {h[:12]}… au lieu de {attendu[:12]}… ({version})"
    return True, f"porte du {version} passée ({len(ctl)}/{len(ctl)}), corpus {attendu[:12]}…"


def epoques_qualite(epoques: int, liste: str | None) -> list[int]:
    """(location 2) les époques après lesquelles la qualité au calme se mesure : par défaut la dernière seule (le
    comportement de la location 1) ; chacune entre 1 et `epoques`, sans doublon, la dernière TOUJOURS comprise (la porte de
    poursuite se lit sur elle). ValueError sinon."""
    if not 1 <= int(epoques) <= EPOQUES_MAX:
        raise ValueError(f"époques : {epoques} (1 à {EPOQUES_MAX})")
    if liste is None or not str(liste).strip():
        return [int(epoques)]
    try:
        e = [int(x) for x in str(liste).replace(",", " ").split()]
    except ValueError:
        raise ValueError(f"époques de qualité illisibles : {liste!r}") from None
    if len(set(e)) != len(e) or any(not 1 <= x <= int(epoques) for x in e):
        raise ValueError(f"époques de qualité {e} : chacune une fois, entre 1 et {epoques}")
    if int(epoques) not in e:
        raise ValueError(f"époques de qualité {e} : la dernière ({epoques}) doit en être (la porte de poursuite se lit sur elle)")
    return sorted(e)


def _pas_adaptateur(d: str):
    try:
        return json.load(open(os.path.join(d, "adaptateur.json"))).get("pas")
    except (OSError, ValueError):
        return None


def adaptateur_pour_epoque(entr: str, e: int, epoques: int, par_epoque: bool) -> tuple[str | None, str]:
    """(location 2) l'adaptateur à fusionner pour la qualité de l'époque e, ou None (sa qualité sautée), et la note à dire :
    - sans sauvegarde par époque (la location 1) : l'adaptateur final ;
    - l'adaptateur de la fin de l'époque e (entr/epoque-<e>/) s'il existe, SAUF s'il est le même que l'adaptateur final
      parce que le plan a été réduit pile à la fin de l'époque e (même nombre de pas) : la dernière époque le prend, il
      n'est pas mesuré deux fois ;
    - la dernière époque sans son dossier (plan réduit par la règle de durée) : l'adaptateur final la remplace, dit ;
    - une époque intermédiaire non atteinte : None."""
    if not par_epoque:
        return entr, ""
    de = os.path.join(entr, f"epoque-{int(e)}")
    final_pas = _pas_adaptateur(entr)
    if int(e) == int(epoques):
        if os.path.isfile(os.path.join(de, "adaptateur.safetensors")):
            return de, ""
        try:
            faites = json.load(open(os.path.join(entr, "adaptateur.json"))).get("epoques_faites")
        except (OSError, ValueError):
            faites = None
        return entr, f"époque {e} incomplète (plan réduit : {faites} époques faites, {final_pas} pas) : l'adaptateur final la remplace"
    if not os.path.isfile(os.path.join(de, "adaptateur.safetensors")):
        return None, f"époque {e} non atteinte (entraînement réduit ou arrêté) : sa qualité sautée"
    dern = os.path.join(entr, f"epoque-{int(epoques)}", "adaptateur.safetensors")
    if not os.path.isfile(dern) and final_pas is not None and final_pas == _pas_adaptateur(de):
        return None, (f"époque {e} : son adaptateur est l'adaptateur final (plan réduit pile à sa fin, {final_pas} pas) : "
                      f"mesuré une seule fois, sous l'époque {epoques}")
    return de, ""


def porte_qualite(dossier: str, seuil: int = SEUIL_QUALITE, attendus: int = ATTENDUS_QUALITE) -> dict:
    """La porte de poursuite, écrite avant : « invalide » si le calme n'a pas exactement `attendus` passages ou si moins
    de 95 % finissent (robots ou serveur en panne : rien n'est dit du modèle) ; « passe » si au moins `seuil` passages
    réussis (correcteur du banc : réussie ET finie) ; « echoue » sinon."""
    from charge import x30   # (importé ici : pod/sft_lfm2.py lit ce module depuis le venv de vLLM, sans les dépendances du banc)
    p = x30._calme_brut(dossier) if os.path.exists(os.path.join(dossier, "journal.jsonl")) else {}
    n = len(p)
    reussies = sum(x["reussie"] for x in p.values())
    finies = sum(x["finie"] for x in p.values())
    raisons = []
    if n != attendus:
        raisons.append(f"{n} passages au journal, {attendus} attendus")
    if n and finies / n < x30.FINIES_MIN:
        raisons.append(f"{finies}/{n} passages finis (< {x30.FINIES_MIN:.0%} : robots ou serveur en panne)")
    if not n:
        raisons.append("aucun passage (journal absent ou vide)")
    verdict = "invalide" if raisons else ("passe" if reussies >= seuil else "echoue")
    par_scenario: dict[str, list[int]] = {}
    for k, x in p.items():
        s = k.rsplit("|", 1)[-1]
        par_scenario.setdefault(s, [0, 0])
        par_scenario[s][0] += int(x["reussie"])
        par_scenario[s][1] += 1
    return {"verdict": verdict, "reussies": reussies, "passages": n, "finies": finies, "seuil": seuil, "attendus": attendus,
            "par_scenario": {s: f"{a}/{b}" for s, (a, b) in sorted(par_scenario.items())}, "raisons": raisons,
            "regle": f"passe si ≥ {seuil}/{attendus} réussis, {attendus} passages, ≥ {x30.FINIES_MIN:.0%} finis ; porte de "
                     "poursuite seulement, pas une preuve de qualité égale"}


def dossier_qualite(at: str, nom: str) -> str | None:
    """Le dossier du calme de la configuration `nom` (qualite_calme.sh range chaque calme sous la clé de son service et
    écrit cle.json) ; le plus récent s'il y en a plusieurs."""
    trouves = []
    for c in glob.glob(os.path.join(at, "qualite", "*", "cle.json")):
        try:
            if json.load(open(c)).get("nom") == nom:
                trouves.append(os.path.dirname(c))
        except (OSError, ValueError):
            continue
    return max(trouves, key=os.path.getmtime) if trouves else None


def _compteurs_fenetre(chemin: str) -> tuple[dict, tuple[int, int] | None]:
    """Les compteurs utiles d'un relevé /metrics du routeur (sommés sur les étiquettes) et « instances lues n/m »."""
    noms = ("vllm:spec_decode_num_drafts_total", "vllm:spec_decode_num_draft_tokens_total",
            "vllm:spec_decode_num_accepted_tokens_total", "vllm:generation_tokens_total", "vllm:request_success_total")
    v, lues = {}, None
    for l in open(chemin, errors="replace"):
        if l.startswith("# routeur instances lues "):
            try:
                a, b = l.rsplit(" ", 1)[1].strip().split("/")
                lues = (int(a), int(b))
            except ValueError:
                pass
            continue
        if not l.startswith("vllm:") or " " not in l:
            continue
        nom, val = l.rsplit(" ", 1)
        base = nom.split("{")[0]
        if base in noms:
            try:
                v[base] = v.get(base, 0.0) + float(val)
            except ValueError:
                pass
    return v, lues


def spec_fenetre(dossier: str, k: int = 4) -> dict | None:
    """La spéculation sur la FENÊTRE seulement (chauffe exclue) : les relevés /metrics du routeur (somme des instances) au
    début et à la fin de la fenêtre (charge.moteur, metrics-fenetre-0-*.prom). Invalide (sans ratio) si une instance
    manque à l'un des deux relevés (« instances lues n/m », écrit par charge.routeur) ou si un compteur recule (instance
    redémarrée). Deux moyennes, nommées pour ce qu'elles sont (relectures de Sol) :
    - « par pas avec brouillon » = 1 + acceptés / brouillons (vLLM ne compte un brouillon qu'aux pas qui en ont un) ;
    - « par pas, tous » = jetons émis / pas de décodage, ENCADRÉ : un pas produit 1 + acceptés jetons, mais vLLM compte
      les acceptés AVANT la coupe aux jetons d'arrêt et les générés APRÈS (v1/core/sched/scheduler.py l. 2121 et 2508) ;
      la coupe retire au plus k jetons par requête finie (k = SUFFIX_K). D'où pas ∈ [générés − acceptés ; générés −
      acceptés + R × k] (R : requêtes finies dans la fenêtre), et les deux bornes de « jetons par pas, tous » et de la part
      des pas avec brouillon, rendues telles quelles (aucun point unique n'est publié)."""
    a, b = (os.path.join(dossier, f"metrics-fenetre-0-{x}.prom") for x in ("debut", "fin"))
    if not (os.path.exists(a) and os.path.exists(b)):
        return None
    (va, la), (vb, lb) = _compteurs_fenetre(a), _compteurs_fenetre(b)
    if not la or not lb or la[0] != la[1] or lb[0] != lb[1] or la[1] != lb[1]:
        return {"invalide": f"instances lues au début {la}, à la fin {lb} (toutes exigées aux deux relevés)"}
    d = {k: vb.get(k, 0.0) - va.get(k, 0.0) for k in set(va) | set(vb)}
    if any(x < 0 for x in d.values()):
        return {"invalide": "un compteur recule entre le début et la fin de la fenêtre (instance redémarrée ?)"}
    br = d.get("vllm:spec_decode_num_drafts_total", 0.0)
    pr = d.get("vllm:spec_decode_num_draft_tokens_total", 0.0)
    ac = d.get("vllm:spec_decode_num_accepted_tokens_total", 0.0)
    ge = d.get("vllm:generation_tokens_total", 0.0)
    rf = d.get("vllm:request_success_total", 0.0)
    if not br:
        return None
    bas, haut = ge - ac, ge - ac + rf * k   # les pas de décodage, encadrés (voir plus haut)
    if bas <= 0:
        return {"invalide": f"générés {ge} ≤ acceptés {ac} : compteurs incohérents"}
    return {"acceptation": round(ac / pr, 4) if pr else None,
            "jetons_par_pas_avec_brouillon": round(1 + ac / br, 3),
            # bornes strictes : la basse arrondie vers le bas, la haute vers le haut (troisième relecture de Sol)
            "jetons_par_pas_tous": [math.floor(ge / haut * 1000) / 1000, math.ceil(ge / bas * 1000) / 1000],
            "part_pas_avec_brouillon": [math.floor(br / haut * 1000) / 1000, min(1.0, math.ceil(br / bas * 1000) / 1000)],
            "brouillons": br, "proposes": pr, "acceptes": ac, "generes": ge, "requetes_finies": rf, "k": k, "instances": lb[1]}


def bilan(at: str, grille: str) -> list[dict]:
    """Une ligne par configuration de la grille (dans son ordre) : son état au balayage, et chaque essai (débit, verdict,
    latences, jetons émis par pas, acceptation de suffix sur la fenêtre, contrôle du texte par instance du service)."""
    chemin = grille if os.path.exists(grille) else os.path.join(at, "grilles", grille)
    import yaml
    g = yaml.safe_load(open(chemin))
    res = [json.loads(l) for l in open(os.path.join(at, "resultats.jsonl"))] if os.path.exists(os.path.join(at, "resultats.jsonl")) else []
    out = []
    for c in g["configs"]:
        nom = c["NOM"]
        etat_f = os.path.join(at, "balayage", nom, "etat")
        etat = open(etat_f).read().strip() if os.path.exists(etat_f) else "non jouée"
        essais = []
        for l in res:
            if l.get("type") != "essai" or l.get("config") != nom:
                continue
            d = l.get("dossier") or ""
            essais.append({"debit": l.get("debit"), "etat": l.get("etat"), "raisons": (l.get("raisons") or [])[:3],
                           "tour_p95_s": l.get("tour_p95_s"), "premier_token_p99_s": l.get("premier_token_p99_s"),
                           "tokens_emis_par_pas": l.get("tokens_emis_par_pas"), "tokens_par_ms": l.get("tokens_par_ms"),
                           "spec_fenetre": spec_fenetre(d, int(c.get("SUFFIX_K") or 4)) if d else None})
        ctl = []
        for f in sorted(glob.glob(os.path.join(at, "services", f"{nom}-*", "controle-texte-instances.json"))):
            try:
                j = json.load(open(f))
                ctl.append(f"{j.get('justes')}/{j.get('total')}")
            except (OSError, ValueError):
                ctl.append("illisible")
        out.append({"config": nom, "suffix_k": c.get("SUFFIX_K", 0), "modele": c.get("MODELE"), "etat": etat,
                    "essais": essais, "controle_texte_instances": ctl})
    return out


def lignes_bilan(b: list[dict]) -> list[str]:
    L = []
    for c in b:
        if not c["essais"]:
            L.append(f"{c['config']} : {c['etat']} ; aucun essai (refusée au service, sautée ou non jouée : voir seance.log)")
            continue
        for e in c["essais"]:
            s = e["spec_fenetre"]
            if s and s.get("invalide"):
                sp = f" ; suffix (fenêtre) : MESURE INVALIDE ({s['invalide']})"
            elif s:
                t, p = s["jetons_par_pas_tous"], s["part_pas_avec_brouillon"]
                sp = (f" ; suffix (fenêtre chaude) acceptation {s['acceptation']}, {t[0]} à {t[1]} jetons par pas (tous les pas, encadré), "
                      f"{s['jetons_par_pas_avec_brouillon']} par pas avec brouillon, {p[0]} à {p[1]} des pas avec brouillon")
            else:
                sp = " ; suffix : aucun relevé" if c["suffix_k"] else ""
            L.append(f"{c['config']} à {e['debit']}/min : {e['etat']}" + (f" ({'; '.join(map(str, e['raisons']))})" if e["raisons"] else "")
                     + f" ; tour p95 {e['tour_p95_s']} s, 1er jeton p99 {e['premier_token_p99_s']} s ; jetons émis par pas "
                     f"{e['tokens_emis_par_pas']}" + sp
                     + f" ; contrôle du texte par instance {', '.join(c['controle_texte_instances']) or 'absent'}")
    return L


def decompresser(archive: str, sortie: str, attendu: str = CORPUS_SHA256) -> str:
    """Décompresse une archive xz par le module lzma de Python (rien à installer sur la machine : l'image n'a ni zstd ni
    xz, location 1 du 22/11), dans un fichier temporaire renommé seulement si son sha256 est l'attendu ; sinon rien
    n'est laissé et ValueError. Rend le sha256."""
    import lzma   # ici seulement (relecture 6 de Sol) : un Python sans lzma garde sha, porte, bilan
    if not archive.endswith(".xz"):
        raise ValueError(f"archive non xz : {archive}")
    tmp = sortie + ".tmp"
    h = hashlib.sha256()
    try:
        with lzma.open(archive, "rb") as e, open(tmp, "wb") as s:
            for b in iter(lambda: e.read(1 << 20), b""):
                h.update(b)
                s.write(b)
        if h.hexdigest() != attendu:
            raise ValueError(f"sha256 {h.hexdigest()} au lieu de {attendu}")
        os.replace(tmp, sortie)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return h.hexdigest()


def sha_xz(archive: str) -> str:
    """Le sha256 du contenu décompressé d'une archive xz (lecture seule)."""
    import lzma
    h = hashlib.sha256()
    with lzma.open(archive, "rb") as e:
        for b in iter(lambda: e.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def compresser(source: str, archive: str, preset: int = 6) -> str:
    """(côté Mac) Compresse en xz par le module lzma (le format que la machine relit sans rien installer), dans un fichier
    temporaire renommé seulement si sa décompression redonne la source ; rend le sha256 de la source."""
    import lzma
    attendu = sha_fichier(source)
    tmp = archive + ".tmp"
    try:
        with open(source, "rb") as e, lzma.open(tmp, "wb", preset=preset) as s:
            for b in iter(lambda: e.read(1 << 20), b""):
                s.write(b)
        if sha_xz(tmp) != attendu:
            raise ValueError("l'archive ne redonne pas la source")
        os.replace(tmp, archive)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return attendu


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("porte"); a.add_argument("dossier"); a.add_argument("--seuil", type=int, default=SEUIL_QUALITE)
    a.add_argument("--attendus", type=int, default=ATTENDUS_QUALITE)
    a = s.add_parser("qualite"); a.add_argument("atelier"); a.add_argument("nom")
    a = s.add_parser("bilan"); a.add_argument("atelier"); a.add_argument("grille")
    a = s.add_parser("sha"); a.add_argument("fichier"); a.add_argument("--corpus", default="v1")
    a = s.add_parser("decompresser"); a.add_argument("archive"); a.add_argument("sortie"); a.add_argument("--corpus", default="v1")
    a = s.add_parser("corpus"); a.add_argument("version"); a.add_argument("champ", nargs="?", default="sha256")
    a = s.add_parser("porte_corpus"); a.add_argument("version"); a.add_argument("dossier")
    a = s.add_parser("epoques"); a.add_argument("epoques", type=int); a.add_argument("liste", nargs="?", default="")
    a = s.add_parser("adaptateur_epoque"); a.add_argument("entrainement"); a.add_argument("e", type=int); a.add_argument("epoques", type=int)
    a.add_argument("par_epoque", type=int, choices=(0, 1))
    a = s.add_parser("compresser"); a.add_argument("source"); a.add_argument("archive")
    a = s.add_parser("sha_xz"); a.add_argument("archive")
    x = p.parse_args(argv)
    if x.cmd in ("compresser", "sha_xz"):
        try:
            print(compresser(x.source, x.archive) if x.cmd == "compresser" else sha_xz(x.archive))
        except Exception as e:   # OSError, ValueError, EOFError, lzma.LZMAError, ImportError (lzma importé seulement ici)
            print(f"{x.cmd} en échec : {e}", file=sys.stderr)
            return 1
        return 0
    if x.cmd == "porte":
        r = porte_qualite(x.dossier, x.seuil, x.attendus)
        print(json.dumps(r, ensure_ascii=False))
        return {"passe": 0, "echoue": 1}.get(r["verdict"], 2)
    if x.cmd == "qualite":
        d = dossier_qualite(x.atelier, x.nom)
        if not d:
            return 1
        print(d)
        return 0
    if x.cmd == "bilan":
        for l in lignes_bilan(bilan(x.atelier, x.grille)):
            print(l)
        return 0
    if x.cmd == "corpus":
        if x.version not in CORPUS or x.champ not in CORPUS[x.version]:
            print(f"corpus {x.version} / {x.champ} inconnu", file=sys.stderr)
            return 2
        try:
            corpus_sha(x.version)
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        v = CORPUS[x.version][x.champ]
        print(os.path.expanduser(v) if x.champ == "dossier" else v)
        return 0
    if x.cmd == "porte_corpus":
        ok, r = porte_corpus(x.version, os.path.expanduser(x.dossier))
        print(r)
        return 0 if ok else 1
    if x.cmd == "epoques":
        try:
            print(" ".join(map(str, epoques_qualite(x.epoques, x.liste))))
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        return 0
    if x.cmd == "adaptateur_epoque":
        # deux lignes : le dossier de l'adaptateur (vide si la qualité de cette époque saute), puis la note (vide sinon)
        ch, note = adaptateur_pour_epoque(x.entrainement, x.e, x.epoques, x.par_epoque == 1)
        print(ch or "")
        print(note)
        return 0
    if x.cmd in ("sha", "decompresser") and x.corpus not in CORPUS:
        print(f"corpus {x.corpus!r} inconnu ({', '.join(sorted(CORPUS))})", file=sys.stderr)
        return 2
    if x.cmd == "sha":
        try:
            attendu = corpus_sha(x.corpus)
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        h = sha_fichier(x.fichier) if os.path.exists(x.fichier) else "absent"
        print(h)
        return 0 if h == attendu else 1
    if x.cmd == "decompresser":
        try:
            print(decompresser(x.archive, x.sortie, attendu=corpus_sha(x.corpus)))
        except Exception as e:   # OSError, ValueError, EOFError, lzma.LZMAError, ImportError (lzma importé seulement ici)
            print(f"décompression refusée : {e}", file=sys.stderr)
            return 1
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
