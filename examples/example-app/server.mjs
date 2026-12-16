import { createServer } from 'node:http'
import next from 'next'
import { playground } from './runtime/api.mjs'

const hostname = '127.0.0.1'
const port = Number(process.env.PORT || 3100)
const origin = 'http://' + hostname + ':' + port
const app = next({ dev: process.argv.includes('--dev'), hostname, port })
await app.prepare()
const render = app.getRequestHandler()
const api = playground(origin)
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
for (const signal of ['SIGINT', 'SIGTERM']) {
  process.once(signal, async () => {
    server.close()
    await api.close()
    await app.close()
    process.exit()
  })
}
