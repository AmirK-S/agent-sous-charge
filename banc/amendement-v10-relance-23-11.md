# Amendement du protocole v10 : la relance après l'incident de l'instrument (23/11/2026, avant la relance)

> Écrit le 23/11 au soir, après la séance `campagne-v10-20261123-1716` et avant toute relance (rapport :
> `mesures/v10-23-11.md`). Résumé dans le bloc v10 de `banc/PROTOCOLE.md`, § 8. Il ne change **rien** de ce qui juge le
> candidat (le 26B réparé v2 avec son contrôle avant envoi, les paliers 615 puis 523 en descendant, la porte, la règle
> sémantique, les critères d'un palier, la phrase) : seulement l'instrument (les robots, leur clé, leur registre) et le
> classement d'un palier où l'instrument a lâché. Code : `charge/garde_robots.py`, `charge/cle_openrouter.py`,
> `charge/marches_outils.py` (`instrument_dominant`, `palier_etat_v10`), `charge/moteur.py` et `charge/moteur_multi.py` (la
> garde), `charge/robots.py` (le registre), `pod/atelier/campagne-v10.sh`, `pod/campagne-v10-mac.sh` ; tests
> `charge/tests/test_relance_v10.py` ; répétition à sec `pod/campagne-v10-a-sec.sh` (un palier aux robots refusés).

## 1. Ce que la première séance devient

- **Tentative du 23/11 : instrument, aucune conclusion.** 615/min n'est ni validé ni rejeté par le candidat (deux passages
  tombés pour la clé des robots), 523/min non joué. Elle est publiée telle quelle, avec tout ce qu'elle a mesuré
  (`mesures/v10-23-11.md`), jamais comme un chiffre.
- **Rien ne se mélange** : la relance est une campagne entière (porte, rampe, paliers), et son chiffre ne vient que d'elle.
  Les tentatives du 23/11 ne comptent ni comme rejeux de 615 ni dans aucune moyenne.

## 2. La graine

Règle du protocole (§ 5, « machine perdue avant tout verdict de palier ») : instrument, puis **une nouvelle campagne =
nouvelle page de dépense, nouvelle graine tirée et commitée** ; une graine ne se retire jamais. La séance du 23/11 est
exactement ce cas (aucun verdict du candidat), et sa graine a servi : les clients qu'elle tire (tâches, graines par
conversation, instants) sont écrits dans les journaux de p615 et p615-2, que nous lisons. Donc :

- `officielle-v10` reste telle quelle (`~/.cache/agent-sous-charge/graines/officielle-v10.json`, empreinte
  `4ceae4b80aecdc708f1804bfd9c987d5a7d6e91645bfac2d4b80eb5dad52f50d`, gardée ici et dans l'historique git) ;
- **`officielle-v10-2`** est tirée au gel de cette relance (`python -m charge.calendrier tirer --nom officielle-v10-2`,
  fait le **23/11 à 19 h 50**, gardée dans `~/.cache/agent-sous-charge/graines/officielle-v10-2.json`, empreinte
  `1fe516aab1eb257c20d1884afaf435a7c3c849af977254a9219432a31b2f6f8c` ; location au plus tard le 25/11 à 19 h 50),
  son empreinte remplace la précédente dans `banc/graine-officielle-v10.txt` (le fichier que le Mac compare), et le Mac
  est lancé avec `--graine officielle-v10-2`. Elle sert au calme ciblé et aux paliers ; le calme garde la graine v8 révélée
  (appariement à la référence), comme avant ;
- la règle des 48 h tient : au-delà, une graine `officielle-v10-3` sous un nouveau nom, empreinte commitée, même chemin.

## 3. Le classement d'un palier (remplace la condition « toutes les autres conditions tiennent »)

**Convention de la relance v10**, appliquée par `charge.marches_outils.palier_etat_v10` (la machine de la v10 l'appelle) ;
les autres campagnes (marches, clôture, r1, mise au point) gardent `palier_etat` tel quel. Un palier est **« instrument »**,
quelles que soient ses autres conditions, et avant même « valide », si (`instrument_dominant`) :

1. la garde des robots l'a interrompu (§ 4) ;
2. ou le générateur l'a invalidé (travailleur mort ou muet, tube fermé, file saturée : événement « palier / invalide ») ;
3. ou les robots ont été refusés en continu pendant le palier (série persistante, même règle que la garde, relue sur le
   journal par `charge.analyse` : champ `refus_robots`) ;
4. ou **plus de 1 % des clients de la fenêtre** sont tombés pour l'instrument.

Sinon, la règle d'avant : « valide » si tout tient ; « instrument » si l'instrument est en cause et que tout le reste tient ;
« rejete » sinon.

**Pourquoi 1 %** : c'est le seuil des pannes (v7 § 7, `charge.analyse` `pannes_max`). Une conversation tombée pour
l'instrument n'est pas observée : elle aurait pu finir en panne ou non. Au-delà de 1 %, les seules conversations manquantes
peuvent renverser le critère des pannes dans un sens comme dans l'autre, et une panne de cette taille change la charge
elle-même (p615-2 : 58,7 % des clients refusés pendant 19 minutes, puis tous les robots repartis d'un coup en pleine
fenêtre). Sous 1 %, un échec du candidat sur un autre critère reste à lui (un rejet par les pannes, par exemple, ne peut
que s'aggraver avec les conversations manquantes). Un palier « valide » exigeait déjà zéro conversation tombée.

**Ce que ce seuil ne démontre pas** (Sol, passe 1) : sous 1 %, des clients manquants peuvent encore peser sur un autre
critère (le tour p95, la stabilité) ; un rejet à 0,9 % de clients tombés reste donc attribué au candidat par convention,
pas par preuve. Le cas est rare (aucun palier v9 ni v10 entre 0 et 1 % de clients tombés pour l'instrument hors de cette
séance) et il est publié : chaque palier écrit sa part de clients tombés et sa plus longue série de refus.

Appliqué au 23/11 : p615 instrument (17,5 %, inchangé) ; **p615-2 instrument** (58,7 %, et une série de 403 de 1 120 s) au
lieu de « rejete ».

## 4. La garde des robots refusés, en cours de palier

Un **refus** : HTTP 401 (clé refusée), 402 (crédit insuffisant), 403 (limite de la clé ou accès refusé), 429 (limite de
débit, après les reprises du robot), ou le registre des robots qui refuse l'appel (plafond atteint, registre illisible).
Une panne passagère (5xx, délai, réseau) n'en est pas un.

Le robot porte le code du refus en donnée (`ErreurRobot.refus`, champ `refus` de l'incident au journal), même quand son
message final parle d'autre chose (un appel qui dépasse sa durée après des 429).

Si les robots sont refusés **pendant 60 s, sans un seul message de robot réussi, avec au moins 5 refus et sans trou de
plus de 15 s entre deux refus** (des refus continus, pas une poignée de refus isolés au vidage ou à faible débit), le
générateur arrête le palier tout de suite (chauffe, fenêtre ou vidage) : événements « palier / invalide » et « interrompu »,
incident de l'instrument, fichier `robots-refuses.json` ; la machine le compte « instrument » (rejouable selon le § 2 du
bloc v10).

**Plusieurs travailleurs** (Sol, passe 1) : chacun envoie au pilote, avec son état (toutes les 0,2 s), ses nouveaux refus,
sa dernière réussite et l'heure de cet état ; ses refus ne sont effacés qu'une fois l'état confié à l'envoi. Le pilote ne
juge la série que jusqu'à l'heure du plus ancien des derniers états des travailleurs qui parlent : avant elle, il a tout
reçu, et une réussite d'un travailleur en retard ne peut plus tomber au milieu d'une série déjà jugée. Un travailleur
vivant sans état depuis 30 s (compté dès son « prêt ») est déclaré muet : le palier est invalidé et arrêté tout de suite
(instrument, § 3 point 2). Risque restant (Sol, passe 3) : une pause de 30 s du pilote lui-même ferait déclarer muet un
travailleur actif ; l'erreur ne coûte alors qu'un rejeu (le palier est « instrument »), jamais un faux chiffre, et un
pilote arrêté 30 s ne mesurerait de toute façon plus rien de juste.

**Pourquoi 60 s** : à 615/min, les robots font environ 44 appels par seconde ; 60 s sans une réussite, ce sont plus de 2 000
refus d'affilée. En v10, avant la limite de la clé, il n'y a eu aucun refus (rampe : 9 606 appels, tous réussis ; p615 :
aucun incident de robot pendant 25 minutes). Rejouée sur les journaux du 23/11, la garde coupe p615 à t = 1 574 s (dans le
vidage) et p615-2 à t = 71 s (au lieu de 2 555 s). Option du générateur : `--garde-refus-s 60` (la machine refuse toute
autre valeur hors de l'à sec).

## 5. La marge de la clé OpenRouter des robots

La clé a sa propre limite, distincte du crédit du compte. `GET https://openrouter.ai/api/v1/key` rend `limit`, `usage` et
`limit_remaining` (`charge/cle_openrouter.py` ; seuls ces champs sont gardés, la clé n'est jamais affichée ni écrite).
**Exigé : `limit_remaining` ≥ besoin + marge**, la marge valant max(5 $, 20 % du besoin) ; une clé sans limite propre passe
(le crédit du compte, en recharge automatique, borne alors). Lue :

| Où | Quand | Besoin | Si insuffisante ou illisible |
|---|---|---|---|
| Mac (`pod/campagne-v10-mac.sh`) | `--verifier`, avant la location | le plafond des robots (33 $) | refus (code 3), la limite à demander écrite |
| Mac | au lancement, juste après la location | le plafond | refus ; machines louées détruites (vérifié) |
| Machine (`pod/atelier/campagne-v10.sh`) | avant le calme | le reste du plafond | arrêt propre, instrument |
| Machine | avant la rampe | le reste | arrêt propre, instrument |
| Machine | avant chaque palier | le reste | palier non joué, grille arrêtée (instrument) |
| Machine | après un palier coupé par la garde | le reste | grille arrêtée (instrument), aucun rejeu |

**Pourquoi 20 %, au moins 5 $** : le compteur d'OpenRouter suit la dépense avec un retard, des appels sont en vol au
moment de la lecture, et la clé peut servir ailleurs pendant la séance. Au 23/11 à 19 h 28 : limite 200 $, 153,89 $
dépensés, 46,11 $ restants, pour 39,60 $ exigés (33 $ + 6,60 $) : la relance passe sans changer la limite tant que la clé
a dépensé moins de 160,40 $.

## 6. Le registre des robots

Un refus de la clé par OpenRouter (401 clé refusée, 402 crédit insuffisant, 403 limite de la clé) est réglé à **0 $** :
OpenRouter le rend avant tout routage vers un fournisseur, rien n'est généré ni facturé. Le 23/11, 14 000 refus 403
comptés au maximum ont mis 14,4 $ fantômes au registre (25,53 $ au registre, 11,08 $ réellement facturés, confirmés par la
clé : 150 $ atteints, puis 3,88 $ après la reprise) et ont empêché 523/min d'être admis. **Un 429 reste compté au
maximum** (Sol, passe 1 : il peut venir d'un fournisseur, sa gratuité n'est pas établie), comme toute autre erreur (5xx,
délai, réponse illisible).

## 7. Le budget et la page

Le plafond des robots de la relance est **remis à son plafond, 33 $** (`ROBOTS_PLAFOND_V10_USD=33`, un registre neuf sur la
machine neuve) ; le plafond de la carte est inchangé (9 $). Page de dépense : `pod/page-depense-v10-relance.md`.

## 8. Ce qui n'est pas changé

Le candidat, son adaptateur (`b58c11fe…`), le contrôle avant envoi, la forme 3, les paliers et leur ordre, les rejeux (deux
au plus pour 615), la porte et ses seuils, la règle sémantique, les critères d'un palier (v7 § 7), la phrase, le calme à la
graine v8, la référence v8, les durées (chauffe 600 s, fenêtre 900 s, vidage 1 800 s), le générateur (sauf la garde) et le
service.
