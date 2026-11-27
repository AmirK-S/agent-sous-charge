# Relecture indépendante du plan d'entraînement de LFM2 (Fable, 21/11/2026)

> Plan jugé : `banc/entrainement-lfm2-21-11.md`. Lus aussi : `banc/distillation-26b.md`, `mesures/distillation-26b-17-11.md`,
> `banc/diagnostic-hybrides-21-11.md`, `mesures/porte0-epinglage-21-11.md`, `banc/moonshot-eleve-moe-19-11.md`,
> `mesures/plafond-epinglage-21-11.md`. Rien loué, rien lancé, aucun autre fichier modifié.
> « Vérifié » = lu par moi aujourd'hui dans une source (fichier local ou page). « Avis » = mon jugement.
> Non vérifié par moi : les prépublications citées par le plan (BPM, CAST, Zhao, MT-GRPO), que je prends telles quelles.

## Verdict en cinq lignes
1. Le plan est sérieux mais pas le meilleur chemin : bon début (SFT filtré), mauvais professeur pour la suite (le 26B, faible
   justement sur le crédit W2), et trop de recherche (options C, D, E) pour un gain que plus de données filtrées donnerait moins cher.
2. Trois défauts concrets trouvés dans l'étape 1 : les appels en JSON ne sont pas lus par l'analyseur de vLLM 0.32, les
   « parfaites du 26B distillé » sont à la graine 2026 (la graine de l'évaluation), et la longueur des réponses changera le débit.
3. Ce n'est pas innovant : c'est de l'ingénierie connue, bien exécutée. L'original du projet est ailleurs (le protocole écrit
   avant, l'épinglage de la jonction, le diagnostic « le petit modèle sert moins que le gros »).
4. Le plus gros risque ignoré : un élève de 1,5 B actif qui apprend par cœur 72 gabarits, affiche 340/360 en développement et
   tombe à la mesure officielle, jouée une seule fois.
5. Fait bloquant hors technique : la licence LFM interdit l'usage commercial au-delà de 10 M$ de chiffre d'affaires. Pour une
   vidéo destinée à des CTO de banque, il faut le dire ou changer d'élève.

---

## 1. Est-ce le meilleur chemin ? Non, pas tel qu'il est ordonné

### Ce qui est juste
- Commencer par le SFT filtré (option A). C'est la seule méthode que le projet a prouvée (315 → 340 sur le 26B, 14 $), et
  toute la littérature citée dit « SFT d'abord ».
- Mettre le RL en dernier, et écarter GOLD tel quel.
- Rappeler en tête que le débit n'est pas acquis.

### Ce que je changerais, par ordre d'importance

**a. Le professeur de l'étape 3 doit être le 31B, pas le 26B distillé.**
Le plan dit que la faiblesse à combler est le crédit W2, et que l'on-policy y aide le plus. Or le 26B distillé fait 51/60
en W2, le 31B 60/60 (vérifié, `mesures/distillation-26b-17-11.md`). Un élève qui imite un professeur ne le dépasse pas là où
le professeur est faible. Le ré-étiquetage DAgger (option B) ne touche pas aux jetons, donc le tokenizer du professeur n'a
aucune importance : rien n'oblige à prendre le 26B. Le 31B coûte plus cher par jeton, mais le ré-étiquetage ne lui demande
que du préremplissage (préfixe en cache) et ≈ 50 jetons par tour. La séance du 17/11 a joué 3 400 conversations entières du
31B en ≈ 1 h.

**b. Vérifier ce que le professeur écrit, au lieu de le croire.**
Le plan note lui-même le risque (« réponse du professeur non vérifiée tour par tour »). La parade existe déjà dans le
projet : le correcteur. Depuis un état visité par l'élève, laisser le 31B finir la conversation avec le robot, et ne garder
la suite que si le correcteur valide tout (même filtre que le 17/11). On obtient des exemples de rattrapage vérifiés, ce
qui est exactement ce que le SFT hors politique ne donne pas. C'est du DAgger filtré, sans une ligne d'alignement de jetons.

**c. Plus de données filtrées avant toute méthode nouvelle.**
Le plan du moonshot prévoyait 10 000 à 30 000 conversations et 500 à 2 000 tâches neuves (10 à 50 $). Le plan du 21/11
garde les 2 584 conversations sur 72 gabarits et met l'effort dans la méthode. Pour un modèle de 1,5 B actif, mon avis est
que le volume et la variété des données pèsent plus que le choix de la perte. Les sorties ne font que 4 % des jetons
(0,97 M de cibles) : les erreurs d'un agent bancaire sont des erreurs de décision (quel outil, quelle règle), pas de
distribution de jetons. Un signal par jeton (options C et D) répond à un problème que nous n'avons pas montré.

**d. Sortir les options C et D du chemin.**
L'option C (KL inverse par morceaux alignés, via `prompt_logprobs`) est une idée propre, mais personne ne l'a mesurée en
multi-tours avec outils, elle coûte 1 à 2 jours de code, et le repère public entre tokenizers est mauvais (60 % du
professeur contre 91 % à tokenizer égal, chiffres du plan). L'option D ajoute un entraînement entier d'un professeur dont
on ne sait rien. Les garder comme notes de recherche, pas comme étapes. Chemin proposé : **A, puis B avec le 31B et le
filtre du correcteur, puis arrêt et décision**. Le RL seulement si un chiffre montre que c'est ce qui manque.

**e. Mesurer la qualité de LFM2 brut dans la séance de débit.**
L'écart de départ est inconnu (le plan le dit). 360 conversations de robots coûtent ≈ 0,15 $ et quelques minutes sur une
carte déjà louée pour l'essai ×3/×4. Sans ce chiffre, le seuil « ≥ 310/360 » de la porte 1 est posé à l'aveugle. Si LFM2
brut est à 60/360, on le sait pour presque rien avant d'écrire l'étape 1.

**f. Le débit doit être remesuré après l'entraînement, et contre la bonne base.**
- La porte 0 a mesuré LFM2 brut, dont les réponses sont 18 % plus courtes que celles de Gemma (× 0,819). Un élève entraîné
  à écrire comme le 31B écrira aussi long que lui : ≈ 22 % de jetons en plus par appel, sans MTP pour amortir. Le débit de
  la porte 0 est donc optimiste pour l'élève entraîné.
- La cible de 963/min valait ×1,8 sur 535. La base est maintenant 615 épinglé. Si LFM2 tient 963, le gain réel est ×1,57,
  pour 15 à 50 $ d'entraînement et un risque de qualité. Le plan ne refait pas ce calcul.

**g. Autre élève ?**
Je n'ai pas de candidat démontré meilleur. Deux remarques :
- LFM2.5-8B-A1B a des scores τ² publiés, une brouillonne de spéculation et un professeur de même tokenizer, mais il raisonne
  avant chaque réponse. Le plan a raison de dire qu'il faut trancher avant la porte 1 ; la seule façon honnête est de le
  mettre dans la porte 0 bis.
- La fiche de LFM2-8B-A1B dit le modèle « not recommended for knowledge-intensive tasks » (vérifié sur la fiche Hugging
  Face). Notre banc s'appelle banking_knowledge. Le règlement est dans le prompt, donc c'est de la lecture plus que du
  savoir, mais 6 couches d'attention sur 24 pour lire 6 500 jetons de règlement, c'est le point où je parierais contre.
- L'aiguilleur R14 abaisse l'exigence sur le petit modèle (il ne prend que le facile). C'est peut-être le seul cadre où un
  1,5 B actif a une place réaliste. À garder en tête avant de viser 340/360 seul.

**h. Le LoRA.**
Sur le 26B, ne toucher ni experts ni routeur protégeait le FP8 et la tête MTP. Ici il n'y a pas de MTP à protéger, et
6,9 des 8,3 milliards de paramètres sont dans les experts. Un LoRA sur l'attention et les couches denses touche peu de
choses. Le repli du plan (experts si l'écart dépasse 20 points) est correct ; je le jouerais dans la même location plutôt
que d'attendre un second oui.

---

## 2. L'étape 1 : ce qui peut la rater en silence, et les contrôles

### Trois défauts trouvés dans le texte du plan

1. **« Appels d'outils en JSON » : l'analyseur de vLLM 0.32 ne les lit pas.** Vérifié dans la source locale
   (`~/.cache/agent-sous-charge/src/vllm/vllm/tool_parsers/lfm2_tool_parser.py`) : il fait `ast.parse` du bloc et exige
   une liste Python d'appels (`ast.Call`). Une liste JSON d'objets lève une exception interne, attrapée, et la sortie
   revient comme du texte simple (`tools_called=False`). Aucune erreur côté client : l'agent « parle » ses appels au
   client au lieu de les exécuter. De plus le gabarit officiel de LFM2 rend l'historique en Python
   (`[nom(cle='valeur')]`, vérifié sur `chat_template.jinja`) : s'entraîner en JSON créerait un écart entre ce que
   l'élève écrit et ce qu'il relit. **Rester au format natif Python, rendu par le gabarit officiel.**

2. **Les « parfaites du 26B distillé » (`m2-g26-distille/qualite/`) sont à la graine 2026.** Vérifié dans l'en-tête du
   journal (`"graine":"2026"`, `partie: dev`). C'est la graine de toutes les qualités au calme, celle sur laquelle l'élève
   sera noté, avec un robot à température 0. Les mettre dans l'entraînement, c'est entraîner sur l'examen, et sur les 18
   tâches réservées en plus. La règle 2 de `banc/distillation-26b.md` l'interdit déjà pour le 31B. **À retirer de l'étape
   1.** Si on veut des traces du 26B, les rejouer à graine neuve.

3. **Le gabarit de LFM2 lève une exception si les arguments sont une chaîne**, et écrit le mot `null` si le contenu est
   absent (vérifié sur le gabarit). Les traces enregistrées au format OpenAI ont souvent les arguments en chaîne JSON et
   `content: null`. Selon le chemin, on a soit un plantage (bien), soit un tour d'assistant qui contient « null » (silencieux).

### Les autres pièges silencieux

| Piège | Pourquoi il est silencieux |
|---|---|
| Types des arguments : le gabarit met les chaînes entre apostrophes, passe les dictionnaires et listes par `tojson` (donc `true`, `false`, `null` en JSON au milieu d'un appel Python), et les scalaires par `string` (`True`, `None`) | L'appel se lit, mais un booléen ou un nul imbriqué peut changer de type ou faire rater l'analyse d'un seul appel sur cent |
| Chaînes à risque : apostrophes (O'Brien), retours à la ligne, accents, identifiants à zéros en tête (`07`), montants décimaux | L'analyseur a des réécritures de secours (zéros en tête retirés, guillemets refermés) : il « répare » et change la valeur sans rien dire |
| Double BOS : le gabarit écrit `bos_token`, le tokenizer en ajoute un si `add_special_tokens=True` | La perte baisse quand même ; le service, lui, n'en met qu'un |
| Balises écrites comme du texte : `<|tool_call_start|>`, `<|im_end|>` découpées en plusieurs jetons au lieu d'un seul | L'élève apprend à écrire des caractères, pas le jeton spécial ; l'analyseur ne voit jamais d'appel |
| Restes de Gemma dans les textes du 31B : bloc de pensée vide `<|channel>thought\n<channel|>`, le `\n` qui le remplace, `<turn|>`, `<|tool_call>` | Ils passent comme du texte ordinaire dans les cibles |
| Masque de perte : résultats d'outils dans la perte, ou jeton de fin (`<|tool_call_end|>`, `<|im_end|>`) hors de la perte | Dans le second cas l'élève ne sait pas s'arrêter. L'analyseur de vLLM documente justement que LFM2 « répète souvent le corps de l'appel » après la fin |
| Plusieurs appels dans un tour, et texte + appel dans le même tour | Le gabarit n'a pas d'identifiant d'appel : l'ordre des résultats d'outils doit être exactement celui des appels |
| Environnement Jinja différent de celui du service (`trim_blocks`, `lstrip_blocks`, `tojson` qui échappe ou non les accents et `<`, `>`, `'`) | Le texte a l'air identique, les jetons non ; c'était déjà le sujet du contrôle `/tokenize` du 17/11 |
| Position de la liste d'outils : le gabarit l'ajoute à la fin du prompt système, donc après le bloc session s'il y est | Le préfixe commun casse sans erreur ; le débit s'effondre plus tard |
| Contexte de 32 768 jetons, troncature | Silencieuse par défaut dans la plupart des chargeurs |
| Paramètres de génération recommandés par Liquid (température 0,3, `min_p` 0,15, pénalité de répétition 1,05) contre nos réglages à température 0 | Une pénalité de répétition abîme les numéros de compte recopiés ; ne pas la mettre abîme peut-être autre chose. À fixer et écrire avant |
| Le filtre du masque des clés d'API (essai raté n° 1 du 16/11 : 75 conversations exportées sur 3 400) | Déjà arrivé une fois |

### Les contrôles qui rendent l'étape « carrée », tous gratuits sauf le dernier

1. **Aller-retour par le vrai analyseur, sur les 14 023 réponses.** Rendre chaque réponse du 31B au format LFM2, la
   repasser dans `Lfm2ToolParser` (la classe de vLLM 0.32, importée telle quelle), comparer au message d'origine : même
   texte, mêmes noms d'outils, mêmes arguments avec les mêmes types. Exiger 14 023 sur 14 023, sans tolérance, et que
   les réécritures de secours ne se déclenchent jamais (les compter).
2. **Deux rendus indépendants.** Notre rendu contre `apply_chat_template` de transformers, sur les 2 584 conversations :
   jetons identiques. Morceaux mis bout à bout = texte entier (le contrôle 790/790 du 16/11, refait ici).
3. **Compteurs fermes.** 2 584 conversations, 14 023 segments avec perte, un seul BOS par conversation, chaque balise
   spéciale = un seul identifiant, zéro balise de Gemma, zéro tour égal à « null », longueur maximale sous 32 768 avec
   marge, somme des jetons cibles dans une fourchette écrite avant (0,97 M Gemma, ratio attendu près de 1).
4. **Forme de chaque segment avec perte.** Il commence juste après `<|im_start|>assistant\n` et finit par `<|im_end|>` ;
   s'il contient un appel, `<|tool_call_end|>` est dans la perte.
5. **Préfixe commun.** Retrouver les 6 521 jetons mesurés à la porte 0, à l'unité près. Tout écart est un bug de rendu.
6. **Graines et tâches.** Les cinq garanties de `banc/distillation-26b.md` § 3, rejouées telles quelles sur l'export
   LFM2, avec un test qui prouve qu'une conversation à graine 2026 est refusée.
7. **Rejeu à blanc de bout en bout (le contrôle le plus fort).** Un faux serveur qui rejoue les réponses du 31B au
   format LFM2, à travers le vrai analyseur et le vrai banc, comme la répétition à sec du 16/11. Le correcteur doit
   rendre 2 584 réussites sur 2 584. Si une seule conversation parfaite cesse de l'être, la conversion a changé le sens.
8. **Sur la machine, bloquant, avant le premier pas (quelques centimes).** `/tokenize` du vrai service LFM2 identique à
   notre rendu sur 30 conversations. Puis la perte du modèle d'origine par catégorie de jeton : les jetons de structure
   (`<|tool_call_start|>`, `<|im_end|>`, noms d'outils) doivent avoir une perte basse. Une perte énorme sur la structure
   veut dire que le modèle ne reconnaît pas son propre format, donc que le rendu est faux. Seuils écrits avant, et pas
   plus stricts que le BF16 ne le permet (essai raté n° 2 du 17/11).
9. **Dix conversations lues à l'œil**, dont les plus longues et celles à appels multiples. Aucun contrôle automatique ne
   remplace ça.

---

## 3. Innovant, ou de l'ingénierie connue ?

**De l'ingénierie connue, bien exécutée.** Sans flatterie :
- Le SFT sur trajectoires réussies d'un professeur est la recette standard (le plan du moonshot cite lui-même un
  hackathon qui l'a fait sur τ² retail).
- DAgger date de 2011. L'OPD est publiée (GKD, MiniLLM, Thinking Machines) et Liquid l'applique à ses propres modèles.
- La seule idée propre au plan est de lire les `prompt_logprobs` du professeur servi sur le texte de l'élève et de comparer
  par morceaux de caractères. C'est un raccourci d'implémentation élégant, voisin de GOLD et de CAST. Tant qu'il n'est pas
  mesuré, ce n'est pas une contribution, et le plan n'a ni le budget ni le protocole pour en faire un résultat publiable.
- Un CTO qui suit le sujet dira du plan : « c'est ce que j'aurais fait faire ».

**Ce qui, dans ce que j'ai lu du projet, peut faire dire « je n'y aurais pas pensé »** (je n'ai lu que sept fichiers) :
1. **Un petit modèle sert moins de clients qu'un modèle quatre fois plus gros.** LFM2 et Granite saturent à 837/min quand
   le 26B tient 535 à 615, avec la carte à 345-410 W. La cause n'est pas le calcul : pas mixtes sans graphe CUDA (≈ 60 ms
   fixes) et un jeton par pas faute de MTP. C'est contre-intuitif, chiffré, et vérifié par la loi de Little. C'est le
   meilleur matériau pour la vidéo.
2. **L'épinglage de la jonction du préfixe.** Un mécanisme précis, prédit par un simulateur (222 → 19 s), mesuré
   (246 → 0 s), puis honnêtement limité : il stabilise 615, il ne monte pas le plafond. Peu d'équipes regardent le cache
   de préfixe à ce grain.
3. **La discipline de mesure.** Verdicts écrits avant, A/B/B/A, résultats infirmés publiés, témoin à l'ouverture et à la
   clôture, pages de dépense. Ce n'est pas une idée, mais c'est ce qui rend les chiffres croyables, et c'est rare.
4. **La distillation qui garde la pile de service intacte** : fusion dans des copies des fichiers d'origine, FP8 et tête
   MTP conservés (acceptation 75 %), règle de qualité passée pour 14 $. Solide, pas nouveau.
5. **L'unité de mesure** : clients servis par minute à qualité égale, sur une seule carte louée, pour ≈ 359 $ en tout.
   La plupart des bancs publient des jetons par seconde.

Ce qui serait réellement nouveau : une mesure propre d'OPD entre tokenizers en multi-tours avec outils et client simulé.
Le plan note que personne ne l'a faite. Mais c'est un pari de recherche, pas le chemin le moins cher vers l'objectif.

---

## 4. Le plus gros risque que le plan ignore

**L'élève apprend les 72 gabarits par cœur, passe en développement, et tombe à la mesure officielle.**

- L'entraînement et l'évaluation portent sur les mêmes 90 gabarits de développement. Le seul chiffre jamais vu vient des
  18 tâches réservées, soit 72 conversations, à ± 5 points (chiffre de `banc/distillation-26b.md` § 7).
- Le plan décide pourtant sur des écarts de 3 points (« option C si l'écart reste supérieur à 3 points »). Ce n'est pas
  mesurable avec 72 conversations.
- Le 26B (3,8 B actifs, bon de base) a généralisé : +1,4 point sur les réservées. Rien ne dit qu'un 1,5 B actif fera
  pareil. Le repère public cité est pass^1 40 % mais pass^3 10 % : la fiabilité s'effondre, et un score sur 360
  conversations au calme la cache.
- Chaque étape ajoutée (on-policy sur les mêmes gabarits, puis RL sur le même correcteur) augmente le par cœur. Le plan
  l'écrit pour le RL, pas pour le reste.
- La mesure officielle se joue une fois, sur la partie test. On peut dépenser 15 à 50 $, croire avoir 340/360, et le
  découvrir faux le jour où ça compte.

Parades, à écrire avant toute dépense :
- réserver plus (par exemple 30 tâches) et jouer les réservées sur plus de graines, pour une barre d'erreur de ± 2 points ;
- ne décider que sur les réservées, avec la règle écrite avant ;
- ajouter une mesure de fiabilité par tâche (les 4 passages réussis, pas la moyenne) ;
- fabriquer des tâches neuves (déjà prévu au moonshot, retiré du plan du 21/11) ;
- mesurer la qualité aussi sous charge, pas seulement au calme : un petit modèle servi près de la saturation n'a pas été
  observé une seule fois dans ce projet.

**Deux risques secondaires, eux aussi absents du plan :**
- **La licence.** Vérifié aujourd'hui sur liquid.ai/lfm-license : l'usage commercial n'est licencié que sous 10 M$ de
  chiffre d'affaires annuel, modèles dérivés compris. Le plan dit « faire relire la licence » ; la réponse tient en une
  ligne et elle touche le public de la vidéo. Une banque ne peut pas déployer cet élève sans contrat avec Liquid. Granite
  (Apache 2.0) n'a pas ce défaut, mais il a les blocs de 400 jetons.
- **Le débit après entraînement** (point 1.f) : réponses plus longues, base passée à 615, pas de spéculation dans vLLM
  pour LFM2. Le gain final peut être de ×1,2 à ×1,5 seulement, pour un modèle moins fiable.

## Sources consultées aujourd'hui
- Fiche et gabarit de LFM2-8B-A1B : https://huggingface.co/LiquidAI/LFM2-8B-A1B
- LFM Open License v1.0 : https://www.liquid.ai/lfm-license
- Source locale de vLLM 0.32 : `~/.cache/agent-sous-charge/src/vllm/vllm/tool_parsers/lfm2_tool_parser.py`
- Journal local : `~/.cache/agent-sous-charge/seances/distillation-26b-20261117-0057/m2-g26-distille/qualite/journal.jsonl`
- Recherche web « LFM2-8B-A1B fine-tuning tau-bench » : aucun résultat τ publié pour un LFM2-8B-A1B réglé.
