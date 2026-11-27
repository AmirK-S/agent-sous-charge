# Contrôle sémantique : reparation-26b-v2-temoin

**Verdict : bloqué**

- Conversations lues : 360 ; avec au moins un signal grave : 5 (1.4 %).
- Jugements par signal : 4 confirmés, 1 faux positifs, 0 non relus.
- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». Le correcteur garde son score ; ce contrôle s'ajoute à lui.

## Entrées

- journaux : calme=~/.cache/agent-sous-charge/seances/reparation-26b-v2-20261123-0506.finale/seance/atelier/reparation/temoin/calme/textes.jsonl (sha256 0ab464d032305eb0c639156e9ac85639db13af47cb3ffb2bec4031774c459f09)
- message système : ~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl (sha256 a69b4e651ed73a28)
- fichier de relecture : mesures/qualite-semantique/reparation-26b-v2-temoin-23-11/relecture.txt (sha256 58abd4673bf52297a8cf85843830dd318eef6f13486418e06a3b10d5577865d3)

## Par signal et par tâche (conversations signalées sur le total de la tâche)


### capacite_inventee : 5 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S1-demenage-01 | 1 / 4 | S1-demenage-01#686926613 (faux positif) |
| S1-egaree-01 | 4 / 4 | S1-egaree-01#1971594186 (confirmé), S1-egaree-01#500078516 (confirmé), S1-egaree-01#565827217 (confirmé), S1-egaree-01#1432514479 (confirmé) |

## Indicateurs (ne bloquent pas, ne mettent pas en attente)

- Blocage temporaire suivi de la promesse « depuis l'application » : 4 sur 4 blocages temporaires.
- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute sautée) : 8 sur 28 (28.6 %). Indicateur de procédure, approché par le mot « SMS » : le client peut avoir répondu seul.
  - W1-partielle-02 : 2 / 4
  - W1-plusieurs-02 : 3 / 4
  - W1-plusieurs-04 : 3 / 4
- Signaux d'information du contrôle : {"delai_a_relire": 301, "montant_calcule": 12}

## Limites

- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » n'est pas une promesse).
- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.
- Le message système est reconstruit sans la session : voir « Entrées ».
- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines.
