#!/usr/bin/env python3
"""Relit les frais Vast d'une location, sans modifier le compte."""
import argparse
from datetime import datetime
import json
import os
import re
import sys
import time
from urllib.parse import urlencode

import louer_vast as vast


def lignes_facture(ident, debut, maintenant, cle, lire=vast.api):
    filtres = {'day': {'gte': debut - 86400, 'lte': maintenant + 86400}, 'type': {'in': ['instance']}}
    params = {'select_filters': json.dumps(filtres), 'latest_first': 'true', 'limit': 100, 'format': 'tree'}
    lignes = []
    for _ in range(10):
        d = lire('GET', '/charges/?' + urlencode(params), None, cle)
        if not isinstance(d, dict) or d.get('success') is False or not isinstance(d.get('results'), list):
            raise ValueError('réponse des frais illisible')
        lignes.extend(x for x in d['results'] if x.get('source') == f'instance-{ident}')
        jeton = d.get('next_token')
        if not jeton:
            return lignes, False
        params['after_token'] = jeton
    return lignes, True


def bilan(m, lignes, maintenant, pause=0, tronque=False, etat=None):
    postes = {k: 0.0 for k in ('gpu', 'disque', 'descendant', 'montant', 'autres')}
    heures = {'gpu': 0.0, 'disque': 0.0}
    tarifs = {'gpu': [], 'disque': []}
    for ligne in lignes:
        items = ligne.get('items') or []
        postes['autres'] += float(ligne.get('amount') or 0) - sum(float(x.get('amount') or 0) for x in items)
        for item in items:
            typ = item.get('type')
            poste = {'gpu': 'gpu', 'disk': 'disque', 'bwd': 'descendant', 'bwu': 'montant'}.get(typ, 'autres')
            postes[poste] += float(item.get('amount') or 0)
            if poste in heures:
                match = re.search(r'([\d.]+)\s+hours?\s+at\s+\$([\d.]+)\s*/\s*hour', item.get('description') or '', re.I)
                if match:
                    heures[poste] += float(match.group(1))
                    tarifs[poste].append(float(match.group(2)))
    etat = etat or {}
    fin = None
    fin_source = 'maintenant'
    for valeur, source in ((m.get('detruite'), 'detruite'), (m.get('detruite_par_garde'), 'detruite'), (etat.get('absente_a'), 'constat_absente')):
        if isinstance(valeur, str):
            try: valeur = datetime.fromisoformat(valeur.replace('Z', '+00:00')).timestamp()
            except ValueError: valeur = None
        if not isinstance(valeur, bool) and isinstance(valeur, (int, float)):
            fin, fin_source = valeur, source
            break
    fin_connue = fin is not None
    fin = fin if fin_connue else maintenant
    debut = float(m['debut_facturation'])
    total = sum(float(x.get('amount') or 0) for x in lignes)
    heures_horloge = max(0, (float(fin) - debut) / 3600)
    attendu_gpu = None
    attendu_disque = float(m['stockage_h']) * heures_horloge if m.get('stockage_h') is not None else None
    if m.get('enchere_h') is not None:
        releve = m.get('enchere_relevee_a')
        borne = max(debut, min(float(fin), float(releve))) if releve is not None else float(fin)
        pauses = list(etat.get('pauses') or [])
        if etat.get('en_pause') and etat.get('pause_depuis') is not None:
            pauses.append({'debut': etat['pause_depuis'], 'fin': fin})
        def temps_actif(a, b):
            perdu = sum(max(0, min(b, float(x['fin'])) - max(a, float(x['debut']))) for x in pauses)
            return max(0, b - a - perdu)
        if not pauses and pause:
            actif_avant = max(0, borne - debut - min(float(pause), borne - debut))
            actif_apres = max(0, fin - borne - max(0, float(pause) - (borne - debut)))
        else:
            actif_avant, actif_apres = temps_actif(debut, borne), temps_actif(borne, fin)
        attendu_gpu = (float(m['enchere_h']) * actif_avant + float(m.get('enchere_h_actuelle', m['enchere_h'])) * actif_apres) / 3600
    plafond = m.get('plafond_usd')
    comparaisons = {}
    for poste, attendu in (('gpu', attendu_gpu), ('disque', attendu_disque)):
        comparaisons[poste] = {'facture_usd': postes[poste], 'attendu_usd': attendu, 'estime': True,
                                'ecart_usd': postes[poste] - attendu if attendu is not None else None}
    for poste in ('descendant', 'montant', 'autres'):
        comparaisons[poste] = {'facture_usd': postes[poste], 'attendu_usd': None, 'ecart_usd': None}
    return {'fin_connue': fin_connue, 'fin_source': fin_source, 'comparaisons': comparaisons,
            'reste_plafond_usd': float(plafond) - total if plafond is not None else None,
            'facture': bool(lignes), 'instance': m['id'], 'total': total,
            'postes': postes, 'heures': heures, 'tarifs_h': tarifs,
            'heures_horloge': heures_horloge,
            'pause_totale_s': pause, 'prix_attendu_h': m.get('prix_attendu_h'),
            'plafond_usd': m.get('plafond_usd'), 'lignes': len(lignes), 'pagination_tronquee': tronque}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--location', required=True)
    p.add_argument('--sortie')
    a = p.parse_args()
    with open(a.location) as f: m = json.load(f)
    maintenant = time.time()
    base = a.location.removesuffix('-machine.json')
    try:
        with open(base + '-enchere-etat.json') as f: etat = json.load(f)
    except (OSError, ValueError): etat = {}
    try:
        lignes, tronque = lignes_facture(m['id'], m['debut_facturation'], maintenant, vast.cle_vast())
        resultat = bilan(m, lignes, maintenant, etat.get('pause_totale_s', 0), tronque, etat)
    except (Exception) as e:
        resultat = {'facture': False, 'erreur': str(e)}
    if a.sortie: vast.ecrire_json(a.sortie, resultat)
    print(json.dumps(resultat, ensure_ascii=False))


if __name__ == '__main__':
    main()
