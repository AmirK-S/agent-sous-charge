**Le brouillon n’est pas prêt à guider une comparaison fiable.** Lecture seule respectée, aucune clé consultée.

**P0, bloquants**

- **Trafic et ordre (§ 2).** Une tranche différente par essai confond difficulté du trafic et gain du réglage. Même trafic, arrivées et graines pour chaque paire ; tranche neuve entre paires. `balayer.py` le fait déjà pour A/B/A/B. Alterner aussi A/B puis B/A : A/B/A/B favorise systématiquement une position.
- **Chaleur et cache.** Redémarrer vLLM ne refroidit pas la carte. Imposer une température et des fréquences stabilisées avant mesure, avec chauffe identique. Vider aussi le cache hôte, puis appliquer la même chauffe du cache. Ne pas rejeter automatiquement `SW Power Cap`, limitation normale possible ; distinguer chaleur, frein matériel et plafond électrique identique. [NVIDIA](https://docs.nvidia.com/deploy/nvidia-smi/)
- **Identité insuffisante.** `empreinte_modele()` utilise noms et tailles des poids, pas leur contenu. Ajouter SHA-256 des poids, adaptateur, assistant MTP, tokenizer, gabarit, trafic, modifications locales, dépendances et pilote. Deux fichiers différents peuvent actuellement partager l’identité.
- **Qualité indéfinie.** « Sous la référence » exige une marge chiffrée, des passages appariés et une règle par scénario. Le calme seul ne démontre pas la qualité au débit retenu.

**P1, budgets et faisabilité du § 7**

Les mesures montrent **6 à 10 minutes par démarrage**, puis **4 à 6 minutes par essai**. A/B/A/B coûte donc environ **40 à 64 minutes**. Avec qualité, endurance, témoins et copies, compter environ **trois heures avant un criblage conséquent**. Les 25 minutes de qualité restent à démontrer. L’endurance actuelle mesure 15 minutes, pas 45 à 60.

Chaque ajout est faisable, avec ces conditions :

1. **Vidage :** v0.32.0 fournit `POST /reset_prefix_cache?reset_external=true`, sous `VLLM_SERVER_DEV_MODE=1`. Appeler chaque moteur après drainage, attendre `success=true`, puis chauffer. Vérifié dans le tag local.
2. **Tranches :** ajouter un manifeste du trafic ; une graine différente ne garantit pas des conversations distinctes.
3. **Garde thermique :** échantillonner `nvidia-smi -q -d PERFORMANCE,CLOCK,POWER,TEMPERATURE` pendant l’essai ; traiter les champs indisponibles explicitement.
4. **Témoins :** automatisables dans `balayer.py`, au même débit et avec le même trafic. Définir quelle métrique porte le seuil de 5 %.
5. **Réserve :** échéances absolues incluant redémarrages, drainage, reprise unique et copie ; les estimations actuelles ne suffisent pas.
6. **Arrêt Vast :** `PUT /api/v0/instances/{id}/`, corps `{"state":"stopped"}`, puis vérifier l’état réel. Disque conservé, redémarrage selon disponibilité. [API officielle](https://github.com/vast-ai/vast-python/blob/master/vast.py)
7. **Observabilité :** options KV et spéculatives disponibles ; en streaming, demander `include_usage`. Position MTP et transferts : compteurs `/metrics` selon connecteur. Avant moteur : instrumenter routeur et API. Profils PyTorch/nsys séparés des scores, compatibilité MPS à vérifier sur GPU. Tout cela ne se valide pas sur Mac. [vLLM 0.32](https://docs.vllm.ai/en/v0.32.0/cli/serve/)

**P2, trois améliorations rentables oubliées**

1. Ne pas éliminer un levier uniquement sur tokens/ms : retenir aussi les gains de latence ou de plafond.
2. Séparer séances de criblage et validation finale, avec reprise persistante.
3. Calculer la conservation du disque au tarif réel, sur les Go réservés. Sept jours peuvent dépasser une réinstallation. [Facturation Vast](https://github.com/vast-ai/docs/blob/main/guides/reference/faq/billing.mdx)