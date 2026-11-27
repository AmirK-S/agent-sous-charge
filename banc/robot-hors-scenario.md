# Le robot « hors scénario » (10/11/2026) : l'analyse de sensibilité d'E3, désactivée au gel

Demande : `banc/plan-optimisation.md`, § 7 (E3 v24). De vrais clients sortent du sujet, se répètent, se trompent,
bavardent. Ce profil de robot sert à mesurer ce que deviennent les pistes qui vivent de la régularité (b1, b3). Il
ne change rien à la population du gel.

## Le réglage

- **Activation** : `--robot-ia '{"profil": "hors_scenario"}'` du moteur de charge (`charge.moteur`, `charge.calme`).
  La part visée se règle avec `"part_hors_scenario"` (0,20 par défaut). Sans le réglage, le profil vaut `scenario`.
- **Le gel est inchangé** : même prompt, mêmes corps envoyés, même empreinte. Celle-ci n'a pas de champ en plus ;
  `charge/tests/test_hors_scenario.py` le vérifie.
- **Même robot** : GPT-6 Luna, température 0, mêmes fournisseurs, même prompt de base (`PROMPT_ROBOT`).
- **Le tirage est fait par le code**, pas par le modèle : à température 0, celui-ci ne varierait pas.
  - Il est stratifié, avec un décalage par conversation (graine) : la part demandée vaut la part visée à un tour près
    par conversation, et se rejoue à l'identique.
  - Pour chaque tour hors scénario, un des huit comportements tirés des corpus d'E3 : sortir du sujet, se répéter, se
    tromper puis se corriger, poser une autre question, bavarder, s'impatienter, poser une question hors du périmètre
    d'une banque, menacer d'abandonner.
- **La consigne du tour** est ajoutée au dernier message que lit le robot, jamais à son historique. L'assistant ne la
  voit pas.
- **Le client garde son objectif**, pour que la tâche et le correcteur restent valables :
  - l'erreur est corrigée dans le même message ;
  - l'autre question est suivie de la demande ;
  - « abandon » menace d'abandonner sans le faire ;
  - un vrai abandon fausserait la réussite, il se mesure à part.
- **Journal** : chaque ligne `robot` porte `hors_scenario`, le comportement demandé ou `null`. Le champ n'existe
  qu'avec ce profil. L'empreinte de la séance porte le profil, la part et l'empreinte des comportements.

## Le contrôle

`python -m charge.controle_hors_scenario jouer --n 10 --sortie DOSSIER` lance tout en local : le vrai moteur au
calme (2 à la fois), le banc d'E1 avec son serveur MCP, et l'agent Gemma 4 31B par OpenRouter, par un relais local qui
ajoute la clé.

Chaque message du client est ensuite jugé par GPT-6 Luna, qui ne connaît ni le profil ni la consigne. Il voit
l'objectif du client, le dernier message de l'assistant et le message du client.

`juger` passe le même juge sur n'importe quelles conversations en texte.

| 10 conversations au calme | Tours demandés hors scénario | **Tours jugés hors scénario** | Consignes suivies | Hors scénario sans consigne | Réussite |
|---|---|---|---|---|---|
| Témoin : robots du gel (séance H100 du 10/11) | — | **0/29 (0 %)** | — | 0/29 | — |
| Part 0,20, tirage indépendant à chaque tour (abandonné) | 4/33 (12 %) | 3/33 (9 %) | 3/3 messages non vides | 0/29 | 10/10 |
| **Part 0,20, tirage stratifié (le défaut)** | 6/31 (19 %) | **5/31 (16 %)** | 4/6 | 1/25 | 9/10 (un raccroché à 30 s : lenteur de l'API) |
| Part 0,25, tirage stratifié | 7/29 (24 %) | **8/29 (28 %)** | 7/7 | 1/22 | 10/10 |

- **Le robot suit environ 80 % des consignes** (11 sur 13 messages non vides sur les deux essais stratifiés). Quand il
  en saute une, c'est souvent pour répondre d'abord à la question d'identité.
- **Ce qu'il fait réellement sort du scénario dans 16 à 28 % des tours, selon la part réglée.** C'est la cible
  d'environ 20 % d'E3 (fourchette de 10 à 30 %), sur des échantillons de 30 tours : à ±7 points près.
- **Le juge ne voit presque rien hors scénario quand il n'y a pas de consigne** (2 tours sur 76). Un des deux est la
  tâche « identité » elle-même, où le client a oublié son ancien code postal.
- **La réussite de l'agent reste au plancher**, sur 10 conversations par essai. Ce n'est pas une mesure de qualité :
  la campagne de sensibilité la fera.
- Coût des trois essais et du témoin : environ 0,2 $ (Gemma par API 0,04 à 0,05 $ par essai, d'après les tokens ;
  robots 0,004 $ par essai ; juge 0,003 $ par passage).

## Pour la campagne de sensibilité

- Jouer les mêmes paliers que le gel avec le profil `hors_scenario`, part 0,20 (le défaut). Ajouter 0,25 pour le
  haut de la fourchette.
- Publier à côté du gel : réussite par scénario, tokens générés par tour, et ce que deviennent b1 et b3.
- Contrôle de chaque séance : `juger` sur l'échantillon de textes (`--textes`, `--part-textes`) et le journal de la
  séance.
