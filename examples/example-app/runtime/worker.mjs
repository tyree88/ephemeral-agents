import { createConnection, isIP } from 'node:net'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import { registerRegionTool, turn } from './agent.mjs'

// Confirm the internal fixture has no direct PostgreSQL route from this worker.
if (process.argv[3]) {
  if (!isIP(process.argv[3])) process.exit(1)
  const probe = createConnection({ host: process.argv[3], port: 5432 })
  const reachable = await new Promise(resolve => {
    probe.once('connect', () => resolve(true))
    probe.once('error', () => resolve(false))
    probe.setTimeout(1000, () => resolve(false))
  })
  probe.destroy()
  if (reachable) process.exit(1)
}

const channel = createConnection(process.argv[2])
await once(channel, 'connect')
const replies = createInterface({ input: channel })[Symbol.asyncIterator]()
const regionTool = registerRegionTool(async input => {
  channel.write(JSON.stringify(input) + '\n')
  const { value, done } = await replies.next()
  if (done) throw new Error('Tool disconnected')
  return JSON.parse(value)
})

process.once('disconnect', () => channel.destroy())
channel.once('close', () => process.exit(0))
process.on('message', async input => {
  try {
    process.send(await turn(regionTool, input))
  } catch {
    // Discard this connection so a late response cannot become the next answer.
    process.exit(1)
  }
})
process.send({ ready: true })
