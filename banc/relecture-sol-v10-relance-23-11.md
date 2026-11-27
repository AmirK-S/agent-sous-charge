# Relecture de Sol : la relance de la v10 (23/11/2026)

Relecteur : Sol (Codex, `codex exec -s read-only`), sur la branche de la relance. Consigne : chercher ce qui peut faire
retomber la relance dans les pièges du 23/11 (clé des robots à sa limite, palier instrument classé « rejete », registre
gonflé par les refus) ou dans un voisin, fausser le chiffre, dépenser sans mesurer, ou écrire la clé.

## Passe 1 (23/11, 19 h 40) : « non louable »

1. BLOQUANT : une série figée dès sa réception ; une réussite d'un autre travailleur, reçue ensuite mais datée du milieu de
   la série, ne l'annule plus (états dans le désordre) : la garde peut couper un palier où des robots réussissaient.
2. BLOQUANT : les refus d'un travailleur effacés avant l'envoi, dont le résultat est ignoré : perdus si la file est pleine
   ou le tube en erreur ; la garde peut ne jamais se déclencher.
3. IMPORTANT : cinq refus espacés sur 60 s suffisent, sans preuve de refus continus (faible débit, vidage).
4. IMPORTANT : la reconnaissance dépend du début du message final (« appel du robot au-delà de 150 s » après des 429 n'est
   pas vu).
5. IMPORTANT : le 429 réglé à 0 $ : sa gratuité n'est pas établie (il peut venir d'un fournisseur).
6. IMPORTANT : le seuil de 1 % est une convention, pas une démonstration ; la règle commune change aussi les marches et les
   autres campagnes qui appellent `palier_etat`.
7. IMPORTANT : après un refus au lancement, la destruction ne couvre que les fichiers de location lisibles et ce seul bloc.
8. IMPORTANT : la graine neuve n'est pas encore tirée ni commitée.
9. IMPORTANT : `git diff master` montre la suppression d'archives de séances.
10. MINEUR : le chemin « robots refusés au premier palier » de la page suppose des refus dès le départ.

### Suite (corrections, commit du 23/11 à 19 h 58)

1. `charge/garde_robots.py` réécrit : `Garde.verifier(jusqua)` ne juge que les refus jusqu'à `jusqua`, et une réussite
   connue (même reçue en retard) annule la série. Chaque travailleur envoie l'heure de son état (`heure`) ; le pilote juge
   jusqu'à la plus ancienne des dernières heures des travailleurs vivants qui parlent (`Pilote._garde_jusqua`), rien tant
   qu'un travailleur vivant n'a pas parlé. Tests : `test_reussite_retardee_au_milieu_de_la_serie`,
   `test_le_pilote_juge_jusqu_au_plus_ancien_etat`, `test_une_reussite_d_un_autre_travailleur_annule`.
2. Les refus ne sont effacés qu'une fois l'état confié à l'envoyeur (`test_refus_gardes_si_l_envoi_echoue`) ; un
   travailleur vivant sans état depuis 10 s est déclaré muet et invalide le palier (`ETAT_MUET_S`), et un palier invalidé
   par le générateur est « instrument » (`instrument_dominant`, `test_generateur_invalide`).
3. Série persistante : en plus de 60 s et 5 refus, aucun trou de plus de 15 s entre deux refus (`GARDE_TROU_MAX_S`,
   `test_refus_isoles_ne_font_pas_une_serie`).
4. Le code du refus est une donnée : `ErreurRobot.refus` (dernière réponse), écrit au journal (`refus` de l'incident) et
   lu par la garde et par `bilan_journal` (`test_code_porte_par_l_erreur`).
5. Le 429 reste compté au maximum ; seuls 401, 402, 403 sont réglés à 0 $ (`test_429_et_autres_erreurs_restent_au_maximum`).
6. La nouvelle règle devient `palier_etat_v10`, appelée par la seule machine de la v10 ; `palier_etat` est remis tel quel
   (`test_ancienne_regle_inchangee_hors_v10`). L'amendement § 3 dit « convention de la relance » et ce que le seuil ne
   démontre pas.
7. `refus()` du Mac détruit maintenant toute machine louée (vérifié) pour TOUT refus après la location, hors `--verifier`
   et hors de l'à sec, avec une ALERTE explicite pour un fichier de location absent ou une destruction non vérifiée
   (`detruire_louees`). Aucun refus n'existe après le lancement des machines.
8. Graine `officielle-v10-2` tirée le 23/11 à 19 h 50, empreinte `1fe516aa…` dans `banc/graine-officielle-v10.txt`
   (amendement § 2), commitée au gel.
9. Faux positif : `master` avait avancé (commit `cda99ce`, suivi et archives de la séance du 23/11) après le départ de la
   branche ; `master` est fusionné dans la branche (`71647e8`), plus aucune suppression.
10. La page distingue les refus dès le départ et les refus tardifs.

## Passe 2 (23/11, 19 h 52) : « non louable »

Les dix points de la passe 1 sont repris dans le code ; restent :

1. BLOQUANT : un travailleur vivant qui n'envoie jamais son premier état n'est jamais déclaré muet, et la garde l'attend
   sans fin.
2. BLOQUANT : la destruction après location ne couvre pas toutes les sorties (option mal formée sous `set -u`, option
   inconnue, Bureau).
3. IMPORTANT : le délai de 10 s du muet, mesuré à la réception, peut déclarer muet un travailleur sous forte charge ; un
   palier invalidé continue de tourner.
4. IMPORTANT : la lecture de l'hôte dans le fichier de location n'est pas contrôlée.
5. IMPORTANT : l'empreinte de la graine neuve n'est pas commitée.
6. MINEUR : « coupé 60 s après le premier refus » trop précis dans la page.

### Suite (corrections, commit du 23/11 à 19 h 58)

1. Le délai du muet compte dès le « prêt » de chaque travailleur (`Pilote.recu_a`), puis depuis son dernier message ;
   un muet invalide ET arrête le palier tout de suite (`Pilote._garde_declenchee`). Test
   `test_travailleur_qui_ne_parle_jamais`.
2. `pod/campagne-v10-mac.sh` : un piège de sortie (`trap a_la_sortie EXIT`) posé avant la lecture des options ; toute
   sortie non nulle avant `LANCE=1` (juste avant le lancement), hors `--verifier` et hors de l'à sec, détruit les machines
   des fichiers de location donnés (vérifié) ou écrit une ALERTE. Tests `TestMacDetruitApresRefus` (faux loueur local) :
   option mal formée, refus, jamais avec `--verifier`.
3. `ETAT_MUET_S` porté à 30 s (150 états manqués ; retard de boucle p99 mesuré 1 ms en v10), arrêt du palier invalidé.
4. Hôte lu avec contrôle (code de retour et valeur non vide), sinon refus (et destruction).
5. Empreinte `1fe516aa…` commitée avec ce gel.
6. Page : « après une série admissible d'au moins 60 s », estimation, refus trop espacés, travailleur muet.

## Passe 3 (23/11, 19 h 59) : « non louable »

1. BLOQUANT : le piège de sortie du Mac ne connaît que les options déjà lues (option inconnue avant `--loc-a`).
2. BLOQUANT : `--a-sec` mal formé (un seul dossier) pose `A_SEC_A` avant l'erreur, et le piège saute la destruction.
3. IMPORTANT : le délai du muet compte depuis la réception ; une pause du pilote peut déclarer muet un travailleur actif.
4. MINEUR : la page n'est pas encore au même état que le gel (case de la graine, résultats).

Sol note aussi que les autres corrections sont présentes, qu'aucune fuite de clé ni réglage d'à sec transmis en vrai n'a
été trouvé, et que ses tests n'ont pas pu tourner dans son bac à sable (écriture dans /tmp interdite, `httpx` absent de son
interpréteur) : la suite est jouée ici.

### Suite (corrections, commit du 23/11 à 20 h 02)

1. Relevé préalable de tous les arguments (`--loc-a`, `--loc-b`, `--verifier`, `--a-sec`) avant l'analyse des options :
   le piège connaît les machines louées quelle que soit l'erreur (`test_option_inconnue_avant_la_location`).
2. Une invocation qui contient `--a-sec`, même mal formée, est une répétition à sec : ses fichiers de location sont
   simulés et rien n'est détruit (`test_jamais_a_sec_meme_mal_formee`). Une vraie campagne ne passe jamais `--a-sec`.
3. Risque restant écrit dans l'amendement § 4 : un faux muet ne coûte qu'un rejeu (le palier est « instrument »), jamais
   un faux chiffre ; un pilote arrêté 30 s ne mesurerait de toute façon plus rien de juste.
4. Page mise à l'état du gel (§ 8 et § 9) avec les résultats de la suite et de la répétition à sec.

## Passe 4 (23/11, 20 h 03) : « non louable »

1. BLOQUANT : `LANCE=1` avant de savoir si le lanceur (`pod/x30-26b-mac.sh`) accepte : il exige aussi `adaptateur.json`,
   la fusion de référence et l'enregistrement, que le Mac ne contrôlait pas ; une machine pouvait rester louée sans campagne.
2. IMPORTANT : le délai du muet compte depuis la réception ; une pause du pilote peut déclarer muet un travailleur actif.
3. MINEUR : la page n'est pas encore remplie (graine, tests, à sec).

### Suite (corrections, commit du 23/11 à 20 h 05)

1. Le Mac contrôle ces prérequis avant `LANCE=1` (refus, donc destruction de la machine louée). Un refus du lanceur après
   le lancement (relance tardive : la machine peut jouer encore, d'où aucune destruction) écrit maintenant une ALERTE dans
   `<nom>-ALERTE.txt` ; l'échéance absolue de la location (onstart de `pod/louer_vast.py`) borne sa dépense.
2. Le pilote lit le tube du travailleur avant de juger son silence, et une pause du pilote lui-même (plus de 5 s entre deux
   rondes de 0,5 s) décale les délais au lieu de déclarer muet (`test_un_etat_en_attente_sur_le_tube_n_est_pas_un_silence`).
3. Page remplie au gel (§ 8, § 9).

## Passe 5 (23/11, 20 h 06) : « non louable »

1. BLOQUANT : le lanceur (`pod/x30-26b-mac.sh`) a d'autres refus avant son lancement (enregistrement « dev », location,
   envois, volume) ; après `LANCE=1`, une machine pouvait rester louée sans campagne, avec seulement une alerte.
2. IMPORTANT : des retards répétés du pilote, chacun sous 5 s, pouvaient encore faire déclarer muet un travailleur actif.

### Suite (corrections, commit du 23/11 à 20 h 08)

1. Après la fin d'un lanceur, le Mac regarde si la séance est vraiment partie (`<nom>-<x>.lance`, écrit par
   `pod/essai-h100-mac.sh` une fois la séance lancée sur la machine) : sans ce fichier, rien n'a tourné et la machine louée
   est détruite (vérifié), ou une ALERTE est écrite ; avec lui (relance tardive), la machine joue et sa fin est la sienne.
   Le contrôle « enregistrement de développement » est aussi fait avant `LANCE=1`.
2. Tout retard du pilote sur sa ronde de 0,5 s (au-delà de 50 ms) est déduit du silence de chaque travailleur : le délai
   de 30 s ne compte que le temps où le pilote était là pour lire.

## Passe 6 (23/11, 20 h 09) : « non louable »

1. BLOQUANT : en forme 3, le contrôle de la passe 5 passait avant la fin du lanceur ; un refus plus tardif n'était pas vu.
2. BLOQUANT : l'absence de `.lance` ne prouve pas que rien n'a tourné (le lancement distant précède l'écriture du
   marqueur) : la correction de la passe 5 pouvait détruire une machine qui mesure.
3. IMPORTANT : des retards de moins de 50 ms, répétés, restaient comptés dans le silence.
4. IMPORTANT : la garde activée par défaut dans le générateur commun change le comportement des autres campagnes.
5. MINEUR : `bilan_journal` cessait de suivre la plus longue série après le déclenchement.

### Suite (corrections, commit du 23/11 à 20 h 12)

1. et 2. `apres_lanceur`, appelé après le `wait` de chaque lanceur : sans `.lance`, une destruction (vérifiée) seulement si
   le lanceur a écrit « x30 : REFUS : » (ses contrôles précèdent tout appel à `pod/essai-h100-mac.sh`, donc aucun lancement
   distant n'a été tenté) ; dans tout autre cas, jamais de destruction, une ALERTE dans `<nom>-ALERTE.txt`, et l'échéance
   absolue de la location borne la dépense.
3. Tout retard positif du pilote sur sa ronde est déduit.
4. `Config.garde_refus_s` vaut 0 par défaut (garde et détection du muet éteintes) ; seule la machine de la v10 passe
   `--garde-refus-s 60` (15 à sec).
5. La plus longue série est suivie pas à pas jusqu'au bout (test ajouté dans `test_bilan_journal_comme_le_23_11`).

## Passe 7 (23/11, 20 h 13) : « louable »

Sol : aucun point bloquant, important ou mineur nouveau. Les corrections des passes 1 à 6 sont présentes : la garde attend
les états des travailleurs avant de juger la série, les refus sont conservés si leur envoi échoue, le silence d'un
travailleur arrête le palier comme panne de l'instrument, la garde reste éteinte par défaut hors de la v10, le Mac traite
chaque lanceur après sa fin et distingue un refus préalable au lancement d'un cas où la séance a pu partir. La suite des
tests et la répétition à sec sont jouées par l'orchestrateur (résultats dans `pod/page-depense-v10-relance.md` § 9).
