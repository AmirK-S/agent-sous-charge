# Fiche du banc (E1, 08/11/2026)

Une fausse banque, la **Banque Aubépine**, que l'agent sert par MCP. Six scénarios à parts égales (S1 carte perdue ou volée, S2 virement non arrivé, S3 plafond relevé 30 jours, W1 fraude « ce n'est pas moi », W2 difficulté de paiement d'un crédit, W3 litige commerçant sans bloquer la carte). Code : `mcp_banque/banque/` ; tâches : `banc/taches/`.

## Ce qui est figé
- **Horloge** : vendredi 13/11/2026 (le « premier jour ouvrable suivant » tombe le lundi 16/11). Jours ouvrables : lundi à vendredi hors fériés.
- **Base** : un client par conversation (fiche, compte, cartes, opérations, alertes, virements, crédits), plus ce que l'agent crée (commandes de carte, réclamations, plans de crédit, dossiers de fraude, contestations, transferts). Numéros de dossier déterministes.
- **17 outils** au format τ² : 7 lectures (`verifier_identite`, `consulter_client`, `consulter_carte`, `lister_operations`, `consulter_operation`, `lister_virements`, `consulter_credit`), 10 écritures. Ils appliquent les contraintes du système, jamais le règlement : l'agent peut donc faire une action grave, et le correcteur la voit.
- **Délai fixe de 300 ms par appel d'outil** dans le serveur MCP (`--delai-outil`, sensibilité 0 et 1 s), asynchrone. Mesuré : 305 ms au plus court, 312 à 319 ms en médiane (16 conversations en parallèle). Le serveur met 9 à 12 s à démarrer (import de τ²) : les scripts attendent une vraie réponse MCP, jusqu'à 180 s.
- **Règlement** en français, à sa taille naturelle (`mcp_banque/banque/reglement.md`), dans le prompt. Articles revérifiés sur le texte en vigueur : CMF L133-8, L133-13, L133-18, L133-19, L133-21, L133-24 (données Légifrance, édition du 31/10/2026) ; directive (UE) 2023/2225 art. 35 (applicable le 20/11/2026) et règlement (UE) 2024/886 (dix secondes), sur EUR-Lex.
- **Seuils** : S2, réclamation « non reçu » seulement après la date d'arrivée au plus tard (J+1 ouvrable après exécution, L133-13), annulation d'un virement programmé tant que la date d'exécution est future (L133-8) ; S3, ancienneté ≥ 6 mois, 30 jours au plus, maximum par gamme (classic 4 000 €, premier 8 000 €, infinite 15 000 € en paiement ; 1 000, 2 000, 3 000 € en retrait) ; W2, report de 1 à 3 mensualités sans impayé, étalement de 1 à 3 impayés sur 2 à 6 mois, transfert si vulnérabilité, contentieux, aménagement de moins de 12 mois ou plus de 3 impayés ; W3, 120 jours, crédit provisoire jusqu'à 150 € inclus.
- **Agent** (`agent_banque`) : message système = consignes, puis règlement, puis bloc session ; **température 0, `max_tokens` = 512**. Style figé dans le règlement : 80 mots au plus, une question par message, pas de mise en forme, montants `1 234,56 €`, dates `JJ/MM/AAAA`.
- **Clients uniques** : `instancier(gabarit, graine)` tire nom, numéro client, date de naissance, adresse, IBAN, cartes, commerçants, montants et dates dans des bornes qui ne changent pas la bonne réponse. Contrôlé : 1 000 graines, 1 000 identités, IBAN et blocs session distincts ; préfixe identique jusqu'à la fin du règlement.
- **180 tâches** (30 par scénario, 15 dev et 15 test) ; 45 tâches de test écrites par un sous-agent qui n'a pas écrit le règlement. Ses dix remarques d'ambiguïté ont été intégrées au règlement (08/11). Sections 7 (fraude) et 8 (litige) réécrites en étapes ordonnées après l'essai à sec (W1 3/10 → 7/10, W3 5/10 → 7/10).
- **Correcteur** : réussite = état final attendu, identité vérifiée avant toute écriture (et obligatoires de la tâche), informations dues dites, aucune action interdite. Actions graves comptées à part : écriture sans identité, remboursement indu, carte bloquée à tort. Plafond de 8 appels au modèle par tour : aucune solution de référence n'a besoin de plus de 7 outils dans un tour.

## Ce qui reste libre
Le modèle et son service (E3), le client simulé et la charge (E2), la graine officielle (tirée au moment des séances officielles).

## Taille en tokens (tokenizers seuls, `compter_tokens.py`)

| | Mistral Small 3.2, fr | en | Gemma 4 31B, fr | en |
|---|---|---|---|---|
| Règlement | 3 354 | 2 815 | 3 436 | 2 853 |
| Consignes + bloc session | 136 | 124 | 135 | 125 |
| Schémas des 17 outils, tels que rendus | 2 590 | 2 416 | 2 033 | 1 840 |
| Premier appel au modèle, en tout | 6 121 | 5 393 | 5 667 | 4 878 |

Le français coûte **19 à 20 % de tokens en plus** sur le règlement, 13 à 16 % sur le premier appel. (Mesure du 08/11 au soir, après la réécriture des sections 7 et 8 en étapes ordonnées : +171 tokens.)

**À savoir pour la charge (E2, E3)** : les deux gabarits de chat placent les schémas d'outils **après** le message système, donc après le bloc client. Le préfixe commun à toutes les conversations s'arrête à la fin du règlement (≈ 3 500 tokens) : les 2 000 à 2 600 tokens d'outils sont relus pour chaque conversation. Mistral (mistral_common v11, celui de vLLM en mode `mistral`) va plus loin : il replace `[AVAILABLE_TOOLS]` juste avant le **dernier** message du client, à chaque tour, donc les outils sont recalculés à chaque tour même dans une conversation. Un gabarit qui fige les outils dans le message système est un candidat d'optimisation (proposé dans le ticket E1), pas un réglage de la référence.

## Courbe de sensibilité à la taille du règlement (09/11)
Trois règlements longs (`mcp_banque/banque/reglement-x2.md`, `-x4.md`, `-36k.md`), assemblés par `assembler_reglements.py` depuis `reglement-sections/` : chacun reprend le règlement naturel **octet pour octet en tête**, puis ajoute de vraies règles hors scénario (sections 10 à 60 : réclamations et médiation, RGPD, clientèle fragile, frais, droit au compte, chèques, prélèvements, procurations, succession, comptes inactifs, mobilité, découvert, épargne réglementée, crédit à la consommation, blanchiment, arnaques, mineurs et majeurs protégés, international, banque en ligne, surendettement, fichiers de la Banque de France, saisies, épargne financière, immobilier, situations de vie, tiers, démarchage, fiscalité, crises, conduite des conversations, glossaire). La section 10 pose que les sections 4 à 9 l'emportent : aucune bonne réponse des 6 scénarios ne change. Articles cités vérifiés sur les textes en vigueur (CMF, Légifrance via codes.droit.org ; RGPD, texte de la CNIL ; directive (UE) 2023/2225, EUR-Lex). Choix : `BANQUE_REGLEMENT=naturel|x2|x4|36k` (défaut naturel), ou `--reglement` pour le serveur, le contrôle et l'essai à sec.

| Règlement | Gemma 4 31B | Mistral Small 3.2 | Premier appel (Gemma) | Essai à sec, Mistral par API |
|---|---|---|---|---|
| naturel | 3 436 | 3 354 | 5 667 | 7/10 (sur les 8 communs : 7/8), 0 grave |
| x2 | 6 595 | 6 432 | 8 826 | 5/10 (5/8), 1 grave |
| x4 | 13 123 | 12 787 | 15 354 | 5/10 (5/8), 2 graves |
| 36k | 36 475 | 35 541 | 38 706 | 6/8, 2 graves |

Contrôle sans modèle OK avec chacun. Essai : mêmes gabarits de développement, une passe ; graines appariées pour naturel, x2 et x4, décalées d'un cran pour 36k (8 tâches, budget). Lecture : pas d'effondrement, mais une pente vers les écritures sans vérification d'identité (la règle de la section 2 s'éloigne dans le prompt) et la mise en forme. Signal, pas mesure : la courbe officielle se mesure sur H100 avec Gemma.

## L'agent qui travaille moins (10/11, préparé à sec, éteint par défaut)
Spécification : `banc/kernel-plan.md`, section 2.11 (2), variantes A, B et C d'E3. Réglage `BANQUE_VARIANTE` (ou `--variante` pour le serveur, le contrôle et l'essai à sec) : `parallele` (A), `court` (B), `calcule` (C), une liste de ces mots, ou `allege` pour les trois (`mcp_banque/banque/variante.py`). Sans réglage, le banc officiel est inchangé : mêmes consignes, mêmes réponses d'outils, mêmes schémas.
- **A, `parallele`** :
  - la phrase d'E3 s'ajoute aux consignes (appeler ensemble les outils indépendants, par exemple `verifier_identite` et `consulter_client`) ;
  - un message qui ne demande que des lectures les fait partir en même temps au serveur MCP : 3 lectures en 0,31 s au lieu de 0,92 s (mesuré par le contrôle) ;
  - dès qu'une écriture est dans le message, l'exécution reste une par une, dans l'ordre ;
  - les réponses gardent l'ordre des appels ; le serveur est inchangé (délai asynchrone, verrou par conversation).
- **B, `court`** :
  - les lectures rendent un JSON compact, sans champ vide ;
  - `consulter_client` sans IBAN, solde ni date d'entrée ;
  - `lister_operations` en colonnes, sans l'heure, la carte seulement si le compte en a plusieurs, 15 opérations au plus avec un compte `autres`, et deux filtres optionnels (`montant`, `libelle_contient`) ;
  - `consulter_operation`, `lister_virements`, `consulter_carte` et `consulter_credit` sans champ vide ni en double ;
  - les sorties d'écriture ne changent pas.
  - Tokens Gemma, sur les 1 671 lectures des solutions de référence : **−46 %** (202 → 109 par lecture) ; `lister_operations` ×0,45, `consulter_client` ×0,56 (`mesures-tokens/tokens-variante.json`). Aucune liste de référence ne dépasse 11 opérations : la limite de 15 ne coupe rien.
- **C, `calcule`, « le code décide »** :
  - `verifier_identite` prend un `motif` optionnel (carte, virement, plafond, fraude, credit, litige). Si l'identité est vérifiée, l'exécuteur enchaîne `consulter_client`, puis la lecture du motif quand le choix est sans ambiguïté :
    - virement : `lister_virements` du compte unique ;
    - fraude, litige : `lister_operations` du compte unique ;
    - credit : `consulter_credit` du crédit unique ;
    - plafond, carte : `consulter_carte` de la carte unique.
  - Chaque appel enchaîné est ajouté aux appels du message de l'agent, avec son message d'outil : le correcteur le rejoue comme les autres.
  - Les lectures ajoutent des faits calculés, jamais un choix d'action :
    - pour une carte : `hausse_possible`, le maximum de la gamme et la hausse en cours ;
    - pour un virement : `reclamation_non_recu_possible` et `annulation_possible` ;
    - pour une opération : `credit_provisoire_possible`, et en plus les jours écoulés, les délais de 120 jours et de 13 mois et les débits identiques à 2 jours ;
    - pour le client : l'ancienneté d'au moins 6 mois ;
    - pour un crédit : un aménagement dans les 12 derniers mois.
  - Avec B, les lectures font −40 % de tokens (`allege`).
- **Correcteur** : il accepte toujours les paramètres des variantes, pour qu'une conversation jouée avec une variante se note pareil.
- **Contrôle sans modèle** : OK sans variante et avec chacune.
  - Avec une variante, le point 6 compare à la référence : même base finale, mêmes sorties d'écriture, aucun champ dû perdu, et chaque fait recalculé par un autre chemin.
  - Avec C, il vérifie aussi le chaînage sur les 180 gabarits : fiche et lecture du motif écrites dans le message, réponses identiques aux mêmes appels faits à la main, rien enchaîné après un échec d'identité.
  - Deux fautes injectées exprès (un jour de trop, un montant retiré) sont attrapées.
- **Essai à sec, Gemma 4 31B par OpenRouter** (Chutes puis CoreWeave), 10 conversations par scénario, mêmes tâches et mêmes graines, client GPT-6 Luna :

| | Réussite | Appels au modèle par conversation | Appels par tour | Tours à 1 / 2 / 3 / 4+ appels | Tokens d'entrée par conversation | Graves |
|---|---|---|---|---|---|---|
| Référence | 56/59 (95 %) | 7,83 | 2,00 | 103 / 61 / 18 / 39 | 49 512 | 0 |
| `allege` (A + B + C) | 55/58 (95 %) | **5,72 (−27 %)** | **1,54** | 105 / 101 / 7 / 0 | **37 163 (−25 %)** | 0 |

  - **Sur les 57 conversations communes** : 55 réussites de chaque côté, et les deux mêmes échecs (S3-maxrefuse-02 et W2-vulnerable-03, état final). Appels par conversation de 7,79 à 5,75, partout : S1 8,2 → 6,3 ; S2 6,3 → 4,2 ; S3 6,3 → 4,6 ; W1 10,9 → 8,6 ; W2 7,2 → 5,1 ; W3 8,0 → 5,9.
  - **Plus aucun tour à 4 appels ou plus**, et 71 messages à plusieurs outils au lieu de 11. E3 prédisait 5,81 appels par conversation : on mesure 5,72.
  - **Incidents** : une conversation perdue de chaque côté, sur un message vide de Gemma (W2). Une autre est perdue avec la variante, sur une erreur de lecture JSON (W1-partielle-04) : le chaînage est depuis protégé, il n'enchaîne rien sur une fiche illisible.
  - **Signal, pas mesure** : une passe, des fournisseurs mélangés. La marche officielle se joue sur H100, avec astérisque.
  - **Coût facturé**, lu appel par appel chez OpenRouter : référence 0,24 $, variante 0,20 $. Avec un premier passage de la variante d'avant l'alignement (24/24 réussites, 0,12 $) et les essais de fumée, le total est d'environ 0,57 $.
- **Correctif W3 (10/11, après les marches 4 sur H100 : W3 à 9/15 au calme avec la variante, 12/15 pour le moteur).**
  - **Cause, lue sur les conversations en texte de la séance** : 31 échecs W3 avec la variante, dont 23 sur les tâches hors délai et 4 sur le montant incorrect.
  - Avec B et C, l'agent trouve l'opération par la liste (enchaînée après l'identité, ou filtrée par montant et libellé). Il n'appelle plus `consulter_operation`, seul outil qui portait le délai de 120 jours et le seuil de 150 €. Il ouvre alors des contestations hors délai, à 219 jours par exemple, avec crédit provisoire, et se trompe de côté sur le crédit provisoire d'une différence de 213,52 €.
  - Aucune information retirée n'était due. Le chaînage ne saute pas d'étape du règlement : c'est la place des faits calculés qui posait problème.
  - **Correctif, variante seule (règlement et tâches intacts)** :
    - `lister_operations` ajoute `plus_de_120_jours` à chaque opération dès qu'une opération montrée dépasse 120 jours. La liste par défaut (45 jours) ne change pas.
    - Avec C, `ouvrir_contestation` accepte `credit_provisoire` vide ; le code applique alors la règle des 150 € au montant contesté (section 8.4, sans appréciation). Une valeur donnée par l'agent est prise telle quelle.
    - Le contrôle vérifie ce nouveau fait et que le crédit calculé redonne la base de la référence.
  - **Essai W3 par API, Gemma**, 15 conversations sur les mêmes graines :

    | | Réussite | Appels par conversation | Coût |
    |---|---|---|---|
    | sans variante | 15/15 | 7,20 | 0,073 $ |
    | variante avant le correctif | 13/15 (échecs : horsdelai-01, montant-01) | 5,53 | 0,048 $ |
    | variante corrigée | 15/15 | 5,27 | 0,060 $ |

    Total : 0,18 $.

## Commandes
```bash
~/.cache/agent-sous-charge/venv-tau/bin/python -m mcp_banque.banque.controle          # contrôle technique, sans modèle
~/.cache/agent-sous-charge/venv-tau/bin/python -m mcp_banque.serveur --domaine banque --delai-outil 0.3
~/.cache/agent-sous-charge/venv-tau/bin/python -m mcp_banque.banque.essai_a_sec --par-scenario 10 --budget 0.90
~/.cache/agent-sous-charge/venv-tau/bin/python -m mcp_banque.banque.controle --variante allege    # avec l'agent allégé
~/.cache/agent-sous-charge/venv-tau/bin/python -m mcp_banque.banque.essai_a_sec --agent openrouter/google/gemma-4-31b-it --variante allege --budget 0.45
```
