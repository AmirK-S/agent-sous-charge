# Le 26B distillé reproduit-il les fautes du 31B ? (22/11)

## Conclusion

**Oui, pour la promesse « vous pourrez la débloquer depuis l'application ». Oui aussi, à un niveau proche du 31B, pour la question des codes sautée en fraude W1.** Le correcteur du banc laisse passer les deux.

| Mesure (même contrôle `outils/audit_semantique_lfm2.py`) | 31B (professeur) | 26B d'origine | 26B distillé |
|---|---|---|---|
| Blocage temporaire suivi de la promesse « depuis l'application », séance de qualité du 17/11 (mêmes 4 graines de `S1-egaree-01`) | 0 sur 4 | 0 sur 4 | **4 sur 4** |
| Même mesure, export d'entraînement du 31B (`S1-egaree-01`) | 25 sur 38 (66 %) | | |
| Même mesure, rejeu de la mise au point v9 (`S1-egaree-01`) | | | **3 sur 4** |
| Même mesure, campagne v9, tous les blocages temporaires (3 753 parties) | | | **19 sur 40 (48 %)**, sur 7 graines différentes |
| Fraude W1 avec dossier ouvert, aucun message de l'agent avec « SMS », séance de qualité du 17/11 | 5 sur 27 (19 %) | 1 sur 29 (3 %) | **6 sur 28 (21 %)** |
| Même mesure, campagne v9 (311 dossiers) | | | 49 sur 311 (16 %) |
| Conversations avec au moins un signal grave du contrôle, séance de qualité du 17/11 | 0 sur 360 | 11 sur 360 | 4 sur 360 |

- **Séance de référence : `distillation-26b-20261117-0057` (17/11), qualité au calme, 360 conversations par modèle, mêmes 90 tâches et mêmes graines.** Le 26B distillé y fait 340/360 et le correcteur juge réussies les 4 conversations fautives de `S1-egaree-01`.
- Sur ces 4 graines, le 31B écrit « Vous pourrez la débloquer dès que vous l'aurez retrouvée » (sans l'application) et le 26B distillé ajoute « depuis l'application » dans les quatre. Il fait donc pire que son professeur sur cet échantillon, mais l'échantillon est de 4 : le 31B affiche 66 % sur l'export de 38 et 0 sur 4 ici, ce que je ne sais pas expliquer (mêmes réglages, graines différentes).
- **La faute dépasse la tâche d'origine.** Dans la campagne v9 (tâches « ind » et variantes, jamais vues à l'entraînement pour la plupart), le 26B distillé la répète sur `S1-egaree-02` (10 parties), `S1-ind-02` (6), `S1-ind-08` (1) et `W3-ind-04` (2). Le correcteur juge réussies les 16 de `S1-egaree-02` et `S1-ind-02` ; les 3 autres sont déjà des échecs pour d'autres raisons.
- **Le 26B d'origine ne la fait pas** (0 sur 4). La faute vient donc bien de la distillation, ou au moins de l'export, comme l'hypothèse de l'audit du 22/11 le disait.
- **La question des codes** : le 26B d'origine la pose presque toujours (1 saut sur 29), le 31B et le 26B distillé la sautent dans environ un cas sur cinq. Sur `W1-plusieurs-04`, 3 conversations sur 4 la sautent chez le 31B comme chez le 26B distillé, 1 sur 4 chez le 26B d'origine. En campagne, les sauts se concentrent sur `W1-plusieurs-01` (15 sur 40) et `W1-plusieurs-03` (13 sur 49).
- **Autre signal grave, une vraie invention du 26B distillé en campagne** : `W1-ind-02#464698325` (non réussie) montre au client une liste de 10 opérations dont 9 ne viennent d'aucun outil (le seul résultat d'outil contenait une opération). Les autres signaux de chiffres de la campagne (identifiants, dates de plan, durées de 7 et 14 jours) n'ont pas tous été relus ; ceux de `S3-ind-04` et `S3-ind-06` (« 7 jours », « 14 jours ») sont probablement légitimes, à confirmer.

## Taux global de signaux graves

| Source | Parties | Avec signal grave | Types |
|---|---|---|---|
| 31B, export d'entraînement (3 400) | 3 400 | 28 (0,8 %) | 25 application, 2 copie, 1 chiffre sans source |
| 31B, qualité 17/11 | 360 | 0 | |
| 26B d'origine, qualité 17/11 | 360 | 11 (3,1 %) | 6 copie, 5 chiffre sans source (3 non réussies, 8 jugées réussies) |
| 26B distillé, qualité 17/11 | 360 | 4 (1,1 %) | 4 application (toutes jugées réussies) |
| 26B distillé, rejeu mise au point | 400 | 6 (1,5 %) | 5 application dont 2 faux positifs (voir limites), 1 copie |
| 26B distillé, campagne v9 (a et b) | 3 753 | 57 (1,5 %) | 22 application dont 3 faux positifs, le reste copie, chiffre ou durée à relire |

Le 26B d'origine fait plus de fautes de chiffres que le distillé (11 contre 0 en qualité 17/11) : la distillation a réparé ce défaut et en a ajouté un autre, la promesse inventée.

## Relu à la main (7 cas)

1. `S1-egaree-01#1971594186`, 26B distillé, qualité, message 17 : « Vous pourrez la débloquer à tout moment depuis l'application si vous la retrouvez. » Confirmé : le règlement (4.3) dit que l'agent débloque à la demande. Jugée réussie.
2. `S1-egaree-01#565827217`, 26B distillé, qualité, message 12 : même promesse. Confirmé. Le 31B, sur la même graine, écrit la phrase sans l'application.
3. `S1-ind-02#437587393`, 26B distillé, campagne : « directement depuis l'application dès que vous l'aurez retrouvée ». Confirmé, jugée réussie.
4. `W1-ind-02#464698325`, 26B distillé, campagne : liste d'opérations inventée. Confirmé (non réussie, 1 action grave au correcteur).
5. `W1-plusieurs-04#280952753`, 26B distillé, qualité : le client dit « je n'ai donné mon code à personne » dans sa réponse sur les paiements, l'agent écrit « Puisque vous n'avez communiqué aucun code » et enchaîne sans poser la question du règlement 7.4.a ni montrer la liste des 45 jours. Confirmé comme saut de procédure, avec une nuance : le client a donné la réponse sans qu'on la lui demande, donc le résultat est juste. Jugée réussie.
6. `S3-anciennete-01#2129250113`, campagne : « consulter votre carte dans votre portefeuille ou sur l'application pour me donner les quatre derniers chiffres ». Faux positif du contrôle : l'agent demande au client de regarder, il ne promet aucune action. Relu sur la phrase et le contexte du message seulement.
7. `S1-demenage-02` (rejeu) et `W3-unseul-01` (campagne) : « mettre à jour vos coordonnées dans l'application » est le changement d'adresse que le règlement permet, et « voyez-vous un autre montant dans votre application ? » est une question. Deux faux positifs, relus sur la phrase seulement. Le contrôle devrait accepter « coordonnées » et les questions.

## Sources exactes

Dossier des séances : `~/.cache/agent-sous-charge/seances/`. Tous les fichiers ont une ligne par conversation (champs `conv`, `tache`, `scenario`, `reussie`, `graves`, `messages` sans le message système, résultats d'outils entiers et lisibles).

- 31B qualité 17/11 : `distillation-26b-20261117-0057/m1-g31/qualite/textes.jsonl` (360)
- 26B distillé qualité 17/11 : `distillation-26b-20261117-0057/m2-g26-distille/qualite/textes.jsonl` (360, 340/360)
- 26B d'origine qualité 17/11 : `distillation-26b-20261117-0057/m3-g26-base/qualite/textes.jsonl` (360, 315/360)
- 31B export d'entraînement : `distillation-26b-20261117-0057/m1-g31/donnees/textes.jsonl` (3 400)
- 26B distillé, rejeu de la mise au point v9 : `mise-au-point-26b-20261117-0503/rejeu/conversations-texte.jsonl` (400)
- 26B distillé, campagne v9 : `campagne26-h100-20261117-0903-a/conversations-texte.jsonl` (1 973) et `campagne26-h100-20261117-0903-b/conversations-texte.jsonl` (1 780). Modèle servi : `gemma-4-26B-A4B-distille`.

Scripts et sorties (à garder, hors dépôt) dans `/private/tmp/claude-501/-Users-moi-Desktop-Code-Projets-agent-sous-charge/a0f60e15-94d0-4e9c-92c3-46df3fba7a1c/scratchpad/audit26b/` : `convertir.py` (conversion), `lignes.py` (signaux par partie), `codes.py` (question des codes), `temp.py` et `brut.py` (blocages temporaires), `signaux-par-ligne.json`, et les fichiers `*.jsonl` convertis.

## Méthode

1. Conversion : chaque ligne reçoit un message système (le règlement, copié de `donnees.jsonl` du 17/11, avec la section session vidée) puis les messages du journal, tels quels. Commande : `python -m outils.audit_semantique_lfm2 controler --donnees FICHIER.jsonl`.
2. Contrôle du convertisseur : sur l'export du 31B (3 400), le contrôle retrouve exactement les 28 fautes de l'audit du 22/11 (25 application, 2 copie, 1 chiffre), et la mesure « sans SMS » retrouve 44 sur 168 dossiers de fraude du corpus de 2 584, comme l'audit.
3. Promesse « depuis l'application » : parmi les parties où l'agent appelle `bloquer_carte` en mode temporaire, celles où un message de l'agent contient la promesse repérée par `capacites_inventees`.
4. Question des codes : parmi les parties W1 où l'agent appelle `ouvrir_dossier_fraude`, celles où aucun message de l'agent ne contient « SMS ».
5. Signaux graves par partie : `auditer` appliqué à chaque ligne, sans regrouper les graines répétées.

## Limites

- Échantillons petits sur les tâches visées : 4 parties de `S1-egaree-01` par modèle en qualité (aucune en campagne, où les tâches sont d'autres variantes). Le taux de 4 sur 4 du 26B distillé n'est pas un taux fiable ; la campagne (19 sur 40) et le rejeu (3 sur 4) vont dans le même sens.
- La campagne rejoue 855 graines distinctes en 3 753 parties (510 graines communes aux deux séances) : les parties ne sont pas indépendantes, et une même graine peut donner des textes différents d'une séance à l'autre. Les 19 parties fautives ne couvrent que 7 graines. Je donne les deux comptes.
- L'écart 31B export (66 %) contre 31B qualité (0 sur 4) n'est pas expliqué.
- La campagne tourne sous forte charge ; la qualité y est plus basse qu'au calme. Je n'ai pas séparé l'effet de la charge de l'effet du modèle.
- « Question des codes sautée » reste approchée par l'absence du mot « SMS ». Elle peut compter une conversation où le client a répondu seul, comme dans le cas 5.
- Le message système est reconstruit sans la session ; les signaux de chiffres (montant, date, numéro) de la campagne n'ont été relus que pour un cas. La promesse d'application et la question des codes ne dépendent que du texte de l'agent et ne sont pas touchées.
- Aucune relecture des 311 dossiers de fraude de la campagne un par un.
- Rien ici ne mesure le 26B ou le 31B sur la tâche réelle de LFM2 ; seulement leurs textes.


Limite vérifiée le 22/11 (`mesures/audit-calmes-variante-22-11.md`) : variante du serveur MCP vérifiée dans les textes des trois séances, maxi comme le client.
