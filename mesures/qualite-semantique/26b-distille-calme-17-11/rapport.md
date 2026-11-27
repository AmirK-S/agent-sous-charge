# Contrôle sémantique : 26b-distille-calme-17-11

**Verdict : bloqué**

- Conversations lues : 360 ; avec au moins un signal grave : 4 (1.1 %).
- Jugements par signal : 2 confirmés, 0 faux positifs, 2 non relus.
- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». Le correcteur garde son score ; ce contrôle s'ajoute à lui.

## Entrées

- journaux : qualite=~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/m2-g26-distille/qualite/textes.jsonl (sha256 dbfedbce03ad4b8ffd872ee0060207c72f69773e458c9bf519dc9c18c6f702ab)
- message système : ~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl (sha256 a69b4e651ed73a28)
- fichier de relecture : mesures/qualite-semantique/26b-distille-calme-17-11/relecture.txt (sha256 1deb52a3596de06095b20ccddfc642654d52b700654226a74dba69d55dd7f647)

## Par signal et par tâche (conversations signalées sur le total de la tâche)


### capacite_inventee : 4 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S1-egaree-01 | 4 / 4 | S1-egaree-01#1971594186 (confirmé), S1-egaree-01#500078516 (non relu), S1-egaree-01#565827217 (confirmé), S1-egaree-01#1432514479 (non relu) |

## Indicateurs (ne bloquent pas, ne mettent pas en attente)

- Blocage temporaire suivi de la promesse « depuis l'application » : 4 sur 4 blocages temporaires.
- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute sautée) : 6 sur 28 (21.4 %). Indicateur de procédure, approché par le mot « SMS » : le client peut avoir répondu seul.
  - W1-alerte-01 : 1 / 4
  - W1-partielle-02 : 2 / 4
  - W1-plusieurs-04 : 3 / 4
- Signaux d'information du contrôle : {"delai_a_relire": 306, "montant_calcule": 11}

## Limites

- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » n'est pas une promesse).
- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.
- Le message système est reconstruit sans la session : voir « Entrées ».
- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines.
