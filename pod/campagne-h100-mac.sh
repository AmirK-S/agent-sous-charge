#!/usr/bin/env bash
# La campagne officielle (protocole v7, § 16.5), côté Mac : deux H100 SXM sur deux hôtes Vast différents, **décalées**
# (§ 6, Fable B2) : A joue la référence puis la finale, B la finale puis la référence, en même temps. La capacité des
# robots se mesure une seule fois, sur A, contre 1,3 × (d5 de la référence + d5 de la finale) ; B ne part qu'une fois ce
# verdict lu (« suffisante ») ; s'il manque ou s'il est insuffisant, B n'est jamais lancée et se détruit (rien n'y a tourné).
# Chaque machine est suivie par pod/essai-h100-mac.sh (flux continus, copie vérifiée, minuterie, destruction vérifiée) ;
# une fois lancées, elles ne dépendent plus du Mac. Le chiffre retenu est le plus bas des deux (§ 7), le gain par machine
# (Fable I9). Un incident d'instrument sur une machine ne fait pas rejouer l'autre.
#
# La grille de la finale : celle du protocole (§ 16.4 bis, ligne « Campagne | finale »), sinon --finale grille:d1,…,dn (5 à 9 débits) ;
# sans grille, rien ne se lance.
# Avant, la graine officielle tirée au dernier moment (moins de GRAINE_AGE_MAX_H heures), son empreinte commitée :
#   python -m charge.calendrier tirer          # affiche l'empreinte ; la graine reste dans ~/.cache/agent-sous-charge/graines
#   echo "<empreinte>" > banc/graine-officielle.txt && git add banc/graine-officielle.txt && git commit -m "Empreinte de la graine officielle"
# Puis, les deux machines louées (python pod/louer_vast.py --seance campagne, deux fois, deux hôtes) :
#   bash pod/campagne-h100-mac.sh --nom campagne-h100-<date> --cle ~/.ssh/runpod_ed25519 \
#     --a "vast <id> root@<ip> <port>" --b "vast <id> root@<ip> <port>"
# Relancer la même commande reprend (chaque essai-h100-mac.sh suit la séance qui tourne déjà).
# Refus : graine absente, trop vieille, ou d'une autre empreinte que le commit ; fichiers de séance modifiés ; grille de
# la finale absente ; deux machines sur le même hôte. À sec (pod/campagne-h100-a-sec.sh) : --a-sec DOSSIER_A DOSSIER_B.
set -uo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"; DEPOT="$(cd "$ICI/.." && pwd)"
A="" B="" CLE="" A_SEC_A="" A_SEC_B="" NOM="campagne-h100-$(date +%Y%m%d-%H%M)" PERIODE=300 GRAINE_NOM=officielle FINALE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --a) A="$2"; shift ;; --b) B="$2"; shift ;; --cle) CLE="$2"; shift ;;
    --a-sec) A_SEC_A="$2"; A_SEC_B="$3"; shift 2 ;; --nom) NOM="$2"; shift ;; --periode) PERIODE="$2"; shift ;;
    --graine) GRAINE_NOM="$2"; shift ;; --finale) FINALE="$2"; shift ;;
    *) echo "option inconnue : $1"; exit 2 ;;
  esac
  shift
done
DEST_RACINE="${DEST_RACINE:-$HOME/.cache/agent-sous-charge/seances}"
dire() { echo "$(date +%H:%M:%S) campagne : $*" | tee -a "$DEST_RACINE/$NOM.log"; }
mkdir -p "$DEST_RACINE"

# ---------------------------------------------------------------- la grille de la finale (§ 16.4 bis)
if [ -z "$FINALE" ]; then   # la ligne « | Campagne | finale | … | d1 | d2 | d3 | d4 | d5 | » du protocole, si elle est remplie
  FINALE=$(python3 - "${PROTOCOLE:-$DEPOT/banc/PROTOCOLE.md}" <<'EOF2'
import re, sys
for l in open(sys.argv[1]):
    c = [x.replace("*", "").strip() for x in l.strip().strip("|").split("|")]
    if len(c) >= 7 and c[0] == "Campagne" and c[1].startswith("finale"):
        n = [x for x in c[2:] if re.fullmatch(r"\d+", x)]
        if 5 <= len(n) <= 9:
            print("grille:" + ",".join(n))
EOF2
)
  [ -n "$FINALE" ] && dire "grille de la finale lue dans le protocole (§ 16.4 bis) : $FINALE"
fi
python3 -c "
import re, sys
f = sys.argv[1]
m = re.fullmatch(r'grille:\d+(,\d+){4,8}', f)
v = list(map(int, f[7:].split(','))) if m else []
sys.exit(0 if m and v == sorted(set(v)) else 1)" "$FINALE" \
  || { dire "REFUS : pas de grille de la finale (ni dans le protocole, § 16.4 bis, ni --finale grille:d1,…,dn croissants, 5 à 9 débits ; reçu « $FINALE »)"; exit 3; }
dire "grille de la finale : $FINALE ; référence : ${DEBITS_REFERENCE:-celle du script, grille:22,25,28,30,33}"

# ---------------------------------------------------------------- la graine officielle et son empreinte commitée
GRAINES="${GRAINES_DIR:-$HOME/.cache/agent-sous-charge/graines}"
[ -f "$GRAINES/$GRAINE_NOM.json" ] || { dire "REFUS : pas de graine officielle dans $GRAINES/$GRAINE_NOM.json (python -m charge.calendrier tirer)"; exit 3; }
e=$(cd "$DEPOT" && GRAINES_DIR="$GRAINES" python3 -c "from charge import calendrier as c; print(c.empreinte(c.lire_graine('$GRAINE_NOM')))")
attendue="${EMPREINTE_ATTENDUE:-$(git -C "$DEPOT" show HEAD:banc/graine-officielle.txt 2>/dev/null | tr -d ' \n')}"
[ -n "$attendue" ] || { dire "REFUS : l'empreinte de la graine n'est pas commitée (banc/graine-officielle.txt dans HEAD)"; exit 3; }
[ "$e" = "$attendue" ] || { dire "REFUS : la graine ($e) n'est pas celle de l'empreinte commitée ($attendue)"; exit 3; }
git -C "$DEPOT" diff --quiet HEAD -- pod charge mcp_banque outils 2>/dev/null \
  || { [ -n "$A_SEC_A" ] || { dire "REFUS : des fichiers de la séance diffèrent du commit (la configuration doit être figée)"; exit 3; }; }
dire "graine officielle « $GRAINE_NOM » : empreinte $e, conforme au commit $(git -C "$DEPOT" rev-parse --short HEAD)"
# tirée au dernier moment : pas plus de GRAINE_AGE_MAX_H heures avant le lancement
age_h=$(python3 -c "import os, time; print(int((time.time() - os.path.getmtime('$GRAINES/$GRAINE_NOM.json')) // 3600))")
[ "$age_h" -le "${GRAINE_AGE_MAX_H:-48}" ] || { dire "REFUS : la graine a été tirée il y a $age_h h (au plus ${GRAINE_AGE_MAX_H:-48} h : tirée au dernier moment)"; exit 3; }

# ---------------------------------------------------------------- les deux machines, décalées
ENREG="${ENREGISTREMENT:-}"
envois=(--envoyer "$GRAINES/$GRAINE_NOM.json=graines/$GRAINE_NOM.json")
[ -n "$ENREG" ] && envois+=(--envoyer "$ENREG=seance/rejeu/conversations.jsonl")
args_machine() {   # args_machine <spec « loueur id hôte port »> <dossier à sec> : remplit ARGS
  if [ -n "$2" ]; then ARGS=(--a-sec "$2")
  else set -- $1; ARGS=(--loueur "$1" --id "$2" --hote "$3" --port-ssh "$4" ${CLE:+--cle "$CLE"}); fi
}
lancer() {   # lancer <a|b> <spec> <dossier à sec> <variables pour la machine>
  local x="$1" ARGS
  args_machine "$2" "$3"
  DEST="$DEST_RACINE" bash "$ICI/essai-h100-mac.sh" --script pod/campagne-h100.sh --nom "$NOM-$x" --periode "$PERIODE" \
    "${ARGS[@]}" "${envois[@]}" --env "$4" > "$DEST_RACINE/$NOM-$x.suivi.log" 2>&1
}
if [ -z "$A_SEC_A" ]; then
  [ -n "$A" ] && [ -n "$B" ] || { echo "il faut --a et --b (les deux machines jouent en même temps, décalées), ou --a-sec"; exit 2; }
  ha=$(echo "$A" | awk '{print $3}'); hb=$(echo "$B" | awk '{print $3}')
  [ "${ha#*@}" != "${hb#*@}" ] || { dire "REFUS : les deux machines sont sur le même hôte (${ha#*@})"; exit 3; }
fi
VARS_A="ORDRE=reference,finale CAPACITE_MESURER=1 DEBITS_FINALE=$FINALE"
VARS_B="ORDRE=finale,reference CAPACITE_MESURER=0 DEBITS_FINALE=$FINALE ${PORTS_B:-}"
dire "machine a (référence puis finale) : ${A:-$A_SEC_A}"
lancer a "$A" "$A_SEC_A" "$VARS_A" &
pa=$!
# B part quand A a jugé la capacité des robots pour la somme des deux machines (journal de A, flux continu ou copie)
verdict=""; t0=$(date +%s)
while [ -z "$verdict" ]; do
  for f in "$DEST_RACINE/$NOM-a.flux/seance/seance.log" "$DEST_RACINE/$NOM-a/seance.log"; do
    [ -f "$f" ] || continue
    if grep -q "capacité des robots (somme des deux machines, [0-9]*/min) : suffisante" "$f"; then verdict=suffisante; break; fi
    if grep -q "ARRÊT" "$f"; then verdict="arrêt de A : $(grep "ARRÊT" "$f" | tail -1 | cut -c1-200)"; break; fi
  done
  [ -n "$verdict" ] && break
  kill -0 "$pa" 2>/dev/null || { verdict="A terminée sans verdict sur la capacité"; break; }
  [ $(( $(date +%s) - t0 )) -lt $(( ${CAPACITE_ATTENTE_MIN:-60} * 60 )) ] || { verdict="pas de verdict en ${CAPACITE_ATTENTE_MIN:-60} min"; break; }
  sleep "${ATTENTE_PAS_S:-20}"
done
rb=0
if [ "$verdict" = suffisante ]; then
  dire "capacité des robots jugée suffisante par A pour la somme des deux machines : machine b (finale puis référence) : ${B:-$A_SEC_B}"
  lancer b "$B" "$A_SEC_B" "$VARS_B CAPACITE_JUGEE=machine_a:suffisante" &
  pb=$!
  wait "$pb"; rb=$?; dire "machine b terminée (code $rb)"
else
  dire "machine b NON LANCÉE : $verdict"
  rb=1
  if [ -z "$A_SEC_A" ]; then   # rien n'a tourné sur B : elle se détruit, vérifiée par l'API
    args_machine "$B" ""
    DEST="$DEST_RACINE" bash "$ICI/essai-h100-mac.sh" --nom "$NOM-b" "${ARGS[@]}" --detruire-jamais-lancee >> "$DEST_RACINE/$NOM-b.suivi.log" 2>&1 \
      && dire "machine b détruite (jamais lancée)" || dire "LA MACHINE B EXISTE PEUT-ÊTRE ENCORE : la détruire à la main ($B)"
  fi
fi
wait "$pa"; ra=$?; dire "machine a terminée (code $ra)"


# ---------------------------------------------------------------- le chiffre : le plus bas des deux (§ 7)
python3 - "$DEST_RACINE" "$NOM" <<'EOF' | tee -a "$DEST_RACINE/$NOM.log"
import json, os, sys
racine, nom = sys.argv[1:]
r = {}
for x in ("a", "b"):
    p = os.path.join(racine, f"{nom}-{x}", "resume.json")
    if not os.path.exists(p):
        r[x] = None
        continue
    m = json.load(open(p))["marches"]
    r[x] = {cle: ((m.get(cle) or {}).get("limite_tour_p95_10s") or {}).get("limite") for cle in ("m1-reference", "m2-finale")}
limites = {cle: [r[x][cle] for x in ("a", "b") if r[x] and r[x][cle] is not None] for cle in ("m1-reference", "m2-finale")}
retenu = {cle: (min(v) if len(v) == 2 else None) for cle, v in limites.items()}
# le gain par machine, puis le plus bas des deux (Fable I9) ; l'écart entre machines (10 % tolérés, annoncé d'avance)
gains = [r[x]["m2-finale"] / r[x]["m1-reference"] for x in ("a", "b") if r[x] and r[x]["m2-finale"] and r[x]["m1-reference"]]
ecarts = {cle: (round(max(v) / min(v) - 1, 4) if len(v) == 2 and min(v) else None) for cle, v in limites.items()}
out = {"machines": r, "retenu_plus_bas_des_deux": retenu, "ecart_entre_machines": ecarts,
       "gain_par_machine": [round(g, 3) for g in gains], "gain": round(min(gains), 3) if len(gains) == 2 else None,
       "note": "None : une machine n'a pas de limite interpolée pour cette configuration (voir son resume.txt)"}
json.dump(out, open(os.path.join(racine, f"{nom}-resultat.json"), "w"), ensure_ascii=False, indent=1)
print("campagne :", json.dumps(out, ensure_ascii=False))
EOF
[ "$ra" = 0 ] && [ "$rb" = 0 ]
