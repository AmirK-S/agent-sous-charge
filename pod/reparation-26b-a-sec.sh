#!/usr/bin/env bash
# La répétition à sec de la séance de réparation du 26B distillé (page : pod/page-depense-reparation-26b.md) : la
# répétition de l'atelier (pod/x30-26b-a-sec.sh : refus du Mac, tests de l'atelier, faux outils) avec sa partie
# pod/atelier/a-sec-reparation-26b.sh.
#   /bin/bash pod/reparation-26b-a-sec.sh       # code 0 = tout passe ; une seule répétition à la fois (verrou)
X30_A_SEC_REPARATION=1 exec /bin/bash "$(cd "$(dirname "$0")" && pwd)/x30-26b-a-sec.sh" "$@"
