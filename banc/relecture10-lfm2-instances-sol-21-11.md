**Un bloquant subsiste : B3 bis n’interdit pas la destruction sur tous les chemins.**

Dans `fin_machine.sh`, l’échec ou le délai de `nvidia-smi` remonte désormais correctement : `arreter_producteurs` échoue, `IMMOBILE` reste faux, l’archive porte `destructible: false` et une preuve de copie conduit à l’arrêt. Reproduction en mémoire : `producteurs=1`.

Mais la récupération automatique contourne cette interdiction : [pod/recuperer-cloture.sh:98](<DEPOT>/pod/recuperer-cloture.sh:98) détruit par l’API après copie vérifiée, **sans consulter `destructible`**. Le chemin est automatique pour cette séance.

Le scénario dommageable reste possible : première archive prise pendant que des producteurs écrivent, arrêt conservant leurs derniers journaux, puis récupération lisant cette ancienne archive avant son remplacement au redémarrage. Son empreinte est correcte, mais elle ne contient pas les dernières écritures. Si la machine refuse ensuite de se détruire, le recours du Mac détruit quand même le disque. **Copie intègre ne signifie pas journaux complets.** Il faut que ce recours respecte l’autorisation de destruction liée à l’archive effectivement copiée.

Autre trou dans la même garantie : `command -v nvidia-smi … || return 0` assimile encore une commande absente à un inventaire vide. Reproduction : sans PID enregistré, `producteurs=0`. L’absence de l’outil doit également rendre l’inventaire non vérifiable.

**B2 bis : je retire le bloquant de la neuvième relecture.** Le code ne déclare pas la saturation sur les seules conversations non finies : avec un instrument sain, `non_finie=1` et p95 à 1 s donnent `observation_interrompue` ; à 12 s, ils donnent `sature`. Dans ce second cas, un critère de latence est effectivement raté sur les tours observés ; les conversations inachevées n’annulent pas ce constat. Avec les protections contre les sorties anormales et les coupures temporelles, je n’établis pas de mesure fausse imputable à cette décision. La formulation documentaire « non finies = saturation » est toutefois plus large que le comportement réel.

Vérifications sans écriture : fonctions réelles et recours API simulés ; syntaxe Bash valide. B4 et la course acceptée ne sont pas rouverts.

non louable