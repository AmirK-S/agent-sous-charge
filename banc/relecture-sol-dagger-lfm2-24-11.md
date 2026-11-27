# Relecture de Sol (Codex) : DAgger ciblé de LFM2 (24/11)

Relecteur : Sol (`codex exec -s read-only`), sans rien modifier. Objet : `banc/dagger-lfm2-24-11.md`,
`pod/page-depense-dagger-lfm2.md`, `charge/dagger_lfm2.py`, `charge/reprise.py`, `pod/x30-26b.sh` (HOTE_REQUIS),
`outils/corpus_lfm2.py` (debut_cibles, déplacé ensuite dans `outils/corpus_lfm2_cibles.py`), puis les scripts de la machine et du Mac et le constructeur du corpus.

## Passe 1 (24/11, vers 10 h 05) : « non louable »

| # | Niveau | Point de Sol | Suite donnée |
|---|---|---|---|
| 1 | P0 | Le choix des familles lit les 360 passages du retest : la mesure n'est pas indépendante de la mise au point ; dire que le biais « ne gonfle pas » est trop fort | Accepté. Recette § 2.1 et § 4.2 réécrits : les 360 sont une mesure de **développement** ; un « non inférieur » y vaut seulement « proposé comme candidat LFM2 de la v10 » ; la confirmation indépendante est la porte de qualité de la v10 elle-même, sur les passages de **test** (graine v8, autres tâches), jamais vus ni utilisés pour choisir. Phrase « ne gonfle pas » retirée. |
| 2 | P0 | Rien ne prouve qu'une continuation acceptée vient du 31B | Accepté. Porte de provenance ajoutée (`charge.dagger_lfm2.porte`, `journal=`) : en-tête du journal du professeur (modèle servi `google/gemma-4-31B-it`, contrôles 0 0), et pour chaque reprise acceptée, autant d'appels réussis du modèle au journal (conversation = l'identifiant de la reprise) que de messages de l'assistant générés après la coupure, et les appels d'outils demandés égaux aux appels générés (hors « -suiteN », posés par le code). Sur le Mac, la porte qui fait foi exige le journal. |
| 3 | P1 | Compteur de tours décalé d'un tour au point de reprise | Vérifié, **non retenu** : après k messages du client dans le préfixe, l'agent a fait k − 1 tours (le premier message du client ouvre le tour 0, `charge/moteur.py` l. 450) ; `rejouer_prefixe` rend k, `_reprendre` retire le dernier message du client et joue le tour k − 1. Test ajouté qui le fixe (`test_tours_et_robot`). |
| 4 | P1 | Une réponse vide de l'élève peut manquer à l'historique du robot | Accepté en partie : une réponse vide (`""`) était déjà rendue « (pas de réponse) » ; un préfixe où deux messages du client se suivent sans réponse finale de l'agent est maintenant **refusé** (divergence), au lieu d'être reconstruit. Tests : appels multiples, appels « -suiteN », refus métier « Error: » comparés comme des résultats. |
| 5 | P1 | Un fichier de l'élève tronqué peut passer la porte des lots | Accepté : `reprises(textes, n)` exige exactement les n premiers passages épinglés, une fois chacun ; la porte du Mac recalcule les reprises depuis les textes de l'élève et exige l'égalité avec `reprises.json`. |
| 6 | P1 | La coupure doit être convertie après la normalisation des messages | Vérifié dans `outils/corpus_lfm2_dagger.py` : `debut = coupure + 2 + (messages préparés − messages source)` (le système ajouté, puis le second message système de la session), et la porte contrôle que chaque cible est d'indice ≥ début et que le message à la coupure est celui du client. Test sur de vraies conversations du 31B : aucune cible avant la coupure, contexte présent hors perte. |
| 7 | P1 | Le seuil de 150 est-il atteignable ; publier les conversations sources distinctes | Mesuré gratuitement sur les 88 conversations de l'époque 5 sur ces 22 tâches : 70 donnent deux points, 18 un seul, **1,80 point par conversation** ; 176 conversations → ≈ 316 reprises, ≈ 230 à 290 acceptées attendues. Le seuil tient ; le nombre de sources distinctes est publié par la porte (`sources`). |
| 8 | P1 | 64 Gio et `/dev/shm` 32 Gio non démontrés | Accepté : la page dit « hypothèse » ; la séance relève la mémoire du conteneur et `/dev/shm` toutes les 10 s (`atelier/dagger/memoire.jsonl`, copié) ; `HOTE_REQUIS=0` exige aussi `/dev/shm` ≥ 2 Gio libres (sinon arrêt avant toute phase), parce que `louer_vast.py` peut retenter la création sans `--shm-size`. |
| 9 | P1 | La relecture du retest n'est pas chiffrée | Accepté : page § 7, la relecture se paie en jetons Claude d'Amir (≈ 24 agents par modèle, comme le 23/11), pas en dollars ; hors des 5,9 $. |
| 10 | P1 | `HOTE_REQUIS=0` n'arrive pas à la machine en B | Accepté : `pod/sft-lfm2-mac.sh` le transmet (`HOTE_REQUIS`, 0 seulement avec `SFT_SANS_26B=1`) ; la répétition à sec de B reste à jouer sur le vrai v4d. |
| 11 | P2 | Titre « arrêt si elles ne reculent pas » contre texte descriptif ; « un tiers » | Corrigé : lecture descriptive, seuil écrit « 25 au plus, 12 de moins que 37 ». |
| 12 | P2 | `HOTE_REQUIS=0` ne prouve pas qu'aucun service avec hôte ne démarre | Noté : avec `SFT_SANS_26B=1`, les poids du 26B ne sont pas téléchargés et le seul service qui sert un cache sur l'hôte est celui du 26B ; une configuration avec hôte ne peut donc pas démarrer. |
| 13 | P2 | Le rejeu prouve l'égalité des résultats vus, pas de tout l'état | Noté dans la recette (§ 2.4) : la garantie est l'égalité de chaque résultat d'outil ; le correcteur rejoue ensuite l'état final. |

## Passe 2 (24/11, vers 10 h 35) : « non louable »

Sol confirme les points 1, 3 (non retenu à raison), 4 à 13 de la passe 1, et le point 2 en partie. Aucun P0.

| # | Niveau | Point de Sol | Suite donnée |
|---|---|---|---|
| 1 | P1 (avant A) | `memoire_carte_mio` appelle `nvidia-smi` sans délai : une lecture bloquée bloque la phase | Corrigé dans `pod/atelier/commun.sh` (partagé) : `timeout -k 5 ${SMI_TIMEOUT_S:-20}` ; une lecture vide est lue « carte non libre » par chaque appelant (refus, jamais une attente sans fin). |
| 2 | P1 (avant B) | La provenance compte les appels mais ne lie pas le contenu gardé à la réponse du modèle | Corrigé : `charge/agent.py` écrit, si `AGENT_EMPREINTE_REPONSES=1` (posé par la machine pour le professeur seulement ; désactivé par défaut, aucune autre séance ne change), une ligne « reponse » par appel avec l'empreinte du message reçu (texte et appels générés, sans les « -suiteN ») ; `charge.dagger_lfm2.provenance` exige ces empreintes, égales à celles des messages gardés après la coupure. Tests : texte remplacé, arguments changés à compte égal, empreintes absentes : refus ; un appel enchaîné ne change pas l'empreinte. La répétition à sec le vérifie sur les reprises jouées. |
| 3 | P2 | Commentaire du plafond des robots périmé (0,60 $) dans `pod/dagger-lfm2-mac.sh` | Corrigé (0,90 $). |

## Passe 3 (24/11, vers 10 h 45) : « louable »

Aucun P0. Corrections de la passe 2 vérifiées présentes.

| # | Niveau | Point de Sol | Suite donnée |
|---|---|---|---|
| 1 | P1 | L'empreinte est prise avant le masque des clés des textes : une réponse masquée sera rejetée pour provenance | Gardé tel quel, écrit comme limite : c'est un rejet prudent (une conversation masquée ne peut de toute façon pas entrer au corpus, `texte_masque` du v1), et il est compté au bilan des lots (raison « provenance »). Le masque ne touche que des chaînes de 32 caractères et plus qui ressemblent à une clé ; aucune n'a été vue dans les textes du 31B (contrôle `texte_masque` du v1 sur 2 584 conversations). |
| 2 | P1 | La boucle d'attente de la mémoire de la carte peut durer 60 lectures de 25 s | Corrigé dans `pod/atelier/commun.sh` : 60 s d'horloge en tout. |
| 3 | P2 | Un identifiant d'appel rendu par le modèle qui finirait par « -suiteN » serait pris pour un appel enchaîné | Noté : vLLM rend des identifiants « chatcmpl-tool-… » ; seul `charge/agent.py` (`_chainer`) écrit « -suiteN ». |

**Après la passe 3** (orchestrateur, 24/11 vers 10 h 50) : la suite complète a trouvé que `outils/corpus_lfm2.py` doit rester
identique à master pendant la v10 (`test_rien_ne_change_dans_la_v9_ni_le_routeur`). Le paramètre `debut_cibles` a donc été
retiré de ce fichier (remis à l'identique de master) et ses deux fonctions copiées, avec lui, dans `outils/corpus_lfm2_cibles.py` ;
`outils/corpus_lfm2_dagger.py` les prend là. Le test sur dix vraies conversations du 31B prouve que la copie, avec
`debut_cibles=None`, rend exactement les séquences du v1. Aucun comportement du corpus certifié ne change ; la collecte (A)
n'utilise pas ce code.

**Verdict final de Sol : « louable »** (location A). La location B reste soumise à sa propre relecture, sur le commit qui épinglera le v4d.
