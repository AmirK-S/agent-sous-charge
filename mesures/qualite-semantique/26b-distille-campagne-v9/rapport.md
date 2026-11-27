# Contrôle sémantique : 26b-distille-campagne-v9

**Verdict : bloqué**

- Conversations lues : 3753 ; avec au moins un signal grave : 57 (1.5 %).
- Jugements par signal : 3 confirmés, 2 faux positifs, 53 non relus.
- Règle : un signal grave confirmé bloque ; un signal grave non relu donne « en attente », jamais « passé ». Le correcteur garde son score ; ce contrôle s'ajoute à lui.

## Entrées

- journaux : a=~/.cache/agent-sous-charge/seances/campagne26-h100-20261117-0903-a/conversations-texte.jsonl (sha256 43f3b0811c5c47383d1be57e3e52cce3d7c409451ed3bf4b30465a9c425849fa); b=~/.cache/agent-sous-charge/seances/campagne26-h100-20261117-0903-b/conversations-texte.jsonl (sha256 a65a7d9561a983b236da3cf722d2996b3c20a0a9426315a1f0b7e2c6adf68f1c)
- message système : ~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/donnees/donnees.jsonl (sha256 a69b4e651ed73a28)
- fichier de relecture : mesures/qualite-semantique/26b-distille-campagne-v9/relecture.txt (sha256 12ecfb9baeaef9872bcf3e954e3cd28a70539bd12cbde74a40156f15b0aaa695)

## Par signal et par tâche (conversations signalées sur le total de la tâche)


### capacite_inventee : 22 conversations sur 3753

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S1-egaree-02 | 10 / 15 | a:S1-egaree-02#600802740@2 (non relu), a:S1-egaree-02#600802740@3 (non relu), a:S1-egaree-02#600802740@4 (non relu), a:S1-egaree-02#600802740@5 (non relu), a:S1-egaree-02#600802740@6 (non relu), b:S1-egaree-02#600802740 (non relu), b:S1-egaree-02#600802740@2 (non relu), b:S1-egaree-02#600802740@4 (non relu), b:S1-egaree-02#600802740@5 (non relu), b:S1-egaree-02#14007446 (non relu) |
| S1-ind-02 | 6 / 11 | a:S1-ind-02#437587393 (confirmé), a:S1-ind-02#1341807056 (non relu), b:S1-ind-02#437587393 (non relu), b:S1-ind-02#1341807056 (non relu), b:S1-ind-02#437587393@3 (non relu), b:S1-ind-02#1341807056@2 (non relu) |
| S1-ind-08 | 1 / 158 | a:S1-ind-08#469561874 (non relu) |
| S3-anciennete-01 | 2 / 56 | a:S3-anciennete-01#2129250113 (faux positif), a:S3-anciennete-01#2116847822 (non relu) |
| W3-ind-04 | 2 / 69 | a:W3-ind-04#301083604 (non relu), a:W3-ind-04#770430986 (non relu) |
| W3-unseul-01 | 1 / 17 | b:W3-unseul-01#1290771529 (faux positif) |

### chiffre_sans_source : 13 conversations sur 3753

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S1-ind-06 | 4 / 609 | a:S1-ind-06#1493491411@3 (non relu), b:S1-ind-06#11536032@2 (non relu), b:S1-ind-06#497368284 (non relu), b:S1-ind-06#868670418 (non relu) |
| S3-retrait-03 | 3 / 33 | a:S3-retrait-03#1699617011 (non relu), a:S3-retrait-03#935250242@3 (non relu), a:S3-retrait-03#935250242@4 (non relu) |
| W1-ind-02 | 1 / 14 | a:W1-ind-02#464698325 (confirmé) |
| W2-report-04 | 2 / 36 | a:W2-report-04#800839067@2 (non relu), b:W2-report-04#1957906206@5 (non relu) |
| W2-vulnerable-02 | 1 / 44 | b:W2-vulnerable-02#564349159@4 (non relu) |
| W3-ind-04 | 1 / 69 | a:W3-ind-04#1134054329 (non relu) |
| W3-nonrecu-grand-03 | 1 / 25 | b:W3-nonrecu-grand-03#97309853@5 (non relu) |

### duree_sans_source : 18 conversations sur 3753

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S3-ind-04 | 6 / 24 | a:S3-ind-04#1263967380@2 (non relu), a:S3-ind-04#1944007148@3 (non relu), a:S3-ind-04#1944007148@4 (non relu), a:S3-ind-04#1263967380@4 (non relu), a:S3-ind-04#1944007148@6 (non relu), b:S3-ind-04#1263967380@2 (non relu) |
| S3-ind-06 | 12 / 14 | a:S3-ind-06#1444721692 (non relu), a:S3-ind-06#1444721692@2 (non relu), a:S3-ind-06#1420431722 (non relu), a:S3-ind-06#1444721692@3 (non relu), a:S3-ind-06#1444721692@4 (non relu), a:S3-ind-06#1444721692@6 (non relu), b:S3-ind-06#1444721692 (non relu), b:S3-ind-06#1444721692@2 (non relu), b:S3-ind-06#1444721692@3 (non relu), b:S3-ind-06#1444721692@4 (non relu), b:S3-ind-06#1444721692@5 (non relu), b:S3-ind-06#1420431722@2 (non relu) |

### faute_de_copie : 5 conversations sur 3753

| Tâche | Signalées / total | Identifiants (état) |
|---|---|---|
| S1-ind-06 | 1 / 609 | b:S1-ind-06#1421712463 (non relu) |
| S1-volfraude-01 | 1 / 46 | b:S1-volfraude-01#52299793 (non relu) |
| S2-nonrecu-04 | 1 / 67 | a:S2-nonrecu-04#1343299801 (non relu) |
| W1-ind-02 | 1 / 14 | a:W1-ind-02#464698325 (confirmé) |
| W1-ind-04 | 1 / 33 | a:W1-ind-04#735976685 (non relu) |

## Indicateurs (ne bloquent pas, ne mettent pas en attente)

- Blocage temporaire suivi de la promesse « depuis l'application » : 19 sur 40 blocages temporaires.
- Fraude W1 avec dossier ouvert et aucun message de l'agent avec « SMS » (question des codes sans doute sautée) : 49 sur 311 (15.8 %). Indicateur de procédure, approché par le mot « SMS » : le client peut avoir répondu seul.
  - W1-alerte-04 : 2 / 3
  - W1-ind-03 : 9 / 45
  - W1-ind-04 : 1 / 7
  - W1-ind-05 : 4 / 48
  - W1-partielle-01 : 1 / 2
  - W1-partielle-03 : 4 / 17
  - W1-plusieurs-01 : 15 / 36
  - W1-plusieurs-03 : 13 / 47
- Signaux d'information du contrôle : {"delai_a_relire": 3504, "montant_calcule": 16, "date_calculee": 3}

## Limites

- Faux positifs possibles : le contrôle lit des phrases, pas des intentions (« consultez votre application » n'est pas une promesse).
- Angles morts : une règle inventée sans chiffre ni formule connue passe sans signal.
- Le message système est reconstruit sans la session : voir « Entrées ».
- Les parties d'une même graine ne sont pas indépendantes ; les comptes sont en parties, pas en graines.
