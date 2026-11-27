# Relecture de Sol (Codex) : location interruptible (enchère) des séances LFM2, 26/11

> Commande : `timeout 1800 codex exec -s read-only -C <worktree> -c model_reasoning_effort="xhigh" -o <fichier> "<consigne>" < /dev/null`.
> Codex ne modifie ni ne commite rien pendant la relecture ; les corrections sont celles de la session de travail (écrites
> par Codex en mode écriture, relues par la session), chacune décrite dans « Suite ». Consigne : la garde de l'argent, de la
> mesure, des données, les angles morts d'une coupure, la garde de la v10, la preuve des tests.

## Passe 1 (sur `f17a4c9`, rendue vers 11 h 35) : « non louable »

Résumé fidèle (sortie complète dans le scratchpad de la session) :
1. **P0** : le plafond suppose 48 h de disque arrêté au tarif normal, alors que le tarif à l'arrêt peut être plus haut, et un
   disque gardé sans copie n'a pas de durée bornée.
2. **P0** : le suivi du Mac ne reconnaît la pause que par le fichier de la garde ; une pause mal lue peut lancer une alerte ou
   une récupération concurrente.
3. **P0** : la reprise et la clôture n'ont pas de transition exclusive : une relance tardive efface `FIN`, la demande de fin,
   l'archive et la preuve.
4. **P0** : la récupération n'est pas bornée sur tous les chemins (récupération automatique après une pause).
5. **P0** : une API illisible à l'échéance ne déclenche pas l'arrêt dans la garde.
6. **P1** : la commande de reprise est écrite après le lancement (fenêtre sans reprise armée) ; des règles absentes valent les
   défauts.
7. **P1** : la borne de 20 min mesure un trou d'activité sans contrôle de l'horloge.
8. **P1** : la télémétrie de reprise est hors de l'archive ; des journaux sont écrasés à la relance.
9. **P1** : le rejeu des autres phases (installation, fusion, copie finale ; entraînement du DAgger B) n'est pas décrit de bout
   en bout.
10. **P1** : la page mélange la durée minimale et la durée financée (204 à 207 min, pas 200).
11. **P2** : la facture relue compare mal (heure de fin inconnue, relève de l'enchère ignorée).
12. **P1** : les tests ne couvrent pas les courses (pause non reconnue, 429, deux coupures, clôture concurrente).

La session avait relevé de son côté (`revue-session-1`) : le coupeur de l'à sec sans `A_SEC=1` (la relance aurait visé
`/workspace`), un contrôle de `gl` qui lisait un bilan jamais écrit, une décision ancienne rejouable par `relancer`, le suivi
relancé qui ignore le mode reprise, une adresse SSH nouvelle relue trop tard, la facture illisible qui faisait planter.

### Suite de la passe 1 (session, 26/11 vers 11 h 45, commit `6da98a3`)
Écrit par Codex sur consigne, relu par la session : disque arrêté 48 h compté au double du tarif en enchère (1) ; à
l'échéance, tout état sauf « absente » et « arrêt voulu » fait arrêter, API illisible comprise (5) ; après une pause, pas de
récupération automatique (2, 4) ; la séance relancée refuse de partir si la clôture a commencé, `relancer` exige la décision
du dernier démarrage (3) ; commande et règles de reprise écrites, renommées et relues AVANT le premier lancement, règles
illisibles ou horloge incohérente : fermeture (6, 7) ; toute la télémétrie de reprise dans `seance/reprise/` (archivée), les
journaux d'un calme coupé et d'une fusion refaite gardés à part (8) ; tableau des phases dans la page, DAgger non autorisé en
enchère avant sa propre répétition avec coupure (9) ; page recalculée, durée financée distinguée de la durée minimale (10) ;
facture comparée par intervalles (11) ; tests et à sec en plus (12), dont une séance à deux coupures.

## Passe 2 (sur `6da98a3`, rendue vers 11 h 48) : « non louable »
Corrigés selon Sol : 1, 5, 10 ; en progrès : 8, 9. Restent ou nouveaux :
1. **P0** : la garde de relance de `x30-26b.sh` et `fin_machine.sh` n'ont pas de verrou commun (la clôture pourrait partir
   entre la vérification et les effacements).
2. **P0** : une pause non reconnue peut encore finir en récupération automatique (`arret_voulu`) ; le suivi dépend d'états non
   documentés.
3. **P0** : le budget des récupérations n'est pas cumulatif.
4. **P1** : la borne « ≈ 12 min, 0,25 $ » d'une reprise tardive est trop affirmative (l'archive n'a pas de délai propre).
5. **P1** : `lancement.sh` absent au redémarrage (préparation coupée) : aucune décision.
6. **P1** : le trou se mesure à l'horloge murale ; pendant l'installation, l'activité n'est pas écrite toutes les 5 s.
7. **P1** : un registre des relances illisible remet le compte à zéro.
8. **P1** : une clôture reprise sans `FIN` ne déclenche pas la copie du Mac.
9. **P1** : essais encore insuffisants sur les courses.
10. **P2** : le bilan de la facture compare un total à un attendu partiel.

### Suite de la passe 2 (session, 26/11 vers 11 h 55)
1 : pas de verrou dans `fin_machine.sh` (garde de la v10) ; la preuve est par construction et testée : après un redémarrage,
fin_machine ne peut commencer sa fin que par l'échéance (la relance exige plus de 15 min avant la fin de séance, la séance
relancée refuse à moins de 10 min), par une demande de fin (que seules les décisions `aucune` et `fermer` posent) ou par la
mort d'une séance (impossible : ses pid sont écartés avant le départ de fin_machine) ; `relancer` revérifie juste avant de
lancer. 2 et 3 : en mode enchère, aucune récupération automatique, jamais ; le suivi tient tout état non prouvé « arrêté par
nous » pour incertain jusqu'à l'échéance. 4 : la page dit que ce temps n'est pas borné par le code et qu'il est payé par la
réserve du disque doublée. 5 : préparation coupée : fermeture. 6 : battement toutes les 5 s dès le début de la séance, trou
compté à l'horloge et au temps de marche de l'hôte, écart de plus de 2 min : fermeture. 7 : registre illisible : fermeture ;
relances comptées aussi par leurs dossiers. 8 : `FIN` reposé sur une décision `aucune`. 9 : tests unitaires des cas 1, 5 à 8.
10 : comparaison par poste, attendus marqués estimés.

## Passe 3 (sur `6cb6110`, rendue vers 12 h 04) : « non louable »
Corrigés selon Sol : 5, 7, 8, 10 de la passe 2. Restent ou nouveaux :
1. **P0** : le budget des récupérations à la main n'est pas cumulatif (`pod/cout_recuperation.py`).
2. **P0** : la durée d'une coupure n'est pas prouvée si le temps de marche est illisible ou si l'hôte a redémarré.
3. **P1** : un `arret_voulu` non prouvé « par nous » arrêtait la surveillance de la garde.
4. **P1** : la page disait la reprise tardive payée par une réserve finie alors que sa durée n'est pas bornée.
5. **P1** : un échec de `demarrage` (délai, erreur) laissait `relancer` sans décision ni fermeture.
6. **P1** : un refus tardif de relance ne posait ni `FIN` ni demande de fin.
7. **P1** : les essais d'un calme incomplet repartaient de zéro à chaque relance.
8. **P1** : tests insuffisants sur ces chemins.
9. **P2** : `lire_location.py` imprimait une ligne de plus hors enchère.

### Suite de la passe 3 (session, 26/11 vers 12 h 25, commit `220e5a3`)
1 : en enchère, chaque récupération acceptée s'inscrit dans `<nom>-recuperations.jsonl` avant le redémarrage, et le reste
déduit toutes les précédentes (une ligne illisible : reste nul, refus). 2 : temps de marche par `pod/temps_marche.py`
(`/proc/uptime`, sur le Mac de l'à sec `kern.boottime`) ; illisible, hôte redémarré ou battement absent : « durée de la
coupure non prouvable », fermeture. 3 : un arrêt non prouvé est surveillé jusqu'à l'échéance (`ARRET_CONSTATE`,
`REPRISE_APRES_ARRET`) ; le suivi ne tient pour « arrêté par nous » que l'arrêt de la garde, `arretee_sans_recuperation` ou
la fin de la garde. 4 : la page dit le dépassement possible et non borné, avec ses conditions. 5 et 6 : `relancer` ferme de
façon durable (décision écrite, `FIN`, demande de fin, fin_machine relancé s'il manque, pid écartés s'ils ne l'étaient pas).
7 : les essais incomplets se comptent sur le disque, deux au plus sur toutes les relances. 8 : tests. 9 : sortie d'origine
hors enchère, comparée à une chaîne figée.

Répétition à sec sur `6cb6110` (`~/.cache/agent-sous-charge/a-sec-x30/20261126-120139`) : séance normale 23/23 ; coupée
pendant le calme gardé et relancée 9/9 (calme coupé mis à part, rejoué et validé, décisions archivées sur le Mac, archive
copiée et vérifiée, destruction, suivi sans alerte) ; coupure trop longue 8/8 (fermeture sans relance, archive, destruction) ;
deux coupures 8/8 (relance puis « relances épuisées », gardé validé, envoi seul non validé, archive, destruction).

## Passe 4 (sur `220e5a3`, rendue vers 12 h 28) : « non louable »
Corrigés selon Sol : 4, 6, 7, 9 de la passe 3. Restent :
1. **P0** : la récupération à la main réserve `prix × RECUP_MAX_S` mais l'extraction, l'attente de la preuve et l'arrêt ne
   sont pas bornés ; le piège de sortie n'arrête pas sur un état illisible ; contrôle et inscription au registre non
   sérialisés.
2. **P1** : un redémarrage de l'hôte peut passer inaperçu si son temps de marche redevient supérieur à l'ancien.
3. **P1** : une ancienne décision peut passer pour celle du démarrage courant si `demarrage` échoue avant d'écrire.
4. **P1** : `garde_finie` écrit aussi sur une exception, pris par le suivi pour un arrêt prouvé.
5. **P1** : essais à ajouter pour ces chemins, répétition à refaire sur le commit corrigé.

### Suite de la passe 4 (session, 26/11 vers 12 h 35)
1 : en enchère, toute récupération est une nouvelle dépense hors du plafond, refusée sans `--hors-budget` (oui écrit
d'Amir) ; contrôle et registre sous verrou ; le piège de sortie arrête et vérifie, état illisible compris ; la page le dit.
2 : identifiant de démarrage de l'hôte (`boot_id`) dans le battement, comparé à la reprise ; illisible ou changé : fermeture.
3 : un identifiant unique par onstart ; `demarrage` publie sa décision en dernier acte dans `decision-<id>.json` ; `relancer`
ne lit que celle-là, sinon fermeture durable. 4 : `garde_finie` seulement sur une sortie normale, `garde_erreur` sinon
(incertain pour le suivi). 5 : tests, puis répétition à sec refaite.

## Passe 5 (sur `0ef5432`, rendue vers 12 h 51) : « non louable »
Corrigés selon Sol : 1, 2, 4 de la passe 4. Restent :
1. **P1** : une pause présentée en `stopped/stopped` jusqu'à l'échéance finissait la garde sans qu'elle ait demandé l'arrêt.
2. **P1** : le repli de l'identifiant d'onstart (`date +%s` et `$$`) peut se répéter et réutiliser une ancienne décision.
3. **P1** : la répétition à sec sur le code corrigé manque (celle de `220e5a3` avait `gl` à 5/8 : la session avait recopié
   des scripts pendant qu'elle tournait, `essai-h100-mac.sh` a été lu à moitié, erreur de syntaxe à la ligne 542 ; ce n'est
   pas un défaut du code, mais elle ne prouve rien) ; pas de coupure pendant la copie finale.

### Suite de la passe 5 (session, 26/11 vers 12 h 55)
1 : à l'échéance, la garde envoie toujours l'arrêt et le vérifie avant de finir. 2 : identifiant avec les nanosecondes et un
aléa ; un identifiant déjà vu ferme ; `relancer` exige la décision du dernier démarrage. 3 : répétition refaite sans rien
toucher pendant qu'elle tourne, et une quatrième séance coupée pendant la copie finale.

Répétition à sec sur `0ef5432` (`~/.cache/agent-sous-charge/a-sec-x30/20261126-124855`), rien touché pendant qu'elle
tournait : séance normale 23/23, coupée et relancée 9/9, coupure trop longue 8/8, deux coupures 8/8.

## Passe 6 (sur `ed5fdc5`, rendue vers 13 h 15) : « non louable »
Corrigé selon Sol : 1 de la passe 5 (arrêt demandé et vérifié par la garde à l'échéance, `stopped/stopped` compris). Restent :
1. **P1** : une collision d'identifiant suivie d'un échec de `demarrage` avant toute écriture peut encore laisser servir
   l'ancienne décision.
2. **P1** : le nouveau chemin de recopie de la copie finale ne relit pas une adresse SSH changée.
3. **P1** : les morceaux d'une ancienne archive (même exécution) peuvent être repris pour la nouvelle.
4. **P1** : la séance `gf` de l'à sec ne coupe pas un transfert en cours.

### Suite de la passe 6 (session, 26/11 vers 13 h 20, commit `484905e`)
1 : l'identifiant est réservé par l'onstart (`mkdir reprise/onstart-<id>`) AVANT tout appel qui peut échouer ; déjà vu, il
devient `REUTILISE-…`, que `demarrage` et `relancer` ferment toujours. 2 à 4 : sans objet, par décision : le chemin de
recopie ajouté à la passe 5 est retiré (`pod/essai-h100-mac.sh` revient à son état de `0ef5432`, la séance `gf` aussi) ; une
copie finale coupée suit le chemin de toujours (alerte du suivi, archive refaite, arrêt sans destruction, archive sur le
disque, récupération à la main sur oui d'Amir), écrit à la page (§ 10.4, ligne « 5 bis »). La répétition de `ed5fdc5`,
devenue sans objet, a été arrêtée par pid au début de ses tests (7 processus, aucune machine simulée encore lancée).

## Passe 7 (sur `484905e`, rendue vers 13 h 20) : « non louable »
Corrigé selon Sol : 1 de la passe 6 (dans le code) ; 2 à 4 sans objet (chemin de recopie retiré). Restent :
1. **P1** : si `demarrage` échoue avant d'écarter les pid, fin_machine (lancé juste après par l'onstart) peut lire un pid
   périmé, peut-être réattribué.
2. **P2** : test de bout en bout de la collision d'identifiant. 3. **P2** : « 10 min » d'attente de la preuve trop précis.

### Suite de la passe 7 (commit `177b3be`)
Les pid périmés sont écartés par l'onstart lui-même, en shell, avant `demarrage` et fin_machine ; la page dit « au moins
10 min ». Répétition à sec sur `484905e` (`~/.cache/agent-sous-charge/a-sec-x30/20261126-131819`) : 23/23, 9/9, 8/8, 8/8.

## Passe 8 (sur `177b3be`, rendue vers 13 h 42) : « non louable »
1. **P1** : l'écartement ignore un `mv` en échec et ne se fait pas si le script de reprise manque. 2. **P2** : la collision
   d'identifiant n'est pas jouée de bout en bout. 3 de la passe 7 : corrigé.

### Suite de la passe 8 (commit `8b4864a`)
L'écartement se fait toujours (au premier démarrage, il n'y a aucun pid) ; un `mv` refusé vide le fichier (fin_machine ne lit
rien dans un pid vide) ; vider aussi refusé : marque `pid-non-ecartes-<id>`, et `demarrage` ferme (« pid périmés non
écartés ») ; un disque qui refuse les deux rend toute preuve impossible, la fermeture est la seule issue. Trois tests jouent
maintenant la vraie chaîne d'onstart dans un dossier : pid écartés ou vidés avant fin_machine ; pid impossible à écarter,
fermeture et aucune relance ; collision d'identifiant suivie d'un démarrage en échec, fermeture durable et aucune relance.

## Passe 9 (sur `8b4864a`, rendue vers 13 h 44) : « non louable »
1. **P1** : `demarrage` renommait à nouveau un pid déjà vidé par l'onstart, sans gérer l'erreur : une reprise admissible
   fermait. 2. **P1** : un pid ni renommable ni vidable laissait quand même partir fin_machine, qui pouvait le lire.
   3. **P2** : test de bout en bout de la chaîne d'onstart.

### Suite de la passe 9 (commit `9e68589`)
1 : `demarrage` accepte un pid vide qu'il ne peut renommer ; non vide et non renommable : fermeture. 2 : l'onstart ne lance
alors NI fin_machine NI la relance : `reprise-enchere.sh arreter` arrête l'instance par l'API de Vast (clé du conteneur),
vérifie l'état réel, disque conservé, jamais de destruction ; la garde du Mac confirme l'arrêt à l'échéance et alerte. 3 : un
test joue la chaîne d'onstart entière dans un dossier (fin_machine non lancé, seul « arreter » part). Répétition à sec du
DAgger sur `177b3be` (`~/.cache/agent-sous-charge/a-sec-x30/20261126-134050`) : 28/28.

## Passe 10 (sur `9e68589`, rendue vers 13 h 49) : « non louable »
1. **P1** : le chemin sûr exigeait la présence du script de reprise. 2. **P1** : un `touch` refusé de la marque laissait
   partir fin_machine. 3. **P1** : le nouvel arrêt pouvait abandonner (dix essais, ou sans clé). 4 et 5. **P2** : tests.

### Suite de la passe 10 (commit `8356375`)
L'écartement des pid est jugé EN MÉMOIRE dans l'onstart (aucun fichier marque, aucun script) ; s'il échoue, l'onstart ne lance
ni la séance, ni fin_machine, ni le script de reprise : l'instance demande son propre arrêt à l'API de Vast toutes les
minutes, sans fin, jusqu'à ce qu'il prenne (l'arrêt tue la boucle) ; disque conservé. La page écrit le cas restant (disque qui
refuse d'écrire, clé du conteneur illisible et Mac hors ligne en même temps). Trois tests jouent la chaîne d'onstart entière
dans un dossier (pid écartés ou vidés puis demarrage et relancer ; pid impossible : ni fin_machine ni relance, l'arrêt
demandé à l'API par un faux curl ; collision d'identifiant et démarrage en échec : fermeture durable, aucune relance).

## Passe 11 (sur `8356375`, rendue vers 13 h 56) : **« louable »**
Les trois P1 de la passe 10 corrigés. Restent quatre **P2** (ne bloquent pas) : tests à compléter (dossier `reprise/` non
inscriptible et script absent ; plusieurs échecs de l'API dans la boucle d'arrêt ; vrai `demarrage` avec un renommage refusé
maintenu) ; le mode `arreter` de `reprise-enchere.sh`, devenu inutile, à retirer (retiré après la répétition à sec).

## Vérifications finales (26/11 vers 14 h 40)
- Répétition à sec de LFM2 gardé sur `9e68589` (`~/.cache/agent-sous-charge/a-sec-x30/20261126-134810`) : séance normale 23/23,
  coupée et relancée 9/9, coupure trop longue 8/8, deux coupures 8/8. Depuis, `9ac0f1e` retire un mode inutilisé de
  `reprise-enchere.sh` et `54232fc` change l'hôte de l'arrêt de secours de l'onstart (chaîne non jouée par l'à sec).
- Répétition à sec du DAgger sur `177b3be` : 28/28.
- Suite complète `charge/tests` sur `54232fc` : 1 254 tests, OK (2 sautés). La suite de `9ac0f1e` avait un échec,
  `test_sol_passe3_23_11` (console.vast.ai en dur dans l'arrêt de secours), corrigé par `54232fc`.
- `bash pod/lfm2-gardee-mac.sh --verifier` et `bash pod/dagger-lfm2-mac.sh --verifier` : « VÉRIFIÉ » sur `9ac0f1e`.
- Recherche réelle sans louer, commande de la page (§ 10.6) : offre 48704098 (machine 148671, Tchéquie), `min_bid` 0,667 $/h,
  prix attendu 0,874 $/h, budget 1,074 $/h, réserve 11,84 $, 204 min financées, crédit Vast relu 31,82 $.
- Garde de la v10 : `git diff master` vide sur `pod/campagne-v10-mac.sh`, `pod/atelier/campagne-v10.sh`,
  `charge/campagne_v10.py`, `charge/garde_robots.py`, `charge/cle_openrouter.py`, `charge/marches_outils.py`,
  `charge/pod/fin_machine.sh` ; ailleurs, tout derrière `--interruptible`, `mode == "interruptible"` ou `REPRISE_ENCHERE=1` ;
  `test_relance_v10`, `test_louer_vast`, `test_fin_machine`, `test_plafond_epinglage` verts.
