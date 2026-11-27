# Séance ultime, prédictions du 15/11/2026, ticket E0

Préparation seulement. Aucune location autorisée ni lancée dans ce travail.
Commande future : `python pod/louer_vast.py --seance ultime --enchainer`.
Une H100 80 Go ; `--preferer-hote-entier` activé automatiquement. La fraction
`gpu_frac` de l'offre est transmise et écrite au journal ; inconnue reste inconnue.
Mémoire réelle exigée : hôte 400 Gio ; sinon comparaison refusée.

Plafond **20 $**, disque inclus au prix de l'offre. Réserve : 40 min pour
création, copie et destruction et 0,20 $ pour la qualité. Minuterie en minutes :
`max(0, min(600, floor((20 - 0.20) / prix_h * 60) - 40))`.
À 2,80 $/h : 384 min, coût maximal prévu 19,987 $. Refus sous 120 min.
La réserve suppose création/copie/destruction dans les 40 min ; ce n'est pas une
preuve de facture ni de destruction. Le lanceur Mac conserve les copies et la suppression.
Chaque groupe de quatre passages est admis entier, sinon toute la fin est sautée.
Les estimations ne garantissent pas que le 26B sera joué : il vient en dernier.

## Prédictions écrites avant

Sources : mesures/cumul-h100-12-11.md § 6, banc/analyse-queue-premier-token.md,
banc/plan-26b.md. Témoin cumul : 10,483 s au tour, 2,896 s au premier token ;
priorité normale seule : 9,948 s et 2,298 s. Aucune causalité établie sur un passage.
Hypothèses : morceaux de 1 024 puis 512 tokens, deux prefills partiels dont un long,
peuvent réduire le premier token de 10 à 30 %, mais ralentir le tour de 0 à 15 %.
MTP 2 : −10 à +10 % au tour ; MTP 4 : −10 à +15 %. Aucune garantie sous 2 s.
Combinaison : 197/min peut encore échouer ; 220 puis 240 restent des questions.
Bancs 3/8 et GEMM : aucun gain chiffrable avant réparation ; 15 min au total.
26B deux instances : 370/min devrait rester valide ; 416/min reste incertain,
462 peut s'effondrer. SGLang NEXTN : 0 à +20 % de capacité hypothétique, compatibilité
non acquise ; installation isolée plafonnée à 5 min, sinon saut documenté.
MTP 4 et deux API : gain plausible inférieur au bruit, respectivement ±10 % et 0 à 3 %.

## Méthode et décision

Chaque levier : témoin, levier, témoin, levier sur la même machine, 197/min (31B)
ou 370/min (26B), fenêtre 600 s. Services neufs, même graine 42, mêmes sels 271828,
même enregistrement, mêmes chauffe et vidage. Garder journaux CPU, cache et métriques.
Témoin 31B : cache BF16, f1 32, place mesurée à 0,97, simple, priorité normale,
hôte 400 Gio, MTP 3. Aucun natif privé. Réserves budget/cache des reprises : sautées
faute d'option vLLM 0.32 validée, aucune assimilation à la concurrence des prefills.
Moyennes témoins/leviers, écart type des deux différences et IC95 Student à 1 degré
de liberté publiés, sans pseudo-réplication des appels. IC très fragile à deux paires ;
aucune conclusion entre machines. Garder un levier seulement si tous les paliers
sont valides et les deux IC des latences sont strictement négatifs. Meilleur : plus
petit TTFT moyen parmi les candidats ainsi retenus. Combinaison rejouée séparément.
Limite 31B : 197, 220, 240, arrêt au premier refus, qualité 90 au calme.
26B : comparaison SGLang si possible, MTP 4, deux API puis meilleur jusqu'au refus.
Famille 2 séparée : qualité historique 297/360, pas de remplacement du 31B.
SGLang garde ses logs et sa liste de paquets ; échec de cache hybride, gabarit,
rejeu ou métriques rend la comparaison inexploitable, sans gain crédité.

- [x] tests et répétition relancés par l'orchestrateur (186 et 172 tests verts ; répétition à sec complète et coupée réussie, /tmp/agent-ultime-20261115-175004)
- [x] réseau vérifié juste avant de louer (crédit Vast 63,47 $ ; aucune instance ; Mac sur secteur ; réseau OK)
