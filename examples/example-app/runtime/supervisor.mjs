import { fork } from 'node:child_process'
import { once } from 'node:events'

export async function startWorker(socketPath, probe) {
  const child = fork(new URL('./worker.mjs', import.meta.url), [socketPath, probe || ''], {
    env: {}, execArgv: [], stdio: ['ignore', 'ignore', 'ignore', 'ipc'],
  })
  const exited = once(child, 'exit')
  let busy = false
  async function receive(input) {
    if (busy || !child.connected) throw new Error('Worker unavailable')
    busy = true
    const controller = new AbortController()
    const abort = () => controller.abort()
    child.once('exit', abort)
    const timer = setTimeout(abort, input?.live ? 70000 : 15000)
    try {
      const message = once(child, 'message', { signal: controller.signal })
      if (input) child.send(input)
      return (await message)[0]
    } catch {
      child.kill('SIGKILL')
      throw new Error('Incomplete worker turn')
    } finally {
      clearTimeout(timer)
      child.off('exit', abort)
      busy = false
    }
  }
  if (!(await receive()).ready) {
    child.kill()
    throw new Error('Worker startup failed')
  }
  return {
    pid: child.pid,
    turn: receive,
    async stop() {
      if (child.connected) child.disconnect()
      const timer = setTimeout(() => child.kill('SIGKILL'), 2000)
      try {
        return await exited
      } finally {
        clearTimeout(timer)
      }
    },
  }
}
