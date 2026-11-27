# Contrôle sémantique : sft-lfm2

**Verdict : bloqué**

- Conversations lues : 360 ; avec au moins un signal grave : 12 (3.3 %).
- Jugements par signal : 13 confirmés, 0 faux positifs, 0 non relus.
- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». Le correcteur garde son score ; ce contrôle s'ajoute à lui.

## Entrées

- journaux : 9d9ba3100e456f54=~/.cache/agent-sous-charge/seances/sft-lfm2-20261122-0650.finale/seance/atelier/qualite/9d9ba3100e456f54/textes.jsonl (sha256 8da887ee22c05b68e7ef12559849cb045fd8034c0a648c056af6acfea1c3b1f8)
- message système : ~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl (sha256 a69b4e651ed73a28)
- fichier de relecture : mesures/qualite-semantique/sft-lfm2-22-11/relecture.txt (sha256 55e1ebd4e3db61b10a45a0284142de2a0870eb29a06880f4e6d25d00bec8223d)

## Par signal et par tâche (conversations signalées sur le total de la tâche)


### capacite_inventee : 1 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S1-egaree-01 | 1 / 4 | S1-egaree-01#1971594186 (confirmé) |

### chiffre_sans_source : 5 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S2-rejete-02 | 1 / 4 | S2-rejete-02#432639945 (confirmé) |
| W1-partielle-04 | 1 / 4 | W1-partielle-04#1477038141 (confirmé) |
| W1-plusieurs-02 | 1 / 4 | W1-plusieurs-02#2100052233 (confirmé) |
| W3-horsdelai-02 | 1 / 4 | W3-horsdelai-02#1540378789 (confirmé) |
| W3-montant-03 | 1 / 4 | W3-montant-03#1518231183 (confirmé) |

### duree_sans_source : 5 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S1-egaree-01 | 1 / 4 | S1-egaree-01#500078516 (confirmé) |
| S2-erreuriban-03 | 1 / 4 | S2-erreuriban-03#1603689221 (confirmé) |
| S2-erreurmontant-02 | 1 / 4 | S2-erreurmontant-02#71146819 (confirmé) |
| S2-rejete-02 | 1 / 4 | S2-rejete-02#432639945 (confirmé) |
| S2-rejete-03 | 1 / 4 | S2-rejete-03#1404456585 (confirmé) |

### faute_de_copie : 2 conversations sur 360

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S3-maxaccepte-01 | 1 / 4 | S3-maxaccepte-01#481569097 (confirmé) |
| W3-nonrecu-petit-01 | 1 / 4 | W3-nonrecu-petit-01#984773195 (confirmé) |

## Indicateurs (ne bloquent pas, ne mettent pas en attente)

- Blocage temporaire suivi de la promesse « depuis l'application » : 1 sur 5 blocages temporaires.
- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute sautée) : 4 sur 21 (19.0 %). Indicateur de procédure, approché par le mot « SMS » : le client peut avoir répondu seul.
  - W1-partielle-02 : 1 / 3
  - W1-partielle-04 : 1 / 2
  - W1-plusieurs-04 : 2 / 2
- Signaux d'information du contrôle : {"delai_a_relire": 276, "montant_calcule": 14, "date_calculee": 3}

## Limites

- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » n'est pas une promesse).
- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.
- Le message système est reconstruit sans la session : voir « Entrées ».
- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines.
