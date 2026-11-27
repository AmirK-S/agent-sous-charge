"""Mesure de k_pre (efficacité du préremplissage) sur la carte louée, à greffer sur la séance de la marche E3 n°1.

k_pre = temps réel / temps idéal du préremplissage (`outils/modele_capacite.py`, `secondes_prefill`, au crête
de la fiche). C'est l'inconnue n°1 du modèle sur le vrai banc (la carte y passe 40 à 75 % de son temps à
préremplir), et la mesure ne coûte que quelques minutes, sur le serveur déjà lancé, une requête à la fois :
  - on chauffe le cache avec le message système du banc (consignes + règlement, le préfixe partagé) ;
  - on envoie ce même préfixe suivi de N tokens neufs (un texte tiré au hasard, unique), `max_tokens = 1`, en flux,
    pour N = 256, 1 024, 2 048 et 4 096, 5 fois chacun ; on lit le temps du premier token et `cached_tokens`
    (le serveur doit avoir `--enable-prompt-tokens-details`) ;
  - on ajuste temps = c0 + k_pre × temps idéal(N) par moindres carrés : c0 est le coût fixe d'une requête.

  ~/.cache/agent-sous-charge/venv-tau/bin/python pod/mesurer_k_pre.py --url http://127.0.0.1:8000 --modele <id> \\
      --archi mistral --carte H100 --sortie k_pre.json
Le venv de τ² suffit (httpx) ; le préfixe vient de mcp_banque.banque.agent et du règlement du dépôt.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random
import statistics as st
import sys
import time

import httpx

DEPOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(DEPOT))
sys.path.insert(0, str(DEPOT / "outils"))
MOTS = ("virement", "carte", "plafond", "compte", "opération", "contestation", "dossier", "montant", "date", "client",
        "remboursement", "mensualité", "crédit", "fraude", "commerçant", "identité", "agence", "délai", "frais", "solde")


def texte_neuf(n_tokens: int, graine: int) -> str:
    """Environ n_tokens tokens de texte unique (un mot courant ≈ 1,3 token chez ces tokenizers ; on corrige par le
    compte que renvoie le serveur)."""
    r = random.Random(graine)
    return f"Note {graine} : " + " ".join(r.choice(MOTS) + str(r.randint(0, 99)) for _ in range(int(n_tokens / 2.2)))


def ttft(client: httpx.Client, url: str, modele: str, systeme: str, contenu: str) -> tuple[float, int, int]:
    corps = {"model": modele, "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": contenu}],
             "max_tokens": 1, "temperature": 0, "stream": True, "stream_options": {"include_usage": True}}
    t0 = time.perf_counter()
    premier, usage = None, {}
    with client.stream("POST", url.rstrip("/") + "/v1/chat/completions", json=corps) as r:
        r.raise_for_status()
        for ligne in r.iter_lines():
            if not ligne.startswith("data: ") or ligne == "data: [DONE]":
                continue
            d = json.loads(ligne[6:])
            if d.get("choices") and premier is None and (d["choices"][0].get("delta") or {}).get("content"):
                premier = time.perf_counter() - t0
            if d.get("usage"):
                usage = d["usage"]
    if premier is None:
        premier = time.perf_counter() - t0
    cache = ((usage.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0
    return premier, usage.get("prompt_tokens", 0), cache


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--modele", required=True)
    p.add_argument("--archi", default="mistral", choices=["mistral", "gemma"])
    p.add_argument("--carte", default="H100")
    p.add_argument("--tailles", default="256,1024,2048,4096")
    p.add_argument("--repetitions", type=int, default=5)
    p.add_argument("--sortie")
    a = p.parse_args()
    import modele_capacite as mc
    from mcp_banque.banque.agent import CONSIGNES, GABARIT
    reglement = (DEPOT / "mcp_banque/banque/reglement.md").read_text(encoding="utf-8").strip()
    systeme = GABARIT.format(consignes=CONSIGNES, reglement=reglement, session="Session de mesure.")
    archi = mc.ARCHIS[a.archi]
    points = []
    with httpx.Client(timeout=120) as client:
        for _ in range(2):                                  # chauffe : le préfixe entre dans le cache
            ttft(client, a.url, a.modele, systeme, "Bonjour.")
        g = 0
        for n in [int(x) for x in a.tailles.split(",")]:
            for _ in range(a.repetitions):
                g += 1
                t, prompt, cache = ttft(client, a.url, a.modele, systeme, texte_neuf(n, g))
                neuf = max(1, prompt - cache)
                ideal = mc.secondes_prefill(archi, a.carte, cache, cache + neuf, 1.0)
                points.append({"n_demande": n, "prompt": prompt, "cache": cache, "neuf": neuf, "ttft_s": t, "ideal_s": ideal})
    xs, ys = [q["ideal_s"] for q in points], [q["ttft_s"] for q in points]
    mx, my = st.mean(xs), st.mean(ys)
    k = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / max(1e-18, sum((x - mx) ** 2 for x in xs))
    c0 = my - k * mx
    res = {"k_pre": round(k, 3), "c0_s": round(c0, 4), "points": points,
           "lecture": "k_pre = pente du temps du premier token contre le temps idéal ; c0 = coût fixe par requête"}
    print(json.dumps({x: res[x] for x in ("k_pre", "c0_s")}, ensure_ascii=False),
          f"· {len(points)} requêtes ; cache moyen {st.mean(q['cache'] for q in points):.0f} tokens")
    if a.sortie:
        pathlib.Path(a.sortie).write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
