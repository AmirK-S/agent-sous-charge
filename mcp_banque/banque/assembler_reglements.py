"""Assemble les règlements longs de la courbe de sensibilité (protocole v6, §2, ligne Règlement).

Chaque règlement long reprend le règlement naturel **octet pour octet en tête** (préfixe identique), puis ajoute
des sections hors scénario de `reglement-sections/`, toujours dans le même ordre : x2 ⊂ x4 ⊂ 36k.
Les sections ajoutées ne changent aucune bonne réponse des 6 scénarios (section 10 du règlement long).

Usage : python mcp_banque/banque/assembler_reglements.py   (aucune dépendance : relancer après toute
modification de `reglement.md` ou d'une section, puis recompter avec compter_tokens.py --longs)
"""
from pathlib import Path

ICI = Path(__file__).parent
SECTIONS = ICI / "reglement-sections"
VARIANTES = {
    "x2": ["A"],
    "x4": ["A", "B", "B2", "B3"],
    "36k": ["A", "B", "B2", "B3", "C1", "C2", "C3", "C4"],
}


def assembler(nom: str) -> str:
    naturel = (ICI / "reglement.md").read_text(encoding="utf-8")
    morceaux = [naturel.rstrip("\n") + "\n"]
    for partie in VARIANTES[nom]:
        morceaux.append("\n" + (SECTIONS / f"{partie}.md").read_text(encoding="utf-8").strip("\n") + "\n")
    return "".join(morceaux)


def main() -> None:
    naturel = (ICI / "reglement.md").read_text(encoding="utf-8").rstrip("\n")
    for nom in VARIANTES:
        if not all((SECTIONS / f"{p}.md").exists() for p in VARIANTES[nom]):
            print(f"{nom} : sections manquantes, ignoré")
            continue
        texte = assembler(nom)
        assert texte.startswith(naturel), nom
        (ICI / f"reglement-{nom}.md").write_text(texte, encoding="utf-8")
        print(f"reglement-{nom}.md : {len(texte)} caractères")


if __name__ == "__main__":
    main()
