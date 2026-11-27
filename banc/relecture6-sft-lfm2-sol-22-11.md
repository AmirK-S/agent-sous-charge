**Bloquants : aucun identifié pour l’image prévue.** Chemins et `PYTHONPATH` cohérents ; attente bornée ; `c=0` défini ; `ko` quitte seulement le sous-shell ; fermeture atteignable après refus du SFT.

**Non bloquants :**

- `charge/sft_lfm2.py:26`, `pod/atelier/sft-lfm2.sh:130` : l’import global de `lzma` rend le repli incomplet si le Python de τ³ en est dépourvu : décompression possible par python3, puis échec du contrôle SHA par `py`. Le Python géré prévu convient ; pour couvrir réellement ce cas, importer `lzma` seulement dans les fonctions de compression.
- `pod/atelier/installer.sh:209` : autre appel absent de l’installation déclarée : `numactl -H`. Diagnostic seulement, sans arrêt du SFT. Ajouter une garde `command -v numactl` et l’inclure dans le contrôle des binaires.
- `pod/page-depense-sft-lfm2.md:52` : **11,19 / 240 / 9,7 sont cohérents** avec le § 3 et `louer_vast.py` ; crédit Vast maximal prévu : 11,19 − 1,50 = **9,69 $**. Présenter toutefois **3,15 $ comme estimation dépendant de l’offre**.
- `pod/page-depense-sft-lfm2.md:54` : **227 min est un scénario lent, pas une borne** : attente autorisée de 30 min et fermeture de l’atelier 5 min avant `fin_seance`. Préciser que 240 min peut réduire l’entraînement et la vitesse.

Vérifications : quatre tests statiques ciblés, syntaxe Bash et `git diff --check` passent. Pas d’exécution dans l’image GPU.

louable