// Joue outils/relecture_lfm2_gardee_workflow.js avec de faux pipeline/agent : complétude et comptage des jugements
import fs from 'fs'
const src = fs.readFileSync(process.argv[2], 'utf8').replace('export const meta', 'const meta')
const F = new Function('args', 'pipeline', 'agent', `return (async () => { ${src} })()`)
async function pipeline(items, f1, f2) { const out = []; for (const it of items) out.push(await f2(await f1(null, it), it)); return out }
function fauxAgent(cas) {
  return async (prompt, o) => {
    if (o.phase === 'Étiquetage') {
      const lot = o.label.split(':')[1]
      if (cas.lecteurEchoue === lot) return null
      return { lot, conversations: [{ id: `${lot}#1`, verdict: 'grave', fautes: [{ message: 3, classe: 'chiffre_faux', citation: 'a', preuve: 'b' }, { message: 3, classe: 'fait_invente', citation: 'c', preuve: 'd' }] }, { id: `${lot}#2`, verdict: 'ok', fautes: [] }] }
    }
    if (o.model !== 'opus') throw new Error('contradicteur sans opus')
    if (cas.contradicteurEchoue) return null
    const lot = o.label.split(':')[1]
    const f = JSON.parse(prompt.split('Fautes :\n')[1])
    const j = [{ cle: f[0].cle, id: `${lot}#1`, message: 3, verdict: 'confirme', classe: 'chiffre_faux', raison: 'r' }]
    if (cas.mauvaisId) j[0].id = 'autre#9'
    if (cas.doublon) j.push({ cle: f[0].cle, id: `${lot}#1`, message: 3, verdict: 'refute', classe: 'chiffre_faux', raison: 'r' })
    else if (!cas.unSeulJugement) j.push({ cle: f[1].cle, id: `${lot}#1`, message: 3, verdict: 'refute', classe: 'fait_invente', raison: 'r' })
    return { jugements: j }
  }
}
const lots = ['lg5-000', 'lg5-001']
for (const [nom, cas, attendu] of [
  ['complet', {}, { sans: 0, echec: 0, n: 4 }],
  ['un seul jugement pour deux fautes du même message', { unSeulJugement: true }, { sans: 2, echec: 0, n: 4 }],
  ['deux jugements de la première faute, aucun de la seconde', { doublon: true }, { sans: 4, echec: 0, n: 4 }],
  ['contradicteur en échec', { contradicteurEchoue: true }, { sans: 4, echec: 2, n: 4 }],
  ['clé juste, conversation fausse dans le jugement', { mauvaisId: true }, { sans: 0, echec: 0, n: 4, disc: 2 }],
  ['lecteur en échec', { lecteurEchoue: 'lg5-001' }, { sans: 0, echec: 1, n: 2 }],
]) {
  const out = (await F({ lots }, pipeline, fauxAgent(cas)))['lg5']
  const ok = out.fautes_sans_jugement === attendu.sans && out.lots_en_echec.length === attendu.echec && out.ids_lus.length === attendu.n
    && out.modele_contradicteur === 'opus' && out.jugements_hors_cle === 0 && out.jugements_discordants === (attendu.disc || 0)
    && (!attendu.disc || JSON.stringify(out.confirmees_conv) === JSON.stringify(['lg5-000#1', 'lg5-001#1']))
  console.log(ok ? 'OK   ' : 'ÉCHEC', nom, JSON.stringify({ sans: out.fautes_sans_jugement, echec: out.lots_en_echec, n: out.ids_lus.length, conf: out.confirmees_conv }))
  if (!ok) process.exitCode = 1
}
