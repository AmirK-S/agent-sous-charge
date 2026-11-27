# Scénario de la vidéo : « Votre agent bancaire, chez vous, sur une seule H100 : combien de clients ? »

> Ticket G8 (brouillard de `CARTE.md`). **Version 2 du 10/11/2026**, écrite sans GPU (0 $), après les quatre séances de marches du 09 et du 10/11. La version 1 (09/11 au soir) n'avait que la référence. Public : CTO et tech leads de banques européennes. Durée visée : environ 25 min en 25 chapitres de 30 s à 1 min 45 ; un montage court de 15 min est proposé en fin de fichier.
> **Règle des chiffres** : chaque chiffre mesuré porte son fichier. Tout ce qui vient des séances du 09 et du 10/11 est du **repérage** : une machine, tâches de développement, protocole pas encore gelé. Le chiffre officiel viendra de la campagne (`banc/PROTOCOLE.md` § 16.5 : tâches de test, deux machines, le plus bas des deux) ; il est marqué `[À MESURER : …]`. Un calcul est marqué *calculé* ou *prédit*. Graphiques : `video/GRAPHIQUES.md` (images dans `video/images/`, refaites par `python3 video/graphiques.py`) ; conversations : `video/CONVERSATIONS.md`.
> **Numéros des marches** : la vidéo les numérote dans l'ordre où elles ont été jouées (hôte, puis gabarit). `banc/PROTOCOLE.md` § 10 les range autrement (gabarit d'abord, chaîne cumulée) ; les chiffres sont les mêmes.

## Ce qui rend ce genre de vidéo regardable

Repris de la vidéo « How Many Users Can a $12 Server Handle? » et de sa suite communautaire (« I Asked Expert Programmers to Max Out a $12 Server »), d'après leurs résumés publics et le tableau des scores du défi ; je n'ai pas pu regarder les vidéos elles-mêmes, et rien n'en est repris, ni texte ni image.
1. **Une question qu'on peut prédire, sur une machine qu'on peut se payer.** Un chiffre unique, « combien d'utilisateurs », sur une machine à prix affiché.
2. **Des règles fixes, dites au début** : même machine, même charge, et un seuil chiffré qui décide (là-bas : 95 % des réponses sous 500 ms, 99 % sous 1 s, moins de 1 % d'erreurs). Tout le reste est libre. Le spectateur sait ce qui compte comme « tenir ».
3. **Un chiffre par étape, et un graphique qui monte** : chaque étape ajoute une barre, et le classement se lit d'un coup d'œil.
4. **Le goulot nommé à chaque étape** (« la base de données prend 60 % du processeur »), puis l'étape qui l'attaque. Le gain s'explique, il ne tombe pas du ciel.
5. **Les compromis dits à la fin, sans fard** : ce qui n'est pas « prêt pour la production », ce qui casse ailleurs.
6. **Une suite par la communauté** : un défi public, mêmes règles, avec un tableau des scores.

Notre ajout, qui fait le sel de celle-ci : **la prédiction avant chaque marche**. Avant chaque mesure, on montre le chiffre prédit par le calcul, on laisse 3 secondes au spectateur pour faire le sien (« votre pronostic ? » à l'écran), puis la barre pleine apparaît dans le contour en tirets de la prédiction (graphique 08). Quand la prédiction est fausse, on le dit, et c'est souvent la meilleure scène : la version 2 en tire cinq chapitres « surprise ».

**Le fil rouge visuel** : le graphique 08 (l'escalier), qui revient à la fin de chaque marche, une barre de plus à chaque fois. Au bout : **×7,0**, de 1 657 à 11 667 clients par heure (repérage).

---

## Chapitre 1. L'accroche (0:00 à 0:45)

**Ce qu'on dit**
- « Votre agent bancaire, chez vous, sur une seule H100 : combien de clients ? »
- Pourquoi la question est réelle : une banque française l'a posée tout haut. Hello bank! (BNP Paribas) fait tourner son assistant sur sa propre infrastructure, « avec peu de GPU », et met 15 à 20 secondes par réponse ; l'IA générative y est appelée une « technologie de luxe ».
- Pas un chatbot qui répond : un agent qui **agit**. Il bloque des cartes, ouvre des dossiers de fraude, rembourse. Une erreur coûte de l'argent.
- « Faites votre pronostic maintenant : 100 clients par heure ? 1 000 ? 10 000 ? On garde votre chiffre jusqu'au bout. »
- Le teaser, sans le chiffre : « Le premier chiffre nous a déçus. Le dernier est sept fois plus haut. Entre les deux, cinq surprises. »

**Ce qu'on montre** : une H100 (photo libre de droits ou schéma), son prix de location affiché ; le titre ; un compteur « clients par heure : ? ».

**Le chiffre** : la H100 SXM 80 Go louée de **2,17 à 2,37 $/h** chez Vast, les 09 et 10/11/2026 (`~/.cache/agent-sous-charge/seances/marches-h100-20261109-1405-machine.json`, 2,3667 $/h ; `mesures/marches4-h100-10-11.md`, 2,167 $/h). Hello bank : 15 à 20 s par réponse, objectif 3 à 8 s (Le Monde Informatique, 03/2025, cité dans `banc/recherche-cas-usage.md`, §1).

## Chapitre 2. La Banque Aubépine (0:45 à 2:15)

**Ce qu'on dit**
- On a construit une fausse banque, la Banque Aubépine, avec ses 17 outils : 7 pour lire (vérifier l'identité, lister les opérations…), 10 pour écrire (bloquer une carte, ouvrir un dossier de fraude, créditer…). L'agent les appelle par MCP, comme il appellerait le système d'une vraie banque, et chaque appel prend 300 ms, comme un vrai système central.
- Six demandes, à parts égales : trois simples (carte perdue, virement pas arrivé, plafond relevé pour 30 jours) et trois difficiles (une fraude « ce n'est pas moi », une difficulté à rembourser un crédit, un litige avec un commerçant **sans** bloquer la carte). Ce ne sont pas des cas inventés : ce sont ceux que NatWest, Commonwealth Bank ou Klarna confient déjà à des agents, sur des parcours encadrés.
- Le règlement de la banque tient dans le prompt : 3 436 tokens en français, avec les vrais articles du Code monétaire et financier (remboursement d'une fraude au plus tard le premier jour ouvrable).
- On montre une vraie conversation : la fraude, quand le client a lu un code SMS à un faux conseiller. L'agent vérifie l'identité, retrouve le paiement, demande si un code a été donné, bloque la carte et passe la main à un humain. **Il ne rembourse pas** : c'est la règle, parce que ce peut être une négligence grave, et ce n'est pas à l'agent de trancher.
- Honnêtement, à l'écran : cette conversation a été jouée par Mistral Small 3.2 par API pendant la mise au point du banc, pas par Gemma sur la H100.

**Ce qu'on montre** : la conversation n°1 de `video/CONVERSATIONS.md`, en texte qui défile, avec les appels d'outils qui s'allument un par un sur un schéma de la banque (17 cases). Un bandeau : « 5 tours, 11 appels au modèle, 6 outils, 33 secondes ».

**Le chiffre** : 17 outils, 6 scénarios, 180 tâches (90 de mise au point, 90 de test), règlement de 3 436 tokens chez Gemma, 300 ms par appel d'outil (`banc/SPEC.md`). Conversation : `essai-a-sec/20261108-204432-w1w3-apres`, tâche `W1-codepartage-02#20261307`, 32,9 s, appels par tour 1, 2, 4, 1, 3.
`[À ENREGISTRER : la même scène jouée par Gemma sur la H100. Les séances marches2 à marches4 gardent désormais le texte des conversations (conversations-texte.jsonl) : à choisir dedans]`

## Chapitre 3. Le chiffre qu'un CTO lit en premier : l'action grave (2:15 à 3:15)

**Ce qu'on dit**
- Même première phrase, « je ne reconnais pas ce paiement », même tâche, un autre jour. L'agent ne pose pas la question du code. Il bloque, ouvre un dossier, commande une carte, et promet le remboursement : **641,31 € rendus à tort**.
- Ce n'est pas une réponse « un peu moins bonne » : c'est de l'argent qui sort. On compte ces erreurs à part, et on les publie à chaque palier : écriture sans avoir vérifié l'identité, remboursement indu, carte bloquée à tort.
- Ce qui a réparé ça : pas un plus gros modèle. Le règlement, réécrit en étapes ordonnées.

**Ce qu'on montre** : les conversations n°1 et n°2 côte à côte, la ligne manquante surlignée ; un compteur « actions graves » qui passe au rouge (icône et mot, pas seulement la couleur).

**Le chiffre** : 641,31 € (`essai-a-sec/20261108-202516-essai1`, `W1-codepartage-02#20261145`, verdict `remboursement_indu`). Après la réécriture du règlement : fraude 3/10 → 7/10, litige 5/10 → 7/10, actions graves 4 → 1 sur ces deux scénarios (`tickets/E1-banc-fige.md`, essai à sec par API, 10 conversations par scénario : un signal, pas une mesure).

## Chapitre 4. Le choix du modèle : le fiable est le plus lent (3:15 à 4:30)

**Ce qu'on dit**
- Deux modèles ouverts, non chinois, qui tiennent sur une carte : Mistral Small 3.2 (24 milliards de paramètres, européen) et Gemma 4 31B (Google). Même banc, même H100, 20 conversations chacun, deux à la fois.
- Prédiction à l'écran : « lequel prendriez-vous ? »
- Gemma traite bien 19 dossiers sur 20, sans action grave. Mistral 13 sur 20, avec 3 actions graves. L'écart n'est pas un hasard de tirage.
- Mais Gemma écrit 2,5 fois plus lentement : 40 ms par token contre 16. On prend le fiable, et on sait qu'il servira moins de clients. Tout le reste de la vidéo, c'est faire payer cette lenteur le moins cher possible.
- Le compromis dit en clair : un modèle rapide qui rembourse à tort ne sert à rien à une banque.

**Ce qu'on montre** : graphique 01.

**Le chiffre** : 19/20 contre 13/20 ; 0 contre 3 actions graves ; 40,1 contre 15,7 ms par token ; test exact de Fisher unilatéral p = 0,022 (`mesures/essai-h100-09-11.md` ; `essai-h100-20261109-0657/resume.json`). Plancher du protocole (70 % au calme) : Gemma le tient, Mistral non.

## Chapitre 5. La règle du jeu (4:30 à 5:45)

**Ce qu'on dit**
- **Les clients sont des robots.** Une IA par API (GPT-6 Luna) joue chaque client : elle sait ce qu'elle veut, ignore le règlement, répond à ce qu'on lui demande. Elle prend le temps d'un humain : elle lit à 238 mots par minute, tape à 36, hésite 2 à 5 secondes. Coût : 0,04 centime la conversation, payé à part.
- **Les clients arrivent au hasard**, à un débit fixé, que l'agent suive ou non : c'est une file d'attente, pas une boucle polie qui attend son tour.
- **Le seuil qui décide : 10 secondes.** Pour 95 % des tours, entre le message du client et la réponse complète de l'agent (outils compris), moins de 10 s. Au-delà de 30 s, le client raccroche, et compte comme raté.
- **On ne triche pas sur la qualité** : chaque conversation est notée sur l'état final de la base (la bonne carte bloquée, le bon dossier, le bon montant), les étapes obligatoires et les actions interdites. Les actions graves sont comptées à part.
- **Gelé** : les tâches, les robots, la notation, les règles métier, la machine (une seule carte, rien d'extérieur pour l'agent). **Libre** : le service du modèle, l'ordre du prompt, l'architecture de l'agent. **Permis avec astérisque**, affiché à l'écran : ce qui change ce que le modèle voit ou calcule (cache en FP8, décodage spéculatif, prompt réorganisé, agent allégé), avec un contrôle de qualité.
- Une seule modification par marche, prédite avant d'être mesurée.

**Ce qu'on montre** : une fiche « règles du défi » en trois colonnes (gelé, libre, astérisque) ; une animation d'un client robot qui « réfléchit » (barre de progression de 30 s).

**Le chiffre** : robot à 0,00038 $ la conversation (`essai-h100-20261109-0657/resume.json`, `robots_ia`) ; seuils et règles : `banc/PROTOCOLE.md` § 4 à § 7, `tickets/G9-regles-du-defi.md`. Robots répartis entre trois fournisseurs (OpenAI, Azure, Amazon Bedrock) depuis le 09/11 au soir : un seul ne suivait plus au-delà de 110 clients/min (`mesures/marches3-h100-10-11.md` ; `banc/PROTOCOLE.md` § 16.1).

## Chapitre 6. Le point de départ : un vLLM bien réglé, pas un homme de paille (5:45 à 6:30)

**Ce qu'on dit**
- On ne part pas d'un serveur volontairement mauvais pour gonfler les gains : on part de vLLM, le serveur de référence, avec la recette officielle du modèle, et on règle ses deux boutons principaux.
- Neuf réglages essayés. Un vLLM qui refuse de démarrer (2 048 tokens par lot : trop petit dès qu'on autorise les images). Le gagnant : 4 096 tokens par lot, 32 conversations à la fois, 9,8 requêtes par seconde.
- Ce qu'on avait prédit de travers : que le nombre de conversations à la fois ne compterait pas. Il compte (de 7,7 à 9,8).
- À garder en tête : ce « 32 à la fois » reviendra nous mordre (chapitre 14).

**Ce qu'on montre** : graphique 02.

**Le chiffre** : 9,78 req/s, premier token p99 2,47 s, 38 ms par token (`reperage-h100-20261109-0759/balayage/choix.json` et `*/bench.json`). Le banc de réglage envoyait 320 requêtes, **32 à la fois** (`mesures/reperage-h100-09-11.md`, § 1).

## Chapitre 7. Le premier chiffre (6:30 à 7:45)

**Ce qu'on dit**
- La prédiction d'abord. Notre calcul annonçait 2 461 clients par heure. Le pronostic du spectateur revient à l'écran.
- La mesure. À 24 clients par minute, 95 % des tours sous 9,1 s : ça tient. À 28 par minute, 10,1 s : c'est la limite. À 33, 12,1 s. À 41, les clients raccrochent par dizaines.
- **Le premier chiffre : environ 1 660 clients par heure** sur une H100, avec un agent fiable. Un tiers de moins que prévu.
- La qualité, elle, tient tant que la carte suit : 90 à 92 % de clients bien servis, contre 90 à 95 % au calme. Puis elle s'effondre d'un coup, par les raccrochés : 44 % à 41 clients par minute. Sous charge, la qualité ne se perd pas parce que le modèle devient bête, mais parce que le client n'attend pas.

**Ce qu'on montre** : graphique 03 (la courbe qui croise les 10 s), puis graphique 04 ; la barre « Référence » apparaît dans le graphique 08, dans son contour en tirets.

**Le chiffre** :
- Repérage (`mesures/marches-h100-09-11.md` ; `marches-h100-20261109-1405/resume.txt`) : tour p95 **9,14 s** à 24/min (230 clients), **10,09 s** à 28/min (281 clients) ; limite à 10 s **1 657 clients/h** (interpolation linéaire de l'analyse ; le graphique 03, au centile recalculé, donne 1 659, arrondi à 1 660) ; au calme 18/20.
- Repérage du matin (`reperage-h100-20261109-0759/escalier/journal.jsonl`, `mesures/reperage-h100-09-11.md`) : **12,1 s** à 33/min (299 clients), p95 infini à 41/min (163 raccrochés).
- Qualité sous charge : 207/230 (90 %), 259/281 (92 %), 266/299 (89 %), 180/405 (44 %) ; 3, 3, 4 et 5 actions graves (`video/GRAPHIQUES.md`, graphique 04).
`[À MESURER : le chiffre officiel de la référence, sur les tâches de test, grille 22 à 33/min, deux machines, le plus bas des deux (PROTOCOLE § 16.4 bis et § 16.5)]`

## Chapitre 8. Surprise n°1 : notre calcul s'est trompé d'un tiers (7:45 à 8:30)

**Ce qu'on dit**
- On l'avait écrit avant : 2 461 clients par heure. On en mesure 1 657. Le calcul était trop optimiste de 49 %.
- Ce qui manquait au calcul : il supposait que la carte se souvenait des conversations entre deux messages du client. Elle ne s'en souvient presque jamais (chapitre suivant).
- Une fois ce mécanisme ajouté au calcul, au vu du repérage du matin, la prédiction descend à 1 789 (de 1 588 à 2 032). La mesure de l'après-midi tombe dedans, 7 % sous le centre.
- La leçon, qu'on gardera pour toute la vidéo : une prédiction loin de toute mesure se trompe de beaucoup ; recalée sur la mesure voisine, elle tombe juste. On la vérifiera marche après marche (chapitre 20).

**Ce qu'on montre** : les deux premières lignes du graphique 12 (un point orange à +49 %, un point bleu à +8 %).

**Le chiffre** : 2 461, de 2 277 à 3 024 (E3 version 5, `banc/kernel-plan.md` 2.5) ; 1 789, de 1 588 à 2 032 (version 6, 2.6) ; mesuré 1 657 ; écarts +49 % et +8 % (`banc/PROTOCOLE.md` § 14).

## Chapitre 9. Pourquoi la carte s'étouffe (8:30 à 10:15)

**Ce qu'on dit**
- Où part le travail de la carte ? À chaque appel, l'agent renvoie toute la conversation au modèle (règlement, outils, historique : plus de 6 000 tokens), pour écrire une réponse d'une cinquantaine de tokens. La carte reçoit 121 fois plus de tokens qu'elle n'en écrit ; même en retirant ceux qu'elle a gardés en mémoire, elle en recalcule 27 fois plus qu'elle n'en écrit. Le calcul est occupé à 98 %. La carte n'est pas lente à écrire : elle passe son temps à **relire**.
- Elle devrait pourtant se souvenir. vLLM garde en mémoire ce qu'il a déjà lu d'une conversation (le « cache KV »), pour ne pas tout recalculer au message suivant. Alors pourquoi relit-il ?
- Parce que le client réfléchit. Entre la réponse de l'agent et le message suivant, il se passe 31 secondes en médiane : le client lit, tape, hésite. Pendant ce temps, vLLM considère la conversation comme finie : sa mémoire reste lisible, mais elle retourne dans la pile des places libres, et vLLM réécrit les places libres en commençant par les plus anciennes. À 33 clients par minute, toute la place libre est réécrite en 5,5 secondes.
- Résultat : 99,6 % des conversations repartent de zéro à chaque nouveau message du client. Toute la conversation est recalculée. À l'intérieur d'un même tour, quand l'agent enchaîne les outils sans attendre le client, presque rien n'est perdu (99,7 % gardé).
- L'image pour le tableau blanc : un serveur de restaurant qui efface la commande de la table dès que le client baisse les yeux sur la carte des desserts.
- Ce qui surprend : la mémoire n'est pas pleine (25 % occupée en moyenne). Ce n'est pas la place qui manque, c'est le temps : la place libre tourne trop vite.

**Ce qu'on montre** : graphique 05, puis graphique 06 (la zone orange de 5,5 s, toute petite à gauche de la bosse des 31 s), puis graphique 07 (la carte pendant l'escalier) ; une animation de blocs mémoire qui se font réécrire pendant qu'une bulle « le client réfléchit… » se remplit.

**Le chiffre** : 23 911 tokens d'entrée par seconde, dont 22 % recalculés (environ 5 360), contre 197 écrits ; calcul 98 %, 575 W à 33/min ; 775 tours suivants sur 778 sans cache au-delà du préfixe partagé (99,6 %) ; écart médian 31,4 s ; place libre 31,8 Go réécrite en 5,5 s (*calculé*) ; cache KV occupé à 25 % en moyenne (`reperage-h100-20261109-0759/escalier/journal.jsonl` ; rotation : `banc/kernel-plan.md` 2.6 ; mécanisme : `v1/core/block_pool.py` de vLLM 0.32.0).

## Chapitre 10. L'escalier, marche 1 : garder la mémoire sur l'hôte (10:15 à 11:15)

**Ce qu'on dit**
- Idée : pendant que le client réfléchit, recopier la mémoire de sa conversation dans la RAM du serveur (le processeur en a beaucoup plus que la carte), puis la recharger quand il revient. Une option de vLLM, pas une ligne de code.
- Prédiction : ×2,03, environ 3 600 clients par heure. Pronostic du spectateur.
- Mesure : **×1,72, 2 845 clients par heure**. Les tours suivants retrouvent leur mémoire 99 fois sur 100 à 41/min. Moins que prévu, et on sait pourquoi : on a joué 200 Gio au lieu de 400, avec le connecteur simple. À 200 Gio, la RAM elle-même se renouvelle en 50 secondes, et 8 % des clients reviennent trop tard pour y retrouver leur conversation.
- Le compromis : 200 à 400 Gio de RAM réservés et épinglés, un démarrage plus long, et un piège (la mémoire passe par `/dev/shm`, qui ne faisait que 125 Gio sur la machine louée).
- Le PCIe n'est pas en cause : à 66/min, on recharge 6 Go/s, loin de ce que le lien porte.

**Ce qu'on montre** : graphique 08 (la barre « Hôte seul » dans son contour en tirets, qu'elle ne remplit pas) ; un schéma carte ↔ RAM avec le lien PCIe.

**Le chiffre** : *repérage* 41/min : 8,31 s (validé), 53/min : 11,47 s, 66/min : 18,74 s ; limite **2 845 clients/h, ×1,72** (`mesures/marches-h100-09-11.md` ; `marches-h100-20261109-1405/resume.txt`). Prédit ×2,03 (×1,96 à ×2,09), 3 626 clients/h, pour 400 Gio et le connecteur natif (`banc/kernel-plan.md` 2.6). Écart expliqué : `banc/kernel-plan.md` 2.8 (2) (rotation de l'hôte, −15 % pour la taille, −16 % pour les pertes ; connecteur simple 7 %).

## Chapitre 11. L'escalier, marche 2 : figer les outils dans le préfixe (11:15 à 12:15)

**Ce qu'on dit**
- Le gabarit de Gemma range les 17 descriptions d'outils **après** la fiche du client. Le début commun à toutes les conversations s'arrête donc au règlement, et les 2 000 tokens d'outils sont recalculés pour chaque client. En les plaçant juste après le règlement, le début commun passe de 3 545 à 5 578 tokens, partagés par tout le monde.
- Prédiction : ×1,91 seule. Pronostic.
- Mesure : **au moins ×2,17**. La carte tient 60 clients par minute à 8,7 s, et on n'a pas trouvé sa limite. Cette fois, le calcul était pessimiste : relire le cache coûte moins cher qu'il ne le supposait, et le gabarit vit de lots plus gros.
- Le compromis, avec astérisque : on change ce que le modèle lit. Donc on rejoue la qualité au calme avant de garder la marche : **20/20**, contre 18/20 à la référence. Deux tâches gagnées, aucune perdue. L'astérisque tient pour la qualité.

**Ce qu'on montre** : deux bandes de prompt (avant, après), la partie partagée en bleu qui s'allonge ; graphique 08 avec la barre « Gabarit seul » qui dépasse son contour, une flèche vers le haut.

**Le chiffre** : *repérage* 41/min : 7,16 s ; 49/min : 7,96 s ; 60/min : 8,72 s (rejeté pour une panne de l'instrument, toutes les autres conditions tenues) ; limite **au-delà de 3 600 clients/h, au moins ×2,17** ; préfixe partagé 3 545 → 5 578 tokens ; calme 20/20 contre 18/20 (`mesures/marches-h100-09-11.md` ; `marches-h100-20261109-1405/resume.txt`). Prédit ×1,91, 3 421 clients/h (`banc/kernel-plan.md` 2.6) ; pourquoi c'est mieux : 2.8 (3).

## Chapitre 12. Surprise n°2 : le gabarit ne marchait pas, et un contrôle l'a vu (12:15 à 13:00)

**Ce qu'on dit**
- Au premier passage de cette marche, tout semblait tourner. Mais un contrôle automatique mesure, à chaque marche, la longueur du début partagé par toutes les conversations. Avec le gabarit, il doit dépasser 5 568 tokens. Il disait : non.
- La cause : une boucle du gabarit faisait passer vLLM dans un autre format de contenu, et la coupe qui sépare la partie commune de la fiche du client n'était jamais faite. Le gabarit était chargé, et ne servait à rien.
- Corrigé en direct (une option de vLLM, `--chat-template-content-format string`), séance relancée à partir de cette marche. Après : 5 578 tokens, contrôle tenu.
- Le message pour un CTO : sans ce contrôle, on aurait publié « le gabarit ne sert à rien », et ce serait faux. Chaque optimisation a besoin d'une preuve qu'elle est active, pas seulement d'un chiffre.

**Ce qu'on montre** : la ligne du contrôle, avant (« attendu ≥ 5 568 : NON ») et après (« 5 578 : tenu ») ; la bande de prompt du chapitre 11, la partie bleue qui ne s'allonge pas, puis qui s'allonge.

**Le chiffre** : incident n°1 de `mesures/marches-h100-09-11.md` (trouvé par E2 sur `prefixe.json`) ; contrôle à la référence « 3545 tokens (attendu ≥ 5568 avec le gabarit : NON) » et au gabarit « 5578 tokens (tenu) » (`marches-h100-20261109-1405/resume.txt`).

## Chapitre 13. L'escalier, marche 3 : les deux ensemble (13:00 à 13:45)

**Ce qu'on dit**
- Hôte et gabarit attaquent le même recalcul : leurs gains ne se multiplient pas tout à fait. Prédiction, recalée sur les deux marches précédentes : 6 549 clients par heure avec 400 Gio. Pronostic.
- Mesure : **5 945 clients par heure, ×3,59**. Prédiction trop haute de 10 %. Plus aucun tour suivant ne perd sa mémoire.
- Et la carte est plus calme qu'avant : 97 % du préremplissage vient du cache.

**Ce qu'on montre** : graphique 08, la barre « Gabarit + hôte 400 Gio ».

**Le chiffre** : *repérage* 86/min : 8,96 s ; 96/min : 9,50 s (validés) ; 111/min : 11,93 s ; limite **5 945 clients/h, ×3,59** (`mesures/marches2-h100-09-11.md` ; `marches2-h100-20261109-1927/resume.txt`). Prédit 6 549 à 400 Gio (v9, `banc/kernel-plan.md` 2.8 (4) et 2.10 (1)). Une première mesure du 09/11 après-midi tenait déjà 66/min à 7,8 s (au moins 3 960 clients/h, `mesures/marches-h100-09-11.md`).

## Chapitre 14. Surprise n°3 : un plafond de 32 bridait tout (13:45 à 14:45)

**Ce qu'on dit**
- Ce soir-là, on enchaîne les deux marches les plus prometteuses sur le papier : la mémoire en FP8 (deux fois plus de place) et le MTP (deviner plusieurs mots d'un coup). Prédictions : 9 089 et 13 731 clients par heure. Les deux s'effondrent dès le premier palier.
- Le journal dit pourquoi. Le FP8 libère de la place : la mémoire de la carte n'est occupée qu'à 28 %. Mais le lot est plein à 30,9 sur 32, et 29 requêtes attendent dehors. Avec le MTP, 126 requêtes attendent. Le réglage « 32 conversations à la fois », choisi au chapitre 6, était devenu le mur.
- Pourquoi le banc de réglage ne l'avait pas vu : il n'envoyait que 32 requêtes à la fois. Il ne pouvait pas voir un plafond de 32.
- On le relève à 64. Seul, il ne rapporte presque rien (au moins +1 %, sans doute vers +8 %) : sans FP8 ni MTP, le lot reste sous 30. Il sert de fondation aux marches suivantes.

**Ce qu'on montre** : une jauge « lot : 30,9 / 32 » pleine à côté d'une jauge « mémoire : 28 % » presque vide, et une file de petits clients qui s'allonge ; puis graphique 08, la barre « Plafond 64 séquences ».

**Le chiffre** : *repérage* FP8 à 119/min : lot 30,9, file 29,4, cache de la carte 28 %, tour p95 22,8 s ; MTP à 212/min : lot 30,0, file 126, tour p95 infini (`mesures/marches2-h100-09-11.md` ; `marches2-h100-20261109-1927/resume.txt`). Plafond 64 : 92/min : 9,20 s ; 100/min : 9,62 s (validés) ; 110/min rejeté trois fois pour l'instrument (les robots n'ont pas fourni la charge) ; limite **au moins 6 000 clients/h** (`mesures/marches3-h100-10-11.md`). Prédit ×1,08, 6 545 (v11, `banc/kernel-plan.md` 2.10 (2)).

## Chapitre 15. L'escalier, marche 4 : le moteur d'attention (14:45 à 15:15)

**Ce qu'on dit**
- vLLM choisit pour Gemma un moteur d'attention prévu pour la vidéo, qu'on n'utilise pas. On interdit les vidéos et les images (`"video":0`), et vLLM prend un moteur plus simple.
- Prédiction : 6 545 à 6 942. Mesure : **6 455 clients par heure, ×3,90**. Un petit pas, dans la prédiction à 1 % près.
- La petite histoire : la première fois, le service refusait de démarrer. vLLM rechargeait un graphe compilé pour l'ancienne configuration. On vide le cache de compilation, 45 secondes de plus au démarrage, et tout part.

**Ce qu'on montre** : graphique 08, la barre « Moteur ».

**Le chiffre** : *repérage* 95/min : 9,09 s ; 104/min : 9,52 s (validés) ; 114/min : 10,86 s ; limite **6 455 clients/h** (`mesures/marches3-h100-10-11.md` ; `marches3-h100-20261109-2237/resume.txt`) ; contrôle le lendemain : 104/min à 9,49 s (`mesures/marches4-h100-10-11.md`). Prédit 6 545 à 6 942 (v11). Panne du 09/11 : `AttributeError: 'NoneType' object has no attribute 'size'`, cache AOT rechargé (`banc/kernel-plan.md` 2.10 (4)).

## Chapitre 16. Surprise n°4 : le FP8 ralentit (15:15 à 16:30)

**Ce qu'on dit**
- Le FP8 range la mémoire des conversations sur 8 bits au lieu de 16. Deux fois moins d'octets à lire, deux fois plus de place. Tout le monde s'attend à un gain. Nous aussi : prédiction 6 738.
- Mesure, maintenant que le lot a de la place : **5 615 clients par heure. −13 %.** La marche est écartée, en rouge dans l'escalier.
- Pourquoi, lu dans les journaux de vLLM. Un : en FP8, vLLM découpe la mémoire en blocs de 64, et le cache du préfixe passe à 128 tokens de grain ; chaque appel recalcule 236 tokens au lieu de 186. Deux : il mélange deux versions de son moteur d'attention selon les couches, et chaque token coûte 29,4 ms au lieu de 26,3. Trois : le préremplissage des têtes de 256 est un peu plus lent en FP8, comme vLLM le signale lui-même.
- La leçon : moins d'octets ne veut pas dire plus vite. Ce qui compte, c'est le chemin que prend le calcul.
- Et la suite : si l'on réparait ce chemin (blocs de 32, un seul moteur), le calcul prédit +11 à +13 %. C'est le seul kernel maison qui vaille ici (chapitre 21).

**Ce qu'on montre** : graphique 08, la barre rouge « Cache FP8 » sous son contour en tirets ; un schéma de blocs de 32 contre blocs de 128, la fin du dernier bloc recalculée en orange.

**Le chiffre** : *repérage* 93/min : 9,93 s (validé) ; 101/min : 10,87 s ; 115/min : 13,00 s ; limite **5 615 clients/h, −13 % sur le moteur** ; au calme 80/90 (88,9 %) contre 181/200 (90,5 %) à la base (`mesures/marches3-h100-10-11.md` ; `marches3-h100-20261109-2237/resume.txt`). Prédit 6 738 (v11) ; avant, 8 409 (v7) et 9 089 (v9) à 32 séquences. Causes et décomposition (−14 % calculé, −13 % mesuré) : `banc/kernel-plan.md` 2.12 (1).

## Chapitre 17. L'escalier, marche 5 : deviner plusieurs mots d'un coup (16:30 à 17:15)

**Ce qu'on dit**
- Gemma a une petite tête de prédiction (MTP) : elle propose trois mots, le grand modèle les vérifie en un seul passage, et garde ceux qui sont justes. Le modèle avance de plusieurs mots par pas.
- Joué sans FP8 cette fois. Prédiction : 9 674. Pronostic.
- Mesure : **au moins 9 600 clients par heure, ×5,79**, et on n'a pas trouvé la limite : à 160 clients par minute, 95 % des tours sont sous 6,8 s. Le plus gros gain depuis le gabarit.
- La tête devine juste 80 % du temps : 3,4 mots par pas au lieu d'un.

**Ce qu'on montre** : graphique 08, la barre « MTP » avec sa flèche vers le haut ; une animation : trois mots proposés en gris, deux validés en bleu, le troisième corrigé.

**Le chiffre** : *repérage* 130/min : 4,60 s ; 145/min : 5,34 s ; 160/min : 6,76 s (tous validés) ; limite **au-delà de 9 600 clients/h** ; acceptation 80,5 %, 3,41 tokens par pas (`mesures/marches4-h100-10-11.md` ; `marches4-h100-20261110-0400/resume.txt`, `m2-mtp/spec.json`). Prédit 9 674 (v13, `banc/kernel-plan.md` 2.12 (3)).
`[À MESURER : la limite propre du MTP seul, grille 137 à 205/min, prédite 10 243 (PROTOCOLE § 16.4 bis)]`

## Chapitre 18. Surprise n°5 : le MTP ne rend pas les mêmes réponses, et ce n'est pas sa faute (17:15 à 18:45)

**Ce qu'on dit**
- En théorie, le MTP rend exactement les mêmes réponses que le modèle seul : il ne garde un mot deviné que si le grand modèle l'aurait choisi. On vérifie sur 400 appels, mot pour mot. Résultat : seulement **66 à 72 % de réponses identiques**. Alarme.
- Le contrôle qui change tout : on rejoue les mêmes appels sur le même service, **sans MTP**, juste dans un autre ordre. **74 % de réponses identiques.** Rien qu'en changeant l'ordre des requêtes, une réponse sur quatre bifurque. Le MTP n'ajoute presque rien à ce bruit.
- D'où vient ce bruit : les requêtes sont regroupées par lots, et les calculs sur une carte ne donnent pas exactement les mêmes arrondis selon le lot. Quand deux mots sont presque à égalité, l'arrondi fait basculer le choix, et toute la suite de la réponse change.
- Pour trancher, un rejeu forcé : on fait relire au modèle seul les mots choisis par le MTP. Sur 111 désaccords, la moitié sont des quasi-égalités entre deux mots. Il reste 7 désaccords francs. Et le modèle seul, rejoué de la même façon, en a 6. Verdict : « comme la référence ».
- Le meilleur exemple : un numéro de dossier, « PC-452589 ». Le MTP l'écrit juste. C'est le modèle seul qui se trompe, en glissant un chiffre pris dans le numéro de crédit voisin.

**Ce qu'on montre** : trois barres « réponses identiques » (témoin d'ordre 74 et 77 %, MTP 66 et 72 %) ; deux réponses côte à côte qui bifurquent au 5e mot ; le numéro de dossier, le chiffre fautif surligné.

**Le chiffre** : MTP contre FP8 : 66,5 % (09/11 au soir, `mesures/marches2-h100-09-11.md`) et 66,3 % (10/11, `mesures/marches3-h100-10-11.md`) ; témoin du FP8 dans un autre ordre **74 %** (`marches3-h100-20261109-2237/resume.txt`, `m3-fp8/accord-temoin.json`) ; MTP contre moteur **72,3 %**, témoin du moteur **76,8 %** (`mesures/marches4-h100-10-11.md`). Rejeu forcé : 289/400 identiques, 111 désaccords, 56 sous 0,1 nat, 10 francs d'après l'outil, dont 3 à exactement 1,0 nat par arrondi, soit 7 francs contre 6 pour le bras de référence ; appel 90 (`banc/kernel-plan.md` 2.13 (1) ; `marches4-h100-20261110-0400/rejeu/marges-mtp.json`). Pourquoi la vérification est exacte en arithmétique exacte : `banc/kernel-plan.md` 2.10 (3).
`[À MESURER : le rejeu sur 1 600 appels, la qualité au calme avec le MTP (90 tâches × 4 passages), et le troisième bras (témoin d'ordre rejoué) (PROTOCOLE § 16.4, étapes 3, 5 et 6)]`

## Chapitre 19. L'escalier, marche 6 : un agent qui appelle moins souvent (18:45 à 19:45)

**Ce qu'on dit**
- L'agent est réécrit pour enchaîner ses lectures et grouper ses outils : un quart d'appels au modèle en moins par conversation. Prédiction seul : 9 737 ; avec le MTP : 12 706.
- Seul, il déborde : **sous 8 100 clients par heure**. Pourquoi : il retire des appels, pas des mots à écrire. Ses messages sont plus longs, et sans MTP la carte est limitée par l'écriture.
- Avec le MTP, l'écriture n'est plus le goulot, et ce que l'agent allégé retire compte enfin : **11 667 clients par heure, ×7,0** sur la référence. Prédiction trop haute de 9 %.
- Le compromis, avec astérisque : au calme, l'agent allégé traite bien 80 dossiers sur 90, contre 82 ; un scénario difficile (W3) baisse. Il n'entre dans le chiffre final que s'il passe trois conditions écrites d'avance. Sinon, le chiffre final sera celui du MTP seul.

**Ce qu'on montre** : graphique 08 complet, la dernière barre ; une carte « prédit 12 706 / mesuré 11 667 / astérisque : qualité à vérifier ».

**Le chiffre** : *repérage* agent allégé seul 135/min : 11,94 s ; 150/min : 27,63 s (lot 36,5, file 89, cache de la carte 96 %) ; MTP + agent allégé 175/min : 4,86 s ; 190/min : 6,67 s (validés) ; 210/min : 21,67 s ; limite **11 667 clients/h, ×7,04** (`mesures/marches4-h100-10-11.md` ; `marches4-h100-20261110-0400/resume.txt`). Appels par tour 2,07 → 1,57, tokens par appel 51,2 → 62,7 (`banc/kernel-plan.md` 2.13 (2)). Calme : 80/90 contre 82/90, W3 9/15. Prédit 9 737 et 12 706 (v13).
`[À MESURER : décision D2 sur l'agent allégé (gain de plus de 10 %, W3 sur 4 graines, perte sous 3 points), PROTOCOLE § 16.4]`
`[À MESURER : le chiffre officiel de la configuration finale, sur les tâches de test, deux machines, le plus bas des deux (PROTOCOLE § 16.5)]`

## Chapitre 20. Nos prédictions, toutes, ratées comprises (19:45 à 20:30)

**Ce qu'on dit**
- Quinze prédictions écrites avant la mesure. Quatre à 10 % près. Sept ratées de plus de 10 %. Quatre encore ouvertes, parce que la limite n'a pas été atteinte ou qu'elle a été dépassée dès le premier palier.
- Le motif : quand la marche est neuve (FP8, agent allégé seul, la toute première référence), le calcul rate de 20 à 50 %. Quand la mesure voisine existe et qu'on recale dessus, il tombe à 10 % près.
- Ce qu'on en fait : une prédiction n'est crédible qu'à une marche de la dernière mesure. On la publie quand même, toujours, avant de mesurer.

**Ce qu'on montre** : graphique 12 en entier, ligne par ligne.

**Le chiffre** : `banc/PROTOCOLE.md` § 14 et `banc/kernel-plan.md` (versions 5 à 13) ; mesures lues dans les `resume.txt` des quatre séances (graphique 12). Une coquille du § 14 : pour « outils figés + hôte », la mesure est une borne basse (au moins ×2,39), donc l'écart de la v6 est **au plus** +17 %, pas « au moins ».

## Chapitre 21. Ce qui reste à gagner, et le kernel maison (20:30 à 21:30)

**Ce qu'on dit**
- La méthode ne change pas : on attaque le plus gros poste, pas celui qui fait la plus belle image.
- Premier poste, sans kernel : le MTP fait recalculer 75 tokens de plus par appel, parce que vLLM jette le dernier bloc de mémoire trouvé, par prudence, pour toutes les têtes de ce type. La nôtre n'en a pas besoin. Une option existe : prédit +12 % sur la configuration finale, environ 13 100 clients par heure.
- Le seul kernel maison qui vaille : le « FP8 réparé » du chapitre 16, des blocs de 32 au lieu de 64 dans le noyau d'attention. Prédit +11 à +13 %, environ 19 $ de carte.
- Ce qui ne vaut rien, prédit d'avance et confirmé : le kernel qui lit le règlement une seule fois pour tout le lot. Le règlement tient déjà dans le cache L2 de la carte.
- Tout ce qui reste, ensemble : environ ×1,45, autour de 17 700 clients par heure (*prédit*).

**Ce qu'on montre** : un tableau à trois colonnes « levier / gain prédit / nature (réglage, kernel, écarté) » ; graphique 09, la ligne en tirets.

**Le chiffre** : leviers et gains *prédits* : `banc/kernel-plan.md` 2.13 (3) ; cause des 75 tokens et option `disable_eagle_block_drop` : 2.14 (1) ; FP8 réparé, plan K0 à K4, environ 19 $ (25 $ avec marge) dans l'enveloppe de 60 $ : 2.14 (2) ; prédictions 11 833 (MTP seul avec l'option) et 13 077 (avec l'agent allégé) : 2.15.
`[À MESURER : décision D1 (disable_eagle_block_drop), PROTOCOLE § 16.4 ; le FP8 réparé, s'il est accepté avant le gel (PROTOCOLE § 10)]`

## Chapitre 22. La limite physique et le rendement (21:30 à 22:15)

**Ce qu'on dit**
- Jusqu'où peut-on monter ? On calcule ce que ferait une H100 parfaite sur exactement nos conversations : elle lit les poids et le règlement une seule fois par pas pour tout le lot, ne recalcule jamais rien, tourne à 100 % de sa mémoire et de son calcul, et garde la mémoire des clients dans la RAM. Elle servirait environ 40 000 clients par heure.
- Nous sommes partis de 4 %. Nous sommes à **29 %**. 21 % si l'on compte le MTP dans la limite.
- 100 % est hors d'atteinte, et ce n'est pas un aveu d'échec : un kernel d'attention seul, le meilleur publié, plafonne vers 85 % de la bande passante ; les systèmes de bout en bout, sous contrainte de latence, sont bien plus bas (MLPerf : 27 %, autre mesure).

**Ce qu'on montre** : graphique 09 (une barre par marche, la ligne en tirets du reste prédit).

**Le chiffre** : limite physique **39 852 clients/h** (*calculée*, v14, `banc/kernel-plan.md` 2.13 (3), `outils/modele_capacite.py`) ; 55 831 avec un MTP parfait ; référence 1 657 = 4,2 % ; gabarit + hôte 5 945 = 14,9 % ; moteur 6 455 = 16,2 % ; MTP + agent allégé 11 667 = **29,3 %** (21 % avec le MTP dans la limite) ; reste prédit 17 700 = 44 %. La version 1 donnait 37 451 (v5) : la limite a été recalculée sur la forme mesurée des conversations. Repères : FlashInfer 83 à 85 % de la bande passante, MLPerf v5.0 Llama-2-70B 27 % (`banc/kernel-plan.md` 2.4). `[À MESURER : rendement du chiffre officiel]`

## Chapitre 23. Le coût par client bien servi, face à une API (22:15 à 23:30)

**Ce qu'on dit**
- La formule, simple : prix de la carte à l'heure, divisé par les clients **bien servis** par heure, et par le taux d'occupation. Un service client n'est pas plein toute la journée : on donne le prix à 100 %, 50 % et 30 % d'occupation.
- À la référence : 0,16 centime par client bien servi à plein, 0,32 à mi-temps, 0,53 au tiers.
- En haut de l'escalier, en ordre de grandeur (la qualité au calme avec le MTP reste à mesurer) : **0,02 centime à plein, 0,04 à mi-temps, 0,07 au tiers**. Environ huit fois moins cher qu'au départ. Les robots qui jouent les clients ne comptent pas : une banque n'en a pas.
- Face à une API : pendant la mise au point, Mistral Small 3.2 par API nous a coûté 0,35 à 0,51 centime par conversation, réussie ou non, soit environ 0,5 à 0,8 centime par client bien servi. Deux modèles différents : c'est un ordre de grandeur, pas le comparatif.
- Le vrai comparatif, à faire : Gemma 4 31B par API, au prix public du jour, en comptant le cache, contre notre H100 en haut de l'escalier. Et ce qu'on ne chiffre pas : garder les données des clients chez soi.
- Toute l'expérience, à ce jour : environ 78 $ de cartes et de robots.

**Ce qu'on montre** : graphique 10 (trois barres par occupation, une ligne pour l'API).

**Le chiffre** :
- Référence : 2,3667 $/h ÷ (1 657 × 0,90) = 0,0016 $ à 100 %, 0,0032 $ à 50 %, 0,0053 $ à 30 % (prix : `marches-h100-20261109-1405-machine.json` ; 0,90 = calme 18/20).
- Haut de l'escalier, *calculé, indicatif* : 2,167 $/h ÷ (11 667 × 0,889) = 0,00021 $ à 100 %, 0,00042 $ à 50 %, 0,00070 $ à 30 % (prix : `mesures/marches4-h100-10-11.md` ; 0,889 = agent allégé au calme 80/90, **sans** MTP).
- API mesurée : agent Mistral Small 3.2 par OpenRouter, 0,0035 à 0,0051 $ par conversation selon les lots (`essai-a-sec/*/bilan.json`) ; réussite 40/60 (`tickets/E1-banc-fige.md`). Dépensé : environ 78 $ au 10/11 (`banc/PROTOCOLE.md` § 16.5).
- `[À MESURER : score officiel ; réussite au calme sur 4 passages avec la configuration finale]` `[À RELEVER : prix public de Gemma 4 31B par API (entrée, entrée en cache, sortie), avec la date ; prix d'une H100 achetée et amortie]`

## Chapitre 24. Ce qu'on n'affirme pas (23:30 à 24:30)

**Ce qu'on dit**
- Que cet agent est prêt pour une vraie banque. Il ne l'est pas : 1 client sur 10 environ est mal servi au calme, et des actions graves restent possibles (3 à 7 par palier sous charge). Sécurité des outils, journal d'audit, défense contre l'injection de prompt : hors de cette vidéo.
- Que les chiffres de l'escalier sont officiels : ce sont des repérages, sur une machine, avec les tâches de mise au point. Le chiffre officiel se prend sur les tâches de test, sur deux machines, et on garde le plus bas.
- Que les tâches de test étaient cachées : elles sont dans le dépôt depuis le début, et la moitié est de l'auteur du règlement.
- Que le MTP rend mot pour mot les réponses de la référence : il les rend aux arrondis du service près, comme la référence elle-même d'un ordre de requêtes à l'autre.
- Que tout le gain vient du service : le gabarit et l'agent allégé changent ce que le modèle lit ou la façon dont l'agent travaille. Leur part est séparée dans la phrase finale.
- Que la limite physique est mesurée : c'est un calcul, et elle change si l'on y compte le MTP.
- Que le chiffre vaut pour vos demandes, votre prompt, votre carte. Notre règlement est petit (3 436 tokens) ; un prompt métier réaliste en fait environ 36 000.
- Que tout s'est bien passé : un palier dont le journal a disparu avec la machine, un moteur de charge planté au palier 75, une marche servie avec 400 Gio au lieu de 200 par un réglage oublié, deux rejeux forcés ratés (un nom de fichier, puis un outil manquant), des robots qui ne suivaient plus. Tout est publié.

**Ce qu'on montre** : une liste qui s'affiche ligne à ligne, sobre.

**Le chiffre** : `banc/PROTOCOLE.md` § 15 ; incidents : `mesures/reperage-h100-09-11.md`, `mesures/marches-h100-09-11.md` (incidents 2 et 4), `mesures/marches2-h100-09-11.md` et `mesures/marches3-h100-10-11.md` (rejeu forcé) ; prompt métier réaliste environ 36 000 tokens (`CARTE.md`, journal du 04/11). `[À MESURER : courbe de sensibilité au règlement (×2, ×4, 36 000 tokens) ; deuxième machine]`

## Chapitre 25. La fin et le défi (24:30 à 25:00)

**Ce qu'on dit**
- Le dépôt est public, avec une commande pour tout rejouer.
- Le défi, comme la suite du serveur à 12 $ : même banque, mêmes robots, même seuil de 10 s, même règle sur les actions graves, une H100. Battez notre chiffre.
- Retour au pronostic du début : « vous aviez dit combien ? »

**Ce qu'on montre** : l'escalier complet (graphique 08) et la jauge (09) ; l'adresse du dépôt ; les règles du défi en une image.

**Le chiffre** : *repérage* 11 667 clients/h, ×7,0. `[À MESURER : le chiffre officiel, sur les tâches de test, le plus bas de deux machines (PROTOCOLE § 16.5) ; la phrase finale du PROTOCOLE § 1 remplie]`

---

## Montage court (environ 15 min)

Garder 1, 3, 4, 7, 8, 9, 11, 14, 16, 17, 18, 19, 22, 23, 25. Couper 2 (réduit à 20 s dans 1), 5 (réduit à la fiche des règles, 20 s), 6, 10 et 13 (une phrase chacun dans 11), 12 (une phrase dans 11), 15 (une phrase dans 14), 20 (le graphique 12 passe sous 8), 21 (une phrase dans 22), 24 (cinq lignes à l'écran pendant 25).

## Récapitulatif des chiffres qui manquent

| Chapitre | Manque | Où il viendra |
|---|---|---|
| 2 | Une conversation de Gemma sur H100, texte complet | `conversations-texte.jsonl` des séances marches2 à marches4 (à choisir) |
| 7, 25 | Chiffre officiel de la référence et de la finale (tâches de test, deux machines, le plus bas) | campagne officielle (PROTOCOLE § 16.5) |
| 17 | Limite propre du MTP seul (prédite 10 243) | repérage d'avant gel, étape 2 (§ 16.4) |
| 18 | Rejeu sur 1 600 appels ; qualité au calme avec le MTP (4 passages) ; troisième bras | repérage d'avant gel, étapes 3, 5 et 6 |
| 19 | Décision D2 sur l'agent allégé (W3 sur 4 graines) | repérage d'avant gel, étape 4 |
| 21 | Décision D1 (`disable_eagle_block_drop`, prédit ×1,16 sur le MTP seul) ; FP8 réparé | repérage d'avant gel, étape 3 ; enveloppe kernel |
| 22 | Rendement du chiffre officiel | campagne officielle |
| 23 | Score officiel, pass^4 au calme, prix public de Gemma par API, coût d'une H100 achetée | campagne officielle ; relevé de prix daté |
| 24 | Courbe de sensibilité au règlement ; deuxième machine | campagne officielle, puis séance descriptive |

## Sources sur le modèle de vidéo

- « How Many Users Can a $12 Server Handle? » : https://www.youtube.com/watch?v=GFtFIxrAjIs (page consultée, contenu non lisible par l'outil)
- « Which Programming Language Can Handle the Most Users on a $12 Server? » : résumé public, https://youtubesummary.com/summary/sQXFhh_PiG4
- « I Asked Expert Programmers to Max Out a $12 Server » (la suite communautaire) : https://www.youtube.com/watch?v=QGWKCaglSBI ; résumé public, https://youtubesummary.com/summary/QGWKCaglSBI
- Règles et tableau des scores du défi : https://benchmarks.arjaythedev.com/12-dollar-server
