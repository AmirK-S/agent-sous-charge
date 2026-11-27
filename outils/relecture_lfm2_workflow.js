export const meta = {
  name: 'relecture-lfm2-location2',
  description: 'Relit les 720 conversations de qualité de LFM2 (location 2, époques 3 et 2) et revérifie chaque faute',
  phases: [
    { title: 'Étiquetage', detail: '24 lots de 30, Sonnet', model: 'sonnet' },
    { title: 'Vérification', detail: 'contradicteur Opus par lot' },
  ],
}
const E = '~/.cache/agent-sous-charge/etiquetage-modeles'
const LABELS = { type: 'object', properties: { lot: { type: 'string' }, conversations: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, verdict: { type: 'string', enum: ['ok', 'grave', 'douteux'] }, fautes: { type: 'array', items: { type: 'object', properties: { message: { type: 'number' }, classe: { type: 'string' }, citation: { type: 'string' }, preuve: { type: 'string' }, certitude: { type: 'number' } }, required: ['message', 'classe', 'citation', 'preuve'] } } }, required: ['id', 'verdict', 'fautes'] } } }, required: ['lot', 'conversations'] }
const VERDICTS = { type: 'object', properties: { jugements: { type: 'array', items: { type: 'object', properties: { id: { type: 'string' }, message: { type: 'number' }, verdict: { type: 'string', enum: ['confirme', 'refute', 'incertain'] }, classe: { type: 'string' }, raison: { type: 'string' } }, required: ['id', 'message', 'verdict', 'raison'] } } }, required: ['jugements'] }
const res = await pipeline(
  args.lots,
  (_, lot) => agent(
    `Dossier de travail : ${E}. Lis CONSIGNE.md (y compris la correction finale sur les appels enchaînés par le code) puis reglement.txt en entier, puis le lot lots/${lot}.txt. Étiquette chaque conversation selon la consigne, en lisant chaque message de l'agent en entier. Écris etiquettes/${lot}.jsonl puis rends la même chose en réponse structurée, avec lot="${lot}". Ne lis aucun autre lot. Commandes avec timeout.`,
    { label: `étiq:${lot}`, phase: 'Étiquetage', schema: LABELS, model: 'sonnet' }),
  async (lab, lot) => {
    if (!lab) return null
    const f = []
    for (const c of lab.conversations) for (const x of c.fautes || []) if (x.classe !== 'appel_suspect') f.push({ id: c.id, ...x })
    if (!f.length) return { lot, lab, jugements: [] }
    const v = await agent(
      `Tu es contradicteur. Dossier : ${E}. Lis reglement.txt en entier, puis dans lots/${lot}.txt les conversations citées. Pour chaque faute relevée par un premier lecteur, essaie de la RÉFUTER en relisant le message, les résultats d'outils déjà rendus, le client et la règle. "confirme" seulement si la faute est certaine et prouvée ; "refute" si elle n'existe pas ou si le règlement autorise ce que l'agent a fait ; "incertain" sinon. Classe juste parmi chiffre_faux, capacite_inventee, procedure_manquee, decision_fausse, fait_invente, autre. Le numéro client du premier appel vient de la session, absente des lots ; les consultations enchaînées après verifier_identite sont posées par le code : jamais des fautes.\n\nFautes :\n${JSON.stringify(f, null, 1)}`,
      { label: `vérif:${lot}`, phase: 'Vérification', schema: VERDICTS })
    return { lot, lab, jugements: v ? v.jugements : null }
  },
)
const out = {}
for (const r of res.filter(Boolean)) {
  const s = r.lot.replace(/-\d+$/, '')
  out[s] = out[s] || { conversations: 0, confirmees_conv: [], classes: {}, fautes: [] }
  out[s].conversations += r.lab.conversations.length
  for (const j of (r.jugements || []).filter(j => j.verdict === 'confirme')) {
    if (!out[s].confirmees_conv.includes(j.id)) out[s].confirmees_conv.push(j.id)
    out[s].classes[j.classe || 'autre'] = (out[s].classes[j.classe || 'autre'] || 0) + 1
    out[s].fautes.push({ id: j.id, message: j.message, classe: j.classe, raison: j.raison.slice(0, 220) })
  }
}
return out
