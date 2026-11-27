# Page de dépense : l'essai rapide sur H100

> Écrite le 08/11/2026 par l'orchestrateur, **brouillon** : rien n'est loué. La location part quand toutes les conditions de la section 4 sont cochées, sans nouvel accord, dans le budget de `CLAUDE.md` (200 $, point à Amir tous les 25 $).

## 1. Ce qu'on achète, et pourquoi
Une séance d'environ 1 h 30 sur une H100 SXM, pour trois réponses avant toute charge :
1. **Le palier zéro** (protocole §6) : à 2 conversations à la fois, le tour p95 reste-t-il sous 10 s sur le vrai banc d'E1 ?
2. **Le modèle** : Mistral Small 3.2 contre Gemma 4 31B, 20 conversations de développement chacun au calme, plancher de 70 % (protocole §8). Signal de l'essai à sec par API (08/11) : Mistral à 40/60, W1 à 3/10 sous le plancher par scénario.
3. **Le coût des robots sur le vrai banc** (E2 l'a mesuré sur le faux banc : 0,00018 $ par conversation ; attendu 0,0005 à 0,0008 $).
Et en passant, gratuitement : la référence de santé de la machine (3 min de `vllm bench serve`), le moteur d'attention choisi par vLLM pour chaque modèle, l'accès aux compteurs de Nsight.

## 2. La carte, choisie au moment de louer
H100 SXM 80 Go, 700 W, CUDA 13 au moins, 16 vCPU et 64 Go de RAM au moins, vérifiés par `charge/pod/manifeste.py` (sinon la machine est rendue). Relevé du 08/11 au soir :
- **Vast.ai, Japon, 2,34 $/h** (deux offres conformes, non vérifiées par Vast, 3,7 à 5,3 Gbit/s, téléchargement gratuit) : le premier choix, sur les 30 $ qu'Amir a déposés le 08/11. Il faut la nouvelle clé Vast (`pod/configurer-cle-vast.sh`).
- **Runpod Secure, 3,99 $/h** : le secours, sur les 17,69 $ du compte. Runpod Community (2,69 $/h) n'avait aucun stock.
Disque : au moins 160 Go (110,6 Go de poids plus l'image). Les prix sont relevés de nouveau juste avant de louer ; on prend la moins chère qui passe le manifeste.

**Arbitrage du 08/11 à minuit** (orchestrateur, mode automatique) : les deux offres Vast du Japon n'étaient plus louables que 1,1 h, et la seule offre Vast restante coûtait 4,10 $/h. L'essai se fait chez **Runpod** (Community à 2,69 $/h si du stock apparaît, sinon Secure à 3,99 $/h) : environ 2,50 $ de plus qu'au Japon, contre une attente sans date. Vast reste le choix de la campagne longue, où l'écart pèse plus de 60 $.

## 3. Le coût, plafonné
| Poste | Estimation | Plafond |
|---|---|---|
| Carte (1 h 30 prévue, minuterie à 2 h) | 3,50 $ chez Vast, 6,00 $ chez Runpod Secure | 4,70 $ ou 8,00 $ |
| Robots et agent témoin par OpenRouter (environ 60 conversations) | 0,05 $ | 0,50 $ |
| Machine rejetée par le manifeste (au plus une) | 0,20 $ | 0,40 $ |
| **Total** | **environ 4 $ (Vast), 6 $ (Runpod)** | **9 $** |

Garde-fous : la minuterie dans le pod supprime la machine à 2 h ou après 15 min sans requête ; la copie des données part toutes les 5 min vers `~/.cache/agent-sous-charge/seances/` (jamais le Bureau) ; la suppression n'a lieu qu'après une copie finale vérifiée.

## 4. Conditions avant de louer (toutes cochées, sinon on ne loue pas)
- [x] E1 contrôlé et fusionné (08/11, b5c94a3).
- [x] E2 contrôlé et fusionné (08/11, 5f3b901), et la séance scriptée aussi (88430db : 45 tests, répétition à sec 21/21 relancée par l'orchestrateur).
- [x] La minuterie sait supprimer une machine chez Runpod (test à blanc du 08/11 : pod CPU supprimé seul en 3 minutes, 0,005 $). Chez Vast : code écrit et testé à sec, test à blanc à faire sur la première instance.
- [x] La séance répétée à sec sur le Mac, de bout en bout, avec le faux agent et les commandes exactes de la séance (`bash pod/essai-h100-a-sec.sh`, 21/21 le 08/11).
- [x] La clé du loueur saisie par Amir (Vast, 08/11 : acceptée, 30 $) ; aucune clé Hugging Face n'est nécessaire (les deux dépôts sont publics, vérifié le 08/11).
- [x] Crédit OpenRouter suffisant (52,75 $ le 08/11 au soir, après le dépôt de 50 $ d'Amir).

## 5. Le déroulé
Celui de `charge/pod/SEANCE.md`, partie B, pour chaque modèle l'un après l'autre : manifeste, minuterie, service (arguments épinglés de `pod/servir-modele.sh` et `pod/servir-gemma.sh`, plus `--enable-prompt-tokens-details`), santé de la machine, palier zéro, 20 conversations au calme, coût des robots ; puis copie finale, suppression, vérification par l'API que la machine n'existe plus.

## 6. Ce qu'on fait des résultats
- Les deux modèles passent le plancher : on garde celui qui sert le plus de clients au palier zéro à qualité égale (décision provisoire de l'orchestrateur, notée dans le ticket).
- Aucun ne passe : pas de charge. On corrige le règlement ou l'agent sur le développement, puis on remesure (protocole §8 : il faut deux mesures ratées pour changer de modèle).

## 7. Résultat (09/11)
Joué à la troisième tentative chez Vast (Japon, 2,367 $/h, 24 min), après deux échecs dus à nos scripts (clé SSH, lancement qui tenait SSH, lecture de CUDA ; tous corrigés). **Gemma 4 31B retenu** : 19/20 au calme, 0 action grave, palier zéro tenu (6,06 s) ; Mistral 13/20, 3 graves. Détail : `mesures/essai-h100-09-11.md`. Coût de l'essai réussi : environ 1,15 $ ; tentatives et enquête comprises : environ 4,40 $, sous le plafond de 9 $.
