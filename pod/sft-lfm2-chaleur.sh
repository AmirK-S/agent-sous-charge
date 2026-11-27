#!/usr/bin/env bash
# Le test de chaleur (phase 1 de la location 1 du 22/11 ; règle du 19/11 : un hôte mal refroidi a coûté 1,4 $), versé au
# dépôt depuis le scratchpad de l'orchestrateur : sur la machine LOUÉE, AVANT toute installation (aucun journal à perdre),
# 200 s de produit matriciel BF16 8192² en charge pleine, nvidia-smi toutes les 10 s. Tout est borné (ssh 20 s pour se
# connecter, 330 s au total).
#   bash pod/sft-lfm2-chaleur.sh <fichier de la location> [sortie]
# Code 0 : saine (après la première minute : température ≤ 75 °C, mémoire ≤ 85 °C, puissance médiane ≥ 600 W, aucune
# raison de ralentissement autre que le plafond logiciel de puissance 0x4 ou le repos 0x1) ; 1 : non saine (la machine
# est à détruire et la location à refaire avec --exclure-machines <machine_id>) ; 2 : test impossible (rien n'est jugé).
#   bash pod/sft-lfm2-chaleur.sh --juger <sortie>   # le jugement seul, sur une sortie déjà écrite (tests)
set -uo pipefail
if [ "${1:-}" = --juger ]; then OUT="${2:?sortie}"; c=0
else
L="${1:?fichier de la location}"; OUT="${2:-${L%.json}-chaleur.txt}"
case "$OUT" in "$HOME/Desktop"*) echo "refus : pas de journal sur le Bureau"; exit 2 ;; esac
lire() { python3 -c "import json, sys; print(json.load(open(sys.argv[1])).get(sys.argv[2]) or '')" "$L" "$1"; }
H=$(lire hote); P=$(lire port_ssh); K=$(lire cle_ssh); K="${K:-$HOME/.ssh/runpod_ed25519}"
[ -n "$H" ] && [ -n "$P" ] || { echo "chaleur : hôte ou port absent du fichier de la location"; exit 2; }
timeout -k 10 330 ssh -o StrictHostKeyChecking=no -o ConnectTimeout=20 -o ServerAliveInterval=15 -i "$K" -p "$P" "$H" 'bash -s' > "$OUT" 2>&1 <<'DIST'
/opt/venv/bin/python - <<'PY' &
import torch, time
a = torch.randn(8192, 8192, device="cuda", dtype=torch.bfloat16); b = torch.randn_like(a)
t = time.time()
while time.time() - t < 200:
    for _ in range(50):
        c = a @ b
    torch.cuda.synchronize()
PY
sleep 15
for i in $(seq 1 19); do echo "MESURE $(timeout 15 nvidia-smi --query-gpu=temperature.gpu,temperature.memory,clocks.sm,power.draw,clocks_event_reasons.active --format=csv,noheader,nounits)"; sleep 10; done
wait
DIST
c=$?
fi
python3 - "$OUT" "$c" <<'PY'
import statistics, sys
out, c = sys.argv[1], int(sys.argv[2])
m = []
for l in open(out, errors="replace"):
    if l.startswith("MESURE "):
        x = [v.strip() for v in l[7:].split(",")]
        try:
            m.append((float(x[0]), float(x[1]) if x[1] not in ("N/A", "") else 0.0, float(x[2]), float(x[3]), int(x[4], 16)))
        except (ValueError, IndexError):
            pass
if len(m) < 10:
    print(f"chaleur : TEST IMPOSSIBLE ({len(m)} mesures, ssh code {c}) : rien n'est jugé"); sys.exit(2)
apres = m[5:]   # après la première minute de charge
t, tm, p = max(x[0] for x in apres), max(x[1] for x in apres), statistics.median(x[3] for x in apres)
raisons = sorted({x[4] for x in apres} - {0, 0x1, 0x4})
sain = t <= 75 and tm <= 85 and p >= 600 and not raisons
print(f"chaleur : {'SAINE' if sain else 'NON SAINE'} : {t:.0f} °C au plus, mémoire {tm:.0f} °C, {p:.0f} W médians, "
      f"SM {statistics.median(x[2] for x in apres):.0f} MHz, raisons {[hex(r) for r in raisons] or 'aucune hors 0x4'} ({len(m)} mesures)")
sys.exit(0 if sain else 1)
PY
