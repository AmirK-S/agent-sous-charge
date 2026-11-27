# Une séance sur le pod, dans l'ordre, et le test à blanc sur un pod CPU

> Écrit par E2 le 08/11, **non joué sur une machine louée**. Les outils sont testés à sec sur le Mac (`python -m unittest charge.tests.test_pod`). Rien ici ne loue : chaque location passe par la page de dépense et l'accord prévus dans `CLAUDE.md`.

## A. Test à blanc de la minuterie (orchestrateur, quelques centimes)

### Chez Vast.ai (premier choix de l'essai H100)
Ce que dit la documentation de Vast (relu le 08/11) : chaque instance reçoit `CONTAINER_ID` et `CONTAINER_API_KEY`, une clé propre à l'instance qui peut l'arrêter ou la détruire ([variables de l'instance](https://docs.vast.ai/documentation/instances/docker-environment)) ; la destruction est `DELETE https://console.vast.ai/api/v0/instances/{id}` avec `Authorization: Bearer <clé>`, réponse `{"success": true, …}` ([API](https://docs.vast.ai/api-reference/instances/destroy-instance)), ou `vastai destroy instance <id>` ([CLI](https://docs.vast.ai/cli/reference/destroy-instance)) ; un simple arrêt laisse le stockage facturé ([FAQ](https://docs.vast.ai/guides/reference/faq/instances)). La minuterie reconnaît Vast toute seule et détruit.
1. Louer l'instance la moins chère (quelques centimes de l'heure), avec ce dépôt dedans.
2. Vérifier les noms seulement : `tr '\0' '\n' < /proc/1/environ | grep -E '^(CONTAINER_ID|CONTAINER_API_KEY)=' | cut -d= -f1` et la même chose dans la session SSH (`env`). Le script de séance reprend ces variables au processus 1 si la session SSH ne les a pas.
3. `DUREE_MAX_MIN=6 INACTIVITE_MIN=3 PERIODE_S=10 VLLM_URL=http://127.0.0.1:9 setsid nohup bash charge/pod/minuterie.sh >/workspace/minuterie.log 2>&1 &`, fermer la session, ne plus rien faire depuis le Mac.
4. Au bout de 5 minutes, vérifier depuis le Mac (lecture seule, `GET /api/v0/instances/`) que l'instance n'est plus dans la liste.

### Chez Runpod (secours)
But : prouver, avant la première H100, que la minuterie supprime le pod **toute seule**, sans le Mac.
1. Louer le pod CPU le moins cher de Runpod (Community), avec ce dépôt copié dedans.
2. Vérifier ce que Runpod met dans le pod : `env | grep -E '^RUNPOD_(POD_ID|API_KEY)=' | cut -d= -f1` (les noms seulement, jamais les valeurs) et `command -v runpodctl`.
3. Lancer la minuterie avec des durées courtes, détachée de la session :
   `DUREE_MAX_MIN=6 INACTIVITE_MIN=3 PERIODE_S=10 VLLM_URL=http://127.0.0.1:9 setsid nohup bash charge/pod/minuterie.sh >/workspace/minuterie.log 2>&1 &`
   (le port 9 ne répond pas : aucune requête, donc l'inactivité joue au bout de 3 minutes).
4. **Fermer la session SSH et ne plus rien faire depuis le Mac.**
5. Au bout de 5 minutes, vérifier depuis le Mac par l'API (lecture seule) que le pod n'existe plus.
6. Ce que le test tranche : la clé que Runpod place dans le pod peut-elle **supprimer** le pod (`runpodctl remove pod`) ? Si non (seulement l'arrêter), la minuterie l'écrit dans son journal ; il faudra alors un secret Runpod saisi par Amir, avec le seul droit de supprimer ses pods. À noter dans le ticket.

**Joué le 08/11 (E2), réussi.** Pod CPU Community `v2wlani694gv05` (cpu3c, 2 vCPU, 5 Go, image `runpod/base:2.0.0-ubuntu2404`, 0,06 $/h), créé à 21 h 34 min 14 s par l'API REST (le client Python par défaut est refusé par Cloudflare, code 1010 : passer par `curl`). Dans le pod : la session SSH n'a **aucune** variable `RUNPOD_*` ; le processus 1 a `RUNPOD_POD_ID`, `RUNPOD_API_KEY`, `RUNPOD_CPU_COUNT`, `RUNPOD_MEM_GB`, `RUNPOD_DC_ID`, `RUNPOD_PUBLIC_IP`, `RUNPOD_TCP_PORT_22`, entre autres ; `runpodctl` est là (`/usr/bin/runpodctl`), sans fichier de configuration. La minuterie de `master` a repris les identifiants au processus 1 (« loueur runpod, machine v2wlani694gv05 »), a été lancée à 21 h 38 min 43 s, session fermée ; le pod a disparu entre 21 h 41 min 43 s (échéance des 3 minutes sans requête) et 21 h 42 min 04 s (`GET /v1/pods/<id>` : 404, « pod not found » ; liste du compte vide), sept minutes avant le filet du Mac. Coût réel : 0,0049 $ (solde 17,6933 → 17,6883 $). Ce qu'on n'a pas pu lire : la dernière ligne du journal de la minuterie, sur le disque du pod (donc la méthode qui a supprimé : `runpodctl` ou l'API REST). Corrigé dans `pod/essai-h100.sh` : le journal va dans le dossier de la séance, copié toutes les 5 minutes.

## B. Séance sur la H100 (dans l'ordre ; on s'arrête à la première étape qui échoue)

Pour l'essai rapide, tout ceci est joué par **une seule commande depuis le Mac** : `bash pod/essai-h100-mac.sh --loueur vast --id <id> --hote root@<ip> --port-ssh <port>` (qui lance `pod/essai-h100.sh` sur la machine, copie toutes les 5 minutes, fait la copie finale vérifiée, puis détruit la machine et vérifie qu'elle n'existe plus). Répétition à sec : `bash pod/essai-h100-a-sec.sh`. La liste ci-dessous reste le détail de ce que fait le script.

1. **Manifeste** : `python charge/pod/manifeste.py --sortie /workspace/seance/manifeste.json`. Code non nul : supprimer le pod, en louer un autre.
2. **Minuterie** : `DUREE_MAX_MIN=<durée écrite dans la page de dépense> setsid nohup bash charge/pod/minuterie.sh >/workspace/minuterie.log 2>&1 &`. Pendant le téléchargement du modèle, le script d'installation touche `/workspace/activite` chaque minute.
3. **Service** : `vllm serve` avec les arguments épinglés, dont `--enable-prompt-tokens-details` (sans lui, les tokens servis par le cache ne remontent pas au client) et, pour les 5 % de traces, `--otlp-traces-endpoint`.
4. **Contrôle de santé de la machine** : 3 minutes de `vllm bench serve` sur le profil fixe, à ± 5 % de la référence (I15). [À MESURER : la référence se fixe à la première séance.]
5. **Copie** depuis le Mac, toutes les 5 minutes, pendant toute la séance : `python charge/pod/copier.py --hote root@<ip> --port-ssh <port> --source /workspace/seance --nom <séance>`.
6. **Dérive du robot** : `python -m charge.derive` (10 témoins).
7. **Palier zéro** (2 conversations à la fois, tour p95 < 10 s) puis les paliers, en lançant le générateur avec ses cœurs réservés : `bash charge/pod/lancer-generateur.sh --paliers … --sortie /workspace/seance/…`. Tableau de bord : `python -m charge.tableau /workspace/seance/… --port 8200`, vu du Mac par `ssh -L 8200:localhost:8200`.
8. **Analyse** sur le pod : `python -m charge.analyse /workspace/seance/…/journal.jsonl`.
9. **Fin** : copie finale vérifiée (`copier.py … --final`, code 0), puis seulement suppression du pod, puis vérification par l'API qu'il n'existe plus.
