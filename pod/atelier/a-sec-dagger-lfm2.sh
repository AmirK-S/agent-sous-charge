# La répétition à sec de la collecte DAgger de LFM2 (24/11 ; page : pod/page-depense-dagger-lfm2.md), lue par
# pod/x30-26b-a-sec.sh quand X30_A_SEC_DAGGER_LFM2=1 (après les refus du Mac et les tests de l'atelier ; mêmes faux outils) :
#   /bin/bash pod/dagger-lfm2-a-sec.sh       # code 0 = tout passe
# Le chemin RÉEL : pod/dagger-lfm2-mac.sh → pod/x30-26b-mac.sh → pod/x30-26b.sh (ouverture sans le 26B, HOTE_REQUIS=0 sur une
# mémoire simulée de 128 Gio) → pilote automatique → pod/atelier/dagger-lfm2.sh. Le VRAI adaptateur et le VRAI règlement
# voyagent et sont revérifiés. Simulés seulement : les poids, les deux modèles servis (faux vLLM), le téléchargement du 31B,
# 6 passages de l'élève, robots scriptés (0 $). Le serveur MCP du banc et le rejeu des préfixes sont réels.
export PY_MAC="$PY" MEMOIRE_OCTETS=$((128 * GIO)) DAGGER_N_ELEVE=6
( cd "$DEPOT" && "$PY" -m unittest charge.tests.test_dagger_lfm2 charge.tests.test_dagger_lfm2_sol1 charge.tests.test_reprise charge.tests.test_lfm2_gardee ) > "$BASE/tests-dagger.log" 2>&1
rc=$?; echo "code $rc" >> "$BASE/tests-dagger.log"
REEL="${ENREGISTREMENT_REEL:-$HOME/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/rejeu}"
GTOK="${GEMMA_TOKENIZER_MAC:-$HOME/.cache/agent-sous-charge/tokenizers/gemma-4-26b-a4b}"
AE5=$(cd "$DEPOT" && "$PY" -c 'from charge.lfm2_gardee import ARCHIVE_E5; print(ARCHIVE_E5)')
REG=$(cd "$DEPOT" && "$PY" -c 'from charge.dagger_lfm2 import REGLEMENT_ETIQUETAGE; print(REGLEMENT_ETIQUETAGE)')
[ -f "$REEL/conversations.jsonl" ] && [ -f "$GTOK/tokenizer.json" ] && [ -f "$AE5/adaptateur.safetensors" ] && [ -f "$REG" ] || { echo "ÉCHEC : références absentes"; exit 1; }
"$PY" "$DEPOT/pod/a-sec-h100/tranche_rejeu.py" "$REEL" "$BASE/enreg-reel" --conversations 30 > "$BASE/tranche.log" 2>&1 || exit 1
mkdir -p "$BASE/faux-e4" "$BASE/faux-poids"
cp "$AE5/adaptateur.safetensors" "$BASE/faux-e4/"
"$PY" -c 'import json,sys; m=json.load(open(sys.argv[1])); m["epoque"]=4; json.dump(m,open(sys.argv[2],"w"))' "$AE5/adaptateur.json" "$BASE/faux-e4/adaptateur.json"
cp "$AE5/adaptateur.json" "$BASE/faux-poids/"; head -c 4096 /dev/urandom > "$BASE/faux-poids/adaptateur.safetensors"
ADAPTATEUR_LFM2_E5="$BASE/faux-e4" bash "$DEPOT/pod/dagger-lfm2-mac.sh" --verifier > "$BASE/refus-e4.log" 2>&1; echo "code $?" >> "$BASE/refus-e4.log"
ADAPTATEUR_LFM2_E5="$BASE/faux-poids" bash "$DEPOT/pod/dagger-lfm2-mac.sh" --verifier > "$BASE/refus-poids.log" 2>&1; echo "code $?" >> "$BASE/refus-poids.log"
echo faux > "$BASE/faux-reglement.txt"
REGLEMENT_DAGGER="$BASE/faux-reglement.txt" bash "$DEPOT/pod/dagger-lfm2-mac.sh" --verifier > "$BASE/refus-reglement.log" 2>&1; echo "code $?" >> "$BASE/refus-reglement.log"
VARS_EN_PLUS='ROBOTS_PLAFOND_USD=99' bash "$DEPOT/pod/dagger-lfm2-mac.sh" --verifier > "$BASE/refus-vars.log" 2>&1; echo "code $?" >> "$BASE/refus-vars.log"
bash "$DEPOT/pod/dagger-lfm2-mac.sh" --verifier > "$BASE/verifier.log" 2>&1; echo "code $?" >> "$BASE/verifier.log"
bash "$DEPOT/pod/dagger-lfm2-mac.sh" --a-sec --verifier > "$BASE/verifier-sec.log" 2>&1; echo "code $?" >> "$BASE/verifier-sec.log"
# La garde est exécutée isolément, sans démarrer ni louer de machine.
ligne=$(sed -n '/^\[ "$HOTE_REQUIS" = 0 \].*exige SFT_SANS_26B=1/p' "$DEPOT/pod/x30-26b.sh")
HOTE_REQUIS=0 SFT_SANS_26B=0 bash -c 'arret_tot() { echo "$*"; exit 3; }; eval "$1"' _ "$ligne" > "$BASE/refus-hote.log" 2>&1; echo "code $?" >> "$BASE/refus-hote.log"
WS="$BASE/machine-d"; machine "$WS"; : > "$FAUX_ARGS"
"$PY" -c 'import json,time,sys; json.dump({"id":13,"fin_absolue":int(time.time())+60000,"debut_facturation":int(time.time()),"prix_h":1.75,"reserve_trafic_usd":3.15,"plafond_usd":6,"hote":"root@192.0.2.1","port_ssh":22},open(sys.argv[1],"w"))' "$BASE/loc.json"
FAUX_HF_GEMMA_TOKENIZER="$GTOK" VARS_EN_PLUS="X30_MOTEUR_CHAUFFE_S=30 GARDEE_PERIODE_S=2 X30_LIBRE_GO_FORCE=200 DAGGER_N_ELEVE=6 ROBOT_QUALITE=scripte CONCURRENCE_QUALITE=3 MEMOIRE_OCTETS=$((128 * GIO))" \
  bash "$DEPOT/pod/dagger-lfm2-mac.sh" --adaptateur "$AD" --a-sec "$WS" --nom d --periode 20 --enregistrement "$BASE/enreg-reel" --location "$BASE/loc.json" > "$BASE/d.log" 2>&1
code_d=$?
# (27/11, Sol) disque trop petit pour le 31B : le téléchargement est refusé d'emblée, l'élève est collecté, la séance ferme
cp "$FAUX_ARGS" "$BASE/faux-args-d.log"; WS2="$BASE/machine-dd"; machine "$WS2"; : > "$FAUX_ARGS"
FAUX_HF_GEMMA_TOKENIZER="$GTOK" VARS_EN_PLUS="X30_MOTEUR_CHAUFFE_S=30 GARDEE_PERIODE_S=2 X30_LIBRE_GO_FORCE=200 DAGGER_LIBRE_GIO_FORCE=50 DAGGER_N_ELEVE=6 ROBOT_QUALITE=scripte CONCURRENCE_QUALITE=3 MEMOIRE_OCTETS=$((128 * GIO))" \
  bash "$DEPOT/pod/dagger-lfm2-mac.sh" --adaptateur "$AD" --a-sec "$WS2" --nom dd --periode 20 --enregistrement "$BASE/enreg-reel" --location "$BASE/loc.json" > "$BASE/dd.log" 2>&1
echo "code $?" >> "$BASE/dd.log"
# (27/11, Sol passe 2) le 31B téléchargé mais le disque sous la réserve avant son service : arrêt avant le service, poids du
# 31B effacés (disque presque plein simulé), élève gardé, fermeture
WS3="$BASE/machine-d3"; machine "$WS3"; : > "$FAUX_ARGS"
FAUX_HF_GEMMA_TOKENIZER="$GTOK" VARS_EN_PLUS="X30_MOTEUR_CHAUFFE_S=30 GARDEE_PERIODE_S=2 X30_LIBRE_GO_FORCE=200 DAGGER_LIBRE_GIO_FORCE_31B=10 DAGGER_LIBRE_GIO_FORCE_KO=1 DAGGER_N_ELEVE=6 ROBOT_QUALITE=scripte CONCURRENCE_QUALITE=3 MEMOIRE_OCTETS=$((128 * GIO))" \
  bash "$DEPOT/pod/dagger-lfm2-mac.sh" --adaptateur "$AD" --a-sec "$WS3" --nom d3 --periode 20 --enregistrement "$BASE/enreg-reel" --location "$BASE/loc.json" > "$BASE/d3.log" 2>&1
echo "code $?" >> "$BASE/d3.log"
# (27/11, page § 15) le 31B après l'élève (hôte de 85 Go), réglage posé par le lanceur du Mac
WS4="$BASE/machine-ds"; machine "$WS4"; : > "$FAUX_ARGS"
DAGGER_31B_APRES_ELEVE=1 FAUX_HF_GEMMA_TOKENIZER="$GTOK" VARS_EN_PLUS="X30_MOTEUR_CHAUFFE_S=30 GARDEE_PERIODE_S=2 X30_LIBRE_GO_FORCE=200 DAGGER_TELECHARGEMENT_MAX_MIN=5 DAGGER_N_ELEVE=6 ROBOT_QUALITE=scripte CONCURRENCE_QUALITE=3 MEMOIRE_OCTETS=$((128 * GIO))" \
  bash "$DEPOT/pod/dagger-lfm2-mac.sh" --adaptateur "$AD" --a-sec "$WS4" --nom ds --periode 20 --enregistrement "$BASE/enreg-reel" --location "$BASE/loc.json" > "$BASE/ds.log" 2>&1
echo "code $?" >> "$BASE/ds.log"; cp "$FAUX_ARGS" "$BASE/faux-args-ds.log"
DAGGER_31B_APRES_ELEVE=2 bash "$DEPOT/pod/dagger-lfm2-mac.sh" --verifier > "$BASE/refus-apres.log" 2>&1; echo "code $?" >> "$BASE/refus-apres.log"
"$PY" - "$BASE" "$code_d" "$DEPOT" <<'PYCONTROLE'
import json, os, sys
b, code=sys.argv[1],int(sys.argv[2]); w=os.path.join(b,'machine-d'); a=os.path.join(w,'seance','atelier','dagger'); f=os.path.join(b,'mac','d.finale','seance'); e=os.path.join(w,'seance','etapes')
def lire(*p):
 try: return open(os.path.join(*p),errors='replace').read()
 except OSError: return ''
def ex(*p): return os.path.exists(os.path.join(*p))
ok=[]
def v(x,t): ok.append(bool(x)); print(('  OK ' if x else '  ÉCHEC ')+t)
v('code 0' in lire(b,'tests-dagger.log') and 'code 0' in lire(b,'tests.log'),'tests : DAgger, reprise, LFM2 gardé, et ceux de l atelier (test_x30, test_fin_machine)')
for nom in ('e4','poids','reglement','vars','hote'): v('code 3' in lire(b,'refus-'+nom+'.log'),'refus '+nom)
v('code 0' in lire(b,'verifier-sec.log') and 'VÉRIFIÉ' in lire(b,'verifier-sec.log'),'vérification à sec')
s=lire(w,'seance','seance.log'); args=lire(b,'faux-args-d.log')
v('PILOTE AUTOMATIQUE' in s and 'dagger-lfm2.sh' in s,'pilote automatique')
v('adaptateur de l’époque 5 vérifié' in s or "adaptateur de l'époque 5 vérifié" in s,'adaptateur revérifié')
v(ex(e,'dagger-fusion.fait') and ex(e,'candidat-lfm2-8b-a1b-sft.fait'),'fusion et candidat')
v('lfm2-8b-a1b-sft' in args and '--tool-call-parser lfm2' in args,'service élève')
v(ex(a,'mcp-variante.json') and json.loads(lire(a,'mcp-variante.json')).get('ok'),'MCP sondé')
v(ex(a,'eleve','VALIDE') and ex(a,'eleve','textes.jsonl'),'calme élève validé')
v(ex(a,'reprises.json'),'reprises écrites')
v(ex(e,'poids-31b.fait') and 'simulé' in lire(a,'hf-31b.log'),'téléchargement simulé')
v('gemma-4-31B-it' in args and '--speculative-config' in args and '--quantization fp8' in args and 'outils_figes' in args,'service professeur')
v(ex(a,'professeur','VALIDE') and ex(a,'professeur','rapport-reprise.json'),'reprises validées')
v(ex(a,'porte-machine.json') and ex(a,'bilan.txt') and json.loads(lire(a,'porte-machine.json') or '{}').get('provenance_verifiee') is True and json.loads(lire(a,'porte-machine.json') or '{}').get('reprises_recalculees') is True,'porte sur la machine (provenance par le journal, reprises recalculées) et bilan')
v('sans hôte (HOTE_REQUIS=0) : mémoire du conteneur 128 Gio' in s and 'machine non conforme' not in s,'machine de 128 Gio acceptée sans hôte (HOTE_REQUIS=0)')
import collections
def jl(*p):
 try: return [json.loads(x) for x in open(os.path.join(*p)) if x.strip()]
 except OSError: return []
el=jl(a,'eleve','textes.jsonl'); pr=jl(a,'professeur','textes.jsonl')
try: rp=json.load(open(os.path.join(a,'reprises.json')))
except (OSError, ValueError): rp=[]
sys.path.insert(0, sys.argv[3])
from charge import dagger_lfm2 as dg
v(len(el)==6 and [x['conv'] for x in sorted(el,key=lambda x:x['numero'])]==[f'{t}#{g}' for _,t,g in json.load(open(os.path.join(a,'passages-eleve.json')))],'élève : les 6 premiers passages épinglés, une fois chacun')
v(len(rp)>0 and len(pr)==len(rp) and sorted(x['reprise'] for x in pr)==sorted(x['id'] for x in rp),f'professeur : une ligne par reprise ({len(pr)}/{len(rp)})')
v(pr and all(x.get('rejeu')=='identique' for x in pr),f"préfixes rejoués identiques sur le vrai serveur MCP ({collections.Counter(x.get('rejeu') for x in pr)})")
v(pr and all(x['messages'][:x['coupure']+1]==next(r['prefixe'] for r in rp if r['id']==x['reprise']) and x.get('systeme') for x in pr),'préfixe gardé tel quel, coupure et système écrits')
hd=[x for x in jl(a,'professeur','journal.jsonl') if x.get('type')=='seance']
v(hd and not hd[0].get('controle_envoi') and not hd[0].get('controle_actions'),'professeur : contrôles 0 0 à l en-tête')
jp=jl(a,'professeur','journal.jsonl')
ap={}; rs={}
for x in jp:
 if x.get('type')=='appel': ap.setdefault(x.get('conv'),[]).append(x)
 if x.get('type')=='reponse': rs.setdefault(x.get('conv'),[]).append(x)
v(pr and all(dg.provenance(x, ap.get(x['reprise'],[]), rs.get(x['reprise'],[])) for x in pr) and dg.entete_professeur(jp) is None,
  f"provenance : chaque continuation a ses appels et l'empreinte de chaque réponse au journal ({sum(len(v_) for v_ in rs.values())} empreintes)")
i_el, i_pr = s.find('3. calme de l'), s.find('31B servi sous le nom')
v(0 <= i_el < i_pr and 'arrêt de l' in s,'ordre : élève, arrêt de LFM2, puis 31B')
v(ex(f,'atelier','dagger','bilan.txt') and ex(f,'atelier','dagger','professeur','textes.jsonl'),'archive finale')
v(code==0 and ex(w,'seance','atelier','FERMER') and lire(w,'fin','action').strip()=='destruction','fermeture et destruction')
me=jl(a,'memoire.jsonl')
v(me and all('disque_libre_octets' in x for x in me) and 'Gio libres dans' in s and 'exigés pour le 31B' in s,f'disque : relevé au journal avant le 31B et toutes les 10 s ({len(me)} relevés)')
w2=os.path.join(b,'machine-dd'); a2=os.path.join(w2,'seance','atelier','dagger'); e2=os.path.join(w2,'seance','etapes'); s2=lire(w2,'seance','seance.log')
v('téléchargement du 31B REFUSÉ (50 Gio libres' in s2 and 'disque' in lire(e2,'poids-31b.echec') and not ex(e2,'poids-31b.fait') and 'simulé' not in lire(a2,'hf-31b.log'),'disque trop petit : le 31B jamais téléchargé')
v(ex(a2,'eleve','VALIDE') and ex(a2,'reprises.json') and not ex(a2,'professeur','VALIDE') and '31B servi' not in s2,'disque trop petit : élève collecté, professeur jamais servi')
v(ex(w2,'seance','atelier','FERMER') and lire(w2,'fin','action').strip()=='destruction' and ex(b,'mac','dd.finale','seance','atelier','dagger','eleve','textes.jsonl'),'disque trop petit : fermeture, élève dans l archive finale, destruction')
w3=os.path.join(b,'machine-d3'); a3=os.path.join(w3,'seance','atelier','dagger'); e3=os.path.join(w3,'seance','etapes'); s3=lire(w3,'seance','seance.log')
v(ex(e3,'poids-31b.fait') and 'disque avant le service du 31B : 10 Gio libres, 15 exigés' in s3 and 'ARRÊT : disque : 10 Gio libres avant le service du 31B' in s3 and '31B servi' not in s3,'réserve sous 15 Gio avant le 31B : arrêt avant son service')
v('DISQUE presque plein (1 Gio libres) : poids du 31B effacés' in s3 and ex(a3,'eleve','VALIDE') and ex(b,'mac','d3.finale','seance','atelier','dagger','eleve','textes.jsonl') and lire(w3,'fin','action').strip()=='destruction','disque presque plein : poids du 31B effacés avant la fermeture, élève archivé, destruction')
w4=os.path.join(b,'machine-ds'); a4=os.path.join(w4,'seance','atelier','dagger'); s4=lire(w4,'seance','seance.log'); args4=lire(b,'faux-args-ds.log')
i1,i2,i3,i4=s4.find('reporté après l'),s4.find('3. calme de l'),s4.find("téléchargement du 31B (après l'élève)"),s4.find('31B servi sous le nom')
v(0<=i1<i2<i3<i4 and 'LFM2 effacé (brut et fusion)' in s4 and not os.path.exists(os.path.join(w4,'lfm2-8b-a1b-sft')),"31B après l'élève : ordre reporté, élève, LFM2 effacé, téléchargement, service")
v(ex(a4,'eleve','VALIDE') and ex(a4,'professeur','VALIDE') and 'gemma-4-31B-it' in args4 and lire(w4,'fin','action').strip()=='destruction' and ex(b,'mac','ds.finale','seance','atelier','dagger','professeur','textes.jsonl'),"31B après l'élève : élève et professeur validés, archive, destruction")
v('code 3' in lire(b,'refus-apres.log'),'refus apres (DAGGER_31B_APRES_ELEVE hors de 0 et 1)')
print('RÉSULTAT :', 'réussi' if all(ok) else 'ÉCHEC',f'({sum(ok)}/{len(ok)})',b)
sys.exit(0 if all(ok) else 1)
PYCONTROLE
