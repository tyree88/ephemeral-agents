import { Recovery } from './recovery.mjs'
import { createUIMessageStream, pipeUIMessageStreamToResponse } from 'ai'
import { presets } from './examples.mjs'
import { Investigation } from './run.mjs'

function stream(run, response) {
  const stream = createUIMessageStream({
    async execute({ writer }) {
      const send = data => writer.write({ type: 'data-event', data })
      // A reconnect replays the bounded journal. No command runs on a GET.
      run.events.forEach(send)
      if (run.phase === 'finished') return
      await new Promise(resolve => {
        function done() {
          run.listeners.delete(listener)
          response.off('close', done)
          resolve()
        }
        function listener(event) {
          send(event)
          if (event.phase === 'finished') done()
        }
        run.listeners.add(listener)
        response.once('close', done)
      })
    },
  })
  pipeUIMessageStreamToResponse({ response, stream, headers: { 'Cache-Control': 'no-store' } })
}

export function playground(origin, createRun = () => new Investigation()) {
  const sessions = new Map()
  const recoveries = new Map()
  async function handle(req, res) {
    const reply = (status, body = {}) => {
      res.writeHead(status, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' })
      res.end(JSON.stringify(body))
    }
    if (req.headers.host !== new URL(origin).host) return reply(403)
    const sid = req.headers.cookie?.match(/(?:^|; )ea=([a-f0-9-]+)/)?.[1]
    let run = sessions.get(sid)
    if (req.method === 'GET' && run && req.url === '/play/events/' + run.id) {
      return stream(run, res)
    }
    if (req.method !== 'POST' || req.headers.origin !== origin ||
        req.headers['content-type'] !== 'application/json') return reply(403)
    if (req.url === '/play/session') {
      if (sessions.has(sid)) return reply(200, { run: run?.id ?? null })
      if (sessions.size >= 32) return reply(503)
      const token = crypto.randomUUID()
      sessions.set(token, null)
      res.setHeader('Set-Cookie', 'ea=' + token + '; Path=/play; HttpOnly; SameSite=Strict')
      const timer = setTimeout(() => {
        sessions.get(token)?.expire()
        recoveries.get(token)?.close().catch(() => {})
        recoveries.delete(token)
        sessions.delete(token)
      }, 3600_000)
      timer.unref()
      return reply(200, { run: null })
    }
    if (!sessions.has(sid)) return reply(403)
    let text = ''
    for await (const chunk of req) {
      text += chunk
      if (text.length > 512) return reply(413)
    }
    let input
    try { input = JSON.parse(text) } catch { return reply(400) }
    // A second request may have replaced the run while the body was streaming.
    run = sessions.get(sid)
    if (run === undefined) return reply(403)
    if (req.url === '/play/recovery') {
      if (typeof input?.action !== 'string' || Object.keys(input).length !== 1) return reply(400)
      if (!recoveries.has(sid)) recoveries.set(sid, new Recovery())
      const lab = recoveries.get(sid)
      if (input.action !== 'status' && !await lab.advance(input.action)) return reply(409)
      return reply(200, await lab.snapshot())
    }
    if (input?.run !== (run?.id ?? null)) return reply(409)
    if (req.url === '/play/start') {
      if (run && run.phase !== 'finished') return reply(409)
      const example = input.example === undefined ? 'storage' : input.example
      const providers = {
        storage: ['Synthetic', 'PostgreSQL', 'Qwen', 'QwenChanged'],
        release: ['Synthetic', 'Qwen'],
        order: ['Synthetic', 'Qwen'],
      }
      const provider = input.provider === undefined ? 'Synthetic' : input.provider
      if (typeof example !== 'string' || !Object.hasOwn(providers, example) ||
          !providers[example].includes(provider)) return reply(400)
      const preset = input.preset === undefined ? 'standard' : input.preset
      if (typeof preset !== 'string' || (preset !== 'standard' && !Object.hasOwn(presets[example] ?? {}, preset))) return reply(400)
      const fresh = createRun()
      sessions.set(sid, fresh)
      await fresh.begin({
        provider: provider === 'PostgreSQL' ? 'PostgreSQL' : 'Synthetic',
        live: provider.startsWith('Qwen'), north: provider === 'QwenChanged', example, preset,
      })
      return reply(200, { run: fresh.id })
    }
    if (req.url !== '/play/action' || !run) return reply(403)
    if (!input || typeof input !== 'object' || 'preset' in input || 'example' in input || 'provider' in input) return reply(400)
    const accepted = await run.act(input.action, input.seq)
    return reply(accepted ? 200 : 409)
  }
  return { handle, async close() {
    await Promise.all([...recoveries.values()].map(lab => lab.close()))
    await Promise.all([...sessions.values()].map(run => run?.expire()))
  } }
}
