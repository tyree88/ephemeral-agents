import { createConnection, isIP } from 'node:net'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import { checkStatus, registerRegionTool, turn } from './agent.mjs'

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
async function exchange(input) {
  channel.write(JSON.stringify(input) + '\n')
  const { value, done } = await replies.next()
  if (done) throw new Error('Tool disconnected')
  return JSON.parse(value)
}
const regionTool = registerRegionTool(exchange)

process.once('disconnect', () => channel.destroy())
channel.once('close', () => process.exit(0))
process.on('message', async input => {
  try {
    const selection = input.live ? await exchange({ select: input.resource }) : { resource: input.resource }
    if (selection.inconclusive) return process.send(selection)
    const assess = input.live ? value => exchange({ compare: value }) : undefined
    if (!['alpha', 'beta'].includes(input.resource)) {
      return process.send(await checkStatus(exchange, selection, assess, input.quantity))
    }
    process.send(await turn(regionTool, selection, assess))
  } catch {
    // Discard this connection so a late response cannot become the next answer.
    process.exit(1)
  }
})
process.send({ ready: true })
