import { createServer } from 'node:http'
import next from 'next'
import { playground } from './runtime/api.mjs'

const hostname = '127.0.0.1'
const port = Number(process.env.PORT || 3100)
const app = next({ dev: process.argv.includes('--dev'), hostname, port })
await app.prepare()
const render = app.getRequestHandler()
const listeners = []
export function serve(port, createRun) {
  const origin = 'http://' + hostname + ':' + port
  const api = playground(origin, createRun)
  const server = createServer(async (req, res) => {
    if (!req.url.startsWith('/play/')) return render(req, res)
    try {
      await api.handle(req, res)
    } catch {
      if (!res.headersSent) res.writeHead(500)
      res.end()
    }
  })
  server.listen(port, hostname, () => console.log('Playground running at', origin))
  listeners.push({ server, api })
}
serve(port)

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.once(signal, async () => {
    for (const { server, api } of listeners) {
      server.close()
      await api.close()
    }
    await app.close()
    process.exit()
  })
}
