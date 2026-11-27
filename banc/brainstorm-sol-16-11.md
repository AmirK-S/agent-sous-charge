# Brainstorm de Sol (gpt-6.1-sol, par Codex en lecture seule), 16/11/2026 au soir

> Demandé par Amir (« demande à Fable et à Sol en parallèle… même des méthodes un peu plus ésotériques »). Brief commun : `banc/brainstorm-brief-16-11.md`. Texte rendu tel quel.

**Je viserais 40 000 clients/h avec un agent hybride spécialisé : Gemma comprend le client, du code exécute la procédure bancaire.** Fourchette de recherche : **30 000–55 000/h**, sous réserve de qualité et de délais. Ce n’est ni une mesure, ni une borne physique ; le meilleur résultat conforme reste environ **10 500/h**.

Le saut au-delà du plan actuel consiste à **retirer des décisions et des appels au modèle**, plutôt qu’à seulement mieux lui rappeler les règles. Le 26B échoue surtout sur l’application des procédures : c’est précisément ce qu’un contrôleur déterministe peut prendre en charge.

**Les chiffres qui commandent le raisonnement**

- Le 31B consomme environ **6,6 × 241 = 1 591 tokens neufs** et **6,6 × 51 = 337 tokens générés** par conversation.
- À 10 495/h, cela représente environ **4 640 tokens neufs/s**, cohérent avec les 5 000–5 700 observés selon les fenêtres et compteurs.
- Passer de 6,6 à 4,5 appels donnerait un facteur maximal **×1,47**, si le travail par appel restait comparable. Il faut supprimer des étapes internes, jamais les échanges obligatoires avec le client.
- Supprimer les 5 578 tokens du préfixe partagé ne supprime pas autant de préremplissage : ils sont déjà cachés. Cela peut surtout réduire le coût de l’attention.
- Les **22 200/h du double 26B** sont un rejeu hors règle de qualité. Une correction qui ajoute lectures et nouvelles tentatives peut réduire ce débit.

Dans les tableaux, les gains sont **des hypothèses personnelles face au témoin pertinent**, sans addition automatique. Les coûts couvrent une première mesure GPU et quelques contrôles qualité ; développement, téléchargement et campagne officielle viennent en plus.

**Priorité A : changer le travail effectué**

| Rang et idée | Mécanisme en deux phrases | Gain plausible et justification | Qualité, coût, faisabilité, légitimité |
|---|---|---|---|
| **1. Automate réglementaire** | Le modèle extrait intention, faits et ambiguïtés. Un contrôleur impose identité, lectures, consentement, refus, transfert et ordre des écritures. | **×1,3–2** si 6,6 appels deviennent 3,5–5 ; potentiel principal de récupération qualité. | Risque : mauvaise interprétation initiale. **3–5 $** ; Python autour des 17 MCP, tout moteur ; **légitime comme nouvelle architecture annoncée**. |
| **2. Réponses déterministes** | Le code présente listes, confirmations, références et dates à partir des résultats réels des outils. Le modèle intervient pour comprendre les réponses libres et traiter les ambiguïtés. | **+15–40 %** si 1–2 appels deviennent inutiles : 6,6/5,6 à 6,6/4,6. | Préserver informations dues et consentement. **2–4 $** ; tout moteur ; légitime, avec l’astérisque prévu si les générations baissent de plus de 20 %. |
| **3. Plan d’exécution des outils** | Le contrôleur construit un graphe de lectures indépendantes et d’actions conditionnelles. Il exécute les 17 outils existants sans retour au modèle entre chaque résultat mécanique. | **+10–35 %**, selon les appels évités ; chevaucher trois lectures économise aussi jusqu’à **600 ms**, avec délai de 300 ms chacune. | Aucune écriture anticipée ni lecture non autorisée. **2–4 $** ; orchestration CPU ; légitime si délais et traces des outils restent inchangés. |
| **4. État métier typé** | Conserver faits, provenance, corrections et consentements dans une structure explicite. Transmettre au modèle cet état et le dernier message plutôt qu’un historique intégral ou un résumé libre. | **−10 à +30 %** ; viser 241→170 tokens neufs donnerait au maximum **×1,42** sur le seul préremplissage. | Réécrire l’état peut casser le cache ; ne perdre aucune nuance client. **3–6 $** ; tout moteur ; légitime avec journal complet conservé. |
| **5. Règlement spécialisé par étape** | Garder les invariants communs et fournir seulement les branches pertinentes. Le routage repose sur la conversation observée, avec retour au règlement complet en cas d’ambiguïté. | **0–20 %**, surtout attention ; aucun facteur ×5 puisque le préfixe est déjà caché. | Fraude et contestation commencent parfois pareil : routage prématuré dangereux. **3–5 $** ; préfixes spécialisés possibles ; légitime, nouveaux contrôles de cache nécessaires. |
| **6. Vérification des omissions** | Déclencher le 31B sur état incomplet, refus d’outil, changement d’intention ou clôture suspecte. Vérifier seulement les écritures manquerait les lectures, attentes et transferts jamais proposés. | **Gain direct négatif**, mais pourrait rendre conforme un système vers **15–20 k/h** ; hypothèse très incertaine. | **5–8 $** ; une copie 26B + une 31B, cache à redimensionner. Légitime si tout tourne sur la H100 et si le coût du vérificateur est compté. |

Le graphe d’exécution est une approche documentée par [LLMCompiler](https://arxiv.org/abs/2312.04511), mais ses gains publiés ne se transposent pas directement ici. **L’automate va plus loin que `calcule` actuel** : aujourd’hui, les outils calculent des faits, mais le modèle continue à choisir toutes les étapes.

Deux corrections au plan actuel : « réessayer après refus » doit distinguer **argument invalide, précondition manquante et interdiction définitive**. Et transférer tout W1 au 31B ne suffit pas : les 19 réussites nettes récupérables laisseraient encore cinq réussites à retrouver pour atteindre 321/360 sur ce développement.

**Priorité B : exploiter mieux la carte et son hôte**

| Rang et idée | Mécanisme en deux phrases | Gain plausible et justification | Qualité, coût, faisabilité, légitimité |
|---|---|---|---|
| **7. Un moteur 26B mieux alimenté** | Séparer serveur HTTP, tokenisation et orchestration du processus moteur, puis recouvrir travail CPU et GPU. Comparer une instance ainsi alimentée aux deux instances actuelles. | **0–25 %** : le 26B a déjà buté sur le CPU ; deux copies ne sont peut-être qu’un contournement. | **3,6–7,2 $** ; SGLang candidat, fidélité à revalider ; légitime. Mesurer CPU/NUMA et temps morts GPU avant migration. |
| **8. Ordonnancement par échéance** | Donner priorité aux reprises proches de leur délai et borner les gros préremplissages. Former les lots sans affamer les nouveaux clients. | **0–10 % de capacité conforme**, principalement sur p99 ; pas forcément davantage de calcul utile/s. | **2–4 $** ; réglages puis éventuel fork vLLM/SGLang. Légitime si chaque arrivée reste comptée, refus et abandons compris. |
| **9. Attention partagée exacte** | Charger une fois les blocs communs pour plusieurs requêtes et combiner exactement attention commune et privée. Ne déclencher ce chemin qu’aux tailles de lots rentables. | **0–8 % ici** ; votre cascade perd déjà à 32 requêtes, régime fréquent de la finale. | **4–10 $**, développement important ; port Gemma hybride/MTP requis. Légitime ; attendre pour former un lot peut dégrader p99. |
| **10. Spéculation adaptative** | Choisir dynamiquement MTP, suffixes déjà rencontrés ou absence de spéculation selon charge et acceptation. Faire vérifier toutes les propositions par le modèle cible. | **0–12 %** ; si le décodage occupait 30 % du temps, le diviser par deux plafonnerait le gain global à **18 %**. | **3–7 $** ; intégration à vérifier en 0.32, NEXTN côté SGLang. Légitime seulement avec vérification exacte et contrôle des désaccords. |
| **11. Poids quatre bits sélectifs** | Réduire surtout les poids qui occupent la mémoire et conserver les couches sensibles plus précises. Utiliser éventuellement la place gagnée pour le vérificateur ou le cache. | **0–15 % direct**, régression possible ; quatre bits ne signifie pas deux fois plus rapide sur H100. | **4–10 $**, plus qualité ; support Gemma/MoE exact à vérifier. Légitime ; **deux 26B + un 31B FP8 représentent déjà ≈83 Go de poids**, avant caches. |
| **12. Cache KV compressé avec lecture fusionnée** | Compresser le cache et déquantifier dans le noyau d’attention pour économiser des transferts mémoire. Préserver davantage de précision sur les éléments sensibles si nécessaire. | **0–15 %**, éventuellement négatif ; cache peu rempli n’exclut pas une limite de bande passante. | **7–18 $** ; intégration expérimentale Gemma hybride/MTP. Légitime mais risque numérique ; le FP8 KV ordinaire a déjà perdu 13 %. |
| **13. Noyaux spécialisés et cache hôte** | Profiler la finale, puis fusionner uniquement les opérations et copies réellement dominantes. Régler placement NUMA, mémoire épinglée et recouvrement sans déplacer inutilement le préfixe chaud. | **+5–20 %** pour un ensemble réussi ; si un poste de 33 % accélère ×2, le total ne gagne que **20 %**. | **7–18 $**, jours de développement possibles ; fork spécifique. Faible risque métier, risque de bogue élevé ; légitime, peu rentable avec le budget restant. |

Sources techniques : [recette officielle SGLang Gemma 4/NEXTN](https://github.com/sgl-project/sglang/blob/main/docs/cookbook/autoregressive/Google/Gemma4.mdx), [Hydragen](https://github.com/ScalingIntelligence/hydragen), [TurboQuant](https://arxiv.org/abs/2504.19874). Elles établissent des mécanismes, **pas leur disponibilité combinée dans votre vLLM 0.32**, ni les gains estimés ci-dessus.

**Priorité C : recherche ambitieuse, rarement compatible avec les 25–45 $**

| Rang et idée | Mécanisme en deux phrases | Gain plausible et justification | Qualité, coût, faisabilité, légitimité |
|---|---|---|---|
| **14. Distillation des décisions** | Faire corriger les états effectivement visités par le 26B, y compris ses erreurs, plutôt que copier seulement les bonnes conversations du 31B. Entraîner un adaptateur sur prochaine action, préconditions et abstention, puis le fusionner. | **0 % de vitesse direct** ; objectif : rendre utilisables les **22 k/h**, puis réduire les appels superflus. | **9–27 $ GPU**, enseignant et préparation en plus ; entraînement hors moteur. Légitime sur développement indépendant ; récupération de 24 succès nets non garantie. |
| **15. Petit Gemma extracteur + automate** | Un modèle plus petit extrait uniquement les informations que le code ne sait pas lire. L’automate assure procédure et réponses déterministes, avec recours ciblé au grand modèle. | **×2–5 sur le travail GPU** envisageable, sans garantie équivalente sur les clients/h. | **10–30 $ au moins**, données et développement supplémentaires ; nouvelle qualification. Légitime comme système spécialisé, pas comme performance du seul 26B. |
| **16. Élagage des experts** | Retirer des experts rarement utiles réduit d’abord la mémoire, sans supprimer les huit experts actifs par token. Passer ensuite de huit à quatre experts actifs exige un réentraînement réparateur. | Experts stockés : **0–15 %** ; experts actifs : **+20–50 % global** hypothétique, pas ×2 automatique. | **18–54 $ minimum** pour la seconde piste ; moteur/checkpoint à adapter. Très haut risque qualité ; légitime mais hors budget raisonnable. |
| **17. Préremplissage approximatif** | Un petit modèle sélectionne les tokens du contexte à conserver. Le grand modèle travaille ensuite sur cette information réduite, sans garantie de retrouver les éléments supprimés. | **0–10 % ici**, parfois négatif : seuls 241 tokens par appel sont actuellement neufs. | **≥7 $**, intégration ; [SpecPrefill](https://arxiv.org/abs/2502.02789). Légitime déclaré, mais mauvais pari pour des exceptions réglementaires. |

La [distillation de tâches spécialisées](https://arxiv.org/abs/2305.02301) soutient la démarche, sans prouver qu’elle réparera Gemma bancaire. Je classerais **la distillation avant l’élagage**, et l’automate avant les deux : vos pertes ressemblent davantage à des obligations oubliées qu’à un manque de calcul arithmétique.

**Ce qui pourrait fabriquer un faux homerun**

- **Qualité :** 331→321/360 passe la règle descriptive du développement ; avec 333/360, il faudrait 323. Ce ne sont pas les mêmes ensembles. La marge observée ne prouve pas statistiquement une perte réelle inférieure à trois points.
- **Test :** exploiter les pertes de développement est permis ; régler prompt, routeur ou entraînement sur le test transforme celui-ci en développement. Une nouvelle architecture doit avoir une confirmation indépendante.
- **Trafic :** un agent qui saute des lectures paraît rapide. Il faut ses conversations naturelles, la réussite sous charge, les fautes graves, les six scénarios et tous les abandons.
- **Premier token :** le code peut compter un fragment d’appel d’outil, même un identifiant. Publier aussi le délai avant réponse utile ; aucun message de remplissage pour gagner artificiellement les deux secondes.
- **Cache et outils :** jamais de réponse mémorisée par tâche, accès à `solution`, suppression du délai de 300 ms ou écriture spéculative. Un automate déduit du règlement est légitime ; un automate déduit des corrigés serait de la triche.
- **Présentation :** annoncer « agent hybride sur une H100 avec CPU et mémoire hôte », et Banque Aubépine, pas une performance générale sur la banque ou sur le banc original τ³. Le protocole 31B exclut actuellement les MoE : cette suite constitue une nouvelle famille d’expérience.

**Le montage « plafond théorique » que je viserais**

Gemma 26B pour compréhension et ambiguïtés ; automate réglementaire auditable ; lectures groupées ; confirmations déterministes ; état métier typé ; une ou deux instances selon le profil CPU ; MTP adaptatif. Le 31B resterait un recours rare, seulement si son coût partagé tient effectivement en mémoire et en latence.

Mon pari central serait **40 000 clients/h**, soit environ **×29 contre 1 382/h**. Calcul conditionnel : si la capacité de calcul observée du double 26B reste applicable et que le travail neuf descend de **1 591 à 900 tokens/dossier**, alors **22 200 × 1 591/900 ≈ 39 200/h** ; génération, CPU, outils et p99 peuvent rabattre ce résultat. **30–55 k/h est une cible de recherche, pas une borne physique démontrée.**

**Les trois premières expériences à lancer**

1. **Contrôleur minimal + confirmations déterministes**, sur les branches qui expliquent les pertes : lectures obligatoires, refus, consentement, transfert et clôture. Comparaison appariée sur 360 conversations de développement, traces complètes, puis mesure des appels et tokens : **3–5 $** ; arrêter si la qualité ne rejoint pas la marge.
2. **Rejeu des nouvelles trajectoires + profil CPU/GPU**, puis conversations naturelles : comparer ce candidat au 26B `allégé + rigueur`, avec budgets moteur identiques. Tester d’abord le travail évité et l’alimentation CPU, avant SGLang ou des noyaux : **2–4 $** pour un essai ciblé.
3. **Geler uniquement le gagnant et confirmer sur deux hôtes**, avec deux débits encadrant la limite, qualité et robots en direct. Réserver **20–30 $** : à 30 k/h, un palier coûte déjà environ **4,9 $** en robots et GPU, avant démarrages et reprises ; à 25 $ restants, il faudra réduire l’exploration pour préserver cette preuve.