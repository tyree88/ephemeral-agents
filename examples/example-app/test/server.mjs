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

// These isolated browser fixtures simulate inference only. The real host still
// enforces approval, worker scope, provider effects and final publication.
for (const [index, variant] of ['hold', 'contradiction', 'missing_weights'].entries()) {
  serve(3115 + index, () => {
    const run = new Investigation()
    run.openLive = async options => {
      if (variant === 'missing_weights') throw Object.assign(new Error(), { inference: variant })
      const { openHost } = await import('../runtime/bridge.mjs')
      const host = await openHost({ ...options, live: false })
      const read = host.read
      host.read = async (alias, ...args) => {
        const result = await read(alias, ...args)
        if (variant === 'contradiction' && alias === 'b') return { ...result, inference: variant }
        return result
      }
      return host
    }
    return run
  })
}
