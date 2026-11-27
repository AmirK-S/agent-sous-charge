"""Historise toutes les séances GPU, en deux copies (demande d'Amir du 16/11 : « que tout soit sauvegardé »).

1. Archive légère dans le dépôt : `archives/seances/<séance>/`, avec les résumés, les analyses,
   les rapports JSON, les journaux de séance et les configurations, chacun de moins de 5 Mo.
   Chaque fichier est nettoyé avant copie : les clés et jetons (motifs connus), les adresses IP
   et les adresses e-mail sont masqués. L'index est `archives/seances/INDEX.md`.
2. Archive complète hors du Bureau, qui est synchronisé par iCloud (règle de CLAUDE.md) :
   `~/agent-sous-charge-archives/`, un `.tar.zst` par séance, plus les journaux des chaînes, les
   transcriptions des sessions Claude et Codex de ce projet, et `MANIFESTE.sha256`.
   Une séance déjà archivée n'est refaite que si sa source a changé (taille et date).

Usage : python3 outils/archiver_seances.py [--leger-seulement] [--verifier]
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ICI = pathlib.Path(__file__).resolve().parent.parent
SEANCES = pathlib.Path.home() / ".cache/agent-sous-charge/seances"
CHAINES = pathlib.Path.home() / ".cache/agent-sous-charge/chaines"
DEST_LEGER = ICI / "archives/seances"
DEST_COMPLET = pathlib.Path.home() / "agent-sous-charge-archives"
CLAUDE_PROJET = pathlib.Path.home() / ".claude/projects/-Users-moi-Desktop-Code-Projets-agent-sous-charge"
CODEX_SESSIONS = pathlib.Path.home() / ".codex/sessions"

LEGER = re.compile(
    r"(analyse\.txt|grille\.txt|rapport[^/]*\.json|limite\.json|difference\.json|-config\.json"
    r"|seance\.log|resume\.txt|recalage\.(json|txt)|manifeste\.json|reglages\.env|cache\.json"
    r"|temps\.json|prefixe\.json|octets\.json|cpu\.json|/[tl][12]\.json|machine\.json|sautees\.txt"
    r"|minuterie[^/]*|hote\.json|lien-hote\.json|qualite\.log|rapport-calme\.json"
    r"|copie-verifiee\.json|\.args|\.commit|-copies\.jsonl|debut-minuterie\.txt|patch-[^/]*\.log)$"
)
TAILLE_MAX = 5_000_000

SECRETS = [
    (re.compile(r"hf_[A-Za-z0-9]{20,}"), "hf_[CACHÉ]"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{20,}"), "sk-[CACHÉ]"),
    (re.compile(r"rpa_[A-Za-z0-9]{20,}"), "rpa_[CACHÉ]"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "gh_[CACHÉ]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{16,}"), r"\1[CACHÉ]"),
    (re.compile(r"(?i)((?:api[_-]?key|token|secret|password|mot_de_passe)[\"']?\s*[:=]\s*[\"']?)[^\s\"',}]{8,}"), r"\1[CACHÉ]"),
    (re.compile(r"\b[A-Fa-f0-9]{64}\b(?=.*(?i:key|cl[ée]))"), "[CACHÉ]"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[IP]"),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "[E-MAIL]"),
]


def nettoyer(texte):
    n = 0
    for motif, remplacement in SECRETS:
        texte, k = motif.subn(remplacement, texte)
        n += k
    return texte, n


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def empreinte_source(chemin):
    """Taille totale et date la plus récente, pour savoir si une séance a changé."""
    taille, date = 0, 0.0
    if chemin.is_file():
        s = chemin.stat()
        return [s.st_size, s.st_mtime]
    for r, _, fs in os.walk(chemin):
        for x in fs:
            try:
                s = os.stat(os.path.join(r, x))
            except FileNotFoundError:
                continue
            taille += s.st_size
            date = max(date, s.st_mtime)
    return [taille, date]


def noms_seances():
    """Une séance = un dossier de SEANCES, avec ses fichiers voisins « <nom>-*.json » / « <nom>.log »."""
    return sorted(p.name for p in SEANCES.iterdir() if p.is_dir())


def voisins(nom):
    return sorted(p for p in SEANCES.iterdir() if p.is_file() and (p.name.startswith(nom + "-") or p.name.startswith(nom + ".")))


def archiver_leger():
    DEST_LEGER.mkdir(parents=True, exist_ok=True)
    index, masques_total, fichiers_total = [], 0, 0
    for nom in noms_seances():
        dossier = SEANCES / nom
        sources = [p for p in dossier.rglob("*") if p.is_file()] + voisins(nom)
        copies = 0
        for p in sources:
            rel = p.relative_to(SEANCES)
            if not LEGER.search("/" + str(rel)) or p.stat().st_size > TAILLE_MAX:
                continue
            try:
                texte = p.read_text(errors="replace")
            except OSError:
                continue
            texte, n = nettoyer(texte)
            masques_total += n
            cible = DEST_LEGER / (rel if rel.parts[0] == nom else pathlib.Path(nom) / rel.name)
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(texte)
            copies += 1
        fichiers_total += copies
        resume = ""
        for candidat in ("resume.txt", "recalage.txt"):
            f = dossier / candidat
            if f.exists():
                resume = nettoyer(f.read_text(errors="replace"))[0].strip().splitlines()[0][:220]
                break
        index.append((nom, copies, resume))
    lignes = [
        "# Index des séances archivées (archive légère)",
        "",
        "> Produit par `outils/archiver_seances.py`. Les données brutes complètes (journaux de requêtes,",
        "> traces nsys, rejeux) sont dans `~/agent-sous-charge-archives/seances/<séance>.tar.zst`,",
        "> hors du Bureau synchronisé par iCloud ; empreintes dans `~/agent-sous-charge-archives/MANIFESTE.sha256`.",
        "> Les clés, jetons, adresses IP et e-mails sont masqués dans cette copie.",
        "",
        "| Séance | Fichiers | Première ligne du résumé |",
        "|---|---|---|",
    ]
    for nom, copies, resume in index:
        lignes.append(f"| [{nom}]({nom}/) | {copies} | {resume.replace('|', '/')} |")
    (DEST_LEGER / "INDEX.md").write_text("\n".join(lignes) + "\n")
    print(f"archive légère : {len(index)} séances, {fichiers_total} fichiers, {masques_total} masquages")


def tar_zst(sources, base, cible):
    tmp = cible.with_suffix(".tmp")
    rels = [str(s.relative_to(base)) for s in sources]
    with open(tmp, "wb") as sortie:
        tar = subprocess.Popen(["tar", "-cf", "-", "-C", str(base), *rels], stdout=subprocess.PIPE)
        zst = subprocess.run(["zstd", "-q", "-T0", "-10"], stdin=tar.stdout, stdout=sortie)
        tar.stdout.close()
        if tar.wait() != 0 or zst.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"échec de l'archive {cible.name}")
    tmp.rename(cible)


def archiver_complet():
    (DEST_COMPLET / "seances").mkdir(parents=True, exist_ok=True)
    etat_f = DEST_COMPLET / "etat.json"
    etat = json.loads(etat_f.read_text()) if etat_f.exists() else {}
    for nom in noms_seances():
        sources = [SEANCES / nom] + voisins(nom)
        emp = [empreinte_source(s) for s in sources]
        cible = DEST_COMPLET / "seances" / f"{nom}.tar.zst"
        if cible.exists() and etat.get(nom) == emp:
            continue
        tar_zst(sources, SEANCES, cible)
        etat[nom] = emp
        etat_f.write_text(json.dumps(etat, indent=1))
        print(f"archivé : {cible.name} ({cible.stat().st_size / 1e6:.0f} Mo)")
    # Chaînes de location, transcriptions Claude de ce projet, sessions Codex de ce projet.
    (DEST_COMPLET / "journaux").mkdir(exist_ok=True)
    if CHAINES.exists():
        tar_zst([CHAINES], CHAINES.parent, DEST_COMPLET / "journaux" / "chaines.tar.zst")
    # Les transcriptions s'écrivent pendant qu'on les lit (la session en cours) : copie d'abord, archive ensuite.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        if CLAUDE_PROJET.exists():
            shutil.copytree(CLAUDE_PROJET, tmp / "transcriptions-claude")
            tar_zst([tmp / "transcriptions-claude"], tmp, DEST_COMPLET / "journaux" / "transcriptions-claude.tar.zst")
        if CODEX_SESSIONS.exists():
            codex = [p for p in CODEX_SESSIONS.rglob("*.jsonl") if b"agent-sous-charge" in p.read_bytes()[:200_000]]
            for p in codex:
                c = tmp / "sessions-codex" / p.relative_to(CODEX_SESSIONS)
                c.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, c)
            if codex:
                tar_zst([tmp / "sessions-codex"], tmp, DEST_COMPLET / "journaux" / "sessions-codex.tar.zst")
    # Le dépôt lui-même, historique Git compris (bundle), au cas où le Bureau iCloud perd des fichiers.
    subprocess.run(["git", "-C", str(ICI), "bundle", "create", str(DEST_COMPLET / "depot.bundle"), "--all"],
                   check=True, capture_output=True)
    ecrire_manifeste()


def ecrire_manifeste():
    lignes = []
    for p in sorted(DEST_COMPLET.rglob("*")):
        if p.is_file() and p.name not in ("MANIFESTE.sha256", "etat.json"):
            lignes.append(f"{sha256(p)}  {p.relative_to(DEST_COMPLET)}")
    (DEST_COMPLET / "MANIFESTE.sha256").write_text("\n".join(lignes) + "\n")
    total = sum(p.stat().st_size for p in DEST_COMPLET.rglob("*") if p.is_file())
    print(f"archive complète : {len(lignes)} fichiers, {total / 1e9:.2f} Go, manifeste écrit")


def verifier():
    m = DEST_COMPLET / "MANIFESTE.sha256"
    erreurs = 0
    for ligne in m.read_text().splitlines():
        h, rel = ligne.split("  ", 1)
        if sha256(DEST_COMPLET / rel) != h:
            print("EMPREINTE FAUSSE :", rel)
            erreurs += 1
    for a in sorted((DEST_COMPLET / "seances").glob("*.tar.zst")):
        if subprocess.run(f"zstd -dc '{a}' | tar -tf - > /dev/null", shell=True).returncode:
            print("ARCHIVE ILLISIBLE :", a.name)
            erreurs += 1
    print("vérification :", "OK" if not erreurs else f"{erreurs} erreurs")
    return erreurs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--leger-seulement", action="store_true")
    ap.add_argument("--verifier", action="store_true")
    a = ap.parse_args()
    if a.verifier:
        sys.exit(1 if verifier() else 0)
    archiver_leger()
    if not a.leger_seulement:
        if not shutil.which("zstd"):
            sys.exit("zstd absent")
        archiver_complet()
