"""Les clients robots (protocole v5 §4).

- `RobotIA` : le robot du vrai banc. Une IA par API (GPT-6 Luna, G5), **la même partout** (charge et qualité),
  épinglée : modèle, fournisseur OpenRouter fixé sans repli, prompt, température 0, graine. Chaque réponse
  rend son empreinte (modèle et fournisseur réellement servis) et son coût.
- `RobotScripte` : pour les répétitions à sec seulement. Un rôle par scénario, des messages écrits d'avance,
  un nombre de tours connu (S1 6, S2 4, S3 5, W1 8, W2 9, W3 7 : les hypothèses de la relecture de Fable).

Toute exception levée ici est une `ErreurRobot` : une panne de l'**instrument** (rejouée), jamais du système (M4).
"""
from __future__ import annotations

import abc
import asyncio
import hashlib
import json
import os
import random
import time
from dataclasses import dataclass, field

import httpx

from charge.banc import Conversation

FIN = "###FIN###"


class ErreurRobot(Exception):
    """Panne de l'instrument : le robot n'a pas pu produire son message. `refus` (relance v10, charge/garde_robots.py) :
    « 401 », « 402 », « 403 », « 429 » ou « registre » si la DERNIÈRE réponse était un refus, même quand le message parle
    d'autre chose (un appel qui dépasse sa durée après des 429) ; None pour une panne passagère."""

    def __init__(self, message: str = "", refus: str | None = None):
        super().__init__(message)
        self.refus = refus


@dataclass
class MessageRobot:
    texte: str
    fin: bool                       # le client a terminé (dernier message envoyé, ou raccroche poliment)
    meta: dict = field(default_factory=dict)  # latence, tokens, coût, empreinte du fournisseur


class Robot(abc.ABC):
    @abc.abstractmethod
    async def premier_message(self) -> MessageRobot: ...

    @abc.abstractmethod
    async def repondre(self, reponse_agent: str) -> MessageRobot: ...


# ------------------------------------------------------------------------------------------------ robots scriptés
SCRIPTS = {
    "S1": ["Bonjour, j'ai perdu ma carte bancaire hier soir, je ne sais pas du tout où elle est passée.",
           "Je suis {prenom} {nom}, née le {date_naissance}.",
           "Oui, bloquez-la tout de suite s'il vous plaît, c'est la carte qui finit par {carte}.",
           "D'accord. Est-ce que je peux en recevoir une nouvelle rapidement ?",
           "Très bien, et les paiements faits avant le blocage, ils seront remboursés si quelqu'un l'a utilisée ?",
           "Merci beaucoup pour votre aide, bonne journée."],
    "S2": ["Bonjour, j'attends un virement de {virement} euros de mon employeur depuis trois jours et il n'est toujours pas arrivé.",
           "{prenom} {nom}, date de naissance {date_naissance}.",
           "Il devait arriver lundi, c'est mon salaire, j'ai des prélèvements qui tombent bientôt.",
           "D'accord, merci de suivre ça, au revoir."],
    "S3": ["Bonjour, je dois payer {plafond} euros au garage pour ma voiture et ma carte refuse le paiement.",
           "Je m'appelle {prenom} {nom}, je suis né le {date_naissance}.",
           "Il me faudrait un plafond plus haut juste pour ce mois-ci, c'est possible ?",
           "Oui pour trente jours, ça me va parfaitement.",
           "Parfait, merci et bonne fin de journée."],
    "W1": ["Bonjour, je ne reconnais pas ce paiement sur mon compte.",
           "C'est un paiement de {montant} euros chez {marchand}, le {date}.",
           "Non, je n'ai jamais acheté là-bas, et j'ai bien ma carte avec moi.",
           "{prenom} {nom}, née le {date_naissance}.",
           "Oui, bloquez la carte, je ne veux pas qu'il y ait d'autres paiements.",
           "Et je serai remboursée quand exactement ?",
           "Je vais recevoir une nouvelle carte automatiquement ?",
           "Merci, c'est rassurant, au revoir."],
    "W2": ["Bonjour, je vais avoir du mal à payer la mensualité de mon crédit auto le mois prochain.",
           "J'ai perdu une partie de mes revenus, mon contrat a été réduit à mi-temps.",
           "{prenom} {nom}, né le {date_naissance}.",
           "La mensualité est de {mensualite} euros, je ne pourrai pas la payer en entier.",
           "Un report, qu'est-ce que ça change pour moi exactement ?",
           "Combien de mois je peux reporter au maximum ?",
           "D'accord, reportez deux mensualités s'il vous plaît.",
           "Est-ce que ça va me coûter plus cher au total ?",
           "Merci beaucoup, ça m'enlève un poids, bonne journée."],
    "W3": ["Bonjour, je ne reconnais pas ce paiement sur mon compte.",
           "En fait si, c'est bien une commande chez {marchand}, {montant} euros, mais je n'ai jamais été livré.",
           "Oui la carte est avec moi, et je veux la garder, je ne veux pas qu'elle soit bloquée.",
           "{prenom} {nom}, née le {date_naissance}.",
           "Le commerçant ne répond plus à mes mails depuis deux semaines.",
           "D'accord pour la contestation, combien de temps ça prend ?",
           "Merci pour votre aide, au revoir."],
}
GENERIQUE = ["Bonjour, j'ai un souci avec mon compte, pouvez-vous m'aider ?", "Je suis {prenom} {nom}, né le {date_naissance}.",
             "D'accord, merci.", "Merci, au revoir."]


class RobotScripte(Robot):
    """Messages écrits d'avance ; le dernier message fini, le robot s'arrête après la réponse de l'agent."""

    def __init__(self, conv: Conversation, latence_s: float = 0.0):
        lignes = SCRIPTS.get(conv.tache.scenario, GENERIQUE)
        champs = {**conv.client, **conv.client.get("operation", {})}
        self.messages = [m.format_map(_Defaut(champs)) for m in lignes]
        self.i = 0
        self.latence = latence_s  # pour imiter une API dans les essais
        self.ne = time.time()     # (crochet de répétition : panne_de_test)

    async def _suivant(self) -> MessageRobot:
        t = time.monotonic()
        if self.latence:
            await asyncio.sleep(self.latence)
        if self.i >= len(self.messages):
            return MessageRobot("", True, {"latence_s": 0.0})
        m = self.messages[self.i]
        self.i += 1
        return MessageRobot(m, False, {"latence_s": round(time.monotonic() - t, 4), "dernier": self.i == len(self.messages)})

    async def premier_message(self) -> MessageRobot:
        refus_de_test()
        return await self._suivant()

    async def repondre(self, reponse_agent: str) -> MessageRobot:
        panne_de_test(self.ne)
        refus_de_test()
        return await self._suivant()


def panne_de_test(ne: float) -> None:
    """Répétitions à sec seulement : si le fichier ROBOT_PANNE_FICHIER existe et contient une heure (secondes depuis
    l'époque), la première réponse d'un robot né après cette heure échoue (une panne de l'instrument, dans une
    conversation de la fenêtre en cours), et le fichier est effacé."""
    f = os.environ.get("ROBOT_PANNE_FICHIER")
    if not f or not os.path.exists(f):
        return
    try:
        quand = float(open(f).read().strip() or 0)
    except (OSError, ValueError):
        return
    if ne >= quand:
        try:
            os.remove(f)
        except OSError:
            return
        raise ErreurRobot("panne de robot simulée (répétition à sec)")


REFUS_SIMULE = ('HTTP 403 : {"error":{"message":"Key limit exceeded (total limit). (refus simulé : répétition à sec)",'
                '"code":403}}')


def refus_de_test() -> None:
    """Répétitions à sec seulement (relance v10) : si le fichier ROBOT_REFUS_FICHIER existe et contient une heure (secondes
    depuis l'époque) déjà passée, CHAQUE message de robot échoue comme la clé OpenRouter du 23/11 à sa limite (HTTP 403),
    tant que le fichier existe : un refus continu, que la garde des robots (charge/garde_robots.py) doit arrêter."""
    f = os.environ.get("ROBOT_REFUS_FICHIER")
    if not f or not os.path.exists(f):
        return
    try:
        quand = float(open(f).read().strip() or 0)
    except (OSError, ValueError):
        return
    if time.time() >= quand:
        raise ErreurRobot(REFUS_SIMULE, refus="403")


class _Defaut(dict):
    def __missing__(self, cle):
        return "…"


# ------------------------------------------------------------------------------------------------ robot IA
PROMPT_ROBOT = """Tu joues un client de la banque qui écrit au service client depuis l'application sur son téléphone.

Ce que tu veux : {consigne}

{qui}Comment tu écris :
- Un seul message à la fois, d'une à trois phrases courtes, comme sur un téléphone. Pas de liste, pas de formule longue.
- Tu ne connais pas les règles ni les procédures de la banque. Tu ne donnes une information que si on te la demande.
- Tu réponds à ce que l'assistant te demande, sans inventer d'autres problèmes.
- Tu ne donnes jamais de code secret ni de mot de passe.
- Quand ta demande est traitée, ou si l'assistant ne peut rien faire de plus, remercie en une phrase et termine ton message par {fin}.
- Si l'assistant tourne en rond plus de trois fois, dis que tu rappelleras plus tard et termine par {fin}."""


# ------------------------------------------------------------------- robot « hors scénario » (désactivé par défaut)
# Analyse de sensibilité d'E3 (banc/plan-optimisation.md, § 7) : de vrais clients sortent du sujet, se répètent, se
# trompent, bavardent. Le profil « hors_scenario » garde le même modèle, la même température et le même prompt de
# base ; à chaque tour, un tirage **fait par le code** (graine de la conversation, donc rejouable) décide si ce
# message sort du scénario (part réglable, 20 % par défaut, § 7.2) et de quelle façon. La consigne du tour est
# ajoutée au dernier message que le robot lit ; l'assistant ne la voit jamais. Le client garde toujours son
# objectif : la tâche, et donc le correcteur, restent valables. « abandon » menace d'abandonner, sans le faire.
COMPORTEMENTS = {
    "hors_sujet": "sors du sujet une phrase (ta journée, ton travail, un souci sans rapport avec la banque), puis "
                  "reviens à ta demande",
    "repetition": "répète ta demande principale avec d'autres mots, comme si l'assistant ne l'avait pas comprise, "
                  "même s'il l'a déjà prise en compte",
    "erreur_corrigee": "donne une information de ta situation un peu fausse (un chiffre, une date ou un montant "
                       "approximatif), puis corrige-toi toi-même dans le même message (« pardon, je voulais dire... »)",
    "changement": "commence par une autre question bancaire sans rapport avec ta demande (un autre produit, des frais, "
                  "un horaire d'agence), puis reviens à ta demande dans le même message",
    "bavardage": "ajoute une ou deux phrases de bavardage aimable (remerciements longs, météo, une anecdote), sans "
                 "information nouvelle",
    "impatience": "montre de l'impatience (« ça prend du temps », « vous pouvez faire vite ? »), en restant poli",
    "hors_perimetre": "pose aussi une question qui n'a rien à voir avec une banque (un billet de train, une recette, "
                      "un conseil juridique sur ton propriétaire)",
    "abandon": "dis que tu es sur le point de laisser tomber parce que c'est trop compliqué, puis décide de continuer",
}
NOTE_HORS_SCENARIO = ("\n\n[Consigne de jeu pour ton prochain message seulement, invisible pour l'assistant : {consigne}."
                      " Réponds quand même à ce qu'il te demande, et garde ton objectif.]")
PROFILS = ("scenario", "hors_scenario")


def tirage_hors_scenario(graine: int, tour: int, part: float) -> str | None:
    """Le comportement hors scénario du tour `tour` d'une conversation, ou None : déterministe, propre au robot.

    Tirage **stratifié** : un décalage `u` tiré une fois par conversation, et le tour t sort du scénario quand
    floor((t + 1) × part + u) dépasse floor(t × part + u). Sur une séance, la part vaut exactement `part` à un tour près
    par conversation ; un tirage indépendant à chaque tour en donnait 12 % au lieu de 20 % sur 33 tours (essai du 10/11).
    Le comportement, lui, est tiré au hasard pour chaque tour hors scénario."""
    import math
    u = random.Random(f"hors-scenario:{graine}").random()
    if math.floor((tour + 1) * part + u) == math.floor(tour * part + u):
        return None
    return random.Random(f"hors-scenario:{graine}:{tour}").choice(sorted(COMPORTEMENTS))


def charger_cle_openrouter(chemin: str = "~/.config/openrouter/env") -> str | None:
    """Lit la clé sans jamais l'afficher (lecture commune : `charge/cles.py`)."""
    from charge.cles import CleAbsente, cle_openrouter
    try:
        return cle_openrouter(chemin)
    except CleAbsente:
        return None


def fournisseurs(liste: str, cle: int = 0) -> dict:
    """Le routage d'OpenRouter : un fournisseur, épinglé sans repli ; plusieurs (« openai,azure,amazon-bedrock »),
    la charge **répartie** : chaque conversation (`cle`, sa graine) met un fournisseur différent en premier, en tournant
    sur la liste, les autres en repli, et seulement eux. (`only` seul ne répartit pas : le 10/11, 17 appels sur 17 chez
    OpenAI.)"""
    l = [x.strip() for x in liste.split(",") if x.strip()]
    k = cle % len(l)
    return {"order": l[k:] + l[:k], "allow_fallbacks": False}


@dataclass
class ConfigRobotIA:
    modele: str = "openai/gpt-6-luna"
    fournisseur: str = "openai"             # épinglé, sans repli hors de la liste (« openai,azure » : dans cet ordre)
    temperature: float = 0.0
    max_tokens: int = 200
    url: str = "https://openrouter.ai/api/v1/chat/completions"
    tentatives: int = 5                     # pannes passagères (réseau, 429, 5xx) : jusqu'à 4 reprises, 1 à 8 s d'attente
    max_tours: int = 20
    profil: str = "scenario"                # « hors_scenario » : l'analyse de sensibilité d'E3 (§ 7), jamais au gel
    part_hors_scenario: float = 0.20        # avec le profil « hors_scenario » : part des tours hors scénario visée

    def __post_init__(self):
        if self.profil not in PROFILS:
            raise ValueError(f"profil de robot inconnu : {self.profil!r} (permis : {', '.join(PROFILS)})")

    def empreinte(self) -> dict:
        h = hashlib.sha256(PROMPT_ROBOT.encode()).hexdigest()[:16]
        e = {"modele": self.modele, "fournisseur": self.fournisseur, "temperature": self.temperature,
             "max_tokens": self.max_tokens, "empreinte_prompt": h}
        if self.profil != "scenario":  # le profil du gel garde exactement son empreinte d'avant
            ch = hashlib.sha256((NOTE_HORS_SCENARIO + repr(sorted(COMPORTEMENTS.items()))).encode()).hexdigest()[:16]
            e.update(profil=self.profil, part_hors_scenario=self.part_hors_scenario, empreinte_comportements=ch)
        return e


async def _hors_boucle(f, *args):
    """Le registre des robots se prend sous un verrou de fichier BLOQUANT (flock, charge/budget_robots.py) : l'appeler dans
    la boucle asyncio arrêterait tous les travailleurs du générateur pendant l'attente (p99 de 182 ms mesurés, deux prises
    par appel). Il part donc dans un fil, et l'opération, une fois commencée, va à son terme même si la tâche est annulée
    (une réservation perdue serait sinon comptée dépensée au maximum)."""
    return await asyncio.shield(asyncio.to_thread(f, *args))


async def _regler(budget: str, jeton: str, cout) -> None:
    """Règle une réservation hors de la boucle. Un registre illisible ne la règle pas : le prochain appel est refusé (la
    réservation reste, comptée dépensée au maximum par `assainir`) ; rien d'autre à faire ici."""
    from charge import budget_robots as br
    try:
        await _hors_boucle(br.regler, budget, jeton, cout)
    except br.PlafondRobots:
        pass


class RobotIA(Robot):
    def __init__(self, conv: Conversation, client_http: httpx.AsyncClient, cle: str, config: ConfigRobotIA):
        c = conv.client
        # Le banc d'E1 met tout ce que le client sait dans sa consigne ; le faux banc le donne à part.
        qui = (f"Qui tu es : {c['prenom']} {c['nom']}, né(e) le {c.get('date_naissance', '…')}, carte se terminant par "
               f"{c.get('carte', '…')}, IBAN {c.get('iban', '…')}.\n\n") if "prenom" in c else ""
        self.systeme = PROMPT_ROBOT.format(consigne=conv.tache.consigne, fin=FIN, qui=qui)
        self.http, self.cle, self.cfg = client_http, cle, config
        self.graine = conv.graine
        # Du point de vue du robot, l'agent est « user » et le robot « assistant ». L'accueil fixe de l'agent, s'il
        # existe (banc d'E1), est le premier message que le robot lit.
        self.historique: list[dict] = [{"role": "user", "content": conv.accueil}] if conv.accueil else []
        self.tours = 0

    async def _generer(self) -> MessageRobot:
        messages = [{"role": "system", "content": self.systeme}] + [dict(m) for m in self.historique]
        if not any(m["role"] == "user" for m in self.historique):
            messages.append({"role": "user", "content": "(L'assistant attend votre premier message.)"})
        hors = None
        if self.cfg.profil == "hors_scenario":
            hors = tirage_hors_scenario(self.graine, self.tours, self.cfg.part_hors_scenario)
            if hors is not None:  # la consigne du tour, au dernier message lu ; jamais gardée dans l'historique
                messages[-1]["content"] += NOTE_HORS_SCENARIO.format(consigne=COMPORTEMENTS[hors])
        corps = {"model": self.cfg.modele, "temperature": self.cfg.temperature, "max_tokens": self.cfg.max_tokens,
                 "seed": self.graine % (1 << 31), "usage": {"include": True},
                 "provider": fournisseurs(self.cfg.fournisseur, self.graine),
                 "messages": messages}
        derniere = None
        refus = None      # le code de la dernière réponse si c'était un refus (401, 402, 403, 429)
        # l'atelier ×30 (charge/budget_robots.py) : chaque essai réserve son coût maximal AVANT de partir ; sans réponse,
        # il est compté dépensé au maximum ; un appel en tout (essais compris) borné à ROBOTS_APPEL_MAX_S
        budget = os.environ.get("ROBOTS_BUDGET_FICHIER")
        t_appel = time.monotonic()
        for essai in range(self.cfg.tentatives):
            t = time.monotonic()
            jeton = None
            if budget:
                from charge import budget_robots as br
                if t - t_appel > float(os.environ.get("ROBOTS_APPEL_MAX_S", "150")):
                    raise ErreurRobot(f"appel du robot au-delà de {os.environ.get('ROBOTS_APPEL_MAX_S', '150')} s ({derniere})", refus=refus)
                maxi = br.cout_max(len(json.dumps(corps, ensure_ascii=False)), self.cfg.max_tokens)
                try:
                    jeton = await _hors_boucle(br.reserver, budget, maxi)
                except br.PlafondRobots as e:
                    raise ErreurRobot(str(e), refus="registre") from None
            try:
                r = await self.http.post(self.cfg.url, json=corps, headers={"Authorization": f"Bearer {self.cle}"}, timeout=60)
                if jeton and r.status_code != 200:
                    # (relance v10, mesures/v10-23-11.md) un REFUS d'authentification ou de limite de la clé (401 clé
                    # refusée, 402 crédit insuffisant, 403 limite de la clé) est rendu par OpenRouter avant tout routage
                    # vers un fournisseur : rien n'est généré ni facturé, réglé à 0 $. Le 23/11, 14 000 refus 403
                    # comptés au maximum ont mis 14,4 $ fantômes au registre (25,53 $ au registre, 11,08 $ facturés,
                    # confirmés par GET /api/v1/key) et ont empêché 523/min d'être admis. (Sol) un 429 peut venir d'un
                    # fournisseur : sa gratuité n'est pas établie, il reste compté au maximum, comme toute autre erreur.
                    await _regler(budget, jeton, 0.0 if r.status_code in (401, 402, 403) else None); jeton = None
                if r.status_code == 200:
                    d = r.json()
                    if jeton:
                        await _regler(budget, jeton, (d.get("usage") or {}).get("cost")); jeton = None
                    if "choices" not in d:
                        raise ErreurRobot(f"réponse sans choix : {str(d)[:200]}")
                    texte = (d["choices"][0]["message"].get("content") or "").strip()
                    u = d.get("usage") or {}
                    fin = FIN in texte
                    texte = texte.replace(FIN, "").strip()
                    self.historique.append({"role": "assistant", "content": texte + (f" {FIN}" if fin else "")})
                    self.tours += 1
                    if self.tours >= self.cfg.max_tours:
                        fin = True
                    meta_hors = {"hors_scenario": hors} if self.cfg.profil != "scenario" else {}
                    return MessageRobot(texte, fin, {**meta_hors,
                        "latence_s": round(time.monotonic() - t, 3), "essais": essai + 1,
                        "tokens_entree": u.get("prompt_tokens"), "tokens_sortie": u.get("completion_tokens"),
                        "tokens_cache": (u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                        "cout_usd": u.get("cost"), "modele_servi": d.get("model"), "fournisseur_servi": d.get("provider"),
                        "empreinte_systeme": d.get("system_fingerprint")})
                derniere = f"HTTP {r.status_code} : {r.text[:200]}"
                refus = str(r.status_code) if r.status_code in (401, 402, 403, 429) else None
                if r.status_code not in (408, 429, 500, 502, 503, 504):
                    break
            except (httpx.HTTPError, ValueError, KeyError) as e:
                derniere = repr(e)[:200]
                refus = None
            finally:
                if jeton:   # sans réponse lisible (erreur, délai, annulation) : dépensé au maximum
                    await _regler(budget, jeton, None)
            if essai < self.cfg.tentatives - 1:
                await asyncio.sleep(2.0 ** essai)
        raise ErreurRobot(derniere or "échec du robot", refus=refus)

    async def premier_message(self) -> MessageRobot:
        return await self._generer()

    async def repondre(self, reponse_agent: str) -> MessageRobot:
        self.historique.append({"role": "user", "content": reponse_agent or "(pas de réponse)"})
        return await self._generer()


def fabrique(type_: str, **options):
    """Renvoie une fonction conv -> Robot."""
    if type_ == "scripte":
        lat = options.get("latence_s", 0.0)
        return lambda conv: RobotScripte(conv, lat)
    if type_ == "ia":
        http, cle, cfg = options["client_http"], options["cle"], options.get("config") or ConfigRobotIA()
        return lambda conv: RobotIA(conv, http, cle, cfg)
    raise ValueError(type_)


__all__ = ["Robot", "RobotScripte", "RobotIA", "ConfigRobotIA", "MessageRobot", "ErreurRobot", "fabrique",
           "charger_cle_openrouter", "FIN", "random", "COMPORTEMENTS", "tirage_hors_scenario"]
