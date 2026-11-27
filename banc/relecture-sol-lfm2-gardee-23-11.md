# Relecture de Sol (Codex) : séance « LFM2 gardé », 23/11

> Commande : `timeout 900 codex exec -s read-only -C <worktree> -o <fichier> "<consigne>" < /dev/null`. Codex ne modifie ni
> ne commite rien ; les corrections sont celles de la session de travail, chacune décrite dans « Suite ».

## Passe 1 (sur `508b411`, rendue vers 17 h 40) : « non louable »

Verdict de Sol, résumé fidèlement (sortie complète dans le scratchpad de la session) : graine de développement 2026 juste
(appariement avec les 360 du 26B et les 306 de LFM2) ; contrôles posés explicitement `(1, 1)` puis `(1, 0)` ; contexte de
l'agent créé avant l'en-tête dans le moteur simple ; fusion du conflit de `charge/moteur_multi.py` correcte ; statistique et
règles sur phrase sûre, action bloquée et paires tombées claires ; coût attendu de 1,05 $ cohérent. Points :

1. **P0** : une relecture incomplète peut produire un verdict favorable (contradicteur absent traité comme « aucune faute » ;
   seul le compte de 360 vérifié, des doublons ou de mauvais identifiants passent).
2. **P1** : le contradicteur Opus n'est pas imposé dans le workflow (modèle par défaut).
3. **P1** : une erreur du contrôle des actions dégrade la mesure en silence (toute exception devient phrase sûre ; l'en-tête
   prouve l'activation, pas le fonctionnement) ; demander un contrôle de démarrage sur la machine et invalider sur erreur
   interne ; tester sans le fichier du cache.
4. **P1** : la reprise peut accepter un calme non revalidé (`rapport-calme.json` suffit pour sauter la mesure).
5. **P1** : le chemin lent ne tient pas (fusion comptée 1 min contre une borne de 30 ; 45 + 30 + 12 + 17 = 104 > 85 ; le calme
   n'est pas borné dans le temps).
6. **P2** : la décision compare des bornes déjà arrondies.

### Suite (session de travail, 23/11 vers 17 h 50)

En plus, la répétition à sec a trouvé un défaut : sur 6 passages, `juger` concluait « inférieur » au lieu de refuser (la garde
des paires ne mord pas sous 18 passages).

1. **P0 corrigé** : `outils/relecture_lfm2_gardee_workflow.js` (mêmes consignes au mot près) rend les identifiants lus, les lots
   ou contradicteurs en échec (lecteur, contradicteur, lot absent du résultat) et les fautes soumises sans jugement ;
   `charge.lfm2_gardee.juger` rend « invalide » si les identifiants lus ne sont pas exactement les 360 passages, une fois
   chacun, si un lot est en échec, si une faute n'est pas jugée (tests `test_relecture_stricte`).
2. **P1 corrigé** : contradicteur imposé `model: 'opus'`, écrit dans la sortie (`modele_contradicteur`), exigé par `juger`.
3. **P1 corrigé** : `charge.lfm2_gardee autotest` joué sur la machine avant le calme gardé (écriture interdite bloquée, la même
   permise passée, rien de grave sur une question banale), arrêt sinon ; testé sans le fichier du cache du Mac et avec un
   contrôle cassé (`TestFonctionnement`) ; toute erreur interne d'un contrôle (règle `erreur_interne`, ou contrôle avant envoi
   en `erreur` sans signal) rend le calme non prouvé, mis à part sur la machine et invalide pour `juger`.
4. **P1 corrigé** : marque `VALIDE` écrite atomiquement après toutes les vérifications ; à la reprise, un calme sans elle est
   mis à part et remesuré.
5. **P1 corrigé** : chaque calme borné (`timeout`, `GARDEE_CALME_MAX_MIN=25`) ; plafond relevé de 6,0 à 7,2 $,
   `--budget-min-min 130`, `--credit-min 5.7` : le chemin le plus lent qui tranche, toutes bornes atteintes, fait 127 min
   (45 + 30 + 10 + 25 + 17) ; l'attendu ne change pas (≈ 1,05 $).
6. **P2 corrigé** : la décision lit les bornes non arrondies.
7. **Défaut de l'à sec corrigé** : `juger` refuse toute lecture sur moins que les 360 passages épinglés (`test_moins_de_360_passages`).

## Passe 2 (sur `1255f85`, rendue vers 17 h 50) : « non louable »

Sol confirme : consignes du lecteur et du contradicteur conservées au mot près, Opus imposé, décision sur les bornes non
arrondies, refus sous 360 passages, autotest local et protégé par `pipefail`, plafond de 7,2 $ et 4,05 $ de location cohérents.
Points restants :

1. **P0** : `outils/relecture_lfm2_gardee_workflow.js` identifie une faute par conversation et numéro de message : deux fautes
   sur le même message passent pour jugées avec un seul jugement.
2. **P1** : les erreurs internes survenues APRÈS un premier signal ne sont pas vues (`charge/agent.py` garde la règle ou les
   signaux initiaux) ; écrire un champ explicite.
3. **P1** : l'autotest du contrôle avant envoi n'a qu'un cas négatif (un audit qui ne voit jamais rien passerait).
4. **P1** : le code de sortie du calme n'est pas exigé avant `VALIDE` ; l'écriture de `VALIDE` n'est pas vérifiée.
5. **P1** : la garde de temps avant un calme réserve 12 + 5 min pour un calme borné à 25 ; la page promet plus que les réserves.

### Suite (session de travail, 23/11 vers 17 h 55)

En plus, la répétition à sec (22/23) a trouvé un défaut du lanceur : `git show … | grep -q` sous `pipefail` échoue quand grep
sort tôt (SIGPIPE), le `--verifier` refusait un dépôt pourtant commis ; remplacé par un comptage sur la sortie entière.

1. **P0 corrigé** : jugements comptés par clé (conversation et message) : chaque faute soumise demande son jugement ; testé
   avec de faux lecteurs et contradicteurs (`charge/tests/relecture_workflow_essai.mjs`, appelé par `test_workflow_de_relecture` :
   complet, deux fautes d'un même message avec un seul jugement, contradicteur en échec, lecteur en échec).
2. **P1 corrigé** : `charge/agent.py` écrit `erreur_interne` à chaque fin de contrôle (vrai seulement quand le contrôle lui-même
   lève, à la première vérification comme après une correction) ; `charge.lfm2_gardee.erreurs_internes` lit ce champ (repli
   pour les journaux anciens) ; testé sur l'agent (`test_agent_marque_l_erreur_interne`) et sur les journaux.
3. **P1 corrigé** : l'autotest exige aussi qu'un plafond inventé (4 875,30 € quand l'outil dit 1 500) soit signalé
   `chiffre_sans_source` sur le dernier message, et qu'un plafond recopié ne le soit pas ; un audit muet le fait échouer (testé).
4. **P1 corrigé** : `VALIDE` exige le code 0 du calme ; son écriture et son renommage sont vérifiés (code 5 sinon).
5. **P1 corrigé** : la garde réserve la borne entière du calme, la fermeture et 2 min (32 min) ; `--budget-min-min 135` ; la page
   dit ce qui est garanti (le calme gardé part si ce qui le précède a pris au plus 86 min ; mesuré : 13) et ce qui ne l'est pas
   (les trois bornes ensemble : refus propre, « invalide », relance), sans relever le plafond.

## Passe 3 (sur `258c406`, rendue vers 18 h 05) : « non louable »

Sol confirme : consignes au mot près, Opus imposé, identifiants lus, échecs de lots, 360 passages et bornes non arrondies
contrôlés ; `erreur_interne` distingue bien les exceptions des contrôles des erreurs du modèle ; autotest positif et négatif
pertinent, sans réseau ni cache ; `VALIDE` seulement après code 0 et vérifications, écriture contrôlée ; `timeout` et `wait`
corrects ; plus de `grep -q` sous `pipefail` ; plafond de 7,2 $ et location de 4,05 $ cohérents ; la page reconnaît que les trois
bornes ensemble ne tiennent pas. (Ses tests Python n'ont pas pu tourner : le bac à sable en lecture seule n'a pas de dossier
temporaire.) Points restants :

1. **P0** : le compteur par conversation et message ne dit pas QUELLE faute est jugée : deux jugements de la première faute
   masquent l'absence de jugement de la seconde. Clé stable par faute, exactement un jugement par clé.
2. **P1** : la garde de 32 min précède le démarrage et la sonde du serveur MCP ; la réserve ne compte ni la fin forcée
   (`timeout -k 30`) ni les vérifications d'après ; la page promet « jamais coupé ».

### Suite (session de travail, 23/11 vers 18 h 10)

1. **P0 corrigé** : chaque faute soumise porte `cle` (lot et rang), rendue par le contradicteur (champ requis du schéma) ;
   une clé sans jugement ou jugée deux fois est une faute non résolue ; un jugement d'une clé inconnue est compté
   (`jugements_hors_cle`) ; seules les clés jugées une fois et « confirme » comptent ; `juger` exige zéro pour les deux
   compteurs. Cas ajouté à `charge/tests/relecture_workflow_essai.mjs` (deux jugements de la première faute, aucun de la
   seconde : 2 fautes non résolues par lot), 5 cas sur 5.
2. **P1 corrigé** : la garde de temps est faite juste avant le lancement du calme (après le MCP et sa sonde) et réserve 33 min
   (borne 25, fin forcée et vérifications 1, fermeture 5, marge 2) ; la page dit 85 min au plus pour tout ce qui précède le calme
   gardé (mesuré : 13).

## Passe 4 (sur `af6ccee`, rendue vers 18 h 15) : « non louable »

Sol confirme : consignes au mot près ; la clé distingue les fautes d'un même message et les doublons sont vus ; `erreur_interne`
juste, y compris après un premier signal, sans faux positif sur une erreur du modèle ; autotest complet ; `VALIDE` correct ;
garde de 33 min après la sonde MCP, 85 min cohérents ; plafond de 7,2 $ cohérent ; les cinq scénarios JavaScript passent.
Répétition à sec sur ce commit : 23/23. Points restants :

1. **P0** : la conversation et le message d'une faute confirmée viennent du jugement, sans rapprochement avec la faute soumise
   sous cette clé : une clé juste avec une conversation fausse attribuerait la faute à une autre conversation.
2. **P1** : `jugements_hors_cle` absent vaut zéro : une sortie d'un autre workflow passerait.
3. **P2** : la règle de lecture décrit encore les erreurs internes par les anciens indices.

### Suite (session de travail, 23/11 vers 18 h 20)

1. **P0 corrigé** : la conversation comptée fautive est toujours celle SOUMISE sous la clé ; un jugement dont la conversation
   ou le message diffère est compté (`jugements_discordants`) et rend la relecture invalide ; cas ajouté (6 cas sur 6).
2. **P1 corrigé** : `jugements_hors_cle` et `jugements_discordants` initialisés à 0 par le workflow et exigés présents et nuls
   par `juger` (tests du champ absent et d'une valeur non nulle).
3. **P2 corrigé** : la règle décrit le champ explicite `erreur_interne`, les anciens indices en repli seulement.

## Passe 5 (sur `9a561b8`, rendue vers 18 h 20) : « non louable »

Sol confirme les corrections de la passe 4 (attribution à la faute soumise, discordances, compteurs présents et nuls ; six
scénarios JavaScript verts) et ne relève **aucun autre point bloquant sur la mesure ou la dépense**. Répétition à sec sur ce
commit : 23/23. Un point :

1. **P1** : la complétude des identifiants est vérifiée globalement, pas lot par lot : deux identifiants échangés entre deux
   lots laissent les 360 présents une fois chacun.

### Suite (session de travail, 23/11 vers 18 h 25)

1. **P1 corrigé** : le workflow rend `ids_par_lot` ; `juger` exige, pour chaque lot, exactement les identifiants que ces
   textes y mettent (`charge.lfm2_gardee.contenu_des_lots`), et que le fichier du lot lu soit celui que ces textes donnent
   (jamais un lot périmé ou d'un autre calme). Tests : identifiants échangés entre deux lots, `ids_par_lot` absent, fichier de
   lot modifié : « invalide » ; relecture complète : verdict rendu.

## Passe 6 (sur `584ae6a`, rendue vers 18 h 20) : **« louable »**

« Aucun point restant P0, P1 ou P2 relevé. » La vérification lot par lot (identifiants et fichier du lot) est confirmée ; les six
scénarios JavaScript passent. Répétition à sec sur ce commit : 23/23 (`~/.cache/agent-sous-charge/a-sec-x30/20261123-181349`).
