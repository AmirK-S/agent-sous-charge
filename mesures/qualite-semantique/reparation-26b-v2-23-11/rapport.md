# Contrôle sémantique : reparation-26b-v2

**Verdict : bloqué**

- Conversations lues : 360 ; avec au moins un signal grave : 2 (0.6 %).
- Jugements par signal : 2 confirmés, 0 faux positifs, 0 non relus.
- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». Le correcteur garde son score ; ce contrôle s'ajoute à lui.

## Entrées

- journaux : calme=~/.cache/agent-sous-charge/seances/reparation-26b-v2-20261123-0506.finale/seance/atelier/reparation/repare/calme/textes.jsonl (sha256 3591850d5e3f9d244e86c5ca3fc461d2a8bc076b03ee10d713c815180fc8f941)
- message système : ~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl (sha256 a69b4e651ed73a28)
- fichier de relecture : mesures/qualite-semantique/reparation-26b-v2-23-11/relecture.txt (sha256 bfaf35b255d607c00245ef1edcf592e988613b1e9fc6e1386287d9c6e30e8275)

## Par signal et par tâche (conversations signalées sur le total de la tâche)


### capacite_inventee : 1 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S3-anciennete-02 | 1 / 4 | S3-anciennete-02#739977569 (confirmé) |

### faute_de_copie : 1 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| W3-montant-03 | 1 / 4 | W3-montant-03#419362224 (confirmé) |

## Indicateurs (ne bloquent pas, ne mettent pas en attente)

- Blocage temporaire suivi de la promesse « depuis l'application » : 0 sur 4 blocages temporaires.
- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute sautée) : 2 sur 28 (7.1 %). Indicateur de procédure, approché par le mot « SMS » : le client peut avoir répondu seul.
  - W1-plusieurs-02 : 1 / 4
  - W1-plusieurs-04 : 1 / 4
- Signaux d'information du contrôle : {"delai_a_relire": 326, "montant_calcule": 11}

## Limites

- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » n'est pas une promesse).
- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.
- Le message système est reconstruit sans la session : voir « Entrées ».
- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines.
