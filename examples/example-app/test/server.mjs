// Separate local test listeners keep fault controls out of the browser protocol.
import { serve } from '../server.mjs'
import { Investigation } from '../runtime/run.mjs'

for (const [index, scenario] of ['expiry', 'outage', 'shutdown'].entries()) {
  serve(3112 + index, () => {
    const run = new Investigation()
    const act = run.act.bind(run)
    run.act = async (...args) => {
      if (args[0] === 'publish') {
        if (scenario === 'expiry') await run.host.command('freeze', { at: 1e12 })
        if (scenario === 'shutdown') {
          const stop = run.host.stop
          run.host.stop = async alias => {
            await stop(alias)
            return alias === 'a' ? 1 : 0
          }
        }
      }
      if (scenario === 'outage' && args[0] === 'read') {
        await run.host.command('fault', { kind: 'authority' })
      }
      return act(...args)
    }
    return run
  })
}
