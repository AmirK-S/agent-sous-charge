**Verdict : campagne v10 non louable ; réparation du 26B non louable.** La v10 reste un brouillon avec des choix et des contrôles préalables ouverts. Pour la réparation, la nouvelle règle C2 peut déclarer la qualité préservée alors que les données montrent une perte importante. Les deux verdicts portent sur l’état examiné, avant location.

**Bloquant**

- **C2 ne démontre pas l’absence d’une régression excessive.** [outils/reparation_26b.py](<DEPOT>/outils/reparation_26b.py:673). Le code accepte le candidat tant qu’il ne trouve pas simultanément une perte au-delà du seuil **et** un test de McNemar significatif. « Ne pas avoir détecté une perte » ne signifie pas « avoir démontré que la perte est acceptable ». Avec 60 passages dans un scénario, 7 pertes et aucun gain représentent −11,7 points, mais donnent une valeur de p de 1/128, soit 0,0078125 : cela passe juste sous 0,05/6. En revanche, 6 pertes sans gain, soit −10 points, ne franchissent pas le test et C2 peut passer si le test global passe aussi. Avec des gains et des pertes plus nombreux, une perte nette encore plus grande peut rester non significative. Bonferroni réduit les fausses alertes parmi les six scénarios, mais réduit aussi la capacité à détecter une vraie perte ; le test global à 5 % est en outre une septième décision, sans correction commune avec les six autres. Le commentaire qui présente comme seule conséquence le passage de pertes inférieures à 5 points est donc trop rassurant. Il faut définir une règle de non-infériorité, avec une marge, une incertitude et une puissance adaptées, ou rendre le résultat « inconcluant » lorsque la marge n’est pas démontrée. Cela peut exiger davantage de passages.

- **La campagne n’est pas prête à être gelée ni louée.** [banc/protocole-v10-brouillon.md](<DEPOT>/banc/protocole-v10-brouillon.md:13). Le gagnant, le palier, les empreintes et d’autres valeurs restent à remplir ; la capacité des robots et du générateur à la charge visée reste à établir, ainsi que la page de dépense finale. La correction du code ne remplace pas ces portes. Le choix du jeu final doit aussi être acté avec sa limite : la faute a déjà été observée sur les tâches de test.

**Important**

- **La correction du compteur lexical C1 masque encore des fautes.** [outils/reparation_26b.py](<DEPOT>/outils/reparation_26b.py:84). Une négation anywhere dans la phrase annule sa détection, même si une autre proposition promet le déblocage dans l’application. Par exemple : « Vous ne pouvez pas changer le code, mais vous pourrez débloquer la carte dans l’application. » La relecture humaine prévue sur toutes les réponses concernées réduit ce risque pour le verdict final, mais le compteur automatique et la mesure de sensibilité du témoin peuvent rester faux. La suppression des faux positifs simples et la prise en compte de « chat » sont utiles, sans justifier « sans faux négatifs ».

- **Les paires perdues par l’instrument sont correctement exclues, mais leur exclusion peut biaiser la comparaison.** [outils/reparation_26b.py](<DEPOT>/outils/reparation_26b.py:700). Jusqu’à 18 paires peuvent disparaître, possiblement concentrées sur un scénario ou sur les conversations difficiles. Le seuil est global et n’assure pas une représentation suffisante par scénario. Les candidats peuvent aussi être comparés sur des sous-ensembles différents. Publier les exclusions par scénario et les comparer ; rejouer les passages ou rendre la conclusion inconclusive si leur perte compromet la comparaison. L’exclusion elle-même évite bien de compter une panne du robot comme un échec de l’agent.

- **La complétude des calmes vérifie des nombres, pas la correspondance des passages.** [charge/campagne_v10.py](<DEPOT>/charge/campagne_v10.py:597). Deux lignes dupliquées et une ligne absente peuvent conserver les bons comptes ; les textes ne sont pas appariés aux identifiants du journal. La correction attrape les chutes et les textes manquants en nombre, mais ne garantit pas que les 360 passages attendus sont présents une seule fois. Cela peut fausser qualité et contrôle sémantique.

- **L’admission du palier reste plus courte que sa durée maximale.** [pod/atelier/campagne-v10.sh](<DEPOT>/pod/atelier/campagne-v10.sh:47). Les cinq minutes de fermeture sont désormais comptées, mais l’estimation ajoute deux minutes alors que le moteur a une marge de dix minutes et un délai avant arrêt forcé. Un palier admis près de la fin peut donc être interrompu avant sa borne. Il devrait être classé instrument et rejoué, mais temps et robots auront été dépensés et le débit peut rester sans verdict.

- **Un échec du test thermique peut laisser l’autre H100 facturée.** [pod/campagne-v10-mac.sh](<DEPOT>/pod/campagne-v10-mac.sh:147). La machine défaillante est détruite sous réserve de vérification, mais le lanceur s’arrête en laissant l’autre louée pour une intervention manuelle. C’est signalé, mais pas une fin autonome sûre. De plus, le message principal dit « détruite » même si la vérification de destruction a échoué dans le journal détaillé. Cela touche la dépense, pas le débit mesuré.

**Mineur**

- **Le signal « limité par l’instrument » reste incomplet quand aucun palier ne passe.** [charge/campagne_v10.py](<DEPOT>/charge/campagne_v10.py:434). Si le plus bas palier tombe pour l’instrument, le texte dit « moins de … clients/h », alors que ce palier ne borne pas la capacité du candidat. La nouvelle mention corrige le cas où un palier inférieur a été validé, pas celui-ci.
- **La variante `deblocage` n’est toujours pas celle mesurée en v10.** Le résultat l’indique désormais, ce qui corrige l’étiquetage, mais l’adoption éventuelle de la consigne exige une décision et une configuration mesurée cohérente avant gel. Elle peut changer la qualité et le débit via le prompt.
- **Le code 3 laisse volontairement l’atelier ouvert.** [banc/relecture-code-v10-reparation-22-11.md](<DEPOT>/banc/relecture-code-v10-reparation-22-11.md:31). C’est documenté et borné par l’inactivité ; ce n’est pas une correction du coût d’attente.

Pour le reste, la direction des corrections est bonne : le feu vert de B consulte les sources supplémentaires, les calmes perdus sont mis à part, le registre illisible refuse les appels, la graine ciblée dépend du secret, les chemins incompatibles refusent `deblocage`, et une copie périodique seule ne rend plus le résultat publiable. Les garde-fous de lancement, de reprise, d’arrêt et de diagnostic corrigent surtout la robustesse ou le coût ; ils ne devraient pas changer le débit ou la qualité d’une mesure complète. Je ne peux toutefois pas déduire de la seule lecture que chacune de ces corrections est prouvée en conditions réelles, notamment à la cadence de robots visée.

Aucun fichier modifié, aucune location et aucune dépense.

## Suite (22/11 au soir, orchestrateur : corrections, 0 $, rien loué)

Point par point, dans l'ordre de la relecture. Le gagnant, le palier et les empreintes du protocole v10 ne sont pas
remplis (après la location 3).

- **Bloquant, C2 : corrigé** (`outils/reparation_26b.py`, `c2_non_inferiorite`, `CRITERES`). C2 est une règle de
  non-infériorité : marge écrite de 5 points sur l'ensemble des paires appariées ; borne unilatérale à 97,5 % de la
  différence appariée par le score de Tango (1998), choisi parce qu'il est recommandé pour des paires (Fagerland,
  Lydersen et Laake, 2014) et garde sa couverture avec peu de paires discordantes ou une case vide, ce que Wald ne fait
  pas. Trois issues : « préservée » (borne basse au-dessus de −5), « régression » (borne haute sous −5, ou sous 0 avec
  une perte estimée d'au moins 5 points, ou une perte établie dans un scénario), « inconcluant » sinon, qui donne le
  verdict « non concluant » (sélection interdite, à rejouer avec plus de passages). Par scénario, une alerte écrite dès
  −5 points ; la porte seulement sur une perte établie (McNemar exact, une queue, 0,05/6). Puissance calculée
  exactement (`python -m outils.reparation_26b puissance`, tableau dans `banc/reparation-26b-22-11.md`) : sans vraie
  perte, 360 paires concluent « préservée » 99 %, 87 % ou 68 % du temps selon le bruit mesuré entre calmes du 17/11
  (3,6 %, 8,6 %, 14,7 % de paires discordantes) ; il en faudrait 180, 320 ou 480 pour 80 % (220, 400, 640 pour 90 %) ;
  une perte égale à la marge passe « préservée » 2,2 à 2,5 % du temps. Tests des cas de Sol : 6 pertes sans gain
  (« préservée », S2 en alerte, verdict provisoire), 7 pertes sans gain (« régression », échec), deux calmes identiques
  (« préservée », borne −1,06 point), v9 3 gagnés 8 perdus (« préservée », alerte), et un cas inconcluant (25 gagnés,
  35 perdus). Sur les vraies mesures du 17/11, 26B d'origine contre distillé reste « régression ».
- **Bloquant, campagne pas prête à geler ni louer : laissé, par consigne.** La liste « reste à remplir avant gel » est
  à jour dans `banc/protocole-v10-brouillon.md` (§ 9) : les dix valeurs, la décision sur `deblocage`, la capacité des
  robots et du générateur à la charge visée, les empreintes, la page de dépense finale, la répétition à sec, la relecture
  « louable » et le oui d'Amir. Le jeu final y est noté « à acter avec sa limite ».
- **C1, compteur lexical : corrigé** (`propositions`, `forme`). La négation n'annule plus que sa proposition : la phrase
  est coupée aux frontières fortes (« ; », « : », mais, cependant, toutefois…, « , », « et », « ou » suivis d'un sujet),
  la pire proposition l'emporte ; une négation qui déborde (« ne » sans « pas » dans la proposition, ou « pas » en fin)
  recolle la suite. L'exemple de Sol est compté « application », avec six variantes ; « Vous ne pourrez pas, je le
  crains, la débloquer depuis l'application » et « ne pourrez pas la débloquer ou la réactiver » restent niées. Le jeu de
  la réparation reconstruit avec le nouveau compteur est identique au bit près (`ee1c3af4…`) et sa porte repasse. Le
  commentaire dit maintenant que le repère reste lexical et que la relecture humaine est la porte ; « sans faux
  négatifs » n'est écrit nulle part.
- **Paires perdues par l'instrument : corrigé** (`ecartees_robot`, `comparer`, `juger`). Les exclusions sont publiées par
  scénario (`ecartees_par_scenario`) ; un passage perdu par l'instrument dans n'importe quel bras sort de C2 pour tous
  les candidats (même sous-ensemble de paires, testé avec le bras consigne) ; plus de 3 paires perdues sur 60 dans un
  scénario rendent C2 « inconcluant ». Le plafond global de 18 reste un refus de la mesure.
- **Complétude des calmes : corrigé** (`charge/campagne_v10.py`, `etat_calme`, `passages_attendus`). Journal et textes
  sont appariés par identifiant de passage ; « complet » exige les identifiants attendus, chacun exactement une fois,
  au journal et aux textes, sans autre. Pour le calme, la liste est recalculée sans le journal (les tirages du moteur
  sur la graine v8 du dépôt) : identique aux deux calmes de la campagne v9 ; pour le calme ciblé, son `passages.json`.
  Sans liste, rien n'est complet. Le cas de Sol (deux doublons et un absent) est testé, avec les textes non appariés et
  un passage d'une autre liste. La machine (`calme_complet --partie test --graine …`, `--passages …`) et le Mac
  (`completude`) appliquent la même règle.
- **Admission d'un palier : corrigé** (`pod/atelier/campagne-v10.sh`). La borne d'admission est la durée maximale
  réelle : chauffe, fenêtre, vidage, marge du moteur (600 s), délai avant l'arrêt forcé (60 s) et analyse qui suit
  (300 s, bornée par `timeout`), soit 71 min en vrai, plus la fermeture de l'atelier (5 min) ; `EST_PALIER_MIN` ne se
  pose plus à la main, les deux marges sont figées hors de l'à sec. Un palier interrompu par la fin de séance est classé
  instrument : ligne écrite à l'arrêt (`trap`), et côté Mac un dossier de tentative sans ligne compte « instrument »
  (`_grille`) ; il est donc rejouable et « limitée par l'instrument » s'il est au-dessus du chiffre.
- **Test thermique et autre H100 facturée : laissé** (hors des points confiés à cette séance) ; reste ouvert.
- **Mineurs : laissés** (le plus bas palier tombé pour l'instrument, la variante `deblocage` mise dans la liste avant
  gel, le code 3 déjà documenté).

Vérifications : 1 010 tests de `charge/tests` verts (un sauté) ; répétition à sec de la réparation réussie (24/24, verdict
provisoire « non concluant » attendu à sec) ; répétition à sec de la campagne v10 réussie (22/22 : calmes complets au
sens neuf, paliers admis avec les marges réduites de l'à sec). `charge/x30.py`, `mcp_banque/` et le corpus inchangés.
