"""Le professeur (le 31B) reprend une conversation de l'élève à un point de reprise (DAgger de LFM2, 24/11 ; recette :
banc/dagger-lfm2-24-11.md § 2.4 ; règles : charge/dagger_lfm2.py).

Pour chaque spécification (charge.dagger_lfm2 reprises) : base neuve, même tâche, même graine ; le préfixe de l'élève est
REJOUÉ : chaque appel d'outil repart au banc par charge.agent._outil (le même chemin que l'agent, refus métier « Error: »
compris) et son résultat doit être identique au résultat enregistré, appels enchaînés par le code (« -suiteN ») compris ;
au premier écart, « reprise_divergente ». Le robot reçoit l'historique qu'il a vécu ; puis la boucle de charge.moteur
continue avec le professeur. La garantie est l'égalité de chaque résultat d'outil vu, pas de tout l'état interne ; le
correcteur rejoue ensuite l'état final.

  python -m charge.reprise --banc e1 --url URL --modele ID --reprises R.json --concurrence K --robot ia --textes T --sortie D
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import copy
import json
import os
import random

from charge import calendrier as cal, reflexion, moteur
from charge.agent import _outil, PanneTour, jouer_tour
from charge.calme import SeanceCalme
from charge.robots import RobotIA, RobotScripte, MessageRobot, ErreurRobot
from charge.modele import ErreurAgent, ErreurGenerateur


class Divergence(Exception):
    """Le préfixe ne peut pas être reproduit."""


async def rejouer_prefixe(ctx, conv, robot, messages, prefixe):
    """Rejoue les outils et reconstruit ce que le robot a vu."""
    if not prefixe or len(messages) < 2 or prefixe[0] != messages[1] or prefixe[-1].get('role') != 'user':
        raise Divergence('accueil ou dernier message incorrect')
    if isinstance(robot, RobotIA):
        robot.historique = [{'role': 'user', 'content': prefixe[0].get('content')}]
        robot.tours = 0
    i, tours, derniere = 1, 0, None
    while i < len(prefixe):
        msg = prefixe[i]
        role = msg.get('role')
        if role == 'user':
            # (Sol, passe 1, P1) un tour de l'agent sans réponse finale entre deux messages du client : le robot aurait vu
            # « (pas de réponse) » ou rien, on ne sait pas : refus, jamais une reconstruction devinée
            if tours > 0 and derniere is None:
                raise Divergence(f'message {i} : deux messages du client sans réponse finale de l\'agent entre eux')
            if derniere is not None and isinstance(robot, RobotIA):
                robot.historique.append({'role': 'user', 'content': derniere or '(pas de réponse)'})
            if isinstance(robot, RobotIA):
                robot.historique.append({'role': 'assistant', 'content': msg.get('content')})
                robot.tours += 1
            tours += 1
            derniere = None
            messages.append(copy.deepcopy(msg))
            i += 1
        elif role == 'assistant':
            messages.append(copy.deepcopy(msg))
            appels = msg.get('tool_calls') or []
            if not appels:
                derniere = msg.get('content') or ''
            i += 1
            for tc in appels:
                if i >= len(prefixe):
                    raise Divergence(f'message {i} : résultat d’outil absent')
                try:
                    args = json.loads(tc['function']['arguments'] or '{}')
                    if not isinstance(args, dict):
                        raise ValueError('arguments non objet')
                    texte = await _outil(ctx, conv, tours - 1, None, tc['function']['name'], args)
                except (KeyError, ValueError, PanneTour) as e:
                    raise Divergence(f'message {i} : appel illisible ou en échec : {e}') from e
                attendu = prefixe[i]
                obtenu = {'role': 'tool', 'tool_call_id': tc['id'], 'content': texte}
                if any(attendu.get(k) != obtenu[k] for k in obtenu):
                    raise Divergence(f'message {i} : attendu {str(attendu)[:300]}, obtenu {str(obtenu)[:300]}')
                messages.append(copy.deepcopy(attendu))
                i += 1
        else:
            raise Divergence(f'message {i} : rôle inattendu {role}')
    if isinstance(robot, RobotScripte):
        robot.i = tours
    return tours


class SeanceReprise(SeanceCalme):
    def __init__(self, cfg, specifications, concurrence):
        if concurrence < 1:
            raise ValueError('concurrence positive exigée')
        super().__init__(cfg, len(specifications), concurrence)
        self.specifications = specifications
        if len({s['id'] for s in specifications}) != len(specifications):
            raise ValueError('reprise répétée')
        if not cfg.textes:
            cfg.textes = os.path.join(cfg.sortie, 'textes.jsonl')

    async def _piloter(self, tirages):
        m = self.h.maintenant
        t0 = m()
        self.palier, self.debit, self.phase = 0, 0.0, 'fenetre'
        self.fenetres[0] = [t0, None]
        self.j.ecrire('palier', palier=0, evenement='chauffe', t=round(t0, 4), debit=0.0, concurrence=self.k)
        self.j.ecrire('palier', palier=0, evenement='fenetre', t=round(t0, 4), raison_fin_chauffe='calme', debit=0.0)
        places = asyncio.Semaphore(self.k)
        async def une(k, s):
            async with places:
                a = cal.Arrivee(k, 0, round(m(), 4), s['scenario'], s['tache'], s['graine'])
                self.dans_fenetre[k] = 0
                self.j.ecrire('prevue', numero=k, palier=0, prevu=a.prevu_s, scenario=a.scenario, tache=a.tache,
                              graine=a.graine, fenetre=0, lance=round(m(), 4), reprise=s['id'])
                await self._reprendre(a, s)
        await asyncio.gather(*(une(k, s) for k, s in enumerate(self.specifications)))
        fin = m() + .001
        self.fenetres[0][1] = fin
        self.j.ecrire('palier', palier=0, evenement='fin_fenetre', t=round(fin, 4), debit=0.0)
        self.j.ecrire('palier', palier=0, evenement='fin_vidage', t=round(fin, 4), clients_fenetre_non_finis=0)

    async def _reprendre(self, a, spec):
        cfg, m, j = self.cfg, self.h.maintenant, self.j
        resultat, origine, note, tours, conv, messages, rejeu = 'en_cours', None, None, 0, None, None, 'divergent'
        detail = None
        rng = random.Random(f'reflexion/{a.graine}')
        self.suivi.conversations_ouvertes += 1
        try:
            conv = await self.banc.ouvrir(self.taches[a.tache], a.graine)
            # deux reprises d'une même conversation de l'élève ont la même tâche et la même graine : l'identifiant de la
            # reprise sépare leurs lignes du journal (« appel », « outil », « tour ») et leurs textes ; le banc garde sa
            # propre clé de session (conv.etat)
            conv.id = spec['id']
            robot = self.fabrique_robot(conv)
            messages = self.banc.messages_initiaux(conv)
            try:
                tours = await rejouer_prefixe(self.ctx, conv, robot, messages, spec['prefixe'])
            except Divergence as e:
                resultat, origine, detail = 'reprise_divergente', 'rejeu', str(e)[:700]
                await self.banc.abandonner(conv)
                return
            rejeu = 'identique'
            dernier = messages.pop()
            msg = MessageRobot(dernier['content'], False, {})
            tours -= 1
            prevu, robot_retard = m(), 0.0
            while True:
                if tours >= cfg.max_tours:
                    resultat, origine = 'trop_de_tours', 'agent'
                    break
                await moteur.dormir_jusqua(m, prevu)
                envoi = m()
                self.tours_en_cours[(a.numero, tours)] = prevu
                messages.append({'role': 'user', 'content': msg.texte})
                self.suivi.tours_ouverts += 1
                reponse, appels, res_tour = '', None, 'ok'
                try:
                    reponse, appels = await asyncio.wait_for(jouer_tour(self.ctx, conv, messages, tours, prevu),
                                                             timeout=max(.001, prevu + cfg.patience_s - m()))
                except asyncio.TimeoutError:
                    res_tour = 'raccroche'
                except PanneTour as e:
                    res_tour = e.cause
                except ErreurAgent:
                    res_tour = 'erreur_agent'
                except ErreurGenerateur:
                    res_tour = 'instrument_generateur'
                finally:
                    self.suivi.tours_ouverts -= 1
                fin = m()
                self.tours_en_cours.pop((a.numero, tours), None)
                if res_tour in ('ok', 'raccroche'):
                    self.durees_tours.append((prevu, fin - prevu if res_tour == 'ok' else float('inf')))
                j.ecrire('tour', conv=conv.id, numero=a.numero, reprise=spec['id'], tour=tours, prevu=round(prevu, 4),
                         envoi=round(envoi, 4), retard_envoi=round(envoi - prevu, 4), retard_robot=round(robot_retard, 4),
                         fin=round(fin, 4), duree=round(fin - prevu, 4), appels=appels, resultat=res_tour,
                         mots_client=reflexion.mots(msg.texte), mots_agent=reflexion.mots(reponse))
                tours += 1
                if res_tour != 'ok':
                    resultat = res_tour
                    origine = {'instrument_generateur': 'generateur', 'outil': 'outil'}.get(res_tour, 'agent')
                    if res_tour == 'raccroche':
                        await self.banc.abandonner(conv)
                    break
                debut = m()
                try:
                    msg = await robot.repondre(reponse)
                except ErreurRobot as e:
                    resultat, origine = 'instrument', 'robot'
                    j.ecrire('incident', conv=a.numero, origine='robot', detail=str(e)[:300], t=round(m(), 3))
                    self._robot_refus(m(), e)
                    break
                j.ecrire('robot', conv=conv.id, reprise=spec['id'], tour=tours, debut=round(debut, 4), fin=round(m(), 4),
                         mots=reflexion.mots(msg.texte), **msg.meta)
                self._robot_ok(m())
                if msg.fin:
                    resultat = 'finie'
                    break
                prevu = m() + reflexion.temps(rng, reponse, msg.texte, cfg.reflexion, cfg.facteur_reflexion)
            if resultat in ('finie', 'raccroche', 'plus_de_8_appels', 'format', 'outil', 'erreur_agent'):
                try:
                    note = await self.banc.fermer(conv)
                except Exception as e:
                    j.ecrire('incident', conv=a.numero, origine='outil', detail=f'note : {e!r}'[:300], t=round(m(), 3))
                    if resultat == 'finie':
                        resultat, origine = 'erreur_outil', 'outil'
        except asyncio.CancelledError:
            resultat = 'non_finie'
            if conv:
                asyncio.get_running_loop().create_task(self.banc.abandonner(conv))
            raise
        except Exception as e:
            resultat, origine, detail = 'erreur_outil', 'outil', repr(e)[:700]
        finally:
            self.suivi.conversations_ouvertes -= 1
            self.finies.add(a.numero)
            if resultat == 'outil':
                resultat = 'erreur_outil'
            j.ecrire('conversation', numero=a.numero, conv=conv.id if conv else None, scenario=a.scenario, tache=a.tache,
                     palier=a.palier, fenetre=0, prevu=a.prevu_s, fin=round(m(), 4), resultat=resultat, origine=origine,
                     tours=tours, reussie=note.reussie if note else None, graves=note.graves if note else None,
                     reprise=spec['id'], rejeu=rejeu, detail=detail)
            # Le masque et les champs communs restent ceux du moteur.
            from tempfile import NamedTemporaryFile
            with NamedTemporaryFile(mode='r+', encoding='utf-8') as f:
                moteur.ecrire_texte(f.name, a, conv, resultat, tours, note, messages or [])
                f.seek(0)
                rec = json.load(f)
            rec.update(reprise=spec['id'], source=spec['source'], coupure=spec['coupure'], rejeu=rejeu,
                       systeme=moteur._CLE.sub('[masqué]', (messages or [{}])[0].get('content', '') or ''), nature=spec['nature'])
            with open(cfg.textes, 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')


def rapport(chemin):
    with open(chemin, encoding='utf-8') as f:
        lignes = [json.loads(l) for l in f if l.strip()]
    cs = [x for x in lignes if x.get('type') == 'conversation']
    par = collections.Counter(x['tache'] for x in cs)
    return {'reprises': len(cs), 'resultats': dict(collections.Counter(x['resultat'] for x in cs)),
            'reussies': sum(x.get('resultat') == 'finie' and bool(x.get('reussie')) for x in cs),
            'divergentes': sum(x.get('rejeu') == 'divergent' for x in cs), 'par_tache': dict(par)}


def main():
    p = moteur.parser()
    p.add_argument('--reprises', required=True)
    p.add_argument('--concurrence', type=int, default=2)
    a = p.parse_args()
    if a.reflexion == 'realiste' and '--reflexion' not in os.sys.argv:
        a.reflexion = 'aucun'
    with open(a.reprises, encoding='utf-8') as f:
        specs = json.load(f)
    cfg = moteur.config_depuis(a)
    chemin = asyncio.run(SeanceReprise(cfg, specs, a.concurrence).lancer())
    r = rapport(chemin)
    with open(os.path.join(os.path.dirname(chemin), 'rapport-reprise.json'), 'w', encoding='utf-8') as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
