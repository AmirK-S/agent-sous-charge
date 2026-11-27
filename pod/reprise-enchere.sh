#!/usr/bin/env bash
# Prépare une reprise après le redémarrage du conteneur, puis relance la séance si elle reste possible.
set -uo pipefail
W="${W:-/workspace}"; R="$W/reprise"
ICI="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$R" "$W/seance/reprise" "$W/fin"
case "${1:-}" in
  demarrage)
    python3 - "$W" "$ICI" <<'PY'
import json, math, os, sys, time
sys.path.insert(0, sys.argv[2])
from temps_marche import temps_marche, identifiant_demarrage
w = sys.argv[1]
r = os.path.join(w, 'reprise')
t = time.time()
def path(*parts): return os.path.join(w, *parts)
def mtime(p):
    try: return os.path.getmtime(p)
    except OSError: return None
def lignes(p):
    try:
        with open(p) as f: return sum(1 for line in f if line.strip())
    except OSError: return 0
def ajouter(p, objet):
    ligne = json.dumps(objet, ensure_ascii=False) + '\n'
    with open(p, 'a') as f: f.write(ligne)
    if os.path.dirname(p) == r:
        with open(path('seance', 'reprise', os.path.basename(p)), 'a') as f: f.write(ligne)
onstart = os.environ.get('REPRISE_ONSTART')
if onstart and not all(c.isalnum() or c in '-_' for c in onstart): raise ValueError('identifiant onstart invalide')
reutilise = bool(onstart and (onstart.startswith('REUTILISE') or os.path.exists(path('reprise', 'decision-' + onstart + '.json'))))
numero = lignes(path('reprise', 'demarrages.jsonl')) + 1
activite, journal = mtime(path('activite')), mtime(path('seance', 'seance.log'))
ajouter(path('reprise', 'demarrages.jsonl'), {'t': t, 'demarrage': numero, 'mtime_activite': activite, 'mtime_journal': journal})
lancement_absent = not os.path.isfile(path('reprise', 'lancement.sh'))
# (passe 9 de Sol) l'onstart a déjà écarté ou vidé les pid ; ici, un renommage refusé n'est pas une erreur si le fichier est
# vide (fin_machine n'y lit rien) ; non vide et non renommable : la marque, et la fermeture plus bas
pid_non_ecartes = False
for nom in ('seance.pid', 'collecte.pid', 'routeur.pid', 'vllm.pid', 'mcp.pid', 'nv-hostengine.pid', 'venv-lc.pid', 'seance/etapes/candidats.pid', 'reprise/battement.pid'):
    p = path(nom)
    if not os.path.exists(p): continue
    try:
        os.replace(p, p + '.avant-coupure-' + str(numero))
    except OSError:
        try:
            if os.path.getsize(p) > 0: pid_non_ecartes = True
        except OSError:
            pid_non_ecartes = True
regles = {'REPRISE_BORNE_MIN': 20, 'REPRISE_MAX_RELANCES': 1}
regles_invalides = False
vues = set()
try:
    with open(path('reprise', 'regles.env')) as f:
        for line in f:
            k, sep, v = line.strip().partition('=')
            if sep and k in regles:
                regles[k] = float(v.strip("'\"")) if k == "REPRISE_BORNE_MIN" else int(v.strip("'\""))
                vues.add(k)
except (OSError, ValueError, OverflowError): regles_invalides = True
if vues != set(regles) or not math.isfinite(regles['REPRISE_BORNE_MIN']) or not 0 < regles['REPRISE_BORNE_MIN'] <= 120 or not 0 <= regles['REPRISE_MAX_RELANCES'] <= 3:
    regles_invalides = True
registre_invalide = False
n = 0
try:
    with open(path('reprise', 'relances.jsonl')) as f:
        for line in f:
            obj = json.loads(line)
            if not isinstance(obj, dict): raise ValueError('ligne non objet')
            n += obj.get('decision') == 'relancer'
except FileNotFoundError: pass
except (OSError, ValueError): registre_invalide = True
n = max(n, sum(1 for x in os.listdir(r) if x.startswith('relance-') and os.path.isdir(os.path.join(r, x))))
uptime = temps_marche()
boot_id = identifiant_demarrage()
battement, uptime_battement, boot_battement = None, None, None
try:
    with open(path('reprise', 'battement')) as f: parties = f.read().split()
    if len(parties) > 2 and parties[2] != '-': boot_battement = parties[2]
    battement = float(parties[0])
    if not math.isfinite(battement): battement = None
    if len(parties) > 1:
        uptime_battement = float(parties[1])
        if not math.isfinite(uptime_battement): uptime_battement = None
except (OSError, ValueError, IndexError): pass
trou_mur = t - max((x for x in (battement, activite, journal) if x is not None), default=0)
trou_uptime = uptime - uptime_battement if uptime is not None and uptime_battement is not None and uptime >= uptime_battement else None
trou = max(trou_mur, trou_uptime) if trou_uptime is not None else trou_mur
try:
    with open(path('seance', 'echeance.json')) as f: fin = float(json.load(f)['fin_seance'])
except (OSError, ValueError, KeyError, TypeError): fin = 0
try:
    with open(path('seance', 'seance.log')) as f: dernieres = f.read().splitlines()[-3:]
except OSError: dernieres = []
# (passe 1 de Sol, P0 3) la clôture commencée avant la coupure ne s'annule jamais : lu ICI, avant que fin_machine relancé
# par l'onstart n'écrive sa nouvelle ligne « armée » dans fin.log
try:
    with open(path('fin', 'fin.log')) as f:
        jalons = [l for l in f if 'armée' in l or 'fin : fin :' in l or 'relancée après un arrêt' in l]
    cloture_commencee = bool(jalons) and 'fin : fin :' in jalons[-1]
except OSError:
    cloture_commencee = False
if reutilise:
    decision, raison = 'fermer', 'identifiant de démarrage réutilisé'
elif pid_non_ecartes or (onstart and os.path.exists(path('reprise', 'pid-non-ecartes-' + onstart))):
    decision, raison = 'fermer', 'pid périmés non écartés'
elif lancement_absent:
    decision, raison = 'fermer', 'préparation interrompue avant le lancement'
elif any(os.path.exists(path(*x.split('/'))) for x in ('seance/FIN', 'fin/demande-fin', 'fin/archive.json', 'fin/arretee', 'fin/conservee')):
    decision, raison = 'aucune', 'séance déjà finie'
elif cloture_commencee:
    decision, raison = 'aucune', 'clôture commencée avant la coupure'
elif registre_invalide:
    decision, raison = 'fermer', 'registre des relances illisible'
elif regles_invalides:
    decision, raison = 'fermer', 'règles illisibles'
elif battement is None or trou_uptime is None:
    decision, raison = 'fermer', 'durée de la coupure non prouvable'
elif not boot_id or not boot_battement or boot_id != boot_battement:
    decision, raison = 'fermer', 'hôte redémarré ou non prouvé'
elif trou_mur < 0 or trou > 7 * 86400 or (trou_uptime is not None and abs(trou_mur - trou_uptime) > 120):
    decision, raison = 'fermer', 'horloge incohérente'
elif trou > regles['REPRISE_BORNE_MIN'] * 60:
    decision, raison = 'fermer', 'trou trop long'
elif n >= regles['REPRISE_MAX_RELANCES']:
    decision, raison = 'fermer', 'relances épuisées'
# Les pid sont écartés avant fin_machine ; seule une demande de fin ou son échéance peut alors le déclencher.
# Les décisions de clôture excluent la relance, et les marges séparent la relance de l'échéance.
elif not math.isfinite(fin) or t >= fin - 900:
    decision, raison = 'fermer', 'échéance proche ou illisible'
else:
    decision, raison = 'relancer', 'reprise possible'
if decision == 'aucune':
    # la séance était finie ou sa clôture commencée : fin_machine (relancé juste après) doit finir TOUT DE SUITE (archive,
    # preuve, destruction ou arrêt), pas attendre l'échéance avec une séance qui ne tourne plus (les pid sont écartés)
    for nom in ('seance/FIN', 'fin/demande-fin'):
        with open(path(*nom.split('/')), 'a'): pass
if decision == 'fermer':
    with open(path('seance', 'coupure-sans-relance.txt'), 'w') as f: f.write(raison + '\n')
    gardee = path('seance', 'atelier', 'gardee')
    bilan = os.path.join(gardee, 'bilan.txt')
    if os.path.isdir(gardee) and not os.path.exists(bilan) and not os.path.exists(os.path.join(gardee, 'garde', 'calme', 'VALIDE')):
        with open(bilan, 'w') as f: f.write('LFM2 gardé : invalide, calme interrompu sans relance (' + raison + ')\n')
    for nom in ('seance/FIN', 'fin/demande-fin'):
        with open(path(*nom.split('/')), 'a'): pass
objet = {'heure_systeme': time.strftime('%Y-%m-%dT%H:%M:%S%z', time.localtime(t)), 'uptime_s': uptime, 't': t, 'demarrage': numero, 'trou_s': trou, 'trou_mur_s': trou_mur, 'trou_uptime_s': trou_uptime, 'decision': decision, 'raison': raison, 'relances_avant': n, 'dernieres_lignes': dernieres}
for p in (path('reprise', 'decisions.jsonl'), path('seance', 'coupures.jsonl')): ajouter(p, objet)
with open(path('seance', 'seance.log'), 'a') as f:
    f.write(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t)) + ' séance : COUPURE : ' + decision + ' (' + raison + ')\n')
# Publication en dernier : une interruption avant ce point ne peut autoriser la relance.
if onstart:
    cible = path('reprise', 'decision-' + onstart + ('-reutilise-' + str(time.time_ns()) if reutilise else '') + '.json')
    temporaire = cible + '.tmp'
    with open(temporaire, 'w') as f: json.dump(objet, f, ensure_ascii=False)
    os.replace(temporaire, cible)
PY
    ;;
  relancer)
    fin_vivante() {
      p=$(cat "$W/fin/pid" 2>/dev/null || true)
      [ -n "$p" ] && kill -0 "$p" 2>/dev/null && { { tr '\0' ' ' < "/proc/$p/cmdline"; } 2>/dev/null || ps -o command= -p "$p" 2>/dev/null; } | grep -q fin_machine
    }
    fermer_relance() {
      python3 - "$W" "$1" <<'PY'
import json, os, sys, time
w, raison = sys.argv[1:]
def p(n): return os.path.join(w, n)
try:
    with open(p('reprise/demarrages.jsonl')) as f: numero = json.loads(f.read().splitlines()[-1])['demarrage']
except (OSError, ValueError, KeyError, IndexError): numero = None
try:
    with open(p('seance/seance.log')) as f: dernieres = f.read().splitlines()[-3:]
except OSError: dernieres = []
t = time.time()
objet = {'t': t, 'demarrage': numero, 'trou_s': None, 'decision': 'fermer', 'raison': raison, 'relances_avant': None, 'dernieres_lignes': dernieres}
ligne = json.dumps(objet, ensure_ascii=False) + '\n'
for nom in ('reprise/decisions.jsonl', 'seance/reprise/decisions.jsonl', 'seance/coupures.jsonl'):
    with open(p(nom), 'a') as f: f.write(ligne)
with open(p('seance/seance.log'), 'a') as f:
    f.write(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t)) + ' séance : COUPURE : fermer (' + raison + ')\n')
with open(p('seance/coupure-sans-relance.txt'), 'w') as f: f.write(raison + '\n')
for nom in ('seance/FIN', 'fin/demande-fin'):
    with open(p(nom), 'a'): pass
PY
      if ! fin_vivante && [ -f "$W/fin/fin_machine.sh" ] && [ -f "$W/fin/echeance" ]; then
        FIN_ABSOLUE_EPOCH=$(cat "$W/fin/echeance") W="$W" setsid nohup bash "$W/fin/fin_machine.sh" > "$W/fin/onstart.log" 2>&1 < /dev/null &
      fi
    }
    if [ -n "${REPRISE_ONSTART:-}" ]; then
      decision_json="$R/decision-$REPRISE_ONSTART.json"
      decision=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); n=json.loads(open(sys.argv[2]).read().splitlines()[-1]); assert d["decision"] in ("relancer", "fermer", "aucune"); assert isinstance(d["demarrage"], int) and d["demarrage"] == n["demarrage"]; print(d["decision"])' "$decision_json" "$R/demarrages.jsonl" 2>/dev/null)
    else
      decision_json=""
      decision=$(python3 -c 'import json,sys; d=json.loads(open(sys.argv[1]).read().splitlines()[-1]); n=json.loads(open(sys.argv[2]).read().splitlines()[-1]); assert d["demarrage"] == n["demarrage"]; print(d["decision"])' "$R/decisions.jsonl" "$R/demarrages.jsonl" 2>/dev/null)
    fi
    [ -n "$decision" ] || {
      # Si demarrage a échoué avant l'écartement, ne jamais laisser les anciens PID à fin_machine.
      python3 - "$W" <<'PY'
import json, os, sys
w = sys.argv[1]
try:
    with open(os.path.join(w, 'reprise/demarrages.jsonl')) as f: n = json.loads(f.read().splitlines()[-1])['demarrage']
except (OSError, ValueError, KeyError, IndexError): n = 'inconnu'
for nom in ('seance.pid', 'collecte.pid', 'routeur.pid', 'vllm.pid', 'mcp.pid', 'nv-hostengine.pid', 'venv-lc.pid', 'seance/etapes/candidats.pid', 'reprise/battement.pid'):
    p = os.path.join(w, nom)
    if os.path.exists(p): os.replace(p, p + '.avant-coupure-' + str(n))
PY
      fermer_relance 'démarrage sans décision'; exit 0
    }
    [ "$decision" = relancer ] || exit 0
    if [ -n "$decision_json" ]; then
      numero=$(python3 -c 'import json,sys; print(int(json.load(open(sys.argv[1]))["demarrage"]))' "$decision_json" 2>/dev/null) || exit 1
    else
      numero=$(python3 -c 'import json,sys; print(int(json.loads(open(sys.argv[1]).read().splitlines()[-1])["demarrage"]))' "$R/decisions.jsonl" 2>/dev/null) || exit 1
    fi
    dernier=$(python3 -c 'import json,sys; print(int(json.loads(open(sys.argv[1]).read().splitlines()[-1])["demarrage"]))' "$R/demarrages.jsonl" 2>/dev/null) || exit 0
    [ "$numero" = "$dernier" ] || exit 0
    mkdir "$R/relance-$numero" 2>/dev/null || exit 0
    i=0
    while [ "$i" -lt 30 ]; do
      if fin_vivante; then break; fi
      sleep 1; i=$((i + 1))
    done
    [ "$i" -lt 30 ] || { rmdir "$R/relance-$numero"; fermer_relance 'fin_machine absent'; exit 1; }
    ligne=$(python3 -c 'import json,sys,time; print(json.dumps({"t":time.time(),"decision":"relancer","demarrage":int(sys.argv[1])}))' "$numero")
    printf '%s\n' "$ligne" | tee -a "$R/relances.jsonl" >> "$W/seance/reprise/relances.jsonl"
    # Sans pid périmé, fin_machine ne démarre que sur demande de fin ou à son échéance : garder une marge.
    if [ -e "$W/fin/demande-fin" ] || [ -e "$W/seance/FIN" ] || [ -e "$W/fin/archive.json" ] || ! python3 -c 'import json,math,sys,time; f=float(json.load(open(sys.argv[1]))["fin_seance"]); sys.exit(0 if math.isfinite(f) and time.time() < f - 600 else 1)' "$W/seance/echeance.json" 2>/dev/null; then
      fermer_relance 'refus tardif'; exit 0
    fi
    export REPRISE_RELANCE="$numero"
    bash "$R/lancement.sh" > >(tee -a "$W/seance/reprise/relance-$numero.log") 2>&1; code=$?
    ligne=$(python3 -c 'import json,sys,time; print(json.dumps({"t":time.time(),"resultat":int(sys.argv[2]),"demarrage":int(sys.argv[1])}))' "$numero" "$code")
    printf '%s\n' "$ligne" | tee -a "$R/relances.jsonl" >> "$W/seance/reprise/relances.jsonl"
    printf 'résultat de la relance : %s\n' "$code" | tee -a "$W/seance/reprise/relance-$numero.log"
    exit "$code"
    ;;
  *) echo "usage : $0 demarrage|relancer" >&2; exit 2 ;;
esac
