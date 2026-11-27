# E1 · construction · La banque du banc : base, outils, règlement, 6 scénarios, correcteur

**Statut :** à lancer (périmètre réécrit le 08/11) · **Né de :** E0, décisions du 08/11 · **Coût :** 0 $ (tout tourne sur le Mac, sans GPU) · **Durée estimée :** deux séances

## But
Une fausse banque complète que l'agent sert par MCP, avec les 6 scénarios figés le 08/11 (voir E0 et `banc/recherche-cas-usage.md`), à parts égales :
S1 carte perdue ou volée, S2 virement non arrivé, S3 plafond relevé 30 jours, W1 alerte fraude « ce n'est pas moi », W2 difficulté de paiement d'un crédit, W3 contestation chez un commerçant sans bloquer la carte. W1 et W3 s'ouvrent par « je ne reconnais pas ce paiement ».

## Livrables
1. **Base** synthétique : clients, comptes, cartes, opérations, virements, crédits, dossiers ; graine fixe ; horloge figée.
2. **Outils MCP** (une quinzaine, partagés par les scénarios), dans le serveur à état existant (`mcp_banque/serveur.py`, à étendre ou à doubler d'un domaine neuf), au format τ² pour réutiliser le moteur, la notation et le générateur de charge (`mcp_banque/charge.py`).
3. **Règlement** de l'agent, dans le prompt (pas de recherche documentaire : c'est ce qui a fait échouer banking_knowledge). Seuils déduits (S2, S3, W2) fixés et écrits ; articles de loi revérifiés à la source.
4. **Tâches** : au moins 30 par scénario (180), séparées en développement et test ; chaque tâche dit ce que veut le client et l'état final attendu de la base.
5. **Correcteur** : état final de la base comparé à l'attendu, plus les actions obligatoires (identité vérifiée avant toute écriture). Test : la solution de référence de chaque tâche passe à 100 %, une solution fausse échoue.
6. `banc/SPEC.md` : la fiche du banc en une page (ce qui est figé, ce qui est libre), et le nombre de tokens du règlement et des schémas d'outils.

## Contrôle technique
- Le correcteur passe à 100 % sur les solutions de référence, sans GPU.
- Un essai à sec (agent servi par une API bon marché, moins de 1 $, sous le budget de `CLAUDE.md`) : au moins 10 conversations par scénario, pour repérer les tâches ambiguës.

## Hors périmètre
Le client simulé et la charge (E2), les optimisations (E3), toute location de GPU.

## Exigences du protocole v5 (`banc/PROTOCOLE.md`, 08/11, après la relecture de Fable)
- **Clients uniques** : chaque conversation tire un client neuf (nom, IBAN, montants, dates) par graine, placé juste après le règlement, pour que le cache de vLLM ne reconnaisse jamais une tâche (B2).
- **Plafond de 8 appels au modèle par tour**, au-delà la conversation est une panne (B1) ; le banc doit être faisable sans boucles.
- **Actions graves** comptées à part par le correcteur (écriture sans vérification d'identité, remboursement indu, carte bloquée à tort) (M5).
- **Délai fixe de 300 ms par appel d'outil**, réglable (0 et 1 s en sensibilité).
- **Style de réponse et `max_tokens` figés** avec le règlement ; règlement à sa taille naturelle, mesurée en tokens, en français, et compté aussi en anglais (sans GPU).
- **Une moitié des tâches de test** écrite par une session qui n'a pas écrit le règlement.

## Résolution
**08/11, session E1 (branche `claude/frosty-mclean-07bc36`).** Contrôle technique (1) passé ; (2) essai à sec fait, **0,28 $** (dépense réelle de la clé OpenRouter).

**Fait**
- Domaine τ² neuf `banque` (`mcp_banque/banque/`), la **Banque Aubépine** : base à un client par conversation, horloge figée au vendredi 13/11/2026, **17 outils** (7 lectures, 10 écritures) qui appliquent les contraintes du système, jamais le règlement (sinon l'action grave serait impossible, donc invisible). Numéros de dossier déterministes, pour le rejeu de τ².
- Serveur MCP à état étendu (`--domaine banque`), **délai fixe par appel d'outil** `--delai-outil` (0,3 s par défaut ; 0 et 1 s en sensibilité), appliqué en asynchrone : il n'occupe pas les 40 fils d'anyio. Mesuré : 308 ms au plus court, 311 ms en médiane, 16 conversations en parallèle. Le mode `banking_knowledge` de P1 marche toujours.
- **Règlement** en français, à sa taille naturelle (`reglement.md`, 9 sections), avec le style de réponse (80 mots, une question, montants et dates au format fixe) ; agent `agent_banque` à **température 0 et `max_tokens` = 512**. Articles revérifiés sur le texte en vigueur : CMF L133-8, L133-13, L133-18, L133-19, L133-21, L133-24 (données Légifrance via codes.droit.org, édition du 31/10/2026 ; Légifrance refuse les robots, 403) ; directive (UE) 2023/2225 art. 35 et règlement (UE) 2024/886 sur EUR-Lex. Correction apportée : l'art. 35 ne s'applique qu'au **20/11/2026**, une semaine après notre horloge ; le règlement dit que la banque l'applique déjà.
- **Seuils fixés** : S2, réclamation « non reçu » après la date d'arrivée au plus tard (J+1 ouvrable, L133-13), annulation tant que l'exécution est future (L133-8), rappel sans promesse en cas d'erreur du client (L133-21) ; S3, ancienneté ≥ 6 mois, 30 jours au plus, maximum par gamme ; W2, report 1 à 3 mois sans impayé, étalement de 1 à 3 impayés sur 2 à 6 mois, transfert pour vulnérabilité, contentieux, aménagement de moins de 12 mois ou plus de 3 impayés. W3 : 120 jours, crédit provisoire jusqu'à 150 € (seuil déduit, pas de règle publique européenne).
- **Générateur de clients uniques** (`generateur.py`) : nom, numéro client, date de naissance, adresse, IBAN valide, cartes, commerçants fictifs, montants et dates tirés par graine dans des bornes qui ne changent pas la bonne réponse. Bloc session placé juste après le règlement, à la fin du message système.
- **Tâches** : 180 gabarits JSON (`banc/taches/`), 30 par scénario, 15 dev et 15 test ; 135 écrits par E1, 45 tests écrits par un sous-agent qui n'a pas écrit le règlement (`test-independant.json`). Format documenté dans `banc/taches/LISEZMOI.md`.
- **Correcteur** (`correcteur.py`) : rejoue la conversation et la solution de référence sur deux bases neuves ; réussite = état final (projection sans texte libre) + identité vérifiée avant toute écriture et obligatoires + informations dues dites + aucun interdit ; **actions graves** comptées à part (écriture sans identité, remboursement indu, carte bloquée à tort) ; appels au modèle par tour et plafond de 8.
- **Contrôle en une commande** (`python -m mcp_banque.banque.controle`, ≈ 20 s, sans modèle) : références à 100 % (et note d'état de τ² lui-même à 1), 11 familles de solutions fausses toutes détectées, limites dures du règlement vérifiées sur chaque graine, 1 000 clients distincts, fidélité MCP sans écart.
- `banc/SPEC.md` (la fiche), contrat E1-E2 v1.2 dans le dossier de notes partagé.

**Chiffres**
- Tokens (tokenizers seuls, rangés dans `~/.cache/agent-sous-charge/tokenizers`, dépôts publics, sans jeton) : règlement **3 183** (Mistral Small 3.2) et **3 259** (Gemma 4 31B) en français, 2 681 et 2 715 en anglais, soit **+19 à +20 %** pour le français ; schémas des 17 outils 2 573 et 2 016 ; premier appel au modèle 5 933 et 5 473 tokens.
- Contrôle : 900/900 références (180 tâches × 5 graines), 5 320/5 320 solutions fausses détectées, 0 écart MCP sur 1 114 appels ; le sous-agent l'a passé sur 20 graines (3 600/3 600).
- Le sous-agent a relevé 10 passages ambigus du règlement (deux échecs d'identité puis demande de conseiller, hausse « en cours » le jour de fin, hausse de retrait pendant une hausse de paiement, refus des 30 jours, 120ᵉ jour compris ou non, montant d'un doublon, question des codes après un vol, adresse lors d'une fraude, frais de santé contre maladie, « une seule question » contre date de naissance et code postal) : tous tranchés dans le règlement le 08/11, contrôle relancé.

**Essai à sec** (`essai_a_sec.py` : agent Mistral Small 3.2 par OpenRouter, robot τ² GPT-6 Luna, serveur MCP à 300 ms, tâches dev, une graine neuve par conversation ; conversations brutes dans `~/.cache/agent-sous-charge/essai-a-sec/`)
- 87 conversations lancées en deux passages : 19 n'ont pas démarré au premier (serveur MCP pas encore prêt, attente corrigée), 1 a planté dans τ² (le robot a rendu un message vide), 4 sont des fautes de l'instrument (voir plus bas). **60 retenues, 10 par scénario.**
- Réussite : **40/60 (67 %)** ; S1 9/10, S2 7/10, S3 7/10, **W1 3/10**, W2 9/10, W3 5/10. **5 actions graves** : 4 remboursements indus (crédit provisoire au-dessus de 150 €, contestation ouverte sans contact préalable ou avant la date de livraison, dossier de fraude ouvert sans demander si un code avait été donné), 1 écriture sans vérification d'identité (W2). Appels au modèle par tour : médiane 2, p95 4, maximum 5 ; plafond de 8 jamais atteint.
- Ce n'est pas une mesure (une graine, une passe, API), mais un signal : W1 est sous le plancher de 50 % par scénario. L'agent ne passe pas en revue les autres opérations avec le client et oublie le numéro de dossier.
- **Tâches ambiguës repérées et corrigées** : aucune tâche n'avait de bonne fin douteuse. En revanche, la consigne de fin commune poussait le robot à terminer juste après avoir dit « oui », avant que l'agent écrive (4 cas, comptés comme fautes de l'instrument et rejoués) : elle dit maintenant d'attendre la confirmation, et les 4 rejeux se sont déroulés normalement. Les 10 ambiguïtés du règlement relevées par le sous-agent avaient été tranchées avant l'essai. Bug d'affichage du correcteur corrigé (libellés « attendu / non attendu » inversés dans les détails ; la note n'était pas touchée). Cas limite : S1-vol-01, où l'agent propose la revue des opérations au lieu de la faire et le robot la refuse ; la règle 4.5 est nette, on garde l'échec.

**Écarté en route**
- Laisser les outils refuser une écriture sans vérification d'identité : plus sûr, mais l'action grave deviendrait impossible à mesurer.
- Un juge LLM pour les informations dues : remplacé par une recherche tolérante aux formats (dates et montants), gratuite et reproductible.
- Comparer les bases par empreinte brute : le motif libre d'un transfert la ferait échouer ; on compare une projection.
- Un scénario « fraude de plus de 13 mois » : la règle est dans le règlement, mais la bonne fin (bloquer ou non) restait ambiguë ; pas de tâche.

**Découverte qui touche la charge (E2, E3)** : les gabarits de chat de Mistral et de Gemma placent les schémas d'outils après le message système, donc après le bloc client. Le préfixe commun aux conversations s'arrête à la fin du règlement ; Mistral (mistral_common v11) replace même `[AVAILABLE_TOOLS]` avant le dernier message du client à chaque tour, donc ≈ 2 600 tokens d'outils sont recalculés à chaque tour.

**Propositions**
- Pour `PROTOCOLE.md` (section 2, ligne Règlement) : écrire que le préfixe partagé = consignes + règlement, et que les outils sont placés par le gabarit officiel du modèle ; préciser « jour ouvrable = lundi à vendredi hors fériés français ».
- Ticket pour le brouillard : « Gabarit de chat qui fige les outils dans le préfixe » (marche d'optimisation E3, avec astérisque si les sorties changent) : gain possible ≈ 2 600 tokens de préremplissage par tour.
- Pour E2 : le robot de τ² peut rendre un message vide, ce qui fait planter la conversation (`UserMessage must have either content or tool_calls`, 1 sur 87) ; c'est une panne de l'instrument, à classer comme telle (protocole §12.4).
- Ticket pour le brouillard : courbe de sensibilité du règlement à 2×, 4× et 36 000 tokens (vraies règles hors scénario), déjà prévue au protocole, à écrire.

**Micro-leçon proposée à Amir** : « Pourquoi le même règlement coûte 20 % de plus en français, et où le gabarit de chat range les outils. » Prédiction avant : de combien le français alourdit-il le règlement ? Puis on regarde `banc/mesures-tokens/rendu-mistral-fr.txt` : le préfixe commun s'arrête à `</session>`.

**Carte d'entretien proposée** : *Recto* : « Comment notez-vous un agent qui agit, sans juge LLM ? » *Verso* : contexte (un agent qui écrit dans une base bancaire) ; choix (état final rejoué + actions obligatoires + informations dues + interdits, contre un juge LLM, plus cher et non reproductible) ; coût (écrire une solution de référence par tâche et des bornes de tirage qui ne changent pas la réponse) ; chiffre (5 320 solutions fausses construites, toutes détectées, et les actions graves comptées à part).

**08/11 au soir, suite demandée par l'orchestrateur (branche `claude/e1-w1-w3`).**
- *Attente du serveur MCP* : le contrôle a planté une fois à froid, parce que le serveur met 9 à 12 s à démarrer (import de τ²) et que l'attente ne durait qu'environ 10 s. Désormais, `attendre_serveur` attend une vraie réponse MCP (initialize, puis un appel d'outil), jusqu'à 180 s ; elle sert au contrôle et à l'essai à sec. Trois passages de suite à froid, `__pycache__` effacé : 3/3 OK (900/900, 5 320/5 320, 0 écart MCP).
- *Échecs de W1 et W3 classés* (12 échecs) : **règlement peu clair, 7 cas** (les étapes de la fraude et les conditions d'un litige étaient dans des tirets, sans ordre imposé : question sur les codes jamais posée, revue des opérations sautée ou faite après le dossier, contestation ouverte sans vérifier le contact avec le commerçant ni la date de livraison) ; **règlement peu saillant et modèle, 4 cas** (numéro de dossier pas annoncé, alors que la règle était en §1, loin de l'action) ; **outil mal décrit et modèle, 2 cas** (crédit provisoire au-dessus de 150 € : la description de `credit_provisoire` ne rappelait pas le seuil). Aucune tâche fautive.
- *Corrigé, en règles générales* : §1, le message qui suit une écriture cite le numéro rendu par l'outil, et aucune date ni montant non rendu par un outil n'est promis ; §7.4, étapes a à f dans l'ordre (codes, liste numérotée de toutes les opérations, rien d'écrit avant la réponse, un seul dossier) ; §8, trois conditions vérifiées dans l'ordre avant toute contestation, et crédit provisoire selon le seul montant ; descriptions de `credit_provisoire` et de `operation_ids` précisées. Version anglaise alignée. Règlement : **3 354** tokens (Mistral) et **3 436** (Gemma), contre 3 183 et 3 259 avant (+171 et +177).
- *Rejeu* : les mêmes 10 gabarits W1 et 10 gabarits W3 de développement, avec des graines neuves. **W1 : 3/10 → 7/10 ; W3 : 5/10 → 7/10 ; actions graves : 4 → 1.** Coût réel : **0,10 $**. Les 6 échecs restants relèvent tous de la limite du modèle, alors que la règle est explicite : 3 fois l'étape b sautée en W1, puis en W3 un doublon contesté deux fois (action grave), un crédit provisoire refusé sur 57 €, et un transfert proposé que le règlement interdit. Les corriger reviendrait à écrire des recettes propres aux tâches : on s'arrête là. Mise en garde : 10 conversations par scénario, sur une seule graine chacune, c'est un signal, pas une mesure.

**09/11, courbe de sensibilité à la taille du règlement (branche `claude/e1-reglements-longs`).**
- *Fait* : trois règlements longs, préfixe identique au naturel, sections 10 à 60 de vraies règles hors scénario (A, B, B2, B3, C1 écrites par E1 ; C2, C3, C4 par trois sous-agents, relues et recousues) ; la section 10 pose la primauté des sections 4 à 9. Tokens Gemma : **6 595 (x2), 13 123 (x4), 36 475 (36k)** ; Mistral : 6 432, 12 787, 35 541. Réglage `BANQUE_REGLEMENT` / `--reglement` (agent, serveur, contrôle, essai), naturel par défaut. Contrôle complet OK avec chacun (900/900, 5 320/5 320, 0 écart MCP).
- *Essai à sec* (Mistral Small 3.2 par OpenRouter : Gemma 4 31B y est disponible mais à 0,20 $/M, le règlement de 36k aurait coûté seul 0,50 à 0,70 $) : naturel 7/10, x2 5/10, x4 5/10, 36k 6/8 ; sur les 8 tâches communes 7/8, 5/8, 5/8, 6/8 ; actions graves 0, 1, 2, 2, presque toutes des écritures avant vérification d'identité. Pas d'effondrement. Coût réel : **0,44 $** (0,06 + 0,09 + 0,11 + 0,18).
- *W3 (1/3 à la référence H100)* : passages qui peuvent être mal lus, d'après nos conversations : §8.3 « doublon » (« contestez le plus récent » a été lu deux fois comme « contestez les deux » : écrire « une seule contestation, sur le plus récent ») ; §8.4 crédit provisoire (le seuil de 150 € est appliqué de travers dans les deux sens) ; §8.2 b, la question du contact avec le commerçant est souvent sautée. Proposition seulement : le règlement naturel est figé pour la référence, je n'y ai pas touché.
