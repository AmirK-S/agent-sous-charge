# DAgger de LFM2, location A (27/11) : l'élève collecté, le professeur jamais servi (31B trop lent à télécharger)

Séance `dagger-lfm2-20261127-1126` : instance 62842302, machine 158166 (Washington, 1,787 $/h de carte), louée à 11 h 26,
fermée à la main à 12 h 06, détruite d'elle-même à 12 h 07 après la preuve de copie (vérifié : absente de la liste v1 du
compte). **1,19 $ facturés par Vast** (carte 1,106, disque 0,015, trafic 0,066 : `pod/depense_reelle_vast.py`), **0,09 $ de
robots**, soit **1,28 $**. Crédit Vast relu : 29,89 $. Page `pod/page-depense-dagger-lfm2.md` § 15 (31B après l'élève, disque
82 Go). Archive `~/.cache/agent-sous-charge/seances/dagger-lfm2-20261127-1126.finale/`.

## Ce qui a marché
- Ouverture sans le 26B, LFM2 brut, adaptateur de l'époque 5 revérifié, fusion vérifiée, autotest des contrôles, MCP maxi sondé.
- **Calme de l'élève : 176 passages, 161 réussies au correcteur** (S1 23/24, S2 16/16, S3 8/8, W1 42/48, W2 23/24, W3 49/56),
  tour p95 2,71 s, contrôles prouvés à 0 0. **312 reprises écrites** (`reprises.json` : 137 « décision », 175 « tirage »).
- Mode `DAGGER_31B_APRES_ELEVE=1` : LFM2 effacé, **81 Gio libres pour 75 exigés**, téléchargement lancé.
- Télémétrie : pic de mémoire du conteneur **36 Gio** (64 exigés : B se louera avec 64), disque relevé toutes les 10 s.

## Ce qui a bloqué
- **Le 31B arrivait de Hugging Face à ≈ 6 Mio/s** (deux fichiers de 29 Gio, deux connexions ; 4,6 Gio en 15 min), contre
  ≈ 70 Mio/s pour LFM2 brut sur cette même machine le 26/11. Le client Xet, essayé à part sur la tête MTP (0,9 Gio) : 85 s,
  ≈ 11 Mio/s. Le lien de la machine vers Hugging Face était lent ce jour-là, pas l'outil ; aucune clé Hugging Face n'est
  utilisée (requêtes anonymes, débit plus bas annoncé par la bibliothèque).
- À ce débit, 58 Gio demandaient ≈ 2 h 30 pour une borne de 45 min : **fermeture demandée à 12 h 06** plutôt que 27 min de
  carte payées pour un échec certain. Le professeur n'a jamais été servi ; aucune reprise du 31B.

## Ce que ça change
- La collecte de l'élève et ses 312 reprises sont gardées : **la suite n'a besoin que du professeur** (une location « professeur
  seul » qui part de `reprises.json`, sans LFM2), sur un hôte qui télécharge vite.
- Le débit vers Hugging Face se mesure désormais **avant** de compter dessus : une porte de débit dans les premières minutes
  (refus et fermeture si trop lent), pour ne payer que quelques minutes sur un mauvais lien.
