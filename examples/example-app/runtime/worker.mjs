import { createConnection } from 'node:net'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import { registerRegionTool, turn } from './agent.mjs'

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
