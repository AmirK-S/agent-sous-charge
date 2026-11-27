"""Le routeur de la séance « folie 2 » : plusieurs instances de vLLM sur la même carte (le 26B est borné par le CPU du
cœur du moteur, un processus Python par instance : mesures/folie-h100-11-11.md, § 3), et une conversation qui reste
toujours sur la même instance, pour que son cache de préfixe lui serve.

- POST /v1/completions et /v1/chat/completions : l'instance se choisit par l'en-tête `X-Conversation` (posé par le rejeu
  sans robots, charge/moteur.py), sinon par le début du prompt (le préfixe commun et le sel du client : PREFIXE tokens de
  plus que le préfixe) ; le flux est rendu tel quel, morceau par morceau ;
- GET /metrics : les métriques des instances réunies (compteurs et histogrammes additionnés ; les taux d'occupation,
  « _perc », en moyenne), pour la sonde de charge.moteur, qui lit un seul serveur ;
- GET /health (toutes les instances), /v1/models et POST /tokenize (la première) ;
- GET /routeur : combien de requêtes et de conversations par instance ; avec `--mesures` (séance de clôture, désactivé
  par défaut : la campagne v9 sert le routeur sans), les temps vus par le routeur pour chaque instance (sommes et
  nombres : de la réception à l'en-tête de l'instance, au premier morceau, à la fin), pour séparer, dans un tour, ce
  qui revient au routeur (client − routeur) de ce qui revient au frontal d'API et au moteur (routeur − vLLM) ; et, toujours,
  les erreurs vers chaque instance par type (« erreurs »).

Plusieurs processus (`--processus N`, 21/11 : un seul processus plafonnait à 100 % d'un cœur vers 95 à 100 appels/s,
mesures/lfm2-instances-21-11.md § 4.4) : un superviseur lance N processus uvicorn sur le même port (et les relance s'ils
meurent) ; sous Linux, une prise SO_REUSEPORT par processus, le noyau répartit les connexions (« reuseport ») ; ailleurs,
une prise commune (« commun » : macOS donne tout à une seule prise SO_REUSEPORT). Le choix de l'instance est sans état (un
hachage) : le même dans chaque processus. Chaque processus envoie ses compteurs cumulés au superviseur chaque seconde
(période nominale) et les donne aux autres par une prise Unix privée ; le superviseur (`Registre`) garde le dernier
instantané de chaque processus, vivant ou mort (un mort garde ses comptes jusqu'à son dernier envoi), et la réunion des
conversations distinctes (chaque processus renvoie ses neuves jusqu'à l'accusé). GET /routeur, servi par n'importe
lequel, rend la somme ; en plus : « processus » (vivants, morts, en retard, partage, ancienneté du dernier envoi des
morts), « incomplet » et « requetes_par_processus ». Les traces : un
fichier commun, une ligne par écriture en mode ajout, un identifiant qui porte le pid. `--processus 1` (défaut) : un seul
processus, comme avant.

Connexions vers les instances (21/11 : les 27 erreurs d'agent de l'essai LFM2 étaient des `httpx.ReadError` à l'envoi,
§ 4.5) : vLLM referme une connexion inactive après 5 s (`VLLM_HTTP_TIMEOUT_KEEP_ALIVE`), httpx la gardait aussi 5 s ; le
routeur la réutilisait au moment où vLLM la refermait. Le routeur n'en garde plus une inactive que `--expiration-s`
(2 s par défaut), bien en deçà ; et une connexion qui ne s'établit pas (ConnectError, ConnectTimeout : rien n'est parti)
est retentée une fois. Aucune autre erreur n'est retentée : une requête peut-être reçue par vLLM n'est jamais renvoyée.

Ajouts du 22/11 (mesures/routeur-local-22-11.md) : `--mesures` donne aussi « boucle_par_processus » (le retard des réveils
d'une sonde de 50 ms dans chaque processus : l'attente d'un événement prêt avant que la boucle le prenne) ; les clients
bloqués : un corps de requête qui n'arrive pas en entier en `--lecture-s` (60 s) reçoit 408 et la connexion est fermée,
et `H11Borne` (le protocole HTTP d'uvicorn, deux délais de plus) ferme une connexion neuve restée muette après
`--inactif-client-s` (120 s, le réglage d'avant) et une requête dont l'en-tête n'est pas fini après `--lecture-s` ; avant, ces
deux connexions restaient ouvertes tant que le client les tenait.

  python -m charge.routeur --port 8000 --amont http://127.0.0.1:8001,http://127.0.0.1:8002 [--processus 4]
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import contextlib
import hashlib
import json
import os
import shutil
import tempfile
import threading
import time

PREFIXE_DEFAUT = 5_600   # au-delà du préfixe commun (5 578 tokens) et des 7 chiffres du sel
EXPIRATION_DEFAUT_S = 2.0   # une connexion inactive vers une instance ; vLLM la referme à 5 s (VLLM_HTTP_TIMEOUT_KEEP_ALIVE)
LECTURE_DEFAUT_S = 60.0   # le corps d'une requête doit arriver en entier dans ce délai (22/11 : sinon 408, connexion fermée)
INACTIF_CLIENT_DEFAUT_S = 120   # une connexion cliente sans requête en cours est fermée après (uvicorn : timeout_keep_alive)
PAS_BOUCLE_S = 0.05   # la sonde de la boucle (--mesures) : un réveil toutes les 50 ms
TRANCHES_BOUCLE_S = (0.001, 0.005, 0.02, 0.1)   # bornes hautes des tranches de retard de la boucle (dernière : au-delà)
ENV_CONFIG = "ROUTEUR_CONFIG"   # la configuration des processus (--processus N > 1), en JSON
ENV_PARTAGE = "ROUTEUR_PARTAGE"   # reuseport ou commun (dit dans /routeur)


def instance_de(entetes: dict, corps: dict, n: int, prefixe: int = PREFIXE_DEFAUT) -> int:
    """L'instance d'une requête : la conversation si l'en-tête la donne, sinon le début du prompt."""
    cle = entetes.get("x-conversation")
    if not cle:
        p = corps.get("prompt")
        m = corps.get("messages")
        if isinstance(p, list):
            cle = ",".join(map(str, p[:prefixe]))
        elif isinstance(m, list) and m:
            # Robots en direct (campagne v9) : le premier message, le système, porte le bloc session, unique par
            # conversation, et ne change pas d'un appel à l'autre. Avant le 17/11, la clé était les 20 000 premiers
            # caractères de toute la liste : le système en fait environ 14 500, donc la suite de la conversation y
            # entrait et changeait la clé à chaque tour (une conversation passait d'une instance à l'autre et perdait
            # son cache). Le rejeu (folie 2, cumul) passait par l'en-tête et n'était pas touché.
            cle = json.dumps(m[0], sort_keys=True)
        else:
            cle = json.dumps(m or p or "", sort_keys=True)[:20_000]
    return int.from_bytes(hashlib.blake2b(cle.encode(), digest_size=8).digest(), "big") % n


def reunir_metriques(textes: list[str]) -> str:
    """Les métriques Prometheus de plusieurs instances en une : même nom et mêmes étiquettes, valeurs additionnées, sauf
    les taux d'occupation (« _perc »), en moyenne. Les commentaires (# HELP, # TYPE) de la première instance."""
    ordre, somme, vus, commentaires = [], collections.defaultdict(float), collections.Counter(), []
    for k, t in enumerate(textes):
        for l in t.splitlines():
            if not l.strip():
                continue
            if l.startswith("#"):
                if k == 0:
                    commentaires.append(l)
                continue
            if " " not in l:
                continue
            nom, val = l.rsplit(" ", 1)
            try:
                v = float(val)
            except ValueError:
                continue
            if nom not in somme:
                ordre.append(nom)
            somme[nom] += v
            vus[nom] += 1
    lignes = list(commentaires)
    for nom in ordre:
        v = somme[nom] / vus[nom] if "_perc" in nom.split("{")[0] else somme[nom]
        lignes.append(f"{nom} {v:g}" if v != int(v) or abs(v) > 1e15 else f"{nom} {int(v)}")
    return "\n".join(lignes) + "\n"


def fusionner_etats(etats: list[dict]) -> dict:
    """L'état de plusieurs processus en un : requêtes et erreurs additionnées, conversations réunies (une conversation
    passée par deux processus ne compte qu'une fois), temps additionnés (somme_, n_) ou au plus haut (max_)."""
    requetes, erreurs = collections.Counter(), collections.defaultdict(collections.Counter)
    conversations = collections.defaultdict(set)
    temps = collections.defaultdict(dict)
    for e in etats:
        for i, v in e.get("requetes", {}).items():
            requetes[str(i)] += v
        for i, d in e.get("erreurs", {}).items():
            erreurs[str(i)].update(d)
        for i, cs in e.get("conversations", {}).items():
            conversations[str(i)].update(cs)
        for i, d in e.get("mesures", {}).items():
            t = temps[str(i)]
            for nom, x in d.items():
                t[nom] = (max(t[nom], x) if nom.startswith("max_") else t[nom] + x) if nom in t else x
    return {"requetes": dict(requetes), "erreurs": {i: dict(d) for i, d in erreurs.items()},
            "conversations": {i: v for i, v in conversations.items()}, "mesures": dict(temps)}


ENV_LECTURE = "ROUTEUR_LECTURE_S"   # posé par `application` dans chaque processus, lu par H11Borne (uvicorn charge le module
#                                     par son nom : sous `python -m`, une seconde copie du module, qui ne partage que l'environnement)


def __getattr__(nom: str):
    """`charge.routeur:H11Borne`, le protocole HTTP des processus (uvicorn le charge par ce nom ; construit à la demande,
    pour que l'import du module ne charge pas uvicorn)."""
    if nom != "H11Borne":
        raise AttributeError(nom)
    from uvicorn.protocols.http.h11_impl import H11Protocol

    class H11Borne(H11Protocol):
        """Le protocole h11 d'uvicorn, avec deux délais de plus (22/11). uvicorn n'arme son délai d'inactivité
        (`timeout_keep_alive`) qu'à la fin d'une réponse : une connexion qui s'ouvre et n'envoie rien, ou un en-tête commencé
        et jamais fini, restait ouverte tant que le client la tenait. Ici : une connexion neuve sans octet est fermée après
        `timeout_keep_alive` ; une requête commencée dont l'en-tête n'est pas fini l'est après `lecture_s`. Rien d'autre ne change."""

        def _armer(self, delai: float) -> None:
            self._unset_keepalive_if_required()
            self.timeout_keep_alive_task = self.loop.call_later(delai, self.timeout_keep_alive_handler)

        def _sans_requete(self) -> bool:
            return self.cycle is None or self.cycle.response_complete

        def _surveiller_en_tete(self) -> None:
            """Des octets sont venus mais aucune requête n'a commencé (en-tête inachevé) : une échéance fixe, prise au
            premier octet, jamais repoussée par les suivants (un octet de temps en temps ne la prolonge pas)."""
            if not self._lecture_s or self.transport.is_closing():
                return
            if self._echeance is None:
                self._echeance = self.loop.time() + self._lecture_s
            self._armer(max(0.01, self._echeance - self.loop.time()))

        def connection_made(self, transport) -> None:
            super().connection_made(transport)
            self._lecture_s = float(os.environ.get(ENV_LECTURE, LECTURE_DEFAUT_S))
            self._echeance = None
            self._armer(self.timeout_keep_alive)

        def data_received(self, data: bytes) -> None:
            super().data_received(data)
            if self._sans_requete():
                self._surveiller_en_tete()
            else:
                self._echeance = None   # l'en-tête est complet : la requête est en cours (corps : --lecture-s dans le gestionnaire)

        def on_response_complete(self) -> None:
            self._echeance = None
            super().on_response_complete()
            # une requête suivante déjà en partie reçue (pipeline) : uvicorn vient d'armer le délai d'inactivité pour elle
            if (self.timeout_keep_alive_task is not None and self._sans_requete()
                    and self.conn.trailing_data[0]):
                self._surveiller_en_tete()
    globals()["H11Borne"] = H11Borne
    return H11Borne


def boucles_par_processus(derniers: dict) -> dict:
    """Pour /routeur (--mesures) : par processus (pid), l'attente de sa boucle : réveils, retard moyen et au plus haut (ms),
    et le nombre de réveils par tranche (≤ 1 ms, ≤ 5, ≤ 20, ≤ 100, au-delà)."""
    out = {}
    for p in sorted(derniers):
        b = derniers[p].get("boucle")
        if b:
            out[str(p)] = {"reveils": b["n"], "retard_moyen_ms": round(b["somme_s"] / b["n"] * 1000, 3) if b["n"] else 0.0,
                           "retard_max_ms": round(b["max_s"] * 1000, 3), "tranches": b["tranches"]}
    return out


def _cle(k: str):
    return (0, int(k), "") if str(k).isdigit() else (1, 0, str(k))


def application(amonts: list[str], prefixe: int = PREFIXE_DEFAUT, mesures: bool = False, traces: str | None = None,
                traces_actif: str | None = None, expiration_s: float = EXPIRATION_DEFAUT_S, etat_dir: str | None = None,
                parent: int | None = None, lecture_s: float = LECTURE_DEFAUT_S):
    """L'application d'un processus. `etat_dir` (plusieurs processus) : le dossier des prises Unix par lesquelles les
    processus se donnent leurs compteurs ; `parent` : le pid du superviseur (le processus sort s'il disparaît) ;
    `lecture_s` : le délai pour recevoir le corps d'une requête en entier (0 : aucun)."""
    import httpx
    os.environ[ENV_LECTURE] = str(lecture_s)
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
    from starlette.routing import Route

    limites = httpx.Limits(max_connections=4000, max_keepalive_connections=4000, keepalive_expiry=expiration_s)
    # retries=1 : seulement ConnectError et ConnectTimeout, pendant l'établissement de la connexion (httpcore,
    # _async/connection.py) : la requête n'est pas encore partie, la renvoyer ne fait jamais de double envoi
    client = httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(limits=limites, retries=1),
                               timeout=httpx.Timeout(600, connect=10))
    # conversations : celles vues par ce processus ; neuves (plusieurs processus) : celles pas encore remises au
    # superviseur, qui tient la réunion de tous (une conversation passe par plusieurs processus, elle ne compte qu'une fois)
    etat = {"requetes": collections.Counter(), "conversations": collections.defaultdict(set),
            "erreurs": collections.defaultdict(collections.Counter), "neuves": collections.defaultdict(set),
            "clients_lents": 0}
    temps = collections.defaultdict(lambda: collections.defaultdict(float))   # instance -> {somme_…, n_…, max_…}

    # --traces (clôture, analyse v9 § 8 point 6) : une ligne par requête en flux (heure murale : reçue, corps lu, relayée,
    # en-têtes de l'instance, premier octet, fin) et un X-Request-Id posé, que vLLM reprend dans l'identifiant de la
    # requête (serving.py, _base_request_id) : la jointure avec les traces de vLLM (charge/crochets_vllm.py).
    # Plusieurs processus : le même fichier, ouvert en ajout par chacun, une ligne par écriture ; l'identifiant porte le pid.
    ecrit = {"fd": None, "vu": 0.0, "actif": True, "n": 0}

    def tracer(d: dict) -> None:
        t = time.monotonic()
        if traces_actif and t - ecrit["vu"] > 1.0:
            ecrit["actif"], ecrit["vu"] = os.path.exists(traces_actif), t
        if not ecrit["actif"]:
            return
        if ecrit["fd"] is None:
            ecrit["fd"] = os.open(traces, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        os.write(ecrit["fd"], (json.dumps(d, separators=(",", ":")) + "\n").encode())

    # --mesures : l'attente propre de ce processus (22/11). Une sonde se réveille toutes les 50 ms ; son retard sur l'heure
    # prévue est le temps qu'un événement prêt (octets arrivés sur une prise) attend avant que la boucle le prenne : la
    # boucle est occupée à servir d'autres requêtes. Elle ne voit pas l'attente dans la file d'écoute du noyau avant l'accept.
    boucle = {"n": 0, "somme_s": 0.0, "max_s": 0.0, "tranches": [0] * (len(TRANCHES_BOUCLE_S) + 1)}

    def noter_boucle(retard: float) -> None:
        boucle["n"] += 1
        boucle["somme_s"] += retard
        if retard > boucle["max_s"]:
            boucle["max_s"] = retard
        boucle["tranches"][sum(retard > b for b in TRANCHES_BOUCLE_S)] += 1

    async def sonder():
        while True:
            t = time.monotonic()
            await asyncio.sleep(PAS_BOUCLE_S)
            noter_boucle(max(0.0, time.monotonic() - t - PAS_BOUCLE_S))

    def noter(i: int, nom: str, duree: float) -> None:
        t = temps[i]
        t["somme_" + nom] += duree
        t["n_" + nom] += 1
        if duree > t["max_" + nom]:
            t["max_" + nom] = duree

    def erreur(i: int, e: BaseException, ou: str) -> None:
        etat["erreurs"][i][f"{ou}:{type(e).__name__}"] += 1

    async def relayer(requete):
        t0 = time.monotonic() if mesures else 0.0
        tr = {"recue": time.time()} if traces else None
        try:
            corps_brut = await (asyncio.wait_for(requete.body(), lecture_s) if lecture_s else requete.body())
        except asyncio.TimeoutError:
            # un client qui n'envoie pas (ou plus) son corps : rien n'est parti vers une instance ; la connexion est fermée
            etat["clients_lents"] += 1
            return Response("corps de requête incomplet", status_code=408, headers={"connection": "close"})
        try:
            corps = json.loads(corps_brut)
        except ValueError:
            corps = {}
        entetes = {k.lower(): v for k, v in requete.headers.items()}
        i = instance_de(entetes, corps, len(amonts), prefixe)
        etat["requetes"][i] += 1
        c_ = entetes.get("x-conversation")
        if c_ and c_ not in etat["conversations"][i]:
            etat["conversations"][i].add(c_)
            if etat_dir:
                etat["neuves"][str(i)].add(c_)
        url = amonts[i] + requete.url.path
        transmis = {k: v for k, v in requete.headers.items() if k.lower() in ("content-type", "authorization", "x-conversation")}
        if tr is not None:
            ecrit["n"] += 1
            tr.update(id=f"r{os.getpid():x}{ecrit['n']:08x}", i=i, corps_lu=time.time())
            transmis["X-Request-Id"] = tr["id"]
        if not corps.get("stream"):
            try:
                r = await client.post(url, content=corps_brut, headers=transmis)
            except Exception as e:  # noqa: BLE001
                erreur(i, e, "envoi")
                raise
            if mesures:
                noter(i, "e2e", time.monotonic() - t0)
            return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type"))
        req = client.build_request("POST", url, content=corps_brut, headers=transmis)
        if tr is not None:
            tr["relayee"] = time.time()
        try:
            r = await client.send(req, stream=True)
        except Exception as e:  # noqa: BLE001
            erreur(i, e, "envoi")   # rendue en 500 au client, comme avant ; jamais renvoyée (elle a pu partir)
            raise
        if tr is not None:
            tr["entetes"] = time.time()
        if mesures:
            noter(i, "entete", time.monotonic() - t0)

        async def flux():
            premier = True
            try:
                async for morceau in r.aiter_raw():
                    if premier and tr is not None:
                        tr["premier_octet"] = time.time()
                    if mesures and premier:
                        noter(i, "premier", time.monotonic() - t0)
                    premier = False
                    yield morceau
            except Exception as e:  # noqa: BLE001
                erreur(i, e, "flux")
                raise
            finally:
                await r.aclose()   # le client a coupé : la connexion à l'instance aussi (vLLM arrête la génération)
                if mesures:
                    noter(i, "e2e", time.monotonic() - t0)
                if tr is not None:
                    tr["fin"] = time.time()
                    try:
                        tracer({k: (round(v, 6) if isinstance(v, float) else v) for k, v in tr.items()})
                    except OSError:
                        pass
        return StreamingResponse(flux(), status_code=r.status_code, media_type=r.headers.get("content-type", "text/event-stream"))

    async def metriques(_):
        textes = []
        for a in amonts:
            try:
                r_ = await client.get(a + "/metrics", timeout=10)
                # (location 1 du 22/11, deuxième relecture de Sol) une instance n'est « lue » que sur une réponse 200 qui
                # porte des compteurs de vLLM ; sinon elle manque (et « instances lues n/m » le dit)
                if r_.status_code == 200 and "vllm:" in r_.text:
                    textes.append(r_.text)
            except Exception:  # noqa: BLE001
                pass
        # (location 1 du 22/11, relecture de Sol) combien d'instances ont répondu : une somme partielle se reconnaît
        # (charge.sft_lfm2.spec_fenetre la refuse) ; une ligne de commentaire, ignorée des lecteurs de /metrics
        return PlainTextResponse(reunir_metriques(textes) + f"\n# routeur instances lues {len(textes)}/{len(amonts)}\n")

    async def sante(_):
        for a in amonts:
            try:
                if (await client.get(a + "/health", timeout=5)).status_code != 200:
                    return PlainTextResponse("instance absente", status_code=503)
            except Exception:  # noqa: BLE001
                return PlainTextResponse("instance absente", status_code=503)
        return PlainTextResponse("ok")

    async def premiere(requete):
        if requete.method == "GET":
            r = await client.get(amonts[0] + requete.url.path)
        else:
            try:
                corps_ = await (asyncio.wait_for(requete.body(), lecture_s) if lecture_s else requete.body())
            except asyncio.TimeoutError:
                etat["clients_lents"] += 1
                return Response("corps de requête incomplet", status_code=408, headers={"connection": "close"})
            r = await client.post(amonts[0] + requete.url.path, content=corps_,
                                  headers={"content-type": "application/json"})
        return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type"))

    seq = [0]

    def instantane() -> dict:
        """Les compteurs cumulés de ce processus (numérotés : le superviseur garde le plus récent de chaque processus) ;
        plusieurs processus : « neuves », les conversations pas encore acquittées par le superviseur (renvoyées tant
        qu'elles ne le sont pas : la réunion d'ensembles rend le renvoi sans effet)."""
        seq[0] += 1
        d = {"pid": os.getpid(), "seq": seq[0], "t": time.monotonic(), "requetes": {str(k): v for k, v in etat["requetes"].items()},
             "erreurs": {str(k): dict(v) for k, v in etat["erreurs"].items()}}
        if etat_dir:
            d["neuves"] = {k: list(v) for k, v in etat["neuves"].items() if v}
        else:
            d["conversations"] = {str(k): list(v) for k, v in etat["conversations"].items()}
        if mesures:
            d["mesures"] = {str(k): dict(v) for k, v in temps.items()}
            d["boucle"] = {**boucle, "tranches": list(boucle["tranches"])}
        if etat["clients_lents"]:
            d["clients_lents"] = etat["clients_lents"]
        return d

    def acquitter(d: dict) -> None:
        for k, l in d.get("neuves", {}).items():
            etat["neuves"][k].difference_update(l)   # celles-là seulement, par identité ; les venues entre-temps restent

    async def etats_des_autres() -> list[dict]:
        """Les compteurs des autres processus, par leurs prises Unix (2 s pour se connecter, 5 s pour lire ; un muet est
        sauté : le superviseur garde son dernier envoi, périodique, nominalement d'une seconde)."""
        moi = f"w-{os.getpid()}.sock"

        async def lire(chemin):
            ecr = None
            try:
                lec, ecr = await asyncio.wait_for(asyncio.open_unix_connection(chemin, limit=2**28), 2)
                return json.loads(await asyncio.wait_for(lec.read(), 5))
            except (OSError, ValueError, asyncio.TimeoutError):
                return None
            finally:
                if ecr is not None:
                    ecr.close()
        try:
            prises = sorted(f for f in os.listdir(etat_dir) if f.startswith("w-") and f.endswith(".sock") and f != moi)
        except OSError:
            return []
        return [e for e in await asyncio.gather(*(lire(os.path.join(etat_dir, f)) for f in prises)) if e is not None]

    async def rapport(_):
        moi_ = instantane()
        if not etat_dir:
            f = fusionner_etats([moi_])
            d = {"instances": amonts, "requetes": {k: f["requetes"][k] for k in sorted(f["requetes"], key=_cle)},
                 "conversations": {k: len(f["conversations"][k]) for k in sorted(f["conversations"], key=_cle)},
                 "erreurs": {k: f["erreurs"][k] for k in sorted(f["erreurs"], key=_cle)}}
            if mesures:
                d["mesures"] = {k: {n: round(x, 6) for n, x in f["mesures"][k].items()} for k in sorted(f["mesures"], key=_cle)}
                d["boucle_par_processus"] = boucles_par_processus({os.getpid(): moi_})
            if moi_.get("clients_lents"):
                d["clients_lents"] = moi_["clients_lents"]
            return JSONResponse(d)
        r = await parler_au_superviseur(etat_dir, {"etats": [moi_] + await etats_des_autres(), "rapport": True})
        if r is None:
            return PlainTextResponse("superviseur du routeur muet", status_code=503)
        acquitter(moi_)
        d = {"instances": amonts, **r}
        if not mesures:
            d.pop("mesures", None)
            d.pop("boucle_par_processus", None)
        return JSONResponse(d)

    @contextlib.asynccontextmanager
    async def vie(_app):
        serveur, prise, envoi = None, None, None
        sonde = asyncio.ensure_future(sonder()) if mesures else None
        if etat_dir:
            async def repondre(_lec, ecr):
                try:
                    ecr.write(json.dumps(instantane(), separators=(",", ":")).encode())
                    await ecr.drain()
                finally:
                    ecr.close()
            prise = os.path.join(etat_dir, f"w-{os.getpid()}.sock")
            serveur = await asyncio.start_unix_server(repondre, prise)

            async def envoyer():   # chaque seconde (nominale), ses cumuls au superviseur
                while True:
                    d = instantane()
                    if await parler_au_superviseur(etat_dir, {"etats": [d]}) is not None:
                        acquitter(d)
                    await asyncio.sleep(1.0)
            envoi = asyncio.ensure_future(envoyer())
        if parent:
            def guetter():   # le superviseur tué sans avoir pu arrêter ses processus : celui-ci sort de lui-même
                while True:
                    time.sleep(1)
                    if os.getppid() != parent:
                        os._exit(0)
            threading.Thread(target=guetter, daemon=True).start()
        try:
            yield
        finally:
            if sonde is not None:
                sonde.cancel()
            if envoi is not None:
                envoi.cancel()
            if serveur is not None:
                serveur.close()
                with contextlib.suppress(OSError):
                    os.unlink(prise)
            await client.aclose()

    app = Starlette(routes=[Route("/v1/completions", relayer, methods=["POST"]),
                            Route("/v1/chat/completions", relayer, methods=["POST"]),
                            Route("/metrics", metriques), Route("/health", sante), Route("/routeur", rapport),
                            Route("/v1/models", premiere), Route("/tokenize", premiere, methods=["POST"])],
                    lifespan=vie)
    app.state.etat, app.state.instantane, app.state.acquitter = etat, instantane, acquitter   # pour les tests
    return app


async def parler_au_superviseur(etat_dir: str, message: dict) -> dict | None:
    """Un message au superviseur (prise `maitre.sock`) : des instantanés de processus ; avec « rapport », il rend l'état
    réuni. None s'il ne répond pas (2 s pour se connecter, 5 s pour répondre)."""
    ecr = None
    try:
        lec, ecr = await asyncio.wait_for(asyncio.open_unix_connection(os.path.join(etat_dir, "maitre.sock"), limit=2**28), 2)
        ecr.write(json.dumps(message, separators=(",", ":")).encode())
        await ecr.drain()
        ecr.write_eof()
        return json.loads(await asyncio.wait_for(lec.read(), 5))
    except (OSError, ValueError, asyncio.TimeoutError):
        return None
    finally:
        if ecr is not None:
            ecr.close()


class Registre:
    """Ce que le superviseur tient pour /routeur : le dernier instantané (cumulé) de chaque processus, vivant ou mort
    (un processus mort garde ses comptes : les relevés restent cumulatifs), la réunion des conversations, et l'heure de
    réception de chaque processus. `vivants` : les pids vivants, tenus par la boucle du superviseur."""
    A_JOUR_S = 3.0

    def __init__(self, partage: str = ""):
        self.derniers: dict[int, dict] = {}
        self.recu: dict[int, float] = {}
        self.vues: dict[str, set] = collections.defaultdict(set)
        self.vivants: set[int] = set()
        self.mort_a: dict[int, float] = {}   # pid -> heure où le superviseur l'a vu mort
        self.partage = partage
        self.verrou = threading.Lock()

    def recevoir(self, message: dict) -> dict:
        with self.verrou:
            for e in message.get("etats", []):
                pid = int(e["pid"])
                for i, cs in (e.get("neuves") or {}).items():
                    self.vues[str(i)].update(cs)
                if pid not in self.derniers or e.get("seq", 0) > self.derniers[pid].get("seq", 0):
                    self.derniers[pid] = {k: v for k, v in e.items() if k != "neuves"}
                    self.recu[pid] = time.monotonic()
            return self.rapport() if message.get("rapport") else {"ok": True}

    def rapport(self) -> dict:
        f = fusionner_etats(list(self.derniers.values()))
        t = time.monotonic()
        vivants = set(self.vivants)
        en_retard = sorted(p for p in vivants if t - self.recu.get(p, -1e9) > self.A_JOUR_S)
        morts = sorted(p for p in self.derniers if p not in vivants)
        d = {"requetes": {k: f["requetes"][k] for k in sorted(f["requetes"], key=_cle)},
             "conversations": {k: len(self.vues[k]) for k in sorted(self.vues, key=_cle)},
             "erreurs": {k: f["erreurs"][k] for k in sorted(f["erreurs"], key=_cle)},
             "mesures": {k: {n: round(x, 6) for n, x in f["mesures"][k].items()} for k in sorted(f["mesures"], key=_cle)},
             # morts : leurs comptes sont gardés jusqu'à leur dernier envoi (« age_mort_s » : son ancienneté à la mort,
        # nominalement 1 s) ; en_retard : un vivant sans envoi
             # depuis plus de 3 s ; incomplet : l'un ou l'autre (un lecteur de fenêtre le traite comme une panne)
             "processus": {"vivants": len(vivants), "morts": len(morts), "en_retard": len(en_retard), "partage": self.partage,
                           "age_mort_s": {str(p): round(max(0.0, self.mort_a[p] - self.derniers[p].get("t", self.recu[p])), 2)
                                          for p in morts if p in self.mort_a}},
             "incomplet": bool(en_retard),
             "requetes_par_processus": {str(p): sum(self.derniers[p].get("requetes", {}).values()) for p in sorted(self.derniers)}}
        b = boucles_par_processus(self.derniers)
        if b:
            d["boucle_par_processus"] = b
        lents = sum(e.get("clients_lents", 0) for e in self.derniers.values())
        if lents:
            d["clients_lents"] = lents
        return d


def tenir_registre(etat_dir: str, registre: Registre) -> threading.Thread:
    """Le superviseur sert son registre sur une prise Unix, dans un fil : chaque connexion apporte un message JSON et
    repart avec la réponse."""
    import socket
    prise = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    prise.bind(os.path.join(etat_dir, "maitre.sock"))
    prise.listen(64)

    def servir():
        while True:
            try:
                c, _ = prise.accept()
            except OSError:
                return
            try:
                c.settimeout(10)
                morceaux = []
                while True:
                    m = c.recv(1 << 20)
                    if not m:
                        break
                    morceaux.append(m)
                c.sendall(json.dumps(registre.recevoir(json.loads(b"".join(morceaux) or b"{}"))).encode())
            except (OSError, ValueError, KeyError, TypeError):
                pass
            finally:
                c.close()
    f = threading.Thread(target=servir, daemon=True)
    f.start()
    return f


def fabrique():
    """L'application d'un processus parmi N (--processus N) : la configuration vient du superviseur, par l'environnement."""
    c = json.loads(os.environ[ENV_CONFIG])
    return application(c["amonts"], c["prefixe"], c["mesures"], c["traces"], c["traces_actif"], c["expiration_s"],
                       c["etat_dir"], c["parent"], c.get("lecture_s", LECTURE_DEFAUT_S))


def prises_d_ecoute(hote: str, port: int, n: int, partage: str) -> list:
    """Les prises d'écoute des N processus. « reuseport » (Linux) : une prise par processus, SO_REUSEPORT, le noyau
    répartit les connexions entre elles par hachage (équilibré, vérifié sous Linux le 21/11) ; « commun » : une seule
    prise partagée (macOS, où SO_REUSEPORT donne tout à une seule prise) : chaque processus accepte quand il est libre."""
    import socket

    def une(reuseport: bool):
        s = socket.socket(socket.AF_INET6 if ":" in hote else socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if reuseport:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        s.bind((hote, port))
        s.listen(4096)
        return s
    if partage == "reuseport":
        return [une(True) for _ in range(n)]
    s = une(False)
    return [s] * n


def _processus(prise, commun: dict) -> None:
    """Un processus du routeur : uvicorn sur sa prise d'écoute, l'application de `fabrique`."""
    import uvicorn
    cfg = uvicorn.Config("charge.routeur:fabrique", factory=True, **commun)
    uvicorn.Server(cfg).run(sockets=[prise])


def superviser(n: int, hote: str, port: int, partage: str, commun: dict, etat_dir: str) -> int:
    """Le superviseur : N processus (spawn), relancés s'ils meurent (dit dans le journal), tous arrêtés à SIGTERM ou
    SIGINT (10 s, puis SIGKILL), y compris sur une erreur. Il tient aussi le registre de /routeur (`Registre`)."""
    import multiprocessing as mp
    import signal
    import sys
    prises = prises_d_ecoute(hote, port, n, partage)
    registre = Registre(partage)
    tenir_registre(etat_dir, registre)
    ctx = mp.get_context("spawn")
    procs: list = [None] * n
    arret = threading.Event()

    lances = [0.0] * n
    morts_jeunes = [0]   # morts de suite moins de 10 s après leur lancement : au-delà de 5, le routeur s'arrête

    def lancer(k: int) -> None:
        p = ctx.Process(target=_processus, args=(prises[k], commun), name=f"routeur-{k}")
        procs[k], lances[k] = p, time.monotonic()
        p.start()

    def vivants() -> None:
        v = {p.pid for p in procs if p is not None and p.pid is not None and p.is_alive()}
        for pid in registre.vivants - v:
            registre.mort_a.setdefault(pid, time.monotonic())
        registre.vivants = v
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: arret.set())
    code = 0
    try:
        for k in range(n):
            lancer(k)
        vivants()
        print(f"routeur : {n} processus ({', '.join(str(p.pid) for p in procs)}), partage {partage}, connexions inactives "
              f"vers les instances {json.loads(os.environ[ENV_CONFIG])['expiration_s']:g} s", file=sys.stderr, flush=True)
        while not arret.wait(0.5):
            for k, p in enumerate(procs):
                if p is None or p.is_alive():
                    continue
                if p.exitcode in (0, -signal.SIGTERM, -signal.SIGINT):
                    # arrêté par SIGTERM ou SIGINT reçu directement (l'arrêt d'un arbre de processus ; uvicorn sort en
                    # relevant le signal reçu) : pas relancé
                    print(f"routeur : processus {p.pid} arrêté proprement, non relancé", file=sys.stderr, flush=True)
                    procs[k] = None
                    continue
                morts_jeunes[0] = morts_jeunes[0] + 1 if time.monotonic() - lances[k] < 10 else 0
                if morts_jeunes[0] > 5:
                    print(f"routeur : processus {p.pid} mort (code {p.exitcode}) : six morts de suite au démarrage, "
                          "le routeur s'arrête", file=sys.stderr, flush=True)
                    arret.set()
                    code = 1
                    break
                print(f"routeur : processus {p.pid} mort (code {p.exitcode}), relancé ; ses comptes gardés jusqu'à son "
                      "dernier envoi (« morts » et « age_mort_s » dans /routeur)", file=sys.stderr, flush=True)
                lancer(k)
            vivants()
            if all(p is None for p in procs):
                break   # tous arrêtés proprement : le superviseur sort aussi
    finally:
        # quoi qu'il arrive (signal, erreur au lancement), aucun processus ne survit au superviseur
        restants = [p for p in procs if p is not None and p.pid is not None]
        for p in restants:
            if p.is_alive():
                p.terminate()
        fin = time.monotonic() + 10
        for p in restants:
            p.join(max(0.1, fin - time.monotonic()))
            if p.is_alive():
                p.kill()
                p.join(5)
    return code


def main() -> None:
    import uvicorn
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--hote", default="127.0.0.1")
    a.add_argument("--port", type=int, default=8000)
    a.add_argument("--amont", required=True, help="les instances, séparées par des virgules")
    a.add_argument("--prefixe", type=int, default=PREFIXE_DEFAUT)
    a.add_argument("--mesures", action="store_true", help="les temps vus par le routeur, dans /routeur (désactivé par défaut)")
    a.add_argument("--traces", help="une ligne JSON par requête en flux (heures murales) ; pose X-Request-Id")
    a.add_argument("--traces-actif", help="les traces ne s'écrivent que tant que ce fichier existe")
    a.add_argument("--processus", type=int, default=1, help="processus sur le même port (1 : un seul, comme avant)")
    a.add_argument("--partage", default="auto", choices=["auto", "reuseport", "commun"],
                   help="plusieurs processus : une prise SO_REUSEPORT par processus (Linux, « auto ») ou une prise commune")
    a.add_argument("--expiration-s", type=float, default=EXPIRATION_DEFAUT_S,
                   help=f"durée de vie d'une connexion inactive vers une instance ({EXPIRATION_DEFAUT_S:g} s ; vLLM : 5 s)")
    a.add_argument("--lecture-s", type=float, default=LECTURE_DEFAUT_S,
                   help=f"délai pour recevoir le corps d'une requête en entier, sinon 408 et connexion fermée ({LECTURE_DEFAUT_S:g} s ; 0 : aucun)")
    a.add_argument("--inactif-client-s", type=float, default=INACTIF_CLIENT_DEFAUT_S,
                   help=f"une connexion cliente sans requête en cours est fermée après ({INACTIF_CLIENT_DEFAUT_S} s)")
    x = a.parse_args()
    amonts = x.amont.split(",")
    commun = dict(log_level="warning", access_log=False, timeout_keep_alive=x.inactif_client_s, backlog=4096,
                  http="charge.routeur:H11Borne")
    if x.processus <= 1:
        uvicorn.run(application(amonts, x.prefixe, x.mesures, x.traces, x.traces_actif, x.expiration_s,
                                    lecture_s=x.lecture_s),
                    host=x.hote, port=x.port, **commun)
        return
    import sys
    partage = x.partage if x.partage != "auto" else ("reuseport" if sys.platform.startswith("linux") else "commun")
    # le dossier des prises Unix : court (macOS borne le chemin d'une prise à 104 octets), retiré à la sortie
    etat_dir = tempfile.mkdtemp(prefix="routeur-", dir="/tmp" if os.path.isdir("/tmp") else None)
    os.environ[ENV_PARTAGE] = partage
    os.environ[ENV_CONFIG] = json.dumps({"amonts": amonts, "prefixe": x.prefixe, "mesures": x.mesures, "traces": x.traces,
                                         "traces_actif": x.traces_actif, "expiration_s": x.expiration_s,
                                         "lecture_s": x.lecture_s, "etat_dir": etat_dir, "parent": os.getpid()})
    try:
        code = superviser(x.processus, x.hote, x.port, partage, commun, etat_dir)
    finally:
        shutil.rmtree(etat_dir, ignore_errors=True)
    sys.exit(code)


if __name__ == "__main__":
    main()
