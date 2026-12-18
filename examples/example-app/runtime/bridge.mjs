import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'
import { startWorker } from './supervisor.mjs'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const hostScript = fileURLToPath(new URL('./host.py', import.meta.url))

export async function openHost({ recoveryFile, conflict = false, example = 'storage', preset = 'standard', quantity = 3, postgres = false, live = false, north = false } = {}) {
  const candidate = process.env.EA_SOCKET_DIR || tmpdir()
  const baseDir = join(candidate, 'play-XXXXXX', 'tool').length < 96 ? candidate : '/tmp'
  const dir = await mkdtemp(join(baseDir, 'play-'))
  const socketPath = join(dir, 'tool')
  const args = ['-u', hostScript, socketPath, example]
  args.push('--preset', preset)
  if (recoveryFile) args.push('--recovery', recoveryFile)
  if (conflict) args.push('--conflict')
  if (postgres) args.push('--postgres')
  if (live) args.push('--live')
  if (north) args.push('--north')
  const host = spawn('python3', args, {
    // Let the host unwind Docker resources on pipe EOF even on group shutdown.
    detached: true, env: { ...process.env, PYTHONPATH: root }, stdio: ['pipe', 'pipe', 'inherit'],
  })
  const exited = once(host, 'exit')
  const lines = createInterface({ input: host.stdout })[Symbol.asyncIterator]()
  const workers = new Map()
  async function response() {
    const { value, done } = await lines.next()
    if (done) throw new Error('Tool host disconnected')
    return JSON.parse(value)
  }
  // The trusted supervisor serializes control commands. Workers only see the socket.
  let queue = Promise.resolve()
  function command(op, params) {
    const next = queue.then(async () => {
      host.stdin.write(JSON.stringify({ op, ...params }) + '\n')
      return response()
    })
    queue = next
    return next
  }
  async function close() {
    host.stdin.end()
    await Promise.all([...workers.values()].map(worker => worker.stop()))
    const [code] = await exited
    await rm(dir, { recursive: true, force: true })
    if (code !== 0) throw new Error('Host cleanup unconfirmed')
  }
  let setup
  try {
    setup = await response()
    if (setup.inference) throw Object.assign(new Error('Inference unavailable'), { inference: setup.inference })
    if (!setup.ready) throw new Error('Host startup failed')
  } catch (error) {
    await close()
    throw error
  }
  return {
    command, close,
    async start(alias, onStart) {
      if (workers.has(alias)) throw new Error('Alias already used')
      const worker = await startWorker(socketPath, setup.probe)
      workers.set(alias, worker)
      onStart?.()
      const binding = await command('bind', { alias, pid: worker.pid })
      if (!binding.bound) {
        await worker.stop()
        throw new Error('Unverified worker')
      }
      return worker.pid
    },
    async read(alias, key, resource, checkpoint) {
      const worker = workers.get(alias)
      const [answer, observation] = await Promise.allSettled([
        worker.turn({ resource, live, quantity }), command('read', { alias, key, checkpoint }),
      ])
      if (observation.status === 'rejected') throw observation.reason
      const effects = observation.value
      if (effects.rejected) throw new Error('Host refused turn')
      if (answer.status === 'rejected') return { ...effects, disconnected: true }
      // Only the host can report reads, release, denial and request identity.
      if (effects.inference || effects.disconnected) return effects
      if (!effects.released) return { ...effects, denied: true }
      const claim = answer.value
      const field = example === 'storage' ? 'matchesEast' : 'finding'
      if (typeof claim?.[field] !== 'boolean' || Object.keys(claim).length !== 1) {
        return { ...effects, inference: 'invalid_reply' }
      }
      return { ...effects, [field]: claim[field] }
    },
    async stop(alias) {
      const [code] = await workers.get(alias).stop()
      await command('retire', { alias })
      return code
    },
  }
}
