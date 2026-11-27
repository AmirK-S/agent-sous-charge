"""A2 : appels du modèle évitables, comptés sur journal.jsonl (appels, outils, conversations).
Chaque outil est rattaché à l'appel qui l'a demandé (même conversation, même tour, exécuté après la fin de l'appel
et avant l'appel suivant). Catégories :
  (a)  appel qui ne demande que consulter_client (la fiche, numéro client connu par la session) ;
  (a') en plus, l'appel suivant qui ne fait qu'une première lecture du motif (opérations, carte, crédit, virements) ;
  (b)  dernier appel d'un tour, texte seul, juste après un appel qui a écrit (il annonce le résultat).
Usage : python a2_appels_evitables.py journal.jsonl [--finies]"""
import json, sys, collections, bisect
FICHE = {'consulter_client'}
MOTIF = {'lister_operations', 'consulter_carte', 'consulter_credit', 'lister_virements', 'consulter_operation'}
ECRIT = {"bloquer_carte", "debloquer_carte", "commander_carte", "modifier_plafond", "ouvrir_reclamation_virement",
         "annuler_virement", "creer_plan_credit", "ouvrir_dossier_fraude", "ouvrir_contestation", "transferer_conseiller"}
chemin = sys.argv[1]; finies = '--finies' in sys.argv
appels = collections.defaultdict(list); outils = collections.defaultdict(list); convs = {}
for l in open(chemin):
    d = json.loads(l); t = d.get('type')
    if t == 'appel' and d['statut'] == 'ok': appels[d['conv']].append(d)
    elif t == 'outil': outils[(d['conv'], d['tour'])].append(d)
    elif t == 'conversation': convs[d['conv'] + '@' + str(d['numero'])] = d
# les identifiants conv peuvent se répéter (même tâche, même graine) : on découpe par numéro via l'ordre du temps
par_scen = collections.defaultdict(collections.Counter)
for c, v in appels.items():
    v.sort(key=lambda a: a['envoi'])
    sc = c.split('-')[0]
    res = [x for k, x in convs.items() if k.startswith(c + '@')]
    if finies and not all(x['resultat'] == 'finie' for x in res): continue
    n_conv = max(1, len(res))
    S = par_scen[sc]; S['conversations'] += n_conv; S['appels'] += len(v)
    tours = collections.defaultdict(list)
    for a in v: tours[a['tour']].append(a)
    for tr, va in tours.items():
        os_ = sorted(outils.get((c, tr), []), key=lambda o: o['debut'])
        noms = []
        for i, a in enumerate(va):
            fin = va[i + 1]['envoi'] if i + 1 < len(va) else 1e18
            noms.append({o['nom'] for o in os_ if a['fin'] - 0.05 <= o['debut'] < fin})
        prec_fiche = False
        for i, a in enumerate(va):
            n_ = noms[i]
            if n_ and n_ <= FICHE:
                S['(a) fiche seule'] += 1; prec_fiche = True; continue
            if prec_fiche and n_ and n_ <= MOTIF:
                S["(a') 1re lecture du motif après la fiche"] += 1
            prec_fiche = False
            if i == len(va) - 1 and not n_ and i > 0 and noms[i - 1] & ECRIT:
                S['(b) annonce après écriture'] += 1
            if n_ & ECRIT: S['appels qui écrivent'] += 1
            if 'verifier_identite' in n_ and len(n_) == 1: S['vérification seule'] += 1
tot = collections.Counter()
print(f"{'scén.':6} {'conv':>5} {'appels/conv':>11} {'(a)':>6} {'(a_)':>6} {'(b)':>6}   -> (a)+(b)  (a)+(a_)+(b)")
for sc in sorted(par_scen):
    S = par_scen[sc]; tot.update(S); n = S['conversations']
    a, a2, b = S['(a) fiche seule'] / n, S["(a') 1re lecture du motif après la fiche"] / n, S['(b) annonce après écriture'] / n
    print(f"{sc:6} {n:5d} {S['appels']/n:11.2f} {a:6.2f} {a2:6.2f} {b:6.2f}   -> {S['appels']/n - a - b:5.2f}     {S['appels']/n - a - a2 - b:5.2f}")
n = tot['conversations']
a, a2, b = tot['(a) fiche seule'] / n, tot["(a') 1re lecture du motif après la fiche"] / n, tot['(b) annonce après écriture'] / n
print(f"{'TOUS':6} {n:5d} {tot['appels']/n:11.2f} {a:6.2f} {a2:6.2f} {b:6.2f}   -> {tot['appels']/n - a - b:5.2f}     {tot['appels']/n - a - a2 - b:5.2f}")
print(f"  vérification d'identité seule : {tot['vérification seule']/n:.2f} appel/conv ; appels qui écrivent : {tot['appels qui écrivent']/n:.2f}/conv")
