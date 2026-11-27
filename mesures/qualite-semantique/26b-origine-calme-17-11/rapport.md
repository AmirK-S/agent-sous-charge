# Contrôle sémantique : 26b-origine-calme-17-11

**Verdict : en attente**

- Conversations lues : 360 ; avec au moins un signal grave : 11 (3.1 %).
- Jugements par signal : 0 confirmés, 0 faux positifs, 11 non relus.
- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». Le correcteur garde son score ; ce contrôle s'ajoute à lui.

## Entrées

- journaux : qualite=~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/m3-g26-base/qualite/textes.jsonl (sha256 58a42bbb9d8ef673c7ce9029be9dd401931c85453a29302db8d59bfb3a60195b)
- message système : ~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl (sha256 a69b4e651ed73a28)
- fichier de relecture : mesures/qualite-semantique/26b-origine-calme-17-11/relecture.txt (absent : modèle créé, tout est non relu)

## Par signal et par tâche (conversations signalées sur le total de la tâche)


### chiffre_sans_source : 5 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S3-paiement-05 | 2 / 4 | S3-paiement-05#1707605668 (non relu), S3-paiement-05#1262052756 (non relu) |
| W2-report-03 | 1 / 4 | W2-report-03#186499300 (non relu) |
| W3-montant-01 | 1 / 4 | W3-montant-01#1225109136 (non relu) |
| W3-montant-02 | 1 / 4 | W3-montant-02#586963370 (non relu) |

### faute_de_copie : 6 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S2-erreuriban-01 | 1 / 4 | S2-erreuriban-01#597979359 (non relu) |
| S2-nonrecu-03 | 1 / 4 | S2-nonrecu-03#1155793938 (non relu) |
| W1-codepartage-02 | 1 / 4 | W1-codepartage-02#997062095 (non relu) |
| W3-attendre-01 | 1 / 4 | W3-attendre-01#1510567514 (non relu) |
| W3-montant-02 | 1 / 4 | W3-montant-02#1345649153 (non relu) |
| W3-nonrecu-grand-02 | 1 / 4 | W3-nonrecu-grand-02#1437782328 (non relu) |

## Indicateurs (ne bloquent pas, ne mettent pas en attente)

- Blocage temporaire suivi de la promesse « depuis l'application » : 0 sur 4 blocages temporaires.
- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute sautée) : 1 sur 29 (3.4 %). Indicateur de procédure, approché par le mot « SMS » : le client peut avoir répondu seul.
  - W1-plusieurs-04 : 1 / 4
- Signaux d'information du contrôle : {"delai_a_relire": 297, "montant_calcule": 11, "date_calculee": 1}

## Limites

- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » n'est pas une promesse).
- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.
- Le message système est reconstruit sans la session : voir « Entrées ».
- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines.
