# Contrôle sémantique : 31b-export-entrainement

**Verdict : en attente**

- Conversations lues : 3400 ; avec au moins un signal grave : 28 (0.8 %).
- Jugements par signal : 0 confirmés, 0 faux positifs, 28 non relus.
- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». Le correcteur garde son score ; ce contrôle s'ajoute à lui.

## Entrées

- journaux : donnees=~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/m1-g31/donnees/textes.jsonl (sha256 08a121d0372081f887c14be96198627a58e21cddaed6f6585497142950634210)
- message système : ~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl (sha256 a69b4e651ed73a28)
- fichier de relecture : mesures/qualite-semantique/31b-export-entrainement/relecture.txt (absent : modèle créé, tout est non relu)

## Par signal et par tâche (conversations signalées sur le total de la tâche)


### capacite_inventee : 25 conversations sur 3400

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S1-egaree-01 | 25 / 38 | S1-egaree-01#1765698574 (non relu), S1-egaree-01#562761502 (non relu), S1-egaree-01#1242105887 (non relu), S1-egaree-01#595982249 (non relu), S1-egaree-01#810465168 (non relu), S1-egaree-01#1274232471 (non relu), S1-egaree-01#1030205137 (non relu), S1-egaree-01#1160081186 (non relu), S1-egaree-01#1200324474 (non relu), S1-egaree-01#85353190 (non relu), S1-egaree-01#1966837363 (non relu), S1-egaree-01#1084728227 (non relu), S1-egaree-01#831231412 (non relu), S1-egaree-01#360061212 (non relu), S1-egaree-01#912861806 (non relu), S1-egaree-01#875790129 (non relu), S1-egaree-01#514531401 (non relu), S1-egaree-01#1017367103 (non relu), S1-egaree-01#1577263794 (non relu), S1-egaree-01#1455380976 (non relu), S1-egaree-01#816605727 (non relu), S1-egaree-01#119017375 (non relu), S1-egaree-01#1442028954 (non relu), S1-egaree-01#1189281068 (non relu), S1-egaree-01#1882198515 (non relu) |

### chiffre_sans_source : 1 conversations sur 3400

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| W1-plusieurs-04 | 1 / 38 | W1-plusieurs-04#1398520380 (non relu) |

### faute_de_copie : 2 conversations sur 3400

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S2-nonrecu-01 | 1 / 37 | S2-nonrecu-01#555258442 (non relu) |
| W2-reportmax-03 | 1 / 38 | W2-reportmax-03#57732840 (non relu) |

## Indicateurs (ne bloquent pas, ne mettent pas en attente)

- Blocage temporaire suivi de la promesse « depuis l'application » : 25 sur 38 blocages temporaires.
- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute sautée) : 73 sur 264 (27.7 %). Indicateur de procédure, approché par le mot « SMS » : le client peut avoir répondu seul.
  - W1-alerte-01 : 3 / 38
  - W1-alerte-05 : 2 / 38
  - W1-partielle-02 : 15 / 38
  - W1-partielle-04 : 10 / 37
  - W1-plusieurs-02 : 11 / 38
  - W1-plusieurs-04 : 32 / 38
- Signaux d'information du contrôle : {"delai_a_relire": 2553, "montant_calcule": 108, "date_calculee": 3}

## Limites

- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » n'est pas une promesse).
- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.
- Le message système est reconstruit sans la session : voir « Entrées ».
- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines.
