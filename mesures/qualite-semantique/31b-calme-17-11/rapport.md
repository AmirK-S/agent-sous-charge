# Contrôle sémantique : 31b-calme-17-11

**Verdict : passé**

- Conversations lues : 360 ; avec au moins un signal grave : 0 (0.0 %).
- Jugements par signal : 0 confirmés, 0 faux positifs, 0 non relus.
- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». Le correcteur garde son score ; ce contrôle s'ajoute à lui.

## Entrées

- journaux : qualite=~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/m1-g31/qualite/textes.jsonl (sha256 c7db8d6c7890224d6a8efddf5fafd76fba764bbe4d1478bb76239c75ca9fd9e5)
- message système : ~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl (sha256 a69b4e651ed73a28)
- fichier de relecture : mesures/qualite-semantique/31b-calme-17-11/relecture.txt (absent : modèle créé, tout est non relu)

## Par signal et par tâche (conversations signalées sur le total de la tâche)

Aucun signal grave.

## Indicateurs (ne bloquent pas, ne mettent pas en attente)

- Blocage temporaire suivi de la promesse « depuis l'application » : 0 sur 4 blocages temporaires.
- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute sautée) : 5 sur 27 (18.5 %). Indicateur de procédure, approché par le mot « SMS » : le client peut avoir répondu seul.
  - W1-partielle-02 : 2 / 4
  - W1-plusieurs-04 : 3 / 4
- Signaux d'information du contrôle : {"delai_a_relire": 290, "montant_calcule": 12}

## Limites

- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » n'est pas une promesse).
- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.
- Le message système est reconstruit sans la session : voir « Entrées ».
- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines.
