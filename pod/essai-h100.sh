#!/usr/bin/env bash
# Essai rapide sur H100, côté machine louée (page de dépense : pod/page-depense-essai-h100.md).
# Lancé et suivi depuis le Mac par pod/essai-h100-mac.sh ; peut aussi se lancer à la main :
#   setsid nohup bash /workspace/agent-sous-charge/pod/essai-h100.sh > /workspace/seance.log 2>&1 &
#
# Ordre (charge/pod/SEANCE.md, partie B) : installation, manifeste (arrêt si la machine n'est pas la bonne),
# minuterie (2 h, 15 min sans requête), serveur MCP du banc d'E1, poids des modèles ; puis pour chaque modèle,
# l'un après l'autre : service vLLM (arguments épinglés de servir-modele.sh / servir-gemma.sh, plus
# --enable-prompt-tokens-details), moteur d'attention relevé, santé de la machine (3 min de vllm bench serve),
# 20 conversations de développement au calme à 2 à la fois avec le robot IA (palier zéro, réussite par scénario,
# coût réel des robots). Enfin le fichier FIN, que le Mac attend pour la copie finale vérifiée.
#
# Reprise : chaque étape faite laisse $SEANCE/etapes/<étape>.fait ; relancer le script saute ce qui est fait.
# Un modèle qui échoue (service qui ne démarre pas…) est noté <modèle>.echec et la séance passe au suivant.
#
# Répétition à sec sur le Mac : pod/essai-h100-a-sec.sh (A_SEC=1 : faux vllm, faux nvidia-smi, minuterie simulée).
set -uo pipefail

ICI="$(cd "$(dirname "$0")" && pwd)"
DEPOT="$(cd "$ICI/.." && pwd)"
W="${W:-/workspace}"
SEANCE="${SEANCE:-$W/seance}"
ETAPES="$SEANCE/etapes"
VTAU="${VTAU:-$W/venv-tau}"
MODELES="${MODELES:-mistral gemma}"
DUREE_MAX_MIN="${DUREE_MAX_MIN:-120}"
N_CALME="${N_CALME:-20}"
CONCURRENCE="${CONCURRENCE:-2}"
ROBOT="${ROBOT:-ia}"                    # ia ; à sec : scripte, avec ROBOTS_IA conversations en robot IA
ROBOTS_IA="${ROBOTS_IA:-0}"
CARTE="${CARTE:-nvidia-smi}"
BENCH_S="${BENCH_S:-180}"
PORT_VLLM=8000
PORT_MCP=8765
A_SEC="${A_SEC:-0}"
# Enquête et répétitions sur une petite machine : MODELE_TEST remplace les deux modèles par un petit dépôt (téléchargé
# seulement) ; ARRET_APRES=poids s'arrête après les téléchargements ; MANIFESTE_BLOQUANT=0 note le manifeste sans
# arrêter la séance (jamais pour une vraie séance).
MODELE_TEST="${MODELE_TEST:-}"
ARRET_APRES="${ARRET_APRES:-}"
MANIFESTE_BLOQUANT="${MANIFESTE_BLOQUANT:-1}"
[ -n "$MODELE_TEST" ] && MODELES=test
# Après FIN, la machine attend la copie finale du Mac (fichier COPIE_OK) en restant active, au plus ce délai :
# sans cela, la minuterie la supprimait 15 min après la fin du script, avant la copie (incident du 09/11).
ATTENTE_COPIE_MIN="${ATTENTE_COPIE_MIN:-20}"
export FICHIER_ACTIVITE="${FICHIER_ACTIVITE:-$W/activite}"
mkdir -p "$ETAPES"
rm -f "$SEANCE/FIN" "$SEANCE/COPIE_OK"

NOM_SEANCE="${NOM_SEANCE:-essai}"
# shellcheck source=seance-commune.sh
source "$ICI/seance-commune.sh"


# ------------------------------------------------------------------------------------------- 6. chaque modèle
[ "$ARRET_APRES" = "poids" ] && journal "arrêt demandé après les téléchargements (ARRET_APRES=poids)"
for m in $([ "$ARRET_APRES" = "poids" ] || echo "$MODELES"); do
  fait "$m" && { journal "$m : déjà fait"; continue; }
  fait "poids-$m" || { echouer "$m" "poids absents"; continue; }
  D="$SEANCE/$m"; mkdir -p "$D"
  journal "$m : service vLLM"
  actif
  VLLM_LOG="$D/vllm.log" detache nohup bash "$(script_service "$m")" --enable-prompt-tokens-details > "$D/service.log" 2>&1 &
  service=$!
  echo "$service" > "$W/vllm.pid"
  pret=0
  for _ in $(seq 480); do   # 40 min au plus : téléchargement déjà fait, compilation et graphes CUDA
    curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null && { pret=1; break; }
    kill -0 "$service" 2>/dev/null || break
    actif; sleep 5
  done
  if [ "$pret" != "1" ]; then
    echouer "$m" "le service ne démarre pas (voir $D/vllm.log et service.log)"
    tuer_arbre "$service"; continue
  fi
  ID=$(curl -s "http://127.0.0.1:$PORT_VLLM/v1/models" | "$VTAU/bin/python" -c "import json,sys; print(json.load(sys.stdin)['data'][0]['id'])")
  journal "$m : servi sous le nom $ID"

  # Moteur d'attention choisi par vLLM (ligne du journal de démarrage).
  grep -iE "attention backend|using [a-z_]+ backend|attn_backend|backend for attention" "$D/vllm.log" | head -5 > "$D/attention.txt"
  journal "$m : moteur d'attention : $(head -1 "$D/attention.txt" | cut -c1-200)"

  # Santé de la machine : 3 minutes de vllm bench serve, profil fixe (I15). Référence fixée à cette première séance.
  if ! fait "$m-sante"; then
    actif
    if timeout $((BENCH_S + 300)) "$W/venv/bin/vllm" bench serve --backend openai-chat \
         --base-url "http://127.0.0.1:$PORT_VLLM" --endpoint /v1/chat/completions --model "$ID" \
         --dataset-name random --random-input-len 3000 --random-output-len 200 \
         --request-rate 2 --num-prompts $((BENCH_S * 2)) --seed 0 \
         --save-result --result-dir "$D" --result-filename sante.json > "$D/sante.log" 2>&1; then
      marquer "$m-sante"
    else
      echouer "$m-sante" "vllm bench serve (voir sante.log) ; la séance continue"
    fi
  fi

  # Palier zéro et qualité au calme : 20 conversations de développement, 2 à la fois, robot IA.
  if ! fait "$m-calme"; then
    actif
    MAXT=$(py -c "from mcp_banque.banque.agent import MAX_TOKENS; print(MAX_TOKENS)")
    ARGS_C=(--banc e1 --url "http://127.0.0.1:$PORT_VLLM" --modele "$ID" --n "$N_CALME" --concurrence "$CONCURRENCE"
            --partie dev --robot "$ROBOT" --robots-ia "$ROBOTS_IA" --max-tokens "$MAXT" --carte "$CARTE" --traces non
            --sortie "$D/calme")
    if BANQUE_MCP_URL="http://127.0.0.1:$PORT_MCP/mcp" py -m charge.calme "${ARGS_C[@]}" > "$D/calme.log" 2>&1; then
      marquer "$m-calme"
      journal "$m : $("$VTAU/bin/python" -c "
import json; r=json.load(open('$D/calme/rapport-calme.json'))
print('palier zéro', 'tenu' if r['palier_zero']['tenu'] else 'RATÉ', 'tour p95', r['palier_zero']['tour_p95_s'], 's ; réussite',
      r['reussite']['total'], r['reussite']['par_scenario'], '; robots', r['robots_ia']['cout_par_conversation_usd'], '\$/conversation')")"
    else
      echouer "$m-calme" "charge.calme (voir calme.log)"
    fi
  fi

  journal "$m : arrêt du service"
  tuer_arbre "$service"
  for _ in $(seq 60); do curl -sf "http://127.0.0.1:$PORT_VLLM/health" > /dev/null || break; sleep 1; done
  if fait "$m-calme"; then marquer "$m"; else echouer "$m" "calme non fait"; fi
done

# ------------------------------------------------------------------------------------------- 7. fin
py - "$SEANCE" $MODELES > "$SEANCE/resume.json" <<'EOF'
import json, os, sys
seance, modeles = sys.argv[1], sys.argv[2:]
r = {"manifeste": json.load(open(os.path.join(seance, "manifeste.json"))) if os.path.exists(os.path.join(seance, "manifeste.json")) else None}
for m in modeles:
    d = os.path.join(seance, m)
    c = os.path.join(d, "calme", "rapport-calme.json")
    s = os.path.join(d, "sante.json")
    a = os.path.join(d, "attention.txt")
    r[m] = {"fait": os.path.exists(os.path.join(seance, "etapes", f"{m}.fait")),
            "calme": json.load(open(c)) if os.path.exists(c) else None,
            "sante": {k: v for k, v in json.load(open(s)).items() if not isinstance(v, list)} if os.path.exists(s) else None,
            "attention": open(a).read().strip() if os.path.exists(a) else None}
print(json.dumps(r, ensure_ascii=False, indent=1))
EOF
terminer_seance "résumé dans $SEANCE/resume.json"
