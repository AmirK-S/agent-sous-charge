"""Le fichier de la location (pod/louer_vast.py --seance x30) lu en variables shell pour pod/x30-26b-mac.sh.

Un fichier à part et non un document en ligne dans « $( … ) » : le bash 3.2 du Mac casse ce montage (18/11, vu en vrai
dans pod/cloture-26b-mac.sh, l. 49).

  eval "$(python3 pod/atelier/lire_location.py <fichier>)"   # LOC_OK, DEBUT_F, PRIX, RESERVE, LOC_PLAFOND, LOC_SANS_ROBOTS, MACHINE
"""
import json
import shlex
import sys

m = json.load(open(sys.argv[1]))
if not m.get("fin_absolue") or m.get("detruite") or m.get("detruite_par_garde"):
    print("LOC_OK=0")
else:
    print(f"LOC_OK=1 DEBUT_F={int(m['debut_facturation'])} PRIX={shlex.quote(str(m['prix_h']))} "
          f"RESERVE={shlex.quote(str(m['reserve_trafic_usd']))} LOC_PLAFOND={shlex.quote(str(m.get('plafond_usd', '')))} "
          f"LOC_SANS_ROBOTS={1 if m.get('sans_robots') else 0} "
          f"MACHINE={shlex.quote(' '.join(['vast', str(m['id']), m['hote'], str(m['port_ssh'])]))}")

interruptible = m.get("mode") == "interruptible"
if interruptible:
 print(f"LOC_INTERRUPTIBLE={int(interruptible)} "
      f"LOC_REPRISE_BORNE_MIN={shlex.quote(str(m.get('reprise_borne_min', '')) if interruptible else '')} "
      f"LOC_REPRISE_MAX={shlex.quote(str(m.get('reprise_max_relances', '')) if interruptible else '')}")
