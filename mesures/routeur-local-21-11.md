# Routeur du 21/11 au soir : plusieurs processus et connexions à 2 s, prouvés sur un banc local sans GPU

> Travail gratuit, rien de loué. Constat de départ : `mesures/lfm2-instances-21-11.md` § 4.4 (un seul processus Python,
> 100 % d'un cœur vers 95 à 100 appels/s, sous les 102 qu'il faut à 963 clients/min) et § 4.5 (27 erreurs d'agent, des
> `httpx.ReadError` du routeur vers vLLM). Bancs joués sur le Mac (Apple M5, 10 cœurs : 4 rapides, 6 économes), un banc
> sous Linux dans un conteneur (8 cœurs du même Mac). Bruts hors dépôt :
> `/private/tmp/claude-501/-Users-moi-Desktop-Code-Projets-agent-sous-charge/a0f60e15-94d0-4e9c-92c3-46df3fba7a1c/scratchpad/banc/`
> (`micro/`, `reel/`, `linux/`). Relectures de Sol : `banc/relecture{,2,3}-routeur-sol-21-11.md` (la troisième :
> « bon pour l'atelier »).

## 1. En une ligne
**Le nouveau routeur (6 processus) sert 302 appels/s avec le vrai générateur, zéro erreur, là où l'ancien sature
(264 servis, 533 erreurs) ; sur le banc minime, un seul processus s'effondre dès 200 appels/s ; en rafales qui reproduisent la panne de l'essai LFM2, l'ancien rend 16 erreurs 500
(`httpx.ReadError`), le nouveau aucune.** Sur la machine louée, l'ancien plafonnait vers 95 à 100 appels/s par cœur ;
6 processus répartis par le noyau (SO_REUSEPORT, vérifié sous Linux § 4 : le plus chargé à 1,15 fois la moyenne)
devraient y tenir de l'ordre de 500 appels/s, environ cinq fois les 102 nécessaires (estimation, à relever en séance). Rien ne change pour le 26B à ses débits (§ 6).

## 2. Ce qui a changé
- **`charge/routeur.py --processus N`** : un superviseur lance N processus uvicorn sur le même port et les relance s'ils
  meurent (pas ceux qu'un SIGTERM arrête : l'arrêt d'un arbre ; six morts de suite au démarrage arrêtent tout). Sous
  Linux, une prise SO_REUSEPORT par processus : le noyau répartit les connexions par hachage. Ailleurs (macOS, où
  SO_REUSEPORT donne tout à une seule prise, vérifié), une prise commune. Le choix de l'instance ne change pas (même
  hachage de `X-Conversation` ou du début du prompt, sans état). `--processus 1` (défaut) : un seul processus, comme avant.
- **Ce que l'ancien faisait, gardé** : `/metrics` réunies, `/health`, `/v1/models`, `/tokenize`, `--mesures` et
  `--traces` (un fichier commun en ajout, `X-Request-Id` qui porte le pid). `/routeur` réunit tous les processus par un
  registre tenu par le superviseur : chaque processus lui envoie ses cumuls chaque seconde ; un processus mort garde ses
  comptes jusqu'à son dernier envoi ; les conversations distinctes sont comptées une fois (renvoyées jusqu'à l'accusé,
  retirées par identité). En plus : `erreurs` par instance et par type, `processus` (vivants, morts, en retard, partage,
  ancienneté du dernier envoi des morts), `incomplet`, `requetes_par_processus`. `charge/cloture.py` saute une fenêtre où
  un processus meurt ou dont un relevé est incomplet ; `charge/sondes.py` donne une ligne par processus du routeur (rôle
  « routeur »), pour que le détecteur de fil saturé de la clôture les voie toujours.
- **Les déconnexions** : le routeur ne garde plus une connexion inactive vers vLLM que 2 s (`--expiration-s`, vLLM la
  referme à 5 s) ; une connexion qui ne s'établit pas (ConnectError, ConnectTimeout : rien n'est parti) est retentée une
  fois (`retries=1` de httpx, limité à ces deux erreurs, vérifié dans httpcore et par Sol). Aucune autre erreur n'est
  retentée : une requête que vLLM a pu recevoir n'est jamais renvoyée (test : un amont qui lit puis coupe reçoit la
  requête une seule fois).
- **`pod/atelier/servir.sh`** lance le routeur avec `--processus ${ROUTEUR_PROCESSUS:-6}`. Les autres scripts (campagne
  v9, clôture, mise au point) gardent un seul processus ; ils prennent la correction des connexions.
- **Bancs** : `charge/banc_routeur.py` (amonts minimes en asyncio, client en boucle ouverte, motif continu ou rafales,
  direct sans routeur pour la référence) et `charge/banc_routeur_reel.py` (faux vLLM `charge.faux_agent` à connexions
  refermées à 5 s, nouvelle option `--keep-alive-s`, et `charge.moteur_multi` en rejeu, 6 travailleurs, uvloop).

## 3. Banc minime sur le Mac (amonts minimes, 3 instances, corps de 6 000 jetons, 14 morceaux par réponse)
Fenêtre 25 s après 5 s de chauffe. « Ajouté » : premier octet p99 moins celui du client qui vise les instances
directement au même débit. CPU : processus et enfants, en % d'un cœur.

| Routeur | Débit demandé | Servis/s | Erreurs | Premier octet p50 / p99 (ms) | Ajouté p99 (ms) | CPU moy. / max |
|---|---|---|---|---|---|---|
| direct (référence) | 150 / 200 / 300 | 147 / 199 / 298 | 0 | 21,0 / 22,9 ; 20,8 / 22,5 ; 20,7 / 22,3 | 0 | |
| ancien | 100 | 96,6 | 0 | 23,0 / 30,8 | 7,7 | 27 / 29 |
| ancien | 150 | 147,4 | 0 | 24,4 / 72,1 | 49,1 | 44 / 55 |
| ancien | 200 | **69,3** | **3 244** | 5 248 / 17 551 | 17 529 | 76 / 86 |
| ancien | 300 | **67,3** | **6 624** | 5 594 / 24 978 | 24 956 | 75 / 83 |
| nouveau, 1 processus | 150 | 147,4 | 0 | 23,7 / 53,9 | 31,0 | 41 / 47 |
| nouveau, 1 processus | 200 | **91,8** | **2 748** | 6 143 / 22 408 | 22 386 | 74 / 83 |
| nouveau, 4 processus | 150 | 147,4 | 0 | 22,4 / 27,0 | 4,1 | 42 / 47 |
| nouveau, 4 processus | 200 | 199,0 | 0 | 22,7 / 36,3 | 13,7 | 60 / 83 |
| nouveau, 4 processus | 300 | **298,0** | **0** | 22,7 / 41,1 | **18,8** | 90 / 139 |

- Un seul processus, ancien ou nouveau, s'effondre entre 150 et 200 appels/s sur un cœur rapide du M5 : le coût par
  requête du code n'a pas changé (27 % à 100/s pour les deux), c'est le processus unique qui plafonne. Son CPU reste
  vers 75 % alors qu'il ne suit plus : la boucle est pleine (lectures, analyses HTTP, flux), le relevé par seconde ne
  monte pas à 100 %. Les erreurs du Mac sont surtout des connexions refusées (file d'écoute de macOS bornée à 128) ; sur
  Linux (4 096) ce serait de l'attente, comme les rafales vues le 21/11.
- Sur la machine louée, le même processus plafonnait vers 95 à 100 appels/s : son cœur fait environ la moitié d'un cœur
  rapide du M5 pour ce travail. 6 processus y donnent de l'ordre de 500 appels/s (§ 4), à vérifier sur place (§ 8).
- Répartition entre processus avec la prise commune de macOS : inégale (à 300/s : 4 651, 2 471, 1 509 et 289
  requêtes) ; le processus le plus chargé en prend la moitié. Sous Linux, SO_REUSEPORT répartit (§ 4).

### Rafales (la panne de l'essai LFM2) : une seconde à 300 appels/s, puis 4,5 à 5,5 s de silence, 140 s
| Routeur | Envoyées | Erreurs | dont 500 (`httpx.ReadError` vers l'amont) | Premier octet p99 |
|---|---|---|---|---|
| ancien | 7 153 | 89 | **16** (journal du routeur : 16 `httpx.ReadError`) | 3 663 ms |
| nouveau, 4 processus | 7 153 | **0** | **0** | 32 ms |

Les connexions restent inactives à peu près le temps que l'amont les referme (5 s) ; l'ancien les reprend au moment où
elles meurent, comme le 21/11 (« partout où le trafic oscille », toutes les ≈ 10,5 s). Le nouveau ne garde une connexion
inactive que 2 s : aucune erreur. Les 73 autres erreurs de l'ancien sont des connexions refusées par la file d'écoute
pendant ses rafales lentes (macOS).

## 4. Sous Linux (conteneur, 8 cœurs) : la répartition par SO_REUSEPORT
Alpine, Python 3.14 ; uvicorn 0.38.0, starlette 0.49.3, httpx 0.28.1 et leurs dépendances pures prises dans le venv du
banc (les versions de la machine louée), aiohttp, psutil et uvloop d'Alpine. Même banc minime, 300 appels/s, 4 processus.

| Routeur | Servis/s | Erreurs | Premier octet p50 / p99 (ms) | CPU moy. / max | Requêtes par processus |
|---|---|---|---|---|---|
| nouveau, SO_REUSEPORT | 298,0 | **0** | 22,9 / 26,8 | 91 / 102 | **2 553, 2 277, 2 199, 1 891** |
| nouveau, prise commune | 298,0 | 0 | 23,2 / 29,9 | 92 / 103 | 4 331, 1 870, 1 730, 989 |
| ancien | 297,3 | 18 (13 HTTP 500) | **40 045 / 53 213** | **100 / 101** | |
| ancien, 450 appels/s | 416,5 | 877 | 49 828 / 83 330 | 100 / 101 | |

- **SO_REUSEPORT répartit** : le plus chargé des quatre fait 1,15 fois la moyenne (prise commune : 1,9 fois). Le même
  essai à quatre processus Python nus (accept seul, 2 000 connexions) donnait 473 à 512 par processus sous Linux,
  tout à un seul sous macOS (0, 0, 0, 2 000).
- **L'ancien sous Linux** : à 100 % d'un cœur, il n'est plus refusé (file d'écoute de 4 096) mais met les requêtes en
  attente : 40 s de premier octet au p50, et 13 erreurs 500 de connexions mortes, la signature du 21/11.
- Sur la machine louée (cœurs environ deux fois plus lents pour ce travail), 6 processus à 1,15 fois la moyenne au plus
  chargé : le plus chargé passe 100 % d'un cœur vers 6 × 95 / 1,15 ≈ 500 appels/s ; 300 appels/s le laissent vers 60 %.
  Estimation, pas une mesure.

## 5. Banc avec le vrai générateur (`charge.moteur_multi`, rejeu de la répétition à sec, 4 faux vLLM)
Rejeu de l'enregistrement de la répétition à sec du 21/11 (16 conversations, 194 appels, ≈ 12,4 appels par client),
facteur de réflexion 0,12, chauffe 30 à 60 s, fenêtre 60 s, vidage 60 s ; routeur avec `--mesures --traces` comme
l'atelier. Faux vLLM : `--vitesse 100`, connexions inactives refermées à 5 s. Erreurs : tout l'essai ; les appels encore
en vol à la fin du vidage, coupés par le générateur, sont comptés à part (0 à 3).

| Routeur | Clients/min | Appels servis/s | Erreurs | Premier token client p50 / p99 (ms) | Durée d'appel p99 (ms) | CPU du routeur moy. / max | Retard d'envoi p99 (ms) |
|---|---|---|---|---|---|---|---|
| nouveau, 6 processus | 725 | 147,4 | 0 | 5,0 / 9,3 | 23 | 70 / 96 | 2,8 |
| nouveau, 6 processus | 965 | 199,0 | 0 | 6,3 / 72,9 | 190 | 121 / 194 | 2,9 |
| nouveau, 6 processus | 1 450 | **302,0** | **0** | 18,3 / 243,9 | 554 | 245 / 278 | 3,6 |
| ancien | 725 | 147,3 | 0 | 5,8 / 19,6 | 30 | 47 / 55 | 2,8 |
| ancien | 965 | 199,4 | 0 | 7,7 / 115,2 | 123 | 62 / 85 | 2,7 |
| ancien | 1 450 | **264,3** | **533** (476 ConnectError, 56 AttributeError de httpx sur une connexion coupée, 1 ReadError) | **459,4 / 672,9** | 678 | 85 / 90 (saturé) | 2,6 |

- Avec le vrai générateur, l'ancien tient encore 200 appels/s sur le Mac (il garde moins de connexions ouvertes que le
  client du banc minime) mais sature à 300 : 264 servis par seconde, 533 conversations en « erreur_agent », premier
  token p50 à 459 ms, CPU bloqué vers 85 %. Le nouveau sert les 302 sans erreur.
- À 1 450/min, tout le Mac est pris : générateur ≈ 400 % (6 travailleurs), routeur ≈ 245 %, quatre faux vLLM ; la hausse
  du premier token p99 (244 ms) vient en partie des faux vLLM et du partage des 10 cœurs, que ce banc ne sépare pas
  (le § 3 isole le routeur seul : + 19 ms au p99 à 300/s).
- Le nouveau routeur dépense plus de CPU par appel que l'ancien à 150/s (70 % contre 47 %) : six boucles, l'envoi des
  cumuls chaque seconde, les échanges entre processus. Sans effet sur le débit, à garder en tête pour la place des cœurs.
- Contrôles du nouveau : `/routeur` réunit les six processus (6 vivants, 0 mort, 0 en retard), la somme de ses requêtes
  égale exactement les lignes de traces (20 983, 28 427 et 42 402) ; aucune erreur dans `erreurs`.

## 6. Rien ne change pour le 26B
- Ses débits (535 à 707 clients/min, 57 à 75 appels/s) sont sous ce que l'ancien tenait déjà ; le nouveau y ajoute
  quelques millisecondes au p99 au plus (§ 3, 100 et 150 appels/s : + 3,8 et + 4,1 ms contre + 7,7 et + 49 ms pour
  l'ancien).
- Répétition à sec `/bin/bash pod/x30-26b-a-sec.sh` (atelier complet, lancée seule, 37 min) : **réussie, 29/29**
  (`~/.cache/agent-sous-charge/a-sec-x30/20261122-003432`). Les dix services de l'atelier y ont démarré le routeur à 6
  processus ; aucune erreur dans leurs `routeur.log` ; 190 relevés `/routeur` de la collecte, aucun « incomplet », aucun
  processus mort ; chaque arrêt par `servir.sh arreter` vérifié par l'atelier (processus et ports), aucun orphelin après.
- Suite complète des tests (`charge/tests/test_*.py`, lancée seule) : **699 tests, verts** (1 sauté, comme avant), dont
  14 pour le routeur : affinité et flux à 1 et 3 processus, réunion de `/routeur`, traces des trois processus dans un
  fichier (identifiants uniques, autant de lignes que de requêtes), relance d'un processus tué (ses comptes gardés),
  processus arrêté par SIGTERM non relancé, arrêt du superviseur sans orphelin, requête partie jamais renvoyée, registre,
  accusés entrelacés.

## 7. Relectures de Sol
1. « pas bon » : compteurs perdus à la relance (lecteurs de fenêtre faussés), conversations neuves perdues si leur
   transfert échoue, bancs qui laissent des orphelins. Corrigé : registre du superviseur, renvoi jusqu'à l'accusé, arrêts
   en `finally`.
2. « pas bon » : deux accusés entrelacés retiraient une conversation jamais transmise (retrait par position), clients du
   banc sans SIGKILL. Corrigé : retrait par identité (test), arrêts complets et vérifiés ; repris aussi : CPU par
   processus du routeur, fenêtre sautée sur tout relevé incomplet.
3. **« bon pour l'atelier »**, aucun bloquant ; deux points repris (ancienneté des morts horodatée à l'instantané, textes
   alignés) ; reste à faire selon Sol : tests du client suspendu et du vrai `servir.sh arreter` (couvert ici par la
   répétition à sec).

## 8. Ce qui reste, et les limites
- **Le banc n'est pas la machine louée** : 10 cœurs (4 rapides) au lieu de 28 ; le plafond de 300 appels/s y est montré,
  pas celui de la machine louée. La première séance qui passe 100 appels/s doit relever le CPU par processus du routeur
  (lignes `routeur_p1` à `routeur_p6` de la collecte) et `requetes_par_processus` pour confirmer la répartition.
- **Pas de sonde du temps entre l'envoi du client et la lecture par le routeur** (§ 5 de la mesure du 21/11) : le banc
  minime la mesure de l'extérieur (« ajouté »), le routeur ne la mesure toujours pas lui-même.
- **Mac** : la prise commune répartit mal ; elle ne sert qu'aux répétitions à sec.
- Levier non pris : le parseur HTTP httptools (absent du venv, h11 en Python pur) diviserait sans doute le coût par
  requête ; il demande un paquet de plus sur la machine.
