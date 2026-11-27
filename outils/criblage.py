"""Le criblage d'un atelier lu depuis resultats.jsonl (copie continue sur le Mac) : chaque levier contre la référence, au
même débit, avec le contrôle du même trafic (sha de la fenêtre). Rien n'est publiable : c'est un tri.

  python3 outils/criblage.py ~/.cache/agent-sous-charge/seances/<nom>/atelier/resultats.jsonl [--reference hf-reference]
"""
import argparse
import json


def lire(chemin: str) -> list[dict]:
    out = []
    for l in open(chemin, errors="replace"):
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out


def pct(a, b):
    return None if a is None or not b else round(100 * (a / b - 1), 1)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("resultats")
    p.add_argument("--reference", default="hf-reference")
    a = p.parse_args()
    lignes = lire(a.resultats)
    essais = [l for l in lignes if l.get("type") == "essai"]
    temoins = [l for l in lignes if l.get("type") == "temoin"]
    ref = next((e for e in essais if e["config"] == a.reference and not e.get("temoin")), None)
    print(f"{'essai':34} {'état':22} {'tok/ms':>7} {'Δ%':>6} {'p95 s':>6} {'ttft99':>6} {'tok/pas':>7} fenêtre  therm.")
    for e in essais:
        tpm = e.get("tokens_par_ms")
        meme = "—"
        if ref and e is not ref:
            se, sr = (e.get("trafic") or {}).get("sha_fenetre"), (ref.get("trafic") or {}).get("sha_fenetre")
            meme = "?" if not se or not sr else "même" if se == sr else "AUTRE"
        print(f"{e['id'][:34]:34} {str(e.get('etat'))[:22]:22} {str(tpm if tpm is not None else '—'):>7} "
              f"{str((pct(tpm, ref.get('tokens_par_ms')) if ref and e is not ref else '') or ''):>6} {str(e.get('tour_p95_s') or '—'):>6} "
              f"{str(e.get('premier_token_p99_s') or '—'):>6} {str(e.get('tokens_emis_par_pas') or '—'):>7} {meme:7}  "
              f"{(e.get('thermique') or {}).get('etat') or '—'}")
        if e.get("raisons"):
            print(f"{'':34}   raisons : {'; '.join(map(str, e['raisons']))[:160]}")
    for t in temoins:
        c = t.get("comparaison") or {}
        print(f"témoin {t.get('moment')} : {t.get('mesures') or t.get('erreur')} ; écarts {c.get('ecarts')} ; alerte {c.get('alerte')}")
    autres = [l for l in lignes if l.get("type") not in ("essai", "temoin")]
    for l in autres[-6:]:
        print("·", json.dumps(l, ensure_ascii=False)[:200])


if __name__ == "__main__":
    main()
