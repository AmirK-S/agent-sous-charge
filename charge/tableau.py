"""Tableau de bord en direct d'une séance (protocole v5 §13).

Un processus **à part** du générateur (l'observation ne doit pas ralentir la mesure) : il relit le journal au fil
de l'eau, toutes les 2 s, et sert une page qui se met à jour seule. Sur le pod, on l'ouvre depuis le Mac par un
tunnel SSH (`ssh -L 8200:localhost:8200 …`), jamais par le proxy du loueur.

  python -m charge.tableau DOSSIER_DE_SEANCE [--port 8200]
  python -m charge.tableau DOSSIER_DE_SEANCE --instantane     # écrit tableau.html (page figée, données incluses)
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
import math
import os

from charge.stats import quantile

SERIES = ("conversations_ouvertes", "en_vol", "running", "waiting", "kv", "exces", "puissance_w", "util_calcul",
          "frequence_sm_mhz", "cpu_generateur", "cpu_modele", "age_plus_vieille_attente")


class Lecteur:
    def __init__(self, dossier: str):
        self.chemin = os.path.join(dossier, "journal.jsonl")
        self.dossier = dossier
        self.pos = 0
        self.reste = ""
        self.par_seconde: dict[int, dict] = collections.defaultdict(dict)
        self.tours = []        # (fin, durée, résultat)
        self.appels = []       # (prévu, premier token − prévu ou None, statut)
        self.retards = []      # (prévu, retard d'envoi)
        self.resultats = collections.Counter()
        self.prevues = 0
        self.paliers = []
        self.seance = {}
        self.maintenant = 0.0

    def lire(self) -> None:
        if not os.path.exists(self.chemin):
            return
        with open(self.chemin, encoding="utf-8") as f:
            f.seek(self.pos)
            bloc = f.read()
            self.pos = f.tell()
        lignes = (self.reste + bloc).split("\n")
        self.reste = lignes.pop()
        for brut in lignes:
            if not brut.strip():
                continue
            l = json.loads(brut)
            t = l.get("t") or l.get("fin") or l.get("prevu") or 0.0
            self.maintenant = max(self.maintenant, t if isinstance(t, (int, float)) else 0)
            ty = l["type"]
            if ty == "sonde":
                s = self.par_seconde[int(l["t"])]
                for k in SERIES:
                    if isinstance(l.get(k), (int, float)):
                        s[k] = l[k]
            elif ty == "tour":
                d = l["fin"] - l["prevu"] if l["resultat"] == "ok" else (math.inf if l["resultat"] == "raccroche" else None)
                self.tours.append((l["fin"], d, l["resultat"]))
                if l.get("retard_envoi") is not None:
                    self.retards.append((l["prevu"], l["retard_envoi"]))
            elif ty == "appel":
                x = (l["premier"] - l["prevu"]) if l["premier"] is not None else None
                self.appels.append((l["prevu"], x, l["statut"]))
            elif ty == "conversation":
                self.resultats[l["resultat"]] += 1
            elif ty == "prevue":
                self.prevues += 1
            elif ty == "palier":
                self.paliers.append(l)
            elif ty == "seance":
                self.seance = {"debut_mur": l.get("debut_mur"), "banc": l.get("banc"), "robot": l.get("robot"),
                               "graine": l.get("graine"), "paliers": l["config"]["paliers"]}

    def donnees(self) -> dict:
        t = self.maintenant
        secs = sorted(self.par_seconde)
        series = {k: [[s, self.par_seconde[s][k]] for s in secs if k in self.par_seconde[s]] for k in SERIES}
        fenetres = []
        for debut in range(0, int(t) + 1, 10):  # par tranches de 10 s
            dt = [d for (f, d, r) in self.tours if debut <= f < debut + 10 and d is not None]
            da = [x for (p, x, s) in self.appels if debut <= p < debut + 10 and x is not None]
            dr = [x for (p, x) in self.retards if debut <= p < debut + 10]
            fenetres.append([debut, quantile(dt, .95), quantile(da, .99), quantile(dr, .99), len(dt)])
        recent = [d for (f, d, r) in self.tours if f >= t - 60 and d is not None]
        rapport = None
        chemin_r = os.path.join(self.dossier, "rapport.json")
        if os.path.exists(chemin_r):
            with open(chemin_r) as f:
                rapport = [{k: p[k] for k in ("palier", "debit_par_heure", "clients", "valide", "conditions")}
                           | {"tour_p95_s": p["tours"]["p95_s"], "pannes": p["pannes"]["nombre"]}
                           for p in json.load(f)["paliers"]]
        phase = self.paliers[-1]["evenement"] if self.paliers else "attente"
        return {"t": round(t, 1), "seance": self.seance, "phase": phase,
                "palier": self.paliers[-1]["palier"] if self.paliers else None,
                "prevues": self.prevues, "resultats": dict(self.resultats),
                "tour_p95_60s": _js(quantile(recent, .95)), "tours_60s": len(recent),
                "series": series, "tranches": [[a, _js(b), _js(c), _js(d), e] for a, b, c, d, e in fenetres],
                "paliers": self.paliers, "rapport": rapport}


def _js(x):
    if x is None:
        return None
    return "inf" if math.isinf(x) else round(x, 4)


PAGE = r"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Séance de charge</title>
<style>
:root{--fond:#fbfaf7;--texte:#1d1d1b;--doux:#6b6a65;--ligne:#e3e1da;--a:#2f6db5;--b:#c2582c;--ok:#2e7d4f;--ko:#b3261e}
@media (prefers-color-scheme:dark){:root{--fond:#161615;--texte:#ecebe6;--doux:#9b9a93;--ligne:#33322e;--a:#7fb0ea;--b:#ee9a6f;--ok:#6cc58f;--ko:#f08b84}}
body{background:var(--fond);color:var(--texte);font:14px/1.45 system-ui,sans-serif;margin:0;padding:16px;max-width:1200px;margin-inline:auto}
h1{font-size:18px;margin:0 0 4px}.doux{color:var(--doux)}
.tuiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:8px;margin:12px 0}
.tuile{border:1px solid var(--ligne);border-radius:8px;padding:8px 10px}.tuile b{display:block;font-size:20px;font-variant-numeric:tabular-nums}
.grille{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:12px}
.carte{border:1px solid var(--ligne);border-radius:8px;padding:8px}.carte h2{font-size:13px;margin:0 0 4px;font-weight:600}
svg{width:100%;height:140px;display:block}.ok{color:var(--ok)}.ko{color:var(--ko)}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{border-bottom:1px solid var(--ligne);padding:3px 6px;text-align:left}
</style></head><body>
<h1>Séance de charge <span class="doux" id="etat"></span></h1>
<div class="doux" id="seance"></div>
<div class="tuiles" id="tuiles"></div>
<div class="grille" id="graphes"></div>
<h2 style="font-size:14px">Paliers analysés</h2><table id="rapport"><tr><td class="doux">pas encore d'analyse</td></tr></table>
<script>
const DONNEES_FIGEES = __DONNEES__;
const G = [
 ["Conversations ouvertes et appels en vol", [["conversations_ouvertes","a"],["en_vol","b"]]],
 ["vLLM : en cours et en attente", [["running","a"],["waiting","b"]]],
 ["Cache KV occupé (0 à 1)", [["kv","a"]]],
 ["Excès serveur − client (orphelines)", [["exces","b"]]],
 ["Carte : puissance (W)", [["puissance_w","a"]]],
 ["Carte : fréquence SM (MHz)", [["frequence_sm_mhz","a"]]],
 ["CPU (%) : générateur, modèle", [["cpu_generateur","a"],["cpu_modele","b"]]],
 ["Âge de la plus vieille requête sans premier token (s)", [["age_plus_vieille_attente","b"]]],
];
function courbe(svg, series, seuil){
  const W=360,H=140,m=28; let xs=[],ys=[];
  series.forEach(s=>s.pts.forEach(p=>{xs.push(p[0]);if(isFinite(p[1]))ys.push(p[1])}));
  if(!xs.length){svg.innerHTML='<text x="10" y="70" fill="currentColor" opacity=".5">pas encore de données</text>';return}
  const x0=Math.min(...xs),x1=Math.max(...xs,x0+1),y1=Math.max(...ys,seuil||0,1e-9)*1.1;
  const X=x=>m+(x-x0)/(x1-x0)*(W-m-6),Y=y=>H-16-Math.min(y,y1)/y1*(H-24);
  let h=`<line x1="${m}" y1="${H-16}" x2="${W-6}" y2="${H-16}" stroke="var(--ligne)"/>`;
  h+=`<text x="2" y="12" font-size="10" fill="var(--doux)">${(+y1.toPrecision(3))}</text><text x="${m}" y="${H-3}" font-size="10" fill="var(--doux)">${Math.round(x0)} s</text><text x="${W-40}" y="${H-3}" font-size="10" fill="var(--doux)">${Math.round(x1)} s</text>`;
  if(seuil)h+=`<line x1="${m}" x2="${W-6}" y1="${Y(seuil)}" y2="${Y(seuil)}" stroke="var(--ko)" stroke-dasharray="4 3"/>`;
  series.forEach(s=>{const d=s.pts.map((p,i)=>(i?'L':'M')+X(p[0]).toFixed(1)+' '+Y(isFinite(p[1])?p[1]:y1).toFixed(1)).join('');
    h+=`<path d="${d}" fill="none" stroke="var(--${s.c})" stroke-width="1.6"/>`});
  svg.innerHTML=h; svg.setAttribute('viewBox',`0 0 ${W} ${H}`);
}
function rendre(d){
  document.getElementById('etat').textContent=`· ${d.t} s · palier ${d.palier??'–'} · ${d.phase}`;
  const s=d.seance||{}; document.getElementById('seance').textContent=`banc ${s.banc?.nom??'?'} · robot ${s.robot?.type??'?'} · graine ${s.graine??'?'} · débits ${JSON.stringify(s.paliers??[])} clients/min`;
  const r=d.resultats||{}, pannes=Object.entries(r).filter(([k])=>!['finie','coupee_fin_seance','instrument','instrument_generateur'].includes(k)).reduce((a,[,v])=>a+v,0);
  const last=d.series.conversations_ouvertes.at(-1)?.[1]??0, kv=d.series.kv.at(-1)?.[1];
  const T=[["Clients prévus",d.prevues],["Conversations ouvertes",last],["Finies",r.finie||0],["Pannes",pannes],["Instrument",(r.instrument||0)+(r.instrument_generateur||0)],
   ["Tour p95 (60 s)",d.tour_p95_60s==null?'–':d.tour_p95_60s+' s'],["Cache KV",kv==null?'–':Math.round(kv*100)+' %']];
  document.getElementById('tuiles').innerHTML=T.map(([a,b])=>`<div class="tuile"><span class="doux">${a}</span><b>${b}</b></div>`).join('');
  const g=document.getElementById('graphes'); if(!g.children.length){
    g.innerHTML=[["Tour p95 par tranche de 10 s (seuil 10 s)"],["Premier token p99 par tranche de 10 s (seuil 2 s)"],["Retard d'envoi p99 par tranche (seuil 0,05 s)"],...G].map((x,i)=>`<div class="carte"><h2>${x[0]}</h2><svg id="g${i}"></svg></div>`).join('')}
  const tr=d.tranches.map(x=>x.map(v=>v==='inf'?Infinity:v));
  courbe(document.getElementById('g0'),[{pts:tr.filter(x=>x[1]!=null).map(x=>[x[0],x[1]]),c:'a'}],10);
  courbe(document.getElementById('g1'),[{pts:tr.filter(x=>x[2]!=null).map(x=>[x[0],x[2]]),c:'a'}],2);
  courbe(document.getElementById('g2'),[{pts:tr.filter(x=>x[3]!=null).map(x=>[x[0],x[3]]),c:'b'}],0.05);
  G.forEach((x,i)=>courbe(document.getElementById('g'+(i+3)),x[1].map(([k,c])=>({pts:d.series[k]||[],c}))));
  if(d.rapport){document.getElementById('rapport').innerHTML='<tr><th>Palier</th><th>Clients/h</th><th>Clients</th><th>Tour p95</th><th>Pannes</th><th>Conditions</th><th>Verdict</th></tr>'+
    d.rapport.map(p=>`<tr><td>${p.palier}</td><td>${p.debit_par_heure}</td><td>${p.clients}</td><td>${p.tour_p95_s} s</td><td>${p.pannes}</td><td>${Object.entries(p.conditions).map(([k,v])=>`<span class="${v?'ok':'ko'}">${k}</span>`).join(' ')}</td><td class="${p.valide?'ok':'ko'}">${p.valide?'validé':'rejeté'}</td></tr>`).join('')}
}
async function boucle(){ if(DONNEES_FIGEES){rendre(DONNEES_FIGEES);return}
  try{rendre(await (await fetch('donnees.json',{cache:'no-store'})).json())}catch(e){} setTimeout(boucle,2000)}
boucle();
</script></body></html>"""


def page(donnees=None) -> str:
    return PAGE.replace("__DONNEES__", json.dumps(donnees, ensure_ascii=False) if donnees else "null")


def instantane(dossier: str) -> str:
    lec = Lecteur(dossier)
    lec.lire()
    chemin = os.path.join(dossier, "tableau.html")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(page(lec.donnees()))
    return chemin


def servir(dossier: str, port: int) -> None:
    import uvicorn
    from starlette.applications import Starlette
    from starlette.responses import HTMLResponse, JSONResponse
    from starlette.routing import Route

    lec = Lecteur(dossier)
    cache = {"d": None}

    async def rafraichir():
        while True:
            lec.lire()
            cache["d"] = lec.donnees()
            await asyncio.sleep(2)

    async def demarrage():
        asyncio.get_running_loop().create_task(rafraichir())

    async def accueil(_):
        return HTMLResponse(page())

    async def donnees(_):
        return JSONResponse(cache["d"] or {})

    app = Starlette(routes=[Route("/", accueil), Route("/donnees.json", donnees)], on_startup=[demarrage])
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dossier")
    p.add_argument("--port", type=int, default=8200)
    p.add_argument("--instantane", action="store_true")
    a = p.parse_args()
    if a.instantane:
        print(instantane(a.dossier))
    else:
        servir(a.dossier, a.port)


if __name__ == "__main__":
    main()
