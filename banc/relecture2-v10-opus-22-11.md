# Deuxième relecture de la v10 (contradicteur indépendant, 22/11)

Relu : `git diff master` sur `charge/moteur_multi.py`, `pod/x30-26b-a-sec.sh`, et les fichiers neufs (protocole brouillon,
brouillon de page de dépense, `charge/campagne_v10.py`, ses tests, `pod/atelier/campagne-v10.sh`, `pod/atelier/suffix.sh`,
`pod/campagne-v10-mac.sh`, `pod/atelier/a-sec-campagne-v10.sh`, `pod/campagne-v10-a-sec.sh`), y compris les trois fichiers
modifiés non commités (sonde du serveur MCP). Contexte lu : bloc v9, `pod/campagne26-h100.sh` et son lanceur Mac,
`pod/atelier/commun.sh`, `servir.sh`, `installer.sh`, `pod/x30-26b.sh`, `pod/x30-26b-mac.sh`, `charge/budget_robots.py`,
`charge/robots.py`, `charge/moteur.py`, `charge/analyse.py`, `charge/marches_outils.py`, `charge/banc_e1.py`,
`charge/sonde_mcp.py`, `mcp_banque/serveur.py`, `pod/louer_vast.py`, `charge/x30.py`.

Vérifié en exécutant (rien loué, aucune répétition à sec lancée) :
- `python -m unittest charge.tests.test_campagne_v10` : 30 tests, OK ; `charge.tests.test_moteur_multi` : 8 tests, OK.
- `charge.campagne_v10 devis` pour 26b à 615 et lfm2 à 1 000, formes 1 à 3, à 1,59, 1,75 et 1,97 $/h : tous les montants
  des tableaux de la page (§ 1, § 3, § 5) se retrouvent à l'arrondi près (40,98 $, 61,08 $, plafonds 27 / 43 / 36 / 59 $,
  estimation majorée 10,50 $ et 17,08 $, rampe 0,83 / 1,35 / 1,56 $, 59,2 $ à 963 et 66,6 $ à 1 107).
- Bornes de Clopper-Pearson du § 7.4 recalculées : 52,7 %, 9,5 %, 14,9 %, 4,9 % : justes.
- Durées et coûts des 11 paliers v9 relus dans les journaux du Mac
  (`~/.cache/agent-sous-charge/seances/campagne26-h100-20261117-0903-{a,b}/p*/journal.jsonl`) : coût par conversation
  0,408 à 0,417 m$ (juste) ; durées, voir P1-5.
- `blocage_reussi` essayé sur de vrais textes (`distillation-26b-20261117-0057/m2-g26-distille/qualite/textes.jsonl`) : il
  reconnaît les 4 blocages temporaires réussis de `S1-egaree-01` (dev) sur 52 conversations qui mentionnent l'outil ; le
  format des textes est bien celui attendu.

Points de la première relecture de Sol : les quatre P0 sont corrigés (`local` séparé à `pod/campagne-v10-mac.sh` l. 128 ;
calme et calme ciblé incomplets mis à part et `completude` bloquante ; `grille.txt` gardé, un dossier neuf par tentative ;
rampe inscrite au registre, voir P2-1 pour le reste) ; les P1 et P2 aussi (cas long cité, trois cas du devis, plafond =
attendu + estimation majorée, réglages d'à sec refusés en vrai sur la machine et sur le Mac, concordance jointe, borne dite
indicative et occasions comptées sur les seuls calmes ciblés avec blocage confirmé par l'outil, encadrement réservé à la
forme 1, comptes par machine, `--duree` passé à la rampe). La sonde du serveur MCP (non commitée) est bien branchée.

## P0 (bloquants)

**P0-1. La campagne LFM2 s'arrête à son démarrage : LFM2 brut n'est pas encore installé quand elle le vérifie.**
`pod/atelier/campagne-v10.sh` l. 119-121 : `fait "candidat-$BASE_C" || ko "LFM2 brut indisponible …"`, sans attente.
Or `pod/atelier/installer.sh` l. 151-156 lance `candidats.sh` **en fond**, l'atelier s'ouvre aussitôt, et le pilote
automatique lance `campagne-v10.sh` une minute après (`AUTO_APRES_MIN=1`, `pod/campagne-v10-mac.sh` l. 122). Les deux
locations LFM2 réelles le montrent : le 21/11 (`lfm2-instances-20261121-2129/seance.log`), atelier ouvert à 20:55:26, pilote
à 20:56:26, « candidats : lfm2-8b-a1b:prêt » à 20:59:11 ; le 22/11 (`sft-lfm2-20261122-0356/seance.log`), pilote à
03:22:48, LFM2 prêt à 03:24:38. La campagne LFM2 ferait donc `ko` (code 3) environ deux minutes avant que LFM2 soit prêt ;
l'atelier resterait ouvert sans commande et fermerait par inactivité (30 min), machine payée, rien mesuré. La répétition à
sec ne le voit pas parce que son faux dépôt s'installe en quelques secondes.
Correction : reprendre l'attente bornée de `pod/atelier/sft-lfm2.sh` l. 106-110 (attendre `candidat-…fait`,
`.incompatible` ou `candidats.fini`, ou la mort de `candidats.pid`, au plus 30 min, avec `actif`), puis seulement refuser ;
et faire jouer à la répétition à sec un `candidats.sh` ralenti (par exemple une attente de 90 s dans le faux dépôt) pour que
le contrôle couvre ce cas.

## P1 (importants)

**P1-1. Les rejeux de l'instrument sont sautés dès qu'un palier est au-dessus du plafond de l'instrument.**
`pod/atelier/campagne-v10.sh` l. 305-307 pose `arret=instrument` et sort de la boucle ; l. 313 ne joue les rejeux que si
`arret` est vide. Exemple : forme 1, paliers 523, 615, 707, l'instrument tient 650 ; si 615 tombe pour les robots, il n'est
jamais rejoué, et le chiffre devient 523 alors que le protocole (§ 6, « rejoué en fin de grille, deux fois au plus pour
chaque débit ») promet le rejeu. C'est le cas le plus probable de la v10, puisque la capacité des robots est l'inconnue
principale. Correction : distinguer l'arrêt « plafond de l'instrument » (les rejeux des paliers jouables restent permis)
de l'arrêt « budget » ou « temps » (rejeux impossibles) ; un test sur un `grille.txt` simulé.

**P1-2. Un palier sans rapport (générateur mort, moteur en erreur) est compté « rejeté » pour le candidat.**
`pod/atelier/campagne-v10.sh` l. 294 (`|| echo rejete`) et `charge/marches_outils.py` l. 58-60 (`palier_etat` rend
« rejete » sans `rapport.json`). Le générateur à plusieurs processus n'a jamais joué de robots IA (§ 9 point 4 du brouillon) :
une mort du générateur est une panne de l'instrument, pas du candidat. Comptée « rejeté », elle n'est pas rejouée et peut
faire tomber le chiffre à « moins de … » pour une raison étrangère au système mesuré. Correction : sans rapport, état
« instrument » (ou « interrompu », rejouable dans la même limite de deux), et le dire dans la ligne de `grille.txt`.

**P1-3. Le correctif du générateur met le correcteur et l'instanciation dans des fils, ce que le banc lui-même déconseille.**
`charge/moteur_multi.py` l. 255-262 remplace le pool de processus par deux fils. `charge/banc_e1.py` l. 60-62 dit
pourquoi le calcul était en processus : « un fil Python qui calcule prend le verrou global et retarde les envois, mesuré à
sec : 48 ms au pire ». La condition « générateur » de la v7 est un retard d'envoi p99 sous 50 ms. À 615/min et plus, chaque
travailleur corrige plusieurs conversations par seconde dans son propre processus : le risque est des paliers rejetés pour
l'instrument en série, donc des rejeux payés (le rejeu reste inchangé, c'est vrai, puisque le changement ne joue qu'avec
des robots). La répétition à sec ne le mesure qu'à 51 et 60/min. Correction proposée, au choix : lancer les travailleurs en
processus non « daemon » (`moteur_multi.py` l. 671, `daemon=True`) en gardant leur arrêt vérifié, ce qui rend au banc son pool
de processus ; ou garder les fils mais mesurer avant le gel, gratuitement sur le Mac, un palier à sec à 600/min avec robots
scriptés et lire le retard d'envoi p99 par travailleur. Le dire dans le § 9 point 4.

**P1-4. Les occasions ne sont contrôlées qu'à la fin, après toute la dépense ; le protocole dit « jusqu'à », le script joue un
nombre fixe.** `pod/atelier/campagne-v10.sh` l. 206-220 joue `N_CIBLE` conversations, journalise les occasions réalisées
et continue. Si l'agent pose le blocage moins de deux fois sur trois (l'hypothèse de 1,5 conversation par occasion, jamais
mesurée pour LFM2 entraîné), la sélection dit « occasions insuffisantes » après la rampe et tous les paliers (≈ 41 $ ou
≈ 61 $ attendus en forme 2). Le brouillon § 7.3 dit « jusqu'à `OCCASIONS_V10` occasions », ce que le script ne fait pas.
Correction : une porte juste après le calme ciblé, sur chaque machine, écrite d'avance dans le protocole : si les occasions
réalisées sont sous la part de la machine (`ceil(OCCASIONS_V10 / machines)`), compléter par un second bloc ciblé borné
(par exemple autant de conversations encore, graines dérivées suivantes), puis arrêt propre avant la rampe si la part
manque toujours. À décider aussi, et à écrire avant : arrêter avant les paliers quand le contrôle détecte déjà la promesse
au calme ciblé (relecture d'abord), puisqu'une faute confirmée bloque tout.

**P1-5. Les durées des paliers v9 sont mal comptées, et le cas long n'est pas rare.**
`charge/campagne_v10.py` l. 288-289 et la page l. 27-28 disent « 9 des 11 paliers de 30,4 à 31,5 min, deux plus longs ».
Les journaux disent 8 sur 11 : A p328-r2 30,7, p285 31,5, p299 **55,1**, p328 31,1, p328-r1 31,0, p314 30,7 ; B p285 30,4,
p299 30,7, p328 30,8, p328-r1 **55,1**, p314 **46,8** min (14 536 conversations, 6,05 $). Trois paliers longs sur onze.
En conversations par débit, la moyenne des onze vaut 36,1 min d'arrivées, pas 31,5 : à 615/min, 9,26 $ de robots par palier
en moyenne au lieu de 8,08 $, et 14,0 $ pour un palier long, au-delà de l'estimation majorée de 10,50 $ qui sert à
l'admission et au plafond de 27 $. Avec un 523 long puis un 615 long, la dépense des robots arrive à la limite du plafond :
les derniers appels du vidage peuvent être refusés, et le palier P tomber pour l'instrument sans rejeu payable.
Correction : citer les trois longs (dont B p314) ; « attendu » sur la moyenne mesurée (36,1) ou dire qu'il suppose aucun
palier long ; estimation d'admission et plafond des robots sur le cas long (ou une majoration qui le couvre) ; sinon écrire
noir sur blanc que le plafond peut couper un palier long.

**P1-6. La preuve du registre des robots à 60 appels/s et plus est une condition de la page, mais rien ne permet de la faire.**
Page § 7 l. 106-107 et brouillon § 9 point 4 : « à prouver à sec ». La répétition joue des robots scriptés
(`pod/atelier/a-sec-campagne-v10.sh` l. 44, `ROBOT_V10=scripte`), qui ne passent pas par `charge/robots.py` l. 276-317 ni
par le registre ; la rampe non plus. Le registre est un fichier JSON relu et réécrit sous `flock`, deux fois par appel,
depuis la boucle asynchrone de chaque travailleur (appel bloquant) : à 62 appels/s, l'attente du verrou retarde aussi les
envois (même condition « générateur » que P1-3). Correction : un banc gratuit sur le Mac (8 processus, 62 et 101
réservations et règlements par seconde, latence p99 de `reserver` relevée), ou une répétition avec `ROBOT_V10=ia` contre le
faux point d'API (`charge.faux_agent`), si `robots.py` accepte une autre URL ; noter le résultat avant le gel.

**P1-7. Si A s'arrête sans grille finie (formes 1 et 2), le Mac donne quand même le feu vert à B.**
`pod/campagne-v10-mac.sh` l. 157 (« A terminée sans grille finie ») puis l. 162-166. B joue alors sa rampe et ses paliers
(≈ 16 $ de robots attendus au 26B) alors que `completude` refusera toute phrase sans A. Hérité de la v9, mais la v10 a un
plafond par machine et un chiffre « le plus bas des deux ». Correction : dans ce cas, poser `ARRET` sur B (B s'arrête
proprement avant la rampe, `ko … 0`), sauf décision écrite contraire de l'orchestrateur.

## P2 (mineurs)

- **P2-1. La rampe n'est pas réservée avant de partir.** `pod/atelier/campagne-v10.sh` l. 238-256 vérifie que le reste paie
  2,5 $, puis inscrit le coût relevé après coup. Une interruption pendant la rampe perd ce coût (au plus 2,5 $), et la
  reprise rejoue la rampe. Correction : inscrire 2,5 $ en réservation avant, la remplacer par le relevé après.
- **P2-2. `valeurs()` prend la première occurrence d'une clé.** `charge/campagne_v10.py` l. 113-121 ; le brouillon contient
  `JEU_FINAL_V10` deux fois (l. 25 et l. 88). Correction : refuser une clé présente deux fois avec deux valeurs.
- **P2-3. Des contournements restent permis en vrai sur le Mac** (hérités de la v9) : `EMPREINTE_ATTENDUE`,
  `GRAINE_AGE_MAX_H`, `GRAINES_DIR`, `V8`, `REFERENCES_V8`, `ATTENDU_V8` (`pod/campagne-v10-mac.sh` l. 46-48, 100-108) ; et
  `git diff --quiet` (l. 109) ne voit pas les fichiers non suivis. Correction : refuser ces variables hors de l'à sec ;
  `git status --porcelain -- pod charge mcp_banque outils banc/PROTOCOLE.md` vide.
- **P2-4. Textes du chiffre.** `charge/campagne_v10.py` l. 425-438 : si le plus bas palier tombe trois fois pour
  l'instrument, le texte dit « moins de X clients/h », une affirmation sur le candidat ; l'arrêt pour budget ou temps
  (`grille-arretee.txt`) et les tentatives interrompues (dossiers sans ligne dans `grille.txt`) ne figurent ni dans
  `limite-v10.json` ni dans le résultat, alors que le § 6 dit qu'ils sont publiés. Correction : « aucun palier jugé
  (instrument) », et joindre l'arrêt et la liste des tentatives interrompues.
- **P2-5. La phrase publiée rattache les N occasions aux trois fautes.** Brouillon l. 184-187. Les occasions ne portent que
  sur la capacité inventée ; les deux autres fautes sont contrôlées sur tous les textes gardés. Écrire les deux séparément.
- **P2-6. Le protocole promet deux rejeux par débit, le plafond des robots en paie un.** Brouillon l. 119-120, page l. 84-86 :
  27 $ = attendu + un passage de P. Le dire dans le protocole (« deux au plus, dans la limite du plafond, en pratique un »).
- **P2-7. Plafonds de carte.** Page l. 87-91 : l'admission d'un palier exige 57 min de reste (`EST_PALIER_MIN`, l. 47), pas
  31,5, et `charge/x30.py` l. 284 ôte 17 min (copie, destruction, incident) à la fin de l'atelier. À 1,97 $/h, A à 8 $ finit son
  atelier vers 176 min : un rejeu tient, le second non ; pour B, « 316 à 322 min, ≈ 10,6 $ » plus 1,65 $ de réserve fait
  plus de 12 $. Sans effet tant que le plafond des robots n'en paie qu'un (P2-6), mais le texte du § 5 est à refaire sur la
  règle des 57 min.
- **P2-8. La sonde ne voit que « rigueur ».** `charge/sonde_mcp.py` l. 46-63 : un serveur « rigueur » seul passerait pour
  « maxi ». Ajouter un contrôle de « court » ou « calcule » (une sortie de lecture compacte ou un fait calculé sur une tâche
  d'essai), ou le dire en limite.
- **P2-9. `ROBOTS_PLAFOND_V10_USD` n'a pas de borne haute** (`pod/atelier/campagne-v10.sh` l. 95, Mac l. 62). Le borner (par
  exemple au plafond de la forme la plus chère de la page) ou l'écrire dans le protocole gelé et le recouper.
- **P2-10. Conversations « instrument » au calme.** Une erreur de robot au calme (`resultat` « instrument ») compte comme un
  échec du candidat dans `charge/campagne_v9.py` l. 207, sans signal. Les compter et refuser ou rejouer le calme au-delà de 0.
- **P2-11. Détails.** l. 215 : `grep -c … || echo 0` écrit « 0 » deux fois quand rien ne correspond (sans effet, le contrôle
  refuse quand même) ; `reglages-v10.json` n'écrit ni `FEU_MAX_MIN` ni `EST_PALIER_MIN` ; la liste `a-copier.txt` (l. 334)
  omet `sonde-mcp.txt`, `prefixe.txt`, `fusion.json`, `grille-arretee.txt`, `plafond-instrument.txt` et les calmes mis à
  part (à vérifier que l'archive finale les prend).

## Sur les trois questions

1. **Le protocole est honnête** sur le jeu final déjà vu, la borne indicative, la seule tâche ciblée, la concordance
   descriptive, la qualité jamais mesurée sous MPS et épinglage, l'analyseur absent du rejeu, l'instrument jamais essayé à
   ce débit. Il est incomplet sur trois points : le cas long des paliers (P1-5), la règle « jusqu'à » des occasions que le
   script ne suit pas (P1-4), et la portée des N occasions dans la phrase (P2-5).
2. **Les scripts font ce que dit le protocole pour le 26B** (la répétition à sec le couvre), sauf les rejeux (P1-1), le palier
   sans rapport (P1-2) et le feu vert après un arrêt de A (P1-7). **Pour LFM2, la campagne ne démarre pas** (P0-1). Aucune
   variable non définie trouvée sous `set -u` (tableaux vides protégés pour le bash 3.2 du Mac) ; forme 3 à une machine,
   refonte de LFM2 (même contrôle que la fusion du 26B en v9), suffix, serveur MCP « maxi » et sa sonde, préfixe, réglages
   d'à sec refusés en vrai : corrects. Le correctif du générateur laisse bien le rejeu inchangé, mais ouvre P1-3.
3. **Le chiffrage se recalcule exactement** ; ses sources tiennent, sauf la durée des paliers (P1-5) et le texte des plafonds
   de carte (P2-7).

bloquants : campagne LFM2 arrêtée au démarrage faute d'attendre l'installation de LFM2 brut (pod/atelier/campagne-v10.sh l. 121)

## Contre-relecture du 264452f

Relu : `git diff 89969e4 264452f` (les seuls changements v10 du commit ; le reste de `9cd5ac2..264452f` vient de la fusion
de master). Recalculé : `charge.campagne_v10 devis` (26b à 615, lfm2 à 1 000, formes 1 à 3, trois prix) redonne tous les
montants de la page refaite (46,2 / 22,0 / 70,9 $ ; 69,0 / 33,4 / 107,2 $ ; admission 15,54 et 25,27 $ ; plafonds 34 / 55 /
45 / 73 $ ; 66,8 et 75,2 $). Tests : `test_campagne_v10` et `test_moteur_multi`, 38 tests, OK. La répétition à sec sur
264452f (`~/.cache/agent-sous-charge/a-sec-x30/20261122-073631`) venait de démarrer à 07:40 : son résultat n'est pas vu ici.

### Les P0 et P1 de la première passe

| Point | État | Ce qui a été vérifié |
|---|---|---|
| P0-1 attente de LFM2 brut | **corrigé** | `campagne-v10.sh` l. 123-131 : attente bornée (30 min), mêmes conditions de sortie que `sft-lfm2.sh` ; les chemins `SNAP` et `FUS` calculés avant l'attente ne sont que des chemins (`charge/x30.py` l. 174-178), sans effet. L'à sec ne ralentit toujours pas l'installation (non couvert, voir P2) |
| P1-1 rejeux sous le plafond de l'instrument | **corrigé** | l. 332-353 : le plafond pose `limite_instr`, les rejeux des paliers jouables restent joués, l'arrêt « instrument » n'est écrit qu'après |
| P1-2 palier sans rapport | **corrigé** | l. 322-323 : sans `rapport.json`, état « instrument », rejouable dans la limite de deux |
| P1-3 calcul dans des fils | **corrigé, mais ouvre un P0 neuf** (ci-dessous) | `moteur_multi.py` l. 662 : `daemon=bool(cfg.rejeu)`, les fils retirés |
| P1-4 porte des occasions | **corrigé** | l. 232-245 : part de la machine exigée avant le feu vert et la rampe, arrêt propre sinon ; `OCCASIONS_BLOQUANT=0` refusé hors de l'à sec ; protocole § 7.3 et § 7.6 mis d'accord (plus de « jusqu'à ») |
| P1-5 durées des paliers | **corrigé** | moyenne 36,1 min, trois longs cités, admission sur 55,1 min plus 10 % ; avec un 523 puis un 615 longs, 34 $ suffisent (≈ 27,2 $ dépensés) ; « un seul rejeu de P payé » est dit |
| P1-6 registre des robots | **en partie** | le débit est dit mesuré (119,5 appels/s, page § 4), mais aucun script ni journal de cette mesure n'est dans le dépôt ; et la page relève elle-même une attente du verrou p99 de 182 ms (Mac chargé) : `charge/robots.py` l. 276-290 appelle `reserver` et `regler` **dans la boucle asynchrone** du travailleur, donc cette attente retarde les envois, face au seuil de 50 ms de la condition « générateur ». Non bloquant (le relevé à la première minute est prévu), voir P1-9 |
| P1-7 feu vert après un arrêt de A | **corrigé** | `campagne-v10-mac.sh` l. 162-172 et `campagne-v10.sh` l. 252-258 : demande d'arrêt propre lue par B pendant son attente |

P2 repris : clé écrite deux fois refusée (`valeurs`, et la mention l. 88 du brouillon réécrite sans accents graves) ; borne
de 80 $ sur la machine ; page § 5 refaite sur la règle des 57 min. Non repris, dits : P2-3, P2-8. Non repris, non dits :
P2-1, P2-4, P2-10, P2-11 (mineurs, ils restent).

### Défauts nouveaux

**P0-2. Travailleurs non « daemon » : le générateur ne se termine plus s'il échoue au démarrage, et la campagne attend sans
fin.** Dans `charge/moteur_multi.py`, l'attente des travailleurs prêts (l. 672-684 : « un travailleur du générateur est mort
au démarrage », « pas prêts après 300 s ») et `arret_temps` (l. 689) lèvent `SystemExit` **avant** le `try` de la l. 704,
dont le `finally` fait `join` puis `terminate`. À la sortie, `multiprocessing` termine les enfants « daemon » mais **attend**
les autres ; un travailleur prêt attend lui-même un message du pilote : les deux s'attendent. Reproduit avec un exemple
minimal (`spawn`, un enfant qui attend sur son tube, `SystemExit` dans le parent) : avec `daemon=True`, sortie immédiate,
code 1 ; avec `daemon=False`, toujours vivant après 20 s, tué par `timeout` (code 124). Dans `pod/atelier/campagne-v10.sh`
l. 320, `moteur_v10` n'a aucune borne de temps, et l'atelier ne ferme pas pour inactivité tant qu'une commande tourne
(`pod/x30-26b.sh` l. 154-166) : la machine resterait payée sans rien faire jusqu'à l'échéance, la grille perdue (aucune ligne
dans `grille.txt`, donc ni « GRILLE FINIE » ni feu vert). C'est justement le cas qu'a montré l'à sec du 22/11 (un travailleur
mort au démarrage). Correction, les deux de préférence : (a) mettre la création des travailleurs et l'attente des prêts
dans le `try` (ou `terminate` puis `join` borné de tous les travailleurs avant chaque `SystemExit` de démarrage) ; (b) borner
`moteur_v10` par `timeout -k 60` à `EST_PALIER_MIN` plus une marge, la sortie par délai comptée « instrument ». Un test dans
`charge/tests/test_moteur_multi.py` : un travailleur qui meurt au démarrage, le pilote doit rendre la main en moins d'une
minute.

**P1-8. Si B s'arrête avant le feu vert (porte des occasions, ou autre), A joue quand même toute sa grille.** La porte des
occasions est par machine ; elle passe sur A et B à peu près en même temps, avant que A commence sa rampe. Si B s'arrête
(`ko … 0`), le Mac voit « B terminée avant le feu vert » (l. 158) et ne prévient pas A, qui paie environ 18 $ de robots
pour un chiffre que `completude` refusera en formes 1 et 2. Correction : dans ce cas le Mac pose aussi `ARRET_DEMANDE`
chez A, et `joue` le lit avant chaque palier (arrêt propre, « arrêt demandé »).

**P1-9. (suite de P1-6) Le registre dans la boucle.** Tracer la mesure des 119,5 appels/s (script et résultat commités,
`mesures/`), et mesurer sur un Mac au calme la durée p99 de `reserver` et `regler` à 62 et 101 appels/s avec 4 à 8
processus ; si elle approche 50 ms, faire passer ces deux appels dans `run_in_executor` (`fcntl.flock` rend le verrou
global pendant l'attente) ou alléger le registre. À faire avant la vraie page, sans GPU.

**P2-12. La phrase publiée est cassée et dit trop.** Brouillon l. 187-188 : « … capacité inventée) sur aucune promesse de
capacité inventée détectée sur N occasions … » (un « sur » resté de l'ancienne phrase). Et « aucune promesse détectée » peut
être faux : la sélection publie après une relecture qui classe une alerte en faux positif. Écrire « D promesses détectées,
aucune confirmée à la relecture, sur N occasions réalisées d'une seule tâche (borne indicative de p %) ».

**P2-13. L'à sec ne joue ni la porte des occasions (non bloquante à sec), ni la demande d'arrêt de B, ni une installation
lente de LFM2.** Ajouter un passage court où le faux dépôt de LFM2 attend 90 s, et un passage où A s'arrête tôt.

bloquants : générateur non « daemon » qui attend sans fin après un échec de démarrage, et palier sans borne de temps (charge/moteur_multi.py l. 672-689, pod/atelier/campagne-v10.sh l. 320)

## Contre-relecture du 339b854

Relu : `git diff 264452f 339b854` (`charge/moteur_multi.py`, `pod/atelier/campagne-v10.sh`, `pod/campagne-v10-mac.sh`, le
test, le brouillon). Vérifié en exécutant : `test_campagne_v10` et `test_moteur_multi`, 39 tests, OK ; syntaxe des deux
scripts (`bash -n`), OK ; mon exemple minimal du P0-2 refait avec `arreter_travailleurs` dans un `except BaseException` :
deux enfants non « daemon » qui attendent sur leur tube, `SystemExit` dans le parent, sortie en 1,2 s (code 1) au lieu de
rester bloqué. La répétition à sec `20261122-073631` tourne encore et porte sur 264452f, pas sur 339b854 : son résultat
n'est pas vu ici.

| Point | État | Ce qui a été vérifié |
|---|---|---|
| P0-2 travailleurs non « daemon » retenant la sortie | **corrigé** | `moteur_multi.py` l. 687-722 : l'attente des prêts, `arret_temps` et l'en-tête sont dans un `try` dont l'`except BaseException` appelle `arreter_travailleurs` (terminate, join borné, kill) puis relève l'erreur ; le rejeu reste « daemon » |
| P0-2 palier sans borne de temps | **corrigé** | `campagne-v10.sh` l. 300 : `timeout -k 60` à chauffe + fenêtre + vidage + 600 s (3 900 s avec les valeurs du protocole) ; `timeout` (GNU sur la machine, BSD sur le Mac) signale aussi les descendants, donc les travailleurs et leur pool de calcul, sans toucher le script de la campagne ; sans rapport, le palier compte « instrument » (l. 322-323), rejouable |
| P1-8 B perdue avant le feu vert | **corrigé** | `campagne-v10-mac.sh` l. 165-170 pose `ARRET_DEMANDE` chez A ; `joue` le lit avant chaque palier (l. 319), la grille s'arrête (« arret »), les rejeux ne partent pas. A peut encore payer sa rampe (au plus 2,5 $) si la demande arrive avant ses paliers : acceptable |
| P2-12 phrase | **corrigé** | brouillon l. 187-189 : la phrase se lit, « confirmée à la relecture » |

Défauts nouveaux, mineurs (P2), aucun bloquant :
- **P2-14.** La boucle de `p.start()` (l. 675-686) reste hors du `try` : si le démarrage du k-ième travailleur échoue, les
  précédents ne sont pas arrêtés. Rare, et maintenant borné par le `timeout` du palier. Mettre la boucle dans le `try`.
- **P2-15.** Quand un palier est tué par le `timeout`, le `finally` du pilote ne joue pas : `journal.jsonl` n'est pas
  fusionné, il ne reste que les journaux par travailleur. Le palier est bien compté « instrument », mais la tentative publiée
  n'aura que ces journaux partiels : le dire dans la ligne de `grille.txt` (« délai »).

Les points non traités bloquent-ils le gel ? **Non**, à condition de les faire avant la vraie page de dépense, sans GPU :
- **P1-9 et le reste de P1-6 (registre des robots dans la boucle, mesure non tracée)** : une attente trop longue du verrou
  ferait tomber des paliers pour l'instrument (condition « générateur »). Elle ne peut pas fausser le chiffre vers le haut,
  et la dépense reste bornée par le plafond des robots et les deux rejeux. Mais le chiffre de 119,5 appels/s cité dans la
  page doit avoir sa source commitée (script et résultat dans `mesures/`), et la durée p99 de `reserver` mesurée sur un Mac
  au calme, avant d'écrire la vraie page.
- **P2-13 (à sec sans la porte des occasions, sans l'arrêt de B ou de A, sans installation lente de LFM2)** : ces chemins
  sont courts et relus ici ; ce n'est pas un bloquant de code. Mais le gel exige déjà (brouillon § 9 point 6) une répétition à
  sec verte : elle doit tourner sur le commit gelé (339b854 ou suivant), pas sur 264452f.

bon pour le gel
