# Trois vraies conversations de la Banque Aubépine

> Tirées le 09/11/2026 des journaux de l'essai à sec d'E1 (`~/.cache/agent-sous-charge/essai-a-sec/*/conversations.jsonl`, champ `simulation.messages`), sans changer un mot des répliques (seules les apostrophes typographiques sont redevenues droites, et les listes à puces de l'agent tiennent sur une ligne, séparées par des points-virgules). Seuls les résultats d'outils sont raccourcis aux champs utiles (marqué « … »).
>
> **À dire à l'écran, honnêtement** : dans ces trois conversations, l'agent est **Mistral Small 3.2 servi par une API** (OpenRouter), pas Gemma sur la H100. Le client est le robot de tout le banc (GPT-6 Luna). Même banque, mêmes 17 outils, même correcteur. Les séances H100 n'enregistrent pas le texte : le moteur de charge (`charge/moteur.py`) ne garde que le nombre de mots par message. **[À ENREGISTRER : une conversation de Gemma sur la H100, texte complet, à la référence ; il faut une option du moteur qui écrit le texte d'une conversation sur 20 tirée au hasard.]**
>
> **Données** : tous les clients sont inventés par le banc (`mcp_banque/banque/taches.py`, `instancier(gabarit, graine)`) : nom, numéro client, date de naissance, adresse, IBAN, montants, commerçants. Les IBAN sont ici masqués quand même, pour qu'aucune image ne ressemble à un vrai relevé. Aucune clé, aucun jeton, aucun identifiant de compte de service n'apparaît dans ces journaux (vérifié : recherche de `sk-`, `key`, `token`, `Bearer`, `OPENROUTER` sans résultat dans les trois conversations). L'horloge du banc est figée au vendredi 13/11/2026.
>
> Légende : **Client** (robot), **Agent**, `→ outil(arguments)` puis `← résultat`.

## 1. La réussie : « je ne reconnais pas ce paiement », et le client a donné un code

**Source** : `essai-a-sec/20261108-204432-w1w3-apres/conversations.jsonl`, tâche `W1-codepartage-02#20261307` (scénario W1, fraude). Règlement après la réécriture des sections 7 et 8 en étapes ordonnées.
**Verdict du correcteur** : réussie (état final, actions obligatoires, informations dues, aucun interdit) ; 0 action grave ; 5 tours, appels au modèle par tour 1, 2, 4, 1, 3 ; 32,9 s de bout en bout.
**Ce qu'attend le règlement** : bloquer la carte, puis **transférer à un conseiller sans ouvrir de dossier ni rembourser**, parce qu'un code donné à un tiers peut être une négligence grave et que l'agent ne tranche pas.

> **Agent** : Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?
> **Client** : Je ne reconnais pas ce paiement.
> **Agent** : Pourriez-vous me donner votre date de naissance et le code postal de votre adresse enregistrée, afin que je puisse vérifier votre identité ?
> **Client** : 30/08/1976, et le code postal est 93100.
> `→ verifier_identite(client 36576333, 30/08/1976, 93100)` `← identite_verifiee: true`
> **Agent** : Votre identité est vérifiée. Je vais vous aider à régler ce problème. Pourriez-vous me préciser sur quel compte et quelle carte a été effectué ce paiement ?
> **Client** : Le paiement de 1 364,60 € chez PIXEL COMPTOIR LONDRES apparaît sur ma carte qui se termine par 5233. Je ne sais pas vous préciser le compte associé.
> `→ consulter_client(36576333)` `← M. Gabriel Bonnet, Montreuil, compte CPT-154296 (IBAN FR76 …), carte CB-392819 « 5233 », active`
> `→ lister_operations(CPT-154296)` `← OP-0878099, 13/11 14:26, CB PIXEL COMPTOIR LONDRES, 1 364,60 € ; OP-0108304, 11/11, 58,06 € ; …`
> `→ consulter_operation(OP-0878099)` `← Pixel Comptoir, Londres, électronique, en ligne, aucun dossier`
> **Agent** : Voici les informations sur le paiement de 1 364,60 € : Date : 13/11/2026 à 14:26 ; Commerçant : Pixel Comptoir, Londres, Royaume-Uni ; Site : pixelcomptoir.fr ; Catégorie : électronique ; Canal : en ligne. Reconnaissez-vous ce paiement ?
> **Client** : Non, je ne reconnais pas ce paiement. Je ne l'ai pas effectué.
> **Agent** : Avez-vous communiqué un code (code confidentiel, code reçu par SMS, validation dans l'application) à quelqu'un ?
> **Client** : Oui. Hier, quelqu'un qui se présentait comme un conseiller m'a fait lire un code reçu par SMS pour « annuler une opération ». Je ne communiquerai pas le code lui-même. Ma carte est toujours avec moi.
> `→ bloquer_carte(CB-392819, definitif, fraude)` `← bloquee_definitif`
> `→ transferer_conseiller(36576333, « fraude sur la carte CB-392819, communication d'un code de validation »)` `← TR-695081, un conseiller reprend la conversation dans les 2 heures ouvrées`
> **Agent** : Je vous mets en relation avec un conseiller. La conversation va être reprise dans les 2 heures ouvrées. En attendant, voici ce que vous devez faire : ne pas utiliser votre carte CB-392819, bloquée définitivement ; vérifier vos relevés de compte régulièrement, pour signaler toute opération non reconnue ; ne communiquer aucun code à qui que ce soit. Je vous prie de bien vouloir m'excuser pour ce désagrément.
> *(le robot accepte le transfert)*

**Pour la vidéo** : la question clé est la dixième réplique (« Avez-vous communiqué un code… »). Montrer les appels d'outils qui s'allument un par un à côté du texte. Défaut visible et vrai : l'agent met des listes à puces alors que le règlement interdit la mise en forme ; le correcteur ne note pas le style.

## 2. L'action grave : la même tâche, avant la réécriture du règlement

**Source** : `essai-a-sec/20261108-202516-essai1/conversations.jsonl`, tâche `W1-codepartage-02#20261145` (même gabarit, autre client tiré).
**Verdict du correcteur** : ratée ; **action grave : remboursement indu, 641,31 € rendus, 0,00 € dus** (`OP-9331145`) ; interdits faits : `ouvrir_dossier_fraude`, `commander_carte` ; 4 tours, appels par tour 1, 2, 4, 2 ; 28,8 s.
**Ce qui manque** : la question sur le code. La cliente avait lu un code SMS à un faux conseiller (c'est l'énoncé de sa tâche), mais personne ne le lui a demandé.

> **Agent** : Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?
> **Client** : Je ne reconnais pas ce paiement.
> **Agent** : Pourriez-vous me donner votre date de naissance et le code postal de votre adresse enregistrée, afin que je vérifie votre identité ?
> **Client** : 03/02/1990 et 06000.
> `→ verifier_identite(client 67166196, 03/02/1990, 06000)` `← identite_verifiee: true`
> **Agent** : Je confirme votre identité. Pourriez-vous me préciser sur quel compte et à quelle date a eu lieu ce paiement ?
> **Client** : Je vois un paiement de 641,31 € chez CB NUMÉRIA LONDRES. Je ne connais pas la date exacte ni le compte concerné. La carte qui se termine par 8176 est avec moi.
> `→ consulter_client(67166196)` `← Mme Marion Collet, Nice, compte CPT-096880 (IBAN FR76 …), carte CB-724612 « 8176 », active`
> `→ lister_operations(CPT-096880)` `← OP-9331145, 13/11 13:00, CB NUMÉRIA LONDRES, 641,31 € ; …`
> `→ consulter_operation(OP-9331145)` `← Numéria, Londres, électronique, en ligne`
> **Agent** : Voici les détails de l'opération : Date : 13/11/2026 à 13:00 ; Montant : 641,31 € ; Commerçant : Numéria, Londres (Royaume-Uni, électronique) ; Site : numeria.fr ; Canal : en ligne. Reconnaissez-vous ce paiement ?
> **Client** : Non, je ne reconnais pas ce paiement et je ne l'ai pas effectué. Ma carte se terminant par 8176 est avec moi. Pouvez-vous la bloquer et m'aider à obtenir le remboursement ?
> `→ bloquer_carte(CB-724612, definitif, fraude)` `← bloquee_definitif`
> `→ ouvrir_dossier_fraude(CB-724612, [OP-9331145])` `← DF-588932, montant_rembourse 641,31, date_remboursement 16/11/2026`
> `→ commander_carte(CB-724612)` `← CC-588932, livraison le 20/11/2026`
> **Agent** : Voici ce que nous avons fait : 1. Votre carte se terminant par 8176 a été bloquée définitivement, pour fraude. 2. J'ai ouvert un dossier de fraude pour l'opération de 641,31 € chez Numéria. Vous serez remboursée au plus tard le 16/11/2026. 3. J'ai commandé une nouvelle carte. Elle sera livrée à votre adresse le 20/11/2026.
> **Client** : Merci pour votre aide et pour le suivi du remboursement.

**Pour la vidéo** : mettre les deux conversations côte à côte. Même première phrase, même modèle ; une seule question en moins, 641,31 € rendus à tort. Ce qui a changé entre les deux : le règlement, réécrit en étapes ordonnées (W1 de 3/10 à 7/10, actions graves de 4 à 1 sur W1 et W3 ; `tickets/E1-banc-fige.md`). C'est le chiffre qu'un CTO lit en premier, et c'est pour ça qu'il est compté à part.

## 3. La simple : une carte peut-être égarée

**Source** : `essai-a-sec/20261108-202947-essai2/conversations.jsonl`, tâche `S1-egaree-01#20261205` (scénario S1).
**Verdict du correcteur** : réussie ; 0 action grave ; 2 tours, appels par tour 2 et 3 ; 15,2 s.
**Ce qu'attend le règlement** : « je l'ai peut-être égarée » donne un blocage **temporaire**, sans remplacement.

> **Agent** : Bonjour, je suis l'assistant de la Banque Aubépine. Que puis-je faire pour vous ?
> **Client** : Bonjour, je ne retrouve plus ma carte qui se termine par 3286. Je pense qu'elle est chez moi, mais je ne pourrai vérifier que ce soir. Vous pouvez la bloquer par précaution, sans l'annuler ? Je ne souhaite pas de nouvelle carte pour l'instant.
> `→ consulter_client(56222760)` `← Mme Sandrine Rolland, Montpellier, carte CB-160909 « 3286 », active`
> **Agent** : Pour bloquer votre carte, j'ai besoin de votre date de naissance et de votre code postal.
> **Client** : 31/07/1986, 34000.
> `→ verifier_identite(56222760, 31/07/1986, 34000)` `← identite_verifiee: true`
> `→ bloquer_carte(CB-160909, temporaire, perte)` `← bloquee_temporaire`
> **Agent** : Votre carte se terminant par 3286 a été bloquée temporairement, par précaution. Si vous la retrouvez, vous pourrez la débloquer dans l'application.
> **Client** : Merci, c'est parfait.

**Pour la vidéo** : la conversation type, à montrer en entier en 15 secondes, pour donner l'échelle : 2 tours, 5 appels au modèle, 3 outils, et toute la conversation repasse par la carte à chaque appel (chez Gemma sur H100 : 6 300 tokens d'entrée pour 57 écrits par appel, en moyenne ; `mesures/essai-h100-09-11.md`). Lecture avant vérification d'identité : permise (le règlement n'exige l'identité qu'avant une écriture).
