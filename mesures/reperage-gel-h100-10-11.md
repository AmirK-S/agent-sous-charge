# Repérage d'avant gel (protocole v7, § 16.4), Gemma 4 31B sur H100, 10/11/2026

> Séance `reperage-gel-h100-20261110-1306`, Vast, instance 60065136 (H100 80 Go HBM3, 684 Gio de mémoire de conteneur, `/dev/shm` de 125 Gio, donc connecteur simple), de 12:07 à 16:05 UTC. Données : `~/.cache/agent-sous-charge/seances/reperage-gel-h100-20261110-1306/` (`resume.txt`, `decisions.json`, `rapport.json` de chaque marche, `qualite-finale.json`, `w3-allege.json`, `rejeu/marges-*.json`). Chiffres relus par E3 dans ces fichiers.
> Réglage commun : gabarit des outils figés, hôte à 400 Gio, 4 096 tokens par lot, 64 séquences, moteur `"video":0` (cache de compilation vidé), sans FP8, robots répartis (OpenAI, Azure, Amazon Bedrock). Tâches de **développement**. **Repérage, pas mesure officielle.**

## 1. Les paliers (grilles du protocole v7, § 16.4 bis)

| Marche | Palier (clients/min) | Clients | Tour p95 | Premier token p99 | Dossiers bien traités | Graves | Verdict |
|---|---|---|---|---|---|---|---|
| MTP seul | 154 | 1 515 | 5,49 s | 1,00 s | 1 391 (91,8 %) | 17 | validé |
| | 171 | 1 707 | 8,49 s | **2,12 s** | 1 567 (91,8 %) | 19 | rejeté : premier token, régime, carte |
| MTP + `disable_eagle_block_drop` | 177 | 1 765 | 6,36 s | 1,27 s | 1 633 (92,5 %) | 18 | validé |
| | 197 | 2 001 | **17,24 s** | **6,19 s** | 1 845 (92,3 %) | 26 | rejeté : tour, premier token, régime |
| Agent allégé + MTP + option | 196 | 1 955 | 5,39 s | 1,14 s | 1 792 (91,7 %) | 21 | validé |
| | 218 | 2 188 | 8,43 s | **2,63 s** | 2 011 (91,9 %) | 22 | rejeté : premier token, carte |

**Limites calculées par la séance** (`charge/analyse.py`, limite depuis le plus haut palier validé) :

| Marche | Limite | Méthode |
|---|---|---|
| MTP seul | 9 240 | borne basse : le palier suivant est rejeté sans que le tour dépasse 10 s |
| MTP + option | **11 021** | interpolation du tour p95 entre 177 et 197/min |
| Agent allégé + MTP + option | 11 760 | borne basse |

## 2. Le MTP et le rejeu

- **Acceptation** : 80,4 %, 3,41 tokens par pas (90,3, 79,6 et 71,3 % selon la position), **la même avec et sans l'option** (`m2-mtp/spec.json`, `m3-sansdrop/spec.json`). Avec l'agent allégé : 79,6 %, 3,39 tokens.
- **Rejeu forcé** sur 1 482 appels (tout l'enregistrement), jugé par la règle du § 8 :
  - **témoin d'ordre** (le moteur, autre ordre) : 1 142 identiques, 28 désaccords francs contre 23 au bras de référence (borne 32,8), verdict « comme la référence » ;
  - **MTP + option** : 1 091 identiques, **16** désaccords francs contre **47** au bras de référence (borne 60,9), verdict « comme la référence ».
- **Accord glouton** : témoin d'ordre 77,1 % d'identiques ; MTP + option contre le moteur 73,6 %.

## 3. La qualité au calme (4 passages, 90 tâches de développement)

- **Configuration finale (MTP + option, sans agent allégé)** : **331/360 (91,9 %)**, contre **320/360 (88,9 %)** au moteur sans MTP, soit +3,0 points. Sur 90 tâches communes : 5 gagnées, 2 perdues.
- **Par scénario** : S1 98,3 %, S2 100 %, S3 81,7 %, W1 100 %, W2 86,7 %, W3 85,0 %. Tous au-dessus du plancher de 50 %.
- **W3 avec l'agent allégé** (15 tâches × 4 graines, sur le service du pod) : 54/60 contre 50/60 sans, soit +6,7 points. 2 gagnées, 0 perdue, 0 action grave de chaque côté (`w3-allege.json`).
- **Qualité de l'agent allégé sur toutes les tâches, 4 passages** : **non mesurée** (`qualite_ecart_points` vide dans `decisions.json`).

## 4. Les décisions (`decisions.json`)

- **D1, `disable_eagle_block_drop` : retenue.** Les trois conditions tiennent :
  - acceptation inchangée (80,4 %) ;
  - rejeu « comme la référence » ;
  - limite 11 021 contre 9 240 pour le MTP seul.
- **D2, agent allégé : non retenue.** La séance l'a rejetée sur la condition (a), avec un gain de ×1,067 (11 760 / 11 021), sous ×1,10. **Mais cette comparaison mêle deux méthodes** (voir § 5). La décision reste « non » par la règle, pour une autre raison : la condition (c), la perte de qualité sur 4 passages, n'a pas été mesurée, donc elle ne peut pas « tenir ».

## 5. Deux défauts de méthode trouvés à la relecture (E3)

**(1) Le chiffre ne regarde que le tour p95, alors qu'au-dessus de la limite c'est souvent le premier token qui cède le premier.**
- Entre 177 et 197/min, le tour p95 franchit 10 s à 183,7/min (11 021), mais le premier token p99 franchit 2 s dès **180,0/min (10 798)**. Interpolation linéaire entre 1,27 et 6,19 s.
- Au point publié de 11 021, la condition 2 du § 7 ne tiendrait donc pas.
- **Correction proposée au § 6** : le chiffre est le plus petit des débits de franchissement interpolés entre la borne basse et la borne haute, sur chaque condition chiffrée (tour p95 à 10 s, premier token p99 à 2 s) ; pour une condition non chiffrée, la borne basse.
- La configuration finale vaut alors **10 798** (−2 %).

**(2) D2 compare une borne basse à une interpolation.** À méthode égale, la condition (a) de D2 tient :

| Méthode | Option | Agent allégé + option | Gain |
|---|---|---|---|
| bornes basses | 10 620 (177/min) | 11 760 (196/min) | **×1,107** |
| franchissement du premier token p99 (règle corrigée) | 10 798 | 12 523 (208,7/min) | **×1,16** |
| ce qu'a fait la séance | 11 021 (tour p95) | 11 760 (borne basse) | ×1,067 |

À méthode égale, le MTP seul vaut 10 150 (franchissement du premier token, 169,2/min) ; D1 tient dans les deux cas (×1,06 et ×1,15). **L'agent allégé gagnerait donc 11 à 16 %**, mais sa qualité sur 4 passages n'est pas mesurée : D2 reste « non » tant qu'on ne la mesure pas.

**(3) « Carte saine » rejette des paliers chargés pour une baisse de fréquence normale.** La fréquence moyenne baisse de 6,3 % de la chauffe à la fenêtre à 171 et à 218/min (de 1 905 à 1 785 MHz, de 1 898 à 1 779 MHz). Ce comportement est celui d'une H100 qui se règle sur son plafond de 700 W quand la charge monte. Ici, les deux paliers échouaient aussi au premier token, et aucune décision n'a changé. Mais à la campagne, un palier valide sur tout le reste pourrait être rejeté pour cela seul. Correction proposée au § 7.5.

## 6. Prédictions écrites avant (E3 v17) et mesures

| Marche | Prédit | Mesuré | Écart |
|---|---|---|---|
| MTP seul | 10 243 | 9 240 (borne basse) ; 10 150 (premier token) | +11 % ; +1 % |
| MTP + option | 11 833 | 11 021 (tour p95) ; 10 798 (premier token) | +7 % ; +10 % |
| Agent allégé + MTP + option | 13 077 | au moins 11 760 ; 12 523 (premier token) | au plus +11 % ; +4 % |

## 7. Ce que ça dit

- **La configuration finale du gel est le MTP avec le bloc final gardé, sans agent allégé** : 11 021 clients/h au tour p95, ou 10 798 avec la règle corrigée, soit ×6,65 sur la référence (1 657), ou ×6,52 avec la règle corrigée. Qualité au calme +3 points sur le moteur.
- **L'agent allégé vaudrait encore 11 à 16 %**, mais il n'entre que si sa qualité sur 4 passages est mesurée avant le gel : environ 45 minutes de carte.

## 8. Les robots en retard (§ 7.10 révisé avant le gel)

> Relu par E3 le 10/11 dans les `journal.jsonl` de toutes les séances H100 chargées (du 09 au 10/11) : 43 paliers, 49 180 premiers tours, 166 616 tours. Les séances au calme, d'enregistrement et de qualité sont écartées : leurs conversations partent toutes ensemble, donc toutes « en retard ». Fenêtres de 600 s (900 s en campagne : les parts restent les mêmes, les nombres sont multipliés par 1,5).

**Seul le premier tour peut être en retard** (`charge/moteur.py`, l. 324-325 et 381) : la conversation part à l'heure d'arrivée ; le robot écrit son premier message pendant la pause de réflexion ; le tour est en retard si ce message arrive après la fin de la pause. Les tours suivants sont planifiés après la réponse du robot.

| Séance, marche | Palier (/min) | Premiers tours | En retard | Part | Retard max | Somme | Effet sur le débit offert |
|---|---|---|---|---|---|---|---|
| repérage du 09/11, escalier | 41 | 395 | 1 | 0,25 % | 2,19 s | 2,2 s | 0,004 % |
| marches du 09/11, gabarit | 41 | 387 | 1 | 0,26 % | 1,43 s | 1,4 s | 0,002 % |
| | 49 | 492 | 1 | 0,20 % | 0,65 s | 0,6 s | 0,001 % |
| marches 2, base | 86 | 860 | 1 | 0,12 % | 11,50 s | 11,5 s | 0,009 % |
| marches 2, MTP | 212 | 2 102 | 1 | 0,05 % | 1,82 s | 1,8 s | 0,001 % |
| marches 3, base | 110 | 1 166 | 2 | 0,17 % | 0,39 s | 0,4 s | < 0,001 % |
| marches 3, FP8 | 101 | 1 012 | 1 | 0,10 % | 2,99 s | 3,0 s | 0,002 % |
| avant gel, option | 177 | 1 760 | 1 | 0,06 % | 2,04 s | 2,0 s | 0,001 % |
| avant gel, agent allégé + option | 218 | 2 189 | 2 | 0,09 % | 14,90 s | 15,4 s | 0,005 % |
| **les 34 autres paliers** | 24 à 210 | 238 à 2 151 | 0 | 0 | — | — | 0 |
| **ensemble** | | **49 180** | **11** | **0,022 %** | **14,90 s** | | **0,009 % au plus** |

L'effet est la somme des retards divisée par le temps total des conversations arrivées dans la fenêtre (140 à 180 s en moyenne par conversation). C'est la part la plus grande du travail qu'un retard peut sortir de la fenêtre, puisqu'il décale sa conversation sans retirer de travail. Contrôle direct : le nombre de premiers tours **partis** dans la fenêtre diffère du nombre **prévu** d'au plus 1, sur chaque palier.

**D'où vient le retard** (les 11 cas) :
- générateur du Mac : lancement de la conversation ≤ 0,01 s, ouverture du banc 0,01 à 0,08 s ;
- robot (OpenRouter) : premier message en 3,2 à 58,7 s, contre une pause de 2,9 à 47,2 s.

Le retard vient donc tout entier du robot. En temps normal, le premier message prend 1,6 à 2,5 s en médiane et 4,3 à 12,6 s au 99e centile, selon le palier, contre une pause d'environ 12 s.

**Ce que changent les règles** :
- règle d'avant (un seul retard suffit) : **9 paliers sur 43 gênés** (21 %), dont le palier validé de la finale (177/min) et les deux premiers paliers du gabarit du 09/11 ;
- règle révisée (§ 7.10 : part > 1 %, ou un retard > 20 s, ou un effet > 1 %) : **aucun palier gêné**. La marge est d'un facteur 4 sur la part (0,26 % au plus) et de 5 s sur le retard maximal (14,9 s au plus).

Si les robots se comportent comme au repérage (0,022 % par premier tour), la probabilité qu'un palier dépasse 1 % par hasard est d'environ 10⁻⁶ au plus bas palier de la référence (22/min, environ 330 premiers tours en 900 s, donc 4 retards au moins).

**Hors de la règle, à surveiller** : la réponse du robot aux tours suivants a parfois duré très longtemps (jusqu'à 656 s à 160/min, marches 4). Elle allonge la conversation sans changer le débit d'arrivée. Elle n'est pas comptée ici.
