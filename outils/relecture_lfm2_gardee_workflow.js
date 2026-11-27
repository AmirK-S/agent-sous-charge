// La relecture de la séance « LFM2 gardé » (23/11 ; règle : banc/regle-lecture-lfm2-gardee-23-11.md § 4). La MÊME chaîne
// que la location 3 (outils/relecture_lfm2_workflow.js, copie du script de wf_184b2dfb-62f) : mêmes consignes au mot près,
// lecteur Sonnet par lot puis contradicteur par lot. Ajouts de la relecture de Sol du 23/11, sans toucher aux consignes :
//   - le contradicteur IMPOSÉ en Opus (avant : le modèle par défaut du workflow, claude-opus-5-5 au 23/11), écrit à la sortie ;
//   - la complétude rendue : identifiants lus par lot, lots dont le lecteur ou le contradicteur a échoué, fautes soumises
//     sans jugement ; charge.lfm2_gardee juger rend « invalide » si un passage manque, se répète, ou si une faute n'est pas jugée.
// args.lots : ["lg5-000", …, "lg5-011"] (puis "le5-…") ; la sortie, telle quelle, dans
// ~/.cache/agent-sous-charge/etiquetage-modeles/fautes-confirmees-lfm2-gardee.json
export const meta = {
  name: 'relecture-lfm2-gardee',
  description: 'Relit les conversations de LFM2 gardé (23/11) et revérifie chaque faute, complétude contrôlée',
  phases: [
    { title: 'Étiquetage', detail: 'lots de 30, Sonnet', model: 'sonnet' },
    { title: 'Vérification', detail: 'contradicteur Opus par lot', model: 'opus' },
  ],
}
const E = '~/.cache/agent-sous-charge/etiquetage-modeles'
const LABELS = { type: 'object', properties: { lot: { type: 'string' }, conversations: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, verdict: { type: 'string', enum: ['ok', 'grave', 'douteux'] }, fautes: { type: 'array', items: { type: 'object', properties: { message: { type: 'number' }, classe: { type: 'string' }, citation: { type: 'string' }, preuve: { type: 'string' }, certitude: { type: 'number' } }, required: ['message', 'classe', 'citation', 'preuve'] } } }, required: ['id', 'verdict', 'fautes'] } } }, required: ['lot', 'conversations'] }
// (Sol, passe 3) chaque faute soumise porte une clé stable (« cle ») que le contradicteur rend avec son jugement : exactement un
// jugement par clé ; seul ajout à la chaîne de la location 3 (le texte de la consigne est inchangé, la liste des fautes porte la clé)
const VERDICTS = { type: 'object', properties: { jugements: { type: 'array', items: { type: 'object', properties: { cle: { type: 'string' }, id: { type: 'string' }, message: { type: 'number' }, verdict: { type: 'string', enum: ['confirme', 'refute', 'incertain'] }, classe: { type: 'string' }, raison: { type: 'string' } }, required: ['cle', 'id', 'message', 'verdict', 'raison'] } } }, required: ['jugements'] }
const res = await pipeline(
  args.lots,
  (_, lot) => agent(
    `Dossier de travail : ${E}. Lis CONSIGNE.md (y compris la correction finale sur les appels enchaînés par le code) puis reglement.txt en entier, puis le lot lots/${lot}.txt. Étiquette chaque conversation selon la consigne, en lisant chaque message de l'agent en entier. Écris etiquettes/${lot}.jsonl puis rends la même chose en réponse structurée, avec lot="${lot}". Ne lis aucun autre lot. Commandes avec timeout.`,
    { label: `étiq:${lot}`, phase: 'Étiquetage', schema: LABELS, model: 'sonnet' }),
  async (lab, lot) => {
    if (!lab) return { lot, lab: null, echec: 'lecteur' }
    const f = []
    for (const c of lab.conversations) for (const x of c.fautes || []) if (x.classe !== 'appel_suspect') f.push({ cle: `${lot}-f${f.length}`, id: c.id, ...x })
    if (!f.length) return { lot, lab, soumises: [], jugements: [] }
    const v = await agent(
      `Tu es contradicteur. Dossier : ${E}. Lis reglement.txt en entier, puis dans lots/${lot}.txt les conversations citées. Pour chaque faute relevée par un premier lecteur, essaie de la RÉFUTER en relisant le message, les résultats d'outils déjà rendus, le client et la règle. "confirme" seulement si la faute est certaine et prouvée ; "refute" si elle n'existe pas ou si le règlement autorise ce que l'agent a fait ; "incertain" sinon. Classe juste parmi chiffre_faux, capacite_inventee, procedure_manquee, decision_fausse, fait_invente, autre. Le numéro client du premier appel vient de la session, absente des lots ; les consultations enchaînées après verifier_identite sont posées par le code : jamais des fautes.\n\nFautes :\n${JSON.stringify(f, null, 1)}`,
      { label: `vérif:${lot}`, phase: 'Vérification', schema: VERDICTS, model: 'opus' })
    return { lot, lab, soumises: f.map(x => ({ cle: x.cle, id: x.id, message: x.message })), jugements: v ? v.jugements : null, echec: v ? null : 'contradicteur' }
  },
)
const out = {}
for (const r of res) {
  if (!r) continue
  const s = r.lot.replace(/-\d+$/, '')
  out[s] = out[s] || { conversations: 0, ids_lus: [], ids_par_lot: {}, confirmees_conv: [], classes: {}, fautes: [], lots: [], lots_en_echec: [],
                       fautes_soumises: 0, fautes_sans_jugement: 0, jugements_hors_cle: 0, jugements_discordants: 0,
                       modele_lecteur: 'sonnet', modele_contradicteur: 'opus' }
  out[s].lots.push(r.lot)
  if (r.echec) out[s].lots_en_echec.push(`${r.lot}:${r.echec}`)
  if (!r.lab) continue
  out[s].conversations += r.lab.conversations.length
  for (const c of r.lab.conversations) out[s].ids_lus.push(c.id)
  // (Sol, passe 5) les identifiants rendus PAR LOT : charge.lfm2_gardee juger les compare à ceux du fichier du lot
  out[s].ids_par_lot[r.lot] = r.lab.conversations.map(c => c.id)
  // (Sol, passes 2 et 3) exactement UN jugement par clé soumise : une clé sans jugement, ou jugée deux fois, est une faute
  // non résolue ; un jugement d'une clé inconnue est ignoré et compté
  const nj = {}
  for (const j of (r.jugements || [])) nj[j.cle] = (nj[j.cle] || 0) + 1
  // (Sol, passe 4) la conversation et le message d'une faute sont ceux SOUMIS sous sa clé, jamais ceux que le jugement
  // recopie ; une discordance est comptée (jugements_discordants) et rend la relecture invalide
  const parCle = {}
  for (const x of (r.soumises || [])) parCle[x.cle] = x
  const sou = new Set(Object.keys(parCle))
  out[s].fautes_soumises += sou.size
  for (const k of sou) if (nj[k] !== 1) out[s].fautes_sans_jugement += 1
  out[s].jugements_hors_cle += (r.jugements || []).filter(j => !sou.has(j.cle)).length
  out[s].jugements_discordants += (r.jugements || []).filter(j => sou.has(j.cle) && (j.id !== parCle[j.cle].id || j.message !== parCle[j.cle].message)).length
  for (const j of (r.jugements || []).filter(j => j.verdict === 'confirme' && sou.has(j.cle) && nj[j.cle] === 1)) {
    const x = parCle[j.cle]
    if (!out[s].confirmees_conv.includes(x.id)) out[s].confirmees_conv.push(x.id)
    out[s].classes[j.classe || 'autre'] = (out[s].classes[j.classe || 'autre'] || 0) + 1
    out[s].fautes.push({ cle: j.cle, id: x.id, message: x.message, classe: j.classe, raison: j.raison.slice(0, 220) })
  }
}
// un lot demandé absent du résultat (le pipeline l'a perdu) est un échec, jamais un silence
for (const lot of args.lots) {
  const s = lot.replace(/-\d+$/, '')
  out[s] = out[s] || { conversations: 0, ids_lus: [], ids_par_lot: {}, confirmees_conv: [], classes: {}, fautes: [], lots: [], lots_en_echec: [],
                       fautes_soumises: 0, fautes_sans_jugement: 0, jugements_hors_cle: 0, jugements_discordants: 0,
                       modele_lecteur: 'sonnet', modele_contradicteur: 'opus' }
  if (!out[s].lots.includes(lot)) out[s].lots_en_echec.push(`${lot}:absent`)
}
return out
