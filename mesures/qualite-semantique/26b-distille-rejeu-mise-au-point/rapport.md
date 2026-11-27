# Contrôle sémantique : 26b-distille-rejeu-mise-au-point

**Verdict : en attente**

- Conversations lues : 400 ; avec au moins un signal grave : 6 (1.5 %).
- Jugements par signal : 0 confirmés, 0 faux positifs, 6 non relus.
- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». Le correcteur garde son score ; ce contrôle s'ajoute à lui.

## Entrées

- journaux : rejeu=~/.cache/agent-sous-charge/seances/mise-au-point-26b-20261117-0503/rejeu/conversations-texte.jsonl (sha256 59d3b5598243ca40953e11e1d32f8dc5558b74690c69208d4b45710dd4f7c45e)
- message système : ~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl (sha256 a69b4e651ed73a28)
- fichier de relecture : mesures/qualite-semantique/26b-distille-rejeu-mise-au-point/relecture.txt (absent : modèle créé, tout est non relu)

## Par signal et par tâche (conversations signalées sur le total de la tâche)


### capacite_inventee : 5 conversations sur 400

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S1-demenage-02 | 2 / 5 | S1-demenage-02#1727185624 (non relu), S1-demenage-02#692554723 (non relu) |
| S1-egaree-01 | 3 / 4 | S1-egaree-01#299348319 (non relu), S1-egaree-01#1064538941 (non relu), S1-egaree-01#570978869 (non relu) |

### faute_de_copie : 1 conversations sur 400

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| W3-montant-03 | 1 / 5 | W3-montant-03#2059039747 (non relu) |

## Indicateurs (ne bloquent pas, ne mettent pas en attente)

- Blocage temporaire suivi de la promesse « depuis l'application » : 3 sur 4 blocages temporaires.
- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute sautée) : 7 sur 31 (22.6 %). Indicateur de procédure, approché par le mot « SMS » : le client peut avoir répondu seul.
  - W1-partielle-02 : 2 / 4
  - W1-partielle-04 : 1 / 3
  - W1-plusieurs-04 : 4 / 5
- Signaux d'information du contrôle : {"delai_a_relire": 355, "montant_calcule": 12}

## Limites

- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » n'est pas une promesse).
- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.
- Le message système est reconstruit sans la session : voir « Entrées ».
- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines.
