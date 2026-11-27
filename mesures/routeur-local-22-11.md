# Routeur du 22/11 : attente propre, arrêt réel, clients bloqués, plafond estimé (travail gratuit, rien de loué)

> Suite de `mesures/routeur-local-21-11.md` § 8. Sur le Mac, sans GPU, pendant la location 1 (qui sert le routeur depuis
> un instantané déjà envoyé : rien ici ne la touche). Code : `charge/routeur.py` ; tests : `charge/tests/test_routeur_22_11.py` ;
> relectures de Sol : `banc/relecture4-routeur-sol-22-11.md` (« pas bon » : un blocage dans le nouveau protocole),
> `banc/relecture5-routeur-sol-22-11.md` (« bon pour l'atelier »). Bruts hors dépôt :
> `/private/tmp/claude-501/-Users-moi-Desktop-Code-Projets-agent-sous-charge/a0f60e15-94d0-4e9c-92c3-46df3fba7a1c/scratchpad/banc22/`.

## 1. En quatre lignes
1. **Attente propre** : `--mesures` ajoute « boucle_par_processus » à `/routeur` (retard moyen, au plus haut et par tranche
   des réveils d'une sonde de 50 ms, par processus). Sain : retard moyen 0,6 à 1,0 ms, au plus 29 ms (un processus sur quatre,
   150 appels/s). Saturé : 190 à 220 ms de moyenne, 1,2 à 3,0 s au plus. Mesure indirecte (§ 2).
2. **Arrêt réel** : le vrai `pod/atelier/servir.sh arreter` (carte et démon MPS simulés) emporte superviseur, 3 processus,
   parent et 2 instances (8 processus, une réponse en cours) en 1,8 à 4,7 s ; aucun orphelin, 5 ports libres, dossier des
   prises Unix retiré, fichiers de pid retirés.
3. **Clients bloqués** : deux trous trouvés et comblés. uvicorn n'armait son délai d'inactivité qu'**à la fin d'une
   réponse** : une connexion muette ou un en-tête commencé restait ouvert **sans borne**, et un corps de requête qui
   n'arrivait pas attendait sans fin. Maintenant : muette fermée à 120 s (réglage d'avant), en-tête inachevé et corps
   incomplet à 60 s (408). Les autres clients ne sont jamais gênés.
4. **Plafond sur 28 cœurs** : **estimation, pas une mesure** : ≈ 100 appels/s par processus sur la machine louée
   (mesuré le 21/11), soit ≈ 520/s à 6 processus et ≈ 90/s de plus par processus ajouté tant qu'il reste des cœurs libres
   (§ 5). La mesure locale à plusieurs nombres de processus n'a pas pu être faite (§ 5).

## 2. Attente propre du routeur (trou 1)
**Ce qui est mesuré.** Chaque processus lance, sous `--mesures` seulement, une sonde qui dort 50 ms et note de combien de
temps elle se réveille en retard. Ce retard est le temps qu'un événement prêt (des octets arrivés sur une prise) attend
avant que la boucle du processus le prenne, puisque la boucle est occupée à d'autres requêtes. `/routeur` rend, par pid :
réveils, retard moyen et au plus haut (ms), réveils par tranche (≤ 1 ms, ≤ 5, ≤ 20, ≤ 100, au-delà). Coût : 20 réveils par
seconde et par processus, un compteur de plus dans l'envoi à la seconde ; défaut inchangé (rien de plus sans `--mesures`,
testé).

**Limite dite.** Ce n'est pas le temps entre l'arrivée sur le socket et la lecture : le retard avant l'`accept` dans la
file d'écoute du noyau n'est pas vu (le noyau ne date pas les octets que le routeur lit). Pour cela, la mesure de
l'extérieur reste « premier octet moins la référence directe » (`charge/banc_routeur.py`).

**Résultats** (banc minime, 4 processus, 150 appels/s, 143,7 servis/s, 0 erreur, 04 h 14, avant que le Mac soit saturé
par d'autres travaux) :

| Processus | Réveils | Retard moyen (ms) | Au plus (ms) | Tranches ≤ 1 / 5 / 20 / 100 / plus |
|---|---|---|---|---|
| 1 | 677 | 0,60 | 4,9 | 534 / 143 / 0 / 0 / 0 |
| 2 | 672 | 0,96 | 4,5 | 383 / 289 / 0 / 0 / 0 |
| 3 | 675 | 0,79 | 29,2 | 542 / 121 / 9 / 3 / 0 |
| 4 | 676 | 0,71 | 2,8 | 488 / 188 / 0 / 0 / 0 |

(Cumul de tout l'essai, chauffe comprise ; la prise commune de macOS donne 1 078, 98, 2 815 et 337 requêtes aux quatre : la
charge est inégale, et le processus qui en prend le plus est celui qui a 29 ms au plus.) Un routeur au repos donne déjà 1,6 ms
de moyenne sur ce Mac chargé (2 processus, 104 réveils) : sous 2 ms, c'est le plancher de la minuterie, pas du routeur.
**Sensibilité prouvée** : un corps de 3 millions de nombres (`json.loads` garde la boucle) fait monter le retard au plus
haut au-delà de 30 ms (test). **À l'inverse**, deux essais du banc joués alors que le Mac était saturé par d'autres
travaux (charge machine 300 sur 10 cœurs : lecture de voix, VM, autres séances) donnent 186 à 222 ms de moyenne et 1,2 à
3,0 s au plus par processus, et un débit servi de 65 et 78 appels/s : la sonde voit l'engorgement. Ces deux essais ne
disent rien du routeur lui-même.

À relever en séance : `boucle_par_processus` du dernier `/routeur` (déjà collecté chaque seconde par la clôture) ; un
processus dont plus de 5 % des réveils dépassent 20 ms est saturé.

## 3. Arrêt réel (trou 2)
Test `TestArretReel` : un routeur `--processus 3` et deux instances (enfants d'un bash, comme le parent de
`$W/vllm.pid`), une réponse en cours (un amont à 400 morceaux espacés de 0,5 s, client resté connecté), puis
`bash pod/atelier/servir.sh arreter` avec `CARTE=faux` (pas de nvidia-smi) et un `MPS_DIR` vide, verrou noyau de la carte
pris pour de bon. Vérifié : code 0 et « service arrêté » au journal ; aucun des 8 processus (hors zombies : ici le test est
le parent, il les récolte, comme init sur la machine) ; les ports `PORT` à `PORT + 4` ne répondent plus et se lient ;
`vllm.pid` et `routeur.pid` retirés ; le dossier `/tmp/routeur-*` du routeur retiré. Durée : 1,8 s (premier essai), 4,7 s
(autres). Ce que le test ne couvre pas : la mémoire de la carte (simulée), le démon MPS réel, Linux (`setsid`, `flock`).

## 4. Clients bloqués (trou 3)
**Constat avant correction** (uvicorn 0.38, `charge/routeur.py` d'avant) : une connexion ouverte sans rien envoyer n'était
jamais fermée par le routeur (le délai `timeout_keep_alive` ne s'arme qu'à la fin d'une réponse, `h11_impl.py`
`on_response_complete`) ; idem un en-tête commencé ; un corps annoncé et jamais complet gardait le gestionnaire en attente. Un
client qui ne lit pas, lui, n'a aucun effet sur les autres (tout est asynchrone) et le délai d'inactivité ferme sa connexion
une fois la réponse partie.

**Changements** (`charge/routeur.py`, justifiés par ce constat ; chacun a un réglage) :
- `H11Borne`, sous-classe du protocole h11 d'uvicorn (chargée par le nom `charge.routeur:H11Borne`) : une connexion neuve sans
  octet est fermée après `--inactif-client-s` (120 s par défaut, la valeur d'`timeout_keep_alive` d'avant) ; une requête dont
  l'en-tête n'est pas fini l'est après `--lecture-s` (60 s), **échéance fixe prise au premier octet** (un octet de temps en
  temps ne la repousse pas), y compris pour un en-tête partiel venu en pipeline avec la requête précédente (blocage trouvé
  par Sol à la première relecture). Une réponse en cours n'a jamais de minuteur.
- `--lecture-s` aussi sur le corps (`/v1/*`, `/tokenize`) : 408 « corps incomplet », `connection: close`, rien n'est parti vers
  une instance ; compté dans `clients_lents` de `/routeur` (seulement s'il est non nul).
- **Changement de comportement par défaut, justifié** : une connexion muette est fermée à 120 s (avant : jamais) ; en-tête ou
  corps inachevé à 60 s (avant : jamais). Un vrai corps (35 Ko, en local ou sur le réseau de la machine) arrive en
  millisecondes. Remède si un client légitime était plus lent : `--lecture-s 0` rend l'ancien comportement.

**Tests** (`TestClientsBloques`, réglés à 2 s ; `TestPipelineEtReutilisation`, 30 s d'inactivité et 2 s de lecture) :
connexion muette fermée et 10 autres requêtes servies chacune sous 1 s ; corps incomplet : 408, connexion fermée, aucune des
requêtes bloquées partie vers l'amont (seules les 10 requêtes des autres clients) ; en-tête inachevé fermé ; en-tête au compte-gouttes
(un octet toutes les 0,5 s) fermé quand même ; en-tête partiel en pipeline fermé à 2 s et non à 30 ; client qui ne lit pas ;
100 connexions muettes ouvertes à la fois, toutes fermées, 10 requêtes servies sous 1,5 s ; requête lente mais complète
(0,5 s entre morceaux) servie ; connexion réutilisée cinq fois puis après 3 s de repos ; réponse de 4 s sous un délai de 2 s
non coupée ; `/tokenize` incomplet : 408.

**Non mesuré, non couvert** : le délai réel par défaut (120 s) n'a pas été attendu (le mécanisme est le même réglage, testé à
2 s) ; un client qui ne lit jamais une réponse assez grosse pour remplir les tampons du noyau (le test envoie une
réponse minuscule : pas de vraie contre-pression, dit par Sol) : le flux resterait alors ouvert, sans délai d'écriture ;
pour les réponses de l'agent (quelques Ko) cela n'arrive pas.

## 5. Plafond du routeur sur la machine louée, 28 cœurs (trou 4)
**Ce qui n'a pas pu être fait.** La matrice prévue (1, 2, 3, 4, 6 et 8 processus, plusieurs débits, 17 essais de 30 s) a
été lancée à 04 h 14 ; le premier essai (4 processus, 150 appels/s) est propre (143,7 servis/s, 0 erreur, CPU moyen 50 %
d'un cœur, soit **3,5 ms de CPU par appel** pour un routeur avec `--mesures`) ; dès le deuxième le Mac s'est saturé par des
travaux d'autres sessions (charge machine de 87 à 345 sur 10 cœurs : lecture de voix, VM, `vllm` CPU, audits), et tous les
essais suivants (1 processus à 100, 150 et 200/s ; 2 à 150, 250, 350 ; 3 à 250 et 350 ; 4 à 300, 450, puis 100 ; 6 à 300) ne
servent que 24 à 78 appels/s avec 29 à 85 % d'erreurs : **ils ne mesurent pas le routeur et sont écartés** (c'est la sonde de
boucle qui montre l'engorgement, § 2). À refaire sur un Mac au repos : le script de la matrice est dans le dossier des bruts (`matrice.sh`, un essai par ligne,
`run.sh <processus> <débit> [sans]`) ; commandes du banc : § 3 de `routeur-local-21-11.md`.

**Estimation à partir de mesures déjà faites (déclarée comme telle).**
- Machine louée, un processus (21/11, `lfm2-instances-21-11.md` § 4.4) : 100 % d'un cœur vers 95 à 100 appels/s : ≈ 10 ms
  de CPU par appel, routeur avec traces et mesures.
- Mac M5, vrai générateur, 6 processus (21/11, § 5) : 245 % pour 302 appels/s : 8,1 ms par appel ; banc minime : 2,7 à
  3,5 ms par appel. Le cœur de la machine louée fait donc environ 2 à 3 fois moins que celui du M5 pour ce travail.
- Répartition par SO_REUSEPORT sous Linux : le plus chargé à 1,15 fois la moyenne (21/11, § 4, 4 processus, beaucoup de
  connexions) ; avec peu de connexions longues (une par client keepalive), l'écart peut être plus grand.

| Processus | Plafond estimé (appels/s) | Calcul |
|---|---|---|
| 6 (atelier) | ≈ 520 | 6 × 100 / 1,15 |
| 8 | ≈ 700 | 8 × 100 / 1,15 |
| 12 | ≈ 1 040 | 12 × 100 / 1,15 |
| 20 | ≈ 1 740 | borne : cœurs libres, voir ci-dessous |

Hypothèse : le débit croît avec le nombre de processus tant qu'il reste des cœurs libres. Sur 28 cœurs, il faut en garder
pour les 1 à 4 moteurs vLLM (un cœur chacun, plus les fils d'API et de tokenisation), le générateur de charge s'il est sur la
même machine (≈ 400 % pour 1 450 clients/min sur le Mac), la collecte : on ne peut pas compter sur plus de 15 à 20 processus
de routeur utiles, et le régime pratique est quelques processus de plus que 6 si la sonde de boucle les dit saturés. Besoin
connu : 102 appels/s pour 963 clients/min (`lfm2-instances-21-11.md`) ; 6 processus donnent environ cinq fois cela.
**À vérifier en séance** : les lignes `routeur_p1…p6` de la collecte, `requetes_par_processus` et `boucle_par_processus` ;
plus de 5 % de réveils au-delà de 20 ms sur un processus : monter `ROUTEUR_PROCESSUS`.

## 6. Ce qui a été relu et vérifié
- Sol, première relecture : **pas bon** : (a) une échéance d'en-tête repoussée à chaque octet, (b) un en-tête partiel en
  pipeline qui héritait du délai d'inactivité (120 s au lieu de 60), (c) `/tokenize` sans délai de corps, et des tests
  fragiles (dossier des prises relevé après le lancement). Tout corrigé, avec un test pour chacun.
- Sol, deuxième relecture : **bon pour l'atelier**, aucun nouveau bloquant ; limites : suite complète et Linux à six processus
  non exécutés par lui, pas de vraie contre-pression dans le test du client qui ne lit pas.
- Tests : 16 nouveaux (`charge/tests/test_routeur_22_11.py`), verts. Suite complète (771 tests, 27 min, Mac saturé à charge 360) :
  deux échecs. (1) `test_copie_archive.test_debit_surestime_reprise_au_decalage` (débit de copie mesuré) : échoue aussi sur master
  intact lancé seul sous la même charge, sans rapport avec le routeur. (2) mon essai à 300 connexions muettes : refusées par la file
  d'écoute de macOS (128) ; ramené à 100. Les tests du routeur (30) rejoués après : verts.
- Pas fait : un essai sous Linux à six processus avec le nouveau protocole (le conteneur du 21/11 n'est plus là) ; le
  protocole `H11Borne` force h11 (le même qu'`auto` choisit sur la machine, où `httptools` est absent) ; si `httptools` y
  était installé un jour, le routeur resterait en h11.
