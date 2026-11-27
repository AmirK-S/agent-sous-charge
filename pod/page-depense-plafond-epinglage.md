# Page de dépense : le plafond de la base avec l'épinglage de la jonction (une H100, une location)

> Préparée le 21/11/2026 par une session de travail, **rien n'est loué**. Elle demande un **nouveau oui écrit d'Amir** :
> le projet est à ≈ 355 $ (le dernier oui), cette location y ajoute **≈ 4,3 $ attendus, 6,50 $ au plus tout compris**
> (projet ≈ 359,3 $ attendus, ≈ 361,5 $ au pire). Crédit Vast : **6,50 $** (relevé le 21/11 après porte0-epinglage).
> Grille : `pod/atelier/grilles/plafond-epinglage.yaml` (ordre, durées et coût en tête, vérifiés par
> `charge/tests/test_plafond_epinglage.py`) ; règles écrites avant : `charge/plafond_epinglage.py` ; enchaînement et pilote
> automatique : `pod/atelier/plafond-epinglage.sh`. Exploratoire de bout en bout : rejeu sans robots, une machine, au plus
> deux paires ; ni la qualité ni une capacité officielle.

## 1. Ce qu'on achète
La séance de l'atelier (`pod/x30-26b.sh`, sa protection, sa fin par la machine) sur une H100 SXM chez Vast, pour répondre à
une question : **avec l'épinglage de la jonction dans la base, jusqu'où monte le plafond au-dessus de 615/min, et le gain
tient-il face à la base sans épinglage au même débit ?**

D'où l'on part (`mesures/porte0-epinglage-21-11.md` § 4) : à 615/min, les deux passages épinglés ont tenu sans chute du cache
(0 s contre 118, 60 et 68 s aux trois témoins ; 1er token p99 ≈ 0,5 s contre 0,72 à 2,17 s). C'était un criblage du
mécanisme, pas une capacité. Le plafond de la base sans épinglage est entre 535 et 615/min (615 tombe une fois sur trois).

La base, inchangée : deux instances FP8 sous MPS, ancien runner (`VLLM_USE_V2_MODEL_RUNNER=0`), MTP 3, MNS 64, MBT 4096,
u 0,47 (le test vérifie que ce sont les réglages validés de `epinglage-jonction.yaml`). Deux bras qui ne diffèrent que par
la jonction : **E** = `AGENT_EPINGLER_PREFIXE=6112`, **T** = `AGENT_JONCTION=6112` (compteurs seuls : la base sans
épinglage, mesurée avec les mêmes contrôles). Chauffe 360 s fixe, fenêtre 300 s, posées par le code (reprise comprise).

## 2. Les règles, écrites avant (`charge/plafond_epinglage.py`, testées)
**Chaque passage** (`charge/jonction_essai.py`, `passage`) : service neuf ; chauffe connue (deux premiers appels de
conversations distinctes du rejeu, puis le premier à nouveau, à chaque instance) ; **contrôle strict des deux moteurs avant
l'essai** (pids lus dans les journaux, distincts et vivants, relevés de moins de 15 s, empreinte du préfixe égale au préfixe
bancaire du rejeu ; E : 511 blocs répartis 64 × 5 + 191, acquisition confirmée ; T : rien d'épinglé) ; l'essai seulement si
ce contrôle passe ; **contrôle après** (relevé postérieur à la fin de la fenêtre moins 10 s, E acquis avant le début de la
fenêtre). Aucune condition « si_tient » : le code les refuse dans cette grille.

**La recherche** (E seul, graine 7310311) : **707**, puis **813** (× 1,15) s'il tient, ou **659** (bissection entre le
615 du criblage et 707) s'il sature ; deux passages. Un passage ambigu (chauffe insuffisante, observation interrompue,
bridage) est rejoué une fois au même débit, dans ce compte. Pas de « borne répétée » (le rejeu d'un saturé proche) : le
budget ne la paie pas, la confirmation la remplace.

**La confirmation A/B/B/A** au palier D, le plus haut tenu par E dans la recherche (615 si aucun) : A1 = T, B1 = E (graine
7310521), B2 = E, A2 = T (graine 7310522), le même trafic vérifié dans chaque paire. Verdict de `x30.decision_abab` :
**confirmé** (B tient deux fois, A échoue au moins une fois), **égalité** (les quatre tiennent), **infirmé** (un B ne tient
pas), **indécis** (un passage ambigu ou planté, ou une paire au trafic différent). On s'arrête dès que le verdict est acquis
(un B saturé : infirmé). A1 saturé avec B1 et B2 tenus : A2 est joué s'il reste le temps (A/B/B/A complet) ; sinon le
verdict écrit est **« signal_abb »** : un A/B/B, signal exploratoire, **pas une confirmation A/B/B/A** (la seconde paire n'a
pas de témoin : ni son trafic ni l'ordre n'y sont contrôlés). Une coupure par le temps sans ce signal : « indécis ».

**Arrêts de tout** : un service qui ne démarre pas ; un contrôle de la jonction raté ; en E, des pertes de jonction au-delà
de 1 % des requêtes au préfixe ; un plantage en recherche ; le temps (un passage n'est lancé que s'il reste 25 min plus les
5 min de la fermeture de l'atelier, qui sinon le couperait). Un passage invalidé (contrôle raté, pertes) est écrit, jamais
compté : seuls les passages valides bornent le plafond, et la recherche épinglée est hors du tableau ordinaire du résumé
(sa partie « PLAFOND ÉPINGLÉ » seule la rapporte).

**Ce que chaque issue permet** (exploratoire) : « confirmé à D » (A/B/B/A complet) : la base épinglée tient D quand la base
sans épinglage n'y tient pas ; D devient le point de départ de la mesure officielle v10 avec l'épinglage. « signal_abb » :
le même sens, plus faible, à rejouer en A/B/B/A complet (ou directement dans l'officiel) avant d'en tirer une capacité.
« Égalité » ou « infirmé » : pas de gain prouvé à D ; l'épinglage reste un levier de stabilité (les chutes), pas de
capacité. Le plafond épinglé est rendu comme un intervalle (tenu, saturé au-dessus) : [707, 813) laisse 15 %, [659, 707)
et [615, 659) 7 % ; deux tenus (707 et 813) ne donnent aucune borne haute ; le 615 reste une borne d'une autre séance.

## 3. Le budget : ≈ 4,3 $ attendus, 6,50 $ au plus tout compris
Le tableau de la grille, à **1,60 $/h** (0,0267 $/min) ; minutes mesurées le 21/11 (passages de 23,4 à 23,6 min comptés 25 ;
ouverture 25,4 min comptée 26 ; copie et destruction ≈ 2 min comptées 5 ; le pilote automatique part 1 min après
l'ouverture, compté avec la carte en ligne 1) ; « au pire » entre crochets :

```
0. location, test de chaleur, image, poids du 26B, tête MTP, fusion, outils ....... [35] 26 min [0,93] 0,69 $
1. pilote automatique (1 min), moteurs arrêtés, carte libre et ≤ 70 °C ......... [7] 2 min [0,19] 0,05 $
2. recherche 1 : E à 707 ................................................................ 25 min   0,67 $
3. recherche 2 : E à 813 si 707 tient, à 659 s'il sature ............................... 25 min   0,67 $
4. A/B/B/A au palier D : A1 (T), B1 (E), B2 (E) ......................................... 75 min   2,00 $
5. A2 (T), s'il reste le temps : ne tient pas dans le crédit ....................... [25] 0 min [0,67] 0 $
6. tableau et fermeture de l'atelier .................................................... [5] 2 min [0,13] 0,05 $
7. archive, copie vérifiée par le Mac, destruction ...................................... [20] 5 min [0,53] 0,13 $
```
- **Attendu ≈ 2 h 40 ≈ 4,3 $** (cinq passages : le chemin le plus probable, T saturé au palier, verdict « signal_abb ») ;
  ≈ 3,6 $ si B1 sature (quatre passages) ; ≈ 1,1 $ si le crochet tombe en panne au premier passage (ouverture, service,
  chauffe connue, arrêt, archive).
- **Le plafond mécanique** : `--plafond-seance 6.5` tout compris (le crédit entier : la seconde relecture de Sol a montré qu'à 6,40 $ B2 n'a pas de marge), `--sans-robots` (la réserve ne compte plus les 1,50 $ des
  robots, payés chez OpenRouter et jamais chez Vast ; la séance les plafonne à 0, imposé par le lanceur). Réserve
  ≈ 1,65 $ (trafic 0,05 $ sur une offre au trafic gratuit comme le 21/11, disque arrêté 48 h 1,60 $) : **location ≤ 4,85 $**,
  soit la destruction au plus tard ≈ 182 min après la création à 1,60 $/h, l'atelier fermé 22 min avant (copie,
  destruction, incident, fermeture). **6,50 $ : le crédit exactement**, le crédit prépayé restant la borne ultime. `--credit-min 6.5` :
  louer_vast.py lit le crédit par l'API avant de louer ; dessous, ou illisible, rien n'est loué.
- `--plafond 1.61` (prix réel, disque compris) et `--budget-min-min 181` (louer_vast.py refuse une offre qui paie moins de
  181 min) : en pratique **≤ 1,607 $/h avec un trafic gratuit** (la dernière offre : 1,5933 $/h). Une offre au trafic payant
  (≈ 0,34 $ de réserve de plus) est refusée par ce plancher : rien n'est loué, plutôt qu'une location qui couperait B2.
- Les cinq passages tiennent (le test le vérifie, avec 2 min de marge) : avec 181 min de location, la fin de l'atelier est à
  164 min ; B2 doit partir 30 min avant (134 min) ; il part à 26 + 2 + 4 × 25 = 128 min au chiffrage, et à
  35 + 2 + 4 × 23,6 = 131,4 min avec l'ouverture au pire et le plus long des passages mesurés. Au-delà (ouverture de plus de
  37 min), B2 est refusé : verdict indécis.

**Ce qui ne tient pas, dit honnêtement :**
- **A2, donc l'A/B/B/A complet** : le sixième passage ne tient pas avant la fermeture (il faudrait ≈ 0,7 $ et ≈ 25 min de
  plus, soit un plafond ≈ 7,1 $, au-delà du crédit). Si A1 sature, on rend le **signal A/B/B** ; si A1 tient, « indécis
  (temps) » : l'issue probable si D vaut 615 (T tient deux fois sur trois à 615), improbable au-dessus. Le complet demande
  ≈ 0,7 $ de crédit en plus, ou une recherche réduite à 707 seul (perdre la bissection) : à trancher par Amir.
- **Le 615 en ouverture** (+ 0,67 $) : non rejoué ; le 615 du criblage (2 E sur 2, autre machine possible) sert de borne
  basse à la bissection et de palier de repli.
- **Une seconde étape de bissection** (+ 0,67 $) : le plafond est rendu à 7 à 15 % près, pas à 3 %.
- **Des paires A/A, un témoin d'ouverture** (+ 0,7 $ chacun) : l'effet d'ordre n'est contrôlé que par l'ordre A/B/B/A, et la
  machine n'est pas comparée à la référence (le 21/11, le témoin du 26B a dérivé de ± 10 % entre machines).
- **Un crédit plus bas que 6,50 $** au moment de louer (une instance d'Amir partage le compte) : rien ne se loue.

## 4. La fin de la machine
Inchangée (`pod/page-depense-porte0-epinglage.md` § 4 bis) : destruction après la preuve de la copie vérifiée (archive en
flux parallèles), pas de `FIN_ARRET_CONSERVE` ; sans preuve, l'arrêt sans destruction, puis la récupération automatique
bornée par la garde du Mac (5 min après l'arrêt constaté, un essai de `pod/recuperer-cloture.sh`, 45 min au plus, dans la
réserve). Le script ferme l'atelier dès que le verdict est écrit (`seance/atelier/FERMER`), au lieu de 30 min d'attente
sans commande (≈ 0,8 $).

**L'engagement résiduel, sans double compte** (relecture de Sol) : les 1,60 $ de la réserve du disque paient SOIT 48 h de
disque arrêté, SOIT la récupération automatique (≤ 45 min de machine allumée, ≈ 1,2 $) puis le disque restant. Au pire
(location à 4,85 $, copie ratée, récupération ratée au bout de ses 45 min), il reste ≈ 0,4 $ de réserve et rien au-delà
du plafond, soit **≈ 12 h de disque arrêté** (≈ 0,8 $ par jour) avant que le crédit ne s'épuise. Le crédit
prépayé est alors la seule borne : Vast arrête l'instance d'elle-même, **la dépense ne dépasse pas 6,50 $**, mais les
journaux sont à risque. La récupération à la main se fait donc dans ces ≈ 12 h (la garde du Mac écrit l'ALERTE avec le coût
par jour ; l'orchestrateur la relit), ou Amir recharge le crédit.

## 5. Ce qui saute, sans arrêter la séance
- Un passage refusé par le temps : la mesure s'arrête, écrite (« temps »), le tableau et la fermeture suivent.
- Un passage ambigu en recherche : rejoué une fois ; deux fois ambigu au même débit : la recherche s'arrête et
  l'A/B/B/A part au plus haut tenu (615 si aucun).
- Un balayage interrompu (pilote relancé, verrou de la carte) : les passages écrits sont relus, la suite repart du suivant
  (`plafond_epingle_passage` dans `resultats.jsonl`) ; rien n'est rejoué.
- Ni qualité (aucun robot), ni SGLang, ni 4 bits, ni A/B/B/A du balayage ordinaire (`X30_ABAB_MAX=0`).

## 6. Les commandes exactes (orchestrateur, sur le Mac, zsh ou bash)
```
python3 pod/louer_vast.py --seance x30 --plafond-seance 6.5 --plafond 1.61 --budget-min-min 181 --credit-min 6.5 --sans-robots --exclure-machines 154066 --nom plafond-epinglage-$(date +%Y%m%d-%H%M)
# elle imprime « vast <id> root@<ip> <port> », la réserve, le crédit lu, « … min de location au plus » (≥ 181), « --location <fichier> »
VARS_EN_PLUS="SANS_SGLANG=1 SANS_VENV_LC=1 AUTO_QUALITE=0 X30_ABAB_MAX=0 AUTO_SCRIPT=pod/atelier/plafond-epinglage.sh AUTO_APRES_MIN=1" \
  bash pod/x30-26b-mac.sh --nom <nom> --cle ~/.ssh/runpod_ed25519 --location <fichier> &
L=<fichier> ; sm() { bash pod/atelier/sur-machine.sh --location "$L" "$@"; }   # une fonction : zsh ne découpe pas « $SM »
sm -- 'bash pod/atelier/plafond-epinglage.sh'      # la recherche, l'A/B/B/A, le tableau, puis la fermeture de l'atelier
sm --attendre 30 -- '$VTAU/bin/python pod/atelier/balayer.py etat'
sm --fin seance/seance.log                         # « PLAFOND ÉPINGLÉ : tenu …, A/B/B/A à … : … »
```
Le pilote automatique (Mac muet 1 min après l'ouverture) lance la même commande (`AUTO_SCRIPT`) ; une seconde commande
pendant qu'il tourne ne relance rien (le verrou de la carte). Le verdict : `seance/resume.txt` (partie « PLAFOND ÉPINGLÉ »)
et la ligne « plafond_epingle » de `seance/atelier/resultats.jsonl`.

## 7. Avant de louer
- La suite complète verte (`charge/tests/test_*.py`) et les deux répétitions à sec, une à la fois :
  `/bin/bash pod/x30-26b-a-sec.sh` et `X30_A_SEC_PLAFOND=1 /bin/bash pod/x30-26b-a-sec.sh` (la vraie grille parcourue,
  débits × 0,1, par le lanceur réel et le pilote automatique ; le crochet de la jonction imité par le faux agent au format
  du vrai : les contrôles stricts sont joués à chaque passage).
- La relecture de Sol « louable » (`banc/relecture-plafond-epinglage-sol-21-11.md`).
- Le crédit Vast ≥ 6,50 $ (relu aussi par louer_vast.py, --credit-min) ; le oui écrit d'Amir.

## 8. Ce qui reste hypothèse
1. **Le plafond épinglé est au-dessus de 615** : rien ne le dit encore. L'épinglage retire la chute du cache à 615 ; plus
   haut, la carte peut être limitée par le calcul (≈ 620 W à 615 sur 700) ou par le cache lui-même (plus de conversations en
   vol, 511 blocs épinglés sur 16 309, soit 3 %).
2. **Un passage de 150 à 300 s juge mal un débit au bord** : à 707 sans épinglage, le verdict était un tirage ; avec
   l'épinglage, on suppose la falaise retirée, donc un verdict plus stable. L'A/B/B/A le vérifie au palier D seulement.
3. **La machine** : sans témoin, une H100 plus lente ou plus rapide que celle du 21/11 décale le plafond ; les deux bras
   sont mesurés sur la même, ce qui garde la comparaison.
4. **Les durées** : passages de 25 min et ouverture de 26 min, mesurés une fois (21/11) ; une ouverture au-delà de 37 min
   avec une location de 181 min coupe B2 (indécis, temps).
5. **L'offre** : une H100 à ≤ 1,607 $/h au trafic gratuit, tenue 10 h (la dernière : 1,5933 $/h, hôte 154060) ; sinon rien
   ne se loue.
6. **La répétition à sec** ne prouve que l'enchaînement et les contrôles : le crochet y est imité, pas le vrai (le vrai a
   tenu sur la carte le 21/11, cinq passages contrôlés sur cinq).
