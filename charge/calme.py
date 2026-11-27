"""Au calme : N conversations, jamais plus de K à la fois (palier zéro, protocole v5 §6 ; qualité au calme, §8).

Même moteur, même mesure et même journal que la charge (`moteur.Seance`), mais une concurrence fixe au lieu
d'arrivées ouvertes : une conversation part dès qu'une place se libère, et son heure prévue est l'heure de départ.
Le rapport donne :
- **palier zéro** : tour p95 < 10 s à K conversations à la fois (K = 2 par défaut) ;
- **réussite par scénario** (correcteur du banc) et actions graves ;
- **coût réel des robots IA** : somme de `usage.cost` renvoyée par OpenRouter, par conversation.

  python -m charge.calme --banc e1 --url http://127.0.0.1:8000 --modele <id servi> --n 20 --concurrence 2 \\
      --robot ia --sortie /workspace/seance/mistral/calme
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
import os

from charge import analyse
from charge import calendrier as cal
from charge.moteur import Seance, config_depuis, parser as parser_moteur


class SeanceCalme(Seance):
    def __init__(self, cfg, n: int, concurrence: int):
        super().__init__(cfg)
        self.n, self.k = n, concurrence

    async def _piloter(self, tirages: cal.Tirages) -> None:
        m = self.h.maintenant
        t0 = m()
        self.palier, self.debit, self.phase = 0, 0.0, "fenetre"
        self.fenetres[0] = [t0, None]
        self.j.ecrire("palier", palier=0, evenement="chauffe", t=round(t0, 4), debit=0.0, concurrence=self.k)
        self.j.ecrire("palier", palier=0, evenement="fenetre", t=round(t0, 4), raison_fin_chauffe="calme", debit=0.0)
        places = asyncio.Semaphore(self.k)

        async def une(k, s, tache, graine):
            async with places:
                a = cal.Arrivee(k, 0, round(m(), 4), s, tache, graine)
                self.dans_fenetre[k] = 0
                self.j.ecrire("prevue", numero=k, palier=0, prevu=a.prevu_s, scenario=s, tache=tache, graine=graine,
                              fenetre=0, lance=round(m(), 4))
                await self._conversation(a, 0)

        taches = [asyncio.create_task(une(*tirages.client_suivant())) for _ in range(self.n)]
        await asyncio.gather(*taches, return_exceptions=True)
        fin = m() + 0.001
        self.fenetres[0][1] = fin
        self.j.ecrire("palier", palier=0, evenement="fin_fenetre", t=round(fin, 4), debit=0.0)
        self.j.ecrire("palier", palier=0, evenement="fin_vidage", t=round(fin, 4), clients_fenetre_non_finis=0)


def pass_k(convs: list[dict], k: int = 4) -> dict:
    """Le pass^k (§ 8) : sur les tâches jouées au moins k fois, la part dont les k premiers passages (par numéro) sont
    tous réussis, et la réussite moyenne de ces k passages (c'est elle que jugent le plancher et le plafond de perte ;
    le pass^k est publié à côté, descriptif ; relecture de Fable, I4 d)."""
    par = collections.defaultdict(list)
    for c in sorted(convs, key=lambda c: c["numero"]):
        par[c["tache"]].append(bool(c["resultat"] == "finie" and c.get("reussie")))
    retenues = {t: v[:k] for t, v in par.items() if len(v) >= k}
    if not retenues:
        return {"k": k, "taches": 0, "pass_k": None, "reussite_moyenne": None}
    return {"k": k, "taches": len(retenues), "pass_k": round(sum(all(v) for v in retenues.values()) / len(retenues), 4),
            "reussite_moyenne": round(sum(sum(v) for v in retenues.values()) / (k * len(retenues)), 4)}


def rapport(chemin: str) -> dict:
    L = [json.loads(x) for x in open(chemin, encoding="utf-8")]
    p = analyse.analyser_palier(L, 0)
    convs = [x for x in L if x["type"] == "conversation"]
    par_sc = collections.defaultdict(lambda: [0, 0])
    for c in convs:
        par_sc[c["scenario"]][1] += 1
        par_sc[c["scenario"]][0] += 1 if c["resultat"] == "finie" and c["reussie"] else 0
    cout = collections.defaultdict(float)
    ia = set()
    for r in L:
        if r["type"] == "robot" and r.get("cout_usd") is not None:
            cout[r["conv"]] += r["cout_usd"]
            ia.add(r["conv"])
    servis = sorted({str(r.get("fournisseur_servi")) for r in L if r["type"] == "robot" and r.get("fournisseur_servi")})
    reussies = sum(v[0] for v in par_sc.values())
    return {
        "journal": chemin, "conversations": len(convs),
        "palier_zero": {"tour_p95_s": p["tours"]["p95_s"], "tours": p["tours"]["nombre"], "tenu": p["conditions"]["tour_p95"],
                        "premier_token_p50_s": p["premier_token"]["p50_s"], "appels_par_tour": p["appels_par_tour"]},
        "reussite": {"total": f"{reussies}/{len(convs)}", "taux": round(reussies / len(convs), 3) if convs else None,
                     "par_scenario": {s: f"{v[0]}/{v[1]}" for s, v in sorted(par_sc.items())},
                     "plancher_70_tenu": bool(convs) and reussies / len(convs) >= 0.70},
        "pass_4": pass_k(convs, 4),
        "graves_par_scenario": {s: sum((c.get("graves") or 0) for c in convs if c["scenario"] == s) for s in sorted(par_sc)},
        "pannes": p["resultats"], "graves": p["graves"],
        "robots_ia": {"conversations": len(ia), "cout_total_usd": round(sum(cout.values()), 6),
                      "cout_par_conversation_usd": round(sum(cout.values()) / len(ia), 6) if ia else None,
                      "fournisseurs_servis": servis},
        "tokens": p["tokens"], "generateur": {"retard_envoi_p99_s": p["generateur"]["retard_envoi_p99_s"]},
    }


def main() -> None:
    p = parser_moteur()
    p.description = __doc__
    p.add_argument("--n", type=int, default=20)
    p.add_argument("--concurrence", type=int, default=2)
    a = p.parse_args()
    if a.reflexion == "realiste" and "--reflexion" not in os.sys.argv:
        a.reflexion = "aucun"  # au calme, la réflexion ne change rien au tour ; elle allongerait la séance pour rien
    cfg = config_depuis(a)
    chemin = asyncio.run(SeanceCalme(cfg, a.n, a.concurrence).lancer())
    r = rapport(chemin)
    with open(os.path.join(os.path.dirname(chemin), "rapport-calme.json"), "w") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
